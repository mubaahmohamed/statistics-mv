#!/usr/bin/env python3
"""
Warehouse phase 2: the core star schema (see docs/data-warehouse-plan.md).

Inputs (built first if missing, or with --rebuild):
    build/warehouse/staging/staging.duckdb   every source series as published (stage.py)
    build/warehouse/site/statistics.db       the website's database: curated measures with places and breakdowns
                                             resolved, and their lineage (build_db.py)
    public/data/ids.json                     permanent IDs given out so far

Output (build/warehouse/core/, not stored in git):
    warehouse.duckdb   dimensions, facts, lineage and checks
    parquet/*.parquet  every table
    report.json        counts, derivations, checks

Tables
    dim_series      every series: the 314 curated measures and the 74,595 source series. One permanent ID each,
                    tier (curated | source), aggregation method, whether it is on the website, and for a source
                    series the curated measures it was folded into.
    dim_period, dim_theme, dim_category, dim_source, dim_edition, dim_atoll, dim_island, dim_dimension,
    dim_member      reference tables (from the website's database, extended with every period in the data)
    bridge_series_member   breakdown members of each curated series
    bridge_lineage  curated series -> source series it is built from
    fact_observation  every value: published values of both tiers, and values derived with the series'
                    aggregation method (flag 'd') where the source does not publish that period
    check_derived   derived values compared with published ones, where both exist

Hard checks (the build fails): unique keys, every key resolves, every series has a permanent ID, the curated tier
equals the website's database, the source tier equals staging, every lineage link resolves.

Usage:  python3 scripts/warehouse/build.py [--rebuild] [--assign-ids]
        --assign-ids  give new source series a permanent ID and save it in public/data/ids_source.json
"""
import argparse
import csv
import json
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from build_db import period_row  # noqa: E402
from warehouse.aggregation import aggregate, load_overrides  # noqa: E402
from warehouse.evidence import expected  # noqa: E402

WH = ROOT / "build" / "warehouse"
STAGING, SITE, CORE = WH / "staging" / "staging.duckdb", WH / "site" / "statistics.db", WH / "core"
IDS, IDS_SOURCE = ROOT / "public" / "data" / "ids.json", ROOT / "public" / "data" / "ids_source.json"
SITE_TABLES = ["themes", "categories", "sources", "editions", "periods", "atolls", "islands", "dimensions", "members",
               "yearbook_tables", "series", "series_members", "series_sources", "observations"]
YEAR_VALUE = {"total": "sum", "average": "average", "end": "last"}
SOURCES = [("mma", "Maldives Monetary Authority Statistics Database", "https://database.mma.gov.mv/"),
           ("mbs_yearbook", "Maldives Bureau of Statistics, Statistical Yearbook and Statistical Archive",
            "https://statisticsmaldives.gov.mv/"),
           ("mbs_portal", "Maldives Bureau of Statistics, Data Explorer Portal", "https://statisticsmaldives.gov.mv/"),
           ("curated", "statistics.mv curated measures, built from the sources above", "https://statistics.mv/")]
COARSER = {"D": ["M"], "M": ["Q", "A"], "Q": ["A"]}
TOL = "abs(derived - published) <= greatest(abs(published) * 0.005, 0.011)"
# a series stops being derived when its derived values match what the source publishes in under half of at least
# this many comparisons: the method may be right, but the series' own values don't add up (mixed units, misread
# periods, sources that disagree)
MIN_CHECKS, MIN_MATCH = 3, 0.5


def ensure_inputs(rebuild):
    if rebuild or not STAGING.exists():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "warehouse" / "stage.py")], check=True)
    if rebuild or not SITE.exists():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "build_db.py"), "--data", str(ROOT / "public" / "data"),
                        "--out", str(SITE.parent)], check=True, stdout=subprocess.DEVNULL)


def copy_from_sqlite(db, site, tables, tmp):
    """DuckDB's SQLite reader needs a download; copy through CSV instead, keeping each column's declared type."""
    db.execute("CREATE SCHEMA site")
    for t in tables:
        info = site.execute(f"PRAGMA table_info({t})").fetchall()
        cols = {c[1]: ("BIGINT" if "INT" in (c[2] or "").upper() else "DOUBLE" if "REAL" in (c[2] or "").upper()
                       else "VARCHAR") for c in info}
        path = tmp / f"{t}.csv"
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            for row in site.execute(f"SELECT {', '.join(cols)} FROM {t}"):
                w.writerow(["\\N" if v is None else v for v in row])
        db.execute(f"CREATE TABLE site.{t} AS SELECT * FROM read_csv(?, header=false, columns={cols!r}, "
                   f"nullstr='\\N', auto_detect=false, quote='\"', escape='\"')", [str(path)])
        path.unlink()


def permanent_ids(codes, assign):
    """source code -> permanent ID: ids_source.json, else ids.json (IDs given out before curation)."""
    reg = json.loads(IDS.read_text(encoding="utf-8"))
    by_code = {}
    for sid, code, _ in reg["series"]:
        by_code.setdefault(code, sid)
    own = json.loads(IDS_SOURCE.read_text(encoding="utf-8")) if IDS_SOURCE.exists() else {"series": {}}
    by_code.update(own["series"])                     # an ID once given here stays, whatever ids.json says later
    missing = sorted(c for c in codes if c not in by_code)
    new = 0
    if assign and missing:
        nxt = defaultdict(int)
        for i in own["series"].values():
            p, n = i.rsplit(".", 1)
            nxt[p] = max(nxt[p], int(n))
        for c in missing:
            p = "SRC." + c.split("-")[0].upper()
            nxt[p] += 1
            own["series"][c] = by_code[c] = f"{p}.{nxt[p]:05d}"
            new += 1
        about = ("Permanent statistics.mv IDs for source series that had none in ids.json (source code -> ID). "
                 "Never edit or reuse an ID.")
        IDS_SOURCE.write_text(json.dumps({"about": about, "series": dict(sorted(own["series"].items()))},
                                         indent=0, ensure_ascii=False) + "\n", encoding="utf-8")
    return by_code, new


def derive(groups, method):
    """Values for longer periods, from each group's own values, with the series' method.

    groups: (series_key, atoll, island, member, member2) -> {period: value}. Returns (derived rows, check rows).
    A published value is never replaced: where one exists, the derived value goes to the check list instead."""
    derived, checks = [], []
    for g, vals in groups.items():
        meth = method[g[0]]
        by_freq = defaultdict(dict)
        for p, v in vals.items():
            r = period_row(p)
            if r and r[0] in "DMQA":
                by_freq[r[0]][p] = v
        for fine in ("D", "M", "Q"):                  # finest first, so derived months feed quarters and years
            for coarse in COARSER[fine]:
                if fine == "Q" and by_freq["M"]:
                    continue                           # years come from months where there are months
                buckets = defaultdict(list)
                for p, v in by_freq[fine].items():
                    k = p[:7] if coarse == "M" else p[:4] if coarse == "A" else \
                        f"{p[:4]}-Q{(int(p[5:7]) - 1) // 3 + 1}"
                    buckets[k].append((p, v))
                for k, pts in buckets.items():
                    pts.sort()
                    n, final = expected(k, fine, coarse)
                    v = aggregate(meth, [x for _, x in pts], n, pts[-1][0] == final)
                    if v is None:
                        continue
                    if k in vals:
                        checks.append((*g, k, fine, meth, vals[k], v))
                    elif k not in by_freq[coarse]:
                        by_freq[coarse][k] = v
                        derived.append((*g, k, v, fine, meth))
    return derived, checks


def load_rows(db, name, rows, cols, tmp, temp=False):
    f = tmp / f"{name}.csv"
    with f.open("w", newline="") as fh:
        csv.writer(fh).writerows(rows)
    db.execute(f"CREATE {'TEMP ' if temp else ''}TABLE {name} AS SELECT * FROM read_csv(?, header=false, "
               f"columns={cols!r}, auto_detect=false)", [str(f)])
    f.unlink()


def build(rebuild=False, assign=False):
    t0, today = time.time(), date.today()
    ensure_inputs(rebuild)
    CORE.mkdir(parents=True, exist_ok=True)
    path = CORE / "warehouse.duckdb"
    path.unlink(missing_ok=True)
    db = duckdb.connect(str(path))
    tmp = Path(tempfile.mkdtemp(prefix="wh-"))
    site = sqlite3.connect(SITE)
    copy_from_sqlite(db, site, SITE_TABLES, tmp)
    site.close()
    db.execute(f"ATTACH '{STAGING}' AS stg (READ_ONLY)")
    report = {"built": today.isoformat()}

    # ---------------------------------------------------------------- dimensions copied from the website's database
    db.execute("CREATE TABLE dim_theme AS SELECT id AS theme_id, code, name FROM site.themes")
    db.execute("""CREATE TABLE dim_category AS SELECT id AS category_id, code, parent_id, theme_id, name, depth, path
                  FROM site.categories""")
    db.execute("CREATE TABLE dim_atoll AS SELECT id AS atoll_id, code, name, official_name, kind FROM site.atolls")
    db.execute("CREATE TABLE dim_island AS SELECT id AS island_id, atoll_id, name, kind FROM site.islands")
    db.execute("CREATE TABLE dim_dimension AS SELECT id AS dimension_id, name FROM site.dimensions")
    db.execute("CREATE TABLE dim_member AS SELECT id AS member_id, dimension_id, name, is_total FROM site.members")
    db.execute("CREATE TABLE dim_source (source_id VARCHAR PRIMARY KEY, name VARCHAR, url VARCHAR)")
    db.executemany("INSERT INTO dim_source VALUES (?, ?, ?)", SOURCES)
    db.execute("""CREATE TABLE dim_edition AS SELECT DISTINCT year FROM (
                  SELECT year FROM site.editions UNION SELECT edition FROM stg.observations WHERE edition IS NOT NULL)
                  ORDER BY 1""")

    # ---------------------------------------------------------------- series: curated tier + source tier
    codes = [r[0] for r in db.execute("SELECT source_code FROM stg.series ORDER BY source_code").fetchall()]
    ids, new_ids = permanent_ids(codes, assign)
    load_rows(db, "source_ids", [(c, ids.get(c, "")) for c in codes],
              {"source_code": "VARCHAR", "series_id": "VARCHAR"}, tmp, temp=True)
    yv = "CASE c.year_value " + " ".join(f"WHEN '{k}' THEN '{v}'" for k, v in YEAR_VALUE.items()) + " END"
    db.execute(f"""
      CREATE TEMP TABLE curated_method AS
      WITH src AS (
        SELECT l.sid, s.aggregation AS m FROM site.series_sources l JOIN stg.series s USING (source_code)
        WHERE s.aggregation <> 'unknown'),
      agree AS (SELECT sid, min(m) AS m, count(DISTINCT m) AS n, string_agg(DISTINCT m, ',') AS ms FROM src GROUP BY sid)
      SELECT c.sid, c.code,
             CASE WHEN c.year_value IN ('total', 'average', 'end') AND a.n = 1 AND {yv} <> a.m THEN 'none'
                  WHEN c.year_value IN ('total', 'average', 'end') THEN {yv}
                  WHEN a.n = 1 THEN a.m WHEN a.n > 1 THEN 'none' ELSE 'unknown' END AS aggregation,
             CASE WHEN c.year_value IN ('total', 'average', 'end') AND a.n = 1 AND {yv} <> a.m
                       THEN 'conflict: curated says ' || {yv} || ', its sources say ' || a.m
                  WHEN c.year_value IN ('total', 'average', 'end') THEN 'curated year_value'
                  WHEN a.n = 1 THEN 'from its sources' WHEN a.n > 1 THEN 'sources disagree' END AS aggregation_rule,
             a.ms AS source_methods
      FROM site.series c LEFT JOIN agree a USING (sid)""")
    for code, m in load_overrides().items():                 # hand decisions also cover curated series
        db.execute("UPDATE curated_method SET aggregation = ?, aggregation_rule = 'override' WHERE code = ?", [m, code])
    db.execute("""
      CREATE TABLE dim_series AS
      SELECT c.sid AS series_key, c.series_id, c.code, 'curated' AS tier, 'curated' AS source_id,
             c.source_id AS origin, th.name AS theme, c.theme_id, c.category_id, c.name, c.full_name,
             NULL::VARCHAR AS source_ref, c.unit, c.frequency, c.frequencies, m.aggregation, m.aggregation_rule,
             c.status, c.n_obs AS n_published, pf.code AS first_period, pl.code AS last_period, TRUE AS on_website,
             c.original_source, NULL::VARCHAR AS file
      FROM site.series c JOIN curated_method m USING (sid) LEFT JOIN site.themes th ON th.id = c.theme_id
      LEFT JOIN site.periods pf ON pf.id = c.first_period_id LEFT JOIN site.periods pl ON pl.id = c.last_period_id
      UNION ALL
      SELECT 100000 + row_number() OVER (ORDER BY s.source_code), nullif(i.series_id, ''), s.source_code, 'source',
             s.source, s.source, s.theme, th.id, NULL, s.label, concat_ws(' › ', s.title, s.label), s.source_ref,
             s.unit, s.frequency, NULL, s.aggregation, s.aggregation_rule,
             CASE WHEN s.discontinued THEN 'discontinued' ELSE 'active' END, s.n_values, s.first_period,
             s.last_period, FALSE, s.original_source, s.file
      FROM stg.series s JOIN source_ids i USING (source_code) LEFT JOIN site.themes th ON th.name = s.theme""")
    db.execute("""
      CREATE TABLE bridge_lineage AS
      SELECT c.series_key AS curated_key, s.series_key AS source_key, l.source_code
      FROM site.series_sources l JOIN dim_series c ON c.tier = 'curated' AND c.series_key = l.sid
      LEFT JOIN dim_series s ON s.tier = 'source' AND s.code = l.source_code""")
    db.execute("""
      ALTER TABLE dim_series ADD COLUMN folded_into VARCHAR;
      UPDATE dim_series d SET folded_into = x.ids FROM (
        SELECT b.source_key, string_agg(c.series_id, ',' ORDER BY c.series_id) AS ids
        FROM bridge_lineage b JOIN dim_series c ON c.series_key = b.curated_key GROUP BY 1) x
      WHERE d.series_key = x.source_key""")
    db.execute("""CREATE TABLE bridge_series_member AS
                  SELECT sid AS series_key, position, member_id, level FROM site.series_members""")

    # ---------------------------------------------------------------- facts: published values
    db.execute("""
      CREATE TEMP TABLE pub AS
      SELECT o.sid AS series_key, p.code AS period, o.atoll_id, o.island_id, o.member_id, o.member2_id, o.value,
             o.edition, NULL::DATE AS vintage, o.flag
      FROM site.observations o JOIN site.periods p ON p.id = o.period_id
      UNION ALL
      SELECT d.series_key, o.period, 0, 0, 0, 0, o.value, o.edition, o.vintage, NULL
      FROM stg.observations o JOIN dim_series d ON d.tier = 'source' AND d.code = o.source_code""")

    # ---------------------------------------------------------------- facts: derived with each series' method
    t1 = time.time()
    method = dict(db.execute("SELECT series_key, aggregation FROM dim_series "
                             "WHERE aggregation IN ('sum', 'last', 'average')").fetchall())
    groups = defaultdict(dict)
    for key, period, a, i, m1, m2, value in db.execute("""
            SELECT series_key, period, atoll_id, island_id, member_id, member2_id, value FROM pub
            WHERE series_key IN (SELECT series_key FROM dim_series WHERE aggregation IN ('sum', 'last', 'average')
                                 AND frequency <> 'A')""").fetchall():
        groups[(key, a, i, m1, m2)][period] = value
    derived, checks = derive(groups, method)
    tally = defaultdict(lambda: [0, 0])
    for c in checks:
        tally[c[0]][0] += abs(c[-1] - c[-2]) <= max(abs(c[-2]) * 0.005, 0.011)
        tally[c[0]][1] += 1
    switched_off = {k: round(ok / n, 3) for k, (ok, n) in tally.items() if n >= MIN_CHECKS and ok / n < MIN_MATCH}
    derived = [d for d in derived if d[0] not in switched_off]
    for k, rate in switched_off.items():
        db.execute("UPDATE dim_series SET aggregation_rule = aggregation_rule || ? WHERE series_key = ?",
                   [f"; not derived: matches published {rate:.0%}", k])
    report["derive_seconds"] = round(time.time() - t1, 1)
    key_cols = {"series_key": "BIGINT", "atoll_id": "BIGINT", "island_id": "BIGINT", "member_id": "BIGINT",
                "member2_id": "BIGINT", "period": "VARCHAR"}
    load_rows(db, "derived", derived, {**key_cols, "value": "DOUBLE", "derived_from": "VARCHAR", "method": "VARCHAR"},
              tmp, temp=True)
    load_rows(db, "check_derived", checks, {**key_cols, "derived_from": "VARCHAR", "method": "VARCHAR",
                                            "published": "DOUBLE", "derived": "DOUBLE"}, tmp)
    tmp.rmdir()

    # ---------------------------------------------------------------- periods, then the fact table
    known = dict(db.execute("SELECT code, id FROM site.periods").fetchall())
    extra = sorted({r[0] for r in db.execute("SELECT DISTINCT period FROM pub UNION SELECT DISTINCT period FROM derived")
                    .fetchall()} - set(known))
    nxt = max(known.values(), default=0)
    rows = [(i, c, *period_row(c)) for c, i in known.items()]
    for c in extra:
        nxt += 1
        rows.append((nxt, c, *period_row(c)))
    db.execute("""CREATE TABLE dim_period (period_id BIGINT PRIMARY KEY, code VARCHAR UNIQUE, frequency VARCHAR,
                  year INTEGER, quarter INTEGER, month INTEGER, day INTEGER, start_date DATE, end_date DATE)""")
    db.executemany("INSERT INTO dim_period VALUES (?,?,?,?,?,?,?,?,?)", rows)
    db.execute(f"""
      CREATE TABLE fact_observation AS
      SELECT x.series_key, p.period_id, x.atoll_id, x.island_id, x.member_id, x.member2_id, x.value, x.edition,
             x.vintage,
             CASE WHEN x.flag IS NOT NULL THEN x.flag WHEN p.end_date > DATE '{today}' THEN 'p' END AS flag,
             NULL::VARCHAR AS derived_from, NULL::VARCHAR AS method
      FROM pub x JOIN dim_period p ON p.code = x.period
      UNION ALL
      SELECT d.series_key, p.period_id, d.atoll_id, d.island_id, d.member_id, d.member2_id, d.value, NULL, NULL, 'd',
             d.derived_from, d.method
      FROM derived d JOIN dim_period p ON p.code = d.period""")

    # ---------------------------------------------------------------- checks
    def q(sql):
        return db.execute(sql).fetchone()[0]

    def tier_differs(tier, table):
        return q(f"""
            WITH t AS (SELECT count(*) n, sum(value) v FROM fact_observation f JOIN dim_series s USING (series_key)
                       WHERE s.tier = '{tier}' AND f.flag IS DISTINCT FROM 'd'),
                 o AS (SELECT count(*) n, sum(value) v FROM {table})
            SELECT t.n <> o.n OR abs(t.v - o.v) > 1e-3 * greatest(1, abs(o.v)) FROM t, o""")

    hard = {
        "duplicate fact keys": q("""SELECT count(*) FROM (SELECT 1 FROM fact_observation GROUP BY series_key,
                                    period_id, atoll_id, island_id, member_id, member2_id HAVING count(*) > 1)"""),
        "duplicate series keys or IDs": q("""SELECT (SELECT count(*) - count(DISTINCT series_key) FROM dim_series)
                                             + (SELECT count(series_id) - count(DISTINCT series_id) FROM dim_series)"""),
        "facts without series or period": q("""SELECT count(*) FROM fact_observation f
            WHERE NOT EXISTS (SELECT 1 FROM dim_series s WHERE s.series_key = f.series_key)
               OR NOT EXISTS (SELECT 1 FROM dim_period p WHERE p.period_id = f.period_id)"""),
        "facts with unknown place or member": q("""SELECT count(*) FROM fact_observation f
            WHERE (atoll_id <> 0 AND atoll_id NOT IN (SELECT atoll_id FROM dim_atoll))
               OR (island_id <> 0 AND island_id NOT IN (SELECT island_id FROM dim_island))
               OR (member_id <> 0 AND member_id NOT IN (SELECT member_id FROM dim_member))
               OR (member2_id <> 0 AND member2_id NOT IN (SELECT member_id FROM dim_member))"""),
        "series without a permanent ID": q("SELECT count(*) FROM dim_series WHERE series_id IS NULL"),
        "lineage links that do not resolve": q("SELECT count(*) FROM bridge_lineage WHERE source_key IS NULL"),
        "curated tier differs from the website database": tier_differs("curated", "site.observations"),
        "source tier differs from staging": tier_differs("source", "stg.observations"),
    }
    hard = {k: int(v) for k, v in hard.items()}
    tol = TOL
    report["derived"] = {
        "values": len(derived),
        "by_method": dict(db.execute("SELECT method, count(*) FROM derived GROUP BY 1 ORDER BY 2 DESC").fetchall()),
        "by_route": dict(db.execute("""SELECT derived_from || '->' || CASE length(period) WHEN 4 THEN 'A'
                                       WHEN 7 THEN (CASE WHEN period LIKE '%Q%' THEN 'Q' ELSE 'M' END) END, count(*)
                                       FROM derived GROUP BY 1 ORDER BY 2 DESC""").fetchall()),
        "by_tier": dict(db.execute("""SELECT s.tier, count(*) FROM derived d JOIN dim_series s USING (series_key)
                                      GROUP BY 1""").fetchall()),
        "compared_with_published": len(checks),
        "match": q(f"SELECT count(*) FILTER ({tol}) FROM check_derived"),
        "switched_off": [dict(zip(("series_id", "name", "method", "match_rate"), r)) for r in db.execute("""
            SELECT series_id, full_name, aggregation, regexp_extract(aggregation_rule, '(\\d+%)', 1)
            FROM dim_series WHERE aggregation_rule LIKE '%not derived%' ORDER BY 1""").fetchall()],
        "worst_series": [dict(zip(("series_id", "name", "method", "compared", "match_rate"), r)) for r in db.execute(f"""
            SELECT s.series_id, s.full_name, c.method, count(*), round(avg(CASE WHEN {tol} THEN 1 ELSE 0 END), 3) r
            FROM check_derived c JOIN dim_series s USING (series_key) GROUP BY ALL HAVING r < 0.9
            ORDER BY count(*) * (1 - r) DESC LIMIT 25""").fetchall()],
    }
    report["series"] = {
        "by_tier": dict(db.execute("SELECT tier, count(*) FROM dim_series GROUP BY 1").fetchall()),
        "source_folded_into_curated": q("SELECT count(*) FROM dim_series WHERE folded_into IS NOT NULL"),
        "source_not_in_curated": q("SELECT count(*) FROM dim_series WHERE tier = 'source' AND folded_into IS NULL"),
        "new_permanent_ids": new_ids,
        "curated_methods": dict(db.execute("""SELECT aggregation || ' (' || coalesce(aggregation_rule, '-') || ')',
                                count(*) FROM dim_series WHERE tier = 'curated' GROUP BY 1 ORDER BY 2 DESC""").fetchall()),
        "curated_needs_a_decision": [dict(zip(("series_id", "code", "name", "why"), r)) for r in db.execute("""
            SELECT series_id, code, name, aggregation_rule FROM dim_series
            WHERE tier = 'curated' AND (aggregation_rule LIKE 'conflict%' OR aggregation_rule = 'sources disagree'
                                        OR aggregation = 'unknown') AND frequency <> 'A'
            ORDER BY 1""").fetchall()],
    }
    report["facts"] = dict(db.execute("""SELECT coalesce(flag, 'published'), count(*) FROM fact_observation
                                         GROUP BY 1 ORDER BY 2 DESC""").fetchall())
    report["hard_checks"] = hard

    db.execute("DROP SCHEMA site CASCADE")
    db.execute("DETACH stg")
    (CORE / "parquet").mkdir(exist_ok=True)
    for (t,) in db.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = 'main' "
                           "AND table_type = 'BASE TABLE'").fetchall():
        db.execute(f"COPY {t} TO '{CORE / 'parquet' / (t + '.parquet')}' (FORMAT parquet, COMPRESSION zstd)")
    db.close()
    report["sizes_mb"] = {"warehouse.duckdb": round(path.stat().st_size / 1048576, 1),
                          "parquet": round(sum(p.stat().st_size for p in (CORE / "parquet").iterdir()) / 1048576, 1)}
    report["seconds"] = round(time.time() - t0, 1)
    (CORE / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str) + "\n",
                                      encoding="utf-8")
    failed = {k: v for k, v in hard.items() if v}
    print(f"warehouse: {report['series']['by_tier']} series; facts {report['facts']}; "
          f"derived {report['derived']['values']:,} ({report['derived']['match']:,} of "
          f"{report['derived']['compared_with_published']:,} checks match published); {report['seconds']}s")
    print("hard checks: " + ("all passed" if not failed else f"FAILED {failed}"))
    return 1 if failed else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rebuild", action="store_true", help="rebuild staging and the website database first")
    ap.add_argument("--assign-ids", action="store_true", help="give new source series a permanent ID")
    a = ap.parse_args()
    sys.exit(build(a.rebuild, a.assign_ids))


if __name__ == "__main__":
    main()

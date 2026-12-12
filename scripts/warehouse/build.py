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
    report.json        counts, aggregation checks, hard checks
    qa.json, qa_report.md   quality checks from qa.py: integrity again, and data that needs a person to look

Tables
    dim_series      every series: the 314 curated measures and the 74,595 source series. One permanent ID each,
                    tier (curated | source), aggregation method, whether it is on the website, and for a source
                    series the curated measures it was folded into.
    dim_date        the one calendar: a row for every year, quarter, month and day from the first year in the data
                    to the last (plus fiscal years such as 2021/22). Every date in the warehouse is a date_id here:
                    an observation's period, a Yearbook edition, a vintage, a series' first and last period, and
                    every aggregate. year_id, quarter_id and month_id link each row to the rows it falls in.
    dim_theme, dim_category, dim_source, dim_atoll, dim_island, dim_dimension,
    dim_member      reference tables (from the website's database)
    bridge_series_member   breakdown members of each curated series
    bridge_lineage  curated series -> source series it is built from
    fact_observation  published values only, of both tiers (flag 'p': a projection the source published).
                    date_id is the period; edition_id the Yearbook edition (a year); vintage_id the day the source
                    last updated the value

Aggregation, on request (views and a macro stored in warehouse.duckdb, never in fact_observation)
    agg_observation   every month, quarter and year that can be worked out from a series' own finer published
                      values with its method (sum, last or average), with the published value beside it where the
                      source also publishes that period. A sum or average needs every sub-period; last needs the
                      final one. The finest complete route wins (days before months before quarters).
    check_aggregated  the rows of agg_observation that have a published value, and whether the two agree
    series_values(series_id, frequency)   a series at one frequency: published values, plus aggregated values for
                      the periods the source does not publish (column origin says which)
    A series whose aggregates agree with its published values in under half of at least 3 comparisons gets
    aggregate_ok = false in dim_series and no aggregates.

Revision history (loaded from public/data/history/, written by history.py; see that file):
    history_event, fact_history, fact_history_keyed, values_as_of(series_id, day)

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
from warehouse.aggregation import load_overrides  # noqa: E402
from warehouse.places import load_island_list, match_islands  # noqa: E402
from warehouse.history import files as history_files, load_history  # noqa: E402
from warehouse.qa import run as run_qa, write as write_qa  # noqa: E402
from warehouse.units import CANON  # noqa: E402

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
           ("manual", "Entered by hand from published documents (scripts/import_data.py)", "https://statistics.mv/"),
           ("curated", "statistics.mv curated measures, built from the sources above", "https://statistics.mv/")]
TOL = "abs(value - published) <= greatest(abs(published) * 0.005, 0.011)"
# a series gets no aggregates when they match what the source publishes in under half of at least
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
        if not code.startswith("man-"):               # a hand-entered series' website ID is its curated-tier ID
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


def calendar(years, fiscal, known):
    """Rows of dim_date: every year, quarter, month and day of the given years, plus the fiscal-year codes.
    A code the website's database already has keeps its id from there; new codes get ids after the highest one."""
    codes = []
    for y in years:
        codes.append(str(y))
        codes += [f"{y}-Q{q}" for q in range(1, 5)]
        codes += [f"{y}-{m:02d}" for m in range(1, 13)]
        d = date(y, 1, 1)
        while d.year == y:
            codes.append(d.isoformat())
            d = date.fromordinal(d.toordinal() + 1)
    codes += sorted(fiscal)
    nxt, ids = max(known.values(), default=0), {}
    for c in codes:
        if c in known:
            ids[c] = known[c]
        else:
            nxt += 1
            ids[c] = nxt
    rows = []
    for c in codes:
        f, y, q, m, d, start, end = period_row(c)
        if f == "F" and not start:                   # "2021/22": its dates are not published, so it spans both years
            start, end = f"{y}-01-01", f"{y + 1}-12-31"
        days = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1 if start else None
        rows.append((ids[c], c, f, y, q, m, d, start, end, days,
                     ids[str(y)] if f in "AQMDF" else None,
                     ids[f"{y}-Q{q}"] if f in "QMD" else None,
                     ids[f"{y}-{m:02d}"] if f in "MD" else None))
    return rows


# Every longer period a series' finer published values add up to, with its own method. Nothing here is stored.
AGG_VIEW = """
CREATE VIEW agg_observation AS
WITH fine AS (
  SELECT f.series_key, f.atoll_id, f.island_id, f.member_id, f.member2_id, f.value, s.aggregation AS method,
         d.frequency AS fine, d.end_date AS fine_end, d.month_id, d.quarter_id, d.year_id
  FROM fact_observation f JOIN dim_date d USING (date_id) JOIN dim_series s USING (series_key)
  WHERE s.aggregation IN ('sum', 'last', 'average') AND s.aggregate_ok AND d.frequency IN ('D', 'M', 'Q')
    AND f.flag IS NULL),
up AS (
  SELECT *, month_id AS target FROM fine WHERE fine = 'D'
  UNION ALL
  SELECT *, quarter_id FROM fine WHERE fine IN ('D', 'M')
  UNION ALL
  SELECT *, year_id FROM fine),
g AS (
  SELECT series_key, atoll_id, island_id, member_id, member2_id, target AS date_id, fine AS aggregated_from, method,
         count(*) AS n_parts, sum(value) AS s, avg(value) AS a, arg_max(value, fine_end) AS l, max(fine_end) AS last_end
  FROM up GROUP BY ALL),
v AS (
  SELECT g.*, d.end_date,
         CASE g.aggregated_from WHEN 'D' THEN d.days
              WHEN 'M' THEN CASE d.frequency WHEN 'Q' THEN 3 ELSE 12 END ELSE 4 END AS n_expected
  FROM g JOIN dim_date d USING (date_id))
SELECT v.series_key, v.date_id, v.atoll_id, v.island_id, v.member_id, v.member2_id,
       v.aggregated_from, v.method, v.n_parts, v.n_expected,
       CASE v.method WHEN 'last' THEN v.l WHEN 'sum' THEN v.s ELSE v.a END AS value,
       pub.value AS published
FROM v LEFT JOIN fact_observation pub
  ON pub.series_key = v.series_key AND pub.date_id = v.date_id AND pub.atoll_id = v.atoll_id
 AND pub.island_id = v.island_id AND pub.member_id = v.member_id AND pub.member2_id = v.member2_id
WHERE CASE v.method WHEN 'last' THEN v.last_end = v.end_date ELSE v.n_parts = v.n_expected END
QUALIFY row_number() OVER (PARTITION BY v.series_key, v.atoll_id, v.island_id, v.member_id, v.member2_id,
                           v.date_id ORDER BY CASE v.aggregated_from WHEN 'D' THEN 1 WHEN 'M' THEN 2 ELSE 3 END) = 1
"""

# A series at one frequency: what the source published, filled in with aggregates where it publishes nothing.
SERIES_VALUES = """
CREATE MACRO series_values(id, freq) AS TABLE
  SELECT s.series_id, d.date_id, d.code AS period, f.atoll_id, f.island_id, f.member_id, f.member2_id, f.value,
         CASE WHEN f.flag = 'p' THEN 'projection' ELSE 'published' END AS origin, NULL::VARCHAR AS method
  FROM fact_observation f JOIN dim_series s USING (series_key) JOIN dim_date d USING (date_id)
  WHERE s.series_id = id AND d.frequency = freq
  UNION ALL
  SELECT s.series_id, d.date_id, d.code, a.atoll_id, a.island_id, a.member_id, a.member2_id, a.value, 'aggregated',
         a.method || ' of ' || a.aggregated_from
  FROM agg_observation a JOIN dim_series s USING (series_key) JOIN dim_date d USING (date_id)
  WHERE s.series_id = id AND d.frequency = freq AND a.published IS NULL
  ORDER BY period, atoll_id, island_id, member_id, member2_id
"""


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
    listed = load_island_list()
    known = db.execute("""SELECT i.id, a.code, i.name FROM site.islands i JOIN site.atolls a ON a.id = i.atoll_id""").fetchall()
    found, islands_missing = match_islands(known, listed)
    by_code, atoll_ids = {r["island_code"]: r for r in listed}, dict(db.execute("SELECT code, id FROM site.atolls").fetchall())
    extra = ("island_code", "name_dv", "category", "sector", "usage", "agency", "is_atoll_capital", "latitude",
             "longitude", "area_ha")

    def island_row(iid, atoll_id, name, kind, r):
        vals = [r.get(k) for k in extra]
        vals[6] = "true" if vals[6] else ("false" if r else None)
        return (iid, atoll_id, name, kind, *vals)
    rows = [island_row(iid, a, n, k, by_code.get(found.get(iid), {}))
            for iid, a, n, k in db.execute("SELECT id, atoll_id, name, kind FROM site.islands ORDER BY id").fetchall()]
    nxt, matched = max(r[0] for r in rows), set(found.values())
    for r in listed:                                   # every other island in the list: resorts, uninhabited, …
        if r["island_code"] not in matched:
            nxt += 1
            rows.append(island_row(nxt, atoll_ids[r["atoll"]], r["name"], "island", r))
    load_rows(db, "dim_island", rows, {"island_id": "BIGINT", "atoll_id": "BIGINT", "name": "VARCHAR", "kind": "VARCHAR",
              "island_code": "VARCHAR", "name_dv": "VARCHAR", "category": "VARCHAR", "sector": "VARCHAR",
              "usage": "VARCHAR", "agency": "VARCHAR", "is_atoll_capital": "BOOLEAN", "latitude": "DOUBLE",
              "longitude": "DOUBLE", "area_ha": "DOUBLE"}, tmp)
    report["places"] = {
        "island_list": len(listed),
        "website_islands_matched": len(found),
        "website_islands_not_in_list": len(islands_missing),
        "islands_added_from_list": len(listed) - len(matched),
        "by_category": dict(db.execute("""SELECT coalesce(category, '(blank)'), count(DISTINCT island_code)
                                          FROM dim_island GROUP BY 1 ORDER BY 2 DESC""").fetchall()),
    }
    db.execute("CREATE TABLE dim_dimension AS SELECT id AS dimension_id, name FROM site.dimensions")
    db.execute("CREATE TABLE dim_member AS SELECT id AS member_id, dimension_id, name, is_total FROM site.members")
    db.execute("CREATE TABLE dim_source (source_id VARCHAR PRIMARY KEY, name VARCHAR, url VARCHAR)")
    db.executemany("INSERT INTO dim_source VALUES (?, ?, ?)", SOURCES)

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
             NULL::VARCHAR AS source_ref, c.unit, CASE WHEN c.unit IS NOT NULL THEN 'curated' END AS unit_rule,
             c.frequency, c.frequencies, m.aggregation, m.aggregation_rule,
             c.status, c.n_obs AS n_published, pf.code AS first_period, pl.code AS last_period, TRUE AS on_website,
             c.original_source, NULL::VARCHAR AS file
      FROM site.series c JOIN curated_method m USING (sid) LEFT JOIN site.themes th ON th.id = c.theme_id
      LEFT JOIN site.periods pf ON pf.id = c.first_period_id LEFT JOIN site.periods pl ON pl.id = c.last_period_id
      UNION ALL
      SELECT 100000 + row_number() OVER (ORDER BY s.source_code), nullif(i.series_id, ''), s.source_code, 'source',
             s.source, s.source, s.theme, th.id, NULL, s.label, concat_ws(' › ', s.title, s.label), s.source_ref,
             s.unit, s.unit_rule, s.frequency, NULL, s.aggregation, s.aggregation_rule,
             CASE WHEN s.discontinued THEN 'discontinued' ELSE 'active' END, s.n_values, s.first_period,
             s.last_period, FALSE, s.original_source, s.file
      FROM stg.series s JOIN source_ids i USING (source_code) LEFT JOIN site.themes th ON th.name = s.theme""")
    db.execute("CREATE TEMP TABLE unit_canon (spelling VARCHAR, unit VARCHAR)")
    db.executemany("INSERT INTO unit_canon VALUES (?, ?)", list(CANON.items()))
    db.execute("""UPDATE dim_series d SET unit = u.unit FROM unit_canon u            -- one spelling per unit
                  WHERE lower(trim(d.unit)) = u.spelling AND d.unit <> u.unit""")
    db.execute("""UPDATE dim_series SET unit = upper(left(trim(unit), 1)) || substr(trim(unit), 2)
                  WHERE unit <> upper(left(trim(unit), 1)) || substr(trim(unit), 2)""")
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

    # ---------------------------------------------------------------- the calendar, then the fact table
    known = dict(db.execute("SELECT code, id FROM site.periods").fetchall())
    used = [r[0] for r in db.execute("""
        SELECT period FROM pub UNION SELECT first_period FROM dim_series UNION SELECT last_period FROM dim_series
        UNION SELECT CAST(edition AS VARCHAR) FROM pub UNION SELECT CAST(vintage AS VARCHAR) FROM pub""").fetchall()
            if r[0]]
    years = [int(c[:4]) for c in used if period_row(c)]
    fiscal = {c for c in used if (period_row(c) or "?")[0] == "F"}
    db.execute("""CREATE TABLE dim_date (date_id BIGINT PRIMARY KEY, code VARCHAR UNIQUE, frequency VARCHAR,
                  year INTEGER, quarter INTEGER, month INTEGER, day INTEGER, start_date DATE, end_date DATE,
                  days INTEGER, year_id BIGINT, quarter_id BIGINT, month_id BIGINT)""")
    f = tmp / "dim_date.csv"
    with f.open("w", newline="") as fh:
        csv.writer(fh).writerows(calendar(range(min(years), max(years) + 1), fiscal, known))
    db.execute("INSERT INTO dim_date SELECT * FROM read_csv(?, header=false, nullstr='', all_varchar=true)", [str(f)])
    f.unlink()
    tmp.rmdir()
    db.execute(f"""
      CREATE TABLE fact_observation AS
      SELECT x.series_key, d.date_id, x.atoll_id, x.island_id, x.member_id, x.member2_id, x.value,
             e.date_id AS edition_id, v.date_id AS vintage_id,
             CASE WHEN x.flag IS NOT NULL THEN x.flag WHEN d.end_date > DATE '{today}' THEN 'p' END AS flag,
             x.edition AS _edition, x.vintage AS _vintage
      FROM pub x JOIN dim_date d ON d.code = x.period
      LEFT JOIN dim_date e ON e.code = CAST(x.edition AS VARCHAR)
      LEFT JOIN dim_date v ON v.code = CAST(x.vintage AS VARCHAR)""")
    unresolved_dates = db.execute("""SELECT count(*) FILTER (_edition IS NOT NULL AND edition_id IS NULL)
                                          + count(*) FILTER (_vintage IS NOT NULL AND vintage_id IS NULL)
                                     FROM fact_observation""").fetchone()[0]
    db.execute("ALTER TABLE fact_observation DROP COLUMN _edition; ALTER TABLE fact_observation DROP COLUMN _vintage")
    db.execute("""
      ALTER TABLE dim_series ADD COLUMN first_date_id BIGINT; ALTER TABLE dim_series ADD COLUMN last_date_id BIGINT;
      UPDATE dim_series s SET first_date_id = (SELECT date_id FROM dim_date WHERE code = s.first_period),
                              last_date_id = (SELECT date_id FROM dim_date WHERE code = s.last_period)""")
    unresolved_dates += db.execute("""SELECT count(*) FILTER (first_period IS NOT NULL AND first_date_id IS NULL)
                                           + count(*) FILTER (last_period IS NOT NULL AND last_date_id IS NULL)
                                      FROM dim_series""").fetchone()[0]
    db.execute("ALTER TABLE dim_series DROP COLUMN first_period; ALTER TABLE dim_series DROP COLUMN last_period")

    # ---------------------------------------------------------------- aggregation on request
    t1 = time.time()
    db.execute("ALTER TABLE dim_series ADD COLUMN aggregate_ok BOOLEAN DEFAULT TRUE")
    db.execute(AGG_VIEW)
    db.execute(f"CREATE VIEW check_aggregated AS SELECT *, {TOL} AS matches FROM agg_observation "
               "WHERE published IS NOT NULL")
    tally = db.execute("SELECT series_key, count(*), count(*) FILTER (matches) FROM check_aggregated "
                       "GROUP BY 1").fetchall()
    compared, matched = sum(r[1] for r in tally), sum(r[2] for r in tally)
    for k, n, ok in tally:
        if n >= MIN_CHECKS and ok / n < MIN_MATCH:
            db.execute("UPDATE dim_series SET aggregate_ok = FALSE, aggregation_rule = aggregation_rule || ? "
                       "WHERE series_key = ?", [f"; not aggregated: matches published {ok / n:.0%}", k])
    db.execute(SERIES_VALUES)
    # ---------------------------------------------------------------- checks
    def q(sql):
        return db.execute(sql).fetchone()[0]

    def tier_differs(tier, table):
        return q(f"""
            WITH t AS (SELECT count(*) n, sum(value) v FROM fact_observation f JOIN dim_series s USING (series_key)
                       WHERE s.tier = '{tier}'),
                 o AS (SELECT count(*) n, sum(value) v FROM {table})
            SELECT t.n <> o.n OR abs(t.v - o.v) > 1e-3 * greatest(1, abs(o.v)) FROM t, o""")

    hard = {
        "duplicate fact keys": q("""SELECT count(*) FROM (SELECT 1 FROM fact_observation GROUP BY series_key,
                                    date_id, atoll_id, island_id, member_id, member2_id HAVING count(*) > 1)"""),
        "duplicate series keys or IDs": q("""SELECT (SELECT count(*) - count(DISTINCT series_key) FROM dim_series)
                                             + (SELECT count(series_id) - count(DISTINCT series_id) FROM dim_series)"""),
        "facts without series or date": q("""SELECT count(*) FROM fact_observation f
            WHERE NOT EXISTS (SELECT 1 FROM dim_series s WHERE s.series_key = f.series_key)
               OR NOT EXISTS (SELECT 1 FROM dim_date d WHERE d.date_id = f.date_id)"""),
        "editions, vintages or first/last periods not in dim_date": unresolved_dates,
        "facts with unknown place or member": q("""SELECT count(*) FROM fact_observation f
            WHERE (atoll_id <> 0 AND atoll_id NOT IN (SELECT atoll_id FROM dim_atoll))
               OR (island_id <> 0 AND island_id NOT IN (SELECT island_id FROM dim_island))
               OR (member_id <> 0 AND member_id NOT IN (SELECT member_id FROM dim_member))
               OR (member2_id <> 0 AND member2_id NOT IN (SELECT member_id FROM dim_member))"""),
        "website islands not in the island list": len(islands_missing),
        "series without a permanent ID": q("SELECT count(*) FROM dim_series WHERE series_id IS NULL"),
        "lineage links that do not resolve": q("SELECT count(*) FROM bridge_lineage WHERE source_key IS NULL"),
        "curated tier differs from the website database": tier_differs("curated", "site.observations"),
        "source tier differs from staging": tier_differs("source", "stg.observations"),
    }
    hard = {k: int(v) for k, v in hard.items()}
    report["aggregation"] = {
        "available": q("SELECT count(*) FROM agg_observation WHERE published IS NULL"),
        "by_method": dict(db.execute("""SELECT method, count(*) FROM agg_observation WHERE published IS NULL
                                        GROUP BY 1 ORDER BY 2 DESC""").fetchall()),
        "by_route": dict(db.execute("""SELECT aggregated_from || '->' || d.frequency, count(*) FROM agg_observation JOIN dim_date d USING (date_id)
                                       WHERE published IS NULL GROUP BY 1 ORDER BY 2 DESC""").fetchall()),
        "compared_with_published": compared,
        "match": matched,
        "switched_off": [dict(zip(("series_id", "name", "method", "match_rate"), r)) for r in db.execute("""
            SELECT series_id, full_name, aggregation, regexp_extract(aggregation_rule, '(\\d+%)', 1)
            FROM dim_series WHERE NOT aggregate_ok ORDER BY 1""").fetchall()],
        "worst_series": [dict(zip(("series_id", "name", "method", "compared", "match_rate"), r)) for r in db.execute("""
            SELECT s.series_id, s.full_name, c.method, count(*), round(avg(CASE WHEN matches THEN 1 ELSE 0 END), 3) r
            FROM check_aggregated c JOIN dim_series s USING (series_key) GROUP BY ALL HAVING r < 0.9
            ORDER BY count(*) * (1 - r) DESC LIMIT 25""").fetchall()],
        "seconds": round(time.time() - t1, 1),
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
    report["history"] = {"events": load_history(db), "files": len(history_files())}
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
          f"aggregates on request {report['aggregation']['available']:,} ({report['aggregation']['match']:,} of "
          f"{report['aggregation']['compared_with_published']:,} checks match published); {report['seconds']}s")
    print("hard checks: " + ("all passed" if not failed else f"FAILED {failed}"))
    if not failed:                               # the QA report: leads for a person to look at, never a failure
        write_qa(run_qa(path), CORE)
    return 1 if failed else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rebuild", action="store_true", help="rebuild staging and the website database first")
    ap.add_argument("--assign-ids", action="store_true", help="give new source series a permanent ID")
    a = ap.parse_args()
    sys.exit(build(a.rebuild, a.assign_ids))


if __name__ == "__main__":
    main()

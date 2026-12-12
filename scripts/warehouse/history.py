#!/usr/bin/env python3
"""
Warehouse phase 5: revision history. Keeps every version of every value, so the warehouse can answer
"what was published on day X?" (see docs/data-warehouse-plan.md, section 15).

Stored in git as event files (public/data/history/), each a Parquet file of events:
    0000-baseline.parquet   the first full snapshot
    <YYYY-MM-DD>.parquet    each later run: only values that are new, changed, or gone from the source
    backfill.parquet        values replayed from the repository's own past commits (--backfill, once)
An event is: permanent key (series_id, period, atoll, island, breakdown, breakdown2) + value, flag, edition,
event_date, kind (value | removed) and vintage_kind (sync | edition | backfill). Keys use codes and names, never the
warehouse's internal numbers, because those are renumbered when series or years are added.

In the warehouse (load_history, called by build.py on every build):
    history_event          every event from the files (a table)
    fact_history           one row per version: the key, value, valid_from, valid_to (empty = still current)
    fact_history_keyed     the same with the warehouse's keys (series_key, date_id …), for joins
    values_as_of(id, day)  a series' values as published on a given day

Usage:
    python3 scripts/warehouse/history.py              record what changed since the last run (after build.py)
    python3 scripts/warehouse/history.py --baseline   write the first snapshot (once)
    python3 scripts/warehouse/history.py --backfill   replay past commits of public/data (once; needs full git history)
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent.parent
HISTORY = ROOT / "public" / "data" / "history"
CORE = ROOT / "build" / "warehouse" / "core"
STAGING = ROOT / "build" / "warehouse" / "staging"
KEY = ["series_id", "period", "atoll", "island", "breakdown", "breakdown2"]
EVENT_COLS = KEY + ["value", "flag", "edition", "event_date", "kind", "vintage_kind"]
EVENT_TYPES = ["VARCHAR"] * 6 + ["DOUBLE", "VARCHAR", "INTEGER", "DATE", "VARCHAR", "VARCHAR"]

# current facts with permanent keys ('' = none)
CURRENT = """
SELECT s.series_id, d.code AS period, coalesce(a.code, '') AS atoll,
       coalesce(i.island_code || ':' || i.name, '') AS island,
       coalesce(x1.name || '=' || m1.name, '') AS breakdown, coalesce(x2.name || '=' || m2.name, '') AS breakdown2,
       f.value, f.flag, e.year AS edition
FROM fact_observation f JOIN dim_series s USING (series_key) JOIN dim_date d USING (date_id)
LEFT JOIN dim_atoll a ON a.atoll_id = f.atoll_id AND f.atoll_id <> 0
LEFT JOIN dim_island i ON i.island_id = f.island_id AND f.island_id <> 0
LEFT JOIN dim_member m1 ON m1.member_id = f.member_id AND f.member_id <> 0
LEFT JOIN dim_dimension x1 ON x1.dimension_id = m1.dimension_id
LEFT JOIN dim_member m2 ON m2.member_id = f.member2_id AND f.member2_id <> 0
LEFT JOIN dim_dimension x2 ON x2.dimension_id = m2.dimension_id
LEFT JOIN dim_date e ON e.date_id = f.edition_id
"""
K = ", ".join(KEY)
ON = " AND ".join(f"c.{k} = h.{k}" for k in KEY)

# one row per version; an event that repeats the previous value is not a new version
VIEWS = f"""
CREATE OR REPLACE VIEW fact_history AS
WITH e AS (
  SELECT *, lag(value) OVER w AS prev_value, lag(kind) OVER w AS prev_kind, lag(flag) OVER w AS prev_flag
  FROM history_event WINDOW w AS (PARTITION BY {K} ORDER BY event_date, file, kind DESC)),
v AS (
  SELECT * FROM e
  WHERE prev_kind IS NULL OR prev_kind = 'removed' OR kind = 'removed'
     OR value IS DISTINCT FROM prev_value OR flag IS DISTINCT FROM prev_flag)
SELECT {K}, value, flag, edition, vintage_kind, event_date AS valid_from,
       lead(event_date) OVER (PARTITION BY {K} ORDER BY event_date, file, kind DESC) AS valid_to
FROM v QUALIFY kind = 'value';

CREATE OR REPLACE VIEW fact_history_keyed AS
SELECT s.series_key, d.date_id, coalesce(a.atoll_id, 0) AS atoll_id, coalesce(i.island_id, 0) AS island_id,
       coalesce(m1.member_id, 0) AS member_id, coalesce(m2.member_id, 0) AS member2_id,
       h.value, h.flag, h.edition, h.vintage_kind, h.valid_from, h.valid_to
FROM fact_history h JOIN dim_series s USING (series_id) JOIN dim_date d ON d.code = h.period
LEFT JOIN dim_atoll a ON a.code = h.atoll AND h.atoll <> ''
LEFT JOIN dim_island i ON i.island_code || ':' || i.name = h.island AND h.island <> ''
LEFT JOIN (SELECT m.member_id, x.name || '=' || m.name AS label FROM dim_member m JOIN dim_dimension x
           USING (dimension_id)) m1 ON m1.label = h.breakdown AND h.breakdown <> ''
LEFT JOIN (SELECT m.member_id, x.name || '=' || m.name AS label FROM dim_member m JOIN dim_dimension x
           USING (dimension_id)) m2 ON m2.label = h.breakdown2 AND h.breakdown2 <> '';

CREATE OR REPLACE MACRO values_as_of(id, day) AS TABLE
SELECT {K}, value, flag, edition, valid_from, valid_to FROM fact_history
WHERE series_id = id AND valid_from <= CAST(day AS DATE) AND (valid_to IS NULL OR valid_to > CAST(day AS DATE))
ORDER BY period, atoll, island, breakdown, breakdown2;
"""


def files():
    return sorted(HISTORY.glob("*.parquet")) if HISTORY.exists() else []


def load_history(db):
    """Load the event files into history_event and create the history views. Returns the number of events."""
    fs = files()
    cols = ", ".join(f"{c} {t}" for c, t in zip(EVENT_COLS, EVENT_TYPES))
    db.execute(f"CREATE OR REPLACE TABLE history_event ({cols}, file VARCHAR)")
    if fs:
        names = ", ".join(f"'{f}'" for f in fs)
        db.execute(f"INSERT INTO history_event SELECT {', '.join(EVENT_COLS)}, regexp_extract(filename, '[^/]+$') "
                   f"FROM read_parquet([{names}], filename = true)")
    db.execute("DROP VIEW IF EXISTS fact_history_keyed; DROP VIEW IF EXISTS fact_history;")
    for stmt in VIEWS.split(";\n\n"):
        db.execute(stmt)
    return db.execute("SELECT count(*) FROM history_event").fetchone()[0]


def write_events(db, sql, path):
    """Write the events a query returns to a Parquet file; nothing is written when there are none."""
    n = db.execute(f"SELECT count(*) FROM ({sql})").fetchone()[0]
    if n:
        HISTORY.mkdir(parents=True, exist_ok=True)
        db.execute(f"COPY ({sql} ORDER BY {K}, event_date) TO '{path}' (FORMAT parquet, COMPRESSION zstd, "
                   "ROW_GROUP_SIZE 200000)")
    return n


def revisions_sql(db):
    """Earlier Yearbook editions' figures that differ from the newest (from staging), as events."""
    try:
        db.execute(f"ATTACH '{STAGING / 'staging.duckdb'}' AS stg (READ_ONLY)")
    except duckdb.Error:
        pass
    has = db.execute("SELECT count(*) FROM duckdb_tables() WHERE database_name = 'stg' AND table_name = 'revisions'"
                     ).fetchone()[0]
    if not has:
        return None
    return f"""
        SELECT s.series_id, r.period, '' AS atoll, '' AS island, '' AS breakdown, '' AS breakdown2, r.value,
               NULL::VARCHAR AS flag, r.edition, make_date(r.edition, 1, 1) AS event_date, 'value' AS kind,
               'edition' AS vintage_kind
        FROM stg.revisions r JOIN dim_series s ON s.code = r.source_code"""


def baseline(db):
    if files():
        sys.exit("history: there are already history files; the baseline is written only once")
    # values from a Yearbook edition date from that edition; everything else from today
    sql = f"""SELECT {K}, value, flag, edition,
                     CASE WHEN edition IS NOT NULL THEN make_date(edition, 1, 1) ELSE current_date END AS event_date,
                     'value' AS kind, CASE WHEN edition IS NOT NULL THEN 'edition' ELSE 'sync' END AS vintage_kind
              FROM ({CURRENT})"""
    rev = revisions_sql(db)
    if rev:
        sql = f"SELECT * FROM ({sql} UNION ALL {rev})"
    return write_events(db, sql, HISTORY / "0000-baseline.parquet")


def update(db):
    """Compare today's facts with the current versions in history; write what is new, changed or removed."""
    if not files():
        sys.exit("history: no history yet; run with --baseline first")
    load_history(db)
    today = date.today().isoformat()
    path = HISTORY / f"{today}.parquet"
    if path.exists():                                # a second run on one day: fold it into that day's file
        path = HISTORY / f"{today}-{len(list(HISTORY.glob(today + '*.parquet'))) + 1}.parquet"
    sql = f"""
        WITH c AS ({CURRENT}), h AS (SELECT * FROM fact_history WHERE valid_to IS NULL)
        SELECT c.series_id, c.period, c.atoll, c.island, c.breakdown, c.breakdown2, c.value, c.flag, c.edition,
               current_date AS event_date, 'value' AS kind, 'sync' AS vintage_kind
        FROM c LEFT JOIN h ON {ON}
        WHERE h.series_id IS NULL OR c.value IS DISTINCT FROM h.value OR c.flag IS DISTINCT FROM h.flag
        UNION ALL
        SELECT h.series_id, h.period, h.atoll, h.island, h.breakdown, h.breakdown2, NULL, NULL, NULL,
               current_date, 'removed', 'sync'
        FROM h LEFT JOIN c ON {ON} WHERE c.series_id IS NULL"""
    rev = revisions_sql(db)
    if rev:                                          # earlier editions not yet recorded
        sql += f"""
        UNION ALL
        SELECT r.* FROM ({rev}) r WHERE NOT EXISTS (
            SELECT 1 FROM history_event e WHERE {" AND ".join(f"e.{k} = r.{k}" for k in KEY)}
              AND e.edition = r.edition AND e.vintage_kind = 'edition')"""
    return write_events(db, sql, path), path


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True, text=True).stdout


def backfill(db):
    """Replay every past commit that changed public/data: stage its files and record each value's changes with
    the commit date. Source series only (website series are built later by curate.py)."""
    if (HISTORY / "backfill.parquet").exists():
        sys.exit("history: backfill.parquet exists already")
    if git("rev-parse", "--is-shallow-repository").strip() == "true":
        sys.exit("history: the clone is shallow; run `git fetch --unshallow` first")
    sys.path.insert(0, str(ROOT / "scripts"))
    from warehouse.stage import stage  # noqa: E402
    commits = [c.split() for c in git("log", "--reverse", "--format=%H %cs", "--", "public/data/series",
                                      "public/data/mbs/series", "public/data/portal/series").splitlines()]
    head = git("rev-parse", "HEAD").strip()
    # history is kept by the day: the last commit of each day stands for that day
    last_of_day = {d: h for h, d in commits if h != head}
    commits = sorted(((h, d) for d, h in last_of_day.items()), key=lambda c: c[1])
    codes = db.execute("SELECT code, series_id FROM dim_series WHERE tier = 'source'").fetchall()
    db.execute("CREATE TEMP TABLE ids (code VARCHAR, series_id VARCHAR)")
    db.executemany("INSERT INTO ids VALUES (?, ?)", codes)
    cols = ", ".join(f"{c} {t}" for c, t in zip(EVENT_COLS, EVENT_TYPES))
    db.execute(f"CREATE TEMP TABLE bf ({cols})")
    db.execute("CREATE TEMP TABLE last (series_id VARCHAR, period VARCHAR, value DOUBLE, edition INTEGER)")
    tmp = Path(tempfile.mkdtemp(prefix="backfill-"))
    try:
        for i, (h, day) in enumerate(commits, 1):
            data = tmp / "data"
            shutil.rmtree(data, ignore_errors=True)
            data.mkdir()
            paths = [p for p in ("public/data/series", "public/data/mbs/series", "public/data/portal/series")
                     if git("ls-tree", "-d", "--name-only", h, p).strip()]          # early commits lack some
            arch = subprocess.Popen(["git", "-C", str(ROOT), "archive", h, *paths], stdout=subprocess.PIPE)
            subprocess.run(["tar", "-x", "-C", str(data), "--strip-components=2"], stdin=arch.stdout, check=True)
            if arch.wait():
                sys.exit(f"history: git archive failed for {h}")
            for p in ("series", "mbs/series", "portal/series"):
                (data / p).mkdir(parents=True, exist_ok=True)
            out = tmp / "stage"
            stage(data, out)
            db.execute(f"""
                CREATE OR REPLACE TEMP TABLE now AS
                SELECT i.series_id, o.period, o.value, o.edition FROM read_parquet('{out / "observations.parquet"}') o
                JOIN ids i ON i.code = o.source_code""")
            db.execute(f"""
                INSERT INTO bf
                SELECT n.series_id, n.period, '', '', '', '', n.value, NULL, n.edition, DATE '{day}', 'value', 'backfill'
                FROM now n LEFT JOIN last l USING (series_id, period)
                WHERE l.series_id IS NULL OR n.value IS DISTINCT FROM l.value
                UNION ALL
                SELECT l.series_id, l.period, '', '', '', '', NULL, NULL, NULL, DATE '{day}', 'removed', 'backfill'
                FROM last l LEFT JOIN now n USING (series_id, period) WHERE n.series_id IS NULL""")
            db.execute("DELETE FROM last; INSERT INTO last SELECT series_id, period, value, edition FROM now")
            print(f"backfill: {i}/{len(commits)} {h[:9]} {day}: "
                  f"{db.execute('SELECT count(*) FROM bf').fetchone()[0]:,} events so far", flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return write_events(db, "SELECT * FROM bf", HISTORY / "backfill.parquet"), len(commits)


def summary(db):
    return dict(db.execute("""SELECT 'events', count(*) FROM history_event UNION ALL
        SELECT 'versions', count(*) FROM fact_history UNION ALL
        SELECT 'current', count(*) FROM fact_history WHERE valid_to IS NULL UNION ALL
        SELECT 'keys with more than one version', count(*) FROM (
            SELECT 1 FROM fact_history GROUP BY series_id, period, atoll, island, breakdown, breakdown2
            HAVING count(*) > 1)""").fetchall())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--baseline", action="store_true", help="write the first full snapshot")
    g.add_argument("--backfill", action="store_true", help="replay past commits of public/data (once)")
    ap.add_argument("--db", type=Path, default=CORE / "warehouse.duckdb")
    a = ap.parse_args()
    db = duckdb.connect(str(a.db))
    if a.baseline:
        print(f"history: baseline of {baseline(db):,} events")
    elif a.backfill:
        n, c = backfill(db)
        print(f"history: backfill of {n:,} events from {c} commits")
    else:
        n, path = update(db)
        print(f"history: {n:,} new events" + (f" in {path.relative_to(ROOT)}" if n else " (nothing changed)"))
    load_history(db)
    s = summary(db)
    db.close()
    print("history: " + json.dumps(s))


if __name__ == "__main__":
    main()

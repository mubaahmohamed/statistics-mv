#!/usr/bin/env python3
"""
Warehouse phase 4: public downloads. Turns the core warehouse into files the website serves next to its pages
(see docs/data-warehouse-plan.md, section 14).

Output (default dist/warehouse; build_site.py runs this on every deploy):
    index.html                    the downloads page: every file, a data dictionary, the schema, the QA summary and
                                  how to query the files without downloading them
    manifest.json                 every file: path, what it holds, rows, bytes, sha256, columns; build date; sources
    parquet/<table>.parquet       every warehouse table (for DuckDB, R, Python, Power BI …)
    load.sql                      DuckDB: views over the Parquet files on the website, plus the aggregation and
                                  history views and the series_values() and values_as_of() macros, so the warehouse can be queried from a laptop as it is built
    csv/series.csv.gz             every series (website and source): ID, name, unit, frequency, method, dates
    csv/website/<THEME>.csv.gz    website series' values with names instead of keys, one file per theme
    csv/source/<THEME>.csv.gz     source series' values, the same way
    csv/series/<ID>.csv           one plain CSV per website series (opens straight in Excel): period, atoll, island,
                                  breakdown, value, status (its name and unit are in series.csv.gz and the manifest)
    schema.svg, qa_report.md, qa.json

Every file stays under 25 MiB (the host's limit per file); the run stops if one does not.

Usage:  python3 scripts/warehouse/export.py [--db build/warehouse/core/warehouse.duckdb] [--out dist/warehouse]
"""
import argparse
import gzip
import hashlib
import html
import json
import shutil
import sys
from datetime import date
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent.parent
CORE = ROOT / "build" / "warehouse" / "core"
LIMIT = 25 * 1024 * 1024
TERMS = {"mma": "https://database.mma.gov.mv/api/terms"}

TABLES = {
    "fact_observation": "Every published value (and projection), one row per series, date, location and breakdown member.",
    "dim_series": "Every series: the website's curated measures and the source series they are built from.",
    "dim_date": "The one calendar: every year, quarter, month and day, plus split years such as 2021/22.",
    "dim_atoll": "Atolls and cities (0 means 'not by location').",
    "dim_island": "Every island in the official island list (2021-11-01), with Malé's wards.",
    "dim_member": "Breakdown members: sexes, age groups, sectors, nationalities … (0 means 'no breakdown').",
    "dim_dimension": "What each set of breakdown members is (sex, age group …).",
    "dim_theme": "The 21 themes.",
    "dim_category": "Categories within themes, as on the website.",
    "dim_source": "Where the data come from.",
    "bridge_lineage": "Which source series each website series is built from.",
    "bridge_series_member": "Which breakdowns each series has, and in which position (member_id or member2_id).",
    "history_event": "Revision history: every recorded version of every value, keyed by codes and names that never "
                     "change. The view fact_history turns it into one row per version with valid_from and valid_to; "
                     "values_as_of(series_id, day) gives a series as published on a day.",
}
# column descriptions: a name means the same thing in every table
COLUMNS = {
    "series_key": "Internal key of a series (links to dim_series).",
    "series_id": "Permanent ID of a series, e.g. TOU.19.04.001 (website) or SRC.MBS.00123 (source). Never reused.",
    "date_id": "Key of the period (links to dim_date).",
    "atoll_id": "Atoll or city (links to dim_atoll; 0 = not by location).",
    "island_id": "Island (links to dim_island; 0 = not by island).",
    "member_id": "First breakdown member (links to dim_member; 0 = none).",
    "member2_id": "Second breakdown member (links to dim_member; 0 = none).",
    "value": "The value as published.",
    "edition_id": "The Yearbook edition the value comes from (a year in dim_date).",
    "vintage_id": "The day the source last updated the value (a day in dim_date).",
    "flag": "Empty = published; 'p' = projection or provisional.",
    "code": "Code as the source or the website uses it.",
    "tier": "curated = a website series; source = a series as a source publishes it.",
    "source_id": "Where the series comes from (links to dim_source).",
    "origin": "For website series: the source it was mainly built from.",
    "theme": "Theme name.", "theme_id": "Theme (links to dim_theme).",
    "category_id": "Category (links to dim_category).", "name": "Name.",
    "full_name": "Name with its table and groups.", "source_ref": "The source's own table or series reference.",
    "unit": "Unit of measure.", "unit_rule": "Where the unit came from: source, curated, or read from the label "
                                             "or title of a Yearbook table.",
    "frequency": "A yearly, Q quarterly, M monthly, D daily, F split year.",
    "frequencies": "All the frequencies a website series is published at.",
    "aggregation": "How shorter periods make a longer one: sum (flows), last (stocks), average, none (rates).",
    "aggregation_rule": "Why the series has that method.",
    "aggregate_ok": "Whether aggregates are offered (off when they fail to match the published totals).",
    "status": "active or discontinued.", "n_published": "Number of published values.",
    "on_website": "Whether the series is shown on the website.", "original_source": "The agency that produced the data.",
    "file": "The harvested file the series was read from.",
    "folded_into": "For a source series: the website series built from it.",
    "first_date_id": "First period with a value.", "last_date_id": "Last period with a value.",
    "year": "Year.", "quarter": "Quarter (1-4).", "month": "Month (1-12).", "day": "Day of the month.",
    "start_date": "First day of the period.", "end_date": "Last day of the period.", "days": "Days in the period.",
    "year_id": "The year this period is in.", "quarter_id": "The quarter this period is in.",
    "month_id": "The month this period is in.", "official_name": "Official name.", "kind": "Kind of location.",
    "island_code": "Code in the official island list.", "name_dv": "Name in Dhivehi.",
    "category": "Category in the island list (residential, tourism, industrial …).", "sector": "Sector.",
    "usage": "Use.", "agency": "Responsible agency.", "is_atoll_capital": "Whether it is the atoll's capital.",
    "latitude": "Latitude (decimal degrees).", "longitude": "Longitude (decimal degrees).",
    "area_ha": "Area in hectares.", "dimension_id": "Which breakdown (links to dim_dimension).",
    "is_total": "Whether the member is the total of its breakdown.", "parent_id": "Parent category.",
    "depth": "Level in the category tree.", "path": "Category path.", "url": "Web address.",
    "curated_key": "The website series (links to dim_series).", "source_key": "A source series it is built from.",
    "source_code": "The source series' code.", "position": "1 = member_id, 2 = member2_id.",
    "level": "Level of the member in the breakdown.",
    "period": "Period code (2025, 2025-Q2, 2025-06, 2025-06-30, 2021/22).", "atoll": "Atoll code ('' = none).",
    "island": "Island: island list code and name ('' = none).",
    "breakdown": "First breakdown as dimension=member ('' = none).", "breakdown2": "Second breakdown ('' = none).",
    "event_date": "The day this version was recorded: the sync, or 1 January of the Yearbook edition year.",
    "kind": "value = a version of the value; removed = the source no longer has it.",
    "vintage_kind": "sync (seen at a data sync), edition (a Yearbook edition), backfill (from the repository's "
                    "past commits).",
    "file": "The history file the event is stored in.",
}
# readable values: names instead of keys
READABLE = """
SELECT s.series_id, s.name AS series, d.code AS period, d.frequency, a.name AS atoll, i.name AS island,
       m1.name AS breakdown, m2.name AS breakdown2, f.value, s.unit,
       CASE WHEN f.flag IS NULL THEN 'published' ELSE 'projection' END AS status,
       e.year AS edition, v.start_date AS updated, s.source_id AS source
FROM fact_observation f JOIN dim_series s USING (series_key) JOIN dim_date d USING (date_id)
LEFT JOIN dim_atoll a ON a.atoll_id = f.atoll_id AND f.atoll_id <> 0
LEFT JOIN dim_island i ON i.island_id = f.island_id AND f.island_id <> 0
LEFT JOIN dim_member m1 ON m1.member_id = f.member_id AND f.member_id <> 0
LEFT JOIN dim_member m2 ON m2.member_id = f.member2_id AND f.member2_id <> 0
LEFT JOIN dim_date e ON e.date_id = f.edition_id LEFT JOIN dim_date v ON v.date_id = f.vintage_id
"""
# one file per series: the series' name, unit and source are in manifest.json and series.csv.gz, not on every row
SHORT = "period, frequency, atoll, island, breakdown, breakdown2, value, status"
ORDER = " ORDER BY s.series_id, d.start_date, d.frequency, atoll, island, breakdown, breakdown2"


def sha256(p):
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def gzip_file(src, dst):
    with src.open("rb") as fi, open(dst, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=9,
                                                                       mtime=0) as fo:
        shutil.copyfileobj(fi, fo)
    src.unlink()


def export(db_path, out):
    db = duckdb.connect(str(db_path), read_only=True)
    if out.exists():
        shutil.rmtree(out)
    for d in ("parquet", "csv/website", "csv/source", "csv/series"):
        (out / d).mkdir(parents=True, exist_ok=True)
    files = []

    def add(path, what, rows=None, columns=None, **extra):
        files.append(dict(path=path.relative_to(out).as_posix(), what=what, rows=rows, columns=columns, **extra))

    def cols_of(sql):
        return [c[0] for c in db.execute(f"SELECT * FROM ({sql}) LIMIT 0").description]

    tables = [t for (t,) in db.execute("SELECT table_name FROM information_schema.tables WHERE table_type = "
                                       "'BASE TABLE' ORDER BY 1").fetchall()]
    for t in tables:
        p = out / "parquet" / f"{t}.parquet"
        db.execute(f"COPY {t} TO '{p}' (FORMAT parquet, COMPRESSION zstd)")
        add(p, TABLES.get(t, t), db.execute(f"SELECT count(*) FROM {t}").fetchone()[0], cols_of(f"FROM {t}"),
            table=t)

    series_sql = """
        SELECT s.series_id, s.tier, s.source_id AS source, s.theme, s.name, s.full_name, s.unit, s.unit_rule,
               s.frequency, s.frequencies, s.aggregation, s.aggregate_ok, a.code AS first_period,
               b.code AS last_period, s.n_published, s.on_website, s.folded_into, s.status, s.original_source,
               s.source_ref
        FROM dim_series s LEFT JOIN dim_date a ON a.date_id = s.first_date_id
        LEFT JOIN dim_date b ON b.date_id = s.last_date_id ORDER BY s.tier, s.series_id"""
    p = out / "csv" / "series.csv"
    db.execute(f"COPY ({series_sql}) TO '{p}' (HEADER)")
    gzip_file(p, p.with_suffix(".csv.gz"))
    add(p.with_suffix(".csv.gz"), "Every series: website and source", db.execute(
        "SELECT count(*) FROM dim_series").fetchone()[0], cols_of(series_sql))

    themes = db.execute("""SELECT DISTINCT s.tier, coalesce(t.code, 'OTHER'), coalesce(t.name, 'Other')
                           FROM dim_series s LEFT JOIN dim_theme t USING (theme_id) ORDER BY 1, 2""").fetchall()
    for tier, code, name in themes:
        theme = "s.theme_id IS NULL" if code == "OTHER" else \
            f"s.theme_id = (SELECT theme_id FROM dim_theme WHERE code = '{code}')"
        where = f" WHERE s.tier = '{tier}' AND {theme}"
        n = db.execute(f"SELECT count(*) FROM ({READABLE}{where})").fetchone()[0]
        if not n:
            continue
        sub = "website" if tier == "curated" else "source"
        p = out / "csv" / sub / f"{code}.csv"
        db.execute(f"COPY ({READABLE}{where}{ORDER}) TO '{p}' (HEADER)")
        gzip_file(p, p.with_suffix(".csv.gz"))
        add(p.with_suffix(".csv.gz"), f"{'Website' if tier == 'curated' else 'Source'} series values: {name}", n,
            cols_of(READABLE), theme=name, tier=tier)

    for sid, name, n in db.execute("""SELECT s.series_id, s.name, count(*) FROM fact_observation
                                      JOIN dim_series s USING (series_key) WHERE s.tier = 'curated'
                                      GROUP BY 1, 2 ORDER BY 1""").fetchall():
        p = out / "csv" / "series" / f"{sid}.csv"
        one = f"SELECT {SHORT} FROM ({READABLE} WHERE s.series_id = '{sid}'{ORDER})"
        db.execute(f"COPY ({one}) TO '{p}' (HEADER)")
        add(p, name, n, cols_of(one), series_id=sid)

    views = [sql for (sql,) in db.execute(
        "SELECT sql FROM duckdb_views() WHERE NOT internal ORDER BY view_name = 'check_aggregated', "
        "view_name = 'fact_history_keyed', view_name").fetchall()]
    macros = db.execute("SELECT function_name, parameters, macro_definition FROM duckdb_functions() WHERE "
                        "function_type = 'table_macro' AND function_name IN ('series_values', 'values_as_of') "
                        "ORDER BY 1").fetchall()
    view_names = [v for (v,) in db.execute("SELECT view_name FROM duckdb_views() WHERE NOT internal").fetchall()]
    sources = db.execute("SELECT source_id, name, url FROM dim_source ORDER BY 1").fetchall()
    db.close()

    load = [f"-- statistics.mv data warehouse, built {date.today()}",
            "-- In DuckDB:  SET VARIABLE base = 'https://<this site>/warehouse';  .read load.sql",
            "-- (base can also be a local folder holding the parquet/ folder)",
            "-- Then e.g.:  SELECT * FROM series_values('TOU.19.04.001', 'Q');",
            "INSTALL httpfs; LOAD httpfs;"]
    load += [f"CREATE OR REPLACE VIEW {t} AS SELECT * FROM read_parquet(getvariable('base') || '/parquet/{t}.parquet');"
             for t in tables]
    load += [v.strip().rstrip(";").replace("CREATE VIEW", "CREATE OR REPLACE VIEW", 1) + ";" for v in views]
    for fname, params, body in macros:
        load.append(f"CREATE OR REPLACE MACRO {fname}({', '.join(params)}) AS TABLE {body};")
    p = out / "load.sql"
    p.write_text("\n".join(load) + "\n", encoding="utf-8")
    add(p, "DuckDB: views over the Parquet files, the aggregation view and the series_values() macro")

    for src, name, what in ((ROOT / "docs" / "warehouse-schema.svg", "schema.svg", "Diagram of the tables and keys"),
                            (CORE / "qa_report.md", "qa_report.md", "Quality checks: the full report"),
                            (CORE / "qa.json", "qa.json", "Quality checks, as data")):
        if src.exists():
            shutil.copy(src, out / name)
            add(out / name, what)

    for f in files:
        p = out / f["path"]
        f["bytes"] = p.stat().st_size
        f["sha256"] = sha256(p)
    big = [f["path"] for f in files if f["bytes"] >= LIMIT]
    if big:
        sys.exit(f"export: files at or over 25 MiB: {big}")
    qa = json.loads((CORE / "qa.json").read_text(encoding="utf-8")) if (CORE / "qa.json").exists() else None
    manifest = dict(
        built=str(date.today()),
        credit=[dict(source=s, name=n, url=u, terms=TERMS.get(s)) for s, n, u in sources],
        note="statistics.mv is independent and not endorsed by the Maldives Monetary Authority or the Maldives "
             "Bureau of Statistics. Credit the source named in each row when you use the data.",
        tables={t: TABLES.get(t, "") for t in tables}, columns=COLUMNS, views=sorted(view_names), files=files)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "index.html").write_text(page(manifest, qa), encoding="utf-8")
    total = sum(f["bytes"] for f in files)
    print(f"export: {len(files)} files, {total / 1048576:.1f} MB in {out}")
    return manifest


def size(b):
    return f"{b / 1048576:.1f} MB" if b >= 1048576 else f"{max(1, round(b / 1024))} KB"


def page(m, qa):
    e = html.escape

    def rows(fs, label=lambda f: f["path"]):
        out = []
        for f in fs:
            n = "" if f["rows"] is None else f"{f['rows']:,}"
            out.append(f'<tr><td><a href="{e(f["path"])}" download>{e(label(f))}</a></td><td>{e(f["what"])}</td>'
                       f'<td class="n">{n}</td><td class="n">{size(f["bytes"])}</td></tr>')
        return "".join(out)

    head = "<tr><th>File</th><th>What it holds</th><th class='n'>Rows</th><th class='n'>Size</th></tr>"
    fs = m["files"]
    pq = [f for f in fs if f["path"].startswith("parquet/")]
    web = [f for f in fs if f["path"].startswith("csv/website/")]
    src = [f for f in fs if f["path"].startswith("csv/source/")]
    one = [f for f in fs if f["path"].startswith("csv/series/")]
    cat = [f for f in fs if f["path"] == "csv/series.csv.gz"]
    other = [f for f in fs if "/" not in f["path"]]
    dictionary = "".join(
        f'<details><summary><b>{e(f["table"])}</b>: {e(m["tables"].get(f["table"], ""))}</summary><table>'
        + "".join(f'<tr><td><code>{e(c)}</code></td><td>{e(m["columns"].get(c, ""))}</td></tr>' for c in f["columns"])
        + "</table></details>" for f in pq)
    credit = "".join(f'<li><a href="{e(s["url"])}">{e(s["name"])}</a>'
                     + (f' (<a href="{e(s["terms"])}">terms of use</a>)' if s.get("terms") else "") + "</li>"
                     for s in m["credit"] if s["source"] != "curated")
    qa_html = ""
    if qa:
        found = [r for r in qa["results"] if r["found"] and r["kind"] == "data"]
        qa_html = (f"<p>{qa['checks']} checks on {e(qa['run'])}; integrity errors: {qa['integrity_errors']}. "
                   "These data checks found something a person should look at (leads, not proof of errors):</p>"
                   "<div class='scroll'><table><tr><th>Check</th><th class='n'>Found</th><th>What it means</th></tr>"
                   + "".join(f"<tr><td>{e(r['id'])}</td><td class='n'>{r['found']:,}</td><td>{e(r['what'])}</td></tr>"
                             for r in found)
                   + "</table></div><p><a href='qa_report.md'>Full report with examples</a> · "
                     "<a href='qa.json'>as data</a></p>")
    n_source = sum(f["rows"] or 0 for f in src)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Data downloads · statistics.mv</title>
<style>
:root{{color-scheme:light dark;--bg:light-dark(#fff,#08161e);--ink:light-dark(#0c2533,#e8f4f5);
--mute:light-dark(#4f6470,#9db3bb);--line:light-dark(#d9e3e6,#1f3742);--sand:light-dark(#f3f7f7,#0e2129);
--lagoon:light-dark(#19c2b4,#0f5f5c);--lagoon-ink:light-dark(#05302d,#e3fbf8)}}
*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif}}
header{{background:var(--lagoon);color:var(--lagoon-ink);padding:32px 0}}
header .w{{max-width:1240px;margin:0 auto;padding:0 max(5vw,16px)}}
main{{padding:8px max(5vw,16px) 48px;max-width:1240px;margin:0 auto}}
h1,h2,h3{{font-family:Sora,Inter,sans-serif;line-height:1.1}}
h1{{margin:8px 0 12px;font-size:clamp(30px,5vw,46px)}}h2{{margin-top:40px;font-size:26px}}
p{{max-width:75ch}}a{{color:inherit}}header a{{font-weight:600}}
table{{border-collapse:collapse;width:100%;margin:8px 0 16px;font-size:14px}}
th,td{{text-align:left;padding:6px 10px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{color:var(--mute);font-weight:600}}.n{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
.scroll{{overflow-x:auto}}details{{border:1px solid var(--line);border-radius:8px;padding:8px 12px;margin:8px 0}}
summary{{cursor:pointer}}pre{{background:var(--sand);padding:14px;border-radius:8px;overflow-x:auto;font-size:13px}}
code{{font-size:13px}}.schema{{width:100%;border:1px solid var(--line);border-radius:8px;background:#fff}}
.mute{{color:var(--mute);font-size:14px}}
</style></head><body>
<header><div class="w"><a href="/">← statistics.mv</a><h1>Data downloads</h1>
<p>All {len(one):,} website series and the {n_source:,} values of the source series behind them, as Parquet and CSV
files. Built {e(m["built"])}. <a href="manifest.json">manifest.json</a> lists every file with its size and checksum.</p>
</div></header>
<main>
<h2>Start here</h2>
<p><b>In Excel:</b> take one website series from <a href="#one">One file per website series</a>, or a whole theme
from <a href="#csv">Values by theme</a> (.csv.gz files are compressed: most systems open them directly, or unzip
first). <b>In DuckDB, R or Python:</b> use the <a href="#parquet">Parquet tables</a>, or query them where they are.</p>
<p>Values are as published. Website series are checked and joined across editions. Source series are as each source
publishes them, so read the <a href="#qa">quality checks</a> before relying on them. Credit the source named in each
row:</p><ul>{credit}</ul>
<p class="mute">{e(m["note"])}</p>

<h2>Query without downloading</h2>
<p>With <a href="https://duckdb.org">DuckDB</a> (version 1.1 or later):</p>
<pre>SET VARIABLE base = '<span class="base">https://statistics.mv/warehouse</span>';
.read <span class="base">https://statistics.mv/warehouse</span>/load.sql
-- a website series by quarter: published values, plus sums of months where no quarter is published
SELECT * FROM series_values('TOU.19.04.001', 'Q');
-- every value of one series
SELECT d.code, f.value FROM fact_observation f JOIN dim_series s USING (series_key) JOIN dim_date d USING (date_id)
WHERE s.series_id = 'PRI.18.002' ORDER BY d.start_date;
-- a series as it was published on a given day, and every version of one figure
SELECT * FROM values_as_of('TOU.24.003', DATE '2027-01-01');
SELECT * FROM fact_history WHERE series_id = 'NAC.07.001' AND period = '2019' ORDER BY valid_from;</pre>
<p class="mute">If your client cannot <code>.read</code> a web address, download load.sql and read it from disk:
the tables are still read from this site.</p>

<h2 id="parquet">Parquet tables</h2><div class="scroll"><table>{head}{rows(pq)}</table></div>
<h2>Data dictionary</h2>{dictionary}
<p><img class="schema" src="schema.svg" alt="Diagram of the warehouse tables and the keys that link them"></p>

<h2>Series list</h2><div class="scroll"><table>{head}{rows(cat)}</table></div>
<h2 id="csv">Values by theme</h2>
<p>Names instead of keys: series ID and name, period, frequency, atoll, island, breakdown, value, unit, status
(published or projection), the Yearbook edition, the date the source last updated it, and the source.</p>
<h3>Website series</h3><div class="scroll"><table>{head}{rows(web, lambda f: f["theme"])}</table></div>
<h3>Source series</h3><div class="scroll"><table>{head}{rows(src, lambda f: f["theme"])}</table></div>
<h2 id="one">One file per website series</h2>
<details><summary>{len(one):,} files</summary><div class="scroll"><table>{head}
{rows(one, lambda f: f["series_id"])}</table></div></details>

<h2 id="qa">Quality checks</h2>{qa_html}
<h2>Other files</h2><div class="scroll"><table>{head}{rows(other)}</table></div>
</main>
<script>
const base = location.origin + location.pathname.replace(/\\/(index\\.html)?$/, '');
if (location.protocol.startsWith('http')) document.querySelectorAll('.base').forEach(s => s.textContent = base);
</script>
</body></html>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", type=Path, default=CORE / "warehouse.duckdb")
    ap.add_argument("--out", type=Path, default=ROOT / "dist" / "warehouse")
    a = ap.parse_args()
    export(a.db, a.out)


if __name__ == "__main__":
    main()

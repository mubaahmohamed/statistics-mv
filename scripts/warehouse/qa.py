#!/usr/bin/env python3
"""
Warehouse quality checks (QA): reads the core warehouse and reports what looks wrong, without changing anything.

Two kinds of check:
    integrity  keys, links, the calendar, places: each should find 0 rows. build.py's hard checks stop the build
               on the most basic ones; these run again here, with more, so the QA report stands on its own.
    data       values and descriptions that look wrong or need a person to look: missing units, series that are
               all zero, values that jump a hundredfold, placeholders in monthly series, stale series, aggregates
               that do not match the published figure. A finding is a lead, not proof of an error.

Output (in build/warehouse/core; not stored in git):
    qa.json        every check: id, kind, severity, what it means, rows found, up to 15 examples
    qa_report.md   the same, to read

Usage:  python3 scripts/warehouse/qa.py [--db build/warehouse/core/warehouse.duckdb]
        build.py runs it after each build. It exits 1 only if an integrity check finds rows.
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from warehouse.schema_diagram import FK, PK  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent.parent
CORE = ROOT / "build" / "warehouse" / "core"
EXAMPLES = 15
# (id, kind, severity, what it means, SQL returning one row per finding; the first columns are shown as examples)
CHECKS = [
    # ---- integrity ---------------------------------------------------------------------------------------------
    ("calendar-gaps", "integrity", "error", "A year, quarter or month row without all its days, or with a wrong "
     "day count or parent link.", """
        SELECT p.code, p.frequency, p.days, sum(d.days) AS days_below FROM dim_date p
        JOIN dim_date d ON d.frequency = 'D' AND d.start_date BETWEEN p.start_date AND p.end_date
        WHERE p.frequency IN ('A', 'Q', 'M') GROUP BY ALL
        HAVING sum(d.days) <> p.days OR p.days <> p.end_date - p.start_date + 1
        UNION ALL
        SELECT d.code, d.frequency, d.days, NULL FROM dim_date d LEFT JOIN dim_date y ON y.date_id = d.year_id
        WHERE d.frequency IN ('Q', 'M', 'D') AND (y.date_id IS NULL OR y.year <> d.year)"""),
    ("editions-not-years", "integrity", "error", "An edition that is not a year row, or a vintage that is not a day "
     "row, of the calendar.", """
        SELECT f.series_key, d.code, d.frequency, 'edition' FROM fact_observation f JOIN dim_date d
          ON d.date_id = f.edition_id WHERE d.frequency <> 'A'
        UNION ALL
        SELECT f.series_key, d.code, d.frequency, 'vintage' FROM fact_observation f JOIN dim_date d
          ON d.date_id = f.vintage_id WHERE d.frequency <> 'D'"""),
    ("bad-values", "integrity", "error", "A value that is missing, not a number or infinite.", """
        SELECT series_key, date_id, value FROM fact_observation WHERE value IS NULL OR isnan(value) OR isinf(value)"""),
    ("published-in-future", "integrity", "error", "A value marked published (no 'p' flag) for a period that has "
     "not ended yet.", """
        SELECT s.series_id, d.code, f.value FROM fact_observation f JOIN dim_date d USING (date_id)
        JOIN dim_series s USING (series_key) WHERE f.flag IS NULL AND d.end_date > current_date"""),
    ("island-atoll-mismatch", "integrity", "error", "A value whose island is in a different atoll from the one "
     "it is stored with.", """
        SELECT DISTINCT f.series_key, f.island_id, i.name, f.atoll_id, i.atoll_id FROM fact_observation f
        JOIN dim_island i USING (island_id) WHERE f.island_id <> 0 AND f.atoll_id <> 0 AND f.atoll_id <> i.atoll_id"""),
    ("atoll-capitals", "integrity", "error", "An atoll with no capital, or with more than one, in the island list.",
     """SELECT a.code, a.name, count(i.island_id) FILTER (WHERE i.is_atoll_capital) AS capitals FROM dim_atoll a
        LEFT JOIN dim_island i USING (atoll_id) WHERE a.kind = 'atoll' GROUP BY ALL
        HAVING count(i.island_id) FILTER (WHERE i.is_atoll_capital) <> 1"""),
    ("folded-into-vs-lineage", "integrity", "error", "A source series whose folded_into does not list exactly "
     "the curated series that lineage says it feeds.", """
        WITH l AS (SELECT b.source_key, string_agg(c.series_id, ',' ORDER BY c.series_id) ids FROM bridge_lineage b
                   JOIN dim_series c ON c.series_key = b.curated_key GROUP BY 1)
        SELECT s.series_id, s.folded_into, l.ids FROM dim_series s LEFT JOIN l ON l.source_key = s.series_key
        WHERE s.tier = 'source' AND s.folded_into IS DISTINCT FROM l.ids"""),
    ("curated-without-lineage", "integrity", "error", "A website series with no source series behind it.", """
        SELECT series_id, name FROM dim_series c WHERE tier = 'curated'
          AND NOT EXISTS (SELECT 1 FROM bridge_lineage b WHERE b.curated_key = c.series_key)"""),
    ("first-last-date", "integrity", "warning", "A series whose first or last date in dim_series is not the "
     "first or last of its own values at its main frequency.", """
        WITH f AS (SELECT series_key, min(d.start_date) lo, max(d.end_date) hi FROM fact_observation
                   JOIN dim_date d USING (date_id) JOIN dim_series s USING (series_key)
                   WHERE d.frequency = s.frequency OR (d.frequency = 'F' AND s.frequency = 'A') GROUP BY 1)
        SELECT s.series_id, a.code AS first_date, b.code AS last_date, f.lo AS first_value_starts,
               f.hi AS last_value_ends FROM dim_series s JOIN f USING (series_key)
        LEFT JOIN dim_date a ON a.date_id = s.first_date_id LEFT JOIN dim_date b ON b.date_id = s.last_date_id
        WHERE a.start_date IS DISTINCT FROM f.lo OR b.end_date IS DISTINCT FROM f.hi"""),
    # ---- data --------------------------------------------------------------------------------------------------
    ("unit-missing", "data", "warning", "A series with no unit: the source gives none and none could be read from "
     "its table title or row label (see units.py). Counted by source.", """
        SELECT source_id, count(*) AS series, any_value(full_name) AS example FROM dim_series
        WHERE unit IS NULL GROUP BY 1 ORDER BY 2 DESC"""),
    ("unit-spellings", "data", "warning", "Units that differ only in capitals, spaces or a final s: one unit "
     "spelled two ways.", """
        SELECT lower(regexp_replace(trim(unit), '(s|\\s)+$', '')) AS key, string_agg(DISTINCT unit, ' | ') AS spellings,
               count(*) AS series FROM dim_series WHERE unit IS NOT NULL GROUP BY 1 HAVING count(DISTINCT unit) > 1"""),
    ("all-zero", "data", "warning", "A series whose values are all zero: often a blank table cell read as 0. "
     "on_website = it feeds a website series.", """
        SELECT s.series_id, s.source_id, s.on_website OR s.folded_into IS NOT NULL AS on_website, count(*) n,
               s.full_name FROM fact_observation f JOIN dim_series s USING (series_key)
        GROUP BY ALL HAVING max(abs(f.value)) = 0 ORDER BY on_website DESC, n DESC"""),
    ("placeholders", "data", "warning", "A monthly or quarterly series of large numbers with some values of 0 or 1: "
     "probably missing months stored as a number.", """
        WITH v AS (SELECT f.series_key, f.atoll_id, f.island_id, f.member_id, f.member2_id, f.value
                   FROM fact_observation f JOIN dim_date d USING (date_id) WHERE d.frequency IN ('M', 'Q'))
        SELECT s.series_id, count(*) FILTER (WHERE value IN (0, 1)) AS zero_or_one, count(*) AS n,
               median(value) AS median, s.full_name FROM v JOIN dim_series s USING (series_key)
        GROUP BY ALL HAVING median(value) >= 100 AND count(*) FILTER (WHERE value IN (0, 1)) > 0
        ORDER BY any_value(s.tier), zero_or_one DESC"""),
    ("hundredfold-jumps", "data", "warning", "A website series whose value moves a hundredfold or more from one "
     "period to the next: a change of unit or scale, or a typo (or a real shock, like 2020 tourism).", """
        WITH v AS (SELECT f.series_key, d.frequency, f.atoll_id, f.island_id, f.member_id, f.member2_id, d.code,
                          f.value, lag(f.value) OVER (PARTITION BY f.series_key, d.frequency, f.atoll_id, f.island_id,
                          f.member_id, f.member2_id ORDER BY d.start_date) AS prev
                   FROM fact_observation f JOIN dim_date d USING (date_id) JOIN dim_series s USING (series_key)
                   WHERE s.tier = 'curated' AND f.flag IS NULL)
        SELECT s.series_id, count(*) AS jumps, arg_max(v.code, greatest(abs(v.value / v.prev), abs(v.prev / v.value)))
               AS biggest_at, arg_max(v.prev, greatest(abs(v.value / v.prev), abs(v.prev / v.value))) AS before,
               arg_max(v.value, greatest(abs(v.value / v.prev), abs(v.prev / v.value))) AS after, s.name
        FROM v JOIN dim_series s USING (series_key)
        WHERE v.prev <> 0 AND v.value <> 0 AND abs(v.prev) >= 1 AND abs(v.value) >= 1
          AND greatest(abs(v.value / v.prev), abs(v.prev / v.value)) >= 100 GROUP BY ALL ORDER BY jumps DESC"""),
    ("tiny-values", "data", "warning", "A yearly website series of counts whose value is under 1% of "
     "its median: a figure in hundreds or a part-total among full totals.", """
        WITH v AS (SELECT f.series_key, f.member_id, f.member2_id, f.atoll_id, f.island_id, d.code, f.value,
                          median(f.value) OVER (PARTITION BY f.series_key, f.member_id, f.member2_id, f.atoll_id,
                                                f.island_id) AS med
                   FROM fact_observation f JOIN dim_date d USING (date_id) JOIN dim_series s USING (series_key)
                   WHERE s.tier = 'curated' AND d.frequency = 'A' AND s.unit NOT IN ('Percent', 'Index')
                     AND s.aggregation IN ('sum', 'last'))
        SELECT s.series_id, v.code, v.value, v.med, s.name FROM v JOIN dim_series s USING (series_key)
        WHERE v.med >= 1000 AND v.value > 0 AND v.value < v.med / 100 ORDER BY 1, 2"""),
    ("repeated-years", "data", "info", "A yearly website series with the same non-round value in two different "
     "years: possibly a figure copied into the wrong year.", """
        SELECT s.series_id, string_agg(d.code, ', ' ORDER BY d.code) AS years, f.value, s.name
        FROM fact_observation f JOIN dim_date d USING (date_id) JOIN dim_series s USING (series_key)
        WHERE s.tier = 'curated' AND d.frequency = 'A' AND abs(f.value) >= 1000 AND f.value <> round(f.value, -3)
        GROUP BY s.series_id, f.atoll_id, f.island_id, f.member_id, f.member2_id, f.value, s.name
        HAVING count(*) > 1 ORDER BY 1"""),
    ("no-values", "data", "warning", "A series with no published values (some have projections only).", """
        SELECT s.series_id, s.source_id, count(f.value) AS projections, s.full_name FROM dim_series s
        LEFT JOIN fact_observation f USING (series_key) GROUP BY ALL
        HAVING count(f.value) FILTER (WHERE f.flag IS NULL) = 0 ORDER BY 2, 1"""),
    ("stale-active", "data", "info", "A yearly series marked active whose last value is more than two years old. "
     "Most Yearbook rows belong to tables that were later redrawn; the website series are the ones to look at.",
     """SELECT s.tier, s.source_id, count(*) AS series, any_value(s.series_id) AS example FROM dim_series s
        JOIN dim_date d ON d.date_id = s.last_date_id
        WHERE s.status = 'active' AND s.frequency = 'A' AND d.year < year(current_date) - 2 GROUP BY 1, 2
        ORDER BY 1, 3 DESC"""),
    ("stray-whitespace", "data", "info", "A series name with spaces at either end or doubled inside.", """
        SELECT series_id, '"' || name || '"' FROM dim_series
        WHERE name <> trim(name) OR name LIKE '%  %' OR full_name <> trim(full_name)"""),
    ("aggregates-disagree", "data", "warning", "A series whose aggregates from months or quarters disagree with the "
     "published total for some periods (series switched off entirely are listed in build's report).", """
        SELECT s.series_id, c.method, count(*) AS compared, count(*) FILTER (WHERE NOT c.matches) AS differ, s.name
        FROM check_aggregated c JOIN dim_series s USING (series_key) GROUP BY ALL
        HAVING count(*) FILTER (WHERE NOT c.matches) > 0 ORDER BY any_value(s.tier), differ DESC"""),
    ("negative-growth-or-share", "data", "info", "Negative percentages in series that are summed, averaged or "
     "taken at the end of the period (growth rates, which are not aggregated, are left out).", """
        SELECT s.series_id, s.aggregation, count(*) AS negative, min(f.value), s.full_name
        FROM fact_observation f JOIN dim_series s USING (series_key)
        WHERE s.unit = 'Percent' AND f.value < 0 AND s.aggregation IN ('sum', 'average', 'last') GROUP BY ALL
        ORDER BY 3 DESC"""),
    ("extreme-percent", "data", "info", "A series in percent with a value over 1,000%: a change from a tiny base, "
     "or a row that is not in percent under a '% share' heading.", """
        SELECT s.series_id, count(*) AS over_1000, max(abs(f.value)) AS largest, s.unit_rule, s.full_name
        FROM fact_observation f JOIN dim_series s USING (series_key) WHERE s.unit = 'Percent' AND abs(f.value) > 1000
        GROUP BY ALL ORDER BY largest DESC"""),
    ("years-as-values", "data", "warning", "A series whose values are all years (1950-2035), mostly the year of their "
     "own period: a table's header row read as data.", """
        SELECT s.series_id, count(*) AS n, min(f.value), max(f.value), s.full_name
        FROM fact_observation f JOIN dim_series s USING (series_key) JOIN dim_date d USING (date_id) GROUP BY ALL
        HAVING count(*) >= 2 AND bool_and(f.value = round(f.value) AND f.value BETWEEN 1950 AND 2035)
           AND avg(CASE WHEN f.value = d.year THEN 1 ELSE 0 END) >= 0.5 ORDER BY any_value(s.tier), n DESC"""),
    ("history-behind", "data", "warning", "Values whose current version in the revision history differs from the "
     "warehouse: history.py has not run since the data changed (it runs after each sync).", """
        WITH c AS (SELECT series_key, date_id, atoll_id, island_id, member_id, member2_id, value, flag
                   FROM fact_history_keyed WHERE valid_to IS NULL)
        SELECT count(*) FILTER (WHERE c.series_key IS NULL) AS not_in_history,
               count(*) FILTER (WHERE f.series_key IS NULL) AS not_in_facts,
               count(*) FILTER (WHERE c.value IS DISTINCT FROM f.value AND c.series_key IS NOT NULL
                                AND f.series_key IS NOT NULL) AS different
        FROM c FULL JOIN fact_observation f USING (series_key, date_id, atoll_id, island_id, member_id, member2_id)
        HAVING (SELECT count(*) FROM history_event) > 0 AND (count(*) FILTER (WHERE c.series_key IS NULL) > 0
            OR count(*) FILTER (WHERE f.series_key IS NULL) > 0
            OR count(*) FILTER (WHERE c.value IS DISTINCT FROM f.value) > 0)"""),
    ("large-revisions", "data", "info", "Values revised by more than 10% (and by more than 1) between two "
     "versions: from a later Yearbook edition, or a source's update.", """
        WITH v AS (SELECT series_id, period, atoll, island, breakdown, breakdown2, valid_from, value,
                          lag(value) OVER (PARTITION BY series_id, period, atoll, island, breakdown, breakdown2
                                           ORDER BY valid_from) AS before FROM fact_history)
        SELECT v.series_id, count(*) AS revisions, arg_max(v.period, abs(v.value - v.before)) AS largest_at,
               arg_max(v.before, abs(v.value - v.before)) AS before, arg_max(v.value, abs(v.value - v.before)) AS after,
               s.tier, s.name FROM v JOIN dim_series s USING (series_id)
        WHERE v.before IS NOT NULL AND abs(v.value - v.before) > 1
          AND abs(v.value - v.before) > 0.1 * greatest(abs(v.before), abs(v.value))
        GROUP BY ALL ORDER BY s.tier, revisions DESC"""),
    ("revised-website-series", "data", "info", "Website series with a value that has changed since it was first "
     "recorded in the history.", """
        SELECT h.series_id, count(*) - count(DISTINCT (period, atoll, island, breakdown, breakdown2)) AS revisions,
               max(valid_from) AS latest, s.name
        FROM fact_history h JOIN dim_series s USING (series_id) WHERE s.tier = 'curated' GROUP BY ALL
        HAVING count(*) > count(DISTINCT (period, atoll, island, breakdown, breakdown2)) ORDER BY 2 DESC"""),
    ("website-islands-not-residential", "data", "info", "An island with website figures that the official island "
     "list does not class as residential (it may have been resettled or reclassed since 2021).", """
        SELECT DISTINCT i.island_code, a.code, i.name, i.category FROM fact_observation f
        JOIN dim_island i USING (island_id) JOIN dim_atoll a ON a.atoll_id = i.atoll_id JOIN dim_series s USING (series_key)
        WHERE s.tier = 'curated' AND i.kind = 'island' AND coalesce(i.category, '') <> 'residential'"""),
]


def key_checks(db):
    """Primary keys unique, and every key column resolving, generated from the schema diagram's key maps."""
    tables = {t for (t,) in db.execute("SELECT table_name FROM information_schema.tables "
                                       "WHERE table_type = 'BASE TABLE'").fetchall()}
    cols = db.execute("SELECT table_name, column_name FROM information_schema.columns").fetchall()
    out = []
    for t, pk in PK.items():
        if t in tables:
            out.append((f"pk-{t}", "integrity", "error", f"{t}.{pk} repeats or is empty (dim_island repeats Malé's "
                        "code for its wards: by design, so the key is island_id, not the code).",
                        f"SELECT {pk}, count(*) FROM {t} GROUP BY 1 HAVING count(*) > 1 OR {pk} IS NULL"))
    for t, c in cols:
        target = FK.get(c)
        if t in tables and target and PK.get(t) != c and target in tables:
            zero = f" AND x.{c} <> 0" if c in ("atoll_id", "island_id", "member_id", "member2_id") else ""
            out.append((f"fk-{t}.{c}", "integrity", "error", f"{t}.{c} names a row that is not in {target} "
                        "(0 means 'none' for places and members).",
                        f"SELECT x.{c}, count(*) FROM {t} x WHERE x.{c} IS NOT NULL{zero} AND NOT EXISTS "
                        f"(SELECT 1 FROM {target} y WHERE y.{PK[target]} = x.{c}) GROUP BY 1"))
    return out


def run(db_path):
    db = duckdb.connect(str(db_path), read_only=True)
    results = []
    for cid, kind, severity, what, sql in key_checks(db) + CHECKS:
        cur = db.execute(f"SELECT * FROM ({sql})")
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        results.append(dict(id=cid, kind=kind, severity=severity, what=what, found=len(rows), columns=cols,
                            examples=[[v if isinstance(v, (int, float, str, bool)) or v is None else str(v)
                                       for v in r] for r in rows[:EXAMPLES]]))
    units = db.execute("""SELECT tier, source_id, count(*), count(unit) FROM dim_series GROUP BY ALL ORDER BY 1, 2
                       """).fetchall()
    db.close()
    errors = sum(r["found"] > 0 for r in results if r["kind"] == "integrity" and r["severity"] == "error")
    return dict(run=str(date.today()), database=str(db_path), checks=len(results), integrity_errors=errors,
                with_findings=sum(r["found"] > 0 for r in results),
                unit_coverage=[dict(tier=t, source=s, series=n, with_unit=w, share=round(w / n, 3))
                               for t, s, n, w in units],
                results=results)


def markdown(qa):
    def cell(v):
        s = "" if v is None else f"{v:,.6g}" if isinstance(v, float) else str(v)
        return s.replace("|", "\\|").replace("\n", " ")[:90]

    out = [f"# Warehouse QA, {qa['run']}", "",
           f"{qa['checks']} checks; {qa['with_findings']} found something; "
           f"integrity errors: {qa['integrity_errors']}.", "", "## Unit coverage", "",
           "| tier | source | series | with a unit | share |", "|---|---|---:|---:|---:|"]
    out += [f"| {u['tier']} | {u['source']} | {u['series']:,} | {u['with_unit']:,} | {u['share']:.0%} |"
            for u in qa["unit_coverage"]]
    out += ["", "## Summary", "", "| check | kind | severity | found |", "|---|---|---|---:|"]
    out += [f"| {r['id']} | {r['kind']} | {r['severity']} | {r['found']:,} |" for r in qa["results"]]
    for r in qa["results"]:
        if not r["found"]:
            continue
        out += ["", f"## {r['id']} ({r['severity']}, {r['found']:,} found)", "", r["what"], "",
                "| " + " | ".join(r["columns"]) + " |", "|" + "---|" * len(r["columns"])]
        out += ["| " + " | ".join(cell(v) for v in ex) + " |" for ex in r["examples"]]
        if r["found"] > len(r["examples"]):
            out.append(f"\n…and {r['found'] - len(r['examples']):,} more (all in qa.json's counts; "
                       "query the warehouse for the full list).")
    return "\n".join(out) + "\n"


def write(qa, out):
    (out / "qa.json").write_text(json.dumps(qa, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "qa_report.md").write_text(markdown(qa), encoding="utf-8")
    found = {r["id"]: r["found"] for r in qa["results"] if r["found"]}
    print(f"qa: {qa['checks']} checks, integrity errors {qa['integrity_errors']}; found {found}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", type=Path, default=CORE / "warehouse.duckdb")
    a = ap.parse_args()
    qa = run(a.db)
    write(qa, a.db.parent)
    sys.exit(1 if qa["integrity_errors"] else 0)


if __name__ == "__main__":
    main()

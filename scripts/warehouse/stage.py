#!/usr/bin/env python3
"""
Warehouse phase 1: staging. Reads every series file the three syncs save and turns them into one shape,
without merging or curating anything (see docs/data-warehouse-plan.md).

    public/data/series/*.json         MMA Statistics Database
    public/data/mbs/series/*.json     MBS Statistical Yearbook and Statistical Archive
    public/data/portal/series/*.json  MBS Data Explorer Portal
    public/data/manual/               entered by hand (import_data.py): series/*.json, and corrections.json applied
                                      to the files above as they are read

Output (in --out, default build/warehouse/staging; not stored in git):
    series.parquet        one row per source series: source, source_code, theme, title, label, unit (with unit_rule:
                          where it came from, see units.py), frequency…
    observations.parquet  one row per value: source_code, period, frequency of the period, value, edition, vintage
    rejects.parquet       values that could not be staged, with the reason
    revisions.parquet     figures earlier Yearbook editions printed differently (source_code, period, value, edition)
    staging.duckdb        the same three tables, for querying
    report.json           counts by source, reasons for rejects with examples, sizes

Usage:  python3 scripts/warehouse/stage.py [--data public/data] [--out build/warehouse/staging]
Needs:  pip install duckdb
"""
import argparse
import csv
import json
import math
import re
import sys
import tempfile
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from build_db import FREQ, MBS_CHAPTER, THEME_ID, mma_theme, norm_period, period_row  # noqa: E402
from manual_data import Overlay  # noqa: E402
from mbs_yearbook import is_year_echo  # noqa: E402
from warehouse.aggregation import classify, load_overrides  # noqa: E402
from warehouse.evidence import check_methods  # noqa: E402
from warehouse.units import canonical, infer_unit  # noqa: E402

HORIZON = 5            # years after today a value may be dated (budgets, short projections)
PROJECTION_HORIZON = 60
SERIES_COLS = ["source", "source_code", "source_ref", "theme", "title", "label", "path", "unit", "unit_rule",
               "frequency", "source_frequency", "discontinued", "latest_edition", "source_updated_at", "original_source",
               "file", "n_values", "n_rejected", "first_period", "last_period", "aggregation", "aggregation_rule"]
SERIES_TYPES = ["VARCHAR"] * 11 + ["BOOLEAN", "INTEGER", "VARCHAR", "VARCHAR", "VARCHAR", "INTEGER", "INTEGER",
                                   "VARCHAR", "VARCHAR", "VARCHAR", "VARCHAR"]
OBS_COLS = ["source_code", "period", "period_frequency", "year", "value", "edition", "vintage"]
OBS_TYPES = ["VARCHAR", "VARCHAR", "VARCHAR", "INTEGER", "DOUBLE", "INTEGER", "DATE"]
REJ_COLS = ["source_code", "period_raw", "value_raw", "reason"]
REV_COLS = ["source_code", "period", "value", "edition"]          # figures earlier Yearbook editions printed


def to_number(v):
    """value as published -> float; None if missing; ValueError if not a number."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    x = float(v)
    if math.isnan(x) or math.isinf(x):
        raise ValueError("not a finite number")
    return x


def mma(d):
    path = d.get("path") or [d.get("sector", ""), d.get("category", "")]
    freq = FREQ.get((d.get("frequency") or "").lower(), "?")
    return dict(source="mma", source_code=f"mma-{d['id']}", source_ref=str(d["id"]), theme=mma_theme(path),
                title=d.get("category"), label=d.get("name"), path=" › ".join(p for p in path if p),
                unit=d.get("unit"), frequency=freq, source_frequency=d.get("frequency"),
                discontinued=bool(d.get("discontinued")), latest_edition=None,
                source_updated_at=d.get("last_updated_at"), original_source=", ".join(d.get("source") or []),
                horizon=HORIZON, vintage=(d.get("last_updated_at") or "")[:10] or None,
                points=[(p.get("date"), norm_period(p.get("date"), freq), p.get("value"), None)
                        for p in d.get("data", [])])


def yearbook(d):
    tid = str(d.get("table", ""))
    try:
        ch, sub = int(tid.split(".")[0]), int(re.sub(r"\D", "", tid.split(".")[1]) or 0)
    except (ValueError, IndexError):
        ch, sub = 0, 0
    theme = "Higher Education" if ch == 7 and sub >= 24 else MBS_CHAPTER.get(ch)
    if d.get("theme") in THEME_ID:                       # Statistical Archive tables carry their theme
        theme = d["theme"]
    freq = {"annual": "A", "monthly": "M"}.get((d.get("frequency") or "").lower(), "?")
    ref = f"Archive {tid}" if d.get("archive") else tid
    return dict(source="mbs_yearbook", source_code=f"mbs-{d['id']}", source_ref=ref, theme=theme or "Unknown",
                title=d.get("title"), label=d.get("label"), path=None, unit=None, frequency=freq,
                source_frequency=d.get("frequency"), discontinued=False, latest_edition=d.get("latest_edition"),
                source_updated_at=None, original_source=d.get("table_source"), horizon=HORIZON, vintage=None,
                points=[(p.get("period"), str(p.get("period")), p.get("value"), p.get("edition"))
                        for p in d.get("data", [])],
                revisions=[(str(p.get("period")), p.get("value"), p.get("edition")) for p in d.get("revisions", [])])


def portal(d):
    theme = d.get("theme") if d.get("theme") in THEME_ID else "National Accounts"
    table = d.get("table") or ""
    return dict(source="mbs_portal", source_code=f"mbs-{d['id']}", source_ref=table, theme=theme,
                title=d.get("title") or table, label=d.get("label"), path=d.get("place"), unit=d.get("unit"),
                frequency=d.get("frequency") or "?", source_frequency=d.get("frequency"), discontinued=False,
                latest_edition=None, source_updated_at=None, original_source=d.get("source"),
                horizon=PROJECTION_HORIZON if "projection" in table.lower() else HORIZON, vintage=None,
                points=[(p.get("period"), str(p.get("period")), p.get("value"), None) for p in d.get("data", [])])


def manual(d):
    return dict(source="manual", source_code=f"man-{d['id']}", source_ref=d.get("reference") or "Entered by hand",
                theme=d["theme"], title=d.get("title") or d.get("table"), label=d.get("label"), path=d.get("place"),
                unit=d.get("unit"), frequency=d.get("frequency") or "?", source_frequency=d.get("frequency"),
                discontinued=False, latest_edition=None, source_updated_at=d.get("imported"),
                original_source=d.get("source"), horizon=HORIZON, vintage=d.get("imported"),
                points=[(p.get("period"), str(p.get("period")), p.get("value"), None) for p in d.get("data", [])])


SOURCES = [("mma", "series", mma), ("mbs_yearbook", "mbs/series", yearbook), ("mbs_portal", "portal/series", portal),
           ("manual", "manual/series", manual)]
CODE_PREFIX = {"mma": "mma-", "mbs_yearbook": "mbs-", "mbs_portal": "mbs-"}   # corrections are made by source code


def check_point(period, raw_value, seen, horizon, today):
    """-> (reason or None, value, period_row)"""
    row = period_row(period) if period else None
    try:
        value = to_number(raw_value)
    except (TypeError, ValueError):
        return "value is not a number", None, row
    if value is None:
        return "no value", None, row
    if row is None:
        return "unreadable period", value, row
    if not 1900 <= row[1] <= today.year + horizon:
        return "year out of range", value, row
    if period in seen:
        return ("period repeated, same value" if seen[period] == value else "period repeated, different value"), value, row
    return None, value, row


def stage(data, out):
    today = date.today()
    out.mkdir(parents=True, exist_ok=True)
    report = {"built": today.isoformat(), "sources": {}}
    overrides = load_overrides()
    overlay = Overlay(data)
    tmp = Path(tempfile.mkdtemp(prefix="stage-"))
    files = {n: (tmp / f"{n}.tsv").open("w", newline="", encoding="utf-8") for n in ("series", "obs", "rej", "rev")}
    w = {n: csv.writer(f, delimiter="\t", lineterminator="\n") for n, f in files.items()}

    for source, folder, parse in SOURCES:
        t0 = time.time()
        r = {"files": 0, "series": 0, "series_without_values": 0, "values": 0, "rejected": 0, "revisions": 0,
             "bad_files": [],
             "reasons": Counter(), "examples": defaultdict(list), "frequencies": Counter(), "themes": Counter(),
             "period_frequencies": Counter()}
        for f in sorted((data / folder).glob("*.json")):
            r["files"] += 1
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                if source in CODE_PREFIX:
                    overlay.patch(f"{CODE_PREFIX[source]}{d['id']}", d)
                s = parse(d)
                for k in ("title", "label", "path"):     # "Tourist bednights ", "Imports by  public sector"
                    if isinstance(s.get(k), str):
                        s[k] = re.sub(r"\s+", " ", s[k]).strip()
            except (ValueError, KeyError, TypeError) as e:
                r["bad_files"].append(f"{f.name}: {e}")
                continue
            seen, rej = {}, 0
            points = s.pop("points")
            echo = is_year_echo({p: v for _, p, v, _ in points if p and v not in (None, "")})
            for raw_period, period, raw_value, edition in points:
                reason, value, row = ("header row read as values (years)", None, None) if echo else \
                    check_point(period, raw_value, seen, s["horizon"], today)
                if reason:
                    rej += 1
                    r["reasons"][reason] += 1
                    if len(r["examples"][reason]) < 5:
                        r["examples"][reason].append(f"{s['source_code']} {raw_period!r} = {raw_value!r}")
                    w["rej"].writerow([s["source_code"], raw_period, raw_value, reason])
                    continue
                seen[period] = value
                r["period_frequencies"][row[0]] += 1
                w["obs"].writerow([s["source_code"], period, row[0], row[1], repr(value),
                                   "" if edition is None else edition, s["vintage"] or ""])
            s.pop("horizon"), s.pop("vintage")
            for period, raw_value, edition in s.pop("revisions", []):
                try:                                          # only for periods the series still has
                    value = to_number(raw_value)
                except (TypeError, ValueError):
                    continue
                if not echo and period in seen and value is not None and edition:
                    w["rev"].writerow([s["source_code"], period, repr(value), edition])
                    r["revisions"] += 1
            order = sorted(seen, key=lambda p: (period_row(p)[5] or p, p))
            freqs = Counter(period_row(p)[0] for p in seen)
            if source == "mbs_yearbook" and freqs.get("M", 0) > freqs.get(s["frequency"], 0):
                s["frequency"] = "M"                  # an "annual" table of monthly rows with a few year totals
            # methods come from the unit as published only; a unit read from a Yearbook title is not evidence enough
            method, rule = classify(s["source_code"], s["label"], s["title"], s["path"], s["unit"], overrides)
            if s["unit"]:
                s["unit"], s["unit_rule"] = canonical(s["unit"]), "source"
            else:
                s["unit"], s["unit_rule"] = infer_unit(s["title"], s["label"])
            s.update(file=f"{folder}/{f.name}", n_values=len(seen), n_rejected=rej,
                     first_period=order[0] if order else None, last_period=order[-1] if order else None,
                     aggregation=method, aggregation_rule=rule)
            w["series"].writerow(["" if s[c] is None else s[c] for c in SERIES_COLS])
            r["series"] += 1
            r["series_without_values"] += not seen
            r["values"] += len(seen)
            r["rejected"] += rej
            r["frequencies"][s["frequency"]] += 1
            r["themes"][s["theme"]] += 1
        r["seconds"] = round(time.time() - t0, 1)
        r["reasons"], r["examples"] = dict(r["reasons"].most_common()), dict(r["examples"])
        for k in ("frequencies", "themes", "period_frequencies"):
            r[k] = dict(r[k].most_common())
        report["sources"][source] = r
        print(f"{source}: {r['series']:,} series, {r['values']:,} values, {r['rejected']:,} rejected, "
              f"{len(r['bad_files'])} unreadable files ({r['seconds']}s)")
    report["manual_corrections"] = dict(overlay.applied, entries=len(overlay))
    for f in files.values():
        f.close()

    db_path = out / "staging.duckdb"
    db_path.unlink(missing_ok=True)
    db = duckdb.connect(str(db_path))
    tables = (("series", "series", SERIES_COLS, SERIES_TYPES), ("observations", "obs", OBS_COLS, OBS_TYPES),
              ("rejects", "rej", REJ_COLS, ["VARCHAR"] * 4),
              ("revisions", "rev", REV_COLS, ["VARCHAR", "VARCHAR", "DOUBLE", "INTEGER"]))
    for table, tsv, cols, types in tables:
        db.execute(f"CREATE TABLE {table} AS SELECT * FROM read_csv(?, delim='\t', header=false, quote='\"', "
                   f"escape='\"', columns={dict(zip(cols, types))!r}, nullstr='', auto_detect=false)",
                   [str(tmp / f"{tsv}.tsv")])
        db.execute(f"COPY {table} TO '{out / (table + '.parquet')}' (FORMAT parquet, COMPRESSION zstd)")
        (tmp / f"{tsv}.tsv").unlink()
    tmp.rmdir()

    totals = db.execute("SELECT (SELECT count(*) FROM series), (SELECT count(*) FROM observations), "
                        "(SELECT count(*) FROM rejects)").fetchone()
    dupes = db.execute("SELECT count(*) FROM (SELECT source_code, period FROM observations "
                       "GROUP BY ALL HAVING count(*) > 1)").fetchone()[0]
    dup_codes = db.execute("SELECT count(*) FROM (SELECT source_code FROM series GROUP BY 1 "
                           "HAVING count(*) > 1)").fetchone()[0]
    want = [sum(r[k] for r in report["sources"].values()) for k in ("series", "values", "rejected")]
    report["totals"] = dict(zip(["series", "values", "rejected"], totals))
    report["checks"] = {"counts_match_files": list(totals) == want, "duplicate_series_codes": dup_codes,
                        "duplicate_series_periods": dupes}
    report["by_theme"] = [dict(zip(["theme", "series", "values", "mma", "mbs_yearbook", "mbs_portal"], row))
                          for row in db.execute("""
        SELECT s.theme, count(DISTINCT s.source_code), count(o.period),
               count(DISTINCT s.source_code) FILTER (s.source = 'mma'),
               count(DISTINCT s.source_code) FILTER (s.source = 'mbs_yearbook'),
               count(DISTINCT s.source_code) FILTER (s.source = 'mbs_portal')
        FROM series s LEFT JOIN observations o USING (source_code) GROUP BY 1 ORDER BY 3 DESC""").fetchall()]
    report["aggregation"] = aggregation_report(db)
    report["aggregation"]["check_against_published"] = check_methods(db)
    db.close()
    report["sizes_mb"] = {p.name: round(p.stat().st_size / 1048576, 1) for p in sorted(out.iterdir())
                          if p.suffix in (".parquet", ".duckdb")}
    (out / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str) + "\n",
                                     encoding="utf-8")
    print(f"staged: {totals[0]:,} series, {totals[1]:,} values, {totals[2]:,} rejected; "
          f"checks {report['checks']}; sizes {report['sizes_mb']}")
    return 0 if report["checks"]["counts_match_files"] and not dupes and not dup_codes else 1


def aggregation_report(db):
    """How many series got each method, by source and by whether the series is more often than yearly."""
    rows = db.execute("""
        SELECT source, frequency <> 'A' AS sub_annual, aggregation, count(*) FROM series GROUP BY ALL ORDER BY ALL
    """).fetchall()
    out = {"methods": {}, "by_rule": dict(db.execute(
        "SELECT coalesce(aggregation_rule, '(none)'), count(*) FROM series GROUP BY 1 ORDER BY 2 DESC").fetchall())}
    for source, sub, method, n in rows:
        out["methods"].setdefault(source, {}).setdefault("more often than yearly" if sub else "yearly", {})[method] = n
    out["units"] = {src: {"with_unit": w, "without": n - w, "by_rule": dict(db.execute(
        "SELECT coalesce(split_part(unit_rule, ':', 1), '(none)'), count(*) FROM series WHERE source = ? "
        "GROUP BY 1 ORDER BY 2 DESC", [src]).fetchall())}
        for src, n, w in db.execute("SELECT source, count(*), count(unit) FROM series GROUP BY 1 ORDER BY 1").fetchall()}
    out["unknown_more_often_than_yearly"] = [dict(zip(("source_code", "frequency", "unit", "text"), r)) for r in
                                             db.execute("""
        SELECT source_code, frequency, unit, concat_ws(' › ', path, title, label) FROM series
        WHERE aggregation = 'unknown' AND frequency <> 'A' ORDER BY 1""").fetchall()]
    return out


def main():
    root = Path(__file__).resolve().parent.parent.parent
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=root / "public" / "data")
    ap.add_argument("--out", type=Path, default=root / "build" / "warehouse" / "staging")
    a = ap.parse_args()
    sys.exit(stage(a.data, a.out))


if __name__ == "__main__":
    main()

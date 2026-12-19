#!/usr/bin/env python3
"""
Import figures entered by hand from a CSV or Excel file (template: public/data/manual/template.xlsx or .csv).

One row per figure. Columns (names are not case-sensitive; only the ones a row needs must be filled):
    action     add (default) | correct | delete | revert
    series     the series to change: a website ID (NAC.01.003), a source ID (SRC.MMA.00012) or a source code
               (mma-123, mbs-…). Leave empty to make a new series from the columns below.
    period     2024 | 2024-Q1 | 2024-03 | 2024-03-15 (Q1 2024, 2024Q1, Mar 2024, an Excel date also work)
    value      the figure (1,234.5 and spaces are fine); not needed for delete and revert
    note       why: the publication, page and table the figure comes from
  only for a new series (the same theme, table, name, frequency and place = the same series):
    theme      one of the site's themes (see the Themes sheet of the template)
    table      the group it belongs under, e.g. "Tourist arrivals by nationality"
    name       the series name, e.g. "Germany"; use › to nest: "Male › Age 15-24"
    unit       e.g. Persons, Rufiyaa, Percent
    frequency  A (annual) | Q (quarterly) | M (monthly) | D (daily)
    source     who published the figures, e.g. "Ministry of Tourism, Tourism Yearbook 2025"
    place      optional: an atoll or city code (MV for the whole country, MLE for Malé City, …)

What each action does:
    add      a new series, or a period a source series doesn't have yet. When the source publishes that period
             later, its own figure is used.
    correct  replace a published figure (it stays corrected after every sync, until you revert it).
    delete   drop a published figure.
    revert   take back an earlier correct, add or delete of a source series (the source's figure shows again).
Figures of a new (hand-entered) series are changed in place: add and correct set the figure, delete removes it.

Nothing is saved if any row has an error; every error is listed with its row number.

Usage:
    python3 scripts/import_data.py FILE [--check]                   check, then save. FILE: .csv, .tsv, .xlsx, .json,
                                                                    a SQLite database (.db, .sqlite) or .parquet
    python3 scripts/import_data.py --inbox                          every file in public/data/manual/inbox/ (used by
                                                                    .github/workflows/import-data.yml)
    python3 scripts/import_data.py --template                       write the templates
"""
import argparse
import csv
import hashlib
import io
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_db import FREQ, THEME_ID, norm_period, period_row  # noqa: E402
from manual_data import Overlay, canon_period  # noqa: E402
from reference import ATOLLS  # noqa: E402
import releases  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "public" / "data"
MANUAL = DATA / "manual"
COLUMNS = ["action", "series", "period", "value", "note", "theme", "table", "name", "unit", "frequency", "source",
           "place"]
ALIASES = {"id": "series", "series id": "series", "series_id": "series", "date": "period", "year": "period",
           "figure": "value", "comment": "note", "group": "table", "label": "name", "series name": "name",
           "freq": "frequency", "atoll": "place"}
FREQ_WORDS = {"a": "A", "annual": "A", "yearly": "A", "year": "A", "q": "Q", "quarterly": "Q", "quarter": "Q",
              "m": "M", "monthly": "M", "month": "M", "d": "D", "daily": "D", "day": "D"}
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                      "dec"], 1)}
FREQ_NAME = {"A": "annual", "Q": "quarterly", "M": "monthly", "D": "daily", "F": "a fiscal year"}
PLACES = {code for code, *_ in ATOLLS}
EXAMPLES = [
    ["add", "", "2025", "2246", "Tourism Yearbook 2025, table 3.1", "Tourism", "Tourist arrivals by nationality",
     "Germany", "Persons", "A", "Ministry of Tourism, Tourism Yearbook 2025", "MV"],
    ["correct", "mma-10", "2024", "3.5e9", "MMA corrected this figure in its Quarterly Economic Bulletin", "", "", "",
     "", "", "", ""],
    ["revert", "mma-10", "2024", "", "MMA has published the corrected figure", "", "", "", "", "", "", ""]]


class Rejected(Exception):
    pass


# ----------------------------------------------------------------------------- reading files
IMPORTABLE = (".csv", ".tsv", ".txt", ".xlsx", ".xlsm", ".json", ".db", ".sqlite", ".sqlite3", ".parquet")


def named(names, rows, first=2):
    """column names + rows -> [(row number, {column: value})], with the aliases applied; empty rows dropped"""
    names = [ALIASES.get(str(c or "").strip().lower(), str(c or "").strip().lower()) for c in names]
    return [(n, dict(zip(names, row))) for n, row in enumerate(rows, first)
            if any(c not in (None, "") and str(c).strip() for c in row)]


def read_rows(path):
    """-> [(row number, {column: text or value})] from a CSV, the first sheet with a 'period' column, a JSON list of
    records, or the first table with a 'period' column of a SQLite database or a Parquet file (a table called "data"
    is read first). Row numbers count the header as row 1, as a spreadsheet shows them."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".json":
        try:
            doc = json.loads(path.read_bytes().decode("utf-8-sig"))
        except ValueError as e:
            raise Rejected(f"{path.name}: not valid JSON ({e})") from None
        recs = doc.get("data", doc.get("rows")) if isinstance(doc, dict) else doc
        if not isinstance(recs, list) or not all(isinstance(r, dict) for r in recs):
            raise Rejected(f"{path.name}: expected a list of records, e.g. [{{\"series\": ..., \"period\": ..., \"value\": ...}}]")
        cols = list(dict.fromkeys(k for r in recs for k in r))
        if "period" not in [ALIASES.get(c.lower(), c.lower()) for c in cols]:
            raise Rejected(f"{path.name}: the records need a 'period' field")
        return named(cols, [[r.get(c) for c in cols] for r in recs])
    if ext in (".db", ".sqlite", ".sqlite3", ".parquet"):
        if ext == ".parquet":
            try:
                import duckdb
            except ImportError:
                raise Rejected(f"{path.name}: reading Parquet needs duckdb (pip install duckdb)") from None
            con = duckdb.connect()
            cur = con.execute("SELECT * FROM read_parquet(?)", [str(path)])
            cols = [d[0] for d in cur.description]
            if "period" not in [ALIASES.get(c.lower(), c.lower()) for c in cols]:
                raise Rejected(f"{path.name}: the file needs a 'period' column")
            return named(cols, cur.fetchall())
        import sqlite3
        try:
            con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view') "
                                                "AND name NOT LIKE 'sqlite_%' ORDER BY name <> 'data', name")]
        except sqlite3.DatabaseError:
            raise Rejected(f"{path.name}: not a SQLite database") from None
        for t in tables:
            cur = con.execute(f'SELECT * FROM "{t.replace(chr(34), chr(34) * 2)}"')
            cols = [d[0] for d in cur.description]
            if "period" in [ALIASES.get(c.lower(), c.lower()) for c in cols]:
                return named(cols, cur.fetchall())
        raise Rejected(f"{path.name}: no table has a 'period' column (name the table \"data\")")
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        try:
            release = releases.rows(wb, path.name)       # a monthly release uploaded as published (MIEG, MIF)
        except ValueError as e:
            raise Rejected(f"{path.name}: {e}") from None
        if release is not None:
            if not release:
                raise Rejected(f"{path.name}: no figures found in the release")
            return release
        sheets = [wb["Data"]] if "Data" in wb.sheetnames else wb.worksheets
        for ws in sheets:
            rows = list(ws.iter_rows(values_only=True))
            for i, r in enumerate(rows[:20]):
                names = [ALIASES.get(str(c or "").strip().lower(), str(c or "").strip().lower()) for c in r]
                if "period" in names:
                    return [(n, dict(zip(names, row))) for n, row in enumerate(rows[i + 1:], i + 2)
                            if any(c not in (None, "") for c in row)]
        raise Rejected(f"{path.name}: no sheet has a 'period' column")
    if path.suffix.lower() in (".csv", ".txt", ".tsv"):
        text = path.read_bytes().decode("utf-8-sig", errors="replace")
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t") if text.strip() else csv.excel
        rows = list(csv.reader(io.StringIO(text), dialect))
        if not rows:
            raise Rejected(f"{path.name}: the file is empty")
        names = [ALIASES.get(c.strip().lower(), c.strip().lower()) for c in rows[0]]
        if "period" not in names:
            raise Rejected(f"{path.name}: the first row must name the columns, with one called 'period'")
        return [(n, dict(zip(names, row))) for n, row in enumerate(rows[1:], 2) if any(c.strip() for c in row)]
    raise Rejected(f"{path.name}: only .csv, .tsv, .xlsx, .json, SQLite (.db, .sqlite) and .parquet files can be imported")


def text(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def parse_value(v):
    t = re.sub(r"[\s,]", "", text(v))
    if not t:
        raise Rejected("value is empty")
    try:
        x = float(t)
    except ValueError:
        raise Rejected(f"value {text(v)!r} is not a number") from None
    if x != x or x in (float("inf"), float("-inf")):
        raise Rejected(f"value {text(v)!r} is not a number")
    return int(x) if x.is_integer() and abs(x) < 2 ** 53 else x


def parse_period(v, freq):
    """a period as typed (or an Excel date) -> period code, in the series' frequency when it is known."""
    if isinstance(v, (datetime, date)):
        d = v.date() if isinstance(v, datetime) else v
        if not freq:
            raise Rejected("a date was given: also fill in frequency, or type the period (2024, 2024-Q1, 2024-03)")
        return norm_period(d.isoformat(), freq) if freq != "D" else d.isoformat()
    t = text(v)
    t = re.sub(r"\s+", " ", t)
    code = canon_period(t)
    m = re.fullmatch(r"(?i)Q([1-4])[ -/]?(\d{4})", t)
    if m:
        code = f"{m.group(2)}-Q{m.group(1)}"
    m = re.fullmatch(r"(?i)([a-z]{3})[a-z]*\.?[ -](\d{4})", t)
    if m and m.group(1).lower() in MONTHS:
        code = f"{m.group(2)}-{MONTHS[m.group(1).lower()]:02d}"
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", t)
    if m:
        code = f"{m.group(1)}-{int(m.group(2)):02d}"
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        code = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
        if freq and freq != "D":
            code = norm_period(code, freq)
    row = period_row(code) if code else None
    if not row:
        raise Rejected(f"period {t!r} is not a period: write 2024, 2024-Q1, 2024-03 or 2024-03-15")
    if freq and row[0] != freq and not (freq == "A" and row[0] == "F"):
        raise Rejected(f"period {code} is {FREQ_NAME[row[0]]}, but the series is {FREQ_NAME[freq]}")
    if not 1900 <= row[1] <= date.today().year + 60:
        raise Rejected(f"period {code}: the year is out of range")
    return code


# ----------------------------------------------------------------------------- the series a row is about
class Catalogue:
    """every series a row can name: website IDs, source IDs and source codes, and where each one's file is."""

    def __init__(self, data=DATA):
        self.data = data
        reg = json.loads((data / "ids.json").read_text(encoding="utf-8")) if (data / "ids.json").exists() else {}
        self.by_id = {sid.upper(): code for sid, code, _ in reg.get("series", [])}
        own = data / "ids_source.json"
        if own.exists():
            self.by_id.update({sid.upper(): code for code, sid in json.loads(own.read_text(encoding="utf-8"))["series"].items()})
        self.docs = {}

    def code(self, ref):
        ref = text(ref)
        if re.fullmatch(r"(?i)(mma|mbs|man|cur)-.+", ref):
            return ref[:3].lower() + ref[3:]
        if ref.upper() in self.by_id:
            return self.by_id[ref.upper()]
        raise Rejected(f"series {ref!r} is not known: give a website ID (e.g. NAC.01.003), a source ID "
                       "(SRC.MMA.00012) or a source code (mma-123)")

    def file(self, code):
        kind, key = code.split("-", 1)
        if kind == "cur":
            raise Rejected(f"{code} is a combined series, built from several source series: correct the source "
                           "series it is made from (its page on the site lists them under Sources)")
        for folder in {"mma": ["series"], "mbs": ["mbs/series", "portal/series"], "man": ["manual/series"]}[kind]:
            f = self.data / folder / f"{key}.json"
            if f.exists():
                return f
        raise Rejected(f"{code}: no such series in the data files")

    def doc(self, code):
        if code not in self.docs:
            self.docs[code] = json.loads(self.file(code).read_text(encoding="utf-8"))
        return self.docs[code]

    @staticmethod
    def frequency(doc):
        if "date" in (doc.get("data") or [{}])[0]:
            return FREQ.get((doc.get("frequency") or "").lower(), "M")
        f = doc.get("frequency")
        if f in ("A", "Q", "M", "D"):
            return f
        if (f or "").lower() in FREQ_WORDS:
            return FREQ_WORDS[f.lower()]
        rows = [period_row(canon_period(p.get("period"))) for p in doc.get("data", [])]
        kinds = {r[0] for r in rows if r}
        return kinds.pop() if len(kinds) == 1 else None

    @staticmethod
    def published(doc, period):
        """the source's own figure for this period, or None."""
        for p in doc.get("data") or []:
            if Overlay.matches(p, period) and p.get("value") not in (None, ""):
                return p["value"]
        return None


def new_series_key(r):
    if not text(r.get("theme")):
        raise Rejected("a new series needs a theme (or give the series it belongs to in the series column)")
    theme = next((t for t in THEME_ID if t.lower() == text(r.get("theme")).lower()), None)
    if not theme:
        raise Rejected(f"theme {text(r.get('theme'))!r} is not one of the site's themes (see the Themes sheet)")
    freq = FREQ_WORDS.get(text(r.get("frequency")).lower())
    if not freq:
        raise Rejected("frequency must be A, Q, M or D (annual, quarterly, monthly, daily)")
    place = text(r.get("place")).upper() or None
    if place and place not in PLACES:
        raise Rejected(f"place {place!r} is not an atoll or city code (MV, MLE, HA, HDh, …)")
    name = re.sub(r"\s*(›|>)\s*", " › ", text(r.get("name")))
    for col in ("name", "unit", "source"):
        if not text(r.get(col)):
            raise Rejected(f"a new series needs a {col}")
    table = text(r.get("table")) or name.split(" › ")[0]
    return theme, table, name, freq, place


# ----------------------------------------------------------------------------- the import
def run(paths, check=False, data=DATA, today=None):
    """-> (report lines, errors). Saves nothing if there is any error, or when check is set."""
    today = (today or date.today()).isoformat()
    cat = Catalogue(data)
    corr_file = data / "manual" / "corrections.json"
    corrections = json.loads(corr_file.read_text(encoding="utf-8"))["corrections"] if corr_file.exists() else []
    corr = {(e["series"], e["period"]): e for e in corrections}
    new_docs, log, errors, seen = {}, [], [], {}
    counts = {"rows": 0, "new series": 0, "figures in new series": 0, "corrections": 0, "reverted": 0}

    for path in paths:
        try:
            rows = read_rows(path)
        except Rejected as e:
            errors.append(str(e))
            continue
        for n, r in rows:
            where = f"{Path(path).name} row {n}"
            try:
                action = text(r.get("action")).lower() or "add"
                release = action == "release"                 # from a monthly release (scripts/releases.py)
                if release:
                    action = "add"
                if action not in ("add", "correct", "delete", "revert"):
                    raise Rejected(f"action {action!r}: use add, correct, delete or revert")
                note = text(r.get("note"))
                if text(r.get("series")):
                    code = cat.code(r.get("series"))
                    doc = cat.doc(code) if code not in new_docs else new_docs[code]
                    period = parse_period(r.get("period"), cat.frequency(doc))
                else:
                    if action != "add":
                        raise Rejected(f"{action} needs the series (its ID or code) to {action}")
                    theme, table, name, freq, place = new_series_key(r)
                    key = hashlib.sha1("|".join([theme, table, name, freq, place or ""]).lower().encode()).hexdigest()[:10]
                    code = f"man-{key}"
                    period = parse_period(r.get("period"), freq)
                    if code not in new_docs:
                        try:
                            doc = cat.doc(code)                  # imported before: add to it
                        except Rejected:
                            doc = {"id": key, "theme": theme, "table": table, "title": table, "label": name,
                                   "unit": text(r.get("unit")), "frequency": freq, "place": place,
                                   "source": text(r.get("source")), "imported": today, "data": []}
                            counts["new series"] += 1
                        new_docs[code] = doc
                    doc = new_docs[code]
                if (code, period) in seen:
                    raise Rejected(f"{code} {period} is also on {seen[(code, period)]}")
                seen[(code, period)] = where
                value = None if action in ("delete", "revert") else parse_value(r.get("value"))

                if code.startswith("man-"):                   # a hand-entered series: change its file
                    if action == "revert":
                        raise Rejected("revert is for source series; to change a hand-entered figure use correct or delete")
                    doc = new_docs.setdefault(code, doc)
                    old = Catalogue.published(doc, period)
                    if release and old == value:
                        continue                              # unchanged since the last release
                    if release and old is not None:
                        action = "correct"                    # revised in this release
                    if action == "add" and old is not None and old != value:
                        raise Rejected(f"{code} {period} is already {old}: use correct to change it")
                    if action in ("correct", "delete") and old is None:
                        raise Rejected(f"{code} has no figure for {period} to {action}")
                    doc["data"] = [p for p in doc["data"] if canon_period(p["period"]) != period]
                    if action != "delete":
                        doc["data"].append({"period": period, "value": value})
                    doc["data"].sort(key=lambda p: (period_row(p["period"])[5] or p["period"], p["period"]))
                    doc["imported"] = today
                    counts["figures in new series"] += 1
                else:                                         # a source series: record a correction
                    old = Catalogue.published(doc, period)
                    if action == "revert":
                        if (code, period) not in corr:
                            raise Rejected(f"{code} {period} has no correction to revert")
                        del corr[(code, period)]
                        counts["reverted"] += 1
                    else:
                        if action == "add" and old is not None:
                            raise Rejected(f"{code} {period} is already published as {old}: use correct to change it")
                        if action in ("correct", "delete") and old is None:
                            raise Rejected(f"{code} has no published figure for {period} to {action} (use add)")
                        if not note:
                            raise Rejected(f"{action} on a source series needs a note: where the new figure comes from")
                        corr[(code, period)] = {"series": code, "period": period, "action": action, "value": value,
                                                "published": old, "note": note, "imported": today}
                        counts["corrections"] += 1
                log.append([today, Path(path).name, n, action, code, period, "" if old is None else old,
                            "" if value is None else value, note])
                counts["rows"] += 1
            except Rejected as e:
                errors.append(f"{where}: {e}")

    report = [f"{k}: {v}" for k, v in counts.items()]
    if errors or check:
        return report, errors

    (data / "manual" / "series").mkdir(parents=True, exist_ok=True)
    for code, doc in new_docs.items():
        f = data / "manual" / "series" / f"{doc['id']}.json"
        if doc["data"]:
            f.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        elif f.exists():
            f.unlink()                                       # every figure deleted
    entries = sorted(corr.values(), key=lambda e: (e["series"], period_row(e["period"])[5] or e["period"]))
    corr_file.write_text(json.dumps({"about": (
        "Figures of source series corrected, added or deleted by hand with scripts/import_data.py. Applied to the "
        "synced files every time the site and the warehouse are built (scripts/manual_data.py)."),
        "corrections": entries}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    log_file = data / "manual" / "imports.csv"
    new_log = not log_file.exists()
    with log_file.open("a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new_log:
            w.writerow(["imported", "file", "row", "action", "series", "period", "before", "after", "note"])
        w.writerows(log)
    return report, errors


# ----------------------------------------------------------------------------- templates
def write_templates(folder=MANUAL):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "template.csv").open("w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerow(COLUMNS)
    with (folder / "example.csv").open("w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows([COLUMNS] + EXAMPLES)
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data"
    ex = wb.create_sheet("Examples")                 # not imported: only the Data sheet is read
    for sheet, rows in ((ws, [COLUMNS]), (ex, [COLUMNS] + EXAMPLES)):
        for row in rows:
            sheet.append(row)
        for c in sheet[1]:
            c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor="DDEBF7")
        for col, width in zip("ABCDEFGHIJKL", [9, 16, 10, 12, 40, 18, 32, 20, 12, 10, 38, 7]):
            sheet.column_dimensions[col].width = width
        sheet.freeze_panes = "A2"
    for col, values in (("A", "add,correct,delete,revert"), ("J", "A,Q,M,D")):
        dv = DataValidation(type="list", formula1=f'"{values}"', allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{col}2:{col}5000")
    th = wb.create_sheet("Themes")
    th.append(["theme"])
    for t in THEME_ID:
        th.append([t])
    dv = DataValidation(type="list", formula1=f"Themes!$A$2:$A${len(THEME_ID) + 1}", allow_blank=True)
    ws.add_data_validation(dv)
    dv.add("F2:F5000")
    pl = wb.create_sheet("Places")
    pl.append(["place", "name"])
    for code, name, *_ in ATOLLS:
        pl.append([code, name])
    help_ = wb.create_sheet("How to")
    for line in __doc__.strip().splitlines()[:32]:
        help_.append([line])
    help_.column_dimensions["A"].width = 120
    wb.save(folder / "template.xlsx")


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("files", nargs="*", help=".csv, .tsv, .xlsx, .json, .db/.sqlite or .parquet files")
    ap.add_argument("--check", action="store_true", help="check only, save nothing")
    ap.add_argument("--inbox", action="store_true", help="import every file in public/data/manual/inbox/")
    ap.add_argument("--template", action="store_true", help="write public/data/manual/template.csv and .xlsx")
    a = ap.parse_args()
    if a.template:
        write_templates()
        print(f"templates written to {MANUAL.relative_to(ROOT)}/")
        return 0
    inbox = MANUAL / "inbox"
    files = [Path(f) for f in a.files]
    if a.inbox:
        files += sorted(f for f in inbox.glob("*") if f.suffix.lower() in IMPORTABLE and not f.name.endswith(".errors.txt"))
    if not files:
        print("nothing to import")
        return 0
    report, errors = run(files, check=a.check)
    for f in files if a.inbox and not a.check else []:
        err = inbox / f"{f.name}.errors.txt"
        if errors:
            own = [e for e in errors if e.startswith(f.name)]
            err.write_text("Nothing was imported. " + (
                "Fix these rows and upload the file again:\n\n" + "\n".join(own) if own else
                "This file is fine, but another file in the inbox has errors; it is imported with them once they "
                "are fixed.") + "\n", encoding="utf-8")
        else:
            done = MANUAL / "imported" / f"{date.today().isoformat()}-{f.name}"
            done.parent.mkdir(parents=True, exist_ok=True)
            f.replace(done)
            if err.exists():
                err.unlink()
    if a.inbox and not a.check:                       # error lists of files no longer in the inbox
        for err in inbox.glob("*.errors.txt"):
            if not (inbox / err.name[:-len(".errors.txt")]).exists():
                err.unlink()
    print("\n".join(report))
    if errors:
        print(f"\n{len(errors)} error(s); nothing was saved:\n  " + "\n  ".join(errors), file=sys.stderr)
        return 1
    print("checked, nothing saved" if a.check else "saved to public/data/manual/")
    return 0


if __name__ == "__main__":
    sys.exit(main())

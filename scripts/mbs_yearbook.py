#!/usr/bin/env python3
"""
Harvest every MBS Statistical Yearbook (2004-2026 and future editions) into one set of
time series for statistics.mv. Where editions overlap, the MOST RECENT edition's figure wins;
older editions only fill in years the newer ones no longer show.

What it does
  1. Crawls each yearbook edition page and finds every table's Excel file (.xlsx / .xls).
  2. Downloads them into a local cache (old editions are downloaded once and kept).
  3. Reads each sheet, finds the year axis (years across the top, or down the side), and
     turns every row/column into a series: table title + row label -> {year: value}.
  4. Merges the same series across editions (matched by table title and row label), keeping
     the newest edition's value for each year, and records which edition each value came from.
  5. Writes public/data/mbs/catalog.json, one JSON file per series, all_points.csv and a
     report.json listing tables that could not be read automatically.

Usage
  pip install openpyxl xlrd
  python3 scripts/mbs_yearbook.py                 # crawl, download new files, rebuild outputs
  python3 scripts/mbs_yearbook.py --offline       # rebuild from the cache only
  python3 scripts/mbs_yearbook.py --editions 2026 2025

Only the Python standard library plus openpyxl (xlsx) and xlrd (xls) are needed.
"""
import argparse
import csv
import hashlib
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

BASE = "https://statisticsmaldives.gov.mv"
EDITIONS = {
    2026: f"{BASE}/yearbook/2026/", 2025: f"{BASE}/yearbook/2025/", 2024: f"{BASE}/yearbook/2024/",
    2023: f"{BASE}/yearbook/2023/", 2022: f"{BASE}/yearbook/2022/", 2021: f"{BASE}/yearbook/2021/",
    2020: f"{BASE}/yearbook/2020/", 2019: f"{BASE}/yearbook/2019/", 2018: f"{BASE}/yearbook/2018/",
    2017: f"{BASE}/yearbook/2017/", 2016: f"{BASE}/yearbook/2016/",
    2015: f"{BASE}/yearbook2015/index.html", 2014: f"{BASE}/yearbook2014/yearbook.html",
    2013: f"{BASE}/yearbook2013/yearbook.html", 2012: f"{BASE}/yearbook2012/yearbook.html",
    2011: f"{BASE}/YearBook2011/yearbook.html", 2010: f"{BASE}/yearbook2010/yearbook.html",
    2009: f"{BASE}/yearbook2009/index.html", 2008: f"{BASE}/yearbook2008/index.html",
    2007: f"{BASE}/en/images/stories/publications/yearbooks/2007/",
    2006: f"{BASE}/publications_archive/yrb2006/intro.htm",
    2005: f"{BASE}/publications_archive/yearbook2005/intro.htm",
    2004: f"{BASE}/publications_archive/yrb2004/intro.htm",
}
INDEX_URL = f"{BASE}/yearbook/"
UA = "statistics.mv-yearbook-harvester/1.0 (+https://statistics.mv)"
TABLE_RE = re.compile(r"(?:^|/)(\d{1,2}\.\d{1,3}[a-z]?)\.(xlsx|xls)$", re.I)
PAGE_RE = re.compile(r"\.(html?|php)$|/$", re.I)
YEAR_RE = re.compile(r"^\s*((?:19[5-9]|20[0-4])\d)(?:\s*[/\-–]\s*(\d{2,4}))?\s*(?:[\*†‡a-zA-Z()\s]{0,8})?$")
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
MISSING = {"", "-", "–", "—", "..", "...", "n.a", "n.a.", "na", "n/a", "x", "*", "(*)", "nil"}
CURRENT_EDITIONS_TO_RECHECK = 2   # newest editions keep changing during the year; older ones are fixed


# ----------------------------------------------------------------------------- network
_last = 0.0
def fetch(url, binary=False, tries=3):
    global _last
    for attempt in range(1, tries + 1):
        wait = 0.6 - (time.monotonic() - _last)          # be polite: ~1-2 requests per second
        if wait > 0:
            time.sleep(wait)
        _last = time.monotonic()
        try:
            req = urllib.request.Request(urllib.parse.quote(url, safe=":/?&=%#+@,;~"), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
                return data if binary else data.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(3 * attempt)
        except Exception:
            time.sleep(3 * attempt)
    return None


# ----------------------------------------------------------------------------- crawling
class LinkText(HTMLParser):
    """Collects links in page order together with the nearest text before each link."""
    def __init__(self):
        super().__init__()
        self.items, self._text, self._href, self._link_text = [], [], None, []
    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._link_text = []
        if tag in ("tr", "li", "p", "h1", "h2", "h3", "h4", "div"):
            self._text.append("\n")
    def handle_endtag(self, tag):
        if tag == "a" and self._href:
            before = " ".join("".join(self._text).split("\n")[-3:]).strip()
            self.items.append((self._href, " ".join(self._link_text).strip(), before))
            self._href = None
    def handle_data(self, d):
        (self._link_text if self._href else self._text).append(d)


def find_tables(edition, url, max_pages=40):
    """Return {table_id: {"url":..., "title":...}} for one edition (follows section sub-pages)."""
    root = url.rsplit("/", 1)[0] + "/" if not url.endswith("/") else url
    seen, queue, tables = set(), [url], {}
    while queue and len(seen) < max_pages:
        page = queue.pop(0)
        if page in seen:
            continue
        seen.add(page)
        body = fetch(page)
        if not body:
            continue
        p = LinkText()
        p.feed(body)
        for href, text, before in p.items:
            full = urllib.parse.urljoin(page, html.unescape(href))
            m = TABLE_RE.search(urllib.parse.urlparse(full).path)
            if m:
                tid, ext = m.group(1), m.group(2).lower()
                title = re.sub(r"\s+", " ", before).strip(" -|:")
                prev = tables.get(tid)
                if not prev or (ext == "xlsx" and prev["url"].endswith(".xls")):
                    tables[tid] = {"url": full, "page_title": title[-160:]}
            elif full.startswith(root) and PAGE_RE.search(urllib.parse.urlparse(full).path) and full not in seen:
                if not any(x in full.lower() for x in ("#", "wp-json", "feed", "login", "?")):
                    queue.append(full)
    return tables


# ----------------------------------------------------------------------------- reading workbooks
def read_grids(path):
    """Yield (sheet_name, grid) with merged cells filled, values as python objects."""
    if path.suffix.lower() == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True, read_only=False)
        for ws in wb.worksheets:
            if ws.sheet_state != "visible":
                continue
            grid = [[c for c in row] for row in ws.iter_rows(values_only=True)]
            for rng in ws.merged_cells.ranges:
                v = ws.cell(rng.min_row, rng.min_col).value
                for r in range(rng.min_row - 1, min(rng.max_row, len(grid))):
                    for c in range(rng.min_col - 1, rng.max_col):
                        if c < len(grid[r]) and grid[r][c] is None:
                            grid[r][c] = v
            yield ws.title, grid
    else:
        import xlrd
        wb = xlrd.open_workbook(path, formatting_info=False)
        for sh in wb.sheets():
            grid = [[sh.cell_value(r, c) if sh.cell_value(r, c) != "" else None for c in range(sh.ncols)] for r in range(sh.nrows)]
            yield sh.name, grid


def as_year(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return str(int(v)) if float(v).is_integer() and 1950 <= v <= 2049 else None
    if isinstance(v, str):
        m = YEAR_RE.match(v.replace(" ", " "))
        if m:
            y, y2 = m.group(1), m.group(2)
            return f"{y}/{y2[-2:]}" if y2 else y
    return None


def as_num(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v).strip().replace(",", "").replace(" ", "").rstrip("*†‡r p").strip()
    if t.lower() in MISSING:
        return None
    if re.fullmatch(r"\(?-?\d+(\.\d+)?\)?", t):
        neg = t.startswith("(") and t.endswith(")")
        x = float(t.strip("()"))
        return -x if neg else x
    return None


def text(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return re.sub(r"\s+", " ", str(v)).strip()


def table_title(grid, fallback):
    for row in grid[:6]:
        for v in row:
            t = text(v)
            if len(t) > 12 and not as_num(t):
                return re.sub(r"^\s*table\s*\d{1,2}\.\d{1,3}[a-z]?\s*[:.\-–]?\s*", "", t, flags=re.I)
    return fallback


def extract(grid):
    """Turn one sheet into [(label, {period: value})]. Handles years across or years down."""
    grid = [list(r) for r in grid if r is not None]
    if not grid:
        return []
    width = max(len(r) for r in grid)
    grid = [r + [None] * (width - len(r)) for r in grid]
    # candidate header rows (years across) and header columns (years down)
    rows = [(i, [j for j, v in enumerate(r) if as_year(v)]) for i, r in enumerate(grid)]
    rows = [(i, js) for i, js in rows if len(js) >= 3]
    cols = [(j, [i for i in range(len(grid)) if as_year(grid[i][j])]) for j in range(width)]
    cols = [(j, is_) for j, is_ in cols if len(is_) >= 3]
    best_row = max((len(js) for _, js in rows), default=0)
    best_col = max((len(is_) for _, is_ in cols), default=0)
    out = []
    if best_row >= best_col and rows:
        # years across: each header row starts a block that runs until the next header row
        for k, (hi, ycols) in enumerate(rows):
            end = rows[k + 1][0] if k + 1 < len(rows) else len(grid)
            first = min(ycols)
            block = text(grid[hi - 1][0]) if hi > 0 and not any(as_num(v) for v in grid[hi - 1]) and len(rows) > 1 else ""
            parent = ""
            for i in range(hi + 1, end):
                r = grid[i]
                label = " ".join(t for t in (text(v) for v in r[:first]) if t and not as_num(t))
                vals = {as_year(grid[hi][j]): as_num(r[j]) for j in ycols}
                vals = {p: x for p, x in vals.items() if x is not None}
                if not label:
                    continue
                if not vals:                       # a heading row: becomes the parent of the rows below
                    parent = label
                    continue
                full = " › ".join(x for x in (block, parent if parent != label else "", label) if x)
                out.append((full, vals))
    elif cols:
        # years down: each other numeric column is a series, labelled by the header cells above
        yc, yrows = max(cols, key=lambda c: len(c[1]))
        top = min(yrows)
        for j in range(width):
            if j == yc:
                continue
            vals = {as_year(grid[i][yc]): as_num(grid[i][j]) for i in yrows}
            vals = {p: x for p, x in vals.items() if x is not None}
            if len(vals) < 2:
                continue
            head = [text(grid[i][j]) for i in range(max(0, top - 3), top)]
            label = " › ".join(dict.fromkeys(h for h in head if h and not as_num(h))) or f"Column {j + 1}"
            out.append((label, vals))
    return out


# ----------------------------------------------------------------------------- merging
def norm(s):
    s = s.lower()
    s = re.sub(r"\b(19|20)\d{2}\s*[-–/to ]+\s*(19|20)?\d{2}\b", " ", s)   # drop year ranges in titles
    s = re.sub(r"\b(19|20)\d{2}\b", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def build(cache, out_dir, report):
    files = sorted(cache.glob("*/*.xls*"))
    meta = json.loads((cache / "meta.json").read_text()) if (cache / "meta.json").exists() else {}
    merged = {}                                    # key -> series record
    for f in files:
        edition, tid = int(f.parent.name), f.stem
        info = meta.get(str(edition), {}).get(tid, {})
        try:
            sheets = list(read_grids(f))
        except Exception as e:
            report["failed"].append({"edition": edition, "table": tid, "reason": f"unreadable: {e.__class__.__name__}"})
            continue
        got = 0
        for sheet, grid in sheets:
            title = table_title(grid, info.get("page_title") or f"Table {tid}")
            for label, vals in extract(grid):
                key = norm(title) + "|" + norm(label)
                rec = merged.setdefault(key, {"title": title, "label": label, "table": tid, "edition": edition,
                                              "chapter": tid.split(".")[0], "points": {}})
                if edition >= rec["edition"]:          # newest edition names the series
                    rec.update(title=title, label=label, table=tid, edition=edition, chapter=tid.split(".")[0])
                for p, v in vals.items():
                    old = rec["points"].get(p)
                    if old is None or edition > old[1]:
                        rec["points"][p] = (v, edition)
                got += 1
        if not got:
            report["failed"].append({"edition": edition, "table": tid, "reason": "no year axis found (cross-section or monthly layout)"})
        else:
            report["parsed"] += 1

    series_dir = out_dir / "series"
    series_dir.mkdir(parents=True, exist_ok=True)
    catalog, rows = [], []
    for key, rec in merged.items():
        if len(rec["points"]) < 2:
            continue
        sid = hashlib.sha1(key.encode()).hexdigest()[:10]
        pts = sorted(rec["points"].items())
        doc = {"id": sid, "title": rec["title"], "label": rec["label"], "table": rec["table"],
               "chapter": rec["chapter"], "latest_edition": rec["edition"],
               "source": f"Maldives Bureau of Statistics, Statistical Yearbook (table {rec['table']}, {rec['edition']} edition and earlier editions)",
               "data": [{"period": p, "value": v, "edition": e} for p, (v, e) in pts]}
        path = series_dir / f"{sid}.json"
        new = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
        if not path.exists() or path.read_text(encoding="utf-8") != new:
            path.write_text(new, encoding="utf-8")
            report["changed"] += 1
        catalog.append({k: doc[k] for k in ("id", "title", "label", "table", "chapter", "latest_edition")}
                       | {"first": pts[0][0], "last": pts[-1][0], "n": len(pts),
                          "editions": sorted({e for _, (_, e) in pts})})
        rows += [(sid, rec["table"], rec["title"], rec["label"], p, v, e) for p, (v, e) in pts]
    catalog.sort(key=lambda c: (int(c["chapter"]) if c["chapter"].isdigit() else 99, c["table"], c["label"]))
    (out_dir / "catalog.json").write_text(json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                                      "series": catalog}, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(out_dir / "all_points.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["series_id", "table", "title", "label", "period", "value", "edition"])
        w.writerows(rows)
    report["series"] = len(catalog)
    return catalog


# ----------------------------------------------------------------------------- main
def main():
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", type=Path, default=here.parent / ".cache" / "yearbook")
    ap.add_argument("--out", type=Path, default=here.parent / "public" / "data" / "mbs")
    ap.add_argument("--editions", type=int, nargs="*", help="only these editions (default: all)")
    ap.add_argument("--offline", action="store_true", help="don't download, rebuild from cache")
    args = ap.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    meta_path = args.cache / "meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    report = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "editions": {}, "parsed": 0, "changed": 0, "failed": []}

    if not args.offline:
        # pick up editions added after this script was written (e.g. 2027)
        idx = fetch(INDEX_URL) or ""
        for y in set(int(m) for m in re.findall(r"/yearbook/(20\d{2})/?", idx)):
            EDITIONS.setdefault(y, f"{BASE}/yearbook/{y}/")
        newest = sorted(EDITIONS, reverse=True)[:CURRENT_EDITIONS_TO_RECHECK]
        for ed in sorted(args.editions or EDITIONS, reverse=True):
            known = meta.get(str(ed), {})
            if known and ed not in newest:
                report["editions"][ed] = {"tables": len(known), "note": "cached (older edition, not rechecked)"}
                continue
            print(f"Edition {ed}: crawling {EDITIONS[ed]}")
            tables = find_tables(ed, EDITIONS[ed])
            new = 0
            for tid, t in sorted(tables.items()):
                ext = t["url"].rsplit(".", 1)[-1].lower()
                dest = args.cache / str(ed) / f"{tid}.{ext}"
                if dest.exists() and known.get(tid, {}).get("url") == t["url"]:
                    continue                                  # same file as last time
                data = fetch(t["url"], binary=True)
                if data and data[:2] in (b"PK", b"\xd0\xcf"):  # real xlsx / xls, not an error page
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    for old in dest.parent.glob(f"{tid}.xls*"):
                        old.unlink()
                    dest.write_bytes(data)
                    new += 1
                else:
                    report["failed"].append({"edition": ed, "table": tid, "reason": "download failed or not a spreadsheet"})
            meta[str(ed)] = tables
            report["editions"][ed] = {"tables": len(tables), "downloaded": new}
            print(f"  {len(tables)} tables found, {new} new or changed files")
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1))

    build(args.cache, args.out, report)
    (args.out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Done: {report['series']} series from {report['parsed']} tables; "
          f"{len(report['failed'])} tables need attention (see report.json); {report['changed']} series files changed.")
    gh = __import__("os").environ.get("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a") as fh:
            fh.write(f"changed={'true' if report['changed'] else 'false'}\n")


if __name__ == "__main__":
    main()

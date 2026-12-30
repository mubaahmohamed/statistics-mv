#!/usr/bin/env python3
"""
Harvest every MBS Statistical Yearbook edition (2004 onwards) into one set of time series for
statistics.mv. Where editions overlap, the MOST RECENT edition's figure wins; older editions
fill in years that newer ones no longer show. Every value records the edition it came from.

What it reads
  - 2016+ editions (WordPress): the Excel (.xlsx/.xls) file of every table, including tables
    listed on category sub-pages (2017, 2018).
  - 2004-2015 editions: Excel files where offered, otherwise the table web pages (.htm, often
    "Excel saved as web page", including multi-sheet framesets).
  - The Statistical Archive (yearbook/statisticalarchive/): long-run tables, e.g. climate from 1975,
    census population from 1911, tourism from 1972. It uses the older chapter numbers, so each table is
    mapped to today's theme, and archive series merge with the matching Yearbook series. For years
    shown in both, a newer Yearbook edition wins; within the same edition the archive wins.

How tables become series
  - Years across the top, or years down the side            -> one series per row / column
  - Months across or down, with years on the other axis     -> monthly series (YYYY-MM)
  - Single-year tables (e.g. by atoll, year only in title)  -> one point per edition; merged across
                                                               editions these become time series
  - Text in Dhivehi fonts or Thaana script is set aside so English titles and labels are used,
    and series match across editions. Footnotes ("Source:", "Note:") are not read as data; the "Source:" line is kept as the series' source.

Usage
  pip install openpyxl xlrd
  python3 scripts/mbs_yearbook.py                       # crawl, download new files, rebuild
  python3 scripts/mbs_yearbook.py --offline             # rebuild from the cache only
  python3 scripts/mbs_yearbook.py --editions 2026 2012
  python3 scripts/mbs_yearbook.py --samples debug/yearbook-samples 3   # keep a few raw files
"""
import argparse
import csv
import hashlib
import html
import json
import os
import random
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

CRAWLER_VERSION = 2          # bump to force every edition to be crawled again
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
ARCHIVE_URL = f"{BASE}/yearbook/statisticalarchive/"
ARCHIVE = "archive"                       # cache folder and meta key for the archive
# archive chapter -> (theme, chapter number in today's Yearbook, used to merge with Yearbook series)
ARCHIVE_CHAPTERS = {
    1: ("Geography", 1), 2: ("Environment", 2), 3: ("Population", 3), 4: ("Housing & Public Infrastructure", 4),
    5: ("Health", 6), 6: ("Education", 7), 7: ("Law & Order", 8), 8: ("Fisheries & Agriculture", 9),
    9: ("Tourism", 10), 10: ("Transport & Communication", 11), 11: ("Electricity & Water", 12),
    12: ("Public Finance", 13), 13: ("Public Finance", 13), 14: ("Foreign Trade & Balance of Payments", 15),
    15: ("Foreign Trade & Balance of Payments", 15), 16: ("Prices", 17), 18: ("Money & Banking", 14),
    20: ("National Accounts", 16), 21: ("Higher Education", 7), 22: ("Pension & Social Protection", 18),
    23: ("Pension & Social Protection", 18), 24: ("Human Rights", 19), 25: ("Political Parties & Elections", 20)}
THEME_WORDS = [(r"employ|occupation|labour|expatriate|workers?\b|economically active", "Employment", 5),
               (r"pension|retirement|social protection|beneficiar", "Pension & Social Protection", 18),
               (r"election|political part|candidate|voter", "Political Parties & Elections", 20),
               (r"tourist|resort|bed.?nights?", "Tourism", 10), (r"\bfish|catch|agricultur|crop", "Fisheries & Agriculture", 9),
               (r"electric|water|fuel", "Electricity & Water", 12), (r"gdp|gross domestic|deflator", "National Accounts", 16),
               (r"consumer price|\bcpi\b|inflation", "Prices", 17), (r"interest rate|bank|monetary|insurance", "Money & Banking", 14),
               (r"import|export|balance of payment", "Foreign Trade & Balance of Payments", 15),
               (r"revenue|expenditure|government finance|debt|grant", "Public Finance", 13),
               (r"student|school|teacher|enrol", "Education", 7), (r"patient|hospital|medical|immuni|disease", "Health", 6),
               (r"court|sentenc|crime|case", "Law & Order", 8), (r"vessel|aircraft|passenger|cargo|telephone|internet", "Transport & Communication", 11),
               (r"rainfall|temperature|sunshine|humidity|wind", "Geography", 1), (r"population|birth|death|marriage|divorce|census", "Population", 3)]


def archive_theme(tid, title):
    """Theme and merge-chapter for an archive table: by chapter number, corrected by title words
    (the archive reuses 3.x for both population and government employees)."""
    t = (title or "").lower()
    ch = int(tid.split(".")[0]) if tid and tid.split(".")[0].isdigit() else 0
    base = ARCHIVE_CHAPTERS.get(ch)
    for pat, theme, ych in THEME_WORDS:
        if re.search(pat, t):
            if not base or theme in ("Employment", "Pension & Social Protection") or base[0] in ("Population", "Pension & Social Protection"):
                return theme, ych
            break
    return base or ("Population", 3)
UA = "statistics.mv-yearbook-harvester/2.0 (+https://statistics.mv)"
CURRENT_EDITIONS_TO_RECHECK = 2

TID_RE = re.compile(r"(?<![\d])(\d{1,2})\s*(?:\.|\s-)\s*(\d{1,3})([a-z])?(?![\d])", re.I)
SKIP_EXT = re.compile(r"\.(pdf|jpe?g|png|gif|svg|zip|docx?|pptx?|css|js|ico|xml|mp4)$", re.I)
TABLE_EXT = {"xlsx": 3, "xls": 2, "htm": 1, "html": 1}          # preference when a table has several files
YEAR_RE = re.compile(r"^\s*((?:19[0-9]|20[0-4])\d)(?:\s*[/\-–]\s*(\d{2,4}))?\s*(?:\(?[a-zA-Z*†‡]{0,3}\)?\s*\*?)?$")
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
MISSING = {"", "-", "–", "—", "..", "...", "n.a", "n.a.", "na", "n/a", "x", "*", "(*)", "nil", "…"}
FOOTNOTE_RE = re.compile(r"^\s*(source|sources|note|notes|footnote|\*|\(\d\)|\d\)|figures? (in|are)|data (for|are|is)|"
                         r"p\s*[:=-]|r\s*[:=-]|provisional|revised|preliminary\b.*:|excludes?|includes?\b.*:)", re.I)
DV_FONTS = ("faruma", "waheed", "faseyha", "randhoo", "bismi", "thaana", "reethi", "samee", "iyyu", "eamaan",
            "dhivehi", "mv boli", "a_", "mv ", "utheemu", "kamal", "fehi")
THAANA = re.compile(r"[ހ-޿]")


# ----------------------------------------------------------------------------- helpers
def is_dv_font(name):
    n = (name or "").strip().lower()
    return bool(n) and any(n.startswith(f) if f in ("a_", "mv ") else f in n for f in DV_FONTS)


def looks_legacy_dv(s):
    """Dhivehi typed in a legacy Latin-mapped font shows up as gibberish like 'egcnirevurutwf'."""
    toks = [t for t in re.findall(r"[A-Za-z]{4,}", s)]
    if not toks:
        return False
    def weird(t):
        return bool(re.search(r"[a-z][A-Z]", t)) or t.count("w") + t.count("W") >= 2 or \
            bool(re.search(r"(wq|qw|^cn|^cf|^cm|^cS|^cw|uw|wu)", t))
    return sum(weird(t) for t in toks) / len(toks) >= 0.4


def is_english(s):
    s = s or ""
    return bool(re.search(r"[A-Za-z]{3,}", s)) and not THAANA.search(s) and not looks_legacy_dv(s)


def text(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return re.sub(r"\s+", " ", str(v).replace(" ", " ")).strip()


def as_year(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return str(int(v)) if float(v).is_integer() and 1900 <= v <= 2049 else None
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
    t = str(v).strip().replace(",", "").replace(" ", "").replace(" ", "")
    t = t.rstrip("*†‡").rstrip("rpRP").rstrip("%").strip()
    if t.lower() in MISSING:
        return None
    if re.fullmatch(r"\(?-?\d+(\.\d+)?\)?", t):
        neg = t.startswith("(") and t.endswith(")")
        x = float(t.strip("()"))
        return -x if neg else x
    return None


def month_of(v):
    t = text(v).lower().strip(" .*")
    if 3 <= len(t) <= 10 and t[:3] in MONTHS and re.fullmatch(r"[a-z]+", t):
        return MONTHS.index(t[:3]) + 1
    return None


def yval(y):
    return int(y[:4])


def good_axis(years):
    """Years along a header must be distinct and in order (up or down) with modest gaps."""
    if len(years) < 3 or len(set(years)) != len(years):
        return False
    v = [yval(y) for y in years]
    inc = all(b > a for a, b in zip(v, v[1:]))
    dec = all(b < a for a, b in zip(v, v[1:]))
    return (inc or dec) and max(abs(b - a) for a, b in zip(v, v[1:])) <= 15   # censuses can be 15 years apart


def is_year_echo(vals):
    """True if a series' values are only the years of its own periods: a table's year heading read as data
    ({"2009": 2009, "2010": 2010, …}). Needs 2+ values, all whole years 1950-2035, half or more equal to the year of
    their own period. A real column of years ("year of opening") differs from the period, so it is kept.
    The warehouse's staging and QA use the same rule."""
    pts = [(str(p), v) for p, v in vals.items() if v is not None]
    if len(pts) < 2:
        return False
    try:
        if not all(float(v).is_integer() and 1950 <= float(v) <= 2035 for _, v in pts):
            return False
    except (TypeError, ValueError):
        return False
    own = sum(1 for p, v in pts if p[:4].isdigit() and int(p[:4]) == int(float(v)))
    return own * 2 >= len(pts)


def table_id(name):
    m = TID_RE.search(name)
    return f"{int(m.group(1))}.{int(m.group(2))}{(m.group(3) or '').lower()}" if m else None


def clean_title(t):
    t = text(t)
    t = re.sub(r"^\s*(table|tab\.?)\s*[\d.]+[a-z]?\s*[:.,\-–]?\s*", "", t, flags=re.I)
    t = re.sub(r"^\s*\d{1,2}\.\d{1,3}[a-z]?\s*[:.,\-–]?\s+", "", t)
    return t.strip(" :,-–")


# ----------------------------------------------------------------------------- network
_last = 0.0
def fetch(url, binary=False, tries=3, want_url=False):
    global _last
    for attempt in range(1, tries + 1):
        wait = 0.6 - (time.monotonic() - _last)
        if wait > 0:
            time.sleep(wait)
        _last = time.monotonic()
        try:
            req = urllib.request.Request(urllib.parse.quote(url, safe=":/?&=%#+@,;~"), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                data, final = r.read(), urllib.parse.unquote(r.geturl())
                if binary:
                    return data
                body = None
                for enc in ("utf-8", "cp1252"):
                    try:
                        body = data.decode(enc)
                        break
                    except UnicodeDecodeError:
                        pass
                body = body if body is not None else data.decode("utf-8", "replace")
                return (body, final) if want_url else body
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410):
                return None
            time.sleep(3 * attempt)
        except Exception:
            time.sleep(3 * attempt)
    return None


# ----------------------------------------------------------------------------- crawling
class LinkText(HTMLParser):
    """Links in page order, each with the text that came just before it (for table titles)."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items, self._text, self._href, self._lt, self.frames = [], [], None, [], []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a":
            self._href, self._lt = a.get("href"), []
        elif tag in ("frame", "iframe") and a.get("src"):
            self.frames.append(a["src"])
        if tag in ("tr", "li", "p", "h1", "h2", "h3", "h4", "h5", "div", "br", "td"):
            self._text.append("\n")
    def handle_endtag(self, tag):
        if tag == "a" and self._href:
            before = [l.strip() for l in "".join(self._text).split("\n") if l.strip()][-3:]
            self.items.append((self._href, text(" ".join(self._lt)), before))
            self._href = None
    def handle_data(self, d):
        (self._lt if self._href else self._text).append(d)


# The 2010 and 2011 editions list their tables in a script tree, not as links:
#   d.add(4, 1, 'Table 1.3, Wind direction and speed by month, 2009', 'yearbook/1_geography/1.3.htm');
DTREE = re.compile(r"\.add\(\s*-?\d+\s*,\s*-?\d+\s*,\s*'((?:[^'\\]|\\.)*)'\s*,\s*'((?:[^'\\]|\\.)*)'")


def edition_root(url):
    p = urllib.parse.urlparse(url)
    path = p.path if p.path.endswith("/") else p.path.rsplit("/", 1)[0] + "/"
    return f"{p.scheme}://{p.netloc}{path}"


def page_title_for(tid, link_text, before):
    """Pick the English title nearest to the link; prefer one that mentions this table number."""
    cands = [link_text] + list(reversed(before))
    for c in cands:
        if table_id(c) == tid and is_english(c) and len(clean_title(c)) > 6:
            return clean_title(c)
    for c in cands:
        c2 = clean_title(c)
        if is_english(c2) and len(c2) > 10 and c2.lower() not in ("pdf", "xls", "xlsx", "excel", "download"):
            return c2
    return ""


def find_tables(url, max_pages=120):
    root = edition_root(url)
    seen, queue, tables = set(), [url], {}
    while queue and len(seen) < max_pages:
        page = queue.pop(0)
        if page in seen:
            continue
        seen.add(page)
        got = fetch(page, want_url=True)
        if not got:
            continue
        body, base = got
        seen.add(base)
        p = LinkText()
        try:
            p.feed(body)
        except Exception:
            continue
        p.items += [(href, text(name), []) for name, href in DTREE.findall(body) if href]
        for href, lt, before in p.items:
            if not href or href.startswith(("mailto:", "javascript:", "#", "tel:")):
                continue
            full = urllib.parse.urljoin(base, html.unescape(href)).split("#")[0]
            path = urllib.parse.unquote(urllib.parse.urlparse(full).path)
            name = path.rsplit("/", 1)[-1]
            ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
            if not full.startswith(root) or SKIP_EXT.search(name):
                continue
            tid = table_id(name) if ext in TABLE_EXT and not name.lower().startswith(("fig", "key")) else None
            if tid:
                prev = tables.get(tid)
                if not prev or TABLE_EXT[ext] > TABLE_EXT[prev["ext"]]:
                    tables[tid] = {"url": full, "ext": "htm" if ext == "html" else ext,
                                   "page_title": page_title_for(tid, lt, before) or (prev or {}).get("page_title", "")}
            elif ext in ("", "html", "htm", "php") and full not in seen and "wp-" not in path and "?" not in full:
                queue.append(full)
    return tables


def find_archive_tables(url=None):
    """The archive is one page listing every table with PDF and Excel links. Table numbers repeat
    (two different 3.1 tables), so each table is keyed by number + upload folder."""
    got = fetch(url or ARCHIVE_URL, want_url=True)
    if not got:
        return {}, None
    body, base = got
    m = re.search(r"Statistical Yearbook\s+((?:19|20)\d{2})", body)
    edition = int(m.group(1)) if m else None
    p = LinkText()
    p.feed(body)
    root = edition_root(base)
    tables = {}
    for href, lt, before in p.items:
        if not href:
            continue
        full = urllib.parse.urljoin(base, html.unescape(href)).split("#")[0]
        if not full.startswith(root):
            continue
        path = urllib.parse.unquote(urllib.parse.urlparse(full).path)
        name = path.rsplit("/", 1)[-1]
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext not in ("xls", "xlsx"):                       # links labelled XLS sometimes point to PDFs
            continue
        tid = table_id(name) or next((table_id(b) for b in reversed(before) if table_id(b)), None)
        if not tid:
            continue
        folder = re.search(r"/(20\d{2})/(\d{2})/[^/]+$", path)
        key = f"{tid}_{folder.group(1)}{folder.group(2)}" if folder else tid
        title = page_title_for(tid, lt, before)
        theme, ych = archive_theme(tid, title)
        tables[key] = {"url": full, "ext": ext, "page_title": title, "tid": tid, "theme": theme, "chapter": ych}
    return tables, edition


def download_table(t, dest):
    """Save the table file. For web-page tables that are framesets, also save each sheet page."""
    data = fetch(t["url"], binary=True)
    if not data:
        return False
    if t["ext"] in ("xlsx", "xls"):
        if data[:2] not in (b"PK", b"\xd0\xcf"):
            return False
        dest.write_bytes(data)
        return True
    low = data[:200000].lower()
    if b"<table" not in low and b"<frame" not in low:
        return False
    dest.write_bytes(data)
    if b"<frame" in low:
        p = LinkText()
        p.feed(data.decode("cp1252", "replace"))
        sheets = []
        for src in p.frames:
            u = urllib.parse.urljoin(t["url"], src)
            if "tabstrip" in src.lower():
                tab = fetch(u) or ""
                tp = LinkText()
                tp.feed(tab)
                sheets += [urllib.parse.urljoin(u, h) for h, _, _ in tp.items if re.search(r"sheet\d+\.html?$", h, re.I)]
            elif re.search(r"sheet\d+\.html?$", src, re.I):
                sheets.append(u)
        for n, u in enumerate(dict.fromkeys(sheets), 1):
            body = fetch(u, binary=True)
            if body:
                (dest.parent / f"{dest.stem}.sheet{n:03d}.htm").write_bytes(body)
    return True


# ----------------------------------------------------------------------------- reading files
class HtmlTables(HTMLParser):
    """Turns HTML tables (incl. Excel 'save as web page') into grids; Dhivehi-font cells become None."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.grids, self.css, self._css_buf, self._in_style = [], {}, [], False
        self._grid = None; self._row = None; self._cell = None; self._dv = 0; self._span = (1, 1); self._pending = {}
    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "style":
            self._in_style = True
        elif tag == "table":
            self._grid, self._pending = [], {}
        elif tag == "tr" and self._grid is not None:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell, self._span = [], (int(a.get("colspan") or 1), int(a.get("rowspan") or 1))
            fonts = [self.css.get(c, "") for c in a.get("class", "").split()] + [a.get("style", "")]
            self._dv = int(any(is_dv_font(m) for f in fonts for m in re.findall(r"font-family:\s*([^;\"]+)", f, re.I)))
        elif tag == "font" and self._cell is not None and is_dv_font(a.get("face", "")):
            self._dv = 1
        elif tag == "span" and self._cell is not None:
            if any(is_dv_font(m) for m in re.findall(r"font-family:\s*([^;\"]+)", a.get("style", ""), re.I)):
                self._dv = 1
    def handle_endtag(self, tag):
        if tag == "style":
            self._in_style = False
            for sel, body in re.findall(r"\.([\w-]+)\s*\{([^}]*)\}", "".join(self._css_buf)):
                self.css[sel] = body
        elif tag in ("td", "th") and self._cell is not None:
            v = text("".join(self._cell))
            if self._dv or THAANA.search(v):
                v = None
            col = len(self._row)
            while (len(self._grid), col) in self._pending:
                self._row.append(self._pending.pop((len(self._grid), col))); col += 1
            cs, rs = self._span
            for k in range(cs):
                self._row.append(v)
                for r in range(1, rs):
                    self._pending[(len(self._grid) + r, col + k)] = v
            self._cell = None
        elif tag == "tr" and self._row is not None:
            r, col = len(self._grid), len(self._row)
            while (r, col) in self._pending:
                self._row.append(self._pending.pop((r, col))); col += 1
            self._grid.append([x if x != "" else None for x in self._row]); self._row = None
        elif tag == "table" and self._grid is not None:
            if any(any(c is not None for c in r) for r in self._grid):
                self.grids.append(self._grid)
            self._grid = None
    def handle_data(self, d):
        if self._in_style:
            self._css_buf.append(d)
        elif self._cell is not None:
            self._cell.append(d)


def read_grids(path):
    """Yield grids (lists of rows) with merged cells filled and Dhivehi text set to None."""
    suf = path.suffix.lower()
    if suf == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True)
        for ws in wb.worksheets:
            if ws.sheet_state != "visible":
                continue
            grid = []
            for row in ws.iter_rows():
                out = []
                for c in row:
                    v = c.value
                    if isinstance(v, str) and (THAANA.search(v) or is_dv_font(getattr(c.font, "name", ""))):
                        v = None
                    out.append(v)
                grid.append(out)
            for rng in ws.merged_cells.ranges:
                v = grid[rng.min_row - 1][rng.min_col - 1] if rng.min_row - 1 < len(grid) and rng.min_col - 1 < len(grid[rng.min_row - 1]) else None
                for r in range(rng.min_row - 1, min(rng.max_row, len(grid))):
                    for c in range(rng.min_col - 1, min(rng.max_col, len(grid[r]))):
                        if grid[r][c] is None:
                            grid[r][c] = v
            yield grid
    elif suf == ".xls":
        import xlrd
        try:
            wb = xlrd.open_workbook(path, formatting_info=True)
        except Exception:
            wb = xlrd.open_workbook(path)
        for sh in wb.sheets():
            grid = []
            for r in range(sh.nrows):
                row = []
                for c in range(sh.ncols):
                    v = sh.cell_value(r, c)
                    if v == "":
                        v = None
                    elif isinstance(v, str):
                        dv = bool(THAANA.search(v))
                        try:
                            if wb.formatting_info:
                                dv = dv or is_dv_font(wb.font_list[wb.xf_list[sh.cell_xf_index(r, c)].font_index].name)
                        except Exception:
                            pass
                        v = None if dv else v
                    row.append(v)
                grid.append(row)
            for r1, r2, c1, c2 in getattr(sh, "merged_cells", []):
                v = grid[r1][c1] if r1 < len(grid) and c1 < len(grid[r1]) else None
                for r in range(r1, min(r2, len(grid))):
                    for c in range(c1, min(c2, len(grid[r]))):
                        if grid[r][c] is None:
                            grid[r][c] = v
            yield grid
    else:
        files = [path] + sorted(path.parent.glob(f"{path.stem}.sheet*.htm"))
        for f in files:
            raw = f.read_bytes()
            m = re.search(rb"charset=[\"']?([\w-]+)", raw[:3000], re.I)
            enc = (m.group(1).decode() if m else "cp1252")
            try:
                body = raw.decode(enc, "replace")
            except LookupError:
                body = raw.decode("cp1252", "replace")
            p = HtmlTables()
            try:
                p.feed(body)
            except Exception:
                continue
            yield from p.grids


# ----------------------------------------------------------------------------- tables -> series
def sheet_title(grid):
    for row in grid[:8]:
        for v in row:
            t = text(v)
            if len(t) > 12 and as_num(t) is None and is_english(t) and not FOOTNOTE_RE.match(t):
                return clean_title(t)
    return ""


def title_year(title):
    ys = re.findall(r"\b(19[5-9]\d|20[0-4]\d)\b", title or "")
    return ys[-1] if ys else None


# Atoll codes are short (HA, N, Sh, AA...) and would fail the "three letters" English test
ATOLL_CODE_RE = re.compile(r"^\s*(ha|hdh|sh|n|r|b|lh|k|aa|adh|v|m|f|dh|th|l|ga|gdh|gn|s|rep)\s*\.?\s*$", re.I)


# Age groups and other numeric ranges ("15 - 19", "65+", "0-4", "100 and over") have no letters but are real rows
RANGE_RE = re.compile(r"^\s*\d{1,3}\s*(?:[-–—]\s*\d{1,3}|\+|\s*(?:&|and)\s*(?:over|above|older))\s*(?:years?|yrs?)?\s*$", re.I)


def good_label(t):
    if t and (ATOLL_CODE_RE.match(t) or RANGE_RE.match(t)):
        return True
    return bool(t) and is_english(t) and not FOOTNOTE_RE.match(t) and len(t) <= 150


def rowlabel(r, upto):
    parts = []
    for v in r[:upto]:
        t = text(v)
        if t and as_num(t) is None and as_year(t) is None and good_label(t) and t not in parts:
            parts.append(t)
    return " ".join(parts)


SOURCE_RE = re.compile(r"^\s*sources?\s*[:：\-–]\s*(.+)$", re.I | re.S)


def table_source(grid):
    """The 'Source: ...' line printed under a table, e.g. 'Maldives Meteorological Service'."""
    for r in grid:
        for v in r or []:
            if isinstance(v, str):
                m = SOURCE_RE.match(v.strip())
                if m and is_english(m.group(1)):
                    src = re.sub(r"\s+", " ", m.group(1)).strip(" .;,")
                    if 3 <= len(src) <= 200:
                        return src
    return None


def months_across(grid, title):
    """Tables with a section in the first column, an item in the second and Jan ... Dec across, one block per year,
    each under its own "Table 2.7: ..., 2025" line (Monthly waste collected, Greater Male' Area). Returns
    [(label, {"YYYY-MM": value})], or None when the grid is not laid out this way. A month in which every item of a
    section is 0 or blank is an empty column and is left out, as is an item that is 0 all year; a row with no item
    name is left out rather than guessed, and two rows under one merged item name are added together."""
    year, out = title_year(title), []
    i, found = 0, False
    while i < len(grid):
        r = grid[i]
        cells = [text(v) for v in r]
        t = next((c for c in cells if c), "")
        if re.match(r"(?i)^\s*table\b", t) and title_year(t):
            year = title_year(t)
        mcols = {j: month_of(c) for j, c in enumerate(cells) if month_of(c) and as_num(c) is None}
        if len(set(mcols.values())) < 12 or not year:
            i += 1
            continue
        found, first = True, min(mcols)
        sections, order = {}, []
        i += 1
        while i < len(grid):
            cells = [text(v) for v in grid[i]]
            t = next((c for c in cells if c), "")
            if re.match(r"(?i)^\s*(table\b|sources?\s*[:：\-–])", t) or (
                    sum(1 for c in cells if month_of(c) and as_num(c) is None) >= 12):
                break
            labels = [c for c in cells[:first] if c and as_num(c) is None]
            sec, item = (labels[0], labels[1]) if len(labels) >= 2 else (labels[0] if labels else "", "")
            vals = {m: as_num(grid[i][j]) for j, m in mcols.items()}
            vals = {m: v for m, v in vals.items() if v is not None}
            i += 1
            if not vals:
                continue
            if not item or not good_label(item) or not good_label(sec):
                continue
            if sec not in sections:
                sections[sec] = []
                order.append(sec)
            same = next((v for it, v in sections[sec] if it == item), None)
            if same is not None:                 # one item name merged over two rows: the source groups them, so add
                for m, v in vals.items():
                    same[m] = round(same.get(m, 0) + v, 6)
            else:
                sections[sec].append((item, vals))
        for sec in order:
            rows = sections[sec]
            empty = {m for m in range(1, 13) if all(not v.get(m) for _, v in rows)}
            for item, vals in rows:
                vals = {f"{year}-{m:02d}": v for m, v in vals.items() if m not in empty}
                if any(vals.values()):
                    out.append((f"{sec} › {item}", vals))
    return out if found else None


def extract(grid, title):
    """Return (layout, [(label, {period: value})])."""
    grid = [list(r) for r in grid if r is not None]
    if not grid:
        return "empty", []
    width = max(len(r) for r in grid)
    grid = [r + [None] * (width - len(r)) for r in grid]
    n = len(grid)
    if re.search(r"(?i)monthly waste collected", title or ""):
        got = months_across(grid, title)
        if got:
            return "months-across", got

    # header rows with years across
    hrows = []
    for i, r in enumerate(grid):
        js = [j for j, v in enumerate(r) if as_year(v)]
        ys = [as_year(r[j]) for j in js]
        other_nums = sum(1 for j, v in enumerate(r) if j not in js and as_num(v) is not None)
        if good_axis(ys) and other_nums <= 1:
            hrows.append((i, js))
    # header columns with years down
    hcols = []
    for j in range(width):
        is_ = [i for i in range(n) if as_year(grid[i][j])]
        if good_axis([as_year(grid[i][j]) for i in is_]):
            hcols.append((j, is_))
    best_r = max((len(js) for _, js in hrows), default=0)
    best_c = max((len(is_) for _, is_ in hcols), default=0)
    out = []

    if hrows and best_r >= best_c:
        for k, (hi, ycols) in enumerate(hrows):
            end = hrows[k + 1][0] if k + 1 < len(hrows) else n
            first = min(ycols)
            block = ""
            if len(hrows) > 1 and hi > 0:
                block = rowlabel(grid[hi - 1], width) if not any(as_num(v) is not None for v in grid[hi - 1]) else ""
            parent, rows = "", []
            for i in range(hi + 1, end):
                r = grid[i]
                label = rowlabel(r, first)
                vals = {as_year(grid[hi][j]): as_num(r[j]) for j in ycols}
                vals = {p: x for p, x in vals.items() if x is not None}
                if not label:
                    continue
                if not vals:
                    parent = label
                    continue
                rows.append((parent, label, vals))
            mrows = [x for x in rows if month_of(x[1])]
            if len(mrows) >= 6:                                   # months down, years across
                series = {}
                for parent, label, vals in mrows:
                    key = " › ".join(x for x in (block, parent) if x) or "Monthly"
                    for y, v in vals.items():
                        if len(y) == 4:
                            series.setdefault(key, {})[f"{y}-{month_of(label):02d}"] = v
                out += list(series.items())
                rows = [x for x in rows if not month_of(x[1])]
            for parent, label, vals in rows:
                out.append((" › ".join(x for x in (block, parent if parent != label else "", label) if x), vals))
        return "years-across", out

    if hcols:
        yc, yrows = max(hcols, key=lambda c: len(c[1]))
        top = min(yrows)
        heads = {}
        for j in range(width):
            if j == yc:
                continue
            h = [text(grid[i][j]) for i in range(max(0, top - 4), top)]
            heads[j] = " › ".join(dict.fromkeys(x for x in h if x and as_num(x) is None and good_label(x)))
        mcols = [j for j, h in heads.items() if month_of(h.split(" › ")[-1])]
        if len(mcols) >= 6:                                       # years down, months across
            s = {}
            for i in yrows:
                y = as_year(grid[i][yc])
                for j in mcols:
                    v = as_num(grid[i][j])
                    if v is not None and len(y) == 4:
                        s[f"{y}-{month_of(heads[j].split(' › ')[-1]):02d}"] = v
            if s:
                out.append(("Monthly", s))
        for j, h in heads.items():
            if j in mcols:
                continue
            vals = {as_year(grid[i][yc]): as_num(grid[i][j]) for i in yrows}
            vals = {p: x for p, x in vals.items() if x is not None}
            if len(vals) >= 2 and h:
                out.append((h, vals))
        return "years-down", out

    # single-year table: year from the title, rows x columns become one point each
    y = title_year(title)
    if not y:
        return "no-year", []
    hdr = None
    for i in range(min(n, 12)):
        texts = [j for j, v in enumerate(grid[i]) if text(v) and as_num(v) is None and good_label(text(v))]
        below = sum(1 for r in grid[i + 1:i + 6] if sum(as_num(v) is not None for v in r) >= 1)
        if len(texts) >= 2 and below >= 1:
            hdr = i
    if hdr is None:
        return "no-year", []
    numeric_cols = [j for j in range(width) if any(as_num(grid[i][j]) is not None for i in range(hdr + 1, n))]
    if not numeric_cols or len(numeric_cols) * (n - hdr) > 3000:
        return "too-large", []
    first = min(numeric_cols)
    heads = {}
    for j in numeric_cols:
        h = [text(grid[i][j]) for i in range(max(0, hdr - 2), hdr + 1)]
        heads[j] = " › ".join(dict.fromkeys(x for x in h if x and as_num(x) is None and good_label(x))) or f"Column {j + 1}"
    parent = ""
    for i in range(hdr + 1, n):
        label = rowlabel(grid[i], first)
        vals = {j: as_num(grid[i][j]) for j in numeric_cols}
        vals = {j: v for j, v in vals.items() if v is not None}
        if not label:
            continue
        if not vals:
            parent = label
            continue
        for j, v in vals.items():
            out.append((" › ".join(x for x in (parent, label, heads[j]) if x), {y: v}))
    return "single-year", out


# ----------------------------------------------------------------------------- merging
def title_tokens(t):
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in norm(t).split() if len(w) > 2}


def agree(a, b):
    """Overlapping periods of two series must mostly agree (revisions of a few % are fine)."""
    common = set(a) & set(b)
    if not common:
        return True
    ok = sum(1 for p in common if abs(a[p] - b[p]) <= max(0.05 * max(abs(a[p]), abs(b[p])), 0.051))
    return ok >= 0.6 * len(common)


def cluster(records):
    """Join the same series across editions: same chapter and row label, similar table title,
    at most one record per edition, and overlapping years that agree. Newest edition wins."""
    groups = {}
    for (ed, _tab, nt, nl), r in records.items():
        groups.setdefault((r.get("group") or r["table"].split(".")[0], nl), []).append(r)
    out = {}
    for (ch, nl), recs in groups.items():
        clusters = []
        for r in sorted(recs, key=lambda r: (-r["edition"], -r.get("rank", 0))):
            tt = title_tokens(r["title"])
            best = None
            for c in clusters:
                if r.get("ekey", r["edition"]) in c["eds"]:
                    continue
                inter = len(tt & c["tok"])
                sim = inter / max(1, len(tt | c["tok"]))
                if (sim >= 0.5 and inter >= 2 or norm(r["title"]) == c["nt"]) and agree(r["vals"], {p: v for p, (v, e) in c["points"].items()}):
                    if not best or sim > best[0]:
                        best = (sim, c)
            if best:
                c = best[1]
            else:
                c = {"title": r["title"], "label": r["label"], "table": r["table"], "edition": r["edition"],
                     "nt": norm(r["title"]), "tok": tt, "eds": set(), "points": {}, "theme": r.get("theme"),
                     "archive": bool(r.get("rank")), "table_source": r.get("table_source")}
                clusters.append(c)
            c["eds"].add(r.get("ekey", r["edition"]))
            c["theme"] = c.get("theme") or r.get("theme")
            c["table_source"] = c.get("table_source") or r.get("table_source")     # newest edition that names one
            for p, v in r["vals"].items():
                if p not in c["points"] or r["edition"] > c["points"][p][1]:
                    c["points"][p] = (v, r["edition"])
                    c.setdefault("seen", {})[p] = v
                elif r["edition"] < c["points"][p][1] and v != c.setdefault("seen", {}).get(p):
                    # an earlier edition printed a different figure: kept as a revision (newest first in, so
                    # each entry differs from the next newer edition's figure)
                    c.setdefault("revisions", []).append((p, v, r["edition"]))
                    c["seen"][p] = v
        for c in clusters:
            key = f"{ch}|{c['nt']}|{nl}" + ("|archive" if c["archive"] else "")
            n = 2
            while key in out:                                  # same title and label, different table
                key = f"{ch}|{c['nt']}|{nl}|{n}"
                n += 1
            out[key] = c
    return out


UNIT_NOTE = re.compile(r"\d|%|\b(millimet|centimet|degree|celsius|hour|day|number|percent|per ?cent|mvr|rufiyaa|us\$|usd|"
                       r"million|thousand|billion|tonne|gwh|kwh|litre|index|provisional|revised|estimate|excl|incl|cont)|"
                       r"\b(kg|mt|rate|end|p|r|e)\b", re.I)


def norm(s):
    s = (s or "").lower().replace("&", " and ")
    s = re.sub(r"^\s*table\s*[\d.]+[a-z]?\s*[:.\-–]?\s*", " ", s)
    s = re.sub(r"\b(19|20)\d{2}\s*(?:[-–/]|to)\s*(19|20)?\d{2}\b", " ", s)
    s = re.sub(r"\b(19|20)\d{2}\b", " ", s)
    # brackets holding units or notes are dropped, but a place in brackets is kept: "Rainfall (Malé)" and
    # "Rainfall (S. Gan)" are different tables
    s = re.sub(r"\(([^)]*)\)", lambda m: " " if UNIT_NOTE.search(m.group(1)) or not m.group(1).strip() else f" {m.group(1)} ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\b(the|of|and|by|in|for|a)\b", " ", s)
    return " ".join(s.split())


def table_files(cache):
    for f in sorted(cache.glob("*/*")):
        if f.suffix.lower() in (".xlsx", ".xls", ".htm") and ".sheet" not in f.name and (f.parent.name.isdigit() or f.parent.name == ARCHIVE):
            yield f


def build(cache, out_dir, report):
    meta = json.loads((cache / "meta.json").read_text()) if (cache / "meta.json").exists() else {}
    merged, layouts = {}, {}
    arch_ed = int(meta.get("_archive_edition") or 0)
    for f in table_files(cache):
        if f.parent.name == ARCHIVE:
            info = meta.get(ARCHIVE, {}).get(f.stem, {})
            if not info or not arch_ed:
                continue
            edition, tid, ekey, rank = arch_ed, info["tid"], f"a{arch_ed}", 1
        else:
            edition, tid = int(f.parent.name), f.stem
            info = meta.get(str(edition), {}).get(tid, {})
            ekey, rank = str(edition), 0
        try:
            grids = list(read_grids(f))
        except Exception as e:
            report["failed"].append({"edition": ekey if rank else edition, "table": tid, "reason": f"unreadable: {e.__class__.__name__}"})
            continue
        got, kinds = 0, set()
        for grid in grids:
            page = info.get("page_title", "") if is_english(info.get("page_title", "")) else ""
            st = sheet_title(grid)
            title = st if len(st.split()) >= 2 else (page if len(page.split()) >= 3 else (st or page or f"Table {tid}"))
            kind, series = extract(grid, title)
            tsrc = table_source(grid)
            kinds.add(kind)
            for label, vals in series:
                if is_year_echo(vals):                          # the year heading read as a row or column of data
                    report["year_headings_dropped"] = report.get("year_headings_dropped", 0) + 1
                    continue
                key = (ekey, f.stem, norm(title), norm(label))   # never mix two different tables
                rec = merged.setdefault(key, {"title": title, "label": label, "table": tid, "edition": edition, "vals": {},
                                              "ekey": ekey, "rank": rank, "theme": info.get("theme"),
                                              "group": str(info.get("chapter") or tid.split(".")[0]),
                                              "table_source": tsrc})
                for p, v in vals.items():
                    rec["vals"].setdefault(p, v)
                got += 1
        for k in kinds:
            layouts[k] = layouts.get(k, 0) + 1
        if got:
            report["parsed"] += 1
        else:
            report["failed"].append({"edition": ekey if rank else edition, "table": tid,
                                     "reason": "no data found (" + ", ".join(sorted(kinds)) + ")"})
    report["layouts"] = layouts
    merged = cluster(merged)

    series_dir = out_dir / "series"
    series_dir.mkdir(parents=True, exist_ok=True)
    keep, catalog, rows = set(), [], []
    for key, rec in merged.items():
        if len(rec["points"]) < 2:
            continue
        sid = hashlib.sha1(key.encode()).hexdigest()[:10]
        keep.add(sid)
        pts = sorted(rec["points"].items())
        freq = "Monthly" if all(len(p) == 7 and p[4] == "-" for p, _ in pts) else "Annual"
        doc = {"id": sid, "title": rec["title"], "label": rec["label"], "table": rec["table"],
               "chapter": rec["table"].split(".")[0], "frequency": freq, "latest_edition": rec["edition"],
               "source": (f"Maldives Bureau of Statistics, Statistical Archive (Yearbook {rec['edition']}), Table {rec['table']}"
                          if rec.get("archive") else
                          f"Maldives Bureau of Statistics, Statistical Yearbook {rec['edition']}, Table {rec['table']} (earlier years from earlier editions)"),
               "data": [{"period": p, "value": v, "edition": e} for p, (v, e) in pts]}
        if rec.get("revisions"):                              # figures earlier editions printed differently
            doc["revisions"] = [{"period": p, "value": v, "edition": e} for p, v, e in sorted(rec["revisions"])]
        if rec.get("theme"):
            doc["theme"] = rec["theme"]
        if rec.get("archive"):
            doc["archive"] = True
        if rec.get("table_source"):
            doc["table_source"] = rec["table_source"]             # as printed under the table
        path = series_dir / f"{sid}.json"
        new = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
        if not path.exists() or path.read_text(encoding="utf-8") != new:
            path.write_text(new, encoding="utf-8")
            report["changed"] += 1
        catalog.append({k: doc[k] for k in ("id", "title", "label", "table", "chapter", "frequency", "latest_edition")}
                       | {"first": pts[0][0], "last": pts[-1][0], "n": len(pts),
                          "editions": sorted({e for _, (_, e) in pts})})
        rows += [(sid, rec["table"], rec["title"], rec["label"], p, v, e) for p, (v, e) in pts]
    for old in series_dir.glob("*.json"):                     # remove series that no longer exist
        if old.stem not in keep:
            old.unlink()
            report["changed"] += 1
    catalog.sort(key=lambda c: (int(c["chapter"]) if c["chapter"].isdigit() else 99, c["table"], c["label"]))
    report["archive_series"] = sum(1 for r in merged.values() if r.get("archive") and len(r["points"]) >= 2)
    (out_dir / "catalog.json").write_text(json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                                      "series": catalog}, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(out_dir / "all_points.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["series_id", "table", "title", "label", "period", "value", "edition"])
        w.writerows(rows)
    report["series"] = len(catalog)
    report["multi_edition_series"] = sum(1 for c in catalog if len(c["editions"]) > 1)
    return catalog


def save_samples(cache, report, dest, n):
    """Copy a few raw files per edition (some that failed, some that worked) for inspection."""
    dest = Path(dest)
    if dest.exists():
        shutil.rmtree(dest)
    failed = {(str(f["edition"]), f["table"]) for f in report["failed"]}
    failed |= {(ARCHIVE, f["table"]) for f in report["failed"] if str(f["edition"]).startswith("a")}
    rnd = random.Random(42)
    by_ed = {}
    for f in table_files(cache):
        by_ed.setdefault(f.parent.name, []).append(f)            # a year, or "archive"
    for ed, files in by_ed.items():
        bad = [f for f in files if (ed, f.stem) in failed or (ed == ARCHIVE and (ed, f.stem.split("_")[0]) in failed)]
        good = [f for f in files if f not in bad]
        for f in rnd.sample(bad, min(n, len(bad))) + rnd.sample(good, min(n, len(good))):
            (dest / str(ed)).mkdir(parents=True, exist_ok=True)
            for g in [f] + sorted(f.parent.glob(f"{f.stem}.sheet*.htm")):
                if g.stat().st_size < 3_000_000:
                    shutil.copy2(g, dest / str(ed) / g.name)


# ----------------------------------------------------------------------------- main
def main():
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", type=Path, default=here.parent / ".cache" / "yearbook")
    ap.add_argument("--out", type=Path, default=here.parent / "public" / "data" / "mbs")
    ap.add_argument("--editions", nargs="*", help="e.g. 2026 2012 archive")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--samples", nargs=2, metavar=("DIR", "N"), help="copy N failed + N parsed raw files per edition to DIR")
    args = ap.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    meta_path = args.cache / "meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    if meta.get("_crawler") != CRAWLER_VERSION:
        meta = {k: v for k, v in meta.items() if k == "_crawler"}   # new crawler: recrawl every edition
        meta["_crawler"] = CRAWLER_VERSION
    report = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "editions": {}, "parsed": 0, "changed": 0, "failed": []}

    if not args.offline:
        idx = fetch(INDEX_URL) or ""
        for y in set(int(m) for m in re.findall(r"/yearbook/(20\d{2})/?", idx)):
            EDITIONS.setdefault(y, f"{BASE}/yearbook/{y}/")
        newest = sorted(EDITIONS, reverse=True)[:CURRENT_EDITIONS_TO_RECHECK]
        eds = [int(e) for e in args.editions if str(e).isdigit()] if args.editions else list(EDITIONS)
        for ed in sorted(eds, reverse=True):
            known = meta.get(str(ed), {})
            if known and ed not in newest:
                report["editions"][ed] = {"tables": len(known), "note": "cached"}
                continue
            print(f"Edition {ed}: crawling {EDITIONS[ed]}", flush=True)
            tables = find_tables(EDITIONS[ed])
            new = 0
            for tid, t in sorted(tables.items()):
                dest = args.cache / str(ed) / f"{tid}.{t['ext']}"
                if dest.exists() and dest.stat().st_size > 0 and (known.get(tid, {}).get("url") == t["url"] or ed not in newest):
                    continue                                  # already downloaded (older editions never change)
                dest.parent.mkdir(parents=True, exist_ok=True)
                for old in dest.parent.glob(f"{tid}.*"):
                    old.unlink()
                if download_table(t, dest):
                    new += 1
                else:
                    report["failed"].append({"edition": ed, "table": tid, "reason": "download failed or not a table"})
            meta[str(ed)] = tables
            report["editions"][ed] = {"tables": len(tables), "downloaded": new}
            print(f"  {len(tables)} tables found, {new} new or changed files", flush=True)
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1))

        if not args.editions or ARCHIVE in [str(e) for e in args.editions]:
            print(f"Statistical archive: crawling {ARCHIVE_URL}", flush=True)
            tables, ed = find_archive_tables()
            known, new = meta.get(ARCHIVE, {}), 0
            for key, t in sorted(tables.items()):
                dest = args.cache / ARCHIVE / f"{key}.{t['ext']}"
                if dest.exists() and dest.stat().st_size > 0 and known.get(key, {}).get("url") == t["url"]:
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                for old in dest.parent.glob(f"{key}.*"):
                    old.unlink()
                if download_table(t, dest):
                    new += 1
                else:
                    report["failed"].append({"edition": ARCHIVE, "table": key, "reason": "download failed or not a table"})
            if tables:
                meta[ARCHIVE] = tables
                meta["_archive_edition"] = ed or meta.get("_archive_edition") or max(EDITIONS) - 1
            report["editions"][ARCHIVE] = {"tables": len(tables), "downloaded": new, "edition": meta.get("_archive_edition")}
            print(f"  {len(tables)} archive tables found, {new} new or changed files", flush=True)
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1))

    build(args.cache, args.out, report)
    report["failed_by_reason"] = {}
    for f in report["failed"]:
        r = f["reason"].split(" (")[0]
        report["failed_by_reason"][r] = report["failed_by_reason"].get(r, 0) + 1
    (args.out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.samples:
        save_samples(args.cache, report, args.samples[0], int(args.samples[1]))
    print(f"Archive: {report.get('archive_series', 0)} series. "
          f"Done: {report['series']} series ({report['multi_edition_series']} span several editions) "
          f"from {report['parsed']} tables; {len(report['failed'])} tables need attention; "
          f"{report['changed']} series files changed. Layouts: {report.get('layouts')}")
    gh = os.environ.get("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a") as fh:
            fh.write(f"changed={'true' if report['changed'] else 'false'}\n")


if __name__ == "__main__":
    main()

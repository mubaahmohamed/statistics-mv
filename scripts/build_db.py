#!/usr/bin/env python3
"""
Build ONE relational database (SQLite) holding every statistics.mv series, from the files the
sync scripts save:
    public/data/series/*.json        MMA Statistics Database (mma_sync.py)
    public/data/mbs/series/*.json    MBS Statistical Yearbook and Statistical Archive (mbs_yearbook.py)
    public/data/portal/series/*.json MBS Data Explorer Portal (mbs_dataportal.py)
    public/data/manual/              figures entered by hand (import_data.py): new series, and corrections
                                     applied to the files above as they are read (manual_data.py)

Shared reference tables, used by every series
    periods        one row per year, quarter, month or day (year, quarter, month, day, start, end)
    atolls         Maldives (the whole country), all atolls, Malé City, the 20 administrative atolls and the cities
    islands        every inhabited island (and Malé's wards), linked to its atoll
    themes         21 themes = the Statistical Yearbook chapters
    categories     topic tree under each theme
    dimensions / members / series_members   other breakdowns: sex, country, industry, age group, item…
    sources, editions, yearbook_tables, table_editions

Facts
    series         one row per series, pointing at its theme, category, source, atoll, island,
                   Yearbook table and first/last period
    observations   (series, period, location, breakdown item, value, edition, flag) - about a million rows

Text in Dhivehi script, and Dhivehi typed in legacy Latin-mapped fonts, is ignored.

Output (rebuilt on every deploy, not stored in git):
    public/db/statistics.db, chunks/ (for in-browser querying), config.json, tree.json, statistics.db.gz

Usage:  python3 scripts/build_db.py [--data public/data] [--out public/db]
"""
import argparse
import gzip
import hashlib
import json
import re
import shutil
import sqlite3
import sys
from calendar import monthrange
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reference import ATOLLS, ISLANDS, WEAK_CODES, atoll_lookup, island_key  # noqa: E402
from curate import CURATED, CURATED_INTO, curate  # noqa: E402
from manual_data import Overlay  # noqa: E402

THEMES = [
    (1, "Geography"), (2, "Environment"), (3, "Population"), (4, "Housing & Public Infrastructure"),
    (5, "Employment"), (6, "Health"), (7, "Education"), (8, "Higher Education"), (9, "Law & Order"),
    (10, "Fisheries & Agriculture"), (11, "Tourism"), (12, "Transport & Communication"),
    (13, "Electricity & Water"), (14, "Public Finance"), (15, "Money & Banking"),
    (16, "Foreign Trade & Balance of Payments"), (17, "National Accounts"), (18, "Prices"),
    (19, "Pension & Social Protection"), (20, "Human Rights"), (21, "Political Parties & Elections"),
]
THEME_ID = {n: i for i, n in THEMES}
# Prefix of the permanent series ID (e.g. GEO.0012) for each theme
THEME_CODE = {"Geography": "GEO", "Environment": "ENV", "Population": "POP", "Housing & Public Infrastructure": "HOU",
              "Employment": "EMP", "Health": "HEA", "Education": "EDU", "Higher Education": "HED", "Law & Order": "LAW",
              "Fisheries & Agriculture": "FIS", "Tourism": "TOU", "Transport & Communication": "TRA",
              "Electricity & Water": "ELW", "Public Finance": "PFI", "Money & Banking": "MON",
              "Foreign Trade & Balance of Payments": "TRD", "National Accounts": "NAC", "Prices": "PRI",
              "Pension & Social Protection": "PEN", "Human Rights": "HRT", "Political Parties & Elections": "POL"}


class Registry:
    """Permanent IDs for categories and series, kept in public/data/ids.json.

    Category IDs follow the tree:  GEO (theme)  ->  GEO.01 (Climate)  ->  GEO.01.02 ...
    Series IDs add a number to their category's ID:  GEO.01.001 (Rainfall).
    An ID, once given, always means the same category or series and is never reused. A series keeps its ID
    when its source code changes, as long as its fingerprint (source, theme, topic, name, frequency) is the
    same. New categories and series take the next free number."""

    def __init__(self, path):
        self.path = path
        reg = json.loads(path.read_text(encoding="utf-8")) if path and path.exists() else {}
        self.cat_by_path = {p: c for c, p in reg.get("categories", [])}
        self.cats = {c: p for c, p in reg.get("categories", [])}
        self.series = {e[0]: [e[1], e[2]] for e in reg.get("series", [])}
        self.by_code = {c: i for i, (c, _) in self.series.items()}
        self.by_key = {}
        for i, (_, k) in sorted(self.series.items()):
            self.by_key.setdefault(k, i)
        self.used, self.new_series, self.new_cats = set(), 0, 0

    @staticmethod
    def fingerprint(source, theme, cat_parts, full_name, freq):
        t = "|".join([source, theme, " › ".join(cat_parts), full_name or "", freq or ""]).lower()
        return hashlib.sha1(re.sub(r"\s+", " ", t).encode()).hexdigest()[:12]

    def _next(self, prefix, taken, width):
        n = 1
        while f"{prefix}.{n:0{width}d}" in taken:
            n += 1
        return f"{prefix}.{n:0{width}d}"

    def category(self, path, parent_code):
        if path in self.cat_by_path:
            return self.cat_by_path[path]
        code = self._next(parent_code, self.cats, 2)
        self.cats[code], self.cat_by_path[path] = path, code
        self.new_cats += 1
        return code

    def series_id(self, code, key, cat_code):
        for i in (self.by_code.get(code), self.by_key.get(key)):
            if i and i not in self.used and i.rsplit(".", 1)[0] == cat_code:
                break
        else:
            i = self._next(cat_code, self.series, 3)
            self.new_series += 1
        self.used.add(i)
        self.series[i] = [code, key]
        return i

    def save(self):
        cats = [json.dumps([c, p], ensure_ascii=False) for c, p in sorted(self.cats.items())]
        ser = [json.dumps([i, c, k], ensure_ascii=False) for i, (c, k) in sorted(self.series.items())]
        self.path.write_text('{"about": "Permanent statistics.mv IDs for categories and series. Never edit or reuse an ID.",\n'
                             '"categories": [\n' + ",\n".join(cats) + '\n],\n"series": [\n' + ",\n".join(ser) + "\n]}\n",
                             encoding="utf-8")


MBS_CHAPTER = {1: "Geography", 2: "Environment", 3: "Population", 4: "Housing & Public Infrastructure",
               5: "Employment", 6: "Health", 7: "Education", 8: "Law & Order", 9: "Fisheries & Agriculture",
               10: "Tourism", 11: "Transport & Communication", 12: "Electricity & Water", 13: "Public Finance",
               14: "Money & Banking", 15: "Foreign Trade & Balance of Payments", 16: "National Accounts",
               17: "Prices", 18: "Pension & Social Protection", 19: "Human Rights", 20: "Political Parties & Elections"}
FREQ = {"annual": "A", "quarterly": "Q", "monthly": "M", "daily": "D", "weekly": "W"}
THAANA = re.compile(r"[ހ-޿]")


def mma_theme(path, name=""):
    sector, topic = (path + ["", ""])[:2]
    if path[-1:] == ["Memorandum Items"] and name == "Population":     # the population the MMA divides GDP by
        return "Population"
    t = topic.lower()
    if sector == "Real Sector":
        if "domestic product" in t: return "National Accounts"         # "Monthly GDP (Constant Prices)"
        if "price" in t: return "Prices"
        if "touris" in t: return "Tourism"
        if "fish" in t: return "Fisheries & Agriculture"
        return "National Accounts"
    return {"Fiscal Sector": "Public Finance", "Financial Sector": "Money & Banking",
            "External Sector": "Foreign Trade & Balance of Payments"}.get(sector, "National Accounts")


# ----------------------------------------------------------------------------- schema
SCHEMA = """
PRAGMA page_size = 4096;
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE sources (id TEXT PRIMARY KEY, name TEXT, url TEXT, terms_url TEXT, attribution TEXT);
CREATE TABLE editions (year INTEGER PRIMARY KEY, url TEXT);
CREATE TABLE themes (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, n_series INTEGER DEFAULT 0);
CREATE TABLE categories (
    id INTEGER PRIMARY KEY, code TEXT UNIQUE,  -- permanent ID, e.g. GEO.01 (see public/data/ids.json)
    parent_id INTEGER REFERENCES categories(id), theme_id INTEGER REFERENCES themes(id),
    source_id TEXT REFERENCES sources(id), name TEXT NOT NULL, depth INTEGER, path TEXT NOT NULL UNIQUE,
    n_series INTEGER DEFAULT 0);
CREATE TABLE periods (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,            -- 2025 | 2025-Q3 | 2025-09 | 2025-09-30 | 2019/20
    frequency TEXT NOT NULL,              -- A Q M D F(financial/school year)
    year INTEGER NOT NULL, quarter INTEGER, month INTEGER, day INTEGER,
    start_date TEXT, end_date TEXT);
CREATE TABLE atolls (
    id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, official_name TEXT,
    kind TEXT NOT NULL,                   -- national | aggregate | city | atoll
    n_islands INTEGER DEFAULT 0, n_series INTEGER DEFAULT 0);
CREATE TABLE islands (
    id INTEGER PRIMARY KEY, atoll_id INTEGER NOT NULL REFERENCES atolls(id), name TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'island',  -- island | ward
    n_series INTEGER DEFAULT 0, UNIQUE (atoll_id, name));
CREATE TABLE yearbook_tables (
    id INTEGER PRIMARY KEY, number TEXT NOT NULL, theme_id INTEGER REFERENCES themes(id),
    title TEXT, latest_edition INTEGER REFERENCES editions(year), n_series INTEGER DEFAULT 0);
CREATE TABLE table_editions (
    table_id INTEGER NOT NULL REFERENCES yearbook_tables(id), edition INTEGER NOT NULL REFERENCES editions(year),
    PRIMARY KEY (table_id, edition)) WITHOUT ROWID;
CREATE TABLE dimensions (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, n_members INTEGER DEFAULT 0);
CREATE TABLE members (
    id INTEGER PRIMARY KEY, dimension_id INTEGER NOT NULL REFERENCES dimensions(id), name TEXT NOT NULL,
    is_total INTEGER DEFAULT 0, n_series INTEGER DEFAULT 0, UNIQUE (dimension_id, name));
CREATE TABLE series (
    sid INTEGER PRIMARY KEY,
    series_id TEXT NOT NULL UNIQUE,       -- permanent ID: category ID + number, e.g. GEO.01.001 (public/data/ids.json)
    code TEXT NOT NULL UNIQUE,            -- source code: mma-410, mbs-c6202ee3dd
    source_id TEXT NOT NULL REFERENCES sources(id),
    source_ref TEXT,                      -- MMA series id or Yearbook table number
    theme_id INTEGER REFERENCES themes(id),
    category_id INTEGER REFERENCES categories(id),
    table_id INTEGER REFERENCES yearbook_tables(id),
    atoll_id INTEGER REFERENCES atolls(id),     -- set when the whole series is about one place
    island_id INTEGER REFERENCES islands(id),
    name TEXT NOT NULL, full_name TEXT, unit TEXT, description TEXT,
    frequency TEXT,                       -- main frequency: A Q M D
    frequencies TEXT,                     -- every frequency the series has values for, e.g. "M,A"
    year_value TEXT,                      -- for monthly series that also give a year figure: total | average
    n_locations INTEGER DEFAULT 1,        -- number of locations (atolls, cities, islands) the values cover
    first_period_id INTEGER REFERENCES periods(id), last_period_id INTEGER REFERENCES periods(id),
    n_obs INTEGER, last_value REAL, prev_value REAL,
    updated_at TEXT, latest_edition INTEGER REFERENCES editions(year),
    status TEXT,                          -- active | discontinued
    has_projection INTEGER DEFAULT 0, original_source TEXT);
CREATE TABLE series_sources (            -- curated series: the harvested series they are built from (lineage)
    sid INTEGER NOT NULL REFERENCES series(sid), source_code TEXT NOT NULL,   -- mma-410, mbs-c6202ee3dd
    PRIMARY KEY (sid, source_code)) WITHOUT ROWID;
CREATE TABLE series_members (
    sid INTEGER NOT NULL REFERENCES series(sid), position INTEGER NOT NULL,
    member_id INTEGER NOT NULL REFERENCES members(id),
    level INTEGER NOT NULL DEFAULT 0,     -- depth in the breakdown tree (0 = total), e.g. Tax revenue > Import duty
    PRIMARY KEY (sid, position)) WITHOUT ROWID;
CREATE TABLE observations (
    sid INTEGER NOT NULL REFERENCES series(sid), period_id INTEGER NOT NULL REFERENCES periods(id),
    atoll_id INTEGER NOT NULL DEFAULT 0,  -- place of the value: atolls.id (0 = not about a place)
    island_id INTEGER NOT NULL DEFAULT 0, -- islands.id (0 = whole atoll / no island)
    member_id INTEGER NOT NULL DEFAULT 0, -- members.id: breakdown item, e.g. "Fire incidents" (0 = none)
    member2_id INTEGER NOT NULL DEFAULT 0,-- members.id: second breakdown, usually sex, e.g. "Female" (0 = none)
    value REAL, edition INTEGER REFERENCES editions(year),
    flag TEXT,                            -- p = projection / budget figure (period not over yet)
    PRIMARY KEY (sid, period_id, atoll_id, island_id, member_id, member2_id)) WITHOUT ROWID;
CREATE VIRTUAL TABLE series_search USING fts5(code UNINDEXED, series_id, name, full_name, category, place,
    tokenize = 'porter unicode61');
"""
INDEXES = """
CREATE INDEX series_theme ON series(theme_id);
CREATE INDEX series_cat ON series(category_id);
CREATE INDEX series_table ON series(table_id);
CREATE INDEX series_atoll ON series(atoll_id);
CREATE INDEX series_island ON series(island_id);
CREATE INDEX series_freq ON series(frequency, status);
CREATE INDEX categories_parent ON categories(parent_id);
CREATE INDEX islands_atoll ON islands(atoll_id);
CREATE INDEX periods_ymd ON periods(frequency, year, month);
CREATE INDEX observations_place ON observations(atoll_id, island_id) WHERE atoll_id <> 0;
CREATE INDEX members_dim ON members(dimension_id);
CREATE INDEX series_members_member ON series_members(member_id);
CREATE VIEW series_full AS
  SELECT s.*, t.code AS theme_code, t.name AS theme, c.code AS category_code, c.path AS category_path, src.name AS source_name, src.attribution,
         a.name AS atoll, i.name AS island, y.number AS table_number,
         pf.code AS first_period, pl.code AS last_period
  FROM series s
  LEFT JOIN themes t ON t.id = s.theme_id LEFT JOIN categories c ON c.id = s.category_id
  LEFT JOIN sources src ON src.id = s.source_id LEFT JOIN atolls a ON a.id = s.atoll_id
  LEFT JOIN islands i ON i.id = s.island_id LEFT JOIN yearbook_tables y ON y.id = s.table_id
  LEFT JOIN periods pf ON pf.id = s.first_period_id LEFT JOIN periods pl ON pl.id = s.last_period_id;
CREATE VIEW observations_full AS
  SELECT s.series_id, s.name, s.unit, p.code AS period, p.frequency, p.year, p.quarter, p.month, p.day,
         a.code AS atoll_code, a.name AS atoll, i.name AS island, d.name AS breakdown, m.name AS item,
         d2.name AS breakdown2, m2.name AS item2, o.value, o.edition, o.flag
  FROM observations o JOIN series s ON s.sid = o.sid JOIN periods p ON p.id = o.period_id
  LEFT JOIN atolls a ON a.id = o.atoll_id LEFT JOIN islands i ON i.id = o.island_id
  LEFT JOIN members m ON m.id = o.member_id LEFT JOIN dimensions d ON d.id = m.dimension_id
  LEFT JOIN members m2 ON m2.id = o.member2_id LEFT JOIN dimensions d2 ON d2.id = m2.dimension_id;
CREATE VIEW series_dimensions AS
  SELECT sm.sid, s.series_id, s.code, sm.position, d.name AS dimension, m.name AS member
  FROM series_members sm JOIN members m ON m.id = sm.member_id JOIN dimensions d ON d.id = m.dimension_id
  JOIN series s ON s.sid = sm.sid;
"""


# ----------------------------------------------------------------------------- periods
def norm_period(raw, freq):
    raw = str(raw)
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", raw)
    if m:
        y, mo = m.group(1), int(m.group(2))
        return {"A": y, "Q": f"{y}-Q{(mo - 1) // 3 + 1}", "M": f"{y}-{mo:02d}"}.get(freq, raw)
    return raw


def period_row(code):
    """code -> (frequency, year, quarter, month, day, start, end) or None if not a period."""
    if re.fullmatch(r"\d{4}", code):
        y = int(code)
        return ("A", y, None, None, None, f"{y}-01-01", f"{y}-12-31")
    m = re.fullmatch(r"(\d{4})-Q([1-4])", code)
    if m:
        y, q = int(m.group(1)), int(m.group(2))
        return ("Q", y, q, None, None, f"{y}-{3 * q - 2:02d}-01", f"{y}-{3 * q:02d}-{monthrange(y, 3 * q)[1]:02d}")
    m = re.fullmatch(r"(\d{4})-(\d{2})", code)
    if m and 1 <= int(m.group(2)) <= 12:
        y, mo = int(m.group(1)), int(m.group(2))
        return ("M", y, (mo - 1) // 3 + 1, mo, None, f"{y}-{mo:02d}-01", f"{y}-{mo:02d}-{monthrange(y, mo)[1]:02d}")
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", code)
    if m:
        y, mo, d = map(int, m.groups())
        return ("D", y, (mo - 1) // 3 + 1, mo, d, code, code)
    m = re.fullmatch(r"(\d{4})/(\d{2})", code)
    if m:
        y = int(m.group(1))
        return ("F", y, None, None, None, None, None)
    return None


def today_period(freq, today):
    return {"A": str(today.year), "Q": f"{today.year}-Q{(today.month - 1) // 3 + 1}",
            "M": f"{today.year}-{today.month:02d}", "D": today.isoformat()}.get(freq, today.isoformat())


def is_stale(last, freq, today):
    try:
        y = int(last[:4])
    except ValueError:
        return False
    if freq == "A":
        return y < today.year - 2
    if freq in ("Q", "M"):
        mo = int(last[6]) * 3 if freq == "Q" else int(last[5:7])
        return (today.year - y) * 12 + today.month - mo > 18
    if freq == "D":
        return (today - date.fromisoformat(last[:10])).days > 120
    return False


# ----------------------------------------------------------------------------- labels -> places and dimensions
SEXES = {"male": "Male", "males": "Male", "men": "Male", "female": "Female", "females": "Female",
         "women": "Female", "both sexes": "Both sexes"}
MONTH_NAMES = ["january", "february", "march", "april", "may", "june", "july", "august", "september",
               "october", "november", "december"]
REGIONS = {"europe", "asia", "africa", "americas", "america", "oceania", "middle east", "south asia", "saarc",
           "other europe", "other asia", "other americas", "other africa", "other oceania", "other middle east"}
COUNTRY_LIST = ("Austria|Belgium|Czech Republic|Denmark|Finland|France|Germany|Greece|Hungary|Ireland|Israel|Italy|"
                "Netherlands|Norway|Poland|Portugal|Russia|Slovakia|Slovenia|Spain|Sweden|Switzerland|Turkey|Ukraine|"
                "United Kingdom|UK|U.K.|Bangladesh|China|India|Indonesia|Japan|South Korea|Korea|Malaysia|Pakistan|"
                "Philippines|Singapore|Sri Lanka|Thailand|Taiwan|Brazil|Canada|USA|U.S.A.|United States|South Africa|"
                "Australia|New Zealand|Kuwait|Lebanon|Saudi Arabia|United Arab Emirates|UAE|Tanzania|Kenya|Nepal|"
                "Bhutan|Myanmar|Vietnam|Hong Kong|Egypt|Qatar|Oman|Bahrain|Iran|Mauritius|Seychelles|Afghanistan|"
                "Kazakhstan|Uzbekistan|Mexico|Argentina").split("|")
COUNTRIES = {c.lower(): c for c in COUNTRY_LIST}
COUNTRY_IN = re.compile(r"\b(?:from|to|in|of|by)\s+(" + "|".join(sorted((re.escape(c.lower()) for c in COUNTRY_LIST
                                                                           if len(c) > 3), key=len, reverse=True)) + r")\b")
HEADER_DIMS = [
    (r"\batoll|\bisland|\blocality|\bplace\b|\bward", "PLACE"),
    (r"nationalit|\bcountry|\bcountries|\bmarket", "Country"),
    (r"^\s*month", "Month (in label)"), (r"\bage\b|age group", "Age group"),
    (r"\bisic\b|industry|economic activit", "Industry"),
    (r"offen[cs]e|type of cases?|abuse|crime", "Type of case"),
    (r"vehicle", "Vehicle type"), (r"training|course|programme", "Course"),
    (r"occupation", "Occupation"), (r"\bdisease|illness|cause of", "Disease / cause"),
    (r"^\s*(particulars|items?|description|indicators?|category|categories|type)\s*$", "Item"),
]
LEGACY_DV = re.compile(r"[a-z][A-Z]|w.*w|^(cn|cf|cm|cS|cw)|wq|qw")
ATOLL_BY_NAME = atoll_lookup()


def clean(t):
    return re.sub(r"\s+", " ", re.sub(r"(\s*\bin numbers\b)+", "", t, flags=re.I)).strip(" :.-*")


def is_dhivehi(t):
    """Thaana script, or Dhivehi typed in a legacy Latin-mapped font ('egcnirevurutwf')."""
    if THAANA.search(t):
        return True
    toks = re.findall(r"[A-Za-z]{4,}", t)
    return bool(toks) and sum(bool(LEGACY_DV.search(x)) for x in toks) / len(toks) >= 0.5


YEARS = re.compile(r"(?:\b(?:as at end(?: of)?|as at|as of|end of|at end|dec(?:ember)?|jan(?:uary)?|june?|by)\s+)?\b(?:19|20)\d{2}"
                   r"(?:\s*(?:[-–/]|to)\s*(?:(?:19|20)?\d{2}))?(?:\s*(?:end|\(end[^)]*\)?|\(p\)|p))?", re.I)


def table_topic(title):
    """'Table 10.1: FLOW OF TOURISTS BY NATIONALITY, 2019 - 2024' -> 'Flow of tourists by nationality'
    so the same table from different editions (and renumbered) shares one category."""
    t = re.sub(r"^table\s*[\d.a-z]*\s*[:.-]?\s*", "", title, flags=re.I)
    t = YEARS.sub(" ", t)
    t = re.sub(r"\(\s*\)|\(\s*e(?:n|nd)?\b[^)]*$", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" ,;:-–(")
    t = re.sub(r"\s+,", ",", t)
    t = re.sub(r",\s*(by|and|in)\b", r" \1", t)
    t = re.sub(r",(?=\S)", ", ", t)
    t = re.sub(r",\s*(?=\()", " ", t)
    if sum(c.isupper() for c in t) > 0.6 * max(1, sum(c.isalpha() for c in t)):
        t = t.lower()
    return (t[:1].upper() + t[1:]) if t else title


UNIT_WORDS = re.compile(r"\d|%|\b(millimet|centimet|degree|celsius|hour|day|number|percent|per ?cent|mvr|rufiyaa|us\$|"
                        r"usd|million|thousand|billion|tonne|gwh|kwh|litre|index)", re.I)


def title_places(title, places):
    """'Rainfall by month, 1975-2025 (HDh. Hanimaadhoo) - (Millimetres)'
       -> ('Rainfall by month, 1975-2025', ['HDh. Hanimaadhoo'], 'Millimetres').
    A place in brackets is taken out of the table title so every station's table shares one topic;
    the place goes onto each series instead."""
    found, unit = [], ""
    def repl(m):
        nonlocal unit
        inner = re.sub(r"\s+", " ", m.group(1)).strip()
        if not inner:
            return " "
        if UNIT_WORDS.search(inner) and not re.search(r"[A-Z][a-z]*\.\s*[A-Z]", inner):
            unit = unit or inner
            return " "
        a, isl, _ = facets([inner], "mbs", places)
        m2 = re.fullmatch(r"([A-Za-z]{1,3})\s*\.\s*(\S.*)", inner)
        if not a and m2:                               # 'GDH. KAADEDHDHOO', 'S.GAN', 'L . KADHDHOO'
            code = next((c for c, *_ in ATOLLS if c.lower() == m2.group(1).lower()), None)
            if code:
                a = code
        if a and a not in ("MV",):
            pretty = re.sub(r"\s*\.\s*", ". ", inner).strip()
            pretty = " ".join(w if (len(w) <= 3 and w.rstrip(".").isalpha() and not w.rstrip(".").isupper()) else w.capitalize()
                              for w in pretty.split()) if inner.isupper() else pretty
            pretty = re.sub(r"^([A-Za-z]{1,3})\.", lambda x: next((c for c, *_ in ATOLLS if c.lower() == x.group(1).lower()), x.group(1)) + ".", pretty)
            found.append(pretty.replace("Male", "Malé").replace("MalÉ", "Malé").replace("Malé'", "Malé"))
            return " "
        return m.group(0)
    rest = re.sub(r"\(([^()]*)\)", repl, title)
    rest = re.sub(r"\s+", " ", re.sub(r"\s*[-–]\s*(?=[-–]|$)", "", rest)).strip(" -–,")
    return rest, found, unit


def header_dim(t):
    low = t.lower()
    for pat, dim in HEADER_DIMS:
        if re.search(pat, low):
            return dim
    return None


class Places:
    def __init__(self):
        self.island_index = {}           # key -> [(atoll_code, island name)]
        for code, names in ISLANDS.items():
            for n in names.split(", "):
                self.island_index.setdefault(island_key(n), []).append((code, n))

    def atoll(self, t, strong):
        k = t.lower().strip().rstrip(".")
        k = re.sub(r"\s+atoll$", "", k)
        code = ATOLL_BY_NAME.get(k) or ATOLL_BY_NAME.get(t.strip())
        if not code:
            for c, *_ in ATOLLS:
                if t.strip() == c:
                    code = c
        if code and code in WEAK_CODES and len(t.strip()) == 1 and not strong:
            return None
        if code == "MLE" and t.strip().lower() == "male" and not strong:   # plain 'Male' is a sex
            return None
        return code

    def island(self, t, atoll_code=None):
        cands = self.island_index.get(island_key(t), [])
        if atoll_code:
            cands = [c for c in cands if c[0] == atoll_code] or ([] if atoll_code not in ("MV", "ATL") else cands)
        return cands[0] if len(cands) == 1 else None


def facets(parts, source, places):
    """Label / path parts -> (atoll_code, island (code, name) or None, [(dimension, member, is_total)])."""
    atoll, island, dims, ctx = None, None, [], None
    parts = [clean(p) for p in parts]
    parts = [p for p in parts if p and not is_dhivehi(p)]
    for i, t in enumerate(parts):
        hd = header_dim(t) if source == "mbs" and len(t) <= 60 else None
        if hd:
            ctx = hd
            continue
        low = t.lower()
        geo = ctx == "PLACE"
        # 'HA Baarah' / 'L. Gan' in one part
        m = re.match(r"^([A-Za-z]{1,3})[.\s]+(\S.*)$", t)
        if m and places.atoll(m.group(1), True) and places.island(m.group(2), places.atoll(m.group(1), True)):
            atoll = places.atoll(m.group(1), True)
            island = places.island(m.group(2), atoll)
            continue
        nxt = parts[i + 1] if i + 1 < len(parts) else ""
        code = places.atoll(t, strong=geo)
        if not code and places.atoll(t, strong=True) and nxt and places.island(nxt, places.atoll(t, True)):
            code = places.atoll(t, True)          # weak code confirmed by the island after it
        if code:
            atoll = code
            continue
        isl = places.island(t, atoll)
        if isl and (geo or source == "mma" or len(t) > 4 or (atoll and isl[0] == atoll)):
            island, atoll = isl, isl[0]
            continue
        if low in ("total", "grand total", "all"):
            dims.append(("Total", "Total", 1))
            continue
        if low in SEXES and not geo:
            dims.append(("Sex", SEXES[low], int(low == "both sexes")))
            continue
        if re.fullmatch(r"[a-z]{3,9}\.?", low) and low[:3] in [x[:3] for x in MONTH_NAMES] and \
                (low.rstrip(".") in MONTH_NAMES or len(low.rstrip(".")) == 3 or low.startswith("sept")):
            dims.append(("Month (in label)", MONTH_NAMES[[x[:3] for x in MONTH_NAMES].index(low[:3])].title(), 0))
            continue
        if low in REGIONS:
            dims.append(("World region", t, 0))
            continue
        base = re.sub(r"\s+\d+$", "", low)
        if base in COUNTRIES:
            dims.append(("Country", COUNTRIES[base], 0))
            continue
        cm = COUNTRY_IN.search(" " + low + " ")
        if cm:
            dims.append(("Country", COUNTRIES[cm.group(1)], 0))
            if source == "mma":
                continue
        if source == "mbs":
            dims.append(("Other place" if geo else (ctx or "Item"), t, 0))
    if island and not atoll:
        atoll = island[0]
    return atoll, island, dims


# ----------------------------------------------------------------------------- build
class Tree:
    def __init__(self, db):
        self.db, self.ids = db, {}

    def get(self, theme, source_id, parts):
        parent, path, cid = None, theme, None
        for depth, name in enumerate(parts, 1):
            path = f"{path} › {name}"
            cid = self.ids.get(path)
            if cid is None:
                cid = self.db.execute("INSERT INTO categories(parent_id, theme_id, source_id, name, depth, path) "
                                      "VALUES (?,?,?,?,?,?)", (parent, THEME_ID[theme], source_id, name, depth, path)).lastrowid
                self.ids[path] = cid
            parent = cid
        return cid


def build(data, out, today, ids_path=None, assign=False):
    tmp = out / "statistics.db.tmp"
    out.mkdir(parents=True, exist_ok=True)
    if tmp.exists():
        tmp.unlink()
    db = sqlite3.connect(tmp)
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO themes(id, code, name) VALUES (?,?,?)", [(i, THEME_CODE[n], n) for i, n in THEMES])
    db.executemany("INSERT INTO sources VALUES (?,?,?,?,?)", [
        ("mma", "Maldives Monetary Authority Statistics Database", "https://database.mma.gov.mv/",
         "https://database.mma.gov.mv/api/terms", "Data: Maldives Monetary Authority Statistics Database"),
        ("mbs", "Maldives Bureau of Statistics, Statistical Yearbook", "https://statisticsmaldives.gov.mv/yearbook/",
         None, "Data: Maldives Bureau of Statistics, Statistical Yearbook"),
        ("manual", "Entered by hand from published documents", None, None,
         "Data: entered by statistics.mv from the publication named with each series")])
    atoll_id = {}
    for code, name, official, kind in ATOLLS:
        atoll_id[code] = db.execute("INSERT INTO atolls(code, name, official_name, kind) VALUES (?,?,?,?)",
                                    (code, name, official, kind)).lastrowid
    island_id = {}
    for code, names in ISLANDS.items():
        for n in names.split(", "):
            island_id[(code, n)] = db.execute("INSERT INTO islands(atoll_id, name, kind) VALUES (?,?,?)",
                                              (atoll_id[code], n, "ward" if code == "MLE" else "island")).lastrowid
    places = Places()
    tree = Tree(db)
    ids = Registry(ids_path)
    pending, search_rows = [], {}
    period_id, dims_id, mem_id, ytables = {}, {}, {}, {}

    def pid(code):
        if code not in period_id:
            row = period_row(code)
            if not row:
                return None
            period_id[code] = db.execute("INSERT INTO periods(code, frequency, year, quarter, month, day, start_date, "
                                         "end_date) VALUES (?,?,?,?,?,?,?,?)", (code, *row)).lastrowid
        return period_id[code]

    def member(dim, name, tot):
        if dim not in dims_id:
            dims_id[dim] = db.execute("INSERT INTO dimensions(name) VALUES (?)", (dim,)).lastrowid
        k = (dims_id[dim], name)
        if k not in mem_id:
            mem_id[k] = db.execute("INSERT INTO members(dimension_id, name, is_total) VALUES (?,?,?)",
                                   (dims_id[dim], name, tot)).lastrowid
        return mem_id[k]

    def ytable(number, theme, title, edition):
        k = (number, title)
        if k not in ytables:
            ytables[k] = db.execute("INSERT INTO yearbook_tables(number, theme_id, title, latest_edition) VALUES (?,?,?,?)",
                                    (number, THEME_ID[theme], title, edition)).lastrowid
        return ytables[k]

    sid = 0
    overlay = Overlay(data)                            # figures corrected or added by hand (import_data.py)
    stats = {"mma": 0, "mbs": 0, "manual": 0, "obs": 0, "projected_series": 0, "discontinued": 0, "with_place": 0, "with_island": 0}

    def add(code, source, ref, theme, cat_parts, name, full_name, unit, freq, obs, updated, edition, orig,
            facet_parts, flagged_disc=False, table=None, place=None, horizon=5):
        nonlocal sid
        obs = sorted(o for o in obs if o[1] is not None and period_row(o[0]) and 1900 <= int(o[0][:4]) <= today.year + horizon)
        if not obs:
            return
        sid += 1
        tp = today_period(freq, today)
        rows, proj = [], False
        for period, value, ed in obs:
            flag = "p" if period > tp or (freq == "A" and period[:4] == str(today.year)) else None
            proj |= flag == "p"
            if ed:
                db.execute("INSERT OR IGNORE INTO editions(year) VALUES (?)", (ed,))
            rows.append((sid, pid(period), value, ed, flag, period))
        a, isl, dims = facets(facet_parts, source, places)
        if place in atoll_id:                          # the source says which atoll or region
            a, isl = place, (isl if isl and isl[0] == place else None)
        oa, oi = atoll_id.get(a, 0), (island_id.get(isl, 0) if isl else 0)
        db.executemany("INSERT OR REPLACE INTO observations VALUES (?,?,?,?,?,?,?,?,?)",
                       [(r[0], r[1], oa, oi, 0, 0, r[2], r[3], r[4]) for r in rows])
        actual = [r for r in rows if not r[4]] or rows
        status = "discontinued" if flagged_disc or is_stale(actual[-1][5], freq, today) else "active"
        series_id = code                               # final ID is given once every series is in (see below)
        pending.append((THEME_ID[theme], " › ".join(cat_parts).lower(), source != "mma",
                        int(code[4:]) if code[4:].isdigit() else 0, (a or "~"), name.lower(), code, theme,
                        Registry.fingerprint(source, theme, cat_parts, full_name, freq), sid))
        db.execute("""INSERT INTO series(sid, series_id, code, source_id, source_ref, theme_id, category_id, table_id, atoll_id,
                      island_id, name, full_name, unit, frequency, first_period_id, last_period_id, n_obs, last_value,
                      prev_value, updated_at, latest_edition, status, has_projection, original_source)
                      VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (sid, series_id, code, source, ref, THEME_ID[theme], tree.get(theme, source, cat_parts), table,
                    atoll_id.get(a), island_id.get(isl) if isl else None, name, full_name, unit or None, freq,
                    rows[0][1], rows[-1][1], len(rows), actual[-1][2], actual[-2][2] if len(actual) > 1 else None,
                    updated, edition, status, int(proj), orig))
        seen = []
        for dim, mem, tot in dims:
            m = member(dim, mem, tot)
            if m not in seen:
                seen.append(m)
                db.execute("INSERT INTO series_members VALUES (?,?,?,0)", (sid, len(seen), m))
        if table:
            for ed in {r[3] for r in rows if r[3]}:
                db.execute("INSERT OR IGNORE INTO table_editions VALUES (?,?)", (table, ed))
        place = " ".join(x for x in ([dict((c, n) for c, n, *_ in ATOLLS).get(a, "")] + ([isl[1]] if isl else [])) if x)
        search_rows[code] = [code, None, name, full_name, " ".join(cat_parts) + " " + theme, place]
        stats[source] += 1
        stats["obs"] += len(rows)
        stats["projected_series"] += proj
        stats["discontinued"] += status == "discontinued"
        stats["with_place"] += a is not None
        stats["with_island"] += isl is not None

    def add_curated(c):
        """One curated series: values for many periods and places."""
        nonlocal sid
        obs = [o for o in c["obs"] if period_row(o[0]) and 1900 <= int(o[0][:4]) <= today.year + c.get("horizon", 5)]
        if not obs:
            return
        sid += 1
        rows, eds, items, items2 = [], set(), {}, {}
        dim, dim2 = c.get("dim") or "Item", c.get("dim2") or "Sex"
        tot = lambda n: int(bool(re.match(r"(all |both sexes$|(grand )?total|gdp at market prices$)", n.lower())))
        used = {o[3] for o in obs}
        for n in c.get("order") or []:                     # breakdown items in a set order (e.g. industry tree)
            if n in used and n not in items:
                items[n] = member(dim, n, tot(n))
        used2 = {o[4] for o in obs}
        for n in c.get("order2") or []:                    # second breakdown (e.g. sex) in its order
            if n in used2 and n not in items2:
                items2[n] = member(dim2, n, tot(n))
        for per, atoll, isl, mem, mem2, value, ed in obs:
            if ed:
                eds.add(ed)
            if mem and mem not in items:
                items[mem] = member(dim, mem, tot(mem))
            if mem2 and mem2 not in items2:
                items2[mem2] = member(dim2, mem2, tot(mem2))
            end = period_row(per)[6]
            rows.append((sid, pid(per), atoll_id.get(atoll, 0) if atoll else 0,
                         island_id.get((atoll, isl), 0) if isl else 0, items.get(mem, 0), items2.get(mem2, 0),
                         value, ed, "p" if end and end > today.isoformat() else None))
        for ed in eds:
            db.execute("INSERT OR IGNORE INTO editions(year) VALUES (?)", (ed,))
        db.executemany("INSERT OR IGNORE INTO series_sources VALUES (?, ?)", [(sid, c) for c in c.get("sources_used", [])])
        db.executemany("INSERT OR REPLACE INTO observations VALUES (?,?,?,?,?,?,?,?,?)", rows)
        lv = c.get("levels") or {}
        for pos, (n, m) in enumerate(list(items.items()) + list(items2.items()), 1):
            db.execute("INSERT INTO series_members VALUES (?,?,?,?)", (sid, pos, m, lv.get(n, 0)))
        freqs = sorted({period_row(o[0])[0] for o in obs}, key="DMQAF".index)
        cnt = {f: sum(1 for o in obs if period_row(o[0])[0] == f) for f in freqs}
        main = c.get("main_frequency") if c.get("main_frequency") in freqs else \
            max(freqs, key=lambda f: (cnt[f], -"DMQAF".index(f)))              # the frequency with most values
        mine = sorted((o for o in obs if period_row(o[0])[0] == main), key=lambda o: o[0])
        places_ = {(o[1], o[2]) for o in obs if o[1]}
        status = "discontinued" if is_stale(mine[-1][0], main, today) else "active"
        code = f"cur-{THEME_CODE[c['theme']].lower()}-{c['key']}"
        cat_parts = [c["category"]]
        one = next(iter(places_)) if len(places_) == 1 else None
        db.execute("""INSERT INTO series(sid, series_id, code, source_id, source_ref, theme_id, category_id, atoll_id,
                      island_id, name, full_name, unit, description, frequency, frequencies, year_value, n_locations,
                      first_period_id, last_period_id, n_obs, updated_at, latest_edition, status, has_projection,
                      original_source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (sid, code, code, c.get("source_id", "mbs"), c.get("via", "Curated"), THEME_ID[c["theme"]], tree.get(c["theme"], "mbs", cat_parts),
                    atoll_id.get(one[0]) if one else None, island_id.get(one) if one and one[1] else None,
                    c["name"], f"{c['category']} › {c['name']}", c["unit"], c.get("about"), main, ",".join(freqs),
                    c.get("year_value"), len(places_), pid(mine[0][0]), pid(mine[-1][0]), len(rows), None,
                    max(eds) if eds else None, status, int(any(r[-1] == "p" for r in rows)),
                    c.get("source") or "Maldives Bureau of Statistics"))
        pending.append((THEME_ID[c["theme"]], c["category"].lower(), False, 0, "", c["name"].lower(), code, c["theme"],
                        Registry.fingerprint("curated", c["theme"], cat_parts, c["name"], main), sid))
        pl = " ".join(sorted({dict((a, n) for a, n, *_ in ATOLLS).get(a, "") + (" " + i if i else "") for a, i in places_}))
        search_rows[code] = [code, None, c["name"], f"{c['category']} › {c['name']}", f"{c['category']} {c['theme']}", pl]
        stats["mbs"] += 1
        stats["obs"] += len(rows)

    # --- MMA
    curated_docs = {t: [] for t in CURATED}
    for f in sorted((data / "series").glob("*.json"), key=lambda p: int(p.stem) if p.stem.isdigit() else 0):
        d = json.loads(f.read_text(encoding="utf-8"))
        overlay.patch(f"mma-{d['id']}", d)
        path = d.get("path") or [d.get("sector", ""), d.get("category", "")]
        freq = FREQ.get((d.get("frequency") or "").lower(), "M")
        if mma_theme(path, d.get("name")) in curated_docs:           # MMA series of a curated theme
            curated_docs[mma_theme(path, d.get("name"))].append(dict(
                d, mma=True, frequency=freq, table_source=", ".join(d.get("source") or []) or "Maldives Monetary Authority",
                data=[{"period": norm_period(p["date"], freq), "value": p.get("value")} for p in d.get("data", [])]))
            continue
        name = re.sub(r"\)s$", ")", d.get("name") or f"Series {d['id']}")
        add(f"mma-{d['id']}", "mma", str(d["id"]), mma_theme(path), [x for x in path[1:] if x] or ["Other"], name,
            " › ".join([x for x in path[1:] if x] + [name]), d.get("unit") or "", freq,
            [(norm_period(p["date"], freq), p.get("value"), None) for p in d.get("data", [])],
            d.get("updated_at") or d.get("last_updated_at"), None, ", ".join(d.get("source") or []),
            [x for x in path[2:] if x] + [name], bool(d.get("discontinued")))

    # --- MBS Yearbook
    for f in sorted((data / "mbs" / "series").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        overlay.patch(f"mbs-{d['id']}", d)
        tid = str(d.get("table", ""))
        try:
            ch, sub = int(tid.split(".")[0]), int(re.sub(r"\D", "", tid.split(".")[1]) or 0)
        except (ValueError, IndexError):
            ch, sub = 0, 0
        theme = "Higher Education" if ch == 7 and sub >= 24 else MBS_CHAPTER.get(ch, "Population")
        if d.get("theme") in THEME_ID:                 # Statistical Archive tables carry their theme
            theme = d["theme"]
        if CURATED_INTO.get(theme, theme) in curated_docs:   # built as curated series below
            curated_docs[CURATED_INTO.get(theme, theme)].append(d)
            continue
        title = d.get("title") or ""
        title = title if title and not is_dhivehi(title) else f"Table {tid}"
        title, tplaces, tunit = title_places(title, places)
        label_parts = [p for p in (d.get("label") or "").split(" › ") if p and not is_dhivehi(clean(p))
                       and not re.match(r"(?i)^\s*table\s*[\d.]+[a-z]?\s*[:.\-–]", p)]   # a repeated table heading
        label = " › ".join(clean(p) for p in label_parts) or title
        unit = "%" if re.search(r"\(%\)|\bper ?cent|percentage", f"{title} {label}", re.I) else tunit.lower()
        if tplaces:                                    # the place from the title leads the series name
            label_parts = tplaces + label_parts
            label = " › ".join(tplaces + [label])
        ref = f"Archive {tid}" if d.get("archive") else tid
        add(f"mbs-{d['id']}", "mbs", ref, theme, [title if title.startswith("Table ") else table_topic(title)],
            label, f"{title} › {label}", unit, "M" if d.get("frequency") == "Monthly" else "A",
            [(str(p["period"]), p.get("value"), p.get("edition")) for p in d.get("data", [])],
            None, d.get("latest_edition"),
            d.get("table_source") or ("Maldives Bureau of Statistics" + (", Statistical Archive" if d.get("archive") else "")),
            label_parts,
            table=ytable(ref, theme, title, d.get("latest_edition")))

    # --- curated series: one series per measure, values tied to period and place
    stats["curated"] = {}
    for f in sorted((data / "portal" / "series").glob("*.json")):     # portal tables of curated themes
        d = json.loads(f.read_text(encoding="utf-8"))
        overlay.patch(f"mbs-{d['id']}", d)
        th = d.get("theme") if d.get("theme") in THEME_ID else "National Accounts"
        if th in curated_docs:
            curated_docs[th].append(dict(d, portal=True))
    for f in sorted((data / "manual" / "series").glob("*.json")):     # monthly GDP releases (MIEG) entered by hand
        d = json.loads(f.read_text(encoding="utf-8"))
        if d.get("theme") == "National Accounts" and d.get("table", "").startswith("Monthly GDP") \
                and "National Accounts" in curated_docs:
            curated_docs["National Accounts"].append(dict(d, manual=True))
    for theme, docs in curated_docs.items():
        made, report = curate(theme, docs) if docs else ([], {})
        for c in made:
            add_curated(c)
        stats["curated"][theme] = report

    # --- MBS Data Explorer Portal
    for f in sorted((data / "portal" / "series").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        theme = d.get("theme") if d.get("theme") in THEME_ID else "National Accounts"
        if theme in curated_docs:
            continue
        overlay.patch(f"mbs-{d['id']}", d)
        parts = [p for p in d["label"].split(" › ") if p]
        add(f"mbs-{d['id']}", "mbs", "Data portal", theme, [d["table"]], d["label"], f"{d['title']} › {d['label']}",
            d.get("unit") or "", d.get("frequency") or "A",
            [(norm_period(str(p["period"]).replace("Q", "-Q") if re.fullmatch(r"\d{4}Q[1-4]", str(p["period"])) else str(p["period"]), d.get("frequency")),
              p.get("value"), None) for p in d.get("data", [])],
            None, None, d.get("source") or "Maldives Bureau of Statistics, Data Explorer Portal", parts, place=d.get("place"),
            horizon=60 if "projection" in d["table"].lower() else 5)

    # --- entered by hand (scripts/import_data.py)
    for f in sorted((data / "manual" / "series").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        if d.get("theme") == "National Accounts" and d.get("table", "").startswith("Monthly GDP"):
            continue                                   # the MIEG release: part of the curated GDP series (above)
        parts = [p for p in d["label"].split(" › ") if p]
        before = sid
        add(f"man-{d['id']}", "manual", d.get("reference") or "Entered by hand", d["theme"], [d["table"]], d["label"],
            f"{d['title']} › {d['label']}", d.get("unit") or "", d["frequency"],
            [(p["period"], p.get("value"), None) for p in d.get("data", [])],
            d.get("imported"), None, d["source"], parts, place=d.get("place"))
        if sid != before:                              # lineage: the website series is its own source series
            db.execute("INSERT OR IGNORE INTO series_sources VALUES (?, ?)", (sid, f"man-{d['id']}"))
    stats["manual_corrections"] = dict(overlay.applied)

    # --- permanent IDs. Categories first (in tree order), then series inside their category.
    cat_code = {}
    for cid, parent, theme_id_, path in db.execute(
            "SELECT id, parent_id, theme_id, path FROM categories ORDER BY theme_id, depth, path").fetchall():
        parent_code = cat_code.get(parent) or THEME_CODE[THEMES[theme_id_ - 1][1]]
        cat_code[cid] = ids.category(path, parent_code)
    db.executemany("UPDATE categories SET code = ? WHERE id = ?", [(c, i) for i, c in cat_code.items()])
    series_cat = dict(db.execute("SELECT sid, category_id FROM series").fetchall())
    known = [p for p in pending if p[6] in ids.by_code]
    for p in known + sorted(p for p in pending if p[6] not in ids.by_code):
        sid_pub = ids.series_id(p[6], p[8], cat_code[series_cat[p[9]]])
        db.execute("UPDATE series SET series_id = ? WHERE sid = ?", (sid_pub, p[9]))
        search_rows[p[6]][1] = sid_pub
    db.executemany("INSERT INTO series_search(code, series_id, name, full_name, category, place) VALUES (?,?,?,?,?,?)",
                   search_rows.values())
    stats["new_ids"] = {"categories": ids.new_cats, "series": ids.new_series}
    if assign and ids_path:
        ids.save()

    # --- counts
    db.executescript("""
      WITH RECURSIVE up(cid, anc) AS (
        SELECT category_id, category_id FROM series
        UNION ALL SELECT up.cid, c.parent_id FROM up JOIN categories c ON c.id = up.anc WHERE c.parent_id IS NOT NULL)
      UPDATE categories SET n_series = (SELECT COUNT(*) FROM up WHERE up.anc = categories.id);
      UPDATE themes SET n_series = (SELECT COUNT(*) FROM series WHERE theme_id = themes.id);
      UPDATE yearbook_tables SET n_series = (SELECT COUNT(*) FROM series WHERE table_id = yearbook_tables.id);
      UPDATE members SET n_series = (SELECT COUNT(*) FROM series_members WHERE member_id = members.id);
      UPDATE dimensions SET n_members = (SELECT COUNT(*) FROM members WHERE dimension_id = dimensions.id);
      UPDATE atolls SET n_islands = (SELECT COUNT(*) FROM islands WHERE atoll_id = atolls.id),
                        n_series = (SELECT COUNT(DISTINCT sid) FROM observations o WHERE o.atoll_id = atolls.id);
      UPDATE islands SET n_series = (SELECT COUNT(DISTINCT sid) FROM observations o WHERE o.island_id = islands.id);
    """)
    db.executemany("UPDATE editions SET url = ? WHERE year = ?",
                   [(f"https://statisticsmaldives.gov.mv/yearbook/{y}/" if y >= 2016 else None, y)
                    for (y,) in db.execute("SELECT year FROM editions").fetchall()])
    db.executescript(INDEXES)
    built = datetime.now(timezone.utc).isoformat(timespec="seconds")
    db.executemany("INSERT INTO meta VALUES (?,?)", [("built_at", built), ("schema_version", "4"),
                   ("series", str(stats["mma"] + stats["mbs"] + stats["manual"])), ("observations", str(stats["obs"]))])
    db.commit()
    db.execute("INSERT INTO series_search(series_search) VALUES ('optimize')")
    db.commit()
    for k, q in [("periods", "periods"), ("islands", "islands"), ("dimensions", "dimensions"), ("members", "members"),
                 ("yearbook_tables", "yearbook_tables"), ("categories", "categories")]:
        stats[k] = db.execute(f"SELECT COUNT(*) FROM {q}").fetchone()[0]
    db.execute("VACUUM")
    db.close()

    final = out / "statistics.db"
    tmp.replace(final)
    db = sqlite3.connect(final)
    tree_json = {"built_at": built,
                 "themes": [{"id": i, "name": n, "n": c} for i, n, c in db.execute("SELECT id, name, n_series FROM themes ORDER BY id")],
                 "categories": [{"id": i, "parent": p, "theme": t, "name": n, "n": c} for i, p, t, n, c in
                                db.execute("SELECT id, parent_id, theme_id, name, n_series FROM categories ORDER BY theme_id, path")],
                 "atolls": [{"id": i, "code": c, "name": n, "kind": k, "n": s} for i, c, n, k, s in
                            db.execute("SELECT id, code, name, kind, n_series FROM atolls ORDER BY id")]}
    db.close()
    (out / "tree.json").write_text(json.dumps(tree_json, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    chunk_dir = out / "chunks"
    if chunk_dir.exists():
        shutil.rmtree(chunk_dir)
    chunk_dir.mkdir()
    size, chunk, n = final.stat().st_size, 10 * 1024 * 1024, 0
    with open(final, "rb") as fh:
        while True:
            b = fh.read(chunk)
            if not b:
                break
            (chunk_dir / f"db.{n:03d}").write_bytes(b)
            n += 1
    (out / "config.json").write_text(json.dumps({"serverMode": "chunked", "requestChunkSize": 4096,
                                                 "databaseLengthBytes": size, "serverChunkSize": chunk,
                                                 "urlPrefix": "chunks/db.", "suffixLength": 3, "built_at": built}), encoding="utf-8")
    with open(final, "rb") as src, gzip.open(out / "statistics.db.gz", "wb", compresslevel=9) as dst:
        shutil.copyfileobj(src, dst)
    stats.update(size_mb=round(size / 1048576, 1), gz_mb=round((out / "statistics.db.gz").stat().st_size / 1048576, 1), chunks=n)
    return stats


def main():
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=here.parent / "public" / "data")
    ap.add_argument("--out", type=Path, default=here.parent / "public" / "db")
    ap.add_argument("--today", help="pretend today is this date (YYYY-MM-DD), for testing")
    ap.add_argument("--ids", type=Path, default=here.parent / "public" / "data" / "ids.json",
                    help="register of permanent category and series IDs")
    ap.add_argument("--assign-ids", action="store_true",
                    help="save IDs given to new series back to the register (run by the 'Assign series IDs' workflow)")
    args = ap.parse_args()
    stats = build(args.data, args.out, date.fromisoformat(args.today) if args.today else date.today(),
                  args.ids, args.assign_ids)
    print("Database built:", json.dumps(stats))


if __name__ == "__main__":
    main()

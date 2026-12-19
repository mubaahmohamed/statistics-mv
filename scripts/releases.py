"""Readers for monthly releases uploaded as they are published, so no template needs filling in:

  MIEG  Monthly Indicator of Economic Growth tables (Maldives Bureau of Statistics; Ministry of Finance and Public
        Enterprises): Table 1, monthly GDP at constant 2019 prices by industry, and Table 3, growth on the same month
        a year earlier.
  MIF   Maldives in Figures, monthly statistics: the release sheet (the first one, named like "Oct 2026"); one series
        for every row with figures. The other sheets (workings, checks) are not read.

scripts/import_data.py calls rows(workbook, file name) for every .xlsx file. It returns the importer's rows (theme,
table, name, unit, frequency, source, period, value, note) with action "release": a figure is added when new,
replaced when the release revised it and left alone when unchanged. It returns None when the workbook is neither
release.
"""
import re
from datetime import date, datetime

MONTH = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                     "dec"], 1)}
MIEG_SOURCE = ("Maldives Bureau of Statistics; Ministry of Finance and Public Enterprises, Monthly Indicator of "
               "Economic Growth")
MIEG_TABLES = {"TABLE 1": ("Monthly GDP (MIEG)", "MVR million"),
               "TABLE 3": ("Monthly GDP growth (MIEG)", "%")}
# Maldives in Figures sections: words in the heading -> (theme, short title, default unit, publishing agency)
MIF_SECTIONS = [
    ("tourism", ("Tourism", "Tourism", "Number", "Ministry of Tourism")),
    ("consumer price", ("Prices", "Consumer prices", "Index", "Maldives Bureau of Statistics")),
    ("public finance", ("Public Finance", "Public finance", "MVR million", "Ministry of Finance")),
    ("external trade", ("Foreign Trade & Balance of Payments", "External trade", "MVR million",
                        "Maldives Customs Service")),
    ("fisheries", ("Fisheries & Agriculture", "Fisheries", "'000 tonnes", "Ministry of Fisheries")),
    ("money and banking", ("Money & Banking", "Money and banking", "MVR million", "Maldives Monetary Authority")),
    ("external reserves", ("Foreign Trade & Balance of Payments", "External reserves", "USD million",
                           "Maldives Monetary Authority")),
    ("exchange rate", ("Foreign Trade & Balance of Payments", "Exchange rate", "MVR per USD",
                       "Maldives Monetary Authority")),
    ("prices", ("Prices", "Fuel prices", "MVR per litre", "Maldives Bureau of Statistics")),
    ("transport", ("Transport & Communication", "Transport", "Number", "Maldives Bureau of Statistics")),
    ("water", ("Electricity & Water", "Water and electricity", None, "Maldives Bureau of Statistics")),
    ("pension", ("Pension & Social Protection", "Pension", "Number", "Maldives Pension Administration")),
    ("offences", ("Law & Order", "Offences reported to police", "Number", "Maldives Police Service")),
    ("investment program", ("Public Finance", "Public Sector Investment Programme", "MVR million",
                            "Ministry of Finance")),
]
SUB_TABLES = ("Transport", "Water and electricity")   # sections whose inner headings become tables of their own
# a unit written in a label or a heading; the first match wins and the matched text is dropped from the name
UNITS = [
    (r"\(\s*in\s*'\s*000\s*cbm\s*\)", "'000 cubic metres"),
    (r"\(\s*in\s*'\s*000\s*kwh\s*\)", "'000 kWh"),
    (r"\(\s*in\s*'\s*000\s*metric\s*tons\s*\)|\(\s*'\s*000\s*mts?\s*\)", "'000 tonnes"),
    (r"\(\s*in\s*'\s*000\s*mvr\s*\)", "MVR thousand"),
    (r"\(\s*in\s*million\s*mvr\s*\)|\s*in\s+millions?\s+of\s+mvr", "MVR million"),
    (r"\(\s*us\$\s*mn\s*\)", "USD million"),
    (r"\s*-\s*rf\s*/\s*ltr", "MVR per litre"),
    (r"\(\s*(numbers|nos)\s*\)", "Number"),
]
SUB_ITEM = re.compile(r"^(ow;|of which|public$|private$|-)", re.I)   # a part of the row above it
HEADING = re.compile(r"^\d+\s*[-.]\s*[A-Z]{2}")                       # '1. TOURISM', '11- TRANSPORT'


def clean(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def number(v):
    """a figure in a value cell, or None for an empty, error ('#DIV/0!'), 'NA', '-' or other text cell"""
    if v is None or isinstance(v, (bool, datetime, date)):
        return None
    if isinstance(v, (int, float)):
        return None if v != v or v in (float("inf"), float("-inf")) else (int(v) if float(v).is_integer() else v)
    t = re.sub(r"[\s,]", "", str(v))
    if re.fullmatch(r"-?\d+(\.\d+)?", t):
        x = float(t)
        return int(x) if x.is_integer() else x
    return None


def month_of(v):
    """'Jan', 'January ', 'Sept', a date -> month number, or None"""
    if isinstance(v, (datetime, date)):
        return v.month
    t = clean(v)
    return MONTH.get(t.lower()[:3]) if t.isalpha() else None


def detect(wb):
    names = [s.strip().lower() for s in wb.sheetnames]
    head = " ".join(clean(c) for r in wb.worksheets[0].iter_rows(min_row=1, max_row=3, values_only=True)
                    for c in r if c is not None)
    if "table 1" in names and "table 3" in names and "MONTHLY GROSS DOMESTIC PRODUCT" in head.upper():
        return "mieg"
    if "maldives in figures" in head.lower():
        return "mif"
    return None


def rows(wb, filename):
    kind = detect(wb)
    return mieg_rows(wb, filename) if kind == "mieg" else mif_rows(wb, filename) if kind == "mif" else None


def row(ref, theme, table, name, unit, source, period, value, note):
    return (ref, {"action": "release", "theme": theme, "table": table, "name": name, "unit": unit,
                  "frequency": "M", "source": source, "period": period, "value": value, "note": note})


# ----------------------------------------------------------------------------- MIEG
def mieg_rows(wb, filename):
    out = []
    for ws in wb.worksheets:
        grid = [list(r) for r in ws.iter_rows(values_only=True)]
        title = clean(grid[0][0] if grid and grid[0] else "").upper()
        spec = next((v for k, v in MIEG_TABLES.items() if title.startswith(k + ":")), None)
        if not spec:
            continue
        table, unit = spec
        h = next((i for i, r in enumerate(grid[:10]) if any("industry" in clean(c).lower() for c in r[:3])), None)
        if h is None or h + 1 >= len(grid):
            raise ValueError(f"{ws.title}: no 'Industry / Economic Activity' header row")
        years, months = grid[h], grid[h + 1]
        periods, year = {}, None
        for j in range(2, max(len(years), len(months))):
            y = number(years[j]) if j < len(years) else None
            if y and 1990 <= y <= 2100:
                year = int(y)                   # merged over its 12 months: only the first cell holds the year
            m = month_of(months[j]) if j < len(months) else None
            if m and year:
                periods[j] = f"{year}-{m:02d}"
        for i, r in enumerate(grid[h + 2:], h + 3):
            name = clean(r[1] if len(r) > 1 else "")
            if not name or name.lower().startswith(("source", "note", "ministry")):
                continue
            for j, period in periods.items():
                v = number(r[j]) if j < len(r) else None
                if v is not None:
                    out.append(row(f"{ws.title}:{i}", "National Accounts", table, name, unit, MIEG_SOURCE, period,
                                   v, filename))
    return out


# ----------------------------------------------------------------------------- Maldives in Figures
def unit_of(label):
    return next((unit for pat, unit in UNITS if re.search(pat, label, re.I)), None)


def strip_label(label):
    """'1.3  Registered Bed capacity (Numbers)' -> 'Registered Bed capacity'"""
    s = re.sub(r"^\d+(\.\d+)*\.?\s*", "", clean(label))          # its number in the release
    s = re.sub(r"^-\s*", "", s)                                   # '- Subsidies'
    for pat, _ in UNITS:
        s = re.sub(pat, "", s, flags=re.I)
    return clean(s).rstrip(" :-*").strip()


def mif_rows(wb, filename):
    ws = wb.worksheets[0]
    grid = [list(r) for r in ws.iter_rows(values_only=True)]
    width = max((len(r) for r in grid), default=0)
    grid = [r + [None] * (width - len(r)) for r in grid]
    start = next((int(number(r[3])) for r in grid[:6] if number(r[3]) and 1990 <= number(r[3]) <= 2100), None)
    if not start:
        raise ValueError(f"{ws.title}: no year above the first month column")
    # The first month header (Jan, Feb, ... under the year row) gives every column its month. Each section repeats
    # the header, but its cells are not reliable (some hold dates such as 2025-01-23 or stray text): a section's
    # header only shows how far its months run.
    out, section, sub, parent, cols, seen, master = [], None, None, None, {}, set(), {}
    for i, r in enumerate(grid, 1):
        if month_of(r[3]) == 1 and month_of(r[4]) == 2:          # a month header
            if not master:
                year, prev = start, 0
                for j in range(3, width):
                    m = month_of(r[j])
                    if not m:
                        break                                     # the release's months end here: workings follow
                    year += m <= prev
                    master[j], prev = f"{year}-{m:02d}", m
            cols = {}
            for j in range(3, width):
                if j not in master or r[j] is None or not clean(r[j]):
                    break
                cols[j] = master[j]
            continue
        cell = next((c for c in r[:3] if c is not None and clean(c)), None)
        if cell is None or isinstance(cell, (int, float)):
            continue
        lab = clean(cell)
        figs = {p: number(r[j]) for j, p in cols.items() if number(r[j]) is not None}
        if HEADING.match(lab) and not figs:                       # a section; unknown ones (crimes, GDP) are skipped
            found = next((v for k, v in MIF_SECTIONS if k in lab.lower()), None)
            section, sub, parent = (found + (unit_of(lab),) if found else None), None, None
            continue
        if not section or lab.lower().startswith(("source", "(*)")):
            continue
        if re.match(r"(?i)^%\s*share", lab):
            continue        # shares of imports worked out from the rows above, as % in 2021 and as fractions since
        theme, title, default_unit, agency, section_unit = section
        if not figs:
            if "\n" not in str(cell) and len(lab) < 120:
                sub = (strip_label(lab), unit_of(lab))            # a heading inside the section
            continue
        name = strip_label(lab)
        unit = unit_of(lab)
        if SUB_ITEM.match(clean(re.sub(r"^\d+(\.\d+)*\.?\s*", "", lab))) and parent:
            name = f"{parent[0]}: {re.sub(r'(?i)^ow;\s*', 'of which ', name)}"
            unit = unit or parent[1]
        unit = unit or (sub[1] if sub else None) or section_unit or default_unit
        if re.search(r"%|\bchn\b|\bchange\b|inflation|dollarization", lab, re.I):
            unit = "%"
        if not SUB_ITEM.match(clean(lab)):
            parent = (name, unit)
        table = f"Maldives in Figures: {title}" + (f": {sub[0]}" if sub and title in SUB_TABLES else "")
        if (table, name) in seen:
            name = f"{name} (row {i})"
        seen.add((table, name))
        src = f"{agency}; published in Maldives in Figures ({clean(ws.title)})"
        for p, v in figs.items():
            out.append(row(f"{ws.title}:{i}", theme, table, name, unit, src, p, v, filename))
    m = re.fullmatch(r"([A-Za-z]{3})[a-z]*\s+(\d{4})", clean(ws.title))
    if m and m.group(1).lower() in MONTH and master:
        want = f"{m.group(2)}-{MONTH[m.group(1).lower()]:02d}"
        if max(master.values()) != want:
            raise ValueError(f"sheet {ws.title!r}: its months run to {max(master.values())}, not {want}")
    return out

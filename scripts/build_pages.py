#!/usr/bin/env python3
"""
Build the website's pages from the website database (scripts/build_db.py), as plain HTML and small JSON files.

    /                       home: headline figures, the themes, two charts, latest figures
    /theme/<CODE>/          every series of a theme, by category, with its latest value and a sparkline
    /series/<ID>/           one series: latest value, chart (frequency, location, breakdown, compare), values, sources,
                            downloads; /series/<ID>/data.json holds its values for the chart
    /search/, /search.json  search over every series (in the browser)
    /about/, /privacy/      text from site/about.html and site/privacy.html
    /coming-soon/           site/coming-soon.html (scripts/build_site.py puts it at / while COMING_SOON is set)
    /admin/                 the admin portal, served at admin.statistics.mv (functions/_middleware.js; noindex, not linked)
    /errors/                how to report an error and what happens next (approved reports show on their series page)
    /404.html, /sitemap.xml, /robots.txt

Every page works without JavaScript (latest value and values table are in the HTML); public/assets/series.js adds
the interactive chart, public/assets/search.js the search. Called by scripts/build_site.py.

Usage:  python3 scripts/build_pages.py --db dist/db/statistics.db --out dist [--data public/data]
"""
import argparse
import base64
import hashlib
import html
import json
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE_URL = "https://statistics.mv"
ADMIN_URL = "https://admin.statistics.mv"           # the admin portal's own address (functions/_middleware.js)
MMA_TERMS = "https://database.mma.gov.mv/api/terms"
THEME_ABOUT = {
    "GEO": "Sunshine, rainfall, temperature, wind; land area and population density by island.",
    "ENV": "Incidents and disaster-related cases by atoll; waste collected in Greater Malé.",
    "POP": "Census series since 1911, registered population, births, deaths, projections, marriages.",
    "HOU": "Buildings authorised and completed in Malé, by floor area and month.",
    "EMP": "Civil servants by rank, age, atoll, job type and salary.",
    "HEA": "Medical staff, outpatient and inpatient care, thalassaemia, reported diseases, immunisation.",
    "EDU": "Enrolment by level, grade, sector and atoll; schools and teachers; enrolment ratios.",
    "HED": "Technical education, higher-education institutions, graduates, scholarships and loans.",
    "LAW": "Logged cases by type and atoll, detainees, victims, police personnel.",
    "FIS": "Fish catch by species, month and vessel; tuna purchases; crop imports; farmers.",
    "TOU": "Arrivals by nationality and month, bed capacity and occupancy, resorts by atoll.",
    "TRA": "Airport passengers, flights and cargo; telecommunication services.",
    "ELW": "Electricity use and production, fuel use, water consumption in Greater Malé.",
    "PFI": "Revenue, spending, the fiscal balance and public debt.",
    "MON": "Central bank and banking surveys, interest rates, financial soundness, insurance.",
    "TRD": "Imports by country and product, exports, the balance of payments and external debt.",
    "NAC": "GDP by industry at constant and current prices, growth rates, shares, deflators.",
    "PRI": "Consumer Price Index by group and month, inflation for Malé and atolls, exchange rates.",
    "PEN": "Pension payouts and beneficiaries, contributions, social protection spending.",
    "HRT": "Human rights cases reported and completed.",
    "POL": "Registered parties, election spending, presidential and parliamentary results.",
}
# home page tiles: (series ID, label, how) - how: latest | year_total (sum of the last complete calendar year)
HEADLINES = [("POP.35.001", "Census population", "latest"), ("TOU.24.003", "Tourist arrivals", "year_total"),
             ("NAC.25.004", "Real GDP growth", "latest"), ("PRI.18.002", "Inflation", "latest")]
# home page charts: (series ID, title, text, first year shown)
FEATURED = [("TOU.24.003", "Tourist arrivals by month", "Seasonal peaks in the northern winter; the 2020 border "
             "closure and the recovery since.", None),
            ("PRI.18.002", "Inflation, change over 12 months", "Consumer prices in the Maldives, all items, since 2010.",
             "2010")]
# topics are listed in the order of the sector tree (their codes), except these, listed first in their theme
TOPICS_FIRST = {"NAC.25"}          # Gross Domestic Product before GDP in US Dollars and per Person


def topic_key(cats, cid):
    code = cats.get(cid, {}).get("code") or ""
    return (code not in TOPICS_FIRST, code)


FREQ_NAME = {"A": "Annual", "Q": "Quarterly", "M": "Monthly", "D": "Daily", "F": "Fiscal year"}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
e = html.escape


# ----------------------------------------------------------------------------- formatting
MOON = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>'
SUN = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4.5"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>'
MOON_JS = MOON.replace('"', '\\"')
SUN_JS = SUN.replace('"', '\\"')

def plabel(code):
    code = code or ""
    m = re.fullmatch(r"(\d{4})-(\d{2})", code)
    if m:
        return f"{MONTHS[int(m.group(2)) - 1]} {m.group(1)}"
    m = re.fullmatch(r"(\d{4})-Q([1-4])", code)
    if m:
        return f"Q{m.group(2)} {m.group(1)}"
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", code)
    if m:
        return f"{int(m.group(3))} {MONTHS[int(m.group(2)) - 1]} {m.group(1)}"
    return code


def fmt(v):
    """a number for people; the same rules as fmt() in public/assets/series.js"""
    if v is None:
        return "–"
    a = abs(v)
    dp = 0 if a >= 1000 or float(v).is_integer() else 1 if a >= 100 else 2
    return f"{v:,.{dp}f}".replace("-", "−")


def pct_unit(unit):
    return "%" in (unit or "") or re.search(r"\bper ?cent", unit or "", re.I) is not None


def value_html(v, unit):
    if not unit:
        return fmt(v)
    return f"{fmt(v)}%" if unit.strip() == "%" else f"{fmt(v)}<small>{e(unit)}</small>"


def change(cur, prev, unit):
    """-> (text, css class): percentage points for percentages, else percent change."""
    if cur is None or prev is None:
        return "", ""
    if pct_unit(unit):
        d = cur - prev
        txt = f"{fmt(abs(d))} pts"
    else:
        if prev == 0 or (prev < 0) != (cur < 0):
            return "", ""
        d = (cur - prev) / abs(prev) * 100      # the arrow follows the value: −1,260 to −1,036 is up
        txt = f"{fmt(abs(d)) if abs(d) < 1000 else 'over 999'}%"
    arrow = "▲" if d > 0 else "▼" if d < 0 else "■"
    return f"{arrow} {txt}", "up" if d > 0 else "down" if d < 0 else ""


def year_ago(code, freq):
    if freq == "A" and code.isdigit():
        return str(int(code) - 1)
    if freq in ("M", "Q"):
        return f"{int(code[:4]) - 1}{code[4:]}"
    return None


# ----------------------------------------------------------------------------- title case
SMALL_WORDS = {"a", "an", "the", "and", "but", "or", "nor", "for", "so", "yet", "as", "at", "by", "in", "of", "off",
               "on", "per", "to", "up", "via", "vs", "from", "into", "onto", "with"}
KEEP_LOWER = {"kg", "km", "mm", "ml", "m", "e.g.", "i.e.", "etc."}


def title_case(text):
    """Title Case for series names, headings and table titles: capitalise each word except short joining words
    (unless first, last or after a colon or dash); words that already hold a capital (GDP, IGMH, Malé, kWh) and units
    (kg, km) are left as they are; both halves of a hyphenated word are capitalised (In-Patients)."""
    if not text:
        return text
    parts = re.split(r"(\s+)", text)
    words = [i for i, w in enumerate(parts) if w.strip()]
    out, start = list(parts), True
    for n, i in enumerate(words):
        w = parts[i]
        lead = re.match(r"^[(\[\"'‘“]*", w).group()
        core = w[len(lead):]
        bare = re.sub(r"[^\w.'’%-]+$", "", core).lower()
        first_or_last = n == 0 or n == len(words) - 1 or start or bool(lead)
        if core.lower() in KEEP_LOWER or bare in KEEP_LOWER or re.search(r"[A-Z]", core[1:] if core else ""):
            new = core
        elif bare in SMALL_WORDS and not first_or_last:
            new = core.lower()
        else:
            new = "-".join(s[:1].upper() + s[1:] for s in core.split("-"))
            new = re.sub(r"^([A-Z]['’])([a-z])", lambda m: m[1] + m[2].upper(), new)   # A'level -> A'Level
        out[i] = lead + new
        start = bool(re.search(r"[:–—]$", w)) or w in ("-", "–", "—", "·")
    return "".join(out)


# ----------------------------------------------------------------------------- the data
class Series:
    def __init__(self, row):
        self.__dict__.update(row)
        self.obs = []          # (period code, period frequency, place key, member, member2, value, flag)

    def slice(self):
        """(period, value, flag) of the default view, oldest first."""
        d = self.default
        return [(p, v, fl) for p, pf, pa, m1, m2, v, fl in self.obs
                if pf == d["f"] and pa == d["a"] and m1 == d["m1"] and m2 == d["m2"]]


def load(db_path):
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    themes = [dict(r) for r in db.execute("SELECT * FROM themes ORDER BY id")]
    cats = {r["id"]: dict(r, name=title_case(r["name"])) for r in db.execute("SELECT * FROM categories")}
    atolls = {r["id"]: dict(r) for r in db.execute("SELECT * FROM atolls")}
    islands = {r["id"]: dict(r) for r in db.execute("SELECT * FROM islands")}
    members = {r["id"]: dict(r) for r in db.execute("SELECT * FROM members")}
    dims = {r["id"]: r["name"] for r in db.execute("SELECT * FROM dimensions")}
    periods = {r["id"]: dict(r) for r in db.execute("SELECT * FROM periods")}
    series = {}
    for r in db.execute("""SELECT s.*, pf.code AS first_period, pl.code AS last_period FROM series s
                           LEFT JOIN periods pf ON pf.id = s.first_period_id
                           LEFT JOIN periods pl ON pl.id = s.last_period_id"""):
        series[r["sid"]] = Series(dict(r))
    order = defaultdict(dict)
    for sid, pos, mid, lvl in db.execute("SELECT sid, position, member_id, level FROM series_members"):
        order[sid][mid] = (pos, lvl)
    lineage = defaultdict(list)
    for sid, code in db.execute("SELECT sid, source_code FROM series_sources"):
        lineage[sid].append(code)
    for sid, pid, aid, iid, m1, m2, v, fl in db.execute(
            "SELECT sid, period_id, atoll_id, island_id, member_id, member2_id, value, flag FROM observations"):
        p = periods[pid]
        series[sid].obs.append((p["code"], p["frequency"], (aid or 0, iid or 0), m1 or 0, m2 or 0, v, fl,
                                p["start_date"] or p["code"]))

    def place_label(k):
        aid, iid = k
        if iid and iid in islands:
            a = atolls.get(islands[iid]["atoll_id"], {})
            return f"{a['code']}. {islands[iid]['name']}" if a.get("code") else islands[iid]["name"]   # "HDh. Hanimaadhoo"
        if aid in atolls:                  # the whole country is "Maldives" (older databases call it "Republic")
            return "Maldives" if atolls[aid]["code"] == "MV" else atolls[aid]["name"]
        return ""

    def place_key(k):                      # order of locations: Maldives, then atolls and cities north to south, each
        aid, iid = k                       # followed by its islands
        lab = place_label(k)
        if lab == "Maldives":
            return (0, 0, 0, lab)
        if iid and iid in islands:
            return (1, islands[iid]["atoll_id"], 1, lab)
        return (1, aid, 0, lab) if aid in atolls else (2, 0, 0, lab)

    for s in series.values():
        s.obs.sort(key=lambda o: (o[7], o[0]))
        s.obs = [o[:7] for o in s.obs]
        s.theme = themes[s.theme_id - 1]
        s.name = title_case(s.name)
        s.category = cats.get(s.category_id, {}).get("name", "")
        s.lineage, s.order = lineage[s.sid], order[s.sid]
        s.place_label, s.place_key, s.members, s.dims = place_label, place_key, members, dims
        choose_default(s)
        s.latest = latest(s)
    return themes, cats, series


def choose_default(s):
    """the view a series opens with, at the series' main frequency: of the views whose figures reach the newest year,
    the whole country (else no place), the total of each breakdown, then the largest (e.g. the main airport when
    there is no all-airports figure), then the one with the most values."""
    if not s.obs:
        s.default = {"f": s.frequency, "a": (0, 0), "m1": 0, "m2": 0}
        return
    fcount = Counter(o[1] for o in s.obs)
    f = s.frequency if s.frequency in fcount else fcount.most_common(1)[0][0]
    newest, count, size = {}, Counter(), {}
    for p, pf, a, m1, m2, v, fl in s.obs:
        if pf == f:
            k = (a, m1, m2)
            count[k] += 1
            if v is not None and not fl:
                newest[k] = max(newest.get(k, ""), p[:4])
    top = max(newest.values(), default="")
    # for counts and quantities (not rates, prices, indices, money or weather), with no total, the largest item
    additive = not re.search(r"%|index|per |rate|ratio|mvr|usd|us\$|rufiyaa|million|°c|millimetres|hours|number$",
                             (s.unit or "").lower())
    for p, pf, a, m1, m2, v, fl in s.obs:
        if additive and pf == f and v is not None and not fl and p[:4] == top:
            size[(a, m1, m2)] = max(size.get((a, m1, m2), 0), abs(v))
    total = lambda m: m == 0 or bool(s.members.get(m, {}).get("is_total"))
    a, m1, m2 = min(count, key=lambda k: (newest.get(k, "") != top, s.place_label(k[0]) != "Maldives", k[0] != (0, 0),
                                          not total(k[1]), not total(k[2]), -size.get(k, 0), -count[k],
                                          s.order.get(k[1], (999, 0))[0], s.order.get(k[2], (999, 0))[0]))
    # a part of the country with newer figures (one atoll's 2023) gives way to the whole-country total when that is
    # at most three years older
    nat = lambda k: s.place_label(k[0]) == "Maldives" or k[0] == (0, 0)
    if not nat((a, m1, m2)) and top:
        whole = [k for k in newest if nat(k) and total(k[1]) and total(k[2]) and int(newest[k]) >= int(top) - 3]
        if whole:
            a, m1, m2 = min(whole, key=lambda k: (-int(newest[k]), k[0] != (0, 0), -count[k]))
    s.default = {"f": f, "a": a, "m1": m1, "m2": m2}


def latest(s):
    """latest published value of the default view (projections are not 'latest'), with the one before and a year
    before."""
    rows = [r for r in s.slice() if r[1] is not None]
    actual = [r for r in rows if not r[2]] or rows
    if not actual:
        return None
    p, v, fl = actual[-1]
    prev = actual[-2] if len(actual) > 1 else (None, None, None)
    ya = year_ago(p, s.default["f"])
    ago = next((r[1] for r in actual if r[0] == ya), None) if ya else None
    return {"period": p, "value": v, "prev": prev[1], "prev_period": prev[0], "ago": ago, "ago_period": ya}


def year_total(s):
    """the last complete calendar year of a monthly or quarterly count, and the year before."""
    per_year = {"M": 12, "Q": 4}.get(s.default["f"])
    if not per_year:
        return None
    by_year = defaultdict(list)
    for p, v, fl in s.slice():
        if not fl and v is not None:
            by_year[p[:4]].append(v)
    full = sorted(y for y, vs in by_year.items() if len(vs) == per_year)
    if not full:
        return None
    y, py = full[-1], str(int(full[-1]) - 1)
    return {"period": y, "value": sum(by_year[y]), "prev": sum(by_year[py]) if py in full else None, "prev_period": py}


def sparkline(s, w=120, h=34):
    rows = [r for r in s.slice() if not r[2] and r[1] is not None]
    rows = rows[-{"A": 40, "Q": 40, "M": 72, "D": 90}.get(s.default["f"], 40):]
    if len(rows) < 2:
        return ""
    vs = [r[1] for r in rows]
    lo, hi = min(vs), max(vs)
    span = (hi - lo) or 1
    pts = " ".join(f"{i * (w - 4) / (len(vs) - 1) + 2:.1f},{h - 3 - (v - lo) / span * (h - 6):.1f}"
                   for i, v in enumerate(vs))
    return f'<svg viewBox="0 0 {w} {h}" aria-hidden="true" focusable="false"><polyline class="spark" points="{pts}"/></svg>'


def tile_trend(s, how, lt, w=200, h=38):
    """the home page tile's trend line: the figures the tile's number comes from, up to that number (yearly totals for a
    year total, the last 3 years of a monthly or quarterly figure, the last 10 of a yearly one), placed by date."""
    if how == "year_total":
        per = {"M": 12, "Q": 4}[s.default["f"]]
        by = defaultdict(list)
        for p, v, fl in s.slice():
            if not fl and v is not None:
                by[p[:4]].append(v)
        pts = [(int(y), sum(vs)) for y, vs in sorted(by.items()) if len(vs) == per and y <= lt["period"]][-12:]
    else:
        def x(p):
            if s.default["f"] == "M":
                return int(p[:4]) + (int(p[5:7]) - 1) / 12
            if s.default["f"] == "Q":
                return int(p[:4]) + (int(p[-1]) - 1) / 4
            return int(p[:4])
        rows = [(x(p), v) for p, v, fl in s.slice() if not fl and v is not None and p <= lt["period"]]
        pts = rows[-{"M": 36, "Q": 12}.get(s.default["f"], 10):]
    if len(pts) < 2:
        return ""
    x0, x1 = pts[0][0], pts[-1][0]
    lo, hi = min(v for _, v in pts), max(v for _, v in pts)
    xy = [(3 + (a - x0) / ((x1 - x0) or 1) * (w - 6), h - 4 - (v - lo) / ((hi - lo) or 1) * (h - 8)) for a, v in pts]
    line = "".join(f"{'L' if i else 'M'}{a:.1f} {b:.1f}" for i, (a, b) in enumerate(xy))
    ex, ey = xy[-1]
    return (f'<svg class="tspark" viewBox="0 0 {w} {h}" preserveAspectRatio="none" aria-hidden="true" focusable="false">'
            f'<path class="ta" d="{line}L{ex:.1f} {h}L{xy[0][0]:.1f} {h}Z"/><path class="tl" d="{line}"/></svg>'
            f'<i class="tdot" style="left:{ex / w * 100:.2f}%;top:{ey / h * 100:.2f}%"></i>')


# ----------------------------------------------------------------------------- lineage and credits
def describe_sources(codes, data):
    """the source series a website series is built from -> (lines of HTML, uses MMA data, uses MBS data)"""
    mma, yb, portal, manual = [], defaultdict(set), set(), []
    for c in codes:
        kind, key = c.split("-", 1)
        try:
            if kind == "mma":
                d = json.loads((data / "series" / f"{key}.json").read_text(encoding="utf-8"))
                mma.append((int(key), d.get("name") or f"Series {key}"))
            elif kind == "mbs":
                f = data / "mbs" / "series" / f"{key}.json"
                if f.exists():
                    d = json.loads(f.read_text(encoding="utf-8"))
                    t = ("Statistical Archive table " if d.get("archive") else "Table ") + str(d.get("table", "?"))
                    yb[t].add(d.get("latest_edition"))
                else:
                    d = json.loads((data / "portal" / "series" / f"{key}.json").read_text(encoding="utf-8"))
                    portal.add(d.get("table") or d.get("title") or "")
            elif kind == "man":
                d = json.loads((data / "manual" / "series" / f"{key}.json").read_text(encoding="utf-8"))
                manual.append(d.get("source") or "")
        except (OSError, ValueError):
            continue
    lines = []
    if yb:
        tabs = sorted(yb, key=lambda t: [int(x) if x.isdigit() else x for x in re.findall(r"\d+|\D+", t)])
        eds = sorted({x for v in yb.values() for x in v if x})
        shown = ", ".join(tabs[:8]) + (f" and {len(tabs) - 8} more" if len(tabs) > 8 else "")
        lines.append(f"Maldives Bureau of Statistics, Statistical Yearbook: {e(shown)}"
                     + (f" (editions up to {eds[-1]})" if eds else ""))
    if portal:
        lines.append("Maldives Bureau of Statistics, Data Explorer Portal: " + e(", ".join(sorted(portal)[:6])))
    if mma:
        mma.sort()
        shown = "; ".join(f"{e(n)} (series {i})" for i, n in mma[:6]) + (f"; and {len(mma) - 6} more" if len(mma) > 6 else "")
        lines.append(f'Maldives Monetary Authority Statistics Database: {shown}. '
                     f'<a href="{MMA_TERMS}" rel="noopener">Terms of use</a>')
    for src in sorted(set(manual)):
        lines.append(f"Entered by hand from: {e(src)}")
    return lines, bool(mma), bool(yb or portal)


# ----------------------------------------------------------------------------- page frame
LOGO = ('<svg class="mark" width="30" height="30" aria-hidden="true" viewBox="0 0 40 40"><defs><clipPath id="lgA">'
        '<circle cx="20" cy="20" r="12.2"/></clipPath></defs><g fill="none" stroke-width="6.5" '
        'transform="rotate(-90 20 20)"><circle cx="20" cy="20" r="16" stroke="#19c2b4" stroke-dasharray="70.88 29.65"/>'
        '<circle cx="20" cy="20" r="16" stroke="var(--ink)" stroke-dasharray="26.65 73.88" stroke-dashoffset="-72.38"/>'
        '</g><g clip-path="url(#lgA)"><path d="M6 28 L12 23 L17 25.5 L22 18 L27 21 L34 13 V34 H6Z" fill="#19c2b4"/>'
        '</g></svg>')


REPO = "mubaahmohamed/statistics-mv"            # error reports are GitHub issues on the site's public repository
ERR_PREFIX = "Data error: "
# the Cloudflare Turnstile site key for the report form (public; a build variable in Cloudflare Pages). Without it the
# form says reporting is unavailable and asks for an email instead.
TS_META = (f'<meta name="ts-sitekey" content="{e(os.environ["TURNSTILE_SITEKEY"])}">\n'
           if os.environ.get("TURNSTILE_SITEKEY") else "")
# Google Analytics 4 (the Google tag): its public measurement ID (G-…), a GitHub variable. Without it, no tag. Not on
# the admin portal. ga.js reads the ID from the meta, so the pages need no inline script for it.
GA_ID = os.environ.get("GA_MEASUREMENT_ID", "").strip()
if GA_ID and not re.fullmatch(r"G-[A-Z0-9]{4,20}", GA_ID):
    sys.exit(f"GA_MEASUREMENT_ID should look like G-XXXXXXXXXX, not {GA_ID!r}")
GA_HEAD = (f'<meta name="ga-id" content="{GA_ID}">\n<script async src="https://www.googletagmanager.com/gtag/js?id={GA_ID}">'
           f'</script>\n<script src="/assets/ga.js" defer></script>\n' if GA_ID else "")
GA_CSP = "https://www.googletagmanager.com https://*.google-analytics.com https://*.analytics.google.com"
# the test copy of the site (test.statistics.mv, built with TEST_SITE set): a strip under the menu on every page
TEST_BAR = ('<div class="testbar" role="note"><b>Test version</b> of statistics.mv. Things may change.</div>\n' if os.environ.get("TEST_SITE", "").strip() else "")


def report_attrs(sid="", name=""):
    """the attributes of a "Report an error" link: public/assets/report.js opens the form on the page (the report is
    filed on the server by functions/api/report.js, so visitors never leave the site); without JavaScript the link
    goes to /errors/, which explains how to report by email"""
    return f'href="/errors/#report" data-report="{e(sid)}" data-name="{e(name)}"'


def fetch_reports():
    """error reports (GitHub issues whose title starts with ERR_PREFIX), every one with its moderation state "m": only
    the approved ones are shown (on their series page; public/assets/report.js refreshes them live). Returns None if
    GitHub cannot be reached, so the build never depends on it."""
    import urllib.request
    out = []
    try:
        for n in range(1, 11):
            req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/issues?state=all&per_page=100&page={n}",
                                         headers={"Accept": "application/vnd.github+json", "User-Agent": "statistics-mv-build"})
            if os.environ.get("GITHUB_TOKEN"):
                req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
            with urllib.request.urlopen(req, timeout=15) as r:
                got = json.load(r)
            out += [report_row(i) for i in got if not i.get("pull_request") and i["title"].startswith(ERR_PREFIX)
                    and i.get("author_association") in ("OWNER", "MEMBER", "COLLABORATOR")]   # as isReport() in functions/
            if len(got) < 100:
                break
    except Exception as ex:                       # offline build: keep going with no snapshot
        print("error reports not fetched:", ex)
        return None
    return out


def report_body(b):
    """the public text of a report (as publicBody() in functions/_lib/reports.js): type, period, what looks wrong"""
    b = (b or "").replace("\r\n", "\n")
    part = lambda h: (re.search("### " + h + "[^\n]*\n```text\n([\\s\\S]*?)\n```", b) or [None, None])[1]
    problem = part("What looks wrong")
    if problem is None:
        return {"kind": "", "period": "", "problem": re.sub(r"[<>]", "", b).strip()}
    return {"kind": part("Type of error") or "", "period": part("Period") or "", "problem": problem}


def report_row(i):
    """one issue -> {n, t (title), id (series), s (status), m (moderation), c (reported), d (updated), x (closed),
    kind, period, problem} (as row(), moderation() and publicBody() in functions/_lib/reports.js)"""
    labels = [l["name"].lower() for l in i.get("labels", [])]
    if i["state"] == "closed":
        status = "Not an error" if i.get("state_reason") == "not_planned" or "not an error" in labels else "Fixed"
    else:
        status = "Confirmed" if "confirmed" in labels else (
            "Under review" if "under review" in labels or i.get("comments") or i.get("assignee") else "Open")
    t = i["title"][len(ERR_PREFIX):]
    m = re.match(r"([A-Z]{3}\.\d{1,3}\.\d{3})\b", t)
    mod = "rejected" if "rejected" in labels else "approved" if "approved" in labels else "pending"
    return {"n": i["number"], "t": t, "id": m.group(1) if m else "", "s": status, "m": mod,
            "c": i["created_at"][:10], "d": i["updated_at"][:10], "x": (i.get("closed_at") or "")[:10], **report_body(i.get("body"))}


APPROVED = {}          # series ID -> its approved error reports, for the notice on the series page (set by build())


def report_notice(sid):
    """where public/assets/report.js shows the series' approved error reports (refreshed live from /api/reports), with
    the build's snapshot"""
    rows = [{k: r[k] for k in ("n", "s", "c", "d", "x", "kind", "period", "problem")} for r in APPROVED.get(sid, [])]
    snap = json.dumps(rows, ensure_ascii=False).replace("</", "<\\/")
    return f'<div class="sreports" id="sreports" data-sid="{e(sid)}" data-snap="{e(snap)}" hidden></div>'


SEARCH_I = ('<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" '
            'stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/></svg>')
MENU_I = ('<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
          'stroke-linecap="round" aria-hidden="true"><path class="m1" d="M4 7h16"/><path class="m2" d="M4 12h16"/><path class="m3" d="M4 17h16"/></svg>')
HSEARCH = f"""<form class="hsearch" action="/search/" role="search"><label class="sr" for="hq">Search series</label>
<button type="submit" aria-label="Search">{SEARCH_I}</button><input id="hq" name="q" type="search" placeholder="Search series…" autocomplete="off"><kbd aria-hidden="true">/</kbd></form>"""
NAV = [("Themes", "/#themes"), ("Atolls &amp; Islands", "/places/"), ("Query", "/query/"), ("Data gaps", "/gaps/"), ("About", "/about/")]


def nav_section(path):
    """Which header link the page belongs to (themes and series pages sit under Themes)."""
    if path.startswith(("/theme/", "/series/", "/browse")):
        return "/#themes"
    return next((u for _, u in NAV if u != "/#themes" and path.startswith(u)), "")


EXT = ' target="_blank" rel="noopener"'
GOV_LINKS = [   # the statistics pages of Maldivian government bodies (footer "Links"); names as since the April 2026 changes
    ("Maldives Bureau of Statistics", "https://statisticsmaldives.gov.mv/yearbook/"),
    ("Maldives Monetary Authority", "https://database.mma.gov.mv/viya/explore"),
    ("Ministry of Finance and Public Enterprises", "https://finance.gov.mv/Statistical-Releases"),
    ("Maldives Inland Revenue Authority", "https://www.mira.gov.mv/ContentItems/View/revenueseries"),
    ("Maldives Customs Service", "https://www.customs.gov.mv/Statistics"),
    ("Ministry of Tourism and Civil Aviation", "https://www.tourism.gov.mv/en/statistics/publications"),
    ("Ministry of Health, Family and Welfare", "https://health.gov.mv/en/publications/maldives-health-statistics-2021"),
    ("Ministry of Education, Higher Education and Skills Development", "https://moe.gov.mv/en/schools-stats"),
    ("Maldives Police Service", "https://www.police.gov.mv/statistics"),
    ("Elections Commission", "https://stat.elections.gov.mv/"),
]
AI_NOTE = ("<b>AI Use Declaration.</b> Some features of this website were developed with the help of AI. The figures are "
           "not generated by AI: they are the numbers reported by the sources named on every series.")
FOOTER = f"""<footer class="sfoot"><div class="wrap">
<div class="fgrid">
<div class="fbrand"><a class="logo" href="/">{LOGO.replace("lgA", "lgF")}<span>statistics<span style="color:#19c2b4">.mv</span></span></a>
<p>Maldives in numbers, made simple. Statistics about the Maldives in one place, on an independent website, free to explore and download.</p>
<div class="fsocial" id="fsocial" hidden></div></div>
<div class="fcol"><h2>Explore</h2><ul><li><a href="/#themes">Themes</a></li><li><a href="/places/">Atolls &amp; Islands</a></li><li><a href="/query/">Query</a></li><li><a href="/search/">Search</a></li></ul></div>
<div class="fcol"><h2>Data</h2><ul><li><a href="/warehouse/">Data downloads</a></li><li><a href="/errors/">Report an error</a></li><li><a href="/about/#suggest" data-suggest>Suggest a feature</a></li></ul></div>
<div class="fcol flinks2"><h2>Links</h2><ul>{"".join(f'<li><a href="{u}"{EXT}>{n}</a></li>' for n, u in GOV_LINKS)}</ul></div>
<div class="fcol"><h2>About</h2><ul><li><a href="/about/">About this site</a></li><li><a href="/privacy/">Privacy policy</a></li></ul></div>
</div>
<div class="fbottom">
<p class="aidecl">{AI_NOTE}</p>
</div>
</div></footer>"""


# the "page not found" page: a chart with a missing bar. public/assets/notfound.js fills in the address asked for and
# suggests series from its words (or its series ID)
NF_BARS = [(34, 0), (52, 0), (44, 0), (0, 1), (70, 0), (60, 0)]
NOT_FOUND = """<section class="band nf"><div class="wrap nfw">
<figure class="nfart" aria-hidden="true"><svg viewBox="0 0 300 220">""" + "".join(
    f'<rect x="{18 + i * 46}" y="{196 - 2 * h if h else 56}" width="30" height="{2 * h if h else 140}" rx="7" class="{"nfgap" if gap else "nfbar"}"/>'
    for i, (h, gap) in enumerate(NF_BARS)) + """<text x="171" y="138" text-anchor="middle" class="nfq">?</text>
<line x1="6" y1="200" x2="294" y2="200" class="nfaxis"/></svg><figcaption>Error 404 · NA, not available</figcaption></figure>
<div class="nftext"><p class="nfk">Page not found</p>
<h1>This page is a missing value</h1>
<p class="lead">There is nothing at <code id="nfpath">this address</code>. The link may be old, or the address may have a typo.
Series IDs never change, so a series is always at <code>/series/</code> and its ID.</p>
<form class="nfsearch" action="/search/" role="search"><label class="sr" for="nfq">Search series</label>
<input id="nfq" name="q" type="search" placeholder="Search: tourists, inflation, GDP…" autocomplete="off"><button type="submit">Search</button></form>
<div id="nfsug" class="nfsug" hidden><h2>Were you looking for</h2><ul></ul></div>
<p class="nflinks"><a href="/">Home</a><a href="/#themes">Browse themes</a><a href="/places/">Atolls &amp; islands</a><a href="/query/">Query</a><a href="/warehouse/">Data downloads</a></p>
</div></div></section>"""


_VERSIONS = {}


def versioned(html):
    """the site's own scripts and stylesheets get ?v=<a hash of the file>, so a browser fetches them again after a
    deploy that changed them (as Pages::versioned() in the Laravel app)"""
    def tag(m):
        f = ROOT / "public" / "assets" / m.group(2)
        if f not in _VERSIONS:
            _VERSIONS[f] = hashlib.md5(f.read_bytes()).hexdigest()[:10] if f.is_file() else ""
        return f'{m.group(1)}="/assets/{m.group(2)}?v={_VERSIONS[f]}"' if _VERSIONS[f] else m.group(0)
    return re.sub(r'(src|href)="/assets/([\w./-]+\.(?:js|css))"', tag, html)


def page(*args, **kwargs):
    return versioned(_page(*args, **kwargs))


def _page(title, body, desc, path, built, extra_head="", scripts=()):
    js = "".join(f'<script src="{s}" defer></script>' for s in scripts)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<script>try{{if(localStorage.getItem('mode')==='night')document.documentElement.dataset.mode='night'}}catch(e){{}}</script>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{SITE_URL}{path}">
<link rel="icon" type="image/svg+xml" href="/assets/favicon.svg">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Sora:wght@600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/site.css">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
{"" if path.startswith("/admin") else GA_HEAD}{TS_META}{extra_head}<script src="/assets/picker.js" defer></script><script src="/assets/promo.js" defer></script>{js}<script src="/assets/report.js" defer></script><script src="/assets/suggest.js" defer></script>
</head>
<body>
<nav id="nav"><div class="wrap"><a class="logo" href="/">{LOGO}<span>statistics<span style="color:#19c2b4">.mv</span></span></a>
<div class="nmenu" id="nmenu"><div class="links">{"".join(f'<a href="{u}"' + (' class="on" aria-current="page"' if u == nav_section(path) else "") + f'>{n}</a>' for n, u in NAV)}</div>
{"" if path == "/" else HSEARCH}</div>
<button type="button" class="mode" id="mode" aria-label="Switch to night mode" title="Switch to night mode">{MOON}</button>
<button type="button" class="menu" id="menu" aria-expanded="false" aria-controls="nmenu" aria-label="Menu">{MENU_I}</button></div></nav>
{TEST_BAR}<main>
{body}
</main>
{FOOTER}
<div class="tip" id="tip" role="status"></div>
<script>(()=>{{const r=document.documentElement,b=document.getElementById('mode');
const set=(x,save)=>{{if(x==='night')r.dataset.mode='night';else delete r.dataset.mode;b.innerHTML=x==='night'?'{SUN_JS}':'{MOON_JS}';
const l=x==='night'?'Switch to day mode':'Switch to night mode';b.setAttribute('aria-label',l);b.title=l;if(save)try{{localStorage.setItem('mode',x)}}catch(e){{}}}};
set(r.dataset.mode==='night'?'night':'day');b.addEventListener('click',()=>set(r.dataset.mode==='night'?'day':'night',true))}})()</script>
<script>(()=>{{const n=document.getElementById('nav'),m=document.getElementById('menu'),q=document.getElementById('hq');
const show=o=>{{n.classList.toggle('open',o);m.setAttribute('aria-expanded',o);m.setAttribute('aria-label',o?'Close menu':'Menu')}};
m.addEventListener('click',()=>show(!n.classList.contains('open')));
document.addEventListener('click',e=>{{if(!n.contains(e.target)||e.target.closest('.nmenu a'))show(false)}});
const th=document.getElementById('themes'),tl=n.querySelector('.links a[href="/#themes"]');
const sh=()=>{{n.classList.toggle('lift',scrollY>4);if(th&&tl){{const b=th.getBoundingClientRect(),o=b.top<140&&b.bottom>140;tl.classList.toggle('on',o);if(o)tl.setAttribute('aria-current','location');else tl.removeAttribute('aria-current')}}}};addEventListener('scroll',sh,{{passive:true}});sh();
document.addEventListener('keydown',e=>{{if(e.key==='Escape'&&n.classList.contains('open')){{show(false);m.focus()}}
if(q&&e.key==='/'&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!e.target.closest('input,textarea,select,[contenteditable],dialog')){{e.preventDefault();q.focus()}}}})}})()</script>
</body>
</html>
"""


def write(out, rel, text):
    f = out / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")


def series_card(s):
    lt = s.latest
    if lt:
        yr = lt["ago"] is not None        # against a year earlier where there is one, else the period before
        ch, cls = change(lt["value"], lt["ago"] if yr else lt["prev"], s.unit)
        val, when = value_html(lt["value"], s.unit), plabel(lt["period"])
        on = f' · change on {plabel(lt["ago_period"] if yr else lt["prev_period"])}' if ch else ""
    else:
        ch, cls, val, when, on = "", "", "–", "", ""
    tags = ("<span class='tag'>discontinued</span>" if s.status == "discontinued" else "") + \
           ("<span class='tag'>projections</span>" if s.has_projection else "")
    return (f'<a class="scard2" href="/series/{e(s.series_id)}/"><h3>{e(s.name)}{tags}</h3>'
            f'<div><div class="v">{val}</div><div class="m">{e(when)} <span class="{cls}">{e(ch)}</span></div></div>'
            f'{sparkline(s)}<div class="m">{e(FREQ_NAME.get(s.default["f"], "") + on)}</div></a>')


# ----------------------------------------------------------------------------- pages
AGG = {"total": "sum", "average": "average", "end": "last"}    # a series' year_value -> how its periods add up


def data_json(s, default_only=False, since=None):
    """the values of one series for public/assets/series.js: lists of periods, places and members, and rows of
    [period, place, member, member2, value(, flag)] pointing into them."""
    d = s.default
    obs = [o for o in s.obs if (o[1], o[2], o[3], o[4]) == (d["f"], d["a"], d["m1"], d["m2"])] if default_only else s.obs
    obs = [o for o in obs if o[0] >= since] if since else obs
    pidx = {}
    for p, f, *_ in obs:
        pidx.setdefault((p, f), len(pidx))
    places = sorted({o[2] for o in obs}, key=s.place_key)

    def mlist(i):
        ms = sorted({o[i] for o in obs}, key=lambda m: (s.order.get(m, (999, 0))[0], s.members.get(m, {}).get("name", "")))
        dim = Counter(s.dims.get(s.members[m]["dimension_id"]) for m in ms if m)
        items = [[s.members[m]["name"] if m else "All", s.order.get(m, (0, 0))[1] or 0,
                  1 if m and s.members[m]["is_total"] else 0] for m in ms]
        return items, {m: j for j, m in enumerate(ms)}, (dim.most_common(1)[0][0] if dim else None)
    m1, r1, d1 = mlist(3)
    m2, r2, d2 = mlist(4)
    ra = {k: j for j, k in enumerate(places)}
    rows = []
    for p, f, a, x1, x2, v, fl in obs:
        r = [pidx[(p, f)], ra[a], r1[x1], r2[x2], v if v is None or not float(v).is_integer() else int(v)]
        if fl:
            r.append(fl)
        rows.append(r)
    agg = AGG.get(s.year_value)              # how the chart sums finer periods into coarser ones (public/assets/series.js)
    return {"id": s.series_id, "name": s.name, "unit": s.unit or "", **({"agg": agg} if agg else {}),
            "kind": KIND.get(s.series_id) or chart_kind(s, rows, pidx, m1, m2, d["f"]),
            "periods": [[p, f] for p, f in pidx], "places": [s.place_label(k) or "" for k in places],
            "dims": [d1, d2], "m1": m1, "m2": m2, "rows": rows,
            "default": {"f": d["f"], "a": ra.get(d["a"], 0), "m1": r1.get(d["m1"], 0), "m2": r2.get(d["m2"], 0)}}


# the Sources and Downloads section under each series (About, Source, Taken from, Built from, Unit, Errors, Download).
# Hidden for now: the MMA credit and its terms link then sit on the Source line at the top of the page.
SHOW_SOURCES = False


def series_page(s, data, built, side=""):
    lt = s.latest
    srcs, uses_mma, uses_mbs = describe_sources(s.lineage, data)
    th, d = s.theme, s.default
    many_places = len({o[2] for o in s.obs}) > 1
    lab = [x for x in (s.place_label(d["a"]) if many_places else "",
                       s.members[d["m1"]]["name"] if d["m1"] else "", s.members[d["m2"]]["name"] if d["m2"] else "") if x]
    trs = "".join(f'<tr><td>{e(plabel(p))}</td><td class="n">{fmt(v)}</td><td class="p">{"projection" if fl == "p" else ""}</td></tr>'
                  for p, v, fl in reversed(s.slice()))
    head = e(s.name) + (" · " + e(title_case(" · ".join(lab))) if lab else "") + (f" ({e(s.unit)})" if s.unit else "")
    taken = []                                         # where the figures were taken from (the Source line names only the agency)
    if uses_mma:
        taken.append(f'the Maldives Monetary Authority Statistics Database (<a href="{MMA_TERMS}" rel="noopener">terms</a>)')
    if uses_mbs and source_name(s) != "Maldives Bureau of Statistics":
        taken.append("the Statistical Yearbook of the Maldives Bureau of Statistics")
    desc = (f"{s.name}, Maldives: {fmt(lt['value'])} {s.unit or ''} ({plabel(lt['period'])}). " if lt else f"{s.name}, Maldives. ") + \
        f"{FREQ_NAME.get(d['f'], '')} data {plabel(s.first_period)}–{plabel(s.last_period)}. Chart, table and CSV download."
    ld = {"@context": "https://schema.org", "@type": "Dataset", "name": f"{s.name} (Maldives)",
          "description": s.description or desc, "url": f"{SITE_URL}/series/{s.series_id}/", "identifier": s.series_id,
          "isAccessibleForFree": True, "temporalCoverage": f"{s.first_period}/{s.last_period}", "spatialCoverage": "Maldives",
          "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv",
                            "contentUrl": f"{SITE_URL}/warehouse/csv/series/{s.series_id}.csv"}]}
    ld_json = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
    years = sorted({o[0][:4] for o in s.obs if o[1] == d["f"]})
    meta = " · ".join(x for x in (s.unit or "", f"{years[0]}–{years[-1]}" if years else "") if x)
    body = f"""<section class="band"><div class="wrap sgrid">
{side}<div class="smain sxpage">
{series_shell(s, th, meta, head, trs, "" if SHOW_SOURCES or not uses_mma else
               (" Statistics Database" if source_name(s) == "Maldives Monetary Authority" else
                " · via the Maldives Monetary Authority Statistics Database") + f' (<a href="{MMA_TERMS}" rel="noopener">terms</a>)')}
"""
    if not SHOW_SOURCES:                              # the Sources and Downloads section, hidden for now
        body += "</div></div></section>"
    else:
        body += f"""<h2 style="margin-top:34px;font-size:24px">Sources and Downloads</h2>
<dl class="meta">
{f'<dt>About</dt><dd>{e(s.description)}</dd>' if s.description else ''}
<dt>Source</dt><dd>{e(source_name(s))}</dd>
{f'<dt>Taken from</dt><dd>{"<br>".join(t[0].upper() + t[1:] for t in taken)}</dd>' if taken else ''}
<dt>Built from</dt><dd>{'<br>'.join(srcs) or '—'}</dd>
<dt>Unit</dt><dd>{e(s.unit or '—')}</dd>
<dt>Errors</dt><dd>Spotted a wrong figure? <a {report_attrs(s.series_id, s.name)}>Report an error</a>. Once an admin has checked it, it is shown on this page with its status.</dd>
<dt>Download</dt><dd><a href="/warehouse/csv/series/{e(s.series_id)}.csv">All values (CSV)</a> · <a href="/series/{e(s.series_id)}/data.json">JSON</a> · <a href="/warehouse/">The whole database</a></dd>
</dl>
</div></div></section>"""
    return page(f"{s.name} – {th['name']} – statistics.mv", body, desc, f"/series/{s.series_id}/", built,
                f'<script type="application/ld+json">{ld_json}</script>', ["/assets/series.js"])


def series_shell(s, th, meta, head, trs, credit=""):
    """the series view of the uploaded design (the same markup as shell() in public/assets/series.js): crumb, title,
    source, unit and years, Download CSV / Chart-Table, the filter row the script fills, the chart and
    the table. Without the script the table of the default view shows instead of the chart."""
    return f"""<div class="crumbs"><a href="/theme/{e(th['code'])}/">{e(th['name'])}</a> › {e(s.category)}</div>
<div class="sxhead"><div><h1 class="sxh">{e(s.name)}</h1><p class="srcl">Source: {e(source_name(s))}{credit}</p><p class="sxmeta" id="sxmeta">{e(meta)}</p>
<p class="srep"><a {report_attrs(s.series_id, s.name)}>Report an error</a></p>{report_notice(s.series_id)}</div>
<div class="sxtools"><button type="button" data-act="csv">Download CSV</button>
<div class="seg" id="sxview"><button type="button" data-v="table" aria-pressed="true">Table</button><button type="button" data-v="chart" aria-pressed="false">Chart</button></div></div></div>
<div class="viz-ctl ftr sxf" id="ctl"></div>
<p class="chnote" id="chnote" hidden></p>
<div class="sxchart" hidden><div class="legend" id="lines"></div><div class="viz" id="viz" data-src="/series/{e(s.series_id)}/data.json" role="img" aria-label="Chart of {e(s.name)}; the values are in the table view"></div></div>
<div class="sxtable"><div id="vtable"><div class="vtable"><table><thead><tr><th>Period</th><th class="n">{head}</th><th></th></tr></thead><tbody>{trs}</tbody></table></div></div></div>
<noscript><style>.sxtools,#sxview{{display:none!important}}</style></noscript>
<p class="sxnote" role="status"></p>"""


ICONS = ROOT / "public" / "assets" / "icons"
_icon_cache = {}


def theme_icon(th):
    """the theme's icon, as inline SVG: public/assets/icons/themes/<CODE>.svg if the theme has one; otherwise, for a new
    theme, the icon in icons/library/ whose keywords (keywords.json) best match its name (3 points a word) and
    description (1 point), or a bar chart. The build log says which icon a new theme got, so it can be given its own."""
    code = th["code"]
    if code not in _icon_cache:
        own = ICONS / "themes" / f"{code}.svg"
        if own.exists():
            f = own
        else:
            kw = {k: v for k, v in json.loads((ICONS / "library" / "keywords.json").read_text(encoding="utf-8")).items()
                  if not k.startswith("_")}
            name, about = th["name"].lower(), THEME_ABOUT.get(code, (th.get("description") or "")).lower()
            hit = lambda w, t: re.search(r"\b" + re.escape(w) + r"\b", t) is not None
            score = {k: sum(3 * hit(w, name) + hit(w, about) for w in ws) for k, ws in kw.items()}
            best = max(score, key=lambda k: score[k])
            f = ICONS / "library" / f"{best if score[best] else 'chart-column'}.svg"
            print(f"theme {code} ({th['name']}) has no icon of its own: using {f.stem}; add icons/themes/{code}.svg to choose one")
        _icon_cache[code] = re.sub(r"<!--.*?-->\s*", "", f.read_text(encoding="utf-8"), flags=re.S).strip()
    return _icon_cache[code]


def series_nav(cur, themes, series, cats, theme_id=None):
    """the left-hand tree on a series page, by sector as in the uploaded design: every theme opens to its categories
    and each category to its series (native <details>, so it needs no script). The current theme and category start
    open, with the series being shown marked."""
    ON, CUR = " on", ' aria-current="page"'
    open_theme = cur.theme_id if cur else theme_id
    tw = '<span class="tw" aria-hidden="true">›</span>'
    rows = []
    for th in themes:
        mine = [s for s in series if s.theme_id == th["id"]]
        if not mine:
            continue
        by_cat = defaultdict(list)
        for s in mine:
            by_cat[s.category_id].append(s)
        groups = []
        for cid in sorted(by_cat, key=lambda c: topic_key(cats, c)):
            items = "".join(
                f'<a class="sn-s{ON if s is cur else ""}" href="/series/{e(s.series_id)}/"{CUR if s is cur else ""}>'
                f'<span>{e(s.name)}</span>{f"<small class=sn-u>{e(s.unit)}</small>" if s.unit else ""}</a>'
                for s in sorted(by_cat[cid], key=lambda s: s.series_id))
            here = cur is not None and cid == cur.category_id and th["id"] == cur.theme_id
            groups.append(f'<details class="sn-c" data-cat="{cid}"{" open" if here else ""}><summary>{tw}<span class="nm">'
                          f'{e(cats.get(cid, {}).get("name", "Other"))}</span><span class="n">{len(by_cat[cid])}</span>'
                          f'</summary>{items}</details>')
        here = th["id"] == open_theme
        rows.append(f'<details class="sn-t{" cur" if here else ""}" data-href="/theme/{e(th["code"])}/"{" open" if here else ""}><summary>{tw}'
                    f'<span class="sn-i">{theme_icon(th)}</span><span class="nm">'
                    f'{e(th["name"])}</span><span class="n">{len(mine)}</span></summary>'
                    f'<div class="sub">{"".join(groups)}</div></details>')
    return f'<aside class="snav" aria-label="Series by sector"><div class="sn-h">Sectors</div>{"".join(rows)}</aside>'


def short_period(code):
    """'1988-01' -> "Jan '88", '2026-Q3' -> "Q3 '26", '2026' -> '2026' (the axis ends of a card chart)"""
    m = re.fullmatch(r"(\d{4})-(\d{2})(?:-\d{2})?", code or "")
    if m:
        return f"{MONTHS[int(m.group(2)) - 1]} '{m.group(1)[2:]}"
    m = re.fullmatch(r"(\d{4})-Q([1-4])", code or "")
    return f"Q{m.group(2)} '{m.group(1)[2:]}" if m else (code or "")


def one_period(s):
    """in place of the card chart when the default view has a single figure"""
    rows = [r for r in s.slice() if not r[2] and r[1] is not None]
    return f'<p class="bc-one">Only {e(plabel(rows[-1][0]))} has been published, so there is no trend to show.</p>' if len(rows) == 1 else ""


def area_chart(s, w=400, h=120):
    """the card chart of the uploaded design: the default view as a teal line over a soft area, a dot on the newest
    value, and the first and last period under it. At most 480 points (longer daily series are thinned)."""
    rows = [r for r in s.slice() if not r[2] and r[1] is not None]
    if len(rows) < 2:
        return ""
    if is_stock(s):                       # stocks as bars: the latest 40 periods at most
        rows = rows[-40:]
        vs = [r[1] for r in rows]
        lo, hi = min(min(vs), 0), max(max(vs), 0)
        span = (hi - lo) or 1
        slot = (w - 4) / len(rows)
        bw = max(1.0, slot * (0.72 if slot > 5 else 1))
        base = h - 2 - (0 - lo) / span * (h - 10)
        bars = "".join(f'<rect class="ab{" al2" if i == len(rows) - 1 else ""}" x="{2 + i * slot + (slot - bw) / 2:.1f}" '
                       f'y="{min(base, h - 2 - (v - lo) / span * (h - 10)):.1f}" width="{bw:.1f}" '
                       f'height="{max(0.5, abs((v - lo) / span * (h - 10) - (0 - lo) / span * (h - 10))):.1f}" rx="{1.5 if bw > 4 else 0}"/>'
                       for i, v in enumerate(vs))
        return (f'<svg class="area" viewBox="0 0 {w} {h}" aria-hidden="true" focusable="false">{bars}</svg>'
                f'<div class="ax"><span>{e(short_period(rows[0][0]))}</span><span>{e(short_period(rows[-1][0]))}</span></div>')
    if len(rows) > 480:
        step = len(rows) / 480
        rows = [rows[int(i * step)] for i in range(480)] + [rows[-1]]
    vs = [r[1] for r in rows]
    lo, hi = min(min(vs), 0), max(vs)
    span = (hi - lo) or 1
    xs = [i * (w - 8) / (len(vs) - 1) + 2 for i in range(len(vs))]
    ys = [h - 2 - (v - lo) / span * (h - 10) for v in vs]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    base = h - 2 - (0 - lo) / span * (h - 10)
    return (f'<svg class="area" viewBox="0 0 {w} {h}" aria-hidden="true" focusable="false">'
            f'<polygon class="af" points="{xs[0]:.1f},{base:.1f} {line} {xs[-1]:.1f},{base:.1f}"/>'
            f'<polyline class="al" points="{line}"/><circle class="ad" cx="{xs[-1]:.1f}" cy="{ys[-1]:.1f}" r="3.5"/></svg>'
            f'<div class="ax"><span>{e(short_period(rows[0][0]))}</span><span>{e(short_period(rows[-1][0]))}</span></div>')


# the agency that produced the figures, not the database they were taken from
SOURCE_SPELLING = {"Aniti Corruption Commision": "Anti-Corruption Commission", "Anti Corruption Commision": "Anti-Corruption Commission",
                   "Anti Corruption Commission": "Anti-Corruption Commission", "Civil Service Commision": "Civil Service Commission",
                   "Center for Commununity Health Disease Control": "Centre for Community Health and Disease Control",
                   "Presidents Office": "President's Office", "Prosecutor General's office": "Prosecutor General's Office",
                   "Telecom Operators – Dhiraagu and Ooredhoo": "Telecom Operators – Dhiraagu and Ooredoo",
                   "Ministry Tourism and Civil Aviation": "Ministry of Tourism and Civil Aviation",
                   "Data provided by Atolls Offices and Island Offices": "Atoll and Island Offices",
                   "Health Protection Agency / EPI program": "Health Protection Agency",
                   "Maldives Pension Administration Office": "Maldives Pension Administration", "Aasandha": "Aasandha Pvt Ltd"}
# MMA database series credited to MMA alone although another agency produces the figures
SOURCE_OVERRIDE = {"TOU.22.001": "Ministry of Tourism and Environment"}     # bed-night capacity

# Stock figures (a level at a point in time: people, places, things, money outstanding) are drawn as bars; flows over
# a period (arrivals, catch, trade), rates, prices and indices as lines. End-of-period series are stocks unless they are
# ratios; these yearbook series carry no year_value, so they are listed.
STOCK = {
    "EDU.36.001", "EDU.36.002", "EDU.36.003", "EDU.36.005", "EDU.36.006", "EDU.37.001", "EDU.37.004", "EDU.37.005",
    "ELW.26.002", "EMP.20.001", "EMP.20.002", "EMP.20.003", "EMP.20.004", "EMP.20.005", "EMP.20.006", "EMP.20.007",
    "EMP.20.008", "EMP.21.001", "EMP.21.002", "EMP.21.003", "EMP.22.001", "ENV.16.001", "ENV.16.002", "ENV.16.003",
    "ENV.17.005", "FIS.27.003", "FIS.31.001", "FIS.32.001", "HEA.35.003", "HEA.35.005", "HEA.37.001", "HEA.37.002",
    "HEA.38.008", "HED.09.001", "HED.10.001", "HED.10.002", "LAW.71.006", "LAW.73.008", "LAW.73.009", "LAW.75.001",
    "LAW.75.002", "LAW.75.006", "LAW.76.004", "MON.38.001", "MON.38.002", "PEN.37.002", "PEN.38.004", "PEN.38.005",
    "PEN.38.006", "PEN.38.008", "PEN.38.009", "PEN.39.003", "PEN.39.004", "PFI.34.001", "PFI.34.004", "PFI.35.001",
    "POL.11.002", "POL.11.003", "POL.12.002", "POL.13.001", "POP.35.001", "POP.35.003", "POP.35.004",
    "TOU.22.002", "TOU.22.004", "TOU.25.001", "TOU.25.002", "TOU.25.003", "TOU.25.004", "TOU.25.005", "TOU.25.006",
    "TRA.36.001", "TRA.36.002", "TRA.36.004", "TRA.37.002", "TRA.38.002", "TRA.38.003"}
NOT_STOCK = {"TRD.28.001"}                # marked end-of-period, but disbursements and debt service are flows


# the chart of a series: "stack" when it is a total and its parts (each bar's height is the total, its segments the
# parts), "bar" for stocks and for series of three periods or fewer, else "line". KIND keeps the full data's answer, so
# the small view.json files agree with data.json.
KIND = {}
NOT_STACKED = set()                       # series that read badly stacked, though their parts add up
NOT_ADDITIVE = re.compile(r"%|percent|\bper\b|\bindex\b|\brates?\b|\bratios?\b|\baverage|\bmean\b|\bdeflator", re.I)


def stacks(rows, m1, m2):
    """whether the rows hold a total with two or more parts that fit inside it (within 0.6%) in 95% of the periods
    checked, in the first breakdown (an item and its sub-items) or the second (a total member and the others)."""
    if any(r[4] is not None and r[4] < 0 for r in rows):
        return False
    val = defaultdict(dict)
    for r in rows:
        if r[4] is not None:
            val[(r[0], r[1], r[3])][r[2]] = r[4]
    groups = []                              # (index of the total, indexes of its parts, which breakdown)
    for t, m in enumerate(m1):
        kids = []
        for j in range(t + 1, len(m1)):
            if m1[j][1] <= m[1]:
                break
            if m1[j][1] == m[1] + 1:
                kids.append(j)
        if len(kids) >= 2:
            groups.append((t, kids, 1))
    tot2 = [i for i, m in enumerate(m2) if m[2]]
    if len(tot2) == 1 and len(m2) >= 3:
        groups.append((tot2[0], [i for i in range(len(m2)) if i != tot2[0]], 2))
    ok = bad = 0
    for t, kids, which in groups:
        if which == 1:
            sets = val.values()
        else:
            v2 = defaultdict(dict)
            for (p, a, x2), v in val.items():
                for x1, y in v.items():
                    v2[(p, a, x1)][x2] = y
            sets = v2.values()
        for v in sets:
            if t in v and any(k in v for k in kids):
                if sum(v.get(k, 0) for k in kids) <= v[t] * 1.006 + 0.02:
                    ok += 1
                else:
                    bad += 1
    return ok > 0 and ok >= 0.95 * (ok + bad)


def chart_kind(s, rows, pidx, m1, m2, f):
    if s.series_id not in NOT_STACKED and not NOT_ADDITIVE.search(f"{s.unit or ''} {s.name}") and stacks(rows, m1, m2):
        kind = "stack"
    elif is_stock(s) or len({p for p, ff in pidx if ff == f}) <= 3:
        kind = "bar"
    else:
        kind = "line"
    KIND[s.series_id] = kind
    return kind



def is_stock(s):
    if s.series_id in STOCK:
        return True
    ratio = re.search(r"%|percent|basis points|\bratios?\b|\brates?\b|\bindex\b", f"{s.unit or ''} {s.name}", re.I)
    return s.year_value == "end" and not ratio and s.series_id not in NOT_STOCK


def source_name(s):
    """the original data-providing agency of a series. The MMA database lists itself first when it republishes other
    agencies' figures (e.g. GDP: 'Maldives Monetary Authority, Ministry of Finance and Planning, Maldives Bureau of
    Statistics'), so MMA is dropped from a list of several; MMA alone means MMA's own statistics (money and banking,
    balance of payments). With no source recorded: the publisher (MMA or MBS)."""
    if s.series_id in SOURCE_OVERRIDE:
        return SOURCE_OVERRIDE[s.series_id]
    src = (s.original_source or "").strip()
    if src.startswith("Maldives Monetary Authority, "):
        src = src[len("Maldives Monetary Authority, "):]
    if src:
        return SOURCE_SPELLING.get(src, src)
    return "Maldives Monetary Authority" if any(c.startswith("mma-") for c in s.lineage) else "Maldives Bureau of Statistics"


def browse_card(s, cats):
    """a series card in the browse panel (as in the uploaded design): name, latest value with unit, place, breakdown
    and period, the change on the period before, the area chart, the source and an Expand link to the series page."""
    lt, d = s.latest, s.default
    cat = cats.get(s.category_id, {}).get("name", "")
    if lt:
        val = fmt(lt["value"]) + ("%" if (s.unit or "").strip() == "%" else "")
        unit = "" if (s.unit or "").strip() == "%" else (s.unit or "")
        ch, cls = change(lt["value"], lt["prev"], s.unit)
        place = s.place_label(d["a"])
        bits = [x for x in (unit, "Maldives" if place in ("", "Maldives") else place,
                            s.members[d["m1"]]["name"] if d["m1"] else "", s.members[d["m2"]]["name"] if d["m2"] else "",
                            plabel(lt["period"])) if x]
        chg = (f'<div class="bc-d"><span class="{cls}">{e(ch)}</span> vs {e(plabel(lt["prev_period"]))}</div>'
               if ch else '<div class="bc-d">&nbsp;</div>')
    else:
        val, bits, chg = "–", [], '<div class="bc-d">&nbsp;</div>'
    tags = ("<span class='tag'>discontinued</span>" if s.status == "discontinued" else "") + \
           ("<span class='tag p'>projections</span>" if s.has_projection else "")
    return (f'<article class="bcard" data-cat="{s.category_id}" data-id="{e(s.series_id)}"><div class="bc-c">{e(cat)}</div>'
            f'<h3><a href="/series/{e(s.series_id)}/">{e(s.name)}</a>{tags}</h3>'
            f'<div class="bc-v"><b>{val}</b> <small>{e(" · ".join(bits))}</small></div>{chg}'
            f'<div class="bc-f">{area_chart(s) or one_period(s)}</div>'
            f'<div class="bc-m"><span title="{e(source_name(s))}">Source: {e(source_name(s))}</span>'
            f'<a class="bc-x" href="/series/{e(s.series_id)}/" data-id="{e(s.series_id)}">Expand ›</a></div></article>')


def browse_row(s, cats):
    lt = s.latest
    ch, cls = change(lt["value"], lt["prev"], s.unit) if lt else ("", "")
    return (f'<tr data-cat="{s.category_id}" data-id="{e(s.series_id)}"><td class="s"><a href="/series/{e(s.series_id)}/">{e(s.name)}</a>'
            f'<small>{e(cats.get(s.category_id, {}).get("name", ""))}</small></td>'
            f'<td class="n">{fmt(lt["value"]) if lt else "–"}</td><td class="u">{e(s.unit or "")}</td>'
            f'<td>{e(plabel(lt["period"])) if lt else ""}</td><td class="n"><span class="{cls}">{e(ch)}</span></td>'
            f'<td>{e(FREQ_NAME.get(s.default["f"], ""))}</td>'
            f'<td>{e(source_name(s))}</td></tr>')


def browse_panel(th, mine, cats, tree, tag="h2", about=""):
    """the uploaded design's 'Browse by category': the sector tree on the left; on the right the sector's series as
    cards (or a table), narrowed to one topic when a topic is opened in the tree."""
    mine = sorted(mine, key=lambda s: (topic_key(cats, s.category_id), s.series_id))
    return f"""<div class="sgrid" id="browse" data-theme="{e(th['code'])}">{tree}<div class="smain">
<div class="bhead"><div><div class="crumbs" id="bcrumb">{e(th['name'])}</div><div class="bth"><span class="ticon lg">{theme_icon(th)}</span><{tag} id="btitle">{e(th['name'])}</{tag}></div>
{f'<p class="lede2">{e(about)}</p>' if about else ''}<p class="lede2" id="bcount">{len(mine)} series · open a topic on the left to narrow down</p></div>
<div class="btools"><button type="button" id="bcsv">Download CSV</button>
<div class="seg" id="bview"><button type="button" data-v="cards" aria-pressed="true">Cards</button><button type="button" data-v="table" aria-pressed="false">Table</button></div></div></div>
<div class="viz-ctl ftr" id="bfilters" hidden></div>
<div class="bcards" id="bcards">{''.join(browse_card(s, cats) for s in mine)}</div>
<div class="vtable" id="btable" hidden><table><thead><tr><th>Series</th><th class="n">Latest</th><th>Unit</th><th>Period</th><th class="n">Change</th><th>Frequency</th><th>Source</th></tr></thead>
<tbody>{''.join(browse_row(s, cats) for s in mine)}</tbody></table></div>
<div id="bseries" hidden></div>
</div></div>"""


def theme_page(th, themes, series, cats, built):
    mine = [s for s in series if s.theme_id == th["id"]]
    body = f"""<section class="band"><div class="wrap">
<div class="crumbs"><a href="/">Home</a> › <a href="/#themes">Themes</a> › {e(th['name'])}</div>
{browse_panel(th, mine, cats, series_nav(None, themes, series, cats, th["id"]), "h1", THEME_ABOUT.get(th['code'], '')) if mine else '<p class="empty">No series yet.</p>'}
</div></section>"""
    return page(f"{th['name']} – statistics.mv", body,
                f"{th['name']} statistics for the Maldives. {THEME_ABOUT.get(th['code'], '')}", f"/theme/{th['code']}/", built,
                scripts=["/assets/series.js", "/assets/browse.js"])


ERR_ICON = ('<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 12l2 2 4-4"/>'
            '<path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6l7-3Z"/></svg>')


def data_quality(reports):
    """the home page's link to /errors/: how to report an error and, when the build could read them, the counts of
    the approved reports"""
    reports = [r for r in reports or [] if r["m"] == "approved"]
    if reports:
        n = Counter(r["s"] for r in reports)
        done = n["Fixed"] + n["Not an error"]
        counts = (f'<p class="dqn"><b>{len(reports)}</b> reported · <b>{len(reports) - done}</b> being handled · '
                  f'<b>{n["Fixed"]}</b> fixed</p>')
    else:
        counts = ""
    return f"""<section class="band"><div class="wrap"><div class="dq">
<span class="ticon lg">{ERR_ICON}</span>
<div class="dqt"><h2>Data quality</h2><p>Spotted a figure that looks wrong? Tell us: we check every report against the
original source, and once checked it is shown on the series page with what we found. No account is needed.</p>{counts}</div>
<div class="dqa"><a class="rbtn" {report_attrs()}>Report an error</a><a class="rbtn2" href="/errors/">How reporting works <span aria-hidden="true">→</span></a></div>
</div></div></section>"""


def period_end(code):
    """when a period ends, in months since year 0: '2026-10' -> October, '2026-Q3' -> September (so they compare)"""
    y = int(code[:4])
    if "-Q" in code:
        return y * 12 + int(code[-1]) * 3
    return y * 12 + (int(code[5:7]) if len(code) >= 7 else 12)


def latest_figures(series, n=8):
    """the home page's latest monthly and quarterly figures: the newest first, at most one series a topic and two a
    theme, leaving out those already on the page and any whose figure has not moved in the last eight periods"""
    shown = {h[0] for h in HEADLINES} | {f[0] for f in FEATURED}
    pool = sorted((s for s in series if s.status == "active" and s.latest and s.default["f"] in ("M", "Q")
                   and s.series_id not in shown),
                  key=lambda s: (-period_end(s.latest["period"]), s.series_id))
    out, topics, themes = [], set(), Counter()
    for s in pool:
        vals = [v for _, v, _ in s.slice() if v is not None][-8:]
        if s.category_id in topics or themes[s.theme_id] >= 2 or len(set(vals)) < 2:
            continue
        out.append(s); topics.add(s.category_id); themes[s.theme_id] += 1
        if len(out) == n:
            break
    return out


def home_page(themes, series, by_id, built, cats, reports=None):
    tiles = []
    for sid, label, how in HEADLINES:
        s = by_id.get(sid)
        lt = s and (year_total(s) if how == "year_total" else s.latest)
        if not lt:
            continue
        ch, cls = change(lt["value"], lt["prev"], s.unit)
        v = lt["value"]
        big = f"{v / 1e6:.2f} M" if abs(v) >= 1e6 else value_html(v, s.unit) if (s.unit or "").strip() == "%" else fmt(v)
        note = (f'<span class="chg {cls}">{e(ch)}</span><span>on {e(plabel(lt["prev_period"]))}</span>' if ch
                else f'<span>{e(s.unit or "")}</span>')
        trend = tile_trend(s, how, lt)
        tiles.append(f'<a class="tile" href="/series/{sid}/" style="text-decoration:none"><div class="lab">{e(title_case(label))}, '
                     f'{e(plabel(lt["period"]))}</div><b>{big}</b>'
                     f'{f"<div class=tw>{trend}</div>" if trend else ""}<small>{note}</small></a>')
    def topics(t):          # the theme's categories, in the order of the sector tree
        ids = {s.category_id for s in series if s.theme_id == t["id"]}
        return [cats.get(c, {}).get("name", "Other") for c in sorted(ids, key=lambda c: topic_key(cats, c))]
    cards = "".join(f'<a class="tcard" href="/theme/{e(t["code"])}/"><span class="ticon">{theme_icon(t)}</span><h3>{e(t["name"])}</h3><p>{e(THEME_ABOUT.get(t["code"], ""))}</p>'
                    f'<p class="ttop">{" · ".join(e(c) for c in topics(t))}</p>'
                    f'<span class="n">{sum(1 for s in series if s.theme_id == t["id"])} series</span></a>'
                    for t in themes if any(s.theme_id == t["id"] for s in series))
    def feat(sid, title, text, since):     # a featured chart: what it is, its latest figure, the chart, where it comes from
        s = by_id[sid]; lt = s.latest
        stat = ""
        if lt:
            yr = lt.get("ago") is not None                 # a year ago: monthly figures are seasonal
            ch, cls = change(lt["value"], lt["ago"] if yr else lt["prev"], s.unit)
            on = plabel(lt["ago_period"] if yr else lt["prev_period"])
            unit = "" if pct_unit(s.unit) else f' <span class="fu">{e(s.unit or "")}</span>'
            stat = (f'<p class="fstat"><b>{value_html(lt["value"], s.unit) if pct_unit(s.unit) else fmt(lt["value"])}</b>{unit}'
                    f'<span class="fper">{e(plabel(lt["period"]))}</span>'
                    + (f'<span class="chg {cls}" title="Change on {e(on)}">{e(ch)} <span class="fon">on {e(on)}</span></span>' if ch else "") + '</p>')
        first = since or plabel(s.first_period)
        return (f'<article class="fcard"><p class="fkick">{e(s.theme["name"])} · {e(FREQ_NAME.get(s.default["f"], ""))}</p>'
                f'<h3><a href="/series/{sid}/">{e(title)}</a></h3>{stat}<p class="fnote">{e(text)}</p>'
                f'<div class="viz small" data-src="/series/{sid}/view.json" data-compact="1" role="img" aria-label="{e(title)}, {e(first)} to {e(plabel(s.last_period))}"></div>'
                f'<p class="ffoot"><span>Source: {e(source_name(s))}</span><a href="/series/{sid}/">Table and download <span aria-hidden="true">→</span></a></p></article>')
    feats = "".join(feat(a, title_case(b), c, d) for a, b, c, d in FEATURED if a in by_id)
    recent = latest_figures(series)
    chips = "".join(f'<a class="chip" style="text-decoration:none;display:inline-flex;align-items:center" '
                    f'href="/search/?q={q}">{q.title()}</a>' for q in ("fish", "inflation", "tourists", "electricity", "population"))
    body = f"""<header class="band hero" id="top"><div class="wrap">
<h1>Maldives in numbers, made simple</h1>
<p class="lede">{len(series)} statistical series from public sources, in one place: tourism, prices, population, the economy and more. Every figure is sourced and can be downloaded.</p>
<form class="search" action="/search/" role="search"><label class="sr" for="q">Search series</label>
<input id="q" name="q" type="search" placeholder="Search: fish, inflation, tourists, GDP, electricity…" autocomplete="off"><button type="submit" style="border-radius:10px;background:var(--ink);color:var(--bg);border-color:var(--ink)">Search</button></form>
<div class="chips"><span class="clab">Try</span>{chips}</div>
<div class="tiles">{''.join(tiles)}</div>
</div></header>
<section class="band" id="themes"><div class="wrap">
<h2>Browse by Theme</h2>
<p class="lede2">{len(themes)} themes, following the national Statistical Yearbook. Pick a theme to see its topics and series, then a series to see its figures.</p>
<div class="sgrid hbrowse">{series_nav(None, themes, series, cats)}<div class="smain"><div class="themes">{cards}</div></div></div>
</div></section>
<section class="band alt"><div class="wrap">
<h2>Trends at a Glance</h2>
<p class="lede2">Two of the most-watched series, over the long run. Point at a chart to read any month.</p>
<div class="trgrid">{feats}</div>
</div></section>
<section class="band promo" id="promo" aria-label="Sponsored" hidden><div class="wrap pbox"></div></section>
<section class="band"><div class="wrap">
<h2>Latest Monthly and Quarterly Figures</h2>
<div class="slist">{''.join(series_card(s) for s in recent)}</div>
</div></section>
{data_quality(reports)}"""
    return page("statistics.mv – Maldives in numbers", body,
                "Maldives statistics from public sources in one place: charts, tables and downloads.", "/", built,
                scripts=["/assets/series.js", "/assets/browse.js"])


def search_index(series):
    out = []
    for s in sorted(series, key=lambda s: s.series_id):
        lt = s.latest
        places = sorted({s.place_label(o[2]) for o in s.obs} - {""})
        mem = sorted({s.members[m]["name"] for o in s.obs for m in (o[3], o[4]) if m})
        out.append({"i": s.series_id, "n": s.name, "t": s.theme["name"], "c": s.category, "u": s.unit or "",
                    "f": FREQ_NAME.get(s.default["f"], ""), "fc": s.default["f"], **({"fa": fa} if len(fa := "".join(sorted({o[1] for o in s.obs if o[5] is not None}))) > 1 else {}),
                    "s": source_name(s), "r": f"{plabel(s.first_period)}–{plabel(s.last_period)}",
                    "v": f"{fmt(lt['value'])} {s.unit or ''} ({plabel(lt['period'])})" if lt else "",
                    "k": " ".join([s.full_name or "", s.description or "", " ".join(places),   # every place, so an
                                   " ".join(mem[:200])])[:6000]})                                 # island name finds it
    return out


def year_of(code):
    m = re.match(r"\d{4}", code or "")
    return int(m.group(0)) if m else None


def theme_index(mine, place_rank):
    """/theme/<CODE>/index.json for public/assets/browse.js: the places and breakdown items of every series in the
    sector, so its Locations, Breakdown and From/To filters can be drawn before any series' values are loaded."""
    places, items = Counter(), Counter()
    per = {}
    for s in mine:
        ps = {s.place_label(o[2]) or "" for o in s.obs} - {""}
        ms = {s.members[m]["name"] for o in s.obs for m in (o[3], o[4]) if m}
        places.update(ps)
        items.update(ms)
        ys = [y for y in (year_of(o[0]) for o in s.obs) if y]
        per[s.series_id] = (ps, ms, [min(ys), max(ys)] if ys else None)
    pl = sorted(places, key=lambda p: place_rank.get(p, (9, p)))
    it = sorted(items, key=lambda m: (-items[m], m))
    pi, ii = {p: j for j, p in enumerate(pl)}, {m: j for j, m in enumerate(it)}
    return {"places": pl, "items": it,
            "s": {sid: {"p": sorted(pi[p] for p in ps), "m": sorted(ii[m] for m in ms), "y": y} for sid, (ps, ms, y) in per.items()}}


def island_types(atolls, islands):
    """{island id: (category, usage)} from the official island list (public/data/reference/IslandList_20211101.csv),
    matched as the warehouse does it (scripts/warehouse/places.py): residential, tourism, industrial, institutional or
    uninhabited, and a usage such as "Airport". An island not in the list keeps its kind in the database."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent / "warehouse"))
        from places import load_island_list, match_islands
        listed = load_island_list()
    except Exception as x:          # the list or its atoll lookup is missing: the database's own kinds
        print(f"notice: island types not read from the island list ({x})")
        return {}
    by_code = {r["island_code"]: r for r in listed}
    found, missing = match_islands([(i["id"], atolls.get(i["atoll_id"], {}).get("code"), i["name"]) for i in islands.values()],
                                   listed)
    if missing:
        print(f"notice: {len(missing)} islands not in the island list; they keep the database's kind")
    return {iid: (by_code[c]["category"] or "island", by_code[c]["usage"]) for iid, c in found.items()}


def places_index(db_path, series):
    """/places/index.json for public/assets/places.js: atolls and cities, their islands, and the places each series
    has values for. Series counts include a place's islands."""
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    atolls = {r["id"]: dict(r) for r in db.execute("SELECT * FROM atolls ORDER BY id")}
    islands = {r["id"]: dict(r) for r in db.execute("SELECT * FROM islands ORDER BY name")}
    kind = island_types(atolls, islands)
    s_places, a_n, i_n = {}, Counter(), Counter()
    for s in series:
        keys = set()
        for o in s.obs:
            aid, iid = o[2]
            if iid and not aid and iid in islands:
                aid = islands[iid]["atoll_id"]
            if aid in atolls and atolls[aid]["kind"] not in ("national", "aggregate"):
                keys.add((aid, iid))
        if keys:
            s_places[s.series_id] = sorted(keys)
            for a in {k[0] for k in keys}:
                a_n[a] += 1
            for i in {k[1] for k in keys if k[1]}:
                i_n[i] += 1
    return {"atolls": [[a["id"], a["name"], a["code"], a["kind"], a_n[a["id"]]] for a in atolls.values() if a_n[a["id"]]],
            "islands": [[i["id"], i["atoll_id"], i["name"], i_n[i["id"]], *kind.get(i["id"], (i["kind"], None))]
                        for i in islands.values() if i_n[i["id"]]],
            "s": {sid: [list(k) for k in ks] for sid, ks in s_places.items()}}


def places_page(built):
    body = """<section class="band"><div class="wrap">
<div class="crumbs"><a href="/">Home</a> › Atolls &amp; Islands</div>
<h1>Atolls &amp; Islands</h1>
<p class="lede2">Every series with figures for a location. Pick an atoll or city, a type of island or an island to see what we hold about it.</p>
<div class="pfil" id="pfilters"><label>Atoll or City<select id="pAtoll"><option value="">All atolls and cities</option></select></label>
<label>Type of island<select id="pKind"><option value="">All types</option></select></label>
<label>Island<select id="pIsland"><option value="">All islands</option></select></label>
<button type="button" class="pclear" id="pClear" hidden>Clear</button></div>
<p class="psrc">Types of island from the island register of 1 November 2021.</p>
<div class="chipsel" id="pThemes"></div>
<div class="cnt" id="pCount" role="status"></div>
<div class="plist" id="pList"><div class="pempty">Choose an atoll or city to see its series.</div></div>
<noscript><p>This page needs JavaScript. Browse the <a href="/#themes">themes</a> instead.</p></noscript>
</div></section>"""
    return page("Atolls & Islands – statistics.mv", body, "Maldives statistics by atoll, city and island.", "/places/", built,
                scripts=["/assets/series.js", "/assets/places.js"])


def query_page(built):
    """/query/: one series at a time (query.js): find it, then compare its places and breakdowns as chips, pick the
    period and what to show (the number, its change on a year earlier, or its share of the total); one chart, the
    table under it, a CSV of what is shown and a link to this view."""
    body = """<section class="band"><div class="wrap qx">
<div class="crumbs"><a href="/">Home</a> › Query</div>
<h1>Query</h1>
<p class="lede2">Pick one series, then compare its places, breakdowns and years in one chart. Download exactly what you see.</p>
<div class="qstep">
<label class="qlab" for="qfind">1 · What do you want to look at?</label>
<div class="qfind" id="qbox">
<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
<input type="search" id="qfind" placeholder="Search for a series, e.g. tourist arrivals" autocomplete="off" role="combobox" aria-expanded="false" aria-controls="qsug" aria-autocomplete="list">
<div class="qpick" id="qpick" hidden><span class="qpn" id="qpn"></span><span class="qpm" id="qpm"></span></div>
<button type="button" class="qchange" id="qchange" hidden>Change series</button>
<ul class="qsug" id="qsug" role="listbox" aria-label="Series" hidden></ul>
</div>
<div class="qbrowse" id="qbrowse"><span class="qor">Or browse by theme</span>
<label>Theme<select id="qtheme" aria-label="Theme"><option value="">Choose a theme</option></select></label>
<label>Series<select id="qser" aria-label="Series"><option value="">Choose a series</option></select></label></div>
<p class="qpop" id="qpop">Popular: <button type="button" data-id="PRI.18.002">Inflation rate</button> · <button type="button" data-id="TOU.24.003">Tourist arrivals</button> · <button type="button" data-id="NAC.25.002">GDP</button> · <button type="button" data-id="POP.35.003">Population projections</button> · <button type="button" data-id="TRD.27.004">Imports by origin</button></p>
</div>
<div id="qwork" hidden>
<section class="qcmp" aria-labelledby="qcmph"><h2 class="qlab" id="qcmph">2 · Compare</h2><div id="qrows"></div></section>
<section class="qres" id="qres">
<div class="qhd"><h2 id="qtitle"></h2><span class="qmeta" id="qmeta"></span></div>
<p class="chnote" id="chnote" hidden></p>
<div class="sxchart"><div class="legend" id="lines"></div><div class="viz" id="qviz" role="img" aria-label="Chart of the series picked; the values are in the table below"></div></div>
<div class="qfoot"><p class="qsrc" id="qsrc"></p><div class="qtools"><button type="button" class="qdl" data-act="csv">Download CSV</button></div></div>
<h2 class="qnum">The numbers</h2>
<div class="sxtable"><div id="vtable"></div></div>
<div id="ctl" hidden></div>
</section>
</div>
<p class="sr" id="qlive" role="status" aria-live="polite"></p>
<noscript><p>The query page needs JavaScript.</p></noscript>
</div></section>"""
    return page("Query – statistics.mv", body, "Chart any Maldives statistical series: compare its places, breakdowns and years, and download what you see.",
                "/query/", built, scripts=["/assets/series.js", "/assets/query.js"])


# ----------------------------------------------------------------------------- data gaps (/gaps/)
GAP_FREQ = {"A": 1, "Q": 4, "M": 12}          # frequencies checked for gaps; daily series are left out


def period_ord(code, f):
    """a period code as a count of periods since year 0 (2021 -> 2021; 2021-03 -> 2021*12+2; 2021-Q2 -> 2021*4+1)."""
    y = int(code[:4])
    if f == "A":
        return y
    return y * GAP_FREQ[f] + int(code[-1] if f == "Q" else code[5:7]) - 1


def ord_label(n, f, year=True):
    if f == "A":
        return str(n)
    y, k = divmod(n, GAP_FREQ[f])
    name = f"Q{k + 1}" if f == "Q" else MONTHS[k]
    return f"{name} {y}" if year else name


def gap_runs(missing, f):
    """missing periods (as period_ord numbers, sorted) -> labels of each run of consecutive periods:
    2022, 2023, 2024 -> "2022–2024"; Jan..Dec 2021 -> "Jan–Dec 2021"; Q4 2009..Q2 2010 -> "Q4 2009–Q2 2010"."""
    runs, out = [], []
    for n in missing:
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    for a, b in runs:
        if a == b:
            out.append(ord_label(a, f))
        elif f != "A" and a // GAP_FREQ[f] == b // GAP_FREQ[f]:
            out.append(f"{ord_label(a, f, False)}–{ord_label(b, f)}")
        else:
            out.append(f"{ord_label(a, f)}–{ord_label(b, f)}")
    return out


def series_gaps(s):
    """[(frequency, first, last, missing periods (ord), periods in range, periods with figures (ord))] for each
    frequency of a series that has
    periods with no figures at all between its first and last period."""
    by = defaultdict(set)
    for o in s.obs:
        if o[1] in GAP_FREQ:
            by[o[1]].add(period_ord(o[0], o[1]))
    out = []
    for f, have in by.items():
        lo, hi = min(have), max(have)
        miss = [n for n in range(lo, hi + 1) if n not in have]
        if miss:
            out.append((f, lo, hi, miss, hi - lo + 1, sorted(have)))
    return out


def last_updates(data):
    """{website series ID: (date, kind)}: when each series' figures last changed, from the revision history
    (public/data/history/*.parquet, scripts/warehouse/history.py). kind is "sync" (a source update picked up by the
    site, dated to the day) or "edition" (a yearly publication, dated to its year). Empty without duckdb or history."""
    files = sorted((data / "history").glob("*.parquet")) if data else []
    if not files:
        return {}
    try:
        import duckdb
    except ImportError:
        return {}
    out = {}
    rows = duckdb.sql("SELECT series_id, vintage_kind, max(event_date) FROM read_parquet(?) GROUP BY 1, 2",
                      params=[[str(f) for f in files]]).fetchall()
    for sid, kind, day in rows:
        if day and (sid not in out or day > out[sid][0]):
            out[sid] = (day, kind)
    return out


def updated_cell(u):
    if not u:
        return '<td class="gup">–</td>'
    day, kind = u
    if kind == "edition":            # dated 1 January of the edition's year: show the year only
        return f'<td class="gup">{day.year}<small>yearly publication</small></td>'
    return f'<td class="gup">{day.day} {MONTHS[day.month - 1]} {day.year}<small>source update</small></td>'


def gaps_page(built, series, themes, updates=None):
    """/gaps/: every series with periods missing inside its range. Series collected only in some years (more than half
    of the range empty: the census, elections and the like) are not gaps and are left out."""
    updates = updates or {}
    rows, nper, occasional = [], 0, set()
    for s in series:
        for f, lo, hi, miss, span, have in series_gaps(s):
            if len(miss) / span > 0.5:
                occasional.add(s.series_id)
                continue
            rows.append((s, f, lo, hi, miss))
            nper += len(miss)
    order = {t["id"]: i for i, t in enumerate(themes)}
    rows.sort(key=lambda r: (order.get(r[0].theme_id, 99), -len(r[4]), r[0].series_id))
    nser = len({r[0].series_id for r in rows})
    occasional -= {r[0].series_id for r in rows}
    used = [t for t in themes if any(r[0].theme_id == t["id"] for r in rows)]

    def row(s, f, lo, hi, miss):
        runs = gap_runs(miss, f)
        chips = "".join(f"<span>{e(x)}</span>" for x in runs[:6])
        more = f'<span class="gmore" title="{e(", ".join(runs[6:]))}">+{len(runs) - 6} more</span>' if len(runs) > 6 else ""
        return (f'<tr data-theme="{e(s.theme["code"])}"><td class="s"><a href="/series/{e(s.series_id)}/">{e(s.name)}</a>'
                f'<small>{e(s.series_id)}</small></td><td>{e(s.theme["name"])}</td><td>{e(FREQ_NAME[f])}</td>'
                f'<td>{e(ord_label(lo, f))}–{e(ord_label(hi, f))}</td><td class="gmiss"><div class="gruns">{chips}{more}</div></td>'
                f'<td class="n" data-l="missing">{len(miss)}</td>{updated_cell(updates.get(s.series_id))}</tr>')

    body = f"""<section class="band"><div class="wrap">
<div class="crumbs"><a href="/">Home</a> › Data gaps</div>
<h1>Data gaps</h1>
<p class="lede2">Years, quarters or months with no figures inside a series' range: between its first and its latest figure.
A gap usually means the source did not publish that period, or has not published it yet.</p>
<ul class="gnotes">
<li><b>What counts as a gap.</b> A period with no figure at all for the series. A figure missing for only one atoll,
island or breakdown is not counted.</li>
<li><b>Not counted.</b> Series that are collected only in some years, such as the census and elections
({len(occasional)} series), because their empty years are expected. Daily series are not checked.</li>
<li><b>Last updated.</b> When the series' figures last changed on this site: the day a source update was picked up,
or the year of the yearly publication the figures come from. It changes on its own whenever a series is updated.</li>
<li><b>Kept up to date.</b> This page is rebuilt with the rest of the site, so a gap disappears as soon as the
missing figures are published and added.</li>
</ul>
<div class="gsum"><div><b>{nser}</b><span>series with gaps</span></div><div><b>{nper:,}</b><span>missing periods</span></div>
<div><b>{len(series) - nser}</b><span>series with no gaps</span></div></div>
<div class="viz-ctl ftr gftr" id="gfilters"><label>Theme<select id="gTheme"><option value="">All themes</option>{"".join(f'<option value="{e(t["code"])}">{e(t["name"])}</option>' for t in used)}</select></label>
<button type="button" class="freset" id="gReset" hidden>Clear</button></div>
<p class="cnt" id="gCount" role="status">{nser} series · {nper:,} missing periods</p>
<div class="dtw gtw"><table class="dt gtab"><thead><tr><th class="s">Series</th><th>Theme</th><th>Frequency</th><th>Range</th><th>Gaps</th><th class="n">Periods missing</th><th>Last updated</th></tr></thead>
<tbody>{"".join(row(*r) for r in rows)}</tbody></table></div>
<p class="gempty" id="gEmpty" hidden>No gaps in this theme.</p>
<p class="psrc">Checked when the site was last built ({e(built)}). Know where a missing figure was published? <a href="/errors/">Tell us</a>.</p>
</div></section>"""
    return page("Data gaps – statistics.mv", body, "Every Maldives statistics series on statistics.mv with years, quarters or "
                "months missing, which periods, and when each series was last updated.", "/gaps/", built, scripts=["/assets/gaps.js"])


def errors_page(built):
    """/errors/: how to report an error and what happens to a report. Reports are not listed here: once an Admin has
    approved one in the admin portal, it is shown on its series page (report_notice())."""
    body = f"""<section class="band"><div class="wrap">
<div class="crumbs"><a href="/">Home</a> › Report an error</div>
<h1>Report an error</h1>
<p class="lede2">Spotted a figure that looks wrong? Choose <b>Report an error</b> on the series page, or use the button below.
No account is needed.</p>
<p class="ereport"><a class="rbtn" {report_attrs()}>Report an error</a></p>
<noscript><p class="lede2">The report form needs JavaScript. You can also email <b>hello@statistics.mv</b> with the series and what looks wrong.</p></noscript>
<h2 style="margin-top:34px;font-size:22px">What happens to a report</h2>
<ol class="esteps">
<li><b>You send it.</b> It names the series, the period and what looks wrong. Your email, if you give one, is only used to reply to you and is never published.</li>
<li><b>An admin checks it.</b> Every report waits for one of the site's admins, who approves it or, for spam and reports that are not about the data, rejects it.</li>
<li><b>It is shown on the series page.</b> An approved report appears under the series title with its status, and is updated as the figure is checked against the original source.</li>
</ol>
<h2 style="margin-top:34px;font-size:22px">What the statuses mean</h2>
<dl class="meta">
<dt>Open</dt><dd>Reported, not yet looked at.</dd>
<dt>Under review</dt><dd>Being checked against the original source.</dd>
<dt>Confirmed</dt><dd>The figure is wrong here; a correction is on the way.</dd>
<dt>Fixed</dt><dd>Corrected on the site.</dd>
<dt>Not an error</dt><dd>The figure matches the original source; the reason is given in the report.</dd>
</dl>
</div></section>"""
    return page("Report an error – statistics.mv", body, "How to report an error in a statistics.mv series, and what happens next.",
                "/errors/", built)


def admin_data(out, series, data):
    """files for the admin portal's Data imports (public/assets/admin-data.js), not linked from the site:
    admin/lines/<ID>.json   the source lines a website series is built from, which are what the importer changes:
                            [code, source ID, label, frequency, [[period, value, corrected?], ... the last 12]]
    admin/meta.json         themes, places, the importer's columns, and every website series' frequency and range
    admin/template.*        the import templates (public/data/manual/)"""
    import shutil
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build_db import THEME_ID, norm_period, period_row
    from import_data import COLUMNS, Catalogue
    from manual_data import canon_period
    from reference import ATOLLS
    if not data or not (data / "ids.json").exists():
        return 0
    cat = Catalogue(data)
    src_id = {}
    if (data / "ids_source.json").exists():
        src_id = json.loads((data / "ids_source.json").read_text(encoding="utf-8"))["series"]
    cf = data / "manual" / "corrections.json"
    corr = {(c["series"], c["period"]): c for c in json.loads(cf.read_text(encoding="utf-8"))["corrections"]} if cf.exists() else {}
    seen = {}

    def line(code):
        if code in seen:
            return seen[code]
        try:
            doc = cat.doc(code)
        except Exception:                                # combined (cur-) or missing: not importable
            seen[code] = None
            return None
        f = cat.frequency(doc) or ""
        label = doc.get("label") or " › ".join(x for x in (doc.get("group"), doc.get("name")) if x) or doc.get("title") or code
        pts = []
        for p in doc.get("data") or []:
            if p.get("value") in (None, ""):
                continue
            per = canon_period(p["period"]) if "period" in p else norm_period(p["date"], f) if f else None
            if per:
                v = p["value"]
                pts.append([per, float(f"{v:.8g}") if isinstance(v, float) else v])
        pts.sort(key=lambda x: (period_row(x[0]) or [0] * 6)[5] or x[0])
        last = []
        for per, v in pts[-12:]:
            c = corr.get((code, per))
            last.append([per, c["value"], 1] if c and c["action"] != "delete" else [per, int(v) if isinstance(v, float) and v.is_integer() else v, 0])
        seen[code] = [code, src_id.get(code, ""), label, f, last]
        return seen[code]

    n = 0
    for s in series:
        rows = [x for x in (line(c) for c in sorted(set(s.lineage))) if x]
        write(out, f"admin/lines/{s.series_id}.json", json.dumps(rows, ensure_ascii=False, separators=(",", ":")))
        n += 1
    meta = {"themes": list(THEME_ID), "places": [[c, nm] for c, nm, *_ in ATOLLS], "columns": COLUMNS,
            "series": {s.series_id: [s.default["f"], s.first_period, s.last_period] for s in series}}
    write(out, "admin/meta.json", json.dumps(meta, ensure_ascii=False, separators=(",", ":")))
    for f in ("template.xlsx", "template.csv", "example.csv"):
        if (data / "manual" / f).exists():
            shutil.copyfile(data / "manual" / f, Path(out) / "admin" / f)
    return n


def admin_page(built):
    """/admin/: a clickable design prototype of the admin portal (public/assets/admin.js) with sample data kept in the
    browser. Not linked from the site, not in the sitemap, and marked noindex."""
    body = """<section class="band"><div class="wrap">
<div class="crumbs"><a href="/">Home</a> › Admin</div>
<h1>Admin portal</h1>
<div class="abanner"><b>Design prototype – sample data.</b> Users, subscriptions, adverts and payments here are examples kept only in
this browser, so every button can be tried; nothing is emailed, charged or published. On the live site, adverts and the social media
links are saved through the admin API and shown on the home page and in the footer. Reported errors are sample reports too, plus any
you send with the form in this browser; on the live site the queue is read from the admin API. Feature ideas work the same way.
Data imports here are checked in
the browser and then only pretend to run; on the live site they go to the importer, which updates the database, the warehouse and the site.
The working portal needs a server: Cloudflare Pages Functions with a D1 database, sign-in through Cloudflare Access with 2-step
verification, and Stripe for payments.</div>
<p id="aflash" class="aflash" role="status" hidden></p>
<div class="adm" id="admin"><div id="anav" role="navigation" aria-label="Admin sections"></div><div id="amain"></div>
</div>
<noscript><p>The admin portal needs JavaScript.</p></noscript>
</div></section>"""
    doc = page("Admin portal – statistics.mv", body, "statistics.mv admin portal (prototype).", "/admin/", built,
               '<meta name="robots" content="noindex,nofollow">', ["/assets/admin-data.js", "/assets/admin-promo.js", "/assets/admin-ideas.js", "/assets/admin.js"])
    # it is served at its own address (ADMIN_URL, functions/_middleware.js): its links to the site go to the site
    doc = re.sub(r'(href|action)="/(?!assets/)', rf'\1="{SITE_URL}/', doc)
    return doc.replace(f'{SITE_URL}/admin/"', f'{ADMIN_URL}/"').replace('id="admin">', f'id="admin" data-site="{SITE_URL}">', 1)


def strict_csp(doc):
    """A page that stands alone (the coming soon page): add a Content-Security-Policy that lets only its own inline
    scripts (by their SHA-256, computed here so it always matches) and the site's own files run. Styles may be inline
    (the chart's bars), fonts come from Google Fonts (fonts.googleapis.com, fonts.gstatic.com); with GA_MEASUREMENT_ID, the Google tag may load and report; promo.js asks /api/promo, on the same site."""
    hashes = " ".join("'sha256-" + base64.b64encode(hashlib.sha256(m.encode("utf-8")).digest()).decode() + "'"
                      for m in re.findall(r"<script>(.*?)</script>", doc, re.S))
    ga = " " + GA_CSP if GA_ID else ""
    policy = ("default-src 'self'; script-src 'self' " + hashes + (" https://www.googletagmanager.com" if GA_ID else "")
              + "; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
              "font-src 'self' https://fonts.gstatic.com; img-src 'self' data:" + ga + "; connect-src 'self'" + ga
              + "; base-uri 'self'; object-src 'none'; form-action 'self'")
    return doc.replace("<head>", f'<head>\n<meta http-equiv="Content-Security-Policy" content="{policy}">\n{GA_HEAD}', 1)


def build(db_path, out, data):
    themes, cats, series_map = load(db_path)
    built = date.today().isoformat()
    series = [s for s in series_map.values() if s.obs]
    by_id = {s.series_id: s for s in series}
    reports = fetch_reports()
    APPROVED.clear()
    for r in reports or []:
        if r["m"] == "approved":
            APPROVED.setdefault(r["id"], []).append(r)
    for s in series:
        write(out, f"series/{s.series_id}/index.html", series_page(s, data, built, series_nav(s, themes, series, cats)))
        write(out, f"series/{s.series_id}/data.json", json.dumps(data_json(s), ensure_ascii=False, separators=(",", ":")))
    for sid, _, _, since in FEATURED:                 # home page charts: the default view only (a few KB)
        if sid in by_id:
            write(out, f"series/{sid}/view.json", json.dumps(data_json(by_id[sid], default_only=True, since=since),
                                                             ensure_ascii=False, separators=(",", ":")))
    rank = {}
    for s in series:
        for o in s.obs:
            lab = s.place_label(o[2]) or ""
            if lab and lab not in rank:
                rank[lab] = s.place_key(o[2])
    for th in themes:
        write(out, f"theme/{th['code']}/index.html", theme_page(th, themes, series, cats, built))
        mine = [s for s in series if s.theme_id == th["id"]]
        write(out, f"theme/{th['code']}/index.json", json.dumps(theme_index(mine, rank), ensure_ascii=False, separators=(",", ":")))
    write(out, "places/index.json", json.dumps(places_index(db_path, series), ensure_ascii=False, separators=(",", ":")))
    write(out, "places/index.html", places_page(built))
    write(out, "query/index.html", query_page(built))
    write(out, "errors/index.html", errors_page(built))
    write(out, "gaps/index.html", gaps_page(built, series, themes, last_updates(data)))
    write(out, "admin/index.html", admin_page(built))
    admin_data(out, series, data)
    write(out, "index.html", home_page(themes, series, by_id, built, cats, reports))
    write(out, "search.json", json.dumps(search_index(series), ensure_ascii=False, separators=(",", ":")))
    write(out, "search/index.html", page("Search – statistics.mv", """<section class="band"><div class="wrap">
<h1>Search</h1>
<form class="bigsearch" role="search" id="sform"><label class="sr" for="sq">Search series</label>
<input id="sq" name="q" type="search" placeholder="e.g. inflation, tourist arrivals, NAC.25.004"><button type="submit">Search</button></form>
<p class="lede2" id="scount" role="status"></p>
<div class="results" id="results"></div>
<noscript><p>Search needs JavaScript. Browse the <a href="/#themes">themes</a> instead.</p></noscript>
</div></section>""", "Search Maldives statistics by name, topic or series ID.", "/search/", built, scripts=["/assets/search.js"]))
    n = sqlite3.connect(db_path).execute("SELECT COUNT(*) FROM observations").fetchone()[0]
    figures = f"{n // 100_000 / 10:g} million+" if n >= 1_000_000 else f"{n // 1000 * 1000:,}+"
    counts = lambda t: t.replace("{{series}}", f"{len(series):,}").replace("{{themes}}", str(len(themes))).replace("{{figures}}", figures)
    # the "coming soon" page: a page of its own (no site layout). scripts/build_site.py puts it at / while the Pages
    # variable COMING_SOON is set; otherwise it stays at /coming-soon/, hidden from search engines
    soon = strict_csp(counts((ROOT / "site" / "coming-soon.html").read_text(encoding="utf-8")).replace("{{logo}}", LOGO))
    write(out, "coming-soon/index.html", soon.replace("</title>", '</title>\n<meta name="robots" content="noindex">', 1))
    for name, title, desc in (
            ("about", "About", "Where the Maldives statistics on statistics.mv come from, how often they are updated, "
                               "the site's independence and AI use, and how to reuse the figures."),
            ("privacy", "Privacy policy", "What statistics.mv collects (as little as possible), why, and how long it is "
                                          "kept. No sign-in needed, no tracking cookies, nothing sold.")):
        text = (ROOT / "site" / f"{name}.html").read_text(encoding="utf-8")
        if name == "about":  # its own sections; {{series}}, {{themes}} and {{figures}} are the live counts
            body = counts(text)
        else:
            body = f'<section class="band"><div class="wrap doc">{text}</div></section>'
        write(out, f"{name}/index.html", page(f"{title} – statistics.mv", body, desc, f"/{name}/", built))
    for path in ("404.html", "not-found/index.html"):  # /not-found/: a page to link to for things not ready yet
        write(out, path, page("Page not found – statistics.mv", NOT_FOUND, "Page not found", "/404.html", built,
                              '<meta name="robots" content="noindex">', ["/assets/notfound.js"]))
    urls = ["/", "/search/", "/places/", "/query/", "/gaps/", "/errors/", "/about/", "/privacy/", "/warehouse/"] + [f"/theme/{t['code']}/" for t in themes] + \
           [f"/series/{s.series_id}/" for s in sorted(series, key=lambda s: s.series_id)]
    write(out, "sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + "".join(f"<url><loc>{SITE_URL}{u}</loc><lastmod>{built}</lastmod></url>\n" for u in urls) + "</urlset>\n")
    write(out, "robots.txt", f"User-agent: *\nAllow: /\nDisallow: /admin/\nSitemap: {SITE_URL}/sitemap.xml\n")
    return {"series pages": len(series), "theme pages": len(themes), "series without values": len(series_map) - len(series)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--db", type=Path, default=ROOT / "dist" / "db" / "statistics.db")
    ap.add_argument("--out", type=Path, default=ROOT / "dist")
    ap.add_argument("--data", type=Path, default=ROOT / "public" / "data")
    a = ap.parse_args()
    print("pages:", json.dumps(build(a.db, a.out, a.data)))


if __name__ == "__main__":
    main()

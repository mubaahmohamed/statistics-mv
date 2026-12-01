#!/usr/bin/env python3
"""
Read the MBS Data Explorer Portal (app.statisticsmaldives.gov.mv/dataportal/) into statistics.mv series.

The portal's dashboards carry their data inside each page, so this reads the page and pulls the data out.
Only what the other sources don't already have is kept:
  - GDP: monthly real GDP (2014 onwards) and quarterly GDP at current prices. Quarterly real GDP is
    skipped: the MMA Statistics Database already has it.
  - Population projections 2022-2062: Republic, Malé, all atolls, the 20 atolls and cities,
    by sex, Maldivians and resident foreigners.
  - Essential Commodities Price Index: index, monthly and annual change, for Republic, Malé and atolls.
  - Public finance (monthly): revenue, expenditure by type and by function.
  - CPI is skipped: the MMA Statistics Database has the same CPI and is updated sooner.

Output: public/data/portal/series/*.json (same shape as the Yearbook series) and catalog.json, report.json.
Usage:  python3 scripts/mbs_dataportal.py [--out public/data/portal] [--from-dir saved_pages/]
"""
import argparse
import hashlib
import html
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

PORTAL = "https://app.statisticsmaldives.gov.mv/dataportal/"
PAGES = {"gdp": "maldives_gdp_dashboard.html", "population": "maldives_population_dashboard.html",
         "ecpi": "ecpi_dashboard.html", "finance": "pf-dashboard.html"}
UA = "statistics.mv-dataportal-reader/1.0 (+https://statistics.mv)"
SOURCE = "Maldives Bureau of Statistics, Data Explorer Portal"
# portal region keys -> statistics.mv atoll codes (scripts/reference.py)
REGION = {"Republic": "MV", "REP": "MV", "Maale": "MLE", "Male'": "MLE", "MAALE": "MLE", "Atolls": "ATL", "ATOLL": "ATL",
          "HA": "HA", "HDh": "HDh", "Sh": "Sh", "N": "N", "Raa": "R", "R": "R", "B": "B", "Lh": "Lh", "K": "K", "AA": "AA",
          "ADh": "ADh", "V": "V", "M": "M", "F": "F", "Dh": "Dh", "Th": "Th", "L": "L", "GA": "GA", "GDh": "GDh",
          "Gn": "Gn", "S": "S"}
REGION_NAME = {"MV": "Republic", "MLE": "Malé", "ATL": "Atolls"}
POP_MEASURES = ["Total", "Male", "Female", "Maldivians", "Maldivian males", "Maldivian females",
                "Resident foreigners", "Foreign males", "Foreign females"]
FIN_TABLES = {"table1": "Government finance: summary", "table2": "Government revenue",
              "table3": "Government expenditure by type", "table4": "Government expenditure by function (COFOG)"}
WORDS = {"gst": "GST", "psip": "PSIP", "sdf": "SDF", "cofog": "COFOG", "nontax": "Non-tax", "writeoffs": "write-offs",
         "aasandha": "Aasandha", "defense": "defence"}


def fetch(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:                                   # noqa: BLE001
            err = e
            time.sleep(4 * (i + 1))
    raise RuntimeError(f"could not fetch {url}: {err}")


def json_after(page, pattern):
    """The JSON object or array that starts right after `pattern` (a regex) in the page."""
    m = re.search(pattern, page)
    if not m:
        return None
    k = m.end()
    while page[k].isspace():
        k += 1
    open_, close = page[k], {"{": "}", "[": "]"}.get(page[k])
    if not close:
        return None
    depth, in_str, q, j = 0, False, "", k
    while j < len(page):
        c = page[j]
        if in_str:
            if c == "\\":
                j += 2
                continue
            if c == q:
                in_str = False
        elif c in "\"'":
            in_str, q = True, c
        elif c == open_:
            depth += 1
        elif c == close:
            depth -= 1
            if not depth:
                return json.loads(page[k:j + 1])
        j += 1
    return None


def script_json(page, element_id):
    m = re.search(r'<script[^>]*id=["\']%s["\'][^>]*>(.*?)</script>' % re.escape(element_id), page, re.S)
    return json.loads(html.unescape(m.group(1))) if m else None


def humanize(key):
    s = " ".join(WORDS.get(w, w) for w in key.split("_"))
    for a, b in (("goods services", "goods and services"), ("revenue grants", "revenue and grants"),
                 ("business property", "business and property"), ("fees charges", "fees and charges"),
                 ("losses write-offs", "losses and write-offs"), ("retirement benefits gratuities", "retirement benefits and gratuities"),
                 ("salaries wages", "salaries and wages"), ("repairs maintenance", "repairs and maintenance"),
                 ("housing community", "housing and community"), ("recreation culture religion", "recreation, culture and religion"),
                 ("public order safety", "public order and safety"), ("admin operational", "administrative and operational")):
        s = s.replace(a, b)
    return s[:1].upper() + s[1:]


def sentence(t):
    t = re.sub(r"\s+", " ", t or "").strip()
    return t[:1].upper() + t[1:].lower() if t.isupper() else t


def qkey(q):                                                     # 2003Q1 -> 2003-Q1
    m = re.fullmatch(r"(\d{4})\s*-?\s*Q([1-4])", str(q))
    return f"{m.group(1)}-Q{m.group(2)}" if m else str(q)


class Out:
    def __init__(self):
        self.series = {}

    def add(self, key, theme, table, title, label, unit, freq, periods, values, place=None, note=None):
        pts = [{"period": p, "value": v} for p, v in zip(periods, values)
               if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if len(pts) < 2:
            return
        sid = "p" + hashlib.sha1(key.encode()).hexdigest()[:10]
        doc = {"id": sid, "theme": theme, "table": table, "title": title, "label": label, "unit": unit,
               "frequency": freq, "source": SOURCE, "data": pts}
        if place:
            doc["place"] = place
        if note:
            doc["note"] = note
        self.series[sid] = doc


def read_gdp(page, out, rep):
    d = json_after(page, r"(?:const|let|var)\s+DATA\s*=")
    real, nominal = d["real"], d["nominal"]
    months = real.get("monthly", {}).get("months", [])
    for s in real.get("monthly", {}).get("series", []):
        out.add(f"gdp|real|M|{s['name']}", "National Accounts", "Monthly GDP (constant prices)",
                "Monthly gross domestic product, constant prices", s["name"], "MVR million", "M", months, s["values"])
    qs = [qkey(q) for q in nominal["quarters"]]
    for s in nominal["series"]:
        out.add(f"gdp|nominal|Q|{s['name']}", "National Accounts", "Quarterly GDP (current prices)",
                "Quarterly gross domestic product, current prices", s["name"], "MVR million", "Q", qs, s["values"])
    rep["gdp"] = {"monthly_series": len(real.get("monthly", {}).get("series", [])), "nominal_series": len(nominal["series"]),
                  "months": f"{months[0]}..{months[-1]}" if months else None}


def read_population(page, out, rep):
    d = json_after(page, r"(?:const|let|var)\s+DATA\s*=")
    n = 0
    for region, years in d["regions"].items():
        code = REGION.get(region)
        ys = sorted(years, key=int)
        for i, measure in enumerate(POP_MEASURES):
            vals = [years[y][i] if i < len(years[y]) else None for y in ys]
            name = REGION_NAME.get(code, region)
            out.add(f"pop|{region}|{measure}", "Population", "Population projections", "Population projections, 2022-2062",
                    f"{name} › {measure}", "persons", "A", ys, vals, place=code,
                    note="Projections. 2022 is the census base year.")
            n += 1
    rep["population"] = {"regions": len(d["regions"]), "series": n}


def read_ecpi(page, out, rep):
    d = json_after(page, r"(?:const|let|var)\s+ECPI_DATA\s*=")
    names = {"index": ("Index", "index"), "mom": ("Change on previous month", "%"), "yoy": ("Change on same month last year", "%")}
    n = 0
    for region, measures in d.items():
        code = REGION.get(region)
        for m, block in measures.items():
            if m not in names:
                continue
            for row in block["rows"]:
                desc = sentence(row.get("desc") or row["code"])
                out.add(f"ecpi|{region}|{m}|{row['code']}", "Prices", "Essential Commodities Price Index",
                        "Essential Commodities Price Index", f"{REGION_NAME.get(code, region)} › {desc} › {names[m][0]}",
                        names[m][1], "M", block["dates"], row["values"], place=code)
                n += 1
    rep["ecpi"] = {"series": n}


def read_finance(page, out, rep):
    d = script_json(page, "fiscal-data")
    dates, meta = d["dates"], d.get("meta", {})
    unit = f"{meta.get('currency', 'MVR')} {meta.get('unit', 'millions').rstrip('s')}"
    n = 0
    for t, title in FIN_TABLES.items():
        for key, vals in d.get(t, {}).items():
            out.add(f"pf|{t}|{key}", "Public Finance", title, title, humanize(key), unit, "M", dates, vals,
                    note=meta.get("note"))
            n += 1
    rep["finance"] = {"series": n, "latest_update": meta.get("latest_update")}


def main():
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=here.parent / "public" / "data" / "portal")
    ap.add_argument("--from-dir", type=Path, help="read saved dashboard pages from this folder instead of the web")
    args = ap.parse_args()
    out, rep = Out(), {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "failed": {}}
    for name, page in PAGES.items():
        try:
            body = (args.from_dir / page).read_text(encoding="utf-8") if args.from_dir else fetch(PORTAL + page)
            {"gdp": read_gdp, "population": read_population, "ecpi": read_ecpi, "finance": read_finance}[name](body, out, rep)
        except Exception as e:                                   # noqa: BLE001 - one broken dashboard must not stop the rest
            rep["failed"][name] = f"{e.__class__.__name__}: {e}"
            print(f"{name}: FAILED {e}", flush=True)
    sdir = args.out / "series"
    sdir.mkdir(parents=True, exist_ok=True)
    changed = 0
    for sid, doc in out.series.items():
        p, new = sdir / f"{sid}.json", json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
        if not p.exists() or p.read_text(encoding="utf-8") != new:
            p.write_text(new, encoding="utf-8")
            changed += 1
    if not rep["failed"]:                                        # only prune when every dashboard was read
        for old in sdir.glob("*.json"):
            if old.stem not in out.series:
                old.unlink()
                changed += 1
    catalog = [{k: d[k] for k in ("id", "theme", "table", "label", "unit", "frequency")} | {"first": d["data"][0]["period"],
               "last": d["data"][-1]["period"], "n": len(d["data"])} for d in out.series.values()]
    (args.out / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")
    rep["series"], rep["changed"] = len(out.series), changed
    (args.out / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Data portal: {len(out.series)} series, {changed} files changed, failed: {list(rep['failed']) or 'none'}")
    gh = os.environ.get("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a") as fh:
            fh.write(f"changed={'true' if changed else 'false'}\n")


if __name__ == "__main__":
    main()

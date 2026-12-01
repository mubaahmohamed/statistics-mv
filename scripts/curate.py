"""
Curated series: turns the many raw pieces the Yearbook harvester produces into one series per measure.

A curated series is one measure (e.g. Rainfall) with one unit. Each of its values is tied to
  - a period from the shared periods table (a year, quarter, month or day), and
  - a place (atoll and/or island), when the figure is for a place.
So "Rainfall" is a single series holding every station and every month, plus each year's total.

Where the same value comes from several Yearbook editions or the Statistical Archive, the newest
edition wins and disagreements are counted in the report.

Themes are added here one at a time (Geography first). Raw series of a curated theme are not loaded
as separate series any more.
"""
import re
from collections import defaultdict

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

# ------------------------------------------------------------------------------------------- Geography
# Weather stations of the Maldives Meteorological Service: text that names them -> (atoll code, island)
STATIONS = [(r"hanimaadhoo", ("HDh", "Hanimaadhoo")), (r"kadhdhoo", ("L", "Kadhdhoo")),
            (r"kaadedh?dhoo|kaadedhoo", ("GDh", "Kaadedhdhoo")), (r"\bs\.?\s*gan\b|\bgan\b", ("S", "Gan")),
            (r"\bmal[eé]'?\b|\bmale\b|maale", ("MLE", None))]

GEOGRAPHY = {
    "theme": "Geography",
    "category": "Climate",
    "source": "Maldives Meteorological Service",          # used when the tables do not name one
    "about": "Weather station records of the Maldives Meteorological Service, as published by the Maldives Bureau "
             "of Statistics (Statistical Yearbook and Statistical Archive).",
    "series": [
        # key, name, unit, what the year value is, how to recognise the raw tables (title + label text)
        ("rainfall", "Rainfall", "millimetres", "total", r"rainfall", r"sunshine and rainfall"),
        ("sunshine", "Sunshine duration", "hours", "total", r"duration of sunshine|sunshine", r"sunshine and rainfall"),
        ("temp_max", "Average daily maximum temperature", "°C", "average", r"maximum temperature", None),
        ("temp_min", "Average daily minimum temperature", "°C", "average", r"minimum temperature", None),
        ("humidity", "Relative humidity", "%", "average", r"humidity", None),
        ("wind", "Wind speed", "miles per hour", "average", r"wind speed|wind direction and speed", None),
    ],
}

CURATED = {"Geography": GEOGRAPHY}


def station(text):
    t = text.lower()
    for pat, place in STATIONS:
        if re.search(pat, t):
            return place
    return None


def which_series(spec, text):
    t = text.lower()
    # the combined Yearbook table 1.1 has no readable column headings; its contents are covered by the archive
    for key, name, unit, agg, pat, skip in spec["series"]:
        if skip and re.search(skip, t):
            return None
    # more specific measures first (a temperature table title can mention both maximum and minimum)
    hits = [s for s in spec["series"] if re.search(s[4], t)]
    if len(hits) > 1:
        lab = t.split("|", 1)[-1]                       # prefer what the series label says
        hits = [s for s in hits if re.search(s[4], lab)] or hits[:1]
    return hits[0] if hits else None


def curate(theme, docs):
    """docs: raw harvested series of this theme. Returns (series list, report)."""
    spec = CURATED[theme]
    cands = defaultdict(list)            # (key, atoll, island, period) -> [(edition, archive?, value)]
    sources = defaultdict(lambda: defaultdict(int))     # key -> source printed under the tables -> count
    report = {"raw_series": len(docs), "used": 0, "skipped": defaultdict(int), "conflicts": 0, "conflict_examples": []}
    for d in docs:
        title, label = d.get("title") or "", d.get("label") or ""
        s = which_series(spec, f"{title}|{label}")
        if not s:
            report["skipped"]["not a known measure (e.g. table 1.1 without column headings)"] += 1
            continue
        place = station(label) or station(title)
        if not place:
            report["skipped"]["no station"] += 1
            continue
        last = label.split(" › ")[-1].strip().lower().rstrip(".")
        if d.get("frequency") == "Monthly":
            kind = "M"
        elif last[:3] in MONTHS and (len(last) == 3 or last in ("june", "july", "sept") or len(last) > 3):
            kind = ("month", MONTHS[last[:3]])
        elif re.fullmatch(r"(yearly |annual )?(average|total|mean)", last):
            kind = "A"
        else:
            report["skipped"]["unreadable column (" + last[:20] + ")"] += 1
            continue
        report["used"] += 1
        if d.get("table_source"):
            sources[s[0]][d["table_source"]] += 1
        arch = bool(d.get("archive"))
        for p in d.get("data", []):
            per, v = str(p["period"]), p.get("value")
            if v is None:
                continue
            if isinstance(kind, tuple):
                per = f"{per[:4]}-{kind[1]:02d}"
            elif kind == "A":
                per = per[:4]
            cands[(s[0], place[0], place[1], per)].append((p.get("edition") or 0, arch, v))
    values = defaultdict(list)
    for (key, atoll, island, per), cs in cands.items():
        cs.sort(key=lambda c: (c[0], not c[1]), reverse=True)        # newest edition; Yearbook before archive
        best = cs[0]
        others = {round(c[2], 1) for c in cs[1:]}
        if others and any(abs(o - best[2]) > max(0.15, abs(best[2]) * 0.01) for o in others):
            report["conflicts"] += 1
            if len(report["conflict_examples"]) < 8:
                report["conflict_examples"].append(f"{key} {atoll} {island or ''} {per}: kept {best[2]:.2f} "
                                                   f"(edition {best[0]}), others {sorted(others)}")
        values[key].append((per, atoll, island, best[2], best[0] or None))
    out = []
    for key, name, unit, agg, *_ in spec["series"]:
        if values.get(key):
            src = max(sources[key].items(), key=lambda kv: kv[1])[0] if sources.get(key) else spec.get("source")
            out.append({"key": key, "name": name, "unit": unit, "year_value": agg, "category": spec["category"],
                        "source": src,
                        "theme": spec["theme"], "about": spec["about"],
                        "obs": sorted(values[key], key=lambda o: (o[1], o[2] or "", o[0]))})
    # check: does each year figure match its 12 months (sum for totals, mean for averages)?
    report["year_checks"], report["year_mismatches"] = 0, []
    for s in out:
        months, years = defaultdict(list), {}
        for per, atoll, isl, v, ed in s["obs"]:
            (months[(atoll, isl, per[:4])].append(v) if len(per) == 7 else years.__setitem__((atoll, isl, per), v))
        for k, v in years.items():
            m = months.get(k, [])
            if len(m) == 12:
                report["year_checks"] += 1
                calc = sum(m) if s["year_value"] == "total" else sum(m) / 12
                if abs(calc - v) > max(1, abs(v) * 0.02):
                    report["year_mismatches"].append(f"{s['name']}, {k[0]} {k[1] or ''} {k[2]}: published {v:.1f}, "
                                                     f"months give {calc:.1f}")
    # check: year figures far from the place's usual level (possible errors in the source tables)
    report["unusual_years"] = []
    for s in out:
        by_place = defaultdict(dict)
        for per, atoll, isl, v, ed in s["obs"]:
            if len(per) == 4:
                by_place[(atoll, isl)][per] = v
        for (atoll, isl), ys in by_place.items():
            if len(ys) < 8:
                continue
            vals = sorted(ys.values())
            med = vals[len(vals) // 2]
            mad = sorted(abs(v - med) for v in vals)[len(vals) // 2] or 1e-9
            for per, v in sorted(ys.items()):
                if abs(v - med) / mad > 6:
                    report["unusual_years"].append(f"{s['name']}, {atoll} {isl or ''} {per}: {v:.1f} "
                                                   f"(usually about {med:.1f})")
    report["skipped"] = dict(report["skipped"])
    report["series"] = {s["name"]: len(s["obs"]) for s in out}
    return out, report

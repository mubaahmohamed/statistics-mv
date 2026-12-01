"""
Curated series: turns the many raw pieces the Yearbook harvester produces into one series per measure.

A curated series is one measure (e.g. Rainfall, Disaster incidents) with one unit. Each of its values is tied to
  - a period from the shared periods table (a year, quarter, month or day),
  - a location (atoll and/or island), when the figure is for a place, and
  - a breakdown item (e.g. type of incident "Fire incidents"), when the series is broken down that way.
So "Rainfall" is a single series holding every station and every month, and "Disaster incidents" a single
series holding every type of incident for every atoll.

Where the same value comes from several Yearbook editions or the Statistical Archive, the newest edition wins
and disagreements are counted in the report.

Themes are added one at a time: Geography, Environment. Raw series of a curated theme are not loaded as
separate series any more.
"""
import re
from collections import defaultdict

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
ATOLL_CODES = ["HA", "HDh", "Sh", "N", "R", "B", "Lh", "K", "AA", "ADh", "V", "M", "F", "Dh", "Th", "L", "GA", "GDh", "Gn", "S"]
SOURCE_FIX = [(r"\bDissaster\b", "Disaster"), (r"\bOfffices\b", "Offices"), (r"\s+", " ")]


def fix_source(s):
    for a, b in SOURCE_FIX:
        s = re.sub(a, b, s or "")
    return s.strip(" .")


def place_of(t):
    """'TOTAL' / 'Republic' -> national; "Male'" -> Malé City; 'Atolls'; atoll codes; Hulhumalé, Villingili."""
    k = re.sub(r"[\s.']+", " ", (t or "").strip().lower()).strip()
    if k in ("total", "republic", "maldives", "national", "rep"):
        return ("MV", None)
    if k in ("male", "malé", "maale"):
        return ("MLE", None)
    if k in ("atolls", "all atolls"):
        return ("ATL", None)
    if k in ("hulhumale", "hulhumalé", "hulhumaale"):
        return ("MLE", "Hulhumaale")
    if k in ("villingili", "vilimaale", "vilingili"):
        return ("MLE", "Vilimaale")
    for c in ATOLL_CODES:
        if k == c.lower():
            return (c, None)
    return None


# ------------------------------------------------------------------------------------------- Geography
# Weather stations of the Maldives Meteorological Service: text that names them -> (atoll code, island)
STATIONS = [(r"hanimaadhoo", ("HDh", "Hanimaadhoo")), (r"kadhdhoo", ("L", "Kadhdhoo")),
            (r"kaadedh?dhoo|kaadedhoo", ("GDh", "Kaadedhdhoo")), (r"\bs\.?\s*gan\b|\bgan\b", ("S", "Gan")),
            (r"\bmal[eé]'?\b|\bmale\b|maale", ("MLE", None))]

GEO_SERIES = [
    # key, name, unit, year value, how to recognise the raw tables, tables to leave out
    ("rainfall", "Rainfall", "millimetres", "total", r"rainfall", r"sunshine and rainfall"),
    ("sunshine", "Sunshine duration", "hours", "total", r"duration of sunshine|sunshine", r"sunshine and rainfall"),
    ("temp_max", "Average daily maximum temperature", "°C", "average", r"maximum temperature", None),
    ("temp_min", "Average daily minimum temperature", "°C", "average", r"minimum temperature", None),
    ("humidity", "Relative humidity", "%", "average", r"humidity", None),
    ("wind", "Wind speed", "miles per hour", "average", r"wind speed|wind direction and speed", None),
]
GEO_ABOUT = ("Weather station records of the Maldives Meteorological Service, as published by the Maldives Bureau "
             "of Statistics (Statistical Yearbook and Statistical Archive).")


def station(text):
    t = text.lower()
    for pat, place in STATIONS:
        if re.search(pat, t):
            return place
    return None


def geography(docs, put, report):
    defs = {}
    for d in docs:
        title, label = d.get("title") or "", d.get("label") or ""
        t = f"{title}|{label}".lower()
        if any(skip and re.search(skip, t) for *_, skip in GEO_SERIES):
            report["skipped"]["Yearbook table 1.1 (no readable column headings; covered by the archive)"] += 1
            continue
        hits = [s for s in GEO_SERIES if re.search(s[4], t)]
        if len(hits) > 1:                               # a temperature title can name both maximum and minimum
            lab = t.split("|", 1)[-1]
            hits = [s for s in hits if re.search(s[4], lab)] or hits[:1]
        if not hits:
            report["skipped"]["not a known measure"] += 1
            continue
        key, name, unit, agg, *_ = hits[0]
        place = station(label) or station(title)
        if not place:
            report["skipped"]["no station"] += 1
            continue
        last = label.split(" › ")[-1].strip().lower().rstrip(".")
        if d.get("frequency") == "Monthly":
            kind = "M"
        elif last[:3] in MONTHS:
            kind = ("month", MONTHS[last[:3]])
        elif re.fullmatch(r"(yearly |annual )?(average|total|mean)", last):
            kind = "A"
        else:
            report["skipped"]["unreadable column"] += 1
            continue
        defs[key] = dict(name=name, unit=unit, year_value=agg, category="Climate", about=GEO_ABOUT)
        put(key, d, kind, place, None)
    return {k: defs[k] for k, *_ in GEO_SERIES if k in defs}, "Maldives Meteorological Service"


# ------------------------------------------------------------------------------------------- Environment
INCIDENT = [("fire", "Fire incidents"), ("gas", "Gas explosions"), ("hazmat", "Hazardous material incidents"),
            ("maritime", "Maritime incidents"), ("aviation", "Aviation incidents"), ("rain", "Rain water flooding"),
            ("flood", "Rain water flooding"), ("wind", "Strong winds"), ("surge", "Surges"),
            ("thunder", "Thunder and lightning"), ("cyclone", "Tropical cyclones and storms"),
            ("storm", "Tropical cyclones and storms")]
ORIGIN = [(r"domestic", "Malé (domestic)"), (r"industrial", "Malé (industrial)"), (r"hulhumal", "Hulhumalé"),
          (r"villingili|vilimaale", "Villingili"), (r"airport|velaana|velana", "Velana International Airport"),
          (r"resort", "Resorts"), (r"other islands?", "Other islands"), (r"dhoonidhoo", "K. Dhoonidhoo"),
          (r"^male'?$|^malé$", "Malé"), (r"^total$", "All origins")]
WASTE_TYPES = r"glass|debris|organic|plastic|iron|wood|saw ?dust|oil"
ENV_ABOUT = "As published in the Statistical Yearbook of the Maldives Bureau of Statistics."
ENV_SERIES = {
    "incidents": dict(name="Disaster incidents", unit="incidents", category="Natural disasters", dim="Type of incident",
                      year_value="total"),
    "people": dict(name="People affected by disasters", unit="persons", category="Natural disasters"),
    "households": dict(name="Households affected by disasters", unit="households", category="Natural disasters"),
    "idps": dict(name="Internally displaced people", unit="persons", category="Natural disasters"),
    "waste_origin": dict(name="Waste transported to Thilafushi", unit="tonnes", category="Waste", dim="Origin of waste"),
    "waste_type": dict(name="Waste from Malé by type", unit="tonnes", category="Waste", dim="Type of waste"),
    "waste_disposed": dict(name="Waste disposed at Thilafushi", unit="tonnes", category="Waste"),
    "registrations": dict(name="Registrations for waste collection", unit="registrations", category="Waste",
                          dim="Type of customer"),
    "protected_areas": dict(name="Protected areas", unit="areas", category="Protected areas and species",
                            dim="Type of area"),
    "protected_species": dict(name="Protected species", unit="species", category="Protected areas and species",
                              dim="Group of species"),
    "trees": dict(name="Protected trees", unit="trees", category="Protected areas and species"),
    "erosion": dict(name="Islands reporting severe erosion", unit="islands", category="Environmental issues"),
    "wmc": dict(name="Islands with waste management centres", unit="islands", category="Waste"),
}


def incident_type(t):
    k = t.lower().strip()
    if k in ("total", "all"):
        return "All incidents"
    return next((name for w, name in INCIDENT if w in k), None)


def environment(docs, put, report):
    for d in docs:
        title, label = (d.get("title") or "").lower(), d.get("label") or ""
        parts = [p.strip() for p in label.split(" › ") if p.strip()]
        last = parts[-1] if parts else ""
        if "incidents occurred by month" in title:                 # national monthly count
            if d.get("frequency") == "Monthly":
                put("incidents", d, "M", ("MV", None), "All incidents")
            elif last.upper() == "TOTAL":
                put("incidents", d, "A", ("MV", None), "All incidents")
            else:
                report["skipped"]["part-month row (e.g. 'Dec 26th - 31st 2023')"] += 1
        elif "disaster related cases" in title:                    # by atoll: ATOLL › measure [› type]
            place = place_of(parts[0]) if parts else None
            m = " ".join(parts[1:]).lower()
            if not place:
                report["skipped"]["unknown atoll in disaster table"] += 1
            elif "people affected" in m:
                put("people", d, "A", place, None)
            elif "households affected" in m:
                put("households", d, "A", place, None)
            elif "idp" in m:
                put("idps", d, "A", place, None)
            elif "type" in m and incident_type(last):
                put("incidents", d, "A", place, incident_type(last))
            else:
                report["skipped"]["unknown disaster measure"] += 1
        elif "cases reported" in title:                            # national, by type of incident
            if incident_type(last):
                put("incidents", d, "A", ("MV", None), incident_type(last))
            else:
                report["skipped"]["unknown incident type"] += 1
        elif "thilafushi" in title and "waste" in title and "disposed" not in title:
            if re.search(WASTE_TYPES, last.lower()):
                put("waste_type", d, "A", ("MLE", None), re.sub(r"(?i)saw ?dust", "Sawdust", last).capitalize())
            else:
                origin = next((name for pat, name in ORIGIN if re.search(pat, last.lower())), None)
                if origin:
                    put("waste_origin", d, "A", None, origin)
                else:
                    report["skipped"]["unknown waste origin"] += 1
        elif "waste disposed" in title:
            put("waste_disposed", d, "A", None, None)
        elif "waste collected by type" in title and parts and parts[0].lower() == "month":
            month = MONTHS.get(parts[1][:3].lower()) if len(parts) > 1 else None
            if month:
                put("registrations", d, ("month", month), ("MLE", None),
                    "Households" if "resident" in label.lower() else "Businesses")
            else:
                report["skipped"]["no month"] += 1
        elif "protected areas and species" in title:
            l = last.lower()
            item = (("protected_species", "Birds") if "bird" in l else
                    ("protected_species", "Marine animals (fishing and collection prohibited)") if "marine animals" in l else
                    ("protected_areas", "Mangrove areas") if "mangrove" in l else
                    ("protected_areas", "Marine protected areas") if "marine protected" in l else
                    ("protected_areas", "Protected islands") if "island" in l else
                    ("protected_areas", "All protected areas") if "protected areas" in l else None)
            if item:
                put(item[0], d, "A", None, item[1])
            else:
                report["skipped"]["unknown protected type"] += 1
        elif "erosion" in title or "waste manag" in title or "trees protected" in title:
            place = place_of(last)
            if place:
                put("erosion" if "erosion" in title else "wmc" if "waste manag" in title else "trees", d, "A", place, None)
            else:
                report["skipped"]["unknown atoll"] += 1
        elif "monthly waste collected" in title or "greater male" in title:
            report["skipped"]["Greater Malé monthly waste (table 2.7: column headings not readable)"] += 1
        else:
            report["skipped"]["not a known table"] += 1
    return {k: dict(v, about=ENV_ABOUT) for k, v in ENV_SERIES.items()}, None


CURATED = {"Geography": geography, "Environment": environment}


# ------------------------------------------------------------------------------------------- engine
def curate(theme, docs):
    """docs: raw harvested series of this theme. Returns (series list, report).
    Each series' obs are (period, atoll code, island, breakdown item, value, edition)."""
    cands = defaultdict(list)       # (key, atoll, island, item, period) -> [(edition, archive?, value)]
    sources = defaultdict(lambda: defaultdict(int))
    report = {"raw_series": len(docs), "used": 0, "skipped": defaultdict(int), "conflicts": 0, "conflict_examples": []}

    def put(key, d, kind, place, item):
        report["used"] += 1
        if d.get("table_source"):
            sources[key][fix_source(d["table_source"])] += 1
        atoll, island = place if place else (None, None)
        for p in d.get("data", []):
            per, v = str(p["period"]), p.get("value")
            if v is None:
                continue
            if isinstance(kind, tuple):
                per = f"{per[:4]}-{kind[1]:02d}"
            elif kind == "A":
                per = per[:4]
            cands[(key, atoll, island, item, per)].append((p.get("edition") or 0, bool(d.get("archive")), v))

    defs, default_source = CURATED[theme](docs, put, report)
    values = defaultdict(list)
    for (key, atoll, island, item, per), cs in cands.items():
        cs.sort(key=lambda c: (c[0], not c[1]), reverse=True)        # newest edition; Yearbook before archive
        best = cs[0]
        others = {round(c[2], 1) for c in cs[1:]}
        if others and any(abs(o - best[2]) > max(0.15, abs(best[2]) * 0.01) for o in others):
            report["conflicts"] += 1
            if len(report["conflict_examples"]) < 8:
                where = " ".join(x for x in (atoll, island, item) if x)
                report["conflict_examples"].append(f"{key} {where} {per}: kept {best[2]:.2f} (edition {best[0]}), "
                                                   f"others {sorted(others)}")
        values[key].append((per, atoll, island, item, best[2], best[0] or None))
    out = []
    for key, spec in defs.items():
        if not values.get(key):
            continue
        src = max(sources[key].items(), key=lambda kv: kv[1])[0] if sources.get(key) else default_source
        out.append(dict(spec, key=key, theme=theme, source=src,
                        obs=sorted(values[key], key=lambda o: (o[1] or "", o[2] or "", o[3] or "", o[0]))))

    # check: does each year figure match its 12 months (sum for totals, mean for averages)?
    report["year_checks"], report["year_mismatches"] = 0, []
    for s in out:
        if not s.get("year_value"):
            continue
        months, years = defaultdict(list), {}
        for per, atoll, isl, item, v, ed in s["obs"]:
            k = (atoll, isl, item)
            (months[k + (per[:4],)].append(v) if len(per) == 7 else years.__setitem__(k + (per,), v))
        for k, v in years.items():
            m = months.get(k, [])
            if len(m) == 12:
                report["year_checks"] += 1
                calc = sum(m) if s["year_value"] == "total" else sum(m) / 12
                if abs(calc - v) > max(1, abs(v) * 0.02):
                    report["year_mismatches"].append(f"{s['name']}, {' '.join(x for x in k if x)}: "
                                                     f"published {v:.1f}, months give {calc:.1f}")
    # check: year figures far from the usual level (possible errors in the source tables)
    report["unusual_years"] = []
    for s in out:
        by = defaultdict(dict)
        for per, atoll, isl, item, v, ed in s["obs"]:
            if len(per) == 4:
                by[(atoll, isl, item)][per] = v
        for k, ys in by.items():
            if len(ys) < 8:
                continue
            vals = sorted(ys.values())
            med = vals[len(vals) // 2]
            mad = sorted(abs(v - med) for v in vals)[len(vals) // 2] or 1e-9
            for per, v in sorted(ys.items()):
                if abs(v - med) / mad > 6:
                    report["unusual_years"].append(f"{s['name']}, {' '.join(x for x in k if x)} {per}: {v:.1f} "
                                                   f"(usually about {med:.1f})")
    report["skipped"] = dict(report["skipped"])
    report["series"] = {s["name"]: len(s["obs"]) for s in out}
    return out, report

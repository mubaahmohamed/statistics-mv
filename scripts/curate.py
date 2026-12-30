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

Themes are added one at a time: Geography, Environment, Population. Raw series of a curated theme are not loaded as
separate series any more.
"""
import re
from collections import defaultdict

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
ATOLL_CODES = ["HA", "HDh", "Sh", "N", "R", "B", "Lh", "K", "AA", "ADh", "V", "M", "F", "Dh", "Th", "L", "GA", "GDh", "Gn", "S"]
SOURCE_FIX = [(r"\bDissaster\b", "Disaster"), (r"\bOfffices\b", "Offices"), (r'Male"', "Male'"),
              (r"\bMunicipalty\b", "Municipality"), (r"\s+", " ")]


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
    if re.match(r"(republic|maldives)\b", k):                  # "Republic 1_/"
        return ("MV", None)
    m = re.search(r"\(([A-Za-z.® ]+)\)\s*$", t or "")
    if m:
        code = m.group(1).replace(".", "").replace(" ", "").replace("®", "R").lower()
        code = {"d": "dh", "a": "aa"}.get(code, code)            # "South Nilandhe Atoll (D)", "Ari Atoll (A)"
        return next(((c, None) for c in ATOLL_CODES if c.lower() == code), None)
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
        defs[key] = dict(name=name, unit=unit, year_value=agg, category="Climate", about=GEO_ABOUT, year_from_months=True)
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
GM_TYPE_ORDER = ["Bulky waste", "Expired goods", "Medical and hazardous waste", "Wet waste",
                 "Dry waste", "General waste, plastic, wood, sawdust and leaves", "Plastic",
                 "Wood, sawdust and leaves", "Sand and construction waste", "Metal", "Mixed waste",
                 "Paper and cardboard", "Sludge and sewage", "Glass", "Used oil"]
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
    "waste_gm_type": dict(name="Waste collected in Greater Malé by type", unit="tonnes", category="Waste",
                          dim="Type of waste", year_value="total", year_from_months=True,
                          order=["All types"] + GM_TYPE_ORDER),
    "waste_gm_collector": dict(name="Waste collected in Greater Malé by collector", unit="tonnes", category="Waste",
                               dim="Collector", year_value="total", year_from_months=True,
                               order=["All collectors", "WAMCO", "Private collectors", "Malé City Council",
                                      "Government and state-owned enterprises"]),
    "waste_gm_household": dict(name="Household waste collected in Greater Malé by zone", unit="tonnes",
                               category="Waste", dim="Zone", year_value="total", year_from_months=True,
                               order=[f"Zone {i}" for i in range(1, 7)]),
}
# Monthly waste collected, Greater Male' Area (table 2.7): the source's names, in plain words
GM_TYPES = [(r"general", "General waste, plastic, wood, sawdust and leaves"), (r"bulky", "Bulky waste"),
            (r"expired", "Expired goods"), (r"medical|hazard", "Medical and hazardous waste"), (r"wet", "Wet waste"),
            (r"dry", "Dry waste"), (r"plastic", "Plastic"), (r"wood|saw ?dust", "Wood, sawdust and leaves"),
            (r"sand|cnd|c ?& ?d", "Sand and construction waste"), (r"metal", "Metal"), (r"mixed", "Mixed waste"),
            (r"paper|card", "Paper and cardboard"), (r"sludge|sewage", "Sludge and sewage"), (r"glass", "Glass"),
            (r"oil", "Used oil"), (r"^total$", "All types")]
GM_COLLECTORS = [(r"wamco", "WAMCO"), (r"private", "Private collectors"), (r"city council", "Malé City Council"),
                 (r"government|soe", "Government and state-owned enterprises"), (r"^total$", "All collectors")]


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
            sec, l = (parts[0].lower() if parts else ""), last.lower().strip()
            if d.get("frequency") != "Monthly" or len(parts) < 2:
                report["skipped"]["Greater Malé monthly waste: not a month row"] += 1
            elif "type of waste" in sec and next((n for pat, n in GM_TYPES if re.search(pat, l)), None):
                put("waste_gm_type", d, "M", None, next(n for pat, n in GM_TYPES if re.search(pat, l)))
            elif "tonnage" in sec and next((n for pat, n in GM_COLLECTORS if re.search(pat, l)), None):
                put("waste_gm_collector", d, "M", None, next(n for pat, n in GM_COLLECTORS if re.search(pat, l)))
            elif "household" in sec and re.search(r"zone\s*(\d+)", l):
                put("waste_gm_household", d, "M", None, "Zone " + re.search(r"zone\s*(\d+)", l).group(1))
            else:
                report["skipped"]["Greater Malé monthly waste: unknown row"] += 1
        else:
            report["skipped"]["not a known table"] += 1
    return {k: dict(v, about=ENV_ABOUT) for k, v in ENV_SERIES.items()}, None


# ------------------------------------------------------------------------------------------- Population
POP_ABOUT = "As published in the Statistical Yearbook and Statistical Archive of the Maldives Bureau of Statistics."
POP_SERIES = {
    "census_pop": dict(name="Census population", unit="persons", category="Population size", dim2="Sex"),
    "growth": dict(name="Population growth rate between censuses", unit="% per year", category="Population size"),
    "sex_ratio": dict(name="Sex ratio", unit="males per 100 females", category="Population size"),
    "projected22": dict(name="Population projections, 2022 census base", unit="persons",
                        category="Population size", dim="Population group", dim2="Sex", horizon=40,
                        about="Projections to 2062 from the 2022 census, by atoll. Maldives Bureau of Statistics, "
                              "Data Explorer Portal."),
    "estimates": dict(name="Mid-year population estimates, 2003–2021", unit="persons", category="Population size",
                      about="Revised to the 2022 census. From 2022, see the population projections (2022 census "
                            "base), whose figures the MMA uses too. MMA Statistics Database.",
                      source_id="mma", via="MMA Statistics Database"),
    "projected": dict(name="Projected mid-year population, 2014 census base", unit="persons",
                      category="Population size", dim="Population group", dim2="Sex"),
    "births": dict(name="Live births", unit="births", category="Births and deaths", dim2="Sex", year_value="total", months_must_match=True),
    "deaths": dict(name="Deaths", unit="deaths", category="Births and deaths", dim="Age group", dim2="Sex",
                   year_value="total", months_must_match=True, zero_total_is_blank=True),
    "natural": dict(name="Natural increase", unit="persons", category="Births and deaths", year_value="total", months_must_match=True),
    "infant_deaths": dict(name="Infant deaths", unit="deaths", category="Births and deaths", dim="Age at death",
                          dim2="Sex", zero_total_is_blank=True),
    "imr": dict(name="Infant mortality rate", unit="per 1,000 live births", category="Births and deaths", dim2="Sex",
                zero_total_is_blank=True),
    "life_exp": dict(name="Life expectancy at birth", unit="years", category="Births and deaths", dim2="Sex"),
    "accidental": dict(name="Accidental and violent deaths", unit="deaths", category="Births and deaths",
                       dim="Cause of death"),
    "marriages": dict(name="Marriages registered", unit="marriages", category="Marriages and divorces",
                      dim="Type of marriage", dim2="Place of registration"),
}


def sex_of(t):
    k = re.sub(r"[^a-z ]", "", (t or "").lower()).strip()
    if k in ("both sexes", "both sex", "bothe sex", "total", "both"):
        return "Both sexes"
    if k in ("male", "males"):
        return "Male"
    if k in ("female", "females"):
        return "Female"
    if k in ("not stated", "sex not stated"):
        return "Not stated"
    return None


def age_of(t):
    k = re.sub(r"[*]|\s+", " ", (t or "")).strip()
    low = k.lower()
    if low in ("all ages", "all age", "total"):
        return "All ages"
    if low in ("under 1", "less than 1 year", "under 1 year", "less than 1"):
        return "Under 1 year"
    if low in ("not stated",):
        return "Not stated"
    k = re.sub(r"\s*&\s*", " and ", k).replace("above", "Above")
    return k[:1].upper() + k[1:].lower() if k else None


def strip_table(parts):
    """drop 'Table 3.9 : TITLE' and 'Age Groups' / 'Locality' heading parts"""
    return [p for p in parts if not re.match(r"(?i)table\s*[\d.]+\s*:|age groups$|locality$", p)]


def population(docs, put, report):
    portal_groups = {"total": ("All residents", "Both sexes"), "male": ("All residents", "Male"),
                     "female": ("All residents", "Female"), "maldivians": ("Resident Maldivians", "Both sexes"),
                     "maldivian males": ("Resident Maldivians", "Male"), "maldivian females": ("Resident Maldivians", "Female"),
                     "resident foreigners": ("Resident foreigners", "Both sexes"),
                     "foreign males": ("Resident foreigners", "Male"), "foreign females": ("Resident foreigners", "Female")}
    for d in docs:
        if d.get("mma"):        # the MMA's population (GDP per person): from 2022 the MBS projections themselves
            put("projected22", dict(d, data=[p for p in d["data"] if str(p["period"]) >= "2022"]), "A", ("MV", None),
                "All residents", "Both sexes")
            put("estimates", dict(d, data=[p for p in d["data"] if str(p["period"]) < "2022"]), "A", ("MV", None), None)
            continue
        if d.get("portal"):
            g = portal_groups.get((d.get("label") or "").split(" › ")[-1].strip().lower())
            if d.get("table") == "Population projections" and g and d.get("place"):
                put("projected22", d, "A", (d["place"], None), *g)
            else:
                report["skipped"]["Data Explorer Portal: other table"] += 1
            continue
        title = re.sub(r"\s+", " ", (d.get("title") or "")).lower()
        parts = strip_table([p.strip() for p in (d.get("label") or "").split(" › ") if p.strip()])
        last = parts[-1] if parts else ""
        arch = bool(d.get("archive"))
        lab = " › ".join(parts).lower()
        mon = d.get("frequency") == "Monthly"
        if ("population by sex, sex - ratio" in title or "census population by sex" in title) and not arch:
            if "growth" in lab:
                put("growth", d, "A", ("MV", None), None)
            elif "sex ratio" in lab:
                put("sex_ratio", d, "A", ("MV", None), None)
            elif "percent" in lab or lab == "total":
                report["skipped"]["census table: percentages"] += 1
            elif sex_of(last):
                put("census_pop", d, "A", ("MV", None), None, sex_of(last))
            else:
                report["skipped"]["census table: other row"] += 1
        elif "sex ratio of population by locality" in title:
            place = place_of(last)
            if arch:
                report["skipped"]["archive sex ratio by locality (1985 column misread)"] += 1
            elif place:
                put("sex_ratio", d, "A", place, None)
            else:
                report["skipped"]["sex ratio: unknown locality"] += 1
        elif "projected mid-year population" in title and "2030" in title:
            area = ("MLE", None) if "of male'" in title else ("ADM", None) if "administrative atoll" in title else \
                ("NAD", None) if "non - administrative" in title else ("MV", None)
            grp = "Resident Maldivians" if "maldivian" in lab and "republic residential" not in lab else \
                "Resident foreigners" if "foreigner" in lab and "republic residential" not in lab else "All residents"
            if "republic residential" in lab:
                report["skipped"]["projection: duplicate heading row"] += 1
            elif sex_of(last):
                put("projected", d, "A", area, grp, sex_of(last))
            else:
                report["skipped"]["projection: other row"] += 1
        elif "projected mid-year population" in title:
            report["skipped"]["older projection (2006-2025), replaced by the 2014-2030 projection"] += 1
        elif "records of births and deaths, 1979" in title:
            key = "births" if last.lower() == "births" else "deaths" if last.lower() == "deaths" else \
                "natural" if "natural" in last.lower() else None
            if key == "deaths":
                put(key, d, "A", ("MV", None), "All ages", "Both sexes")
            elif key == "births":
                put(key, d, "A", ("MV", None), None, "Both sexes")
            elif key:
                put(key, d, "A", ("MV", None), None)
        elif "monthly records of births and deaths" in title:
            if mon:
                report["skipped"]["monthly table without a births/deaths heading (2010-2017)"] += 1
                continue
            month = MONTHS.get(parts[0][:3].lower()) if parts else None
            key = {"births": "births", "deaths": "deaths", "natural increase": "natural"}.get(last.lower())
            if not (month and key):
                report["skipped"]["monthly births/deaths: other row"] += 1
            elif key == "deaths":
                put(key, d, ("month", month), ("MV", None), "All ages", "Both sexes")
            elif key == "births":
                put(key, d, ("month", month), ("MV", None), None, "Both sexes")
            else:
                put(key, d, ("month", month), ("MV", None), None)
        elif "births and deaths, by sex and locality" in title:
            # LOCALITY › Births|Deaths › Both Sexes. The female columns lost their Births/Deaths heading, so
            # only "Both sexes" is used here; births and deaths by sex come from the national tables.
            if len(parts) == 3 and parts[1].lower() in ("births", "deaths") and sex_of(parts[2]) == "Both sexes":
                place = ("MV", None) if parts[0].lower().startswith("republic") else place_of(parts[0])
                if not place:
                    report["skipped"]["births/deaths: locality not a place (abroad, foreigners)"] += 1
                elif parts[1].lower() == "births":
                    put("births", d, "A", place, None, "Both sexes")
                else:
                    put("deaths", d, "A", place, "All ages", "Both sexes")
            else:
                report["skipped"]["births/deaths by locality: sex columns without heading"] += 1
        elif "live births, infant deaths & infant mortality" in title:
            sx = sex_of(last)
            if "live births" in lab and sx:
                put("births", d, "A", ("MV", None), None, sx)
            elif "infant deaths" in lab and sx == "Both sexes":       # the archive's male/female split is unreliable
                put("infant_deaths", d, "A", ("MV", None), "All infant deaths", sx)
            elif re.search(r"mor\w*lity", lab) and sx == "Both sexes":
                put("imr", d, "A", ("MV", None), None, sx)
            else:
                report["skipped"]["infant table: other row"] += 1
        elif "live births and infant deaths" in title:
            place = place_of(last)
            if place:
                put("imr", d, "A", place, None, "Both sexes")
        elif "infant deaths by age and sex" in title:
            if arch:
                report["skipped"]["archive infant deaths (headings misread)"] += 1
            elif sex_of(last):
                put("infant_deaths", d, "A", ("MV", None), "All infant deaths", sex_of(last))
            elif re.search(r"days", last.lower()):
                put("infant_deaths", d, "A", ("MV", None), re.sub(r"(?i)^less", "Less", last.strip()), "Both sexes")
            else:
                report["skipped"]["infant deaths: other row"] += 1
        elif "deaths by age group and sex" in title:
            # yearbook: SEX › AGE;  archive: AGE › SEX
            if "and sex" in lab or (len(parts) == 2 and sex_of(parts[0]) and sex_of(parts[1])):
                report["skipped"]["deaths by age: misplaced infant-deaths rows"] += 1
                continue
            if len(parts) == 2 and sex_of(parts[0]) and not sex_of(parts[1]):
                sx, age = sex_of(parts[0]), age_of(parts[1])
            elif len(parts) == 2 and sex_of(parts[1]):
                sx, age = sex_of(parts[1]), age_of(parts[0])
            else:
                report["skipped"]["deaths by age: row without age group"] += 1
                continue
            put("deaths", d, "A", ("MV", None), age, sx)
        elif "deaths by age and sex, by major administrative units" in title:
            if len(parts) == 3 and sex_of(parts[2]) and place_of(parts[1]):
                put("deaths", d, "A", place_of(parts[1]), age_of(parts[0]), sex_of(parts[2]))
            else:
                report["skipped"]["deaths by unit: abroad / not stated / unreadable"] += 1
        elif "abridge life table" in title or "life expectancy at birth" in title:
            if "life expectancy" in lab and sex_of(last):
                put("life_exp", d, "A", ("MV", None), None, sex_of(last))
            else:
                report["skipped"]["life table: unreadable"] += 1
        elif "accidental deaths by cause" in title:
            cause = "All causes" if last.lower() == "total" else last[:1].upper() + last[1:].lower()
            put("accidental", d, "A", ("MV", None), cause.replace("/", " / "))
        elif "performed locally and" in title or ("locals to foreign nationals" in title and "type of marriages" in lab):
            kinds = [("between maldivian", "Between Maldivians"), ("with foreign", "Maldivians with foreign nationals"),
                     ("foreign females", "With foreign women"), ("foreign males", "With foreign men")]
            typ = next((n for w, n in kinds if w in lab), None)
            where = "All" if last.lower() == "total" else "In the Maldives" if "in maldives" in last.lower() else \
                "Overseas" if "overseas" in last.lower() else None
            if typ and where:
                put("marriages", d, "A", ("MV", None), typ, where)
            else:
                report["skipped"]["marriage types: other row"] += 1
        elif "persons married & divorce by age" in title:
            report["skipped"]["persons married/divorced by age (age columns misread; totals far too low)"] += 1
        elif "marriage" in title or "married" in title or "divorce" in title:
            report["skipped"]["marriage tables with unreadable columns (Column N) or repeated values"] += 1
        elif "population by sex and locality" in title:
            report["skipped"]["population by island (atoll names misread in the archive table)"] += 1
        elif "inhabited islands by size" in title:
            report["skipped"]["inhabited islands by size (most size classes missing)"] += 1
        else:
            report["skipped"]["not a known table"] += 1
    return {k: dict({"about": POP_ABOUT}, **v) for k, v in POP_SERIES.items()}, None


# ------------------------------------------------------------------------------------------- National Accounts
# Current figures follow the latest MBS release (2019 base year): annual and quarterly GDP from the MMA Statistics
# Database, monthly GDP from the MBS Data Explorer Portal. Yearbook tables use older base years and are left out.
INDUSTRY_ORDER = [
    "GDP at market prices", "Taxes less subsidies", "Gross value added at basic prices",
    "Primary", "Agriculture", "Fisheries",
    "Secondary", "Manufacturing", "Fish preparation", "Other manufacturing", "Electricity, water and waste management",
    "Electricity", "Water and sewerage", "Construction",
    "Tertiary", "Wholesale and retail trade", "Tourism", "Resorts", "Other accommodation services",
    "Food and beverage services", "Transportation and communication", "Transportation",
    "Travel agencies and support services", "Postal and telecommunication", "Financial services",
    "Financial intermediation", "Insurance and auxiliary financial services", "Real estate",
    "Professional, scientific and technical activities", "Public administration", "Education",
    "Human health and social work activities", "Arts, entertainment, recreation and other services"]
INDUSTRY_NAMES = {
    "gdp at market price": "GDP at market prices", "total gva at basic prices": "Gross value added at basic prices",
    "electricity and water": "Electricity, water and waste management",
    "other manufacturing products": "Other manufacturing", "other accomodation services": "Other accommodation services",
    "insurance and auxiliary to financial intermediation": "Insurance and auxiliary financial services",
    "real estate activities": "Real estate", "real estate": "Real estate",
    "public administration and defence; compulsory social security": "Public administration",
    "entertainment, recreation and other services": "Arts, entertainment, recreation and other services",
    "arts, entertainment and recreation & other service activities": "Arts, entertainment, recreation and other services",
    "accommodation and food services": "Tourism"}
NAC_ABOUT = ("Latest MBS release, 2019 base year. Annual and quarterly figures from the MMA Statistics Database. "
             "Monthly figures from the MMA Statistics Database and the MBS Data Explorer Portal; where they differ "
             "(revisions from 2023), the MMA's newer copy is used, as its months add up to the annual figures.")
MIEG_ABOUT = ("From the Monthly Indicator of Economic Growth (Maldives Bureau of Statistics; Ministry of Finance and "
              "Public Enterprises), as released each month.")
NAC_SERIES = {
    "gdp_current": dict(name="GDP at current prices", unit="MVR million", category="Gross domestic product",
                        dim="Industry", year_value="total", order=INDUSTRY_ORDER),
    "gdp_constant": dict(name="GDP at constant 2019 prices", unit="MVR million", category="Gross domestic product",
                         dim="Industry", year_value="total", order=INDUSTRY_ORDER),
    "growth": dict(name="Real GDP growth rate", unit="%", category="Gross domestic product"),
    "gdp_m": dict(name="Monthly GDP at constant 2019 prices", unit="MVR million", category="Gross domestic product",
                  dim="Industry", order=INDUSTRY_ORDER, about=MIEG_ABOUT),
    "growth_m": dict(name="Monthly GDP growth, compared with the same month a year earlier", unit="%",
                     category="Gross domestic product", dim="Industry", order=INDUSTRY_ORDER, about=MIEG_ABOUT),
    "deflator": dict(name="Implicit price deflator", unit="index (2019 = 100)", category="Gross domestic product",
                     dim="Industry", order=INDUSTRY_ORDER),
    "gdp_usd": dict(name="GDP in US dollars", unit="US$ million", category="GDP in US dollars and per person",
                    dim="Prices", year_value="total"),
    "pc_mvr": dict(name="GDP per person, in rufiyaa", unit="MVR", category="GDP in US dollars and per person",
                   dim="Prices"),
    "pc_usd": dict(name="GDP per person, in US dollars", unit="US$", category="GDP in US dollars and per person",
                   dim="Prices"),
}


def industry(n):
    n = (n or "").strip()
    return INDUSTRY_NAMES.get(n.lower(), n[:1].upper() + n[1:])


def national_accounts(docs, put, report):
    levels = {}
    for d in docs:
        if d.get("mma") and len(d.get("path") or []) > 3 and d["path"][3] in ("Nominal GDP", "Real GDP"):
            levels.setdefault(industry(d.get("name")), len(d["path"]) - 4)
    levels.setdefault("Electricity, water and waste management", 2)
    def scaled(d, k):
        return dict(d, data=[dict(p, value=p["value"] * k) for p in d.get("data", []) if p.get("value") is not None])
    for d in docs:
        if d.get("mma"):
            path, name, f = d.get("path") or [], d.get("name") or "", d.get("frequency")
            kind = "A" if f == "A" else f
            block = path[3] if len(path) > 3 else ""
            if len(path) > 1 and path[1] == "Monthly Gross Domestic Product (Constant Prices)":
                # the same figures as the Data Explorer Portal's monthly GDP, but a newer release: ranked first
                put("gdp_constant", dict(scaled(d, 1e-6), rank=1), "M", None, industry(name))
            elif block in ("Nominal GDP", "Quarterly Nominal GDP"):
                put("gdp_current", scaled(d, 1e-6), kind, None, industry(name))
            elif block in ("Real GDP", "Quarterly Real GDP"):
                put("gdp_constant", scaled(d, 1e-6), kind, None, industry(name))
            elif block == "Implicit price deflator":
                put("deflator", d, kind, None, industry(name))
            elif name == "Real GDP growth rate":                   # published as a fraction (0.0387 = 3.87%)
                put("growth", scaled(d, 100), kind, None, None)
            elif re.match(r"(quarterly )?(nominal|real) gdp( at market price)? \(usd\)", name.lower()):
                # the MMA labels them all "US dollar", but only the annual figures are in dollars: the quarterly ones
                # are already in millions (2,046 for a quarter, beside 7,740,104,911 for its year)
                dollars = any(abs(p["value"]) > 1e6 for p in d.get("data", []) if p.get("value") is not None)
                put("gdp_usd", scaled(d, 1e-6 if dollars else 1), kind, None,
                    "Current prices" if "nominal" in name.lower() else "Constant 2019 prices")
            elif "per capita" in name.lower():
                put("pc_usd" if "usd" in name.lower() else "pc_mvr", d, kind, None,
                    "Current prices" if "nominal" in name.lower() else "Constant 2019 prices")
            else:
                report["skipped"]["MMA: " + name] += 1
        elif d.get("manual"):                                        # the MIEG release, uploaded each month
            if d.get("table") == "Monthly GDP (MIEG)":
                # a series of its own: GDP at constant 2019 prices keeps the MMA's and the portal's figures
                put("gdp_m", d, "M", None, industry(d.get("label")))
            elif d.get("table") == "Monthly GDP growth (MIEG)":
                put("growth_m", d, "M", None, industry(d.get("label")))
        elif d.get("portal"):
            if d.get("table", "").startswith("Monthly GDP"):
                put("gdp_constant", d, "M", None, industry((d.get("label") or "").split(" › ")[-1]))
            else:
                report["skipped"]["Portal quarterly GDP (the MMA holds the same, newer release)"] += 1
        else:
            report["skipped"]["Yearbook tables (older base years, or unreadable quarterly columns)"] += 1
    return {k: dict({"about": NAC_ABOUT, "source_id": "mma", "via": "MMA Statistics Database and MBS Data Explorer Portal",
                     "levels": levels if v.get("order") else {}}, **v) for k, v in NAC_SERIES.items()}, "Maldives Bureau of Statistics"


# ------------------------------------------------------------------------------------------- Public Finance
# Fiscal data comes from the MMA Statistics Database only (annual government finance statistics, monthly fiscal
# developments, quarterly public debt, borrowing by holder, treasury bills).
# Annual and monthly fiscal figures use different classifications, so they are separate series.
PFI_SERIES = {
    "rev_a": dict(name="Revenue and grants, annual", unit="MVR million", category="Revenue and grants",
                  dim="Revenue item"),
    "rev_m": dict(name="Revenue and grants, monthly", unit="MVR million", category="Revenue and grants",
                  dim="Revenue item", year_value="total"),
    "exp_a": dict(name="Expenditure and net lending, annual", unit="MVR million", category="Expenditure",
                  dim="Expenditure item"),
    "exp_m": dict(name="Expenditure, monthly", unit="MVR million", category="Expenditure", dim="Expenditure item",
                  year_value="total"),
    "bal_a": dict(name="Fiscal balance, annual", unit="MVR million", category="Fiscal balance and financing",
                  dim="Balance"),
    "bal_m": dict(name="Fiscal balance, monthly", unit="MVR million", category="Fiscal balance and financing",
                  dim="Balance", year_value="total"),
    "bal_gdp": dict(name="Overall fiscal balance, % of GDP", unit="% of GDP", category="Fiscal balance and financing"),
    "fin_a": dict(name="Financing, annual", unit="MVR million", category="Fiscal balance and financing",
                  dim="Financing item"),
    "memo_m": dict(name="Other fiscal flows, monthly", unit="MVR million", category="Fiscal balance and financing",
                   dim="Item", year_value="total"),
    "debt": dict(name="Public and publicly guaranteed debt", unit="MVR million", category="Public debt",
                 dim="Debt"),
    "debt_gdp": dict(name="Public debt, % of GDP", unit="% of GDP", category="Public debt", dim="Debt"),
    "claims": dict(name="Claims on central government by holder", unit="MVR million",
                   category="Government securities and borrowing", dim="Instrument", dim2="Holder"),
    "tb_out": dict(name="Treasury bills outstanding", unit="MVR million",
                   category="Government securities and borrowing", dim="Maturity"),
    "tb_iss": dict(name="Treasury bills issued", unit="MVR million", category="Government securities and borrowing",
                   dim="Maturity", year_value="total"),
    "tb_mat": dict(name="Treasury bills matured", unit="MVR million",
                   category="Government securities and borrowing", dim="Maturity", year_value="total"),
}
HOLDERS = [("central bank", "Central bank"), ("commercial bank", "Commercial banks"),
           ("other financial", "Other financial corporations"), ("public nonfinancial", "Public nonfinancial corporations"),
           ("public non-financial", "Public nonfinancial corporations"), ("private", "Private sector")]


def tidy(n):
    n = re.sub(r"\s+", " ", (n or "").strip())
    n = {"Nontax revenue": "Non-tax revenue", "Gst on tourism": "GST on tourism",
         "Overall balance (surplus/deficit)": "Overall balance", "Overall balance (surplus / deficit)": "Overall balance",
         "Primary balance (surplus/deficit)": "Primary balance", "Primary balance (surplus / deficit)": "Primary balance",
         "Foreign loan -financed": "Foreign loan-financed", "Thilafushi Corperation Limited": "Thilafushi Corporation Limited",
         "Land acquisition and conversion Fee": "Land acquisition and conversion fee"}.get(n, n)
    return n[:1].upper() + n[1:]


def composition_names(d):
    """names of a MMA series' child series, in the MMA database's order (the API's `composition` field:
    {"date": ..., "data": [{"name": ..., "amount": ...}, ...]})"""
    comp = d.get("composition") or {}
    rows = comp.get("data") if isinstance(comp, dict) else comp
    return [tidy(c.get("name")) for c in rows or [] if isinstance(c, dict) and c.get("name")]


def public_finance(docs, put, report):
    scale = lambda d, k=1e-6: dict(d, data=[dict(p, value=p["value"] * k) for p in d.get("data", []) if p.get("value") is not None])
    plan = []                                         # (key, doc, item, item2, parent)
    depth = {}                                        # doc id -> depth in its tree (0 = the total)
    for d in sorted((d for d in docs if d.get("mma")), key=lambda d: int(d.get("id") or 0)):
        path, name = d.get("path") or [], tidy(d.get("name"))
        block = path[1] if len(path) > 1 else ""
        parent = tidy(path[-1]) if len(path) > 2 else None
        depth[id(d)] = max(0, len(path) - 2)
        low = name.lower()
        if block == "Government Finance Statistics":
            branch = path[2] if len(path) > 2 else ""
            if branch == "Total revenue and grants" or name == "Total revenue and grants":
                plan.append(("rev_a", d, name, None, parent))
            elif branch == "Total expenditure and net lending" or name == "Total expenditure and net lending":
                plan.append(("exp_a", d, name, None, parent))
            elif "in percent of gdp" in low:
                plan.append(("bal_gdp", d, None, None, None))
            elif "balance" in low:
                plan.append(("bal_a", d, name, None, None))
            elif branch == "Financing" or name == "Financing" or "loan repayment" in low:
                plan.append(("fin_a", d, "Total financing" if name == "Financing" else name, None, None))
            else:
                report["skipped"]["MMA annual: " + name] += 1
        elif block == "Monthly Fiscal Developments":
            branch = path[2] if len(path) > 2 else ""
            if branch == "Total revenue and grants" or name == "Total revenue and grants":
                plan.append(("rev_m", d, name, None, parent))
            elif branch == "Total recurrent and capital expenditure" or name == "Total recurrent and capital expenditure":
                plan.append(("exp_m", d, name, None, parent))
            elif "balance" in low:
                plan.append(("bal_m", d, name, None, None))
            else:
                plan.append(("memo_m", d, name, None, None))
        elif block == "Public and Publicly Guaranteed Debt of Central Government":
            if "percent of gdp" in low:
                kind = re.sub(r"\s*(debt )?in percent of gdp", "", low).replace("total outstanding", "total").strip()
                m = re.match(r"(central government|guaranteed)?\s*(domestic|external|total)", kind)
                item = "Total" if kind.startswith("total") else \
                    (m.group(2).capitalize() + (": " + m.group(1) if m and m.group(1) else "")) if m else kind.capitalize()
                plan.append(("debt_gdp", d, item, None, None))
            else:
                item = "Total" if name == "Total outstanding" else \
                    f"{parent}: {low}" if parent in ("Domestic", "External") else name
                plan.append(("debt", d, item, None, None))
        elif block == "Borrowings of the Central Government by Ownership":
            if low == "claims on central government":
                inst = "All instruments"
            elif "bills" in low:
                inst = "Treasury bills and Islamic instruments"
            elif "listed treasury bonds" in low:
                inst = "Listed treasury bonds"
            elif "bonds" in low:
                inst = "Treasury bonds"
            elif "loans and advances" in low:
                inst = "Loans and advances"
            else:
                report["skipped"]["MMA borrowing: " + name] += 1
                continue
            holder = next((h for w, h in HOLDERS if w in low), "All holders")
            plan.append(("claims", d, inst, holder, None))
        elif block == "Summary of Treasury Bills and Islamic Instruments":
            key = "tb_iss" if "issu" in low else "tb_mat" if "matur" in low else "tb_out"
            m = re.search(r"(\d+) (month|year)", low)
            item = f"{m.group(1)} {m.group(2)}{'s' if m.group(1) != '1' else ''}" if m else "All maturities"
            plan.append((key, d, item, None, None))
        else:
            report["skipped"]["MMA: " + block] += 1
    # the same name under two parents (e.g. "Other") gets its parent added
    seen = defaultdict(set)
    for key, d, item, item2, parent in plan:
        seen[(key, item)].add(parent)
    order, levels = defaultdict(list), defaultdict(dict)
    shown = {}                                        # doc -> name shown
    for key, d, item, item2, parent in plan:
        if item:
            shown[id(d)] = (f"{item} ({parent.lower()})" if parent != item else f"{item} (other non-tax revenue)") \
                if len(seen[(key, item)]) > 1 and parent else item
    for key in {k for k, *_ in plan}:
        # walk each breakdown tree parents-first (the MMA numbers some later additions after their siblings)
        rows = [(d, item, parent) for k, d, item, item2, parent in plan if k == key and item]
        kids = defaultdict(list)                      # parent's full path -> children (names can repeat, e.g. "Other")
        full = lambda d: tuple(tidy(x) for x in (d.get("path") or [])[2:]) + (tidy(d.get("name")),)
        nodes = {full(d): d for d, item, parent in rows}
        for d, item, parent in rows:
            par = full(d)[:-1]
            kids[par if par in nodes else None].append(d)
        done = set()

        def place(par):
            """children in the order the MMA database lists them (the parent's composition), else by MMA number"""
            pos = {n: i for i, n in enumerate(composition_names(nodes[par]))} if par in nodes else {}
            return lambda d: (pos.get(tidy(d.get("name")), 10 ** 6), int(d.get("id") or 0))

        def walk(par):
            for d in sorted(kids.get(par, []), key=place(par)):
                if id(d) in done:                      # e.g. "Other" under "Other"
                    continue
                done.add(id(d))
                n = shown[id(d)]
                if n not in order[key]:
                    order[key].append(n)
                    if key in ("rev_a", "rev_m", "exp_a", "exp_m"):
                        levels[key][n] = depth[id(d)]
                walk(full(d))
        walk(None)
        for d, item, parent in rows:                  # anything the walk missed keeps its place at the end
            n = shown[id(d)]
            if n not in order[key]:
                order[key].append(n)
    for key, d, item, item2, parent in plan:
        if item:
            item = shown[id(d)]
        pct = (d.get("unit") or "").lower() == "percent"
        # the MMA publishes these percentages as fractions (1.24 = 124%)
        frac = pct and max((abs(p["value"]) for p in d.get("data", []) if p.get("value") is not None), default=0) < 5
        put(key, scale(d, 100) if frac else d if pct else scale(d), d.get("frequency"), None, item, item2)
    for d in docs:                                     # fiscal data comes from the MMA database only
        if d.get("portal"):
            report["skipped"]["Data Explorer Portal fiscal tables (fiscal data is taken from the MMA only)"] += 1
        elif not d.get("mma"):
            report["skipped"]["Yearbook tables (budget and actual columns mixed, unreadable headings)"] += 1
    defs = {}
    for k, v in PFI_SERIES.items():
        defs[k] = dict({"about": "Ministry of Finance and Planning figures, from the MMA Statistics Database.",
                        "source_id": "mma", "via": "MMA Statistics Database"}, **v, order=order.get(k, []),
                       levels=levels.get(k, {}))
    return defs, "Ministry of Finance and Planning"


# ------------------------------------------------------------------------------------------- Housing
HOU_SERIES = {
    "auth_area": dict(name="Floor area of buildings authorised for construction", unit="square metres",
                      category="Building construction in Malé", dim="Type of building", year_value="total"),
    "auth_dwell": dict(name="Dwellings in buildings authorised for construction", unit="dwellings",
                       category="Building construction in Malé"),
    "done_area": dict(name="Floor area of buildings completed", unit="square metres",
                      category="Building construction in Malé", dim="Type of building"),
    "done_dwell": dict(name="Dwellings in buildings completed", unit="dwellings", category="Building construction in Malé"),
    "loans_n": dict(name="Housing loans provided", unit="loans", category="Housing finance", dim="Loan size"),
    "loans_v": dict(name="Value of housing loans provided", unit="MVR million", category="Housing finance",
                    dim="Loan size"),
    "hulhumale": dict(name="Housing units supplied in Hulhumalé", unit="housing units", category="Housing supply"),
}


def housing(docs, put, report):
    mill = lambda d: dict(d, data=[dict(p, value=p["value"] / 1e6) for p in d.get("data", []) if p.get("value") is not None])
    for d in docs:
        title = re.sub(r"\s+", " ", (d.get("title") or "")).lower()
        parts = [p.strip() for p in (d.get("label") or "").split(" › ") if p.strip()]
        lab = " › ".join(parts).lower()
        last = parts[-1].lower() if parts else ""
        if "buildings authorised for construction and completed" in title:
            done = "completed" in lab
            if done or "authori" in lab or "2010" in title:       # the 2010 edition's columns are the authorised ones
                key = "done" if done else "auth"
                if "dwelling" in last:
                    put(key + "_dwell", d, "A", ("MLE", None), None)
                elif "non- residential" in last or "non-residential" in last:
                    put(key + "_area", d, "A", ("MLE", None), "Non-residential")
                elif last == "residential":
                    put(key + "_area", d, "A", ("MLE", None), "Residential")
                elif "floor area" in last or last in ("authorized buildings", "authorised buildings", "completed buildings"):
                    put(key + "_area", d, "A", ("MLE", None), "All buildings")
                else:
                    report["skipped"]["buildings table: other column"] += 1
            else:
                report["skipped"]["buildings table: other column"] += 1
        elif "area of buildings authorised for construction by month" in title:
            if d.get("frequency") == "Monthly":
                put("auth_area", d, "M", ("MLE", None), "All buildings")
            else:
                put("auth_area", d, "A", ("MLE", None), "All buildings")
        elif "housing finance/loans provided" in title:
            size = "All loans" if last == "total" else "MVR 1 million and over" if "plus" in last else \
                "Under MVR 1 million" if "<" in last else None
            if not size:
                report["skipped"]["housing loans: other column"] += 1
            elif lab.startswith("no."):
                put("loans_n", d, "A", None, size)
            else:
                put("loans_v", mill(d), "A", None, size)            # published in rufiyaa
        elif "supply of housing units in hulhumale" in title:
            if last == "number":
                put("hulhumale", d, "A", ("MLE", "Hulhumaale"), None)
            else:
                report["skipped"]["Hulhumalé housing: downpayments, area and rent columns (mixed units)"] += 1
        elif "road projects" in title:
            report["skipped"]["road projects (one-off project list)"] += 1
        else:
            report["skipped"]["not a known table"] += 1
    return {k: dict({"about": "As published in the Statistical Yearbook of the Maldives Bureau of Statistics."}, **v)
            for k, v in HOU_SERIES.items()}, None


# ------------------------------------------------------------------------------------------- Employment
EMP_SERIES = {
    "civil": dict(name="Civil servants", unit="persons", category="Civil service", dim2="Sex"),
    "civil_rank": dict(name="Civil servants by job rank", unit="persons", category="Civil service", dim="Job rank",
                       dim2="Sex"),
    "civil_occ": dict(name="Civil servants by occupation", unit="persons", category="Civil service",
                      dim="Occupation", dim2="Sex"),
    "civil_nat": dict(name="Civil servants by nationality", unit="persons", category="Civil service",
                      dim="Nationality", dim2="Sex"),
    "civil_sector": dict(name="Civil servants by sector", unit="persons", category="Civil service",
                         dim="Sector"),
    "civil_type": dict(name="Civil servants by type of contract", unit="persons", category="Civil service",
                       dim="Type of contract", dim2="Sex"),
    "civil_pay": dict(name="Civil servants by basic salary", unit="persons", category="Civil service",
                      dim="Basic salary (MVR a month)", dim2="Sex"),
    "political": dict(name="Employment in political posts", unit="persons", category="Civil service", dim2="Sex"),
    "expat_nat": dict(name="Expatriate employment by nationality", unit="persons", category="Expatriate employment",
                      dim="Nationality", dim2="Sex"),
    "expat_ind": dict(name="Expatriate employment by industry", unit="persons", category="Expatriate employment",
                      dim="Industry", dim2="Sex"),
    "expat_occ": dict(name="Expatriate employment by occupation", unit="persons", category="Expatriate employment",
                      dim="Occupation"),
    "vacancies": dict(name="Job vacancies", unit="jobs", category="Labour market", dim="Sector"),
    "seekers": dict(name="Job seekers registered", unit="persons", category="Labour market", dim2="Sex"),
}


def title_name(t):
    """'CIVIL SERVICE 9-1' -> 'Civil Service 9-1'; keeps names already in mixed case"""
    t = re.sub(r"\s+", " ", (t or "").strip()).strip(" ›")
    t = re.sub(r"(?i)^toal$", "Total", t)            # a typo in the traffic fines table
    if t.isupper():
        t = " ".join(w if re.match(r"^[\dA-Z]{1,3}$", w) and not w.isalpha() else w.capitalize() for w in t.split())
    return t[:1].upper() + t[1:]


def loc_of(t):
    """Republic / Male' / Atolls / an atoll"""
    return place_of(t)


def employment(docs, put, report):
    for d in docs:
        title = re.sub(r"\s+", " ", (d.get("title") or "")).lower()
        parts = [p.strip() for p in (d.get("label") or "").split(" › ") if p.strip()]
        parts = [p for p in parts if not re.match(r"(?i)table\s*[\d.]+\s*:", p) and p.lower() != "job type"]
        if re.search(r"column \d", " ".join(parts).lower()):
            report["skipped"]["tables with unreadable column headings (Column N)"] += 1
            continue
        last = parts[-1] if parts else ""
        sx = sex_of(last)
        if "civil servants by atoll and sex" in title:
            place = loc_of(parts[0]) if len(parts) == 2 else None
            if place and sx:
                put("civil", d, "A", place, None, sx)
            else:
                report["skipped"]["civil servants by atoll: 'All atoll' row of 2015"] += 1
        elif "civil servants classified by age and sex" in title:      # only totals by locality survive
            if len(parts) == 2 and loc_of(parts[0]) and sx:
                put("civil", d, "A", loc_of(parts[0]), None, sx)
        elif "classified by job rank and sex" in title:
            if len(parts) == 3 and loc_of(parts[1]) and sx:
                rank = "All job ranks" if parts[0].lower() == "total" else title_name(parts[0])
                put("civil_rank", d, "A", loc_of(parts[1]), rank, sx)
            else:
                report["skipped"]["job rank: other row"] += 1
        elif "classified by occupation, nationality and sex" in title:
            if len(parts) == 3 and parts[0].lower() == "total" and sx:
                nat = {"total": "All civil servants", "locals": "Maldivians", "foreigners": "Foreigners"}.get(parts[1].lower())
                if nat:
                    put("civil_nat", d, "A", ("MV", None), nat, sx)
            else:
                report["skipped"]["occupation by nationality (occupations are in the occupation series)"] += 1
        elif "classified by occupation and sex" in title:
            if len(parts) == 3 and loc_of(parts[1]) and sx:
                occ = "All occupations" if parts[0].lower() == "total" else title_name(parts[0])
                put("civil_occ", d, "A", loc_of(parts[1]), occ, sx)
        elif "civil servants classified by sector" in title:
            place = loc_of(parts[0]) if parts else None
            if place is None and parts and parts[0].strip().upper() in ("ATOLL", "ATOLLS"):
                place = ("ATL", None)
            if place and len(parts) == 2:
                sector = "All sectors" if last.lower() == "total" else last[:1].upper() + last[1:]
                put("civil_sector", d, "A", place, sector.replace("other offices", "Other offices"))
            else:
                report["skipped"]["sector: unknown locality"] += 1
        elif "classified by job type and sex" in title:
            if len(parts) == 3 and loc_of(parts[1]) and sx:
                kind = {"total": "All contracts", "permanent": "Permanent", "contract": "Contract"}.get(parts[0].lower())
                if kind:
                    put("civil_type", d, "A", loc_of(parts[1]), kind, sx)
                    if kind == "All contracts":
                        put("civil", d, "A", loc_of(parts[1]), None, sx)
        elif "classified by basic salary" in title:
            if len(parts) == 3 and loc_of(parts[1]) and sx:
                band = "All salary bands" if parts[0].lower() == "total" else parts[0].replace("Less than", "Under")
                put("civil_pay", d, "A", loc_of(parts[1]), band, sx)
        elif "political posts" in title:
            if sx:
                put("political", d, "A", ("MV", None), None, sx)
        elif "expatriate employment by nationality and sex" in title:
            nat = parts[0] if len(parts) == 2 else None
            sx2 = sex_of(last)
            if nat and sx2:
                put("expat_nat", d, "A", None, "All nationalities" if nat.lower() == "total" else title_name(nat), sx2)
            else:
                report["skipped"]["expatriates by nationality: % share column"] += 1
        elif "expatriate employment by nationality" in title:           # archive, 1990-2011
            nat = "All nationalities" if last.lower().startswith("all") else title_name(last)
            put("expat_nat", d, "A", None, nat, "Both sexes")
        elif "expatriate employment by industry" in title:
            if len(parts) == 2 and sex_of(last):
                ind = "All industries" if parts[0].lower() == "total" else title_name(parts[0])
                put("expat_ind", d, "A", None, ind, sex_of(last))
            elif len(parts) == 1:
                put("expat_ind", d, "A", None, title_name(last), "Both sexes")
            else:
                report["skipped"]["expatriates by industry: % share column"] += 1
        elif "expatriate employment by occupation" in title:
            put("expat_occ", d, "A", None, "All occupations" if last.lower() == "total" else title_name(last))
        elif "vacant jobs" in title:
            if len(parts) == 1 and last.lower() in ("total", "government", "private", "tourism"):
                put("vacancies", d, "A", None, "All sectors" if last.lower() == "total" else last)
            else:
                report["skipped"]["vacant jobs 2012-2013 (rows misread)"] += 1
        elif "job seekers" in title:
            if sx:
                put("seekers", d, "A", None, None, sx)
        else:
            report["skipped"]["census or sector tables without readable columns"] += 1
    return {k: dict({"about": "As published in the Statistical Yearbook of the Maldives Bureau of Statistics."}, **v)
            for k, v in EMP_SERIES.items()}, None


# ------------------------------------------------------------------------------------------- Education
EDU_SERIES = {
    "enrol": dict(name="Student enrolment", unit="students", category="Students", dim="Level", dim2="Sex"),
    "enrol_gov": dict(name="Enrolment in government schools of the atolls", unit="students", category="Students",
                      dim="Level", dim2="Sex"),
    "enrol_type": dict(name="Student enrolment by type of school", unit="students", category="Students",
                       dim="Type of school"),
    "ger": dict(name="Gross enrolment ratio", unit="%", category="Students", dim="Level", dim2="Sex"),
    "ner": dict(name="Net enrolment ratio", unit="%", category="Students", dim="Level", dim2="Sex"),
    "schools": dict(name="Schools", unit="schools", category="Schools and teachers", dim="Type of school"),
    "schools_lvl": dict(name="Schools by level", unit="schools", category="Schools and teachers", dim="Level"),
    "single": dict(name="Single-session schools", unit="schools", category="Schools and teachers"),
    "teachers": dict(name="Teachers", unit="teachers", category="Schools and teachers", dim="Type of teacher",
                     dim2="Sex"),
    "teachers_lvl": dict(name="Teachers by level", unit="teachers", category="Schools and teachers", dim="Level"),
    "ratio": dict(name="Students per teacher", unit="students per teacher", category="Schools and teachers",
                  dim="Teachers counted"),
    "sat": dict(name="Candidates sitting school-leaving exams", unit="candidates", category="Examinations",
                dim="Exam"),
    "o_pass": dict(name="O'level pass rate", unit="%", category="Examinations"),
    "o_subjects": dict(name="O'level results by number of subjects passed", unit="% of candidates",
                       category="Examinations", dim="Subjects passed"),
    "o_subject": dict(name="O'level candidates by subject", unit="candidates", category="Examinations",
                      dim="Subject", dim2="Result"),
    "a_subject": dict(name="A'level candidates by subject", unit="candidates", category="Examinations",
                      dim="Subject", dim2="Result"),
    # Higher Education theme
    "tech": dict(name="Enrolment in technical education", unit="students", category="Technical and vocational education",
                 dim="Course", dim2="Sex", theme="Higher Education", repeats_are_copies=True),
    "hei": dict(name="Higher education institutions", unit="institutions", category="Universities and colleges",
                dim="Type of institution", dim2="Ownership", theme="Higher Education"),
    "uni": dict(name="Enrolment in universities and colleges", unit="students", category="Universities and colleges",
                dim="Institution", theme="Higher Education"),
    "scholar": dict(name="Students who received scholarships", unit="students", category="Scholarships",
                    dim="Level of study", dim2="Sex", theme="Higher Education"),
}
LEVELS = [(r"pre\s*-?\s*primary", "Pre-primary"), (r"^primary|primary level|primary \(", "Primary (grades 1-7)"),
          (r"lower secondary", "Lower secondary (grades 8-10)"), (r"higher secondary", "Higher secondary (grades 11-12)"),
          (r"special", "Special classes"), (r"^total$|all levels", "All levels")]


def level_of(t):
    k = (t or "").lower().strip()
    return next((n for pat, n in LEVELS if re.search(pat, k)), None)


def education(docs, put, report):
    for d in docs:
        title = re.sub(r"\s+", " ", (d.get("title") or "")).lower()
        parts = [p.strip() for p in (d.get("label") or "").split(" › ") if p.strip()]
        parts = [p for p in parts if not re.match(r"(?i)table\s*[\d.]+\s*:", p)]
        if re.search(r"column \d", " ".join(parts).lower()):
            report["skipped"]["tables with unreadable column headings (Column N)"] += 1
            continue
        if not parts:                                   # a whole table read as one cell
            report["skipped"]["tables read as a single cell"] += 1
            continue
        last = parts[-1]
        low = [p.lower() for p in parts]
        sx = sex_of(last)
        if "student enrolment in male' and atolls 1988" in title:          # archive, by atoll
            place = place_of(last) or (("K", None) if "(k)" in last.lower() else None)
            if place:
                put("enrol", d, "A", place, "All levels", "Both sexes")
        elif "student enrolment in educational institutions, 1979" in title:  # archive, by type of school
            place = place_of(parts[0]) if len(parts) == 2 else None
            if place:
                kind = {"total": "All schools", "government schools": "Government", "private schools": "Private",
                        "community schools": "Community"}.get(low[-1])
                put("enrol_type", d, "A", place, kind)
                if kind == "All schools":
                    put("enrol", d, "A", place, "All levels", "Both sexes")
        elif "number of educational institutions, 1983" in title:
            place = place_of(parts[0]) if len(parts) == 2 else None
            kind = {"total": "All schools", "government schools": "Government", "private schools": "Private",
                    "community schools": "Community"}.get(low[-1])
            if place and kind:
                put("schools", d, "A", place, kind)
        elif "student enrolment and schools in male' and atolls by type of educational" in title:
            place = place_of(parts[0]) if len(parts) == 2 else None
            kind = {"total": "All schools", "government": "Government", "private": "Private",
                    "community": "Community"}.get(low[-1])
            if place and kind:
                put("schools", d, "A", place, kind)
        elif "by type of level and institution" in title:
            # ATOLL › Level › Both Sexes | Females | No. of students | No. of schools
            place = place_of(parts[0]) if len(parts) == 3 else None
            lvl = level_of(parts[1]) if len(parts) == 3 else None
            if not (place and lvl):
                report["skipped"]["enrolment by level and institution: other row"] += 1
            elif "schools" in low[-1]:
                put("schools_lvl", d, "A", place, lvl)
            elif low[-1] == "both sexes":
                put("enrol", d, "A", place, lvl, "Both sexes")
            elif low[-1] == "females":
                put("enrol", d, "A", place, lvl, "Female")
        elif "government schools of atolls, by educational level and sex" in title:
            place = place_of(parts[0]) if len(parts) == 3 else None
            lvl = level_of(parts[1]) if len(parts) == 3 else None
            if place and lvl and sx:
                put("enrol_gov", d, "A", place, lvl, sx)
            else:
                report["skipped"]["government schools: rows without an atoll"] += 1
        elif "student enrolment by educational level and sex" in title:
            lvl = level_of(parts[0]) if len(parts) == 2 else None
            if lvl and sx and sx != "Both sexes":
                put("enrol", d, "A", ("MV", None), lvl, sx)
        elif "student enrolment in male' and atolls by sex" in title:
            place = place_of(parts[0]) if len(parts) == 2 else None
            if place and sx:
                put("enrol", d, "A", place, "All levels", sx)
        elif "teachers and students of educational institutions, by locality" in title:
            place = place_of(parts[0]) if len(parts) == 3 else None
            if not place:
                continue
            if low[1] == "student enrolment" and sx:
                put("enrol", d, "A", place, "All levels", sx)
            elif low[1] == "teachers" and low[2] in ("total", "trained", "un-trained"):
                put("teachers", d, "A", place, {"total": "All teachers", "trained": "Trained",
                                                "un-trained": "Untrained"}[low[2]], "Both sexes")
            elif low[1] == "student teacher ratio" and low[2] in ("total", "trained"):
                put("ratio", d, "A", place, "All teachers" if low[2] == "total" else "Trained teachers only")
        elif "students and teachers serving at different levels" in title:
            place = place_of(parts[0]) if parts else None
            lvl = level_of(parts[0]) if parts else None
            k = " ".join(low[1:])
            if place:
                if k.startswith("no. of students"):
                    put("enrol", d, "A", place, "All levels", "Both sexes")
                elif k == "teachers total":
                    put("teachers", d, "A", place, "All teachers", "Both sexes")
                elif k in ("trained", "untrained", "local", "expatriate"):
                    put("teachers", d, "A", place, k.capitalize(), "Both sexes")
                elif k in ("student teacher ratio total", "student teacher ratio trained"):
                    put("ratio", d, "A", place, "All teachers" if k.endswith("total") else "Trained teachers only")
            elif lvl:
                if k.startswith("no. of students"):
                    put("enrol", d, "A", ("MV", None), lvl, "Both sexes")
                elif k == "teachers total":
                    put("teachers_lvl", d, "A", ("MV", None), lvl)
        elif "teachers serving in schools of male' and atolls by locality and sex" in title:
            place = place_of(parts[0]) if parts else None
            k = " › ".join(low[1:])
            if not place or "%" in k:
                continue
            if k in ("male › trained", "female › trained", "male › untrained", "female › untrained"):
                put("teachers", d, "A", place, low[2].capitalize(), sex_of(low[1]))
            elif k in ("male › total male › teachers", "female › total female › teachers"):
                put("teachers", d, "A", place, "All teachers", sex_of(low[1]))
            elif k == "total › teachers":
                put("teachers", d, "A", place, "All teachers", "Both sexes")
        elif "local and expatriate teachers" in title:
            place = place_of(parts[0]) if parts else None
            k = " › ".join(low[1:])
            kind = {"total local › teachers": "Local", "total expatriate › teachers": "Expatriate",
                    "total": "All teachers"}.get(k)
            if place and kind:
                put("teachers", d, "A", place, kind, "Both sexes")
        elif "enrolment ratio by level and sex" in title:
            key = "ner" if "net enrolment" in title or "net enrolment" in " ".join(low) else "ger"
            sxx = next((sex_of(p) for p in parts if sex_of(p)), None)
            lvl = level_of(last)
            if sxx and lvl:
                put(key, d, "A", ("MV", None), lvl, sxx)
        elif "single session schools" in title:
            place = place_of(last)
            if "by atoll" in title and place:
                put("single", d, "A", place, None)
            else:
                report["skipped"]["single-session schools nationally (rows misread)"] += 1
        elif "number of candidates sat in" in title:
            exam = "Higher secondary" if "higher secondary" in title else "A'level" if "a'level" in title else "Secondary (O'level)"
            place = place_of(last)
            if place:
                put("sat", d, "A", place, None) if False else put("sat", d, "A", place, exam)
        elif "sat and passed in the o'level examination by atolls" in title:
            place = place_of(last)
            if place:
                put("o_pass", d, "A", place, None)
        elif "pass percentage of students in o'level" in title:
            n = re.sub(r"\s+", " ", last.lower()).replace("mores", "more").replace("subject", "subjects")
            put("o_subjects", d, "A", None, n[:1].upper() + n[1:])
        elif "sat and passed in o'level by subject" in title or "sat and passed in a 'level by subject" in title:
            if len(parts) == 3 and low[-1] in ("candidates", "passed"):
                put("o_subject" if "o'level" in title else "a_subject", d, "A", None, parts[1],
                    "Sat" if low[-1] == "candidates" else "Passed")
        elif "technical education" in title:
            if len(parts) >= 1 and sx:
                course = parts[-2] if len(parts) >= 2 else None
                if course:
                    course = "All courses" if course.lower() in ("grand total", "total") else course
                    put("tech", d, "A", None, course, sx)
            else:
                report["skipped"]["technical education: rows without sex"] += 1
        elif "number of higher education institutions" in title:
            if len(parts) == 2 and low[-1] in ("government", "private"):
                put("hei", d, "A", None, parts[0], last)
        elif "enrollment in universities and colleges" in title:
            if len(parts) == 2 and "enrol" in low[-1]:
                put("uni", d, "A", None, "All institutions" if low[0] == "total" else parts[0])
        elif "scholarships" in title:
            lvl = parts[0] if len(parts) == 2 else ("All levels" if low[-1] == "total" and len(parts) == 1 else None)
            if lvl and lvl.lower() == "total":
                lvl = "All levels"
            sxx = sex_of(last) if len(parts) == 2 else "Both sexes"
            if lvl and sxx:
                put("scholar", d, "A", None, lvl, sxx)
        elif "enrolment and graduate output in higher education" in title:
            report["skipped"]["higher education enrolment and graduates (Column N)"] += 1
        else:
            report["skipped"]["other tables (by grade, misread rows or a single total)"] += 1
    return {k: dict({"about": "As published in the Statistical Yearbook of the Maldives Bureau of Statistics."}, **v)
            for k, v in EDU_SERIES.items()}, None


# ------------------------------------------------------------------------------------------- Health
HEA_SERIES = {
    "cases": dict(name="Reported cases of selected diseases", unit="cases", category="Diseases", dim="Disease",
                  dim2="Age"),
    "tb": dict(name="Tuberculosis cases", unit="cases", category="Diseases", dim="Status", dim2="Sex"),
    "tb_age": dict(name="Tuberculosis cases by age group", unit="cases", category="Diseases", dim="Age group",
                   dim2="Status"),
    "filaria": dict(name="Filaria cases", unit="cases", category="Diseases", dim="Status", dim2="Sex"),
    "thal": dict(name="Thalassaemia patients", unit="persons", category="Diseases", dim="Group"),
    "thal_age": dict(name="Registered thalassaemia cases by age group", unit="persons", category="Diseases",
                     dim="Age group", dim2="Sex"),
    "thal_screen": dict(name="Persons screened for thalassaemia", unit="persons", category="Diseases"),
    "thal_result": dict(name="Thalassaemia screening results", unit="% of persons screened", category="Diseases",
                        dim="Result"),
    "drug": dict(name="Drug abuse cases reported", unit="cases", category="Drug abuse", dim="Age group"),
    "drug_arrest": dict(name="Arrests in drug abuse cases", unit="arrests", category="Drug abuse", dim="Age group"),
    "staff": dict(name="Health personnel", unit="persons", category="Health workforce", dim="Category",
                  dim2="Sex"),
    "staff_origin": dict(name="Health personnel by origin", unit="persons", category="Health workforce",
                         dim="Category", dim2="Origin"),
    "inpat": dict(name="Hospital in-patients", unit="patients", category="Hospital services", dim="Hospital"),
    "inpat_days": dict(name="In-patient days", unit="days", category="Hospital services", dim="Hospital"),
    "stay": dict(name="Average length of hospital stay", unit="days", category="Hospital services", dim="Hospital"),
    "occupancy": dict(name="Bed occupancy rate", unit="%", category="Hospital services", dim="Hospital"),
    "outpat": dict(name="Hospital out-patients", unit="patients", category="Hospital services", dim="Hospital"),
    "beds": dict(name="Inpatient beds", unit="beds", category="Hospital services", dim="Facility"),
    "op_spec": dict(name="Out-patients at IGMH by speciality", unit="patients", category="Hospital services",
                    dim="Speciality", dim2="Sex"),
    "ip_spec": dict(name="In-patients at IGMH by speciality", unit="patients", category="Hospital services",
                    dim="Speciality", dim2="Sex"),
    "surgery": dict(name="Patients undergoing surgery at IGMH", unit="patients", category="Hospital services",
                    dim="Type of surgery"),
    "surgery_age": dict(name="Patients undergoing surgery at IGMH by age group", unit="patients",
                        category="Hospital services", dim="Age group"),
    "dental": dict(name="Dental services at IGMH", unit="services", category="Hospital services", dim="Service"),
    "dhamana": dict(name="Out-patient services at Dhamana Veshi", unit="services", category="Hospital services",
                    dim="Service"),
    "vaccine": dict(name="Vaccine doses given", unit="doses", category="Immunisation and family planning",
                    dim="Vaccine"),
    "contra": dict(name="Contraceptive user rate", unit="%", category="Immunisation and family planning", dim2="Sex"),
}
VACCINES = [(r"polio", "Polio (OPV)"), (r"dipth|diphth|dpt", "DPT"), (r"tetanus", "Tetanus toxoid"),
            (r"mmr", "MMR"), (r"measles", "Measles"), (r"hepatitis", "Hepatitis B"), (r"bacillus|guerin|bcg", "BCG")]


def clean(t):
    """drop footnote markers ('General OPD1_/', 'Relapse Cases *') and tidy case"""
    t = re.sub(r"\d*_/|\s*\*+\s*$", "", t or "").strip()
    t = re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", t))
    return title_name(t)


def health(docs, put, report):
    for d in docs:
        title = re.sub(r"\s+", " ", (d.get("title") or "")).lower()
        parts = [p.strip() for p in (d.get("label") or "").split(" › ") if p.strip()]
        parts = [p for p in parts if not re.match(r"(?i)table\s*[\d.]+\s*:|age groups$|locality$|sex$|type of operation$|"
                                                   r"in percent$|categories of health personnel$", p)]
        if re.search(r"column \d", " ".join(parts).lower()):
            report["skipped"]["tables with unreadable column headings (Column N)"] += 1
            continue
        if not parts:
            report["skipped"]["tables read as a single cell"] += 1
            continue
        low = [p.lower() for p in parts]
        last = parts[-1]
        sx = sex_of(last)
        if "reported cases by selected diseases by island" in title:
            report["skipped"]["disease cases by island (island names lost)"] += 1
        elif "reported cases by selected diseases by locality" in title:
            if len(parts) == 3 and low[-1] in ("under 5 years", "above 5 years"):
                place = ("ATL", None) if low[0] == "atoll" else place_of(parts[0])
                if place:
                    put("cases", d, "A", place, title_name(parts[1]), "Under 5" if "under" in low[-1] else "5 and over")
            else:
                report["skipped"]["disease cases: rows without a disease"] += 1
        elif "tuberculosis cases by sex" in title:
            if len(parts) == 2 and sex_of(parts[0]):
                st = re.sub(r"^[\d.]+\s*", "", parts[1])
                put("tb", d, "A", None, clean(st), sex_of(parts[0]))
        elif "tuberculosis" in title and "age group" in title:
            st = ("Newly detected" if "newly detected" in title else "Under treatment" if "under treatment" in title else
                  "Released from control" if "released" in title else "Deaths" if "mortality" in title else
                  "All cases" if title.startswith("tuberculosis cases, by age") else None)
            if st:
                age = "All ages" if low[-1] in ("total", "all ages") else age_of(last)
                put("tb_age", d, "A", None, age, st)
        elif "registered cases of filaria" in title:
            if len(parts) == 2 and sex_of(parts[0]):
                put("filaria", d, "A", None, clean(parts[1]), sex_of(parts[0]))
        elif "registered thalassaemia cases by age group" in title:
            if len(parts) == 2:
                age = "All ages" if low[-1] == "total" else "Under 1 year" if "less than 1" in low[-1] else age_of(last)
                put("thal_age", d, "A", None, age, sex_of(parts[0]) or "Both sexes")
        elif "registered thalassaemia cases in male' and atolls" in title or "persons screened for thalassaemia" in title:
            k = low[-1]
            if "number screened" in k:
                put("thal_screen", d, "A", None, None)
            elif "(%)" in k:
                put("thal_result", d, "A", None, re.sub(r"\s*\(%\)", "", last).replace(" - ", "-"))
            elif k in ("number of cases registered", "total new cases", "number of thalassaemics taking treatment",
                       "total deaths"):
                put("thal", d, "A", None, {"number of cases registered": "All registered cases",
                                            "total new cases": "New cases",
                                            "number of thalassaemics taking treatment": "Taking treatment",
                                            "total deaths": "Deaths"}[k])
            else:
                report["skipped"]["thalassaemia: breakdowns without a heading"] += 1
        elif "drug abuse cases" in title:
            age = "All ages" if low[-1] == "total" else "Not stated" if "not stated" in low[-1] else \
                "Under 16" if "under 16" in low[-1] else "40 and over" if low[-1] == "40+" else age_of(last)
            put("drug_arrest" if "arrests" in title else "drug", d, "A", None, age)
        elif "distribution of medical staff" in title:
            if len(parts) == 2 and sx:
                put("staff", d, "A", ("MV", None), clean(parts[0]).replace("Total", "All health personnel"), sx)
            elif len(parts) == 3 and sx and place_of(parts[1]):
                cat = "All health personnel" if low[0] == "total" else clean(parts[0])
                put("staff", d, "A", place_of(parts[1]), cat, sx)
        elif "health personnel by locals and expatriates" in title:
            origin = {"total": "All", "local": "Locals", "locals": "Locals", "expat": "Expatriates",
                      "expatriates": "Expatriates"}.get(low[-1])
            cat = clean(parts[0]).replace("Pharmacists / Pharmacy Asst.", "Pharmacists and pharmacy assistants")
            cat = "All health personnel" if cat.lower() == "total" else cat
            if origin and (len(parts) == 2 or (len(parts) == 3 and low[1] == "total")):
                put("staff_origin", d, "A", None, cat, origin)
        elif "in - patient health care in indira gandhi" in title:
            hosp = "Villingili Health Centre" if "villingili" in " ".join(low) else "IGMH"
            k = low[-1]
            key = ("inpat" if k == "in-patients" else "inpat_days" if k == "in-patient days" else
                   "stay" if "duration of stay" in k else "occupancy" if "occupancy" in k else
                   "outpat" if k == "out-patients" else "beds" if "beds" in k else None)
            if key:
                put(key, d, "A", ("MLE", None), hosp)
        elif "out- patient flow, inpatient flow and bed occupancy" in title:
            report["skipped"]["government hospitals flow 2010-2014 (rows unclear)"] += 1
        elif "inpatient beds in health facilities" in title:
            name = parts[0].strip()
            k = name.lower()
            place = place_of(name) if not re.search(r"hosp|igmh|gmh|medica|dhamana|imdc|adk", k) else None
            if k in ("total public", "total private"):
                put("beds", d, "A", ("MV", None), "Public" if "public" in k else "Private")
            elif k in ("male'", "atolls"):
                put("beds", d, "A", ("MLE", None) if k == "male'" else ("ATL", None), "All facilities")
            elif place:
                put("beds", d, "A", place, "All facilities")
            else:
                put("beds", d, "A", ("MLE", None) if k not in ("imdc (addu)",) else ("S", None), title_name(name))
        elif "outpatients by speciality and sex" in title or "inpatients by speciality and sex" in title:
            spec = [p for p in parts[:-1] if p.lower() not in ("outpatients", "inpatients")]
            if spec and sx:
                put("op_spec" if "outpatients" in title else "ip_spec", d, "A", ("MLE", None), clean(spec[-1]), sx)
        elif "patients by type of surgical intervention" in title:
            put("surgery", d, "A", ("MLE", None), "All types" if low[-1] == "all parts" else clean(last))
        elif "surgical intervention by age group" in title:
            age = "All ages" if low[-1] == "all ages" else "Not stated" if "not stated" in low[-1] else age_of(last)
            put("surgery_age", d, "A", ("MLE", None), age)
        elif "dental care services" in title:
            svc = clean(last)
            if len(parts) == 2:
                svc = f"{svc} ({'orthodontist' if 'ortho' in low[0] else 'dental lab' if 'lab' in low[0] else 'surgery'})" \
                    if svc.lower() in ("radiographs", "others", "extractions", "total number of patients consulted") else svc
            put("dental", d, "A", ("MLE", None), svc)
        elif "out - patient health care in dhamana veshi" in title:
            put("dhamana", d, "A", ("MLE", None), clean(last))
        elif "estimated immunization coverage" in title:
            vac = next((n for pat, n in VACCINES if re.search(pat, " ".join(low))), None)
            place = ("MV", None) if low[0] == "children vaccinated" else place_of(parts[0])
            if vac and place:
                put("vaccine", d, "A", place, vac)
            else:
                report["skipped"]["immunisation: rows without a vaccine"] += 1
        elif "contraceptive user rate" in title:
            if len(parts) == 2 and sx and place_of(parts[0]):
                put("contra", d, "A", place_of(parts[0]), None, sx)
            elif len(parts) == 1 and place_of(last):
                put("contra", d, "A", place_of(last), None, "Both sexes")
            else:
                report["skipped"]["contraceptive rate: other row"] += 1
        else:
            report["skipped"]["other tables (archive flows, leprosy, Malé health centre)"] += 1
    return {k: dict({"about": "As published in the Statistical Yearbook of the Maldives Bureau of Statistics."}, **v)
            for k, v in HEA_SERIES.items()}, None


# ------------------------------------------------------------------------------------------- Law & Order
def _series(cat, rows):
    return {k: dict({"category": cat}, **v) for k, v in rows.items()}


LAW_SERIES = {
    **_series("Police: cases logged", {
        "logged": dict(name="Cases logged by police", unit="cases", dim="Type of case", year_value="total"),
        "theft": dict(name="Theft cases logged by type", unit="cases", dim="Type of theft"),
        "assault": dict(name="Assault cases logged by type", unit="cases", dim="Type of assault"),
        "drugcase": dict(name="Drug cases logged by type", unit="cases", dim="Type of case",
                         order=["All drug cases", "Drugs", "Use", "Possession", "Sale", "Import", "Production", "Other",
                                "Alcohol", "Other cases related to drug offences"],
                         levels={"All drug cases": 0, "Drugs": 1, "Use": 2, "Possession": 2, "Sale": 2, "Import": 2,
                                 "Production": 2, "Other": 2, "Alcohol": 1,
                                 "Other cases related to drug offences": 1}),
        "deaths": dict(name="Deaths logged by police", unit="deaths", dim="Cause"),
        "completed": dict(name="Cases completed by police", unit="cases", dim="Type of case"),
    }),
    **_series("Police: offenders, victims and enforcement", {
        "detainees": dict(name="Detainees", unit="persons"),
        "detain_type": dict(name="Detainees by type of offence", unit="persons", dim="Type of offence",
                            dim2="Origin"),
        "victims": dict(name="Victims by type of offence", unit="persons", dim="Type of offence", dim2="Sex"),
        "sexoff": dict(name="Victims of sexual offences by age group", unit="persons", dim="Age group", dim2="Sex"),
        "seized": dict(name="Drugs seized by police", unit="quantity as published (mostly grams)", dim="Drug"),
        "traffic": dict(name="Traffic violation fines", unit="fines", dim="Type of violation", dim2="Sex"),
        "parking": dict(name="Parking violations by type of vehicle", unit="violations", dim="Type of vehicle"),
        "police": dict(name="Police personnel", unit="persons", dim2="Sex"),
        "police_exp": dict(name="Police expenditure", unit="MVR million"),
    }),
    **_series("Courts", {
        "courts": dict(name="Cases dealt by courts", unit="cases", dim="Court"),
        "court_sel": dict(name="Selected cases dealt by courts", unit="cases", dim="Type of case"),
        "criminal": dict(name="Criminal cases filed by category", unit="cases", dim="Category"),
        "civil": dict(name="Civil cases filed by category", unit="cases", dim="Category"),
        "drugcourt": dict(name="Cases filed in the drug court", unit="cases", dim="Age group", dim2="Sex"),
        "highcourt": dict(name="Cases handled by the High Court", unit="cases", dim="Type of case", dim2="Stage"),
        "judges": dict(name="Judges and magistrates", unit="persons", dim2="Sex"),
        "court_exp": dict(name="Expenditure on courts", unit="MVR million"),
        "magistrates": dict(name="Magistrates assigned by court", unit="magistrates", dim="Court"),
        "trafficking": dict(name="Human trafficking cases", unit="cases", dim="Stage"),
        "traff_persons": dict(name="Persons involved in human trafficking cases", unit="persons", dim="Role",
                              dim2="Sex"),
    }),
    **_series("Prosecution", {
        "pg_charge": dict(name="Cases sent to court trial by charge", unit="cases", dim="Charge"),
        "pg_cases": dict(name="Cases handled by the Prosecutor General", unit="cases", dim="Outcome"),
        "pg_staff": dict(name="Prosecution personnel", unit="persons", dim2="Sex"),
        "pg_exp": dict(name="Prosecution expenditure", unit="MVR million"),
    }),
    **_series("Anti-corruption", {
        "acc_type": dict(name="Cases registered at the Anti-Corruption Commission by type", unit="cases",
                         dim="Type of case"),
        "acc_addr": dict(name="Cases registered at the Anti-Corruption Commission by institution", unit="cases",
                         dim="Institution"),
        "acc_loc": dict(name="Corruption cases reported by locality", unit="cases"),
        "acc_inv": dict(name="Corruption investigations completed by offence", unit="cases", dim="Offence"),
        "acc_pg": dict(name="Corruption cases sent for prosecution by charge", unit="cases", dim="Charge"),
        "acc_out": dict(name="Completed corruption investigations by outcome", unit="cases", dim="Outcome"),
        "acc_concl": dict(name="Corruption cases concluded", unit="cases"),
    }),
    **_series("Corrections", {
        "prison": dict(name="Prison arrivals and releases", unit="persons", dim="Movement", dim2="Status"),
        "sentenced": dict(name="Persons sentenced", unit="persons", dim2="Sex"),
        "sentence_len": dict(name="Persons sentenced by length of sentence", unit="persons", dim="Length of sentence"),
    }),
    **_series("Child and family protection", {
        "child_abuse": dict(name="Child abuse cases reported", unit="cases", dim="Type of abuse", dim2="Sex"),
        "child_police": dict(name="Child abuse cases reported to police", unit="cases", dim="Type of abuse"),
        "child_victims": dict(name="Child victims by type of case", unit="persons", dim="Type of case", dim2="Sex"),
        "child_cases": dict(name="Cases against children", unit="cases", dim="Stage"),
        "gbv": dict(name="Gender-based and domestic violence cases reported", unit="cases", dim="Type of violence",
                    dim2="Sex"),
        "vaw": dict(name="Violence against women cases reported", unit="cases", dim="Type of violence"),
        "fcsc": dict(name="Cases reported to family and children service centres", unit="cases", dim2="Sex"),
        "shelter": dict(name="Children at children's shelters", unit="children", dim="Shelter", dim2="Sex"),
    }),
}


def island_place(t):
    """'Sh Kanditheemu' / 'Gn. Fuvahmulah' / 'K.Male\'' -> (atoll code, island) when the island is in the reference list"""
    from reference import ISLANDS
    m = re.match(r"^\s*([A-Za-z]{1,3})[\s.]+(.+?)\s*$", t or "")
    if not m:
        return None
    code = next((c for c in ATOLL_CODES if c.lower() == m.group(1).lower()), None)
    if not code:
        return None
    norm = lambda x: re.sub(r"[^a-z]", "", x.lower())
    names = [n.strip() for n in (ISLANDS.get(code) or "").split(",")]
    hit = next((n for n in names if norm(n) == norm(m.group(2))), None)
    return (code, hit) if hit else None


LAW_SPELL = {"embezzelment": "Embezzlement", "counterfiet": "Counterfeit", "harrasment": "Harassment",
             "propoerty": "Property", "enforment": "Enforcement", "breech": "Breach", "majistrate": "magistrate",
             "posession": "possession", "procumement": "Procurement", "coorperative": "Cooperative"}


def law(docs, put0, report):
    canon = {}

    def canon_name(key, it):
        if it is None:
            return None
        for a, b in LAW_SPELL.items():
            it = re.sub(a, b, it, flags=re.I)
        it = re.sub(r"\s+", " ", it).strip()
        it = it[0].upper() + it[1:] if it else it
        return canon.setdefault((key, it.lower()), it)

    # tables in which every row shows the same value in every year were copied across years: keep the latest year
    groups = defaultdict(list)
    for d in docs:
        groups[(d.get("title"), d.get("edition"))].append(d)
    copied = set()
    for g in groups.values():
        rows = [[p["value"] for p in d.get("data", []) if p.get("value") is not None] for d in g]
        multi = [r for r in rows if len(r) >= 2]
        if multi and len(multi) >= 3 and all(len(set(r)) == 1 for r in multi) and any(r[0] for r in multi):
            copied.update(id(d) for d in g)

    def put(key, d, kind, place, item, item2=None):
        if id(d) in copied and d.get("data"):
            last = max(str(p["period"]) for p in d["data"])
            report["copied_years_dropped"] = report.get("copied_years_dropped", 0) + len(d["data"]) - 1
            d = dict(d, data=[p for p in d["data"] if str(p["period"]) == last])
        """a negative or fractional count is a % change that slipped into a count column"""
        count = not re.search(r"MVR|quantity", LAW_SERIES[key]["unit"])
        data = [p for p in d.get("data", []) if p.get("value") is None or
                (p["value"] >= 0 and (not count or abs(p["value"] - round(p["value"])) < 1e-6))]
        if len(data) < len(d.get("data", [])):
            report["percent_values_in_counts_dropped"] = report.get("percent_values_in_counts_dropped", 0) + len(d["data"]) - len(data)
        put0(key, dict(d, data=data), kind, place, canon_name(key, item), item2)

    for d in docs:
        title = re.sub(r"\s+", " ", (d.get("title") or "")).lower()
        parts = [p.strip() for p in (d.get("label") or "").split(" › ") if p.strip()]
        parts = [p for p in parts if not re.match(r"(?i)(table\s*[:]?\s*[\d.]+\s*:?|type of offence$|types of abuse$|"
                                                   r"types of violence$|age-group$|month$|category( end year)?$|"
                                                   r"detail$|type of cases$|type$)", p)]
        if re.search(r"column \d", " ".join(parts).lower()):
            report["skipped"]["tables with unreadable column headings (Column N)"] += 1
            continue
        if not parts:
            if "total number of cases concluded" in title:
                put("acc_concl", d, "A", None, None)
            else:
                report["skipped"]["tables read as a single cell"] += 1
            continue
        if any("% change" in p.lower() or "percentage share" in p.lower() or "% share" in p.lower() or
               "rate" == p.lower()[-4:] for p in parts):
            report["skipped"]["percentage rows (% change, % share, rates)"] += 1
            continue
        low = [p.lower() for p in parts]
        last, l = parts[-1], low[-1]
        sx = sex_of(last)
        tot = l in ("total", "grand total")
        T = lambda allname, x: allname if x.lower() in ("total", "grand total") else clean(x)
        # ---- police: cases logged
        if title.startswith("trend showing logged cases"):
            put("logged", d, "A", ("MV", None), "All cases")
        elif re.match(r"logged cases \d{4}", title):
            if l == "monthly" or d.get("frequency") == "Monthly":
                put("logged", d, "M", ("MV", None), "All cases")
            elif tot:
                put("logged", d, "A", ("MV", None), "All cases")
        elif "logged cases from the year" in title:
            put("logged", d, "A", ("MV", None), "All cases" if l in ("total", "logged cases") else clean(last))
        elif "number of logged cases by atoll" in title:
            if place_of(last):
                put("logged", d, "A", place_of(last), "All cases")
        elif "logged cases by type and atoll" in title:
            place = ("MV", None) if tot else place_of(last)
            if len(parts) == 2 and place:
                put("logged", d, "A", place, T("All cases", parts[0]))
        elif "logged cases by locality & type" in title:
            if len(parts) == 2 and place_of(last):
                put("logged", d, "A", place_of(last), T("All cases", parts[0]))
        elif "logged cases by island" in title:
            place = island_place(last)
            if place:
                put("logged", d, "A", place, "All cases")
            elif place_of(last):
                put("logged", d, "A", place_of(last), "All cases")
            else:
                report["skipped"]["logged cases by island: name not in the island list"] += 1
        elif "theft cases logged by type" in title:
            if l != "type":
                put("theft", d, "A", ("MV", None), T("All theft", last))
        elif "assault cases logged by type" in title:
            put("assault", d, "A", ("MV", None), T("All assault", last))
        elif "drug cases logged by type" in title:
            put("drugcase", d, "A", ("MV", None), T("All drug cases", last).replace("Others", "Other"))
        elif "logged cases of death" in title:
            name = {"suicide": "Suicides", "homicide": "Homicides"}.get(l, T("All deaths", last))
            put("deaths", d, "A", ("MV", None), name)
        elif "completed cases by type" in title:
            put("completed", d, "A", ("MV", None), T("All cases", last).replace("Embezzelment", "Embezzlement")
                .replace("Counterfiet", "Counterfeit"))
        # ---- police: offenders, victims, enforcement
        elif "detainees by number of times arrested" in title or "number of repeated detainees" in title:
            if "times arrested" in title and tot:
                put("detainees", d, "A", ("MV", None), None)
        elif "local and foreign detainees" in title:
            if len(parts) == 2:
                put("detain_type", d, "A", ("MV", None), T("All offences", parts[0]),
                    {"total": "All", "locals": "Locals", "foreign": "Foreigners"}.get(l, last))
        elif "number of victims by type of offence" in title:
            if len(parts) == 2 and (sx or l == "number of logged cases"):
                if sx:
                    put("victims", d, "A", ("MV", None), T("All offences", parts[0]), sx)
            else:
                report["skipped"]["victims: age-group rows"] += 1
        elif "sexual offence by victims age" in title:
            if len(parts) == 2 and sx:
                put("sexoff", d, "A", ("MV", None), age_of(parts[0].replace("- ", "-")), sx)
        elif "drug seized" in title or "drug ceased" in title:
            put("seized", d, "A", ("MV", None), T("All drugs", last).replace("Benzodyziphine", "Benzodiazepine")
                .replace("Cocaine", "Cocaine"))
        elif "traffic violation fine" in title:
            if len(parts) == 2 and sx:
                put("traffic", d, "A", ("MV", None), T("All violations", parts[0]), sx)
        elif "parking violation" in title:
            put("parking", d, "A", ("MLE", None), T("All vehicles", last))
        elif "police personnel" in title:
            if "expenditure" in l:
                put("police_exp", d, "A", ("MV", None), None)
            elif "personnel" in l:
                put("police", d, "A", ("MV", None), None, "Both sexes")
            elif sx:
                put("police", d, "A", ("MV", None), None, sx)
        # ---- courts
        elif "cases dealt by judicial courts" in title and "selected" not in title:
            put("courts", d, "A", None, T("All courts", last))
        elif "selected cases dealt by judicial courts" in title:
            if not tot:                                # its Total row repeats all courts' totals
                put("court_sel", d, "A", None, clean(last))
        elif "criminal cases" in title and ("categories" in title or "catergories" in title):
            put("criminal", d, "A", None, T("All criminal cases", last).replace("Others criminal cases", "Other"))
        elif "civil cases" in title and ("categories" in title or "catergories" in title):
            put("civil", d, "A", None, T("All civil cases", last).replace("Others civil cases", "Other"))
        elif "cases filed in the drug court" in title:
            if sx and l != "total":
                put("drugcourt", d, "A", None, "All ages", sx)
            elif tot:
                put("drugcourt", d, "A", None, "All ages", "Both sexes")
            elif "above 18" in l or "below 18" in l:
                put("drugcourt", d, "A", None, "18 and over" if "above" in l else "Under 18", "Both sexes")
            elif len(parts) == 1:
                age = "Under 18" if "below 18" in l else ("56 and over" if "above 55" in l else
                                                         "66 and over" if "above 65" in l else age_of(last.replace("-", " - ")))
                put("drugcourt", d, "A", None, age, "Both sexes")
        elif "cases handled by the high court" in title:
            if l in ("cases filed", "cases dealt") and len(parts) >= 2:
                put("highcourt", d, "A", None, clean(parts[-2]), "Filed" if l == "cases filed" else "Dealt with")
        elif "judges by sex" in title:
            if "expenditure" in l:
                put("court_exp", d, "A", None, None)
            elif "total judges" in l:
                put("judges", d, "A", None, None, "Both sexes")
            elif sx:
                put("judges", d, "A", None, None, sx)
        elif "number of assigned magistrates" in title:
            put("magistrates", d, "A", None, T("All courts", last).replace("majistrate", "magistrate"))
        elif "filed and concluded in human trafficking" in title:
            put("trafficking", d, "A", None, clean(last))
        elif "human trafficking" in title:
            if len(parts) == 3 and low[0] == "total" and sex_of(last):
                put("traff_persons", d, "A", None, "Victims" if "victim" in low[1] else "Traffickers", sex_of(last))
        # ---- prosecution
        elif "cases sent to court trial" in title:
            put("pg_charge", d, "A", None, T("All charges", last))
        elif "number of cases submitted and completed" in title:
            if l not in ("details",):
                put("pg_cases", d, "A", None, clean(last))
        elif "prosecution personnel" in title:
            if "expenditure" in l:
                put("pg_exp", d, "A", None, None)
            elif "total prosecution" in l:
                put("pg_staff", d, "A", None, None, "Both sexes")
            elif sx:
                put("pg_staff", d, "A", None, None, sx)
        # ---- anti-corruption
        elif "cases registered at the commission by type" in title:
            put("acc_type", d, "A", None, T("All cases", last).replace("Procumement", "Procurement"))
        elif "commission by addressee" in title:
            put("acc_addr", d, "A", None, T("All institutions", last).replace("Coorperative", "Cooperative"))
        elif "corruption by locality" in title:
            if place_of(last):
                put("acc_loc", d, "A", place_of(last), None)
        elif "investigation completed cases" in title:
            put("acc_inv", d, "A", None, T("All offences", last))
        elif "sent to prosecutor general's office by type of charges" in title:
            put("acc_pg", d, "A", None, T("All charges", last))
        elif "detail of completed cases investigated" in title:
            name = clean(last)
            put("acc_out", d, "A", None, "Sent for prosecution" if name.lower().startswith(("cases sent", "concluded to be sent"))
                else name)
        # ---- corrections
        elif "prison arrivals and release" in title:
            month = MONTHS.get(low[0][:3]) if parts else None
            if month and len(parts) == 3:
                put("prison", d, ("month", month), None, "Arrivals" if "arriv" in low[1] else "Releases",
                    "Sentenced" if "sentenced" in l else "Pending trial")
        elif "persons sentenced, by age and sex" in title:
            if sx:
                put("sentenced", d, "A", None, None, sx)
        elif "persons sentenced, by type and period" in title:
            put("sentence_len", d, "A", None, age_of(last) if False else last.replace("Less than", "Under")
                .replace(" & Over", " and over"))
        # ---- child and family protection
        elif "reported child abuse cases (under 18)" in title:
            sxx = sex_of(last) if len(parts) == 2 else "Both sexes"
            typ = parts[0] if len(parts) == 2 else last
            if sxx:
                put("child_abuse", d, "A", None, T("All types", typ).replace("Harrasment", "Harassment"), sxx)
        elif "reported child abuse cases by type ," in title or "reported child abuse cases by type, 2021" in title:
            if len(parts) == 2 and place_of(last):
                put("child_police", d, "A", place_of(last), T("All types", parts[0]))
        elif "child victims by type of cases" in title:
            if len(parts) == 2 and sex_of(last):
                put("child_victims", d, "A", None, T("All cases", parts[0]), sex_of(last))
        elif "cases against childen" in title or "cases against children" in title:
            put("child_cases", d, "A", None, {"number of cases reported": "Reported",
                                               "number of cases investigated": "Investigated",
                                               "number of cases sent to pg": "Sent for prosecution"}.get(l, clean(last)))
        elif "gender based violence and domestic violence" in title:
            if len(parts) == 2 and sex_of(last):
                put("gbv", d, "A", None, T("All types", parts[0]), sex_of(last))
        elif "violence against women" in title:
            put("vaw", d, "A", None, T("All types", last))
        elif "family and children service centers" in title:
            m = re.match(r"\s*([A-Za-z]{1,3})[\s.]", parts[0]) if len(parts) == 2 else None
            code = next((c for c in ATOLL_CODES if m and c.lower() == m.group(1).lower()), None)
            if code and sex_of(last):
                place = island_place(parts[0].replace("Male'", "Male").replace("Veymandoo", "Veymandoo")) or (code, None)
                put("fcsc", d, "A", place, None, sex_of(last))
        elif "behavioural problems of children" in title or "person with disability and elderly" in title:
            report["skipped"]["tables whose row headings were lost (behaviour, disability and older persons)"] += 1
        elif "childrens shelter" in title:
            shelter = "K. Villimalé" if "villimale" in title else "Fiyavathi"
            if l == "number of children":
                put("shelter", d, "A", None, shelter, "Both sexes")
            elif sex_of(last):
                put("shelter", d, "A", None, shelter, sex_of(last))
        else:
            report["skipped"]["other tables (lawyers, court summaries, child abuse by age, reported cases)"] += 1
    return {k: dict({"about": "As published in the Statistical Yearbook of the Maldives Bureau of Statistics."}, **v)
            for k, v in LAW_SERIES.items()}, None


# ------------------------------------------------------------------------------------------- Fisheries & Agriculture
def copied_tables(docs, report):
    """ids of docs from tables in which every row shows the same value in every year (copied across years)"""
    groups = defaultdict(list)
    for d in docs:
        if not d.get("mma"):
            groups[(d.get("title"), d.get("edition"))].append(d)
    copied = set()
    for g in groups.values():
        rows = [[p["value"] for p in d.get("data", []) if p.get("value") is not None] for d in g]
        multi = [r for r in rows if len(r) >= 2]
        if len(multi) >= 3 and all(len(set(r)) == 1 for r in multi) and any(r[0] for r in multi):
            copied.update(id(d) for d in g)
    return copied


TREE = lambda pairs: dict(order=[n for n, _ in pairs], levels={n: l for n, l in pairs})
SPECIES_ORDER = ["All fish", "Skipjack tuna", "Yellowfin tuna", "Bigeye tuna", "Frigate tuna", "Little tuna", "Dogtooth tuna",
                 "Albacore tuna", "Other tuna", "Other marine fish"]
FIS_SERIES = {
    "catch": dict(name="Fish catch", unit="metric tonnes", category="Fish catch", dim="Species", year_value="total",
                  source_id="mma", via="MMA Statistics Database",
                  **TREE([("All fish", 0), ("Skipjack tuna", 1), ("Yellowfin tuna", 1), ("Other fish", 1)])),
    "catch_atoll": dict(name="Fish catch by atoll", unit="metric tonnes", category="Fish catch"),
    "catch_method": dict(name="Fish catch by species and fishing method", unit="metric tonnes", category="Fish catch",
                         dim="Species", dim2="Fishing method",
                         **TREE([(n, 0 if n == "All fish" else 1) for n in SPECIES_ORDER])),
    "catch_vessel": dict(name="Fish catch by type of vessel", unit="metric tonnes", category="Fish catch",
                         dim="Type of vessel"),
    "landing": dict(name="Fish landings by atoll and species", unit="metric tonnes", category="Fish catch",
                    dim="Species", **TREE([(n, 0 if n == "All fish" else 1) for n in SPECIES_ORDER if n != "Other tuna"])),
    "use": dict(name="Fish production by use", unit="metric tonnes", category="Fish catch", dim="Use",
                **TREE([("Total catch", 0), ("Exports", 1), ("Local consumption", 1), ("Stock of current year", 1)])),
    "purchase": dict(name="Fresh fish purchased by processors", unit="metric tonnes", category="Fish purchases and prices",
                     dim="Species", year_value="total", source_id="mma", via="MMA Statistics Database",
                     **TREE([("All fish", 0), ("Skipjack tuna", 1), ("Yellowfin tuna", 1), ("Other fish", 1)])),
    "price_local": dict(name="Fish prices paid by local companies", unit="MVR per kg", category="Fish purchases and prices",
                        dim="Species", year_value="average", source_id="mma", via="MMA Statistics Database"),
    "price_intl": dict(name="International market prices for tuna", unit="MVR per kg",
                       category="Fish purchases and prices", dim="Species", year_value="average", source_id="mma",
                       via="MMA Statistics Database"),
    "exports": dict(name="Fish exports by volume", unit="metric tonnes", category="Fish exports", dim="Product",
                    year_value="total", source_id="mma", via="MMA Statistics Database",
                    **TREE([("All fish exports", 0), ("Fresh, chilled or frozen tuna", 1), ("Skipjack tuna", 2),
                            ("Yellowfin tuna", 2), ("Other tuna", 2), ("Fresh, chilled or frozen fish (excluding tuna)", 1),
                            ("Canned or pouched fish", 1), ("Processed fish", 1), ("Processed tuna", 2),
                            ("Processed fish (excluding tuna)", 2)])),
    "trips": dict(name="Fishing trips by type of vessel", unit="trips", category="Fishing fleet and fishermen",
                  dim="Type of vessel"),
    "fishermen": dict(name="Fishermen", unit="persons", category="Fishing fleet and fishermen", zero_total_is_blank=True),
    "farmers": dict(name="Registered farmers", unit="persons", category="Agriculture"),
    "crop_kg": dict(name="Imports of fresh crops also grown in the Maldives (quantity)", unit="kg", category="Agriculture",
                    dim="Crop", dim2="Country of origin"),
    "crop_mvr": dict(name="Imports of fresh crops also grown in the Maldives (value)", unit="MVR", category="Agriculture",
                     dim="Crop", dim2="Country of origin"),
    "uninhabited": dict(name="Uninhabited islands by status", unit="islands", category="Islands and land",
                        dim="Status"),
}
MMA_FISH = {"fish catch": ("catch", "All fish"), "skipjack tuna catch": ("catch", "Skipjack tuna"),
            "yellowfin tuna catch": ("catch", "Yellowfin tuna"), "other fish catch": ("catch", "Other fish"),
            "fresh fish purchases": ("purchase", "All fish"), "purchases of skipjack tuna": ("purchase", "Skipjack tuna"),
            "purchases of yellowfin tuna": ("purchase", "Yellowfin tuna"),
            "purchases of other fish": ("purchase", "Other fish"), "fish exports": ("exports", "All fish exports"),
            "fresh, chilled or frozen tuna exports": ("exports", "Fresh, chilled or frozen tuna"),
            "skipjack tuna exports": ("exports", "Skipjack tuna"), "yellowfin tuna exports": ("exports", "Yellowfin tuna"),
            "other tuna exports": ("exports", "Other tuna"),
            "fresh, chilled or frozen fish (excluding tuna) exports":
                ("exports", "Fresh, chilled or frozen fish (excluding tuna)"),
            "canned or pouched fish exports": ("exports", "Canned or pouched fish"),
            "processed fish exports": ("exports", "Processed fish"),
            "processed tuna exports": ("exports", "Processed tuna"),
            "exports of processed fish (excluding tuna)": ("exports", "Processed fish (excluding tuna)")}
VESSELS = {"mechanised masdhoni": "Mechanised masdhoni", "sail masdhoni": "Sailing masdhoni",
           "vadhu dhoni": "Vadhu dhoni", "rowing boats": "Rowing boat", "longline vessels": "Longline vessel",
           "other vessels": "Other vessels", "eez": "EEZ vessels", "miscellaneous": "Miscellaneous",
           "all vessels": "All vessels"}
FISH_NAMES = {"skipjack": "Skipjack tuna", "big eye tuna": "Bigeye tuna", "albacore": "Albacore tuna",
              "other marine fish": "Other marine fish", "other marine fishes": "Other marine fish", "total": "All fish"}


def fisheries(docs, put0, report):
    copied = copied_tables(docs, report)
    canon = {}

    def put(key, d, kind, place, item, item2=None, k=1, whole=False):
        if id(d) in copied and d.get("data"):
            last = max(str(p["period"]) for p in d["data"])
            report["copied_years_dropped"] = report.get("copied_years_dropped", 0) + len(d["data"]) - 1
            d = dict(d, data=[p for p in d["data"] if str(p["period"]) == last])
        data = [dict(p, value=p["value"] * k) for p in d.get("data", []) if p.get("value") is not None and p["value"] >= 0
                and (not whole or p["value"] == int(p["value"]))]
        fix = lambda it: None if it is None else canon.setdefault((key, it.lower()), it)
        put0(key, dict(d, data=data), kind, place, fix(item), fix(item2))

    def crop(t):
        t = re.sub(r"\s*\(\s*", " (", t)
        t = re.sub(r"\s*\)", ")", t).replace("Gfresh", "Fresh").replace(" ,", ",")
        t = re.sub(r"\b(Or|And|Of)\b", lambda m: m.group(1).lower(), t)
        t = re.sub(r"\s+", " ", t).strip()
        return t[0].upper() + t[1:]

    for d in docs:
        if d.get("mma"):
            name = tidy(d.get("name")).lower()
            if name in MMA_FISH:
                key, item = MMA_FISH[name]
                put(key, d, "M", ("MV", None), item)
            elif name.startswith("local company prices for "):
                put("price_local", d, "M", ("MV", None), crop(tidy(d.get("name"))[25:]))
            elif name.startswith("international market prices for "):
                put("price_intl", d, "M", None, crop(tidy(d.get("name"))[32:]))
            else:
                report["skipped"]["MMA: " + name] += 1
            continue
        title = re.sub(r"\s+", " ", (d.get("title") or "")).lower()
        parts = [p.strip() for p in (d.get("label") or "").split(" › ") if p.strip()]
        parts = [p for p in parts if not re.match(r"(?i)(table\s*[:]?\s*[\d.]+\s*:?|type of fish$|locality$|detail$|"
                                                   r"agricultural crops$|total number of islands$)", p)]
        low = [p.lower() for p in parts]
        if not parts:
            report["skipped"]["tables read as a single cell"] += 1
            continue
        if re.search(r"column \d", " ".join(low)):
            report["skipped"]["tables with unreadable column headings (Column N)"] += 1
            continue
        if any("percentage share" in p or "% change" in p or "% )" in p for p in low):
            report["skipped"]["percentage rows (% change, % share)"] += 1
            continue
        last, l = parts[-1], low[-1]
        if "fish catch by locality" in title:
            if place_of(last) and l != "eez":
                put("catch_atoll", d, "A", place_of(last), None, k=1000 if "'000" in title else 1)
        elif "fish catch by type and fishing methods" in title:
            if len(parts) == 2:
                sp = FISH_NAMES.get(low[0], clean(parts[0]))
                m = re.sub(r"\s+\)", ")", last).replace("Long Line", "Longline").replace("Hand Line", "Hand line")
                put("catch_method", d, "A", ("MV", None), sp, "All methods" if l == "total" else m)
        elif "fish catch by type of vessels" in title:
            if l in VESSELS:
                put("catch_vessel", d, "A", ("MV", None), VESSELS[l])
        elif "fish landing by type and" in title:
            if len(parts) == 2 and place_of(parts[0]) and low[0] != "longline":
                put("landing", d, "A", place_of(parts[0]), FISH_NAMES.get(l, clean(last)))
        elif "fish production by type and utilization" in title:
            use = next((u for p in low for u, n in (("total catch", "Total catch"), ("exports", "Exports"),
                                                    ("local consumption", "Local consumption"),
                                                    ("stock of current", "Stock of current year")) if p.startswith(u)), None)
            if use:
                n = dict((("total catch", "Total catch"), ("exports", "Exports"), ("local consumption", "Local consumption"),
                          ("stock of current", "Stock of current year")))[use]
                put("use", d, "A", ("MV", None), n, k=1000)
            else:
                report["skipped"]["fish production by species (taken from the MMA)"] += 1
        elif "fishing trips and catch per unit effort" in title:
            i = next((j for j, p in enumerate(low) if p.startswith("fishing trips")), None)
            place = next((place_of(p) for p in parts[:i or 0] if place_of(p)), None)
            rest = " ".join(parts[i + 1:]) if i is not None and l != "fishing trips" else ""
            if place and rest:
                vessel = re.sub(r"\s+", " ", rest).strip().capitalize()
                vessel = re.sub(r"(dhoni|boat|vessel)s\b", r"\1", vessel).replace("Eez", "EEZ").replace("Other vessel", "Other vessels")
                method = parts[0] if not place_of(parts[0]) else None
                put("trips", d, "A", place, (method + ": " if method else "") + vessel)
            else:
                report["skipped"]["fish catch and catch per unit effort by atoll (catch taken from other tables)"] += 1
        elif "number of fisherman" in title:
            p = place_of(parts[0]) if l.startswith("no. of") else ("ATL", None) if l == "atoll total" else place_of(last)
            if p:
                put("fishermen", d, "A", p, None)
        elif "registered farmers" in title:
            p = ("ATL", None) if l == "atoll total" else place_of(last)
            if p:                                     # fractional values are the fishermen column copied in
                put("farmers", d, "A", p, None, whole=True)
        elif "imports of fresh agricultural crops" in title:
            u = next((j for j, p in enumerate(low) if p in ("(in kgs)", "(value in mvr)")), None)
            newest = max(int(x) for x in re.findall(r"\b(20\d\d)\b", title) or ["0"]) >= 2025
            if u and not newest:
                report["skipped"]["crop imports from older tables (kg and MVR columns mixed up)"] += 1
            elif u:
                key = "crop_kg" if low[u] == "(in kgs)" else "crop_mvr"
                if u == len(parts) - 1:
                    report["skipped"]["crop imports: rows without a country (copies of other columns)"] += 1
                    continue
                country = "All countries" if l == "total" else \
                    {"srilanka": "Sri Lanka", "other countries": "Other countries"}.get(l, clean(last))
                c = crop(parts[u - 1])
                put(key, d, "A", None, "All crops" if c.lower() == "total" else c, country)
            else:
                report["skipped"]["crop imports without a stated unit (kg or MVR)"] += 1
        elif "status of uninhabited islands" in title:
            st = re.sub(r"\.$", "", last).replace("leashed", "leased").replace("Developmen", "Development")
            st = st.replace("Developmentt", "Development").replace("Offic", "Offices").replace("Officess", "Offices")
            put("uninhabited", d, "A", None, st)
        else:
            report["skipped"]["other tables (market trade, vessels engaged, monthly catch, leased islands)"] += 1
    return {k: dict({"about": "MMA Statistics Database." if v.get("source_id") == "mma" else
                     "As published in the Statistical Yearbook of the Maldives Bureau of Statistics."}, **v)
            for k, v in FIS_SERIES.items()}, None


# ------------------------------------------------------------------------------------------- Tourism
MMA_SRC = dict(source_id="mma", via="MMA Statistics Database")
EST_TREE = TREE([("All establishments", 0), ("Resorts", 1), ("Hotels", 1), ("Guest houses", 1), ("Safari vessels", 1)])
TOU_SERIES = {
    "arrivals": dict(name="Tourist arrivals", unit="tourists", category="Tourist arrivals", dim="Nationality",
                     year_value="total", main_frequency="M", **MMA_SRC),       # daily figures start only in 2025
    "flights": dict(name="International arrival flights", unit="flights", category="Tourist arrivals",
                    dim="Type of flight", year_value="total", **MMA_SRC,
                    **TREE([("All flights", 0), ("Scheduled flights", 1), ("General flights", 1)])),
    "stay": dict(name="Average stay of tourists", unit="days", category="Tourist arrivals", year_value="average", **MMA_SRC),
    "bednights": dict(name="Tourist bed-nights", unit="bed-nights", category="Accommodation", dim="Type of establishment",
                      year_value="total", **MMA_SRC, **EST_TREE),
    "bn_cap": dict(name="Bed-night capacity", unit="bed-nights", category="Accommodation", dim="Type of establishment",
                   year_value="total", **MMA_SRC, **EST_TREE),
    "occ": dict(name="Occupancy rate", unit="%", category="Accommodation", dim="Type of establishment",
                year_value="average", **MMA_SRC, **EST_TREE),
    "beds_reg": dict(name="Registered beds", unit="beds", category="Accommodation", dim="Type of establishment",
                     year_value="average", **MMA_SRC, **EST_TREE),
    "beds_op": dict(name="Beds in operation", unit="beds", category="Accommodation", dim="Type of establishment",
                    year_value="average", **MMA_SRC, **EST_TREE),
    "est_reg": dict(name="Registered tourist establishments", unit="establishments", category="Tourist establishments",
                    dim="Type of establishment", year_value="average", **MMA_SRC, **EST_TREE),
    "est_op": dict(name="Tourist establishments in operation", unit="establishments", category="Tourist establishments",
                   dim="Type of establishment", year_value="average", **MMA_SRC, **EST_TREE),
    "resorts_atoll": dict(name="Resorts by atoll", unit="resorts", category="Tourist establishments"),
    "resort_beds_atoll": dict(name="Resort beds by atoll", unit="beds", category="Tourist establishments"),
    "est_island": dict(name="Tourist establishments by island", unit="establishments", category="Tourist establishments",
                       dim="Type of establishment"),
    "beds_island": dict(name="Tourist beds by island", unit="beds", category="Tourist establishments",
                        dim="Type of establishment"),
    "receipts": dict(name="Travel receipts", unit="USD million", category="Tourism earnings", year_value="total", **MMA_SRC),
}
TOU_GROUPS = [("tourist bednights", "bednights"), ("bednight capacity", "bn_cap"), ("occupancy rate", "occ"),
              ("registered bed capacity", "beds_reg"), ("operational bed capacity", "beds_op"),
              ("registered number", "est_reg"), ("operational number", "est_op"), ("bed night", None)]


def island_in(atoll_hint, name):
    """(atoll code, island) for an island name; ambiguous names are settled by a neighbouring island's atoll"""
    from reference import ISLANDS
    norm = lambda x: re.sub(r"[^a-z]", "", re.sub(r"1_/|\*", "", x.lower()))
    hits = [(c, n.strip()) for c, v in ISLANDS.items() for n in v.split(",") if norm(n) == norm(name)]
    if len(hits) > 1 and atoll_hint:
        hint = {c for c, v in ISLANDS.items() for n in v.split(",") if norm(n) == norm(atoll_hint)}
        hits = [h for h in hits if h[0] in hint] or hits
    return hits[0] if len(hits) == 1 else None


DAILY_COUNTRY = {   # the daily arrivals' country names -> the names in the monthly tree
    "Islamic Republic of Iran": "Iran", "Republic of Korea (South Korea)": "Korea", "Netherlands": "Netherlands / Holland",
    "Republic of North Macedonia": "North Macedonia", "Russian Federation": "Russia", "Sri Lanka": "Sri lanka",
    "Syrian Arab Republic": "Syria", "Türkiye": "Turkey", "United States": "U.S.A.", "Viet Nam": "Vietnam"}


def tourism(docs, put0, report):
    copied = copied_tables(docs, report)

    def put(key, d, kind, place, item, item2=None, k=1):
        if id(d) in copied and d.get("data"):
            last = max(str(p["period"]) for p in d["data"])
            d = dict(d, data=[p for p in d["data"] if str(p["period"]) == last])
        put0(key, dict(d, data=[dict(p, value=p["value"] * k) for p in d.get("data", []) if p.get("value") is not None]),
             kind, place, item, item2)

    # arrivals: the MMA's region > sub-region > country tree, in the MMA's order
    arr = [d for d in docs if d.get("mma") and len(d.get("path") or []) > 2 and d["path"][2] == "Monthly Tourist Arrivals"]
    short = lambda d: re.sub(r"^tourist arrivals from ", "", tidy(d.get("name")), flags=re.I)
    node = {(short(d) if len(d["path"]) > 3 else "All countries"): d for d in arr}
    order, levels = [], {}

    def walk(n, lv):
        if n in levels or n not in node:
            return
        order.append(n); levels[n] = lv
        kids = [k if k in node else "Tourist arrivals from " + k for k in composition_names(node[n])]
        kids = [k for k in kids if k in node]
        rest = [short(d) for d in arr if len(d["path"]) > 3 and tidy(d["path"][-1]) in
                (n, "Tourist arrivals from " + n, "Total tourist arrivals" if n == "All countries" else None)]
        for k in kids + [r for r in rest if r not in kids]:
            walk(k, lv + 1)
    walk("All countries", 0)
    for n in node:
        if n not in levels:
            order.append(n); levels[n] = 1
    TOU_SERIES["arrivals"].update(order=order, levels=levels)
    for n, d in node.items():
        put("arrivals", d, "M", ("MV", None), n)
    daily_only = []

    for d in docs:
        if d.get("mma"):
            path, name = d.get("path") or [], tidy(d.get("name"))
            low = name.lower()
            blk = path[2] if len(path) > 2 else ""
            if blk in ("Monthly Tourist Arrivals",):
                continue
            if blk == "Daily Tourist Arrivals by Country":      # daily figures of the same arrivals series
                n = "All countries" if len(path) <= 3 else DAILY_COUNTRY.get(short(d), short(d))
                if n not in levels and n not in daily_only:
                    daily_only.append(n)
                put("arrivals", d, "D", ("MV", None), n)
                continue
            if blk == "International Flight Movements":
                item = "All flights" if "arrival flights" in low else \
                    "Scheduled flights" if "scheduled" in low else "General flights"
                put("flights", d, "M", ("MV", None), item)
            elif low == "average stay":
                put("stay", d, "M", ("MV", None), None)
            elif low == "travel receipts":
                put("receipts", d, "M", ("MV", None), None, k=1e-6)
            else:
                g = (path[3] if len(path) > 3 else name).lower()
                key = next((k for pre, k in TOU_GROUPS if g.startswith(pre) or low.startswith(pre)), None)
                if not key:
                    report["skipped"]["MMA: " + name] += 1
                    continue
                m = re.search(r"\b(of|for|from)\s+(guest houses|hotels|resorts|safari vessels)$", low)
                item = m.group(2).capitalize() if m else "All establishments"
                put(key, d, "M", ("MV", None), item, k=100 if key == "occ" else 1)
            continue
        title = re.sub(r"\s+", " ", (d.get("title") or "")).lower()
        parts = [p.strip() for p in (d.get("label") or "").split(" › ") if p.strip()]
        low = [p.lower() for p in parts]
        if not parts or re.search(r"column \d", " ".join(low)):
            report["skipped"]["tables with unreadable column headings (Column N)"] += 1
            continue
        last, l = parts[-1], low[-1]
        if "bed capacity of tourist resorts by atoll" in title:
            if "all resorts" in l:
                put("resort_beds_atoll", d, "A", ("MV", None), None)
            elif re.fullmatch(r"[a-z.]{1,4}", l) and place_of(last):
                put("resorts_atoll", d, "A", place_of(last), None)
            elif place_of(last):
                put("resort_beds_atoll", d, "A", place_of(last), None)
        elif "tourist establishments distribution by island" in title:
            if l not in ("nos.", "beds") or len(parts) < 3:
                continue
            key = "est_island" if l == "nos." else "beds_island"
            typ = parts[-2].capitalize()
            where = parts[-3]
            if where.lower() == "total atoll":
                place = ("ATL", None)
            elif where.lower() == "total":
                place = ("MV", None)
            elif "greater male" in where.lower():
                place = ("MLE", None)
            elif place_of(where) and not island_in(None, where):
                place = place_of(where)
            else:
                place = island_in(parts[-4] if len(parts) >= 4 else None, where) or place_of(where)
            if place:
                put(key, d, "A", place, typ)
            else:
                report["skipped"]["establishments by island: island name not matched"] += 1
        else:
            report["skipped"]["Yearbook tables covered by the MMA series (arrivals, beds, bed-nights)"] += 1
    for n in sorted(daily_only):        # countries the monthly figures count under "Other ...": after the tree
        order.append(n); levels[n] = 1
    TOU_SERIES["arrivals"]["about"] = ("MMA Statistics Database: monthly arrivals by region and country, and daily "
                                       "arrivals by country from January 2025. Countries the monthly figures count "
                                       "under \"Other ...\" are listed after the tree, with daily figures only.")
    return {k: dict({"about": "MMA Statistics Database." if v.get("source_id") == "mma" else
                     "As published in the Statistical Yearbook of the Maldives Bureau of Statistics."}, **v)
            for k, v in TOU_SERIES.items()}, None


# ------------------------------------------------------------------------------------------- Transport & Communication
INTL_AIRPORTS = {"velana": "Velana International", "ibrahim nasir": "Velana International",
                 "gan": "Gan International", "hanimaadhoo": "Hanimaadhoo International",
                 "maafaru": "Maafaru International"}
DOM_AIRPORT_FIX = {"ifutu": "Ifuru", "koodoo": "Kooddoo", "dhaalu": "Dhaalu (Kudahuvadhoo)", "tha": "Th"}


def airport_name(t):
    """'L.Kadhdhoo' / 'GA. Koodoo' / 'Funadhoo 4_/' -> a readable airport name"""
    t = re.sub(r"\s*\d?_/|\*", "", t).strip()
    if re.search(r"hanimaadhoo", t, re.I):
        return "Hanimaadhoo International"
    if re.search(r"maafaru", t, re.I):
        return "Maafaru International"
    m = re.match(r"^([A-Za-z]{1,3})\.\s*(.+)$", t)
    code, isl = (m.group(1), m.group(2)) if m else (None, t)
    isl = isl.strip()
    isl = DOM_AIRPORT_FIX.get(isl.lower(), isl)
    isl = isl[0].upper() + isl[1:]
    code = DOM_AIRPORT_FIX.get((code or "").lower(), code)
    code = next((c for c in ATOLL_CODES if code and c.lower() == code.lower()), {"raa": "R"}.get((code or "").lower()))
    return f"{isl} ({code})" if code else isl


MOVES = lambda a, b: ["All movements"] + [f"{f} {m}" for f in ("International", "Domestic") for m in (a, b, "direct transit")]
FLIGHT_ORDER = ["All flights"] + [x for f in ("International", "Domestic")
                                  for x in (f"{f} flights", f"{f} scheduled", f"{f} non-scheduled", f"{f} chartered")]
TRA_SERIES = {
    "air_pax": dict(name="Air passengers by airport", unit="passengers", category="Air transport", dim="Airport",
                    dim2="Movement", order2=MOVES("arrivals", "departures")),
    "air_moves": dict(name="Aircraft movements by airport", unit="flights", category="Air transport", dim="Airport",
                      dim2="Flights", order2=FLIGHT_ORDER),
    "air_cargo": dict(name="Air cargo by airport", unit="kg", category="Air transport", dim="Airport", dim2="Movement", order2=MOVES("inward", "outward")),
    "air_mail": dict(name="Air mail by airport", unit="kg", category="Air transport", dim="Airport", dim2="Movement", order2=MOVES("inward", "outward")),
    "ferry": dict(name="Ferry passengers in the Greater Malé area", unit="passengers", category="Sea transport",
                  dim="Ferry route", dim2="Departure point"),
    "vessels": dict(name="Registered vessels", unit="vessels", category="Sea transport", dim="Type of vessel"),
    "vessels_new": dict(name="Newly registered vessels", unit="vessels", category="Sea transport", dim="Type of vessel"),
    "dhonis": dict(name="Registered dhonis by length", unit="dhonis", category="Sea transport", dim="Length"),
    "vehicles": dict(name="Registered vehicles", unit="vehicles", category="Land transport", dim="Type of vehicle"),
    "vehicles_new": dict(name="Newly registered vehicles", unit="vehicles", category="Land transport",
                         dim="Type of vehicle"),
    "telecom": dict(name="Telecommunication subscriptions", unit="subscriptions", category="Communication",
                    dim="Service", **TREE([("Mobile subscriptions", 0), ("Pre-paid", 1), ("Post-paid", 1),
                                           ("Internet subscriptions", 0), ("Fixed broadband", 1),
                                           ("Mobile broadband", 1), ("Satellite broadband", 1),
                                           ("Fixed telephone lines", 0), ("Malé and Greater Malé region", 1),
                                           ("Other regions", 1), ("Pay phones", 0)])),
    "calls": dict(name="Telephone call minutes", unit="minutes", category="Communication", dim="Type of call",
                  **TREE([("Mobile calls", 0), ("International calls", 0), ("Landline national calls", 0),
                          ("Local", 1), ("Inter-zone", 1), ("Fixed to mobile", 1)])),
    "mail": dict(name="Postal mail", unit="thousand letters and articles", category="Communication", dim="Direction"),
    "broadcasters": dict(name="Licensed broadcasters", unit="stations", category="Communication", dim="Type"),
    "rebroadcasters": dict(name="Licensed rebroadcasters by atoll", unit="rebroadcasters", category="Communication"),
}
PAX_MOVE = {"arrival": "arrivals", "departure": "departures", "direct transit": "direct transit", "total": None,
            "inward": "inward", "outward": "outward", "out": "departures"}


AIRPORT_TABLE = re.compile(r"(aircraft|passenger|cargo|mail) (movements?|handled) at (gan|ibrahim nasir|velana) "
                           r"international airports? by month")


def unswap_airports(docs, report):
    """Some Yearbook editions (2009, 2012, 2019, 2021) hold the Gan and Velana (Ibrahim Nasir) monthly tables under
    each other's table numbers, so the Gan series gets Velana's millions of kilos and passengers for those years.
    Velana handles far more than Gan in every measure, so an edition whose Gan values are on average ten times Gan's
    usual size, and larger than that edition's Velana values, is swapped back."""
    totals, counts = defaultdict(float), defaultdict(int)
    for d in docs:
        m = AIRPORT_TABLE.search(re.sub(r"\s+", " ", (d.get("title") or "")).lower())
        if m:
            gan = m.group(3) == "gan"
            for p in d.get("data", []):
                totals[(m.group(1), gan, p.get("edition"))] += abs(p.get("value") or 0)
                counts[(m.group(1), gan, p.get("edition"))] += 1
    avg = {k: totals[k] / counts[k] for k in totals}
    usual = {}
    for what in {k[0] for k in avg}:
        sizes = sorted(v for k, v in avg.items() if k[0] == what and k[1])
        usual[what] = sizes[len(sizes) // 2] if sizes else 0
    swapped = {(what, ed) for (what, gan, ed), v in avg.items()
               if gan and v > 10 * usual[what] and v > avg.get((what, False, ed), 0)}
    out = []
    for d in docs:
        title = re.sub(r"\s+", " ", (d.get("title") or ""))
        m = AIRPORT_TABLE.search(title.lower())
        if not m or not any((m.group(1), p.get("edition")) in swapped for p in d.get("data", [])):
            out.append(d)
            continue
        keep = [p for p in d["data"] if (m.group(1), p.get("edition")) not in swapped]
        move = [p for p in d["data"] if (m.group(1), p.get("edition")) in swapped]
        other = "Ibrahim Nasir" if m.group(3) == "gan" else "Gan"
        out.append(dict(d, data=keep))
        out.append(dict(d, data=move, title=re.sub(r"(?i)\b(gan|ibrahim nasir|velana) international", other +
                                                   " International", title)))
        report["fixed"]["airport table values moved between Gan and Velana (tables swapped in some editions)"] += len(move)
    return out


def transport(docs, put0, report):
    docs = unswap_airports(docs, report)
    def put(key, d, kind, place, item, item2=None, k=1):
        put0(key, dict(d, data=[dict(p, value=p["value"] * k) for p in d.get("data", []) if p.get("value") is not None]),
             kind, place, item, item2)

    calls = []
    lost = defaultdict(list)                          # monthly tables whose month labels were lost
    pairs = defaultdict(list)                         # registered / newly registered rows without labels
    for d in docs:
        title = re.sub(r"\s+", " ", (d.get("title") or "")).lower()
        parts = [p.strip() for p in (d.get("label") or "").split(" › ") if p.strip()]
        parts = [p for p in parts if not re.search(r"(?i)(table\s*[:]?\s*[\d.]+|^month$|^type of vehicles$|"
                                                   r"^type of vessels$|^airline$|^detail$|^\(' 000 mins\)$)", p)
                 and not (len(p) > 25 and (p.lower() in title or title.endswith(p.lower()[-30:])))]
        low = [p.lower() for p in parts]
        if not parts:
            report["skipped"]["tables read as a single cell"] += 1
            continue
        if re.search(r"column \d", " ".join(low)):
            report["skipped"]["tables with unreadable column headings (Column N)"] += 1
            continue
        last, l = parts[-1], low[-1]
        m = re.search(r"(aircraft|passenger|cargo|mail) (movements?|handled) at (.+?) airports? by month", title)
        if m:
            key = {"aircraft": "air_moves", "passenger": "air_pax", "cargo": "air_cargo", "mail": "air_mail"}[m.group(1)]
            where = m.group(3)
            month = next((MONTHS.get(p[:3]) for p in low if MONTHS.get(p[:3]) and len(p) <= 9 and p[:3] != "mar" or
                          p in ("march", "mar")), None)
            month = next((MONTHS.get(p[:3]) for p in low if p[:3] in MONTHS and re.fullmatch(r"[a-z]+", p) and
                          (len(p) == 3 or p.startswith(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep",
                                                        "oct", "nov", "dec")))), None)
            annual = any(p == "total" for p in low[:1]) and len(parts) > 1
            rest = [p for p in parts if not (p.lower()[:3] in MONTHS and re.fullmatch(r"[A-Za-z]+", p)) and
                    not (p.lower() == "total" and p is parts[0] and len(parts) > 1)]
            rlow = [p.lower() for p in rest]
            if where.startswith("domestic"):
                ap = next((p for p in rest if p.lower() not in ("out", "in", "total")), None)
                if not ap:
                    continue
                airport = airport_name(ap)
                flights = "Domestic"
                move = "departures" if "out" in rlow else "arrivals"
            else:
                airport = next((v for k2, v in INTL_AIRPORTS.items() if k2 in where), where.title())
                flights = "International" if "international flights" in rlow else \
                    "Domestic" if "domestic flights" in rlow else None
                move = rlow[-1] if rlow else "total"
            if key == "air_moves":
                typ = {"scheduled": "scheduled", "non-scheduled": "non-scheduled", "chartered": "chartered"}.get(move)
                item2 = "All flights" if move == "grand total" or not flights else \
                    f"{flights} flights" if not typ else f"{flights} {typ}"
            else:
                mv = PAX_MOVE.get(move, move)
                if key in ("air_cargo", "air_mail") and mv in ("arrivals", "departures"):
                    mv = "inward" if mv == "arrivals" else "outward"
                item2 = "All movements" if not mv and not flights else \
                    f"All {flights.lower()} flights" if not mv else (f"{flights} {mv}" if flights else mv.capitalize())
            if month:
                put(key, d, ("month", month), None, airport, item2)
            elif annual:
                put(key, d, "A", None, airport, item2)
            else:
                lost[(key, title, airport, item2)].append(d)
        elif "monthly passanger movement by mode of transport" in title:
            if len(parts) == 4 and "ferry" in low[1]:
                route = parts[2].replace("Villigili", "Villimalé").replace("Hulhumale'", "Hulhumalé")
                frm = {"male'": "Malé", "villigili": "Villimalé", "hulhumale": "Hulhumalé"}.get(l, last)
                mo = MONTHS.get(low[0][:3])
                if mo:
                    put("ferry", d, ("month", mo), None, route, frm)
                elif low[0] == "total":
                    put("ferry", d, "A", None, route, frm)
        elif "registered and newly registered" in title:
            what = "vessels" if "vessel" in title else "vehicles"
            if l in ("registered", "newly registered"):
                put(what if l == "registered" else what + "_new", d, "A", ("MV", None), "All types")
            else:
                report["skipped"]["registered / newly registered by type (the two columns cannot be told apart)"] += 1
        elif "selected vehicles according to registration" in title:
            if "2018" not in title:
                put("vehicles", d, "A", ("MV", None), "Other" if l == "other vehicles" else clean(last))
            elif l in ("male'", "addu", "hulhumale'"):
                place = {"male'": ("MLE", None), "addu": ("S", None), "hulhumale'": ("MLE", "Hulhumaale")}[l]
                put("vehicles", d, "A", place, "All types")
        elif "vessels according to registration by locality" in title:
            if "2018" in title:                       # its 2016-2018 columns hold far smaller counts (not the stock)
                report["skipped"]["vessels by type, 2018 table (2016-2018 not comparable with the stock)"] += 1
                continue
            put("vessels", d, "A", ("MV", None), clean(last).replace("Yatch", "Yacht").replace("Bokkura", "Bokkuraa")
                .replace("Bokkuraaa", "Bokkuraa").replace("Tug", "Tug boat").replace("Tug boat boat", "Tug boat"))
        elif "registered dhonis by size" in title:
            p0 = place_of(parts[0])
            if p0 and len(parts) >= 2:
                put("dhonis", d, "A", p0, "All lengths" if l == "total" else
                    l.replace("below 46", "Under 46 ft").replace("85+", "85 ft and over") + ("" if l in ("below 46", "85+")
                                                                                          else " ft"))
        elif title.startswith("telecommunication services") and "2010 - 2025" in title:
            name = re.sub(r"\d$", "", re.sub(r"\s*\d+$", "", last)).strip()
            mp = {"mobile subscriptions": "Mobile subscriptions", "pre-paid": "Pre-paid", "post paid": "Post-paid",
                  "internet subscriptions": "Internet subscriptions", "fixed broadband": "Fixed broadband",
                  "mobile broadband": "Mobile broadband", "satellite broadband": "Satellite broadband",
                  "fixed telephone lines": "Fixed telephone lines", "male' & greater male' region":
                      "Malé and Greater Malé region", "other regions": "Other regions",
                  "pay phones (excluding private pay phones)": "Pay phones"}
            if name.lower() in mp:
                put("telecom", d, "A", ("MV", None), mp[name.lower()])
            else:
                report["skipped"]["telecom rates per person and empty rows"] += 1
        elif "international and national communication" in title:
            mp = [("fixed-->mobile", "Fixed to mobile"), ("inter", "Inter-zone"), ("local", "Local"),
                  ("mobile call", "Mobile calls"), ("call minutes", "International calls"),
                  ("telephone calls", "International calls"), ("total", "Landline national calls")]
            if "sms" in " ".join(low):
                continue
            it = next((n for k2, n in mp if k2 in l), None)
            if it:
                calls.append((d, it))
        elif "incoming and outgoing mail" in title:
            if l in ("incoming", "outgoing") and any("letter" in p for p in low):
                put("mail", d, "A", ("MV", None), last.capitalize())
        elif "number of licensed broadcasters" in title:
            put("broadcasters", d, "A", ("MV", None), "Radio stations" if "radio" in l else "TV stations")
        elif "licensed rebroadcasters" in title:
            p0 = ("MV", None) if l == "republic" else place_of(last) if l != "nationwide" else None
            if p0:
                put("rebroadcasters", d, "A", p0, None)
        else:
            report["skipped"]["other tables (airline detail, vessel hull types, older telecom tables)"] += 1
    # call minutes: the tables give thousands of minutes up to 2014 and minutes from 2015, in the same column. Each
    # row's values jump by several hundred times where the unit changes; the years before that jump are in thousands.
    for d, it in calls:
        pts = sorted((p for p in d["data"] if p.get("value") is not None), key=lambda p: str(p["period"]))
        cut = None
        for a, b in zip(pts, pts[1:]):
            if a["value"] > 0 and b["value"] / a["value"] > 100 and (cut is None or b["value"] / a["value"] > cut[1]):
                cut = (b["period"], b["value"] / a["value"])
        put0("calls", dict(d, data=[dict(p, value=p["value"] * (1000 if cut and str(p["period"]) < str(cut[0]) else 1))
                                    for p in pts]), "A", ("MV", None), it)
    # month labels lost: keep the row that is the sum of the other twelve (the year total)
    for (key, title, airport, item2), g in lost.items():
        tot = None
        if len(g) == 13:
            for cand in g:
                others = [x for x in g if x is not cand]
                ok = n = 0
                for p in cand.get("data", []):
                    vals = [next((q["value"] for q in x["data"] if q["period"] == p["period"]), None) for x in others]
                    if p.get("value") is not None and all(v is not None for v in vals):
                        n += 1
                        ok += abs(sum(vals) - p["value"]) <= max(1, 0.01 * abs(p["value"]))
                if n and ok >= 0.8 * n:
                    tot = cand
                    break
        if tot:
            put(key, tot, "A", None, airport, item2)
            report["skipped"]["airport monthly rows whose month labels were lost (year total kept)"] += len(g) - 1
        else:
            report["skipped"]["airport rows without a month or total that could be identified"] += len(g)
    # registered and newly registered rows of one type: the larger is the registered stock
    for (what, title, ed, name), g in pairs.items():
        if len(g) != 2:
            report["skipped"]["registered / newly registered rows that could not be paired"] += len(g)
            continue
        mean = lambda d: sum(p["value"] for p in d["data"] if p.get("value") is not None) / max(1, len(d["data"]))
        big, small = sorted(g, key=mean, reverse=True)
        it = "All types" if name.lower() == "total" else clean(name)
        put(what, big, "A", ("MV", None), it)
        put(what + "_new", small, "A", ("MV", None), it)
    return {k: dict({"about": "As published in the Statistical Yearbook of the Maldives Bureau of Statistics."}, **v)
            for k, v in TRA_SERIES.items()}, None


# ------------------------------------------------------------------------------------------- Electricity & Water
WATER_AREAS = {"male'": ("MLE", None), "hulhumale'": ("MLE", "Hulhumaale"), "vilimale'": ("MLE", "Vilimaale"),
               "villingili": ("MLE", "Vilimaale")}
USERS = [("Residential", 1), ("Commercial", 1), ("Institution", 1), ("Tap bays", 1)]
ELW_SERIES = {
    "elec_use": dict(name="Electricity consumption in Malé by type of user", unit="MWh", category="Electricity",
                     dim="Type of user", **TREE([("All users", 0), ("Residential", 1), ("Manufacturing and commercial", 1),
                                                 ("Government buildings", 1), ("Public places and schools", 1),
                                                 ("Others", 1)])),
    "elec_band": dict(name="Electricity consumption in Malé by tariff", unit="kWh", category="Electricity",
                      dim="Tariff", dim2="Units per month"),
    "elec_value": dict(name="Electricity sales in Malé by tariff", unit="MVR", category="Electricity",
                       dim="Tariff", dim2="Units per month"),
    "elec_prod": dict(name="Electricity production by island (public sector)", unit="MWh", category="Electricity",
                      year_value="total"),
    "fuel": dict(name="Fuel used for electricity generation by island (public sector)", unit="thousand litres",
                 category="Electricity", year_value="total"),
    "water_dist": dict(name="Water distributed", unit="thousand tonnes", category="Water supply", year_value="total"),
    "water_billed": dict(name="Billed water consumption", unit="thousand tonnes", category="Water supply",
                         dim="Type of user", **TREE([("All users", 0)] + USERS)),
    "water_cust": dict(name="Water customers", unit="customers", category="Water supply", dim="Type of user",
                       **TREE([("All users", 0)] + USERS)),
    "emerg_islands": dict(name="Islands supplied with emergency water", unit="islands", category="Emergency water"),
    "emerg_tons": dict(name="Emergency water supplied", unit="tonnes", category="Emergency water"),
    "emerg_cost": dict(name="Cost of emergency water supply", unit="MVR", category="Emergency water", dim="Cost",
                       **TREE([("Total cost", 0), ("Cost of water", 1), ("Cost of transport", 1)])),
    "emerg_unit": dict(name="Average cost of emergency water", unit="MVR per tonne", category="Emergency water"),
    "mineral_qty": dict(name="Imports of mineral water (quantity)", unit="litres", category="Bottled water imports",
                        dim="Country of consignment"),
    "mineral_cif": dict(name="Imports of mineral water (value)", unit="MVR", category="Bottled water imports",
                        dim="Country of consignment"),
}


def electricity_water(docs, put0, report):
    canon = {}

    def put(key, d, kind, place, item, item2=None, k=1):
        fix = lambda it: None if it is None else canon.setdefault((key, re.sub(r"[^a-z0-9+]", "", it.lower())), it)
        put0(key, dict(d, data=[dict(p, value=p["value"] * k) for p in d.get("data", []) if p.get("value") is not None]),
             kind, place, fix(item), fix(item2))

    prod, fuel = [], []
    for d in docs:
        title = re.sub(r"\s+", " ", (d.get("title") or "")).lower()
        parts = [p.strip() for p in (d.get("label") or "").split(" › ") if p.strip()]
        parts = [p for p in parts if not re.search(r"(?i)^table\s*[:]?\s*[\d.]+|^(type of )?consignment$|"
                                                   r"^country of consignment$|^of consignment$", p)
                 and not (len(p) > 25 and p.lower() in title)]
        low = [p.lower() for p in parts]
        if not parts:
            report["skipped"]["tables read as a single cell"] += 1
            continue
        if re.search(r"column \d", " ".join(low)) or any("% share" in p or "% change" in p or "percentage share" in p
                                                        for p in low):
            report["skipped"]["percentage rows and Column N tables"] += 1
            continue
        last, l = parts[-1], low[-1]
        area = next((v for k2, v in WATER_AREAS.items() if f" in {k2}" in title), None)
        user = lambda t: next((n for n, _ in USERS if t.lower().startswith(n.lower()[:5])), None)
        if title.startswith("water distribution"):
            if l == "monthly" or d.get("frequency") == "Monthly":
                put("water_dist", d, "M", area, None)
            elif l == "total":
                put("water_dist", d, "A", area, None)
        elif title.startswith("billed water consumption"):
            if l.startswith("total"):
                put("water_billed", d, "A", area, "All users")
            elif user(last):
                put("water_billed", d, "A", area, user(last))
        elif title.startswith("number of customers using water"):
            if l.startswith("total"):
                put("water_cust", d, "A", area, "All users")
            elif user(last):
                put("water_cust", d, "A", area, user(last))
        elif title.startswith("electricity utilization in male'"):
            if "total" in l:
                put("elec_use", d, "A", ("MLE", None), "All users")
            elif l in ("kwh",):
                report["skipped"]["electricity utilization: unlabelled kWh row"] += 1
            else:
                n = {"residential": "Residential", "manufacturing and commercial": "Manufacturing and commercial",
                     "government buildings": "Government buildings", "public places and schools": "Public places and schools",
                     "public places and schools1_/": "Public places and schools", "others": "Others"}.get(l)
                if n and not any("commercial" == p for p in low[:-1]):
                    put("elec_use", d, "A", ("MLE", None), n)
                else:
                    report["skipped"]["electricity utilization: older split headings"] += 1
        elif title.startswith("electricity consumption in male'"):
            if len(parts) >= 3 and ("total (kwh)" in l or l.startswith("value")):
                tariff, band = parts[0].strip(), parts[1].strip()
                band = "All bands" if band.lower() == "all bands" else re.sub(r"\s*-\s*", "-", band).replace(" units", "")
                key = "elec_band" if "kwh" in l else "elec_value"
                put(key, d, "A", ("MLE", None), tariff.capitalize() if tariff.isupper() else tariff, band)
        elif title.startswith("monthly electricity production by public sector") or \
                title.startswith("monthly consumption of fuel for electricity generation"):
            isl = next((p for p in parts if island_place(p.replace("'", ""))), None)
            place = island_place(isl.replace("'", "")) if isl else None
            if not place:
                report["skipped"]["production / fuel rows without a recognised island (incl. totals)"] += 1
                continue
            mo = MONTHS.get(l[:3]) if l != "total" else None
            kind = ("month", mo) if mo else "A" if l == "total" else None
            if not kind:
                continue
            (prod if "production" in title else fuel).append((d, kind, place))
        elif title.startswith("supply of water on emergency"):
            mp = {"number of islands": "emerg_islands", "number of tons supplied": "emerg_tons",
                  "expenses on average for ton (mvr)": "emerg_unit"}
            if l in mp:
                put(mp[l], d, "A", ("MV", None), None)
            elif "cost" in l:
                put("emerg_cost", d, "A", ("MV", None), "Total cost" if "total" in l else
                    "Cost of water" if "water" in l else "Cost of transport")
        elif title.startswith("imports of mineral water"):
            q = "quan" in l
            if "by country" in title and len(parts) >= 2:
                c = parts[-2]
                c = "All countries" if c.lower() == "total" else c.title() if c.isupper() else c
                put("mineral_qty" if q else "mineral_cif", d, "A", None, c)
            elif "by country" not in title:
                put("mineral_qty" if q else "mineral_cif", d, "A", None, "All countries")
        else:
            report["skipped"]["other tables (lubrication oil, emergency water by atoll, electricity rates)"] += 1
    # production and fuel: from the 2024 figures (2025 edition) the Yearbook gives kWh and litres instead of
    # thousands; those are divided by 1000. Values far below the island's usual level are lubrication oil.
    for key, rows in (("elec_prod", prod), ("fuel", fuel)):
        conv = lambda p: p["value"] / 1000 if (p.get("edition") or 0) >= 2025 and str(p["period"]) >= "2024" else p["value"]
        ref = defaultdict(list)
        for d, kind, place in rows:
            ref[(place, kind == "A")] += [conv(p) for p in d["data"] if p.get("value")]
        med = {k2: sorted(v)[len(v) // 2] for k2, v in ref.items() if v}
        for d, kind, place in rows:
            m = med.get((place, kind == "A"), 0)
            keep = [dict(p, value=conv(p)) for p in d["data"] if p.get("value") is not None and
                    not (m and 0 < conv(p) < m / 100)]
            report["stray_values_dropped"] = report.get("stray_values_dropped", 0) + \
                sum(1 for p in d["data"] if p.get("value") is not None) - len(keep)
            put0(key, dict(d, data=keep), kind, place, None, None)
    return {k: dict({"about": "As published in the Statistical Yearbook of the Maldives Bureau of Statistics."}, **v)
            for k, v in ELW_SERIES.items()}, None


# ------------------------------------------------------------------------------------------- Money & Banking
MON_MMA = dict(source_id="mma", via="MMA Statistics Database")
MON_BLOCKS = [   # (MMA block, series key, name, category, year value)
    ("Depository Corporations Survey", "dcs", "Depository corporations survey (money supply)", "Monetary surveys", "end"),
    ("Central Bank Survey", "cbs", "Central bank survey (monetary base)", "Monetary surveys", "end"),
    ("Other Depository Corporation Survey", "odcs", "Other depository corporations survey", "Monetary surveys", "end"),
    ("Other Financial Corporations Survey", "ofcs", "Other financial corporations survey", "Monetary surveys", "end"),
    ("Financial Corporations Survey", "fcs", "Financial corporations survey", "Monetary surveys", "end"),
    ("Assets and Liabilities of Maldives Monetary Authority", "bs_mma", "Assets and liabilities of the MMA",
     "Balance sheets", "end"),
    ("Assets And Liabilities of Other Depository Corporations", "bs_odc",
     "Assets and liabilities of other depository corporations (banks)", "Balance sheets", "end"),
    ("Assets And Liabilities of Other Financial Corporations", "bs_ofc",
     "Assets and liabilities of other financial corporations", "Balance sheets", "end"),
    ("Assets And Liabilities of Insurance Corporations", "bs_ins", "Assets and liabilities of insurance corporations",
     "Insurance", "end"),
    ("Financial position of insurance corporations", "ins_pos", "Financial position of insurance corporations",
     "Insurance", "end"),
    ("Income statement of insurance corporations", "ins_inc", "Income statement of insurance corporations",
     "Insurance", "total"),
    ("Financial Access Survey", "fas", "Financial access", "Financial access", None),
    ("Financial Soundness Indicators (FSIs)", "fsi", "Financial soundness indicators", "Financial soundness", "end"),
]
LENDERS = {"By Other Depository Corporations": ("loans_odc", "Loans and advances by banks (other depository corporations)"),
           "By Other Depository Corporations and Other Financial Intermediaries":
               ("loans_all", "Loans and advances by banks and other financial intermediaries"),
           "By Other Financial Intermediaries": ("loans_ofi", "Loans and advances by other financial intermediaries")}
RATE_OF = [(r"^min\. nc$", "Lowest, local currency"), (r"^max\. nc$", "Highest, local currency"),
           (r"^min\. fc$", "Lowest, foreign currency"), (r"^max\. fc$", "Highest, foreign currency"),
           (r"local currency", "Average, local currency"), (r"foreign currency", "Average, foreign currency")]
RATE_ORDER = ["Average, local currency", "Lowest, local currency", "Highest, local currency",
              "Average, foreign currency", "Lowest, foreign currency", "Highest, foreign currency"]


def mma_tree(docs, strip=None):
    """MMA series of one block -> {doc id: (item, level)}, order: the block's tree in the MMA's order, with an
    item named after its parent where the same name occurs twice"""
    node = {}
    for d in docs:
        cut = (lambda t: re.sub(strip, "", t, flags=re.I).strip()) if strip else (lambda t: t)
        path = [cut(tidy(x)) for x in (d.get("path") or [])[2:]]
        name = cut(tidy(d.get("name")))
        node[tuple(x.lower() for x in path) + (name.lower(),)] = (d, name)
    kids = defaultdict(list)
    for k in sorted(node, key=lambda k: int(node[k][0].get("id") or 0)):
        par = k[:-1]
        while par and par not in node:            # a parent the MMA does not publish: attach to the nearest one
            par = par[:-1]
        kids[par].append(k)
    for par, ks in kids.items():                  # the MMA's order: the parent's composition
        if par in node:
            pos = {n: i for i, n in enumerate(composition_names(node[par][0]))}
            ks.sort(key=lambda k: pos.get(node[k][1], 999))
    seen = defaultdict(int)
    for k in node:
        seen[node[k][1].lower()] += 1
    out, order, levels = {}, [], {}

    def walk(par, lv):
        for k in kids.get(par, []):
            d, name = node[k]
            pname = lambda kk: node[kk][1] if kk in node else kk[-1]
            item = name if seen[name.lower()] == 1 or len(k) == 1 else f"{name} ({pname(k[:-1])})"
            if item in levels and len(k) > 2:                  # same name under same-named parents: add the grandparent
                item = f"{name} ({pname(k[:-1])}, {pname(k[:-2])})"
            n = 2
            while item in levels:
                item, n = f"{name} ({pname(k[:-1])} {n})", n + 1
            out[id(d)] = item
            order.append(item); levels[item] = lv
            walk(k, lv + 1)
    walk((), 0)
    return out, order, levels


def money_banking(docs, put0, report):
    defs = {}
    mma = [d for d in docs if d.get("mma")]
    for d in docs:
        if not d.get("mma"):
            report["skipped"]["Yearbook tables (copies of the MMA series)"] += 1

    def scale(d):
        u = (d.get("unit") or "").lower()
        k = 1e-6 if u == "rufiyaa" else 100 if u == "percent" else 1
        return dict(d, data=[dict(p, value=p["value"] * k) for p in d.get("data", []) if p.get("value") is not None])

    def unit_of(d):
        u = (d.get("unit") or "").lower()
        return {"rufiyaa": "MVR million", "percent": "%", "units": "number", "us dollar": "USD"}.get(u, d.get("unit"))

    kind_of = lambda d: d.get("frequency") or "M"
    by_block = defaultdict(list)
    for d in mma:
        by_block[(d.get("path") or ["", ""])[1]].append(d)
    # surveys, balance sheets, insurance statements, financial access, soundness indicators: the MMA's own trees
    for blk, key, name, cat, yv in MON_BLOCKS:
        L = by_block.pop(blk, [])
        units = defaultdict(list)
        for d in L:
            units[(unit_of(d), kind_of(d))].append(d)
        main = max(units, key=lambda u: len(units[u])) if units else None
        for (u, f), Lu in units.items():
            k2 = key if (u, f) == main else f"{key}_{re.sub(r'[^a-z]', '', u.lower())}_{f}"
            items, order, levels = mma_tree(Lu, strip=r"\s+of insurance (corporations?|companies)$")
            nm = name if (u, f) == main else tidy(Lu[0].get("name")) if len(Lu) == 1 else \
                f"{name} ({u})" if u != main[0] else f"{name} ({ {'Q': 'quarterly', 'M': 'monthly', 'A': 'annual'}[f] })"
            defs[k2] = dict(name=nm, unit=u, category=cat, dim="Item",
                            order=order, levels=levels, **MON_MMA, **({"year_value": yv} if yv else {}))
            for d in Lu:
                put0(k2, scale(d), kind_of(d), ("MV", None), items[id(d)])
    # loans and advances: economic activity, by lender; the borrower (or currency) as the second breakdown
    for d in by_block.pop("Loans and Advances", []):
        path = [tidy(x) for x in d.get("path") or []]
        lender, who = path[2], path[3].lower()
        if lender not in LENDERS:
            continue
        key, name = LENDERS[lender]
        borrower = ("Local currency loans" if "national currency" in who else
                    "Foreign currency loans" if "foreign currency" in who else
                    "All borrowers" if "public" in who and "private" in who else
                    "Private sector" if "private" in who else "Public non-financial corporations")
        if key not in defs:
            sub = [x for x in by_block_loans(mma, lender, path[3])]
            items, order, levels = mma_tree(sub)
            defs[key] = dict(name=name, unit="MVR million", category="Loans and advances", dim="Economic activity",
                             dim2="Borrower", order=order, levels=levels, year_value="end", **MON_MMA,
                             order2=["All borrowers", "Private sector", "Public non-financial corporations",
                                     "Local currency loans", "Foreign currency loans"])
            defs[key]["_items"] = {}
        sub_items = defs[key].setdefault("_cache", {})
        if path[3] not in sub_items:
            sub_items[path[3]] = mma_tree(by_block_loans(mma, lender, path[3]))[0]
        put0(key, scale(d), kind_of(d), ("MV", None), sub_items[path[3]].get(id(d)), borrower)
    for k in list(defs):
        defs[k].pop("_items", None); defs[k].pop("_cache", None)
    # interest rates
    for d in by_block.pop("Interest Rates", []):
        path, name = [tidy(x) for x in d.get("path") or []], tidy(d.get("name"))
        low = name.lower()
        if path[2] == "Other Depository Corporations":
            rate = next((r for pat, r in RATE_OF if re.search(pat, low)), None)
            if not rate:
                continue
            if path[3] == "Loans and Advances":
                put0("lend_rates", scale(d), "M", ("MV", None), path[4], rate)
            else:
                put0("dep_rates", scale(d), "M", ("MV", None),
                     re.sub(r"\s+", " ", path[-1]).replace("Year", "years").replace("1 to 2 years", "1 to 2 years")
                     .replace("Deposits up to", "deposits, up to").replace("Time Deposits ", "Time deposits, ")
                     .replace("Transferable Deposits", "Transferable deposits").replace("Savings Deposits",
                                                                                         "Savings deposits"), rate)
        elif path[2] == "Other Rates":
            m = re.search(r"(\d+) (month|year)", low)
            put0("tbill", scale(d), "M", ("MV", None),
                 f"{m.group(1)} {m.group(2)}{'s' if m.group(1) != '1' else ''}" if m else name)
        elif path[2] == "Share Prices":
            put0("msx", d, "M", ("MV", None), "Period average" if "average" in low else "End of month")
    defs["dep_rates"] = dict(name="Deposit interest rates of banks", unit="%", category="Interest rates",
                             dim="Type of deposit", dim2="Rate", order2=RATE_ORDER, year_value="average", **MON_MMA)
    defs["lend_rates"] = dict(name="Lending interest rates of banks", unit="%", category="Interest rates",
                              dim="Borrower", dim2="Rate", order2=RATE_ORDER, year_value="average", **MON_MMA)
    defs["tbill"] = dict(name="Treasury bill interest rates", unit="%", category="Interest rates", dim="Maturity",
                         year_value="average", **MON_MMA)
    defs["msx"] = dict(name="Maldives Stock Exchange index", unit="index", category="Interest rates", dim="Measure",
                       year_value="average", **MON_MMA)
    # monetary policy rates
    for d in by_block.pop("Monetary Policy Rates", []):
        put0("policy", scale(d), "M", ("MV", None), tidy(d.get("name")))
    defs["policy"] = dict(name="Monetary policy rates", unit="%", category="Interest rates", dim="Rate",
                          year_value="end", **MON_MMA)
    # insurance: key indicators for all classes and by class
    cls_of = lambda t: re.sub(r"^key indicators of\s+|\s+insurance$", "", t, flags=re.I).strip().capitalize()
    for d in by_block.pop("Key indicators of insurance corporations", []) + \
            by_block.pop("Key indicators of insurance corporations by class", []):
        path, name = [tidy(x) for x in d.get("path") or []], tidy(d.get("name"))
        cls = cls_of(path[2]) if path[1].endswith("by class") and len(path) > 2 else "All classes"
        ind = re.sub(r"\s+(of|for)\s+(insurance corporations?|[a-z ,/&-]+ insurance)$", "", name, flags=re.I).strip()
        ind = ind[:1].upper() + ind[1:].lower()
        u = unit_of(d)
        if d.get("frequency") == "A":
            key = "ins_pen" if u == "%" else "ins_den"
            put0(key, scale(d), "A", ("MV", None), None)
            continue
        put0("ins_mvr" if u == "MVR million" else "ins_ratio", scale(d), kind_of(d), ("MV", None), cls, ind)
    defs["ins_mvr"] = dict(name="Insurance premiums, claims and results by class", unit="MVR million",
                           category="Insurance", dim="Class of insurance", dim2="Indicator", year_value="total", **MON_MMA)
    defs["ins_ratio"] = dict(name="Insurance ratios by class", unit="%", category="Insurance", dim="Class of insurance",
                             dim2="Indicator", year_value="average", **MON_MMA)
    defs["ins_pen"] = dict(name="Insurance penetration (premiums as % of GDP)", unit="%", category="Insurance", **MON_MMA)
    defs["ins_den"] = dict(name="Insurance density (premium per person)", unit="USD", category="Insurance", **MON_MMA)
    fsi_underlying(by_block.pop("Financial Soundness Indicators (FSIs) underlying series", []), defs, put0, scale,
                   unit_of, kind_of)
    for blk, L in by_block.items():
        report["skipped"]["MMA: " + blk] += len(L)
    for k, v in defs.items():
        v.setdefault("about", "MMA Statistics Database.")
    return defs, None


FSI_PARTS = [   # (sector, statement, series key, name, year value)
    ("Deposit Takers", "Balance Sheet", "fsi_dt_bs", "Balance sheet of deposit takers (FSI data)", "end"),
    ("Deposit Takers", "Income and Expense Statement", "fsi_dt_inc", "Income and expenses of deposit takers (FSI data)",
     "end"),
    ("Deposit Takers", "Memorandum Series", "fsi_dt_memo", "Memorandum items of deposit takers (FSI data)", "end"),
    ("Other Financial Corporations - Insurance Corporations", "Balance Sheet", "fsi_ins_bs",
     "Balance sheet of insurance corporations (FSI data)", "end"),
    ("Other Financial Corporations - Insurance Corporations", "Income and Expense Statement", "fsi_ins_inc",
     "Income and expenses of insurance corporations (FSI data)", "end"),
    ("Other Financial Corporations - Insurance Corporations", "Memorandum Series", "fsi_ins_memo",
     "Memorandum items of insurance corporations (FSI data)", "end"),
]
FSI_ABOUT = ("The figures the MMA compiles its financial soundness indicators from, on the IMF's FSI basis, so they "
             "differ from the balance sheets in the monetary statistics. MMA Statistics Database.")


def fsi_underlying(docs, defs, put0, scale, unit_of, kind_of):
    """The MMA's 'FSIs underlying series': one series per statement, the MMA's tree as the breakdown. A name used
    twice in a statement (deposits and loans on both sides of the balance sheet, resident and nonresident under
    both interbank items) is named after its parent, or after the liabilities side."""
    groups = defaultdict(list)
    for d in docs:
        path = [tidy(x) for x in d.get("path") or []]
        part = next((p for p in FSI_PARTS if path[2:4] == [p[0], p[1]]), None)
        groups[part[2] if part else "fsi_other"].append(d)
    other_names = {"total financial system assets": ("fsi_sys", "Financial system assets by sector", "end"),
                   "household debt": ("fsi_hh", "Household debt", "end"),
                   "herfindahl": ("fsi_hhi", "Asset concentration of deposit takers (Herfindahl index)", "average")}
    for key, L in groups.items():
        L.sort(key=lambda d: int(d.get("id") or 0))
        if key == "fsi_other":
            for d in L:
                path, name = [tidy(x) for x in d.get("path") or []], tidy(d.get("name"))
                hit = next(v for k, v in other_names.items() if k in " ".join(path[3:] + [name]).lower())
                k2, nm, yv = hit
                item = None if k2 != "fsi_sys" else ("All sectors" if name.lower() == "total financial system assets"
                                                     else name.replace("(OFIs)", "").strip().capitalize())
                lv = max(0, len(path) - 4) + (0 if item in (None, "All sectors") else 1)
                spec = defs.setdefault(k2, dict(name=nm, unit=unit_of(d), category="Financial soundness",
                                                year_value=yv, about=FSI_ABOUT, **MON_MMA,
                                                **({"dim": "Sector", "order": [], "levels": {}} if item else {})))
                if item:
                    spec["order"].append(item); spec["levels"][item] = lv
                put0(k2, scale(d), kind_of(d), ("MV", None), item)
            continue
        part = next(p for p in FSI_PARTS if p[2] == key)
        names = defaultdict(int)
        for d in L:
            names[tidy(d.get("name")).lower()] += 1
        by_unit = defaultdict(list)
        liab = False
        for d in L:
            path, name = [tidy(x) for x in d.get("path") or []], tidy(d.get("name")).strip()
            name = name[:1] + name[1:].lower()
            if name.lower() == "liabilities":
                liab = True
            item = name
            if names[name.lower()] > 1:
                item = f"{name} ({path[-1].lower()})" if len(path) > 4 else \
                    f"{name} (liabilities)" if liab else name
            by_unit[unit_of(d)].append((d, item, len(path) - 4))
        main = max(by_unit, key=lambda u: len(by_unit[u]))
        for u, rows in by_unit.items():
            k2 = key if u == main else f"{key}_{re.sub(r'[^a-z]', '', u.lower())}"
            nm = part[3] if u == main else part[3].replace("Memorandum items", "Reference interest rates")
            defs[k2] = dict(name=nm, unit=u if u != "Basis points" else "basis points", category="Financial soundness",
                            dim="Item", order=[i for _, i, _ in rows], levels={i: lv for _, i, lv in rows},
                            year_value=part[4], **MON_MMA,
                            about=FSI_ABOUT + (" Income and expenses are cumulative from the start of the year, so "
                                               "December gives the year." if "inc" in key else ""))
            for d, item, _ in rows:
                put0(k2, scale(d), kind_of(d), ("MV", None), item)


def by_block_loans(mma, lender, who):
    return [d for d in mma if len(d.get("path") or []) > 3 and d["path"][1] == "Loans and Advances" and
            tidy(d["path"][2]) == lender and tidy(d["path"][3]) == who]


# ------------------------------------------------------------------------------------------- Pension & Social Protection
SCHEMES = [("All schemes", 0), ("Basic pension", 1), ("Retirement pension", 1), ("Senior citizen allowance", 1),
           ("Other pension", 1)]
SP_SCHEMES = [("All schemes", 0), ("Aasandha", 1), ("Disability allowance", 1), ("Single parent allowance", 1),
              ("Foster parent allowance", 1), ("Emergency medical welfare", 1), ("Food subsidy", 1)]
PEN_SERIES = {
    "pen_ben": dict(name="Pension beneficiaries by scheme", unit="persons", category="Pensions", dim="Scheme",
                    dim2="Sex", **TREE(SCHEMES)),
    "pen_age": dict(name="Pension beneficiaries by age", unit="persons", category="Pensions", dim="Scheme",
                    dim2="Age group", **TREE(SCHEMES), year_value="end"),
    "pen_paid": dict(name="Pension paid out by scheme", unit="MVR", category="Pensions", dim="Scheme", dim2="Sex",
                     **TREE(SCHEMES), year_value="total"),
    "rps_contrib": dict(name="Contributions to the retirement pension scheme", unit="MVR",
                        category="Retirement pension scheme", dim="Sector",
                        **TREE([("All sectors", 0), ("Public sector", 1), ("Private sector", 1)])),
    "rps_contrib_ind": dict(name="Contributions to the retirement pension scheme by industry", unit="MVR",
                            category="Retirement pension scheme", dim="Industry", year_value="total"),
    "rps_members": dict(name="Members contributing to the retirement pension scheme", unit="persons",
                        category="Retirement pension scheme", dim="Sector", dim2="Sex",
                        **TREE([("All sectors", 0), ("Public sector", 1), ("Private sector", 1)])),
    "rps_employers": dict(name="Employers contributing to the retirement pension scheme", unit="employers",
                          category="Retirement pension scheme"),
    "rps_emp_ind": dict(name="Employees contributing to the retirement pension scheme by industry", unit="employees",
                        category="Retirement pension scheme", dim="Industry", year_value="end"),
    "rps_est_ind": dict(name="Establishments contributing to the retirement pension scheme by industry",
                        unit="establishments", category="Retirement pension scheme", dim="Industry", year_value="end"),
    "rps_emp_type": dict(name="Employees registered in the retirement pension scheme by type of employer",
                         unit="employees", category="Retirement pension scheme", dim="Type of employer", dim2="Sex"),
    "rps_emp_size": dict(name="Employees registered in the retirement pension scheme by size of employer",
                         unit="employees", category="Retirement pension scheme", dim="Industry",
                         dim2="Employees per establishment"),
    "rps_est_size": dict(name="Establishments registered in the retirement pension scheme by size",
                         unit="establishments", category="Retirement pension scheme", dim="Industry",
                         dim2="Employees per establishment"),
    "hi_atoll": dict(name="Health insurance (Aasandha) expenditure by atoll", unit="MVR", category="Health insurance"),
    "hi_island": dict(name="Health insurance (Aasandha) expenditure by island", unit="MVR",
                      category="Health insurance"),
    "hi_where": dict(name="Health insurance (Aasandha) expenditure in Malé, the atolls and overseas", unit="MVR",
                     category="Health insurance", dim="Where",
                     **TREE([("All", 0), ("Malé", 1), ("Atolls", 1), ("Overseas", 1)])),
    "hi_inst": dict(name="Health insurance (Aasandha) expenditure by type of institution", unit="MVR",
                    category="Health insurance", dim="Type of institution"),
    "hi_service": dict(name="Health insurance (Aasandha) expenditure by type of service", unit="MVR",
                       category="Health insurance", dim="Type of service"),
    "hi_services": dict(name="Aasandha services provided", unit="number", category="Health insurance", dim="Service"),
    "sp_exp": dict(name="Government expenditure on social protection schemes", unit="MVR",
                   category="Social protection", dim="Scheme", zero_total_is_blank=True, **TREE(SP_SCHEMES)),
    "sp_persons": dict(name="Persons covered by social protection schemes", unit="persons",
                       category="Social protection", dim="Scheme", dim2="Beneficiary"),
    "elec_sub": dict(name="Expenditure on electricity subsidies", unit="MVR", category="Social protection",
                     dim="Meter type"),
    "elec_meters": dict(name="Meters receiving electricity subsidies", unit="meters", category="Social protection",
                        dim="Meter type"),
}
SCHEME_OF = lambda t: next((n for n, _ in SCHEMES[1:] if n.split()[0].lower() in t.lower()), "All schemes" if "total" in t.lower()
                           else None)


def sp_scheme(t):
    t = re.sub(r"\s+allowance\s+allowance", " allowance", t.lower()).strip()
    if "health insurance" in t or "aasandha" in t:
        return "Aasandha"
    if t == "total":
        return "All schemes"
    return next((n for n, _ in SP_SCHEMES if n.lower() == t), None)


def pension(docs, put0, report):
    canon = {}

    def put(key, d, kind, place, item, item2=None, k=1):
        fix = lambda it: None if it is None else canon.setdefault((key, re.sub(r"[^a-z0-9+]", "", it.lower())), it)
        put0(key, dict(d, data=[dict(p, value=p["value"] * k) for p in d.get("data", []) if p.get("value") is not None]),
             kind, place, fix(item), fix(item2))

    sp_rows = defaultdict(list)                       # monthly rows whose month labels were lost, plus the year total
    age = lambda t: (t.strip().replace(" ", "").replace("75&over", "75+").replace("75+", "75 and over")
                     .replace("under55", "Under 55"))
    for d in docs:
        title = re.sub(r"\s+", " ", (d.get("title") or "")).lower()
        parts = [p.strip() for p in (d.get("label") or "").split(" › ") if p.strip()]
        parts = [p for p in parts if not re.search(r"(?i)^table\s*[:]?\s*[\d.]+|^age[- ]groups?|^month$|^place$|"
                                                   r"^locality$|^atolls$|^detail$|^employment size$|"
                                                   r"^establishments by employment size$|^number of$", p)
                 and not (len(p) > 25 and p.lower() in title)]
        low = [p.lower() for p in parts]
        if not parts:
            report["skipped"]["tables read as a single cell"] += 1
            continue
        if re.search(r"column \d|#ref", " ".join(low)) or any("% share" in p or "% change" in p for p in low):
            report["skipped"]["percentage rows and Column N tables"] += 1
            continue
        last, l = parts[-1], low[-1]
        sx = sex_of(last)
        mo = next((MONTHS.get(p[:3]) for p in low if re.fullmatch(r"[a-z]{3}", p) and p in MONTHS), None)
        if "benficiaries by pension scheme and sex" in title or "beneficiaries by pension scheme and sex" in title:
            sch = SCHEME_OF(low[0])
            if sch and (sx or l == "total"):
                put("pen_ben", d, "A", ("MV", None), sch, sx or "Both sexes")
        elif "beneficiaries" in title and "pension" in title or "senior citizen allowance by age" in title:
            sch = SCHEME_OF(title.split("beneficiaries of ")[-1]) if "beneficiaries of " in title else SCHEME_OF(low[0])
            if "senior citizen" in title:
                sch = "Senior citizen allowance"
            a2 = "All ages" if l in ("total", "all ages") else age(last) if re.match(r"(\d|under|75)", l) else None
            if sch and a2:
                put("pen_age", d, ("month", mo) if mo else "A", ("MV", None), sch, a2)
        elif "pension paid out under different schemes" in title:
            sch = SCHEME_OF(low[0]) if len(parts) > 1 else None
            if sch and (sx or l == "total"):
                put("pen_paid", d, "A", ("MV", None), sch, sx or "Both sexes")
        elif "monthly pension payouts" in title:
            sch = SCHEME_OF(next((p for p in low if SCHEME_OF(p) and p != "total"), "total"))
            if mo and sch:
                put("pen_paid", d, ("month", mo), ("MV", None), sch, "Both sexes")
            elif sch and d.get("frequency") == "Monthly":
                put("pen_paid", d, "M", ("MV", None), sch, "Both sexes")
            elif l == "total" and sch:
                put("pen_paid", d, "A", ("MV", None), sch, "Both sexes")
        elif "amount of contribution to retirement pension scheme by sector by month" in title:
            ind = parts[0]
            if mo:
                put("rps_contrib_ind", d, ("month", mo), ("MV", None), "All industries" if ind.lower() == "total" else ind)
            elif l == "total":
                put("rps_contrib_ind", d, "A", ("MV", None), "All industries" if ind.lower() == "total" else ind)
        elif "amount of contribution to retirement pension scheme by sector" in title:
            put("rps_contrib", d, "A", ("MV", None), {"total": "All sectors", "public sector": "Public sector",
                                                      "private sector": "Private sector"}.get(l, last))
        elif "members contributing to retirement pension scheme by sector and sex" in title:
            sec = {"total": "All sectors", "private sector": "Private sector", "public sector": "Public sector"}.get(
                low[0] if len(parts) > 1 else "total", "All sectors")
            if sx or l == "total":
                put("rps_members", d, "A", ("MV", None), sec, sx or "Both sexes")
        elif "persons contributing to the retirement pension scheme and contributions" in title:
            if l.startswith("employees"):
                put("rps_members", d, "A", ("MV", None), "All sectors", "Both sexes")
            elif sx:
                put("rps_members", d, "A", ("MV", None), "All sectors", sx)
            elif l.startswith("employers"):
                put("rps_employers", d, "A", ("MV", None), None)
            elif l.startswith("contributions"):
                put("rps_contrib", d, "A", ("MV", None), "All sectors")
        elif "employees and establishments contributing" in title and "by mo" in title:
            if mo and l in ("employment", "establishments"):
                put("rps_emp_ind" if l == "employment" else "rps_est_ind", d, ("month", mo), ("MV", None),
                    "All industries" if low[0] == "total" else parts[0])
        elif "registered in the retirement pension scheme, by type of employer" in title:
            if sx or l == "total":
                put("rps_emp_type", d, "A", ("MV", None), "All employers" if low[0] == "total" else
                    parts[0].replace("Idependent", "Independent").replace("universitiy", "universities"),
                    sx or "Both sexes")
        elif "registered in the retirement pension scheme, by employment size" in title:
            key = "rps_emp_size" if title.startswith("employees") else "rps_est_size"
            if len(parts) >= 2 and (re.fullmatch(r"\d+-\d+|\d+\+", l) or l == "total"):
                put(key, d, "A", ("MV", None), "All industries" if low[0] == "total" else parts[0],
                    "All sizes" if l == "total" else l)
        elif "expenditure under health insurance schemes by atolls" in title:
            if l == "overseas expenditure":
                put("hi_where", d, "A", None, "Overseas")
            elif place_of(last):
                put("hi_atoll", d, "A", place_of(last), None)
        elif "expenditure under health insurance schemes by island" in title:
            if "2011 - 2015" in title:
                continue
            nm = re.sub(r"\s*\d?_/", "", last)
            place = place_of(nm) if place_of(nm) and not island_in(None, nm) else island_in(None, nm)
            if place:
                put("hi_island", d, "A", place, None)
            else:
                report["skipped"]["health insurance by island: name not matched or not unique"] += 1
        elif title.startswith("expenditure on aasandha services by type of institution") and "atoll" not in title:
            if l in ("male'", "atolls", "republic", "overseas"):
                put("hi_where", d, "A", None, {"male'": "Malé", "atolls": "Atolls", "republic": "All",
                                               "overseas": "Overseas"}[l])
            elif "total expenditure" in l:
                put("hi_inst", d, "A", None, "All institutions")
            elif l in ("opticals", "hospitals", "airfare tickets", "clinics", "pharmacies"):
                put("hi_inst", d, "A", None, last.capitalize())
        elif "expenditure on persons covered under aasandha policies by type of service" in title:
            put("hi_service", d, "A", None, "All services" if l == "total" else clean(last))
        elif "aasandha services provided by type" in title:
            svc = {"sent abroad": "Patients sent abroad", "emergency evacuation": "Emergency evacuations",
                   "empaneled pharmacies": "Empanelled pharmacies", "empaneled hospitals": "Empanelled hospitals and clinics",
                   "empaneled hospitals and clinics": "Empanelled hospitals and clinics"}.get(l)
            place = place_of(parts[0]) if "atoll" in title and len(parts) > 1 else ("MV", None)
            if svc and place:
                put("hi_services", d, "A", place, svc)
        elif "government expenditure on different social protection schemes" in title:
            sch = sp_scheme(last)
            if sch:
                sp_rows[(title, d.get("latest_edition"), sch)].append(d)
        elif "persons covered under different social protection schemes by locality" in title:
            pl = place_of(parts[0]) if place_of(parts[0]) else None
            sch = sp_scheme(parts[1]) if len(parts) > 2 else sp_scheme(last) if len(parts) == 2 else None
            ben = l.capitalize() if l in ("parent", "children") else "All" if len(parts) == 2 else None
            if pl and sch and ben:
                put("sp_persons", d, "A", pl, sch, ben)
            else:
                report["skipped"]["persons covered by locality: rows without atoll or scheme"] += 1
        elif "electricity subsid" in title:
            pl = place_of(parts[0]) if len(parts) > 1 and place_of(parts[0]) else None
            if "male''" in title or "subsidy male'" in title:       # its years do not line up with the atoll table
                report["skipped"]["electricity subsidy in Malé, 2009-2015 (does not match the atoll table)"] += 1
                continue
            if not pl:
                continue
            if "meteres" in title or "meters" in title:
                mt = "All meters" if l.startswith("total") else "Business" if "business" in l else "Domestic"
                put("elec_meters", d, "A", pl, mt)
            else:
                put("elec_sub", d, "A", pl, "All meters" if "total" in l else "Business" if "business" in l
                    else "Domestic")
        else:
            report["skipped"]["other tables (Aasandha by atoll and institution, by island and scheme, mosques)"] += 1
    for (title, ed, sch), g in sp_rows.items():       # the year total is the largest of the rows
        mean = lambda d: sum(p["value"] or 0 for p in d["data"]) / max(1, len(d["data"]))
        put("sp_exp", max(g, key=mean), "A", ("MV", None), sch)
        if len(g) > 1:
            report["skipped"]["social protection spending: monthly rows whose months were lost"] += len(g) - 1
    return {k: dict({"about": "As published in the Statistical Yearbook of the Maldives Bureau of Statistics."}, **v)
            for k, v in PEN_SERIES.items()}, None


# ------------------------------------------------------------------------------------------- Foreign Trade & Balance of Payments
TRD_BLOCKS = [   # (MMA block, side filter, key, name, category, year value, name prefix to strip)
    ("Balance of Payments (Analytical Presentation)", None, "bop", "Balance of payments", "Balance of payments", None, None),
    ("Balance of Payments (IMF STANDARD PRESENTATION)", None, "bop_imf", "Balance of payments (IMF standard presentation)",
     "Balance of payments", None, None),
    ("Composition of Exports and Imports", "exp", "exp_comp", "Exports by commodity", "Exports", "total",
     r"^exports? of (the )?"),
    ("Composition of Exports and Imports", "imp", "imp_comp", "Imports by commodity", "Imports", "total",
     r"^imports? of (the )?"),
    ("Direction of Trade", "exp", "exp_dir", "Domestic exports by destination", "Exports", "total", r"^exports to "),
    ("Direction of Trade", "imp", "imp_dir", "Imports by origin", "Imports", "total", r"^imports? from "),
    ("Imports and Exports by HS Chapter", "exp", "exp_hs", "Domestic exports by HS chapter", "Exports", "total", None),
    ("Imports and Exports by HS Chapter", "imp", "imp_hs", "Imports by HS chapter", "Imports", "total", None),
    ("Trade by Sector", "exp", "exp_sec", "Domestic exports by sector", "Exports", "total", r"^exports? by (the )?"),
    ("Trade by Sector", "imp", "imp_sec", "Imports by sector", "Imports", "total", r"^imports? by\s+(the )?"),
    ("Reserve Data Template", None, "reserves", "Official reserves and foreign currency liquidity",
     "Reserves and external debt", "end", None),
    ("External Debt and Debt Service", None, "ext_debt", "External debt", "Reserves and external debt", "end", None),
]


def side_of(d):
    t = " ".join([(d.get("path") or ["", ""])[2] if len(d.get("path") or []) > 2 else "", tidy(d.get("name"))]).strip().lower()
    return "exp" if re.match(r"(domestic )?exports?\b", t) else "imp" if re.match(r"imports?\b", t) else None


def foreign_trade(docs, put0, report):
    defs = {}
    mma = [d for d in docs if d.get("mma")]
    for d in docs:
        if not d.get("mma"):
            report["skipped"]["Yearbook tables (copies of the MMA series)"] += 1

    def unit_of(d):
        u = (d.get("unit") or "").lower()
        return {"us dollar": "USD million", "percent": "%", "rufiyaa": "MVR per unit"}.get(u, d.get("unit"))

    def scale(d):
        u = (d.get("unit") or "").lower()
        k = 1e-6 if u == "us dollar" else 100 if u == "percent" else 1
        return dict(d, data=[dict(p, value=p["value"] * k) for p in d.get("data", []) if p.get("value") is not None])

    by_block = defaultdict(list)
    for d in mma:
        by_block[(d.get("path") or ["", ""])[1]].append(d)
    used = set()
    for blk, side, key, name, cat, yv, strip in TRD_BLOCKS:
        L = [d for d in by_block.get(blk, []) if side is None or side_of(d) == side]
        used.update(id(d) for d in L)
        groups = defaultdict(list)
        for d in L:
            groups[(unit_of(d), d.get("frequency") or "M")].append(d)
        main = max(groups, key=lambda g: len(groups[g])) if groups else None
        for (u, f), Lu in groups.items():
            k2 = key if (u, f) == main else f"{key}_{re.sub(r'[^a-z]', '', u.lower())}_{f}"
            # a block's single root named differently from its children's path ('Export of goods' over 'Exports')
            roots = [d for d in Lu if len(d.get("path") or []) == 2]
            firsts = {tidy(d["path"][2]) for d in Lu if len(d.get("path") or []) > 2}
            alias = {}
            if len(roots) == 1 and len(firsts) == 1:
                r = roots[0]
                fx = next(iter(firsts))
                if fx.lower() != tidy(r.get("name")).lower():
                    alias[fx] = tidy(r.get("name"))
                    Lu = [dict(r, name=fx) if d is r else d for d in Lu]
            items, order, levels = mma_tree(Lu, strip=strip)
            fix = lambda it: alias.get(it, it)
            nice = lambda it: (re.sub(strip, "", fix(it), flags=re.I) if strip else fix(it)).strip()
            nice2 = lambda it: nice(it)[:1].upper() + nice(it)[1:]
            order = [nice2(x) for x in order]
            levels = {nice2(k3): v for k3, v in levels.items()}
            nm = name if (u, f) == main else tidy(Lu[0].get("name")) if len(Lu) == 1 else \
                f"{name} ({ {'Q': 'quarterly', 'M': 'monthly', 'A': 'annual'}[f] }, {u})"
            defs[k2] = dict(name=nm, unit=u, category=cat, dim="Item", order=order, levels=levels,
                            source_id="mma", via="MMA Statistics Database", **({"year_value": yv} if yv else {}))
            for d in Lu:
                put0(k2, scale(d), f, ("MV", None), nice2(items[id(d)]))
    # fish exports by product and country
    for d in by_block.get("Fish Exports by Country", []):
        used.add(id(d))
        path, name = [tidy(x) for x in d.get("path") or []], tidy(d.get("name"))
        prod = path[2] if len(path) > 2 else re.sub(r"^export of ", "", name, flags=re.I)
        prod = re.sub(r"\s+exports$", "", prod, flags=re.I)
        prod = prod[:1].upper() + prod[1:]
        country = "All countries" if len(path) <= 2 else \
            re.sub(r"^.*?exports (from|to) ", "", name, flags=re.I).replace("other co", "other countries")
        country = re.sub(r"other countries.*", "Other countries", country, flags=re.I)
        put0("fish_exp", scale(d), d.get("frequency") or "M", ("MV", None), prod, country)
    defs["fish_exp"] = dict(name="Fish exports by product and country", unit="USD million", category="Exports",
                            dim="Product", dim2="Country", year_value="total", source_id="mma",
                            via="MMA Statistics Database")
    # exchange rates (the US dollar is published daily: monthly averages are worked out)
    for d in by_block.get("Exchange Rates (MVR per Foreign Currency)", []):
        used.add(id(d))
        name = tidy(d.get("name"))
        if (d.get("unit") or "").lower() != "rufiyaa":              # US dollars per SDR: its own unit
            put0("fx_usd", d, d.get("frequency") or "M", ("MV", None), None)
            continue
        if d.get("frequency") == "D":
            by = defaultdict(list)
            for p in d.get("data", []):
                if p.get("value") is not None:
                    by[str(p["period"])[:7]].append(p["value"])
            d = dict(d, data=[{"period": m, "value": sum(v) / len(v)} for m, v in sorted(by.items())])
        put0("fx", d, "M", ("MV", None), name)
    defs["fx"] = dict(name="Exchange rates", unit="MVR per unit of foreign currency", category="Exchange rates",
                      dim="Currency", year_value="average", source_id="mma", via="MMA Statistics Database")
    defs["fx_usd"] = dict(name="US dollars per SDR", unit="USD per SDR", category="Exchange rates",
                          year_value="average", source_id="mma", via="MMA Statistics Database",
                          about="The value of the IMF's special drawing right (SDR) in US dollars. "
                                "MMA Statistics Database.")
    for d in by_block.get("Trade Indicators", []):
        used.add(id(d))
        put0("oil", d, "M", None, None)
    defs["oil"] = dict(name="Crude oil price", unit="USD per barrel", category="Imports", year_value="average",
                       source_id="mma", via="MMA Statistics Database")
    for d in mma:
        if id(d) not in used:
            report["skipped"]["MMA: " + (d.get("path") or ["", ""])[1]] += 1
    rename = {"Balance of payments (annual, %)": "Balance of payments as % of GDP",
              "External debt (annual, USD million)": "Central government external debt: disbursements and debt service",
              "External debt (quarterly, %)": "External debt as % of GDP"}
    for v in defs.values():
        v["name"] = rename.get(v["name"], v["name"])
    for v in defs.values():
        v.setdefault("about", "MMA Statistics Database.")
    return defs, None


# ------------------------------------------------------------------------------------------- Prices
PRICE_AREAS = {"National": ("MV", None), "Male'": ("MLE", None), "Atolls": ("ATL", None)}


def prices(docs, put0, report):
    defs, mma = {}, [d for d in docs if d.get("mma")]
    for kind, key, name, unit, k in (("CPI", "cpi", "Consumer price index", "index", 1),
                                     ("Inflation", "inflation", "Inflation rate (change over 12 months)", "%", 100)):
        order, levels = [], {}
        for area in ("National", "Male'", "Atolls"):
            L = [d for d in mma if (d.get("path") or [])[2:4] == [area, kind]]
            items, o, lv = mma_tree(L)
            nice = lambda it: "All items" if it in ("Total index", "Inflation rate") else \
                re.sub(r"\s*\((nd|d|sd|s)\)\s*$", "", it, flags=re.I)
            for it in o:
                if nice(it) not in levels:
                    order.append(nice(it)); levels[nice(it)] = lv[it]
            for d in L:
                put0(key, dict(d, data=[dict(p, value=p["value"] * k) for p in d.get("data", [])
                                        if p.get("value") is not None]), "M", PRICE_AREAS[area], nice(items[id(d)]))
        defs[key] = dict(name=name, unit=unit, category="Consumer prices", dim="Group", order=order, levels=levels,
                         year_value="average", source_id="mma", via="MMA Statistics Database",
                         about="MMA Statistics Database (the consumer price index of the Maldives Bureau of Statistics).")
    for d in docs:
        if d.get("mma"):
            continue
        title = re.sub(r"\s+", " ", (d.get("title") or "")).lower()
        parts = [p.strip() for p in (d.get("label") or "").split(" › ") if p.strip()]
        low = [p.lower() for p in parts]
        l = low[-1] if low else ""
        if title.startswith("prices of selected commodities"):
            if "petrol" in l or "diesel" in l:
                put0("fuel", d, "M", ("MLE", None), "Petrol" if "petrol" in l else "Diesel")
            elif l == "monthly":
                put0("fuel", d, "M", ("MLE", None), "Diesel")
        elif title.startswith("price changes in fuel oil"):
            item = "Diesel, fishermen's rate" if any("fishermen" in p for p in low) else "Diesel, open market rate"
            put0("fuel_annual", d, "A", ("MLE", None), item)
        elif title.startswith("indices for selected export items"):
            prod = next((re.sub(r"\s*(metric tons|numbers.*)$", "", p, flags=re.I) for p in parts[:-1]
                         if re.search(r"metric tons|numbers", p, re.I)), None)
            ind = {"unit value index": "Unit value index", "value index": "Value index",
                   "quantum index": "Quantity index"}.get(l)
            if prod and ind:
                put0("exp_idx", d, "A", None, prod.strip(), ind)
        else:
            report["skipped"]["Yearbook CPI, inflation and exchange-rate tables (the MMA series are used)"] += 1
    defs["fuel"] = dict(name="Fuel prices (monthly)", unit="MVR per litre", category="Fuel prices", dim="Fuel",
                        year_value="average", about="As published in the Statistical Yearbook.")
    defs["fuel_annual"] = dict(name="Diesel prices (annual)", unit="MVR per litre", category="Fuel prices", dim="Rate",
                               about="As published in the Statistical Yearbook.")
    defs["exp_idx"] = dict(name="Price and quantity indices of selected export items (2004 = 100)", unit="index",
                           category="Export prices", dim="Product", dim2="Index",
                           about="As published in the Statistical Yearbook.")
    return defs, None


# ------------------------------------------------------------------------------------------- Political Parties & Elections
def elections(docs, put0, report):
    defs = {
        "pres_votes": dict(name="Presidential elections: voters and votes", unit="persons", category="Presidential elections",
                           dim="Measure", dim2="Round", order2=["First round", "Second round"]),
        "pres_turnout": dict(name="Presidential elections: voter turnout", unit="%", category="Presidential elections",
                             dim="Round"),
        "mps": dict(name="Members of parliament", unit="members", category="Parliament", dim="Sex"),
        "parl_budget": dict(name="Parliament budget", unit="MVR", category="Parliament", dim="Item"),
        "parl_member": dict(name="Average expenditure per member of parliament", unit="MVR", category="Parliament",
                            dim="Period"),
        "councillors": dict(name="Local council members", unit="members", category="Local councils",
                            dim="Type of council", dim2="Sex",
                            **TREE([("All councils", 0), ("Atoll councils", 1), ("Island councils", 1),
                                    ("City councils", 1)])),
        "councils_atoll": dict(name="Local councils and members by atoll", unit="number", category="Local councils",
                               dim="Measure"),
        "council_budget": dict(name="Local council budgets by atoll", unit="MVR", category="Local councils", dim="Item"),
        "elec_exp": dict(name="Expenditure on elections", unit="MVR", category="Elections expenditure", dim="Election"),
        "party_members": dict(name="Persons registered in political parties", unit="persons", category="Political parties"),
    }
    for d in docs:
        title = re.sub(r"\s+", " ", (d.get("title") or "")).lower()
        parts = [p.strip() for p in (d.get("label") or "").split(" › ") if p.strip()]
        parts = [p for p in parts if not re.search(r"(?i)^table\s*[:]?\s*[\d.]+|^locality$|^councils$", p)
                 and not (len(p) > 25 and p.lower() in title)]
        low = [p.lower() for p in parts]
        if not parts or re.search(r"column \d", " ".join(low)) or any("%" in p for p in low):
            report["skipped"]["percentage rows, single cells and Column N tables"] += 1
            continue
        last, l = parts[-1], low[-1]
        sx = sex_of(last)
        if title.startswith("presidential election,"):
            rnd = "First round" if "first" in l or "frist" in l else "Second round" if "second" in l else None
            meas = parts[0].capitalize() if len(parts) > 1 else None
            if rnd and meas:
                # a later table repeats the 2013 results as 2023: keep each value only at its first year
                seen, data = set(), []
                for p in sorted(d.get("data", []), key=lambda p: str(p["period"])):
                    if p.get("value") is not None and p["value"] not in seen:
                        seen.add(p["value"]); data.append(p)
                d = dict(d, data=data)
                if "turnout" in meas.lower():
                    put0("pres_turnout", dict(d, data=[dict(p, value=p["value"] * (100 if p["value"] <= 1 else 1))
                                                       for p in data]), "A", ("MV", None), rnd)
                else:
                    put0("pres_votes", d, "A", ("MV", None), meas.replace("Correct votes", "Valid votes"), rnd)
        elif "parliament members elected" in title or "parliment members elected" in title:
            if "financial" in title:
                if l.startswith("no. of parliament"):
                    put0("mps", d, "A", ("MV", None), "Both sexes")
                elif "monthly average" in l or "annual average" in l:
                    put0("parl_member", d, "A", ("MV", None), "Monthly" if "monthly" in l else "Annual")
                else:
                    put0("parl_budget", d, "A", ("MV", None), "Total budget" if "total" in l else
                         "Salaries and allowances of members")
            else:
                pl = place_of(next((p for p in parts if place_of(p)), "")) if any(place_of(p) for p in parts) else None
                if pl and (sx or l == "total"):
                    put0("mps", d, "A", pl, sx or "Both sexes")
        elif title.startswith("local council members by sex"):
            ctype = next((p for p in parts if "council" in p.lower()), None)
            if ctype and (sx or l == "total"):
                put0("councillors", d, "A", ("MV", None),
                     "All councils" if ctype.lower() == "local councils" else ctype.capitalize(), sx or "Both sexes")
        elif "elected local council members by atoll" in title:
            pl = place_of(parts[0]) if place_of(parts[0]) else ("MLE", None) if "male' city" in low[0] else None
            if not pl:
                continue
            if l.startswith("number of"):
                put0("councils_atoll", d, "A", pl, "Councils" if "councils" in l else "Members")
            elif "budget" in l or "salary" in l:
                put0("council_budget", d, "A", pl, "Total budget" if "budget" in l else
                     "Salaries and allowances of members and staff")
        elif title.startswith("expenditure on elections"):
            if l == "expenditure (mvr)":
                el = next((p for p in parts[:-1] if "election" in p.lower()), "All elections")
                put0("elec_exp", d, "A", ("MV", None), el[:1].upper() + el[1:].lower())
        elif "political parties registered" in title:
            if l.startswith("persons registered"):
                put0("party_members", d, "A", ("MV", None), None)
        else:
            report["skipped"]["other tables (ballot boxes: box names lost)"] += 1
    for v in defs.values():
        v.setdefault("about", "As published in the Statistical Yearbook of the Maldives Bureau of Statistics.")
    return defs, None


# ------------------------------------------------------------------------------------------- Human Rights
def human_rights(docs, put0, report):
    defs = {
        "hr_cases": dict(name="Human rights cases at the Human Rights Commission", unit="cases",
                         category="Human rights cases", dim="Stage",
                         order=["Submitted", "Completed", "Not completed at year end"]),
        "hr_types": dict(name="Human rights cases completed by right concerned", unit="cases",
                         category="Human rights cases", dim="Right concerned"),
    }
    for d in docs:
        title = re.sub(r"\s+", " ", (d.get("title") or "")).lower()
        parts = [p.strip() for p in (d.get("label") or "").split(" › ") if p.strip()]
        l = parts[-1].lower() if parts else ""
        if "reported and completed" in title:
            st = "Submitted" if "submitted" in l else "Completed" if l.startswith("cases completed") else \
                "Not completed at year end" if "incomplete" in l else None
            if st:
                put0("hr_cases", d, "A", ("MV", None), st)
        elif "cases completed" in title and parts:
            put0("hr_types", d, "A", ("MV", None), "All rights" if l == "total" else clean(parts[-1]))
        else:
            report["skipped"]["other tables"] += 1
    for v in defs.values():
        v.setdefault("about", "As published in the Statistical Yearbook of the Maldives Bureau of Statistics.")
    return defs, None


CURATED_INTO = {"Higher Education": "Education"}     # tables of one theme curated together with another theme's

CURATED = {"Geography": geography, "Environment": environment, "Population": population,
           "Education": education, "Health": health, "Law & Order": law, "Fisheries & Agriculture": fisheries, "Tourism": tourism, "Transport & Communication": transport, "Electricity & Water": electricity_water, "Money & Banking": money_banking, "Pension & Social Protection": pension, "Foreign Trade & Balance of Payments": foreign_trade, "Prices": prices,
           "Political Parties & Elections": elections, "Human Rights": human_rights,
           "Employment": employment,
           "Housing & Public Infrastructure": housing,
           "National Accounts": national_accounts, "Public Finance": public_finance}


# ------------------------------------------------------------------------------------------- natural order
SEXES = ["both sexes", "male", "female", "not stated"]
# known lists that have their own order (school levels, types of school and teacher, exam results, ...)
KNOWN_ORDER = [n.lower() for n in [
    "Pre-primary", "Primary (grades 1-7)", "Lower secondary (grades 8-10)", "Higher secondary (grades 11-12)",
    "Special classes", "Government", "Private", "Community", "Trained", "Untrained", "Local", "Expatriate",
    "Sat", "Passed", "Permanent", "Contract", "Maldivians", "Foreigners", "Resident Maldivians",
    "Resident foreigners", "In the Maldives", "Overseas", "Residential", "Non-residential",
    "Secondary (O'level)", "Higher secondary", "A'level", "Diploma", "Degree", "MBBS", "Masters", "PhD"]]


def is_total(n):
    return bool(re.match(r"(all$|all |both sexes$|total)", (n or "").lower()))


def age_key(n):
    """sort key for age groups: days (infants) under "Under 1 year", then years youngest to oldest"""
    k = (n or "").lower()
    m = re.match(r"(less than |under )?(\d+)(?:\s*[-–]\s*(\d+))?\s*(days?|months?)", k)
    if m:
        return (1, 0 if m.group(1) else int(m.group(2)))
    if re.match(r"(under|less than) 1 year", k):
        return (1, -1)
    m = re.match(r"(under |less than )?(\d+)", k)
    if m:
        return (2, -1 if m.group(1) else int(m.group(2)))
    return None


def natural_order(items, first_seen):
    """totals first, sexes in the usual order, age groups youngest to oldest, 'not stated' and 'other' last,
    everything else in the order the source tables give it"""
    def key(n):
        low = n.lower()
        if is_total(n):
            return (0,)
        if low in SEXES[:3]:
            return (1, SEXES.index(low))
        if low in KNOWN_ORDER:
            return (3, KNOWN_ORDER.index(low))
        if re.match(r"(not stated|others?$|other )", low):
            return (8, first_seen.get(n, 0))
        a = age_key(n)
        if a:
            return (2,) + a
        return (5, first_seen.get(n, 0))
    return sorted(items, key=key)


def natural_levels(order):
    """with a total present: the total at level 0, the rest at 1, infant age bands (days) at 2 under 'Under 1 year'"""
    if not any(is_total(n) for n in order) or len(order) < 2:
        return {}
    under1 = any(age_key(n) == (1, -1) for n in order)
    return {n: 0 if is_total(n) else 2 if under1 and (age_key(n) or (0,))[0] == 1 and age_key(n) != (1, -1) else 1
            for n in order}


# ------------------------------------------------------------------------------------------- engine
def source_code(d):
    """Code of a harvested series, as build_db.py and the warehouse use it: mma-410, mbs-c6202ee3dd, mbs-p1a45533ceb."""
    if d.get("manual"):
        return f"man-{d.get('id')}"
    return f"mma-{d.get('id')}" if d.get("mma") else f"mbs-{d.get('id')}"


def curate(theme, docs):
    """docs: raw harvested series of this theme. Returns (series list, report).
    Each series' obs are (period, atoll code, island, breakdown item, second breakdown item, value, edition)."""
    cands = defaultdict(list)       # (key, atoll, island, item, item2, period) -> [(edition, archive?, value)]
    sources = defaultdict(lambda: defaultdict(int))
    report = {"raw_series": len(docs), "used": 0, "skipped": defaultdict(int), "fixed": defaultdict(int), "conflicts": 0, "conflict_examples": []}

    first_seen = defaultdict(dict)                    # (key, dim) -> item -> position it first appeared
    lineage = defaultdict(set)                        # key -> source codes of the raw series it is built from

    def put(key, d, kind, place, item, item2=None):
        report["used"] += 1
        lineage[key].add(source_code(d))
        for dim, it in ((1, item), (2, item2)):
            if it is not None:
                first_seen[(key, dim)].setdefault(it, len(first_seen[(key, dim)]))
        if d.get("table_source"):
            sources[key][fix_source(d["table_source"])] += 1
        atoll, island = place if place else (None, None)
        for p in d.get("data", []):
            per, v = str(p["period"]), p.get("value")
            if v is None:
                continue
            if re.fullmatch(r"(19|20)\d\d", per[:4]) and v == int(per[:4]) and re.fullmatch(r"\d{4}.*", per):
                report["year_read_as_value"] = report.get("year_read_as_value", 0) + 1   # header row read as data
                continue
            if isinstance(kind, tuple):
                per = f"{per[:4]}-{kind[1]:02d}"
            elif kind == "A":
                per = per[:4]
            elif kind == "Q" and re.fullmatch(r"\d{4}Q[1-4]", per):
                per = per[:4] + "-" + per[4:]
            cands[(key, atoll, island, item, item2, per)].append((p.get("edition") or 0, bool(d.get("archive")), v,
                                                                  d.get("rank", 0)))

    defs, default_source = CURATED[theme](docs, put, report)
    values = defaultdict(list)
    for (key, atoll, island, item, item2, per), cs in cands.items():
        # newest edition; then the newer of two sources of the same release (rank); Yearbook before archive
        cs.sort(key=lambda c: (c[0], c[3], not c[1]), reverse=True)
        best = cs[0]
        others = {round(c[2], 1) for c in cs[1:]}
        if others and any(abs(o - best[2]) > max(0.15, abs(best[2]) * 0.01) for o in others):
            report["conflicts"] += 1
            if len(report["conflict_examples"]) < 8:
                where = " ".join(x for x in (atoll, island, item, item2) if x)
                report["conflict_examples"].append(f"{key} {where} {per}: kept {best[2]:.2f} (edition {best[0]}), "
                                                   f"others {sorted(others)}")
        values[key].append((per, atoll, island, item, item2, best[2], best[0] or None))
    out = []
    for key, spec in defs.items():
        if not values.get(key):
            continue
        src = max(sources[key].items(), key=lambda kv: kv[1])[0] if sources.get(key) else default_source
        s = dict(spec, key=key, theme=spec.get("theme", theme), source=src, sources_used=sorted(lineage[key]),
                 obs=sorted(values[key], key=lambda o: (o[1] or "", o[2] or "", o[3] or "", o[4] or "", o[0])))
        # breakdowns without a set order (e.g. the industry tree, the MMA's own order) get a natural one
        if not s.get("order"):
            s["order"] = natural_order(list(first_seen[(key, 1)]), first_seen[(key, 1)])
            s.setdefault("levels", natural_levels(s["order"]))
        if not s.get("order2"):
            s["order2"] = natural_order(list(first_seen[(key, 2)]), first_seen[(key, 2)])
        out.append(s)

    # a yearly value the source left blank while printing all 12 months (the weather tables for 2018 and 2019) is
    # worked out from the months as the source does for its other years: their mean, or their sum for a total
    report["years_from_months"] = []
    for s in out:
        if not s.get("year_from_months") or s.get("year_value") not in ("average", "total"):
            continue
        have = {(o[1], o[2], o[3], o[4], o[0]) for o in s["obs"] if len(o[0]) == 4}
        months = defaultdict(list)
        for o in s["obs"]:
            if re.fullmatch(r"\d{4}-\d\d", o[0]):
                months[(o[1], o[2], o[3], o[4], o[0][:4])].append(o)
        made = []
        for (a, i, m1, m2, y), ms in months.items():
            if (a, i, m1, m2, y) in have or len({o[0] for o in ms}) != 12:
                continue
            v = sum(o[5] for o in ms)
            made.append((y, a, i, m1, m2, round(v / 12 if s["year_value"] == "average" else v, 6),
                         max(o[6] or 0 for o in ms) or None))
        if made:
            s["obs"] = sorted(s["obs"] + made, key=lambda o: (o[1] or "", o[2] or "", o[3] or "", o[4] or "", o[0]))
            yrs = sorted({o[0] for o in made})
            word = "average" if s["year_value"] == "average" else "total"
            s["about"] = (s.get("about") or "") + (f" Yearly {word}s for {', '.join(yrs)} are worked out here from the "
                                                   f"12 monthly figures.")
            report["years_from_months"].append(f"{s['name']}: {', '.join(yrs)}")

    # a total of 0 deaths (or a 0 rate) for a whole year is an empty column read as zeros: drop that year
    report["zero_years_dropped"] = []
    is_tot = lambda x: x is None or bool(re.match(r"(all |all$|both sexes$|total$)", x.lower()))
    for s in out:
        if not s.get("zero_total_is_blank"):
            continue
        zero = {(o[1], o[2], o[0]) for o in s["obs"] if is_tot(o[3]) and is_tot(o[4]) and o[5] == 0}
        if zero:
            report["zero_years_dropped"] += sorted(f"{s['name']} {a or ''} {p}" for a, i, p in zero)
            s["obs"] = [o for o in s["obs"] if (o[1], o[2], o[0]) not in zero]
    # any series: a year in which every value is 0, while other years have figures, is an empty column read as
    # zeros when it is much thinner than the series' usual year (a lone 0 left over), or when it is wide (5 or more
    # values) and comes after the last year with figures (the newest column not filled in yet). A wide zero year
    # between years with figures (Filaria cases 2003) may be true and is kept.
    report["empty_years_dropped"] = []
    for s in out:
        per = defaultdict(list)
        for o in s["obs"]:
            if len(o[0]) == 4:
                per[o[0]].append(o[5])
        sizes = sorted(len(v) for v in per.values() if any(x != 0 for x in v))
        if not sizes:
            continue
        usual = sizes[len(sizes) // 2]
        last = max(p for p, v in per.items() if any(x != 0 for x in v))
        empty = {p for p, v in per.items() if all(x == 0 for x in v) and (len(v) * 2 < usual or
                                                                         (len(v) >= 5 and p > last))}
        if empty:
            report["empty_years_dropped"] += sorted(f"{s['name']} {p} ({len(per[p])} zeros)" for p in empty)
            s["obs"] = [o for o in s["obs"] if o[0] not in empty]
    # tables known to copy one year's figure into other years: the same count (100 or more) in three or more
    # years of one row is a copy, not data
    report["repeats_dropped"] = []
    for s in out:
        if not s.get("repeats_are_copies"):
            continue
        rows = defaultdict(lambda: defaultdict(list))
        for o in s["obs"]:
            rows[(o[1], o[2], o[3], o[4])][o[5]].append(o[0])
        bad = {(k, p) for k, vals in rows.items() for v, ps in vals.items() if v >= 100 and len(ps) >= 3 for p in ps}
        if bad:
            report["repeats_dropped"] += sorted(f"{s['name']} {' '.join(x for x in k if x)} {p}" for k, p in bad)
            s["obs"] = [o for o in s["obs"] if ((o[1], o[2], o[3], o[4]), o[0]) not in bad]
    # tables whose month columns are known to carry misread year headings: keep a year's months only when
    # they add up to the published year figure
    report["months_dropped"] = []
    for s in out:
        if not s.get("months_must_match"):
            continue
        yr = {(o[1], o[2], o[3], o[4], o[0]): o[5] for o in s["obs"] if len(o[0]) == 4}
        mo = defaultdict(list)
        for o in s["obs"]:
            if len(o[0]) == 7:
                mo[(o[1], o[2], o[3], o[4], o[0][:4])].append(o[5])
        bad = {k for k, v in mo.items() if k in yr and (len(v) != 12 or abs(sum(v) - yr[k]) > max(1, abs(yr[k]) * 0.02))}
        if bad:
            report["months_dropped"] += [f"{s['name']} {k[4]}" for k in sorted(bad)]
            s["obs"] = [o for o in s["obs"] if not (len(o[0]) == 7 and (o[1], o[2], o[3], o[4], o[0][:4]) in bad)]
    # check: does each year figure match its 12 months (sum for totals, mean for averages)?
    report["year_checks"], report["year_mismatches"] = 0, []
    for s in out:
        if not s.get("year_value"):
            continue
        months, years = defaultdict(list), {}
        for per, atoll, isl, item, item2, v, ed in s["obs"]:
            k = (atoll, isl, item, item2)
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
        for per, atoll, isl, item, item2, v, ed in s["obs"]:
            if len(per) == 4:
                by[(atoll, isl, item, item2)][per] = v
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
    report["fixed"] = dict(report["fixed"])
    report["series"] = {s["name"]: len(s["obs"]) for s in out}
    return out, report

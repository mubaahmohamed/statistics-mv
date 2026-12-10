"""
Units of measure: one spelling for each unit, and the unit of a Yearbook series read from its table title and row
label (the Yearbook files carry no unit field).

infer_unit(title, label) -> (unit, rule). The rule says where the unit was found, for the QA report:
    label: …     the row label says it, e.g. "Value (MVR)", "Quantity (kg)"
    title: …     the table title says it, e.g. "(in million MVR)", "(metric tonnes)"
    subject: …   no unit is written, but the table counts something, e.g. "NUMBER OF …", "STUDENT ENROLMENT"
    None         nothing found: the unit stays blank
canonical(unit) -> the standard spelling of a unit from any source ("%" and "percent" -> "Percent").
"""
import re

CURRENCY = [("MVR", r"\bmvr\b|\brf\b\.?|rufiyaa|\brufiya\b|\blaari\b"),
            ("USD", r"\busd\b|\bus\s*\$|u\.\s*s\.\s*\$|\bu\.?\s*s\.?\s*dollars?|\bus\s*dollars?|\bdollars?\b")]
SCALE = [("billion", r"\bbillions?\b|\bbn\b"),
         ("million", r"\bmillions?\b|\bmn\b|\bmln\b"),
         ("thousand", r"'\s*000|\b000'?s?\b|\bthousands?\b|\bth\.")]
# (unit, pattern) for measures other than money; a thousand-scale prefix is added where the text has one
MEASURES = [
    ("Percent", r"%|\bper\s*cent\b|\bpercent(age)?s?\b"),
    ("Index", r"\bindex\b|\bindices\b|\bcpi\s+groups?\b|=\s*100\b|\bbase\s*[;:]?\s*(19|20)\d\d"),
    ("Metric tonnes", r"\bmetric\s+tons?\b|\bmetric\s+tonnes?\b|\btonnes?\b|\btons?\b"),
    ("Kilograms", r"\bkgs?\b|\bkilograms?\b|\bkilos?\b"),
    ("Litres", r"\blitres?\b|\bliters?\b|\bltrs?\b"),
    ("GWh", r"\bgwh\b"), ("MWh", r"\bmwh\b"), ("kWh", r"\bkwh\b"),
    ("Millimetres", r"\bmillimet(re|er)s?\b|\bmm\b"),
    ("Degrees Celsius", r"\bdegrees?\s+(celsius|centigrade)\b|°\s*c\b|^oc$"),
    ("Miles per hour", r"\bmiles\s*/\s*hour\b|\bmph\b"),
    ("Knots", r"\bknots?\b"),
    ("Feet", r"\blength\s+in\s+ft\b|\bfeet\b|\bin\s+ft\b"),
    ("Hours", r"\bhours?\b|\bhrs\b"),
    ("Days", r"^\s*days\s*$"),
    ("Square metres", r"\bsq\.?\s*m\b|\bsquare\s+met(re|er)s?\b|\bm2\b"),
    ("Hectares", r"\bhectares?\b"),
    ("Number", r"^\s*(in\s+)?numbers?\s*$|\bno\.\s*of\b|^\s*nos?\.?\s*$"),
]
# a table whose title names a rate needs no written unit
RATES = [
    ("Percentage points", r"\bcontributions?\s+to\s+(real\s+)?(gdp\s+)?growth\b"),
    ("Percent", r"\bgrowth\s+rates?\b|\binflation\s+rates?\b|\bannual\s+(percentage\s+)?change\b"),
]
# words that say a table (or row) measures something other than a head count: no subject unit then
NOT_COUNTS = (r"\bexpenditures?\b|\brevenues?\b|\bwages?\b|\bsalar(y|ies)\b|\bprices?\b|\brates?\b|\bratios?\b|"
              r"\bgdp\b|\bdomestic\s+product\b|\bvalues?\b|\bamounts?\b|\bcontributions?\b|\bloans?\b|\bbudgets?\b|"
              r"\bcosts?\b|\bincomes?\b|\bcatch\b|\bquantity\b|\bwaste\b|\bareas?\b|\bvariation\b|"
              r"\bdensity\b|\baverage\b|\bmoney\b|\bfund\b|\btrips\b|\bper\s+unit\b|\bduration\b|\blength\b|"
              r"\blandings?\b")
# what a table counts, when it writes no unit (checked against the title, then the label)
SUBJECTS = [
    ("Students", r"\bstudents?\b|\benrol+ment\b|\bpupils?\b"),
    ("Teachers", r"\bteachers?\b"),
    ("Tourists", r"\btourists?\s+arrivals?\b|\barrivals?\b|\bflow\s+of\s+tourists\b"),
    ("Bednights", r"\bbed\s*nights?\b"),
    ("Beds", r"\bbed\s+capacity\b|\bbeds\b"),
    ("Cases", r"\bcases?\b|\boffen[cs]es?\b|\bcrimes?\b|\bcomplaints?\b|\bincidents?\b"),
    ("Vessels", r"\bvessels?\b|\bboats?\b|\bdhonis?\b"),
    ("Vehicles", r"\bvehicles?\b|\bmotor\s*cycles?\b"),
    ("Establishments", r"\bestablishments?\b"),
    ("Islands", r"\binhabited\s+islands\b"),
    ("Movements", r"\b(aircraft|transport)\s+movements?\b"),
    ("Passengers", r"\bpassengers?\b"),
    ("Persons", r"\bpopulation\b|\bpersons?\b|\bpeople\b|\bemployees?\b|\bemployment\b|\bworkers?\b|\bstaff\b|"
                r"\bservants?\b|\bbirths?\b|\bdeaths?\b|\bpatients?\b|\bbeneficiar(y|ies)\b|\bmembers?\b|"
                r"\bvictims?\b|\bexpatriates?\b|\bdoctors?\b|\bnurses?\b|\bcandidates?\b|\bvoters?\b|\bmarriages?\b|\bdivorces?\b|"
                r"\bmigrants?\b|\blawyers?\b|\bjudges?\b|\bmagistrates?\b|\bprisoners?\b|\binmates?\b|\barrests?\b|"
                r"\bhouseholds?\b"),
    ("Number", r"\bnumber\s+of\b"),
]
CANON = {  # other sources' spellings -> the standard one
    "%": "Percent", "percent": "Percent", "per cent": "Percent", "percentage": "Percent", "index": "Index",
    "mvr": "MVR", "rufiyaa": "MVR", "mvr million": "MVR million", "million mvr": "MVR million",
    "usd": "USD", "us dollar": "USD", "us dollars": "USD", "usd million": "USD million",
    "metric tonne": "Metric tonnes", "metric tonnes": "Metric tonnes", "tonnes": "Metric tonnes",
    "tonne": "Metric tonnes", "thousand tonnes": "Thousand metric tonnes", "kg": "Kilograms", "kilograms": "Kilograms",
    "beds": "Beds", "bednights": "Bednights", "bed-nights": "Bednights", "tourists": "Tourists",
    "dwellings": "Dwellings", "teachers": "Teachers", "students": "Students", "cases": "Cases",
    "persons": "Persons", "people": "Persons", "patients": "Persons", "deaths": "Persons", "employees": "Persons",
    "members": "Persons", "candidates": "Persons", "number": "Number", "units": "Number", "services": "Number",
    "basis points": "Basis points", "days": "Days", "°c": "Degrees Celsius", "square metres": "Square metres",
    "passengers": "Passengers", "flights": "Flights", "establishments": "Establishments", "hotels": "Establishments",
    "resorts": "Establishments", "guest houses": "Establishments", "safari vessels": "Vessels", "islands": "Islands",
    "schools": "Schools",
}


def canonical(unit):
    if unit is None or not str(unit).strip():
        return None
    u = " ".join(str(unit).split())
    return CANON.get(u.lower(), u)


def _clean(s):
    s = (s or "").lower().replace("’", "'").replace("‘", "'")
    return " ".join(s.split())


def _money(seg):
    cur = [c for c, p in CURRENCY if re.search(p, seg)]
    if len(cur) != 1:                                # none, or "MVR per USD": an exchange rate, not money
        return None
    if re.search(r"\bper\b|/", seg) and not re.search(r"'\s*000|\bmillion", seg):
        return None
    scale = next((s for s, p in SCALE if re.search(p, seg)), None)
    return f"{cur[0]} {scale}" if scale else cur[0]


def _measure(seg):
    for unit, p in MEASURES:
        if re.search(p, seg):
            if unit in ("Metric tonnes", "Litres", "Kilograms") and re.search(SCALE[2][1], seg):
                return f"Thousand {unit.lower()}"
            return unit
    return None


def _explicit(text):
    """A unit written in the text: in brackets first (where units usually are), then anywhere."""
    for seg in re.findall(r"\(([^)]{1,80})\)", text):
        u = _money(seg) or _measure(seg)
        if u:
            return u
    rest = re.sub(r"\([^)]*\)", " ", text)
    m = re.search(r"\b(?:value|amount|figures?|in)\s*(?:in|:)?\s*(.{0,30})", rest)
    if m and _money(m.group(1)):
        return _money(m.group(1))
    for unit, p in MEASURES[:2]:                       # percent and index are safe to read anywhere
        if re.search(p, rest):
            return unit
    return None


def infer_unit(title, label):
    t, lab = _clean(title), _clean(label)
    for where, text in (("label", lab), ("title", t)):
        u = _explicit(text)
        if u:
            return u, f"{where}: written"
    for unit, p in RATES:                            # a mixed table ("population … and growth rate") is left alone
        if re.search(p, lab):
            return unit, "label: names a rate"
        if re.search(p, t) and not any(re.search(q, t) for _, q in SUBJECTS):
            return unit, "title: names a rate"
    if re.search(NOT_COUNTS, lab):
        return None, None
    # a table counting two things ("employees and establishments"): the row's last label part says which
    parts = [x.strip() for x in lab.split("›") if x.strip() and not re.match(r"(table|column)\b", x.strip())]
    for part in reversed(parts):
        for unit, p in SUBJECTS[:-1]:
            if re.search(p, part) and re.search(p, t):
                return unit, f"subject: label counts {unit.lower()}"
    for where, text in (("title", t), ("label", lab)):
        if re.search(NOT_COUNTS, text):
            continue
        lead = re.match(r"(total\s+)?(number|no\.)\s+of\s+(.{0,40})", text)
        if lead:                                     # "NUMBER OF VICTIMS BY TYPE OF OFFENCE": the first noun counts
            first = next((u for u, p in SUBJECTS[:-1] if re.match(rf"(\w+\s+)?(?:{p})", lead.group(3))), None)
            if first:
                return first, f"subject: {where} counts {first.lower()}"
        found = {u for u, p in SUBJECTS[:-1] if re.search(p, text)}
        if len(found) > 1:                           # counts two things and the row does not say which
            return None, None
        for unit, p in SUBJECTS:
            if re.search(p, text):
                return unit, f"subject: {where} counts {unit.lower()}"
    return None, None

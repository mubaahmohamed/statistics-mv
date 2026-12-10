"""
The official island list, joined to the islands the warehouse already knows.

Source: public/data/reference/IslandList_20211101.csv, the island register of 1 November 2021: 1,560 islands with
a code (LD0001 …), atoll, name in Latin and Thaana script, coordinates, area, category (residential, tourism,
industrial, institutional, uninhabited), sector, usage and the agency responsible.

The website's database has 191 inhabited islands and 7 wards of Malé City. Each is matched to the list by atoll and
spelling-tolerant name (reference.island_key), or by SPELLINGS below where the list spells it differently. Every
other island in the list is added after them.
"""
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from reference import atoll_lookup, island_key  # noqa: E402

ISLAND_LIST = ROOT / "public" / "data" / "reference" / "IslandList_20211101.csv"
CATEGORIES = {"Residential Island", "Tourism Island", "Industrial Island", "Institutional Island", "Uninhabited Island"}

# (atoll code, name in the website's database) -> code in the island list, where the list spells it differently
SPELLINGS = {
    ("HA", "Mulhadhoo"): "LD0901",      # Molhadhoo
    ("HA", "Uligamu"): "LD0488",        # Uligan
    ("HDh", "Nolhivaramu"): "LD0658",   # Nolhivaran
    ("Sh", "Bilehffahi"): "LD1064",     # Bileiyfahi
    ("R", "Kandolhudhoo"): "LD0800",    # Kan'dholhudhoo (people moved to Dhuvaafaru after the 2004 tsunami)
    ("R", "Vaadhoo"): "LD0609",         # the residential Vaadhoo, not Vandhoo
    ("B", "Dhonfanu"): "LD0348",        # Dhonfan
    ("K", "Himmafushi"): "LD1129",      # Hinmafushi
    ("M", "Raimandhoo"): "LD0786",      # Raiymandhoo
    ("F", "Biledhdhoo"): "LD0606",      # Bileiydhoo
    ("Dh", "Vaani"): "LD0019",          # Vaanee
    ("L", "Gamu"): "LD0152",            # Gan
    ("GDh", "Fiyoari"): "LD0470",       # Fiyoaree
    ("GDh", "Hoadedhdhoo"): "LD0851",   # Hoan'dehdhoo
    ("GDh", "Nadallaa"): "LD0181",      # Nadellaa
    ("GDh", "Kaadedhdhoo"): "LD1124",   # Kaadehdhoo
    ("S", "Hulhudhoo"): "LD0299",       # Addu Hulhudhoo
    ("S", "Meedhoo"): "LD0272",         # Addu Meedhoo
    # the wards of Malé City: Hulhumalé and Vilimalé are islands of their own, the rest are on Malé
    ("MLE", "Henveiru"): "LD0442", ("MLE", "Galolhu"): "LD0442", ("MLE", "Machchangolhi"): "LD0442",
    ("MLE", "Maafannu"): "LD0442", ("MLE", "Dhafthar"): "LD0442",
    ("MLE", "Hulhumaale"): "LD0591", ("MLE", "Vilimaale"): "LD0268",
}


def degrees(text):
    """'73° 10' 17.008" E' -> 73.171391; south and west are negative."""
    m = re.fullmatch(r"\s*(\d+)°\s*(\d+)'\s*([\d.]+)\"\s*([NSEW])\s*", text or "")
    if not m:
        return None
    v = int(m.group(1)) + int(m.group(2)) / 60 + float(m.group(3)) / 3600
    return round(-v if m.group(4) in "SW" else v, 6)


def blank(v):
    v = (v or "").strip()
    return v or None


def load_island_list(path=ISLAND_LIST):
    """-> list of dicts, one per island in the list, with the atoll as a dim_atoll code."""
    look = atoll_lookup()
    out = []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            cat = blank(r["category"])
            out.append({
                "island_code": r["FCODE"].strip(),
                "atoll": look[r["atoll"].strip().lower()],
                "name": blank(r["islandName"]),
                "name_dv": blank(r["islandNa_1"]),
                "is_atoll_capital": r["capital"].strip() == "Y",
                "latitude": degrees(r["latitude"]),
                "longitude": degrees(r["longitude"]),
                "area_ha": round(float(r["Area_ha"]), 4) if blank(r["Area_ha"]) else None,
                "category": cat.replace(" Island", "").lower() if cat in CATEGORIES else None,
                "sector": blank(r["Sector"]),
                "usage": blank(r["Usage"]),
                "agency": blank(r["PrimAgency"]),
            })
    return out


def match_islands(known, listed):
    """known: [(island_id, atoll code, name)] from the website's database; listed: load_island_list().
    -> ({island_id: island_code}, [island_ids not found in the list])."""
    by_code = {r["island_code"]: r for r in listed}
    by_key = {}
    for r in listed:
        if r["name"]:
            by_key.setdefault((r["atoll"], island_key(r["name"])), []).append(r["island_code"])
    found, missing = {}, []
    for iid, atoll, name in known:
        code = SPELLINGS.get((atoll, name))
        if code is None:
            hits = by_key.get((atoll, island_key(name)), [])
            code = hits[0] if len(hits) == 1 else None
        if code and code in by_code:
            found[iid] = code
        else:
            missing.append(iid)
    return found, missing

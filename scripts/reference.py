"""
Reference data shared by every series in the statistics.mv database:
atolls (administrative divisions) and their inhabited islands.

Source: Maldives Bureau of Statistics, Statistical Yearbook 2026, Table 3.5
(resident population by island). Spellings follow MBS; other spellings used in older
editions and in the MMA database are matched by island_key().
"""
import re

# code, common name, official (geographic) name, kind
ATOLLS = [
    ("MV", "Republic", "Republic of Maldives", "national"),
    ("ATL", "All atolls", "Atolls (excluding Malé City)", "aggregate"),
    ("MLE", "Malé City", "Maale (Male' Region)", "city"),
    ("HA", "Haa Alif", "North Thiladhunmathi", "atoll"),
    ("HDh", "Haa Dhaalu", "South Thiladhunmathi", "atoll"),
    ("Sh", "Shaviyani", "North Miladhunmadulu", "atoll"),
    ("N", "Noonu", "South Miladhunmadulu", "atoll"),
    ("R", "Raa", "North Maalhosmadulu", "atoll"),
    ("B", "Baa", "South Maalhosmadulu", "atoll"),
    ("Lh", "Lhaviyani", "Faadhippolhu", "atoll"),
    ("K", "Kaafu", "Male' Atoll", "atoll"),
    ("AA", "Alif Alif", "North Ari Atoll", "atoll"),
    ("ADh", "Alif Dhaal", "South Ari Atoll", "atoll"),
    ("V", "Vaavu", "Felidhu Atoll", "atoll"),
    ("M", "Meemu", "Mulakatholhu", "atoll"),
    ("F", "Faafu", "North Nilandhe Atoll", "atoll"),
    ("Dh", "Dhaalu", "South Nilandhe Atoll", "atoll"),
    ("Th", "Thaa", "Kolhumadulu", "atoll"),
    ("L", "Laamu", "Hadhdhunmathi", "atoll"),
    ("GA", "Gaafu Alif", "North Huvadhu Atoll", "atoll"),
    ("GDh", "Gaafu Dhaalu", "South Huvadhu Atoll", "atoll"),
    ("Gn", "Fuvahmulah City", "Fuvahmulah", "city"),
    ("S", "Addu City", "Seenu / Addu Atoll", "city"),
    # areas used by the population projections (Malé + administrative islands + non-administrative islands = Republic)
    ("ADM", "Administrative islands", "Inhabited administrative islands outside Malé", "aggregate"),
    ("NAD", "Non-administrative islands", "Resort and industrial islands", "aggregate"),
]

# Airport / weather-station islands (Kadhdhoo, S. Gan, Kaadedhdhoo) are added to their atolls as well.
ISLANDS = {
    "MLE": "Henveiru, Galolhu, Machchangolhi, Maafannu, Vilimaale, Hulhumaale, Dhafthar",
    "HA": "Baarah, Dhidhdhoo, Filladhoo, Hoarafushi, Ihavandhoo, Kelaa, Maarandhoo, Mulhadhoo, Muraidhoo, Thakandhoo, Thuraakunu, Uligamu, Utheemu, Vashafaru",
    "HDh": "Finey, Hanimaadhoo, Hirimaradhoo, Kulhudhuffushi, Kumundhoo, Kuribi, Makunudhoo, Naivaadhoo, Nellaidhoo, Neykurendhoo, Nolhivaramu, Nolhivaranfaru, Vaikaradhoo",
    "Sh": "Bilehffahi, Feevah, Feydhoo, Foakaidhoo, Funadhoo, Goidhoo, Kaditheemu, Komandoo, Lhaimagu, Maaugoodhoo, Maroshi, Milandhoo, Narudhoo, Noomaraa",
    "N": "Fodhdhoo, Henbadhoo, Holhudhoo, Kedhikulhudhoo, Kudafari, Landhoo, Lhohi, Maafaru, Maalhendhoo, Magoodhoo, Manadhoo, Miladhoo, Velidhoo",
    "R": "Agolhitheemu, Alifushi, Dhuvaafaru, Fainu, Hulhudhuffaaru, Iguraidhoo, Innamaadhoo, Kinolhas, Maakurathu, Maduvvari, Meedhoo, Rasgetheemu, Rasmaadhoo, Ugoofaaru, Vaadhoo, Kandolhudhoo",
    "B": "Dharavandhoo, Dhonfanu, Eydhafushi, Fehendhoo, Fulhadhoo, Goidhoo, Hithaadhoo, Kamadhoo, Kendhoo, Kihaadhoo, Kudarikilu, Maalhos, Thulhaadhoo",
    "Lh": "Hinnavaru, Kurendhoo, Naifaru, Olhuvelifushi",
    "K": "Dhiffushi, Gaafaru, Gulhi, Guraidhoo, Himmafushi, Huraa, Kaashidhoo, Maafushi, Thulusdhoo",
    "AA": "Bodufolhudhoo, Feridhoo, Himandhoo, Maalhos, Mathiveri, Rasdhoo, Thoddoo, Ukulhas",
    "ADh": "Dhagethi, Dhidhdhoo, Dhigurah, Fenfushi, Hangnameedhoo, Kuburudhoo, Maamigili, Mahibadhoo, Mandhoo, Omadhoo",
    "V": "Felidhoo, Fulidhoo, Keyodhoo, Rakeedhoo, Thinadhoo",
    "M": "Dhiggaru, Kolhufushi, Maduvvari, Mulah, Muli, Naalaafushi, Raimandhoo, Veyvah",
    "F": "Biledhdhoo, Dharaboodhoo, Feeali, Magoodhoo, Nilandhoo",
    "Dh": "Badidhoo, Hulhudheli, Kudahuvadhoo, Maaeboodhoo, Meedhoo, Ribudhoo, Vaani",
    "Th": "Buruni, Dhiyamigili, Gaadhiffushi, Guraidhoo, Hirilandhoo, Kadoodhoo, Kibidhoo, Madifushi, Omadhoo, Thimarafushi, Vandhoo, Veymandoo, Vilufushi",
    "L": "Dhabidhoo, Fonadhoo, Gamu, Hithadhoo, Isdhoo, Kalaidhoo, Kunahandhoo, Maabaidhoo, Maamendhoo, Maavah, Mundoo, Kadhdhoo",
    "GA": "Dhaandhoo, Dhevvadhoo, Gemanafushi, Kanduhulhudhoo, Kodey, Kolamaafushi, Maamendhoo, Nilandhoo, Viligili",
    "GDh": "Fares-Maathodaa, Fiyoari, Gadhdhoo, Hoadedhdhoo, Madaveli, Nadallaa, Rathafandhoo, Thinadhoo, Vaadhoo, Kaadedhdhoo",
    "Gn": "Fuvahmulah",
    "S": "Feydhoo, Hithadhoo, Hulhudhoo, Maradhoo, Maradhoo-Feydhoo, Meedhoo, Gan",
}

# other names for atolls seen in tables and in the MMA database -> code
ATOLL_ALIASES = {
    "republic": "MV", "maldives": "MV", "national": "MV", "total republic": "MV", "republic total": "MV",
    "atolls": "ATL", "all atolls": "ATL", "atolls total": "ATL",
    "male'": "MLE", "malé": "MLE", "male": "MLE", "maale": "MLE", "male' city": "MLE", "malé city": "MLE", "male city": "MLE",
    "male' region": "MLE", "maale region": "MLE", "capital": "MLE",
    "haa alifu": "HA", "haa dhaal": "HDh", "kaafu atoll": "K", "north male'": "K", "alifu alifu": "AA",
    "ari atoll north": "AA", "alifu dhaalu": "ADh", "alif dhaalu": "ADh", "ari atoll south": "ADh",
    "gaafu alifu": "GA", "gaafu dhaal": "GDh", "gnaviyani": "Gn", "fuvahmulah city": "Gn", "seenu": "S",
    "addu": "S", "addu atoll": "S", "addu city": "S",
}
# codes that are too short to trust on their own (single letters): accepted only right after an
# "Atoll / island" heading, or when the island that follows belongs to that atoll
WEAK_CODES = {"N", "R", "B", "K", "V", "M", "F", "L", "S"}


def island_key(name):
    """Spelling-tolerant key: 'Dhiddhoo' = 'Dhidhdhoo', 'Angolhitheemu' = 'Agolhitheemu'."""
    k = re.sub(r"[^a-z]", "", name.lower().replace("'", ""))
    k = k.replace("dhdh", "ddh").replace("thth", "tth")
    k = re.sub(r"n(?=[gdb])", "", k)
    return re.sub(r"(.)\1+", r"\1", k)


def atoll_lookup():
    """Map of lower-case names/codes -> atoll code."""
    m = {}
    for code, name, official, _ in ATOLLS:
        m[code.lower()] = code
        m[name.lower()] = code
        m[official.lower()] = code
        m[name.lower().replace(" city", "")] = code
    m.update(ATOLL_ALIASES)
    return m

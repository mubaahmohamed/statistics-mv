"""
How each series turns into a longer period (month -> quarter -> year), decided per series.

    sum      flow: a total over the period (arrivals, exports, revenue, fish catch, rainfall). Year = sum of months.
    last     stock: a level at a point in time (loans, deposits, assets, debt outstanding, registered resorts).
             Year = the end-of-period value (December, or Q4), never a sum.
    average  a level that is averaged over the period (price indices, interest and exchange rates,
             temperatures, occupancy). Year = mean of the months.
    none     cannot be aggregated from sub-periods: growth rates, inflation, shares of a total, % of GDP,
             averages per unit (average stay). The year figure has to come from the source or be recomputed
             from its parts.

The method comes from, in order:
    1. scripts/warehouse/aggregation_overrides.json: decisions made by hand, by series code;
    2. ALWAYS, CONTEXT, RULES and UNIT_RULES below: patterns on the label, groups, table title and unit (the order
       is in classify()).
A series that matches nothing is "unknown" and is listed in the staging report for review. Every decision
records which rule made it.

stage.py tests the methods against year figures that the sources publish themselves, so a wrong rule shows up
as a mismatch.
"""
import json
import re
from pathlib import Path

OVERRIDES = Path(__file__).resolve().parent / "aggregation_overrides.json"
METHODS = ("sum", "last", "average", "none")

# (rule id, method, pattern on the text in lower case, pattern on unit or None)
# ALWAYS rules are tried on the whole "path › title › label" first: they say a series cannot be aggregated, or the
# source states the method outright. The other RULES are then tried on the label alone, then the table title, then
# the wider path, so the most specific text decides (a "Fisheries" row under "Quarterly Real GDP › GDP at market
# price" is GDP, not a price).
ALWAYS = [
    ("change", "none", r"inflation|growth|% ?change|percent(age)? change|change \(%\)|year[- ]on[- ]year|\byoy\b"
                       r"|annual change|monthly change|change on|change over|change from", None),
    ("share", "none", r"as a % of|% of total|percent(age)? of total|share of|in percent of gdp|% of gdp|to gdp"
                      r"|to gross domestic product|percent of gdp|per capita|density|penetration", None),
    ("per-unit", "none", r"average (length of )?stay|average duration of stay|per tourist|per bed", None),
    ("flow-ratio", "none", r"return on (assets|equity)|interest margin|to gross income|expenses to|"
                           r"to total income|loss ratio|combined ratio|retention ratio|expense ratio", None),
    ("says-eop", "last", r"end[- ]of[- ]period|\(eop\)|end of (year|month|quarter)|\bas at\b|\bas of\b", None),
    ("says-avg", "average", r"period average|\(average\)|\baverage\b(?! (length|duration) of stay)", None),
    # anything in an interest-rate table is a rate, even a row called "Time deposits 3 to 5 years"
    ("rates-table", "average", r"interest rates?\b|\bwair\b|policy rates?|lending rates?|deposit rates?", None),
]
# Tried next, on the table and its groups (deepest first) but not on the row label: a row of a balance-sheet table
# is a stock whatever its label says ("Purchase of fishing gear" under Loans and Advances is a loan, not a purchase).
CONTEXT = [
    ("stock-table", "last", r"loans and advances|assets and liabilities|(corporations?|bank) survey|"
                            r"financial position|balance sheet|outstanding|reserve data template|borrowings of|"
                            r"claims on central government", None),
]
RULES = [
    # --- flows whose names contain stock or price words
    ("debt-flows", "sum", r"disburse|debt service|repayments?|interest payments?|amorti[sz]ation|issuance|issued|"
                          r"\bmatured\b|redemption", None),
    ("national-accounts", "sum", r"\bgdp\b|gross domestic product|gross (value|national)|\bgva\b|value added|"
                                 r"taxes less subsidies|at (market|basic|constant|current) prices?", None),
    ("insurance-flows", "sum", r"premium|claims (settled|paid|incurred)|(gross|net|incurred) claims|reinsurance|"
                               r"underwriting|commission", None),
    # --- levels averaged over the period
    ("index", "average", r"\bindex\b|\bcpi\b|\bppi\b|deflator", None),
    ("rates", "average", r"interest rate|policy rate|repurchase rate|facility interest|mrr rate|lending rate"
                         r"|deposit rate|yield|\bmin\. |\bmax\. |\bavg\. |spread|rate of \d", None),
    # MMA's exchange rates are end of period: MVR per SDR / USD per SDR equals the last daily MVR/USD rate of the
    # month in every month checked (142 of 142), the monthly mean in 42%. Only "MVR per USD (average)" is an
    # average, and says-avg catches it first.
    ("exchange-eop", "last", r"exchange rate|per foreign currency|mvr per|per sdr|\bper usd\b", None),
    ("prices", "average", r"\bprices?\b", None),
    ("weather", "average", r"temperature|humidity|wind speed", None),
    ("occupancy", "average", r"occupancy", None),
    # --- stocks: balance sheets, positions, counts of things that exist
    ("ratio-of-stocks", "last", r"capital to|to risk[- ]weighted|liquid assets|non[- ]?performing loans to|"
                                r"to total (gross )?loans|to total assets|dollari[sz]ation|concentration|"
                                r"loans to deposits|provisions to|equity to|to total invested|leverage", None),
    ("balance-sheet", "last", r"assets|liabilit|deposits?\b|loans and advances|\bloans?\b|claims on|reserves?\b|"
                              r"money\b|currency|monetary base|outstanding|\bdebt\b|net foreign|net domestic|"
                              r"securities|investments?\b|\bt[- ]?bills\b|treasury bills|"
                              r"\bcapital\b(?! (expenditure|account|grants?))|borrowings|holdings|derivatives|"
                              r"balance sheet|guarantee schemes|retained earnings", None),
    ("registered", "last", r"registered|number of (institutions|branches|atms?|automated teller|cards|accounts|"
                           r"borrowers|depositors|loan accounts|deposit accounts|beds|resorts|hotels|vessels|"
                           r"establishments|schools|teachers|employees|staff|vehicles|members)"
                           r"|bed capacity|market capitali[sz]ation|population|inhabitants", None),
    # --- flows: things that happen during the period
    ("trade", "sum", r"exports?|imports?|re-exports", None),
    ("bop", "sum", r"balance of payments|current account|capital account|financial account|direct investment"
                   r"|portfolio investment|remittances|receipts|payments|credit\b|debit\b|errors and omissions",
     None),
    ("fiscal", "sum", r"revenue|expenditure|grants|financing|lending|spending|\btax\b|taxes|subsid|"
                      r"\bfiscal|government finance|cofog", None),
    ("income", "sum", r"income|expenses?\b|profit|earnings|turnover|transactions|traded|result\b", None),
    ("output", "sum", r"output|production|produced|catch|purchas|landings|harvest|generation|consumption|"
                      r"distribution|sales|sold|supplied", None),
    ("tourism", "sum", r"arrivals?|bed ?nights?|departures|flights?|passengers|visitors|tourists", None),
    ("events", "sum", r"births?|deaths?|marriages|divorces|cases|incidents|accidents|offen[cs]es|crimes|"
                      r"arrests|admissions|visits|graduates|applications|approved|authori[sz]ed|"
                      r"rainfall|sunshine|logged", None),
]
# tried last, on the unit alone
UNIT_RULES = [
    ("capacity-unit", "last", None, r"(?i)^(beds|resorts|hotels|guest houses|safari vessels|establishments)$"),
    ("flow-unit", "sum", None, r"(?i)^(tourists|bednights|flights|metric tonnes?|tonnes?)$"),
    ("percent-unit", "average", None, r"(?i)^(percent|%|per cent|basis points)$"),
]


def _compile(rules):
    return [(i, m, re.compile(t) if t else None, re.compile(u) if u else None) for i, m, t, u in rules]


C_ALWAYS, C_CONTEXT, C_RULES, C_UNIT = _compile(ALWAYS), _compile(CONTEXT), _compile(RULES), _compile(UNIT_RULES)
INDEX_UNIT = re.compile(r"(?i)^index$")


def load_overrides(path=OVERRIDES):
    """{source_code: method} from the hand-kept file."""
    if not path.exists():
        return {}
    d = json.loads(path.read_text(encoding="utf-8"))
    out = {}
    for code, v in d.get("series", {}).items():
        if v.get("method") not in METHODS:
            raise ValueError(f"{path.name}: {code}: method must be one of {METHODS}")
        out[code] = v["method"]
    return out


def classify(source_code, label, title, path, unit, overrides):
    """-> (method, rule id), from the series' label, table title, path and unit as published.

    Order: hand overrides; ALWAYS on all the text; unit Index; CONTEXT on the groups and table; RULES on the label,
    then the groups deepest first, then the table title; UNIT_RULES."""
    if source_code in overrides:
        return overrides[source_code], "override"
    label, title, u = (label or "").lower(), (title or "").lower(), (unit or "").strip()
    groups = [g for g in reversed((path or "").lower().split(" › ")) if g]
    context = groups + ([title] if title else [])
    whole = " › ".join([*reversed(context), label])
    for rid, method, tre, _ in C_ALWAYS:
        if tre.search(whole):
            return method, rid
    if INDEX_UNIT.search(u):
        return "average", "index-unit"
    for piece in context:
        for rid, method, tre, _ in C_CONTEXT:
            if tre.search(piece):
                return method, rid
    for piece in [label] + context:
        if piece:
            for rid, method, tre, _ in C_RULES:
                if tre.search(piece):
                    return method, rid
    for rid, method, _, ure in C_UNIT:
        if ure.search(u):
            return method, rid
    return "unknown", None


def aggregate(method, values, n_expected, has_final):
    """Values of the sub-periods of one period, in time order -> the period's value, or None.

    n_expected: number of sub-periods in the period (12 months, 4 quarters, 3 months, days in the month).
    has_final: whether the last sub-period of the period (December, Q4, …) is among the values."""
    if method not in ("sum", "last", "average") or not values:
        return None
    if method == "last":
        return values[-1] if has_final else None
    if len(values) < n_expected:
        return None
    return sum(values) if method == "sum" else sum(values) / len(values)

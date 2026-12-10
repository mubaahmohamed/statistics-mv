"""
Checks the aggregation method of each series (aggregation.py) against figures the sources publish themselves.

Where a source gives both a finer and a coarser figure for the same thing, for example months and the year in
one Yearbook table, or a monthly and an annual MMA series with the same name, we compute the coarse figure from
the fine ones with each method (sum, last, average). Then we see which method reproduces what was published.
A series whose assigned method loses to another method is a candidate for an override.
"""
import re
from calendar import isleap, monthrange
from collections import defaultdict

ORDER = {"D": 0, "M": 1, "Q": 2, "A": 3}
TOL = 0.005            # a computed value "matches" if within 0.5% (published figures are rounded)


def coarse_key(period, freq, coarse):
    """period of frequency freq -> the period of frequency coarse that holds it."""
    y = period[:4]
    if coarse == "A":
        return y
    if coarse == "Q":
        m = int(period[5:7]) if freq in ("M", "D") else None
        return f"{y}-Q{(m - 1) // 3 + 1}" if m else None
    if coarse == "M":
        return period[:7] if freq == "D" else None
    return None


def expected(coarse_period, fine, coarse):
    """-> (number of fine sub-periods in the coarse period, code of the last fine sub-period)."""
    y = int(coarse_period[:4])
    if coarse == "A":
        return {"M": (12, f"{y}-12"), "Q": (4, f"{y}-Q4"), "D": (366 if isleap(y) else 365, f"{y}-12-31")}[fine]
    if coarse == "Q":
        q = int(coarse_period[-1])
        last_m = 3 * q
        return {"M": (3, f"{y}-{last_m:02d}"),
                "D": (sum(monthrange(y, m)[1] for m in range(last_m - 2, last_m + 1)),
                      f"{y}-{last_m:02d}-{monthrange(y, last_m)[1]:02d}")}[fine]
    m = int(coarse_period[5:7])
    return monthrange(y, m)[1], f"{coarse_period}-{monthrange(y, m)[1]:02d}"


def score(fine_vals, coarse_vals, fine, coarse):
    """fine_vals {period: value}, coarse_vals {period: value} -> {method: [matches, tested]}."""
    groups = defaultdict(list)
    for p, v in fine_vals.items():
        k = coarse_key(p, fine, coarse)
        if k in coarse_vals:
            groups[k].append((p, v))
    res = {"sum": [0, 0], "last": [0, 0], "average": [0, 0]}
    for k, pts in groups.items():
        n, final = expected(k, fine, coarse)
        pts.sort()
        if len(pts) != n or pts[-1][0] != final:
            continue                                     # only complete periods are a fair test
        vals = [v for _, v in pts]
        target = coarse_vals[k]
        for method, got in (("sum", sum(vals)), ("last", vals[-1]), ("average", sum(vals) / n)):
            res[method][1] += 1
            res[method][0] += abs(got - target) <= max(abs(target) * TOL, 0.011)
    return res


def norm(text):
    t = (text or "").lower()
    t = re.sub(r"\b(monthly|quarterly|annual|annually|daily|yearly)\b", " ", t)
    return re.sub(r"[^a-z0-9%]+", " ", t).strip()


def check_methods(db):
    series = {r[0]: r[1:] for r in db.execute(
        "SELECT source_code, source, frequency, unit, path, label, aggregation, title FROM series").fetchall()}
    obs = defaultdict(lambda: defaultdict(dict))
    for code, period, pf, value in db.execute(
            "SELECT source_code, period, period_frequency, value FROM observations "
            "WHERE period_frequency IN ('D','M','Q','A')").fetchall():
        obs[code][pf][period] = value

    tests = []          # (fine code, coarse code, fine freq, coarse freq)
    for code, by_f in obs.items():                       # 1. one series holding two frequencies
        fs = sorted(by_f, key=ORDER.get)
        for i, f in enumerate(fs):
            for c in fs[i + 1:]:
                tests.append((code, code, f, c))
    keyed = defaultdict(list)                            # 2. same name and unit, different frequency
    for code, (source, freq, unit, path, label, _, title) in series.items():
        if freq in ORDER:
            keyed[(source, norm(title), norm(path), norm(label), (unit or "").lower())].append((ORDER[freq], code, freq))
    for group in keyed.values():
        group.sort()
        for i, (_, fc, ff) in enumerate(group):
            for _, cc, cf in group[i + 1:]:
                if ff != cf:
                    tests.append((fc, cc, ff, cf))

    results, agree, disagree, untestable = [], 0, 0, 0
    for fc, cc, ff, cf in tests:
        if ff not in obs[fc] or cf not in obs[cc]:
            continue
        res = score(obs[fc][ff], obs[cc][cf], ff, cf)
        tested = max(t for _, t in res.values())
        if not tested:
            untestable += 1
            continue
        rates = {m: round(ok / t, 3) for m, (ok, t) in res.items() if t}
        best = max(rates.values())
        winners = sorted(m for m, r in rates.items() if r == best and r >= 0.8)
        assigned = series[fc][5]
        verdict = ("agrees" if assigned in winners else "no method fits" if not winners else "disagrees")
        agree += verdict == "agrees"
        disagree += verdict == "disagrees"
        results.append(dict(fine=fc, coarse=cc, frequencies=f"{ff}->{cf}", assigned=assigned, periods_tested=tested,
                            match_rate=rates, best=winners, verdict=verdict,
                            name=" › ".join(x for x in (series[fc][3], series[fc][4]) if x)))
    results.sort(key=lambda r: (r["verdict"] != "disagrees", r["verdict"] != "no method fits", r["fine"]))
    return {"pairs_tested": len(results), "agrees": agree, "disagrees": disagree,
            "no_method_fits": len(results) - agree - disagree, "pairs_without_complete_periods": untestable,
            "results": results}

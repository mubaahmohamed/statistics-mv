"""The Data gaps page finds periods missing inside a series' range and writes them as runs (scripts/build_pages.py).
Run: python3 -m unittest discover -s tests -p 'test_*.py'"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from build_pages import Series, gap_runs, period_ord, series_gaps  # noqa: E402


def ords(codes, f):
    return [period_ord(c, f) for c in codes]


def series(*obs):
    s = Series({"series_id": "T.1"})
    s.obs = [(p, f, (0, 0), 0, 0, 1.0, None, p) for p, f in obs]
    return s


class Runs(unittest.TestCase):
    def test_years(self):
        self.assertEqual(gap_runs(ords(["2016", "2022", "2023", "2024"], "A"), "A"), ["2016", "2022–2024"])

    def test_months_in_one_year(self):
        self.assertEqual(gap_runs(ords([f"2021-{m:02d}" for m in range(1, 13)], "M"), "M"), ["Jan–Dec 2021"])

    def test_months_across_years(self):
        self.assertEqual(gap_runs(ords(["2021-11", "2021-12", "2022-01", "2025-09"], "M"), "M"), ["Nov 2021–Jan 2022", "Sep 2025"])

    def test_quarters(self):
        self.assertEqual(gap_runs(ords(["2008-Q1", "2008-Q2", "2008-Q3", "2009-Q4", "2010-Q1"], "Q"), "Q"),
                         ["Q1–Q3 2008", "Q4 2009–Q1 2010"])


class Gaps(unittest.TestCase):
    def test_missing_years_inside_the_range(self):
        (f, lo, hi, miss, span, have), = series_gaps(series(("2020", "A"), ("2021", "A"), ("2025", "A")))
        self.assertEqual((f, lo, hi, span), ("A", 2020, 2025, 6))
        self.assertEqual(gap_runs(miss, f), ["2022–2024"])

    def test_no_gap(self):
        self.assertEqual(series_gaps(series(("2024-01", "M"), ("2024-02", "M"))), [])

    def test_each_frequency_on_its_own_and_daily_left_out(self):
        got = series_gaps(series(("2020", "A"), ("2022", "A"), ("2024-01", "M"), ("2024-02", "M"),
                                 ("2025-01-01", "D"), ("2025-01-05", "D")))
        self.assertEqual([(g[0], gap_runs(g[3], g[0])) for g in got], [("A", ["2021"])])


if __name__ == "__main__":
    unittest.main()

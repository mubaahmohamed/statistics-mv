"""Monthly releases uploaded as published (scripts/releases.py): the MIEG tables and Maldives in Figures.
Run: python3 -m unittest discover -s tests -p 'test_*.py'"""
import json
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import import_data  # noqa: E402
import releases  # noqa: E402

MONTHS = ["January ", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def mieg(path, oct_gdp=9518.2):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for n, title, scale in ((1, "TABLE 1: MONTHLY GROSS DOMESTIC PRODUCT (AT CONSTANT), BY KIND", 1),
                            (2, "TABLE 2:  MONTHLY GROSS DOMESTIC PRODUCT (AT CONSTANT PRICES), SHARES", 1),
                            (3, "TABLE 3:  MONTHLY GROSS DOMESTIC PRODUCT (AT CONSTANT PRICES), GROWTH", 1)):
        ws = wb.create_sheet(f"Table {n}")
        ws.append([title])
        ws.append(["(In Million MVR , at 2019 constant prices) "])
        years = ["ISIC", "Industry / Economic Activity"]
        months = [None, None]
        for y, k in ((2025, 12), (2026, 10)):
            years += [y] + [None] * (k - 1)          # a merged year cell: only its first column holds the year
            months += MONTHS[:k]
        ws.append(years)
        ws.append(months)
        gdp = [None if n == 3 and i < 12 else 100 + i for i in range(22)]
        gdp[-1] = oct_gdp if n == 1 else 4.92 if n == 3 else 100
        ws.append([None, "GDP at Market price"] + gdp)
        ws.append(["I", "Accommodation and food services "] + [10 + i for i in range(22)])
        ws.append([None, "Source: Maldives Bureau of Statistics,"])
    wb.save(path)


def mif(path, sheet="Feb 2022", fish="9.1"):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    hdr = [None, None, None, "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
           "Jan", "Feb", None, "workings", 77]
    ws.append(["Maldives in Figures\nMonthly Statistics \nFebruary 2022"])
    ws.append([])
    ws.append([None, None, None, 2021] + [None] * 11 + [2022])
    ws.append(hdr)
    ws.append([None, "1. TOURISM "])
    ws.append([None, "1.1  Tourist arrivals"] + [None] + list(range(1000, 1014)) + [None, 5, 6])
    ws.append([None, None, "1.1.1   % Chn in Arrivals - monthly"] + ["#DIV/0!"] * 14)
    ws.append([None, "1.3  Registered Bed capacity (Numbers)"] + [None] + [500] * 14)
    ws.append([None, "3.  PUBLIC FINANCE ( In million MVR)"])
    ws.append(hdr[:5] + [datetime(2021, 11, 1)] + hdr[6:])      # a broken header cell: months come from the first
    ws.append([None, None, "3.2  Total Expenditure "] + [200] * 13 + ["NA"])
    ws.append([None, None, "Admin & Operative Expenses"] + [50] * 14)
    ws.append([None, None, "       - Subsidies"] + [5] * 14)
    ws.append([None, "4. EXTERNAL TRADE (In million MVR)"])
    ws.append([None, "4.1  Exports "] + [None] + [10] * 14)
    ws.append([None, None, "4.1  Fisheries Products"] + [8] * 14)
    ws.append([None, None, "% share-  Food and beverages"] + [0.2] * 14)
    ws.append([None, "5. FISHERIES"])
    ws.append([None, "5.1  Fish purchases ('000 MTs)"] + [None] + [fish] * 14)
    ws.append([None, "10. CRIMES"])
    ws.append([None, None, "Thefts"] + [3] * 14)
    ws.append([None, "(*)", "Indicates if the percentage"])
    wb.create_sheet("Workings").append(["Maldives in Figures", 1, 2, 3])
    wb.save(path)


def load(path):
    return openpyxl.load_workbook(path, data_only=True, read_only=True)


class Releases(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def series(self, rows):
        out = {}
        for _, r in rows:
            out.setdefault((r["table"], r["name"]), {})[r["period"]] = r["value"]
        return out

    def test_detect(self):
        mieg(self.dir / "a.xlsx")
        mif(self.dir / "b.xlsx")
        import_data.write_templates(self.dir)
        self.assertEqual(releases.detect(load(self.dir / "a.xlsx")), "mieg")
        self.assertEqual(releases.detect(load(self.dir / "b.xlsx")), "mif")
        self.assertIsNone(releases.detect(load(self.dir / "template.xlsx")))

    def test_mieg_levels_and_growth(self):
        mieg(self.dir / "m.xlsx")
        rows = releases.rows(load(self.dir / "m.xlsx"), "m.xlsx")
        s = self.series(rows)
        self.assertEqual(set(t for t, _ in s), {"Monthly GDP (MIEG)", "Monthly GDP growth (MIEG)"})   # not Table 2
        lv = s[("Monthly GDP (MIEG)", "GDP at Market price")]
        self.assertEqual(lv["2025-01"], 100)
        self.assertEqual(lv["2026-01"], 112)                    # the merged 2026 cell carries over its months
        self.assertEqual(lv["2026-10"], 9518.2)
        self.assertEqual(len(lv), 22)
        gr = s[("Monthly GDP growth (MIEG)", "GDP at Market price")]
        self.assertEqual(min(gr), "2026-01")                    # the empty first year is skipped
        self.assertEqual(gr["2026-10"], 4.92)
        self.assertIn(("Monthly GDP (MIEG)", "Accommodation and food services"), s)
        self.assertTrue(all(r["frequency"] == "M" and r["theme"] == "National Accounts" for _, r in rows))

    def test_mif(self):
        mif(self.dir / "f.xlsx")
        rows = releases.rows(load(self.dir / "f.xlsx"), "f.xlsx")
        s = self.series(rows)
        arr = s[("Maldives in Figures: Tourism", "Tourist arrivals")]
        self.assertEqual(arr["2021-01"], 1000)
        self.assertEqual(arr["2022-02"], 1013)
        self.assertEqual(len(arr), 14)                          # the workings to the right are not read
        self.assertNotIn(("Maldives in Figures: Tourism", "% Chn in Arrivals - monthly"), s)    # #DIV/0! only
        self.assertIn(("Maldives in Figures: Tourism", "Registered Bed capacity"), s)
        pf = s[("Maldives in Figures: Public finance", "Total Expenditure")]
        self.assertEqual(max(pf), "2022-01")                    # 'NA' skipped
        self.assertEqual(pf["2021-03"], 200)                    # months from the first header, not the broken one
        self.assertIn(("Maldives in Figures: Public finance", "Admin & Operative Expenses: Subsidies"), s)
        self.assertIn(("Maldives in Figures: External trade", "Fisheries Products"), s)
        self.assertFalse(any("share" in n for _, n in s))
        self.assertEqual(s[("Maldives in Figures: Fisheries", "Fish purchases")]["2021-01"], 9.1)
        self.assertFalse(any("Thefts" in n for _, n in s))      # a section the reader doesn't know
        units = {r["name"]: r["unit"] for _, r in rows}
        self.assertEqual(units["Tourist arrivals"], "Number")
        self.assertEqual(units["Total Expenditure"], "MVR million")
        self.assertEqual(units["Fish purchases"], "'000 tonnes")
        themes = {r["table"]: r["theme"] for _, r in rows}
        self.assertEqual(themes["Maldives in Figures: External trade"], "Foreign Trade & Balance of Payments")

    def test_mif_sheet_name_must_match_its_months(self):
        mif(self.dir / "f.xlsx", sheet="Mar 2022")
        with self.assertRaises(ValueError):
            releases.rows(load(self.dir / "f.xlsx"), "f.xlsx")

    def test_next_month_updates_the_same_series(self):
        data = self.dir / "data"
        (data / "manual").mkdir(parents=True)
        mif(self.dir / "jan.xlsx")
        report, errors = import_data.run([self.dir / "jan.xlsx"], data=data, today=date(2022, 3, 1))
        self.assertEqual(errors, [])
        files = sorted((data / "manual" / "series").glob("*.json"))
        before = {f.name: f.read_text() for f in files}
        # the same file again: nothing changes
        report, errors = import_data.run([self.dir / "jan.xlsx"], data=data, today=date(2022, 4, 1))
        self.assertEqual(errors, [])
        self.assertIn("rows: 0", report)
        self.assertEqual({f.name: f.read_text() for f in sorted((data / "manual" / "series").glob("*.json"))}, before)
        # a revised figure: replaced in the same series, logged
        mif(self.dir / "rev.xlsx", fish="9.4")
        report, errors = import_data.run([self.dir / "rev.xlsx"], data=data, today=date(2022, 4, 1))
        self.assertEqual(errors, [])
        self.assertIn("new series: 0", report)
        after = sorted((data / "manual" / "series").glob("*.json"))
        self.assertEqual([f.name for f in after], [f.name for f in files])
        fish = next(json.loads(f.read_text()) for f in after if json.loads(f.read_text())["label"] == "Fish purchases")
        self.assertEqual({p["value"] for p in fish["data"]}, {9.4})
        self.assertIn(",correct,", (data / "manual" / "imports.csv").read_text())


if __name__ == "__main__":
    unittest.main()

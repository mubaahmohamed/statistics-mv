"""The Google tag (GA_MEASUREMENT_ID) in scripts/build_pages.py: none without an ID; on public pages and the coming
soon page (with its security policy) when set; never on the admin portal.
Run: python3 -m unittest discover -s tests -p 'test_*.py'"""
import importlib
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))


def load(ga_id):
    if ga_id:
        os.environ["GA_MEASUREMENT_ID"] = ga_id
    else:
        os.environ.pop("GA_MEASUREMENT_ID", None)
    import build_pages
    return importlib.reload(build_pages)


class GoogleTag(unittest.TestCase):
    def tearDown(self):
        load("")

    def test_no_id_no_tag(self):
        bp = load("")
        self.assertNotIn("googletagmanager", bp._page("T", "<p>x</p>", "d", "/about/", "2026-01-01"))
        self.assertNotIn("googletagmanager", bp.strict_csp("<html><head></head></html>"))

    def test_with_id(self):
        bp = load("G-TEST1234")
        doc = bp._page("T", "<p>x</p>", "d", "/about/", "2026-01-01")
        self.assertIn('<meta name="ga-id" content="G-TEST1234">', doc)
        self.assertIn("https://www.googletagmanager.com/gtag/js?id=G-TEST1234", doc)
        self.assertNotIn("googletagmanager", bp._page("A", "<p>x</p>", "d", "/admin/", "2026-01-01"))
        soon = bp.strict_csp("<html><head></head></html>")
        self.assertIn("gtag/js?id=G-TEST1234", soon)
        self.assertIn("connect-src 'self' https://www.googletagmanager.com", soon)

    def test_bad_id_stops_the_build(self):
        with self.assertRaises(SystemExit):
            load('G-x"><script>')


if __name__ == "__main__":
    unittest.main()

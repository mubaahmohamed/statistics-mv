"""An API source's key must never follow a redirect to another site or to plain http (scripts/api_sources.py).
Run: python3 -m unittest discover -s tests -p 'test_*.py'"""
import http.server
import sys
import threading
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import api_sources  # noqa: E402
from import_data import Rejected  # noqa: E402

SENTINEL = "SENTINEL-KEY-123"


class Redirects(unittest.TestCase):
    def setUp(self):
        self.seen = []
        seen = self.seen

        class Other(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.headers.get("X-Api-Key"))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"[]")

            def log_message(self, *a):
                pass

        self.other = http.server.HTTPServer(("127.0.0.1", 0), Other)
        target = f"http://127.0.0.1:{self.other.server_port}/x"

        class First(Other):
            def do_GET(self):
                self.send_response(302)
                self.send_header("Location", target)
                self.end_headers()

        self.first = http.server.HTTPServer(("127.0.0.1", 0), First)
        for s in (self.first, self.other):
            threading.Thread(target=s.serve_forever, daemon=True).start()

    def tearDown(self):
        for s in (self.first, self.other):
            s.shutdown()
            s.server_close()

    def test_key_not_sent_over_a_redirect_to_http(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.first.server_port}/")
        req.add_header("X-Api-Key", SENTINEL)
        req.add_unredirected_header("X-Statistics-Mv-Keyed", "1")
        with self.assertRaises(Rejected):
            api_sources._OPENER.open(req, timeout=5)
        self.assertEqual(self.seen, [])

    def test_https_redirects(self):
        h = api_sources._SafeRedirect()
        keyed = urllib.request.Request("https://api.example.org/a")
        keyed.add_header("X-Api-Key", SENTINEL)
        keyed.add_unredirected_header("X-Statistics-Mv-Keyed", "1")
        with self.assertRaises(Rejected):                     # another site: refused before any request
            h.redirect_request(keyed, None, 302, "Found", {}, "https://evil.example.net/a")
        with self.assertRaises(Rejected):                     # same host, another port
            h.redirect_request(keyed, None, 302, "Found", {}, "https://api.example.org:8443/a")
        same = h.redirect_request(keyed, None, 302, "Found", {}, "https://API.example.org/b")
        self.assertEqual(same.full_url, "https://API.example.org/b")
        with self.assertRaises(Rejected):                     # then on to another site: still refused
            h.redirect_request(same, None, 302, "Found", {}, "https://evil.example.net/c")
        plain = urllib.request.Request("https://api.example.org/a")   # no key: another https site is fine
        self.assertIsNotNone(h.redirect_request(plain, None, 302, "Found", {}, "https://cdn.example.net/a"))

    def test_fetch_refuses_http(self):
        with self.assertRaises(Rejected):
            api_sources.fetch({"url": "http://example.org/"})


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""
Read the API sources connected in the admin portal (public/data/manual/sources.json) into the importer's inbox.

Each source is a web address that returns JSON or CSV, and says which fields hold the period and the value, and
which series the figures belong to: a source line ("mma-10", "mbs-…", a source ID "SRC.MMA.00012", or a hand-entered
series "man-…"), or a new series (theme, table, name, unit, frequency, source, place). For every source this writes
the figures that are new or changed into public/data/manual/inbox/api-<source>-<time>.csv, in the template's columns
(add for a new period, correct for a changed figure); the "Import data" step then checks and saves them like any
other file, so the database, the data warehouse and the site are rebuilt with them.

sources.json:
    {"sources": [{"id": "tourism-arrivals", "name": "Tourism arrivals API", "enabled": true,
                  "url": "https://example.org/api/arrivals", "format": "json",       (json | csv)
                  "records": "data.items",          (JSON: where the list of records is; empty: the top level)
                  "period": "month", "value": "arrivals",      (the fields)
                  "series": "mma-10",               (or "new": {"theme": ..., "table": ..., "name": ..., "unit": ...,
                                                               "frequency": "M", "source": ..., "place": "MV"})
                  "header": "X-Api-Key", "secret": "API_SOURCE_TOURISM"}]}   (optional: a key, kept as a GitHub secret)

Usage:  python3 scripts/api_sources.py [--only ID] [--dry-run]
A source's key is read from the environment variable named by "secret", or from SOURCE_SECRETS (a JSON object of
secrets, as the workflow passes them). Keys are never written anywhere.
"""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_data import (COLUMNS, FREQ_WORDS, MANUAL, Catalogue, Rejected, new_series_key, parse_period,  # noqa: E402
                         parse_value, text)

CONFIG = MANUAL / "sources.json"
MAX_BYTES = 20 * 1024 * 1024
ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")


def load(path=None):
    path = path or CONFIG
    return json.loads(path.read_text(encoding="utf-8")).get("sources", []) if path.exists() else []


SECRET_PREFIX = "API_SOURCE_"     # only keys made for API sources: never MMA_API_TOKEN, GITHUB_TOKEN or the runner's own


def secret(name):
    if not name or not re.fullmatch(SECRET_PREFIX + r"[A-Z0-9_]+", str(name)):
        return ""
    if os.environ.get(name):
        return os.environ[name]
    try:
        return json.loads(os.environ.get("SOURCE_SECRETS") or "{}").get(name, "")
    except ValueError:
        return ""


def _origin(url):
    p = urllib.parse.urlsplit(url)
    return p.scheme.lower(), (p.hostname or "").lower(), p.port or (443 if p.scheme.lower() == "https" else 80)


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Python passes every header of a request, a key included, on to wherever a redirect points: another site, or
    plain http. So: redirects go to https only, and a request with a key may only be redirected on its own site."""
    max_redirections = 5

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise Rejected("the address redirected to a page that is not https://")
        # urllib stores header names as str.capitalize()
        if req.get_header("X-statistics-mv-keyed") and _origin(newurl) != _origin(req.full_url):
            raise Rejected("the address redirected to another site; the key is not sent there")
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and req.get_header("X-statistics-mv-keyed"):
            new.add_unredirected_header("X-Statistics-Mv-Keyed", "1")    # still keyed at the next redirect
        return new


_OPENER = urllib.request.build_opener(_SafeRedirect)


def fetch(src):
    if not str(src.get("url", "")).startswith("https://"):
        raise Rejected("the address must start with https://")
    req = urllib.request.Request(src["url"], headers={"User-Agent": "statistics-mv-importer",
                                                      "Accept": "application/json, text/csv, */*"})
    if src.get("header"):
        key = secret(src.get("secret"))
        if not key:
            raise Rejected(f"the secret {src.get('secret')!r} is not set, or its name does not start with {SECRET_PREFIX}"
                           " (GitHub: Settings → Secrets → Actions)")
        req.add_header(src["header"], key)
        req.add_unredirected_header("X-Statistics-Mv-Keyed", "1")     # a marker for _SafeRedirect, never forwarded
    with _OPENER.open(req, timeout=60) as r:
        body = r.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise Rejected("the answer is larger than 20 MB")
    return body.decode("utf-8-sig", errors="replace")


def records(src, body):
    """the answer -> [{field: value}] (the same rules as records() in functions/_lib/data.js)"""
    if src.get("format", "json") == "csv":
        try:
            dialect = csv.Sniffer().sniff(body[:4096], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.reader(io.StringIO(body), dialect))
        return [dict(zip([c.strip() for c in rows[0]], r)) for r in rows[1:] if any(c.strip() for c in r)] if rows else []
    try:
        doc = json.loads(body)
    except ValueError:
        raise Rejected("the answer is not JSON") from None
    for part in [p for p in str(src.get("records") or "").split(".") if p]:
        if isinstance(doc, list) and part.isdigit() and int(part) < len(doc):
            doc = doc[int(part)]
        else:
            doc = doc.get(part) if isinstance(doc, dict) else None
    if not isinstance(doc, list):
        raise Rejected(f"no list of records at {src.get('records') or 'the top level'!r}")
    return [r for r in doc if isinstance(r, dict)]


def field(rec, name):
    v = rec
    for part in str(name).split("."):
        v = v.get(part) if isinstance(v, dict) else None
    return v


def rows_for(src, recs, cat, corrections):
    """-> (template rows of the new or changed figures, skipped-record messages)"""
    note = f"{src.get('name') or src['id']} (API: {src['url'].split('?')[0]})"
    out, skipped = [], []
    if src.get("series"):
        code = cat.code(src["series"])
        doc = cat.doc(code)
        freq = cat.frequency(doc)
        base = {"series": src["series"]}
    else:
        base = {k: text((src.get("new") or {}).get(k)) for k in ("theme", "table", "name", "unit", "frequency", "source", "place")}
        theme, table, name, freq, place = new_series_key(base)
        code = "man-" + hashlib.sha1("|".join([theme, table, name, freq, place or ""]).lower().encode()).hexdigest()[:10]
        try:                                       # imported before: compare with what it has
            doc = cat.doc(code)
        except Rejected:
            doc = {"data": []}
    seen = set()
    for i, rec in enumerate(recs, 1):
        try:
            period = parse_period(field(rec, src["period"]), freq)
            value = parse_value(field(rec, src["value"]))
        except Rejected as e:
            skipped.append(f"record {i}: {e}")
            continue
        if period in seen:
            skipped.append(f"record {i}: {period} is given twice; the first is used")
            continue
        seen.add(period)
        fixed = corrections.get((code, period))
        now = (None if fixed["action"] == "delete" else fixed["value"]) if fixed else Catalogue.published(doc, period)
        if now is not None and abs(float(now) - value) <= 1e-9 * max(1.0, abs(value)):
            continue                               # unchanged
        out.append({**base, "action": "add" if now is None else "correct", "period": period, "value": value, "note": note})
    return out, skipped


def run(only=None, dry=False, now=None, config=None):
    srcs = [s for s in load(config) if (s.get("id") == only if only else s.get("enabled", True))]
    if only and not srcs:
        print(f"no source {only!r} in sources.json", file=sys.stderr)
        return 1, {}
    cat = Catalogue()
    cf = MANUAL / "corrections.json"
    corr = {(e["series"], e["period"]): e for e in json.loads(cf.read_text(encoding="utf-8"))["corrections"]} if cf.exists() else {}
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%d-%H%M")
    summary, failed = {}, 0
    for src in srcs:
        sid = str(src.get("id", ""))
        if not ID.match(sid):
            print(f"skipped a source with a bad id {sid!r}", file=sys.stderr)
            continue
        try:
            rows, skipped = rows_for(src, records(src, fetch(src)), cat, corr)
        except (Rejected, OSError, KeyError, ValueError) as e:
            failed += 1
            summary[sid] = {"error": str(e)}
            print(f"{sid}: {e}", file=sys.stderr)
            continue
        summary[sid] = {"rows": len(rows), "skipped": skipped[:20]}
        print(f"{sid}: {len(rows)} new or changed figure(s)" + (f", {len(skipped)} record(s) skipped" if skipped else ""))
        for s in skipped[:20]:
            print("   " + s)
        if rows and not dry:
            f = MANUAL / "inbox" / f"api-{sid}-{stamp}.csv"
            f.parent.mkdir(parents=True, exist_ok=True)
            with f.open("w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
                w.writeheader()
                w.writerows(rows)
    changed = any(v.get("rows") for v in summary.values()) and not dry
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
            fh.write(f"changed={'true' if changed else 'false'}\n")
    return (1 if srcs and failed == len(srcs) else 0), summary


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--only", help="one source (its id), even if it is paused")
    ap.add_argument("--dry-run", action="store_true", help="fetch and compare, write nothing")
    a = ap.parse_args()
    return run(a.only, a.dry_run)[0]


if __name__ == "__main__":
    sys.exit(main())

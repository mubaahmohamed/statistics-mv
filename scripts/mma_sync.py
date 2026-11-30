#!/usr/bin/env python3
"""
Sync time series from the MMA Statistics API into static JSON files for statistics.mv.

Run it every hour (GitHub Actions does this, see .github/workflows/sync-mma.yml).
Only series whose data changed are rewritten, and updates.json logs what changed. The website then reads the JSON
files it writes, so your API token never reaches visitors' browsers.

Usage:
    export MMA_API_TOKEN="your-token-here"      # never commit the token to git
    python3 mma_sync.py                        # uses series.json next to this file
    python3 mma_sync.py --config series.json --out ../public/data

Needs only the Python standard library (3.9+).
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://database.mma.gov.mv/api/series"
BATCH = 10            # MMA terms: max 10 series per page per request
MIN_INTERVAL = 1.1    # MMA terms: max 60 requests per minute -> stay just under
TERMS_URL = "https://database.mma.gov.mv/api/terms"

_last_call = 0.0


def get(url, token, retries=3):
    """GET a URL with the bearer token, respecting the rate limit and retrying on errors."""
    global _last_call
    for attempt in range(1, retries + 1):
        wait = MIN_INTERVAL - (time.monotonic() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "User-Agent": "statistics.mv-sync/1.0",
        })
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                sys.exit(f"Token rejected by MMA (HTTP {e.code}). Check MMA_API_TOKEN.")
            if e.code == 429 or e.code >= 500:
                time.sleep(10 * attempt)   # back off, then retry
                continue
            raise
        except urllib.error.URLError:
            time.sleep(5 * attempt)
    raise RuntimeError(f"Failed after {retries} attempts: {url}")


def fetch_series(ids, token):
    """Fetch series in batches of 10, following pagination links."""
    out = {}
    for i in range(0, len(ids), BATCH):
        chunk = ids[i:i + BATCH]
        url = BASE + "?" + urllib.parse.urlencode({"ids": ",".join(str(x) for x in chunk)})
        while url:
            page = get(url, token)
            for s in page.get("data", []):
                out[s["id"]] = s
            url = (page.get("links") or {}).get("next")
        # The docs don't say how to separate several ids. If the batch call didn't
        # return every series, fetch the missing ones one at a time (the documented form).
        for x in [x for x in chunk if x not in out]:
            page = get(BASE + "?" + urllib.parse.urlencode({"ids": x}), token)
            for s in page.get("data", []):
                out[s["id"]] = s
            if x not in out:
                print(f"  warning: no data returned for id {x}", file=sys.stderr)
    return out


def tidy(s, meta):
    """Keep what the website needs, plus attribution."""
    points = sorted(
        ({"date": p["date"], "value": p["amount"]} for p in s.get("data", []) if p.get("amount") is not None),
        key=lambda p: p["date"],
    )
    return {
        "id": s["id"],
        "name": meta.get("name") or s.get("name"),
        "category": meta.get("category") or (s.get("path") or [s.get("sector", "Other")])[0],
        "path": s.get("path", []),
        "unit": meta.get("unit") or s.get("unit", ""),
        "frequency": s.get("frequency", ""),
        "is_int": s.get("is_int", False),
        "discontinued": s.get("is_latest_missing", False),
        "source": s.get("source", []),
        "attribution": "Data: Maldives Monetary Authority Statistics Database (" + ", ".join(s.get("source", [])) + ")",
        "terms": TERMS_URL,
        "last_updated_at": s.get("last_updated_at"),
        "data": points,
    }


def main():
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=here / "series.json", type=Path)
    ap.add_argument("--out", default=here.parent / "public" / "data", type=Path)
    args = ap.parse_args()

    token = os.environ.get("MMA_API_TOKEN")
    if not token:
        sys.exit("Set the MMA_API_TOKEN environment variable first.")

    config = json.loads(args.config.read_text(encoding="utf-8"))
    wanted = {int(s["id"]): s for s in config["series"]}
    print(f"Fetching {len(wanted)} series from MMA…")
    raw = fetch_series(list(wanted), token)

    series_dir = args.out / "series"
    series_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    catalog, changed = [], []
    for sid, meta in wanted.items():
        if sid not in raw:
            continue
        rec = tidy(raw[sid], meta)
        path = series_dir / f"{sid}.json"
        old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        # "updated_at" = when this series last changed: MMA's own timestamp if the API gives one,
        # otherwise the time this script first saw the new data. Kept as-is when nothing changed.
        old_core = {k: v for k, v in (old or {}).items() if k != "updated_at"}
        if old is not None and old_core == rec:
            rec["updated_at"] = old.get("updated_at") or rec.get("last_updated_at") or now
        else:
            rec["updated_at"] = rec.get("last_updated_at") or now
        if old != rec:                                    # only touch files whose data really changed
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(rec, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            tmp.replace(path)                             # atomic swap: site never reads a half file
            what = "new series" if old is None else describe_change(old["data"], rec["data"])
            changed.append({"id": sid, "name": rec["name"], "category": rec["category"], "change": what, "at": rec["updated_at"]})
            print(f"  updated {sid}: {rec['name']} — {what}")
        catalog.append({k: rec[k] for k in ("id", "name", "category", "path", "unit", "frequency", "discontinued", "updated_at")}
                       | {"first": rec["data"][0]["date"] if rec["data"] else None,
                          "last": rec["data"][-1]["date"] if rec["data"] else None})

    if changed or not (args.out / "catalog.json").exists():
        (args.out / "catalog.json").write_text(json.dumps({
            "generated_at": now,
            "terms": TERMS_URL,
            "series": sorted(catalog, key=lambda c: (c["category"], c["name"])),
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        # Keep a running log of updates for a "Latest updates" section on the site.
        log_path = args.out / "updates.json"
        log = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else []
        log = (changed + log)[:200]
        log_path.write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"Done. {len(changed)} of {len(catalog)} series changed.")
    # Tell GitHub Actions whether anything changed, so it only commits and deploys when needed.
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as f:
            f.write(f"changed={'true' if changed else 'false'}\ncount={len(changed)}\n")


def describe_change(old_pts, new_pts):
    """Short human description: new periods added and/or past values revised."""
    o = {p["date"]: p["value"] for p in old_pts}
    n = {p["date"]: p["value"] for p in new_pts}
    added = sorted(set(n) - set(o))
    revised = [d for d in n if d in o and n[d] != o[d]]
    parts = []
    if added:
        parts.append(f"{len(added)} new period{'s' if len(added) > 1 else ''} (latest {added[-1]})")
    if revised:
        parts.append(f"{len(revised)} value{'s' if len(revised) > 1 else ''} revised")
    return ", ".join(parts) or "details updated"


if __name__ == "__main__":
    main()

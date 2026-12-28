"""Write extras.json for the Laravel site: the two things it cannot work out from the statistics database itself.

    island_types   {island id: [category, usage]}: residential, tourism, industrial... from the island register
                   (public/data/reference/IslandList_*.csv), matched by scripts/warehouse/places.py
    updates        {series ID: [date, kind]}: when each series' figures last changed, from the revision history
                   (public/data/history/*.parquet; needs duckdb). kind is "sync" or "edition".

Both come from the same functions scripts/build_pages.py uses (island_types(), last_updates()), so the Laravel pages
match the static ones. Run after build_db.py; the data deploy uploads the file next to the database. Without it the
Laravel site falls back to the database's own island kinds and shows no "last updated" dates.

    python3 scripts/site_extras.py --db dist/db/statistics.db --out dist/db/extras.json
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_pages  # noqa: E402


def extras(db_path, data):
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    atolls = {r["id"]: dict(r) for r in db.execute("SELECT * FROM atolls ORDER BY id")}
    islands = {r["id"]: dict(r) for r in db.execute("SELECT * FROM islands ORDER BY name")}
    kinds = build_pages.island_types(atolls, islands)
    shown = {r[0] for r in db.execute("SELECT series_id FROM series")}
    updates = {k: v for k, v in build_pages.last_updates(data).items() if k in shown}   # the site's series only
    return {"island_types": {str(i): list(k) for i, k in sorted(kinds.items())},
            "updates": {sid: [day.isoformat(), kind] for sid, (day, kind) in sorted(updates.items())}}


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--db", type=Path, default=ROOT / "dist" / "db" / "statistics.db")
    ap.add_argument("--out", type=Path, default=ROOT / "dist" / "db" / "extras.json")
    ap.add_argument("--data", type=Path, default=ROOT / "public" / "data")
    a = ap.parse_args()
    x = extras(a.db, a.data)
    a.out.write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{a.out}: {len(x['island_types'])} island types, {len(x['updates'])} series update dates")


if __name__ == "__main__":
    main()

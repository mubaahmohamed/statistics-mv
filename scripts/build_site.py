#!/usr/bin/env python3
"""
Assemble the deployable website in dist/ (Cloudflare Pages build command: python3 scripts/build_site.py,
output directory: dist).

    dist/assets/...           every file in public/ except the raw data folders (site.css, series.js, search.js)
    dist/index.html, dist/theme/<CODE>/, dist/series/<ID>/ (+ data.json), dist/search/, dist/about/, dist/privacy/,
    dist/404.html, dist/sitemap.xml: the pages, built from the database (scripts/build_pages.py)
    dist/warehouse/           the data warehouse downloads: Parquet, CSV, manifest and their page (needs duckdb)
    dist/db/                  the database: chunks for the browser, tree.json, config.json,
                              statistics.db.gz (download, left out once it passes 24 MiB). The uncompressed .db is left out
                              because hosts limit single files to 25 MiB.

Only a few dozen files are deployed, well under the 20,000-file limit of the free plan.
"""
import shutil
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
dist = root / "dist"
if dist.exists():
    shutil.rmtree(dist)
shutil.copytree(root / "public", dist, ignore=shutil.ignore_patterns("data", "db", "*.tmp"))
subprocess.run([sys.executable, str(root / "scripts" / "build_db.py"), "--data", str(root / "public" / "data"),
                "--out", str(dist / "db")], check=True)
# the pages: home, themes, one per series, search (scripts/build_pages.py), from the database just built
subprocess.run([sys.executable, str(root / "scripts" / "build_pages.py"), "--db", str(dist / "db" / "statistics.db"),
                "--out", str(dist), "--data", str(root / "public" / "data")], check=True)
(dist / "db" / "statistics.db").unlink()
gz = dist / "db" / "statistics.db.gz"
if gz.exists() and gz.stat().st_size > 24 * 1024 * 1024:     # the site reads the 10 MB chunks; the download is optional
    gz.unlink()
    print("note: statistics.db.gz left out (over 24 MiB); the website does not need it")
# the data warehouse downloads (dist/warehouse): need duckdb (requirements.txt). Without it the site still deploys.
try:
    import duckdb  # noqa: F401
    wh = root / "scripts" / "warehouse"
    subprocess.run([sys.executable, str(wh / "build.py"), "--rebuild"], check=True)
    subprocess.run([sys.executable, str(wh / "export.py"), "--out", str(dist / "warehouse")], check=True)
except ImportError:
    print("note: duckdb is not installed, so the data downloads (dist/warehouse) were left out")
files = [p for p in dist.rglob("*") if p.is_file()]
big = [p for p in files if p.stat().st_size > 25 * 1024 * 1024]
print(f"dist/ ready: {len(files)} files, {sum(p.stat().st_size for p in files) / 1048576:.1f} MB")
if big:
    sys.exit(f"Files over 25 MiB: {big}")

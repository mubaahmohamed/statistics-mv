#!/usr/bin/env python3
"""
Assemble the deployable website in dist/ (Cloudflare Pages build command: python3 scripts/build_site.py,
output directory: dist).

    dist/index.html, dist/... every file in public/ except the raw data folders
    dist/db/                  the database: chunks for the browser, tree.json, config.json,
                              statistics.db.gz (download). The uncompressed .db is left out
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
(dist / "db" / "statistics.db").unlink()
files = [p for p in dist.rglob("*") if p.is_file()]
big = [p for p in files if p.stat().st_size > 25 * 1024 * 1024]
print(f"dist/ ready: {len(files)} files, {sum(p.stat().st_size for p in files) / 1048576:.1f} MB")
if big:
    sys.exit(f"Files over 25 MiB: {big}")

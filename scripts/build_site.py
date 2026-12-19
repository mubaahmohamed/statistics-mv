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
import os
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
# "Coming soon" mode: while the Pages variable COMING_SOON is set (to anything), the deployed site is only the coming
# soon page (site/coming-soon.html) at / and at every other address, plus the privacy policy and the admin portal.
# Remove the variable and redeploy to publish the full site. Set it for Production only, so preview deployments
# (*.pages.dev) still show the full site.
if os.environ.get("COMING_SOON", "").strip():
    soon = (dist / "coming-soon" / "index.html").read_text(encoding="utf-8").replace('<meta name="robots" content="noindex">\n', "", 1)
    keep = {"assets", "admin", "privacy", "search.json", "_headers", "_routes.json", "_redirects"}   # search.json: the admin portal's series names
    for p in dist.iterdir():
        if p.name not in keep:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    (dist / "index.html").write_text(soon, encoding="utf-8")
    (dist / "404.html").write_text(soon, encoding="utf-8")
    (dist / "robots.txt").write_text("User-agent: *\nAllow: /\nDisallow: /admin/\n", encoding="utf-8")
    files = [p for p in dist.rglob("*") if p.is_file()]
    print(f"COMING_SOON is set: dist/ is the coming soon page only ({len(files)} files)")
    sys.exit(0)
# the data warehouse downloads (dist/warehouse): need duckdb (requirements.txt). Without it the site still deploys.
try:
    import duckdb  # noqa: F401
    wh = root / "scripts" / "warehouse"
    subprocess.run([sys.executable, str(wh / "build.py"), "--rebuild"], check=True)
    subprocess.run([sys.executable, str(wh / "export.py"), "--out", str(dist / "warehouse")], check=True)
except ImportError:
    print("note: duckdb is not installed, so the data downloads (dist/warehouse) were left out")
# The test copy of the site (test.statistics.mv, deployed by .github/workflows/deploy-test.yml with TEST_SITE set):
# the full site, with a "Test version" strip on every page (scripts/build_pages.py), hidden from search engines and
# without the admin portal (the admin works only at admin.statistics.mv, behind Cloudflare Access).
if os.environ.get("TEST_SITE", "").strip():
    shutil.rmtree(dist / "admin", ignore_errors=True)
    (dist / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    hdr = dist / "_headers"
    rules = hdr.read_text(encoding="utf-8")
    if "\n/*\n" not in "\n" + rules:
        sys.exit("TEST_SITE: no /* block in _headers")
    hdr.write_text(("\n" + rules).replace("\n/*\n", "\n/*\n  X-Robots-Tag: noindex, nofollow\n", 1)[1:], encoding="utf-8")
    print("TEST_SITE is set: test copy (no admin portal, not indexed)")
files = [p for p in dist.rglob("*") if p.is_file()]
big = [p for p in files if p.stat().st_size > 25 * 1024 * 1024]
print(f"dist/ ready: {len(files)} files, {sum(p.stat().st_size for p in files) / 1048576:.1f} MB")
if big:
    sys.exit(f"Files over 25 MiB: {big}")

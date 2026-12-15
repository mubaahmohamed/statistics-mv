#!/usr/bin/env python3
"""
Run the whole website on your own computer, with the forms, adverts and admin portal working:
    py scripts\\local.py            (Windows)        python3 scripts/local.py   (Mac, Linux)
then open http://localhost:8788 (the admin portal is at http://localhost:8788/admin/). Ctrl+C stops it.

    --quick     skip the build and serve the dist/ folder from last time (after changing only functions/)
    --port N    another port than 8788

It uses Cloudflare's own tool, Wrangler (`npx wrangler pages dev`, needs Node.js), which runs the pages, the
functions/ and a local copy of the REPORTS_KV store (kept in .wrangler/, so what you add stays between runs).
Nothing is sent to the live site. The first time, it writes .dev.vars (kept out of git) with:
  - Cloudflare's public Turnstile *test* keys, which always pass, so the forms work without the real keys;
  - LOCAL_ADMIN, which signs you in to the admin portal as an Admin, on localhost only (functions/_lib/reports.js).
No GITHUB_TOKEN: so an error report sent locally doesn't open a real GitHub issue (the form says reporting is
unavailable). Add one to .dev.vars only if you want that.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST_SITEKEY = "1x00000000000000000000AA"             # Cloudflare's documented Turnstile test keys (always pass)
TEST_SECRET = "1x0000000000000000000000000000000AA"
DEV_VARS = f"""# Local settings for scripts/local.py. Kept out of git (.gitignore). Never put real tokens here.
TURNSTILE_SECRET={TEST_SECRET}
LOCAL_ADMIN=you@localhost
ADMIN_EMAILS=you@localhost
"""

ap = argparse.ArgumentParser(description="Run the website on this computer at http://localhost")
ap.add_argument("--quick", action="store_true", help="don't rebuild: serve dist/ from last time")
ap.add_argument("--port", type=int, default=8788)
args = ap.parse_args()

npx = shutil.which("npx")
if not npx:
    sys.exit("Node.js is needed (it runs Cloudflare's Wrangler). Install the LTS version from https://nodejs.org, "
             "open a new terminal and run this again.")

vars_file = ROOT / ".dev.vars"
if not vars_file.exists():
    vars_file.write_text(DEV_VARS, encoding="utf-8")
    print("Wrote .dev.vars (local test settings).")

if args.quick and (ROOT / "dist" / "index.html").exists():
    print("--quick: serving dist/ from the last build.")
else:
    print("Building the site (a few minutes the first time)...")
    env = {**os.environ, "TURNSTILE_SITEKEY": TEST_SITEKEY}
    env.pop("COMING_SOON", None)                        # locally, always the whole site
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_site.py")], cwd=ROOT, env=env, check=True)

print(f"\nStarting: open http://localhost:{args.port}  (admin portal: http://localhost:{args.port}/admin/). "
      "Ctrl+C stops it.\n")
cmd = [npx, "--yes", "wrangler@3", "pages", "dev", "dist", "--kv", "REPORTS_KV", "--port", str(args.port),
       "--compatibility-date", "2024-09-23"]
try:
    sys.exit(subprocess.run(cmd, cwd=ROOT, env={**os.environ, "WRANGLER_SEND_METRICS": "false"}).returncode)
except KeyboardInterrupt:
    pass

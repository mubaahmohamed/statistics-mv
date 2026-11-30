# statistics.mv

Maldives statistics, made simple. Data refresh automatically from the MMA Statistics API.

## How the automatic updates work

1. Every hour, GitHub Actions runs `scripts/mma_sync.py` (see `.github/workflows/sync-mma.yml`).
2. The script downloads the series listed in `scripts/series.json` and compares them with the
   copies already in `public/data/`.
3. Only if something changed (a new month, or a revised value) does it save the new files, add a
   line to `public/data/updates.json`, and commit.
4. That commit triggers your host (Cloudflare Pages or Netlify) to redeploy the site, usually in
   under a minute.

MMA has no "notify me" feature, so hourly checking is how the site stays current. 40 series cost
about 4 API requests per hour, far below MMA's limit of 60 requests per minute.

## One-time setup

1. **Create a private GitHub repository** and upload this folder.
2. **Add your MMA token as a secret:** repository → Settings → Secrets and variables → Actions →
   New repository secret. Name: `MMA_API_TOKEN`. Value: your token.
   Never put the token in any file, commit, issue or message.
3. **Choose your series:** add the MMA series IDs to `scripts/series.json`
   (find IDs in the MMA query tool).
4. **Run it once by hand:** Actions tab → "Sync MMA data" → Run workflow. Check that
   `public/data/` fills up.
5. **Host the site:** in Cloudflare Pages (or Netlify), connect the repository, set the output
   directory to `public`, no build command. Then add the custom domain `statistics.mv`.

## MBS Statistical Yearbook (all editions, 2004 onwards)

`scripts/mbs_yearbook.py` collects every table from every Yearbook edition and merges them into
long time series. `.github/workflows/sync-yearbook.yml` runs it every Monday.

- **Most recent wins:** when editions overlap, the newest edition's figure is used for each year;
  older editions fill in the years newer ones no longer show. Every value records its edition.
- **Matching across editions** is by table title and row label (table numbers change between editions).
- **Output:** `public/data/mbs/catalog.json`, one file per series in `public/data/mbs/series/`,
  `all_points.csv` (everything in one file) and `report.json` (tables that need a manual look).
- **First run** downloads about 5,000 files and takes roughly an hour. Later runs only recheck the two
  newest editions, so they take a few minutes.

Run it yourself:

    pip install openpyxl xlrd
    python3 scripts/mbs_yearbook.py               # everything
    python3 scripts/mbs_yearbook.py --editions 2026 2025

Not read automatically yet (listed in report.json): tables with no year axis (e.g. by atoll or island
for a single year), month-by-month layouts, and editions that only publish PDFs.

## Rules from the MMA API terms

- The token is personal: do not share it. Anyone else working on the site registers their own.
- Credit the source on every chart (each data file includes an `attribution` field).
- Link to the MMA API Terms of Use on the site (each data file includes a `terms` field).
- Do not state or imply that statistics.mv is endorsed by MMA.

## If something goes wrong

- **GitHub emails you** when the workflow fails.
- "Token rejected" → the secret is missing or wrong, or the token was revoked.
- A series shows "no data returned" → check its ID in `scripts/series.json`.

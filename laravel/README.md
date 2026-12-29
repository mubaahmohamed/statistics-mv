# statistics.mv in Laravel

The website in Laravel 12 (PHP 8.2 or newer), for Hostinger shared hosting. It is being moved over from the static
site in stages. The data pipeline stays in Python on GitHub.

| Step | What | State |
|---|---|---|
| 1 | Home, theme and series pages, `data.json`, `view.json`, `theme/<CODE>/index.json` | done |
| 2 | Search, places, query, data gaps, errors, about, privacy, 404, sitemap, robots, coming soon and test modes, headers | done |
| 3 | MySQL tables, the report and suggestion forms, adverts, the admin portal | done |
| 4 | Deploy workflows and the Hostinger setup checklist ([HOSTINGER.md](HOSTINGER.md)) | done |

statistics.mv is served by Cloudflare Pages until you move it: [HOSTINGER.md](HOSTINGER.md) sets up Hostinger,
first at a trial address.

## How it works

- **The figures** are read from the SQLite database `scripts/build_db.py` builds (about 43 MB), opened read-only.
  - Its connection is called `stats`, at `storage/data/current.db`, or the file named by `STATS_DB`.
  - Nothing is copied into MySQL.
- **The pages** are made by `app/Stats/`, a port of `scripts/build_pages.py`. They have the same HTML, so
  `public/assets/site.css` and the page scripts work unchanged.
  - `Format.php`: numbers, periods, changes and Title Case.
  - `Catalog.php`: themes, topics, places, the series list and the theme index.
  - `Series.php`: one series, with its default view, its latest figure and `data.json`.
  - `Pages.php`: the HTML.
  - `Site.php`: lists generated from `build_pages.py`, such as the theme texts, the headline series and the footer
    links. Keep it in step with that file.
- **The cache:** every page and JSON answer is worked out once and kept in the file cache.
  - The cache key holds the database's version, so a new database is never served from an old cache.
  - After a data update, run `php artisan stats:refreshed`. It clears the cache and builds every page again, which
    takes about half a minute.
- **Two extras** come from the pipeline, because PHP cannot work them out from the database:
  - the island types (from the island register);
  - when each series last changed (from the revision history).
  - `scripts/site_extras.py` writes them to `extras.json`, read from `storage/data/extras.json` (or `STATS_EXTRAS`).
  - Without it, the places page uses the database's own island kinds and the gaps page shows no dates.
- **The assets:** `public/assets` is a link to the site's own `public/assets` folder, so there is one copy.
- **The text pages:** `resources/site` is a link to the repository's `site/` folder (about, privacy, coming soon).
- **Modes:**
  - **`COMING_SOON=1`:** every address shows the coming soon page. The exceptions are the privacy policy,
    `robots.txt` and `search.json` (app/Http/Middleware/SiteMode.php).
  - **`TEST_SITE=1`:** the "Test version" strip, `robots.txt` that disallows everything, and an
    `X-Robots-Tag: noindex` header on Laravel's answers.
- **Security headers:** the headers of the old `public/_headers` come from `app/Http/Middleware/SecurityHeaders.php`
  for pages, and from `public/.htaccess` for files Apache serves itself.
- **404:** any unknown address gets the site's "page not found" page with status 404. JSON addresses get
  `{"error":"Not found"}`.
- **The addresses:** pages end in a slash, as before. `/theme/TOU` redirects to `/theme/TOU/`.
  - Laravel's usual `.htaccess` rule that removes the slash is left out.
- **No sessions or cookies on these pages:** their routes are in `routes/stats.php`, outside the `web` group.

### Forms, adverts and the admin portal (MySQL)

- **What MySQL holds** (`database/migrations/2026_12_28_000001_create_site_tables.php`), all of it once kept in GitHub
  issues and Cloudflare KV:
  - `reports` and `report_replies`: error reports from the form on series pages, and the team's replies;
  - `ideas`: feature ideas from the "Suggest a feature" form, never published;
  - `ads` and `settings`: the home page's sponsored cards and the social links (pictures in `storage/app/private/promo/`);
  - `data_uploads`: who put which file into the data inbox from the portal;
  - `users`: admin portal accounts, each `admin` (may change things) or `staff` (may look, set the status of
    approved reports, reply, upload data); plus Laravel's sessions, cache and jobs tables.
  - Reporters' and visitors' emails are stored encrypted with `APP_KEY` and shown only in the admin portal.
- **The public API** (`routes/site-api.php`, `app/Http/Controllers/ApiController.php`): the same addresses and answers
  as the old Cloudflare functions, so `report.js`, `suggest.js` and `promo.js` work unchanged.
  - `POST /api/report` and `POST /api/suggest`: same-site only, JSON, a size limit, a hidden trap field, at least
    3 seconds on the form, Cloudflare Turnstile, at most 2 web links and 5 a visitor an hour (only a hash of the
    address is kept, for an hour).
  - `GET /api/reports`, `/api/reports/<n>`: approved reports and replies, without emails.
  - `GET /api/promo`, `/api/promo/go/<id>`, `/api/promo/img/<id>`: live adverts, clicks (counted once per visitor,
    advert and hour, and only from the site's own pages) and pictures.
- **Pages show report changes at once:** approving or answering a report changes the reports' version, which is part
  of every page's cache key.
- **The admin portal** is only at `ADMIN_HOST` (admin.statistics.mv) (`routes/web.php`):
  - sign-in with email and password, then a 6-digit code emailed to the account (MAIL_* settings). A code works
    once, for 10 minutes and 5 tries; at most one email a minute and five an hour. Wrong passwords wait a minute
    after 5 (and 20 an hour per account).
  - `/` is the portal (`public/assets/admin*.js`), `/api/admin/*` its API, same addresses as before;
  - `statistics.mv/admin/...` moves to the admin address; `statistics.mv/api/admin/...` answers 404;
  - the admin address serves nothing else, is never indexed or cached, and the test site has no portal.
  - Data imports go through the repository exactly as before (`app/Support/GitHubData.php`, a port of
    `functions/_lib/data.js`): the file is saved into `public/data/manual/inbox/` on main and the "Import data"
    workflow does the rest. It needs `GITHUB_DATA_TOKEN`.
  - Its Data imports area reads `admin/lines/*.json`, `admin/meta.json` and the templates that
    `scripts/build_pages.py` writes; the data deploy puts that folder at `storage/data/admin/`.
- **Commands:**
  - `php artisan admin:user someone@example.com --role=admin` makes an account and asks for its password
    (at least 12 characters). `--role=staff`, `--password` (a new password) and `--remove` change
    it.
  - `php artisan reports:import-github` brings the reports kept as GitHub issues into MySQL under the same numbers,
    with their status, moderation and replies. Run it once at the cut-over; again, it skips what is there.
    Reporters' emails were kept in Cloudflare KV and are not brought over.

## Working on it

```bash
cd laravel
composer install
python3 ../scripts/build_db.py --data ../public/data --out /tmp/stats   # or use any copy of statistics.db
mkdir -p storage/data && cp /tmp/stats/statistics.db storage/data/current.db
python3 ../scripts/site_extras.py --db storage/data/current.db --out storage/data/extras.json
php artisan migrate
php artisan admin:user you@example.com --role=admin
php artisan stats:refreshed
php artisan serve
```

To try the admin portal locally, set `ADMIN_HOST=admin.localhost` and open `http://admin.localhost:8000/`.

The settings come from `.env`. Besides Laravel's own, the site reads these (see `config/stats.php`):

| Setting | What |
|---|---|
| `STATS_DB` | the statistics database, if not `storage/data/current.db` |
| `CACHE_STORE` | `file` (the default) |
| `TURNSTILE_SITEKEY` | the public Turnstile key of the error report form |
| `STATS_EXTRAS` | `extras.json` from `scripts/site_extras.py`, if not `storage/data/extras.json` |
| `TEST_SITE` | `1` on the test copy of the site |
| `COMING_SOON` | `1` to show only the coming soon page |
| `DB_CONNECTION`, `DB_HOST`, `DB_DATABASE`, `DB_USERNAME`, `DB_PASSWORD` | the MySQL database (`mysql`) |
| `TURNSTILE_SECRET` | the secret Turnstile key: the forms answer 503 without it |
| `ADMIN_HOST` | the admin portal's address, if not `admin.statistics.mv` (`admin.localhost` to try it locally) |
| `GITHUB_DATA_TOKEN` | the portal's Data imports: a fine-grained token, this repository only, Contents and Actions read and write |
| `STATS_ADMIN_FILES` | the portal's data files, if not `storage/data/admin` |
| `SESSION_SECURE_COOKIE` | `true` on the live site |
| `NOINDEX` | `1` on a trial copy: hidden from search engines, but complete, admin portal included |
| `TRUSTED_PROXIES` | only behind a proxy such as Cloudflare: its IP ranges, comma-separated |
| `MAIL_USERNAME`, `MAIL_PASSWORD` | the mailbox that emails sign-in codes, e.g. a Gmail address and a Google app password; `MAIL_HOST` and `MAIL_PORT` for other mail (default smtp.gmail.com, 587) |

On Hostinger the deploy writes all of these into the server's `.env` from GitHub secrets and variables
(`deploy/settings.py`, `deploy/remote.sh`); see [HOSTINGER.md](HOSTINGER.md).

## Checks

- `php artisan test` runs the tests against a small database the tests make themselves.
- The parity check compares every page with the static site built from the same database:
  - HTML must match byte for byte;
  - JSON must match by value.

```bash
python3 scripts/build_db.py --data public/data --out /tmp/x
python3 scripts/build_pages.py --db /tmp/x/statistics.db --out /tmp/x/site --data public/data
python3 scripts/site_extras.py --db /tmp/x/statistics.db --out /tmp/x/extras.json
STATS_DB=/tmp/x/statistics.db STATS_EXTRAS=/tmp/x/extras.json CACHE_STORE=array \
  php -d memory_limit=2G laravel/tests/parity/compare.php /tmp/x/site
```

At step 3 it found every page and JSON file the same: 712 checks and 0 differences. They cover:
- the home page, every theme and all 326 series;
- search, places, query, gaps, errors, about, privacy, 404, coming soon, sitemap and robots.txt;
- the admin portal page.

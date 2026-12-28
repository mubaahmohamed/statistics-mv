# statistics.mv in Laravel

The website in Laravel 12 (PHP 8.2 or newer), for Hostinger shared hosting. It is being moved over from the static
site in stages. The data pipeline stays in Python on GitHub.

| Step | What | State |
|---|---|---|
| 1 | Home, theme and series pages, `data.json`, `view.json`, `theme/<CODE>/index.json` | done |
| 2 | Search, places, query, data gaps, errors, about, privacy, 404, sitemap, robots, coming soon and test modes, headers | to do |
| 3 | MySQL tables, the report and suggestion forms, adverts, the admin portal | to do |
| 4 | Deploy workflows and the Hostinger setup checklist | to do |

Until step 4, statistics.mv keeps being served by Cloudflare Pages.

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
- **The assets:** `public/assets` is a link to the site's own `public/assets` folder, so there is one copy.
- **The addresses:** pages end in a slash, as before. `/theme/TOU` redirects to `/theme/TOU/`.
  - Laravel's usual `.htaccess` rule that removes the slash is left out.
- **No sessions or cookies on these pages:** their routes are in `routes/stats.php`, outside the `web` group.

## Working on it

```bash
cd laravel
composer install
python3 ../scripts/build_db.py --data ../public/data --out /tmp/stats   # or use any copy of statistics.db
mkdir -p storage/data && cp /tmp/stats/statistics.db storage/data/current.db
php artisan stats:refreshed
php artisan serve
```

The settings come from `.env`. Besides Laravel's own, the site reads these (see `config/stats.php`):

| Setting | What |
|---|---|
| `STATS_DB` | the statistics database, if not `storage/data/current.db` |
| `CACHE_STORE` | `file` (the default) |
| `TURNSTILE_SITEKEY` | the public Turnstile key of the error report form |
| `TEST_SITE` | `1` on the test copy of the site: a "Test version" strip on every page |
| `GITHUB_TOKEN` | optional: reads the error reports from GitHub with a higher rate limit |

## Checks

- `php artisan test` runs the tests against a small database the tests make themselves.
- The parity check compares every page with the static site built from the same database:
  - HTML must match byte for byte;
  - JSON must match by value.

```bash
python3 scripts/build_db.py --data public/data --out /tmp/x
python3 scripts/build_pages.py --db /tmp/x/statistics.db --out /tmp/x/site --data public/data
STATS_DB=/tmp/x/statistics.db CACHE_STORE=array php -d memory_limit=2G laravel/tests/parity/compare.php /tmp/x/site
```

At step 1 it found the home page, every theme, all 326 series and their JSON the same (697 checks, 0 differences).

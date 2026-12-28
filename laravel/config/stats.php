<?php

// statistics.mv settings. The figures come from the SQLite database built by scripts/build_db.py, put in place by the
// data deploy (it swaps the file by rename, then runs php artisan stats:refreshed).
return [
    'database' => env('STATS_DB', storage_path('data/current.db')),
    // island types and last update dates, written by scripts/site_extras.py next to the database (optional)
    'extras' => env('STATS_EXTRAS', storage_path('data/extras.json')),
    // the site's own text pages: about, privacy and the coming soon page (the repository's site/ folder)
    'site_dir' => env('STATS_SITE_DIR', resource_path('site')),      // a link to the repository's site/
    // "coming soon" mode: every address shows the coming soon page, except the privacy policy and the admin portal
    'coming_soon' => (bool) env('COMING_SOON', false),
    // public/assets of the site (icons are read from here for the theme pages)
    'assets' => env('STATS_ASSETS', public_path('assets')),
    // the public Cloudflare Turnstile site key of the error report form
    'turnstile_sitekey' => env('TURNSTILE_SITEKEY', ''),
    // the test copy of the site: a "Test version" strip on every page
    'test_site' => (bool) env('TEST_SITE', false),
    // error reports are GitHub issues on this repository until they move to MySQL
    'repo' => env('STATS_REPO', 'mubaahmohamed/statistics-mv'),
    'github_token' => env('GITHUB_TOKEN', ''),
];

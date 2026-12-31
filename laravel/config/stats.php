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
    // Google Analytics 4: the public measurement ID (G-…). Empty: no Google tag. Never set on the test copy.
    'ga_id' => env('GA_MEASUREMENT_ID', ''),
    // the test copy of the site: a "Test version" strip on every page
    'test_site' => (bool) env('TEST_SITE', false),
    // a trial copy (the first Hostinger address): hidden from search engines, but complete, with its admin portal
    'noindex' => (bool) env('NOINDEX', false),
    // when the site is reached through a proxy such as Cloudflare: its address ranges, comma-separated, so the rate
    // limits see each visitor's own address. Empty: every request is taken as direct.
    'trusted_proxies' => env('TRUSTED_PROXIES', ''),
    // the secret Cloudflare Turnstile key of the report and suggestion forms
    'turnstile_secret' => env('TURNSTILE_SECRET', ''),
    // the admin portal's own address
    'admin_host' => env('ADMIN_HOST', 'admin.statistics.mv'),
    // the files the admin portal's Data imports reads (admin/ from scripts/build_pages.py, put there by the data deploy)
    'admin_files' => env('STATS_ADMIN_FILES', storage_path('data/admin')),
    // data imports go through this repository: a fine-grained token, this repository only, Contents and Actions read
    // and write (functions/_lib/data.js)
    'repo' => env('STATS_REPO', 'mubaahmohamed/statistics-mv'),
    'github_data_token' => env('GITHUB_DATA_TOKEN', ''),
];

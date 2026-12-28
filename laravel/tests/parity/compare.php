<?php
/*
 * Parity check: renders the pages in Laravel and compares them with the static site that scripts/build_pages.py
 * built from the same database (HTML byte for byte; JSON by value).
 *
 *   python3 scripts/build_db.py --data public/data --out /tmp/x
 *   python3 scripts/build_pages.py --db /tmp/x/statistics.db --out /tmp/x/site --data public/data
 *   python3 scripts/site_extras.py --db /tmp/x/statistics.db --out /tmp/x/extras.json
 *   STATS_DB=/tmp/x/statistics.db STATS_EXTRAS=/tmp/x/extras.json CACHE_STORE=array \
 *       php laravel/tests/parity/compare.php /tmp/x/site [N series]
 */

use App\Http\Controllers\StatsController;
use App\Stats\Catalog;

require __DIR__ . '/../../vendor/autoload.php';
$app = require __DIR__ . '/../../bootstrap/app.php';
$app->make(Illuminate\Contracts\Console\Kernel::class)->bootstrap();

$ref = rtrim($argv[1] ?? '', '/');
$limit = isset($argv[2]) ? (int) $argv[2] : PHP_INT_MAX;
if (! is_dir($ref)) {
    fwrite(STDERR, "usage: compare.php <python site folder> [number of series]\n");
    exit(2);
}
$c = app(StatsController::class);
$cat = Catalog::get();
$bad = $ok = 0;
$check = function (string $what, string $file, callable $make, bool $json = false) use (&$bad, &$ok, $c) {
    if (! is_file($file)) {
        echo "MISSING in the Python site: $what\n";
        $bad++;
        return;
    }
    $want = file_get_contents($file);
    $got = $make()->getContent();
    $c->forgetLoaded();
    $same = $json ? json_decode($want, true) == json_decode($got, true) : $want === $got;
    if ($same) {
        $ok++;
        return;
    }
    $bad++;
    $i = 0;
    $n = min(strlen($want), strlen($got));
    while ($i < $n && $want[$i] === $got[$i]) {
        $i++;
    }
    echo "DIFFERS: $what at byte $i\n  python:  " . substr($want, max(0, $i - 60), 160) . "\n  laravel: " . substr($got, max(0, $i - 60), 160) . "\n";
};
$check('/', "$ref/index.html", fn () => $c->home());
foreach ([['/search/', 'search/index.html', 'search'], ['/places/', 'places/index.html', 'places'], ['/query/', 'query/index.html', 'query'],
          ['/gaps/', 'gaps/index.html', 'gaps'], ['/errors/', 'errors/index.html', 'errors'], ['/about/', 'about/index.html', 'about'],
          ['/privacy/', 'privacy/index.html', 'privacy'], ['/not-found/', 'not-found/index.html', 'notFound'], ['404', '404.html', 'notFound'],
          ['/coming-soon/', 'coming-soon/index.html', 'comingSoonPage'], ['/sitemap.xml', 'sitemap.xml', 'sitemap'],
          ['/robots.txt', 'robots.txt', 'robots']] as [$what, $file, $fn]) {
    $check($what, "$ref/$file", fn () => $c->$fn());
}
$check('/search.json', "$ref/search.json", fn () => $c->searchJson(), true);
$check('/places/index.json', "$ref/places/index.json", fn () => $c->placesJson(), true);
$check('/admin/ (the portal page)', "$ref/admin/index.html", fn () => response(App\Stats\Pages::adminPage()));
foreach ($cat->themes as $th) {
    if ($cat->byTheme((int) $th['id'])) {
        $check("/theme/{$th['code']}/", "$ref/theme/{$th['code']}/index.html", fn () => $c->themePage($th['code']));
        $check("/theme/{$th['code']}/index.json", "$ref/theme/{$th['code']}/index.json", fn () => $c->themeIndex($th['code']), true);
    }
}
$all = $cat->withObs();
$step = max(1, intdiv(count($all), min($limit, count($all))));
foreach ($all as $i => $r) {
    if ($i % $step) {
        continue;
    }
    $id = $r['series_id'];
    $check("/series/$id/", "$ref/series/$id/index.html", fn () => $c->series($id));
    $check("/series/$id/data.json", "$ref/series/$id/data.json", fn () => $c->data($id), true);
}
foreach (App\Stats\Site::FEATURED as $f) {
    $check("/series/{$f[0]}/view.json", "$ref/series/{$f[0]}/view.json", fn () => $c->view($f[0]), true);
}
echo "\n$ok the same, $bad different\n";
exit($bad ? 1 : 0);

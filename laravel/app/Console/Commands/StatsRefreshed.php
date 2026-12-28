<?php

namespace App\Console\Commands;

use App\Http\Controllers\StatsController;
use App\Stats\Catalog;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;

/**
 * Run after a new statistics database is put in place: forgets the cached pages and works out the home page, every
 * theme and every series again, so no visitor waits for them.
 */
class StatsRefreshed extends Command
{
    protected $signature = 'stats:refreshed {--no-warm : only clear the cache}';

    protected $description = 'Clear the cached statistics pages after a data update, then build them again';

    public function handle(): int
    {
        Cache::flush();
        DB::purge('stats');
        Catalog::forget();
        $this->info('Cache cleared; database version ' . Catalog::version());
        if ($this->option('no-warm')) {
            return self::SUCCESS;
        }
        $t = microtime(true);
        $c = app(StatsController::class);
        $cat = Catalog::get();
        $cat->summaries();
        $c->home();
        foreach ($cat->themes as $th) {
            if ($cat->byTheme((int) $th['id'])) {
                $c->themePage($th['code']);
                $c->themeIndex($th['code']);
                $c->forgetLoaded();
            }
        }
        foreach (\App\Stats\Site::FEATURED as $f) {
            if ($cat->sidOf($f[0])) {
                $c->view($f[0]);
            }
        }
        foreach (['search', 'searchJson', 'places', 'placesJson', 'query', 'gaps', 'errors', 'about', 'privacy', 'notFound',
                  'comingSoonPage', 'robots'] as $page) {
            $c->$page();
        }
        if (config('stats.coming_soon')) {
            $c->comingSoonSite();
        } else {
            $c->sitemap();
        }
        $c->forgetLoaded();
        $n = 0;
        foreach ($cat->withObs() as $r) {
            $c->series($r['series_id']);
            $c->data($r['series_id']);
            $c->forgetLoaded();
            $n++;
        }
        $this->info(sprintf('Built the home page, %d themes and %d series in %.1f s', count($cat->themes), $n, microtime(true) - $t));
        return self::SUCCESS;
    }
}

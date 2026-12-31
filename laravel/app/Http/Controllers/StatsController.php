<?php

namespace App\Http\Controllers;

use App\Stats\Catalog;
use App\Stats\Format;
use App\Stats\Pages;
use App\Stats\Reports;
use App\Stats\Series;
use App\Stats\Site;
use Illuminate\Http\Response;
use Illuminate\Support\Facades\Cache;

/**
 * The statistics pages: home, themes, series and the JSON the page scripts read. Every answer is worked out once per
 * database and kept in the cache (its key holds the database's version, so a new database is never served stale);
 * php artisan stats:refreshed clears and refills it after a data update.
 */
class StatsController extends Controller
{
    private array $memo = [];

    private function cat(): Catalog
    {
        return Catalog::get();
    }

    private function load(string $id): Series
    {
        return $this->memo[$id] ??= $this->cat()->load($this->cat()->sidOf($id));
    }

    /** forget the series loaded so far (the refresh command loads every series in turn) */
    public function forgetLoaded(): void
    {
        $this->memo = [];
    }

    private function pages(): Pages
    {
        $p = new Pages($this->cat(), date('Y-m-d'));
        $p->setReports(Reports::all());
        return $p;
    }

    public static function remember(string $key, callable $make): string
    {
        // the settings that change the pages (the test strip, the report form's key, the Google tag's ID) are part of the key too, and so
        // is the reports' version: approving or answering a report in the admin portal shows on the pages at once
        $mode = substr(md5(json_encode([config('stats.test_site'), config('stats.noindex'), config('stats.turnstile_sitekey'), config('stats.ga_id'), Reports::version()])), 0, 6);
        return Cache::rememberForever('stats:' . Catalog::version() . ":$mode:" . $key, $make);
    }

    private function html(string $body): Response
    {
        return response($body, 200, ['Content-Type' => 'text/html; charset=utf-8']);
    }

    private function json(string $body): Response
    {
        return response($body, 200, ['Content-Type' => 'application/json; charset=utf-8']);
    }

    public static function compact(array $v): string
    {
        return json_encode($v, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_PRESERVE_ZERO_FRACTION);
    }

    public function home(): Response
    {
        return $this->html(self::remember('page:/', fn () => $this->pages()->homePage(fn ($id) => $this->load($id), Reports::all())));
    }

    private function theme(string $code): array
    {
        foreach ($this->cat()->themes as $th) {
            if ($th['code'] === $code) {
                return $th;
            }
        }
        abort(404);
    }

    public function themePage(string $code): Response
    {
        $th = $this->theme($code);
        return $this->html(self::remember("page:/theme/$code/", function () use ($th) {
            $mine = array_map(fn ($r) => $this->load($r['series_id']), $this->cat()->byTheme((int) $th['id']));
            return $this->pages()->themePage($th, $mine);
        }));
    }

    public function themeIndex(string $code): Response
    {
        $th = $this->theme($code);
        return $this->json(self::remember("theme-index:$code", fn () => self::compact($this->cat()->themeIndex((int) $th['id']))));
    }

    private function known(string $id): void
    {
        if (! $this->cat()->sidOf($id)) {
            abort(404);
        }
    }

    public function series(string $id): Response
    {
        $this->known($id);
        return $this->html(self::remember("page:/series/$id/", fn () => $this->pages()->seriesPage($this->load($id))));
    }

    public function data(string $id): Response
    {
        $this->known($id);
        return $this->json(self::remember("data:$id", fn () => self::compact($this->load($id)->dataJson())));
    }

    /** the default view only, for the home page's featured charts (a few KB) */
    public function view(string $id): Response
    {
        $since = null;
        foreach (Site::FEATURED as $f) {
            if ($f[0] === $id) {
                $since = $f[3];
            }
        }
        $this->known($id);
        return $this->json(self::remember("view:$id", function () use ($id, $since) {
            $s = $this->load($id);
            $kind = json_decode(self::remember("data:$id", fn () => self::compact($s->dataJson())), true)['kind'];
            return self::compact($s->dataJson(true, $since, $kind));
        }));
    }

    // ------------------------------------------------------------------ step 2

    private function text(string $body, string $type): Response
    {
        return response($body, 200, ['Content-Type' => $type]);
    }

    public function staticPage(string $name): Response
    {
        return $this->html(self::remember("page:$name", fn () => Pages::page(...array_values(Site::STATIC_PAGES[$name]))));
    }

    public function search(): Response
    {
        return $this->staticPage('search');
    }

    public function places(): Response
    {
        return $this->staticPage('places');
    }

    public function query(): Response
    {
        return $this->staticPage('query');
    }

    public function errors(): Response
    {
        return $this->staticPage('errors');
    }

    public function searchJson(): Response
    {
        return $this->json(self::remember('search.json', fn () => self::compact($this->cat()->searchIndex())));
    }

    public function placesJson(): Response
    {
        return $this->json(self::remember('places.json', fn () => self::compact($this->cat()->placesIndex())));
    }

    public function gaps(): Response
    {
        return $this->html(self::remember('page:/gaps/', fn () => $this->pages()->gapsPage()));
    }

    public function about(): Response
    {
        return $this->html(self::remember('page:/about/', fn () => $this->pages()->aboutPage()));
    }

    public function privacy(): Response
    {
        return $this->html(self::remember('page:/privacy/', fn () => Pages::privacyPage()));
    }

    public function notFound(): Response
    {
        return $this->html(self::remember('page:404', fn () => Pages::notFoundPage()));
    }

    public function comingSoonPage(): Response
    {
        return $this->html(self::remember('page:/coming-soon/', fn () => $this->pages()->comingSoon()));
    }

    /** the coming soon page as the whole site (COMING_SOON mode): no noindex */
    public function comingSoonSite(): string
    {
        return self::remember('page:soon-site', fn () => $this->pages()->comingSoon(true));
    }

    public function sitemap(): Response
    {
        if (config('stats.coming_soon')) {
            abort(404);
        }
        return $this->text(self::remember('sitemap.xml', fn () => $this->pages()->sitemap()), 'application/xml; charset=utf-8');
    }

    public function robots(): Response
    {
        return $this->text(Pages::robots(), 'text/plain; charset=utf-8');
    }
}

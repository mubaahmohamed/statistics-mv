<?php

namespace App\Http\Middleware;

use App\Http\Controllers\StatsController;
use Closure;
use Illuminate\Http\Request;

/**
 * "Coming soon" mode (COMING_SOON set, as the Pages variable of the same name did): every address shows the coming
 * soon page (at / with status 200, elsewhere 404), except the privacy policy, robots.txt and search.json (read by the
 * admin portal). The site's files under /assets/ are served by the web server before Laravel.
 */
class SiteMode
{
    private const OPEN = ['/privacy', '/robots.txt', '/search.json', '/up'];

    public function handle(Request $request, Closure $next)
    {
        $path = $request->getPathInfo();
        if (strtolower($request->getHost()) === strtolower((string) config('stats.admin_host'))) {
            return response()->json(['error' => 'Not found'], 404);      // the admin address serves only the portal
        }
        if (! config('stats.coming_soon') || in_array(rtrim($path, '/'), self::OPEN, true) || str_starts_with($path, '/assets/')
            || str_starts_with($path, '/api/')) {
            return $next($request);
        }
        return response(app(StatsController::class)->comingSoonSite(), $path === '/' ? 200 : 404,
            ['Content-Type' => 'text/html; charset=utf-8']);
    }
}

<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;

/**
 * One address for each page.
 *
 * - On Hostinger the subdomains' web folders sit inside the main one (public_html/admin), so statistics.mv/admin/
 *   reaches the admin folder's index.php and would run the site again under /admin. A request that came through
 *   such a folder (a base path) goes to the admin address, or is not found. Each folder's own .htaccess overrides
 *   the main one's rewrite rules, so this can't be done there.
 * - www.statistics.mv goes to statistics.mv, same path.
 */
class CanonicalHost
{
    public function handle(Request $request, Closure $next)
    {
        $base = $request->getBasePath();
        if ($base !== '') {
            if ($base === '/admin') {
                return redirect()->away('https://' . config('stats.admin_host') . '/', 301);
            }
            return response('Not found', 404, ['Content-Type' => 'text/plain; charset=utf-8']);
        }
        $site = strtolower((string) parse_url((string) config('app.url'), PHP_URL_HOST));
        if ($site !== '' && strtolower($request->getHost()) === 'www.' . $site) {
            return redirect()->away('https://' . $site . $request->getRequestUri(), 301);
        }
        return $next($request);
    }
}

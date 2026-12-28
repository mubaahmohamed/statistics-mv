<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;

/**
 * The admin portal's own address (ADMIN_HOST, admin.statistics.mv), as functions/_middleware.js did:
 * never indexed, never cached; the test copy of the site has no admin portal at all.
 */
class AdminArea
{
    public function handle(Request $request, Closure $next)
    {
        if (config('stats.test_site')) {
            abort(404);
        }
        $res = $next($request);
        $res->headers->set('X-Robots-Tag', 'noindex, nofollow');
        $res->headers->set('Cache-Control', 'no-store, private');
        return $res;
    }
}

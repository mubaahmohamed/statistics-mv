<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;

/**
 * Pages live at addresses ending in a slash (/theme/TOU/), as on the static site: /theme/TOU redirects there. Files
 * (data.json, site.css) are left alone; series IDs (TOU.24.003) are not file extensions.
 */
class TrailingSlash
{
    public function handle(Request $request, Closure $next)
    {
        $path = $request->getPathInfo();
        if (($request->isMethod('GET') || $request->isMethod('HEAD')) && $path !== '/' && ! str_ends_with($path, '/')
            && ! preg_match('/\.[a-z][a-z0-9]{1,4}$/i', $path) && ! str_starts_with($path, '/api/') && $path !== '/up') {
            $qs = $request->getQueryString();
            // a RedirectResponse of its own: Laravel's redirect() would take the slash off again
            return new RedirectResponse($request->getSchemeAndHttpHost() . $request->getBaseUrl() . $path . '/' . ($qs ? "?$qs" : ''), 301);
        }
        return $next($request);
    }
}

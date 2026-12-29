<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;

/**
 * The security headers of every page (as public/_headers did on Cloudflare Pages; public/.htaccess sets the same for
 * the static files Apache serves itself). No script policy yet: the pages use inline scripts and Cloudflare Turnstile.
 * On the test site (TEST_SITE), every answer also asks search engines not to index it.
 */
class SecurityHeaders
{
    public const HEADERS = [
        'X-Content-Type-Options' => 'nosniff',
        'Referrer-Policy' => 'strict-origin-when-cross-origin',
        'Permissions-Policy' => 'camera=(), microphone=(), geolocation=(), payment=(), usb=()',
        'Strict-Transport-Security' => 'max-age=31536000',
        'Content-Security-Policy' => "frame-ancestors 'none'; base-uri 'self'; object-src 'none'",
        'X-Frame-Options' => 'DENY',
    ];

    public function handle(Request $request, Closure $next)
    {
        $response = $next($request);
        foreach (self::HEADERS as $k => $v) {
            if (! $response->headers->has($k)) {
                $response->headers->set($k, $v);
            }
        }
        if (config('stats.test_site') || config('stats.noindex')) {
            $response->headers->set('X-Robots-Tag', 'noindex, nofollow');
        }
        return $response;
    }
}

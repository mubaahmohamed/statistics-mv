<?php

namespace App\Http\Middleware;

use Illuminate\Http\Middleware\TrustProxies;

/**
 * Trusts only the proxies named in TRUSTED_PROXIES (config stats.trusted_proxies), such as Cloudflare's address
 * ranges when the site is reached through it. Read from the config at each request, so it works with a cached config.
 */
class TrustConfiguredProxies extends TrustProxies
{
    protected function proxies()
    {
        $list = array_values(array_filter(array_map('trim', explode(',', (string) config('stats.trusted_proxies')))));
        return $list ?: null;
    }
}

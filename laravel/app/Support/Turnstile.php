<?php

namespace App\Support;

use Illuminate\Support\Facades\Http;
use Throwable;

/** Cloudflare Turnstile, the spam check of the report and suggestion forms (works on any host). */
final class Turnstile
{
    public static function configured(): bool
    {
        return (string) config('stats.turnstile_secret') !== '';
    }

    public static function passes(string $token, ?string $ip): bool
    {
        if ($token === '' || ! self::configured()) {
            return false;
        }
        try {
            $r = Http::asForm()->timeout(10)->post('https://challenges.cloudflare.com/turnstile/v0/siteverify',
                array_filter(['secret' => config('stats.turnstile_secret'), 'response' => $token, 'remoteip' => $ip]));
            return (bool) $r->json('success');
        } catch (Throwable $e) {
            report($e);
            return false;
        }
    }
}

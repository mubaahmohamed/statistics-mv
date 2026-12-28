<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;

/**
 * Signed in with a password and a two-factor code. Pages send anyone else to the sign-in page; the admin API answers
 * {"error": "forbidden"} with 403, as it did behind Cloudflare Access. The same-site check for changes is here too.
 */
class AdminSignedIn
{
    public function handle(Request $request, Closure $next)
    {
        $user = Auth::user();
        $api = str_starts_with($request->getPathInfo(), '/api/');
        if (! $user || $request->session()->get('admin.2fa') !== $user->id) {
            return $api ? response()->json(['error' => 'forbidden'], 403) : redirect()->guest('/login');
        }
        if ($api && ! $request->isMethodSafe() && $request->headers->get('Origin') !== $request->getSchemeAndHttpHost()) {
            return response()->json(['error' => 'origin'], 403);
        }
        return $next($request);
    }
}

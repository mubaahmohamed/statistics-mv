<?php

use App\Http\Controllers\StatsController;
use App\Http\Middleware\CanonicalHost;
use App\Http\Middleware\SecurityHeaders;
use App\Http\Middleware\SiteMode;
use App\Http\Middleware\TrailingSlash;
use Symfony\Component\HttpKernel\Exception\NotFoundHttpException;
use Illuminate\Support\Facades\Route;
use Illuminate\Foundation\Application;
use Illuminate\Foundation\Configuration\Exceptions;
use Illuminate\Foundation\Configuration\Middleware;

return Application::configure(basePath: dirname(__DIR__))
    ->withRouting(
        web: __DIR__.'/../routes/web.php',
        commands: __DIR__.'/../routes/console.php',
        health: '/up',
        // the statistics pages: public and the same for everyone, so no session, cookies or CSRF token
        then: function () {
            Route::middleware(SiteMode::class)->group(base_path('routes/site-api.php'));
            Route::middleware([SiteMode::class, TrailingSlash::class])->group(base_path('routes/stats.php'));
        },
    )
    ->withMiddleware(function (Middleware $middleware): void {
        $middleware->prepend(CanonicalHost::class);     // www and nested web folders: one address per page
        $middleware->append(SecurityHeaders::class);
        // behind a proxy (TRUSTED_PROXIES: its address ranges), the visitor's address comes from X-Forwarded-For
        $middleware->replace(\Illuminate\Http\Middleware\TrustProxies::class, \App\Http\Middleware\TrustConfiguredProxies::class);
        // the admin API's changes, and signing out from the portal page, are checked by their Origin header instead
        // (AdminSignedIn, AuthController::logout), as before
        $middleware->validateCsrfTokens(except: ['api/admin/*', 'logout']);
        $middleware->redirectGuestsTo('/login');
    })
    ->withExceptions(function (Exceptions $exceptions): void {
        // any address that is not a page: the site's own "page not found" page (or, in coming soon mode, that page),
        // with status 404. JSON and API callers get a short JSON answer.
        $exceptions->render(function (NotFoundHttpException $e, $request) {
            if ($request->expectsJson() || str_starts_with($request->getPathInfo(), '/api/') || str_ends_with($request->getPathInfo(), '.json')) {
                return response()->json(['error' => 'Not found'], 404);
            }
            $c = app(StatsController::class);
            try {
                $html = config('stats.coming_soon') ? $c->comingSoonSite() : $c->notFound()->getContent();
            } catch (\Throwable $x) {
                report($x);
                return null;                 // the database is missing: Laravel's own 404 page
            }
            return response($html, 404, ['Content-Type' => 'text/html; charset=utf-8']);
        });
    })->create();

<?php

use App\Http\Controllers\Admin\ApiController;
use App\Http\Controllers\Admin\AuthController;
use App\Http\Controllers\Admin\PortalController;
use App\Http\Middleware\AdminArea;
use App\Http\Middleware\AdminSignedIn;
use Illuminate\Support\Facades\Route;

// The admin portal, on its own address (ADMIN_HOST, admin.statistics.mv): sessions, sign-in with 2-step
// verification. The statistics pages are in routes/stats.php and the public API in routes/site-api.php.
Route::domain(config('stats.admin_host'))->middleware(AdminArea::class)->group(function () {
    Route::get('/login', [AuthController::class, 'showLogin'])->name('login');
    Route::post('/login', [AuthController::class, 'login']);
    Route::get('/two-factor', [AuthController::class, 'showCode']);
    Route::post('/two-factor', [AuthController::class, 'code']);
    Route::post('/two-factor/resend', [AuthController::class, 'resend']);
    Route::redirect('/two-factor/setup', '/two-factor');                     // the old authenticator set-up page
    Route::post('/logout', [AuthController::class, 'logout']);
    Route::permanentRedirect('/admin', '/');
    Route::permanentRedirect('/admin/index.html', '/');

    Route::middleware(AdminSignedIn::class)->group(function () {
        Route::get('/', [PortalController::class, 'home']);
        Route::get('/admin/{path}', [PortalController::class, 'file'])->where('path', '.+');
        Route::get('/search.json', [PortalController::class, 'searchJson']);
        Route::get('/api/promo', [\App\Http\Controllers\ApiController::class, 'promo']);     // the footer's social links

        Route::get('/api/admin/reports', [ApiController::class, 'reports']);
        Route::post('/api/admin/reports/{n}', [ApiController::class, 'report']);
        Route::get('/api/admin/ideas', [ApiController::class, 'ideas']);
        Route::post('/api/admin/ideas', [ApiController::class, 'ideasPost']);
        Route::get('/api/admin/promo', [ApiController::class, 'promo']);
        Route::post('/api/admin/promo', [ApiController::class, 'promoPost']);
        Route::get('/api/admin/data', [ApiController::class, 'data']);
        Route::post('/api/admin/data/{action}', [ApiController::class, 'dataAction']);
    });
    Route::fallback(fn () => response()->json(['error' => 'Not found'], 404));
});

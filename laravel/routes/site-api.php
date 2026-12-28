<?php

use App\Http\Controllers\ApiController;
use Illuminate\Support\Facades\Route;

// The public API the page scripts call (report.js, suggest.js, promo.js). No sessions or cookies.
Route::post('/api/report', [ApiController::class, 'report']);
Route::post('/api/suggest', [ApiController::class, 'suggest']);
Route::get('/api/reports', [ApiController::class, 'reports']);
Route::get('/api/reports/{n}', [ApiController::class, 'reportOne']);
Route::get('/api/promo', [ApiController::class, 'promo']);
Route::get('/api/promo/go/{id}', [ApiController::class, 'promoGo']);
Route::get('/api/promo/img/{id}', [ApiController::class, 'promoImg']);
// the admin portal is on its own address: here, its old addresses move there and its API does not answer
Route::get('/admin/{rest?}', function (?string $rest = null) {
    $p = in_array($rest, [null, '', 'index.html'], true) ? '/' : '/admin/' . $rest;
    return redirect('https://' . config('stats.admin_host') . $p . (request()->getQueryString() ? '?' . request()->getQueryString() : ''), 301);
})->where('rest', '.*');
Route::any('/api/admin/{rest?}', fn () => response()->json(['error' => 'not_found'], 404))->where('rest', '.*');

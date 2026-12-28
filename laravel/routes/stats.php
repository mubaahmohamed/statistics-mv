<?php

use App\Http\Controllers\StatsController;
use Illuminate\Support\Facades\Route;

$id = '[A-Z]{3}\.\d{1,3}\.\d{3}';

Route::get('/', [StatsController::class, 'home']);
Route::get('/theme/{code}/', [StatsController::class, 'themePage'])->where('code', '[A-Z]{3}');
Route::get('/theme/{code}/index.json', [StatsController::class, 'themeIndex'])->where('code', '[A-Z]{3}');
Route::get('/series/{id}/', [StatsController::class, 'series'])->where('id', $id);
Route::get('/series/{id}/data.json', [StatsController::class, 'data'])->where('id', $id);
Route::get('/series/{id}/view.json', [StatsController::class, 'view'])->where('id', $id);

Route::get('/search/', [StatsController::class, 'search']);
Route::get('/search.json', [StatsController::class, 'searchJson']);
Route::get('/places/', [StatsController::class, 'places']);
Route::get('/places/index.json', [StatsController::class, 'placesJson']);
Route::get('/query/', [StatsController::class, 'query']);
Route::get('/gaps/', [StatsController::class, 'gaps']);
Route::get('/errors/', [StatsController::class, 'errors']);
Route::get('/about/', [StatsController::class, 'about']);
Route::get('/privacy/', [StatsController::class, 'privacy']);
Route::get('/not-found/', [StatsController::class, 'notFound']);
Route::get('/coming-soon/', [StatsController::class, 'comingSoonPage']);
Route::get('/sitemap.xml', [StatsController::class, 'sitemap']);
Route::get('/robots.txt', [StatsController::class, 'robots']);

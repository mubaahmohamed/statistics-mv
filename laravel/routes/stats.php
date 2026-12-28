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

<?php

namespace App\Http\Controllers\Admin;

use App\Http\Controllers\Controller;
use App\Http\Controllers\StatsController;
use App\Stats\Pages;

/**
 * The admin portal page and the files its Data imports area reads (admin/lines/<ID>.json, admin/meta.json and the
 * import templates), written by scripts/build_pages.py (admin_data) and put in place by the data deploy.
 */
class PortalController extends Controller
{
    private const FILES = '/^(lines\/[A-Z]{3}\.\d{1,3}\.\d{3}\.json|meta\.json|template\.xlsx|template\.csv|example\.csv)$/';

    public function home()
    {
        return response(Pages::adminPage(), 200, ['Content-Type' => 'text/html; charset=utf-8']);
    }

    public function file(string $path)
    {
        $full = rtrim((string) config('stats.admin_files'), '/') . '/' . $path;
        if (! preg_match(self::FILES, $path) || ! is_file($full)) {
            return response()->json(['error' => 'Not found'], 404);
        }
        $type = str_ends_with($path, '.json') ? 'application/json; charset=utf-8'
            : (str_ends_with($path, '.csv') ? 'text/csv; charset=utf-8' : 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
        return response()->file($full, ['Content-Type' => $type]);
    }

    public function searchJson()
    {
        return app(StatsController::class)->searchJson();
    }
}

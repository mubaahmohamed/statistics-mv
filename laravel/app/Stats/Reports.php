<?php

namespace App\Stats;

use App\Models\Report;
use Illuminate\Support\Facades\Cache;
use Throwable;

/**
 * The error reports shown on series pages, from the reports table (filled by the form, moderated in the admin
 * portal). Pages that embed them (the home page and series pages) are cached with version() in their key, which the
 * admin portal changes whenever a report changes.
 */
final class Reports
{
    /** every report as report_row() in scripts/build_pages.py; null when the database cannot be read */
    public static function all(): ?array
    {
        try {
            return Report::orderByDesc('id')->get()->map(fn ($r) => $r->row())->all();
        } catch (Throwable $e) {
            report($e);
            return null;
        }
    }

    /** the approved reports (all, or one series'), as /api/reports gives them */
    public static function approved(?string $series = null): ?array
    {
        try {
            $q = Report::where('moderation', 'approved')->orderByDesc('id');
            if ($series !== null) {
                $q->where('series_id', $series);
            }
            return $q->get()->map(fn ($r) => array_diff_key($r->row(), ['m' => 1]))->all();
        } catch (Throwable $e) {
            report($e);
            return null;
        }
    }

    public static function version(): int
    {
        return (int) Cache::get('stats:reports-version', 0);
    }

    /** a report changed: the pages that show reports are worked out again */
    public static function changed(): void
    {
        Cache::forever('stats:reports-version', self::version() + 1);
    }
}

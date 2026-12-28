<?php

namespace App\Stats;

use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Http;
use Throwable;

/**
 * The error reports shown on series pages: GitHub issues whose title starts with "Data error: " (fetch_reports() and
 * report_row() in scripts/build_pages.py). Cached for ten minutes; null when GitHub cannot be reached, so a page never
 * waits on it. They move to MySQL with the report form.
 */
final class Reports
{
    public const PREFIX = 'Data error: ';

    public static function all(): ?array
    {
        $got = Cache::get('stats:reports');
        if ($got !== null) {
            return $got['rows'];
        }
        $rows = self::fetch();
        Cache::put('stats:reports', ['rows' => $rows], $rows === null ? 120 : 600);
        return $rows;
    }

    private static function fetch(): ?array
    {
        $out = [];
        try {
            for ($n = 1; $n <= 10; $n++) {
                $req = Http::timeout(15)->withHeaders(['Accept' => 'application/vnd.github+json', 'User-Agent' => 'statistics-mv-site']);
                if (config('stats.github_token')) {
                    $req = $req->withToken(config('stats.github_token'));
                }
                $got = $req->get('https://api.github.com/repos/' . config('stats.repo') . "/issues", ['state' => 'all', 'per_page' => 100, 'page' => $n])
                    ->throw()->json();
                foreach ($got as $i) {
                    if (empty($i['pull_request']) && str_starts_with($i['title'], self::PREFIX)
                        && in_array($i['author_association'] ?? '', ['OWNER', 'MEMBER', 'COLLABORATOR'], true)) {
                        $out[] = self::row($i);
                    }
                }
                if (count($got) < 100) {
                    break;
                }
            }
        } catch (Throwable $e) {
            report($e);
            return null;
        }
        return $out;
    }

    public static function body(?string $b): array
    {
        $b = str_replace("\r\n", "\n", (string) $b);
        $part = function (string $h) use ($b) {
            return preg_match('/### ' . $h . "[^\n]*\n```text\n([\\s\\S]*?)\n```/", $b, $m) ? $m[1] : null;
        };
        $problem = $part('What looks wrong');
        if ($problem === null) {
            return ['kind' => '', 'period' => '', 'problem' => trim(preg_replace('/[<>]/', '', $b))];
        }
        return ['kind' => $part('Type of error') ?? '', 'period' => $part('Period') ?? '', 'problem' => $problem];
    }

    public static function row(array $i): array
    {
        $labels = array_map(fn ($l) => mb_strtolower($l['name']), $i['labels'] ?? []);
        if ($i['state'] === 'closed') {
            $status = ($i['state_reason'] ?? null) === 'not_planned' || in_array('not an error', $labels, true) ? 'Not an error' : 'Fixed';
        } else {
            $status = in_array('confirmed', $labels, true) ? 'Confirmed'
                : (in_array('under review', $labels, true) || ! empty($i['comments']) || ! empty($i['assignee']) ? 'Under review' : 'Open');
        }
        $t = substr($i['title'], strlen(self::PREFIX));
        $id = preg_match('/^([A-Z]{3}\.\d{1,3}\.\d{3})\b/', $t, $m) ? $m[1] : '';
        $mod = in_array('rejected', $labels, true) ? 'rejected' : (in_array('approved', $labels, true) ? 'approved' : 'pending');
        return ['n' => $i['number'], 't' => $t, 'id' => $id, 's' => $status, 'm' => $mod,
            'c' => substr($i['created_at'], 0, 10), 'd' => substr($i['updated_at'], 0, 10), 'x' => substr($i['closed_at'] ?? '', 0, 10)]
            + self::body($i['body'] ?? null);
    }
}

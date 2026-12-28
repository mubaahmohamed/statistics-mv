<?php

namespace App\Console\Commands;

use App\Models\Report;
use App\Stats\Reports;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Http;

/**
 * Bring the error reports made before the move (GitHub issues titled "Data error: ...", with their moderation labels
 * and the team's replies) into the reports table, under the same numbers. Run once at the cut-over; running it again
 * skips the numbers already there. Reporters' emails were kept in Cloudflare KV and are not brought over.
 */
class ImportGitHubReports extends Command
{
    protected $signature = 'reports:import-github';   // GITHUB_TOKEN in the environment, if set, raises GitHub's rate limit

    protected $description = 'Import the error reports kept as GitHub issues';

    private const PREFIX = 'Data error: ';
    private const STAFF = ['OWNER', 'MEMBER', 'COLLABORATOR'];

    private function gh(string $path, array $q = [])
    {
        $req = Http::timeout(30)->withHeaders(['Accept' => 'application/vnd.github+json', 'User-Agent' => 'statistics-mv-site']);
        $token = getenv('GITHUB_TOKEN');
        if ($token) {
            $req = $req->withToken($token);
        }
        return $req->get('https://api.github.com/repos/' . config('stats.repo') . $path, $q)->throw()->json();
    }

    /** the parts of the form's issue body (parseBody() in functions/_lib/reports.js) */
    public static function body(?string $b): array
    {
        $b = str_replace(["\r\n", "\r"], "\n", (string) $b);
        $part = fn (string $h) => preg_match('/### ' . $h . "[^\n]*\n```text\n([\\s\\S]*?)\n```/", $b, $m) ? $m[1] : null;
        $problem = $part('What looks wrong');
        if ($problem === null) {
            return ['kind' => '', 'period' => '', 'problem' => trim(preg_replace('/[<>]/', '', $b)), 'correct' => ''];
        }
        return ['kind' => $part('Type of error') ?? '', 'period' => $part('Period') ?? '', 'problem' => $problem, 'correct' => $part('The correct figure') ?? ''];
    }

    /** status and moderation from the issue's state and labels (row() and moderation() in functions/_lib/reports.js) */
    public static function state(array $i): array
    {
        $labels = array_map(fn ($l) => mb_strtolower($l['name']), $i['labels'] ?? []);
        if ($i['state'] === 'closed') {
            $s = ($i['state_reason'] ?? null) === 'not_planned' || in_array('not an error', $labels, true) ? 'Not an error' : 'Fixed';
        } else {
            $s = in_array('confirmed', $labels, true) ? 'Confirmed'
                : (in_array('under review', $labels, true) || ! empty($i['comments']) || ! empty($i['assignee']) ? 'Under review' : 'Open');
        }
        $m = in_array('rejected', $labels, true) ? 'rejected' : (in_array('approved', $labels, true) ? 'approved' : 'pending');
        return [$s, $m];
    }

    public function handle(): int
    {
        $added = 0;
        for ($page = 1; $page <= 50; $page++) {
            $got = $this->gh('/issues', ['state' => 'all', 'per_page' => 100, 'page' => $page]);
            foreach ($got as $i) {
                if (! empty($i['pull_request']) || ! str_starts_with($i['title'], self::PREFIX) || ! in_array($i['author_association'] ?? '', self::STAFF, true)
                    || Report::whereKey($i['number'])->exists()) {
                    continue;
                }
                $t = substr($i['title'], strlen(self::PREFIX));
                $sid = preg_match('/^([A-Z]{3}\.\d{1,3}\.\d{3})\b/', $t, $mm) ? $mm[1] : '';
                [$status, $mod] = self::state($i);
                $p = self::body($i['body'] ?? '');
                $r = new Report(['series_id' => $sid, 'series_name' => trim(substr($t, strlen($sid))), 'kind' => $p['kind'], 'period' => $p['period'],
                    'problem' => $p['problem'], 'correct' => $p['correct'], 'status' => $status, 'moderation' => $mod,
                    'assignee' => $i['assignee']['login'] ?? '']);
                $r->id = $i['number'];
                $r->created_at = $i['created_at'];
                $r->updated_at = $i['updated_at'];
                $r->closed_at = $i['closed_at'];
                $r->timestamps = false;
                $r->save();
                if (! empty($i['comments'])) {
                    foreach ($this->gh("/issues/{$i['number']}/comments", ['per_page' => 100]) as $c) {
                        if (in_array($c['author_association'] ?? '', self::STAFF, true)) {
                            $r->replies()->create(['body' => $c['body'], 'by' => $c['user']['login'] ?? '', 'created_at' => $c['created_at'], 'updated_at' => $c['updated_at']]);
                        }
                    }
                }
                $added++;
            }
            if (count($got) < 100) {
                break;
            }
        }
        Reports::changed();
        $this->info("$added reports imported.");
        return self::SUCCESS;
    }
}

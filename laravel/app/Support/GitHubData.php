<?php

namespace App\Support;

use Illuminate\Http\Client\PendingRequest;
use Illuminate\Support\Facades\Http;
use RuntimeException;

/**
 * The admin portal's Data imports go through the repository, exactly as before (functions/_lib/data.js): a file is
 * saved into public/data/manual/inbox/ on main, the "Import data" workflow checks and imports it, and the data deploy
 * puts the rebuilt database on this site. Needs GITHUB_DATA_TOKEN: a fine-grained token for this repository only,
 * Contents and Actions read and write.
 */
final class GitHubData
{
    public const DIR = 'public/data/manual';
    public const MAX_BYTES = 15 * 1024 * 1024;
    public const EXT = ['csv', 'tsv', 'txt', 'xlsx', 'xlsm', 'json', 'db', 'sqlite', 'sqlite3', 'parquet'];
    public const WORKFLOWS = ['import' => 'import-data.yml', 'api' => 'sync-api-sources.yml', 'mma' => 'sync-mma.yml', 'yearbook' => 'sync-yearbook.yml'];

    public static function configured(): bool
    {
        return (string) config('stats.github_data_token') !== '';
    }

    public static function http(): PendingRequest
    {
        return Http::withToken((string) config('stats.github_data_token'))->timeout(30)->withHeaders([
            'Accept' => 'application/vnd.github+json', 'User-Agent' => 'statistics-mv-admin', 'X-GitHub-Api-Version' => '2022-11-28']);
    }

    public static function url(string $path): string
    {
        return 'https://api.github.com/repos/' . config('stats.repo') . $path;
    }

    /** a file's text on main, or null if it is not there */
    public static function raw(string $path): ?string
    {
        $r = self::http()->withHeaders(['Accept' => 'application/vnd.github.raw'])->get(self::url("/contents/$path"), ['ref' => 'main']);
        return $r->ok() ? $r->body() : null;
    }

    /** the files in a folder on main */
    public static function files(string $path): array
    {
        $r = self::http()->get(self::url("/contents/$path"), ['ref' => 'main']);
        return $r->ok() ? array_values(array_filter($r->json(), fn ($x) => ($x['type'] ?? '') === 'file')) : [];
    }

    /** create or replace a file on main; returns the commit */
    public static function put(string $path, string $bytes, string $message): string
    {
        $old = self::http()->get(self::url("/contents/$path"), ['ref' => 'main']);
        $body = ['message' => $message, 'branch' => 'main', 'content' => base64_encode($bytes),
            'committer' => ['name' => 'statistics-mv admin', 'email' => 'actions@users.noreply.github.com']];
        if ($old->ok()) {
            $body['sha'] = $old->json('sha');
        }
        $r = self::http()->put(self::url("/contents/$path"), $body);
        if (! $r->successful()) {
            throw new RuntimeException('github ' . $r->status());
        }
        return (string) $r->json('commit.sha');
    }

    /** a safe file name for the inbox: <yyyymmdd-hhmmss>-<name>.<ext>, or null for a file type the importer can't read */
    public static function inboxName(mixed $name, ?int $now = null): ?string
    {
        if (! preg_match('/^(.*?)\.([A-Za-z0-9]+)$/', trim(is_scalar($name) ? (string) $name : ''), $m) || ! in_array(strtolower($m[2]), self::EXT, true)) {
            return null;
        }
        $base = class_exists(\Normalizer::class) ? \Normalizer::normalize($m[1], \Normalizer::FORM_KD) : $m[1];
        $base = substr(preg_replace('/^[-.]+|[-.]+$/', '', preg_replace('/[^\w.-]+/', '-', $base)), 0, 60) ?: 'data';
        return gmdate('Ymd-His', $now ?? time()) . "-$base." . strtolower($m[2]);
    }

    /** CSV text -> rows (quotes, commas and new lines in quotes); empty rows dropped */
    public static function parseCsv(string $text): array
    {
        $rows = [];
        $row = [];
        $cell = '';
        $q = false;
        $n = strlen($text);
        for ($i = 0; $i < $n; $i++) {
            $c = $text[$i];
            if ($q) {
                if ($c === '"' && ($text[$i + 1] ?? '') === '"') {
                    $cell .= '"';
                    $i++;
                } elseif ($c === '"') {
                    $q = false;
                } else {
                    $cell .= $c;
                }
            } elseif ($c === '"') {
                $q = true;
            } elseif ($c === ',') {
                $row[] = $cell;
                $cell = '';
            } elseif ($c === "\n" || $c === "\r") {
                if ($c === "\r" && ($text[$i + 1] ?? '') === "\n") {
                    $i++;
                }
                $row[] = $cell;
                $rows[] = $row;
                $row = [];
                $cell = '';
            } else {
                $cell .= $c;
            }
        }
        if ($cell !== '' || $row) {
            $row[] = $cell;
            $rows[] = $row;
        }
        return array_values(array_filter($rows, fn ($r) => (bool) array_filter($r, fn ($x) => $x !== '')));
    }

    public static function toCsv(array $rows): string
    {
        return implode("\n", array_map(fn ($r) => implode(',', array_map(function ($v) {
            $s = $v === null ? '' : (string) $v;
            return preg_match('/[",\n\r]/', $s) ? '"' . str_replace('"', '""', $s) . '"' : $s;
        }, $r)), $rows)) . "\n";
    }

    /** imports.csv -> per file: {rows, imported, actions {add: n, ...}, series (count)} */
    public static function importLog(?string $text): array
    {
        $rows = self::parseCsv($text ?? '');
        if (! $rows) {
            return [];
        }
        $h = array_flip($rows[0]);
        $out = [];
        $series = [];
        foreach (array_slice($rows, 1) as $r) {
            $f = $r[$h['file']] ?? '';
            $o = &$out[$f];
            $o ??= ['rows' => 0, 'imported' => $r[$h['imported']] ?? '', 'actions' => [], 'series' => 0];
            $o['rows']++;
            $a = $r[$h['action']] ?? '';
            $o['actions'][$a] = ($o['actions'][$a] ?? 0) + 1;
            $series[$f][$r[$h['series']] ?? ''] = 1;
            if (strcmp($r[$h['imported']] ?? '', $o['imported']) > 0) {
                $o['imported'] = $r[$h['imported']];
            }
            unset($o);
        }
        foreach ($out as $f => &$o) {
            $o['series'] = count($series[$f]);
            $o['actions'] = (object) $o['actions'];
        }
        return $out;
    }

    /** the rows that take an imported file back, from imports.csv (undoRows() in functions/_lib/data.js) */
    public static function undoRows(?string $text, string $file): array
    {
        $rows = self::parseCsv($text ?? '');
        $h = array_flip($rows[0] ?? []);
        $get = fn ($r, $k) => $r[$h[$k] ?? -1] ?? '';
        $out = $skipped = $seen = [];
        $note = "Undo of the import $file";
        foreach (array_slice($rows, 1) as $r) {
            if ($get($r, 'file') !== $file) {
                continue;
            }
            [$a, $code, $p, $before] = [$get($r, 'action'), $get($r, 'series'), $get($r, 'period'), $get($r, 'before')];
            if (isset($seen["$code|$p"])) {
                continue;
            }
            $seen["$code|$p"] = 1;
            if ($a === 'revert') {
                $skipped[] = "$code $p";
                continue;
            }
            if (str_starts_with($code, 'man-')) {
                if ($a === 'add' && $before === '') {
                    $out[] = ['delete', $code, $p, '', $note];
                } elseif ($a === 'delete') {
                    $out[] = ['add', $code, $p, $before, $note];
                } else {
                    $out[] = ['correct', $code, $p, $before, $note];
                }
            } else {
                $out[] = ['revert', $code, $p, '', $note];
            }
        }
        return ['rows' => array_merge([['action', 'series', 'period', 'value', 'note']], $out), 'skipped' => $skipped];
    }

    /** an API source as the portal sends it -> the stored source, or an error message (a string) */
    public static function cleanSource(mixed $s): array|string
    {
        if (! is_array($s)) {
            return 'bad source';
        }
        $str = fn ($v, $n) => mb_substr(trim(is_scalar($v) ? (string) $v : ''), 0, $n);
        $o = ['id' => $str($s['id'] ?? '', 41), 'name' => $str($s['name'] ?? '', 120), 'enabled' => ($s['enabled'] ?? true) !== false,
            'url' => $str($s['url'] ?? '', 500), 'format' => ($s['format'] ?? '') === 'csv' ? 'csv' : 'json',
            'records' => $str($s['records'] ?? '', 120), 'period' => $str($s['period'] ?? '', 80), 'value' => $str($s['value'] ?? '', 80)];
        if (! preg_match('/^[a-z0-9][a-z0-9-]{0,40}$/', $o['id'])) {
            return 'the id: lower-case letters, digits and dashes';
        }
        if ($o['name'] === '') {
            return 'a name is needed';
        }
        if (! filter_var($o['url'], FILTER_VALIDATE_URL)) {
            return 'the address is not a web address';
        }
        if (parse_url($o['url'], PHP_URL_SCHEME) !== 'https') {
            return 'the address must start with https://';
        }
        if ($o['period'] === '' || $o['value'] === '') {
            return 'say which fields hold the period and the value';
        }
        if (! empty($s['series'])) {
            $o['series'] = $str($s['series'], 60);
            if (! preg_match('/^((mma|mbs|man)-[\w.-]+|SRC\.[A-Z]+\.\d+)$/', $o['series'])) {
                return 'the series: a source line such as mma-104 or SRC.MBS.00012';
            }
        } else {
            $n = is_array($s['new'] ?? null) ? $s['new'] : [];
            $o['new'] = [];
            foreach (['theme', 'table', 'name', 'unit', 'frequency', 'source', 'place'] as $k) {
                $o['new'][$k] = $str($n[$k] ?? '', 160);
            }
            if ($o['new']['theme'] === '' || $o['new']['name'] === '' || $o['new']['unit'] === '' || $o['new']['source'] === ''
                || ! preg_match('/^[AQMD]$/', $o['new']['frequency'])) {
                return 'a new series needs theme, name, unit, frequency and source';
            }
        }
        if (! empty($s['header'])) {
            $o['header'] = $str($s['header'], 60);
            $o['secret'] = strtoupper($str($s['secret'] ?? '', 60));
            if (! preg_match('/^[A-Za-z0-9-]+$/', $o['header']) || ! preg_match('/^API_SOURCE_[A-Z0-9_]+$/', $o['secret'])) {
                return 'the key: a header name, and the name of a GitHub secret starting with API_SOURCE_ (A–Z, 0–9, _)';
            }
        }
        return $o;
    }

    /** an API source's answer -> records (records() in scripts/api_sources.py) */
    public static function records(array $src, string $body): array
    {
        if (($src['format'] ?? 'json') === 'csv') {
            $rows = self::parseCsv(preg_replace('/^\x{FEFF}/u', '', $body));
            if (! $rows) {
                return [];
            }
            $h = array_map('trim', $rows[0]);
            return array_map(fn ($r) => array_combine($h, array_pad(array_slice($r, 0, count($h)), count($h), null)), array_slice($rows, 1));
        }
        $doc = json_decode($body, true);
        if ($doc === null && trim($body) !== 'null') {
            throw new RuntimeException('the answer is not JSON');
        }
        foreach (array_filter(explode('.', (string) ($src['records'] ?? ''))) as $part) {
            $doc = is_array($doc) && array_key_exists(ctype_digit($part) ? (int) $part : $part, $doc) ? $doc[ctype_digit($part) ? (int) $part : $part] : null;
        }
        if (! is_array($doc) || ! array_is_list($doc)) {
            throw new RuntimeException('no list of records at ' . (($src['records'] ?? '') !== '' ? "\"{$src['records']}\"" : 'the top level'));
        }
        return array_values(array_filter($doc, fn ($r) => is_array($r) && ! array_is_list($r)));
    }

    public static function field(array $rec, string $name): mixed
    {
        $v = $rec;
        foreach (explode('.', $name) as $k) {
            $v = is_array($v) ? ($v[$k] ?? null) : null;
        }
        return $v;
    }

    public static function runOf(array $r): array
    {
        return ['id' => $r['id'], 'status' => $r['status'], 'conclusion' => $r['conclusion'], 'at' => $r['created_at'],
            'done' => $r['updated_at'], 'url' => $r['html_url'], 'event' => $r['event'], 'sha' => $r['head_sha'], 'title' => $r['display_title'] ?? ''];
    }
}

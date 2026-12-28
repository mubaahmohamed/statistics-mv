<?php

namespace App\Http\Controllers\Admin;

use App\Http\Controllers\ApiController as PublicApi;
use App\Http\Controllers\Controller;
use App\Models\Ad;
use App\Models\DataUpload;
use App\Models\Idea;
use App\Models\Report;
use App\Models\Setting;
use App\Stats\Reports;
use App\Support\GitHubData as GH;
use App\Support\Text;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Storage;
use Throwable;

/**
 * The admin portal's API (public/assets/admin*.js), with the same addresses and answers as functions/api/admin/*.
 * Everyone signed in can look; only Admins can change things, except that staff may set the status of approved
 * reports and reply to them, and upload data files and start the data workflows (as before).
 */
class ApiController extends Controller
{
    private const MAX_KEEP = 30;
    private const MAX_IMG = 1024 * 1024;

    private static function json(mixed $d, int $status = 200): JsonResponse
    {
        return PublicApi::json($d, $status);
    }

    private function me(Request $request): array
    {
        return $request->user()->me();
    }

    private function body(Request $request): ?array
    {
        $b = json_decode($request->getContent(), true);
        return is_array($b) ? $b : null;
    }

    // ------------------------------------------------------------------ reports

    private function adminRow(Report $r): array
    {
        return $r->row() + ['u' => '', 'who' => $r->assignee, 'replies' => $r->replies()->count(), 'correct' => $r->correct, 'email' => $r->email ?? ''];
    }

    /** GET /api/admin/reports: the whole queue, with what the site never shows */
    public function reports(Request $request): JsonResponse
    {
        return self::json(['me' => $this->me($request), 'reports' => Report::orderByDesc('id')->get()->map(fn ($r) => $this->adminRow($r))->all()]);
    }

    /** POST /api/admin/reports/<n>: approve, reject (Admins), status, reply */
    public function report(Request $request, string $n): JsonResponse
    {
        $r = ctype_digit($n) ? Report::find((int) $n) : null;
        if (! $r) {
            return self::json(['error' => 'not_found'], 404);
        }
        $b = $this->body($request);
        $admin = $request->user()->isAdmin();
        switch ($b['action'] ?? null) {
            case 'approve':
            case 'reject':
                if (! $admin) {
                    return self::json(['error' => 'admin_only'], 403);
                }
                $r->moderation = $b['action'] === 'approve' ? 'approved' : 'rejected';
                break;
            case 'status':
                $s = (string) ($b['status'] ?? '');
                if (! in_array($s, Report::STATUSES, true)) {
                    return self::json(['error' => 'status'], 400);
                }
                if ($r->moderation !== 'approved') {
                    return self::json(['error' => 'not_approved'], 409);
                }
                $r->status = $s;
                $r->closed_at = in_array($s, ['Fixed', 'Not an error'], true) ? ($r->closed_at ?? now()) : null;
                break;
            case 'reply':
                $t = Text::clean($b['text'] ?? '', 2000);
                if ($t === null || $t === '') {
                    return self::json(['error' => 'text'], 400);
                }
                $r->replies()->create(['body' => $t, 'by' => $request->user()->email]);
                if ($r->status === 'Open') {
                    $r->status = 'Under review';
                }
                $r->assignee = $r->assignee ?: $request->user()->email;
                break;
            default:
                return self::json(['error' => 'bad_request'], 400);
        }
        $r->touch();
        $r->save();
        Reports::changed();
        return self::json($r->row());
    }

    // ------------------------------------------------------------------ feature ideas

    private function ideasState(Request $request): JsonResponse
    {
        return self::json(['me' => $this->me($request), 'statuses' => Idea::STATUSES,
            'ideas' => Idea::orderByDesc('id')->get()->map(fn ($i) => $i->forAdmin())->all()]);
    }

    public function ideas(Request $request): JsonResponse
    {
        return $this->ideasState($request);
    }

    public function ideasPost(Request $request): JsonResponse
    {
        if (! $request->user()->isAdmin()) {
            return self::json(['error' => 'admin_only'], 403);
        }
        $b = $this->body($request);
        if (! $b || ! preg_match('/^[0-9a-z]{13}$/', (string) ($b['id'] ?? ''))) {
            return self::json(['error' => 'bad_request'], 400);
        }
        $idea = Idea::find($b['id']);
        if (! $idea) {
            return self::json(['error' => 'not_found'], 404);
        }
        if (($b['op'] ?? '') === 'status') {
            $note = array_key_exists('note', $b) && $b['note'] !== null ? Text::clean($b['note'], PublicApi::IDEA['note']) : $idea->note;
            if (! in_array($b['status'] ?? null, Idea::STATUSES, true) || $note === null) {
                return self::json(['error' => 'bad_request'], 400);
            }
            $idea->update(['status' => $b['status'], 'note' => $note, 'by' => $request->user()->email]);
        } elseif (($b['op'] ?? '') === 'delete') {
            $idea->delete();
        } else {
            return self::json(['error' => 'bad_request'], 400);
        }
        return $this->ideasState($request);
    }

    // ------------------------------------------------------------------ adverts and social links

    private function promoState(Request $request): JsonResponse
    {
        return self::json(['me' => $this->me($request), 'max' => PublicApi::MAX_ADS, 'social' => PublicApi::social(),
            'ads' => Ad::orderBy('position')->get()->map(fn ($a) => $a->forAdmin())->all()]);
    }

    public function promo(Request $request): JsonResponse
    {
        return $this->promoState($request);
    }

    private static function cleanAd(mixed $b): array
    {
        $b = is_array($b) ? $b : [];
        $sponsor = Text::line($b['sponsor'] ?? '', 60);
        $title = Text::line($b['title'] ?? '', 90);
        if (! $sponsor) {
            return ['error' => 'sponsor'];
        }
        if ($title === null) {
            return ['error' => 'title'];
        }
        $link = Text::httpsUrl($b['link'] ?? '');
        if (! $link) {
            return ['error' => 'link'];
        }
        $day = fn ($v) => is_string($v) && preg_match('/^\d{4}-\d{2}-\d{2}$/', $v) && checkdate((int) substr($v, 5, 2), (int) substr($v, 8, 2), (int) substr($v, 0, 4));
        $start = (string) ($b['start'] ?? '');
        $end = (string) ($b['end'] ?? '');
        if (! $day($start)) {
            return ['error' => 'start'];
        }
        if ($end !== '' && (! $day($end) || $end < $start)) {
            return ['error' => 'end'];
        }
        return ['ad' => ['sponsor' => $sponsor, 'title' => $title, 'link' => $link, 'start' => $start, 'end' => $end, 'paused' => ! empty($b['paused'])]];
    }

    private static function imageType(string $bytes): string
    {
        if (strlen($bytes) > 8 && str_starts_with($bytes, "\x89PNG")) {
            return 'image/png';
        }
        if (strlen($bytes) > 3 && str_starts_with($bytes, "\xFF\xD8\xFF")) {
            return 'image/jpeg';
        }
        if (strlen($bytes) > 12 && substr($bytes, 0, 4) === 'RIFF' && substr($bytes, 8, 4) === 'WEBP') {
            return 'image/webp';
        }
        return '';
    }

    public function promoPost(Request $request): JsonResponse
    {
        if (! $request->user()->isAdmin()) {
            return self::json(['error' => 'admin_only'], 403);
        }
        $b = $this->body($request);
        if (! $b) {
            return self::json(['error' => 'bad_request'], 400);
        }
        $id = is_string($b['id'] ?? null) ? $b['id'] : '';
        $ad = $id !== '' ? Ad::find($id) : null;
        switch ($b['op'] ?? null) {
            case 'social':
                $out = [];
                foreach (PublicApi::SOCIAL as $k => $hosts) {
                    $v = trim(is_scalar($b['social'][$k] ?? null) ? (string) $b['social'][$k] : '');
                    if ($v === '') {
                        $out[$k] = '';
                        continue;
                    }
                    $u = Text::httpsUrl($v, $hosts);
                    if (! $u || strlen((string) parse_url($u, PHP_URL_PATH)) < 2) {
                        return self::json(['error' => 'field', 'field' => $k], 400);
                    }
                    $out[$k] = $u;
                }
                Setting::write('social', $out);
                break;
            case 'save':
                if ($id !== '' && ! $ad) {
                    return self::json(['error' => 'not_found'], 404);
                }
                if (! $ad && Ad::count() >= self::MAX_KEEP) {
                    return self::json(['error' => 'full'], 409);
                }
                $c = self::cleanAd($b['ad'] ?? null);
                if (isset($c['error'])) {
                    return self::json(['error' => 'field', 'field' => $c['error']], 400);
                }
                $ad ??= new Ad(['id' => self::newAdId(), 'position' => (int) Ad::max('position') + 1, 'img' => '', 'img_type' => '']);
                $ad->fill($c['ad']);
                if (! empty($b['image'])) {
                    $bytes = base64_decode((string) $b['image'], true);
                    $type = $bytes === false ? '' : self::imageType($bytes);
                    if ($type === '') {
                        return self::json(['error' => 'field', 'field' => 'image'], 400);
                    }
                    if (strlen($bytes) > self::MAX_IMG) {
                        return self::json(['error' => 'too_big'], 413);
                    }
                    Storage::disk('local')->put("promo/{$ad->id}", $bytes);
                    $ad->img = base_convert((string) (int) (microtime(true) * 1000), 10, 36);
                    $ad->img_type = $type;
                }
                if ($ad->img === '') {
                    return self::json(['error' => 'field', 'field' => 'image'], 400);
                }
                $ad->save();
                break;
            case 'pause':
                if (! $ad) {
                    return self::json(['error' => 'not_found'], 404);
                }
                $ad->update(['paused' => ! empty($b['paused'])]);
                break;
            case 'move':
                if (! $ad) {
                    return self::json(['error' => 'not_found'], 404);
                }
                $all = Ad::orderBy('position')->get()->values();
                $at = $all->search(fn ($a) => $a->id === $ad->id);
                $to = $at + ((int) ($b['dir'] ?? 0) > 0 ? 1 : -1);
                if ($to >= 0 && $to < $all->count()) {
                    $list = $all->all();
                    [$list[$at], $list[$to]] = [$list[$to], $list[$at]];
                    foreach ($list as $i => $a) {
                        $a->update(['position' => $i]);
                    }
                }
                break;
            case 'delete':
                if (! $ad) {
                    return self::json(['error' => 'not_found'], 404);
                }
                Storage::disk('local')->delete("promo/{$ad->id}");
                $ad->delete();
                break;
            default:
                return self::json(['error' => 'bad_request'], 400);
        }
        Cache::forget('promo:public');
        return $this->promoState($request);
    }

    private static function newAdId(): string
    {
        $s = '';
        foreach (str_split(random_bytes(8)) as $c) {
            $s .= base_convert((string) (ord($c) % 36), 10, 36);
        }
        return $s;
    }

    // ------------------------------------------------------------------ data imports (through the repository)

    /** GET /api/admin/data: the inbox, imported files, the import log, API sources, workflow runs */
    public function data(Request $request): JsonResponse
    {
        if (! GH::configured()) {
            return self::json(['error' => 'unavailable'], 503);
        }
        try {
            $inbox = GH::files(GH::DIR . '/inbox');
            $imported = GH::files(GH::DIR . '/imported');
            $log = GH::raw(GH::DIR . '/imports.csv');
            $sources = GH::raw(GH::DIR . '/sources.json');
            $errs = [];
            foreach ($inbox as $f) {
                if (str_ends_with($f['name'], '.errors.txt')) {
                    $errs[substr($f['name'], 0, -strlen('.errors.txt'))] = GH::raw($f['path']) ?? '';
                }
            }
            $runs = $workflows = [];
            foreach (GH::WORKFLOWS as $k => $file) {
                $r = GH::http()->get(GH::url("/actions/workflows/$file/runs"), ['per_page' => 10]);
                $w = GH::http()->get(GH::url("/actions/workflows/$file"));
                $runs[$k] = $r->ok() ? array_map([GH::class, 'runOf'], $r->json('workflow_runs') ?? []) : [];
                $workflows[$k] = $w->ok() ? $w->json('state') : 'unknown';
            }
        } catch (Throwable $e) {
            report($e);
            return self::json(['error' => 'unavailable'], 502);
        }
        $meta = [];
        $names = array_map(fn ($f) => preg_replace('/^\d{4}-\d{2}-\d{2}-/', '', $f['name']), array_merge($inbox, $imported));
        foreach (DataUpload::whereIn('name', $names)->get() as $u) {
            $meta[$u->name] = array_filter(['by' => $u->by, 'at' => $u->created_at->toIso8601String(), 'sha' => $u->sha, 'size' => $u->size,
                'kind' => $u->kind, 'of' => $u->of], fn ($v) => $v !== '' && $v !== null);
        }
        $src = json_decode($sources ?? '{}', true)['sources'] ?? [];
        return self::json(['me' => $this->me($request), 'live' => true,
            'inbox' => array_values(array_map(fn ($f) => ['name' => $f['name'], 'size' => $f['size'], 'error' => $errs[$f['name']] ?? ''],
                array_filter($inbox, fn ($f) => ! str_ends_with($f['name'], '.errors.txt') && $f['name'] !== 'README.md'))),
            'imported' => array_slice(array_reverse(array_map(fn ($f) => ['name' => $f['name'], 'file' => preg_replace('/^\d{4}-\d{2}-\d{2}-/', '', $f['name']),
                'date' => substr($f['name'], 0, 10)], $imported)), 0, 200),
            'log' => (object) GH::importLog($log), 'sources' => $src, 'runs' => $runs, 'workflows' => $workflows,
            'meta' => (object) $meta, 'deploy' => null]);
    }

    /** POST /api/admin/data/<action>: upload, undo, run, workflow, sources, test */
    public function dataAction(Request $request, string $action): JsonResponse
    {
        if (! GH::configured()) {
            return self::json(['error' => 'unavailable'], 503);
        }
        $b = $this->body($request);
        if (! $b) {
            return self::json(['error' => 'bad_request'], 400);
        }
        if (in_array($action, ['undo', 'workflow', 'sources'], true) && ! $request->user()->isAdmin()) {
            return self::json(['error' => 'admin_only'], 403);
        }
        $by = $request->user()->email;
        try {
            switch ($action) {
                case 'upload':
                    $name = GH::inboxName($b['name'] ?? '');
                    if (! $name) {
                        return self::json(['error' => 'type'], 400);
                    }
                    $bytes = base64_decode((string) ($b['data'] ?? ''), true);
                    if ($bytes === false) {
                        return self::json(['error' => 'bad_request'], 400);
                    }
                    if ($bytes === '') {
                        return self::json(['error' => 'empty'], 400);
                    }
                    if (strlen($bytes) > GH::MAX_BYTES) {
                        return self::json(['error' => 'too_big'], 413);
                    }
                    $sha = GH::put(GH::DIR . "/inbox/$name", $bytes, "Data import uploaded in the admin portal: $name");
                    DataUpload::create(['name' => $name, 'by' => $by, 'sha' => $sha, 'size' => strlen($bytes), 'kind' => ($b['kind'] ?? '') === 'manual' ? 'manual' : 'upload']);
                    return self::json(['name' => $name, 'sha' => $sha], 201);
                case 'undo':
                    $file = (string) ($b['file'] ?? '');
                    if (! preg_match('/^[\w.-]{1,120}$/', $file)) {
                        return self::json(['error' => 'bad_request'], 400);
                    }
                    $u = GH::undoRows(GH::raw(GH::DIR . '/imports.csv'), $file);
                    if (count($u['rows']) < 2) {
                        return self::json(['error' => 'nothing', 'skipped' => $u['skipped']], 404);
                    }
                    $name = GH::inboxName('undo-' . preg_replace('/\.[^.]+$/', '', $file) . '.csv');
                    $sha = GH::put(GH::DIR . "/inbox/$name", GH::toCsv($u['rows']), "Undo of the data import $file");
                    DataUpload::create(['name' => $name, 'by' => $by, 'sha' => $sha, 'kind' => 'undo', 'of' => $file]);
                    return self::json(['name' => $name, 'rows' => count($u['rows']) - 1, 'skipped' => $u['skipped']], 201);
                case 'run':
                    $file = GH::WORKFLOWS[$b['workflow'] ?? ''] ?? null;
                    if (! $file) {
                        return self::json(['error' => 'workflow'], 400);
                    }
                    $body = ['ref' => 'main'];
                    if (($b['workflow'] ?? '') === 'api' && ! empty($b['source'])) {
                        $body['inputs'] = ['source' => mb_substr((string) $b['source'], 0, 41)];
                    }
                    $r = GH::http()->post(GH::url("/actions/workflows/$file/dispatches"), $body);
                    return $r->successful() ? self::json(['started' => true]) : self::json(['error' => 'unavailable'], 502);
                case 'workflow':
                    $file = GH::WORKFLOWS[$b['workflow'] ?? ''] ?? null;
                    if (! $file || $b['workflow'] === 'import') {
                        return self::json(['error' => 'workflow'], 400);
                    }
                    $r = GH::http()->put(GH::url("/actions/workflows/$file/" . (! empty($b['enabled']) ? 'enable' : 'disable')));
                    return $r->successful() ? self::json(['enabled' => ! empty($b['enabled'])]) : self::json(['error' => 'unavailable'], 502);
                case 'sources':
                    if (! is_array($b['sources'] ?? null) || ! array_is_list($b['sources']) || count($b['sources']) > 100) {
                        return self::json(['error' => 'bad_request'], 400);
                    }
                    $clean = array_map([GH::class, 'cleanSource'], $b['sources']);
                    foreach ($clean as $i => $c) {
                        if (is_string($c)) {
                            return self::json(['error' => 'source', 'message' => 'Source ' . ($i + 1) . ": $c"], 400);
                        }
                    }
                    if (count(array_unique(array_column($clean, 'id'))) !== count($clean)) {
                        return self::json(['error' => 'source', 'message' => 'Two sources have the same id'], 400);
                    }
                    $old = json_decode(GH::raw(GH::DIR . '/sources.json') ?? '{}', true) ?: [];
                    GH::put(GH::DIR . '/sources.json', json_encode(['about' => $old['about'] ?? 'API sources connected in the admin portal.', 'sources' => $clean],
                        JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE) . "\n", 'API sources changed in the admin portal');
                    return self::json(['sources' => $clean]);
                case 'test':
                    return $this->testSource(is_array($b['source'] ?? null) ? $b['source'] : []);
                default:
                    return self::json(['error' => 'action'], 404);
            }
        } catch (Throwable $e) {
            report($e);
            return self::json(['error' => 'unavailable'], 502);
        }
    }

    /** read an API source once and show the first records as they would be imported (at most 2 MB, 10 seconds) */
    private function testSource(array $s): JsonResponse
    {
        $src = GH::cleanSource(['id' => 'test', 'name' => 'test'] + $s);
        if (is_string($src)) {
            return self::json(['error' => 'source', 'message' => $src], 400);
        }
        if (! empty($src['header'])) {
            return self::json(['error' => 'source', 'message' => 'A source with a key can only be tested by running it (the key is a GitHub secret).'], 400);
        }
        $host = (string) parse_url($src['url'], PHP_URL_HOST);
        if (! self::publicHost($host)) {
            return self::json(['error' => 'source', 'message' => 'The address must be a public web address.'], 400);
        }
        try {
            $r = Http::timeout(10)->withOptions(['allow_redirects' => false, 'stream' => true])
                ->withHeaders(['Accept' => 'application/json, text/csv, */*', 'User-Agent' => 'statistics-mv-importer'])->get($src['url']);
        } catch (Throwable $e) {
            return self::json(['error' => 'source', 'message' => 'The address answered nothing (timed out or refused)'], 400);
        }
        if (! $r->successful()) {
            return self::json(['error' => 'source', 'message' => 'The address answered ' . $r->status()], 400);
        }
        $stream = $r->toPsrResponse()->getBody();
        $body = '';
        while (! $stream->eof() && strlen($body) <= 2 * 1024 * 1024) {
            $body .= $stream->read(65536);
        }
        if (strlen($body) > 2 * 1024 * 1024) {
            return self::json(['error' => 'source', 'message' => 'The answer is larger than 2 MB: test it by running it.'], 400);
        }
        try {
            $recs = GH::records($src, $body);
        } catch (Throwable $e) {
            return self::json(['error' => 'source', 'message' => $e->getMessage()], 400);
        }
        return self::json(['records' => count($recs), 'fields' => array_slice(array_keys($recs[0] ?? []), 0, 30),
            'sample' => array_map(fn ($x) => ['period' => GH::field($x, $src['period']), 'value' => GH::field($x, $src['value'])], array_slice($recs, 0, 8))]);
    }

    /** the server fetches the address itself, so it must not reach this machine or its private network */
    private static function publicHost(string $host): bool
    {
        if ($host === '' || in_array(strtolower($host), ['localhost'], true)) {
            return false;
        }
        $ips = filter_var($host, FILTER_VALIDATE_IP) ? [$host] : (gethostbynamel($host) ?: []);
        foreach ($ips as $ip) {
            if (! filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_NO_PRIV_RANGE | FILTER_FLAG_NO_RES_RANGE)) {
                return false;
            }
        }
        return (bool) $ips;
    }
}

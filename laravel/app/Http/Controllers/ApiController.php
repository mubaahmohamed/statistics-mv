<?php

namespace App\Http\Controllers;

use App\Models\Ad;
use App\Models\Idea;
use App\Models\Report;
use App\Models\Setting;
use App\Stats\Catalog;
use App\Stats\Reports;
use App\Support\Text;
use App\Support\Turnstile;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Support\Facades\Storage;

/**
 * The public API the page scripts call: error reports (report.js), feature ideas (suggest.js) and the home page's
 * adverts and social links (promo.js). The same addresses, checks and answers as the Cloudflare functions it replaces.
 */
class ApiController extends Controller
{
    public const REPORT = ['period' => 40, 'problem' => 2000, 'correct' => 500, 'email' => 200, 'minProblem' => 20, 'links' => 2,
        'perHour' => 5, 'body' => 8192, 'minMs' => 3000];
    public const IDEA = ['title' => 90, 'minTitle' => 5, 'details' => 1500, 'minDetails' => 20, 'email' => 200, 'page' => 200,
        'note' => 300, 'body' => 6000, 'minMs' => 3000, 'perHour' => 5, 'links' => 2, 'keep' => 500];
    public const SOCIAL = [
        'facebook' => ['facebook.com', 'www.facebook.com', 'm.facebook.com', 'fb.com'],
        'x' => ['x.com', 'www.x.com', 'twitter.com', 'www.twitter.com'],
        'instagram' => ['instagram.com', 'www.instagram.com'],
        'linkedin' => ['linkedin.com', 'www.linkedin.com'],
    ];
    public const MAX_ADS = 3;
    private const ID = '/^[A-Z]{3}\.\d{1,3}\.\d{3}$/';

    public static function json(mixed $data, int $status = 200, array $headers = []): JsonResponse
    {
        return response()->json($data, $status, ['Cache-Control' => 'no-store'] + $headers, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    }

    /** a form's request: same site, JSON, not too long, not a bot. Returns the body or an error answer. */
    private function formBody(Request $request, int $max, int $minMs): array|JsonResponse
    {
        $origin = $request->headers->get('Origin');
        if (! $origin || $origin !== $request->getSchemeAndHttpHost()) {
            return self::json(['error' => 'origin'], 403);
        }
        if (! str_starts_with((string) $request->headers->get('Content-Type'), 'application/json')) {
            return self::json(['error' => 'type'], 415);
        }
        $raw = $request->getContent();
        if (strlen($raw) > $max) {
            return self::json(['error' => 'too_long'], 413);
        }
        $b = json_decode($raw, true);
        if (! is_array($b)) {
            return self::json(['error' => 'bad_request'], 400);
        }
        if (! empty($b['hp']) || ! (is_numeric($b['ms'] ?? null) && (float) $b['ms'] >= $minMs)) {     // the trap field; too quick
            return self::json(['error' => 'spam'], 400);
        }
        return $b;
    }

    /** at most $n a visitor an hour; the key holds no address, only a hash of it */
    private function overLimit(string $kind, Request $request, int $n): bool
    {
        $key = $kind . ':' . substr(hash('sha256', $request->ip() . '|' . gmdate('Y-m-d\TH')), 0, 32);
        if (RateLimiter::tooManyAttempts($key, $n)) {
            return true;
        }
        RateLimiter::hit($key, 3600);
        return false;
    }

    // ------------------------------------------------------------------ error reports

    /** POST /api/report: a report from the form; kept waiting until an Admin approves it */
    public function report(Request $request): JsonResponse
    {
        if (! Turnstile::configured()) {
            return self::json(['error' => 'unavailable'], 503);
        }
        $b = $this->formBody($request, self::REPORT['body'], self::REPORT['minMs']);
        if ($b instanceof JsonResponse) {
            return $b;
        }
        $L = self::REPORT;
        $f = ['series' => is_string($b['series'] ?? null) ? $b['series'] : '', 'kind' => is_string($b['kind'] ?? null) ? $b['kind'] : '',
            'period' => Text::clean($b['period'] ?? '', $L['period']), 'problem' => Text::clean($b['problem'] ?? '', $L['problem']),
            'correct' => Text::clean($b['correct'] ?? '', $L['correct'])];
        $email = trim(is_string($b['email'] ?? null) ? $b['email'] : '');
        if (! preg_match(self::ID, $f['series'])) {
            return self::json(['error' => 'series'], 400);
        }
        if (! in_array($f['kind'], Report::KINDS, true)) {
            return self::json(['error' => 'kind'], 400);
        }
        if ($f['period'] === null || $f['problem'] === null || $f['correct'] === null || mb_strlen($email) > $L['email']) {
            return self::json(['error' => 'too_long'], 400);
        }
        if (mb_strlen($f['problem']) < $L['minProblem']) {
            return self::json(['error' => 'problem'], 400);
        }
        if ($email !== '' && ! preg_match(Text::EMAIL, $email)) {
            return self::json(['error' => 'email'], 400);
        }
        if (Text::links($f['period'] . ' ' . $f['problem'] . ' ' . $f['correct']) > $L['links']) {
            return self::json(['error' => 'links'], 400);
        }
        if (! Turnstile::passes(is_string($b['ts'] ?? null) ? $b['ts'] : '', $request->ip())) {
            return self::json(['error' => 'check'], 400);
        }
        if ($this->overLimit('report', $request, $L['perHour'])) {
            return self::json(['error' => 'rate'], 429);
        }
        $cat = Catalog::get();
        $sid = $cat->sidOf($f['series']);
        if (! $sid) {
            return self::json(['error' => 'series'], 400);
        }
        $r = Report::create(['series_id' => $f['series'], 'series_name' => $cat->series[$sid]['name'], 'kind' => $f['kind'],
            'period' => $f['period'], 'problem' => $f['problem'], 'correct' => $f['correct'], 'email' => $email !== '' ? $email : null]);
        return self::json(['n' => $r->id], 201);
    }

    /** GET /api/reports(?series=ID): the approved reports, for the notice on series pages */
    public function reports(Request $request): JsonResponse
    {
        $series = $request->query('series');
        if ($series !== null && ! (is_string($series) && preg_match(self::ID, $series))) {
            return self::json(['error' => 'series'], 400);
        }
        $rows = Reports::approved($series);
        if ($rows === null) {
            return self::json(['error' => 'unavailable'], 503);
        }
        return self::json($rows, 200, ['Cache-Control' => 'public, max-age=300']);
    }

    /** GET /api/reports/<n>: one approved report with the team's replies */
    public function reportOne(string $n): JsonResponse
    {
        $r = ctype_digit($n) ? Report::with('replies')->find((int) $n) : null;
        if (! $r || $r->moderation !== 'approved') {
            return self::json(['error' => 'not_found'], 404);
        }
        $row = array_diff_key($r->row(), ['m' => 1]);
        $row['replies'] = $r->replies->map(fn ($x) => ['d' => $x->created_at->format('Y-m-d'), 'text' => str_replace(['<', '>'], '', trim($x->body))])->all();
        return self::json($row, 200, ['Cache-Control' => 'public, max-age=300']);
    }

    // ------------------------------------------------------------------ feature ideas

    /** POST /api/suggest: a feature idea, kept privately for the admin portal */
    public function suggest(Request $request): JsonResponse
    {
        if (! Turnstile::configured()) {
            return self::json(['error' => 'unavailable'], 503);
        }
        $b = $this->formBody($request, self::IDEA['body'], self::IDEA['minMs']);
        if ($b instanceof JsonResponse) {
            return $b;
        }
        $L = self::IDEA;
        $kind = is_string($b['kind'] ?? null) ? $b['kind'] : '';
        $title = Text::clean($b['title'] ?? '', $L['title']);
        $details = Text::clean($b['details'] ?? '', $L['details']);
        $email = trim(is_string($b['email'] ?? null) ? $b['email'] : '');
        $page = mb_substr(is_string($b['page'] ?? null) ? $b['page'] : '', 0, $L['page']);
        if (! in_array($kind, Idea::KINDS, true)) {
            return self::json(['error' => 'kind'], 400);
        }
        if ($title === null || $details === null || mb_strlen($email) > $L['email']) {
            return self::json(['error' => 'too_long'], 400);
        }
        $title = trim(str_replace("\n", ' ', $title));
        if (mb_strlen($title) < $L['minTitle']) {
            return self::json(['error' => 'title'], 400);
        }
        if (mb_strlen($details) < $L['minDetails']) {
            return self::json(['error' => 'details'], 400);
        }
        if ($email !== '' && ! preg_match(Text::EMAIL, $email)) {
            return self::json(['error' => 'email'], 400);
        }
        if (Text::links("$title $details") > $L['links']) {
            return self::json(['error' => 'links'], 400);
        }
        if (! Turnstile::passes(is_string($b['ts'] ?? null) ? $b['ts'] : '', $request->ip())) {
            return self::json(['error' => 'check'], 400);
        }
        if ($this->overLimit('idea', $request, $L['perHour'])) {
            return self::json(['error' => 'rate'], 429);
        }
        if (Idea::count() >= $L['keep']) {
            return self::json(['error' => 'full'], 503);
        }
        Idea::create(['id' => Idea::newId(), 'kind' => $kind, 'title' => $title, 'details' => $details,
            'page' => preg_match('/^\/[\w\-.\/#]*$/', $page) ? $page : '', 'email' => $email !== '' ? $email : null]);
        return self::json(['ok' => true], 201);
    }

    // ------------------------------------------------------------------ adverts and social links

    public static function social(): array
    {
        return array_merge(['facebook' => '', 'x' => '', 'instagram' => '', 'linkedin' => ''], (array) Setting::read('social', []));
    }

    /** GET /api/promo: the social links that are set and up to three live adverts */
    public function promo(): JsonResponse
    {
        $view = Cache::remember('promo:public', 300, function () {
            $day = Ad::today();
            $ads = Ad::orderBy('position')->get()->filter(fn ($a) => $a->isLive($day))->take(self::MAX_ADS)
                ->map(fn ($a) => ['id' => $a->id, 'sponsor' => $a->sponsor, 'title' => $a->title,
                    'img' => "/api/promo/img/{$a->id}?v={$a->img}", 'go' => "/api/promo/go/{$a->id}"])->values()->all();
            $social = array_filter(self::social(), fn ($v, $k) => isset(self::SOCIAL[$k]) && $v, ARRAY_FILTER_USE_BOTH);
            return ['social' => (object) $social, 'ads' => $ads];
        });
        return self::json($view, 200, ['Cache-Control' => 'public, max-age=300']);
    }

    /**
     * GET /api/promo/go/<id>: a click on an advert. Counted once per visitor, advert and hour, and only from a page
     * of this site; nothing about the visitor is kept. Always sends the browser on.
     */
    public function promoGo(Request $request, string $id): mixed
    {
        $ad = preg_match('/^[a-z0-9]{6,16}$/', $id) ? Ad::find($id) : null;
        if (! $ad || ! $ad->isLive(Ad::today())) {
            return redirect('/', 302);
        }
        $site = $request->getSchemeAndHttpHost();
        $fromSite = $request->headers->get('Sec-Fetch-Site') === 'same-origin' || str_starts_with((string) $request->headers->get('Referer'), "$site/");
        $key = 'click:' . $id . ':' . substr(hash('sha256', $request->ip() . '|' . gmdate('Y-m-d\TH')), 0, 32);
        if ($fromSite && Cache::add($key, 1, 3600)) {
            Ad::whereKey($id)->increment('clicks');
        }
        return response('', 302, ['Location' => $ad->link, 'Cache-Control' => 'no-store', 'Referrer-Policy' => 'origin']);
    }

    /** GET /api/promo/img/<id>?v=: an advert's picture; its address changes with the picture, so it is cached a year */
    public function promoImg(string $id): mixed
    {
        $ad = preg_match('/^[a-z0-9]{6,16}$/', $id) ? Ad::find($id) : null;
        $path = "promo/$id";
        if (! $ad || ! preg_match('/^image\/(png|jpeg|webp)$/', $ad->img_type) || ! Storage::disk('local')->exists($path)) {
            return response('Not found', 404, ['Content-Type' => 'text/plain']);
        }
        return response(Storage::disk('local')->get($path), 200, ['Content-Type' => $ad->img_type,
            'Cache-Control' => 'public, max-age=31536000, immutable', 'Content-Security-Policy' => "default-src 'none'",
            'X-Content-Type-Options' => 'nosniff']);
    }
}

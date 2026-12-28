<?php

namespace Tests\Feature;

use App\Models\Ad;
use App\Models\Idea;
use App\Models\Report;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Support\Facades\Storage;
use Tests\TestCase;

/** The public API: the error report and suggestion forms, the approved reports, the adverts. */
class FormsTest extends TestCase
{
    private const SITE = 'http://localhost';

    private bool $pass = true;

    private function turnstile(bool $ok = true): void
    {
        $this->pass = $ok;
        Http::fake(['challenges.cloudflare.com/*' => fn () => Http::response(['success' => $this->pass])]);
    }

    private function send(string $url, array $body, array $headers = [])
    {
        return $this->call('POST', $url, [], [], [], $this->transformHeadersToServerVars($headers + ['Origin' => self::SITE,
            'Content-Type' => 'application/json']), json_encode($body));
    }

    private function report(array $over = []): array
    {
        return $over + ['series' => 'TOU.24.003', 'kind' => 'Wrong value', 'period' => 'March 2025',
            'problem' => 'The figure for March looks ten times too large.', 'correct' => '', 'email' => 'someone@example.com',
            'hp' => '', 'ts' => 'token', 'ms' => 5000];
    }

    public function test_a_report_is_saved_pending_and_its_email_kept_private(): void
    {
        $this->turnstile();
        $r = $this->send('/api/report', $this->report());
        $r->assertStatus(201)->assertJsonStructure(['n']);
        $rep = Report::find($r->json('n'));
        $this->assertSame('pending', $rep->moderation);
        $this->assertSame('someone@example.com', $rep->email);
        $this->assertStringNotContainsString('someone@example.com', (string) \DB::table('reports')->value('email'));   // encrypted
        $this->getJson('/api/reports')->assertExactJson([]);                       // not shown until approved
    }

    public function test_report_checks(): void
    {
        $this->turnstile();
        $this->send('/api/report', $this->report(), ['Origin' => 'https://elsewhere.example'])->assertStatus(403)->assertJson(['error' => 'origin']);
        $this->send('/api/report', $this->report(['hp' => 'x']))->assertStatus(400)->assertJson(['error' => 'spam']);
        $this->send('/api/report', $this->report(['ms' => 500]))->assertStatus(400)->assertJson(['error' => 'spam']);
        $this->send('/api/report', $this->report(['kind' => 'Nope']))->assertStatus(400)->assertJson(['error' => 'kind']);
        $this->send('/api/report', $this->report(['problem' => 'short']))->assertStatus(400)->assertJson(['error' => 'problem']);
        $this->send('/api/report', $this->report(['series' => 'XXX.1.001']))->assertStatus(400)->assertJson(['error' => 'series']);
        $this->send('/api/report', $this->report(['problem' => 'see http://a.example http://b.example http://c.example please']))->assertJson(['error' => 'links']);
        $this->turnstile(false);
        $this->send('/api/report', $this->report())->assertStatus(400)->assertJson(['error' => 'check']);
        $this->assertSame(0, Report::count());
    }

    public function test_five_reports_an_hour(): void
    {
        $this->turnstile();
        for ($i = 0; $i < 5; $i++) {
            $this->send('/api/report', $this->report())->assertStatus(201);
        }
        $this->send('/api/report', $this->report())->assertStatus(429)->assertJson(['error' => 'rate']);
    }

    public function test_approved_reports_and_replies_are_public_without_email(): void
    {
        $r = Report::create(['series_id' => 'TOU.24.003', 'series_name' => 'Tourist Arrivals', 'kind' => 'Wrong value', 'problem' => 'Looks wrong for March 2025.',
            'correct' => '42', 'email' => 'someone@example.com', 'moderation' => 'approved', 'status' => 'Under review']);
        $r->replies()->create(['body' => 'Thanks, we are checking it.', 'by' => 'staff@example.com']);
        $list = $this->getJson('/api/reports?series=TOU.24.003')->assertOk()->json();
        $this->assertSame($r->id, $list[0]['n']);
        $one = $this->getJson("/api/reports/{$r->id}")->assertOk();
        $one->assertJsonPath('replies.0.text', 'Thanks, we are checking it.');
        $this->assertStringNotContainsString('example.com', $one->getContent());
        $this->assertStringNotContainsString('"42"', $one->getContent());
        $this->getJson('/api/reports?series=bad')->assertStatus(400);
    }

    public function test_an_idea_is_saved(): void
    {
        $this->turnstile();
        $this->send('/api/suggest', ['kind' => 'New data or series', 'title' => 'Fish catch by atoll', 'details' => 'Monthly fish catch for each atoll would help.',
            'email' => '', 'page' => '/theme/FIS/', 'hp' => '', 'ts' => 't', 'ms' => 4000])->assertStatus(201)->assertJson(['ok' => true]);
        $this->assertSame('Fish catch by atoll', Idea::first()->title);
        $this->send('/api/suggest', ['kind' => 'Other', 'title' => 'Hi', 'details' => 'x', 'ts' => 't', 'ms' => 4000])->assertJson(['error' => 'title']);
    }

    public function test_promo_shows_live_ads_and_counts_clicks_from_the_site(): void
    {
        Storage::fake('local');
        Storage::disk('local')->put('promo/abcdef12', "\x89PNG\r\n\x1a\nxxxx");
        Ad::create(['id' => 'abcdef12', 'sponsor' => 'A shop', 'title' => 'Hello', 'link' => 'https://shop.example/', 'start' => '2020-01-01',
            'img' => 'v1', 'img_type' => 'image/png']);
        Ad::create(['id' => 'paused01', 'sponsor' => 'B', 'link' => 'https://b.example/', 'start' => '2020-01-01', 'paused' => true, 'img' => 'v1', 'img_type' => 'image/png']);
        $p = $this->getJson('/api/promo')->assertOk()->json();
        $this->assertCount(1, $p['ads']);
        $this->assertSame('/api/promo/go/abcdef12', $p['ads'][0]['go']);
        $this->get('/api/promo/img/abcdef12')->assertOk()->assertHeader('Content-Type', 'image/png');
        $this->get('/api/promo/go/abcdef12', ['Referer' => self::SITE . '/'])->assertRedirect('https://shop.example/');
        $this->get('/api/promo/go/abcdef12', ['Referer' => self::SITE . '/'])->assertRedirect('https://shop.example/');   // same hour: once
        $this->get('/api/promo/go/abcdef12')->assertRedirect('https://shop.example/');                                  // not from the site
        $this->assertSame(1, Ad::find('abcdef12')->clicks);
        $this->get('/api/promo/go/paused01')->assertRedirect('/');
    }

    public function test_main_site_has_no_admin(): void
    {
        $this->get('/admin/')->assertRedirect('https://admin.statistics.mv/');
        $this->getJson('/api/admin/reports')->assertNotFound();
    }

}

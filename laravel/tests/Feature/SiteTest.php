<?php

namespace Tests\Feature;

use App\Http\Middleware\TrailingSlash;
use Tests\TestCase;

/** step 2: the other pages, the 404 page, the headers and the two site modes */
class SiteTest extends TestCase
{
    protected function setUp(): void
    {
        parent::setUp();
        $this->withoutMiddleware(TrailingSlash::class);   // the test client takes the slash off the end of addresses
    }

    public function test_pages_answer(): void
    {
        foreach (['/search/' => '<h1>Search</h1>', '/places/' => 'Atolls &amp; Islands', '/query/' => '<h1>Query</h1>',
                  '/gaps/' => '<h1>Data gaps</h1>', '/errors/' => '<h1>Report an error</h1>', '/about/' => 'statistics.mv',
                  '/privacy/' => 'Privacy', '/not-found/' => 'This page is a missing value'] as $url => $text) {
            $this->get($url)->assertOk()->assertSee($text, false);
        }
        $soon = $this->get('/coming-soon/')->assertOk();
        $soon->assertSee('<meta name="robots" content="noindex">', false);
        $soon->assertSee("script-src 'self' 'sha256-", false);
    }

    public function test_google_tag(): void
    {
        $this->get('/about/')->assertOk()->assertDontSee('googletagmanager', false);   // no ID: no tag
        config(['stats.ga_id' => 'G-TEST1234']);
        $about = $this->get('/about/')->assertOk();
        $about->assertSee('<meta name="ga-id" content="G-TEST1234">', false);
        $about->assertSee('https://www.googletagmanager.com/gtag/js?id=G-TEST1234', false);
        $about->assertSee('/assets/ga.js', false);
        $soon = $this->get('/coming-soon/')->assertOk();
        $soon->assertSee('gtag/js?id=G-TEST1234', false);
        $soon->assertSee("connect-src 'self' https://www.googletagmanager.com", false);
        $this->assertStringNotContainsString('googletagmanager', \App\Stats\Pages::adminPage());
        config(['stats.ga_id' => 'G-x"><script>']);                                  // not an ID: ignored
        $this->get('/about/')->assertOk()->assertDontSee('googletagmanager', false);
    }

    public function test_search_and_places_data(): void
    {
        $s = $this->get('/search.json')->assertOk()->json();
        $this->assertSame(['PRI.18.002', 'TOU.24.003', 'TOU.24.009'], array_column($s, 'i'));
        $this->assertSame('Maldives Immigration', $s[1]['s']);
        $p = $this->get('/places/index.json')->assertOk()->json();
        $this->assertSame([[2, 'Haa Dhaalu', 'HDh', 'atoll', 1]], $p['atolls']);
        $this->assertSame([[1, 2, 'Kulhudhuffushi', 1, 'residential', null]], $p['islands']);   // the database's kind
        $this->assertSame(['TOU.24.009' => [[2, 1]]], $p['s']);
    }

    public function test_gaps(): void
    {
        $r = $this->get('/gaps/')->assertOk();
        $r->assertSee('<span>Jun 2025</span>', false);
        $r->assertSee('<b>1</b><span>series with gaps</span>', false);
        $r->assertSee('Checked when the site was last built (2026-12-01)', false);
    }

    public function test_sitemap_and_robots(): void
    {
        $this->get('/sitemap.xml')->assertOk()->assertSee('<loc>https://statistics.mv/series/TOU.24.003/</loc><lastmod>2026-12-01</lastmod>', false);
        $this->get('/robots.txt')->assertOk()->assertSee('Sitemap: https://statistics.mv/sitemap.xml');
    }

    public function test_unknown_address_is_404_page(): void
    {
        $this->get('/no/such/page')->assertNotFound()->assertSee('This page is a missing value');
        $this->get('/series/NOT.00.000/data.json')->assertNotFound()->assertJson(['error' => 'Not found']);
    }

    public function test_security_headers(): void
    {
        $r = $this->get('/');
        $r->assertHeader('X-Frame-Options', 'DENY')->assertHeader('X-Content-Type-Options', 'nosniff');
        $r->assertHeader('Content-Security-Policy', "frame-ancestors 'none'; base-uri 'self'; object-src 'none'");
        $r->assertHeaderMissing('X-Robots-Tag');
    }

    public function test_coming_soon_mode(): void
    {
        config(['stats.coming_soon' => true]);
        $this->get('/')->assertOk()->assertSee("script-src 'self' 'sha256-", false)->assertDontSee('content="noindex"', false);
        $this->get('/series/TOU.24.003/')->assertNotFound()->assertSee("script-src 'self' 'sha256-", false);
        $this->get('/no/such/page')->assertNotFound()->assertSee("script-src 'self' 'sha256-", false);
        $this->get('/privacy/')->assertOk()->assertSee('Privacy');
        $this->get('/search.json')->assertOk();
        $this->get('/robots.txt')->assertOk()->assertDontSee('Sitemap');
        $this->get('/sitemap.xml')->assertNotFound();
    }

    public function test_test_site_mode(): void
    {
        config(['stats.test_site' => true]);
        $this->get('/robots.txt')->assertSee("Disallow: /\n", false)->assertHeader('X-Robots-Tag', 'noindex, nofollow');
        $this->get('/')->assertSee('<b>Test version</b>', false);
    }

    public function test_noindex_mode_keeps_the_admin(): void
    {
        config(['stats.noindex' => true]);
        $this->get('/robots.txt')->assertSee("Disallow: /\n", false)->assertHeader('X-Robots-Tag', 'noindex, nofollow');
        $this->get('/')->assertDontSee('<b>Test version</b>', false);
        $this->get('http://admin.statistics.mv/login')->assertOk();
    }

    public function test_trusted_proxies(): void
    {
        $fwd = ['REMOTE_ADDR' => '10.0.0.5', 'HTTP_X_FORWARDED_FOR' => '203.0.113.9'];
        \Illuminate\Support\Facades\Route::get('/__ip', fn () => request()->ip());
        $this->call('GET', '/__ip', [], [], [], $fwd)->assertSee('10.0.0.5');          // not trusted: the proxy's own
        config(['stats.trusted_proxies' => '10.0.0.0/8']);
        $this->call('GET', '/__ip', [], [], [], $fwd)->assertSee('203.0.113.9');
    }

    public function test_www_goes_to_the_site_address(): void
    {
        config(['app.url' => 'https://statistics.mv']);
        $this->get('https://www.statistics.mv/privacy/?a=1')->assertStatus(301)->assertRedirect('https://statistics.mv/privacy/?a=1');
        $this->get('https://statistics.mv/privacy/')->assertOk();
    }

    public function test_nested_web_folders_are_not_a_second_site(): void
    {
        config(['app.url' => 'https://statistics.mv', 'stats.admin_host' => 'admin.statistics.mv']);
        // Hostinger: public_html/admin is the admin subdomain's folder, so statistics.mv/admin/ reaches its index.php
        $via = fn (string $dir) => ['SCRIPT_NAME' => "/$dir/index.php", 'SCRIPT_FILENAME' => "/home/x/public_html/$dir/index.php", 'PHP_SELF' => "/$dir/index.php"];
        $this->call('GET', 'https://statistics.mv/admin/login', [], [], [], $via('admin'))->assertStatus(301)->assertRedirect('https://admin.statistics.mv/');
        $this->call('GET', 'https://statistics.mv/new/', [], [], [], $via('new'))->assertNotFound();
        $this->call('GET', 'https://statistics.mv/admin-new/series/', [], [], [], $via('admin-new'))->assertNotFound();
        $this->get('https://statistics.mv/about/')->assertOk();
    }
}

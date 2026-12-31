<?php

namespace Tests\Feature;

use App\Http\Middleware\TrailingSlash;
use Illuminate\Http\Request;
use Tests\TestCase;

/** The test client takes the slash off the end of an address, so the slash redirect is tested on its own. */
class StatsPagesTest extends TestCase
{
    protected function setUp(): void
    {
        parent::setUp();
        $this->withoutMiddleware(TrailingSlash::class);
    }

    public function test_home_page(): void
    {
        $r = $this->get('/');
        $r->assertOk()->assertHeader('Content-Type', 'text/html; charset=utf-8');
        $r->assertSee('Maldives in numbers, made simple');
        $r->assertSee('3 statistical series', false);          // the empty series is left out
        $r->assertSee('href="/theme/TOU/"', false);
        $r->assertSee('Tourist Arrivals, 2025', false);         // headline tile: the last full year's total
    }

    public function test_theme_page_and_index(): void
    {
        $this->get('/theme/TOU/')->assertOk()->assertSee('<h1 id="btitle">Tourism</h1>', false)->assertSee('2 series');
        $ix = $this->get('/theme/TOU/index.json')->assertOk()->json();
        $this->assertSame(['Maldives', 'HDh. Kulhudhuffushi'], $ix['places']);
        $this->assertSame([2024, 2025], $ix['s']['TOU.24.003']['y']);
        $this->get('/theme/XYZ/')->assertNotFound();
    }

    public function test_series_page(): void
    {
        $r = $this->get('/series/TOU.24.003/');
        $r->assertOk();
        $r->assertSee('<h1 class="sxh">Tourist Arrivals</h1>', false);
        $r->assertSee('via the Maldives Monetary Authority Statistics Database', false);   // the MMA credit
        $r->assertDontSee('database.mma.gov.mv/api/terms', false);                         // no terms link
        $r->assertSee('<td>Dec 2025</td><td class="n">146,000</td>', false);               // the total, newest first
        $this->get('/series/TOU.24.010/')->assertNotFound();                                 // no figures
        $this->get('/series/NOT.00.000/')->assertNotFound();
    }

    public function test_series_data(): void
    {
        $d = $this->get('/series/TOU.24.003/data.json')->assertOk()->assertHeader('Content-Type', 'application/json; charset=utf-8')->json();
        $this->assertSame('stack', $d['kind']);                 // a total and parts that add up
        $this->assertSame(['All nationalities', 0, 1], $d['m1'][0]);
        $this->assertCount(72, $d['rows']);
        $this->assertSame(['f' => 'M', 'a' => 0, 'm1' => 0, 'm2' => 0], $d['default']);
        $this->assertSame('line', $this->get('/series/PRI.18.002/data.json')->json('kind'));
    }

    public function test_addresses_end_in_a_slash(): void
    {
        $mw = new TrailingSlash();
        $next = fn () => response('page');
        $r = $mw->handle(Request::create('http://localhost/theme/TOU'), $next);
        $this->assertSame(301, $r->getStatusCode());
        $this->assertSame('http://localhost/theme/TOU/', $r->headers->get('Location'));
        $r = $mw->handle(Request::create('http://localhost/series/TOU.24.003?a=1'), $next);
        $this->assertSame('http://localhost/series/TOU.24.003/?a=1', $r->headers->get('Location'));
        foreach (['/theme/TOU/', '/series/TOU.24.003/data.json', '/assets/site.css', '/'] as $ok) {
            $this->assertSame('page', $mw->handle(Request::create("http://localhost$ok"), $next)->getContent(), $ok);
        }
        $this->assertSame('page', $mw->handle(Request::create('http://localhost/theme/TOU', 'POST'), $next)->getContent());
    }
}

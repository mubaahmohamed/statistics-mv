<?php

namespace Tests;

use App\Stats\Catalog;
use Illuminate\Foundation\Testing\TestCase as BaseTestCase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Http;
use PDO;

abstract class TestCase extends BaseTestCase
{
    protected static ?string $fixture = null;

    protected function setUp(): void
    {
        parent::setUp();
        config(['app.key' => 'base64:' . base64_encode(random_bytes(32))]);   // a fresh key for each test
        $this->app->forgetInstance('encrypter');
        Http::preventStrayRequests();
        Http::fake(['api.github.com/*' => Http::response([], 200)]);
        $this->artisan('migrate', ['--force' => true]);          // the site's own tables, in memory
        config(['database.connections.stats.database' => self::fixture(), 'stats.database' => self::fixture(),
            'stats.extras' => null, 'stats.coming_soon' => false, 'stats.test_site' => false,
            'stats.admin_host' => 'admin.statistics.mv', 'stats.turnstile_secret' => 'test-secret', 'stats.github_data_token' => '']);
        DB::purge('stats');
        Catalog::forget();
    }

    /**
     * a small statistics database with the tables and columns the site reads (scripts/build_db.py makes the real
     * one): two themes, three series, monthly and annual figures, a breakdown and an island
     */
    protected static function fixture(): string
    {
        if (self::$fixture && is_file(self::$fixture)) {
            return self::$fixture;
        }
        $f = sys_get_temp_dir() . '/stats-fixture-' . getmypid() . '.db';
        @unlink($f);
        $db = new PDO("sqlite:$f");
        $db->exec(<<<'SQL'
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
INSERT INTO meta VALUES ('built_at', '2026-12-01T06:00:00+00:00');
CREATE TABLE themes (id INTEGER PRIMARY KEY, code TEXT, name TEXT, description TEXT);
CREATE TABLE categories (id INTEGER PRIMARY KEY, code TEXT, name TEXT);
CREATE TABLE atolls (id INTEGER PRIMARY KEY, code TEXT, name TEXT, kind TEXT);
CREATE TABLE islands (id INTEGER PRIMARY KEY, atoll_id INTEGER, name TEXT, kind TEXT);
CREATE TABLE dimensions (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE members (id INTEGER PRIMARY KEY, name TEXT, dimension_id INTEGER, is_total INTEGER);
CREATE TABLE periods (id INTEGER PRIMARY KEY, code TEXT, frequency TEXT, start_date TEXT);
CREATE TABLE series (sid INTEGER PRIMARY KEY, series_id TEXT, code TEXT, theme_id INTEGER, category_id INTEGER, name TEXT,
  full_name TEXT, unit TEXT, description TEXT, frequency TEXT, year_value TEXT, first_period_id INTEGER, last_period_id INTEGER,
  status TEXT, has_projection INTEGER, original_source TEXT);
CREATE TABLE series_members (sid INTEGER, position INTEGER, member_id INTEGER, level INTEGER);
CREATE TABLE series_sources (sid INTEGER, source_code TEXT);
CREATE TABLE observations (sid INTEGER NOT NULL, period_id INTEGER NOT NULL, atoll_id INTEGER NOT NULL DEFAULT 0,
  island_id INTEGER NOT NULL DEFAULT 0, member_id INTEGER NOT NULL DEFAULT 0, member2_id INTEGER NOT NULL DEFAULT 0,
  value REAL, edition INTEGER, flag TEXT, PRIMARY KEY (sid, period_id, atoll_id, island_id, member_id, member2_id)) WITHOUT ROWID;
INSERT INTO themes VALUES (1, 'TOU', 'Tourism', ''), (2, 'PRI', 'Prices', '');
INSERT INTO categories VALUES (1, 'TOU.24', 'tourist arrivals'), (2, 'PRI.18', 'consumer prices');
INSERT INTO atolls VALUES (1, 'MV', 'Republic', 'national'), (2, 'HDh', 'Haa Dhaalu', 'atoll');
INSERT INTO islands VALUES (1, 2, 'Kulhudhuffushi', 'residential');
INSERT INTO dimensions VALUES (1, 'Nationality');
INSERT INTO members VALUES (1, 'All nationalities', 1, 1), (2, 'Europe', 1, 0), (3, 'Asia', 1, 0);
SQL);
        $periods = [];
        $pid = 0;
        foreach (['2024', '2025'] as $y) {
            $periods[$y] = ++$pid;
            $db->exec("INSERT INTO periods VALUES ($pid, '$y', 'A', '$y-01-01')");
            for ($m = 1; $m <= 12; $m++) {
                $c = sprintf('%s-%02d', $y, $m);
                $periods[$c] = ++$pid;
                $db->exec("INSERT INTO periods VALUES ($pid, '$c', 'M', '$c-01')");
            }
        }
        $db->exec("INSERT INTO series VALUES
            (1, 'TOU.24.003', 'c1', 1, 1, 'tourist arrivals', '', 'tourists', '', 'M', NULL, {$periods['2024-01']}, {$periods['2025-12']}, 'active', 0, 'Maldives Immigration'),
            (2, 'PRI.18.002', 'c2', 2, 2, 'inflation rate', '', '%', '', 'M', NULL, {$periods['2024-01']}, {$periods['2025-12']}, 'active', 0, ''),
            (3, 'TOU.24.009', 'c3', 1, 1, 'arrivals by island', '', 'tourists', '', 'A', NULL, {$periods['2024']}, {$periods['2025']}, 'active', 0, ''),
            (4, 'TOU.24.010', 'c4', 1, 1, 'empty series', '', '', '', 'A', NULL, NULL, NULL, 'active', 0, '')");
        $db->exec("INSERT INTO series_members VALUES (1, 0, 1, 0), (1, 1, 2, 1), (1, 2, 3, 1)");
        $db->exec("INSERT INTO series_sources VALUES (1, 'mma-12'), (2, 'mbs-5'), (3, 'mbs-6')");
        $ins = $db->prepare('INSERT INTO observations (sid, period_id, atoll_id, island_id, member_id, value, flag) VALUES (?,?,?,?,?,?,?)');
        $i = 0;
        foreach ($periods as $code => $p) {
            if (strlen($code) === 7) {
                $i++;
                $ins->execute([1, $p, 1, 0, 2, 50000 + 1000 * $i, null]);
                $ins->execute([1, $p, 1, 0, 3, 60000 + 500 * $i, null]);
                $ins->execute([1, $p, 1, 0, 1, 110000 + 1500 * $i, null]);
                if ($code !== '2025-06') {             // a gap: no inflation figure for June 2025
                    $ins->execute([2, $p, 1, 0, 0, round(1.5 + ($i % 5) * 0.37, 2), null]);
                }
            } else {
                $ins->execute([3, $p, 2, 1, 0, $code === '2024' ? 1200 : 1350.5, null]);
            }
        }
        return self::$fixture = $f;
    }
}

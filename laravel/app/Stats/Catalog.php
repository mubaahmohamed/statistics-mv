<?php

namespace App\Stats;

use Illuminate\Support\Facades\DB;
use PDO;

/**
 * Everything about the statistics database except the figures themselves: themes, categories, places, breakdown
 * members, periods and the series list. Read once per request from the read-only "stats" connection (the SQLite file
 * built by scripts/build_db.py), as load() in scripts/build_pages.py does.
 */
final class Catalog
{
    public array $themes = [];      // in id order: [id, code, name, description?]
    public array $themeById = [];
    public array $cats = [];        // id => [id, code, name (Title Case)]
    public array $atolls = [];
    public array $islands = [];
    public array $members = [];     // id => [id, name, dimension_id, is_total]
    public array $dims = [];        // id => name
    public array $periods = [];     // id => [code, frequency, start]
    /** @var array<int, array> sid => series row */
    public array $series = [];
    public array $order = [];       // sid => [member id => [position, level]]
    public array $lineage = [];     // sid => [source codes]

    private static ?Catalog $instance = null;

    public static function get(): Catalog
    {
        return self::$instance ??= new Catalog();
    }

    public static function forget(): void
    {
        self::$instance = null;
    }

    public static function pdo(): PDO
    {
        return DB::connection('stats')->getPdo();
    }

    /** changes whenever a new database is put in place: part of every cache key */
    public static function version(): string
    {
        $f = config('database.connections.stats.database');
        clearstatcache(true, $f);
        return is_file($f) ? substr(md5(filemtime($f) . ':' . filesize($f) . ':' . $f), 0, 12) : 'none';
    }

    private function __construct()
    {
        $db = self::pdo();
        $all = fn (string $sql) => $db->query($sql)->fetchAll(PDO::FETCH_ASSOC);
        foreach ($all('SELECT * FROM themes ORDER BY id') as $t) {
            $this->themes[] = $t;
            $this->themeById[(int) $t['id']] = $t;
        }
        foreach ($all('SELECT * FROM categories') as $c) {
            $c['name'] = Format::titleCase($c['name']);
            $this->cats[(int) $c['id']] = $c;
        }
        foreach ($all('SELECT * FROM atolls') as $a) {
            $this->atolls[(int) $a['id']] = $a;
        }
        foreach ($all('SELECT * FROM islands') as $i) {
            $this->islands[(int) $i['id']] = $i;
        }
        foreach ($all('SELECT * FROM members') as $m) {
            $this->members[(int) $m['id']] = $m;
        }
        foreach ($all('SELECT * FROM dimensions') as $d) {
            $this->dims[(int) $d['id']] = $d['name'];
        }
        foreach ($db->query('SELECT id, code, frequency, start_date FROM periods', PDO::FETCH_NUM) as [$id, $code, $f, $sd]) {
            $this->periods[(int) $id] = [$code, $f, $sd ?: $code];
        }
        foreach ($all('SELECT s.*, pf.code AS first_period, pl.code AS last_period FROM series s
                       LEFT JOIN periods pf ON pf.id = s.first_period_id
                       LEFT JOIN periods pl ON pl.id = s.last_period_id ORDER BY s.sid') as $r) {
            $r['raw_name'] = $r['name'];
            $r['name'] = Format::titleCase($r['name']);
            $this->series[(int) $r['sid']] = $r;
            $this->bySeriesId[$r['series_id']] = (int) $r['sid'];
        }
        foreach ($db->query('SELECT DISTINCT sid FROM observations', PDO::FETCH_NUM) as [$sid]) {
            $this->hasObs[(int) $sid] = true;
        }
        foreach ($db->query('SELECT sid, position, member_id, level FROM series_members', PDO::FETCH_NUM) as [$sid, $pos, $mid, $lvl]) {
            $this->order[(int) $sid][(int) $mid] = [(int) $pos, (int) $lvl];
        }
        foreach ($db->query('SELECT sid, source_code FROM series_sources', PDO::FETCH_NUM) as [$sid, $code]) {
            $this->lineage[(int) $sid][] = $code;
        }
    }

    public array $bySeriesId = [];  // series ID => sid
    public array $hasObs = [];      // sid => true, for series with figures (the only ones the site shows)

    public function sidOf(string $seriesId): ?int
    {
        $sid = $this->bySeriesId[$seriesId] ?? null;
        return $sid !== null && isset($this->hasObs[$sid]) ? $sid : null;
    }

    /** the series rows with figures, in database order */
    public function withObs(): array
    {
        return array_values(array_filter($this->series, fn ($r) => isset($this->hasObs[(int) $r['sid']])));
    }

    public function byTheme(int $themeId): array
    {
        return array_values(array_filter($this->withObs(), fn ($r) => (int) $r['theme_id'] === $themeId));
    }

    /**
     * what the home page needs of every series to choose its latest figures: status, frequency and period of the
     * latest figure, topic, theme and how many different values its last eight figures have. Needs every series'
     * figures, so it is worked out once per database (php artisan stats:refreshed) and cached.
     */
    public function summaries(): array
    {
        return \Illuminate\Support\Facades\Cache::rememberForever('stats:' . self::version() . ':summaries', function () {
            $out = $rank = [];
            foreach ($this->withObs() as $r) {
                $s = $this->load((int) $r['sid']);
                $vals = array_slice(array_values(array_filter(array_column($s->slice(), 1), fn ($v) => $v !== null)), -8);
                foreach ($s->obs as $o) {
                    $lab = $this->placeLabel([$o[2], $o[3]]);
                    if ($lab !== '' && ! isset($rank[$lab])) {
                        $rank[$lab] = $this->placeKey([$o[2], $o[3]]);
                    }
                }
                $out[] = ['id' => $s->id, 'status' => $r['status'], 'f' => $s->default['f'], 'latest' => $s->latest['period'] ?? null,
                    'cat' => (int) $r['category_id'], 'theme' => (int) $r['theme_id'],
                    'moves' => count(array_unique(array_map(fn ($v) => (string) (float) $v, $vals)))];
            }
            return ['series' => $out, 'rank' => $rank];
        });
    }

    /**
     * /theme/<CODE>/index.json for public/assets/browse.js: the places and breakdown items of every series in the
     * sector (theme_index() in scripts/build_pages.py)
     */
    public function themeIndex(int $themeId): array
    {
        $rank = $this->summaries()['rank'];
        $places = $items = $per = [];
        foreach ($this->byTheme($themeId) as $r) {
            $s = $this->load((int) $r['sid']);
            $ps = $ms = [];
            $ys = [];
            foreach ($s->obs as $o) {
                $lab = $this->placeLabel([$o[2], $o[3]]);
                if ($lab !== '') {
                    $ps[$lab] = 1;
                }
                foreach ([$o[4], $o[5]] as $m) {
                    if ($m) {
                        $ms[$s->memberName($m)] = 1;
                    }
                }
                if (preg_match('/^\d{4}/', $o[0], $y)) {
                    $ys[] = (int) $y[0];
                }
            }
            foreach ($ps as $p => $_) {
                $places[$p] = ($places[$p] ?? 0) + 1;
            }
            foreach ($ms as $m => $_) {
                $items[$m] = ($items[$m] ?? 0) + 1;
            }
            $per[$s->id] = [array_keys($ps), array_keys($ms), $ys ? [min($ys), max($ys)] : null];
        }
        $pl = array_map('strval', array_keys($places));
        usort($pl, fn ($a, $b) => Format::cmp($rank[$a] ?? [9, $a], $rank[$b] ?? [9, $b]));
        $it = array_map('strval', array_keys($items));
        usort($it, fn ($a, $b) => Format::cmp([-$items[$a], $a], [-$items[$b], $b]));
        $pi = array_flip($pl);
        $ii = array_flip($it);
        $out = [];
        foreach ($per as $sid => [$ps, $ms, $y]) {
            $a = array_map(fn ($p) => $pi[(string) $p], $ps);
            $b = array_map(fn ($m) => $ii[(string) $m], $ms);
            sort($a);
            sort($b);
            $out[$sid] = ['p' => $a, 'm' => $b, 'y' => $y];
        }
        return ['places' => $pl, 'items' => $it, 's' => $out];
    }

    public function load(int $sid): Series
    {
        return new Series($this, $this->series[$sid]);
    }

    /** "HDh. Hanimaadhoo", an atoll's name, "Maldives" for the whole country, or "" */
    public function placeLabel(array $k): string
    {
        [$aid, $iid] = $k;
        if ($iid && isset($this->islands[$iid])) {
            $a = $this->atolls[(int) $this->islands[$iid]['atoll_id']] ?? [];
            return ! empty($a['code']) ? "{$a['code']}. {$this->islands[$iid]['name']}" : $this->islands[$iid]['name'];
        }
        if (isset($this->atolls[$aid])) {
            return $this->atolls[$aid]['code'] === 'MV' ? 'Maldives' : $this->atolls[$aid]['name'];
        }
        return '';
    }

    /** the order of locations: Maldives, then atolls and cities north to south, each followed by its islands */
    public function placeKey(array $k): array
    {
        [$aid, $iid] = $k;
        $lab = $this->placeLabel($k);
        if ($lab === 'Maldives') {
            return [0, 0, 0, $lab];
        }
        if ($iid && isset($this->islands[$iid])) {
            return [1, (int) $this->islands[$iid]['atoll_id'], 1, $lab];
        }
        return isset($this->atolls[$aid]) ? [1, $aid, 0, $lab] : [2, 0, 0, $lab];
    }

    public function catName(?int $cid, string $default = ''): string
    {
        return $this->cats[(int) $cid]['name'] ?? $default;
    }
}

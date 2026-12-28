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
                    'moves' => count(array_unique(array_map(fn ($v) => (string) (float) $v, $vals))),
                    'search' => $this->searchEntry($s), 'places' => $this->placeKeys($s), 'gaps' => self::seriesGaps($s)];
            }
            return ['series' => $out, 'rank' => $rank];
        });
    }

    /** strings sorted as Python sorts them (by code point), with numeric strings kept as strings */
    public static function sortedStrings(array $a): array
    {
        $a = array_map('strval', $a);
        sort($a, SORT_STRING);
        return $a;
    }

    /** one series' entry in /search.json (search_index() in scripts/build_pages.py) */
    private function searchEntry(Series $s): array
    {
        $places = $mem = $fa = [];
        foreach ($s->obs as $o) {
            $places[$this->placeLabel([$o[2], $o[3]])] = 1;
            foreach ([$o[4], $o[5]] as $m) {
                if ($m) {
                    $mem[$s->memberName($m)] = 1;
                }
            }
            if ($o[6] !== null) {
                $fa[$o[1]] = 1;
            }
        }
        unset($places['']);
        $places = self::sortedStrings(array_keys($places));
        $mem = self::sortedStrings(array_keys($mem));
        $fa = implode('', self::sortedStrings(array_keys($fa)));
        $lt = $s->latest;
        $e = ['i' => $s->id, 'n' => $s->name, 't' => $s->theme()['name'], 'c' => $s->category(), 'u' => $s->unit ?? '',
            'f' => Format::FREQ_NAME[$s->default['f']] ?? '', 'fc' => $s->default['f']];
        if (strlen($fa) > 1) {
            $e['fa'] = $fa;
        }
        return $e + ['s' => $s->sourceName(), 'r' => Format::plabel($s->first_period) . '–' . Format::plabel($s->last_period),
            'v' => $lt ? Format::fmt($lt['value']) . ' ' . ($s->unit ?? '') . ' (' . Format::plabel($lt['period']) . ')' : '',
            'k' => mb_substr(implode(' ', [$s->full_name ?? '', $s->description ?? '', implode(' ', $places),
                implode(' ', array_slice($mem, 0, 200))]), 0, 6000)];
    }

    /** the atolls and islands a series has figures for, as [atoll id, island id] (places_index()) */
    private function placeKeys(Series $s): array
    {
        $keys = [];
        foreach ($s->obs as $o) {
            [$aid, $iid] = [$o[2], $o[3]];
            if ($iid && ! $aid && isset($this->islands[$iid])) {
                $aid = (int) $this->islands[$iid]['atoll_id'];
            }
            if (isset($this->atolls[$aid]) && ! in_array($this->atolls[$aid]['kind'], ['national', 'aggregate'], true)) {
                $keys["$aid,$iid"] = [$aid, $iid];
            }
        }
        $keys = array_values($keys);
        usort($keys, fn ($a, $b) => $a <=> $b);
        return $keys;
    }

    public const GAP_FREQ = ['A' => 1, 'Q' => 4, 'M' => 12];      // daily series are not checked for gaps

    public static function periodOrd(string $code, string $f): int
    {
        $y = (int) substr($code, 0, 4);
        if ($f === 'A') {
            return $y;
        }
        return $y * self::GAP_FREQ[$f] + (int) ($f === 'Q' ? substr($code, -1) : substr($code, 5, 2)) - 1;
    }

    /** [[frequency, first, last, missing periods, periods in range]] for each frequency with periods missing */
    public static function seriesGaps(Series $s): array
    {
        $by = [];
        foreach ($s->obs as $o) {
            if (isset(self::GAP_FREQ[$o[1]])) {
                $by[$o[1]][self::periodOrd($o[0], $o[1])] = true;
            }
        }
        $out = [];
        foreach ($by as $f => $have) {
            $lo = min(array_keys($have));
            $hi = max(array_keys($have));
            $miss = [];
            for ($n = $lo; $n <= $hi; $n++) {
                if (! isset($have[$n])) {
                    $miss[] = $n;
                }
            }
            if ($miss) {
                $out[] = [(string) $f, $lo, $hi, $miss, $hi - $lo + 1];
            }
        }
        return $out;
    }

    /** extras.json from scripts/site_extras.py (island types and last update dates), or nothing */
    public function extras(): array
    {
        $f = config('stats.extras');
        $x = $f && is_file($f) ? json_decode(file_get_contents($f), true) : null;
        return is_array($x) ? $x + ['island_types' => [], 'updates' => []] : ['island_types' => [], 'updates' => []];
    }

    /** the day the database was built (YYYY-MM-DD) */
    public function built(): string
    {
        $v = self::pdo()->query("SELECT value FROM meta WHERE key = 'built_at'")->fetchColumn();
        return $v ? substr($v, 0, 10) : date('Y-m-d', filemtime(config('database.connections.stats.database')));
    }

    public function observationCount(): int
    {
        return (int) self::pdo()->query('SELECT COUNT(*) FROM observations')->fetchColumn();
    }

    /** /search.json: every series, by ID */
    public function searchIndex(): array
    {
        $out = array_column($this->summaries()['series'], 'search');
        usort($out, fn ($a, $b) => strcmp($a['i'], $b['i']));
        return $out;
    }

    /** /places/index.json for public/assets/places.js: atolls and cities, their islands, and each series' places */
    public function placesIndex(): array
    {
        $kinds = $this->extras()['island_types'];
        $sp = $an = $in = [];
        foreach ($this->summaries()['series'] as $sum) {
            if (! $sum['places']) {
                continue;
            }
            $sp[$sum['id']] = $sum['places'];
            foreach (array_unique(array_column($sum['places'], 0)) as $a) {
                $an[$a] = ($an[$a] ?? 0) + 1;
            }
            foreach (array_unique(array_filter(array_column($sum['places'], 1))) as $i) {
                $in[$i] = ($in[$i] ?? 0) + 1;
            }
        }
        $atolls = $this->atolls;
        ksort($atolls);
        $islands = array_values($this->islands);
        usort($islands, fn ($a, $b) => strcmp($a['name'], $b['name']) ?: $a['id'] <=> $b['id']);
        $outA = $outI = [];
        foreach ($atolls as $a) {
            if (! empty($an[$a['id']])) {
                $outA[] = [(int) $a['id'], $a['name'], $a['code'], $a['kind'], $an[$a['id']]];
            }
        }
        foreach ($islands as $i) {
            if (! empty($in[$i['id']])) {
                $outI[] = array_merge([(int) $i['id'], (int) $i['atoll_id'], $i['name'], $in[$i['id']]], $kinds[(string) $i['id']] ?? [$i['kind'], null]);
            }
        }
        return ['atolls' => $outA, 'islands' => $outI, 's' => $sp];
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

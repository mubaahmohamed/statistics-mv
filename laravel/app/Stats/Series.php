<?php

namespace App\Stats;

use PDO;

/**
 * One series and its figures, with the view it opens with (default), its latest value and its values for the chart
 * (data.json). Ported from scripts/build_pages.py: Series, choose_default, latest, year_total, data_json,
 * chart_kind, is_stock, source_name.
 *
 * An observation is [period code, period frequency, atoll id, island id, member, member2, value, flag].
 */
final class Series
{
    public array $row;
    public string $id;
    public int $sid;
    public string $name;
    public ?string $unit;
    public array $obs = [];
    public array $default;
    public ?array $latest;
    public array $order;
    public array $lineage;

    public function __construct(public Catalog $cat, array $row)
    {
        $this->row = $row;
        $this->sid = (int) $row['sid'];
        $this->id = $row['series_id'];
        $this->name = $row['name'];
        $this->unit = $row['unit'];
        $this->order = $cat->order[$this->sid] ?? [];
        $this->lineage = $cat->lineage[$this->sid] ?? [];
        $st = Catalog::pdo()->prepare('SELECT period_id, atoll_id, island_id, member_id, member2_id, value, flag
                                       FROM observations WHERE sid = ? ORDER BY period_id, atoll_id, island_id, member_id, member2_id');
        $st->execute([$this->sid]);
        $obs = [];
        foreach ($st->fetchAll(PDO::FETCH_NUM) as $n => [$pid, $aid, $iid, $m1, $m2, $v, $fl]) {
            [$code, $f, $start] = $cat->periods[(int) $pid];
            $obs[] = [$code, $f, (int) $aid, (int) $iid, (int) $m1, (int) $m2, $v === null ? null : $v + 0, $fl ?: null, $start, $n];
        }
        usort($obs, fn ($a, $b) => Format::cmp([$a[8], $a[0], $a[9]], [$b[8], $b[0], $b[9]]));
        $this->obs = array_map(fn ($o) => array_slice($o, 0, 8), $obs);
        $this->chooseDefault();
        $this->latest = $this->computeLatest();
    }

    public function __get(string $k): mixed
    {
        return $this->row[$k] ?? null;
    }

    public function theme(): array
    {
        return $this->cat->themes[(int) $this->row['theme_id'] - 1];
    }

    public function category(): string
    {
        return $this->cat->catName((int) $this->row['category_id']);
    }

    public function placeLabel(int $aid, int $iid): string
    {
        return $this->cat->placeLabel([$aid, $iid]);
    }

    public function memberName(int $m): string
    {
        return $this->cat->members[$m]['name'] ?? '';
    }

    private function isTotal(int $m): bool
    {
        return $m === 0 || ! empty($this->cat->members[$m]['is_total']);
    }

    private function pos(int $m): int
    {
        return $this->order[$m][0] ?? 999;
    }

    /** [period, value, flag] of the default view, oldest first */
    public function slice(): array
    {
        $d = $this->default;
        $out = [];
        foreach ($this->obs as $o) {
            if ($o[1] === $d['f'] && $o[2] === $d['a'][0] && $o[3] === $d['a'][1] && $o[4] === $d['m1'] && $o[5] === $d['m2']) {
                $out[] = [$o[0], $o[6], $o[7]];
            }
        }
        return $out;
    }

    /** published figures of the default view (no projections, no gaps) */
    public function actual(): array
    {
        return array_values(array_filter($this->slice(), fn ($r) => ! $r[2] && $r[1] !== null));
    }

    private function chooseDefault(): void
    {
        $freq = $this->row['frequency'];
        if (! $this->obs) {
            $this->default = ['f' => $freq, 'a' => [0, 0], 'm1' => 0, 'm2' => 0];
            return;
        }
        $fcount = [];
        foreach ($this->obs as $o) {
            $fcount[$o[1]] = ($fcount[$o[1]] ?? 0) + 1;
        }
        if (! isset($fcount[$freq])) {
            $best = null;
            foreach ($fcount as $k => $n) {          // most_common(1): the first of the largest
                if ($best === null || $n > $fcount[$best]) {
                    $best = $k;
                }
            }
            $freq = $best;
        }
        $newest = $count = $size = $keys = [];
        foreach ($this->obs as [$p, $pf, $aid, $iid, $m1, $m2, $v, $fl]) {
            if ($pf === $freq) {
                $k = "$aid,$iid,$m1,$m2";
                $keys[$k] ??= [[$aid, $iid], $m1, $m2];
                $count[$k] = ($count[$k] ?? 0) + 1;
                if ($v !== null && ! $fl) {
                    $y = substr($p, 0, 4);
                    $newest[$k] = strcmp($newest[$k] ?? '', $y) >= 0 ? ($newest[$k] ?? '') : $y;
                }
            }
        }
        $top = '';
        foreach ($newest as $y) {
            if (strcmp($y, $top) > 0) {
                $top = $y;
            }
        }
        $additive = ! preg_match('/%|index|per |rate|ratio|mvr|usd|us\$|rufiyaa|million|°c|millimetres|hours|number$/u',
            mb_strtolower((string) $this->unit));
        if ($additive) {
            foreach ($this->obs as [$p, $pf, $aid, $iid, $m1, $m2, $v, $fl]) {
                if ($pf === $freq && $v !== null && ! $fl && substr($p, 0, 4) === $top) {
                    $k = "$aid,$iid,$m1,$m2";
                    $size[$k] = max($size[$k] ?? 0, abs($v));
                }
            }
        }
        $key = function (string $k) use ($newest, $top, $size, $count, $keys) {
            [$a, $m1, $m2] = $keys[$k];
            return [($newest[$k] ?? '') !== $top, $this->cat->placeLabel($a) !== 'Maldives', $a !== [0, 0],
                ! $this->isTotal($m1), ! $this->isTotal($m2), -($size[$k] ?? 0), -$count[$k], $this->pos($m1), $this->pos($m2)];
        };
        $best = $this->argmin(array_keys($count), $key);
        // a part of the country with newer figures gives way to the whole-country total when that is at most three
        // years older
        $nat = fn (string $k) => $this->cat->placeLabel($keys[$k][0]) === 'Maldives' || $keys[$k][0] === [0, 0];
        if (! $nat($best) && $top !== '') {
            $whole = array_values(array_filter(array_keys($newest), fn ($k) => $nat($k) && $this->isTotal($keys[$k][1])
                && $this->isTotal($keys[$k][2]) && (int) $newest[$k] >= (int) $top - 3));
            if ($whole) {
                $best = $this->argmin($whole, fn ($k) => [-(int) $newest[$k], $keys[$k][0] !== [0, 0], -$count[$k]]);
            }
        }
        [$a, $m1, $m2] = $keys[$best];
        $this->default = ['f' => $freq, 'a' => $a, 'm1' => $m1, 'm2' => $m2];
    }

    private function argmin(array $items, callable $key): mixed
    {
        $best = null;
        $bk = null;
        foreach ($items as $it) {
            $k = $key($it);
            if ($best === null || Format::cmp($k, $bk) < 0) {
                [$best, $bk] = [$it, $k];
            }
        }
        return $best;
    }

    private function computeLatest(): ?array
    {
        $rows = array_values(array_filter($this->slice(), fn ($r) => $r[1] !== null));
        $actual = array_values(array_filter($rows, fn ($r) => ! $r[2])) ?: $rows;
        if (! $actual) {
            return null;
        }
        [$p, $v] = end($actual);
        $prev = count($actual) > 1 ? $actual[count($actual) - 2] : [null, null, null];
        $ya = Format::yearAgo($p, $this->default['f']);
        $ago = null;
        if ($ya !== null) {
            foreach ($actual as $r) {
                if ($r[0] === $ya) {
                    $ago = $r[1];
                    break;
                }
            }
        }
        return ['period' => $p, 'value' => $v, 'prev' => $prev[1], 'prev_period' => $prev[0], 'ago' => $ago, 'ago_period' => $ya];
    }

    /** the last complete calendar year of a monthly or quarterly count, and the year before */
    public function yearTotal(): ?array
    {
        $per = ['M' => 12, 'Q' => 4][$this->default['f']] ?? null;
        if (! $per) {
            return null;
        }
        $by = [];
        foreach ($this->slice() as [$p, $v, $fl]) {
            if (! $fl && $v !== null) {
                $by[substr($p, 0, 4)][] = $v;
            }
        }
        $full = array_keys(array_filter($by, fn ($vs) => count($vs) === $per));
        $full = array_map('strval', $full);
        sort($full, SORT_STRING);
        if (! $full) {
            return null;
        }
        $y = end($full);
        $py = (string) ((int) $y - 1);
        return ['period' => $y, 'value' => array_sum($by[$y]), 'prev' => in_array($py, $full, true) ? array_sum($by[$py]) : null,
            'prev_period' => $py];
    }

    public function isStock(): bool
    {
        if (in_array($this->id, Site::STOCK, true)) {
            return true;
        }
        $ratio = preg_match('/%|percent|basis points|\bratios?\b|\brates?\b|\bindex\b/i', ($this->unit ?? '') . ' ' . $this->name);
        return $this->row['year_value'] === 'end' && ! $ratio && ! in_array($this->id, Site::NOT_STOCK, true);
    }

    /** the agency that produced the figures, not the database they were taken from */
    public function sourceName(): string
    {
        if (isset(Site::SOURCE_OVERRIDE[$this->id])) {
            return Site::SOURCE_OVERRIDE[$this->id];
        }
        $src = trim((string) $this->row['original_source']);
        if (str_starts_with($src, 'Maldives Monetary Authority, ')) {
            $src = substr($src, strlen('Maldives Monetary Authority, '));
        }
        if ($src !== '') {
            return Site::SOURCE_SPELLING[$src] ?? $src;
        }
        foreach ($this->lineage as $c) {
            if (str_starts_with($c, 'mma-')) {
                return 'Maldives Monetary Authority';
            }
        }
        return 'Maldives Bureau of Statistics';
    }

    public function usesMma(): bool
    {
        return (bool) array_filter($this->lineage, fn ($c) => str_starts_with($c, 'mma-'));
    }

    public function usesMbs(): bool
    {
        return (bool) array_filter($this->lineage, fn ($c) => str_starts_with($c, 'mbs-'));
    }

    /**
     * the values for public/assets/series.js: lists of periods, places and members, and rows of
     * [period, place, member, member2, value(, flag)] pointing into them
     */
    public function dataJson(bool $defaultOnly = false, ?string $since = null, ?string $kind = null): array
    {
        $d = $this->default;
        $obs = $this->obs;
        if ($defaultOnly) {
            $obs = array_values(array_filter($obs, fn ($o) => $o[1] === $d['f'] && $o[2] === $d['a'][0] && $o[3] === $d['a'][1]
                && $o[4] === $d['m1'] && $o[5] === $d['m2']));
        }
        if ($since) {
            $obs = array_values(array_filter($obs, fn ($o) => strcmp($o[0], $since) >= 0));
        }
        $pidx = [];
        foreach ($obs as $o) {
            $pidx[$o[0] . '|' . $o[1]] ??= count($pidx);
        }
        $places = [];
        foreach ($obs as $o) {
            $places["$o[2],$o[3]"] = [$o[2], $o[3]];
        }
        $places = array_values($places);
        usort($places, fn ($a, $b) => Format::cmp($this->cat->placeKey($a), $this->cat->placeKey($b)));
        $mlist = function (int $i) use ($obs) {
            $ms = [];
            foreach ($obs as $o) {
                $ms[$o[$i]] = $o[$i];
            }
            $ms = array_values($ms);
            usort($ms, fn ($a, $b) => Format::cmp([$this->pos($a), $this->memberName($a)], [$this->pos($b), $this->memberName($b)]));
            $dim = [];
            foreach ($ms as $m) {
                if ($m) {
                    $name = $this->cat->dims[(int) $this->cat->members[$m]['dimension_id']] ?? "\0";
                    $dim[$name] = ($dim[$name] ?? 0) + 1;
                }
            }
            $topDim = null;
            foreach ($dim as $name => $n) {
                if ($topDim === null || $n > $dim[$topDim]) {
                    $topDim = $name;
                }
            }
            $items = array_map(fn ($m) => [$m ? $this->memberName($m) : 'All', $this->order[$m][1] ?? 0,
                $m && ! empty($this->cat->members[$m]['is_total']) ? 1 : 0], $ms);
            return [$items, array_flip($ms), $topDim === null || $topDim === "\0" ? null : (string) $topDim];
        };
        [$m1, $r1, $d1] = $mlist(4);
        [$m2, $r2, $d2] = $mlist(5);
        $ra = [];
        foreach ($places as $j => $k) {
            $ra["$k[0],$k[1]"] = $j;
        }
        $rows = [];
        foreach ($obs as [$p, $f, $aid, $iid, $x1, $x2, $v, $fl]) {
            $r = [$pidx["$p|$f"], $ra["$aid,$iid"], $r1[$x1], $r2[$x2], $v === null || ! Format::isInt($v) ? $v : (int) $v];
            if ($fl) {
                $r[] = $fl;
            }
            $rows[] = $r;
        }
        $periods = [];
        foreach (array_keys($pidx) as $pk) {
            $periods[] = explode('|', $pk, 2);
        }
        $agg = ['total' => 'sum', 'average' => 'average', 'end' => 'last'][$this->row['year_value'] ?? ''] ?? null;   // as AGG in build_pages.py
        return ['id' => $this->id, 'name' => $this->name, 'unit' => $this->unit ?? ''] + ($agg ? ['agg' => $agg] : []) + [
            'kind' => $kind ?? $this->chartKind($rows, $periods, $m1, $m2, $d['f']),
            'periods' => $periods, 'places' => array_map(fn ($k) => $this->cat->placeLabel($k), $places),
            'dims' => [$d1, $d2], 'm1' => $m1, 'm2' => $m2, 'rows' => $rows,
            'default' => ['f' => $d['f'], 'a' => $ra[$d['a'][0] . ',' . $d['a'][1]] ?? 0, 'm1' => $r1[$d['m1']] ?? 0, 'm2' => $r2[$d['m2']] ?? 0]];
    }

    /** "stack" for a total and its parts, "bar" for stocks and series of three periods or fewer, else "line" */
    public function chartKind(array $rows, array $periods, array $m1, array $m2, string $f): string
    {
        if (! in_array($this->id, Site::NOT_STACKED, true)
            && ! preg_match('/%|percent|\bper\b|\bindex\b|\brates?\b|\bratios?\b|\baverage|\bmean\b|\bdeflator/i', ($this->unit ?? '') . ' ' . $this->name)
            && self::stacks($rows, $m1, $m2)) {
            return 'stack';
        }
        $n = count(array_unique(array_map(fn ($p) => $p[0], array_filter($periods, fn ($p) => $p[1] === $f))));
        return $this->isStock() || $n <= 3 ? 'bar' : 'line';
    }

    /** whether the rows hold a total with two or more parts that fit inside it in 95% of the periods checked */
    public static function stacks(array $rows, array $m1, array $m2): bool
    {
        foreach ($rows as $r) {
            if ($r[4] !== null && $r[4] < 0) {
                return false;
            }
        }
        $val = [];
        foreach ($rows as $r) {
            if ($r[4] !== null) {
                $val["$r[0],$r[1],$r[3]"][$r[2]] = $r[4];
            }
        }
        $groups = [];
        foreach ($m1 as $t => $m) {
            $kids = [];
            for ($j = $t + 1; $j < count($m1); $j++) {
                if ($m1[$j][1] <= $m[1]) {
                    break;
                }
                if ($m1[$j][1] === $m[1] + 1) {
                    $kids[] = $j;
                }
            }
            if (count($kids) >= 2) {
                $groups[] = [$t, $kids, 1];
            }
        }
        $tot2 = array_keys(array_filter($m2, fn ($m) => $m[2]));
        if (count($tot2) === 1 && count($m2) >= 3) {
            $groups[] = [$tot2[0], array_values(array_filter(array_keys($m2), fn ($i) => $i !== $tot2[0])), 2];
        }
        $ok = $bad = 0;
        foreach ($groups as [$t, $kids, $which]) {
            if ($which === 1) {
                $sets = $val;
            } else {
                $sets = [];
                foreach ($val as $key => $v) {
                    [$p, $a, $x2] = explode(',', $key);
                    foreach ($v as $x1 => $y) {
                        $sets["$p,$a,$x1"][(int) $x2] = $y;
                    }
                }
            }
            foreach ($sets as $v) {
                if (isset($v[$t]) && array_intersect_key($v, array_flip($kids))) {
                    $sum = 0;
                    foreach ($kids as $k) {
                        $sum += $v[$k] ?? 0;
                    }
                    $sum <= $v[$t] * 1.006 + 0.02 ? $ok++ : $bad++;
                }
            }
        }
        return $ok > 0 && $ok >= 0.95 * ($ok + $bad);
    }
}

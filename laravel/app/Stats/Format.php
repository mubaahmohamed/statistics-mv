<?php

namespace App\Stats;

/**
 * Formatting for people, ported from scripts/build_pages.py so the pages read exactly as before: numbers, period
 * labels, changes, Title Case. e() escapes as Python's html.escape does.
 */
final class Format
{
    public const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    public const FREQ_NAME = ['A' => 'Annual', 'Q' => 'Quarterly', 'M' => 'Monthly', 'D' => 'Daily', 'F' => 'Fiscal year'];

    private const SMALL_WORDS = ['a', 'an', 'the', 'and', 'but', 'or', 'nor', 'for', 'so', 'yet', 'as', 'at', 'by', 'in',
        'of', 'off', 'on', 'per', 'to', 'up', 'via', 'vs', 'from', 'into', 'onto', 'with'];
    private const KEEP_LOWER = ['kg', 'km', 'mm', 'ml', 'm', 'e.g.', 'i.e.', 'etc.'];

    /** HTML escaping, the same characters and entities as Python's html.escape(quote=True). */
    public static function e(?string $s): string
    {
        return str_replace(['&', '<', '>', '"', "'"], ['&amp;', '&lt;', '&gt;', '&quot;', '&#x27;'], (string) $s);
    }

    public static function plabel(?string $code): string
    {
        $code = (string) $code;
        if (preg_match('/^(\d{4})-(\d{2})$/', $code, $m)) {
            return self::MONTHS[(int) $m[2] - 1] . ' ' . $m[1];
        }
        if (preg_match('/^(\d{4})-Q([1-4])$/', $code, $m)) {
            return "Q{$m[2]} {$m[1]}";
        }
        if (preg_match('/^(\d{4})-(\d{2})-(\d{2})$/', $code, $m)) {
            return (int) $m[3] . ' ' . self::MONTHS[(int) $m[2] - 1] . ' ' . $m[1];
        }
        return $code;
    }

    /** '1988-01' -> "Jan '88", '2026-Q3' -> "Q3 '26", '2026' -> '2026' */
    public static function shortPeriod(?string $code): string
    {
        $code = (string) $code;
        if (preg_match('/^(\d{4})-(\d{2})(?:-\d{2})?$/', $code, $m)) {
            return self::MONTHS[(int) $m[2] - 1] . " '" . substr($m[1], 2);
        }
        if (preg_match('/^(\d{4})-Q([1-4])$/', $code, $m)) {
            return "Q{$m[2]} '" . substr($m[1], 2);
        }
        return $code;
    }

    public static function isInt(int|float $v): bool
    {
        return is_int($v) || (is_finite($v) && floor($v) == $v);
    }

    /** a fixed-point number with thousands separators, rounded as Python's format() does (correctly, from binary) */
    public static function fixed(float $v, int $dp): string
    {
        $s = sprintf("%.{$dp}F", $v);
        $neg = str_starts_with($s, '-');
        if ($neg) {
            $s = substr($s, 1);
        }
        [$int, $frac] = array_pad(explode('.', $s, 2), 2, null);
        $int = preg_replace('/\B(?=(\d{3})+(?!\d))/', ',', $int);
        return ($neg ? '-' : '') . $int . ($frac !== null ? ".$frac" : '');
    }

    /** a number for people; the same rules as fmt() in public/assets/series.js */
    public static function fmt(int|float|null $v): string
    {
        if ($v === null) {
            return '–';
        }
        $a = abs($v);
        $dp = $a >= 1000 || self::isInt($v) ? 0 : ($a >= 100 ? 1 : 2);
        return str_replace('-', '−', self::fixed((float) $v, $dp));
    }

    public static function pctUnit(?string $unit): bool
    {
        return str_contains((string) $unit, '%') || preg_match('/\bper ?cent/i', (string) $unit) === 1;
    }

    public static function valueHtml(int|float|null $v, ?string $unit): string
    {
        if (! $unit) {
            return self::fmt($v);
        }
        return trim($unit) === '%' ? self::fmt($v) . '%' : self::fmt($v) . '<small>' . self::e($unit) . '</small>';
    }

    /** [text, css class]: percentage points for percentages, else percent change */
    public static function change(int|float|null $cur, int|float|null $prev, ?string $unit): array
    {
        if ($cur === null || $prev === null) {
            return ['', ''];
        }
        if (self::pctUnit($unit)) {
            $d = $cur - $prev;
            $txt = self::fmt(abs($d)) . ' pts';
        } else {
            if ($prev == 0 || ($prev < 0) !== ($cur < 0)) {
                return ['', ''];
            }
            $d = ($cur - $prev) / abs($prev) * 100;
            $txt = (abs($d) < 1000 ? self::fmt(abs($d)) : 'over 999') . '%';
        }
        $arrow = $d > 0 ? '▲' : ($d < 0 ? '▼' : '■');
        return ["$arrow $txt", $d > 0 ? 'up' : ($d < 0 ? 'down' : '')];
    }

    public static function yearAgo(string $code, string $freq): ?string
    {
        if ($freq === 'A' && ctype_digit($code)) {
            return (string) ((int) $code - 1);
        }
        if ($freq === 'M' || $freq === 'Q') {
            return ((int) substr($code, 0, 4) - 1) . substr($code, 4);
        }
        return null;
    }

    /** Title Case, exactly as title_case() in scripts/build_pages.py */
    public static function titleCase(?string $text): ?string
    {
        if ($text === null || $text === '') {
            return $text;
        }
        $parts = preg_split('/(*UCP)(\s+)/u', $text, -1, PREG_SPLIT_DELIM_CAPTURE);
        $words = [];
        foreach ($parts as $i => $w) {
            if (preg_match('/(*UCP)\S/u', $w)) {
                $words[] = $i;
            }
        }
        $out = $parts;
        $start = true;
        $last = count($words) - 1;
        foreach ($words as $n => $i) {
            $w = $parts[$i];
            preg_match('/^[(\["\'‘“]*/u', $w, $lm);
            $lead = $lm[0];
            $core = substr($w, strlen($lead));
            $bare = mb_strtolower(preg_replace('/(*UCP)[^\w.\'’%-]+$/u', '', $core));
            $firstOrLast = $n === 0 || $n === $last || $start || $lead !== '';
            $tail = mb_substr($core, 1);
            if (in_array(mb_strtolower($core), self::KEEP_LOWER, true) || in_array($bare, self::KEEP_LOWER, true)
                || preg_match('/[A-Z]/', $tail)) {
                $new = $core;
            } elseif (in_array($bare, self::SMALL_WORDS, true) && ! $firstOrLast) {
                $new = mb_strtolower($core);
            } else {
                $new = implode('-', array_map(fn ($s) => mb_strtoupper(mb_substr($s, 0, 1)) . mb_substr($s, 1), explode('-', $core)));
                $new = preg_replace_callback("/^([A-Z]['’])([a-z])/u", fn ($m) => $m[1] . strtoupper($m[2]), $new);
            }
            $out[$i] = $lead . $new;
            $start = preg_match('/[:–—]$/u', $w) === 1 || in_array($w, ['-', '–', '—', '·'], true);
        }
        return implode('', $out);
    }

    /** a period's end in months since year 0, so monthly and quarterly periods compare */
    public static function periodEnd(string $code): int
    {
        $y = (int) substr($code, 0, 4);
        if (str_contains($code, '-Q')) {
            return $y * 12 + (int) substr($code, -1) * 3;
        }
        return $y * 12 + (strlen($code) >= 7 ? (int) substr($code, 5, 2) : 12);
    }

    /** Python-ordered comparison of two tuples (lists): strings by code point, numbers and booleans by value */
    public static function cmp(array $a, array $b): int
    {
        foreach ($a as $i => $x) {
            if (! array_key_exists($i, $b)) {
                return 1;
            }
            $y = $b[$i];
            if (is_array($x) && is_array($y)) {
                $c = self::cmp($x, $y);
            } elseif (is_string($x) && is_string($y)) {
                $c = strcmp($x, $y) <=> 0;
            } else {
                $c = (is_bool($x) ? (int) $x : $x) <=> (is_bool($y) ? (int) $y : $y);
            }
            if ($c !== 0) {
                return $c;
            }
        }
        return count($a) <=> count($b);
    }

    /** json.dumps(x, ensure_ascii=False) with Python's default separators (", " and ": ") */
    public static function pyJson(mixed $v): string
    {
        if (is_array($v)) {
            if (array_is_list($v)) {
                return '[' . implode(', ', array_map([self::class, 'pyJson'], $v)) . ']';
            }
            $parts = [];
            foreach ($v as $k => $x) {
                $parts[] = self::pyJson((string) $k) . ': ' . self::pyJson($x);
            }
            return '{' . implode(', ', $parts) . '}';
        }
        if (is_string($v)) {
            return json_encode($v, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
        }
        return json_encode($v);
    }
}

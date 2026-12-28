<?php

namespace App\Support;

/** Checks on what visitors type (as clean() and links() in functions/_lib/reports.js). */
final class Text
{
    public const EMAIL = '/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/';

    /**
     * plain text only: no control characters, no markup, no backticks; @-mentions broken up. Null when longer than
     * max characters.
     */
    public static function clean(mixed $v, int $max): ?string
    {
        $s = is_scalar($v) ? (string) $v : '';
        $s = preg_replace('/\r\n?/', "\n", $s);
        $s = preg_replace('/[\x{0000}-\x{0008}\x{000b}-\x{001f}\x{007f}]/u', '', $s) ?? '';
        $s = str_replace(['<', '>', '`'], ['', '', "'"], $s);
        $s = trim(preg_replace('/@(?=\w)/u', "@\u{200B}", $s));
        return mb_strlen($s) > $max ? null : $s;
    }

    /** one line of plain text (adverts), or null when too long */
    public static function line(mixed $v, int $max): ?string
    {
        $s = is_scalar($v) ? (string) $v : '';
        $s = trim(preg_replace('/\s+/u', ' ', preg_replace('/[\x{0000}-\x{001f}\x{007f}<>]/u', ' ', $s)));
        return mb_strlen($s) > $max ? null : $s;
    }

    public static function links(string $s): int
    {
        return preg_match_all('/https?:\/\/|www\./i', $s);
    }

    /** an https address with no user, password or port, on one of hosts if given; else null */
    public static function httpsUrl(mixed $v, ?array $hosts = null): ?string
    {
        $s = trim(is_scalar($v) ? (string) $v : '');
        if ($s === '' || strlen($s) > 500 || ! filter_var($s, FILTER_VALIDATE_URL)) {
            return null;
        }
        $u = parse_url($s);
        if (($u['scheme'] ?? '') !== 'https' || isset($u['user']) || isset($u['pass']) || isset($u['port']) || empty($u['host'])) {
            return null;
        }
        if ($hosts !== null && ! in_array(strtolower($u['host']), $hosts, true)) {
            return null;
        }
        return $s;
    }
}

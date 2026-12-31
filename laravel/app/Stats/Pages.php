<?php

namespace App\Stats;

use App\Stats\Format as F;

/**
 * The HTML of the pages, ported from scripts/build_pages.py: the same markup and CSS classes, so public/assets/site.css
 * and the page scripts work unchanged. Each method matches the Python function of the same name.
 */
final class Pages
{
    private array $iconCache = [];
    private array $approved = [];       // series ID => approved error reports (for the notice on the series page)

    public function __construct(public Catalog $cat, private string $built)
    {
    }

    public function setReports(?array $reports): void
    {
        $this->approved = [];
        foreach ($reports ?? [] as $r) {
            if ($r['m'] === 'approved') {
                $this->approved[$r['id']][] = $r;
            }
        }
    }

    // ------------------------------------------------------------------ the frame

    public static function tsMeta(): string
    {
        $k = (string) config('stats.turnstile_sitekey');
        return $k !== '' ? '<meta name="ts-sitekey" content="' . F::e($k) . "\">\n" : '';
    }

    /** Google Analytics 4 (the Google tag), when a measurement ID is set: ga.js reads the ID from the meta */
    public static function gaId(): string
    {
        $id = trim((string) config('stats.ga_id'));
        return preg_match('/^G-[A-Z0-9]{4,20}$/', $id) ? $id : '';
    }

    public static function gaHead(): string
    {
        $id = self::gaId();
        return $id === '' ? '' : "<meta name=\"ga-id\" content=\"$id\">\n"
            . "<script async src=\"https://www.googletagmanager.com/gtag/js?id=$id\"></script>\n"
            . "<script src=\"/assets/ga.js\" defer></script>\n";
    }

    public static function testBar(): string
    {
        return config('stats.test_site')
            ? "<div class=\"testbar\" role=\"note\"><b>Test version</b> of statistics.mv. Things may change.</div>\n" : '';
    }

    public static function reportAttrs(string $sid = '', string $name = ''): string
    {
        return 'href="/errors/#report" data-report="' . F::e($sid) . '" data-name="' . F::e($name) . '"';
    }

    public function reportNotice(string $sid): string
    {
        $rows = array_map(fn ($r) => array_intersect_key($r, array_flip(['n', 's', 'c', 'd', 'x', 'kind', 'period', 'problem'])),
            $this->approved[$sid] ?? []);
        $rows = array_map(function ($r) {
            $o = [];
            foreach (['n', 's', 'c', 'd', 'x', 'kind', 'period', 'problem'] as $k) {
                $o[$k] = $r[$k] ?? '';
            }
            return $o;
        }, $rows);
        $snap = str_replace('</', '<\\/', F::pyJson($rows));
        return '<div class="sreports" id="sreports" data-sid="' . F::e($sid) . '" data-snap="' . F::e($snap) . '" hidden></div>';
    }

    public static function navSection(string $path): string
    {
        if (str_starts_with($path, '/theme/') || str_starts_with($path, '/series/') || str_starts_with($path, '/browse')) {
            return '/#themes';
        }
        foreach (Site::NAV as [$n, $u]) {
            if ($u !== '/#themes' && str_starts_with($path, $u)) {
                return $u;
            }
        }
        return '';
    }

    public static function hsearch(): string
    {
        return "<form class=\"hsearch\" action=\"/search/\" role=\"search\"><label class=\"sr\" for=\"hq\">Search series</label>\n"
            . '<button type="submit" aria-label="Search">' . Site::SEARCH_I . '</button><input id="hq" name="q" type="search" placeholder="Search series…" autocomplete="off"><kbd aria-hidden="true">/</kbd></form>';
    }

    public static function footer(): string
    {
        $ext = ' target="_blank" rel="noopener"';
        $links = implode('', array_map(fn ($l) => "<li><a href=\"{$l[1]}\"$ext>{$l[0]}</a></li>", Site::GOV_LINKS));
        $logo = str_replace('lgA', 'lgF', Site::LOGO);
        return "<footer class=\"sfoot\"><div class=\"wrap\">
<div class=\"fgrid\">
<div class=\"fbrand\"><a class=\"logo\" href=\"/\">$logo<span>statistics<span style=\"color:#19c2b4\">.mv</span></span></a>
<p>Maldives in numbers, made simple. Statistics about the Maldives in one place, on an independent website, free to explore and download.</p>
<div class=\"fsocial\" id=\"fsocial\" hidden></div></div>
<div class=\"fcol\"><h2>Explore</h2><ul><li><a href=\"/#themes\">Themes</a></li><li><a href=\"/places/\">Atolls &amp; Islands</a></li><li><a href=\"/query/\">Query</a></li><li><a href=\"/search/\">Search</a></li></ul></div>
<div class=\"fcol\"><h2>Data</h2><ul><li><a href=\"/warehouse/\">Data downloads</a></li><li><a href=\"/errors/\">Report an error</a></li><li><a href=\"/about/#suggest\" data-suggest>Suggest a feature</a></li></ul></div>
<div class=\"fcol flinks2\"><h2>Links</h2><ul>$links</ul></div>
<div class=\"fcol\"><h2>About</h2><ul><li><a href=\"/about/\">About this site</a></li><li><a href=\"/privacy/\">Privacy policy</a></li></ul></div>
</div>
<div class=\"fbottom\">
<p class=\"aidecl\">" . Site::AI_NOTE . "</p>
</div>
</div></footer>";
    }

    /** the whole HTML document around a page's body (page() in build_pages.py) */
    public static function page(string $title, string $body, string $desc, string $path, string $extraHead = '', array $scripts = []): string
    {
        $js = implode('', array_map(fn ($s) => "<script src=\"$s\" defer></script>", $scripts));
        $sec = self::navSection($path);
        $links = implode('', array_map(fn ($l) => "<a href=\"{$l[1]}\"" . ($l[1] === $sec ? ' class="on" aria-current="page"' : '') . ">{$l[0]}</a>", Site::NAV));
        $moonJs = str_replace('"', '\\"', Site::MOON);
        $sunJs = str_replace('"', '\\"', Site::SUN);
        $t = F::e($title);
        $d = F::e($desc);
        $url = Site::SITE_URL;
        $logo = Site::LOGO;
        $hs = $path === '/' ? '' : self::hsearch();
        $moon = Site::MOON;
        $menu = Site::MENU_I;
        $ts = (str_starts_with($path, '/admin') ? '' : self::gaHead()) . self::tsMeta();
        $bar = self::testBar();
        $foot = self::footer();
        return self::versioned(<<<HTML
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<script>try{if(localStorage.getItem('mode')==='night')document.documentElement.dataset.mode='night'}catch(e){}</script>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>$t</title>
<meta name="description" content="$d">
<link rel="canonical" href="$url$path">
<link rel="icon" type="image/svg+xml" href="/assets/favicon.svg">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Sora:wght@600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/site.css">
<meta property="og:title" content="$t"><meta property="og:description" content="$d">
$ts$extraHead<script src="/assets/picker.js" defer></script><script src="/assets/promo.js" defer></script>$js<script src="/assets/report.js" defer></script><script src="/assets/suggest.js" defer></script>
</head>
<body>
<nav id="nav"><div class="wrap"><a class="logo" href="/">$logo<span>statistics<span style="color:#19c2b4">.mv</span></span></a>
<div class="nmenu" id="nmenu"><div class="links">$links</div>
$hs</div>
<button type="button" class="mode" id="mode" aria-label="Switch to night mode" title="Switch to night mode">$moon</button>
<button type="button" class="menu" id="menu" aria-expanded="false" aria-controls="nmenu" aria-label="Menu">$menu</button></div></nav>
$bar<main>
$body
</main>
$foot
<div class="tip" id="tip" role="status"></div>
<script>(()=>{const r=document.documentElement,b=document.getElementById('mode');
const set=(x,save)=>{if(x==='night')r.dataset.mode='night';else delete r.dataset.mode;b.innerHTML=x==='night'?'$sunJs':'$moonJs';
const l=x==='night'?'Switch to day mode':'Switch to night mode';b.setAttribute('aria-label',l);b.title=l;if(save)try{localStorage.setItem('mode',x)}catch(e){}};
set(r.dataset.mode==='night'?'night':'day');b.addEventListener('click',()=>set(r.dataset.mode==='night'?'day':'night',true))})()</script>
<script>(()=>{const n=document.getElementById('nav'),m=document.getElementById('menu'),q=document.getElementById('hq');
const show=o=>{n.classList.toggle('open',o);m.setAttribute('aria-expanded',o);m.setAttribute('aria-label',o?'Close menu':'Menu')};
m.addEventListener('click',()=>show(!n.classList.contains('open')));
document.addEventListener('click',e=>{if(!n.contains(e.target)||e.target.closest('.nmenu a'))show(false)});
const th=document.getElementById('themes'),tl=n.querySelector('.links a[href="/#themes"]');
const sh=()=>{n.classList.toggle('lift',scrollY>4);if(th&&tl){const b=th.getBoundingClientRect(),o=b.top<140&&b.bottom>140;tl.classList.toggle('on',o);if(o)tl.setAttribute('aria-current','location');else tl.removeAttribute('aria-current')}};addEventListener('scroll',sh,{passive:true});sh();
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&n.classList.contains('open')){show(false);m.focus()}
if(q&&e.key==='/'&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!e.target.closest('input,textarea,select,[contenteditable],dialog')){e.preventDefault();q.focus()}})})()</script>
</body>
</html>

HTML);
    }

    /**
     * The site's own scripts and stylesheets get ?v=<a hash of the file>, so a browser fetches them again after a
     * deploy that changed them, in place of an older copy it kept (as versioned() in scripts/build_pages.py).
     */
    public static function versioned(string $html): string
    {
        static $v = [];
        return preg_replace_callback('~(src|href)="/assets/([\w./-]+\.(?:js|css))"~', function ($m) use (&$v) {
            $f = rtrim((string) config('stats.assets'), '/') . '/' . $m[2];
            $v[$f] ??= is_file($f) ? substr(md5_file($f), 0, 10) : '';
            return $v[$f] === '' ? $m[0] : "{$m[1]}=\"/assets/{$m[2]}?v={$v[$f]}\"";
        }, $html);
    }

    // ------------------------------------------------------------------ pieces

    public function topicKey(?int $cid): array
    {
        $code = $this->cat->cats[(int) $cid]['code'] ?? '';
        return [! in_array($code, Site::TOPICS_FIRST, true), (string) $code];
    }

    public function themeIcon(array $th): string
    {
        $code = $th['code'];
        if (! isset($this->iconCache[$code])) {
            $dir = config('stats.assets') . '/icons';
            $own = "$dir/themes/$code.svg";
            if (is_file($own)) {
                $f = $own;
            } else {
                $kw = array_filter(json_decode(file_get_contents("$dir/library/keywords.json"), true),
                    fn ($k) => ! str_starts_with($k, '_'), ARRAY_FILTER_USE_KEY);
                $name = mb_strtolower($th['name']);
                $about = mb_strtolower(Site::THEME_ABOUT[$code] ?? ($th['description'] ?? ''));
                $hit = fn ($w, $t) => preg_match('/\b' . preg_quote($w, '/') . '\b/u', $t) === 1;
                $best = null;
                $bs = -1;
                foreach ($kw as $k => $ws) {
                    $sc = 0;
                    foreach ($ws as $w) {
                        $sc += 3 * $hit($w, $name) + $hit($w, $about);
                    }
                    if ($sc > $bs) {
                        [$best, $bs] = [$k, $sc];
                    }
                }
                $f = "$dir/library/" . ($bs ? $best : 'chart-column') . '.svg';
            }
            $this->iconCache[$code] = trim(preg_replace('/<!--.*?-->\s*/s', '', file_get_contents($f)));
        }
        return $this->iconCache[$code];
    }

    /** the left-hand tree of sectors, topics and series */
    public function seriesNav(?array $cur, ?int $themeId = null): string
    {
        $tw = '<span class="tw" aria-hidden="true">›</span>';
        $openTheme = $cur ? (int) $cur['theme_id'] : $themeId;
        $rows = [];
        foreach ($this->cat->themes as $th) {
            $mine = $this->cat->byTheme((int) $th['id']);
            if (! $mine) {
                continue;
            }
            $byCat = [];
            foreach ($mine as $s) {
                $byCat[(int) $s['category_id']][] = $s;
            }
            $cids = array_keys($byCat);
            usort($cids, fn ($a, $b) => F::cmp($this->topicKey($a), $this->topicKey($b)));
            $groups = [];
            foreach ($cids as $cid) {
                $list = $byCat[$cid];
                usort($list, fn ($a, $b) => strcmp($a['series_id'], $b['series_id']));
                $items = '';
                foreach ($list as $s) {
                    $on = $cur && $s['sid'] === $cur['sid'];
                    $items .= '<a class="sn-s' . ($on ? ' on' : '') . '" href="/series/' . F::e($s['series_id']) . '/"' . ($on ? ' aria-current="page"' : '') . '>'
                        . '<span>' . F::e($s['name']) . '</span>' . ($s['unit'] ? '<small class=sn-u>' . F::e($s['unit']) . '</small>' : '') . '</a>';
                }
                $here = $cur && $cid === (int) $cur['category_id'] && (int) $th['id'] === (int) $cur['theme_id'];
                $groups[] = "<details class=\"sn-c\" data-cat=\"$cid\"" . ($here ? ' open' : '') . "><summary>$tw<span class=\"nm\">"
                    . F::e($this->cat->cats[$cid]['name'] ?? 'Other') . '</span><span class="n">' . count($list) . '</span>'
                    . "</summary>$items</details>";
            }
            $here = (int) $th['id'] === $openTheme;
            $rows[] = '<details class="sn-t' . ($here ? ' cur' : '') . '" data-href="/theme/' . F::e($th['code']) . '/"' . ($here ? ' open' : '') . "><summary>$tw"
                . '<span class="sn-i">' . $this->themeIcon($th) . '</span><span class="nm">'
                . F::e($th['name']) . '</span><span class="n">' . count($mine) . '</span></summary>'
                . '<div class="sub">' . implode('', $groups) . '</div></details>';
        }
        return '<aside class="snav" aria-label="Series by sector"><div class="sn-h">Sectors</div>' . implode('', $rows) . '</aside>';
    }

    public static function sparkline(Series $s, int $w = 120, int $h = 34): string
    {
        $rows = $s->actual();
        $rows = array_slice($rows, -(['A' => 40, 'Q' => 40, 'M' => 72, 'D' => 90][$s->default['f']] ?? 40));
        if (count($rows) < 2) {
            return '';
        }
        $vs = array_column($rows, 1);
        $lo = min($vs);
        $span = (max($vs) - $lo) ?: 1;
        $n = count($vs);
        $pts = [];
        foreach ($vs as $i => $v) {
            $pts[] = self::f1($i * ($w - 4) / ($n - 1) + 2) . ',' . self::f1($h - 3 - ($v - $lo) / $span * ($h - 6));
        }
        return "<svg viewBox=\"0 0 $w $h\" aria-hidden=\"true\" focusable=\"false\"><polyline class=\"spark\" points=\"" . implode(' ', $pts) . '"/></svg>';
    }

    /** one decimal, as Python's f"{x:.1f}" (with -0.0 kept as "-0.0") */
    public static function f1(float $x, int $dp = 1): string
    {
        $s = sprintf("%.{$dp}F", $x);
        return $s;
    }

    public static function tileTrend(Series $s, string $how, array $lt, int $w = 200, int $h = 38): string
    {
        $f = $s->default['f'];
        if ($how === 'year_total') {
            $per = ['M' => 12, 'Q' => 4][$f];
            $by = [];
            foreach ($s->slice() as [$p, $v, $fl]) {
                if (! $fl && $v !== null) {
                    $by[substr($p, 0, 4)][] = $v;
                }
            }
            ksort($by, SORT_STRING);
            $pts = [];
            foreach ($by as $y => $vs) {
                if (count($vs) === $per && strcmp((string) $y, (string) $lt['period']) <= 0) {
                    $pts[] = [(int) $y, array_sum($vs)];
                }
            }
            $pts = array_slice($pts, -12);
        } else {
            $x = fn ($p) => $f === 'M' ? (int) substr($p, 0, 4) + ((int) substr($p, 5, 2) - 1) / 12
                : ($f === 'Q' ? (int) substr($p, 0, 4) + ((int) substr($p, -1) - 1) / 4 : (int) substr($p, 0, 4));
            $rows = [];
            foreach ($s->slice() as [$p, $v, $fl]) {
                if (! $fl && $v !== null && strcmp($p, $lt['period']) <= 0) {
                    $rows[] = [$x($p), $v];
                }
            }
            $pts = array_slice($rows, -(['M' => 36, 'Q' => 12][$f] ?? 10));
        }
        if (count($pts) < 2) {
            return '';
        }
        $x0 = $pts[0][0];
        $x1 = end($pts)[0];
        $vs = array_column($pts, 1);
        $lo = min($vs);
        $hi = max($vs);
        $xy = array_map(fn ($pt) => [3 + ($pt[0] - $x0) / (($x1 - $x0) ?: 1) * ($w - 6), $h - 4 - ($pt[1] - $lo) / (($hi - $lo) ?: 1) * ($h - 8)], $pts);
        $line = '';
        foreach ($xy as $i => [$a, $b]) {
            $line .= ($i ? 'L' : 'M') . self::f1($a) . ' ' . self::f1($b);
        }
        [$ex, $ey] = end($xy);
        return "<svg class=\"tspark\" viewBox=\"0 0 $w $h\" preserveAspectRatio=\"none\" aria-hidden=\"true\" focusable=\"false\">"
            . "<path class=\"ta\" d=\"{$line}L" . self::f1($ex) . " {$h}L" . self::f1($xy[0][0]) . " {$h}Z\"/><path class=\"tl\" d=\"$line\"/></svg>"
            . '<i class="tdot" style="left:' . self::f1($ex / $w * 100, 2) . '%;top:' . self::f1($ey / $h * 100, 2) . '%"></i>';
    }

    public static function seriesCard(Series $s): string
    {
        $lt = $s->latest;
        if ($lt) {
            $yr = $lt['ago'] !== null;
            [$ch, $cls] = F::change($lt['value'], $yr ? $lt['ago'] : $lt['prev'], $s->unit);
            $val = F::valueHtml($lt['value'], $s->unit);
            $when = F::plabel($lt['period']);
            $on = $ch ? ' · change on ' . F::plabel($yr ? $lt['ago_period'] : $lt['prev_period']) : '';
        } else {
            [$ch, $cls, $val, $when, $on] = ['', '', '–', '', ''];
        }
        $tags = ($s->status === 'discontinued' ? "<span class='tag'>discontinued</span>" : '')
            . ($s->has_projection ? "<span class='tag'>projections</span>" : '');
        return '<a class="scard2" href="/series/' . F::e($s->id) . '/"><h3>' . F::e($s->name) . $tags . '</h3>'
            . '<div><div class="v">' . $val . '</div><div class="m">' . F::e($when) . " <span class=\"$cls\">" . F::e($ch) . '</span></div></div>'
            . self::sparkline($s) . '<div class="m">' . F::e((F::FREQ_NAME[$s->default['f']] ?? '') . $on) . '</div></a>';
    }

    public static function onePeriod(Series $s): string
    {
        $rows = $s->actual();
        return count($rows) === 1 ? '<p class="bc-one">Only ' . F::e(F::plabel($rows[0][0])) . ' has been published, so there is no trend to show.</p>' : '';
    }

    public static function areaChart(Series $s, int $w = 400, int $h = 120): string
    {
        $rows = $s->actual();
        if (count($rows) < 2) {
            return '';
        }
        $ax = fn ($rows) => '<div class="ax"><span>' . F::e(F::shortPeriod($rows[0][0])) . '</span><span>' . F::e(F::shortPeriod(end($rows)[0])) . '</span></div>';
        if ($s->isStock()) {
            $rows = array_slice($rows, -40);
            $vs = array_column($rows, 1);
            $lo = min(min($vs), 0);
            $hi = max(max($vs), 0);
            $span = ($hi - $lo) ?: 1;
            $n = count($rows);
            $slot = ($w - 4) / $n;
            $bw = max(1.0, $slot * ($slot > 5 ? 0.72 : 1));
            $base = $h - 2 - (0 - $lo) / $span * ($h - 10);
            $bars = '';
            foreach ($vs as $i => $v) {
                $bars .= '<rect class="ab' . ($i === $n - 1 ? ' al2' : '') . '" x="' . self::f1(2 + $i * $slot + ($slot - $bw) / 2) . '" '
                    . 'y="' . self::f1(min($base, $h - 2 - ($v - $lo) / $span * ($h - 10))) . '" width="' . self::f1($bw) . '" '
                    . 'height="' . self::f1(max(0.5, abs(($v - $lo) / $span * ($h - 10) - (0 - $lo) / $span * ($h - 10)))) . '" rx="' . ($bw > 4 ? '1.5' : '0') . '"/>';
            }
            return "<svg class=\"area\" viewBox=\"0 0 $w $h\" aria-hidden=\"true\" focusable=\"false\">$bars</svg>" . $ax($rows);
        }
        if (count($rows) > 480) {
            $step = count($rows) / 480;
            $thin = [];
            for ($i = 0; $i < 480; $i++) {
                $thin[] = $rows[(int) ($i * $step)];
            }
            $thin[] = end($rows);
            $rows = $thin;
        }
        $vs = array_column($rows, 1);
        $lo = min(min($vs), 0);
        $span = (max($vs) - $lo) ?: 1;
        $n = count($vs);
        $xs = $ys = [];
        foreach ($vs as $i => $v) {
            $xs[] = $i * ($w - 8) / ($n - 1) + 2;
            $ys[] = $h - 2 - ($v - $lo) / $span * ($h - 10);
        }
        $line = implode(' ', array_map(fn ($x, $y) => self::f1($x) . ',' . self::f1($y), $xs, $ys));
        $base = self::f1($h - 2 - (0 - $lo) / $span * ($h - 10));
        return "<svg class=\"area\" viewBox=\"0 0 $w $h\" aria-hidden=\"true\" focusable=\"false\">"
            . '<polygon class="af" points="' . self::f1($xs[0]) . ",$base $line " . self::f1(end($xs)) . ",$base\"/>"
            . "<polyline class=\"al\" points=\"$line\"/><circle class=\"ad\" cx=\"" . self::f1(end($xs)) . '" cy="' . self::f1(end($ys)) . '" r="3.5"/></svg>'
            . $ax($rows);
    }

    // ------------------------------------------------------------------ series page

    public function seriesShell(Series $s, array $th, string $meta, string $head, string $trs, string $credit = ''): string
    {
        $id = F::e($s->id);
        $name = F::e($s->name);
        $ra = self::reportAttrs($s->id, $s->name);
        return '<div class="crumbs"><a href="/theme/' . F::e($th['code']) . '/">' . F::e($th['name']) . '</a> › ' . F::e($s->category()) . "</div>
<div class=\"sxhead\"><div><h1 class=\"sxh\">$name</h1><p class=\"srcl\">Source: " . F::e($s->sourceName()) . "$credit</p><p class=\"sxmeta\" id=\"sxmeta\">" . F::e($meta) . "</p>
<p class=\"srep\"><a $ra>Report an error</a></p>" . $this->reportNotice($s->id) . "</div>
<div class=\"sxtools\"><button type=\"button\" data-act=\"csv\">Download CSV</button>
<div class=\"seg\" id=\"sxview\"><button type=\"button\" data-v=\"table\" aria-pressed=\"true\">Table</button><button type=\"button\" data-v=\"chart\" aria-pressed=\"false\">Chart</button></div></div></div>
<div class=\"viz-ctl ftr sxf\" id=\"ctl\"></div>
<p class=\"chnote\" id=\"chnote\" hidden></p>
<div class=\"sxchart\" hidden><div class=\"legend\" id=\"lines\"></div><div class=\"viz\" id=\"viz\" data-src=\"/series/$id/data.json\" role=\"img\" aria-label=\"Chart of $name; the values are in the table view\"></div></div>
<div class=\"sxtable\"><div id=\"vtable\"><div class=\"vtable\"><table><thead><tr><th>Period</th><th class=\"n\">$head</th><th></th></tr></thead><tbody>$trs</tbody></table></div></div></div>
<noscript><style>.sxtools,#sxview{display:none!important}</style></noscript>
<p class=\"sxnote\" role=\"status\"></p>";
    }

    public function seriesPage(Series $s): string
    {
        $lt = $s->latest;
        $th = $s->theme();
        $d = $s->default;
        $places = [];
        foreach ($s->obs as $o) {
            $places["$o[2],$o[3]"] = 1;
        }
        $many = count($places) > 1;
        $lab = array_values(array_filter([$many ? $s->placeLabel($d['a'][0], $d['a'][1]) : '',
            $d['m1'] ? $s->memberName($d['m1']) : '', $d['m2'] ? $s->memberName($d['m2']) : '']));
        $trs = '';
        foreach (array_reverse($s->slice()) as [$p, $v, $fl]) {
            $trs .= '<tr><td>' . F::e(F::plabel($p)) . '</td><td class="n">' . F::fmt($v) . '</td><td class="p">' . ($fl === 'p' ? 'projection' : '') . '</td></tr>';
        }
        $head = F::e($s->name) . ($lab ? ' · ' . F::e(F::titleCase(implode(' · ', $lab))) : '') . ($s->unit ? ' (' . F::e($s->unit) . ')' : '');
        $desc = ($lt ? "{$s->name}, Maldives: " . F::fmt($lt['value']) . ' ' . ($s->unit ?? '') . ' (' . F::plabel($lt['period']) . '). ' : "{$s->name}, Maldives. ")
            . (F::FREQ_NAME[$d['f']] ?? '') . ' data ' . F::plabel($s->first_period) . '–' . F::plabel($s->last_period) . '. Chart, table and CSV download.';
        $ld = ['@context' => 'https://schema.org', '@type' => 'Dataset', 'name' => "{$s->name} (Maldives)",
            'description' => $s->description ?: $desc, 'url' => Site::SITE_URL . "/series/{$s->id}/", 'identifier' => $s->id,
            'isAccessibleForFree' => true, 'temporalCoverage' => "{$s->first_period}/{$s->last_period}", 'spatialCoverage' => 'Maldives',
            'distribution' => [['@type' => 'DataDownload', 'encodingFormat' => 'text/csv',
                'contentUrl' => Site::SITE_URL . "/warehouse/csv/series/{$s->id}.csv"]]];
        $ldJson = str_replace('</', '<\\/', F::pyJson($ld));
        $years = [];
        foreach ($s->obs as $o) {
            if ($o[1] === $d['f']) {
                $years[substr($o[0], 0, 4)] = 1;
            }
        }
        $years = array_map('strval', array_keys($years));
        sort($years, SORT_STRING);
        $meta = implode(' · ', array_filter([$s->unit ?? '', $years ? $years[0] . '–' . end($years) : '']));
        $credit = '';
        if ($s->usesMma()) {
            $credit = ($s->sourceName() === 'Maldives Monetary Authority' ? ' Statistics Database' : ' · via the Maldives Monetary Authority Statistics Database')
                . ' (<a href="' . Site::MMA_TERMS . '" rel="noopener">terms</a>)';
        }
        $body = "<section class=\"band\"><div class=\"wrap sgrid\">\n" . $this->seriesNav($s->row) . "<div class=\"smain sxpage\">\n"
            . $this->seriesShell($s, $th, $meta, $head, $trs, $credit) . "\n</div></div></section>";
        return self::page("{$s->name} – {$th['name']} – statistics.mv", $body, $desc, "/series/{$s->id}/",
            "<script type=\"application/ld+json\">$ldJson</script>", ['/assets/series.js']);
    }

    // ------------------------------------------------------------------ theme page

    public function browseCard(Series $s): string
    {
        $lt = $s->latest;
        $d = $s->default;
        $cat = $this->cat->catName((int) $s->category_id);
        if ($lt) {
            $pct = trim((string) $s->unit) === '%';
            $val = F::fmt($lt['value']) . ($pct ? '%' : '');
            $unit = $pct ? '' : ($s->unit ?? '');
            [$ch, $cls] = F::change($lt['value'], $lt['prev'], $s->unit);
            $place = $s->placeLabel($d['a'][0], $d['a'][1]);
            $bits = array_values(array_filter([$unit, in_array($place, ['', 'Maldives'], true) ? 'Maldives' : $place,
                $d['m1'] ? $s->memberName($d['m1']) : '', $d['m2'] ? $s->memberName($d['m2']) : '', F::plabel($lt['period'])], fn ($x) => $x !== ''));
            $chg = $ch ? "<div class=\"bc-d\"><span class=\"$cls\">" . F::e($ch) . '</span> vs ' . F::e(F::plabel($lt['prev_period'])) . '</div>'
                : '<div class="bc-d">&nbsp;</div>';
        } else {
            [$val, $bits, $chg] = ['–', [], '<div class="bc-d">&nbsp;</div>'];
        }
        $tags = ($s->status === 'discontinued' ? "<span class='tag'>discontinued</span>" : '')
            . ($s->has_projection ? "<span class='tag p'>projections</span>" : '');
        $id = F::e($s->id);
        $src = F::e($s->sourceName());
        return "<article class=\"bcard\" data-cat=\"{$s->category_id}\" data-id=\"$id\"><div class=\"bc-c\">" . F::e($cat) . '</div>'
            . "<h3><a href=\"/series/$id/\">" . F::e($s->name) . "</a>$tags</h3>"
            . "<div class=\"bc-v\"><b>$val</b> <small>" . F::e(implode(' · ', $bits)) . "</small></div>$chg"
            . '<div class="bc-f">' . (self::areaChart($s) ?: self::onePeriod($s)) . '</div>'
            . "<div class=\"bc-m\"><span title=\"$src\">Source: $src</span>"
            . "<a class=\"bc-x\" href=\"/series/$id/\" data-id=\"$id\">Expand ›</a></div></article>";
    }

    public function browseRow(Series $s): string
    {
        $lt = $s->latest;
        [$ch, $cls] = $lt ? F::change($lt['value'], $lt['prev'], $s->unit) : ['', ''];
        $id = F::e($s->id);
        return "<tr data-cat=\"{$s->category_id}\" data-id=\"$id\"><td class=\"s\"><a href=\"/series/$id/\">" . F::e($s->name) . '</a>'
            . '<small>' . F::e($this->cat->catName((int) $s->category_id)) . '</small></td>'
            . '<td class="n">' . ($lt ? F::fmt($lt['value']) : '–') . '</td><td class="u">' . F::e($s->unit ?? '') . '</td>'
            . '<td>' . ($lt ? F::e(F::plabel($lt['period'])) : '') . "</td><td class=\"n\"><span class=\"$cls\">" . F::e($ch) . '</span></td>'
            . '<td>' . F::e(F::FREQ_NAME[$s->default['f']] ?? '') . '</td>'
            . '<td>' . F::e($s->sourceName()) . '</td></tr>';
    }

    /** @param Series[] $mine */
    public function browsePanel(array $th, array $mine, string $tree, string $tag = 'h2', string $about = ''): string
    {
        usort($mine, fn ($a, $b) => F::cmp([$this->topicKey((int) $a->category_id), $a->id], [$this->topicKey((int) $b->category_id), $b->id]));
        $code = F::e($th['code']);
        $name = F::e($th['name']);
        $icon = $this->themeIcon($th);
        $ab = $about ? '<p class="lede2">' . F::e($about) . '</p>' : '';
        $n = count($mine);
        $cards = implode('', array_map(fn ($s) => $this->browseCard($s), $mine));
        $rows = implode('', array_map(fn ($s) => $this->browseRow($s), $mine));
        return "<div class=\"sgrid\" id=\"browse\" data-theme=\"$code\">$tree<div class=\"smain\">
<div class=\"bhead\"><div><div class=\"crumbs\" id=\"bcrumb\">$name</div><div class=\"bth\"><span class=\"ticon lg\">$icon</span><$tag id=\"btitle\">$name</$tag></div>
{$ab}<p class=\"lede2\" id=\"bcount\">$n series · open a topic on the left to narrow down</p></div>
<div class=\"btools\"><button type=\"button\" id=\"bcsv\">Download CSV</button>
<div class=\"seg\" id=\"bview\"><button type=\"button\" data-v=\"cards\" aria-pressed=\"true\">Cards</button><button type=\"button\" data-v=\"table\" aria-pressed=\"false\">Table</button></div></div></div>
<div class=\"viz-ctl ftr\" id=\"bfilters\" hidden></div>
<div class=\"bcards\" id=\"bcards\">$cards</div>
<div class=\"vtable\" id=\"btable\" hidden><table><thead><tr><th>Series</th><th class=\"n\">Latest</th><th>Unit</th><th>Period</th><th class=\"n\">Change</th><th>Frequency</th><th>Source</th></tr></thead>
<tbody>$rows</tbody></table></div>
<div id=\"bseries\" hidden></div>
</div></div>";
    }

    /** @param Series[] $mine */
    public function themePage(array $th, array $mine): string
    {
        $about = Site::THEME_ABOUT[$th['code']] ?? '';
        $inner = $mine ? $this->browsePanel($th, $mine, $this->seriesNav(null, (int) $th['id']), 'h1', $about) : '<p class="empty">No series yet.</p>';
        $body = "<section class=\"band\"><div class=\"wrap\">
<div class=\"crumbs\"><a href=\"/\">Home</a> › <a href=\"/#themes\">Themes</a> › " . F::e($th['name']) . "</div>
$inner
</div></section>";
        return self::page("{$th['name']} – statistics.mv", $body, "{$th['name']} statistics for the Maldives. $about",
            "/theme/{$th['code']}/", '', ['/assets/series.js', '/assets/browse.js']);
    }

    // ------------------------------------------------------------------ home page

    public static function dataQuality(?array $reports): string
    {
        $reports = array_values(array_filter($reports ?? [], fn ($r) => $r['m'] === 'approved'));
        $counts = '';
        if ($reports) {
            $n = array_count_values(array_column($reports, 's'));
            $fixed = $n['Fixed'] ?? 0;
            $done = $fixed + ($n['Not an error'] ?? 0);
            $counts = '<p class="dqn"><b>' . count($reports) . '</b> reported · <b>' . (count($reports) - $done) . '</b> being handled · '
                . "<b>$fixed</b> fixed</p>";
        }
        $icon = Site::ERR_ICON;
        $ra = self::reportAttrs();
        return "<section class=\"band\"><div class=\"wrap\"><div class=\"dq\">
<span class=\"ticon lg\">$icon</span>
<div class=\"dqt\"><h2>Data quality</h2><p>Spotted a figure that looks wrong? Tell us: we check every report against the
original source, and once checked it is shown on the series page with what we found. No account is needed.</p>$counts</div>
<div class=\"dqa\"><a class=\"rbtn\" $ra>Report an error</a><a class=\"rbtn2\" href=\"/errors/\">How reporting works <span aria-hidden=\"true\">→</span></a></div>
</div></div></section>";
    }

    /** the latest monthly and quarterly figures: newest first, at most one a topic and two a theme */
    public function latestFigures(callable $load, int $n = 8): array
    {
        $shown = array_merge(array_column(Site::HEADLINES, 0), array_column(Site::FEATURED, 0));
        $pool = [];
        foreach ($this->cat->summaries()['series'] as $sum) {
            if ($sum['status'] === 'active' && $sum['latest'] && in_array($sum['f'], ['M', 'Q'], true) && ! in_array($sum['id'], $shown, true)) {
                $pool[] = $sum;
            }
        }
        usort($pool, fn ($a, $b) => F::cmp([-F::periodEnd($a['latest']), $a['id']], [-F::periodEnd($b['latest']), $b['id']]));
        $out = [];
        $topics = [];
        $themes = [];
        foreach ($pool as $sum) {
            if (isset($topics[$sum['cat']]) || ($themes[$sum['theme']] ?? 0) >= 2 || $sum['moves'] < 2) {
                continue;
            }
            $out[] = $load($sum['id']);
            $topics[$sum['cat']] = 1;
            $themes[$sum['theme']] = ($themes[$sum['theme']] ?? 0) + 1;
            if (count($out) === $n) {
                break;
            }
        }
        return $out;
    }

    public function homePage(callable $load, ?array $reports = null): string
    {
        $tiles = [];
        foreach (Site::HEADLINES as [$sid, $label, $how]) {
            $s = $this->cat->sidOf($sid) ? $load($sid) : null;
            $lt = $s ? ($how === 'year_total' ? $s->yearTotal() : $s->latest) : null;
            if (! $lt) {
                continue;
            }
            [$ch, $cls] = F::change($lt['value'], $lt['prev'], $s->unit);
            $v = $lt['value'];
            $big = abs($v) >= 1e6 ? sprintf('%.2f M', $v / 1e6) : (trim((string) $s->unit) === '%' ? F::valueHtml($v, $s->unit) : F::fmt($v));
            $note = $ch ? "<span class=\"chg $cls\">" . F::e($ch) . '</span><span>on ' . F::e(F::plabel($lt['prev_period'])) . '</span>'
                : '<span>' . F::e($s->unit ?? '') . '</span>';
            $trend = self::tileTrend($s, $how, $lt);
            $tiles[] = "<a class=\"tile\" href=\"/series/$sid/\" style=\"text-decoration:none\"><div class=\"lab\">" . F::e(F::titleCase($label)) . ', '
                . F::e(F::plabel($lt['period'])) . "</div><b>$big</b>"
                . ($trend ? "<div class=tw>$trend</div>" : '') . "<small>$note</small></a>";
        }
        $cards = '';
        foreach ($this->cat->themes as $t) {
            $mine = $this->cat->byTheme((int) $t['id']);
            if (! $mine) {
                continue;
            }
            $ids = [];
            foreach ($mine as $s) {
                $ids[(int) $s['category_id']] = 1;
            }
            $ids = array_keys($ids);
            usort($ids, fn ($a, $b) => F::cmp($this->topicKey($a), $this->topicKey($b)));
            $topics = implode(' · ', array_map(fn ($c) => F::e($this->cat->cats[$c]['name'] ?? 'Other'), $ids));
            $cards .= '<a class="tcard" href="/theme/' . F::e($t['code']) . '/"><span class="ticon">' . $this->themeIcon($t) . '</span><h3>' . F::e($t['name']) . '</h3><p>' . F::e(Site::THEME_ABOUT[$t['code']] ?? '') . '</p>'
                . "<p class=\"ttop\">$topics</p>"
                . '<span class="n">' . count($mine) . ' series</span></a>';
        }
        $feats = '';
        foreach (Site::FEATURED as [$sid, $title, $text, $since]) {
            if (! $this->cat->sidOf($sid)) {
                continue;
            }
            $s = $load($sid);
            $title = F::titleCase($title);
            $lt = $s->latest;
            $stat = '';
            if ($lt) {
                $yr = $lt['ago'] !== null;
                [$ch, $cls] = F::change($lt['value'], $yr ? $lt['ago'] : $lt['prev'], $s->unit);
                $on = F::plabel($yr ? $lt['ago_period'] : $lt['prev_period']);
                $pct = F::pctUnit($s->unit);
                $unit = $pct ? '' : ' <span class="fu">' . F::e($s->unit ?? '') . '</span>';
                $stat = '<p class="fstat"><b>' . ($pct ? F::valueHtml($lt['value'], $s->unit) : F::fmt($lt['value'])) . "</b>$unit"
                    . '<span class="fper">' . F::e(F::plabel($lt['period'])) . '</span>'
                    . ($ch ? "<span class=\"chg $cls\" title=\"Change on " . F::e($on) . '">' . F::e($ch) . ' <span class="fon">on ' . F::e($on) . '</span></span>' : '') . '</p>';
            }
            $first = $since ?: F::plabel($s->first_period);
            $feats .= '<article class="fcard"><p class="fkick">' . F::e($s->theme()['name']) . ' · ' . F::e(F::FREQ_NAME[$s->default['f']] ?? '') . '</p>'
                . "<h3><a href=\"/series/$sid/\">" . F::e($title) . "</a></h3>$stat<p class=\"fnote\">" . F::e($text) . '</p>'
                . "<div class=\"viz small\" data-src=\"/series/$sid/view.json\" data-compact=\"1\" role=\"img\" aria-label=\"" . F::e($title) . ', ' . F::e($first) . ' to ' . F::e(F::plabel($s->last_period)) . '"></div>'
                . '<p class="ffoot"><span>Source: ' . F::e($s->sourceName()) . "</span><a href=\"/series/$sid/\">Table and download <span aria-hidden=\"true\">→</span></a></p></article>";
        }
        $recent = implode('', array_map(fn ($s) => self::seriesCard($s), $this->latestFigures($load)));
        $chips = implode('', array_map(fn ($q) => '<a class="chip" style="text-decoration:none;display:inline-flex;align-items:center" '
            . "href=\"/search/?q=$q\">" . ucfirst($q) . '</a>', ['fish', 'inflation', 'tourists', 'electricity', 'population']));
        $nSeries = count($this->cat->withObs());
        $nThemes = count($this->cat->themes);
        $tilesHtml = implode('', $tiles);
        $nav = $this->seriesNav(null);
        $dq = self::dataQuality($reports);
        $body = <<<HTML
<header class="band hero" id="top"><div class="wrap">
<h1>Maldives in numbers, made simple</h1>
<p class="lede">$nSeries statistical series from public sources, in one place: tourism, prices, population, the economy and more. Every figure is sourced and can be downloaded.</p>
<form class="search" action="/search/" role="search"><label class="sr" for="q">Search series</label>
<input id="q" name="q" type="search" placeholder="Search: fish, inflation, tourists, GDP, electricity…" autocomplete="off"><button type="submit" style="border-radius:10px;background:var(--ink);color:var(--bg);border-color:var(--ink)">Search</button></form>
<div class="chips"><span class="clab">Try</span>$chips</div>
<div class="tiles">$tilesHtml</div>
</div></header>
<section class="band" id="themes"><div class="wrap">
<h2>Browse by Theme</h2>
<p class="lede2">$nThemes themes, following the national Statistical Yearbook. Pick a theme to see its topics and series, then a series to see its figures.</p>
<div class="sgrid hbrowse">$nav<div class="smain"><div class="themes">$cards</div></div></div>
</div></section>
<section class="band alt"><div class="wrap">
<h2>Trends at a Glance</h2>
<p class="lede2">Two of the most-watched series, over the long run. Point at a chart to read any month.</p>
<div class="trgrid">$feats</div>
</div></section>
<section class="band promo" id="promo" aria-label="Sponsored" hidden><div class="wrap pbox"></div></section>
<section class="band"><div class="wrap">
<h2>Latest Monthly and Quarterly Figures</h2>
<div class="slist">$recent</div>
</div></section>
$dq
HTML;
        return self::page('statistics.mv – Maldives in numbers', $body,
            'Maldives statistics from public sources in one place: charts, tables and downloads.', '/', '',
            ['/assets/series.js', '/assets/browse.js']);
    }

    // ------------------------------------------------------------------ step 2: the other pages

    /** a page with no figures in it (places, query, errors, search), generated from build_pages.py into Site */
    public static function staticPage(string $name): string
    {
        [$title, $body, $desc, $path, $extra, $scripts] = Site::STATIC_PAGES[$name];
        return self::page($title, $body, $desc, $path, $extra, $scripts);
    }

    /** "1 million+" or "45,000+": how many figures the site holds */
    public static function figures(int $n): string
    {
        if ($n >= 1000000) {
            $x = intdiv($n, 100000) / 10;
            return (fmod($x, 1.0) == 0.0 ? (string) (int) $x : (string) $x) . ' million+';
        }
        return number_format(intdiv($n, 1000) * 1000) . '+';
    }

    /** {{series}}, {{themes}} and {{figures}} in the about and coming soon pages */
    public function counts(string $t): string
    {
        return str_replace(['{{series}}', '{{themes}}', '{{figures}}'],
            [number_format(count($this->cat->withObs())), (string) count($this->cat->themes), self::figures($this->cat->observationCount())], $t);
    }

    private static function siteFile(string $name): string
    {
        return file_get_contents(config('stats.site_dir') . "/$name.html");
    }

    public function aboutPage(): string
    {
        return self::page('About – statistics.mv', $this->counts(self::siteFile('about')),
            "Where the Maldives statistics on statistics.mv come from, how often they are updated, the site's independence and AI use, and how to reuse the figures.",
            '/about/');
    }

    public static function privacyPage(): string
    {
        return self::page('Privacy policy – statistics.mv', '<section class="band"><div class="wrap doc">' . self::siteFile('privacy') . '</div></section>',
            'What statistics.mv collects (as little as possible), why, and how long it is kept. No sign-in needed, no tracking cookies, nothing sold.',
            '/privacy/');
    }

    public static function notFoundPage(): string
    {
        return self::page('Page not found – statistics.mv', Site::NOT_FOUND, 'Page not found', '/404.html',
            '<meta name="robots" content="noindex">', ['/assets/notfound.js']);
    }

    /**
     * the admin portal (admin_page() in build_pages.py): public/assets/admin.js and its areas. Served only on the admin
     * address, after signing in; its links to the site go to the site.
     */
    public static function adminPage(): string
    {
        $body = <<<'HTML'
<section class="band"><div class="wrap">
<div class="crumbs"><a href="/">Home</a> › Admin</div>
<h1>Admin portal</h1>
<div class="abanner"><b>Design prototype – sample data.</b> Users, subscriptions, adverts and payments here are examples kept only in
this browser, so every button can be tried; nothing is emailed, charged or published. On the live site, adverts and the social media
links are saved through the admin API and shown on the home page and in the footer. Reported errors are sample reports too, plus any
you send with the form in this browser; on the live site the queue is read from the admin API. Feature ideas work the same way.
Data imports here are checked in
the browser and then only pretend to run; on the live site they go to the importer, which updates the database, the warehouse and the site.
The working portal needs a server: Cloudflare Pages Functions with a D1 database, sign-in through Cloudflare Access with 2-step
verification, and Stripe for payments.</div>
<p id="aflash" class="aflash" role="status" hidden></p>
<div class="adm" id="admin"><div id="anav" role="navigation" aria-label="Admin sections"></div><div id="amain"></div>
</div>
<noscript><p>The admin portal needs JavaScript.</p></noscript>
</div></section>
HTML;
        $doc = self::page('Admin portal – statistics.mv', $body, 'statistics.mv admin portal (prototype).', '/admin/',
            '<meta name="robots" content="noindex,nofollow">', ['/assets/admin-data.js', '/assets/admin-promo.js', '/assets/admin-ideas.js', '/assets/admin.js']);
        $doc = preg_replace('#(href|action)="/(?!assets/)#', '$1="' . Site::SITE_URL . '/', $doc);
        $doc = str_replace(Site::SITE_URL . '/admin/"', Site::ADMIN_URL . '/"', $doc);
        $at = strpos($doc, 'id="admin">');
        return $at === false ? $doc : substr_replace($doc, 'id="admin" data-site="' . Site::SITE_URL . '">', $at, strlen('id="admin">'));
    }

    /** a page that stands alone: a Content-Security-Policy allowing only its own inline scripts (by hash) */
    public static function strictCsp(string $doc): string
    {
        preg_match_all('/<script>(.*?)<\/script>/s', $doc, $m);
        $hashes = implode(' ', array_map(fn ($x) => "'sha256-" . base64_encode(hash('sha256', $x, true)) . "'", $m[1]));
        $ga = self::gaId() === '' ? '' : ' https://www.googletagmanager.com https://*.google-analytics.com https://*.analytics.google.com';
        $gs = self::gaId() === '' ? '' : ' https://www.googletagmanager.com';
        $policy = "default-src 'self'; script-src 'self' $hashes$gs; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            . "font-src 'self' https://fonts.gstatic.com; img-src 'self' data:$ga; connect-src 'self'$ga; base-uri 'self'; "
            . "object-src 'none'; form-action 'self'";
        $i = strpos($doc, '<head>');
        return $i === false ? $doc : substr_replace($doc, "<head>\n<meta http-equiv=\"Content-Security-Policy\" content=\"$policy\">\n" . self::gaHead(), $i, 6);
    }

    /** the coming soon page; at /coming-soon/ it is hidden from search engines, in coming soon mode it is the site */
    public function comingSoon(bool $index = false): string
    {
        $soon = self::strictCsp(str_replace('{{logo}}', Site::LOGO, $this->counts(self::siteFile('coming-soon'))));
        if ($index) {
            return $soon;
        }
        $i = strpos($soon, '</title>');
        return $i === false ? $soon : substr_replace($soon, "</title>\n<meta name=\"robots\" content=\"noindex\">", $i, 8);
    }

    public function sitemap(): string
    {
        $urls = ['/', '/search/', '/places/', '/query/', '/gaps/', '/errors/', '/about/', '/privacy/', '/warehouse/'];
        foreach ($this->cat->themes as $t) {
            $urls[] = "/theme/{$t['code']}/";
        }
        $ids = Catalog::sortedStrings(array_column($this->cat->withObs(), 'series_id'));
        foreach ($ids as $id) {
            $urls[] = "/series/$id/";
        }
        $built = $this->cat->built();
        return "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<urlset xmlns=\"http://www.sitemaps.org/schemas/sitemap/0.9\">\n"
            . implode('', array_map(fn ($u) => '<url><loc>' . Site::SITE_URL . "$u</loc><lastmod>$built</lastmod></url>\n", $urls)) . "</urlset>\n";
    }

    public static function robots(): string
    {
        if (config('stats.test_site') || config('stats.noindex')) {
            return "User-agent: *\nDisallow: /\n";
        }
        if (config('stats.coming_soon')) {
            return "User-agent: *\nAllow: /\nDisallow: /admin/\n";
        }
        return "User-agent: *\nAllow: /\nDisallow: /admin/\nSitemap: " . Site::SITE_URL . "/sitemap.xml\n";
    }

    // the data gaps page (gaps_page() in scripts/build_pages.py)

    private static function ordLabel(int $n, string $f, bool $year = true): string
    {
        if ($f === 'A') {
            return (string) $n;
        }
        $per = Catalog::GAP_FREQ[$f];
        $y = intdiv($n, $per);
        $k = $n % $per;
        $name = $f === 'Q' ? 'Q' . ($k + 1) : F::MONTHS[$k];
        return $year ? "$name $y" : $name;
    }

    public static function gapRuns(array $missing, string $f): array
    {
        $runs = $out = [];
        foreach ($missing as $n) {
            if ($runs && $n === $runs[count($runs) - 1][1] + 1) {
                $runs[count($runs) - 1][1] = $n;
            } else {
                $runs[] = [$n, $n];
            }
        }
        foreach ($runs as [$a, $b]) {
            if ($a === $b) {
                $out[] = self::ordLabel($a, $f);
            } elseif ($f !== 'A' && intdiv($a, Catalog::GAP_FREQ[$f]) === intdiv($b, Catalog::GAP_FREQ[$f])) {
                $out[] = self::ordLabel($a, $f, false) . '–' . self::ordLabel($b, $f);
            } else {
                $out[] = self::ordLabel($a, $f) . '–' . self::ordLabel($b, $f);
            }
        }
        return $out;
    }

    private static function updatedCell(?array $u): string
    {
        if (! $u) {
            return '<td class="gup">–</td>';
        }
        [$day, $kind] = $u;
        [$y, $m, $d] = array_map('intval', explode('-', $day));
        if ($kind === 'edition') {
            return "<td class=\"gup\">$y<small>yearly publication</small></td>";
        }
        return "<td class=\"gup\">$d " . F::MONTHS[$m - 1] . " $y<small>source update</small></td>";
    }

    public function gapsPage(): string
    {
        $updates = $this->cat->extras()['updates'];
        $rows = [];
        $nper = 0;
        $occasional = [];
        $byId = [];
        foreach ($this->cat->withObs() as $r) {
            $byId[$r['series_id']] = $r;
        }
        foreach ($this->cat->summaries()['series'] as $sum) {
            foreach ($sum['gaps'] as [$f, $lo, $hi, $miss, $span]) {
                if (count($miss) / $span > 0.5) {
                    $occasional[$sum['id']] = 1;
                    continue;
                }
                $rows[] = [$byId[$sum['id']], $f, $lo, $hi, $miss];
                $nper += count($miss);
            }
        }
        $order = [];
        foreach ($this->cat->themes as $i => $t) {
            $order[(int) $t['id']] = $i;
        }
        usort($rows, fn ($a, $b) => F::cmp([$order[(int) $a[0]['theme_id']] ?? 99, -count($a[4]), $a[0]['series_id']],
            [$order[(int) $b[0]['theme_id']] ?? 99, -count($b[4]), $b[0]['series_id']]));
        $withRows = [];
        foreach ($rows as $r) {
            $withRows[$r[0]['series_id']] = 1;
        }
        $nser = count($withRows);
        $nOcc = count(array_diff_key($occasional, $withRows));
        $used = array_filter($this->cat->themes, fn ($t) => (bool) array_filter($rows, fn ($r) => (int) $r[0]['theme_id'] === (int) $t['id']));
        $trs = '';
        foreach ($rows as [$s, $f, $lo, $hi, $miss]) {
            $th = $this->cat->themes[(int) $s['theme_id'] - 1];
            $runs = self::gapRuns($miss, $f);
            $chips = implode('', array_map(fn ($x) => '<span>' . F::e($x) . '</span>', array_slice($runs, 0, 6)));
            $more = count($runs) > 6 ? '<span class="gmore" title="' . F::e(implode(', ', array_slice($runs, 6))) . '">+' . (count($runs) - 6) . ' more</span>' : '';
            $trs .= '<tr data-theme="' . F::e($th['code']) . '"><td class="s"><a href="/series/' . F::e($s['series_id']) . '/">' . F::e($s['name']) . '</a>'
                . '<small>' . F::e($s['series_id']) . '</small></td><td>' . F::e($th['name']) . '</td><td>' . F::e(F::FREQ_NAME[$f]) . '</td>'
                . '<td>' . F::e(self::ordLabel($lo, $f)) . '–' . F::e(self::ordLabel($hi, $f)) . "</td><td class=\"gmiss\"><div class=\"gruns\">$chips$more</div></td>"
                . '<td class="n" data-l="missing">' . count($miss) . '</td>' . self::updatedCell($updates[$s['series_id']] ?? null) . '</tr>';
        }
        $opts = implode('', array_map(fn ($t) => '<option value="' . F::e($t['code']) . '">' . F::e($t['name']) . '</option>', $used));
        $nperS = number_format($nper);
        $noGaps = count($this->cat->withObs()) - $nser;
        $built = F::e($this->cat->built());
        $body = <<<HTML
<section class="band"><div class="wrap">
<div class="crumbs"><a href="/">Home</a> › Data gaps</div>
<h1>Data gaps</h1>
<p class="lede2">Years, quarters or months with no figures inside a series' range: between its first and its latest figure.
A gap usually means the source did not publish that period, or has not published it yet.</p>
<ul class="gnotes">
<li><b>What counts as a gap.</b> A period with no figure at all for the series. A figure missing for only one atoll,
island or breakdown is not counted.</li>
<li><b>Not counted.</b> Series that are collected only in some years, such as the census and elections
($nOcc series), because their empty years are expected. Daily series are not checked.</li>
<li><b>Last updated.</b> When the series' figures last changed on this site: the day a source update was picked up,
or the year of the yearly publication the figures come from. It changes on its own whenever a series is updated.</li>
<li><b>Kept up to date.</b> This page is rebuilt with the rest of the site, so a gap disappears as soon as the
missing figures are published and added.</li>
</ul>
<div class="gsum"><div><b>$nser</b><span>series with gaps</span></div><div><b>$nperS</b><span>missing periods</span></div>
<div><b>$noGaps</b><span>series with no gaps</span></div></div>
<div class="viz-ctl ftr gftr" id="gfilters"><label>Theme<select id="gTheme"><option value="">All themes</option>$opts</select></label>
<button type="button" class="freset" id="gReset" hidden>Clear</button></div>
<p class="cnt" id="gCount" role="status">$nser series · $nperS missing periods</p>
<div class="dtw gtw"><table class="dt gtab"><thead><tr><th class="s">Series</th><th>Theme</th><th>Frequency</th><th>Range</th><th>Gaps</th><th class="n">Periods missing</th><th>Last updated</th></tr></thead>
<tbody>$trs</tbody></table></div>
<p class="gempty" id="gEmpty" hidden>No gaps in this theme.</p>
<p class="psrc">Checked when the site was last built ($built). Know where a missing figure was published? <a href="/errors/">Tell us</a>.</p>
</div></section>
HTML;
        return self::page('Data gaps – statistics.mv', $body, 'Every Maldives statistics series on statistics.mv with years, quarters or '
            . 'months missing, which periods, and when each series was last updated.', '/gaps/', '', ['/assets/gaps.js']);
    }
}

// statistics.mv: the chart on series pages and the home page.
// Reads /series/<ID>/data.json (written by scripts/build_pages.py):
//   periods [[code, freq]], places [label], dims [dim1, dim2], m1/m2 [[name, level, is_total]],
//   rows [[period, place, m1, m2, value(, flag)]], default {f, a, m1, m2}
// A series page shows controls (frequency, place, breakdowns), up to five lines to compare, a table of the lines and a
// CSV of the view. The home page (data-compact) shows the default line only.
(() => {
'use strict';
const MON = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const FREQ = {A: 'Annual', Q: 'Quarterly', M: 'Monthly', D: 'Daily', F: 'Fiscal year'};
const BY = {D: 'Day', M: 'Month', Q: 'Quarter', A: 'Year', F: 'Fiscal year'};     // the "Show by" buttons
const WORD = {D: 'days', M: 'months', Q: 'quarters', A: 'years', F: 'fiscal years'};
const ONE = {D: 'day', M: 'month', Q: 'quarter'};
const PERIOD = {A: 1, F: 1, Q: 0.25, M: 1 / 12, D: 1 / 365};     // length of a period in years
const COLORS = ['var(--c1)', 'var(--c2)', 'var(--c3)', 'var(--c4)', 'var(--c5)', 'var(--c6)', 'var(--c7)', 'var(--c8)'];
const MAX_LINES = 5;
// the page's CSS zoom (site.css shows it at 90% on wider screens): mouse and box positions are in screen pixels,
// sizes and style.left/top in the page's own pixels, so screen pixels are divided by it
const ZOOM = () => parseFloat(getComputedStyle(document.documentElement).zoom) || 1;
const NS = 'http://www.w3.org/2000/svg';
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
// Title Case for line labels and table headings: the same rule as title_case() in scripts/build_pages.py
const SMALL = new Set('a an the and but or nor for so yet as at by in of off on per to up via vs from into onto with'.split(' '));
const KEEP = new Set(['kg', 'km', 'mm', 'ml', 'm', 'e.g.', 'i.e.', 'etc.']);
function titleCase(text) {
  if (!text) return text;
  const parts = String(text).split(/(\s+)/), idx = parts.map((w, i) => w.trim() ? i : -1).filter(i => i >= 0);
  let start = true;
  idx.forEach((i, n) => {
    const w = parts[i], lead = /^[(\["'‘“]*/.exec(w)[0], core = w.slice(lead.length);
    const bare = core.replace(/[^\w.'’%-]+$/u, '').toLowerCase();
    const edge = n === 0 || n === idx.length - 1 || start || !!lead;
    let nw;
    if (KEEP.has(core.toLowerCase()) || KEEP.has(bare) || /[A-Z]/.test(core.slice(1))) nw = core;
    else if (SMALL.has(bare) && !edge) nw = core.toLowerCase();
    else nw = core.split('-').map(s => s.charAt(0).toUpperCase() + s.slice(1)).join('-')
      .replace(/^([A-Z]['’])([a-z])/, (m, a, b) => a + b.toUpperCase());
    parts[i] = lead + nw;
    start = /[:–—]$/.test(w) || ['-', '–', '—', '·'].includes(w);
  });
  return parts.join('');
}

// Dropdowns: each native <select> in the chart controls gets a styled button and option list (the native select stays,
// hidden, and still fires 'change'). Long lists get a filter box; options without values for this choice are dimmed.
let ddOpen = null;
function closeDD(focus) {
  if (!ddOpen) return;
  const {wrap, btn} = ddOpen;
  wrap.classList.remove('open'); btn.setAttribute('aria-expanded', 'false');
  wrap.querySelector('.dd-pop')?.remove();
  ddOpen = null;
  if (focus) btn.focus();
}
document.addEventListener('click', e => { if (ddOpen && !ddOpen.wrap.contains(e.target)) closeDD(); });
let ddReopen = null;                      // {k, top, i}: the multi-select list to open again after the controls re-render
function dress(select, multi) {
  const wrap = document.createElement('div'), btn = document.createElement('button');
  wrap.className = 'dd'; wrap.dataset.k = select.dataset.k || '';
  btn.type = 'button'; btn.className = 'dd-btn';
  btn.setAttribute('aria-haspopup', 'listbox'); btn.setAttribute('aria-expanded', 'false');
  const text = () => {
    if (!multi) return (select.selectedOptions[0]?.textContent || '').trim();
    const opts = [...select.options].filter(o => !o.disabled || multi.checked.has(+o.value));
    const on = opts.filter(o => multi.checked.has(+o.value));
    if ((!on.length || (multi.word && on.length === opts.length)) && multi.empty) return multi.empty;
    if (multi.word) return on.length <= 2 ? on.map(o => o.textContent.trim()).join(', ') : `${on.length} ${multi.word}`;
    return on.length === 1 ? on[0].textContent.trim() : `${on.length} selected`;
  };
  btn.innerHTML = `<span class="dd-t">${esc(text())}</span><svg width="12" height="8" viewBox="0 0 12 8" aria-hidden="true"><path d="M1 1.5l5 5 5-5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  select.classList.add('dd-native'); select.tabIndex = -1; select.setAttribute('aria-hidden', 'true');
  select.after(wrap); wrap.append(btn);
  const label = select.closest('label');
  if (label) { btn.setAttribute('aria-label', `${label.firstChild.textContent.trim()}: ${text()}`); label.addEventListener('click', e => { if (e.target === label) e.preventDefault(); }); }
  const open = () => {
    closeDD();
    const opts = [...select.options], long = opts.length > 10;
    const pop = document.createElement('div');
    pop.className = 'dd-pop';
    pop.innerHTML = (multi ? `<div class="dd-h"><button type="button" data-all>Select all</button><span>${multi.note != null ? esc(multi.note) : `Up to ${MAX_LINES} lines`}</span>` +
        '<button type="button" data-clear>Clear</button></div>' : '') +
      (long ? '<input type="search" class="dd-q" placeholder="Filter…" aria-label="Filter the list">' : '') +
      `<div class="dd-list" role="listbox"${multi ? ' aria-multiselectable="true"' : ''}>` + opts.map((o, i) => {
        const lvl = (o.textContent.match(/^ */)[0].length / 2) | 0, on = o.value === select.value;
        if (multi) {
          const ck = multi.checked.has(+o.value);
          return `<div class="dd-o dd-m${ck ? ' on' : ''}${o.disabled && !ck ? ' off' : ''}" role="option" tabindex="-1" data-i="${i}" aria-selected="${ck}"` +
            `${o.disabled && !ck ? ' aria-disabled="true" title="No values for this choice"' : ''} style="padding-left:${12 + lvl * 14}px">` +
            `<b class="dd-ck" aria-hidden="true"></b><span>${esc(o.textContent.trim())}</span></div>`;
        }
        return `<div class="dd-o${on ? ' on' : ''}${o.disabled ? ' off' : ''}" role="option" tabindex="-1" data-i="${i}" aria-selected="${on}"` +
          `${o.disabled ? ' aria-disabled="true" title="No values for this choice"' : ''} style="padding-left:${12 + lvl * 14}px">` +
          `<span>${esc(o.textContent.trim())}</span>${on ? '<i aria-hidden="true">✓</i>' : ''}</div>`;
      }).join('') + '</div>';
    wrap.append(pop); wrap.classList.add('open'); btn.setAttribute('aria-expanded', 'true');
    ddOpen = {wrap, btn};
    const r = btn.getBoundingClientRect();
    if (r.bottom + 330 * ZOOM() > innerHeight && r.top > 330 * ZOOM()) pop.classList.add('up');
    const items = () => [...pop.querySelectorAll('.dd-o:not(.off):not([hidden])')];
    const re = ddReopen && ddReopen.k === wrap.dataset.k ? ddReopen : null;
    ddReopen = null;
    const cur = pop.querySelector('.dd-o.on') || items()[0];
    if (re) {
      pop.querySelector('.dd-list').scrollTop = re.top;
      const qb = pop.querySelector('.dd-q'), q = (re.q || '').trim().toLowerCase();
      if (qb && q) { qb.value = re.q; pop.querySelectorAll('.dd-o').forEach(o => { o.hidden = !o.textContent.toLowerCase().includes(q); }); }
      (pop.querySelector(`.dd-o[data-i="${re.i}"]`) || cur)?.focus({preventScroll: true});
    } else if (cur) { cur.scrollIntoView({block: 'nearest'}); (long ? pop.querySelector('.dd-q') : cur).focus(); }
    const keep = el => { ddReopen = {k: wrap.dataset.k, top: pop.querySelector('.dd-list').scrollTop, i: el ? el.dataset.i : null,
      q: pop.querySelector('.dd-q')?.value}; };
    const pick = el => {
      if (!el || el.classList.contains('off')) return;
      if (multi) { keep(el); multi.toggle(+select.options[+el.dataset.i].value, !el.classList.contains('on')); return; }
      const k = wrap.dataset.k;
      select.selectedIndex = +el.dataset.i;
      closeDD();
      select.dispatchEvent(new Event('change', {bubbles: true}));
      document.querySelector(`.dd[data-k="${k}"] .dd-btn`)?.focus();
    };
    pop.addEventListener('click', e => {
      if (e.target.closest('[data-all]')) { keep(null); multi.all(); return; }
      if (e.target.closest('[data-clear]')) { keep(null); multi.clear(); return; }
      pick(e.target.closest('.dd-o'));
    });
    pop.addEventListener('input', e => {
      const q = e.target.value.trim().toLowerCase();
      pop.querySelectorAll('.dd-o').forEach(o => { o.hidden = !!q && !o.textContent.toLowerCase().includes(q); });
    });
    pop.addEventListener('keydown', e => {
      const list = items(), i = list.indexOf(document.activeElement);
      if (e.key === 'ArrowDown') { e.preventDefault(); (list[i + 1] || list[0])?.focus(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); (i > 0 ? list[i - 1] : list[list.length - 1])?.focus(); }
      else if (e.key === 'Home') { e.preventDefault(); list[0]?.focus(); }
      else if (e.key === 'End') { e.preventDefault(); list[list.length - 1]?.focus(); }
      else if (e.key === 'Enter' || (e.key === ' ' && document.activeElement.classList.contains('dd-o'))) {
        e.preventDefault(); pick(document.activeElement.classList.contains('dd-o') ? document.activeElement : list[0]);
      } else if (e.key === 'Escape') { e.preventDefault(); closeDD(true); }
      else if (e.key === 'Tab') closeDD();
    });
  };
  btn.addEventListener('click', () => (ddOpen && ddOpen.wrap === wrap ? closeDD() : open()));
  if (ddReopen && ddReopen.k === wrap.dataset.k) setTimeout(open);
  btn.addEventListener('keydown', e => { if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); open(); } });
}

function plabel(c) {
  let m;
  if ((m = /^(\d{4})-(\d{2})$/.exec(c))) return `${MON[+m[2] - 1]} ${m[1]}`;
  if ((m = /^(\d{4})-Q([1-4])$/.exec(c))) return `Q${m[2]} ${m[1]}`;
  if ((m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(c))) return `${+m[3]} ${MON[+m[2] - 1]} ${m[1]}`;
  return c;
}
function ptime(c) {                       // a period code -> its middle, in years, for the x axis
  let m;
  if ((m = /^(\d{4})-(\d{2})$/.exec(c))) return +m[1] + (+m[2] - 0.5) / 12;
  if ((m = /^(\d{4})-Q([1-4])$/.exec(c))) return +m[1] + (+m[2] - 0.5) / 4;
  if ((m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(c))) return +m[1] + ((+m[2] - 1) * 30.4 + +m[3]) / 365;
  if ((m = /^(\d{4})/.exec(c))) return +m[1] + 0.5;
  return NaN;
}
function fmt(v) {                         // same rules as fmt() in scripts/build_pages.py
  if (v == null) return '–';
  const a = Math.abs(v);
  const dp = a >= 1000 || Number.isInteger(v) ? 0 : a >= 100 ? 1 : 2;
  return v.toLocaleString('en-US', {minimumFractionDigits: dp, maximumFractionDigits: dp}).replace('-', '−');
}
function short(v) {                       // axis labels
  const a = Math.abs(v);
  const t = (x, s) => (Math.abs(x) >= 10 ? x.toFixed(0) : +x.toFixed(1)) + s;
  if (a >= 1e9) return t(v / 1e9, 'bn');
  if (a >= 1e6) return t(v / 1e6, 'M');
  if (a >= 1e4) return t(v / 1e3, 'k');
  return (+v.toFixed(a >= 100 ? 0 : a >= 1 ? 1 : 3)).toLocaleString('en-US').replace('-', '−');
}
function niceTicks(lo, hi, n) {
  if (lo === hi) { lo -= Math.abs(lo) * 0.1 || 1; hi += Math.abs(hi) * 0.1 || 1; }
  const raw = (hi - lo) / n, p = 10 ** Math.floor(Math.log10(raw)), r = raw / p;
  const step = (r < 1.5 ? 1 : r < 3 ? 2 : r < 7 ? 5 : 10) * p;
  const t = [];
  for (let v = Math.floor(lo / step) * step; v <= hi + step * 1e-9; v += step) t.push(+v.toPrecision(12));
  if (t[t.length - 1] < hi) t.push(+(t[t.length - 1] + step).toPrecision(12));
  return t;
}
function el(tag, attrs, parent) {
  const n = document.createElementNS(NS, tag);
  for (const k in attrs) n.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(n);
  return n;
}

// x-axis ticks, each label under the middle of its period (where the points sit): years, or quarters or months when
// zoomed in. per is the length of the chart's periods, in years
function xTicks(t0, t1, iw, per) {
  const room = Math.max(2, Math.floor(iw / 72)), q = per === 0.25;
  const step = (q ? [0.25, 0.5, 1, 2, 5, 10, 20, 25, 50, 100] : per >= 1 ? [1, 2, 5, 10, 20, 25, 50, 100] : [1 / 12, 0.25, 0.5, 1, 2, 5, 10, 20, 25, 50, 100])
    .find(s => (t1 - t0) / s <= room) || 100;
  const out = [], unit = step >= 1 ? 1 : q ? 0.25 : 1 / 12;     // the period a label names: a year, a quarter or a month
  for (let k = Math.ceil((t0 - unit / 2) / step - 1e-9); k * step + unit / 2 <= t1 + 1e-9; k++) {
    const s0 = +(k * step).toFixed(6), y = Math.floor(s0 + 1e-9), t = s0 + unit / 2;
    if (t < t0 - 1e-9) continue;
    const yy = `'${String(y).slice(2)}`;
    out.push([t, step >= 1 ? String(y) : q ? `Q${Math.round((s0 - y) * 4) + 1} ${yy}` : `${MON[Math.round((s0 - y) * 12)]} ${yy}`]);
  }
  return out;
}

// A line chart: lines [{label, color, rows: [[time, period code, value, flag]]}], oldest first. Unless compact it
// zooms (wheel, pinch, + and − buttons), pans (drag) and has an overview strip whose window can be dragged.
class Chart {
  constructor(box, opts = {}) {
    this.box = box; this.compact = !!opts.compact; this.unit = opts.unit || ''; this.bar = !!opts.bar || !!opts.stack;
    this.stack = !!opts.stack;            // bars stacked: each line a part, the bar's height their total
    this.lines = []; this.per = 1; this.win = null;
    this.svg = el('svg', {'aria-hidden': 'true'});
    box.innerHTML = '';
    box.appendChild(this.svg);
    this.msg = document.createElement('div');
    this.msg.className = 'msg';
    box.appendChild(this.msg);
    box.tabIndex = 0;
    this.tip = document.getElementById('tip');
    if (!this.compact) this.zoomUI();
    new ResizeObserver(() => this.draw()).observe(box);
    box.addEventListener('pointermove', e => { if (!this.drag && !this.pinch) this.hover(e); });
    box.addEventListener('pointerleave', () => this.unhover());
    box.addEventListener('click', e => {     // a click on a period: the page may open it (Viz.drill)
      if (this.dragged) { this.dragged = false; return; }
      if (!this.onPick || !this.xs) return;
      this.hover(e);
      const t = this.xs[this.hi], r = t != null && this.data.flatMap(rows => rows.filter(x => x[0] === t))[0];
      if (r) this.onPick(r[1]);
    });
    box.addEventListener('keydown', e => this.key(e));
    box.addEventListener('blur', () => this.unhover());
  }
  set(lines, per, unit) {
    if (per !== this.per) this.win = null;
    this.lines = lines; this.per = per || 1;
    if (unit != null) this.unit = unit;
    const ts = lines.flatMap(l => l.rows.filter(r => r[2] != null && isFinite(r[0])).map(r => r[0]));
    this.full = ts.length ? [Math.min(...ts) - this.per / 2, Math.max(...ts) + this.per / 2] : null;
    if (this.bar && !this.win && this.full && !this.compact) {   // bars open on the latest periods; zoom out for the rest
      const k = this.stack ? Math.max(12, Math.min(60, Math.floor((this.box.clientWidth || 800) / 16 / this.groups())))
        : Math.max(12, Math.floor(120 / Math.max(1, lines.length)));
      if ((this.full[1] - this.full[0]) / this.per > k * 1.15) this.win = [this.full[1] - k * this.per, this.full[1]];
    }
    this.clamp();
    this.draw();
  }
  groups() { return 1 + Math.max(0, ...(this.lines || []).map(l => l.group || 0)); }   // stacked bars side by side per period
  clamp() {
    if (!this.win || !this.full) { this.win = null; return; }
    const [F0, F1] = this.full, minW = Math.min(F1 - F0, this.per * 4);
    let [a, b] = this.win, w = Math.max(minW, Math.min(F1 - F0, b - a));
    if (a < F0) a = F0;
    b = a + w;
    if (b > F1) { b = F1; a = b - w; }
    this.win = a <= F0 + 1e-9 && b >= F1 - 1e-9 ? null : [a, b];
  }
  view() { return this.win || this.full; }
  zoomAt(f, frac) {
    if (!this.full) return;
    const [a, b] = this.view(), w = b - a, c = a + w * frac, nw = w * f;
    this.win = [c - nw * frac, c - nw * frac + nw];
    this.clamp(); this.draw();
  }
  shift(dt) {
    if (!this.win) return;
    this.win = [this.win[0] + dt, this.win[1] + dt];
    this.clamp(); this.draw();
  }
  frac(clientX) {
    const r = this.box.getBoundingClientRect(), p = this.pad || {l: 50, r: 18}, z = ZOOM();
    return Math.min(1, Math.max(0, ((clientX - r.left) / z - p.l) / Math.max(1, r.width / z - p.l - p.r)));
  }
  zoomUI() {
    const tb = this.tb = document.createElement('div');
    tb.className = 'ztb';
    tb.innerHTML = '<span class="zr"></span><span class="zhint">Scroll or pinch to zoom · drag to move</span>' +
      '<button type="button" data-z="out" aria-label="Zoom out">−</button><button type="button" data-z="in" aria-label="Zoom in">+</button>' +
      '<button type="button" data-z="reset">Reset</button>';
    this.box.before(tb);
    const ov = this.ov = el('svg', {class: 'zov', role: 'slider', 'aria-label': 'Overview: drag the window to choose the years shown'});
    this.box.after(ov);
    tb.addEventListener('click', e => {
      const z = e.target.closest('button')?.dataset.z;
      if (z === 'in') this.zoomAt(0.6, 0.5);
      else if (z === 'out') this.zoomAt(1 / 0.6, 0.5);
      else if (z === 'reset') { this.win = null; this.draw(); }
    });
    const box = this.box;
    box.classList.add('zoomable');
    box.addEventListener('wheel', e => {
      if (!this.full) return;
      e.preventDefault();
      if (Math.abs(e.deltaX) > Math.abs(e.deltaY) && !e.ctrlKey) {
        const [a, b] = this.view();
        this.shift(e.deltaX / 600 * (b - a));
      } else this.zoomAt(e.deltaY > 0 ? 1.2 : 1 / 1.2, this.frac(e.clientX));
    }, {passive: false});
    const pts = new Map();
    box.addEventListener('pointerdown', e => {
      if (e.button || !this.full) return;
      pts.set(e.pointerId, e.clientX);
      if (pts.size === 1) this.drag = {x: e.clientX, win: this.view().slice(), moved: false};
      else if (pts.size === 2) {
        const xs = [...pts.values()];
        this.pinch = {d: Math.abs(xs[0] - xs[1]) || 1, win: this.view().slice(), f: this.frac((xs[0] + xs[1]) / 2)};
        this.drag = null;
      }
    });
    box.addEventListener('pointermove', e => {
      if (!pts.has(e.pointerId)) return;
      pts.set(e.pointerId, e.clientX);
      if (this.pinch && pts.size === 2) {
        const xs = [...pts.values()], d = Math.abs(xs[0] - xs[1]) || 1, [a, b] = this.pinch.win, w = b - a;
        const nw = w * this.pinch.d / d, c = a + w * this.pinch.f;
        this.win = [c - nw * this.pinch.f, c - nw * this.pinch.f + nw];
        this.clamp(); this.draw(); return;
      }
      const dr = this.drag;
      if (!dr) return;
      if (!dr.moved && Math.abs(e.clientX - dr.x) < 4) return;
      if (!dr.moved) { dr.moved = true; this.dragged = true; box.setPointerCapture(e.pointerId); box.classList.add('dragging'); this.unhover(); }
      const [a, b] = dr.win, iw = this.iw || 1, dx = (e.clientX - dr.x) / ZOOM();
      this.win = [a - dx / iw * (b - a), b - dx / iw * (b - a)];
      this.clamp(); this.draw();
    });
    const up = e => { pts.delete(e.pointerId); if (pts.size < 2) this.pinch = null; if (!pts.size) { this.drag = null; box.classList.remove('dragging'); } };
    box.addEventListener('pointerup', up);
    box.addEventListener('pointercancel', up);
    let od = null;                        // dragging the overview window
    ov.addEventListener('pointerdown', e => {
      if (!this.full || !this.ovX) return;
      const r = ov.getBoundingClientRect(), x = (e.clientX - r.left) / ZOOM(), [a, b] = this.view();
      if (x < this.ovX(a) || x > this.ovX(b)) {        // a click outside the window centres it there
        const t = this.ovT(x), w = b - a;
        this.win = [t - w / 2, t + w / 2]; this.clamp(); this.draw();
      }
      od = {x: e.clientX, win: this.view().slice()};
      ov.setPointerCapture(e.pointerId);
    });
    ov.addEventListener('pointermove', e => {
      if (!od) return;
      const [a, b] = od.win, l = ov.getBoundingClientRect().left, z = ZOOM(), dt = this.ovT((e.clientX - l) / z) - this.ovT((od.x - l) / z);
      if (!this.win) return;
      this.win = [a + dt, b + dt]; this.clamp(); this.draw();
    });
    ov.addEventListener('pointerup', () => { od = null; });
    ov.addEventListener('pointercancel', () => { od = null; });
  }
  drawOverview() {
    const ov = this.ov;
    if (!ov) return;
    const W = ov.clientWidth || this.box.clientWidth, H = ov.clientHeight || 44, p = this.pad || {l: 50, r: 18};
    ov.setAttribute('viewBox', `0 0 ${W} ${H}`);
    ov.innerHTML = '';
    this.tb.querySelector('[data-z=reset]').disabled = !this.win;
    this.tb.querySelector('[data-z=out]').disabled = !this.win;
    if (!this.full || !W) { this.ovX = null; return; }
    const [F0, F1] = this.full, iw = W - p.l - p.r;
    const x = t => p.l + (t - F0) / (F1 - F0) * iw;
    this.ovX = x; this.ovT = px => F0 + (px - p.l) / iw * (F1 - F0);
    el('rect', {x: p.l, y: 0, width: Math.max(0, iw), height: H, rx: 6, class: 'zbg'}, ov);
    const rows = (this.lines[0]?.rows || []).filter(r => r[2] != null && isFinite(r[0]));
    if (rows.length > 1) {
      const vs = rows.map(r => r[2]), lo = Math.min(...vs), hi = Math.max(...vs) === lo ? lo + 1 : Math.max(...vs);
      el('polyline', {points: rows.map(r => `${x(r[0]).toFixed(1)},${(4 + (hi - r[2]) / (hi - lo) * (H - 8)).toFixed(1)}`).join(' '), class: 'zln'}, ov);
    }
    const [a, b] = this.view();
    el('rect', {x: x(a), y: 0, width: Math.max(6, x(b) - x(a)), height: H, rx: 6, class: 'zw'}, ov);
    this.tb.querySelector('[data-z=in]').disabled = b - a <= Math.min(F1 - F0, this.per * 4) + 1e-9;
  }
  draw() {
    const W = this.box.clientWidth, H = this.box.clientHeight, svg = this.svg;
    svg.innerHTML = '';
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    const [a, b] = this.view() || [0, 0];
    const inWin = r => r[0] >= a && r[0] <= b;
    const all = this.lines.map(l => l.rows.filter(r => r[2] != null && isFinite(r[0])));
    const vis = all.flatMap(rows => rows.filter(inWin));
    this.msg.textContent = vis.length ? '' : 'No values for this choice. Try another location or breakdown.';
    this.xs = null;
    if (this.tb) {
      const codes = vis.map(r => r[1]).sort((p, q) => ptime(p) - ptime(q));
      this.tb.querySelector('.zr').textContent = codes.length ? `${plabel(codes[0])} – ${plabel(codes[codes.length - 1])}` : '';
    }
    if (!vis.length || !W) { this.drawOverview(); return; }
    const narrow = W < 480;
    // stacked: the axis spans the total of each bar (a group's parts in a period)
    const sums = this.stack ? (() => { const m = new Map();
      all.forEach((rows, i) => { const g = this.lines[i].group || 0;
        for (const r of rows) if (inWin(r) && r[2] > 0) m.set(g + '|' + r[0], (m.get(g + '|' + r[0]) || 0) + r[2]); });
      return [...m.values()]; })() : null;
    const vals = sums ? [...sums, 0] : vis.map(r => r[2]);
    let lo = Math.min(...vals);
    const hi = Math.max(...vals);
    if (lo > 0 && (this.bar || lo < hi * 0.35)) lo = 0;  // start at zero when it costs little (bars always do)
    const ticks = niceTicks(lo, this.bar ? Math.max(hi, 0) : hi, this.compact || narrow ? 4 : 6);
    const y0 = ticks[0], y1 = ticks[ticks.length - 1];
    const pad = {l: Math.max(...ticks.map(t => short(t).length)) * 7 + 12, r: narrow ? 10 : 18, t: 10, b: 26};
    const iw = W - pad.l - pad.r, ih = H - pad.t - pad.b;
    const X = t => pad.l + (t - a) / (b - a) * iw, Y = v => pad.t + ih - (v - y0) / (y1 - y0) * ih;
    Object.assign(this, {X, Y, pad, ih, iw});
    const g = el('g', {class: 'grid'}, svg), ax = el('g', {class: 'ax'}, svg);
    for (const t of ticks) {
      el('line', {x1: pad.l, x2: W - pad.r, y1: Y(t), y2: Y(t), 'stroke-width': t === 0 ? 1.5 : 1}, g);
      el('text', {x: pad.l - 8, y: Y(t) + 4, 'text-anchor': 'end'}, ax).textContent = short(t);
    }
    for (const [t, lab] of xTicks(a, b, iw, this.per)) {
      el('line', {x1: X(t), x2: X(t), y1: pad.t + ih, y2: pad.t + ih + 4}, g);
      el('text', {x: X(t), y: H - 6, 'text-anchor': 'middle'}, ax).textContent = lab;
    }
    const cid = 'clip' + Math.random().toString(36).slice(2, 8);
    el('rect', {x: pad.l - 6, y: 0, width: iw + 12, height: H, fill: 'none'}, el('clipPath', {id: cid}, el('defs', {}, svg)));
    const plot = el('g', {'clip-path': `url(#${cid})`}, svg);
    const per = this.per;
    if (this.stack) {                    // a bar per group and period, its parts stacked in legend order, a 2px gap between them
      const G = this.groups(), slot = per / (b - a) * iw, gw = slot * (slot > 6 ? 0.78 : 1), gg = G > 1 && gw / G > 6 ? 3 : 0;
      const bw = Math.max(0.6, gw / G - gg), gap = bw > 6 ? 2 : 0, top = new Map();
      all.forEach((rows, i) => {
        const color = this.lines[i].color, g = this.lines[i].group || 0;
        for (const r of rows) {
          if (r[0] < a - per || r[0] > b + per || !(r[2] > 0)) continue;
          const key = g + '|' + r[0], v0 = top.get(key) || 0, v1 = v0 + r[2];
          top.set(key, v1);
          const ya = Y(v0), yb = Y(v1), h = Math.abs(ya - yb), x = X(r[0]) - gw / 2 + g * (bw + gg) + gg / 2;
          el('rect', {x: x.toFixed(1), y: (Math.min(ya, yb) + (h > gap * 2 ? gap / 2 : 0)).toFixed(1), width: bw.toFixed(1),
            height: Math.max(0.5, h - (h > gap * 2 ? gap : 0)).toFixed(1), rx: bw > 6 ? 2 : 0, fill: color, class: 'bar' + (r[3] === 'p' ? ' pj' : '')}, plot);
        }
      });
      this.xs = [...new Set(vis.map(r => r[0]))].sort((p, q) => p - q);
      this.data = all;
      this.hl = el('g', {}, svg);
      this.drawOverview();
      return;
    }
    if (this.bar) {                      // stocks: a bar per period (grouped when several lines), projections lighter
      const n = all.length, slot = per / (b - a) * iw, gw = slot * (slot > 6 ? 0.78 : 1), gap = gw / n > 6 ? 2 : 0;
      const bw = Math.max(0.6, gw / n - gap), base = Y(Math.max(y0, Math.min(0, y1)));
      all.forEach((rows, i) => {
        const color = this.lines[i].color;
        for (const r of rows) {
          if (r[0] < a - per || r[0] > b + per) continue;
          const x = X(r[0]) - gw / 2 + i * (bw + gap) + gap / 2, y = Y(r[2]);
          el('rect', {x: x.toFixed(1), y: Math.min(y, base).toFixed(1), width: bw.toFixed(1), height: Math.max(0.5, Math.abs(base - y)).toFixed(1),
            rx: bw > 6 ? 2 : 0, fill: color, class: 'bar' + (r[3] === 'p' ? ' pj' : '')}, plot);
        }
      });
      this.xs = [...new Set(vis.map(r => r[0]))].sort((p, q) => p - q);
      this.data = all;
      this.hl = el('g', {}, svg);
      this.drawOverview();
      return;
    }
    // one 2px line per selection; projections dashed; a gap of more than two periods breaks a sub-annual line
    all.forEach((rows, i) => {
      const color = this.lines[i].color;
      const i0 = Math.max(0, rows.findIndex(r => r[0] >= a) - 1);
      let i1 = rows.length - 1;
      while (i1 > 0 && rows[i1 - 1][0] > b) i1--;
      rows = rows.slice(i0, i1 + 1);
      const path = (pts, dash) => {
        if (!pts.length) return;
        let dstr = '';
        pts.forEach((r, j) => {
          const join = j && (per >= 1 || r[0] - pts[j - 1][0] <= per * 2.5);
          dstr += (join ? 'L' : 'M') + X(r[0]).toFixed(1) + ',' + Y(r[2]).toFixed(1);
        });
        el('path', {d: dstr, class: 'ln', stroke: color, 'stroke-dasharray': dash ? '5 4' : 'none'}, plot);
      };
      const pub = rows.filter(r => r[3] !== 'p'), proj = rows.filter(r => r[3] === 'p');
      path(pub);
      if (proj.length) path(pub.length ? [pub[pub.length - 1], ...proj] : proj, true);
      const shown = rows.filter(inWin);
      if (shown.length <= 40) for (const r of shown) el('circle', {cx: X(r[0]), cy: Y(r[2]), r: 4, fill: color, class: 'dot'}, plot);
    });
    this.xs = [...new Set(vis.map(r => r[0]))].sort((p, q) => p - q);
    this.data = all;
    this.hl = el('g', {}, svg);
    this.drawOverview();
  }
  key(e) {
    if (!this.compact && (e.key === '+' || e.key === '=' || e.key === '-')) { e.preventDefault(); this.zoomAt(e.key === '-' ? 1 / 0.6 : 0.6, 0.5); return; }
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key) || !this.xs) return;
    e.preventDefault();
    const n = this.xs.length;
    const i = e.key === 'Home' ? 0 : e.key === 'End' ? n - 1 :
      Math.max(0, Math.min(n - 1, (this.hi == null ? n - 1 : this.hi) + (e.key === 'ArrowRight' ? 1 : -1)));
    this.mark(i, null);
  }
  hover(e) {
    if (!this.xs) return;
    const x = (e.clientX - this.box.getBoundingClientRect().left) / ZOOM();
    let best = 0, bd = Infinity;
    this.xs.forEach((t, i) => { const dd = Math.abs(this.X(t) - x); if (dd < bd) { bd = dd; best = i; } });
    this.mark(best, e);
  }
  mark(i, e) {                            // crosshair, dots and tooltip at the i-th period
    this.hi = i;
    const t = this.xs[i], hl = this.hl;
    hl.innerHTML = '';
    if (this.bar) {                      // a soft band over the period's bars
      const [va, vb] = this.view(), w = this.per / (vb - va) * this.iw;
      el('rect', {x: this.X(t) - w / 2, y: this.pad.t, width: w, height: this.ih, class: 'xb'}, hl);
    } else el('line', {x1: this.X(t), x2: this.X(t), y1: this.pad.t, y2: this.pad.t + this.ih, class: 'xh'}, hl);
    let code = '';
    const many = this.lines.length > 1;
    const sw = c => `<i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:${c};margin-right:6px;vertical-align:-1px"></i>`;
    const items = this.stack ? [...Array(this.groups()).keys()].map(g => {   // per bar: its parts, top first, and their total
      const js = this.lines.map((L, j) => j).filter(j => (this.lines[j].group || 0) === g).reverse();
      let sum = 0, n = 0;
      const rs = js.map(j => { const r = this.data[j].find(x => x[0] === t); if (!r || (!r[2] && this.lines[j].other)) return '';
        code = r[1]; sum += r[2]; n++; const L = this.lines[j];
        return `<div>${sw(L.color)}${esc(L.label)}: <b>${fmt(r[2])}</b>${r[3] === 'p' ? ' (projection)' : ''}</div>`; }).join('');
      if (!n) return '';
      const gl = this.lines[js[0]].gname;
      return (gl ? `<div style="margin-top:6px;font-weight:600">${esc(gl)}</div>` : '') + rs +
        (n > 1 ? `<div style="border-top:1px solid rgba(255,255,255,.25);margin-top:4px;padding-top:4px">Total: <b>${fmt(sum)}</b></div>` : '');
    }).join('') : this.data.map((rows, j) => {
      const r = rows.find(x => x[0] === t), L = this.lines[j];
      if (!r) return '';
      code = r[1];
      if (!this.bar) el('circle', {cx: this.X(t), cy: this.Y(r[2]), r: 5, fill: L.color, class: 'dot'}, hl);
      const lab = many ? `<i style="display:inline-block;width:10px;height:3px;background:${L.color};margin-right:6px;vertical-align:middle"></i>${esc(L.label)}: ` : '';
      return `<div>${lab}<b>${fmt(r[2])}</b>${L.unit && many ? ' ' + esc(L.unit) : ''}${r[3] === 'p' ? ' (projection)' : ''}</div>`;
    }).join('');
    if (!this.tip) return;
    this.tip.innerHTML = `<div style="opacity:.8">${esc(plabel(code))}</div>${items}<div style="opacity:.7;font-size:12px">${esc(this.unit)}</div>`;
    this.tip.style.opacity = 1;
    const br = this.box.getBoundingClientRect(), z = ZOOM();       // in the page's own pixels
    const cx = e ? e.clientX / z : br.left / z + this.X(t), cy = e ? e.clientY / z : br.top / z + this.pad.t + 40;
    this.tip.style.left = Math.max(8, Math.min(cx + 14, innerWidth / z - this.tip.offsetWidth - 8)) + 'px';
    this.tip.style.top = Math.max(8, cy - this.tip.offsetHeight - 12) + 'px';
  }
  unhover() {
    if (this.hl) this.hl.innerHTML = '';
    if (this.tip) this.tip.style.opacity = 0;
    this.hi = null;
  }
}

// a series' values, indexed by view: "f|a|m1|m2" -> [[time, period code, value, flag]], oldest first
function indexRows(d) {
  if (d._index) return d._index;
  const index = new Map();
  for (const r of d.rows) {
    const [code, f] = d.periods[r[0]];
    const k = `${f}|${r[1]}|${r[2]}|${r[3]}`;
    if (!index.has(k)) index.set(k, []);
    index.get(k).push([ptime(code), code, r[4], r[5] || '']);
  }
  for (const v of index.values()) v.sort((a, b) => a[0] - b[0]);
  d._derived = summarise(d, index);
  return (d._index = index);
}

// Coarser periods worked out from finer ones (days -> months, quarters, years; months -> quarters, years; quarters ->
// years), by the series' rule d.agg: sum (a total), average, or last (the value at the end of the period). A period
// is made only when all its parts are there (for last: its final part), and never where one is published. Returns the
// frequencies made, each with the one it was made from.
const BUCKET = {
  M: c => c.slice(0, 7),
  Q: c => `${c.slice(0, 4)}-Q${Math.floor((+c.slice(5, 7) - 1) / 3) + 1}`,
  A: c => c.slice(0, 4),
};
function parts(code, from, to) {          // how many `from` periods make the `to` period, and the code of its last one
  const y = +code.slice(0, 4);
  const lastMonth = to === 'M' ? +code.slice(5, 7) : to === 'Q' ? +code.slice(6) * 3 : 12;
  const firstMonth = to === 'M' ? lastMonth : to === 'Q' ? lastMonth - 2 : 1;
  const mm = String(lastMonth).padStart(2, '0');
  if (from === 'Q') return [to === 'A' ? 4 : 1, `${y}-Q${Math.ceil(lastMonth / 3)}`];
  if (from === 'M') return [lastMonth - firstMonth + 1, `${y}-${mm}`];
  const days = m => new Date(Date.UTC(y, m, 0)).getUTCDate();     // m is 1-12: day 0 of the next month
  let n = 0;
  for (let m = firstMonth; m <= lastMonth; m++) n += days(m);
  return [n, `${y}-${mm}-${String(days(lastMonth)).padStart(2, '0')}`];
}
function summarise(d, index) {
  const made = new Map();
  if (!['sum', 'average', 'last'].includes(d.agg)) return made;
  const groups = new Map();               // "a|m1|m2" -> {f: rows}
  for (const [k, rows] of index) {
    const i = k.indexOf('|'), g = k.slice(i + 1);
    if (!groups.has(g)) groups.set(g, {});
    groups.get(g)[k.slice(0, i)] = rows;
  }
  for (const [g, by] of groups) {
    const pub = {...by};                  // made only from published values: the coarsest finer one there is
    for (const to of ['M', 'Q', 'A']) {
      if (by[to]) continue;
      const from = ['D', 'M', 'Q'].slice(0, ['M', 'Q', 'A'].indexOf(to) + 1).filter(f => pub[f] && f !== to).pop();
      if (!from) continue;
      const bins = new Map();
      for (const r of pub[from]) {
        const b = BUCKET[to](r[1]);
        if (!bins.has(b)) bins.set(b, []);
        bins.get(b).push(r);
      }
      const out = [];
      for (const [code, rs] of bins) {
        const [need, last] = parts(code, from, to);
        if (rs.some(r => r[2] == null)) continue;
        let v;
        if (d.agg === 'last') { const r = rs.find(x => x[1] === last); if (!r) continue; v = r[2]; }
        else { if (rs.length !== need) continue; v = rs.reduce((t, r) => t + r[2], 0); if (d.agg === 'average') v /= need; }
        out.push([ptime(code), code, Math.round(v * 1e6) / 1e6, rs.some(r => r[3] === 'p') ? 'p' : '']);
      }
      if (!out.length) continue;
      out.sort((a, b) => a[0] - b[0]);
      index.set(`${to}|${g}`, out);
      by[to] = out;
      made.set(to, made.get(to) || from);
    }
  }
  return made;
}

// Units a reader can switch between (as the uploaded design): °C/°F, mm/cm/inches, a count in thousands or millions…
const UFAM = {
  rain: [['millimetres', .001], ['centimetres', .01], ['inches', .0254]],
  distance: [['metres', 1], ['kilometres', 1000], ['miles', 1609.344]],
  temperature: [['°C', 0], ['°F', 0]],
  speed: [['km per hour', 1 / 3.6], ['miles per hour', .44704], ['metres per second', 1], ['knots', .514444]],
  mass: [['kilograms', 1], ['tonnes', 1000], ['thousand tonnes', 1e6]],
  area: [['square metres', 1e-6], ['hectares', .01], ['square kilometres', 1], ['acres', .00404686]],
  scale: [['', 1], ['thousand', 1e3], ['million', 1e6], ['billion', 1e9]],
};
function parseUnit(u) {
  const t = (u || '').toLowerCase().replace(/^in\s+/, '').trim();
  if (!t || /%|percent|index|=|point|ratio|rate/.test(t)) return null;
  const sc = /billion/.test(t) ? 1e9 : /million/.test(t) ? 1e6 : /thousand|'000|000s?\b/.test(t) ? 1e3 : 1;
  if (/millimet|\bmm\b/.test(t)) return {fam: 'rain', f: .001};
  if (/centimet|\bcm\b/.test(t)) return {fam: 'rain', f: .01};
  if (/inch/.test(t)) return {fam: 'rain', f: .0254};
  if (/kilomet(?!.*(per|\/))|\bkm\b(?!.*(per|\/|h))/.test(t) && !/sq|square|km2/.test(t)) return {fam: 'distance', f: 1000};
  if (/^metres?$/.test(t)) return {fam: 'distance', f: 1};      // not "meters": electricity meters (PEN.39.003) are a count
  if (/^miles?$/.test(t)) return {fam: 'distance', f: 1609.344};
  if (/°\s*c|celsius|degrees? c/.test(t)) return {fam: 'temperature', k: '°C'};
  if (/°\s*f|fahrenheit/.test(t)) return {fam: 'temperature', k: '°F'};
  if (/miles? per hour|mph/.test(t)) return {fam: 'speed', f: .44704};
  if (/km\s*(per|\/)\s*h/.test(t)) return {fam: 'speed', f: 1 / 3.6};
  if (/knot/.test(t)) return {fam: 'speed', f: .514444};
  if (/metric ton|tonne|\btons?\b/.test(t)) return {fam: 'mass', f: 1000 * sc};
  if (/kilogram|\bkg\b/.test(t)) return {fam: 'mass', f: sc};
  if (/hectare/.test(t)) return {fam: 'area', f: .01};
  if (/sq(uare)?\.? ?k|km2|km²/.test(t)) return {fam: 'area', f: 1};
  const cur = /us ?dollar|usd|us\$/.test(t) ? 'US dollars' : /mvr|rufiyaa|\brf\b/.test(t) ? 'MVR' : null;
  if (cur) return {fam: 'scale', f: sc, noun: cur, cur: true};
  const noun = t.replace(/\b(in|million|thousand|billion|'000|000s?)\b/g, '').trim();
  if (/^(persons|people|tourists|numbers|units|beds|bednights|bed nights|flights|establishments|vessels|visitors|passengers|employees|students|households)$/.test(noun)) return {fam: 'scale', f: sc, noun};
  return null;
}
function unitOptions(u) {                 // [[name, factor]] or null when the unit has no alternatives
  const p = parseUnit(u);
  if (!p) return null;
  const o = p.fam === 'scale' ? UFAM.scale.map(([w, f]) => [p.cur ? `${p.noun}${w ? ' ' + w : ''}` : `${w ? w + ' ' : ''}${p.noun}`, f]) : UFAM[p.fam];
  return o && o.length > 1 ? o : null;
}
function unitNow(u, opts) {               // the option that is the series' own unit
  const p = parseUnit(u);
  if (!p || !opts) return u;
  const m = opts.find(o => p.fam === 'temperature' ? o[0] === p.k : Math.abs(o[1] - p.f) < 1e-12);
  return m ? m[0] : u;
}
function converter(u, target) {           // value in unit u -> value in target, or null when nothing changes
  const opts = unitOptions(u), p = parseUnit(u), to = opts && opts.find(o => o[0] === target);
  if (!to || target === unitNow(u, opts)) return null;
  if (p.fam === 'temperature') {
    const toC = p.k === '°F' ? v => (v - 32) * 5 / 9 : v => v, fromC = target === '°F' ? c => c * 9 / 5 + 32 : c => c;
    return v => fromC(toC(v));
  }
  const k = p.f / to[1];
  return v => v * k;
}

// The series view, as in the uploaded design: a filter row (Locations, breakdowns, Frequency, From / To, Unit), the
// lines as a legend over a zoomable chart, or a table of the latest 12 periods that expands to every period, a CSV
// of what is shown. It fills these elements inside root: #ctl (filters), #lines (legend), #chnote, #vtable, #sxmeta,
// the #sxview Chart/Table switch and [data-act=csv] buttons. The Query page (query.js) drives it from its own controls:
// it sets the picks (P, I1, I2), the range, mode ('lvl', 'yoy' or 'share') and both (chart and table together).
// The home page (data-compact) shows the default line only.
// a name that already holds a plural word stays as it is ("teachers counted", "flights")
const plural = w => / of /.test(w) ? w.replace(/^(\w+)/, x => plural(x)) : /(species|series|status)$/i.test(w) || /[^su]s\b/i.test(w) && !/ss\b/i.test(w) ? w : /[^aeiou]y$/.test(w) ? w.slice(0, -1) + 'ies' : w + (/(x|s|sh|ch)$/.test(w) ? 'es' : 's');
const MAXC = 8;
const isTotal = m => !!(m && (m[2] || /^(all|all .*|both sexes|total|total .*)$/i.test(m[0])));
class Viz {
  constructor(box, d, init, root) {
    this.box = box; this.d = d; this.root = root || document;
    box.viz = this;                       // for checks run in the browser
    this.compact = !!box.dataset.compact;
    this.index = indexRows(d);
    const df = init || d.default;
    this.f = df.f;
    this.chart = new Chart(box, {compact: this.compact, unit: d.unit, bar: d.kind === 'bar', stack: d.kind === 'stack'});
    if (this.compact) {
      this.lines = [{a: df.a, m1: df.m1, m2: df.m2}]; this.active = 0;
      this.chart.set([{label: d.name, color: COLORS[0], rows: this.series(this.lines[0])}], PERIOD[this.f] || 1, d.unit);
      return;
    }
    const multi = (n, v) => n > 1 && v != null ? new Set([v]) : new Set();
    // a slice picked elsewhere (a card for one location or item) opens with that location / item ticked
    this.P = init && d.places.length > 1 ? new Set([df.a]) : new Set();
    this.I1 = init && init.m1 != null ? multi(d.m1.length, df.m1) : new Set();
    this.I2 = init && init.m2 != null ? multi(d.m2.length, df.m2) : new Set();
    this.view = 'table'; this.open = false; this.mode = 'lvl'; this.both = false;
    this.uopts = unitOptions(d.unit); this.unit = unitNow(d.unit, this.uopts);
    this.many = d.places.length > 1 || d.m1.length > 1 || d.m2.length > 1;
    this.setRange(true);
    this.fold = true;                     // phones: the filters start folded behind one button
    this.bind();
    this.update();
  }
  $(id) { return this.root.querySelector('#' + id); }
  series(line) { return this.index.get(`${this.f}|${line.a}|${line.m1}|${line.m2}`) || []; }
  keys() { return [...this.index.keys()].map(k => k.split('|')).filter(k => k[0] === this.f).map(k => [+k[1], +k[2], +k[3]]); }
  freqs() { return ['A', 'F', 'Q', 'M', 'D'].filter(f => [...this.index.keys()].some(k => k.startsWith(f + '|'))); }
  setRange(reset) {                       // years (and months) of the frequency; keep the picked range where it fits
    const codes = [...new Set(this.keys().flatMap(([a, m1, m2]) => this.series({a, m1, m2}).map(r => r[1])))].sort();
    this.years = [...new Set(codes.map(c => c.slice(0, 4)))];
    const Y = this.years, fit = y => (Y.includes(y) ? y : null);
    if (reset || !fit(this.y0)) this.y0 = Y[0];
    if (reset || !fit(this.y1)) this.y1 = Y[Y.length - 1];
    if (reset) { this.mo0 = '01'; this.mo1 = '12'; }
    this.chart.win = null;
  }
  inRange(code) {
    const y = code.slice(0, 4);
    if ((this.f === 'M' || this.f === 'D') && code.length >= 7) { const k = code.slice(0, 7); return k >= `${this.y0}-${this.mo0}` && k <= `${this.y1}-${this.mo1}`; }
    return y >= this.y0 && y <= this.y1;
  }
  // every line the picks give (the table shows them all); the chart shows a readable part of them
  allLines() {
    const d = this.d, K = this.keys();
    const tot2 = d.m2.length > 1 ? d.m2.map((m, i) => (isTotal(m) ? i : -1)).filter(i => i >= 0) : [];
    const ok = ([a, m1, m2]) => (!this.P.size || this.P.has(a)) && (!this.I1.size || this.I1.has(m1)) &&
      (this.I2.size ? this.I2.has(m2) : !tot2.length || tot2.includes(m2) || !K.some(k => k[0] === a && k[1] === m1 && tot2.includes(k[2])));
    return K.filter(ok).sort((x, y) => x[0] - y[0] || x[1] - y[1] || x[2] - y[2]).map(([a, m1, m2]) => ({a, m1, m2}));
  }
  chartLines(all) {
    const d = this.d, lv = l => d.m1[l.m1] ? d.m1[l.m1][1] : 0, n0 = all.length;
    let L = all, note = '';
    const locsOf = () => new Set(L.map(l => l.a)), itsOf = () => new Set(L.map(l => l.m1 + '|' + l.m2));
    const word = d.dims[0] ? plural(d.dims[0].toLowerCase()) : 'items';
    if (L.length > MAXC && !this.I2.size && new Set(L.map(l => l.m2)).size > 1) {   // second breakdown: its main view
      const t = L.filter(l => l.m2 === d.default.m2);
      if (t.length) { L = t; note = `${esc(d.m2[d.default.m2][0].toLowerCase())}. Pick ${esc(d.dims[1] ? plural(d.dims[1].toLowerCase()) : 'items')} to chart others`; }
    }
    if (!this.P.size && locsOf().size > MAXC && itsOf().size === 1) {   // many locations: one, until some are picked
      const a = locsOf().has(d.default.a) ? d.default.a : L[0].a;
      L = L.filter(l => l.a === a);
      note = `${esc(d.places[a] || 'one location')}. Pick locations to compare them`;
    }
    if (L.length > 12 && locsOf().size > 1 && itsOf().size > 1) {
      if (!this.P.size && !this.I1.size && !this.I2.size) {
        const a = locsOf().has(d.default.a) ? d.default.a : L[0].a;
        L = L.filter(l => l.a === a);
        note = `${esc(d.places[a] || 'One location')} by ${esc(word)}. Pick locations to compare them`;
      } else if (!this.I1.size) {
        const t = L.filter(l => lv(l) === 0 || isTotal(d.m1[l.m1]));
        if (t.length) { L = t; note = `the total for each location. Pick ${esc(word)} to chart them`; }
      }
    }
    if (L.length > 12 && !this.I1.size) {
      const top = L.filter(l => lv(l) <= 1);
      if (top.length && top.length < L.length) { L = top; note = `the ${top.length} main lines of ${n0}. Pick ${esc(word)} in the filter to chart them`; }
    }
    // a total beside its parts is drawn in plain ink; the parts take the colours in order
    const one = new Set(L.map(l => l.a)).size === 1 && new Set(L.map(l => l.m1)).size > 1;
    const ti = one ? L.findIndex(l => lv(l) === 0 && isTotal(d.m1[l.m1])) : -1;
    const maxc = d.kind === 'bar' ? 4 : MAXC;               // grouped bars stay readable with a few per period
    if (L.length - (ti >= 0 ? 1 : 0) > maxc) {
      const keep = L.filter((l, i) => i !== ti).slice(0, maxc);
      L = ti >= 0 ? [L[ti], ...keep] : keep;
      note = `the first ${L.length} lines of ${n0}. Pick fewer in the filters to chart others`;
    }
    let ci = 0;
    const col = L.map(l => (one && lv(l) === 0 && isTotal(d.m1[l.m1]) && L.length > 1 ? 'var(--ink)' : COLORS[ci++ % MAXC]));
    return {L, col, note: note ? `The chart shows ${note}, or switch to Table for every line (${n0}).` : ''};
  }
  stackLines() {                          // stacked bars: the parts of a total, a bar per group (place or other breakdown)
    const d = this.d, has = new Set(this.keys().map(k => k.join('|'))), n0 = this.allLines().length;
    const ok = l => has.has(`${l.a}|${l.m1}|${l.m2}`);
    const flat = d.m1.every(m => !m[1]), ft = flat ? d.m1.findIndex(isTotal) : -1;   // a flat list with a total item
    const kids = i => { if (i === ft) return d.m1.map((m, j) => j).filter(j => j !== ft);
      const out = [], l = d.m1[i][1];
      for (let j = i + 1; j < d.m1.length && d.m1[j][1] > l; j++) if (d.m1[j][1] === l + 1) out.push(j); return out; };
    const under = (i, j) => { const l = d.m1[i][1]; if (j <= i || d.m1[j][1] <= l) return false;
      for (let k = i + 1; k <= j; k++) if (d.m1[k][1] <= l) return false; return true; };
    const t2 = d.m2.length > 1 ? d.m2.findIndex(isTotal) : -1;
    const tree = d.m1.some((m, i) => kids(i).length >= 2);
    const P = this.P.size ? [...this.P].sort((x, y) => x - y) : [d.default.a];
    const I1 = [...this.I1].sort((x, y) => x - y), I2 = [...this.I2].sort((x, y) => x - y);
    const w1 = d.dims[0] ? plural(d.dims[0].toLowerCase()) : 'items', w2 = d.dims[1] ? plural(d.dims[1].toLowerCase()) : 'items';
    let parts, parent = null, held, word, dim, split1, groups = [];
    for (split1 of (tree || t2 < 0 ? [true, false] : [false, true])) {   // the breakdown with parts in this view
    if (!split1 && t2 < 0 && !I2.length) continue;
    parent = null;
    if (split1) {                         // the parts of an item (the first breakdown), or the items picked
      word = w1;
      if (!I1.length) {
        const r = [d.default.m1, ...d.m1.map((m, i) => i)].find(i => kids(i).length >= 2 && P.some(a => kids(i).some(k => ok({a, m1: k, m2: t2 >= 0 && !I2.length ? t2 : d.default.m2}))));
        parent = r == null ? null : r;
      } else if (I1.length === 1 && kids(I1[0]).length >= 2) parent = I1[0];
      parts = parent != null ? kids(parent) : I1.filter(i => !I1.some(j => under(i, j)));
      held = I2.length ? I2 : [t2 >= 0 ? t2 : d.default.m2];
    } else {                              // the parts of a total of the second breakdown (e.g. male and female)
      word = w2;
      parts = I2.length ? I2.filter(i => i !== t2) : d.m2.map((m, i) => i).filter(i => i !== t2);
      parent = I2.length ? null : t2;
      held = I1.length ? I1 : [d.default.m1];
    }
    const mk = (a, h, p) => (split1 ? {a, m1: p, m2: h} : {a, m1: h, m2: p});
    dim = ((split1 ? d.dims[0] : d.dims[1]) || 'item').toLowerCase();
    groups = [];
    for (const a of P) for (const h of held) {
      const ls = parts.map(p => mk(a, h, p)).filter(ok);
      if (ls.length) groups.push({a, h, ls, total: parent != null ? mk(a, h, parent) : null});
    }
    if (groups.some(g => g.ls.length > 1) || (groups.length && (I1.length || I2.length))) break;
    groups = [];
    }
    if (!groups.length) return null;      // no parts in this view (e.g. only the total is monthly): the usual chart
    let note = '';
    if (groups.length > 4) { groups = groups.slice(0, 4); note = `the first 4 bars of each period. Pick fewer in the filters to chart others`; }
    const sumOf = l => this.rows(l).slice(-12).reduce((s, r) => s + (r[2] > 0 ? r[2] : 0), 0);
    const L = [], key = l => (split1 ? l.m1 : l.m2), order = [];
    const many = new Set(groups.map(g => g.a)).size > 1, manyH = new Set(groups.map(g => g.h)).size > 1;
    groups.forEach((g, gi) => {
      let keep = g.ls;
      if (keep.length > MAXC) {           // many parts: the 7 largest, the rest as Other
        const big = new Set([...keep].sort((x, y) => sumOf(y) - sumOf(x)).slice(0, MAXC - 1));
        keep = keep.filter(l => big.has(l));
        note = note || `the total split by ${esc(dim)}: the ${MAXC - 1} largest ${esc(word)}<OTHER>. Pick ${esc(word)} in the filter to chart others`;
      }
      const gname = titleCase([many ? d.places[g.a] || 'No location' : '', manyH ? (split1 ? d.m2 : d.m1)[g.h][0] : ''].filter(Boolean).join(' · '));
      for (const l of keep) { L.push({...l, group: gi, gname}); if (!order.includes(key(l))) order.push(key(l)); }
      if (g.total && ok(g.total)) {        // what the parts shown leave of the total, when it is more than a sliver
        const o = {...g.total, other: true, parts: keep, group: gi, gname};
        const T = this.rows(g.total), R = this.rows(o);
        if (R.some((r, i) => r[2] > 0.005 * Math.abs(T[i][2] || 0))) L.push(o);
      }
    });
    if (!note && groups.some(g => g.total) && L.length > 1) note = `the total split by ${esc(dim)}`;
    note = note.replace('<OTHER>', L.some(l => l.other) ? ', and the rest as Other' : '');
    const col = L.map(l => (l.other ? 'var(--mute)' : COLORS[order.indexOf(key(l)) % MAXC]));
    const cut = t => { if (t.length <= 44) return t;   // long names (HS chapters): to the first ';' or ',', then 44 letters
      const c = t.slice(0, Math.max(t.indexOf(';'), 0) || t.length).split(',')[0]; return c.length <= 44 ? c : c.slice(0, 43).trimEnd() + '…'; };
    const lab = l => (l.other ? 'Other' : cut(titleCase((split1 ? d.m1[l.m1] : d.m2[l.m2])[0])));
    return {L, col, lab, note: note ? `The chart shows ${note}, or switch to Table for every line (${n0}).` : ''};
  }
  label(line, set) {                      // the parts that differ between the lines shown
    const d = this.d, S = set || [line], p = [];
    if (new Set(S.map(l => l.a)).size > 1) p.push(d.places[line.a] || 'No location');
    if (new Set(S.map(l => l.m1)).size > 1) p.push(d.m1[line.m1][0]);
    if (new Set(S.map(l => l.m2)).size > 1) p.push(d.m2[line.m2][0]);
    return titleCase(p.join(' · ') || d.places[line.a] || (d.m1.length > 1 ? d.m1[line.m1][0] : '') || d.name);
  }
  rows(line) {                            // the line's rows in the range, in the unit picked
    if (line.other) {                     // stacked bars: the total less the parts shown
      const ps = line.parts.map(p => new Map(this.rows(p).map(r => [r[1], r[2] || 0])));
      return this.rows({a: line.a, m1: line.m1, m2: line.m2}).map(r => [r[0], r[1],
        r[2] == null ? null : Math.max(0, r[2] - ps.reduce((s, m) => s + (m.get(r[1]) || 0), 0)), r[3]]);
    }
    const all = this.series(line), r = all.filter(x => this.inRange(x[1]));
    if (this.mode === 'yoy') {            // change on the same period a year earlier: % (points for a rate in %)
      const m = new Map(all.map(x => [x[1], x[2]])), pts = pctUnit(this.d.unit);
      return r.map(x => { const p = m.get(String(+x[1].slice(0, 4) - 1) + x[1].slice(4)), v = x[2];
        return [x[0], x[1], v == null || p == null ? null : pts ? v - p : p === 0 || (p < 0) !== (v < 0) ? null : (v - p) / Math.abs(p) * 100, x[3]]; });
    }
    if (this.mode === 'share') {          // % of the total the line is part of
      const t = this.totalOf(line), m = new Map(t ? this.series(t).map(x => [x[1], x[2]]) : []);
      return r.map(x => { const T = m.get(x[1]); return [x[0], x[1], x[2] == null || !T ? null : x[2] / T * 100, x[3]]; });
    }
    const cv = converter(this.d.unit, this.unit);
    return cv ? r.map(x => [x[0], x[1], x[2] == null ? null : cv(x[2]), x[3]]) : r;
  }
  totalOf(line) {                         // the line's total: its item's parent (or the list's total item), else the
    const d = this.d, i = line.m1, l = d.m1[i] ? d.m1[i][1] : 0;   // total of the second breakdown; null if none
    if (d.m1.length > 1) {
      if (l > 0) { for (let j = i - 1; j >= 0; j--) if (d.m1[j][1] < l) return {a: line.a, m1: j, m2: line.m2}; }
      const ft = d.m1.findIndex(m => !m[1] && isTotal(m));
      if (ft >= 0) return {a: line.a, m1: ft, m2: line.m2};
    }
    const t2 = d.m2.length > 1 ? d.m2.findIndex(isTotal) : -1;
    return t2 >= 0 ? {a: line.a, m1: line.m1, m2: t2} : null;
  }
  shown() {                               // the unit of what is shown
    return this.mode === 'yoy' ? (pctUnit(this.d.unit) ? 'percentage points, change on a year earlier' : '% change on a year earlier')
      : this.mode === 'share' ? '% of the total' : this.unit;
  }
  bind() {
    const ctl = this.$('ctl');
    if (!ctl) return;
    ctl.addEventListener('change', e => {
      const k = e.target.dataset.k;
      if (!k || e.target.dataset.multi) return;
      const v = e.target.value;
      if (k === 'f') { this.back = []; this.setF(v); }
      else if (k === 'y0') { this.y0 = v; if (this.y1 < v) this.y1 = v; }
      else if (k === 'y1') { this.y1 = v; if (this.y0 > v) this.y0 = v; }
      else if (k === 'mo0') this.mo0 = v;
      else if (k === 'mo1') this.mo1 = v;
      else if (k === 'u') this.unit = v;
      this.chart.win = null;
      this.update();
    });
    this.root.addEventListener('click', e => {
      if (!this.root.contains(this.box)) return;
      const b = e.target.closest('button');
      if (!b || !this.root.contains(b)) return;
      if (b.dataset.act === 'csv') this.csv();
      else if (b.dataset.fq) { if (b.dataset.fq !== this.f) { this.back = []; this.setF(b.dataset.fq); this.update(); } }
      else if (b.dataset.back != null) this.undrill();
      else if (b.closest('#sxview')) {
        this.view = b.dataset.v;
        this.root.querySelectorAll('#sxview button').forEach(x => x.setAttribute('aria-pressed', x === b));
        this.update();
      } else if (b.dataset.gx != null) { this.open = !this.open; this.table(); }
      else if (b.dataset.tx != null || b.dataset.lv || b.dataset.ls || b.dataset.up != null) {   // the table's drill-down
        if (!this.tx) this.tx = new Map();
        let sel;
        if (b.dataset.lv) { this.lvl = +b.dataset.lv; this.tx.clear(); sel = `[data-lv="${b.dataset.lv}"]`; }
        else if (b.dataset.ls) {                // one level up or down, for every row
          const n = this.root.querySelectorAll('.tlv [data-lv]').length;
          this.lvl = Math.max(1, Math.min(n, this.lvl + +b.dataset.ls)); this.tx.clear(); sel = `[data-ls="${b.dataset.ls}"]`;
        }
        else if (b.dataset.up != null) { this.tx.set(b.dataset.up, false); sel = `[data-tx="${CSS.escape(b.dataset.up)}"]`; }   // fold a row into its heading
        else { this.tx.set(b.dataset.tx, b.getAttribute('aria-expanded') !== 'true'); sel = `[data-tx="${CSS.escape(b.dataset.tx)}"]`; }
        const w = this.root.querySelector('.dtw'); this.keepX = w ? w.scrollLeft : null;
        this.table();
        const f = this.root.querySelector(sel); if (f && !f.disabled) f.focus(); else { const g = this.root.querySelector('.tlv [aria-pressed=true]'); if (g) g.focus(); }
      }
      else if (b.dataset.gs) { const w = this.root.querySelector('.dtw.wide'); if (w) w.scrollBy({left: +b.dataset.gs * 72, behavior: 'smooth'}); }
      else if (b.dataset.fold != null) { this.fold = !this.fold; this.$('ctl').classList.toggle('folded', this.fold); b.setAttribute('aria-expanded', !this.fold); }
    });
    this.root.addEventListener('change', e => {
      if (!e.target.matches('.gjump')) return;
      const w = this.root.querySelector('.dtw.wide'), th = w && w.querySelector(`th[data-y="${e.target.value}"]`);
      // from where the year's column is now, measured in the table's own box (offsetLeft counts from the page)
      if (th) w.scrollLeft += (th.getBoundingClientRect().left - w.getBoundingClientRect().left) / ZOOM() - w.querySelector('th.s').offsetWidth;
    });
  }
  setF(f) { this.f = f; this.setRange(false); this.lvl = null; this.tx = null; this.chart.win = null; }
  // A click on a period on the chart opens it: a year shows its months (or quarters, or days), a quarter its months,
  // a month its days. "Back" returns to the view before.
  finer(code) {
    const fq = this.freqs(), f = this.f;
    const want = f === 'A' ? ['M', 'Q', 'D'] : f === 'Q' ? ['M', 'D'] : f === 'M' ? ['D'] : [];
    return want.find(x => fq.includes(x) && [...this.index.keys()].some(k => k.startsWith(x + '|') &&
      (this.index.get(k) || []).some(r => r[1].startsWith(String(code).slice(0, 4)))));
  }
  drill(code) {
    const to = this.finer(code);
    if (!to) return;
    (this.back = this.back || []).push({f: this.f, y0: this.y0, y1: this.y1, mo0: this.mo0, mo1: this.mo1, label: `all ${WORD[this.f]}`});
    const y = code.slice(0, 4);
    let mo0 = '01', mo1 = '12';
    if (/^\d{4}-Q[1-4]$/.test(code)) { const q = +code.slice(6); mo0 = String(q * 3 - 2).padStart(2, '0'); mo1 = String(q * 3).padStart(2, '0'); }
    else if (/^\d{4}-\d{2}$/.test(code)) { mo0 = mo1 = code.slice(5, 7); }
    this.setF(to);
    this.y0 = this.y1 = y; this.mo0 = mo0; this.mo1 = mo1;
    if (to === 'Q') { this.mo0 = '01'; this.mo1 = '12'; }
    this.update();
    this.chart.unhover();
  }
  undrill() {
    const b = this.back && this.back.pop();
    if (!b) return;
    this.setF(b.f);
    Object.assign(this, {y0: b.y0, y1: b.y1, mo0: b.mo0, mo1: b.mo1});
    this.update();
    this.chart.unhover();
  }
  pick(set, v, on) { if (on) set.add(v); else set.delete(v); this.chart.win = null; this.lvl = null; this.tx = null; this.update(); }
  controls(all) {
    const ctl = this.$('ctl'), d = this.d, K = this.keys();
    const has = (i, x) => K.some(k => k[i] === x);
    const opt = (v, t, off) => `<option value="${esc(v)}"${off ? ' disabled' : ''}>${esc(t)}</option>`;
    const lab = (k, label, opts, multiple) => `<label>${esc(label)}<select data-k="${k}"${multiple ? ' data-multi="1"' : ''}>${opts}</select></label>`;
    const indent = (name, lvl) => '  '.repeat(Math.min(lvl, 6)) + name;
    const fq = this.freqs(), Y = this.years, M = this.f === 'M' || this.f === 'D';
    const yo = Y.map(y => opt(y, y)).join(''), mo = MON.map((m, i) => opt(String(i + 1).padStart(2, '0'), m)).join('');
    let h = '';
    if (d.places.length > 1) h += lab('a', 'Locations', d.places.map((p, i) => opt(i, p || 'No location', !has(0, i))).join(''), 1);
    if (d.m1.length > 1) h += lab('m1', d.dims[0] || 'Breakdown', d.m1.map((m, i) => opt(i, indent(m[0], m[1]), !has(1, i))).join(''), 1);
    if (d.m2.length > 1) h += lab('m2', d.dims[1] || 'Breakdown', d.m2.map((m, i) => opt(i, indent(m[0], m[1]), !has(2, i))).join(''), 1);
    if (fq.length > 1) {
      const order = ['D', 'M', 'Q', 'A', 'F'].filter(f => fq.includes(f));
      h += `<div class="lab byf"><span>Show by</span><div class="seg" role="group" aria-label="Show by">${order.map(f =>
        `<button type="button" data-fq="${f}" aria-pressed="${f === this.f}"${d._derived.has(f) ? ` title="${esc(FREQ[f] || f)}: worked out from the ${WORD[d._derived.get(f)]} where not published"` : ''}>${esc(BY[f] || f)}</button>`).join('')}</div></div>`;
    }
    if (this.back && this.back.length) {
      const b = this.back[this.back.length - 1];
      h += `<button type="button" class="dback" data-back>← Back to ${esc(b.label)}</button>`;
    }
    h += `<label>From<span class="ym">${M ? `<select data-k="mo0" aria-label="From month">${mo}</select>` : ''}<select data-k="y0" aria-label="From year">${yo}</select></span></label>`;
    h += `<label>To<span class="ym">${M ? `<select data-k="mo1" aria-label="To month">${mo}</select>` : ''}<select data-k="y1" aria-label="To year">${yo}</select></span></label>`;
    if (this.uopts) h += lab('u', 'Unit', this.uopts.map(([n]) => opt(n, n)).join(''));
    h += `<span class="cnt" id="vcnt"></span>`;
    closeDD();
    ctl.innerHTML = `<button type="button" class="ffold" data-fold aria-expanded="${!this.fold}" aria-controls="ctl"><span class="ff-l">Filters</span><span class="ff-s"></span><b aria-hidden="true">▾</b></button>` + h;
    ctl.classList.toggle('folded', this.fold);
    const val = {f: this.f, y0: this.y0, y1: this.y1, mo0: this.mo0, mo1: this.mo1, u: this.unit};
    for (const s of ctl.querySelectorAll('select')) {
      const k = s.dataset.k;
      if (!s.dataset.multi) { s.value = val[k]; dress(s); continue; }
      const set = k === 'a' ? this.P : k === 'm1' ? this.I1 : this.I2;
      const dim = k === 'a' ? 'location' : (k === 'm1' ? d.dims[0] : d.dims[1]) || 'item';
      const word = plural(dim.toLowerCase());
      dress(s, {
        checked: set, note: '', empty: `All ${word}`, word,
        toggle: (v, on) => this.pick(set, v, on),
        all: () => { set.clear(); this.lvl = null; this.tx = null; this.update(); },
        clear: () => { set.clear(); this.lvl = null; this.tx = null; this.update(); },
      });
    }
    // the folded button's summary: what the menus show now
    const sum = [...ctl.querySelectorAll('label')].map(l => {
      const t = [...l.querySelectorAll('.dd-t')].map(x => x.textContent.trim()).join(' ');
      return l.firstChild.textContent.trim() === 'To' ? '– ' + t : t;
    }).filter(Boolean).join(' · ').replace(/ · – /, ' – ');
    ctl.querySelector('.ff-s').textContent = sum;
  }
  update() {
    const all = this.allLines(), stk = this.d.kind === 'stack', sl = stk && this.stackLines(), {L, col, note, lab} = sl || this.chartLines(all);
    this.chart.stack = !!sl;              // a stacked series with no parts in this view: grouped bars
    const name = (l, i) => (lab ? lab(l) : this.label(l, L));
    this.lines = L.length ? L : [{a: this.d.default.a, m1: this.d.default.m1, m2: this.d.default.m2}]; this.active = 0;
    this.all = all; this.vis = null;
    this.controls(all);
    const P = new Set(all.flatMap(l => this.rows(l).map(r => r[1])));
    const cnt = this.$('vcnt');
    if (cnt) cnt.textContent = P.size ? `${P.size.toLocaleString('en-US')} periods` : 'No values in this range';
    const meta = this.$('sxmeta');
    if (meta) meta.textContent = [this.unit, this.years.length ? `${this.years[0]}–${this.years[this.years.length - 1]}` : ''].filter(Boolean).join(' · ');
    const tbl = this.view === 'table' && !this.both;
    const ch = this.root.querySelector('.sxchart'), tb = this.root.querySelector('.sxtable');
    if (ch) ch.hidden = tbl;
    if (tb) tb.hidden = !tbl && !this.both;
    const made = this.d._derived.get(this.f);
    const dnote = !made ? '' : `${FREQ[this.f] || this.f} figures not published are worked out here ` + (this.d.agg === 'last'
      ? `as the value of the last ${ONE[made]} in each.` : `as the ${this.d.agg === 'sum' ? 'total' : 'average'} of the ${WORD[made]}, only where every ${ONE[made]} is in.`);
    const cn = this.$('chnote');
    if (cn) {
      const t = [tbl ? '' : note, dnote].filter(Boolean).join(' ');
      cn.textContent = t; cn.hidden = !t;
    }
    const fin = this.finer(this.y1) || this.finer(this.y0);        // something finer to open in the range shown
    this.chart.onPick = fin ? c => this.drill(c) : null;
    this.box.classList.toggle('pickable', !!this.chart.onPick);
    const zh = this.chart.tb && this.chart.tb.querySelector('.zhint');
    if (zh) zh.textContent = (fin ? `Click a ${BY[this.f].toLowerCase()} for its ${WORD[fin]} · ` : '') + 'Scroll or pinch to zoom · drag to move';
    const lg = this.$('lines');
    if (lg) lg.classList.toggle('lgbar', this.d.kind !== 'line');   // square swatches for bars
    // projections: dashed lines or paler bars on the chart, named in the legend
    const pjk = !tbl && L.some(l => this.rows(l).some(r => r[3] === 'p')) ?
      `<span class="pjk${this.d.kind !== 'line' ? ' bar' : ''}"><i></i>${this.d.kind !== 'line' ? 'Paler bars' : 'Dashed line'}: projection</span>` : '';
    const seen = new Set();                // the legend names each part once (stacked bars repeat them per group)
    if (lg) lg.innerHTML = (L.length > 1 || this.many ? L.map((l, i) => { const t = name(l, i);
      if (seen.has(t)) return ''; seen.add(t); return `<span><i style="background:${col[i]}"></i>${esc(t)}</span>`; }).join('') : '') + pjk;
    this.cols = col;
    if (tbl || this.both) this.table();
    if (!tbl) this.chart.set(L.map((l, i) => ({label: name(l, i), color: col[i], rows: this.rows(l), group: l.group, gname: l.gname, other: l.other})), PERIOD[this.f] || 1, this.shown());
  }
  // The table's rows as a tree, to drill down: an item's sub-items, and the parts of a total of the second breakdown
  // (Both sexes -> Male, Female) are its children. Every line the filters allow is in it (the chart shows fewer);
  // rows with no values in the range are left out and their children move up.
  tree() {
    const d = this.d, t2 = d.m2.length > 1 ? d.m2.findIndex(isTotal) : -1;
    const up = (list, i) => {             // an item's parent: the item above with a lower level, or a flat list's total
      if (!list[i] || list.length < 2) return null;
      const l = list[i][1];
      if (l > 0) { for (let j = i - 1; j >= 0; j--) if (list[j][1] < l) return j; return null; }
      const ft = list.findIndex(m => !m[1] && isTotal(m));     // a top-level total (All ages, Both sexes, Total)
      return ft >= 0 && ft !== i ? ft : null;
    };
    const key = l => `${l.a}|${l.m1}|${l.m2}`, o2 = k => (k === t2 ? -1 : k);
    const seen = new Set(), lines = [];
    const add = l => { const k = key(l); if (!seen.has(k)) { seen.add(k); lines.push({a: l.a, m1: l.m1, m2: l.m2}); } };
    (this.all || []).forEach(add);
    this.keys().filter(([a, m1, m2]) => (!this.P.size || this.P.has(a)) && (!this.I1.size || this.I1.has(m1)) && (!this.I2.size || this.I2.has(m2)))
      .forEach(([a, m1, m2]) => add({a, m1, m2}));
    const R = new Map();
    for (const l of lines) { const m = new Map(this.rows(l).map(r => [r[1], r])); if (m.size) R.set(key(l), {l, m, key: key(l), kids: []}); }
    const parentOf = l => {
      for (let k = up(d.m2, l.m2); k != null; k = up(d.m2, k)) { const p = R.get(`${l.a}|${l.m1}|${k}`); if (p) return p; }
      for (let j = up(d.m1, l.m1); j != null; j = up(d.m1, j)) {
        const p = R.get(`${l.a}|${j}|${l.m2}`) || (t2 >= 0 && R.get(`${l.a}|${j}|${t2}`)); if (p) return p; }
      return null;
    };
    const cmp = (x, y) => x.l.a - y.l.a || x.l.m1 - y.l.m1 || o2(x.l.m2) - o2(y.l.m2);
    const roots = [];
    for (const n of [...R.values()].sort(cmp)) { const p = parentOf(n.l); n.parent = p; (p ? p.kids : roots).push(n); }
    let deep = 0;
    const walk = (ns, dep) => ns.forEach(n => { n.depth = dep; deep = Math.max(deep, dep); walk(n.kids, dep + 1); });
    walk(roots, 0);
    for (const n of R.values())           // under a row: its own parts of the second breakdown first, then its sub-items
      n.kids.sort((x, y) => (x.l.m1 === n.l.m1 ? 0 : 1) - (y.l.m1 === n.l.m1 ? 0 : 1) || cmp(x, y));
    const flat = [], f = ns => ns.forEach(n => { flat.push(n); f(n.kids); }); f(roots);
    return {roots, deep, n: R.size, flat};
  }
  visible(T, lvl) {                       // the rows shown at a level (1: the top rows), with the rows opened or closed by hand
    const out = [], tx = this.tx || new Map();
    const go = ns => ns.forEach(n => { out.push(n); const open = tx.has(n.key) ? tx.get(n.key) : n.depth + 1 < lvl;
      n.open = n.kids.length > 0 && open; if (n.open) go(n.kids); });
    go(T.roots);
    return out;
  }
  table() {                               // latest 12 periods; Expand for every period in the range
    const box = this.$('vtable');
    if (!box) return;
    const d = this.d, T = this.tree(), maxL = T.deep + 1;
    const shape = maxL + ':' + T.n;               // the rows changed (the Query page adds the parts after the total): choose again
    if (this.lvl == null || this.lvlFor !== shape) {   // the level to open at: the deepest that keeps the table to about 30 rows
      let L = 1; for (let k = 2; k <= maxL; k++) { if (this.visible(T, k).length <= 30) L = k; else break; }
      this.lvl = L; this.lvlFor = shape; if (this.tx) this.tx.clear();
    }
    const V = this.visible(T, this.lvl), R = V;
    this.vis = V.map(x => x.l);
    const P = [...new Set(T.flat.flatMap(x => [...x.m.keys()]))].sort((a, b) => ptime(a) - ptime(b));
    if (!P.length) { box.innerHTML = '<p class="cnt">No values in this range</p>'; return; }
    const what = {M: 'months', Q: 'quarters', D: 'days'}[this.f] || 'years';
    const open = this.open && P.length > 12, cols = open ? P : P.slice(-12);
    const AR = T.flat, locs = new Set(AR.map(x => x.l.a)), hasIt = new Set(AR.map(x => x.l.m1)).size > 1, two = new Set(AR.map(x => x.l.m2)).size > 1;
    const onlyLoc = locs.size > 1 && !hasIt && !two, grp = locs.size > 1 && (hasIt || two);
    const head = onlyLoc || (!hasIt && !two) ? 'Location' : [hasIt ? d.dims[0] || 'Breakdown' : '', two ? d.dims[1] || 'Breakdown' : ''].filter(Boolean).join(' · ');
    const pj = k => R.some(x => (x.m.get(k) || [])[3] === 'p');
    const th = (k, i) => {
      const y = k.slice(0, 4), first = i === 0 || cols[i - 1].slice(0, 4) !== y;
      const top = /-Q/.test(k) ? k.slice(5) : k.length >= 7 && this.f === 'M' ? MON[+k.slice(5, 7) - 1] : k.length >= 7 ? plabel(k) : y;
      const sub = /-Q|^\d{4}-\d{2}$/.test(k) ? `<br><small class="u">${y}</small>` : '';
      return `<th class="n${pj(k) ? ' pj' : ''}"${first ? ` data-y="${y}"` : ''}>${top}${sub}</th>`;
    };
    let cur = null;
    const tx = this.tx || new Map(), tree = T.deep > 0;
    const nm = x => { const l = x.l, part2 = x.parent && x.parent.l.m1 === l.m1 && x.parent.l.a === l.a;   // a part of the second breakdown's total
      return onlyLoc || (!hasIt && !two) ? d.places[l.a] || d.name
        : part2 ? d.m2[l.m2][0] : [hasIt ? d.m1[l.m1][0] : '', two ? d.m2[l.m2][0] : ''].filter(Boolean).join(' · '); };
    const body = R.map(x => {
      const l = x.l;
      let g = '';
      if (grp && l.a !== cur) {           // a location's rows, under its name: they fold up with it
        cur = l.a;
        const gk = 'g' + l.a, gopen = !tx.has(gk) || tx.get(gk);
        g = `<tr class="gh"><td class="s" colspan="${cols.length + 1}"><button type="button" class="tx" data-tx="${gk}" aria-expanded="${gopen}">${esc(d.places[l.a] || 'No location')}</button></td></tr>`;
      }
      if (grp && tx.get('g' + l.a) === false) return g;
      const name = nm(x), pad = (grp ? 22 : 12) + x.depth * 16 + (tree ? 22 : 0);
      const tog = (x.kids.length ? `<button type="button" class="tx" data-tx="${esc(x.key)}" aria-expanded="${x.open}" title="${x.open ? 'Hide' : 'Show'} the ${x.kids.length} line${x.kids.length > 1 ? 's' : ''} under it">${esc(titleCase(name))}</button>` : esc(titleCase(name))) +
        (x.parent ? `<button type="button" class="tup" data-up="${esc(x.parent.key)}" title="Drill up: fold into ${esc(titleCase(nm(x.parent)))}" aria-label="Drill up to ${esc(titleCase(nm(x.parent)))}"></button>` : '');
      return g + `<tr${tree && x.depth === 0 && x.kids.length ? ' class="lv0"' : ''}><td class="s"${pad !== 12 ? ` style="padding-left:${pad}px"` : ''}>${tog}</td>` +
        cols.map(k => { const r = x.m.get(k); return `<td class="n${r && r[3] === 'p' ? ' pj' : ''}">${r && r[2] != null ? fmt(r[2]) : ''}</td>`; }).join('') + '</tr>';
    }).join('');
    const lvBar = tree ? `<span class="tlv" role="group" aria-label="Breakdown level"><button type="button" class="tls" data-ls="-1" title="Drill up: one level fewer"${this.lvl <= 1 && !tx.size ? ' disabled' : ''}>− Up</button>Level ${Array.from({length: maxL}, (z, i) => i + 1).map(k =>
      `<button type="button" data-lv="${k}" aria-pressed="${!tx.size && this.lvl === k}" title="${k === 1 ? 'Top lines only' : k === maxL ? 'Every line' : `${k} levels`}">${k === maxL && maxL > 2 ? 'All' : k}</button>`).join('')}<button type="button" class="tls" data-ls="1" title="Drill down: one level more"${this.lvl >= maxL && !tx.size ? ' disabled' : ''}>Down +</button></span>` +
      `<span class="tln u">${R.length.toLocaleString('en-US')} of ${T.n.toLocaleString('en-US')} lines</span>` : '';
    const ys = [...new Set(P.map(k => k.slice(0, 4)))].reverse();
    const bar = open ? `<div class="gbar"><span><b>All ${what}</b> · ${esc(plabel(P[0]))} – ${esc(plabel(P[P.length - 1]))} · ${P.length.toLocaleString('en-US')} ${what}</span>
<span class="gnav"><button type="button" data-gs="-12" aria-label="Earlier">‹ Earlier</button><button type="button" data-gs="12" aria-label="Later">Later ›</button>
<label class="gj">Jump to<select class="gjump" aria-label="Jump to year">${ys.map(y => `<option>${y}</option>`).join('')}</select></label></span></div>` : '';
    const anyPj = cols.some(pj);
    box.innerHTML = `<div class="gt"><h4>${open || P.length <= 12 ? 'All ' + what : 'Latest 12 ' + what}</h4><span class="u">${esc(this.shown() || '')}</span>` +
      lvBar + (P.length > 12 ? `<button type="button" class="gx" data-gx aria-expanded="${open}">${open ? 'Collapse ▴' : 'Expand ▾'}</button>` : '') + '</div>' +
      bar + `<div class="dtw${open ? ' wide' : ''}"><table class="dt"><thead><tr><th class="s">${esc(head)}</th>${cols.map(th).join('')}</tr></thead><tbody>${body}</tbody></table></div>` +
      (anyPj ? '<p class="pjnote">Shaded figures are projections.</p>' : '');
    const w = box.querySelector('.dtw');
    if (w) w.scrollLeft = this.keepX != null ? this.keepX : w.scrollWidth;
    this.keepX = null;
  }
  shownCols() {                           // the table's periods: the latest 12, or every one in the range once expanded
    const R = (this.vis || this.all).map(l => ({l, rows: this.rows(l)})).filter(x => x.rows.length);
    const P = [...new Set(R.flatMap(x => x.rows.map(r => r[1])))].sort((a, b) => ptime(a) - ptime(b));
    return {R, P, cols: this.open && P.length > 12 ? P : P.slice(-12)};
  }
  csv() {                                 // what the table shows: its lines and periods, in the unit picked
    const q = s => /[",\n]/.test(s) ? `"${String(s).replace(/"/g, '""')}"` : s, d = this.d;
    const out = [['series', 'period', 'location', d.dims[0] || 'breakdown', d.dims[1] || 'breakdown 2', 'value', 'unit', 'status'].map(q).join(',')];
    const {R, P, cols} = this.shownCols(), keep = new Set(this.csvAll ? P : cols);   // csvAll (Query page): the whole period picked
    for (const {l, rows} of R) for (const r of rows) {
      if (!keep.has(r[1])) continue;
      out.push([d.id, r[1], q(d.places[l.a] || ''), q(d.m1.length > 1 ? d.m1[l.m1][0] : ''), q(d.m2.length > 1 ? d.m2[l.m2][0] : ''),
        r[2] == null ? '' : +r[2].toFixed(6), q(this.shown() || ''), r[3] === 'p' ? 'projection' : 'published'].join(','));
    }
    download(out.join('\n') + '\n', `${d.id}-${FREQ[this.f] || this.f}.csv`.toLowerCase());
  }
}

// The markup of the series view (the same as series_shell() in scripts/build_pages.py), for the panel's Expand
function shell(o) {
  return `<div class="crumbs">${o.crumbs}</div>
<div class="sxhead"><div><${o.tag || 'h2'} class="sxh">${esc(o.name)}</${o.tag || 'h2'}><p class="srcl">Source: ${esc(o.src || '')}</p><p class="sxmeta" id="sxmeta">${esc(o.meta || '')}</p>${o.id ? `<p class="srep"><a href="/errors/#report" data-report="${esc(o.id)}" data-name="${esc(o.name)}">Report an error</a></p>` : ''}</div>
<div class="sxtools">${o.extra || ''}<button type="button" data-act="csv">Download CSV</button>
<div class="seg" id="sxview"><button type="button" data-v="table" aria-pressed="true">Table</button><button type="button" data-v="chart" aria-pressed="false">Chart</button></div></div></div>
<div class="viz-ctl ftr sxf" id="ctl"></div>
<p class="chnote" id="chnote" hidden></p>
<div class="sxchart" hidden><div class="legend" id="lines"></div><div class="viz" id="${o.vid || 'viz'}" role="img" aria-label="Chart of ${esc(o.name)}; the values are in the table view">${o.loading ? '<div class="msg">Loading…</div>' : ''}</div></div>
<div class="sxtable"><div id="vtable"></div></div>
<p class="sxnote" role="status"></p>`;
}

// In the prototype (an artifact on claude.ai) the frame cannot start a download: the file goes through the platform's
// downloads capability, which asks the viewer to confirm. Elsewhere, a link to the file is clicked.
let saver = null;
function saveVia(text, name) {
  if (!saver) saver = window.claude.use('downloads');
  saver.then(dl => { if (!dl) throw {code: 'unavailable'}; return dl.save({filename: name, data: text}); })
    .then(() => toast(`${name} saved.`), e => {
      const c = e && e.code;
      if (c === 'declined') return;
      toast(c === 'rate_limited' ? 'A download is already waiting for your answer.' : 'Downloads are not available in this view. Open the prototype in claude.ai in a browser to save the file.');
    });
}
function toast(msg) {
  let t = document.getElementById('dlnote');
  if (!t) { t = document.createElement('div'); t.id = 'dlnote'; t.className = 'dlnote'; t.setAttribute('role', 'status'); document.body.appendChild(t); }
  t.textContent = msg; t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, 4000);
}
function download(text, name, type) {
  if (window.PROTO && window.claude && window.claude.use) { saveVia(text, name); return; }
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([text], {type: type || 'text/csv'}));
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

// shared with browse.js, places.js and query.js
const pctUnit = u => /%/.test(u || '') || /\bper ?cent/i.test(u || '');
function change(cur, prev, unit) {        // -> [text, css class]: as change() in scripts/build_pages.py
  if (cur == null || prev == null) return ['', ''];
  let d, txt;
  if (pctUnit(unit)) { d = cur - prev; txt = `${fmt(Math.abs(d))} pts`; }
  else {
    if (prev === 0 || (prev < 0) !== (cur < 0)) return ['', ''];
    d = (cur - prev) / Math.abs(prev) * 100;     // the arrow follows the value: −1,260 to −1,036 is up
    txt = `${Math.abs(d) < 1000 ? fmt(Math.abs(d)) : 'over 999'}%`;
  }
  return [`${d > 0 ? '▲' : d < 0 ? '▼' : '■'} ${txt}`, d > 0 ? 'up' : d < 0 ? 'down' : ''];
}
function valueHtml(v, unit) {             // as value_html() in scripts/build_pages.py
  if (!unit) return fmt(v);
  return unit.trim() === '%' ? `${fmt(v)}%` : `${fmt(v)}<small>${esc(unit)}</small>`;
}
const base = () => (window.SMV_BASE != null ? window.SMV_BASE : '/');
const cache = new Map();
function loadSeries(id) {                 // /series/<ID>/data.json, fetched once
  if (!cache.has(id)) cache.set(id, fetch(`${base()}series/${id}/data.json`).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }));
  return cache.get(id);
}
window.SMV = {Viz, Chart, shell, change, valueHtml, dress, closeDD, titleCase, fmt, plabel, ptime, esc, short, niceTicks, indexRows, loadSeries,
  download, pctUnit, FREQ, PERIOD, COLORS, MON, base};

// a link that names a place (from the Atolls & Islands page): #p=R.%20Alifushi&f=A&m1=0&m2=0 opens the series on it
function fromHash(d) {
  const h = new URLSearchParams(location.hash.slice(1)), a = d.places.indexOf(h.get('p') || '');
  if (a < 0) return null;
  const f = d.periods.some(p => p[1] === h.get('f')) ? h.get('f') : d.default.f;
  const pick = (k, n) => { const v = h.get(k); return v != null && v !== '' && +v >= 0 && +v < n ? +v : null; };
  return {f, a, m1: pick('m1', d.m1.length), m2: pick('m2', d.m2.length)};
}
document.addEventListener('DOMContentLoaded', () => {
  const nav = document.querySelector('.snav'), on = nav && nav.querySelector('.on');   // show the current series in the list
  if (on && nav.scrollHeight > nav.clientHeight) nav.scrollTop = on.offsetTop - nav.clientHeight / 3;
  for (const box of document.querySelectorAll('.viz[data-src]')) {
    fetch(box.dataset.src)
      .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(d => new Viz(box, d, fromHash(d)))
      .catch(() => { box.innerHTML = '<div class="msg">The chart could not be loaded. The values are in the table below.</div>'; });
  }
});
})();

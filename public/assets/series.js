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
const PERIOD = {A: 1, F: 1, Q: 0.25, M: 1 / 12, D: 1 / 365};     // length of a period in years
const COLORS = ['var(--c1)', 'var(--c2)', 'var(--c3)', 'var(--c4)', 'var(--c5)', 'var(--c6)', 'var(--c7)', 'var(--c8)'];
const MAX_LINES = 5;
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
    const on = [...select.options].filter(o => multi.checked.has(+o.value));
    if (!on.length && multi.empty) return multi.empty;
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
    if (r.bottom + 330 > innerHeight && r.top > 330) pop.classList.add('up');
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

function xTicks(t0, t1, iw) {             // x-axis ticks: years, or months and quarters when zoomed in
  const room = Math.max(2, Math.floor(iw / 72));
  const step = [1 / 12, 0.25, 0.5, 1, 2, 5, 10, 20, 25, 50, 100].find(s => (t1 - t0) / s <= room) || 100;
  const out = [];
  for (let k = Math.ceil(t0 / step - 1e-9); k * step <= t1 + 1e-9; k++) {
    const t = +(k * step).toFixed(6), y = Math.floor(t + 1e-9), m = Math.round((t - y) * 12);
    out.push([t, step >= 1 || m === 0 ? String(y) : `${MON[m]} '${String(y).slice(2)}`]);
  }
  return out;
}

// A line chart: lines [{label, color, rows: [[time, period code, value, flag]]}], oldest first. Unless compact it
// zooms (wheel, pinch, + and − buttons), pans (drag) and has an overview strip whose window can be dragged.
class Chart {
  constructor(box, opts = {}) {
    this.box = box; this.compact = !!opts.compact; this.unit = opts.unit || '';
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
    box.addEventListener('keydown', e => this.key(e));
    box.addEventListener('blur', () => this.unhover());
  }
  set(lines, per, unit) {
    if (per !== this.per) this.win = null;
    this.lines = lines; this.per = per || 1;
    if (unit != null) this.unit = unit;
    const ts = lines.flatMap(l => l.rows.filter(r => r[2] != null && isFinite(r[0])).map(r => r[0]));
    this.full = ts.length ? [Math.min(...ts) - this.per / 2, Math.max(...ts) + this.per / 2] : null;
    this.clamp();
    this.draw();
  }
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
    const r = this.box.getBoundingClientRect(), p = this.pad || {l: 50, r: 18};
    return Math.min(1, Math.max(0, (clientX - r.left - p.l) / Math.max(1, r.width - p.l - p.r)));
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
      if (!dr.moved) { dr.moved = true; box.setPointerCapture(e.pointerId); box.classList.add('dragging'); this.unhover(); }
      const [a, b] = dr.win, iw = this.iw || 1;
      this.win = [a - (e.clientX - dr.x) / iw * (b - a), b - (e.clientX - dr.x) / iw * (b - a)];
      this.clamp(); this.draw();
    });
    const up = e => { pts.delete(e.pointerId); if (pts.size < 2) this.pinch = null; if (!pts.size) { this.drag = null; box.classList.remove('dragging'); } };
    box.addEventListener('pointerup', up);
    box.addEventListener('pointercancel', up);
    let od = null;                        // dragging the overview window
    ov.addEventListener('pointerdown', e => {
      if (!this.full || !this.ovX) return;
      const r = ov.getBoundingClientRect(), x = e.clientX - r.left, [a, b] = this.view();
      if (x < this.ovX(a) || x > this.ovX(b)) {        // a click outside the window centres it there
        const t = this.ovT(x), w = b - a;
        this.win = [t - w / 2, t + w / 2]; this.clamp(); this.draw();
      }
      od = {x: e.clientX, win: this.view().slice()};
      ov.setPointerCapture(e.pointerId);
    });
    ov.addEventListener('pointermove', e => {
      if (!od) return;
      const [a, b] = od.win, dt = this.ovT(e.clientX - ov.getBoundingClientRect().left) - this.ovT(od.x - ov.getBoundingClientRect().left);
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
    const vals = vis.map(r => r[2]);
    let lo = Math.min(...vals);
    const hi = Math.max(...vals);
    if (lo > 0 && lo < hi * 0.35) lo = 0;                // start at zero when it costs little
    const ticks = niceTicks(lo, hi, this.compact || narrow ? 4 : 6);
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
    for (const [t, lab] of xTicks(a, b, iw)) {
      el('line', {x1: X(t), x2: X(t), y1: pad.t + ih, y2: pad.t + ih + 4}, g);
      el('text', {x: X(t), y: H - 6, 'text-anchor': 'middle'}, ax).textContent = lab;
    }
    const cid = 'clip' + Math.random().toString(36).slice(2, 8);
    el('rect', {x: pad.l - 6, y: 0, width: iw + 12, height: H, fill: 'none'}, el('clipPath', {id: cid}, el('defs', {}, svg)));
    const plot = el('g', {'clip-path': `url(#${cid})`}, svg);
    // one 2px line per selection; projections dashed; a gap of more than two periods breaks a sub-annual line
    const per = this.per;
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
    const x = e.clientX - this.box.getBoundingClientRect().left;
    let best = 0, bd = Infinity;
    this.xs.forEach((t, i) => { const dd = Math.abs(this.X(t) - x); if (dd < bd) { bd = dd; best = i; } });
    this.mark(best, e);
  }
  mark(i, e) {                            // crosshair, dots and tooltip at the i-th period
    this.hi = i;
    const t = this.xs[i], hl = this.hl;
    hl.innerHTML = '';
    el('line', {x1: this.X(t), x2: this.X(t), y1: this.pad.t, y2: this.pad.t + this.ih, class: 'xh'}, hl);
    let code = '';
    const many = this.lines.length > 1;
    const items = this.data.map((rows, j) => {
      const r = rows.find(x => x[0] === t), L = this.lines[j];
      if (!r) return '';
      code = r[1];
      el('circle', {cx: this.X(t), cy: this.Y(r[2]), r: 5, fill: L.color, class: 'dot'}, hl);
      const lab = many ? `<i style="display:inline-block;width:10px;height:3px;background:${L.color};margin-right:6px;vertical-align:middle"></i>${esc(L.label)}: ` : '';
      return `<div>${lab}<b>${fmt(r[2])}</b>${L.unit && many ? ' ' + esc(L.unit) : ''}${r[3] === 'p' ? ' (projection)' : ''}</div>`;
    }).join('');
    if (!this.tip) return;
    this.tip.innerHTML = `<div style="opacity:.8">${esc(plabel(code))}</div>${items}<div style="opacity:.7;font-size:12px">${esc(this.unit)}</div>`;
    this.tip.style.opacity = 1;
    const br = this.box.getBoundingClientRect();
    const cx = e ? e.clientX : br.left + this.X(t), cy = e ? e.clientY : br.top + this.pad.t + 40;
    this.tip.style.left = Math.max(8, Math.min(cx + 14, innerWidth - this.tip.offsetWidth - 8)) + 'px';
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
  return (d._index = index);
}

// The series chart with its controls (#ctl), line chips (#lines) and table (#vtable), found inside root.
class Viz {
  constructor(box, d, init, root) {
    this.box = box; this.d = d; this.root = root || document;
    this.compact = !!box.dataset.compact;
    this.index = indexRows(d);
    const df = init || d.default;
    this.f = df.f;
    this.lines = [{a: df.a, m1: df.m1, m2: df.m2}];
    this.active = 0;
    this.many = d.places.length > 1 || d.m1.length > 1 || d.m2.length > 1;
    this.chart = new Chart(box, {compact: this.compact, unit: d.unit});
    if (!this.compact) this.controls();
    this.update();
  }
  $(id) { return this.root.querySelector('#' + id); }
  series(line) { return this.index.get(`${this.f}|${line.a}|${line.m1}|${line.m2}`) || []; }
  firstKey(prefix) {                      // the first view with values whose key starts with prefix
    for (const k of this.index.keys()) if (k.startsWith(prefix)) return k.split('|');
    return null;
  }
  available(dim) {                        // options with values at this frequency, given the active line's other picks
    const L = this.lines[this.active], out = new Set();
    for (const k of this.index.keys()) {
      const [f, a, m1, m2] = k.split('|');
      if (f !== this.f) continue;
      if (dim === 'a') out.add(+a);
      if (dim === 'm1' && +a === L.a) out.add(+m1);
      if (dim === 'm2' && +a === L.a && +m1 === L.m1) out.add(+m2);
    }
    return out;
  }
  label(line) {
    const d = this.d, parts = [];
    if (d.places.length > 1) parts.push(d.places[line.a] || 'No location');
    if (d.m1.length > 1) parts.push(d.m1[line.m1][0]);
    if (d.m2.length > 1) parts.push(d.m2[line.m2][0]);
    return titleCase(parts.join(' · ') || d.name);
  }
  controls() {
    const ctl = this.$('ctl'), d = this.d;
    if (!ctl) { this.renderControls = () => {}; return; }
    const freqs = [...new Set(d.periods.map(p => p[1]))];
    const sel = (key, label, opts) => opts.length < 2 ? '' :
      `<label>${esc(label)}<select data-k="${key}">${opts.map(([v, t, off]) =>
        `<option value="${esc(v)}"${off ? ' disabled' : ''}>${esc(t)}</option>`).join('')}</select></label>`;
    const indent = (name, lvl) => '  '.repeat(Math.min(lvl, 6)) + name;
    this.renderControls = () => {
      const L = this.lines[this.active];
      const okA = this.available('a'), ok1 = this.available('m1'), ok2 = this.available('m2');
      ctl.innerHTML =
        sel('f', 'Frequency', freqs.map(f => [f, FREQ[f] || f])) +
        sel('a', 'Location', d.places.map((p, i) => [i, p || 'No location', !okA.has(i)])) +
        sel('m1', d.dims[0] || 'Breakdown', d.m1.map((m, i) => [i, indent(m[0], m[1]), !ok1.has(i)])) +
        sel('m2', d.dims[1] || 'Breakdown', d.m2.map((m, i) => [i, indent(m[0], m[1]), !ok2.has(i)])) +
        `<div class="tools"><button type="button" data-act="csv">Download this view (CSV)</button></div>`;
      for (const s of ctl.querySelectorAll('select')) s.value = s.dataset.k === 'f' ? this.f : L[s.dataset.k];
      closeDD();
      for (const s of ctl.querySelectorAll('select')) {
        const k = s.dataset.k;
        dress(s, k === 'f' || !this.many ? null : {
          checked: new Set(this.lines.map(l => l[k])),
          toggle: (v, on) => this.toggleValue(k, v, on),
          all: () => { for (const o of s.options) if (!o.disabled) this.toggleValue(k, +o.value, true, true); this.update(); },
          clear: () => { this.lines = [this.lines[0]]; this.active = 0; this.update(); },
        });
      }
      const box = this.$('lines');
      if (box) box.innerHTML = !this.many ? '' : this.lines.map((l, i) =>
        `<span${i === this.active ? ' style="border-color:var(--ink)"' : ''}><i style="background:${COLORS[i]}"></i>` +
        `<button type="button" data-pick="${i}" style="width:auto;border-radius:6px;padding:0 4px;font-weight:${i === this.active ? 600 : 400}" ` +
        `aria-pressed="${i === this.active}" title="Select this line, then change it with the menus">${esc(this.label(l))}</button>` +
        (this.lines.length > 1 ? `<button type="button" data-del="${i}" aria-label="Remove ${esc(this.label(l))}">✕</button>` : '') +
        '</span>').join('');
    };
    ctl.addEventListener('change', e => {
      const k = e.target.dataset.k;
      if (!k) return;
      if (k === 'f') {
        this.f = e.target.value;
        for (const l of this.lines) if (!this.series(l).length) {
          const x = this.firstKey(`${this.f}|${l.a}|${l.m1}|`) || this.firstKey(`${this.f}|${l.a}|`) || this.firstKey(`${this.f}|`);
          if (x) [l.a, l.m1, l.m2] = x.slice(1).map(Number);
        }
      } else {
        const L = this.lines[this.active];
        L[k] = +e.target.value;
        if (!this.series(L).length) {     // the combination has no values: keep the choice, change the others
          const x = k === 'm2' ? this.firstKey(`${this.f}|`) :
            k === 'm1' ? this.firstKey(`${this.f}|${L.a}|${L.m1}|`) :
            this.firstKey(`${this.f}|${L.a}|${L.m1}|`) || this.firstKey(`${this.f}|${L.a}|`);
          if (x) [L.a, L.m1, L.m2] = x.slice(1).map(Number);
        }
      }
      this.update();
    });
    ctl.addEventListener('click', e => {
      const b = e.target.closest('button[data-act]');
      if (b && b.dataset.act === 'csv') this.csv();
    });
    this.$('lines')?.addEventListener('click', e => {
      const p = e.target.closest('button[data-pick]'), x = e.target.closest('button[data-del]');
      if (p) { this.active = +p.dataset.pick; this.renderControls(); }
      if (x) { this.lines.splice(+x.dataset.del, 1); this.active = Math.min(this.active, this.lines.length - 1); this.update(); }
    });
  }
  toggleValue(k, v, on, quiet) {           // tick or untick a place or item in a multi-select list: one chart line each
    if (on) {
      if (this.lines.some(l => l[k] === v) || this.lines.length >= MAX_LINES) { if (!quiet) this.update(); return; }
      const L = {...this.lines[this.active], [k]: v};
      if (!this.series(L).length) {
        const x = k === 'a' ? this.firstKey(`${this.f}|${v}|${L.m1}|`) || this.firstKey(`${this.f}|${v}|`) :
          k === 'm1' ? this.firstKey(`${this.f}|${L.a}|${v}|`) : null;
        if (x) [L.a, L.m1, L.m2] = x.slice(1).map(Number);
      }
      this.lines.push(L);
      this.active = this.lines.length - 1;
    } else {
      const keep = this.lines.filter(l => l[k] !== v);
      if (keep.length) { this.lines = keep; this.active = Math.min(this.active, keep.length - 1); }
    }
    if (!quiet) this.update();
  }
  update() {
    if (this.renderControls) this.renderControls();
    this.chart.set(this.lines.map((l, i) => ({label: this.label(l), color: COLORS[i], rows: this.series(l)})), PERIOD[this.f] || 1, this.d.unit);
    if (!this.compact) this.table();
  }
  table() {                               // the table view of exactly what the chart shows
    const box = this.$('vtable');
    if (!box) return;
    const cols = this.lines.map(l => new Map(this.series(l).map(r => [r[1], r])));
    const periods = [...new Set(this.lines.flatMap(l => this.series(l).map(r => r[1])))].sort((a, b) => ptime(b) - ptime(a));
    const u = this.d.unit ? ` (${esc(this.d.unit)})` : '';
    box.innerHTML = `<table><thead><tr><th>Period</th>${this.lines.map(l => `<th class="n">${esc(this.label(l))}${u}</th>`).join('')}</tr></thead><tbody>` +
      periods.map(p => `<tr><td>${esc(plabel(p))}</td>${cols.map(c => {
        const r = c.get(p);
        return `<td class="n${r && r[3] === 'p' ? ' pj' : ''}">${r ? fmt(r[2]) + (r[3] === 'p' ? ' <small>(projection)</small>' : '') : '–'}</td>`;
      }).join('')}</tr>`).join('') + '</tbody></table>';
    const note = this.$('vnote');
    if (note) note.textContent = `${FREQ[this.f] || this.f} values${this.many ? ' of the lines in the chart' : ''}, newest first.`;
  }
  csv() {
    const q = s => /[",\n]/.test(s) ? `"${String(s).replace(/"/g, '""')}"` : s;
    const out = ['series,period,line,value,unit,status'];
    for (const l of this.lines) for (const r of this.series(l)) {
      out.push([this.d.id, r[1], q(this.label(l)), r[2], q(this.d.unit), r[3] === 'p' ? 'projection' : 'published'].join(','));
    }
    download(out.join('\n') + '\n', `${this.d.id}-${FREQ[this.f] || this.f}.csv`.toLowerCase());
  }
}

function download(text, name, type) {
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
    d = (cur / prev - 1) * 100; txt = `${Math.abs(d) < 1000 ? fmt(Math.abs(d)) : 'over 999'}%`;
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
const QKEY = 'query';
const query = {                           // the series picked for the query tool, kept in this browser only
  get() { try { return JSON.parse(localStorage.getItem(QKEY)) || []; } catch (e) { return []; } },
  set(v) { try { localStorage.setItem(QKEY, JSON.stringify(v.slice(0, 8))); } catch (e) {} },
  add(item) {
    const q = this.get();
    if (q.some(x => x.id === item.id && x.a === item.a && x.m1 === item.m1 && x.m2 === item.m2)) return 'have';
    if (q.length && q[0].f !== item.f) return 'freq';
    if (q.length >= 8) return 'full';
    q.push(item); this.set(q); return 'ok';
  },
};
window.SMV = {Viz, Chart, change, valueHtml, dress, closeDD, titleCase, fmt, plabel, ptime, esc, short, niceTicks, indexRows, loadSeries,
  download, query, FREQ, PERIOD, COLORS, MON, base};

document.addEventListener('DOMContentLoaded', () => {
  const nav = document.querySelector('.snav'), on = nav && nav.querySelector('.on');   // show the current series in the list
  if (on && nav.scrollHeight > nav.clientHeight) nav.scrollTop = on.offsetTop - nav.clientHeight / 3;
  for (const box of document.querySelectorAll('.viz[data-src]')) {
    fetch(box.dataset.src)
      .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(d => new Viz(box, d))
      .catch(() => { box.innerHTML = '<div class="msg">The chart could not be loaded. The values are in the table below.</div>'; });
  }
});
})();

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
const COLORS = ['var(--c1)', 'var(--c2)', 'var(--c3)', 'var(--c4)', 'var(--c5)'];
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
    pop.innerHTML = (multi ? `<div class="dd-h"><button type="button" data-all>Select all</button><span>Up to ${MAX_LINES} lines</span>` +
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

class Viz {
  constructor(box, d) {
    this.box = box; this.d = d;
    this.compact = !!box.dataset.compact;
    this.index = new Map();               // "f|a|m1|m2" -> [[time, period code, value, flag]], oldest first
    for (const r of d.rows) {
      const [code, f] = d.periods[r[0]];
      const k = `${f}|${r[1]}|${r[2]}|${r[3]}`;
      if (!this.index.has(k)) this.index.set(k, []);
      this.index.get(k).push([ptime(code), code, r[4], r[5] || '']);
    }
    for (const v of this.index.values()) v.sort((a, b) => a[0] - b[0]);
    const df = d.default;
    this.f = df.f;
    this.lines = [{a: df.a, m1: df.m1, m2: df.m2}];
    this.active = 0;
    this.many = d.places.length > 1 || d.m1.length > 1 || d.m2.length > 1;
    this.svg = el('svg', {'aria-hidden': 'true'});
    box.innerHTML = '';
    box.appendChild(this.svg);
    this.msg = document.createElement('div');
    this.msg.className = 'msg';
    box.appendChild(this.msg);
    box.tabIndex = 0;
    this.tip = document.getElementById('tip');
    if (!this.compact) { this.controls(); this.table(); }
    new ResizeObserver(() => this.draw()).observe(box);
    box.addEventListener('pointermove', e => this.hover(e));
    box.addEventListener('pointerleave', () => this.unhover());
    box.addEventListener('keydown', e => this.key(e));
    box.addEventListener('blur', () => this.unhover());
  }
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
    if (d.places.length > 1) parts.push(d.places[line.a] || 'No place');
    if (d.m1.length > 1) parts.push(d.m1[line.m1][0]);
    if (d.m2.length > 1) parts.push(d.m2[line.m2][0]);
    return titleCase(parts.join(' · ') || d.name);
  }
  controls() {
    const ctl = document.getElementById('ctl'), d = this.d;
    const freqs = [...new Set(d.periods.map(p => p[1]))];
    const sel = (key, label, opts) => opts.length < 2 ? '' :
      `<label>${esc(label)}<select data-k="${key}">${opts.map(([v, t, off]) =>
        `<option value="${esc(v)}"${off ? ' disabled' : ''}>${esc(t)}</option>`).join('')}</select></label>`;
    const indent = (name, lvl) => '  '.repeat(Math.min(lvl, 6)) + name;
    this.renderControls = () => {
      const L = this.lines[this.active];
      const okA = this.available('a'), ok1 = this.available('m1'), ok2 = this.available('m2');
      ctl.innerHTML =
        sel('f', 'Frequency', freqs.map(f => [f, FREQ[f] || f])) +
        sel('a', 'Place', d.places.map((p, i) => [i, p || 'No place', !okA.has(i)])) +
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
      const box = document.getElementById('lines');
      box.innerHTML = !this.many ? '' : this.lines.map((l, i) =>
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
      if (!b) return;
      if (b.dataset.act === 'add' && this.lines.length < MAX_LINES) {
        this.lines.push({...this.lines[this.active]});
        this.active = this.lines.length - 1;
        this.update();
        ctl.querySelector('.dd:not([data-k=f]) .dd-btn')?.focus();
      }
      if (b.dataset.act === 'csv') this.csv();
    });
    document.getElementById('lines').addEventListener('click', e => {
      const p = e.target.closest('button[data-pick]'), x = e.target.closest('button[data-del]');
      if (p) { this.active = +p.dataset.pick; this.renderControls(); }
      if (x) { this.lines.splice(+x.dataset.del, 1); this.active = Math.min(this.active, this.lines.length - 1); this.update(); }
    });
    this.renderControls();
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
    this.renderControls();
    this.draw();
    this.table();
  }
  table() {                               // the table view of exactly what the chart shows
    const box = document.getElementById('vtable');
    if (!box) return;
    const cols = this.lines.map(l => new Map(this.series(l).map(r => [r[1], r])));
    const periods = [...new Set(this.lines.flatMap(l => this.series(l).map(r => r[1])))].sort((a, b) => ptime(b) - ptime(a));
    const u = this.d.unit ? ` (${esc(this.d.unit)})` : '';
    box.innerHTML = `<table><thead><tr><th>Period</th>${this.lines.map(l => `<th class="n">${esc(this.label(l))}${u}</th>`).join('')}</tr></thead><tbody>` +
      periods.map(p => `<tr><td>${esc(plabel(p))}</td>${cols.map(c => {
        const r = c.get(p);
        return `<td class="n">${r ? fmt(r[2]) + (r[3] === 'p' ? ' <small>(projection)</small>' : '') : '–'}</td>`;
      }).join('')}</tr>`).join('') + '</tbody></table>';
    const note = document.getElementById('vnote');
    if (note) note.textContent = `${FREQ[this.f] || this.f} values${this.many ? ' of the lines in the chart' : ''}, newest first.`;
  }
  csv() {
    const q = s => /[",\n]/.test(s) ? `"${String(s).replace(/"/g, '""')}"` : s;
    const out = ['series,period,line,value,unit,status'];
    for (const l of this.lines) for (const r of this.series(l)) {
      out.push([this.d.id, r[1], q(this.label(l)), r[2], q(this.d.unit), r[3] === 'p' ? 'projection' : 'published'].join(','));
    }
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([out.join('\n') + '\n'], {type: 'text/csv'}));
    a.download = `${this.d.id}-${FREQ[this.f] || this.f}.csv`.toLowerCase();
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  draw() {
    const W = this.box.clientWidth, H = this.box.clientHeight, svg = this.svg;
    svg.innerHTML = '';
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    const data = this.lines.map(l => this.series(l).filter(r => r[2] != null && isFinite(r[0])));
    const all = data.flat();
    this.msg.textContent = all.length ? '' : 'No values for this choice. Try another place or breakdown.';
    this.xs = null;
    if (!all.length || !W) return;
    const narrow = W < 480;
    const vals = all.map(r => r[2]);
    let lo = Math.min(...vals);
    const hi = Math.max(...vals);
    if (lo > 0 && lo < hi * 0.35) lo = 0;                // start at zero when it costs little
    const ticks = niceTicks(lo, hi, this.compact || narrow ? 4 : 6);
    const y0 = ticks[0], y1 = ticks[ticks.length - 1];
    const pad = {l: Math.max(...ticks.map(t => short(t).length)) * 7 + 12, r: narrow ? 10 : 18, t: 10, b: 26};
    const iw = W - pad.l - pad.r, ih = H - pad.t - pad.b;
    const per = PERIOD[this.f] || 1;
    const ts = all.map(r => r[0]);
    const t0 = Math.min(...ts) - per / 2, t1 = Math.max(...ts) + per / 2;
    const X = t => pad.l + (t - t0) / (t1 - t0) * iw, Y = v => pad.t + ih - (v - y0) / (y1 - y0) * ih;
    Object.assign(this, {X, Y, pad, ih});
    const g = el('g', {class: 'grid'}, svg), ax = el('g', {class: 'ax'}, svg);
    for (const t of ticks) {
      el('line', {x1: pad.l, x2: W - pad.r, y1: Y(t), y2: Y(t), 'stroke-width': t === 0 ? 1.5 : 1}, g);
      el('text', {x: pad.l - 8, y: Y(t) + 4, 'text-anchor': 'end'}, ax).textContent = short(t);
    }
    const yStep = [1, 2, 5, 10, 20, 25, 50, 100].find(s => (t1 - t0) / s <= Math.max(2, Math.floor(iw / 64))) || 100;
    for (let y = Math.ceil(t0 / yStep) * yStep; y <= t1; y += yStep) {
      el('line', {x1: X(y), x2: X(y), y1: pad.t + ih, y2: pad.t + ih + 4}, g);
      el('text', {x: X(y), y: H - 6, 'text-anchor': 'middle'}, ax).textContent = y;
    }
    // one 2px line per selection; projections dashed; a gap of more than two periods breaks a sub-annual line
    data.forEach((rows, i) => {
      const color = COLORS[i];
      const path = (pts, dash) => {
        if (!pts.length) return;
        let dstr = '';
        pts.forEach((r, j) => {
          const join = j && (per >= 1 || r[0] - pts[j - 1][0] <= per * 2.5);
          dstr += (join ? 'L' : 'M') + X(r[0]).toFixed(1) + ',' + Y(r[2]).toFixed(1);
        });
        el('path', {d: dstr, class: 'ln', stroke: color, 'stroke-dasharray': dash ? '5 4' : 'none'}, svg);
      };
      const pub = rows.filter(r => r[3] !== 'p'), proj = rows.filter(r => r[3] === 'p');
      path(pub);
      if (proj.length) path(pub.length ? [pub[pub.length - 1], ...proj] : proj, true);
      if (rows.length <= 40) for (const r of rows) el('circle', {cx: X(r[0]), cy: Y(r[2]), r: 4, fill: color, class: 'dot'}, svg);
    });
    this.xs = [...new Set(ts)].sort((a, b) => a - b);
    this.data = data;
    this.hl = el('g', {}, svg);
  }
  key(e) {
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
    const items = this.data.map((rows, j) => {
      const r = rows.find(x => x[0] === t);
      if (!r) return '';
      code = r[1];
      el('circle', {cx: this.X(t), cy: this.Y(r[2]), r: 5, fill: COLORS[j], class: 'dot'}, hl);
      const lab = this.lines.length > 1 ? `<i style="display:inline-block;width:10px;height:3px;background:${COLORS[j]};margin-right:6px;vertical-align:middle"></i>${esc(this.label(this.lines[j]))}: ` : '';
      return `<div>${lab}<b>${fmt(r[2])}</b>${r[3] === 'p' ? ' (projection)' : ''}</div>`;
    }).join('');
    if (!this.tip) return;
    this.tip.innerHTML = `<div style="opacity:.8">${esc(plabel(code))}</div>${items}<div style="opacity:.7;font-size:12px">${esc(this.d.unit)}</div>`;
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

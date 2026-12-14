// statistics.mv: the Query page. One series at a time: find it, then compare within it. Each breakdown it has
// (locations, items, sexes…) is a row of chips: the values charted, with × to drop one and "+ Add" for more. The
// period (presets or a custom From/To), what to show (the number, its change on a year earlier, or its share of the
// total), the frequency and unit. The chart and the table come from the series view (SMV.Viz in series.js), driven
// through its picks (P, I1, I2), range, mode and both; Download CSV gives what is shown. The view is kept in the
// address (#s=ID&f=…&p=…&i=…&j=…&r=…&show=…), so the address bar shares it.
(() => {
'use strict';
const S = window.SMV;
const $ = id => document.getElementById(id);
if (!S) return;
const {esc, plabel, titleCase, FREQ} = S;
const PROTO = !!window.PROTO;            // the prototype routes its pages by the address hash: it keeps no view there
let root, box, input, sug;
// word stems, so "arrival" finds "Arrivals" and "industries" finds "industry"
const stem = w => w.length <= 3 || /\d/.test(w) ? w : w.replace(/ies$|y$/, '').replace(/(s|x|z|ch|sh)es$/, '$1').replace(/([^su])s$/, '$1');
const words = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').split(/[^a-z0-9]+/).filter(Boolean).map(stem);
const DIMS = [['a', 'P', 0], ['m1', 'I1', 1], ['m2', 'I2', 2]];   // [line key, Viz set, place in a key]
const PRESETS = {
  M: [['1', '1 year'], ['5', '5 years'], ['10', '10 years'], ['all', 'All']],
  Q: [['5', '5 years'], ['10', '10 years'], ['all', 'All']],
  D: [['1', '1 year'], ['5', '5 years'], ['all', 'All']],
  A: [['10', '10 years'], ['20', '20 years'], ['all', 'All']],
};
PRESETS.F = PRESETS.A;
const SHOW = [['lvl', 'Number'], ['yoy', 'Change on a year ago'], ['share', 'Share of total']];
const nOf = k => (k === 'a' ? D.places.length : D[k].length);

let index = [], items = new Map(), cur = null, v = null, D = null, per = 'all', show = 'lvl', hi = -1, ready = null;

// ---- step 1: find a series ----
function load() {
  if (!ready) ready = fetch(`${S.base()}search.json`).then(r => r.json()).then(m => {
    index = m.map(x => ({x, n: words(x.n), h: words([x.n, x.c, x.t, x.k].join(' '))}));
    items = new Map(m.map(x => [x.i, x]));
  });
  return ready;
}
function find(q) {
  const t = words(q);
  if (!t.length) return [];
  const out = [];
  for (const e of index) {
    if (!t.every(w => e.h.some(h => h.startsWith(w)))) continue;
    const inName = t.filter(w => e.n.some(h => h.startsWith(w))).length;
    out.push([inName * 10 + (e.n[0] && e.n[0].startsWith(t[0]) ? 5 : 0) - e.x.n.length / 100, e.x]);
  }
  return out.sort((a, b) => b[0] - a[0]).slice(0, 8).map(r => r[1]);
}
function suggest() {
  const L = find(input.value);
  hi = L.length ? 0 : -1;
  sug.innerHTML = L.length ? L.map((x, i) => `<li role="option" id="qs${i}" data-id="${esc(x.i)}" aria-selected="${i === hi}"><b>${esc(x.n)}</b><small>${esc([x.t, x.f, x.r].filter(Boolean).join(' · '))}</small></li>`).join('')
    : input.value.trim() ? '<li class="qnone">No series matches. Try fewer or other words.</li>' : '';
  sug.hidden = !sug.innerHTML;
  input.setAttribute('aria-expanded', String(!sug.hidden));
  input.setAttribute('aria-activedescendant', hi >= 0 ? 'qs0' : '');
}
function mark(i) {
  const o = [...sug.querySelectorAll('[role=option]')];
  if (!o.length) return;
  hi = (i + o.length) % o.length;
  o.forEach((x, j) => x.setAttribute('aria-selected', String(j === hi)));
  input.setAttribute('aria-activedescendant', 'qs' + hi);
  o[hi].scrollIntoView({block: 'nearest'});
}
const closeSug = () => { if (!sug) return; sug.hidden = true; input.setAttribute('aria-expanded', 'false'); };
document.addEventListener('pointerdown', e => { const q = $('qbox'); if (q && !q.contains(e.target)) closeSug(); });
// browse by theme: a theme, then a series of it, listed by topic
function pk(sel, items, o) {
  const old = sel.nextElementSibling;
  if (old && old.classList.contains('kp')) old.remove();
  sel.innerHTML = '<option value=""></option>' + items.map(x => `<option value="${esc(x.value)}">${esc(x.name)}</option>`).join('');
  sel.value = items.some(x => x.value === sel.dataset.v) ? sel.dataset.v : '';
  window.smvPicker(sel, items, o);
}
function themes() {
  const n = new Map();
  for (const x of items.values()) n.set(x.t, (n.get(x.t) || 0) + 1);
  const th = $('qtheme');
  th.dataset.v = cur && items.get(cur) ? items.get(cur).t : th.value || '';
  pk(th, [...n.keys()].sort().map(t => ({value: t, name: t, hint: `${n.get(t)} series`})), {placeholder: 'Choose a theme', label: 'Theme', search: 'Filter themes'});
  series(th.value);
}
function series(t) {
  const L = [...items.values()].filter(x => x.t === t), sel = $('qser');
  sel.dataset.v = '';
  pk(sel, L.map(x => ({value: x.i, name: x.n, hint: [x.f, x.r].filter(Boolean).join(' · '), group: x.c})),
    {placeholder: t ? `Choose one of ${L.length} series` : 'Choose a theme first', label: 'Series', search: L.length > 8 ? 'Filter series' : ''});
  sel.closest('label').classList.toggle('off', !t);
}
function picked(on) {                     // the chosen series' name in place of the search box
  const x = items.get(cur) || {};
  $('qpn').textContent = D ? D.name : x.n || cur || '';
  $('qpm').innerHTML = esc([x.t, x.c].filter(Boolean).join(' › ')) + (cur ? ` · <a href="/series/${esc(cur)}/">Series page</a>` : '');
  input.hidden = on; $('qpick').hidden = !on; $('qchange').hidden = !on || !cur; $('qpop').hidden = on; $('qbrowse').hidden = on;
  closeSug();
}

// ---- step 2: the series, compared within itself ----
function open(id, st) {
  closeSug();
  $('qlive').textContent = 'Loading the series…';
  return Promise.all([load(), S.loadSeries(id)]).then(([, d]) => {
    cur = id; D = d; show = 'lvl';
    $('qwork').hidden = false;
    const ch = box.closest('.sxchart');   // a fresh chart box (the last series' zoom bar and overview go with the old one)
    ch.innerHTML = '<div class="legend" id="lines"></div>'; box = box.cloneNode(false); box.innerHTML = ''; ch.append(box);
    v = new S.Viz(box, d, null, $('qres'));
    v.view = 'chart'; v.both = true; v.csvAll = true;   // the CSV holds the whole period picked, not only the table's 12
    if (st && st.f && v.freqs().includes(st.f)) { v.f = st.f; v.setRange(true); }
    const df = d.default, K = v.keys();
    for (const [k, set, pos] of DIMS) {
      const n = nOf(k);
      v[set] = new Set();
      if (n <= 1) continue;
      const okv = new Set(K.map(x => x[pos]));
      const want = st && st[k] ? st[k].split(',').map(Number).filter(i => okv.has(i)) : [];
      v[set] = new Set(want.length ? want : [df[k]]);
    }
    fix();
    if (st && st.show && SHOW.some(s => s[0] === st.show)) show = st.show;
    const P = PRESETS[v.f] || PRESETS.A;
    per = d.rows.some(r => r[5] === 'p') ? 'all'   // projections: all years; else 10 years (monthly, quarterly),
      : P[P.length - 2][0];               // 20 years (annual), 5 years (daily)
    if (st && st.r) {
      const m = /^(\d{4})(?:\.(\d\d))?-(\d{4})(?:\.(\d\d))?$/.exec(st.r);
      if (m && v.years.includes(m[1]) && v.years.includes(m[3])) {
        per = 'custom'; v.y0 = m[1]; v.y1 = m[3]; v.mo0 = m[2] || '01'; v.mo1 = m[4] || '12';
      } else if (st.r === 'all' || P.some(p => p[0] === st.r)) per = st.r;
    }
    picked(true);
    render();
    $('qlive').textContent = `${d.name} loaded.`;
    if (!st) $('qcmph').scrollIntoView({behavior: 'smooth', block: 'start'});
  }).catch(err => { console.error(err); $('qlive').textContent = 'That series could not be loaded. Try again.'; });
}
// keep each breakdown's picks to values with figures in this frequency; if the picks give no figures, start again
// from the default (or the first slice that has figures)
function fix() {
  const K = v.keys();
  for (const [k, set, pos] of DIMS) {
    if (!v[set].size) continue;
    const okv = new Set(K.map(x => x[pos]));
    v[set] = new Set([...v[set]].filter(i => okv.has(i)));
  }
  if (!v.allLines().length || DIMS.some(([k, set]) => nOf(k) > 1 && !v[set].size)) {
    const df = D.default, k0 = K.find(x => x[0] === df.a && x[1] === df.m1 && x[2] === df.m2) || K.find(x => x[0] === df.a) || K[0];
    if (!k0) return;
    for (const [k, set, pos] of DIMS) v[set] = nOf(k) > 1 ? new Set([k0[pos]]) : new Set();
  }
}
function applyPeriod() {
  if (per === 'custom') { v.setRange(false); return; }
  v.setRange(true);
  const Y = v.years, n = +per;
  if (!Y.length || per === 'all') return;
  const codes = [...new Set(v.allLines().flatMap(l => v.series(l).map(r => r[1])))].sort(), last = codes[codes.length - 1] || '';
  if (v.f === 'M' && /^\d{4}-\d\d/.test(last)) {   // the latest n×12 months
    const t = +last.slice(0, 4) * 12 + (+last.slice(5, 7) - 1) - (n * 12 - 1), y0 = String(Math.floor(t / 12));
    v.y1 = last.slice(0, 4); v.mo1 = last.slice(5, 7);
    if (y0 >= Y[0]) { v.y0 = y0; v.mo0 = String(t % 12 + 1).padStart(2, '0'); }
    return;
  }
  const ly = Y.includes(last.slice(0, 4)) ? last.slice(0, 4) : Y[Y.length - 1];
  v.y1 = ly; v.y0 = Y[Math.max(0, Y.indexOf(ly) - n + 1)];
}
function kind() {                         // stacked bars split one total; values compared side by side are lines (bars for
  const cmp = DIMS.some(([, set]) => v[set].size > 1);   // years); a change or a share is a line
  const k = show !== 'lvl' ? 'line' : D.kind === 'stack' && cmp ? (v.f === 'A' || v.f === 'F' ? 'bar' : 'line') : D.kind;
  if (v.d.kind !== k) { v.d = Object.assign({}, D, {kind: k}); v.chart.bar = k !== 'line'; v.chart.stack = k === 'stack'; }
}
// a share needs a total: some line shown is part of another
const shareOk = () => v.allLines().some(l => { const t = v.totalOf(l); return t && (t.m1 !== l.m1 || t.m2 !== l.m2); });
function render() {
  if (show === 'share' && !shareOk()) show = 'lvl';
  v.mode = show;
  kind();
  applyPeriod();
  v.chart.win = null;
  v.update();
  if (v.chart.stack) {                    // stacked bars: the table and the CSV hold the parts drawn as well as the total
    const k = l => `${l.a}|${l.m1}|${l.m2}`, seen = new Set(v.all.map(k));
    v.all = v.all.concat(v.lines.filter(l => !l.other && !seen.has(k(l)) && seen.add(k(l))).map(({a, m1, m2}) => ({a, m1, m2})))
      .sort((x, y) => x.a - y.a || x.m1 - y.m1 || x.m2 - y.m2);
    v.table();
  }
  const c = v.chart;                      // bars open on the period picked when they stay at least 6px wide
  if (c.bar && c.win && c.full && box.clientWidth / ((c.full[1] - c.full[0]) / c.per) >= 6 * (c.stack ? c.groups() : Math.max(1, c.lines.length))) { c.win = null; c.draw(); }
  const cn = $('chnote');                 // the table is always under the chart here
  cn.textContent = cn.textContent.replace(/, or switch to Table for every line \(\d+\)\./, '; the table below has every line.');
  controls();
  head();
  state();
}
function head() {
  const P = [...new Set(v.all.flatMap(l => v.rows(l).filter(r => r[2] != null).map(r => r[1])))].sort((a, b) => S.ptime(a) - S.ptime(b));
  $('qtitle').textContent = D.name;
  $('qmeta').textContent = [v.shown(), P.length ? `${plabel(P[0])} – ${plabel(P[P.length - 1])}` : 'no values in this period', FREQ[v.f] || ''].filter(Boolean).join(' · ');
  const x = items.get(cur) || {}, mma = x.s === 'Maldives Monetary Authority';
  $('qsrc').innerHTML = `Source: ${esc(x.s || 'see the series page')}${mma ? ' Statistics Database' : ' · via the Maldives Monetary Authority Statistics Database'}. <a href="/series/${esc(cur)}/">About this series</a>`;
}
function seg(name, opts, now, attr) {
  return `<div class="seg" role="group" aria-label="${esc(name)}">${opts.map(([k, t, off]) =>
    `<button type="button" data-${attr}="${esc(k)}" aria-pressed="${k === now}"${off ? ' disabled title="Nothing shown here is part of a total"' : ''}>${esc(t)}</button>`).join('')}</div>`;
}
function controls() {
  S.closeDD && S.closeDD();
  const K = v.keys(), drawn = v.lines.filter(l => !l.other);
  // the chips' colours, when one breakdown varies and each chip is a line on the chart
  const vary = DIMS.filter(([, set]) => v[set].size > 1);
  const swatch = (k, i) => {
    if (vary.length !== 1 || vary[0][0] !== k || drawn.length !== v[vary[0][1]].size) return '';
    const j = v.lines.findIndex(l => !l.other && l[k] === i);
    return j >= 0 && v.cols && v.cols[j] ? `<i style="background:${v.cols[j]}"></i>` : '';
  };
  let h = '';
  for (const [k, set, pos] of DIMS) {
    const names = k === 'a' ? D.places.map(p => [p || 'No location', 0]) : D[k].map(m => [m[0], m[1]]);
    if (names.length <= 1) continue;
    const dim = k === 'a' ? 'Location' : D.dims[k === 'm1' ? 0 : 1] || 'Breakdown';
    const okv = new Set(K.map(x => x[pos])), on = [...v[set]].sort((x, y) => x - y);
    const chips = on.map(i => `<span class="qchip">${swatch(k, i)}<span>${esc(titleCase(names[i][0]))}</span>${on.length > 1 ? `<button type="button" data-rm="${k}" data-v="${i}" aria-label="Remove ${esc(titleCase(names[i][0]))}">×</button>` : ''}</span>`).join('');
    const left = names.map((n, i) => i).filter(i => okv.has(i) && !v[set].has(i));
    const add = `+ Add ${dim.toLowerCase()}`;
    h += `<div class="qrowc"><span class="qdim">${esc(titleCase(dim))}</span><div class="qchips">${chips}` +
      (left.length ? `<span class="qadd"><select data-add="${k}" aria-label="${esc(add.slice(2))}"><option value="">${esc(add)}</option>${left.map(i => `<option value="${i}">${esc(names[i][0])}</option>`).join('')}</select></span>` : '') + '</div></div>';
  }
  const fq = v.freqs(), M = v.f === 'M';
  const pre = (PRESETS[v.f] || PRESETS.A).filter(([k]) => k === 'all' || v.years.length > +k).concat([['custom', 'Custom…']]);
  if (!pre.some(p => p[0] === per)) per = 'all';
  h += `<div class="qrowc"><span class="qdim">Period</span><div class="qopts">${seg('Period', pre, per, 'per')}`;
  if (per === 'custom') {
    const yo = v.years.map(y => `<option>${y}</option>`).join(''), mo = S.MON.map((m, i) => `<option value="${String(i + 1).padStart(2, '0')}">${m}</option>`).join('');
    h += `<span class="qrange"><label>From<span class="ym">${M ? `<select data-k="mo0" aria-label="From month">${mo}</select>` : ''}<select data-k="y0" aria-label="From year">${yo}</select></span></label>` +
      `<label>To<span class="ym">${M ? `<select data-k="mo1" aria-label="To month">${mo}</select>` : ''}<select data-k="y1" aria-label="To year">${yo}</select></span></label></span>`;
  }
  h += '</div></div>';
  h += `<div class="qrowc"><span class="qdim">Show</span><div class="qopts">${seg('Show', SHOW.map(([k, t]) => [k, t, k === 'share' && !shareOk()]), show, 'show')}`;
  if (fq.length > 1) h += `<label class="qsm">Frequency<select data-k="f">${fq.map(f => `<option value="${f}">${esc(FREQ[f] || f)}</option>`).join('')}</select></label>`;
  if (v.uopts && show === 'lvl') h += `<label class="qsm">Unit<select data-k="u">${v.uopts.map(([n]) => `<option>${esc(n)}</option>`).join('')}</select></label>`;
  h += '</div></div>';
  const rows = $('qrows');
  rows.innerHTML = h;
  const val = {f: v.f, y0: v.y0, y1: v.y1, mo0: v.mo0, mo1: v.mo1, u: v.unit};
  for (const s of rows.querySelectorAll('select[data-k]')) { s.value = val[s.dataset.k]; S.dress(s); }
  for (const s of rows.querySelectorAll('select[data-add]')) {
    const k = s.dataset.add, opts = [...s.options].slice(1), first = s.options[0].textContent;
    const parent = i => { if (k === 'a') return ''; const L = D[k], l = L[i][1]; for (let j = i - 1; j >= 0; j--) if (L[j][1] < l) return L[j][0]; return ''; };
    window.smvPicker(s, opts.map(o => ({value: o.value, name: titleCase(o.textContent), hint: titleCase(parent(+o.value))})),
      {placeholder: first, label: first.slice(2), search: opts.length > 8 ? 'Filter' : ''});
  }
}
// ---- the address keeps the view ----
function state() {
  if (PROTO) return;
  const p = new URLSearchParams({s: cur, f: v.f});
  for (const [k, set] of DIMS) if (v[set].size) p.set({a: 'p', m1: 'i', m2: 'j'}[k], [...v[set]].sort((x, y) => x - y).join(','));
  p.set('r', per === 'custom' ? `${v.y0}${v.f === 'M' ? '.' + v.mo0 : ''}-${v.y1}${v.f === 'M' ? '.' + v.mo1 : ''}` : per);
  if (show !== 'lvl') p.set('show', show);
  history.replaceState(null, '', '#' + p.toString().replace(/%2C/g, ','));
}
function fromHash() {                     // a shared link, or a link from elsewhere (#s=ID)
  const h = new URLSearchParams(location.hash.slice(1)), id = h.get('s');
  if (id) load().then(() => { if (items.has(id)) open(id, {f: h.get('f'), a: h.get('p'), m1: h.get('i'), m2: h.get('j'), r: h.get('r'), show: h.get('show')}); });
}
// the page's elements and their handlers; the prototype puts the page in after this script has run and calls initQuery
function init() {
  root = document.querySelector('.qx');
  if (!root || root.dataset.on) return;
  root.dataset.on = '1';
  box = $('qviz'); input = $('qfind'); sug = $('qsug');
  cur = null; v = null; D = null;
  input.addEventListener('focus', () => load());
  input.addEventListener('input', () => load().then(suggest));
  input.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (sug.hidden) suggest(); else mark(hi + (e.key === 'ArrowDown' ? 1 : -1)); }
    else if (e.key === 'Enter') { const o = sug.querySelectorAll('[role=option]')[hi]; if (o) { e.preventDefault(); open(o.dataset.id); } }
    else if (e.key === 'Escape') { closeSug(); if (cur) picked(true); }
  });
  sug.addEventListener('pointerdown', e => { const o = e.target.closest('[data-id]'); if (o) { e.preventDefault(); open(o.dataset.id); } });
  load().then(themes);
  $('qtheme').addEventListener('change', () => series($('qtheme').value));
  $('qser').addEventListener('change', () => { if ($('qser').value) open($('qser').value); });
  $('qpop').addEventListener('click', e => { const b = e.target.closest('[data-id]'); if (b) open(b.dataset.id); });
  $('qchange').addEventListener('click', () => {
    picked(false); themes();
    input.value = ''; input.focus();
  });
  $('qrows').addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b || !v) return;
    if (b.dataset.rm) {
      const set = DIMS.find(x => x[0] === b.dataset.rm)[1];
      if (v[set].size > 1) v[set].delete(+b.dataset.v);
      render(); $('qlive').textContent = 'Removed.';
    } else if (b.dataset.per) { per = b.dataset.per; render(); }
    else if (b.dataset.show && !b.disabled) { show = b.dataset.show; render(); }
  });
  $('qrows').addEventListener('change', e => {
    const s = e.target;
    if (!v) return;
    if (s.dataset.add) {
      if (s.value === '') return;
      const set = DIMS.find(x => x[0] === s.dataset.add)[1];
      v[set].add(+s.value);
      render(); $('qlive').textContent = 'Added.';
      return;
    }
    const k = s.dataset.k, x = s.value;
    if (k === 'f') { v.f = x; v.setRange(true); fix(); }
    else if (k === 'y0') { v.y0 = x; if (v.y1 < x) v.y1 = x; }
    else if (k === 'y1') { v.y1 = x; if (v.y0 > x) v.y0 = x; }
    else if (k === 'mo0') v.mo0 = x;
    else if (k === 'mo1') v.mo1 = x;
    else if (k === 'u') v.unit = x;
    else return;
    render();
  });
  if (!PROTO) fromHash();
}
addEventListener('hashchange', () => { if (!PROTO && document.querySelector('.qx')) fromHash(); });
window.initQuery = init;
init();
})();

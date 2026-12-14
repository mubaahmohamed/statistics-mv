// statistics.mv: the Query page. Up to 8 series of one frequency, from any theme, each with its own place and
// breakdown; From/To years; level or change on a year earlier; chart (one per unit, never two y-axes) or table;
// copy or download as CSV. The picks are kept in this browser's localStorage (see SMV.query in series.js).
(() => {
'use strict';
const S = window.SMV;
const {esc, fmt, plabel, titleCase, COLORS, FREQ} = S;
const MAX = 8;
const PER = {D: 'day', M: 'month', Q: 'quarter', A: 'year'};
const FORDER = ['A', 'Q', 'M', 'D'];
// starting points for an empty query: each pick is a series and, if given, a place by name; a pick whose series is
// not in the index is left out
const EXAMPLES = [
  ['Inflation and tourist arrivals', [['PRI.18.002'], ['TOU.24.003']]],
  ['Inflation: Malé City and the atolls', [['PRI.18.002', 'Malé City'], ['PRI.18.002', 'All Atolls']]],
  ['Projected population: Malé City and the atolls', [['POP.35.003', 'Malé City'], ['POP.35.003', 'All atolls']]],
  ['Real GDP growth and GDP per person', [['NAC.25.004'], ['NAC.24.003']]],
];
const key = x => `${x.f}|${x.a}|${x.m1}|${x.m2}`;
const POS = {a: 1, m1: 2, m2: 3};
// set one choice of a pick; if that leaves no figures, change its other choices to ones that have them
function fit(d, x, dim, v) {
  const idx = S.indexRows(d);
  x[dim] = v;
  if (!idx.has(key(x))) {
    const k = [...idx.keys()].find(z => { const p = z.split('|'); return p[0] === x.f && +p[POS[dim]] === v; });
    if (k) [x.a, x.m1, x.m2] = k.split('|').slice(1).map(Number);
  }
  return x;
}
// the frequencies a series has figures for
const freqsOf = d => new Set([...S.indexRows(d).keys()].map(k => k.split('|')[0]));
// move a pick to another frequency: the same place and breakdown if it has figures there, else the same place, else any
function toFreq(d, x, f) {
  const ks = [...S.indexRows(d).keys()].filter(k => k.startsWith(f + '|'));
  const k = ks.find(z => z === key({...x, f})) || ks.find(z => +z.split('|')[1] === x.a) || ks[0];
  if (k) { [x.a, x.m1, x.m2] = k.split('|').slice(1).map(Number); x.f = f; }
  return x;
}
// the choice that "+ Another …" varies: the place if there are several, else the first breakdown, else the second
const addDim = d => d.places.length > 1 ? 'a' : d.m1.length > 1 ? 'm1' : d.m2.length > 1 ? 'm2' : null;
// search words: each must appear, a plural matches its singular ("tourists" finds Tourist Arrivals)
// (as in search.js: short enough to be found in both forms, vacancy/vacancies -> vacanc)
const stem = w => w.length <= 3 || /\d/.test(w) ? w : w.replace(/ies$|y$/, '').replace(/(s|x|z|ch|sh)es$/, '$1').replace(/([^su])s$/, '$1');

function init() {
  const list = document.getElementById('pkList');
  if (!list || list.dataset.ready) return;
  list.dataset.ready = '1';
  const selT = document.getElementById('pkTheme'), q = document.getElementById('pkQ');
  const ctl = document.getElementById('qctl'), sel = document.getElementById('qsel'), out = document.getElementById('qout');
  const src = document.getElementById('qsrc'), vb = document.getElementById('qview');
  const live = document.getElementById('qlive'), jump = document.getElementById('qjump');
  const st = {view: 'chart', mode: 'lvl', y0: null, y1: null};
  vb.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', x.dataset.v === st.view));   // the page opens on the chart
  let META = [], BY = new Map(), DATA = new Map(), SRC = new Set(), limit = 300, undo = null;

  fetch(`${S.base()}search.json`).then(r => r.json()).then(m => {
    META = m; BY = new Map(m.map(x => [x.i, x])); SRC = new Set(m.map(x => x.s).filter(Boolean));
    const themes = [...new Set(m.map(x => x.t))];
    selT.innerHTML = '<option value="">All themes</option>' + themes.map(t => `<option>${esc(t)}</option>`).join('');
    S.dress(selT, null);
    picker();
    render();
  });
  selT.addEventListener('change', () => { limit = 300; picker(); });
  q.addEventListener('input', () => { limit = 300; picker(); });

  const items = () => {                   // the saved picks, each with a colour slot that stays with it
    const it = S.query.get().filter(x => x && x.id);
    const used = new Set(it.map(x => x.c).filter(c => c != null));
    for (const x of it) if (x.c == null) { x.c = [...Array(MAX).keys()].find(c => !used.has(c)); used.add(x.c); }
    return it;
  };
  const save = it => { if (it.length) undo = null; S.query.set(it); picker(); return render(); };

  function picker() {
    const it = items(), f = it[0] && it[0].f, have = new Set(it.map(x => x.id));
    const t = selT.value, ws = q.value.trim().toLowerCase().split(/\s+/).filter(Boolean).map(stem);
    const rows = META.filter(x => { if (t && x.t !== t) return false; const h = `${x.n} ${x.c} ${x.i} ${x.t}`.toLowerCase(); return ws.every(k => h.includes(k)); });
    const fl = f && (FREQ[f] || f).toLowerCase(), fits = x => x.fc === f || (x.fa || '').includes(f), others = f && rows.some(x => !fits(x));
    if (ws.length) {                  // names that hold every word come before matches on the theme or category alone
      const inName = x => ws.every(k => x.n.toLowerCase().includes(k));
      rows.sort((p, r) => inName(r) - inName(p));
    }
    if (f) rows.sort((p, r) => !fits(p) - !fits(r));     // series that can be added first
    list.innerHTML = (others ? `<p class="pkfreq">Your query is ${esc(fl)}, so ${esc(fl)} series come first. To use another frequency, <button type="button" data-clear>clear the query</button>.</p>` : '') +
      rows.slice(0, limit).map(x => {
      const on = have.has(x.i), other = !on && f && !fits(x), full = !on && it.length >= MAX;
      const why = other ? `Your query is ${fl}; this series is ${x.f.toLowerCase()}. Clear the query to switch.` : full ? `The query holds ${MAX} series` : '';
      return `<label class="${other || full ? 'off' : ''}"${why ? ` title="${esc(why)}"` : ''}><input type="checkbox" data-id="${esc(x.i)}"${on ? ' checked' : ''}${other || full ? ' disabled' : ''}>` +
        `<span>${esc(x.n)}<small>${esc(x.t)} · ${esc(x.c)} · ${esc(x.f)}${f && !other && x.fc !== f ? ` · ${esc(fl)} too` : ''}${other ? ` · can't mix with ${esc(fl)}` : ''}</small></span></label>`;
    }).join('') + (rows.length > limit ? `<button type="button" class="pkshow" data-more>Show ${rows.length - limit} more</button>` : '') ||
      '<p class="pkmore">No series match.</p>';
  }
  list.addEventListener('click', e => {
    if (e.target.closest('[data-clear]')) { undo = items(); save([]); q.focus(); return; }
    if (!e.target.closest('[data-more]')) return;
    const n = limit; limit = Infinity; picker();
    const c = list.querySelectorAll('input[data-id]')[n]; if (c) c.focus();     // keep the keyboard on the first new one
  });
  list.addEventListener('change', async e => {
    const cb = e.target.closest('input[data-id]');
    if (!cb) return;
    const id = cb.dataset.id;
    if (!cb.checked) { save(items().filter(x => x.id !== id)); return; }
    cb.disabled = true;
    try {
      const d = await S.loadSeries(id), df = d.default, qf = (items()[0] || {}).f;
      const x = {id, f: df.f, a: df.a, m1: df.m1, m2: df.m2};    // in a query of another frequency: its figures at that one
      const res = S.query.add(qf && qf !== df.f && freqsOf(d).has(qf) ? toFreq(d, x, qf) : x);
      if (res !== 'ok') cb.checked = false;
    } catch (err) { cb.checked = false; }
    picker(); render();
  });

  // ---- the controls, the picked series and the output
  vb.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    st.view = b.dataset.v;
    vb.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', x === b));
    draw();
  });
  ctl.addEventListener('click', e => {
    const b = e.target.closest('[data-mode]');
    if (b) { st.mode = b.dataset.mode; render(); }
  });
  ctl.addEventListener('change', e => {
    const k = e.target.dataset.k;
    if (k === 'f') {                   // every pick to the frequency chosen; two picks that become one are kept once
      const it = items().map(x => toFreq(DATA.get(x.id), x, e.target.value)), seen = new Set();
      save(it.filter(x => { const z = x.id + '|' + key(x); return !seen.has(z) && seen.add(z); }));
      return;
    }
    if (k === 'y0') st.y0 = +e.target.value;
    if (k === 'y1') st.y1 = +e.target.value;
    if (st.y0 > st.y1) { if (k === 'y0') st.y1 = st.y0; else st.y0 = st.y1; }
    render();
  });
  sel.addEventListener('change', e => {
    const s = e.target.closest('select[data-n]');
    if (!s) return;
    const it = items(), x = it[+s.dataset.n];
    fit(DATA.get(x.id), x, s.dataset.dim, +s.value);
    save(it);
  });
  sel.addEventListener('click', e => {
    const b = e.target.closest('[data-del]');
    if (b) { const it = items(); it.splice(+b.dataset.del, 1); save(it); return; }
    const a = e.target.closest('[data-dup]');
    if (a) another(+a.dataset.dup);
  });
  // "+ Another place": the same series again, at the next place (or breakdown) with figures that is not in the query yet
  function another(n) {
    const it = items(), x = it[n], d = x && DATA.get(x.id), dim = d && addDim(d);
    if (!dim || it.length >= MAX) return;
    const len = dim === 'a' ? d.places.length : d[dim].length, idx = S.indexRows(d);
    const taken = new Set(it.filter(y => y.id === x.id).map(key));
    for (let s = 1; s < len; s++) {
      const v = (x[dim] + s) % len, y = fit(d, {id: x.id, f: x.f, a: x.a, m1: x.m1, m2: x.m2}, dim, v);
      if (y[dim] !== v || !idx.has(key(y)) || taken.has(key(y))) continue;
      it.splice(n + 1, 0, y);
      save(it).then(() => {           // the keyboard goes to the new row's choice, to change it at once
        const row = sel.querySelectorAll('.qrow')[n + 1], c = row && row.querySelector(`select[data-dim="${dim}"]`);
        const btn = c && c.parentNode.querySelector('.dd-btn');
        if (btn) btn.focus();
      });
      return;
    }
  }
  // the examples on the empty page
  async function example(i) {
    const picks = await Promise.all(EXAMPLES[i][1].filter(([id]) => BY.has(id)).map(async ([id, place]) => {
      const d = await S.loadSeries(id), df = d.default, x = {id, f: df.f, a: df.a, m1: df.m1, m2: df.m2};
      DATA.set(id, d);
      const v = place ? d.places.findIndex(p => p.toLowerCase() === place.toLowerCase()) : -1;
      return v >= 0 ? fit(d, x, 'a', v) : x;
    }).map(p => p.catch(() => null)));
    const it = picks.filter(Boolean);
    if (it.length) { undo = null; await save(it); }
  }
  document.getElementById('qclear').addEventListener('click', () => { undo = items(); save([]); });
  out.addEventListener('click', e => {
    if (e.target.closest('[data-undo]') && undo) { const u = undo; undo = null; save(u); return; }
    const x = e.target.closest('[data-ex]');
    if (x) example(+x.dataset.ex);
  });
  // on a phone the picker sits above the chart: while the chart is off the screen, a bar at the bottom leads to it
  const narrow = window.matchMedia('(max-width: 900px)');
  function bar() {
    const n = items().length, below = out.getBoundingClientRect().top > window.innerHeight - 120;
    jump.hidden = !(narrow.matches && n && below);
    jump.textContent = `${n} selected · View ${st.view === 'table' ? 'table' : 'chart'} ↓`;
  }
  jump.addEventListener('click', () => { sel.scrollIntoView({behavior: 'smooth', block: 'start'}); jump.hidden = true; });
  window.addEventListener('scroll', bar, {passive: true});
  window.addEventListener('resize', bar);
  document.getElementById('qcopy').addEventListener('click', async e => {
    const b = e.target, text = csv();
    try { await navigator.clipboard.writeText(text); b.textContent = 'Copied ✓'; }
    catch (err) { b.textContent = 'Copy failed'; }
    setTimeout(() => { b.textContent = 'Copy CSV'; }, 1600);
  });
  document.getElementById('qdl').addEventListener('click', () => S.download(csv(), 'statistics-mv-query.csv'));

  const label = (x, d) => {
    const bits = [];
    if (d.places.length > 1) bits.push(d.places[x.a] === 'Republic' || !d.places[x.a] ? 'Maldives' : d.places[x.a]);
    if (d.m1.length > 1) bits.push(d.m1[x.m1][0]);
    if (d.m2.length > 1) bits.push(d.m2[x.m2][0]);
    return titleCase(d.name) + (bits.length ? ' · ' + titleCase(bits.join(' · ')) : '');
  };
  // a source line may name several sources, joined by ", ": split it only where every part is a source of its own
  // ("Ministry of Health, Family & Welfare" stays whole)
  function sources(t) {
    if (!t) return [];
    const bits = t.split(', '), n = bits.length, go = (i) => {
      if (i === n) return [];
      for (let j = n; j > i; j--) {
        const name = bits.slice(i, j).join(', ');
        if (SRC.has(name) && !(i === 0 && j === n)) { const rest = go(j); if (rest) return [name, ...rest]; }
      }
      return null;
    };
    return go(0) || [t];
  }
  const agoCode = c => c.replace(/^\d{4}/, y => String(+y - 1));
  // the lines to show: [{x, d, label, color, unit, rows [[t, code, v, flag]]}] in the year range, level or change
  function lines() {
    return items().filter(x => DATA.has(x.id)).map(x => {
      const d = DATA.get(x.id), all = S.indexRows(d).get(`${x.f}|${x.a}|${x.m1}|${x.m2}`) || [];
      let rows = all.filter(r => r[2] != null);
      let unit = d.unit || '', gap = false;
      if (st.mode === 'chg') {   // as elsewhere on the site: points for a percentage, else percent change (not across zero)
        const by = new Map(rows.map(r => [r[1], r[2]])), pts = S.pctUnit(unit);
        rows = rows.map(r => {
          const p = by.get(agoCode(r[1]));
          if (p == null) return null;
          if (pts) return [r[0], r[1], r[2] - p, r[3]];
          return p !== 0 && (p < 0) === (r[2] < 0) ? [r[0], r[1], (r[2] - p) / Math.abs(p) * 100, r[3]] : null;
        }).filter(Boolean);
        unit = pts ? 'year-on-year change, % points' : 'year-on-year change, %';
      }
      const inRange = r => { const y = +r[1].slice(0, 4); return y >= st.y0 && y <= st.y1; };
      rows = rows.filter(inRange);
      // figures in the years shown, but none a year apart (census years): no change to show
      if (st.mode === 'chg' && !rows.length) gap = all.some(r => r[2] != null && inRange(r));
      return {x, d, label: label(x, d), color: COLORS[x.c % COLORS.length], unit, rows, gap};
    });
  }

  async function render() {
    const it = items();
    S.closeDD();
    await Promise.all(it.map(x => S.loadSeries(x.id).then(d => DATA.set(x.id, d)).catch(() => {})));
    const f = it[0] && it[0].f;
    if (f !== st.f) { st.f = f; st.y0 = st.y1 = null; }   // a new query (cleared, or another frequency): the default years
    const years = new Set();
    for (const x of it) {
      const d = DATA.get(x.id);
      if (d) for (const k of S.indexRows(d).keys()) if (k.startsWith(f + '|')) S.indexRows(d).get(k).forEach(r => years.add(+r[1].slice(0, 4)));
    }
    const ys = [...years].sort((a, b) => a - b);
    if (ys.length) {
      const lo = ys[0], hi = ys[ys.length - 1];
      if (st.y0 == null || st.y0 < lo || st.y0 > hi) st.y0 = Math.max(lo, hi - 25);
      if (st.y1 == null || st.y1 > hi || st.y1 < lo) st.y1 = hi;
      // a year the lists offer, so From and To show the range in use (census years leave gaps)
      if (!years.has(st.y0)) st.y0 = ys.find(y => y >= st.y0);
      if (!years.has(st.y1)) st.y1 = [...ys].reverse().find(y => y <= st.y1);
      if (st.y0 > st.y1) st.y0 = st.y1;
    }
    // the frequencies every pick has figures for: a choice when there is more than one
    const fq = FORDER.filter(c => it.length && it.every(x => DATA.has(x.id) && freqsOf(DATA.get(x.id)).has(c)));
    const yo = v => ys.map(y => `<option${y === v ? ' selected' : ''}>${y}</option>`).join('');
    ctl.innerHTML = !it.length ? '' :
      (fq.length > 1 ? `<label>Frequency<select data-k="f">${fq.map(c => `<option value="${c}"${c === f ? ' selected' : ''}>${esc(FREQ[c] || c)}</option>`).join('')}</select></label>`
        : `<div class="qf"><span>Frequency</span><b>${esc(FREQ[f] || f)}</b></div>`) +
      `<label>From<select data-k="y0">${yo(st.y0)}</select></label><label>To<select data-k="y1">${yo(st.y1)}</select></label>` +
      `<div class="qf"><span>Show</span><div class="seg"><button type="button" data-mode="lvl" aria-pressed="${st.mode === 'lvl'}">Values</button>` +
      `<button type="button" data-mode="chg" aria-pressed="${st.mode === 'chg'}">Year-on-year change</button></div></div>` +
      (st.mode === 'chg' ? `<p class="qhint">${f === 'A' || !PER[f] ? 'Each year against the year before' : `Each ${PER[f]} against the same ${PER[f]} a year earlier`}${it.some(x => S.pctUnit((DATA.get(x.id) || {}).unit || '')) ? '; percentages as a difference in points' : ''}.</p>` : '');
    ctl.querySelectorAll('select').forEach(s => S.dress(s, null));
    sel.innerHTML = it.map((x, n) => {
      const d = DATA.get(x.id);
      if (!d) return `<div class="qrow"><i style="background:${COLORS[x.c % COLORS.length]}"></i><div class="qn">${esc(x.id)} <small>could not be loaded</small></div><button type="button" class="qx" data-del="${n}" aria-label="Remove">✕</button></div>`;
      const idx = S.indexRows(d), ok = (dim, v) => [...idx.keys()].some(k => { const p = k.split('|'); return p[0] === x.f && +p[dim] === v; });
      const s = (dim, name, opts, pos) => opts.length < 2 ? '' :
        `<label>${esc(name)}<select data-n="${n}" data-dim="${dim}" data-k="q${n}${dim}">${opts.map((o, i) =>
          `<option value="${i}"${i === x[dim] ? ' selected' : ''}${ok(pos, i) ? '' : ' disabled'}>${esc('  '.repeat(Math.min(o[1] || 0, 6)) + titleCase(o[0] || 'No location'))}</option>`).join('')}</select></label>`;
      return `<div class="qrow"><i style="background:${COLORS[x.c % COLORS.length]}"></i><div class="qn"><a href="/series/${esc(x.id)}/${window.PROTO ? '' : '#' + esc(new URLSearchParams({p: d.places[x.a] || '', f: x.f, m1: x.m1, m2: x.m2}))}">${esc(titleCase(d.name))}</a>` +
        `<small>${esc((BY.get(x.id) || {}).t || '')} · ${esc(d.unit || '')}</small></div>` +
        `<div class="viz-ctl">${s('a', 'Location', d.places.map(p => [p === 'Republic' ? 'Maldives' : p, 0]), 1)}${s('m1', d.dims[0] || 'Breakdown', d.m1, 2)}${s('m2', d.dims[1] || 'Breakdown', d.m2, 3)}</div>` +
        (() => { const dim = addDim(d); if (!dim) return '';
          const what = dim === 'a' ? 'place' : titleCase(d.dims[dim === 'm1' ? 0 : 1] || 'breakdown').toLowerCase(), full = it.length >= MAX;
          return `<button type="button" class="qadd" data-dup="${n}"${full ? ` disabled title="The query holds ${MAX} series"` : ''} aria-label="Add ${esc(titleCase(d.name))} again for another ${esc(what)}">+ Another ${esc(what)}</button>`; })() +
        `<button type="button" class="qx" data-del="${n}" aria-label="Remove ${esc(d.name)}">✕</button></div>`;
    }).join('');
    sel.querySelectorAll('select').forEach(s => S.dress(s, null));
    const srcs = [...new Set(it.flatMap(x => sources((BY.get(x.id) || {}).s)))];
    src.textContent = srcs.length ? `Source${srcs.length > 1 ? 's' : ''}: ${srcs.join('; ')}` : '';
    draw();
  }

  function draw() {
    out.innerHTML = '';
    const L = lines();
    document.querySelector('.qbar').hidden = !L.length;
    live.textContent = L.length ? `Showing ${L.length} series, ${st.y0}–${st.y1}, ${st.mode === 'chg' ? 'year-on-year change' : 'values'}, as a ${st.view}.` : 'No series selected.';
    bar();
    if (!L.length) {
      const ex = EXAMPLES.map((e, i) => [e[0], i, e[1].some(([id]) => BY.has(id))]).filter(e => e[2]);
      out.innerHTML = (undo && undo.length ? `<div class="qundo" role="status">Cleared ${undo.length} series. <button type="button" data-undo>Undo</button></div>` : '') +
        `<div class="pempty"><p>Tick series ${narrow.matches ? 'above' : 'on the left'} to chart them, or start from an example:</p>` +
        (ex.length ? `<div class="qex">${ex.map(([n, i]) => `<button type="button" data-ex="${i}">${esc(n)}</button>`).join('')}</div>` : '') +
        '<p>You can also add series from a theme page (Expand › Add to query) or from Atolls &amp; Islands.</p></div>';
      return;
    }
    const gaps = L.filter(l => l.gap).map(l => l.label);
    const note = gaps.length ? `<p class="qnote">No figure a year earlier, so no year-on-year change: ${esc(gaps.join('; '))}</p>` : '';
    if (st.view === 'table') { out.innerHTML = table(L) + note; return; }
    const units = [...new Set(L.map(l => l.unit))];
    for (const u of units) {               // one chart per unit: never two y-axes
      const ls = L.filter(l => l.unit === u);
      const fig = document.createElement('div');
      fig.className = 'qchart';
      fig.innerHTML = `${units.length > 1 || u ? `<h3>${esc(u || 'No unit')}</h3>` : ''}<div class="legend">${ls.map(l => `<span><i style="background:${l.color}"></i>${esc(l.label)}</span>`).join('')}</div><div class="viz" role="img" aria-label="Chart: ${esc(ls.map(l => l.label).join(', '))}; the values are in the table view"></div>`;
      out.appendChild(fig);
      const ch = new S.Chart(fig.querySelector('.viz'), {unit: u});
      ch.set(ls.map(l => ({label: l.label, color: l.color, rows: l.rows, unit: units.length > 1 ? '' : ''})), S.PERIOD[L[0].x.f] || 1, u);
    }
    if (note) out.insertAdjacentHTML('beforeend', note);
  }
  function periods(L) {
    return [...new Set(L.flatMap(l => l.rows.map(r => r[1])))].sort((a, b) => S.ptime(b) - S.ptime(a));
  }
  function table(L) {
    const P = periods(L), maps = L.map(l => new Map(l.rows.map(r => [r[1], r])));
    return `<div class="vtable qtable"><table><thead><tr><th>Period</th>${L.map(l => `<th class="n"><i class="qdot" style="background:${l.color}"></i>${esc(l.label)}<small>${esc(l.unit)}</small></th>`).join('')}</tr></thead><tbody>` +
      P.map(p => `<tr><td>${esc(plabel(p))}</td>${maps.map(m => { const r = m.get(p); return `<td class="n${r && r[3] === 'p' ? ' pj' : ''}">${r ? fmt(r[2]) : '–'}</td>`; }).join('')}</tr>`).join('') +
      '</tbody></table></div>' + (L.some(l => l.rows.some(r => r[3] === 'p')) ? '<p class="pjnote"><i></i>Projection</p>' : '');
  }
  function csv() {
    const L = lines(), P = periods(L).reverse(), maps = L.map(l => new Map(l.rows.map(r => [r[1], r])));
    const qq = v => /[",\n]/.test(v) ? `"${String(v).replace(/"/g, '""')}"` : v;
    const pj = L.some(l => l.rows.some(r => r[3] === 'p'));       // a last column names the projected figures
    const head = ['Period', ...L.map(l => `${l.label} (${l.unit}) [${l.x.id}]`), ...(pj ? ['Projection'] : [])].map(qq).join(',');
    return [head, ...P.map(p => [p, ...maps.map(m => { const r = m.get(p); return r ? +r[2].toFixed(6) : ''; }),
      ...(pj ? [qq(L.filter((l, i) => (maps[i].get(p) || [])[3] === 'p').map(l => l.x.id).join(' '))] : [])].join(','))].join('\n') + '\n';
  }
}

window.initQuery = init;
if (!window.PROTO) {
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
}
})();

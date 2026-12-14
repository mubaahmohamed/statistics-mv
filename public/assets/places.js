// statistics.mv: the Atolls & Islands page. Reads /places/index.json (atolls, islands and the places each series has
// values for), /search.json (series names, themes, units) and, for the rows shown, /series/<ID>/data.json.
(() => {
'use strict';
const S = window.SMV;
const {esc, plabel, titleCase} = S;
const PAGE = 40;

// island types, as the database calls them (islands.kind); a type not listed here is shown by its own name
const KIND = {
  residential: {name: 'Residential islands', hint: 'Inhabited islands where people live',
    icon: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M10 21v-6h4v6"/>'},
  tourism: {name: 'Tourism islands', hint: 'Resorts and other tourism islands',
    icon: '<path d="M13 8c0-2.76-2.46-5-5.5-5S2 5.24 2 8h2l1-1 1 1h4"/><path d="M13 7.14A5.82 5.82 0 0 1 16.5 6c3.04 0 5.5 2.24 5.5 5h-3l-1-1-1 1h-3"/><path d="M5.89 9.71c-2.15 2.15-2.3 5.47-.35 7.43l4.24-4.25.7-.7.71-.71 2.12-2.12c-1.95-1.96-5.27-1.8-7.42.35"/><path d="M11 15.5c.5 2.5-.17 4.5-1 6.5h4c2-5.5-.5-12-1-14"/>'},
  industrial: {name: 'Industrial islands', hint: 'Airports, fish processing and other industry',
    icon: '<path d="M2 20V9l6 4V9l6 4V4h8v16Z"/><path d="M7 16h2M12 16h2M17 16h2"/>'},
  institutional: {name: 'Institutional islands', hint: 'Used by government institutions',
    icon: '<path d="M3 21h18"/><path d="M5 21V10M19 21V10M9 21V10M15 21V10"/><path d="M2 10 12 3l10 7Z"/>'},
  uninhabited: {name: 'Uninhabited islands', hint: 'Listed as uninhabited in the island register',
    icon: '<path d="M2 18c2.5 0 2.5-2 5-2s2.5 2 5 2 2.5-2 5-2 2.5 2 5 2"/><path d="M6 14a6 6 0 0 1 12 0"/>'},
  ward: {name: 'City wards', hint: 'Districts of a city, such as Malé',
    icon: '<path d="M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18Z"/><path d="M10 6h4M10 10h4M10 14h4M10 18h4"/>'},
};
const ORDER = Object.keys(KIND);
const ALL_I = '<path d="m12 2 10 5-10 5L2 7Z"/><path d="m2 17 10 5 10-5"/><path d="m2 12 10 5 10-5"/>';
const PIN_I = '<path d="M20 10c0 5-8 12-8 12s-8-7-8-12a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/>';
const kindOf = k => KIND[k] || {name: titleCase(k), hint: '', icon: PIN_I};

function init() {
  const selA = document.getElementById('pAtoll');
  if (!selA || selA.dataset.ready) return;
  selA.dataset.ready = '1';
  const selI = document.getElementById('pIsland'), selK = document.getElementById('pKind'), clear = document.getElementById('pClear');
  const chips = document.getElementById('pThemes'), count = document.getElementById('pCount'), list = document.getElementById('pList');
  const st = {a: 0, k: '', i: 0, t: '', shown: PAGE};
  let IX, META, ATOLL, ISL;

  Promise.all([fetch(`${S.base()}places/index.json`).then(r => r.json()), fetch(`${S.base()}search.json`).then(r => r.json())]).then(([ix, meta]) => {
    IX = ix; META = new Map(meta.map(m => [m.i, m]));
    ATOLL = new Map(ix.atolls.map(a => [a[0], {id: a[0], name: a[1], code: a[2], kind: a[3], n: a[4]}]));
    ISL = new Map(ix.islands.map(i => [i[0], {id: i[0], a: i[1], name: i[2], n: i[3], k: i[4] || 'island', u: i[5] || ''}]));
    const m = /(?:^|[#&])a=(\d+)/.exec(window.PROTO ? '' : location.hash), mk = /[#&]k=([a-z]+)/.exec(window.PROTO ? '' : location.hash),
      mi = /[#&]i=(\d+)/.exec(window.PROTO ? '' : location.hash);
    if (m && ATOLL.has(+m[1])) st.a = +m[1];
    if (mk) st.k = mk[1];
    if (mi && ISL.has(+mi[1])) { st.i = +mi[1]; st.a = ISL.get(st.i).a; }
    pickers();
    draw();
  }).catch(() => { list.innerHTML = '<div class="pempty">The list of locations could not be loaded.</div>'; });

  // the three drop-downs; each one's choices follow the others (the islands of the chosen atoll and type, the types
  // found in the chosen atoll)
  function pk(sel, items, o) {
    const old = sel.nextElementSibling;
    if (old && old.classList.contains('kp')) old.remove();
    sel.innerHTML = items.map(x => `<option value="${esc(x.value)}">${esc(x.name)}</option>`).join('');
    sel.value = items.some(x => x.value === sel.dataset.v) ? sel.dataset.v : '';
    window.smvPicker(sel, items, o);
  }
  function pickers() {
    S.closeDD && S.closeDD();
    const at = [...ATOLL.values()];
    selA.dataset.v = st.a ? String(st.a) : '';
    pk(selA, [{value: '', name: 'All atolls and cities', hint: 'Every location', icon: ALL_I}].concat(
      at.filter(a => a.kind !== 'atoll').map(a => ({value: String(a.id), name: a.name, hint: `${a.n} series`, badge: a.code, group: 'Cities'})),
      at.filter(a => a.kind === 'atoll').map(a => ({value: String(a.id), name: a.name, hint: `${a.n} series`, badge: a.code, group: 'Atolls'}))),
    {label: 'Atoll or City', minWidth: 300, search: 'Find an atoll or city'});
    const inA = [...ISL.values()].filter(i => !st.a || i.a === st.a), kinds = new Map();
    inA.forEach(i => kinds.set(i.k, (kinds.get(i.k) || 0) + 1));
    if (st.k && !kinds.has(st.k)) st.k = '';
    selK.dataset.v = st.k;
    pk(selK, [{value: '', name: 'All types', hint: `${inA.length} islands`, icon: ALL_I}].concat(
      [...kinds].sort((p, q) => (ORDER.indexOf(p[0]) + 1 || 99) - (ORDER.indexOf(q[0]) + 1 || 99)).map(([k, n]) => ({value: k, name: kindOf(k).name, hint: `${n} ${n === 1 ? 'place' : 'places'} · ${kindOf(k).hint}`, icon: kindOf(k).icon}))),
    {label: 'Type of island', minWidth: 300});
    const isl = inA.filter(i => !st.k || i.k === st.k)
      .sort((p, q) => (st.a ? 0 : p.a - q.a) || p.name.localeCompare(q.name));
    if (st.i && !isl.some(i => i.id === st.i)) st.i = 0;
    selI.dataset.v = st.i ? String(st.i) : '';
    pk(selI, [{value: '', name: 'All islands', hint: `${isl.length} with figures`, icon: ALL_I}].concat(isl.map(i => ({
      value: String(i.id), name: i.name, hint: `${i.n} series` + (i.k !== 'residential' && !st.k ? ` · ${kindOf(i.k).name.replace(/s$/, '')}` : '') + (i.u ? ` (${i.u})` : ''), badge: ATOLL.get(i.a).code,
      group: st.a ? '' : ATOLL.get(i.a).name}))),
    {label: 'Island', minWidth: 300, search: 'Find an island'});
    clear.hidden = !(st.a || st.k || st.i);
  }
  selA.addEventListener('change', () => { st.a = +selA.value || 0; st.i = 0; st.t = ''; st.shown = PAGE; pickers(); draw(); });
  selK.addEventListener('change', () => { st.k = selK.value; st.t = ''; st.shown = PAGE; pickers(); draw(); });
  selI.addEventListener('change', () => {
    st.i = +selI.value || 0; if (st.i) st.a = ISL.get(st.i).a;
    st.t = ''; st.shown = PAGE; pickers(); draw();
  });
  clear.addEventListener('click', () => { Object.assign(st, {a: 0, k: '', i: 0, t: '', shown: PAGE}); pickers(); draw(); selA.nextElementSibling.querySelector('button').focus(); });
  chips.addEventListener('click', e => {
    const b = e.target.closest('button[data-t]');
    if (b) { st.t = b.dataset.t; st.shown = PAGE; draw(); }
  });

  const label = (aid, iid) => (iid ? `${ISL.get(iid).name} (${ATOLL.get(aid).code})` : ATOLL.get(aid).name);
  function draw() {
    const h = [st.a && 'a=' + st.a, st.k && 'k=' + st.k, st.i && 'i=' + st.i].filter(Boolean).join('&');
    if (!window.PROTO) history.replaceState(null, '', h ? '#' + h : location.pathname);
    if (!st.a && !st.k && !st.i) { chips.innerHTML = ''; count.textContent = ''; list.innerHTML = '<div class="pempty">Choose an atoll or city, a type of island or an island to see its series.</div>'; return; }
    const isK = i => { const x = ISL.get(i); return x && x.k === st.k; };
    const here = Object.entries(IX.s).filter(([, ks]) => ks.some(([a, i]) => (!st.a || a === st.a) && (st.i ? i === st.i : !st.k || isK(i))))
      .map(([id, ks]) => ({id, m: META.get(id), ks})).filter(x => x.m);
    const byT = new Map();
    here.forEach(x => byT.set(x.m.t, (byT.get(x.m.t) || 0) + 1));
    chips.innerHTML = `<button type="button" data-t="" aria-pressed="${!st.t}">All · ${here.length}</button>` +
      [...byT].sort((p, q) => q[1] - p[1]).map(([t, n]) => `<button type="button" data-t="${esc(t)}" aria-pressed="${st.t === t}">${esc(t)} · ${n}</button>`).join('');
    const rows = here.filter(x => !st.t || x.m.t === st.t).sort((p, q) => p.m.t.localeCompare(q.m.t) || p.m.n.localeCompare(q.m.n));
    const where = st.i ? label(st.a, st.i) : [st.k && kindOf(st.k).name.toLowerCase(), st.a && (st.k ? 'in ' : '') + ATOLL.get(st.a).name].filter(Boolean).join(' ');
    count.textContent = `${rows.length} series with figures for ${where}${st.t ? ` · ${st.t}` : ''}`;
    list.innerHTML = rows.slice(0, st.shown).map(x => `<div class="rrow" data-id="${esc(x.id)}"><div>` +
      `<a href="/series/${esc(x.id)}/"><b>${esc(x.m.n)}</b></a><small>${esc(x.m.t)} · ${esc(x.m.c)} · ${esc(x.m.f)}</small></div>` +
      `<div class="rv"><span class="ld">…</span></div><button type="button" data-add>Add to query</button></div>`).join('') +
      (rows.length > st.shown ? `<button type="button" class="pmore" data-more>Show ${Math.min(PAGE, rows.length - st.shown)} more of ${rows.length - st.shown}</button>` : '') ||
      '<div class="pempty">No series.</div>';
    for (const x of rows.slice(0, st.shown)) value(x);
  }
  // the latest value for the chosen place: the place itself, else (an atoll whose figures are by island) a note
  function slice(d, x) {
    if (!st.a) return null;
    const want = st.i ? [`${ATOLL.get(st.a).code}. ${ISL.get(st.i).name}`, label(st.a, st.i)] : [ATOLL.get(st.a).name];   // the data says "R. Alifushi"
    const a = d.places.findIndex(p => want.includes(p));
    if (a < 0) return null;
    const idx = S.indexRows(d), df = d.default, f = df.f;
    // of the views with figures for the place: the series' frequency, then the totals ("Both sexes", "All levels"),
    // then the series' own default, then the newest figures, then the most of them
    const tot = (ms, m) => ms.length < 2 || !ms[m] || ms[m][2] === 1;
    const score = z => {
      const [kf, , m1, m2] = z.split('|'), rs = idx.get(z).filter(r => r[2] != null);
      return [kf === f, tot(d.m1, +m1) && tot(d.m2, +m2), +m1 === df.m1 && +m2 === df.m2, rs.length ? rs[rs.length - 1][0] : -Infinity, rs.length];
    };
    const better = (x, y) => { for (let j = 0; j < x.length; j++) if (x[j] !== y[j]) return x[j] > y[j]; return false; };
    let k = null, best = null;
    for (const z of idx.keys()) {
      if (z.split('|')[1] !== String(a)) continue;
      const sc = score(z);
      if (!best || better(sc, best)) { k = z; best = sc; }
    }
    if (!k) return null;
    const [kf, , m1, m2] = k.split('|');
    return {f: kf, a, m1: +m1, m2: +m2, rows: idx.get(k).filter(r => r[2] != null)};
  }
  function value(x) {
    S.loadSeries(x.id).then(d => {
      const row = list.querySelector(`.rrow[data-id="${CSS.escape(x.id)}"]`);
      if (!row) return;
      const sl = slice(d, x), out = row.querySelector('.rv');
      row._slice = sl; row._d = d;
      if (!sl || !sl.rows.length) { out.innerHTML = `<small>Figures by island: pick ${st.a ? 'an island' : 'an atoll or island'}</small>`; return; }
      const pub = sl.rows.filter(r => r[3] !== 'p'), last = (pub.length ? pub : sl.rows).slice(-1)[0];
      const item = [sl.m1 ? d.m1[sl.m1][0] : '', sl.m2 ? d.m2[sl.m2][0] : ''].filter(Boolean).join(' · ');
      if (!window.PROTO) row.querySelector('a').href = `/series/${encodeURIComponent(d.id)}/#` +   // the series opens on this place
        new URLSearchParams({p: d.places[sl.a], f: sl.f, m1: sl.m1, m2: sl.m2});
      out.innerHTML = `<b>${S.valueHtml(last[2], d.unit)}</b><small>${esc(plabel(last[1]))}${item ? ' · ' + esc(titleCase(item)) : ''}</small>`;
    }).catch(() => {
      const row = list.querySelector(`.rrow[data-id="${CSS.escape(x.id)}"] .rv`);
      if (row) row.innerHTML = '<small>–</small>';
    });
  }
  list.addEventListener('click', e => {
    if (e.target.closest('[data-more]')) {      // keep the keyboard where it was: on the first of the new rows
      const n = st.shown; st.shown += PAGE; draw();
      const r = list.querySelectorAll('.rrow a')[n]; if (r) r.focus();
      return;
    }
    const b = e.target.closest('[data-add]');
    if (!b) return;
    const row = b.closest('.rrow'), d = row._d, sl = row._slice;
    if (!d) return;
    const df = d.default, it = sl ? {id: d.id, f: sl.f, a: sl.a, m1: sl.m1, m2: sl.m2} : {id: d.id, f: df.f, a: df.a, m1: df.m1, m2: df.m2};
    const res = S.query.add(it);
    b.textContent = res === 'ok' ? 'Added ✓' : res === 'have' ? 'In the query' : res === 'full' ? 'Query full (8)' : 'Other frequency';
    b.title = res === 'freq' ? 'The query holds series of another frequency; clear it on the Query page first' : '';
  });
}

window.initPlaces = init;
if (!window.PROTO) {
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
}
})();

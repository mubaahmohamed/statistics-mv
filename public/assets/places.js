// statistics.mv: the Atolls & Islands page. Reads /places/index.json (atolls, islands and the places each series has
// values for), /search.json (series names, themes, units) and, for the rows shown, /series/<ID>/data.json.
(() => {
'use strict';
const S = window.SMV;
const {esc, plabel, titleCase} = S;
const PAGE = 40;

function init() {
  const selA = document.getElementById('pAtoll');
  if (!selA || selA.dataset.ready) return;
  selA.dataset.ready = '1';
  const selI = document.getElementById('pIsland'), chips = document.getElementById('pThemes');
  const count = document.getElementById('pCount'), list = document.getElementById('pList');
  const st = {a: 0, i: 0, t: '', shown: PAGE};
  let IX, META, ATOLL, ISL;

  Promise.all([fetch(`${S.base()}places/index.json`).then(r => r.json()), fetch(`${S.base()}search.json`).then(r => r.json())]).then(([ix, meta]) => {
    IX = ix; META = new Map(meta.map(m => [m.i, m]));
    ATOLL = new Map(ix.atolls.map(a => [a[0], {id: a[0], name: a[1], code: a[2], kind: a[3], n: a[4]}]));
    ISL = new Map(ix.islands.map(i => [i[0], {id: i[0], a: i[1], name: i[2], n: i[3]}]));
    selA.innerHTML = '<option value="">Choose…</option>' + [...ATOLL.values()].map(a =>
      `<option value="${a.id}">${esc(a.name)}${a.kind === 'atoll' && a.code.length <= 3 ? ` (${esc(a.code)})` : ''} · ${a.n}</option>`).join('');
    const m = /(?:^|[#&])a=(\d+)(?:&i=(\d+))?/.exec(window.PROTO ? '' : location.hash);
    if (m && ATOLL.has(+m[1])) { st.a = +m[1]; st.i = +m[2] || 0; }
    selA.value = st.a || '';
    islands();
    draw();
  }).catch(() => { list.innerHTML = '<div class="pempty">The list of locations could not be loaded.</div>'; });

  function dressAll() {
    S.closeDD();
    document.querySelectorAll('#pfilters .dd').forEach(d => d.remove());
    S.dress(selA, null);
    if (!selI.disabled) S.dress(selI, null);
  }
  function islands() {
    const isl = [...ISL.values()].filter(i => i.a === st.a);
    selI.innerHTML = '<option value="">All islands</option>' + isl.map(i => `<option value="${i.id}">${esc(i.name)} · ${i.n}</option>`).join('');
    selI.disabled = !isl.length;
    selI.value = st.i || '';
    dressAll();
  }
  selA.addEventListener('change', () => { st.a = +selA.value || 0; st.i = 0; st.t = ''; st.shown = PAGE; islands(); draw(); });
  selI.addEventListener('change', () => { st.i = +selI.value || 0; st.t = ''; st.shown = PAGE; dressAll(); draw(); });
  chips.addEventListener('click', e => {
    const b = e.target.closest('button[data-t]');
    if (b) { st.t = b.dataset.t; st.shown = PAGE; draw(); }
  });

  const label = (aid, iid) => (iid ? `${ISL.get(iid).name} (${ATOLL.get(aid).code})` : ATOLL.get(aid).name);
  function draw() {
    if (!window.PROTO) history.replaceState(null, '', st.a ? `#a=${st.a}${st.i ? '&i=' + st.i : ''}` : location.pathname);
    if (!st.a) { chips.innerHTML = ''; count.textContent = ''; list.innerHTML = '<div class="pempty">Choose an atoll or city to see its series.</div>'; return; }
    const here = Object.entries(IX.s).filter(([, ks]) => ks.some(([a, i]) => a === st.a && (!st.i || i === st.i)))
      .map(([id, ks]) => ({id, m: META.get(id), ks})).filter(x => x.m);
    const byT = new Map();
    here.forEach(x => byT.set(x.m.t, (byT.get(x.m.t) || 0) + 1));
    chips.innerHTML = `<button type="button" data-t="" aria-pressed="${!st.t}">All · ${here.length}</button>` +
      [...byT].sort((p, q) => q[1] - p[1]).map(([t, n]) => `<button type="button" data-t="${esc(t)}" aria-pressed="${st.t === t}">${esc(t)} · ${n}</button>`).join('');
    const rows = here.filter(x => !st.t || x.m.t === st.t).sort((p, q) => p.m.t.localeCompare(q.m.t) || p.m.n.localeCompare(q.m.n));
    const where = st.i ? label(st.a, st.i) : ATOLL.get(st.a).name;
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
    const want = st.i ? [label(st.a, st.i)] : [ATOLL.get(st.a).name];
    const a = d.places.findIndex(p => want.includes(p));
    if (a < 0) return null;
    const idx = S.indexRows(d), df = d.default, f = df.f;
    let k = `${f}|${a}|${df.m1}|${df.m2}`;
    if (!idx.has(k)) k = [...idx.keys()].find(z => z.startsWith(`${f}|${a}|`)) || [...idx.keys()].find(z => z.split('|')[1] === String(a));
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
      if (!sl || !sl.rows.length) { out.innerHTML = '<small>Figures by island: pick an island</small>'; return; }
      const pub = sl.rows.filter(r => r[3] !== 'p'), last = (pub.length ? pub : sl.rows).slice(-1)[0];
      const item = [sl.m1 ? d.m1[sl.m1][0] : '', sl.m2 ? d.m2[sl.m2][0] : ''].filter(Boolean).join(' · ');
      out.innerHTML = `<b>${S.valueHtml(last[2], d.unit)}</b><small>${esc(plabel(last[1]))}${item ? ' · ' + esc(titleCase(item)) : ''}</small>`;
    }).catch(() => {
      const row = list.querySelector(`.rrow[data-id="${CSS.escape(x.id)}"] .rv`);
      if (row) row.innerHTML = '<small>–</small>';
    });
  }
  list.addEventListener('click', e => {
    if (e.target.closest('[data-more]')) { st.shown += PAGE; draw(); return; }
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

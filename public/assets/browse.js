// statistics.mv: the browse panel on theme pages and the home page.
// The sector tree narrows the cards (or table) to a topic; Locations, Breakdown and From/To filter the whole sector,
// using /theme/<CODE>/index.json to draw the lists and each series' /series/<ID>/data.json (loaded when needed) to
// show the chosen slice on its card; Expand opens a series' chart and table inside the panel.
(() => {
'use strict';
const S = window.SMV;
const {esc, fmt, plabel, titleCase, MON} = S;

function shortPeriod(c) {                 // "Jan '88", "Q3 '26", "2026": the ends of a card chart
  let m;
  if ((m = /^(\d{4})-(\d{2})/.exec(c))) return `${MON[+m[2] - 1]} '${m[1].slice(2)}`;
  if ((m = /^(\d{4})-Q([1-4])$/.exec(c))) return `Q${m[2]} '${m[1].slice(2)}`;
  return c || '';
}
function areaChart(rows, w = 400, h = 120) {   // as area_chart() in scripts/build_pages.py; rows [[t, code, v, flag]]
  rows = rows.filter(r => r[2] != null && r[3] !== 'p');
  if (rows.length < 2) return '';
  if (rows.length > 480) { const st = rows.length / 480, last = rows[rows.length - 1]; rows = [...Array(480)].map((_, i) => rows[Math.floor(i * st)]).concat([last]); }
  const vs = rows.map(r => r[2]), lo = Math.min(Math.min(...vs), 0), hi = Math.max(...vs), span = (hi - lo) || 1;
  const xs = vs.map((_, i) => i * (w - 8) / (vs.length - 1) + 2), ys = vs.map(v => h - 2 - (v - lo) / span * (h - 10));
  const line = xs.map((x, i) => `${x.toFixed(1)},${ys[i].toFixed(1)}`).join(' '), base = h - 2 - (0 - lo) / span * (h - 10);
  return `<svg class="area" viewBox="0 0 ${w} ${h}" aria-hidden="true" focusable="false">` +
    `<polygon class="af" points="${xs[0].toFixed(1)},${base.toFixed(1)} ${line} ${xs[xs.length - 1].toFixed(1)},${base.toFixed(1)}"/>` +
    `<polyline class="al" points="${line}"/><circle class="ad" cx="${xs[xs.length - 1].toFixed(1)}" cy="${ys[ys.length - 1].toFixed(1)}" r="3.5"/></svg>` +
    `<div class="ax"><span>${esc(shortPeriod(rows[0][1]))}</span><span>${esc(shortPeriod(rows[rows.length - 1][1]))}</span></div>`;
}
const yearOf = c => +String(c).slice(0, 4);
const placeName = p => (p === 'Republic' || !p ? 'Maldives' : p);

// the slice of a series to show for the picked places, items and years: [a, m1, m2, rows in range] or null
function pickSlice(d, P, I, y0, y1) {
  const idx = S.indexRows(d), f = d.default.f, df = d.default;
  const as = P.size ? d.places.map((p, i) => P.has(placeName(p)) ? i : -1).filter(i => i >= 0) : [df.a];
  const pickM = list => list.map((m, i) => I.has(m[0]) ? i : -1).filter(i => i >= 0);
  const m1s = I.size ? pickM(d.m1) : [], m2s = I.size ? pickM(d.m2) : [];
  if (I.size && !m1s.length && !m2s.length) return null;
  const c1 = m1s.length ? m1s : [df.m1], c2 = m2s.length ? m2s : [df.m2];
  const inRange = rows => rows.filter(r => r[2] != null && yearOf(r[1]) >= y0 && yearOf(r[1]) <= y1);
  for (const a of as) for (const m1 of c1) for (const m2 of c2) {
    const rows = inRange(idx.get(`${f}|${a}|${m1}|${m2}`) || []);
    if (rows.length) return [a, m1, m2, rows];
  }
  // the picked place or item with any other breakdown (e.g. an item that is only in the second breakdown)
  for (const k of idx.keys()) {
    const [kf, a, m1, m2] = k.split('|').map((x, i) => i ? +x : x);
    if (kf !== f || !as.includes(a)) continue;
    if (I.size && !(m1s.includes(m1) || m2s.includes(m2))) continue;
    const rows = inRange(idx.get(k));
    if (rows.length) return [a, m1, m2, rows];
  }
  return null;
}

function init() {
  const box = document.getElementById('browse');
  if (!box || box.dataset.ready) return;
  box.dataset.ready = '1';
  const code = box.dataset.theme;
  const nav = box.querySelector('.snav'), cards = [...box.querySelectorAll('.bcard')], rows = [...box.querySelectorAll('#btable tbody tr')];
  const crumb = document.getElementById('bcrumb'), cnt = document.getElementById('bcount'), title = document.getElementById('btitle');
  const base = title.textContent, tot = cards.length;
  const fbox = document.getElementById('bfilters'), sx = document.getElementById('bseries');
  const parts = [box.querySelector('.bhead'), fbox, document.getElementById('bcards'), document.getElementById('btable')];
  const orig = new Map(cards.map(c => [c.dataset.id, c.innerHTML]));
  const origRow = new Map(rows.map(r => [r.dataset.id, r.innerHTML]));
  const rowOf = new Map(rows.map(r => [r.dataset.id, r]));
  const st = {cat: null, catName: '', P: new Set(), I: new Set(), y0: null, y1: null, slice: new Map(), ok: new Map(), token: 0};
  let IDX = null;

  // ---- the sector tree: a topic narrows the cards; another sector opens its own page
  const ct = nav.querySelector('.sn-t.cur');
  if (ct && nav.scrollHeight > nav.clientHeight) nav.scrollTop += ct.getBoundingClientRect().top - nav.getBoundingClientRect().top - 4;
  nav.querySelectorAll('.sn-t.cur .sn-c').forEach(d => d.addEventListener('toggle', () => {
    if (d.open) {
      nav.querySelectorAll('.sn-t.cur .sn-c[open]').forEach(o => { if (o !== d) o.open = false; });
      st.cat = d.dataset.cat; st.catName = d.querySelector('.nm').textContent;
    } else if (!nav.querySelector('.sn-t.cur .sn-c[open]')) { st.cat = null; st.catName = ''; }
    if (!sx.hidden) closeSeries();
    show();
  }));
  nav.querySelectorAll('.sn-t:not(.cur)').forEach(d => d.addEventListener('toggle', () => {
    if (!d.open) return;
    if (window.toHash) location.hash = window.toHash(d.dataset.href); else location.href = d.dataset.href + '#browse';
  }));
  crumb.addEventListener('click', e => {
    if (!e.target.matches('[data-all]')) return;
    e.preventDefault();
    nav.querySelectorAll('.sn-c[open]').forEach(o => { o.open = false; });
    st.cat = null; show();
  });

  // ---- cards or table, and the CSV of what is shown
  const vb = document.getElementById('bview');
  vb.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    vb.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', x === b));
    const t = b.dataset.v === 'table';
    document.getElementById('bcards').hidden = t; document.getElementById('btable').hidden = !t;
  });
  document.getElementById('bcsv').addEventListener('click', () => {
    const q = v => /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
    const out = [['Series ID', 'Series', 'Topic', 'Location', 'Breakdown', 'Latest value', 'Unit', 'Period', 'Change', 'Frequency', 'Source'].join(',')];
    rows.filter(r => !r.hidden).forEach(r => {
      const td = r.querySelectorAll('td'), sl = st.slice.get(r.dataset.id);
      out.push([r.dataset.id, td[0].querySelector('a').textContent, td[0].querySelector('small').textContent.split(' · ')[0],
        sl ? sl.place : '', sl ? titleCase(sl.item) : '',
        td[1].textContent.replace(/,/g, '').replace('−', '-'), td[2].textContent, td[3].textContent,
        td[4].textContent.replace('▲ ', '+').replace('▼ ', '-').replace('■ ', ''), td[5].textContent, td[6].textContent].map(q).join(','));
    });
    S.download(out.join('\n') + '\n', (title.textContent.replace(/[^A-Za-z0-9]+/g, '-') || 'series') + '.csv');
  });

  const yearsCut = () => !!IDX && (st.y0 > IDX.Y0 || st.y1 < IDX.Y1);
  const filtered = () => !!(st.P.size || st.I.size || yearsCut());
  function show() {
    const flt = filtered();
    let n = 0;
    for (const c of cards) {
      const id = c.dataset.id, inCat = !st.cat || c.dataset.cat === st.cat, ok = !flt || st.ok.get(id) === true;
      c.hidden = !(inCat && ok);
      if (rowOf.has(id)) rowOf.get(id).hidden = c.hidden;
      if (!c.hidden) n++;
    }
    title.textContent = st.cat ? st.catName : base;
    crumb.innerHTML = st.cat ? `<a href="#" data-all>${esc(base)}</a> › ${esc(st.catName)}` : esc(base);
    const what = [...st.P, ...st.I].map(titleCase), more = what.length > 3 ? ` and ${what.length - 3} more` : '';
    const sel = what.slice(0, 3).join(', ') + more + (yearsCut() ? `${what.length ? ', ' : ''}${st.y0}–${st.y1}` : '');
    cnt.textContent = (st.cat ? `${n} series in this topic · close it on the left to see all ${flt ? '' : tot}`.trim() :
      flt ? `${n} of ${tot} series` : `${tot} series · open a topic on the left to narrow down`) + (flt ? ` · ${sel}` : '');
  }

  // ---- Locations, Breakdown, From and To across the sector
  fetch(`${S.base()}theme/${code}/index.json`).then(r => (r.ok ? r.json() : Promise.reject(r.status))).then(ix => {
    IDX = ix;
    const ys = Object.values(ix.s).map(x => x.y).filter(Boolean);
    ix.Y0 = Math.min(...ys.map(y => y[0])); ix.Y1 = Math.max(...ys.map(y => y[1]));
    st.y0 = ix.Y0; st.y1 = ix.Y1;
    renderFilters();
  }).catch(() => {});

  function renderFilters() {
    const ix = IDX, years = [];
    for (let y = ix.Y0; y <= ix.Y1; y++) years.push(y);
    const msel = (k, label, list) => list.length < 2 ? '' :
      `<label>${label}<select data-k="${k}">${list.map((x, i) => `<option value="${i}">${esc(titleCase(x))}</option>`).join('')}</select></label>`;
    fbox.innerHTML = msel('bP', 'Locations', ix.places) + msel('bI', 'Breakdown', ix.items) +
      `<label>From<select data-k="by0">${years.map(y => `<option${y === st.y0 ? ' selected' : ''}>${y}</option>`).join('')}</select></label>` +
      `<label>To<select data-k="by1">${years.map(y => `<option${y === st.y1 ? ' selected' : ''}>${y}</option>`).join('')}</select></label>` +
      (filtered() ? '<button type="button" class="freset" data-reset>Reset filters</button>' : '');
    fbox.hidden = false;
    S.closeDD();
    for (const sel of fbox.querySelectorAll('select')) {
      const k = sel.dataset.k;
      if (k === 'bP' || k === 'bI') {
        const set = k === 'bP' ? st.P : st.I, list = k === 'bP' ? ix.places : ix.items;
        S.dress(sel, {
          checked: new Set(list.map((x, i) => (set.has(x) ? i : -1)).filter(i => i >= 0)),
          toggle: (v, on) => { if (on) set.add(list[v]); else set.delete(list[v]); apply(); },
          all: () => { list.forEach(x => set.add(x)); apply(); },
          clear: () => { set.clear(); apply(); },
          note: '', empty: k === 'bP' ? 'All locations' : 'All items',
        });
      } else S.dress(sel, null);
    }
  }
  fbox.addEventListener('change', e => {
    const k = e.target.dataset.k;
    if (k !== 'by0' && k !== 'by1') return;
    if (k === 'by0') st.y0 = +e.target.value; else st.y1 = +e.target.value;
    if (st.y0 > st.y1) { if (k === 'by0') st.y1 = st.y0; else st.y0 = st.y1; }
    apply();
  });
  fbox.addEventListener('click', e => {
    if (!e.target.closest('[data-reset]')) return;
    st.P.clear(); st.I.clear(); st.y0 = IDX.Y0; st.y1 = IDX.Y1; apply();
  });

  async function apply() {
    const token = ++st.token;
    renderFilters();
    if (!filtered()) {                      // back to the published cards
      for (const c of cards) c.innerHTML = orig.get(c.dataset.id);
      for (const r of rows) r.innerHTML = origRow.get(r.dataset.id);
      st.slice.clear(); show(); return;
    }
    const ix = IDX, want = [];
    for (const c of cards) {
      const id = c.dataset.id, x = ix.s[id];
      const ok = !!x && (!st.P.size || x.p.some(i => st.P.has(ix.places[i]))) &&
        (!st.I.size || x.m.some(i => st.I.has(ix.items[i]))) && !!x.y && x.y[1] >= st.y0 && x.y[0] <= st.y1;
      st.ok.set(id, ok);
      if (ok) want.push(id);
    }
    show();
    cnt.textContent = `Loading the values of ${want.length} series…`;
    await Promise.all(want.map(id => S.loadSeries(id).then(d => {
      if (token !== st.token) return;
      const sl = pickSlice(d, st.P, st.I, st.y0, st.y1);
      st.ok.set(id, !!sl);
      if (sl) drawCard(id, d, sl);
    }).catch(() => st.ok.set(id, false))));
    if (token === st.token) show();
  }

  function drawCard(id, d, [a, m1, m2, rs]) {
    const c = cards.find(x => x.dataset.id === id), r = rowOf.get(id), unit = d.unit || '';
    const pub = rs.filter(x => x[3] !== 'p'), use = pub.length ? pub : rs, last = use[use.length - 1], prev = use[use.length - 2];
    const place = d.places.length > 1 || st.P.size ? placeName(d.places[a]) : '';
    const item = [m1 && d.m1[m1] ? d.m1[m1][0] : '', m2 && d.m2[m2] ? d.m2[m2][0] : ''].filter(x => x && x !== 'All').join(' · ');
    st.slice.set(id, {f: d.default.f, a, m1, m2, place, item});
    const [ch, cls] = prev ? S.change(last[2], prev[2], unit) : ['', ''];
    const pct = unit.trim() === '%';
    const bits = [pct ? '' : unit, place, titleCase(item), plabel(last[1])].filter(Boolean);
    c.innerHTML = orig.get(id);
    c.querySelector('.bc-v').innerHTML = `<b>${fmt(last[2])}${pct ? '%' : ''}</b> <small>${esc(bits.join(' · '))}</small>`;
    c.querySelector('.bc-d').innerHTML = ch ? `<span class="${cls}">${esc(ch)}</span> vs ${esc(plabel(prev[1]))}` : '&nbsp;';
    c.querySelector('.bc-f').innerHTML = areaChart(rs);
    if (r) {
      r.innerHTML = origRow.get(id);
      const td = r.querySelectorAll('td');
      if (place || item) td[0].querySelector('small').textContent += ' · ' + titleCase([place, item].filter(Boolean).join(' · '));
      td[1].textContent = fmt(last[2]); td[3].textContent = plabel(last[1]);
      td[4].innerHTML = `<span class="${cls}">${esc(ch)}</span>`;
    }
  }

  // ---- Expand: the series' chart and table inside the panel
  box.addEventListener('click', e => {
    const x = e.target.closest('.bc-x');
    if (!x) return;
    e.preventDefault(); e.stopPropagation();
    openSeries(x.dataset.id, true);
  });
  let scrollBack = 0;
  async function openSeries(id, push) {
    const c = cards.find(x => x.dataset.id === id);
    if (!c) return;
    if (sx.hidden) scrollBack = scrollY;
    const name = c.querySelector('h3 a').textContent, cat = c.querySelector('.bc-c').textContent;
    const src = c.querySelector('.bc-m span').textContent, full = `/series/${id}/`;
    if (sx.hidden) parts.forEach(p => { p.dataset.was = p.hidden ? '1' : ''; p.hidden = true; });
    sx.hidden = false;
    sx.innerHTML = `<div class="crumbs"><a href="#" data-back>${esc(base)}</a> › ${esc(cat)}</div>
<div class="bhead"><div><h2 class="sxh">${esc(name)}</h2><p class="lede2 sxs">${esc(src)}</p></div>
<div class="btools"><button type="button" data-addq>Add to query</button><a class="sxfull" href="${full}">Full page ›</a>
<div class="seg" id="sxview"><button type="button" data-v="chart" aria-pressed="true">Chart</button><button type="button" data-v="table" aria-pressed="false">Table</button></div></div></div>
<div class="sxchart"><div class="viz-ctl" id="ctl"></div><div class="lines" id="lines"></div>
<div class="viz" id="sxviz" role="img" aria-label="Chart of ${esc(name)}; the values are in the table view"><div class="msg">Loading…</div></div></div>
<div class="sxtable" hidden><p class="lede2" id="vnote"></p><div class="vtable" id="vtable"></div></div>
<p class="sxnote" role="status"></p>
<button type="button" class="sxback" data-back>‹ Back to all series</button>`;
    if (push && !window.PROTO) history.pushState({sx: id}, '', '#s=' + encodeURIComponent(id));
    box.scrollIntoView({block: 'start'});
    let d;
    try { d = await S.loadSeries(id); } catch (err) { sx.querySelector('.msg').textContent = 'The chart could not be loaded.'; return; }
    if (sx.hidden || !document.getElementById('sxviz')) return;
    sx.querySelector('.sxs').textContent = [src, d.unit].filter(Boolean).join(' · ');
    const sl = st.slice.get(id);
    sx._viz = new S.Viz(document.getElementById('sxviz'), d, sl ? {f: sl.f, a: sl.a, m1: sl.m1, m2: sl.m2} : null, sx);
  }
  function closeSeries(pop) {
    if (sx.hidden) return;
    S.closeDD();
    sx.hidden = true; sx.innerHTML = ''; sx._viz = null;
    parts.forEach(p => { p.hidden = p.dataset.was === '1'; });
    if (!pop && !window.PROTO && /^#s=/.test(location.hash)) history.pushState({}, '', location.pathname + location.search);
    scrollTo(0, scrollBack);
  }
  sx.addEventListener('click', e => {
    if (e.target.closest('[data-back]')) { e.preventDefault(); closeSeries(); return; }
    const v = e.target.closest('#sxview button');
    if (v) {
      sx.querySelectorAll('#sxview button').forEach(b => b.setAttribute('aria-pressed', b === v));
      const t = v.dataset.v === 'table';
      sx.querySelector('.sxchart').hidden = t; sx.querySelector('.sxtable').hidden = !t;
      return;
    }
    if (e.target.closest('[data-addq]') && sx._viz) {
      const z = sx._viz, L = z.lines[z.active];
      const res = S.query.add({id: z.d.id, f: z.f, a: L.a, m1: L.m1, m2: L.m2});
      const note = sx.querySelector('.sxnote');
      note.innerHTML = res === 'full' ? 'The query already holds 8 series. <a href="/query/">Open the query</a> to remove some.' :
        res === 'freq' ? 'The query holds series of another frequency. <a href="/query/">Open the query</a> to clear it first.' :
        `${res === 'have' ? 'Already in' : 'Added to'} the query: ${esc(titleCase(z.d.name))}${z.many ? ' · ' + esc(z.label(L)) : ''}. <a href="/query/">Open the query ›</a>`;
    }
  });
  if (!window.PROTO) {
    addEventListener('popstate', () => {
      const m = /^#s=(.+)$/.exec(location.hash);
      if (m) openSeries(decodeURIComponent(m[1]), false); else closeSeries(true);
    });
    const m = /^#s=(.+)$/.exec(location.hash);
    if (m) openSeries(decodeURIComponent(m[1]), false);
  }
  show();
}

window.initBrowse = init;
if (!window.PROTO) {
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
}
})();

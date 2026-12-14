// /errors/: the register of reported errors. The table starts from the snapshot the build saved (#esnap) and is
// refreshed from /api/reports (functions/api/reports/); "Read the report" shows a report here, from /api/reports/<n>.
// Reports are kept as GitHub issues in the background; visitors never see GitHub.
(() => {
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const ORDER = ['Open', 'Under review', 'Confirmed', 'Fixed', 'Not an error'];
  const day = d => d ? new Date(d + 'T00:00:00Z').toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'}) : '—';
  function init() {
    const body = document.getElementById('eBody');
    if (!body) return;
    const snapEl = document.getElementById('esnap'), st = document.getElementById('eStatus'), q = document.getElementById('eQ');
    const note = document.getElementById('eNote'), stat = document.getElementById('estat');
    let rows = [];
    try { rows = JSON.parse(snapEl.textContent); } catch (e) {}
    let source = snapEl.dataset.when ? `List as of ${day(snapEl.dataset.when)}.` : '';
    function draw() {
      const want = st.value, text = q.value.trim().toLowerCase();
      const shown = rows.filter(r => (!want || r.s === want) && (!text || r.t.toLowerCase().includes(text)));
      const id = t => (t.match(/^([A-Z]{3}\.\d+\.\d+)/) || [])[1];
      body.innerHTML = shown.length ? shown.map(r => {
        const sid = id(r.t), name = sid ? r.t.slice(sid.length).trim() : r.t;
        return `<tr id="r${r.n}"><td class="n">${r.n}</td><td class="s">${sid ? `<a href="/series/${esc(sid)}/">${esc(name)}</a> <small class="u">${esc(sid)}</small>` : esc(name)}<br><button type="button" class="elink" data-n="${r.n}" aria-expanded="false" aria-controls="rd${r.n}">Read the report ›</button></td>` +
          `<td><span class="es es-${r.s.replace(/ /g, '-').toLowerCase()}">${esc(r.s)}</span></td><td>${day(r.c)}</td><td>${day(r.d)}</td><td>${r.x ? day(r.x) : '—'}</td></tr>` +
          `<tr class="edet" id="rd${r.n}" hidden><td></td><td colspan="5"></td></tr>`;
      }).join('') : `<tr><td colspan="6" class="s eempty">${rows.length ? 'No reports match these filters.' : 'No errors have been reported yet.'}</td></tr>`;
      const n = {}; rows.forEach(r => n[r.s] = (n[r.s] || 0) + 1);
      stat.innerHTML = `<span><b>${rows.length}</b> reported</span>` + ORDER.map(s => `<span><b>${n[s] || 0}</b> ${s.toLowerCase()}</span>`).join('');
      note.textContent = source;
    }
    st.addEventListener('change', draw); q.addEventListener('input', draw);
    draw();
    // one report, shown under its row
    const cache = {};
    const para = t => esc(t).replace(/\n/g, '<br>');
    async function show(n, scroll) {
      const btn = body.querySelector(`button[data-n="${n}"]`), tr = document.getElementById('rd' + n);
      if (!btn || !tr) return;
      if (!tr.hidden && !scroll) { tr.hidden = true; btn.setAttribute('aria-expanded', 'false'); btn.textContent = 'Read the report ›'; return; }
      tr.hidden = false; btn.setAttribute('aria-expanded', 'true'); btn.textContent = 'Hide the report';
      const cell = tr.lastElementChild;
      if (scroll) tr.previousElementSibling.scrollIntoView({block: 'center'});
      if (!cache[n]) {
        cell.innerHTML = '<p class="u">Loading the report…</p>';
        try {
          const r = await fetch('/api/reports/' + n);
          if (!r.ok) throw new Error(r.status);
          cache[n] = await r.json();
        } catch (e) { cell.innerHTML = '<p class="u">The report could not be loaded just now. Please try again later.</p>'; return; }
      }
      const d = cache[n];
      cell.innerHTML = `<dl class="meta edl">${d.kind ? `<dt>Type of error</dt><dd>${para(d.kind)}</dd>` : ''}${d.period ? `<dt>Period</dt><dd>${para(d.period)}</dd>` : ''}` +
        `<dt>What looks wrong</dt><dd>${para(d.problem || '—')}</dd>` +
        `${d.correct && d.correct !== '(not given)' ? `<dt>Correct figure</dt><dd>${para(d.correct)}</dd>` : ''}` +
        (d.replies || []).map(x => `<dt>Reply, ${day(x.d)}</dt><dd>${para(x.text)}</dd>`).join('') + '</dl>';
    }
    body.addEventListener('click', ev => { const b = ev.target.closest('button[data-n]'); if (b) show(b.dataset.n); });
    const fromHash = () => { const m = location.hash.match(/^#r(\d+)$/); if (m) show(m[1], true); };
    window.addEventListener('hashchange', fromHash);
    (async () => {                       // live refresh
      try {
        const r = await fetch('/api/reports');
        if (!r.ok) throw new Error(r.status);
        rows = await r.json(); source = '';
      } catch (e) {
        source = (source ? source + ' ' : '') + 'The latest status could not be loaded just now.';
      }
      draw(); fromHash();
    })();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
  window.initErrors = init;
})();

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
        return `<tr id="r${r.n}"><td class="n">${r.n}</td><td class="s">${sid ? `<a href="/series/${esc(sid)}/">${esc(name)}</a> <small class="u">${esc(sid)}</small>` : esc(name)}<small class="ewhen">Reported ${day(r.c)}${r.x ? ` · closed ${day(r.x)}` : ''}</small><button type="button" class="elink" data-n="${r.n}" aria-expanded="false" aria-controls="rd${r.n}">Read the report ›</button></td>` +
          `<td><span class="es es-${r.s.replace(/ /g, '-').toLowerCase()}">${esc(r.s)}</span></td><td>${day(r.c)}</td><td>${day(r.d)}</td><td>${r.x ? day(r.x) : '—'}</td></tr>` +
          `<tr class="edet" id="rd${r.n}" hidden><td></td><td colspan="5"></td></tr>`;
      }).join('') : `<tr><td colspan="6" class="s eempty">${rows.length ? 'No reports match these filters.' : 'No errors have been reported yet.'}</td></tr>`;
      const n = {}; rows.forEach(r => n[r.s] = (n[r.s] || 0) + 1);
      stat.innerHTML = `<span><b>${rows.length}</b> reported</span>` + ORDER.map(s => `<span><b>${n[s] || 0}</b> ${s.toLowerCase()}</span>`).join('');
      note.textContent = source;
    }
    // the Status filter as the site's picker (picker.js), with the meaning of each status
    if (window.smvPicker && !st.classList.contains('dd-native')) window.smvPicker(st, [
      {value: '', name: 'All statuses', hint: 'Every report', icon: '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>'},
      {value: 'Open', name: 'Open', hint: 'Reported, not yet looked at', icon: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/>'},
      {value: 'Under review', name: 'Under review', hint: 'Being checked against the original source', icon: '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>'},
      {value: 'Confirmed', name: 'Confirmed', hint: 'The figure is wrong here; a correction is on the way', icon: '<path d="M12 3 2.5 20h19L12 3Z"/><path d="M12 10v4M12 17h.01"/>'},
      {value: 'Fixed', name: 'Fixed', hint: 'Corrected on the site', icon: '<circle cx="12" cy="12" r="9"/><path d="m8 12.5 2.7 2.7L16 9.8"/>'},
      {value: 'Not an error', name: 'Not an error', hint: 'The figure matches the original source', icon: '<circle cx="12" cy="12" r="9"/><path d="m9 9 6 6M15 9l-6 6"/>'}],
      {minWidth: 300, label: 'Status'});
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

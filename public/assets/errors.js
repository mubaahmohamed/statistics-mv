// /errors/: the register of reported errors. Reports are GitHub issues whose title starts with "Data error: ".
// The table starts from the snapshot the build saved (#esnap) and is refreshed live from the GitHub API.
(() => {
  const REPO = 'mubaahmohamed/statistics-mv', PREFIX = 'Data error: ';
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const ORDER = ['Open', 'Under review', 'Confirmed', 'Fixed', 'Not an error'];
  // one GitHub issue -> the row the build writes too (report_row() in scripts/build_pages.py)
  function row(i) {
    const labels = (i.labels || []).map(l => (l.name || '').toLowerCase());
    let s;
    if (i.state === 'closed') s = i.state_reason === 'not_planned' || labels.includes('not an error') ? 'Not an error' : 'Fixed';
    else s = labels.includes('confirmed') ? 'Confirmed' : (i.comments || i.assignee ? 'Under review' : 'Open');
    return {n: i.number, t: i.title.slice(PREFIX.length), u: i.html_url, s, c: i.created_at.slice(0, 10),
      d: i.updated_at.slice(0, 10), x: (i.closed_at || '').slice(0, 10)};
  }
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
        return `<tr><td class="n">${r.n}</td><td class="s">${sid ? `<a href="/series/${esc(sid)}/">${esc(name)}</a> <small class="u">${esc(sid)}</small>` : esc(name)}<br><a class="u" href="${esc(r.u)}" target="_blank" rel="noopener">Read the report ›</a></td>` +
          `<td><span class="es es-${r.s.replace(/ /g, '-').toLowerCase()}">${esc(r.s)}</span></td><td>${day(r.c)}</td><td>${day(r.d)}</td><td>${r.x ? day(r.x) : '—'}</td></tr>`;
      }).join('') : `<tr><td colspan="6" class="s eempty">${rows.length ? 'No reports match these filters.' : 'No errors have been reported yet.'}</td></tr>`;
      const n = {}; rows.forEach(r => n[r.s] = (n[r.s] || 0) + 1);
      stat.innerHTML = `<span><b>${rows.length}</b> reported</span>` + ORDER.map(s => `<span><b>${n[s] || 0}</b> ${s.toLowerCase()}</span>`).join('');
      note.textContent = source;
    }
    st.addEventListener('change', draw); q.addEventListener('input', draw);
    draw();
    (async () => {                       // live refresh (60 requests an hour per visitor without a token)
      try {
        let all = [];
        for (let p = 1; p <= 10; p++) {
          const r = await fetch(`https://api.github.com/repos/${REPO}/issues?state=all&per_page=100&page=${p}`, {headers: {Accept: 'application/vnd.github+json'}});
          if (!r.ok) throw new Error(r.status);
          const got = await r.json();
          all = all.concat(got.filter(i => !i.pull_request && i.title.startsWith(PREFIX)).map(row));
          if (got.length < 100) break;
        }
        rows = all; source = 'Live from GitHub.';
      } catch (e) {
        source = (source ? source + ' ' : '') + 'The live status could not be loaded just now.';
      }
      draw();
    })();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
  window.initErrors = init;
})();

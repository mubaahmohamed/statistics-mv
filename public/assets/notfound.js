// The "page not found" page (404.html, scripts/build_pages.py): shows the address that was asked for, puts its words in
// the search box, and suggests up to five series from /search.json: the series whose ID is in the address first
// (IDs never change), then the ones whose names share the most words with it.
(() => {
  const box = document.getElementById('nfsug');
  if (!box) return;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  let path = location.pathname;
  try { path = decodeURIComponent(path); } catch (e) {}
  const where = document.getElementById('nfpath');
  if (where && path && path !== '/404.html') where.textContent = path.length > 80 ? path.slice(0, 77) + '…' : path;
  const STOP = new Set(['series', 'theme', 'themes', 'page', 'pages', 'html', 'htm', 'php', 'index', 'www', 'statistics', 'the', 'and', 'for', 'data']);
  const id = ((path.match(/\b[a-z]{3}\.\d{1,3}\.\d{3}\b/i) || [])[0] || '').toUpperCase();
  const words = [...new Set(path.toLowerCase().replace(/\b[a-z]{3}\.\d{1,3}\.\d{3}\b/g, ' ').split(/[^a-z0-9]+/).filter(w => w.length > 2 && !STOP.has(w) && !/^\d+$/.test(w)))];
  const q = document.querySelector('.nfsearch input[name=q]');
  if (q && words.length) q.value = words.join(' ');
  if (!id && !words.length) return;
  fetch('/search.json').then(r => r.ok ? r.json() : []).then(list => {
    const score = s => {
      if (id && s.i === id) return 1000;
      if (id && s.i.startsWith(id.slice(0, 7))) return 50;          // the same table
      const name = s.n.toLowerCase(), more = `${s.t} ${s.c}`.toLowerCase();
      return words.reduce((t, w) => t + (name.includes(w) ? 10 : more.includes(w) ? 3 : 0), 0);
    };
    const top = list.map(s => [score(s), s]).filter(x => x[0] > 0).sort((a, b) => b[0] - a[0]).slice(0, 5).map(x => x[1]);
    if (!top.length) return;
    box.querySelector('ul').innerHTML = top.map(s => `<li><a href="/series/${esc(s.i)}/">${esc(s.n)}</a><small>${esc(s.t)} · ${esc(s.f || '')}${s.r ? ' · ' + esc(s.r) : ''}</small></li>`).join('');
    box.hidden = false;
  }).catch(() => {});
})();

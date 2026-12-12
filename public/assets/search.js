// statistics.mv: search over every series, in the browser. Reads /search.json (scripts/build_pages.py):
//   [{i: ID, n: name, t: theme, c: category, u: unit, f: frequency, r: range, v: latest value, k: other words}]
(() => {
'use strict';
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const norm = s => s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
const stem = w => w.length > 3 ? w.replace(/(ies)$/, 'y').replace(/(es|s)$/, '') : w;
const SYN = {tourist: ['tourism'], gdp: ['domestic product'], fish: ['catch', 'tuna'], inflation: ['consumer price'],
  cpi: ['consumer price'], people: ['population'], money: ['monetary']};    // count less than the word itself
let index = [];

function score(item, words) {
  let total = 0;
  for (const w of words) {
    let best = 0;
    for (const [a, f] of [[w, 1], ...(SYN[w] || []).map(s => [s, 0.6])]) {
      let s = 0;
      if (item.id.startsWith(a)) s = 12;
      else if (item.n.includes(a)) s = item.n.startsWith(a) ? 11 : item.n.includes(' ' + a) ? 10 : 8;
      else if (item.tc.includes(a)) s = 5;
      else if (item.k.includes(a)) s = 2;
      best = Math.max(best, s * f);
    }
    if (!best) return 0;                  // every word must match somewhere
    total += best;
  }
  return total;
}
function mark(text, words) {
  let out = esc(text);
  for (const w of words) if (w.length > 1) {
    out = out.replace(new RegExp(`(${w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'ig'), '<mark>$1</mark>');
  }
  return out;
}
function run(q) {
  const box = document.getElementById('results'), count = document.getElementById('scount');
  const words = norm(q).split(/[^a-z0-9.]+/).filter(Boolean).map(stem);
  if (!words.length) { box.innerHTML = ''; count.textContent = `${index.length} series. Type a word, a topic or a series ID.`; return; }
  const hits = index.map(x => [score(x, words), x]).filter(h => h[0] > 0).sort((a, b) => b[0] - a[0] || a[1].n.length - b[1].n.length || a[1].i.localeCompare(b[1].i));
  count.textContent = hits.length ? `${hits.length} series found${hits.length > 60 ? '; the first 60 are shown' : ''}.` :
    'Nothing found. Try fewer or simpler words, or browse the themes.';
  box.innerHTML = hits.slice(0, 60).map(([, x]) =>
    `<a href="/series/${esc(x.i)}/"><b>${mark(x.n0, words)}</b><small>${esc(x.t)} › ${esc(x.c)} · ${esc(x.f)} ${esc(x.r)}${x.v ? ` · latest ${esc(x.v)}` : ''} · ${esc(x.i)}</small></a>`).join('');
}

document.addEventListener('DOMContentLoaded', () => {
  const input = document.getElementById('sq'), form = document.getElementById('sform');
  const q0 = new URLSearchParams(location.search).get('q') || '';
  input.value = q0;
  fetch('/search.json').then(r => r.json()).then(list => {
    index = list.map(x => ({...x, n0: x.n, id: norm(x.i), n: norm(x.n), tc: norm(`${x.t} ${x.c} ${x.u}`), k: norm(x.k)}));
    run(q0);
  }).catch(() => { document.getElementById('scount').textContent = 'Search could not be loaded. Browse the themes instead.'; });
  let timer;
  input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => {
    run(input.value);
    history.replaceState(null, '', input.value ? `?q=${encodeURIComponent(input.value)}` : location.pathname);
  }, 120); });
  form.addEventListener('submit', e => { e.preventDefault(); run(input.value); });
  input.focus();
});
})();

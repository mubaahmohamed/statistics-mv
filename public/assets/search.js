// statistics.mv: search over every series, in the browser. Reads /search.json (scripts/build_pages.py):
//   [{i: ID, n: name, t: theme, c: category, u: unit, f: frequency, r: range, v: latest value, k: other words}]
(() => {
'use strict';
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const norm = s => s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
// a word's stem, short enough to be found in both its singular and plural: vacancy/vacancies -> vacanc,
// rates -> rate, boxes -> box, prices -> price
const stem = w => w.length <= 3 || /\d/.test(w) ? w : w.replace(/ies$|y$/, '').replace(/(s|x|z|ch|sh)es$/, '$1').replace(/([^su])s$/, '$1');
// other words a search word also finds, counting less than the word itself
const SYN = Object.fromEntries(Object.entries({tourist: ['tourism'], gdp: ['domestic product'], fish: ['catch', 'tuna'],
  inflation: ['consumer price'], cpi: ['consumer price'], people: ['population'], money: ['monetary'],
  crime: ['offence', 'offender', 'police'], unemployment: ['labour force', 'job'], job: ['employment', 'vacanc'],
  hospital: ['inpatient', 'outpatient'], weather: ['rainfall', 'temperature', 'climate'], salary: ['wage'], wage: ['salar']})
  .map(([k, v]) => [stem(k), v]));
const PAGE = 60;
let index = [], shown = PAGE;

// a short word (one or two letters) only at the start of a word; a longer one anywhere
const has = (text, a) => (a.length > 2 ? text.includes(a) : (' ' + text).includes(' ' + a));
// the word whole, or its plural, not the start of a longer one ("fish" in Fish Catch, not in Fishermen)
const whole = (text, a) => new RegExp(`(^|[^a-z0-9])${a.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(s|es|y|ies)?([^a-z0-9]|$)`).test(text);
function score(item, words) {
  let total = 0;
  for (const w of words) {
    let best = 0;
    for (const [a, f] of [[w, 1], ...(SYN[w] || []).map(s => [s, 0.6])]) {
      let s = 0;
      if (item.id.startsWith(a)) s = 12;
      else if (has(item.n, a)) s = (item.n.startsWith(a) ? 11 : item.n.includes(' ' + a) ? 10 : 8) + (whole(item.n, a) ? 0.5 : 0);
      else if (has(item.tc, a)) s = 5;
      else if (has(item.k, a)) s = 2;
      best = Math.max(best, s * f);
    }
    if (!best) return 0;                  // every word must match somewhere
    total += best;
  }
  return total;
}
// highlight each word found, from where it starts to the end of the word it is in, whatever its accents
// ("male" marks "Malé", "rate" marks "Rates")
function mark(text, words) {
  let n = '';
  const at = [];                          // at[i]: the index in text of the i-th character of n
  for (let i = 0; i < text.length; i++) { const c = norm(text[i]); for (const _ of c) at.push(i); n += c; }
  at.push(text.length);
  const on = new Array(text.length).fill(false);
  for (const w of words) {
    if (w.length < 2) continue;
    const re = new RegExp(`(?:^|[^a-z0-9])(${w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}[a-z0-9]*)`, 'g');
    for (let m; (m = re.exec(n));) {
      const s = m.index + m[0].length - m[1].length;
      for (let i = at[s]; i < at[s + m[1].length]; i++) on[i] = true;
      re.lastIndex = s + m[1].length;
    }
  }
  let out = '';
  for (let i = 0; i < text.length; i++) {
    if (on[i] && !on[i - 1]) out += '<mark>';
    out += esc(text[i]);
    if (on[i] && !on[i + 1]) out += '</mark>';
  }
  return out;
}
function run(q) {
  const box = document.getElementById('results'), count = document.getElementById('scount');
  const words = norm(q).split(/[^a-z0-9.]+/).map(w => w.replace(/^\.+|\.+$/g, '')).filter(Boolean).map(stem);
  if (!words.length) { box.innerHTML = ''; count.textContent = `${index.length} series. Type a word, a topic, a place or a series ID.`; return; }
  const hits = index.map(x => [score(x, words), x]).filter(h => h[0] > 0).sort((a, b) => b[0] - a[0] || a[1].n.length - b[1].n.length || a[1].i.localeCompare(b[1].i));
  count.textContent = hits.length ? `${hits.length} series found.` : 'Nothing found. Try fewer or simpler words.';
  box.innerHTML = hits.slice(0, shown).map(([, x]) =>
    `<a href="/series/${esc(x.i)}/"><b>${mark(x.n0, words)}</b><small>${esc(x.t)} › ${esc(x.c)} · ${esc(x.f)}${x.v ? ` · latest ${esc(x.v)}` : ''}</small></a>`).join('') +
    (hits.length > shown ? `<button type="button" class="pmore" data-more>Show all ${hits.length}</button>` :
      hits.length ? '' : '<p class="snone">Browse the <a href="/#themes">themes</a>, or find a place on <a href="/places/">Atolls &amp; Islands</a>.</p>');
}

document.addEventListener('DOMContentLoaded', () => {
  const input = document.getElementById('sq'), form = document.getElementById('sform'), box = document.getElementById('results');
  const q0 = new URLSearchParams(location.search).get('q') || '';
  input.value = q0;
  fetch('/search.json').then(r => r.json()).then(list => {
    index = list.map(x => ({...x, n0: x.n, id: norm(x.i), n: norm(x.n), tc: norm(`${x.t} ${x.c} ${x.u}`), k: norm(x.k)}));
    run(q0);
  }).catch(() => { document.getElementById('scount').textContent = 'Search could not be loaded. Browse the themes instead.'; });
  const go = () => {
    shown = PAGE; run(input.value);
    history.replaceState(null, '', input.value ? `?q=${encodeURIComponent(input.value)}` : location.pathname);
  };
  let timer;
  input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(go, 120); });
  form.addEventListener('submit', e => { e.preventDefault(); clearTimeout(timer); go(); });
  box.addEventListener('click', e => {           // the rest of the results; the keyboard goes to the first new one
    if (!e.target.closest('[data-more]')) return;
    const n = shown; shown = Infinity; run(input.value);
    const a = box.querySelectorAll('a')[n]; if (a) a.focus();
  });
  input.focus();
});
})();

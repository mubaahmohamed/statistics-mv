// The site's social media links (footer, every page: #fsocial) and the home page's sponsored cards (#promo): up to
// three square cards in a carousel. Both are managed in the admin portal ("Home ads & social links") and read from
// /api/promo (functions/api/promo.js), kept in this browser for 10 minutes. In the prototype they come from the
// sample kept in this browser ('promoDemo'), which the prototype's admin portal edits (admin-promo.js).
(() => {
  const KEY = 'promoDemo', CACHE = 'promoCache', TTL = 10 * 60e3, MAX = 3, EVERY = 6000;
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const NAMES = {facebook: 'Facebook', x: 'X', instagram: 'Instagram', linkedin: 'LinkedIn'};
  const ICONS = {
    facebook: '<path fill="currentColor" d="M13.5 21v-7.5h2.6l.4-3h-3V8.6c0-.9.3-1.5 1.5-1.5h1.6V4.4a21 21 0 0 0-2.3-.1c-2.3 0-3.8 1.4-3.8 3.9v2.3H7.9v3h2.6V21z"/>',
    x: '<path fill="currentColor" d="M17.8 3.5h2.9l-6.4 7.3L21.8 20.5h-5.9l-4.6-6-5.3 6H3.1l6.8-7.8L2.7 3.5h6l4.2 5.5zm-1 15.3h1.6L7.3 5.1H5.6z"/>',
    instagram: '<rect x="3.5" y="3.5" width="17" height="17" rx="5" fill="none" stroke="currentColor" stroke-width="1.9"/><circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="1.9"/><circle cx="17.3" cy="6.7" r="1.2" fill="currentColor"/>',
    linkedin: '<path fill="currentColor" d="M4.2 8.6h3.4V20H4.2zM5.9 3.2a2 2 0 1 1 0 4 2 2 0 0 1 0-4M9.6 8.6h3.3v1.6h.05c.46-.87 1.58-1.8 3.26-1.8 3.5 0 4.14 2.3 4.14 5.3V20h-3.4v-5.6c0-1.34-.03-3.06-1.86-3.06-1.87 0-2.15 1.46-2.15 2.96V20H9.6z"/>',
  };
  const icon = k => `<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false">${ICONS[k]}</svg>`;
  const day = () => new Date(Date.now() + 5 * 3600e3).toISOString().slice(0, 10);

  // a quote about statistics fills the box when fewer than three adverts are live (and the whole box when none is):
  // one a day, in turn. Only quotes whose source is well documented, with the person who actually said or wrote it.
  const QUOTES = [
    {q: 'All models are wrong, but some are useful.', by: 'George E. P. Box', role: 'Statistician'},
    {q: 'Far better an approximate answer to the right question, which is often vague, than an exact answer to the wrong question, which can always be made precise.', by: 'John W. Tukey', role: 'Statistician'},
    {q: 'It is easy to lie with statistics. It is hard to tell the truth without statistics.', by: 'Andrejs Dunkels', role: 'Mathematician'},
    {q: 'Not everything that can be counted counts, and not everything that counts can be counted.', by: 'William Bruce Cameron', role: 'Sociologist, in Informal Sociology (1963)'},
    {q: 'The best thing about being a statistician is that you get to play in everyone’s backyard.', by: 'John W. Tukey', role: 'Statistician'},
    {q: 'Statistical thinking will one day be as necessary for efficient citizenship as the ability to read and write.', by: 'Samuel S. Wilks', role: 'Statistician, paraphrasing H. G. Wells (1951)'},
  ];
  const quote = () => QUOTES[Math.floor(Date.parse(day() + 'T00:00:00Z') / 864e5) % QUOTES.length];
  // the quote card, drawn in the site's colours: night blue, the lagoon teal and a small chart
  const quoteCard = x => `<figure class="pqcard ${x.q.length > 110 ? 'long' : x.q.length > 70 ? 'mid' : ''}"><svg class="pqmark" viewBox="0 0 48 36" aria-hidden="true"><path d="M0 36V22C0 9 7 2 19 0l2 5C14 7 11 11 11 17h8v19zm27 0V22C27 9 34 2 46 0l2 5c-7 2-10 6-10 12h8v19z" fill="currentColor"/></svg>` +
    `<blockquote>${esc(x.q)}</blockquote><figcaption>${esc(x.by)}</figcaption>` +
    `<svg class="pqchart" viewBox="0 -6 120 54" aria-hidden="true"><g fill="currentColor" opacity=".22"><rect x="0" y="30" width="14" height="18" rx="3"/><rect x="21" y="22" width="14" height="26" rx="3"/><rect x="42" y="26" width="14" height="22" rx="3"/><rect x="63" y="14" width="14" height="34" rx="3"/><rect x="84" y="8" width="14" height="40" rx="3"/><rect x="105" y="0" width="14" height="48" rx="3"/></g>` +
    `<path d="M7 26 L28 17 L49 21 L70 9 L91 4 L112 -2" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/></svg></figure>`;

  // the prototype's sample: two sponsors with pictures drawn in the site's colours (data addresses), and example links
  const THEME = {ink: ['#08161e', '#0f3a44', '#e8f4f5', '#19c2b4'], teal: ['#0d6b6f', '#19c2b4', '#ffffff', '#08161e'], sand: ['#eef6f6', '#cfeeea', '#08161e', '#0d6b6f']};
  function art(kind, name, line) {
    const [c1, c2, fg, ac] = THEME[kind];
    const bars = [70, 110, 90, 150, 130, 190].map((h, k) => `<rect x="${330 + k * 42}" y="${560 - h}" width="28" height="${h}" rx="7" fill="${ac}" opacity="${.25 + k * .1}"/>`).join('');
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 600"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${c1}"/><stop offset="1" stop-color="${c2}"/></linearGradient></defs>` +
      `<rect width="600" height="600" fill="url(#g)"/>${bars}<path d="M344 430 L386 392 L428 410 L470 344 L512 362 L554 300" fill="none" stroke="${fg}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" opacity=".85"/><circle cx="554" cy="300" r="9" fill="${fg}"/>` +
      `<text x="48" y="92" font-family="Inter,Arial,sans-serif" font-size="24" font-weight="700" fill="${fg}" opacity=".75" letter-spacing="3">${name.toUpperCase()}</text>` +
      line.map((t, i) => `<text x="48" y="${200 + i * 64}" font-family="Inter,Arial,sans-serif" font-size="54" font-weight="700" fill="${fg}">${t}</text>`).join('') +
      `<rect x="48" y="${200 + line.length * 64 - 8}" width="180" height="52" rx="26" fill="${ac}"/><text x="138" y="${200 + line.length * 64 + 26}" text-anchor="middle" font-family="Inter,Arial,sans-serif" font-size="21" font-weight="700" fill="${kind === 'teal' ? '#ffffff' : c1}">Learn more</text></svg>`;
    return 'data:image/svg+xml,' + encodeURIComponent(svg);
  }
  function sample() {
    const t = day(), add = n => { const d = new Date(t + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
    return {v: 1, social: {facebook: 'https://www.facebook.com/example', x: 'https://x.com/example', instagram: 'https://www.instagram.com/example', linkedin: 'https://www.linkedin.com/company/example'},
      ads: [
        {id: 'smpbank01', sponsor: 'Sample Bank', title: 'Savings accounts for everyone', link: 'https://example.com/bank', start: add(-20), end: add(40), paused: false, src: art('ink', 'Sample Bank', ['Save a little,', 'every month']), clicks: 392},
        {id: 'smpresort', sponsor: 'Sample Resort Group', title: 'Island holidays for residents', link: 'https://example.com/resort', start: add(-5), end: add(25), paused: false, src: art('teal', 'Sample Resorts', ['Island stays,', 'resident rates']), clicks: 141},
        {id: 'smptelco1', sponsor: 'Sample Telecom', title: 'Fast home internet', link: 'https://example.com/telecom', start: add(7), end: '', paused: false, src: art('sand', 'Sample Telecom', ['Fibre to', 'every island']), clicks: 0},
      ]};
  }
  const demo = () => { let S = null; try { S = JSON.parse(localStorage.getItem(KEY)); } catch (e) {} return S && S.v === 1 ? S : sample(); };
  const live = (a, t) => !a.paused && !!a.src && a.start <= t && (!a.end || t <= a.end);
  function fromDemo() {
    const S = demo(), t = day();
    return {social: Object.fromEntries(Object.entries(S.social).filter(([k, v]) => NAMES[k] && v)),
      ads: S.ads.filter(a => live(a, t)).slice(0, MAX).map(a => ({id: a.id, sponsor: a.sponsor, title: a.title, img: a.src, go: a.link}))};
  }

  async function data() {
    if (window.PROTO) return fromDemo();
    try { const c = JSON.parse(localStorage.getItem(CACHE)); if (c && Date.now() - c.t < TTL && c.d) return c.d; } catch (e) {}
    const base = window.SMV_BASE != null ? window.SMV_BASE : '/';
    const r = await fetch(base + 'api/promo', {headers: {Accept: 'application/json'}});
    const d = r.ok && (r.headers.get('Content-Type') || '').includes('json') ? await r.json() : {social: {}, ads: []};   // none: ask again later
    try { localStorage.setItem(CACHE, JSON.stringify({t: Date.now(), d})); } catch (e) {}
    return d;
  }
  const site = u => window.PROTO || /^(data:|https:)/.test(u) ? u : (window.SMV_BASE != null ? window.SMV_BASE : '/') + u.replace(/^\//, '');

  function social(el, s) {
    const ks = Object.keys(NAMES).filter(k => s && s[k] && /^https:\/\//.test(s[k]));
    el.innerHTML = ks.length ? `<span class="fsl">Follow us</span>` + ks.map(k => `<a href="${esc(s[k])}" target="_blank" rel="me noopener" aria-label="statistics.mv on ${NAMES[k]}" title="${NAMES[k]}">${icon(k)}</a>`).join('') : '';
    el.hidden = !ks.length;
  }

  // the carousel: one square card at a time with its sponsor and text beside it; arrows, dots, swipe and the arrow
  // keys move it; it turns every 6 seconds unless paused (the button, a pointer over it, focus in it, or reduced motion)
  let stop = null;                     // the carousel shown before (the prototype redraws the page on each route)
  function carousel(sec, ads) {
    if (stop) { stop(); stop = null; }
    const box = sec.querySelector('.pbox') || sec;
    const items = ads.map(a => ({...a, kind: 'ad'})).concat(ads.length < MAX ? [{kind: 'quote', ...quote()}] : []);
    const n = items.length, many = n > 1;
    const calm = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
    box.innerHTML = `<div class="pcar" role="region" aria-roledescription="carousel" aria-label="${ads.length ? 'Sponsored, and a quote about statistics' : 'A quote about statistics'}">
<div class="pview"><div class="ptrack">${items.map((a, i) => a.kind === 'quote' ? `<div class="pslide pq" role="group" aria-roledescription="slide" aria-label="${i + 1} of ${n}: a quote about statistics" tabindex="-1"${i ? ' aria-hidden="true"' : ''}>${quoteCard(a)}</div>` : `<a class="pslide" href="${esc(site(a.go))}" target="_blank" rel="sponsored noopener" role="group" aria-roledescription="slide" aria-label="${i + 1} of ${n}: ${esc(a.sponsor)}"${i ? ' tabindex="-1" aria-hidden="true"' : ''}><img src="${esc(site(a.img))}" alt="${esc(a.sponsor)}: ${esc(a.title)}" width="600" height="600"${i ? ' loading="lazy"' : ''} decoding="async"></a>`).join('')}</div></div>
<div class="ptext"><div class="pcopy" aria-live="off"></div>
${many ? `<div class="pnav"><button type="button" class="parr" data-p="-1" aria-label="Previous card"><svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M15 5l-7 7 7 7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
<span class="pdots">${items.map((a, i) => `<button type="button" data-i="${i}" aria-label="Card ${i + 1}: ${a.kind === 'quote' ? 'a quote about statistics' : esc(a.sponsor)}"></button>`).join('')}</span>
<button type="button" class="parr" data-p="1" aria-label="Next card"><svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M9 5l7 7-7 7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
${calm ? '' : '<button type="button" class="pplay" aria-label="Pause the carousel" aria-pressed="false"></button>'}</div>` : ''}
</div></div>`;
    sec.hidden = false;
    const track = box.querySelector('.ptrack'), copy = box.querySelector('.pcopy'), slides = [...box.querySelectorAll('.pslide')];
    let i = 0, timer = null, stopped = calm, hold = false;
    const show = (k, by) => {
      i = (k + n) % n;
      track.style.transform = `translateX(${-100 * i}%)`;
      slides.forEach((s, j) => { s.setAttribute('aria-hidden', j !== i); if (s.tagName === 'A') s.tabIndex = j === i ? 0 : -1; });
      box.querySelectorAll('.pdots button').forEach((d, j) => d.setAttribute('aria-current', j === i));
      const a = items[i];
      copy.setAttribute('aria-live', by ? 'polite' : 'off');
      copy.innerHTML = a.kind === 'quote'
        ? `<p class="plab">On statistics</p><h2 class="psp">${esc(a.by)}</h2><p class="pti">${esc(a.role)}</p><a class="pgo" href="${esc(site('/search/'))}">Search the figures <span aria-hidden="true">→</span></a>`
        : `<p class="plab">Sponsored</p><h2 class="psp">${esc(a.sponsor)}</h2>${a.title ? `<p class="pti">${esc(a.title)}</p>` : ''}<a class="pgo" href="${esc(site(a.go))}" target="_blank" rel="sponsored noopener">Visit ${esc(a.sponsor)} <span aria-hidden="true">→</span></a>`;
    };
    const tick = () => { clearInterval(timer); timer = null; if (many && !stopped && !hold && !document.hidden) timer = setInterval(() => show(i + 1), EVERY); };
    box.addEventListener('click', e => {
      const b = e.target.closest('button'); if (!b) return;
      if (b.dataset.p) show(i + +b.dataset.p, true);
      else if (b.dataset.i != null) show(+b.dataset.i, true);
      else if (b.classList.contains('pplay')) { stopped = !stopped; b.setAttribute('aria-pressed', stopped); b.setAttribute('aria-label', stopped ? 'Play the carousel' : 'Pause the carousel'); }
      tick();
    });
    box.addEventListener('keydown', e => { if (many && (e.key === 'ArrowLeft' || e.key === 'ArrowRight') && e.target.closest('.pview,.pnav')) { e.preventDefault(); show(i + (e.key === 'ArrowLeft' ? -1 : 1), true); slides[i].focus({preventScroll: true}); } });
    const car = box.querySelector('.pcar');
    car.addEventListener('pointerenter', () => { hold = true; tick(); }); car.addEventListener('pointerleave', () => { hold = false; tick(); });
    car.addEventListener('focusin', () => { hold = true; tick(); }); car.addEventListener('focusout', e => { if (!car.contains(e.relatedTarget)) { hold = false; tick(); } });
    document.addEventListener('visibilitychange', tick);
    stop = () => { clearInterval(timer); document.removeEventListener('visibilitychange', tick); };
    let x0 = null;                       // swipe on touch screens
    const view = box.querySelector('.pview');
    view.addEventListener('touchstart', e => { x0 = e.touches[0].clientX; }, {passive: true});
    view.addEventListener('touchend', e => { if (x0 == null || !many) return; const dx = e.changedTouches[0].clientX - x0; x0 = null; if (Math.abs(dx) > 40) { show(i + (dx < 0 ? 1 : -1), true); tick(); } });
    show(0); tick();
  }

  async function run() {
    const foot = document.getElementById('fsocial'), sec = document.getElementById('promo');
    if (!foot && !sec) return;
    let d = null;
    try { d = await data(); } catch (e) {}
    if (!d) d = {social: {}, ads: []};          // the quote still shows
    if (foot) social(foot, d.social);
    if (sec) carousel(sec, (d.ads || []).slice(0, MAX));
  }
  window.smvPromo = {KEY, sample, demo, run, live, day, MAX};
  window.initPromo = run;
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', run); else run();
})();

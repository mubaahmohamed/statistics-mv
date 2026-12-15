// The site's social media links (footer, every page: #fsocial) and the home page's sponsored cards (#promo): up to
// three square cards in a carousel. Both are managed in the admin portal ("Home ads & social links") and read from
// /api/promo (functions/api/promo.js), kept in this browser for 10 minutes. In the prototype they come from the
// sample kept in this browser ('promoDemo'), which the prototype's admin portal edits (admin-promo.js).
(() => {
  const KEY = 'promoDemo', CACHE = 'promoCache', TTL = 10 * 60e3, MAX = 3, EVERY = 6000;
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const NAMES = {facebook: 'Facebook', x: 'X', instagram: 'Instagram'};
  const ICONS = {
    facebook: '<path fill="currentColor" d="M13.5 21v-7.5h2.6l.4-3h-3V8.6c0-.9.3-1.5 1.5-1.5h1.6V4.4a21 21 0 0 0-2.3-.1c-2.3 0-3.8 1.4-3.8 3.9v2.3H7.9v3h2.6V21z"/>',
    x: '<path fill="currentColor" d="M17.8 3.5h2.9l-6.4 7.3L21.8 20.5h-5.9l-4.6-6-5.3 6H3.1l6.8-7.8L2.7 3.5h6l4.2 5.5zm-1 15.3h1.6L7.3 5.1H5.6z"/>',
    instagram: '<rect x="3.5" y="3.5" width="17" height="17" rx="5" fill="none" stroke="currentColor" stroke-width="1.9"/><circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="1.9"/><circle cx="17.3" cy="6.7" r="1.2" fill="currentColor"/>',
  };
  const icon = k => `<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false">${ICONS[k]}</svg>`;
  const day = () => new Date(Date.now() + 5 * 3600e3).toISOString().slice(0, 10);

  // the prototype's sample: three sponsors with drawn pictures (data addresses), and example social addresses
  function art(c1, c2, name, line) {
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 600"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${c1}"/><stop offset="1" stop-color="${c2}"/></linearGradient></defs>` +
      `<rect width="600" height="600" fill="url(#g)"/><circle cx="470" cy="140" r="190" fill="#fff" opacity=".08"/><circle cx="120" cy="520" r="150" fill="#fff" opacity=".06"/>` +
      `<text x="48" y="96" font-family="Inter,Arial,sans-serif" font-size="26" font-weight="700" fill="#fff" opacity=".8" letter-spacing="3">${name.toUpperCase()}</text>` +
      line.map((t, i) => `<text x="48" y="${330 + i * 66}" font-family="Inter,Arial,sans-serif" font-size="58" font-weight="700" fill="#fff">${t}</text>`).join('') +
      `<rect x="48" y="${330 + line.length * 66 - 20}" width="190" height="56" rx="28" fill="#fff"/><text x="143" y="${330 + line.length * 66 + 16}" text-anchor="middle" font-family="Inter,Arial,sans-serif" font-size="22" font-weight="700" fill="${c1}">Learn more</text></svg>`;
    return 'data:image/svg+xml,' + encodeURIComponent(svg);
  }
  function sample() {
    const t = day(), add = n => { const d = new Date(t + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
    return {v: 1, social: {facebook: 'https://www.facebook.com/example', x: 'https://x.com/example', instagram: 'https://www.instagram.com/example'},
      ads: [
        {id: 'smpbank01', sponsor: 'Sample Bank', title: 'Savings accounts for everyone', link: 'https://example.com/bank', start: add(-20), end: add(40), paused: false, src: art('#0d6b6f', '#19c2b4', 'Sample Bank', ['Save a little,', 'every month']), clicks: 392},
        {id: 'smpresort', sponsor: 'Sample Resort Group', title: 'Island holidays for residents', link: 'https://example.com/resort', start: add(-5), end: add(25), paused: false, src: art('#b45309', '#f59e0b', 'Sample Resorts', ['Island stays,', 'resident rates']), clicks: 141},
        {id: 'smptelco1', sponsor: 'Sample Telecom', title: 'Fast home internet', link: 'https://example.com/telecom', start: add(-1), end: '', paused: false, src: art('#4338ca', '#7c6cf2', 'Sample Telecom', ['Fibre to', 'every island']), clicks: 57},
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
    if (!ads.length) { sec.hidden = true; box.innerHTML = ''; return; }
    const n = ads.length, many = n > 1;
    const calm = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
    box.innerHTML = `<div class="pcar" role="region" aria-roledescription="carousel" aria-label="Sponsored">
<div class="pview"><div class="ptrack">${ads.map((a, i) => `<a class="pslide" href="${esc(site(a.go))}" target="_blank" rel="sponsored noopener" role="group" aria-roledescription="slide" aria-label="${i + 1} of ${n}: ${esc(a.sponsor)}"${i ? ' tabindex="-1" aria-hidden="true"' : ''}><img src="${esc(site(a.img))}" alt="${esc(a.sponsor)}: ${esc(a.title)}" width="600" height="600"${i ? ' loading="lazy"' : ''} decoding="async"></a>`).join('')}</div></div>
<div class="ptext"><p class="plab">Sponsored</p><div class="pcopy" aria-live="off"></div>
${many ? `<div class="pnav"><button type="button" class="parr" data-p="-1" aria-label="Previous card"><svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M15 5l-7 7 7 7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
<span class="pdots">${ads.map((a, i) => `<button type="button" data-i="${i}" aria-label="Card ${i + 1}: ${esc(a.sponsor)}"></button>`).join('')}</span>
<button type="button" class="parr" data-p="1" aria-label="Next card"><svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M9 5l7 7-7 7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
${calm ? '' : '<button type="button" class="pplay" aria-label="Pause the carousel" aria-pressed="false"></button>'}</div>` : ''}
</div></div>`;
    sec.hidden = false;
    const track = box.querySelector('.ptrack'), copy = box.querySelector('.pcopy'), slides = [...box.querySelectorAll('.pslide')];
    let i = 0, timer = null, stopped = calm, hold = false;
    const show = (k, by) => {
      i = (k + n) % n;
      track.style.transform = `translateX(${-100 * i}%)`;
      slides.forEach((s, j) => { s.setAttribute('aria-hidden', j !== i); s.tabIndex = j === i ? 0 : -1; });
      box.querySelectorAll('.pdots button').forEach((d, j) => d.setAttribute('aria-current', j === i));
      const a = ads[i];
      copy.setAttribute('aria-live', by ? 'polite' : 'off');
      copy.innerHTML = `<h2 class="psp">${esc(a.sponsor)}</h2>${a.title ? `<p class="pti">${esc(a.title)}</p>` : ''}<a class="pgo" href="${esc(site(a.go))}" target="_blank" rel="sponsored noopener">Visit ${esc(a.sponsor)} <span aria-hidden="true">→</span></a>`;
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
    if (!d) return;
    if (foot) social(foot, d.social);
    if (sec) carousel(sec, (d.ads || []).slice(0, MAX));
  }
  window.smvPromo = {KEY, sample, demo, run, live, day, MAX};
  window.initPromo = run;
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', run); else run();
})();

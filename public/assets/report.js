// The "Report an error" form, on every page. Any link with data-report="<series ID or empty>" (and data-name) opens it;
// /errors/#report opens it too. Reports go to /api/report (functions/api/report.js), which files them on the server:
// visitors never leave statistics.mv. Text only, no files. Spam check: Cloudflare Turnstile (site key in the
// <meta name="ts-sitekey"> the build writes), a hidden trap field and the time spent on the form.
(() => {
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  // the types of error: names as KINDS in functions/_lib/reports.js (the server accepts only these), a hint and an icon
  const ICON = {
    value: '<path d="M5 9h14M5 15h14M10 4 8 20M16 4l-2 16"/>',
    missing: '<rect x="4" y="4" width="16" height="16" rx="3" stroke-dasharray="3 3"/>',
    period: '<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16M9 3v4M15 3v4"/>',
    chart: '<path d="M4 20V4M4 20h16"/><path d="m7 15 4-4 3 3 5-6"/>',
    unit: '<path d="M4 7h16M4 12h10M4 17h6"/><path d="m16 15 4 4M20 15l-4 4"/>',
    label: '<path d="M3 12V5a2 2 0 0 1 2-2h7l9 9-9 9-9-9Z"/><circle cx="8" cy="8" r="1.4"/>',
    source: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7L11.5 7"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1.5-1.5"/>',
    duplicate: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
    other: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7M12 17h.01"/>'};
  const KINDS = [
    {name: 'Wrong value', hint: 'A number does not match the source', icon: 'value'},
    {name: 'Missing value', hint: 'A figure or period is blank or absent', icon: 'missing'},
    {name: 'Wrong time period or date', hint: 'Values sit under the wrong year, month or quarter', icon: 'period'},
    {name: 'Chart or visualisation problem', hint: 'The chart, axis or legend looks wrong', icon: 'chart'},
    {name: 'Wrong unit or data type', hint: 'Millions vs thousands, % vs count…', icon: 'unit'},
    {name: 'Wrong series name, label or category', hint: 'A title, label or grouping is wrong', icon: 'label'},
    {name: 'Wrong or missing source', hint: 'The source is wrong or not credited', icon: 'source'},
    {name: 'Duplicate series or values', hint: 'The same data appears twice', icon: 'duplicate'},
    {name: 'Other', hint: 'Something else', icon: 'other'}];
  const svg = (k, n = 18) => `<svg class="kp-i" width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON[k]}</svg>`;
  const CHEV = '<svg class="kp-chev" width="12" height="8" viewBox="0 0 12 8" aria-hidden="true"><path d="M1 1.5l5 5 5-5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const MAX = {period: 40, problem: 2000, correct: 500, email: 200};
  const ERR = {
    series: 'Choose the series the error is in.', kind: 'Choose the type of error.', problem: 'Please describe what is wrong (at least 20 characters).',
    email: 'That email address does not look right.', links: 'Please include no more than 2 web links.',
    too_long: 'Some of the text is too long.', check: 'The spam check did not pass. Please try again.',
    rate: 'Too many reports from your connection. Please try again in an hour.', spam: 'Please take a moment and try again.',
    unavailable: 'Reporting is not available right now. Please email hello@statistics.mv.'};
  const demo = () => !!window.REPORT_DEMO;
  const sitekey = () => (document.querySelector('meta[name="ts-sitekey"]') || {}).content || '';
  let dlg, opened = 0, token = '', widget = null, list = null, chosen = null;

  function loadTurnstile() {
    if (window.turnstile) return Promise.resolve(window.turnstile);
    return new Promise((ok, no) => {
      const s = document.createElement('script');
      s.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';
      s.async = true; s.onload = () => ok(window.turnstile); s.onerror = no;
      document.head.appendChild(s);
    });
  }
  async function seriesList() {
    if (!list) { const r = await fetch(window.SEARCH_URL || '/search.json'); list = (await r.json()).map(x => ({i: x.i, n: x.n})); }
    return list;
  }

  function build() {
    dlg = document.createElement('dialog');
    dlg.className = 'rdlg';
    dlg.setAttribute('aria-labelledby', 'rdlgH');
    dlg.innerHTML = `<form method="dialog" class="rform" novalidate>
<div class="rhead"><h2 id="rdlgH">Report an error</h2><button type="button" class="rx" data-close aria-label="Close">×</button></div>
<div class="rbody">
<p class="rintro">Tell us which figure looks wrong. We check every report against the original source.</p>
<div class="rf"><span class="rl" id="rSerL">Series</span><div id="rSer"></div></div>
<div class="rf"><span class="rl" id="rKindL">Type of error</span><select name="kind" class="dd-native" tabindex="-1" aria-hidden="true"><option value=""></option>${KINDS.map(k => `<option>${esc(k.name)}</option>`).join('')}</select><div class="dd kp" id="rKind"></div></div>
<label class="rf"><span class="rl">Period affected <small>(optional)</small></span><input name="period" maxlength="${MAX.period}" placeholder="For example 2023, or March 2024" autocomplete="off"></label>
<label class="rf"><span class="rl">What is wrong</span><textarea name="problem" rows="4" maxlength="${MAX.problem}" required placeholder="The figure shown, and why you think it is wrong"></textarea><small class="rc" data-for="problem"></small></label>
<label class="rf"><span class="rl">The correct figure, and where it comes from <small>(optional)</small></span><textarea name="correct" rows="2" maxlength="${MAX.correct}"></textarea></label>
<label class="rf"><span class="rl">Your email <small>(optional)</small></span><input name="email" type="email" maxlength="${MAX.email}" autocomplete="email"><small class="rh">Only used to reply to you. It is never published.</small></label>
<label class="rtrap" aria-hidden="true">Leave this empty<input name="website" tabindex="-1" autocomplete="off"></label>
<div class="rts" id="rTs"></div>
<p class="rnote">Reports appear on <a href="/errors/">Reported errors</a> without your email. Please do not include personal information.</p>
<p class="rmsg" role="alert" id="rMsg"></p>
</div>
<div class="rfoot"><button type="button" class="rbtn2" data-close>Cancel</button><button type="submit" class="rbtn">Send report</button></div>
</form>
<div class="rdone" hidden><div class="rhead"><h2>Thank you</h2><button type="button" class="rx" data-close aria-label="Close">×</button></div>
<div class="rbody"><p id="rDoneT"></p></div><div class="rfoot"><button type="button" class="rbtn" data-close>Close</button></div></div>`;
    document.body.appendChild(dlg);
    const form = dlg.querySelector('form');
    dlg.addEventListener('click', ev => { if (ev.target.closest('[data-close]') || ev.target === dlg) dlg.close(); });
    const cnt = dlg.querySelector('[data-for="problem"]'), pr = form.problem;
    pr.addEventListener('input', () => { cnt.textContent = `${pr.value.length} / ${MAX.problem}`; });
    form.addEventListener('submit', ev => { ev.preventDefault(); send(form); });
    kindPicker(form.kind);
  }

  // the Type of error picker: a button and a list of the types with icons and hints, styled like the site's other
  // drop-downs (.dd in site.css); the hidden <select name="kind"> holds the value the form sends
  let kp = null;
  function kindPicker(select) {
    const wrap = dlg.querySelector('#rKind'), btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'dd-btn kp-btn';
    btn.setAttribute('aria-haspopup', 'listbox'); btn.setAttribute('aria-expanded', 'false');
    wrap.append(btn);
    let pop = null;
    const draw = () => {
      const k = KINDS.find(x => x.name === select.value);
      btn.innerHTML = (k ? `<span class="kp-v">${svg(k.icon)}<span class="dd-t">${esc(k.name)}</span></span>`
        : '<span class="dd-t kp-ph">Choose the type of error</span>') + CHEV;
      btn.setAttribute('aria-label', 'Type of error: ' + (k ? k.name : 'not chosen'));
    };
    const close = focus => {
      if (!pop) return;
      pop.remove(); pop = null; wrap.classList.remove('open'); btn.setAttribute('aria-expanded', 'false');
      removeEventListener('resize', onMove); dlg.querySelector('.rbody').removeEventListener('scroll', onMove);
      if (focus) btn.focus();
    };
    const onMove = () => close(false);
    const pick = i => { select.selectedIndex = i + 1; draw(); close(true); dlg.querySelector('#rMsg').textContent = ''; };
    const open = () => {
      pop = document.createElement('div');
      pop.className = 'dd-pop kp-pop'; pop.setAttribute('role', 'listbox'); pop.setAttribute('aria-labelledby', 'rKindL');
      pop.innerHTML = KINDS.map((k, i) => {
        const on = k.name === select.value;
        return `<div class="dd-o kp-o${on ? ' on' : ''}" role="option" tabindex="-1" data-i="${i}" aria-selected="${on}">${svg(k.icon)}` +
          `<span class="kp-tx"><b>${esc(k.name)}</b><small>${esc(k.hint)}</small></span><i aria-hidden="true">${on ? '✓' : ''}</i></div>`;
      }).join('');
      dlg.append(pop);
      const r = btn.getBoundingClientRect(), below = innerHeight - r.bottom - 12, above = r.top - 12;
      const up = below < 260 && above > below;
      pop.style.left = r.left + 'px'; pop.style.width = r.width + 'px';
      pop.style.maxHeight = Math.max(160, Math.min(420, up ? above : below) - 6) + 'px';
      if (up) { pop.classList.add('up'); pop.style.bottom = (innerHeight - r.top + 6) + 'px'; } else pop.style.top = (r.bottom + 6) + 'px';
      wrap.classList.add('open'); btn.setAttribute('aria-expanded', 'true');
      const items = [...pop.querySelectorAll('.kp-o')];
      (pop.querySelector('.kp-o.on') || items[0]).focus({preventScroll: false});
      pop.addEventListener('click', e => { const o = e.target.closest('.kp-o'); if (o) pick(+o.dataset.i); });
      pop.addEventListener('keydown', e => {
        const i = items.indexOf(document.activeElement);
        if (e.key === 'ArrowDown') { e.preventDefault(); (items[i + 1] || items[0]).focus(); }
        else if (e.key === 'ArrowUp') { e.preventDefault(); (i > 0 ? items[i - 1] : items[items.length - 1]).focus(); }
        else if (e.key === 'Home') { e.preventDefault(); items[0].focus(); }
        else if (e.key === 'End') { e.preventDefault(); items[items.length - 1].focus(); }
        else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); if (i >= 0) pick(i); }
        else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(true); }
        else if (e.key === 'Tab') close(false);
        else if (/^[a-z]$/i.test(e.key)) {          // type-ahead: the next type starting with that letter
          const l = e.key.toLowerCase(), n = items.length;
          for (let j = 1; j <= n; j++) { const o = items[(i + j + n) % n]; if (o.textContent.trim().toLowerCase().startsWith(l)) { o.focus(); break; } }
        }
      });
      addEventListener('resize', onMove); dlg.querySelector('.rbody').addEventListener('scroll', onMove);
    };
    btn.addEventListener('click', () => (pop ? close(true) : open()));
    btn.addEventListener('keydown', e => { if (!pop && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) { e.preventDefault(); open(); } });
    dlg.addEventListener('click', e => { if (pop && !pop.contains(e.target) && !btn.contains(e.target)) close(false); });
    dlg.addEventListener('close', () => close(false));
    kp = {draw, close, focus: () => btn.focus()};
    draw();
  }

  function seriesField(id, name) {
    const box = dlg.querySelector('#rSer');
    chosen = id ? {i: id, n: name || id} : null;
    if (chosen) {
      box.innerHTML = `<p class="rfixed"><b>${esc(chosen.n)}</b> <small class="u">${esc(chosen.i)}</small></p>`;
      return;
    }
    box.innerHTML = `<input id="rSerQ" type="search" placeholder="Search by name or ID…" autocomplete="off" aria-labelledby="rSerL" aria-controls="rSerR"><ul class="rsug" id="rSerR" role="listbox"></ul>`;
    const q = box.querySelector('input'), ul = box.querySelector('ul');
    q.addEventListener('input', async () => {
      const t = q.value.trim().toLowerCase(); chosen = null;
      if (t.length < 2) { ul.innerHTML = ''; return; }
      const hits = (await seriesList()).filter(x => x.n.toLowerCase().includes(t) || x.i.toLowerCase().startsWith(t)).slice(0, 8);
      ul.innerHTML = hits.map(x => `<li><button type="button" role="option" data-i="${esc(x.i)}">${esc(x.n)} <small class="u">${esc(x.i)}</small></button></li>`).join('') ||
        '<li class="rnone">No series found.</li>';
    });
    ul.addEventListener('click', ev => {
      const b = ev.target.closest('button[data-i]'); if (!b) return;
      seriesField(b.dataset.i, list.find(x => x.i === b.dataset.i).n);
      dlg.querySelector('#rSer').insertAdjacentHTML('beforeend', '<button type="button" class="rlink" id="rSerC">Change series</button>');
      dlg.querySelector('#rSerC').addEventListener('click', () => { seriesField(null); dlg.querySelector('#rSerQ').focus(); });
    });
  }

  async function open(id, name) {
    if (!dlg || !dlg.isConnected) { widget = null; build(); }   // pages that swap the whole body drop the dialog
    const form = dlg.querySelector('form'), done = dlg.querySelector('.rdone'), msg = dlg.querySelector('#rMsg');
    form.reset(); form.hidden = false; done.hidden = true; msg.textContent = '';
    if (kp) { kp.close(false); kp.draw(); }
    dlg.querySelector('[data-for="problem"]').textContent = `0 / ${MAX.problem}`;
    seriesField(id, name);
    if (!dlg.open) dlg.showModal();
    opened = Date.now();
    (id ? form.problem : dlg.querySelector('#rSerQ')).focus();
    const btn = form.querySelector('.rbtn');
    btn.disabled = false;
    if (demo()) { dlg.querySelector('#rTs').innerHTML = '<p class="rh">Demo: no spam check and nothing is sent.</p>'; return; }
    if (!sitekey()) { msg.textContent = ERR.unavailable; btn.disabled = true; return; }
    try {
      const ts = await loadTurnstile();
      token = '';
      if (widget != null) ts.reset(widget);
      else widget = ts.render('#rTs', {sitekey: sitekey(), callback: t => { token = t; },
        'expired-callback': () => { token = ''; }, 'error-callback': () => { token = ''; }});
    } catch (e) { msg.textContent = ERR.unavailable; btn.disabled = true; }
  }

  async function send(form) {
    const msg = dlg.querySelector('#rMsg'), btn = form.querySelector('.rbtn');
    const f = {series: chosen ? chosen.i : '', kind: form.kind.value, period: form.period.value.trim(), problem: form.problem.value.trim(),
      correct: form.correct.value.trim(), email: form.email.value.trim(), hp: form.website.value, ts: token, ms: Date.now() - opened};
    const bad = !f.series ? 'series' : !f.kind ? 'kind' : f.problem.length < 20 ? 'problem' :
      (f.email && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(f.email)) ? 'email' :
      ((f.period + ' ' + f.problem + ' ' + f.correct).match(/https?:\/\/|www\./gi) || []).length > 2 ? 'links' : '';
    if (bad) { msg.textContent = ERR[bad]; if (bad === 'kind' && kp) kp.focus(); return; }
    if (!demo() && !f.ts) { msg.textContent = 'Please wait for the spam check to finish, then send again.'; return; }
    btn.disabled = true; msg.textContent = '';
    let n = null, err = '';
    if (demo()) n = 0;
    else {
      try {
        const r = await fetch('/api/report', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(f)});
        const d = await r.json().catch(() => ({}));
        if (r.ok && d.n) n = d.n; else err = d.error || 'unavailable';
      } catch (e) { err = 'unavailable'; }
    }
    btn.disabled = false;
    if (n == null) {
      msg.textContent = ERR[err] || ERR.unavailable;
      if (window.turnstile && widget != null) { window.turnstile.reset(widget); token = ''; }
      return;
    }
    form.hidden = true;
    const done = dlg.querySelector('.rdone'); done.hidden = false;
    dlg.querySelector('#rDoneT').innerHTML = demo()
      ? 'Demo: in this prototype nothing was sent. On statistics.mv the report is filed and listed on <a href="/errors/">Reported errors</a>.'
      : `Your report is number <b>${n}</b>. You can follow it on <a href="/errors/#r${n}">Reported errors</a>.`;
    done.querySelector('.rbtn').focus();
  }

  document.addEventListener('click', ev => {
    const a = ev.target.closest('[data-report]');
    if (!a || ev.ctrlKey || ev.metaKey || ev.shiftKey || typeof HTMLDialogElement === 'undefined') return;
    ev.preventDefault();
    open(a.dataset.report || null, a.dataset.name || '');
  });
  const fromHash = () => { if (location.hash === '#report') open(null); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', fromHash); else fromHash();
  window.addEventListener('hashchange', fromHash);
  window.openReport = open;
})();

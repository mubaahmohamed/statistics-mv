// The "Report an error" form, on every page. Any link with data-report="<series ID or empty>" (and data-name) opens it;
// /errors/#report opens it too. Reports go to /api/report (functions/api/report.js), which files them on the server:
// visitors never leave statistics.mv. Text only, no files. Spam check: Cloudflare Turnstile (site key in the
// <meta name="ts-sitekey"> the build writes), a hidden trap field and the time spent on the form.
// A new report is hidden until an Admin approves it in the admin portal; approved reports are shown on their series
// page (#sreports, drawn here from the build's snapshot and refreshed from /api/reports?series=<ID>).
// In the prototype (window.REPORT_DEMO) nothing is sent: reports are kept in this browser (smvReports.demo), so the
// whole flow can be tried: send a report, approve it under Reported errors in the admin portal, see it on the series page.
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

  // ---------- the prototype's reports, in localStorage (shared with admin.js) ----------
  const DKEY = 'reportsDemo';
  const ago = n => { const d = new Date(); d.setUTCDate(d.getUTCDate() - n); return d.toISOString().slice(0, 10); };
  function samples() {
    const r = (n, t, m, st, c, d, kind, period, problem, more) => ({n, t, id: t.split(' ')[0], m, s: st, c: ago(c), d: ago(d),
      x: ['Fixed', 'Not an error'].includes(st) ? ago(d) : '', kind, period, problem, correct: '', email: '', who: '', note: '', replies: [], ...more});
    return [
      r(101, 'GEO.01.001 Average Daily Maximum Temperature', 'pending', 'Open', 1, 1, 'Wrong value', 'March 2025',
        'Hanimaadhoo shows 36.8 °C for March 2025, far above every other month and station. It looks like a typing error.',
        {correct: '33.1 °C, in the Maldives Meteorological Service monthly bulletin', email: 'reader@example.com'}),
      r(106, 'TOU.24.003 Tourist Arrivals', 'pending', 'Open', 2, 2, 'Duplicate series or values', 'January 2024',
        'The arrivals for January 2024 seem to be counted twice: the 2024 total is about 190,000 higher than the sum of the months.',
        {email: 'analyst@example.org'}),
      r(107, 'NAC.25.002 GDP at Current Prices', 'rejected', 'Not an error', 4, 3, 'Other', '',
        'Great site! Please add more charts and a dark mode for the GDP page.'),
      r(103, 'PRI.18.001 Consumer Price Index', 'approved', 'Confirmed', 9, 3, 'Wrong unit or data type', 'June 2024',
        'The index for June 2024 is labelled with the 2019 base, but the figures match the old 2012 base.',
        {who: 'Hassan Ali', note: 'Base year mislabelled; fix in next import.',
         replies: [{d: ago(3), text: 'Thank you. We checked this against the source: the label is wrong and will be corrected in the next update.'}]}),
      r(102, 'TOU.22.001 Bed-Night Capacity', 'approved', 'Under review', 6, 1, 'Missing value', '2023',
        'The capacity for 2023 is missing for resorts, while guesthouses and hotels have values.', {who: 'Hassan Ali'}),
      r(104, 'POP.35.004 Projected Mid-Year Population, 2014 Census Base', 'approved', 'Fixed', 20, 12, 'Wrong value', '2030',
        'Male and Female do not add up to the total for 2030.',
        {who: 'Hassan Ali', replies: [{d: ago(12), text: 'Corrected: the female figure had been taken from the wrong row.'}]}),
      r(105, 'EDU.36.005 Teachers', 'approved', 'Not an error', 25, 22, 'Wrong value', '2022',
        'The number of teachers in 2022 seems too low compared with 2021.',
        {who: 'Hassan Ali', replies: [{d: ago(22), text: 'This matches the Statistical Yearbook table: the fall is in the source.'}]}),
    ];
  }
  const store = {
    all() { let a = null; try { a = JSON.parse(localStorage.getItem(DKEY)); } catch (e) {} if (!Array.isArray(a)) { a = samples(); store.save(a); } return a; },
    save(a) { try { localStorage.setItem(DKEY, JSON.stringify(a)); } catch (e) {} },
    reset() { store.save(samples()); },
    add(r) { const a = store.all(); r.n = Math.max(100, ...a.map(x => x.n)) + 1; a.unshift(r); store.save(a); return r.n; },
  };
  window.smvReports = {demo: store, draw: notice};

  // ---------- the notice on a series page: its approved reports ----------
  const DONE = ['Fixed', 'Not an error'];
  const day = d => d ? new Date(d + 'T00:00:00Z').toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'}) : '';
  const chipOf = st => `<span class="es es-${st.replace(/ /g, '-').toLowerCase()}">${esc(st)}</span>`;
  function notice() {
    const box = document.getElementById('sreports');
    if (!box || box.dataset.on) return;
    box.dataset.on = '1';
    const sid = box.dataset.sid;
    let rows = [];
    try { rows = JSON.parse(box.dataset.snap || '[]'); } catch (e) {}
    const draw = () => {
      rows.sort((a, b) => (DONE.includes(a.s) - DONE.includes(b.s)) || (b.c > a.c ? 1 : b.c < a.c ? -1 : b.n - a.n));
      if (!rows.length) { box.hidden = true; box.innerHTML = ''; return; }
      const act = rows.filter(r => !DONE.includes(r.s)).length, done = rows.length - act, one = n => n === 1;
      const head = act ? `<b>${act} reported error${one(act) ? '' : 's'}</b> in this series ${one(act) ? 'is' : 'are'} being checked${done ? ` · ${done} resolved` : ''}`
        : `<b>${done} reported error${one(done) ? '' : 's'}</b> in this series, ${one(done) ? 'resolved' : 'all resolved'}`;
      const open = box.querySelector('.srhead[aria-expanded="true"]') != null;
      box.className = 'sreports' + (act ? ' sr-act' : '');
      box.innerHTML = `<button type="button" class="srhead" aria-expanded="${open}" aria-controls="srlist"><span class="sricon" aria-hidden="true">!</span><span>${head}</span><span class="srmore">${open ? 'Hide' : 'Details'}</span></button>
<ol class="srlist" id="srlist"${open ? '' : ' hidden'}>${rows.map(r => `<li id="sr${r.n}"><div class="srtop">${chipOf(r.s)} <b>${esc(r.kind || 'Reported error')}</b>${r.period ? ` · ${esc(r.period)}` : ''}</div>
<p class="srp">${esc(r.problem || '')}</p>
<p class="srwhen">Reported ${day(r.c)}${r.d && r.d !== r.c ? ` · updated ${day(r.d)}` : ''}</p>
<div class="srrep">${(r.replies || []).map(x => `<p><b>Reply from statistics.mv</b> <small>${day(x.d)}</small><br>${esc(x.text)}</p>`).join('')}</div></li>`).join('')}</ol>`;
      box.hidden = false;
    };
    box.addEventListener('click', ev => {
      const b = ev.target.closest('.srhead'); if (!b) return;
      const on = b.getAttribute('aria-expanded') !== 'true';
      b.setAttribute('aria-expanded', on); box.querySelector('.srlist').hidden = !on; b.querySelector('.srmore').textContent = on ? 'Hide' : 'Details';
      if (on && !demo() && !box.dataset.rep) {               // the team's replies, from each report's own page
        box.dataset.rep = '1';
        rows.filter(r => r.s !== 'Open').forEach(r => fetch(`/api/reports/${r.n}`).then(x => x.ok ? x.json() : null).then(d => {
          if (!d || !(d.replies || []).length) return;
          r.replies = d.replies;
          const el = box.querySelector(`#sr${r.n} .srrep`);
          if (el) el.innerHTML = d.replies.map(x => `<p><b>Reply from statistics.mv</b> <small>${day(x.d)}</small><br>${esc(x.text)}</p>`).join('');
        }).catch(() => {}));
      }
    });
    if (demo()) rows = store.all().filter(r => r.m === 'approved' && r.id === sid);
    draw();
    if (!demo()) fetch(`/api/reports?series=${encodeURIComponent(sid)}`).then(r => r.ok ? r.json() : null)
      .then(d => { if (Array.isArray(d)) { rows = d; draw(); } }).catch(() => {});
  }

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
<div class="rf"><span class="rl" id="rKindL">Type of error</span><select name="kind"><option value=""></option>${KINDS.map(k => `<option>${esc(k.name)}</option>`).join('')}</select></div>
<label class="rf"><span class="rl">Period affected <small>(optional)</small></span><input name="period" maxlength="${MAX.period}" placeholder="For example 2023, or March 2024" autocomplete="off"></label>
<label class="rf"><span class="rl">What is wrong</span><textarea name="problem" rows="4" maxlength="${MAX.problem}" required placeholder="The figure shown, and why you think it is wrong"></textarea><small class="rc" data-for="problem"></small></label>
<label class="rf"><span class="rl">The correct figure, and where it comes from <small>(optional)</small></span><textarea name="correct" rows="2" maxlength="${MAX.correct}"></textarea></label>
<label class="rf"><span class="rl">Your email <small>(optional)</small></span><input name="email" type="email" maxlength="${MAX.email}" autocomplete="email"><small class="rh">Only used to reply to you. It is never published.</small></label>
<label class="rtrap" aria-hidden="true">Leave this empty<input name="website" tabindex="-1" autocomplete="off"></label>
<div class="rts" id="rTs"></div>
<p class="rnote">Once an admin has checked your report, it is shown on the series page, without your email. Please do not include personal information.</p>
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

  // the Type of error picker (smvPicker in picker.js): the types with icons and hints; the hidden <select name="kind">
  // holds the value the form sends
  let kp = null;
  function kindPicker(select) {
    kp = window.smvPicker(select, KINDS.map(k => ({value: k.name, name: k.name, hint: k.hint, icon: ICON[k.icon]})),
      {placeholder: 'Choose the type of error', label: 'Type of error'});
    select.addEventListener('change', () => { dlg.querySelector('#rMsg').textContent = ''; });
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
    if (demo()) n = store.add({t: `${f.series} ${chosen.n}`, id: f.series, m: 'pending', s: 'Open', c: new Date().toISOString().slice(0, 10),
      d: new Date().toISOString().slice(0, 10), x: '', kind: f.kind, period: f.period, problem: f.problem, correct: f.correct,
      email: f.email, who: '', note: '', replies: []});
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
    dlg.querySelector('#rDoneT').innerHTML = `Your report is number <b>${n}</b>. An admin will check it; once approved, it is shown on the
series page with its status.` + (demo() ? ' <br><br><small class="u">Prototype: nothing was sent. The report is kept in this browser and waits under <b>Reported errors</b> in the admin portal, where an Admin can approve it.</small>' : '');
    done.querySelector('.rbtn').focus();
  }

  document.addEventListener('click', ev => {
    const a = ev.target.closest('[data-report]');
    if (!a || ev.ctrlKey || ev.metaKey || ev.shiftKey || typeof HTMLDialogElement === 'undefined') return;
    ev.preventDefault();
    open(a.dataset.report || null, a.dataset.name || '');
  });
  const fromHash = () => { if (location.hash === '#report') open(null); };
  const start = () => { fromHash(); notice(); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
  window.initReports = notice;
  window.addEventListener('hashchange', fromHash);
  window.openReport = open;
})();

// The "Suggest a feature" form, on every page. Any link with data-suggest opens it, and so does the address #suggest.
// Ideas go to /api/suggest (functions/api/suggest.js), which keeps them privately for the admin portal's
// "Feature ideas" (admin-ideas.js). Spam check: Cloudflare Turnstile (site key in <meta name="ts-sitekey">), a hidden
// trap field and the time spent on the form. It uses the error form's dialog styles (dialog.rdlg in site.css).
// In the prototype (window.REPORT_DEMO) nothing is sent: ideas are kept in this browser ('ideasDemo'), where the
// admin portal's Feature ideas shows them.
(() => {
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  // names as KINDS in functions/_lib/ideas.js (the server accepts only these)
  const KINDS = [
    {value: 'New data or series', hint: 'A figure or table you would like to see here',
      icon: '<path d="M4 20V10M10 20V4M16 20v-7"/><path d="M19 3v6M16 6h6"/>'},
    {value: 'A new tool or feature', hint: 'Something new the site could do for you',
      icon: '<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.4 1 1.1 1 1.8V16h5v-.3c0-.7.4-1.4 1-1.8A6 6 0 0 0 12 3Z"/>'},
    {value: 'Make something easier', hint: 'A page or step that is hard to use',
      icon: '<path d="M4 12h12M12 6l6 6-6 6"/><path d="M20 5v14"/>'},
    {value: 'Other', hint: 'Anything else', icon: '<circle cx="12" cy="12" r="9"/><path d="M8 12h.01M12 12h.01M16 12h.01"/>'}];
  const MAX = {title: 90, details: 1500, email: 200};
  const ERR = {
    kind: 'Choose the type of idea.', title: 'Please give your idea a short title (at least 5 characters).',
    details: 'Please tell us a little more (at least 20 characters).', email: 'That email address does not look right.',
    links: 'Please include no more than 2 web links.', too_long: 'Some of the text is too long.',
    check: 'The spam check did not pass. Please try again.', rate: 'Too many ideas from your connection. Please try again in an hour.',
    spam: 'Please take a moment and try again.', full: 'We have a lot of ideas to read right now. Please email hello@statistics.mv.',
    unavailable: 'This form is not working right now. Please email your idea to hello@statistics.mv.'};
  const demo = () => !!window.REPORT_DEMO;
  const sitekey = () => (document.querySelector('meta[name="ts-sitekey"]') || {}).content || '';
  let dlg, opened = 0, token = '', widget = null, kp = null;

  // ---------- the prototype's ideas, in localStorage (shared with admin-ideas.js) ----------
  const KEY = 'ideasDemo';
  const ago = n => new Date(Date.now() - n * 864e5).toISOString();
  const sid = n => (Date.now() - n * 864e5).toString(36).padStart(9, '0') + 'demo';
  function samples() {
    const i = (n, kind, title, details, status, more) => ({id: sid(n), at: ago(n), kind, title, details, page: '/', status, note: '', by: '', email: '', ...more});
    return [
      i(1, 'New data or series', 'Monthly fish catch by atoll', 'It would help my research to see the fish catch for each atoll every month, not only the yearly national total.', 'New', {email: 'researcher@example.org', page: '/theme/FIS/'}),
      i(2, 'A new tool or feature', 'Email me when new tourism figures come out', 'I check tourist arrivals every week. An email or a feed when a new month is added would save time.', 'New'),
      i(5, 'Make something easier', 'Bigger charts on phones', 'On my phone the chart labels are small. A full-screen button for the chart would make it easier to read.', 'Planned', {note: 'Look at a full-screen view for charts.', by: 'aisha.ibrahim@example.com'}),
      i(12, 'New data or series', 'School results by island', 'Exam pass rates for each island would be useful for parents and councils.', 'Not now', {note: 'Not published by the source yet.', by: 'aisha.ibrahim@example.com', page: '/theme/EDU/'}),
      i(30, 'A new tool or feature', 'Dark mode', 'Please add a dark mode for reading at night.', 'Done', {by: 'aisha.ibrahim@example.com', email: 'reader@example.com'}),
    ];
  }
  const store = {
    all() { let a = null; try { a = JSON.parse(localStorage.getItem(KEY)); } catch (e) {} if (!Array.isArray(a)) { a = samples(); store.save(a); } return a; },
    save(a) { try { localStorage.setItem(KEY, JSON.stringify(a)); } catch (e) {} },
    reset() { store.save(samples()); },
    add(x) { const a = store.all(); a.unshift(x); store.save(a); },
  };
  window.smvIdeas = {demo: store, open};

  function loadTurnstile() {
    if (window.turnstile) return Promise.resolve(window.turnstile);
    return new Promise((ok, no) => {
      const s = document.createElement('script');
      s.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';
      s.async = true; s.onload = () => ok(window.turnstile); s.onerror = no;
      document.head.appendChild(s);
    });
  }

  function build() {
    dlg = document.createElement('dialog');
    dlg.className = 'rdlg sdlg';
    dlg.setAttribute('aria-labelledby', 'sdlgH');
    dlg.innerHTML = `<form method="dialog" class="rform" novalidate>
<div class="rhead"><h2 id="sdlgH">Suggest a feature</h2><button type="button" class="rx" data-close aria-label="Close">×</button></div>
<div class="rbody">
<p class="rintro">Is there data you can't find, or something the site could do better? Tell us. We read every idea.</p>
<div class="rf"><span class="rl">Type of idea</span><select name="kind"><option value=""></option>${KINDS.map(k => `<option>${esc(k.value)}</option>`).join('')}</select></div>
<label class="rf"><span class="rl">Your idea in a few words</span><input name="title" maxlength="${MAX.title}" placeholder="For example: monthly fish catch by atoll" autocomplete="off"></label>
<label class="rf"><span class="rl">Tell us more</span><textarea name="details" rows="4" maxlength="${MAX.details}" placeholder="What would you like, and how would it help you?"></textarea><small class="rc" data-for="details"></small></label>
<label class="rf"><span class="rl">Your email <small>(optional)</small></span><input name="email" type="email" maxlength="${MAX.email}" autocomplete="email"><small class="rh">Only used if we need to ask you something. It is never published.</small></label>
<label class="rtrap" aria-hidden="true">Leave this empty<input name="website" tabindex="-1" autocomplete="off"></label>
<div class="rts" id="sTs"></div>
<p class="rnote">Please do not include personal information.</p>
<p class="rmsg" role="alert" id="sMsg"></p>
</div>
<div class="rfoot"><button type="button" class="rbtn2" data-close>Cancel</button><button type="submit" class="rbtn">Send idea</button></div>
</form>
<div class="rdone" hidden><div class="rhead"><h2>Thank you</h2><button type="button" class="rx" data-close aria-label="Close">×</button></div>
<div class="rbody"><p id="sDoneT"></p></div><div class="rfoot"><button type="button" class="rbtn" data-close>Close</button></div></div>`;
    document.body.appendChild(dlg);
    const form = dlg.querySelector('form');
    dlg.addEventListener('click', ev => { if (ev.target.closest('[data-close]') || ev.target === dlg) dlg.close(); });
    const cnt = dlg.querySelector('[data-for="details"]'), d = form.details;
    d.addEventListener('input', () => { cnt.textContent = `${d.value.length} / ${MAX.details}`; });
    form.addEventListener('submit', ev => { ev.preventDefault(); send(form); });
    kp = window.smvPicker ? window.smvPicker(form.kind, KINDS.map(k => ({value: k.value, name: k.value, hint: k.hint, icon: k.icon})),
      {placeholder: 'Choose the type of idea', label: 'Type of idea'}) : null;
    form.kind.addEventListener('change', () => { dlg.querySelector('#sMsg').textContent = ''; });
  }

  async function open() {
    if (!dlg || !dlg.isConnected) { widget = null; build(); }   // pages that swap the whole body drop the dialog
    const form = dlg.querySelector('form'), done = dlg.querySelector('.rdone'), msg = dlg.querySelector('#sMsg');
    form.reset(); form.hidden = false; done.hidden = true; msg.textContent = '';
    if (kp) { kp.close(false); kp.draw(); }
    dlg.querySelector('[data-for="details"]').textContent = `0 / ${MAX.details}`;
    if (!dlg.open) dlg.showModal();
    opened = Date.now();
    if (kp) kp.focus(); else form.kind.focus();
    const btn = form.querySelector('.rbtn');
    btn.disabled = false;
    if (demo()) { dlg.querySelector('#sTs').innerHTML = '<p class="rh">Demo: no spam check and nothing is sent.</p>'; return; }
    if (!sitekey()) { msg.textContent = ERR.unavailable; btn.disabled = true; return; }
    try {
      const ts = await loadTurnstile();
      token = '';
      if (widget != null) ts.reset(widget);
      else widget = ts.render('#sTs', {sitekey: sitekey(), callback: t => { token = t; },
        'expired-callback': () => { token = ''; }, 'error-callback': () => { token = ''; }});
    } catch (e) { msg.textContent = ERR.unavailable; btn.disabled = true; }
  }

  async function send(form) {
    const msg = dlg.querySelector('#sMsg'), btn = form.querySelector('.rbtn');
    const f = {kind: form.kind.value, title: form.title.value.trim(), details: form.details.value.trim(), email: form.email.value.trim(),
      page: location.pathname, hp: form.website.value, ts: token, ms: Date.now() - opened};
    const bad = !f.kind ? 'kind' : f.title.length < 5 ? 'title' : f.details.length < 20 ? 'details' :
      (f.email && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(f.email)) ? 'email' :
      ((f.title + ' ' + f.details).match(/https?:\/\/|www\./gi) || []).length > 2 ? 'links' : '';
    if (bad) { msg.textContent = ERR[bad]; if (bad === 'kind' && kp) kp.focus(); else if (form[bad]) form[bad].focus(); return; }
    if (!demo() && !f.ts) { msg.textContent = 'Please wait for the spam check to finish, then send again.'; return; }
    btn.disabled = true; msg.textContent = '';
    let ok = false, err = '';
    if (demo()) {
      const now = new Date();
      store.add({id: now.getTime().toString(36).padStart(9, '0') + Math.random().toString(36).slice(2, 6).padEnd(4, '0'),
        at: now.toISOString(), kind: f.kind, title: f.title, details: f.details, page: f.page, status: 'New', note: '', by: '', email: f.email});
      ok = true;
    } else {
      try {
        const r = await fetch('/api/suggest', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(f)});
        const d = await r.json().catch(() => ({}));
        if (r.ok && d.ok) ok = true; else err = d.error || 'unavailable';
      } catch (e) { err = 'unavailable'; }
    }
    btn.disabled = false;
    if (!ok) {
      msg.textContent = ERR[err] || ERR.unavailable;
      if (window.turnstile && widget != null) { window.turnstile.reset(widget); token = ''; }
      return;
    }
    form.hidden = true;
    const done = dlg.querySelector('.rdone'); done.hidden = false;
    dlg.querySelector('#sDoneT').innerHTML = 'We got your idea. Our team reads every one' + (f.email ? ', and we may email you if we have a question.' : '.') +
      (demo() ? ' <br><br><small class="u">Prototype: nothing was sent. The idea is kept in this browser and shows under <b>Feature ideas</b> in the admin portal.</small>' : '');
    done.querySelector('.rbtn').focus();
  }

  document.addEventListener('click', ev => {
    const a = ev.target.closest('[data-suggest]');
    if (!a || ev.ctrlKey || ev.metaKey || ev.shiftKey || typeof HTMLDialogElement === 'undefined') return;
    ev.preventDefault();
    open();
  });
  const fromHash = () => { if (location.hash === '#suggest') open(); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', fromHash); else fromHash();
  window.addEventListener('hashchange', fromHash);
})();

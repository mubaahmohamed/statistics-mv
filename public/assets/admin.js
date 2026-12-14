// /admin/: a clickable design prototype of the admin portal. Everything is SAMPLE data, kept in this browser's
// localStorage ('adminDemo', and 'reportsDemo' from report.js) so the actions can be tried; "Reset sample data" puts it
// back. Reported errors is a moderation queue: on the live site it reads /api/admin/reports (functions/api/admin/).
// A real portal needs a server (accounts, payments, ad serving); see the banner on the page.
(() => {
  const KEY = 'adminDemo', REPO = 'mubaahmohamed/statistics-mv', PREFIX = 'Data error: ';
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const today = () => new Date().toISOString().slice(0, 10);
  const addDays = (d, n) => { const x = new Date(d + 'T00:00:00Z'); x.setUTCDate(x.getUTCDate() + n); return x.toISOString().slice(0, 10); };
  const day = d => d ? new Date(d + 'T00:00:00Z').toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'}).replace(/ /g, '\u00a0') : '—';
  const mvr = n => 'MVR ' + Math.round(n).toLocaleString('en-US');
  const num = n => Math.round(n).toLocaleString('en-US');
  const uid = p => p + Math.random().toString(36).slice(2, 8);

  const ROLES = {
    Admin: 'Everything, including user access and plans',
    Editor: 'Reported errors and series data',
    'Ads manager': 'Advertisements',
    Support: 'View users and subscriptions; suspend accounts',
    Member: 'The public site, by their plan',
  };
  const AREAS = ['Overview', 'Users & access', 'Subscriptions', 'Advertisements', 'Data imports', 'Reported errors', 'Activity log'];
  const CAN = {                                    // role -> areas: 2 = manage, 1 = view
    Admin: [2, 2, 2, 2, 2, 2, 1], Editor: [1, 0, 0, 0, 2, 2, 1], 'Ads manager': [1, 0, 0, 2, 0, 0, 1],
    Support: [1, 1, 1, 0, 1, 1, 1], Member: [0, 0, 0, 0, 0, 0, 0],
  };
  const FEATURES = {alerts: 'Email alerts', api: 'API access', bulk: 'Bulk downloads', premium: 'Premium series'};
  const SLOTS = {
    home: {name: 'Home – below the hero', size: '970 × 120'},
    theme: {name: 'Theme pages – sidebar', size: '300 × 250'},
    series: {name: 'Series pages – below the table', size: '728 × 90'},
  };
  const ESTAT = ['Open', 'Under review', 'Confirmed', 'Fixed', 'Not an error'];

  function sample() {
    const t = today();
    const people = [
      ['Aisha Ibrahim', 'Admin', 'premium'], ['Hassan Ali', 'Editor', 'free'], ['Mariyam Shifa', 'Ads manager', 'free'],
      ['Ahmed Naseem', 'Support', 'free'], ['Fathimath Zahra', 'Member', 'pro'], ['Mohamed Rasheed', 'Member', 'alerts'],
      ['Aminath Leena', 'Member', 'premium'], ['Ibrahim Shareef', 'Member', 'pro'], ['Hawwa Nisha', 'Member', 'free'],
      ['Ali Waheed', 'Member', 'alerts'], ['Shaheema Adam', 'Member', 'free'], ['Yoosuf Manik', 'Member', 'pro'],
      ['Research Unit (sample org)', 'Member', 'premium'], ['Nashwa Hameed', 'Member', 'alerts'], ['Adam Faisal', 'Member', 'free'],
    ];
    const users = people.map(([name, role, plan], i) => ({
      id: 'u' + (i + 1), name, email: name.toLowerCase().replace(/[^a-z]+/g, '.').replace(/^\.|\.$/g, '') + '@example.com', role, plan,
      status: i === 10 ? 'Suspended' : i === 14 ? 'Invited' : 'Active', joined: addDays(t, -40 - i * 23), last: i === 14 ? '' : addDays(t, -(i % 6)),
      mfa: role !== 'Member' ? i !== 3 : i % 3 === 0,
    }));
    const plans = [
      {id: 'free', name: 'Free', price: 0, features: [], apiDay: 0, alertsMax: 0, active: true},
      {id: 'alerts', name: 'Alerts', price: 75, features: ['alerts'], apiDay: 0, alertsMax: 20, active: true},
      {id: 'pro', name: 'Data Pro', price: 450, features: ['alerts', 'api', 'bulk'], apiDay: 5000, alertsMax: 100, active: true},
      {id: 'premium', name: 'Premium', price: 900, features: ['alerts', 'api', 'bulk', 'premium'], apiDay: 25000, alertsMax: 500, active: true},
    ];
    const subs = users.filter(u => u.plan !== 'free').map((u, i) => ({
      id: 's' + (i + 1), user: u.id, plan: u.plan, cycle: i % 3 === 0 ? 'Yearly' : 'Monthly',
      status: i === 3 ? 'Past due' : i === 6 ? 'Trialing' : 'Active', start: addDays(t, -30 - i * 41), renews: addDays(t, 3 + i * 4),
    }));
    const keys = users.filter(u => ['pro', 'premium'].includes(u.plan)).map((u, i) => ({
      id: 'k' + (i + 1), user: u.id, prefix: 'smv_live_' + Math.random().toString(36).slice(2, 6) + '…', created: addDays(t, -20 - i * 30),
      used: addDays(t, -i), calls: [1820, 410, 9620, 75, 2300][i % 5], status: 'Active',
    }));
    const ads = [
      {id: 'a1', sponsor: 'Sample Bank', title: 'Savings accounts for everyone', slot: 'home', link: 'https://example.com/bank', color: '#0d6b6f',
        start: addDays(t, -20), end: addDays(t, 40), paused: false, views: 48210, clicks: 392},
      {id: 'a2', sponsor: 'Sample Resort Group', title: 'Island holidays', slot: 'theme', link: 'https://example.com/resort', color: '#b45309',
        start: addDays(t, -60), end: addDays(t, -2), paused: false, views: 91022, clicks: 611},
      {id: 'a3', sponsor: 'Sample Telecom', title: 'Fast home internet', slot: 'series', link: 'https://example.com/telecom', color: '#5b4bd6',
        start: addDays(t, 7), end: addDays(t, 67), paused: false, views: 0, clicks: 0},
      {id: 'a4', sponsor: 'Sample Insurance', title: 'Cover for your boat', slot: 'series', link: 'https://example.com/insure', color: '#1f7a3f',
        start: addDays(t, -10), end: addDays(t, 20), paused: true, views: 12034, clicks: 88},
    ];
    const months = Array.from({length: 12}, (_, i) => { const d = new Date(); d.setUTCDate(1); d.setUTCMonth(d.getUTCMonth() - 11 + i); return d.toISOString().slice(0, 7); });
    const revenue = months.map((m, i) => ({m, v: Math.round(2400 + i * 310 + (i % 3) * 180)}));
    return {v: 1, me: 'u1', users, plans, subs, keys, ads, premium: [], revenue,
      log: [{t: new Date().toISOString(), who: 'Aisha Ibrahim', what: 'Sample data created'}]};
  }

  let S;
  const load = () => { try { S = JSON.parse(localStorage.getItem(KEY)); } catch (e) {} if (!S || S.v !== 1) S = sample(); };
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} };
  const me = () => S.users.find(u => u.id === S.me) || S.users[0];
  const user = id => S.users.find(u => u.id === id) || {name: '(removed user)', email: ''};
  const plan = id => S.plans.find(p => p.id === id) || {name: id, price: 0, features: []};
  const log = what => { S.log.unshift({t: new Date().toISOString(), who: me().name, what}); S.log = S.log.slice(0, 200); save(); };
  const adState = a => a.paused ? 'Paused' : a.end < today() ? 'Ended' : a.start > today() ? 'Scheduled' : 'Live';
  const monthly = s => { const p = plan(s.plan); return s.status === 'Cancelled' || s.status === 'Trialing' ? 0 : s.cycle === 'Yearly' ? p.price * 10 / 12 : p.price; };

  let root, tab = 'Overview', live = null, liveMsg = '';
  const chip = (txt, cls) => `<span class="es es-${(cls || txt).replace(/ /g, '-').toLowerCase()}">${esc(txt)}</span>`;

  // ---------- views ----------
  function overview() {
    const members = S.users.filter(u => u.role === 'Member'), act = S.subs.filter(s => ['Active', 'Past due'].includes(s.status));
    const mrr = S.subs.reduce((a, s) => a + monthly(s), 0), errs = errorRows(), waiting = errs.filter(r => r.m === 'pending').length,
      open = errs.filter(r => r.m === 'approved' && !['Fixed', 'Not an error'].includes(r.s)).length;
    const liveAds = S.ads.filter(a => adState(a) === 'Live').length;
    const byPlan = S.plans.filter(p => p.id !== 'free').map(p => ({p, n: S.subs.filter(s => s.plan === p.id && s.status !== 'Cancelled').length}));
    const max = Math.max(1, ...byPlan.map(x => x.n));
    const rv = S.revenue, rmax = Math.max(...rv.map(x => x.v)), W = 560, H = 150, bw = W / rv.length;
    const bars = rv.map((x, i) => { const h = Math.max(2, x.v / rmax * (H - 24)); return `<g><title>${x.m}: ${mvr(x.v)}</title><rect class="arb" x="${i * bw + 4}" y="${H - 18 - h}" width="${bw - 8}" height="${h}" rx="3"/>` +
      (i % 2 ? '' : `<text x="${i * bw + bw / 2}" y="${H - 4}" text-anchor="middle">${new Date(x.m + '-01T00:00:00Z').toLocaleDateString('en-GB', {month: 'short', timeZone: 'UTC'})}</text>`) + '</g>'; }).join('');
    return `<h2>Overview</h2>
<div class="akpis">
<div class="akpi"><span>Members</span><b>${num(members.length)}</b><small>${S.users.filter(u => u.status === 'Invited').length} invited</small></div>
<div class="akpi"><span>Paying subscriptions</span><b>${num(act.length)}</b><small>${S.subs.filter(s => s.status === 'Past due').length} past due</small></div>
<div class="akpi"><span>Monthly revenue</span><b>${mvr(mrr)}</b><small>yearly plans spread by month</small></div>
<div class="akpi"><span>Reports to approve</span><b>${waiting}</b><small>${open} open on the site</small></div>
${(c => c ? `<div class="akpi"><span>Imports in progress</span><b>${c.busy}</b><small>${c.failed} failed</small></div>` : '')(DATA && DATA.counts())}
<div class="akpi"><span>Live adverts</span><b>${liveAds}</b><small>${S.ads.filter(a => adState(a) === 'Scheduled').length} scheduled</small></div>
</div>
<div class="agrid2">
<div class="acard"><h3>Revenue, last 12 months</h3><svg class="arev" viewBox="0 0 ${W} ${H}" role="img" aria-label="Revenue by month, sample data">${bars}</svg></div>
<div class="acard"><h3>Subscriptions by plan</h3>${byPlan.map(x => `<div class="ahb"><span>${esc(x.p.name)}</span><i><em style="width:${x.n / max * 100}%"></em></i><b>${x.n}</b></div>`).join('')}</div>
</div>
<div class="acard"><h3>Recent activity</h3>${logTable(S.log.slice(0, 6))}</div>`;
  }

  function users() {
    const f = root.querySelector('#auF') ? Object.fromEntries(['auQ', 'auRole', 'auStat', 'auPlan'].map(k => [k, root.querySelector('#' + k).value])) : {auQ: '', auRole: '', auStat: '', auPlan: ''};
    const rows = S.users.filter(u => (!f.auQ || (u.name + ' ' + u.email).toLowerCase().includes(f.auQ.toLowerCase())) &&
      (!f.auRole || u.role === f.auRole) && (!f.auStat || u.status === f.auStat) && (!f.auPlan || u.plan === f.auPlan));
    const sel = (id, label, opts, v) => `<label>${label}<select id="${id}"><option value="">All</option>${opts.map(o => `<option value="${esc(o[0])}"${o[0] === v ? ' selected' : ''}>${esc(o[1])}</option>`).join('')}</select></label>`;
    return `<div class="ahead"><h2>Users &amp; access</h2><button type="button" class="abtn" data-a="invite">Invite user</button></div>
<div class="viz-ctl ftr" id="auF"><label>Search<input type="search" id="auQ" value="${esc(f.auQ)}" placeholder="Name or email…" autocomplete="off"></label>
${sel('auRole', 'Role', Object.keys(ROLES).map(r => [r, r]), f.auRole)}${sel('auStat', 'Status', ['Active', 'Suspended', 'Invited'].map(r => [r, r]), f.auStat)}
${sel('auPlan', 'Plan', S.plans.map(p => [p.id, p.name]), f.auPlan)}<span class="cnt">${rows.length} of ${S.users.length} users</span></div>
<div class="dtw"><table class="dt atable"><thead><tr><th class="s">User</th><th>Role</th><th>Plan</th><th>Status</th><th>Last seen</th><th></th></tr></thead><tbody>
${rows.map(u => `<tr><td class="s"><b>${esc(u.name)}</b><br><small class="u">${esc(u.email)}</small></td>
<td><select data-a="role" data-id="${u.id}" aria-label="Role of ${esc(u.name)}">${Object.keys(ROLES).map(r => `<option${r === u.role ? ' selected' : ''}>${r}</option>`).join('')}</select></td>
<td>${esc(plan(u.plan).name)}</td><td>${chip(u.status)}<br><small class="${u.mfa ? 'u' : 'awarn'}">2-step ${u.mfa ? 'on' : 'off'}</small></td><td>${u.last ? day(u.last) : '—'}<br><small class="u">joined ${day(u.joined)}</small></td>
<td class="aact">${u.status === 'Suspended' ? `<button type="button" data-a="unsuspend" data-id="${u.id}">Reactivate</button>` : u.status === 'Invited' ? `<button type="button" data-a="resend" data-id="${u.id}">Resend invite</button>` : `<button type="button" data-a="suspend" data-id="${u.id}">Suspend</button>`}
<button type="button" data-a="reset" data-id="${u.id}" title="Sign out everywhere and send a new sign-in link">Reset</button><button type="button" data-a="remove" data-id="${u.id}" class="adanger">Remove</button></td></tr>`).join('') || '<tr><td colspan="6" class="s aempty">No users match.</td></tr>'}
</tbody></table></div>
<h3 class="asub">Roles and what they can do</h3>
<div class="dtw"><table class="dt atable"><thead><tr><th class="s">Role</th>${AREAS.map(a => `<th>${a}</th>`).join('')}</tr></thead><tbody>
${Object.keys(ROLES).map(r => `<tr><td class="s"><b>${r}</b><br><small class="u">${esc(ROLES[r])}</small></td>${CAN[r].map(c => `<td>${c === 2 ? 'Manage' : c === 1 ? 'View' : '<span class="u">—</span>'}</td>`).join('')}</tr>`).join('')}
</tbody></table></div>`;
  }

  function subscriptions() {
    const st = (root.querySelector('#asStat') || {}).value || '';
    const rows = S.subs.filter(s => !st || s.status === st);
    return `<div class="ahead"><h2>Subscriptions</h2><button type="button" class="abtn" data-a="newplan">New plan</button></div>
<h3 class="asub">Plans</h3><div class="aplans">${S.plans.map(p => `<div class="aplan${p.active ? '' : ' off'}"><div class="aph"><b>${esc(p.name)}</b>${p.active ? '' : chip('Hidden', 'not-an-error')}</div>
<div class="app">${mvr(p.price)}<small> / month</small></div><ul>${Object.keys(FEATURES).map(k => `<li class="${p.features.includes(k) ? 'y' : 'n'}">${FEATURES[k]}${k === 'api' && p.apiDay && p.features.includes(k) ? ` <small>(${num(p.apiDay)} calls a day)</small>` : ''}${k === 'alerts' && p.alertsMax && p.features.includes(k) ? ` <small>(up to ${p.alertsMax} series)</small>` : ''}</li>`).join('')}</ul>
<div class="apn">${S.subs.filter(s => s.plan === p.id && s.status !== 'Cancelled').length} subscribers</div>${p.id === 'free' ? '' : `<button type="button" data-a="editplan" data-id="${p.id}">Edit plan</button>`}</div>`).join('')}</div>
<div class="viz-ctl ftr"><label>Status<select id="asStat"><option value="">All</option>${['Active', 'Trialing', 'Past due', 'Cancelled'].map(x => `<option${x === st ? ' selected' : ''}>${x}</option>`).join('')}</select></label><span class="cnt">${rows.length} subscriptions</span></div>
<div class="dtw"><table class="dt atable asubs"><thead><tr><th class="s">Subscriber</th><th>Plan</th><th>Status</th><th class="n">Per month</th><th>Renews</th><th></th></tr></thead><tbody>
${rows.map(s => { const u = user(s.user); return `<tr><td class="s"><b>${esc(u.name)}</b><br><small class="u">${esc(u.email)}</small></td>
<td data-l="Plan"><select data-a="subplan" data-id="${s.id}" aria-label="Plan of ${esc(u.name)}">${S.plans.filter(p => p.id !== 'free').map(p => `<option value="${p.id}"${p.id === s.plan ? ' selected' : ''}>${esc(p.name)}</option>`).join('')}</select></td>
<td data-l="Status">${chip(s.status)}</td><td class="n" data-l="Per month">${mvr(monthly(s))}<br><small class="u">billed ${s.cycle.toLowerCase()}</small></td><td data-l="Renews">${s.status === 'Cancelled' ? '—' : day(s.renews)}<br><small class="u">since ${day(s.start)}</small></td>
<td class="aact">${s.status === 'Cancelled' ? `<button type="button" data-a="resub" data-id="${s.id}">Reactivate</button>` : `<button type="button" data-a="cancel" data-id="${s.id}" class="adanger">Cancel</button>`}${s.status === 'Past due' ? `<button type="button" data-a="remind" data-id="${s.id}" title="Email a payment reminder">Remind</button>` : ''}</td></tr>`; }).join('') || '<tr><td colspan="6" class="s aempty">No subscriptions match.</td></tr>'}
</tbody></table></div>
<h3 class="asub">API keys</h3>
<div class="dtw"><table class="dt atable"><thead><tr><th class="s">Owner</th><th>Key</th><th>Created</th><th>Last used</th><th class="n">Calls today</th><th>Status</th><th></th></tr></thead><tbody>
${S.keys.map(k => `<tr><td class="s">${esc(user(k.user).name)}</td><td><code>${esc(k.prefix)}</code></td><td>${day(k.created)}</td><td>${day(k.used)}</td><td class="n">${num(k.calls)}</td><td>${chip(k.status)}</td>
<td class="aact">${k.status === 'Active' ? `<button type="button" data-a="revoke" data-id="${k.id}" class="adanger">Revoke</button>` : ''}</td></tr>`).join('')}
</tbody></table></div>
<h3 class="asub">Premium series</h3>
<p class="lede2 asmall">Series only Premium subscribers can open. ${S.premium.length ? '' : 'None yet: every series is free to view.'}</p>
<div class="aprem">${S.premium.map(id => `<span class="atag">${esc(id)} ${esc(seriesName(id))}<button type="button" data-a="unprem" data-id="${esc(id)}" aria-label="Remove ${esc(id)}">×</button></span>`).join('')}</div>
<div class="viz-ctl"><label>Add a series<input list="aSeriesList" id="aPremAdd" placeholder="Type a name or ID…" autocomplete="off"></label><button type="button" class="abtn" data-a="addprem">Add</button></div>
<datalist id="aSeriesList">${SERIES.map(x => `<option value="${esc(x.i)}">${esc(x.n)}</option>`).join('')}</datalist>`;
  }

  function ads() {
    return `<div class="ahead"><h2>Advertisements</h2><button type="button" class="abtn" data-a="newad">New campaign</button></div>
<p class="lede2 asmall">Direct sponsors only. Adverts are plain images and links served from statistics.mv, with no tracking cookies; views and clicks are counted on our side.</p>
<h3 class="asub">Ad slots</h3><div class="aslots">${Object.entries(SLOTS).map(([k, s]) => { const now = S.ads.find(a => a.slot === k && adState(a) === 'Live');
      return `<div class="aslot"><b>${esc(s.name)}</b><small class="u">${s.size} px</small><div class="aprev" style="${now ? `background:${esc(now.color)}` : ''}">${now ? `<span>${esc(now.sponsor)}</span>${esc(now.title)}` : '<i>Empty: nothing shows</i>'}</div></div>`; }).join('')}</div>
<h3 class="asub">Campaigns</h3>
<div class="dtw"><table class="dt atable"><thead><tr><th class="s">Sponsor and advert</th><th>Slot</th><th>Runs</th><th>Status</th><th class="n">Views</th><th class="n">Clicks</th><th class="n">Click rate</th><th></th></tr></thead><tbody>
${S.ads.map(a => { const s = adState(a); return `<tr><td class="s"><span class="aswatch" style="background:${esc(a.color)}"></span><b>${esc(a.sponsor)}</b><br><small class="u">${esc(a.title)} · ${esc(a.link)}</small></td>
<td>${esc(SLOTS[a.slot].name)}</td><td>${day(a.start)} – ${day(a.end)}</td><td>${chip(s)}</td><td class="n">${num(a.views)}</td><td class="n">${num(a.clicks)}</td><td class="n">${a.views ? (a.clicks / a.views * 100).toFixed(2) + '%' : '—'}</td>
<td class="aact">${s === 'Ended' ? '' : `<button type="button" data-a="${a.paused ? 'resume' : 'pause'}" data-id="${a.id}">${a.paused ? 'Resume' : 'Pause'}</button>`}<button type="button" data-a="editad" data-id="${a.id}">Edit</button><button type="button" data-a="delad" data-id="${a.id}" class="adanger">Delete</button></td></tr>`; }).join('') || '<tr><td colspan="8" class="s aempty">No campaigns yet.</td></tr>'}
</tbody></table></div>`;
  }

  // Reported errors: the moderation queue. A new report waits here (hidden from the site) until an Admin approves it
  // (it is then shown on its series page) or rejects it (never shown). On the live site the reports come from
  // /api/admin/reports (behind Cloudflare Access); here they are the prototype's, kept in this browser by report.js.
  const RS = () => window.smvReports ? window.smvReports.demo : {all: () => [], save() {}, reset() {}};
  function errorRows() { return live ? live : RS().all(); }
  const canApprove = () => live ? !!(liveMe && liveMe.admin) : (signedIn() || {}).role === 'Admin';
  let eview = '';
  const MODS = [['pending', 'Waiting for approval'], ['approved', 'On the site'], ['rejected', 'Rejected']];
  function errors() {
    const rows = errorRows(), m = signedIn(), admin = canApprove();
    const cnt = Object.fromEntries(MODS.map(([k]) => [k, rows.filter(r => r.m === k).length]));
    if (!eview) eview = cnt.pending ? 'pending' : 'approved';
    const mine = rows.filter(r => r.m === eview).sort((a, b) => (b.c > a.c ? 1 : b.c < a.c ? -1 : b.n - a.n));
    const name = r => { const sid = r.id || (r.t.match(/^([A-Z]{3}\.\d+\.\d+)/) || [])[1] || ''; return {sid, nm: sid ? r.t.slice(sid.length).trim() : r.t}; };
    const link = r => { const {sid, nm} = name(r); return `${sid ? `<a href="${esc((!window.PROTO && (document.getElementById('admin') || {dataset: {}}).dataset.site || ''))}/series/${esc(sid)}/">${esc(nm)}</a>` : esc(nm)} <small class="u">${esc(sid)}</small>`; };
    const field = (k, v) => v ? `<dt>${k}</dt><dd>${esc(v)}</dd>` : '';
    const who = r => r.email ? `<a href="mailto:${esc(r.email)}">${esc(r.email)}</a> <small class="u">(private, never shown)</small>` : '<span class="u">No email given</span>';
    const staff = S.users.filter(u => ['Admin', 'Editor'].includes(u.role) && u.status === 'Active');
    const tabs = `<div class="seg eseg" role="group" aria-label="Reports">${MODS.map(([k, t]) => `<button type="button" data-a="eview" data-v="${k}" aria-pressed="${k === eview}">${t} <b>${cnt[k]}</b></button>`).join('')}</div>`;
    const lede = `<p class="lede2 asmall">${live ? 'Live: reports from the form on statistics.mv.' : 'Prototype: sample reports, plus any you send with the form in this browser.'}
New reports are <b>hidden from the site</b> until an Admin approves them; an approved report is shown on its series page with its status and replies.${admin ? '' : ` <b>Only an Admin can approve or reject reports</b>; your role (${esc(m.role)}) can update the status of approved ones.`}</p>`;
    let body;
    if (eview === 'pending') {
      body = mine.length ? `<div class="equeue">${mine.map(r => `<article class="ecard" id="er${r.n}"><header><h3>${link(r)}</h3><small class="u">#${r.n} · reported ${day(r.c)}</small></header>
<dl class="edl">${field('Type of error', r.kind)}${field('Period', r.period)}${field('What looks wrong', r.problem)}${field('Correct figure and source', r.correct)}<dt>Reporter</dt><dd>${who(r)}</dd></dl>
<div class="eact">${admin ? `<button type="button" class="abtn" data-a="eapprove" data-n="${r.n}">Approve and show on site</button><button type="button" class="adanger" data-a="ereject" data-n="${r.n}">Reject</button>` :
        '<span class="u asmall">Waiting for an Admin.</span>'}${r.u ? `<a href="${esc(r.u)}" target="_blank" rel="noopener">Open issue ›</a>` : ''}</div></article>`).join('')}</div>`
        : '<p class="aempty">No reports are waiting. New reports from the form appear here first.</p>';
    } else if (eview === 'approved') {
      const st = (root.querySelector('#aeStat') || {}).value || '', shown = mine.filter(r => !st || r.s === st);
      const n = {}; mine.forEach(r => n[r.s] = (n[r.s] || 0) + 1);
      body = `<div class="estat">${ESTAT.map(s => `<span><b>${n[s] || 0}</b> ${s.toLowerCase()}</span>`).join('')}</div>
<div class="viz-ctl ftr"><label>Status<select id="aeStat"><option value="">All</option>${ESTAT.map(x => `<option${x === st ? ' selected' : ''}>${x}</option>`).join('')}</select></label><span class="cnt">${shown.length} reports</span></div>
<div class="dtw"><table class="dt atable etab"><thead><tr><th class="n">#</th><th class="s">Series and report</th><th>Status</th><th>Assigned to</th><th>Last update</th><th></th></tr></thead><tbody>
${shown.map(r => `<tr><td class="n">${r.n}</td><td class="s"><b>${link(r)}</b><br><small>${esc([r.kind, r.period].filter(Boolean).join(' · '))}</small>${r.note ? `<br><small class="anote">${esc(r.note)}</small>` : ''}</td>
<td><select data-a="estat" data-n="${r.n}" aria-label="Status of report ${r.n}">${ESTAT.map(x => `<option${x === r.s ? ' selected' : ''}>${x}</option>`).join('')}</select></td>
<td>${live ? esc(r.who || '—') : `<select data-a="eassign" data-n="${r.n}" aria-label="Assign report ${r.n}"><option value="">Nobody</option>${staff.map(u => `<option${u.name === r.who ? ' selected' : ''}>${esc(u.name)}</option>`).join('')}</select>`}</td>
<td>${day(r.d)}</td>
<td class="aact"><button type="button" data-a="ereply" data-n="${r.n}">Reply</button>${admin ? `<button type="button" class="adanger" data-a="ereject" data-n="${r.n}">Hide</button>` : ''}${r.u ? `<a href="${esc(r.u)}" target="_blank" rel="noopener">Issue ›</a>` : ''}</td></tr>`).join('') || '<tr><td colspan="6" class="s aempty">No reports match.</td></tr>'}
</tbody></table></div>`;
    } else {
      body = `<div class="dtw"><table class="dt atable etab"><thead><tr><th class="n">#</th><th class="s">Series and report</th><th>Reported</th><th></th></tr></thead><tbody>
${mine.map(r => `<tr><td class="n">${r.n}</td><td class="s"><b>${link(r)}</b><br><small>${esc([r.kind, r.period].filter(Boolean).join(' · '))}</small><br><small class="u">${esc((r.problem || '').slice(0, 160))}</small></td><td>${day(r.c)}</td>
<td class="aact">${admin ? `<button type="button" data-a="eapprove" data-n="${r.n}">Approve</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="4" class="s aempty">No rejected reports.</td></tr>'}
</tbody></table></div>`;
    }
    return `<div class="ahead"><h2>Reported errors</h2><a class="abtn" href="https://github.com/${REPO}/issues" target="_blank" rel="noopener">Open on GitHub ›</a></div>
${lede}${tabs}${body}
<p class="asmall u">${liveMsg ? esc(liveMsg) + ' ' : ''}Each report is a GitHub issue; approving adds the label <code>approved</code>, rejecting adds <code>rejected</code> and closes it.
A reporter's email is private: it is kept in Cloudflare (REPORTS_KV), never on GitHub or the site.</p>`;
  }

  function logTable(rows) {
    return `<div class="dtw"><table class="dt atable"><thead><tr><th>When</th><th class="s">Who</th><th class="s">What</th></tr></thead><tbody>${rows.map(l =>
      `<tr><td>${new Date(l.t).toLocaleString('en-GB', {day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'})}</td><td class="s">${esc(l.who)}</td><td class="s">${esc(l.what)}</td></tr>`).join('')}</tbody></table></div>`;
  }
  const activity = () => `<div class="ahead"><h2>Activity log</h2></div><p class="lede2 asmall">Every change made in the portal, newest first.</p>${logTable(S.log)}`;

  // ---------- dialogs ----------
  // every drop-down in the portal is the site's own (smvPicker in picker.js) over the native <select>, which keeps the
  // value, the form field and the change event: a hint under each choice, a coloured dot for a status, a filter for long lists
  const STATUS = new Set(['Active', 'Suspended', 'Invited', 'Trialing', 'Past due', 'Cancelled', 'Open', 'Under review', 'Confirmed', 'Fixed', 'Not an error']);
  const dot = v => `<circle cx="12" cy="12" r="5" class="es-${v.replace(/ /g, '-').toLowerCase()}" fill="currentColor" stroke="none"/>`;
  function hintOf(sel, v) {
    const k = sel.dataset.a || sel.name || sel.id;
    if (!v) return '';
    if (/^(role|auRole)$/.test(k)) return ROLES[v] || '';
    if (/^(subplan|plan|auPlan)$/.test(k)) { const p = S.plans.find(x => x.id === v); return p ? (p.price ? `${mvr(p.price)} a month` : 'No charge') : ''; }
    if (k === 'slot') return SLOTS[v] ? SLOTS[v].size + ' px' : '';
    if (k === 'eassign') { const u = S.users.find(x => x.name === v); return u ? u.role : ''; }
    return '';
  }
  function pretty(scope) {
    if (!window.smvPicker || !scope) return;
    for (const sel of scope.querySelectorAll('select:not(.dd-native)')) {
      const items = [...sel.options].map(o => ({value: o.value, name: o.textContent, hint: hintOf(sel, o.value),
        icon: STATUS.has(o.value) ? dot(o.value) : ''}));
      const lab = sel.getAttribute('aria-label') || (sel.closest('label') ? sel.closest('label').firstChild.textContent.trim() : '');
      window.smvPicker(sel, items, {label: lab, search: items.length > 8 ? 'Filter' : '', minWidth: items.some(x => x.hint) ? 300 : 200});
      if (sel.closest('td')) sel.nextElementSibling.classList.add('kp-sm');
    }
  }
  function dialog(title, fields, onSave, saveLabel) {
    const d = document.createElement('dialog');
    d.className = 'adlg';
    d.innerHTML = `<form method="dialog"><h3>${esc(title)}</h3>${fields}<div class="adlgb"><button type="button" data-close>Cancel</button><button type="submit" class="abtn">${esc(saveLabel || 'Save')}</button></div></form>`;
    document.body.appendChild(d);
    pretty(d);
    d.querySelector('[data-close]').addEventListener('click', () => d.close());
    d.addEventListener('close', () => d.remove());
    d.querySelector('form').addEventListener('submit', e => {
      const fd = Object.fromEntries(new FormData(e.target));
      fd._all = [...e.target.querySelectorAll('input[type=checkbox]')].filter(x => x.checked).map(x => x.value);
      if (onSave(fd) === false) e.preventDefault(); else render();
    });
    d.showModal();
    const first = d.querySelector('input:not([type=hidden]),textarea,.kp-btn'); if (first) first.focus();
  }
  const fld = (label, html) => `<label class="af">${label}${html}</label>`;

  function adDialog(a) {
    const n = a || {sponsor: '', title: '', slot: 'series', link: 'https://', color: '#0d6b6f', start: today(), end: addDays(today(), 30)};
    dialog(a ? 'Edit campaign' : 'New campaign',
      fld('Sponsor', `<input name="sponsor" required value="${esc(n.sponsor)}">`) + fld('Advert text', `<input name="title" required value="${esc(n.title)}">`) +
      fld('Link', `<input name="link" type="url" required value="${esc(n.link)}">`) +
      fld('Slot', `<select name="slot">${Object.entries(SLOTS).map(([k, s]) => `<option value="${k}"${k === n.slot ? ' selected' : ''}>${esc(s.name)} (${s.size})</option>`).join('')}</select>`) +
      `<div class="af2">${fld('Starts', `<input name="start" type="date" required value="${n.start}">`)}${fld('Ends', `<input name="end" type="date" required value="${n.end}">`)}</div>` +
      fld('Banner colour (image upload comes with the real portal)', `<input name="color" type="color" value="${esc(n.color)}">`),
      f => {
        if (f.end < f.start) { alert('The end date is before the start date.'); return false; }
        if (a) { Object.assign(a, {sponsor: f.sponsor, title: f.title, link: f.link, slot: f.slot, start: f.start, end: f.end, color: f.color}); log(`Edited advert "${f.title}" (${f.sponsor})`); }
        else { S.ads.unshift({id: uid('a'), sponsor: f.sponsor, title: f.title, link: f.link, slot: f.slot, start: f.start, end: f.end, color: f.color, paused: false, views: 0, clicks: 0}); log(`Created advert "${f.title}" for ${f.sponsor}`); }
        save();
      });
  }
  function planDialog(p) {
    const n = p || {name: '', price: 100, features: [], apiDay: 0, alertsMax: 20, active: true};
    dialog(p ? `Edit plan: ${p.name}` : 'New plan',
      fld('Name', `<input name="name" required value="${esc(n.name)}">`) + fld('Price, MVR a month', `<input name="price" type="number" min="0" step="5" required value="${n.price}">`) +
      `<fieldset class="af"><legend>Includes</legend>${Object.entries(FEATURES).map(([k, v]) => `<label class="ack"><input type="checkbox" value="${k}"${n.features.includes(k) ? ' checked' : ''}> ${v}</label>`).join('')}</fieldset>` +
      `<div class="af2">${fld('API calls a day', `<input name="apiDay" type="number" min="0" step="100" value="${n.apiDay}">`)}${fld('Series with alerts', `<input name="alertsMax" type="number" min="0" value="${n.alertsMax}">`)}</div>` +
      `<label class="ack"><input type="checkbox" name="active" value="active"${n.active ? ' checked' : ''}> Offered to new subscribers</label>`,
      f => {
        const v = {name: f.name, price: +f.price, features: f._all.filter(x => FEATURES[x]), apiDay: +f.apiDay, alertsMax: +f.alertsMax, active: f._all.includes('active')};
        if (p) { Object.assign(p, v); log(`Edited plan ${v.name}: ${mvr(v.price)} a month`); }
        else { S.plans.push({id: uid('p'), ...v}); log(`Created plan ${v.name}`); }
        save();
      });
  }
  function inviteDialog() {
    dialog('Invite user', fld('Name', '<input name="name" required>') + fld('Email', '<input name="email" type="email" required>') +
      fld('Role', `<select name="role">${Object.keys(ROLES).map(r => `<option${r === 'Member' ? ' selected' : ''}>${r}</option>`).join('')}</select>`) +
      fld('Plan', `<select name="plan">${S.plans.map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join('')}</select>`) +
      '<p class="asmall u">They get an email with a sign-in link (in the real portal). Staff roles must turn on 2-step sign-in.</p>',
      f => {
        if (S.users.some(u => u.email.toLowerCase() === f.email.toLowerCase())) { alert('A user with that email already exists.'); return false; }
        const u = {id: uid('u'), name: f.name, email: f.email, role: f.role, plan: f.plan, status: 'Invited', joined: today(), last: '', mfa: false};
        S.users.push(u);
        if (f.plan !== 'free') S.subs.push({id: uid('s'), user: u.id, plan: f.plan, cycle: 'Monthly', status: 'Trialing', start: today(), renews: addDays(today(), 14)});
        log(`Invited ${f.name} as ${f.role}`); save();
      }, 'Send invite');
  }

  // ---------- actions ----------
  const AREA_OF = {invite: 1, role: 1, suspend: 1, unsuspend: 1, resend: 1, reset: 1, remove: 1,
    newplan: 2, editplan: 2, subplan: 2, cancel: 2, resub: 2, remind: 2, revoke: 2, addprem: 2, unprem: 2,
    newad: 3, editad: 3, pause: 3, resume: 3, delad: 3, estat: 5, eassign: 5, ereply: 5, eapprove: 5, ereject: 5, eview: 5, resetdemo: 0};
  const SUPPORT_OK = ['suspend', 'unsuspend', 'resend', 'reset', 'remind'];   // what Support may do in view-only areas
  function allowed(a) {
    const m = signedIn(); if (!m || !(a in AREA_OF)) return true;
    return CAN[m.role][AREA_OF[a]] === 2 || (m.role === 'Support' && SUPPORT_OK.includes(a)) || a === 'resetdemo' || a === 'eview';
  }
  function act(a, el) {
    if (!allowed(a)) { flash(`Your role (${me().role}) can only view this section.`); if (el.tagName === 'SELECT') render(); return; }
    const id = el.dataset.id, n = +el.dataset.n, u = S.users.find(x => x.id === id), s = S.subs.find(x => x.id === id), ad = S.ads.find(x => x.id === id);
    if (/^e(stat|assign|reply|approve|reject|view)$/.test(a)) return report(a, el, n);
    if (a.startsWith('di:')) return DATA && DATA.act(a.slice(3), el);
    switch (a) {
      case 'invite': return inviteDialog();
      case 'role':
        if (u.id === S.me && el.value !== 'Admin') { alert('You cannot remove your own Admin role.'); el.value = u.role; return; }
        log(`Changed ${u.name}'s role from ${u.role} to ${el.value}`); u.role = el.value; break;
      case 'suspend': if (u.id === S.me) return alert('You cannot suspend yourself.'); if (!confirm(`Suspend ${u.name}? They are signed out and cannot sign in.`)) return; u.status = 'Suspended'; log(`Suspended ${u.name}`); break;
      case 'unsuspend': u.status = 'Active'; log(`Reactivated ${u.name}`); break;
      case 'resend': log(`Resent the invite to ${u.email}`); flash(`Invite sent again to ${u.email} (sample: no email is sent).`); break;
      case 'reset': if (!confirm(`Sign ${u.name} out everywhere and email them a new sign-in link?`)) return; log(`Reset sign-in for ${u.name}`); flash('Sign-in reset (sample: no email is sent).'); break;
      case 'remove':
        if (u.id === S.me) return alert('You cannot remove yourself.');
        if (!confirm(`Remove ${u.name}? Their subscription is cancelled and API keys revoked.`)) return;
        S.users = S.users.filter(x => x !== u); S.subs.forEach(x => { if (x.user === u.id) x.status = 'Cancelled'; }); S.keys.forEach(k => { if (k.user === u.id) k.status = 'Revoked'; });
        log(`Removed ${u.name}`); break;
      case 'newplan': return planDialog();
      case 'editplan': return planDialog(S.plans.find(p => p.id === id));
      case 'subplan': { const was = plan(s.plan).name, su = S.users.find(x => x.id === s.user); s.plan = el.value; if (su) su.plan = el.value; log(`Moved ${user(s.user).name} from ${was} to ${plan(el.value).name}`); break; }
      case 'cancel': if (!confirm(`Cancel ${user(s.user).name}'s ${plan(s.plan).name} subscription? It stops at the end of the paid period.`)) return; s.status = 'Cancelled'; log(`Cancelled ${user(s.user).name}'s ${plan(s.plan).name} subscription`); break;
      case 'resub': s.status = 'Active'; s.renews = addDays(today(), 30); log(`Reactivated ${user(s.user).name}'s subscription`); break;
      case 'remind': log(`Sent a payment reminder to ${user(s.user).name}`); flash('Reminder sent (sample: no email is sent).'); break;
      case 'revoke': { const k = S.keys.find(x => x.id === id); if (!confirm('Revoke this API key? Apps using it stop working at once.')) return; k.status = 'Revoked'; log(`Revoked API key ${k.prefix} of ${user(k.user).name}`); break; }
      case 'addprem': {
        const v = root.querySelector('#aPremAdd').value.trim(), x = SERIES.find(z => z.i === v || z.n.toLowerCase() === v.toLowerCase());
        if (!x) return alert('Pick a series from the list.'); if (!S.premium.includes(x.i)) { S.premium.push(x.i); log(`Made ${x.i} ${x.n} a premium series`); } break;
      }
      case 'unprem': S.premium = S.premium.filter(x => x !== id); log(`Made ${id} free to view again`); break;
      case 'newad': return adDialog();
      case 'editad': return adDialog(ad);
      case 'pause': ad.paused = true; log(`Paused advert "${ad.title}"`); break;
      case 'resume': ad.paused = false; log(`Resumed advert "${ad.title}"`); break;
      case 'delad': if (!confirm(`Delete the campaign "${ad.title}"?`)) return; S.ads = S.ads.filter(x => x !== ad); log(`Deleted advert "${ad.title}"`); break;
      case 'pick': L.email = el.dataset.email; L.err = ''; render(); { const i = root.querySelector('input[name=email]'); if (i) i.focus(); } return;
      case 'help': L.stage = 'help'; L.err = ''; render(); return;
      case 'back': L = {stage: 'email', uid: '', email: L.email, tries: 0, until: 0, err: '', sent: 0}; render(); return;
      case 'resendcode':
        if (Date.now() - L.sent < 30000) { L.err = `Wait ${Math.ceil((30000 - Date.now() + L.sent) / 1000)} seconds before asking for a new code.`; render(); return; }
        L.sent = Date.now(); L.err = ''; render(); flash('A new code was sent (sample: no email is sent).'); return;
      case 'signout': log('Signed out'); session.set(''); tab = 'Overview'; render(); return;
      case 'resetdemo': if (!confirm('Put back the sample data? Your changes in this browser are lost.')) return; S = sample(); RS().reset(); if (DATA) DATA.reset(); eview = ''; save(); session.set(''); break;
      default: return;
    }
    save(); render();
  }
  // one report: approve, reject (or hide), status, assign, reply. Live: POST /api/admin/reports/<n>, then reload
  async function report(a, el, n) {
    if (a === 'eview') { eview = el.dataset.v; render(); return; }
    const rows = errorRows(), r = rows.find(x => x.n === n);
    if (!r) return;
    const label = `#${n} (${r.t})`;
    if ((a === 'eapprove' || a === 'ereject') && !canApprove()) { flash('Only an Admin can approve or reject reports.'); return; }
    if (a === 'ereject' && !confirm(r.m === 'approved' ? `Hide report ${label} from the site? It moves to Rejected.` :
      `Reject report ${label}? It is never shown on the site. Use this for spam and reports that are not about the data.`)) return;
    if (a === 'ereply') return dialog(`Reply to report #${n}`, fld('Reply (shown under the report on the series page)',
      '<textarea name="text" rows="4" required maxlength="2000"></textarea>'), f => {
      if (!f.text.trim()) { alert('Write a reply first.'); return false; }
      send({action: 'reply', text: f.text.trim()}, () => { (r.replies = r.replies || []).push({d: today(), text: f.text.trim()}); r.d = today(); if (r.s === 'Open') r.s = 'Under review'; },
        `Replied to report ${label}`);
    }, 'Post reply');
    const body = a === 'eapprove' ? {action: 'approve'} : a === 'ereject' ? {action: 'reject'} : a === 'estat' ? {action: 'status', status: el.value} : null;
    if (a === 'eassign') { r.who = el.value; r.d = today(); RS().save(rows); log(`Report #${n} assigned to ${el.value || 'nobody'}`); render(); return; }
    const local = () => {
      if (a === 'eapprove') { if (r.m === 'rejected') { r.s = 'Open'; r.x = ''; } r.m = 'approved'; }
      if (a === 'ereject') { r.m = 'rejected'; r.s = 'Not an error'; r.x = today(); }
      if (a === 'estat') { r.s = el.value; r.x = ['Fixed', 'Not an error'].includes(el.value) ? today() : ''; }
      r.d = today();
    };
    const what = a === 'eapprove' ? `Approved report ${label}: shown on the series page` : a === 'ereject' ? `${r.m === 'approved' ? 'Hid' : 'Rejected'} report ${label}` : `Report #${n}: ${r.s} → ${el.value}`;
    send(body, local, what);
    function send(b, change, text) {
      if (!live) { change(); RS().save(rows); log(text); flash(text + '.'); render(); return; }
      fetch(`${API}/${n}`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(b), credentials: 'same-origin'})
        .then(x => { if (!x.ok) throw new Error(x.status); change(); log(text); flash(text + '. The site shows it within 5 minutes.'); render(); loadLive(); })
        .catch(e => { flash(String(e.message) === '403' ? 'Not allowed: only an Admin can do this.' : 'That did not work. Try again.'); render(); });
    }
  }
  function flash(t) { const f = document.getElementById('aflash'); if (!f) return; f.textContent = t; f.hidden = false; clearTimeout(flash.t); flash.t = setTimeout(() => { f.hidden = true; }, 4000); }

  // ---------- sign-in (prototype of the real flow: email -> one-time code -> 2-step) ----------
  const CODE = '246810', APP = '135790', SKEY = 'adminSession';
  let L = {stage: 'email', uid: '', email: '', tries: 0, until: 0, err: '', sent: 0};
  const session = {
    get() { try { return sessionStorage.getItem(SKEY) || ''; } catch (e) { return ''; } },
    set(v) { try { if (v) sessionStorage.setItem(SKEY, v); else sessionStorage.removeItem(SKEY); } catch (e) {} },
  };
  const signedIn = () => { const id = session.get(), u = S.users.find(x => x.id === id); return u && u.status === 'Active' && u.role !== 'Member' ? u : null; };
  const mask = e => e.replace(/^(.)[^@]*(@.*)$/, (m, a, b) => a + '•••' + b);
  function qr(seed) {                              // a look-alike QR code (the real one comes from the server)
    let h = 7; for (const c of seed) h = (h * 31 + c.charCodeAt(0)) >>> 0;
    const n = 25, cells = [], corners = [[0, 0], [n - 7, 0], [0, n - 7]];
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
      h = (h * 1103515245 + 12345) >>> 0;
      const c = corners.find(([a, b]) => x >= a - 1 && x <= a + 7 && y >= b - 1 && y <= b + 7);
      let on;
      if (c) { const i = x - c[0], j = y - c[1]; on = i >= 0 && j >= 0 && i <= 6 && j <= 6 && (i === 0 || j === 0 || i === 6 || j === 6 || (i > 1 && i < 5 && j > 1 && j < 5)); }
      else on = (h >>> 16) & 1;
      if (on) cells.push(`<rect x="${x}" y="${y}" width="1" height="1"/>`);
    }
    return `<svg class="aqr" viewBox="-2 -2 ${n + 4} ${n + 4}" role="img" aria-label="QR code for the authenticator app (sample)"><rect x="-2" y="-2" width="${n + 4}" height="${n + 4}" fill="#fff"/><g fill="#0c2533">${cells.join('')}</g></svg>`;
  }
  function loginView() {
    const locked = L.until > Date.now(), u = S.users.find(x => x.id === L.uid);
    const err = L.err ? `<p class="aerr" role="alert">${esc(L.err)}</p>` : '';
    const codeField = (label, hint) => `<label class="af">${label}<input name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required placeholder="6-digit code"${locked ? ' disabled' : ''}></label>` +
      err + `<button type="submit" class="abtn awide"${locked ? ' disabled' : ''}>Verify</button><p class="ahint"><b>Prototype:</b> ${hint}</p>`;
    let body;
    if (L.stage === 'email') {
      const staff = S.users.filter(x => x.role !== 'Member' && x.status === 'Active');
      body = `<h2>Sign in</h2><p class="asmall u">For statistics.mv staff. We email you a one-time code; there is no password to remember.</p>
<form data-f="email"><label class="af">Work email<input type="email" name="email" autocomplete="username" required value="${esc(L.email)}" placeholder="you@example.com"></label>${err}
<button type="submit" class="abtn awide">Continue</button></form>
<p class="alinks"><button type="button" class="alink" data-a="help">Can’t sign in?</button></p>
<div class="ahint"><b>Prototype:</b> sign in as one of the sample staff to see what their role can do:
<div class="apick">${staff.map(x => `<button type="button" data-a="pick" data-email="${esc(x.email)}"><b>${esc(x.name)}</b><small>${esc(x.role)}${x.mfa ? '' : ' · 2-step not set up'}</small></button>`).join('')}</div></div>`;
    } else if (L.stage === 'help') {        // there is no password: what to do when the code or the phone is out of reach
      body = `<h2>Can’t sign in?</h2><p class="asmall u">There is no password to reset. You sign in with a one-time code sent to your work email, then a code from your authenticator app.</p>
<ul class="ahelp">
<li><b>The email code didn’t arrive.</b> Wait a minute and check your spam or junk folder, then use <i>Send a new code</i>. Each new code replaces the last one.</li>
<li><b>“This email has no admin access.”</b> Check the spelling, and use your work email. Only invited staff can sign in; ask an Admin to invite you.</li>
<li><b>You lost your phone or authenticator app.</b> Ask an Admin to reset your sign-in (Users &amp; access › Reset). You set up 2-step verification again at your next sign-in.</li>
<li><b>You can’t reach your work email.</b> An Admin can change the email on your account.</li>
<li><b>The form says it is locked.</b> After 5 wrong codes it locks for 15 minutes, then you can try again.</li>
</ul>
<p class="asmall u">If no Admin can help, the site owner can restore your access.</p>
<button type="button" class="abtn awide" data-a="back">Back to sign in</button>`;
    } else if (L.stage === 'code') {
      body = `<h2>Check your email</h2><p class="asmall u">We sent a 6-digit code to <b>${esc(mask(u.email))}</b>. It works once and expires in 10 minutes.</p>
<form data-f="code">${codeField('Sign-in code', `the code is <code>${CODE}</code> (no email is sent).`)}</form>
<p class="alinks"><button type="button" class="alink" data-a="resendcode">Send a new code</button><button type="button" class="alink" data-a="back">Use a different email</button></p>`;
    } else if (L.stage === 'mfa') {
      body = `<h2>2-step verification</h2><p class="asmall u">Open your authenticator app and enter the 6-digit code for <b>statistics.mv</b>.</p>
<form data-f="mfa">${codeField('Authenticator code', `the code is <code>${APP}</code>.`)}</form>
<p class="alinks"><button type="button" class="alink" data-a="back">Cancel</button></p><p class="asmall u">Lost your phone? Ask an Admin to reset your sign-in.</p>`;
    } else {
      body = `<h2>Set up 2-step verification</h2><p class="asmall u">Staff accounts need a second step. Scan this with an authenticator app (Google Authenticator, Microsoft Authenticator, 1Password…), then enter the code it shows.</p>
<div class="aqrw">${qr(u.email)}<div><small class="u">Can’t scan? Enter this key:</small><code class="akey">K7QF 2M9X LP4D WZ8R</code></div></div>
<form data-f="setup">${codeField('Code from the app', `enter <code>${APP}</code>.`)}</form><p class="alinks"><button type="button" class="alink" data-a="back">Cancel</button></p>`;
    }
    const steps = ['Email', 'Code', '2-step'], at = {email: 0, help: 0, code: 1, mfa: 2, setup: 2}[L.stage];
    return `<div class="alog"><div class="alogc"><ol class="asteps">${steps.map((x, i) => `<li class="${i < at ? 'done' : i === at ? 'now' : ''}">${x}</li>`).join('')}</ol>${body}</div>
<p class="asmall u alogf">Protected sign-in: codes expire, 5 wrong tries lock the form, and every sign-in is recorded in the activity log.</p></div>`;
  }
  function loginSubmit(kind, f) {
    if (L.until > Date.now()) return;
    L.err = '';
    if (kind === 'email') {
      const email = (f.email.value || '').trim().toLowerCase(), u = S.users.find(x => x.email.toLowerCase() === email);
      L.email = email;
      // the real portal answers the same way for unknown emails, so it does not reveal who has an account
      if (!u || u.role === 'Member') L.err = 'This email has no admin access. Ask an Admin to invite you.';
      else if (u.status === 'Suspended') L.err = 'This account is suspended. Ask an Admin to reactivate it.';
      else if (u.status === 'Invited') L.err = 'Accept the invitation in your email first.';
      else { L.uid = u.id; L.stage = 'code'; L.tries = 0; L.sent = Date.now(); }
    } else {
      const want = kind === 'code' ? CODE : APP;
      if ((f.code.value || '').trim() !== want) {
        L.tries++;
        if (L.tries >= 5) { L.until = Date.now() + 30000; L.tries = 0; L.err = 'Too many wrong codes. The form is locked for 30 seconds (15 minutes in the real portal).'; setTimeout(() => { L.err = ''; render(); }, 30500); }
        else L.err = `That code is not right. ${5 - L.tries} ${5 - L.tries === 1 ? 'try' : 'tries'} left.`;
      } else {
        const u = S.users.find(x => x.id === L.uid);
        L.tries = 0;
        if (kind === 'code') L.stage = u.mfa ? 'mfa' : 'setup';
        else {
          if (kind === 'setup') { u.mfa = true; }
          u.last = today(); S.me = u.id; session.set(u.id);
          log(kind === 'setup' ? 'Set up 2-step verification and signed in' : 'Signed in');
          L = {stage: 'email', uid: '', email: '', tries: 0, until: 0, err: '', sent: 0}; tab = 'Overview';
        }
      }
    }
    render();
    const i = root.querySelector('#amain input:not([disabled])'); if (i) i.focus();
  }

  let SERIES = [];
  const seriesName = id => (SERIES.find(x => x.i === id) || {}).n || '';

  function render() {
    const views = {'Overview': overview, 'Users & access': users, 'Subscriptions': subscriptions, 'Advertisements': ads, 'Data imports': () => DATA ? DATA.view() : '', 'Reported errors': errors, 'Activity log': activity};
    const m = signedIn();
    root.classList.toggle('alogin', !m);
    if (!m) { root.querySelector('#anav').innerHTML = ''; root.querySelector('#amain').innerHTML = loginView(); return; }
    S.me = m.id;
    if (!CAN[m.role][AREAS.indexOf(tab)]) tab = 'Overview';
    root.querySelector('#anav').innerHTML = AREAS.map((a, i) => CAN[m.role][i] ? `<button type="button" data-tab="${esc(a)}" aria-current="${a === tab}">${esc(a)}</button>` : '').join('') +
      `<div class="ame"><small class="u">Signed in as</small><b>${esc(m.name)}</b><small class="u">${esc(m.role)}</small><button type="button" class="alink" data-a="signout">Sign out</button></div>` +
      `<div class="areset"><button type="button" data-a="resetdemo">Reset sample data</button></div>`;
    const keep = document.activeElement && root.contains(document.activeElement) && document.activeElement.id;
    const level = CAN[m.role][AREAS.indexOf(tab)];
    root.querySelector('#amain').innerHTML = (level === 1 && tab !== 'Overview' && tab !== 'Activity log' ? `<p class="aview">View only for your role (${esc(m.role)})${m.role === 'Support' && tab === 'Users & access' ? ', except suspending, reactivating and resetting sign-in' : m.role === 'Support' && tab === 'Subscriptions' ? ', except payment reminders' : ''}.</p>` : '') + views[tab]();
    if (tab === 'Data imports' && DATA) DATA.after(root.querySelector('#amain'));
    pretty(root.querySelector('#amain'));
    if (keep && root.querySelector('#' + keep)) { const el = root.querySelector('#' + keep); el.focus(); if (el.type === 'search') el.setSelectionRange(el.value.length, el.value.length); }
  }

  // the live queue: /api/admin/reports answers only on the live site, for staff signed in with Cloudflare Access.
  // Anywhere else (the prototype, a preview) the portal uses the reports kept in this browser.
  const API = (window.SMV_BASE != null ? window.SMV_BASE : '/') + 'api/admin/reports';
  let liveMe = null;
  async function loadLive() {
    try {
      const r = await fetch(API, {credentials: 'same-origin', headers: {Accept: 'application/json'}});
      const d = r.ok && (r.headers.get('Content-Type') || '').includes('json') ? await r.json() : null;
      if (d && Array.isArray(d.reports)) { live = d.reports; liveMe = d.me; liveMsg = ''; }
    } catch (e) {}
    if (root && root.isConnected) render();
  }

  let DATA = null;                                 // Data imports (admin-data.js)
  function init() {
    root = document.getElementById('admin');
    if (!root) return;
    if (window.smvDataArea && !DATA) DATA = window.smvDataArea({esc, flash, log, render, signedIn,
      level: () => { const m = signedIn(); return m ? CAN[m.role][AREAS.indexOf('Data imports')] : 0; }});
    load(); save();
    root.addEventListener('click', e => {
      const t = e.target.closest('[data-tab]');
      if (t) { tab = t.dataset.tab; try { sessionStorage.setItem('adminTab', tab); } catch (x) {} render(); return; }
      const b = e.target.closest('button[data-a]');
      if (b) act(b.dataset.a, b);
    });
    root.addEventListener('change', e => {
      const s = e.target.closest('select[data-a]');
      if (s) return act(s.dataset.a, s);
      if (e.target.matches('#auRole,#auStat,#auPlan,#asStat,#aeStat')) render();
    });
    root.addEventListener('input', e => { if (e.target.id === 'auQ') render(); });
    root.addEventListener('submit', e => {
      const f = e.target.closest('form[data-f]');
      if (f) { e.preventDefault(); loginSubmit(f.dataset.f, f.elements); }
    });
    try { const t = sessionStorage.getItem('adminTab'); if (t && AREAS.includes(t)) tab = t; } catch (x) {}
    render();
    const base = window.SMV_BASE != null ? window.SMV_BASE : '/';
    fetch(base + 'search.json').then(r => r.json()).then(j => { SERIES = j.map(x => ({i: x.i, n: x.n})); if (tab === 'Subscriptions') render(); }).catch(() => {});
    loadLive();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
  window.initAdmin = init;
})();

// /admin/: a clickable design prototype of the admin portal. Everything except Reported errors is SAMPLE data, kept in
// this browser's localStorage ('adminDemo') so the actions can be tried; "Reset sample data" puts it back. Reported
// errors are read live from GitHub (the issues titled "Data error: ..."); with none yet, sample reports are shown.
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
  const AREAS = ['Overview', 'Users & access', 'Subscriptions', 'Advertisements', 'Reported errors', 'Activity log'];
  const CAN = {                                    // role -> areas: 2 = manage, 1 = view
    Admin: [2, 2, 2, 2, 2, 1], Editor: [1, 0, 0, 0, 2, 1], 'Ads manager': [1, 0, 0, 2, 0, 1],
    Support: [1, 1, 1, 0, 1, 1], Member: [0, 0, 0, 0, 0, 0],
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
    const errors = [
      {n: 101, t: 'GEO.01.001 Average Daily Maximum Temperature', s: 'Open', c: addDays(t, -2), d: addDays(t, -2), x: '', who: '', note: 'Reader says March 2025 for Hanimaadhoo looks too high.'},
      {n: 102, t: 'TOU.22.001 Bed-Night Capacity', s: 'Under review', c: addDays(t, -6), d: addDays(t, -1), x: '', who: 'Hassan Ali', note: 'Checking against the Tourism Yearbook.'},
      {n: 103, t: 'PRI.01.001 Consumer Price Index', s: 'Confirmed', c: addDays(t, -9), d: addDays(t, -3), x: '', who: 'Hassan Ali', note: 'Base year mislabelled; fix in next import.'},
      {n: 104, t: 'POP.35.004 Population by Atoll', s: 'Fixed', c: addDays(t, -20), d: addDays(t, -12), x: addDays(t, -12), who: 'Hassan Ali', note: 'Corrected.'},
      {n: 105, t: 'EDU.36.005 Number of Teachers', s: 'Not an error', c: addDays(t, -25), d: addDays(t, -22), x: addDays(t, -22), who: 'Hassan Ali', note: 'Matches the MBS yearbook table.'},
    ];
    const months = Array.from({length: 12}, (_, i) => { const d = new Date(); d.setUTCDate(1); d.setUTCMonth(d.getUTCMonth() - 11 + i); return d.toISOString().slice(0, 7); });
    const revenue = months.map((m, i) => ({m, v: Math.round(2400 + i * 310 + (i % 3) * 180)}));
    return {v: 1, me: 'u1', users, plans, subs, keys, ads, errors, premium: [], revenue,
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

  let root, tab = 'Overview', live = null, liveMsg = 'Loading reports from GitHub…';
  const chip = (txt, cls) => `<span class="es es-${(cls || txt).replace(/ /g, '-').toLowerCase()}">${esc(txt)}</span>`;

  // ---------- views ----------
  function overview() {
    const members = S.users.filter(u => u.role === 'Member'), act = S.subs.filter(s => ['Active', 'Past due'].includes(s.status));
    const mrr = S.subs.reduce((a, s) => a + monthly(s), 0), errs = errorRows(), open = errs.filter(r => !['Fixed', 'Not an error'].includes(r.s)).length;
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
<div class="akpi"><span>Open error reports</span><b>${open}</b><small>${live && live.length ? 'live from GitHub' : 'sample reports'}</small></div>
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
<div class="dtw"><table class="dt atable"><thead><tr><th class="s">Subscriber</th><th>Plan</th><th>Billing</th><th>Status</th><th class="n">Per month</th><th>Started</th><th>Renews</th><th></th></tr></thead><tbody>
${rows.map(s => { const u = user(s.user); return `<tr><td class="s"><b>${esc(u.name)}</b><br><small class="u">${esc(u.email)}</small></td>
<td><select data-a="subplan" data-id="${s.id}" aria-label="Plan of ${esc(u.name)}">${S.plans.filter(p => p.id !== 'free').map(p => `<option value="${p.id}"${p.id === s.plan ? ' selected' : ''}>${esc(p.name)}</option>`).join('')}</select></td>
<td>${s.cycle}</td><td>${chip(s.status)}</td><td class="n">${mvr(monthly(s))}</td><td>${day(s.start)}</td><td>${s.status === 'Cancelled' ? '—' : day(s.renews)}</td>
<td class="aact">${s.status === 'Cancelled' ? `<button type="button" data-a="resub" data-id="${s.id}">Reactivate</button>` : `<button type="button" data-a="cancel" data-id="${s.id}" class="adanger">Cancel</button>`}${s.status === 'Past due' ? `<button type="button" data-a="remind" data-id="${s.id}" title="Email a payment reminder">Remind</button>` : ''}</td></tr>`; }).join('') || '<tr><td colspan="8" class="s aempty">No subscriptions match.</td></tr>'}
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

  function errorRows() { return live && live.length ? live : S.errors; }
  function errors() {
    const isLive = live && live.length, rows = errorRows(), st = (root.querySelector('#aeStat') || {}).value || '';
    const staff = S.users.filter(u => ['Admin', 'Editor'].includes(u.role) && u.status === 'Active');
    const shown = rows.filter(r => !st || r.s === st);
    const n = {}; rows.forEach(r => n[r.s] = (n[r.s] || 0) + 1);
    return `<div class="ahead"><h2>Reported errors</h2><a class="abtn" href="https://github.com/${REPO}/issues" target="_blank" rel="noopener">Open on GitHub ›</a></div>
<p class="lede2 asmall">${isLive ? 'Live from GitHub. Status, assignment and notes are kept on each GitHub issue (labels, assignee, comments); the links open the issue there.' :
      esc(liveMsg) + ' Until there are real reports, these <b>sample reports</b> show how handling works: change a status, assign an editor and add a note.'}</p>
<div class="estat">${ESTAT.map(s => `<span><b>${n[s] || 0}</b> ${s.toLowerCase()}</span>`).join('')}</div>
<div class="viz-ctl ftr"><label>Status<select id="aeStat"><option value="">All</option>${ESTAT.map(x => `<option${x === st ? ' selected' : ''}>${x}</option>`).join('')}</select></label><span class="cnt">${shown.length} reports</span></div>
<div class="dtw"><table class="dt atable"><thead><tr><th class="n">#</th><th class="s">Series and report</th><th>Status</th><th>Assigned to</th><th>Reported</th><th>Last update</th><th></th></tr></thead><tbody>
${shown.map(r => { const sid = (r.t.match(/^([A-Z]{3}\.\d+\.\d+)/) || [])[1], name = sid ? r.t.slice(sid.length).trim() : r.t;
      return `<tr><td class="n">${r.n}</td><td class="s"><b>${sid ? `<a href="/series/${esc(sid)}/">${esc(name)}</a>` : esc(name)}</b> <small class="u">${esc(sid || '')}</small>${r.note ? `<br><small class="anote">${esc(r.note)}</small>` : ''}</td>
<td>${isLive ? chip(r.s) : `<select data-a="estat" data-n="${r.n}" aria-label="Status of report ${r.n}">${ESTAT.map(x => `<option${x === r.s ? ' selected' : ''}>${x}</option>`).join('')}</select>`}</td>
<td>${isLive ? esc(r.who || '—') : `<select data-a="eassign" data-n="${r.n}" aria-label="Assign report ${r.n}"><option value="">Nobody</option>${staff.map(u => `<option${u.name === r.who ? ' selected' : ''}>${esc(u.name)}</option>`).join('')}</select>`}</td>
<td>${day(r.c)}</td><td>${day(r.d)}</td>
<td class="aact">${isLive ? `<a href="${esc(r.u)}" target="_blank" rel="noopener">Open issue ›</a>` : `<button type="button" data-a="enote" data-n="${r.n}">Add note</button>`}</td></tr>`; }).join('') || '<tr><td colspan="7" class="s aempty">No reports match.</td></tr>'}
</tbody></table></div>
<p class="asmall u">The public list is at <a href="/errors/">Reported errors</a>. On GitHub: add the label <code>confirmed</code> for Confirmed, close as completed for Fixed, close as not planned for Not an error.</p>`;
  }

  function logTable(rows) {
    return `<div class="dtw"><table class="dt atable"><thead><tr><th>When</th><th class="s">Who</th><th class="s">What</th></tr></thead><tbody>${rows.map(l =>
      `<tr><td>${new Date(l.t).toLocaleString('en-GB', {day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'})}</td><td class="s">${esc(l.who)}</td><td class="s">${esc(l.what)}</td></tr>`).join('')}</tbody></table></div>`;
  }
  const activity = () => `<div class="ahead"><h2>Activity log</h2></div><p class="lede2 asmall">Every change made in the portal, newest first.</p>${logTable(S.log)}`;

  // ---------- dialogs ----------
  function dialog(title, fields, onSave, saveLabel) {
    const d = document.createElement('dialog');
    d.className = 'adlg';
    d.innerHTML = `<form method="dialog"><h3>${esc(title)}</h3>${fields}<div class="adlgb"><button type="button" data-close>Cancel</button><button type="submit" class="abtn">${esc(saveLabel || 'Save')}</button></div></form>`;
    document.body.appendChild(d);
    d.querySelector('[data-close]').addEventListener('click', () => d.close());
    d.addEventListener('close', () => d.remove());
    d.querySelector('form').addEventListener('submit', e => {
      const fd = Object.fromEntries(new FormData(e.target));
      fd._all = [...e.target.querySelectorAll('input[type=checkbox]')].filter(x => x.checked).map(x => x.value);
      if (onSave(fd) === false) e.preventDefault(); else render();
    });
    d.showModal();
    const first = d.querySelector('input,select,textarea'); if (first) first.focus();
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
  function act(a, el) {
    const id = el.dataset.id, n = +el.dataset.n, u = S.users.find(x => x.id === id), s = S.subs.find(x => x.id === id), ad = S.ads.find(x => x.id === id);
    const er = S.errors.find(x => x.n === n);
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
      case 'estat': log(`Report #${n}: ${er.s} → ${el.value}`); er.s = el.value; er.d = today(); er.x = ['Fixed', 'Not an error'].includes(el.value) ? today() : ''; break;
      case 'eassign': er.who = el.value; er.d = today(); log(`Report #${n} assigned to ${el.value || 'nobody'}`); break;
      case 'enote': return dialog(`Note on report #${n}`, fld('Note (seen by staff only)', `<textarea name="note" rows="4">${esc(er.note || '')}</textarea>`), f => { er.note = f.note; er.d = today(); log(`Added a note to report #${n}`); save(); });
      case 'resetdemo': if (!confirm('Put back the sample data? Your changes in this browser are lost.')) return; S = sample(); save(); break;
      default: return;
    }
    save(); render();
  }
  function flash(t) { const f = document.getElementById('aflash'); if (!f) return; f.textContent = t; f.hidden = false; clearTimeout(flash.t); flash.t = setTimeout(() => { f.hidden = true; }, 4000); }

  let SERIES = [];
  const seriesName = id => (SERIES.find(x => x.i === id) || {}).n || '';

  function render() {
    const views = {'Overview': overview, 'Users & access': users, 'Subscriptions': subscriptions, 'Advertisements': ads, 'Reported errors': errors, 'Activity log': activity};
    const m = me();
    if (!CAN[m.role][AREAS.indexOf(tab)]) tab = 'Overview';
    root.querySelector('#anav').innerHTML = AREAS.map((a, i) => CAN[m.role][i] ? `<button type="button" data-tab="${esc(a)}" aria-current="${a === tab}">${esc(a)}</button>` : '').join('') +
      `<div class="ame"><small class="u">Signed in as</small><b>${esc(m.name)}</b><small class="u">${esc(m.role)}</small></div>`;
    const keep = document.activeElement && root.contains(document.activeElement) && document.activeElement.id;
    root.querySelector('#amain').innerHTML = views[tab]();
    if (keep && root.querySelector('#' + keep)) { const el = root.querySelector('#' + keep); el.focus(); if (el.type === 'search') el.setSelectionRange(el.value.length, el.value.length); }
  }

  async function loadLive() {
    try {
      let all = [];
      for (let p = 1; p <= 10; p++) {
        const r = await fetch(`https://api.github.com/repos/${REPO}/issues?state=all&per_page=100&page=${p}`, {headers: {Accept: 'application/vnd.github+json'}});
        if (!r.ok) throw new Error(r.status);
        const got = await r.json();
        all = all.concat(got.filter(i => !i.pull_request && i.title.startsWith(PREFIX)).map(i => {
          const labels = (i.labels || []).map(l => (l.name || '').toLowerCase());
          const s = i.state === 'closed' ? (i.state_reason === 'not_planned' || labels.includes('not an error') ? 'Not an error' : 'Fixed')
            : labels.includes('confirmed') ? 'Confirmed' : (i.comments || i.assignee ? 'Under review' : 'Open');
          return {n: i.number, t: i.title.slice(PREFIX.length), u: i.html_url, s, c: i.created_at.slice(0, 10), d: i.updated_at.slice(0, 10),
            x: (i.closed_at || '').slice(0, 10), who: i.assignee ? i.assignee.login : ''};
        }));
        if (got.length < 100) break;
      }
      live = all; liveMsg = all.length ? '' : 'No real reports on GitHub yet.';
    } catch (e) { live = []; liveMsg = 'GitHub could not be reached just now.'; }
    if (root && root.isConnected) render();
  }

  function init() {
    root = document.getElementById('admin');
    if (!root) return;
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
    try { const t = sessionStorage.getItem('adminTab'); if (t && AREAS.includes(t)) tab = t; } catch (x) {}
    render();
    const base = window.SMV_BASE != null ? window.SMV_BASE : '/';
    fetch(base + 'search.json').then(r => r.json()).then(j => { SERIES = j.map(x => ({i: x.i, n: x.n})); if (tab === 'Subscriptions') render(); }).catch(() => {});
    loadLive();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
  window.initAdmin = init;
})();

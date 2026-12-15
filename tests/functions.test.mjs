// Tests for the error-report API (functions/). Run: node --test tests/functions.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import {onRequestPost} from '../functions/api/report.js';
import {onRequestGet as list} from '../functions/api/reports/index.js';
import {onRequestGet as one} from '../functions/api/reports/[n].js';
import {onRequestGet as adminList} from '../functions/api/admin/reports/index.js';
import {onRequestPost as adminAct} from '../functions/api/admin/reports/[n].js';
import {issueBody, parseBody, clean} from '../functions/_lib/reports.js';

const SITE = 'https://statistics.mv';
const SERIES = [{i: 'TOU.22.001', n: 'Bed-Night Capacity'}];
function kv() { const m = new Map(); return {m, get: async k => m.get(k) ?? null, put: async (k, v) => { m.set(k, v); }}; }

// fake GitHub and Turnstile
let calls;
function mock({turnstile = true, issues = []} = {}) {
  calls = [];
  globalThis.fetch = async (url, init = {}) => {
    calls.push({url: String(url), init});
    if (String(url).includes('turnstile')) return Response.json({success: turnstile});
    if (init.method === 'POST') return Response.json({number: 42}, {status: 201});
    const m = String(url).match(/\/issues\/(\d+)(\/comments)?/);
    if (m && m[2]) return Response.json([{author_association: 'OWNER', created_at: '2026-12-02T00:00:00Z', body: 'Checked, <b>fixed</b>.'},
      {author_association: 'NONE', created_at: '2026-12-03T00:00:00Z', body: 'spam'}]);
    if (m) { const i = issues.find(x => x.number === Number(m[1])); return i ? Response.json(i) : new Response('', {status: 404}); }
    return Response.json(issues);
  };
}
function ctx(body, {env = {}, origin = SITE, headers = {}} = {}) {
  const store = env.REPORTS_KV || kv();
  return {
    request: new Request(SITE + '/api/report', {method: 'POST', body: typeof body === 'string' ? body : JSON.stringify(body),
      headers: {'Content-Type': 'application/json', ...(origin ? {Origin: origin} : {}), 'CF-Connecting-IP': '1.2.3.4', ...headers}}),
    env: {GITHUB_TOKEN: 't', TURNSTILE_SECRET: 's', REPORTS_KV: store, ASSETS: {fetch: async () => Response.json(SERIES)}, ...env},
    waitUntil() {}, params: {}};
}
const good = {series: 'TOU.22.001', kind: 'Wrong value', period: '2023', problem: 'The 2023 figure is ten times the yearbook value.',
  correct: '11,234 (Tourism Yearbook 2024, table 3)', email: 'me@example.com', ts: 'tok', hp: '', ms: 9000};

test('a valid report becomes an issue; the email is kept private', async () => {
  mock();
  const c = ctx(good), r = await onRequestPost(c);
  assert.equal(r.status, 201);
  assert.deepEqual(await r.json(), {n: 42});
  const post = calls.find(x => x.init.method === 'POST' && x.url.includes('api.github.com'));
  const sent = JSON.parse(post.init.body);
  assert.equal(sent.title, 'Data error: TOU.22.001 Bed-Night Capacity');
  assert.deepEqual(sent.labels, ['pending'], 'hidden until an Admin approves it');
  assert.ok(sent.body.includes('ten times the yearbook value'));
  assert.ok(sent.body.includes('### Type of error\n```text\nWrong value\n```'));
  assert.ok(!sent.body.includes('me@example.com'), 'email must not be in the issue');
  assert.equal(c.env.REPORTS_KV.m.get('contact:42'), 'me@example.com');
});

test('spam and bad input are refused before anything is filed', async () => {
  const cases = [
    [{...good, hp: 'http://spam'}, 400, 'spam'],
    [{...good, ms: 500}, 400, 'spam'],
    [{...good, series: 'XXX.1.001'}, 400, 'series'],
    [{...good, series: 'not an id'}, 400, 'series'],
    [{...good, kind: ''}, 400, 'kind'],
    [{...good, kind: 'Something made up'}, 400, 'kind'],
    [{...good, problem: 'short'}, 400, 'problem'],
    [{...good, problem: 'x'.repeat(2001)}, 400, 'too_long'],
    [{...good, email: 'nope'}, 400, 'email'],
    [{...good, problem: 'see http://a.com http://b.com http://c.com for this'}, 400, 'links'],
  ];
  for (const [body, status, error] of cases) {
    mock();
    const r = await onRequestPost(ctx(body));
    assert.equal(r.status, status, error);
    assert.equal((await r.json()).error, error);
    assert.ok(!calls.some(x => x.init.method === 'POST' && x.url.includes('api.github.com')), 'nothing filed: ' + error);
  }
  mock({turnstile: false});
  assert.equal((await (await onRequestPost(ctx(good))).json()).error, 'check');
  mock();
  assert.equal((await onRequestPost(ctx(good, {origin: 'https://evil.example'}))).status, 403);
  assert.equal((await onRequestPost(ctx(good, {origin: null}))).status, 403);
  assert.equal((await onRequestPost(ctx('x'.repeat(9000)))).status, 413);
  assert.equal((await onRequestPost(ctx(good, {env: {GITHUB_TOKEN: ''}}))).status, 503);
});

test('a 6th report in an hour from one visitor is refused', async () => {
  mock();
  const store = kv();
  for (let i = 0; i < 5; i++) assert.equal((await onRequestPost(ctx(good, {env: {REPORTS_KV: store}}))).status, 201);
  const r = await onRequestPost(ctx(good, {env: {REPORTS_KV: store}}));
  assert.equal(r.status, 429);
  assert.ok(![...store.m.keys()].some(k => k.includes('1.2.3.4')), 'the IP address is stored only as a hash');
});

test('mentions and markup are neutralised', () => {
  const s = clean('ping @octocat <script>x</script> `code`', 100);
  assert.ok(!s.includes('@octocat') && !s.includes('<') && !s.includes('`'));
  const body = issueBody({series: 'TOU.22.001', kind: 'Chart or visualisation problem', period: '2023', problem: s, correct: ''}, 'Bed-Night Capacity');
  const back = parseBody(body);
  assert.equal(back.kind, 'Chart or visualisation problem'); assert.equal(back.problem, s); assert.equal(back.period, '2023'); assert.equal(back.correct, '(not given)');
});

const issue = {number: 7, title: 'Data error: TOU.22.001 Bed-Night Capacity', html_url: 'https://github.com/x/y/issues/7', author_association: 'OWNER',
  state: 'open', labels: [{name: 'confirmed'}, {name: 'approved'}], comments: 2, created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-02T00:00:00Z',
  closed_at: null, body: issueBody({series: 'TOU.22.001', period: '2023', problem: 'The 2023 figure is ten times too high.', correct: ''}, 'Bed-Night Capacity')};

test('the public list and a report carry no GitHub links', async () => {
  mock({issues: [issue, {...issue, number: 8, title: 'Some other issue'}]});
  const c = ctx(null); c.request = new Request(SITE + '/api/reports');
  const r = await list(c), rows = await r.json();
  assert.equal(rows.length, 1);
  assert.deepEqual(rows[0], {n: 7, t: 'TOU.22.001 Bed-Night Capacity', id: 'TOU.22.001', s: 'Confirmed', c: '2026-12-01', d: '2026-12-02', x: '',
    kind: '(not given)', period: '2023', problem: 'The 2023 figure is ten times too high.'});
  assert.ok(!JSON.stringify(rows).includes('github.com'));

  c.request = new Request(SITE + '/api/reports/7'); c.params = {n: '7'};
  const d = await (await one(c)).json();
  assert.equal(d.problem, 'The 2023 figure is ten times too high.');
  assert.equal(d.replies.length, 1, 'only replies from the site team');
  assert.equal(d.replies[0].text, 'Checked, bfixed/b.');
  assert.ok(!JSON.stringify(d).includes('github.com'));
  c.params = {n: '8'};
  assert.equal((await one(c)).status, 404, 'other issues are not shown');
});

test('only approved reports are shown; ?series= gives one series', async () => {
  const pending = {...issue, number: 9, labels: [{name: 'pending'}]}, old = {...issue, number: 10, labels: []},
    rejected = {...issue, number: 11, labels: [{name: 'approved'}, {name: 'rejected'}]},
    other = {...issue, number: 12, title: 'Data error: PRI.18.001 Consumer Price Index'};
  mock({issues: [issue, pending, old, rejected, other]});
  const c = ctx(null);
  c.request = new Request(SITE + '/api/reports');
  assert.deepEqual((await (await list(c)).json()).map(r => r.n), [7, 12]);
  c.request = new Request(SITE + '/api/reports?series=TOU.22.001');
  assert.deepEqual((await (await list(c)).json()).map(r => r.n), [7]);
  c.request = new Request(SITE + '/api/reports?series=<x>');
  assert.equal((await list(c)).status, 400);
  for (const n of [9, 10, 11]) {
    c.request = new Request(SITE + '/api/reports/' + n); c.params = {n: String(n)};
    assert.equal((await one(c)).status, 404, `report ${n} is not approved`);
  }
});

// the admin API: a Cloudflare Access token signed with a test key
const {publicKey, privateKey} = await crypto.subtle.generateKey({name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048,
  publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256'}, true, ['sign', 'verify']);
const JWK = {...(await crypto.subtle.exportKey('jwk', publicKey)), kid: 'k1'};
const b64 = o => Buffer.from(JSON.stringify(o)).toString('base64url');
async function token(email, claims = {}) {
  const h = b64({alg: 'RS256', kid: 'k1'}), p = b64({email, aud: ['aud1'], iss: 'https://team.cloudflareaccess.com', exp: Date.now() / 1000 + 600, ...claims});
  return h + '.' + p + '.' + Buffer.from(await crypto.subtle.sign('RSASSA-PKCS1-v1_5', privateKey, new TextEncoder().encode(h + '.' + p))).toString('base64url');
}
function mockAdmin(issues) {
  calls = [];
  globalThis.fetch = async (url, init = {}) => {
    url = String(url); calls.push({url, init});
    if (url.endsWith('/cdn-cgi/access/certs')) return Response.json({keys: [JWK]});
    const m = url.match(/\/issues\/(\d+)/), i = m && issues.find(x => x.number === Number(m[1]));
    if (m && init.method === 'POST' && url.endsWith('/labels')) { JSON.parse(init.body).labels.forEach(name => i.labels.push({name})); return Response.json([]); }
    if (m && init.method === 'DELETE') { i.labels = i.labels.filter(l => l.name !== decodeURIComponent(url.split('/labels/')[1])); return Response.json([]); }
    if (m && init.method === 'PATCH') { Object.assign(i, JSON.parse(init.body)); return Response.json(i); }
    if (m) return i ? Response.json(i) : new Response('', {status: 404});
    return Response.json(issues);
  };
}
function adminCtx(path, email, {method = 'GET', body, origin = SITE, claims} = {}) {
  return (async () => ({request: new Request(SITE + path, {method, body: body && JSON.stringify(body), headers: {'Content-Type': 'application/json',
      Origin: origin, ...(email ? {'Cf-Access-Jwt-Assertion': await token(email, claims)} : {})}}),
    env: {GITHUB_TOKEN: 't', REPORTS_KV: kv(), ACCESS_TEAM_DOMAIN: 'team.cloudflareaccess.com', ACCESS_AUD: 'aud1',
      ADMIN_EMAILS: 'boss@example.com', STAFF_EMAILS: 'editor@example.com'}, params: {n: path.split('/').pop()}, waitUntil() {}}))();
}

test('the admin API needs a valid Access token from a listed person', async () => {
  mockAdmin([{...issue, number: 9, labels: [{name: 'pending'}]}]);
  assert.equal((await adminList(await adminCtx('/api/admin/reports'))).status, 403, 'no token');
  assert.equal((await adminList(await adminCtx('/api/admin/reports', 'stranger@example.com'))).status, 403, 'not listed');
  assert.equal((await adminList(await adminCtx('/api/admin/reports', 'boss@example.com', {claims: {aud: ['other']}}))).status, 403, 'wrong audience');
  assert.equal((await adminList(await adminCtx('/api/admin/reports', 'boss@example.com', {claims: {exp: 1}}))).status, 403, 'expired');
  const c = await adminCtx('/api/admin/reports', 'boss@example.com'), h = c.request.headers.get('Cf-Access-Jwt-Assertion');
  const bad = h.slice(0, -40) + (h.at(-40) === 'A' ? 'B' : 'A') + h.slice(-39);
  c.request = new Request(c.request.url, {headers: {'Cf-Access-Jwt-Assertion': bad}});
  assert.equal((await adminList(c)).status, 403, 'forged signature');
  const ok = await (await adminList(await adminCtx('/api/admin/reports', 'editor@example.com'))).json();
  assert.deepEqual(ok.me, {email: 'editor@example.com', admin: false});
  assert.equal(ok.reports[0].m, 'pending');
});

test('only an Admin approves or rejects; approving shows the report', async () => {
  const issues = [{...issue, number: 9, labels: [{name: 'pending'}]}];
  mockAdmin(issues);
  const post = async (email, body, origin) => adminAct(await adminCtx('/api/admin/reports/9', email, {method: 'POST', body, origin}));
  assert.equal((await post('editor@example.com', {action: 'approve'})).status, 403);
  assert.equal((await post('boss@example.com', {action: 'approve'}, 'https://evil.example')).status, 403, 'same-site only');
  assert.equal((await post('editor@example.com', {action: 'status', status: 'Fixed'})).status, 409, 'not approved yet');
  const r = await post('boss@example.com', {action: 'approve'});
  assert.equal(r.status, 200);
  assert.equal((await r.json()).m, 'approved');
  assert.ok(issues[0].labels.some(l => l.name === 'approved') && !issues[0].labels.some(l => l.name === 'pending'));
  assert.equal((await post('editor@example.com', {action: 'status', status: 'Fixed'})).status, 200);
  assert.equal(issues[0].state, 'closed'); assert.equal(issues[0].state_reason, 'completed');
  assert.equal((await post('boss@example.com', {action: 'reject'})).status, 200);
  assert.ok(issues[0].labels.some(l => l.name === 'rejected') && !issues[0].labels.some(l => l.name === 'approved'));
});

// running on your own computer: LOCAL_ADMIN signs you in, but only on a localhost address
test('staff(): LOCAL_ADMIN works on localhost only', async () => {
  const {staff} = await import('../functions/_lib/reports.js');
  const req = u => new Request(u, {headers: {Origin: new URL(u).origin}});
  assert.deepEqual(await staff(req('http://localhost:8788/api/admin/ideas'), {LOCAL_ADMIN: 'Me@Localhost'}), {email: 'me@localhost', admin: true});
  assert.deepEqual(await staff(req('http://127.0.0.1:8788/api/admin/ideas'), {LOCAL_ADMIN: 'me@localhost'}), {email: 'me@localhost', admin: true});
  assert.equal(await staff(req('https://statistics.mv/api/admin/ideas'), {LOCAL_ADMIN: 'me@localhost'}), null);
  assert.equal(await staff(req('https://admin.statistics.mv/api/admin/ideas'), {LOCAL_ADMIN: 'me@localhost'}), null);
  assert.equal(await staff(req('http://localhost:8788/api/admin/ideas'), {}), null);
});

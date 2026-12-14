// Tests for the error-report API (functions/). Run: node --test tests/functions.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import {onRequestPost} from '../functions/api/report.js';
import {onRequestGet as list} from '../functions/api/reports/index.js';
import {onRequestGet as one} from '../functions/api/reports/[n].js';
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

const issue = {number: 7, title: 'Data error: TOU.22.001 Bed-Night Capacity', html_url: 'https://github.com/x/y/issues/7',
  state: 'open', labels: [{name: 'confirmed'}], comments: 2, created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-02T00:00:00Z',
  closed_at: null, body: issueBody({series: 'TOU.22.001', period: '2023', problem: 'The 2023 figure is ten times too high.', correct: ''}, 'Bed-Night Capacity')};

test('the public list and a report carry no GitHub links', async () => {
  mock({issues: [issue, {...issue, number: 8, title: 'Some other issue'}]});
  const c = ctx(null); c.request = new Request(SITE + '/api/reports');
  const r = await list(c), rows = await r.json();
  assert.equal(rows.length, 1);
  assert.deepEqual(rows[0], {n: 7, t: 'TOU.22.001 Bed-Night Capacity', s: 'Confirmed', c: '2026-12-01', d: '2026-12-02', x: ''});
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

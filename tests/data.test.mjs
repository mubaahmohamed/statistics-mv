// Tests for the admin portal's Data imports API (functions/api/admin/data/, functions/_lib/data.js).
// Run: node --test tests/*.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import {onRequestGet as overview} from '../functions/api/admin/data/index.js';
import {onRequestPost as act} from '../functions/api/admin/data/[action].js';
import {inboxName, undoRows, importLog, records, field, cleanSource, parseCsv, toCsv, readCapped} from '../functions/_lib/data.js';

const SITE = 'https://statistics.mv';
function kv() { const m = new Map(); return {m, get: async k => m.get(k) ?? null, put: async (k, v) => { m.set(k, v); }}; }

// a Cloudflare Access token signed with a test key
const {publicKey, privateKey} = await crypto.subtle.generateKey({name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048,
  publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256'}, true, ['sign', 'verify']);
const JWK = {...(await crypto.subtle.exportKey('jwk', publicKey)), kid: 'k1'};
const b64 = o => Buffer.from(JSON.stringify(o)).toString('base64url');
async function token(email) {
  const h = b64({alg: 'RS256', kid: 'k1'}), p = b64({email, aud: ['aud1'], iss: 'https://team.cloudflareaccess.com', exp: Date.now() / 1000 + 600});
  return h + '.' + p + '.' + Buffer.from(await crypto.subtle.sign('RSASSA-PKCS1-v1_5', privateKey, new TextEncoder().encode(h + '.' + p))).toString('base64url');
}

const LOG = `imported,file,row,action,series,period,before,after,note
2026-12-01T10:00:00Z,20261201-100000-a.csv,2,add,man-1,2025,,10,x
2026-12-01T10:00:00Z,20261201-100000-a.csv,3,correct,man-1,2024,8,9,x
2026-12-01T10:00:00Z,20261201-100000-a.csv,4,delete,man-1,2023,7,,x
2026-12-01T10:00:00Z,20261201-100000-a.csv,5,correct,mma-104,2026-10,5,6,"bulletin, p. 3"
2026-12-01T10:00:00Z,20261201-100000-a.csv,6,revert,mma-105,2026-10,6,5,
2026-12-01T10:00:00Z,20261201-100000-a.csv,7,correct,man-1,2024,9,11,x
2026-12-02T10:00:00Z,20261202-100000-b.csv,2,add,man-2,2025,,1,y
`;

// fake GitHub (files on main, the Actions API) and a fake API source
let calls, files;
function gh() {
  calls = []; files = {'public/data/manual/imports.csv': LOG, 'public/data/manual/sources.json': '{"about":"a","sources":[]}'};
  globalThis.fetch = async (url, init = {}) => {
    url = String(url); calls.push({url, init});
    if (url.endsWith('/cdn-cgi/access/certs')) return Response.json({keys: [JWK]});
    if (url.startsWith('https://api.example.org/')) return new Response(JSON.stringify({data: [{month: '2026-10', n: 5}, {month: '2026-11', n: 6}]}));
    const m = url.match(/\/contents\/([^?]+)/);
    if (m && init.method === 'PUT') {
      files[m[1]] = Buffer.from(JSON.parse(init.body).content, 'base64').toString();
      return Response.json({commit: {sha: 'c' + calls.length}}, {status: 201});
    }
    if (m && /\/(inbox|imported)$/.test(m[1])) return Response.json([]);
    if (m) return files[m[1]] == null ? new Response('', {status: 404})
      : init.headers && /raw/.test(init.headers.Accept) ? new Response(files[m[1]]) : Response.json({sha: 's1', type: 'file'});
    if (url.includes('/dispatches') || /\/(enable|disable)$/.test(url)) return new Response(null, {status: 204});
    if (url.includes('/actions/')) return Response.json({workflow_runs: [], workflows: []});
    return Response.json([]);
  };
}
async function ctx(action, email, body, {origin = SITE, env = {}} = {}) {
  return {request: new Request(`${SITE}/api/admin/data/${action}`, {method: 'POST', body: JSON.stringify(body), headers: {'Content-Type': 'application/json',
      Origin: origin, ...(email ? {'Cf-Access-Jwt-Assertion': await token(email)} : {})}}),
    env: {GITHUB_DATA_TOKEN: 't', REPORTS_KV: kv(), ACCESS_TEAM_DOMAIN: 'team.cloudflareaccess.com', ACCESS_AUD: 'aud1',
      ADMIN_EMAILS: 'boss@example.com', STAFF_EMAILS: 'editor@example.com', ...env}, params: {action}, waitUntil() {}};
}
const SRC = {id: 'arr', name: 'Arrivals', url: 'https://api.example.org/a', format: 'json', records: 'data', period: 'month', value: 'n', series: 'mma-104'};

test('inbox names are safe and keep the extension', () => {
  const now = new Date('2026-12-14T09:08:07Z');
  assert.equal(inboxName('Tourism arrivals (Nov).xlsx', now), '20261214-090807-Tourism-arrivals-Nov.xlsx');
  assert.equal(inboxName('../../etc/passwd.csv', now), '20261214-090807-etc-passwd.csv');
  assert.equal(inboxName('data.DB', now), '20261214-090807-data.db');
  assert.equal(inboxName('run.sh', now), null);
  assert.equal(inboxName('noext', now), null);
});

test('CSV round trip and the import log summary', () => {
  const rows = [['a', 'b'], ['1,5', 'say "hi"'], ['x\ny', '']];
  assert.deepEqual(parseCsv(toCsv(rows)), rows);
  const s = importLog(LOG);
  assert.equal(s['20261201-100000-a.csv'].rows, 6);
  assert.deepEqual(s['20261201-100000-a.csv'].actions, {add: 1, correct: 3, delete: 1, revert: 1});
  assert.equal(s['20261201-100000-a.csv'].series, 3);
});

test('undo puts every figure back as it was before the import', () => {
  const {rows, skipped} = undoRows(LOG, '20261201-100000-a.csv');
  const note = 'Undo of the import 20261201-100000-a.csv';
  assert.deepEqual(rows.slice(1), [
    ['delete', 'man-1', '2025', '', note],
    ['correct', 'man-1', '2024', '8', note],          // the first change of a figure holds its value before
    ['add', 'man-1', '2023', '7', note],
    ['revert', 'mma-104', '2026-10', '', note]]);
  assert.deepEqual(skipped, ['mma-105 2026-10']);
  assert.equal(undoRows(LOG, 'none.csv').rows.length, 1);
});

test('API source records and the stored source', () => {
  assert.deepEqual(records(SRC, '{"data":[{"month":"2026-10","n":5},3]}'), [{month: '2026-10', n: 5}]);
  assert.deepEqual(records({format: 'csv'}, '﻿month,n\n2026-10,5\n'), [{month: '2026-10', n: '5'}]);
  assert.throws(() => records({records: 'x'}, '{"data":[]}'), /no list of records/);
  assert.throws(() => records({}, '<html>'), /not JSON/);
  assert.equal(field({a: {b: 4}}, 'a.b'), 4);
  assert.equal(cleanSource({...SRC, url: 'http://api.example.org/a'}), 'the address must start with https://');
  assert.match(cleanSource({...SRC, id: 'Bad Id'}), /the id/);
  assert.match(cleanSource({...SRC, series: 'drop table'}), /the series/);
  assert.match(cleanSource({...SRC, series: '', new: {theme: 'TOU'}}), /new series needs/);
  assert.match(cleanSource({...SRC, header: 'X-Api-Key', secret: 'bad secret'}), /GitHub secret/);
  assert.match(cleanSource({...SRC, header: 'X-Api-Key', secret: 'MMA_API_TOKEN'}), /API_SOURCE_/, 'other secrets can never be sent');
  assert.match(cleanSource({...SRC, header: 'X-Api-Key', secret: 'GITHUB_TOKEN'}), /API_SOURCE_/);
  const o = cleanSource({...SRC, header: 'X-Api-Key', secret: 'api_source_tourism', token: 'never kept'});
  assert.equal(o.secret, 'API_SOURCE_TOURISM'); assert.equal(o.token, undefined);
});

test('the data API: Access, same-site, Admin-only actions', async () => {
  gh();
  assert.equal((await act(await ctx('upload', null, {}))).status, 403, 'no token');
  assert.equal((await act(await ctx('upload', 'stranger@example.com', {}))).status, 403, 'not staff');
  assert.equal((await act(await ctx('upload', 'boss@example.com', {}, {origin: 'https://evil.example'}))).status, 403, 'other site');
  assert.equal((await act(await ctx('upload', 'boss@example.com', {}, {env: {GITHUB_DATA_TOKEN: ''}}))).status, 503, 'not set up');
  for (const a of ['undo', 'workflow', 'sources'])
    assert.equal((await act(await ctx(a, 'editor@example.com', {}))).status, 403, a + ' is for Admins');
  assert.equal((await act(await ctx('nope', 'boss@example.com', {}))).status, 404);
});

test('upload saves the file in the inbox; the email stays in KV', async () => {
  gh();
  const c = await ctx('upload', 'editor@example.com', {name: 'nov.csv', data: Buffer.from('period,series,value,note\n').toString('base64')});
  const r = await act(c), j = await r.json();
  assert.equal(r.status, 201);
  assert.match(j.name, /^\d{8}-\d{6}-nov\.csv$/);
  assert.equal(files[`public/data/manual/inbox/${j.name}`], 'period,series,value,note\n');
  const put = calls.find(x => x.init.method === 'PUT');
  assert.ok(!put.init.body.includes('editor@example.com'), 'no email in the commit');
  assert.equal(JSON.parse(c.env.REPORTS_KV.m.get('import:' + j.name)).by, 'editor@example.com');
  assert.equal((await act(await ctx('upload', 'boss@example.com', {name: 'x.exe', data: 'AA=='}))).status, 400);
  assert.equal((await act(await ctx('upload', 'boss@example.com', {name: 'x.csv', data: ''}))).status, 400);
});

test('undo, run, sources and test', async () => {
  gh();
  let r = await act(await ctx('undo', 'boss@example.com', {file: '20261201-100000-a.csv'}));
  let j = await r.json();
  assert.equal(r.status, 201); assert.equal(j.rows, 4);
  assert.ok(files[`public/data/manual/inbox/${j.name}`].startsWith('action,series,period,value,note\ndelete,man-1,2025'));
  assert.equal((await act(await ctx('undo', 'boss@example.com', {file: 'none.csv'}))).status, 404);
  assert.equal((await act(await ctx('undo', 'boss@example.com', {file: '../x\n\nInjected'}))).status, 400);

  r = await act(await ctx('run', 'editor@example.com', {workflow: 'api', source: 'arr'}));
  assert.equal(r.status, 200);
  const d = calls.find(x => x.url.includes('/dispatches'));
  assert.ok(d.url.includes('sync-api-sources.yml'));
  assert.deepEqual(JSON.parse(d.init.body), {ref: 'main', inputs: {source: 'arr'}});
  assert.equal((await act(await ctx('run', 'editor@example.com', {workflow: 'rm -rf'}))).status, 400);
  assert.equal((await act(await ctx('workflow', 'boss@example.com', {workflow: 'mma', enabled: false}))).status, 200);
  assert.ok(calls.some(x => x.url.endsWith('/sync-mma.yml/disable')));

  r = await act(await ctx('sources', 'boss@example.com', {sources: [SRC]}));
  assert.equal(r.status, 200);
  assert.equal(JSON.parse(files['public/data/manual/sources.json']).sources[0].series, 'mma-104');
  assert.equal((await act(await ctx('sources', 'boss@example.com', {sources: [SRC, SRC]}))).status, 400, 'same id twice');
  assert.equal((await act(await ctx('sources', 'boss@example.com', {sources: [{...SRC, url: 'ftp://x'}]}))).status, 400);

  r = await act(await ctx('test', 'editor@example.com', {source: SRC}));
  j = await r.json();
  assert.equal(r.status, 200);
  assert.deepEqual(j, {records: 2, fields: ['month', 'n'], sample: [{period: '2026-10', value: 5}, {period: '2026-11', value: 6}]});
  r = await act(await ctx('test', 'editor@example.com', {source: {...SRC, header: 'X-Api-Key', secret: 'API_SOURCE_K'}}));
  assert.equal(r.status, 400, 'a source with a key is not fetched here');
});

test('the overview is for staff only', async () => {
  gh();
  const c = await ctx('', 'editor@example.com', {});
  c.request = new Request(SITE + '/api/admin/data', {headers: c.request.headers});
  const r = await overview(c);
  assert.equal(r.status, 200);
  const j = await r.json();
  assert.deepEqual(j.me, {email: 'editor@example.com', admin: false});
  assert.ok(Array.isArray(j.sources) && Array.isArray(j.inbox));
  const c2 = await ctx('', null, {}); c2.request = new Request(SITE + '/api/admin/data');
  assert.equal((await overview(c2)).status, 403);
});

// functions/_middleware.js: the admin portal's own address
import {onRequest as mw} from '../functions/_middleware.js';
test('the admin portal is served at admin.statistics.mv only', async () => {
  const run = (u, env = {}) => mw({request: new Request(u), env: {ASSETS: {fetch: async r => new Response('ADMIN PAGE ' + new URL(r.url).pathname)}, ...env},
    next: async () => new Response('NEXT')});
  let r = await run('https://admin.statistics.mv/');
  assert.equal(await r.text(), 'ADMIN PAGE /admin/');
  assert.equal(r.headers.get('X-Robots-Tag'), 'noindex, nofollow');
  r = await run('https://admin.statistics.mv/admin/');
  assert.equal(r.status, 301); assert.equal(r.headers.get('Location'), 'https://admin.statistics.mv/');
  assert.equal(await (await run('https://admin.statistics.mv/api/admin/data')).text(), 'NEXT');
  r = await run('https://statistics.mv/admin/');
  assert.equal(r.status, 301); assert.equal(r.headers.get('Location'), 'https://admin.statistics.mv/');
  r = await run('https://www.statistics.mv/admin/meta.json?x=1');
  assert.equal(r.headers.get('Location'), 'https://admin.statistics.mv/admin/meta.json?x=1');
  assert.equal((await run('https://statistics.mv/api/admin/reports')).status, 404, 'no admin API on the public address');
  assert.equal(await (await run('https://statistics.mv/')).text(), 'NEXT');
  assert.equal(await (await run('https://statistics.mv/api/report')).text(), 'NEXT');
  assert.equal(await (await run('https://abc.statistics-mv.pages.dev/admin/')).text(), 'NEXT', 'previews unchanged');
  r = await run('https://staff.example.org/', {ADMIN_HOST: 'staff.example.org'});
  assert.equal(await r.text(), 'ADMIN PAGE /admin/');
});

test('the test site (test.statistics.mv) has no admin and is never indexed', async () => {
  const run = (u, env = {}) => mw({request: new Request(u), env: {ASSETS: {fetch: async () => new Response('ADMIN PAGE')}, ...env},
    next: async () => new Response('NEXT')});
  for (const u of ['https://test.statistics.mv/admin', 'https://test.statistics.mv/admin/', 'https://test.statistics.mv/api/admin/reports']) {
    const r = await run(u);
    assert.equal(r.status, 404, u);
    assert.equal(r.headers.get('X-Robots-Tag'), 'noindex, nofollow');
  }
  let r = await run('https://test.statistics.mv/');
  assert.equal(await r.text(), 'NEXT');
  assert.equal(r.headers.get('X-Robots-Tag'), 'noindex, nofollow');
  assert.equal(await (await run('https://test.statistics.mv/api/report')).text(), 'NEXT', 'the forms still work');
  assert.equal((await run('https://try.example.org/admin/', {TEST_HOST: 'try.example.org'})).status, 404);
  assert.equal((await run('https://statistics.mv/')).headers.get('X-Robots-Tag'), null, 'the live site is unchanged');
});

test('readCapped stops reading past its limit', async () => {
  let pulled = 0;
  const big = new ReadableStream({pull(c) { pulled++; c.enqueue(new Uint8Array(1024).fill(65)); if (pulled > 100) c.close(); }});
  assert.equal(await readCapped(new Response(big), 4096), null);
  assert.ok(pulled < 10, 'it stopped early instead of downloading everything');
  assert.equal(await readCapped(new Response('[{"a":1}]'), 4096), '[{"a":1}]');
});

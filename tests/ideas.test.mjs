// Tests for "Suggest a feature": the checks (functions/_lib/ideas.js), the public form's endpoint
// (functions/api/suggest.js) and the admin portal's Feature ideas (functions/api/admin/ideas.js).
// Run: node --test tests/*.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import {onRequestPost as suggest} from '../functions/api/suggest.js';
import {onRequestGet as adminGet, onRequestPost as adminPost} from '../functions/api/admin/ideas.js';
import {cleanIdea, newId, validId} from '../functions/_lib/ideas.js';

const SITE = 'https://statistics.mv';
function kv() {
  const m = new Map();
  return {m, get: async (k, t) => { const v = m.get(k); return v == null ? null : t === 'json' ? JSON.parse(v) : v; },
    put: async (k, v) => { m.set(k, v); }, delete: async k => { m.delete(k); },
    list: async ({prefix, limit = 1000}) => ({keys: [...m.keys()].filter(k => k.startsWith(prefix)).slice(0, limit).map(name => ({name})), list_complete: true})};
}
const {publicKey, privateKey} = await crypto.subtle.generateKey({name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048,
  publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256'}, true, ['sign', 'verify']);
const JWK = {...(await crypto.subtle.exportKey('jwk', publicKey)), kid: 'k1'};
const b64 = o => Buffer.from(JSON.stringify(o)).toString('base64url');
async function token(email) {
  const h = b64({alg: 'RS256', kid: 'k1'}), p = b64({email, aud: ['aud1'], iss: 'https://team.cloudflareaccess.com', exp: Date.now() / 1000 + 600});
  return h + '.' + p + '.' + Buffer.from(await crypto.subtle.sign('RSASSA-PKCS1-v1_5', privateKey, new TextEncoder().encode(h + '.' + p))).toString('base64url');
}
let human = true;
globalThis.fetch = async url => String(url).endsWith('/cdn-cgi/access/certs') ? Response.json({keys: [JWK]})
  : String(url).includes('turnstile') ? Response.json({success: human}) : new Response('no', {status: 404});
const ENV = store => ({REPORTS_KV: store, TURNSTILE_SECRET: 's', ACCESS_TEAM_DOMAIN: 'team.cloudflareaccess.com', ACCESS_AUD: 'aud1',
  ADMIN_EMAILS: 'boss@example.com', STAFF_EMAILS: 'editor@example.com'});
const IDEA = {kind: 'New data or series', title: 'Fish catch by atoll', details: 'Monthly fish catch for each atoll would help my research.',
  email: 'me@example.com', page: '/theme/FIS/', hp: '', ts: 'tok', ms: 9000};
const send = (store, body, {origin = SITE, ip = '1.2.3.4'} = {}) => suggest({request: new Request(SITE + '/api/suggest', {method: 'POST',
  headers: {Origin: origin, 'Content-Type': 'application/json', 'CF-Connecting-IP': ip}, body: JSON.stringify(body)}), env: ENV(store)});
async function admin(fn, store, email, body, origin = SITE) {
  const headers = {'Cf-Access-Jwt-Assertion': email ? await token(email) : '', Origin: origin, 'Content-Type': 'application/json'};
  return fn({request: new Request(SITE + '/api/admin/ideas', body ? {method: 'POST', headers, body: JSON.stringify(body)} : {headers}), env: ENV(store)});
}

test('the checks on an idea', () => {
  assert.equal(cleanIdea({...IDEA, kind: 'Bug'}).error, 'kind');
  assert.equal(cleanIdea({...IDEA, title: 'Hi'}).error, 'title');
  assert.equal(cleanIdea({...IDEA, details: 'Too short'}).error, 'details');
  assert.equal(cleanIdea({...IDEA, email: 'not an email'}).error, 'email');
  assert.equal(cleanIdea({...IDEA, details: IDEA.details + ' https://a.com https://b.com https://c.com'}).error, 'links');
  assert.equal(cleanIdea({...IDEA, title: 'x'.repeat(91)}).error, 'too_long');
  const ok = cleanIdea({...IDEA, title: '<b>Fish</b> by atoll', page: 'javascript:alert(1)'});
  assert.equal(ok.idea.title, 'bFish/b by atoll', 'no markup');
  assert.equal(ok.idea.page, '', 'only a path on this site');
  assert.equal(ok.email, 'me@example.com');
  assert.ok(validId(newId()) && !validId('../x') && newId(2e12) > newId(1e12), 'ids sort by time');
});

test('the public form: kept privately, with spam checks', async () => {
  const s = kv();
  assert.equal((await send(s, IDEA, {origin: 'https://evil.example'})).status, 403, 'same site only');
  assert.equal((await send(s, {...IDEA, hp: 'bot'})).status, 400, 'the trap field');
  assert.equal((await send(s, {...IDEA, ms: 500})).status, 400, 'too quick');
  human = false; assert.equal((await send(s, IDEA)).status, 400, 'Turnstile'); human = true;
  const r = await send(s, IDEA);
  assert.equal(r.status, 201);
  const keys = [...s.m.keys()], id = keys.find(k => k.startsWith('idea:')).slice(5);
  const saved = JSON.parse(s.m.get('idea:' + id));
  assert.equal(saved.status, 'New');
  assert.equal(saved.email, undefined, 'the email is not stored with the idea');
  assert.equal(s.m.get('ideamail:' + id), 'me@example.com');
  for (let i = 0; i < 4; i++) await send(s, {...IDEA, email: ''});
  assert.equal((await send(s, IDEA)).status, 429, '5 an hour per visitor');
  assert.equal((await send(s, IDEA, {ip: '5.6.7.8'})).status, 201, 'another visitor can still send');
});

test('the admin portal: staff can read, only Admins can change, only from the same site', async () => {
  const s = kv();
  await send(s, IDEA);
  assert.equal((await admin(adminGet, s, '')).status, 403, 'no sign-in');
  assert.equal((await admin(adminGet, s, 'someone@example.com')).status, 403, 'not staff');
  const g = await (await admin(adminGet, s, 'editor@example.com')).json();
  assert.equal(g.ideas.length, 1);
  assert.equal(g.ideas[0].email, 'me@example.com', 'staff see the email, to reply');
  const id = g.ideas[0].id;
  assert.equal((await admin(adminPost, s, 'editor@example.com', {op: 'status', id, status: 'Planned'})).status, 403, 'staff cannot change');
  assert.equal((await admin(adminPost, s, 'boss@example.com', {op: 'status', id, status: 'Planned'}, 'https://evil.example')).status, 403, 'same site only');
  assert.equal((await admin(adminPost, s, 'boss@example.com', {op: 'status', id, status: 'Shipped'})).status, 400, 'known statuses only');
  const p = await (await admin(adminPost, s, 'boss@example.com', {op: 'status', id, status: 'Planned', note: 'Next quarter'})).json();
  assert.equal(p.ideas[0].status, 'Planned');
  assert.equal(p.ideas[0].note, 'Next quarter');
  assert.equal(p.ideas[0].by, 'boss@example.com');
  const d = await (await admin(adminPost, s, 'boss@example.com', {op: 'delete', id})).json();
  assert.equal(d.ideas.length, 0);
  assert.equal(s.m.get('ideamail:' + id), undefined, 'the email goes with it');
  assert.equal((await admin(adminPost, s, 'boss@example.com', {op: 'delete', id})).status, 404);
});

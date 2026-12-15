// Tests for the home page's sponsored cards and the social media links (functions/_lib/promo.js, functions/api/promo*,
// functions/api/admin/promo.js). Run: node --test tests/*.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import {onRequestGet as pub} from '../functions/api/promo.js';
import {onRequestGet as img} from '../functions/api/promo/img/[id].js';
import {onRequestGet as go} from '../functions/api/promo/go/[id].js';
import {onRequestGet as adminGet, onRequestPost as adminPost} from '../functions/api/admin/promo.js';
import {cleanSocial, cleanAd, imageType, isLive, publicView, httpsUrl, today} from '../functions/_lib/promo.js';

const SITE = 'https://admin.statistics.mv';
function kv() {
  const m = new Map(), meta = new Map();
  return {m, get: async (k, t) => { const v = m.get(k); return v == null ? null : t === 'json' ? JSON.parse(v) : v; },
    getWithMetadata: async k => ({value: m.has(k) ? m.get(k).buffer || m.get(k) : null, metadata: meta.get(k) || null}),
    put: async (k, v, o) => { m.set(k, v); if (o && o.metadata) meta.set(k, o.metadata); }, delete: async k => { m.delete(k); meta.delete(k); }};
}
const {publicKey, privateKey} = await crypto.subtle.generateKey({name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048,
  publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256'}, true, ['sign', 'verify']);
const JWK = {...(await crypto.subtle.exportKey('jwk', publicKey)), kid: 'k1'};
const b64 = o => Buffer.from(JSON.stringify(o)).toString('base64url');
async function token(email) {
  const h = b64({alg: 'RS256', kid: 'k1'}), p = b64({email, aud: ['aud1'], iss: 'https://team.cloudflareaccess.com', exp: Date.now() / 1000 + 600});
  return h + '.' + p + '.' + Buffer.from(await crypto.subtle.sign('RSASSA-PKCS1-v1_5', privateKey, new TextEncoder().encode(h + '.' + p))).toString('base64url');
}
globalThis.fetch = async url => String(url).endsWith('/cdn-cgi/access/certs') ? Response.json({keys: [JWK]}) : new Response('no', {status: 404});
const ENV = store => ({REPORTS_KV: store, ACCESS_TEAM_DOMAIN: 'team.cloudflareaccess.com', ACCESS_AUD: 'aud1', ADMIN_EMAILS: 'boss@example.com', STAFF_EMAILS: 'editor@example.com'});
async function call(fn, store, email, body, origin = SITE) {
  const headers = {'Cf-Access-Jwt-Assertion': email ? await token(email) : '', Origin: origin, 'Content-Type': 'application/json'};
  const request = new Request(SITE + '/api/admin/promo', body ? {method: 'POST', headers, body: JSON.stringify(body)} : {headers});
  return fn({request, env: ENV(store), waitUntil: () => {}});
}
const PNG = Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), Buffer.alloc(40)]).toString('base64');
const AD = {sponsor: 'Sample Bank', title: 'Savings', link: 'https://example.com/bank', start: '2026-01-01', end: ''};

test('the checks on social links, adverts and pictures', () => {
  assert.deepEqual(cleanSocial({facebook: 'https://www.facebook.com/statsmv', x: '', instagram: 'https://instagram.com/statsmv'}).social,
    {facebook: 'https://www.facebook.com/statsmv', x: '', instagram: 'https://instagram.com/statsmv', linkedin: ''});
  assert.equal(cleanSocial({linkedin: 'https://www.linkedin.com/company/statisticsmv'}).social.linkedin, 'https://www.linkedin.com/company/statisticsmv');
  assert.equal(cleanSocial({linkedin: 'https://www.facebook.com/statsmv'}).error, 'linkedin', 'each box: its own site only');
  assert.equal(cleanSocial({linkedin: 'https://linkedin.com.evil.example/company/x'}).error, 'linkedin');
  assert.equal(cleanSocial({facebook: 'https://evil.example/facebook.com'}).error, 'facebook', 'other sites refused');
  assert.equal(cleanSocial({x: 'http://x.com/a'}).error, 'x', 'https only');
  assert.equal(cleanSocial({instagram: 'https://instagram.com/'}).error, 'instagram', 'an account, not the home page');
  assert.equal(httpsUrl('javascript:alert(1)'), null);
  assert.equal(httpsUrl('https://user:pw@example.com/'), null);
  assert.equal(cleanAd({...AD, link: 'http://example.com'}).error, 'link');
  assert.equal(cleanAd({...AD, end: '2025-01-01'}).error, 'end');
  assert.equal(cleanAd({...AD, sponsor: ''}).error, 'sponsor');
  assert.equal(cleanAd({...AD, sponsor: '<b>Bank</b>'}).ad.sponsor, 'b Bank /b', 'no markup');
  assert.equal(imageType(Buffer.from(PNG, 'base64')), 'image/png');
  assert.equal(imageType(Buffer.from('<svg xmlns="http://www.w3.org/2000/svg"></svg>')), '', 'SVG refused (it can hold scripts)');
  assert.equal(imageType(Buffer.from([0xff, 0xd8, 0xff, 0xe0, 0])), 'image/jpeg');
  const a = {paused: false, img: 'v1', start: '2026-01-01', end: '2026-01-31'};
  assert.ok(isLive(a, '2026-01-31') && !isLive(a, '2026-02-01') && !isLive(a, '2025-12-31') && !isLive({...a, paused: true}, '2026-01-10') && !isLive({...a, img: ''}, '2026-01-10'));
  assert.equal(today(new Date('2026-01-31T20:00:00Z')), '2026-02-01', 'Maldives time');
});

test('the public answer: at most three live adverts, in order, and only the links that are set', () => {
  const ads = ['a', 'b', 'c', 'd', 'e'].map((x, i) => ({id: 'ad000' + x, sponsor: x, title: '', link: 'https://e.com/', start: '2026-01-01', end: '', paused: i === 1, img: 'v'}));
  const v = publicView({social: {facebook: 'https://facebook.com/a', x: '', instagram: ''}, ads}, '2026-06-01');
  assert.deepEqual(v.ads.map(a => a.sponsor), ['a', 'c', 'd']);
  assert.deepEqual(Object.keys(v.social), ['facebook']);
  assert.ok(!('link' in v.ads[0]), 'the sponsor address goes through /api/promo/go');
  assert.equal(v.ads[0].go, '/api/promo/go/ad000a');
});

test('only staff read the admin API, only Admins change it, and only from the same site', async () => {
  const store = kv();
  assert.equal((await call(adminGet, store, '')).status, 403);
  assert.equal((await call(adminGet, store, 'someone@example.com')).status, 403);
  assert.equal((await call(adminGet, store, 'editor@example.com')).status, 200);
  assert.equal((await call(adminPost, store, 'editor@example.com', {op: 'social', social: {}})).status, 403, 'staff cannot change');
  assert.equal((await call(adminPost, store, 'boss@example.com', {op: 'social', social: {}}, 'https://evil.example')).status, 403, 'other sites');
  assert.equal((await call(adminPost, store, 'boss@example.com', {op: 'nope'})).status, 400);
});

test('an Admin adds, orders, pauses and deletes adverts; the public API, pictures and clicks follow', async () => {
  const store = kv(), boss = (b) => call(adminPost, store, 'boss@example.com', b);
  let r = await boss({op: 'save', ad: AD});
  assert.equal(r.status, 400, 'a new advert needs a picture');
  r = await boss({op: 'save', ad: AD, image: Buffer.from('<svg/>').toString('base64')});
  assert.equal((await r.json()).field, 'image');
  r = await boss({op: 'save', ad: AD, image: PNG});
  let d = await r.json();
  assert.equal(r.status, 200); assert.equal(d.ads.length, 1); assert.ok(d.ads[0].img);
  const id1 = d.ads[0].id;
  d = await (await boss({op: 'save', ad: {...AD, sponsor: 'Island Air'}, image: PNG})).json();
  const id2 = d.ads[1].id;
  d = await (await boss({op: 'move', id: id2, dir: -1})).json();
  assert.deepEqual(d.ads.map(a => a.sponsor), ['Island Air', 'Sample Bank']);
  d = await (await boss({op: 'save', id: id1, ad: {...AD, title: 'New text'}})).json();
  assert.equal(d.ads[1].title, 'New text'); assert.ok(d.ads[1].img, 'keeps its picture when none is sent');
  await boss({op: 'social', social: {x: 'https://x.com/statsmv'}});
  await boss({op: 'pause', id: id2, paused: true});

  const ctx = (p, params = {}) => ({request: new Request('https://statistics.mv' + p), env: {REPORTS_KV: store}, params, waitUntil: x => x});
  const pubd = await (await pub(ctx('/api/promo'))).json();
  assert.deepEqual(pubd.ads.map(a => a.sponsor), ['Sample Bank'], 'the paused one is not shown');
  assert.deepEqual(pubd.social, {x: 'https://x.com/statsmv'});

  const pic = await img(ctx('/api/promo/img/' + id1, {id: id1}));
  assert.equal(pic.status, 200); assert.equal(pic.headers.get('Content-Type'), 'image/png');
  assert.equal((await img(ctx('/x', {id: '../promo:ads'}))).status, 404);

  const waits = [];
  const click = from => go({request: new Request('https://statistics.mv/api/promo/go/' + id1, {headers: from ? {Referer: from} : {}}),
    env: {REPORTS_KV: store}, params: {id: id1}, waitUntil: p => waits.push(p)});
  const g = await click('https://statistics.mv/');
  await Promise.all(waits);
  assert.equal(g.status, 302); assert.equal(g.headers.get('Location'), 'https://example.com/bank');
  assert.equal(store.m.get('promo:clicks:' + id1), '1');
  const bot = await click(''), other = await click('https://evil.example/');
  await Promise.all(waits);
  assert.equal(bot.headers.get('Location'), 'https://example.com/bank', 'always sent on');
  assert.equal(other.status, 302);
  assert.equal(store.m.get('promo:clicks:' + id1), '1', 'only clicks from the site count');
  const seen = new Map();                 // the edge cache: the same visitor counts once an hour
  globalThis.caches = {default: {match: async r => seen.get(r.url), put: async (r, v) => { seen.set(r.url, v); }}};
  for (let i = 0; i < 3; i++) await click('https://statistics.mv/');
  await Promise.all(waits);
  delete globalThis.caches;
  assert.equal(store.m.get('promo:clicks:' + id1), '2', 'counted once for this visitor this hour');
  const paused = await go(ctx('/api/promo/go/' + id2, {id: id2}));
  assert.equal(paused.headers.get('Location'), 'https://statistics.mv/', 'a paused advert does not redirect to the sponsor');

  d = await (await boss({op: 'delete', id: id1})).json();
  assert.equal(d.ads.length, 1);
  assert.ok(!store.m.has('promo:img:' + id1) && !store.m.has('promo:clicks:' + id1));
});

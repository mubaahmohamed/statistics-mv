// GET /api/promo/go/<id>: a click on a sponsored card. Counts it (promo:clicks:<id>, no cookies, nothing about the
// visitor is kept; see counts() below) and sends the browser on to the sponsor's address, which an Admin set (https only).
import {readAll, isLive, today} from '../../../_lib/promo.js';
import {sha} from '../../../_lib/reports.js';

// A click counts only when it comes from a page of this site, and once per visitor, advert and hour (remembered in
// the edge cache, which costs no KV writes). So a script calling this address again and again neither inflates the
// count nor uses up the KV writes that error reports and feature ideas need. The visitor is always sent on.
async function counts(request, id) {
  const origin = new URL(request.url).origin;
  if (request.headers.get('Sec-Fetch-Site') !== 'same-origin' && !(request.headers.get('Referer') || '').startsWith(origin + '/')) return false;
  if (typeof caches === 'undefined') return true;
  const hour = new Date().toISOString().slice(0, 13);
  const key = new Request(`${origin}/__click/${id}/${await sha((request.headers.get('CF-Connecting-IP') || '') + '|' + hour)}`);
  if (await caches.default.match(key)) return false;
  await caches.default.put(key, new Response('1', {headers: {'Cache-Control': 'max-age=3600'}}));
  return true;
}

export async function onRequestGet(ctx) {
  const {env, params} = ctx;
  const id = String(params.id || '');
  const ad = /^[a-z0-9]{6,16}$/.test(id) ? (await readAll(env)).ads.find(a => a.id === id) : null;
  if (!ad || !isLive(ad, today())) return Response.redirect(new URL('/', ctx.request.url).toString(), 302);
  const key = `promo:clicks:${id}`;
  ctx.waitUntil(counts(ctx.request, id).then(yes => yes && env.REPORTS_KV.get(key).then(n => env.REPORTS_KV.put(key, String((+n || 0) + 1)))).catch(() => {}));
  return new Response(null, {status: 302, headers: {Location: ad.link, 'Cache-Control': 'no-store', 'Referrer-Policy': 'origin'}});
}

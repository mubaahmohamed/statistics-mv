// GET /api/promo/go/<id>: a click on a sponsored card. Counts it (promo:clicks:<id>, no cookies, nothing about the
// visitor is kept) and sends the browser on to the sponsor's address, which an Admin set (https only).
import {readAll, isLive, today} from '../../../_lib/promo.js';

export async function onRequestGet(ctx) {
  const {env, params} = ctx;
  const id = String(params.id || '');
  const ad = /^[a-z0-9]{6,16}$/.test(id) ? (await readAll(env)).ads.find(a => a.id === id) : null;
  if (!ad || !isLive(ad, today())) return Response.redirect(new URL('/', ctx.request.url).toString(), 302);
  const key = `promo:clicks:${id}`;
  ctx.waitUntil(env.REPORTS_KV.get(key).then(n => env.REPORTS_KV.put(key, String((+n || 0) + 1))).catch(() => {}));
  return new Response(null, {status: 302, headers: {Location: ad.link, 'Cache-Control': 'no-store', 'Referrer-Policy': 'origin'}});
}

// /api/admin/promo: the admin portal's "Home ads & social links" (public/assets/admin-promo.js). Behind Cloudflare
// Access (staff() in functions/_lib/reports.js): staff can read, only Admins can change. Same-site requests only.
//   GET                                      {me, max, social, ads: [... with clicks]}
//   POST {op: 'social', social}              save the Facebook, X and Instagram addresses
//   POST {op: 'save', id?, ad, image?}       add or edit an advert; image: base64 PNG, JPEG or WebP (needed for a new one)
//   POST {op: 'pause', id, paused}           pause or resume
//   POST {op: 'move', id, dir}               one place earlier (-1) or later (1) in the order shown
//   POST {op: 'delete', id}                  remove it with its picture and click count
// Every change answers with the whole state, as GET does, and drops the cached public answer (/api/promo).
import {json, staff} from '../../_lib/reports.js';
import {MAX_ADS, MAX_KEEP, MAX_IMG, readAll, cleanAd, cleanSocial, imageType, forget} from '../../_lib/promo.js';

async function state(env, who) {
  const all = await readAll(env);
  const clicks = await Promise.all(all.ads.map(a => env.REPORTS_KV.get(`promo:clicks:${a.id}`)));
  return {me: who, max: MAX_ADS, social: all.social, ads: all.ads.map((a, i) => ({...a, clicks: +clicks[i] || 0}))};
}

export async function onRequestGet(ctx) {
  const {request, env} = ctx;
  const who = await staff(request, env);
  if (!who) return json({error: 'forbidden'}, 403);
  if (!env.REPORTS_KV) return json({error: 'unavailable'}, 503);
  return json(await state(env, who));
}

export async function onRequestPost(ctx) {
  const {request, env} = ctx;
  const who = await staff(request, env);
  if (!who) return json({error: 'forbidden'}, 403);
  if (request.headers.get('Origin') !== new URL(request.url).origin) return json({error: 'origin'}, 403);
  if (!who.admin) return json({error: 'admin_only'}, 403);
  if (!env.REPORTS_KV) return json({error: 'unavailable'}, 503);
  const kv = env.REPORTS_KV;
  let b;
  try { b = await request.json(); } catch (e) { return json({error: 'bad_request'}, 400); }
  const all = await readAll(env), ads = all.ads, at = ads.findIndex(a => a.id === b.id);
  switch (b.op) {
    case 'social': {
      const r = cleanSocial(b.social);
      if (r.error) return json({error: 'field', field: r.error}, 400);
      await kv.put('promo:social', JSON.stringify(r.social));
      break;
    }
    case 'save': {
      const old = at >= 0 ? ads[at] : null;
      if (b.id && !old) return json({error: 'not_found'}, 404);
      if (!old && ads.length >= MAX_KEEP) return json({error: 'full'}, 409);
      const r = cleanAd(b.ad, old && old.id);
      if (r.error) return json({error: 'field', field: r.error}, 400);
      const ad = {...r.ad, img: old ? old.img : ''};
      if (b.image) {
        let bytes;
        try { bytes = Uint8Array.from(atob(String(b.image)), c => c.charCodeAt(0)); } catch (e) { return json({error: 'field', field: 'image'}, 400); }
        const type = imageType(bytes);
        if (!type) return json({error: 'field', field: 'image'}, 400);
        if (bytes.length > MAX_IMG) return json({error: 'too_big'}, 413);
        await kv.put(`promo:img:${ad.id}`, bytes, {metadata: {type}});
        ad.img = Date.now().toString(36);
      }
      if (!ad.img) return json({error: 'field', field: 'image'}, 400);
      if (old) ads[at] = ad; else ads.push(ad);
      break;
    }
    case 'pause':
      if (at < 0) return json({error: 'not_found'}, 404);
      ads[at] = {...ads[at], paused: !!b.paused};
      break;
    case 'move': {
      const to = at + (b.dir > 0 ? 1 : -1);
      if (at < 0) return json({error: 'not_found'}, 404);
      if (to >= 0 && to < ads.length) [ads[at], ads[to]] = [ads[to], ads[at]];
      break;
    }
    case 'delete':
      if (at < 0) return json({error: 'not_found'}, 404);
      ads.splice(at, 1);
      await Promise.all([kv.delete(`promo:img:${b.id}`), kv.delete(`promo:clicks:${b.id}`)]);
      break;
    default:
      return json({error: 'bad_request'}, 400);
  }
  if (b.op !== 'social') await kv.put('promo:ads', JSON.stringify(ads));
  await forget(request);
  return json(await state(env, who));
}

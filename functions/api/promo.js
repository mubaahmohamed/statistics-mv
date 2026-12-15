// GET /api/promo: the site's social media links and the home page's live sponsored cards (functions/_lib/promo.js).
// Public; cached at the edge and in browsers for 5 minutes.
import {json} from '../_lib/reports.js';
import {readAll, publicView, today} from '../_lib/promo.js';

export async function onRequestGet(ctx) {
  const {request, env} = ctx;
  const key = new Request(new URL('/api/promo', request.url).toString());
  const cache = typeof caches !== 'undefined' ? caches.default : null;
  const hit = cache && await cache.match(key);
  if (hit) return hit;
  const res = json(publicView(await readAll(env), today()), 200, {'Cache-Control': 'public, max-age=300'});
  if (cache) ctx.waitUntil(cache.put(key, res.clone()));
  return res;
}

// GET /api/reports: the public list of error reports for /errors/ (no GitHub links), cached for 5 minutes.
import {PREFIX, json, gh, row} from '../../_lib/reports.js';

export async function onRequestGet(ctx) {
  const {request, env} = ctx;
  if (!env.GITHUB_TOKEN) return json({error: 'unavailable'}, 503);
  const cache = typeof caches !== 'undefined' ? caches.default : null;
  const key = new Request(new URL('/api/reports', request.url).toString());
  if (cache) { const hit = await cache.match(key); if (hit) return hit; }
  let all = [];
  for (let p = 1; p <= 10; p++) {
    const r = await gh(env, `/issues?state=all&per_page=100&page=${p}`);
    if (!r.ok) return json({error: 'unavailable'}, 502);
    const got = await r.json();
    all = all.concat(got.filter(i => !i.pull_request && i.title.startsWith(PREFIX)).map(row));
    if (got.length < 100) break;
  }
  const res = json(all, 200, {'Cache-Control': 'public, max-age=300'});
  if (cache) ctx.waitUntil(cache.put(key, res.clone()));
  return res;
}

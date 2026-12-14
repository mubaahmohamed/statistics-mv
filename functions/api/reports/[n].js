// GET /api/reports/<n>: one APPROVED error report for the notice on its series page: what was reported, its status,
// and the replies from the site's team. Plain text, no GitHub links, never the reporter's email; cached for 5 minutes.
// A report waiting for approval, or rejected, is not found.
import {json, gh, row, publicBody, isStaff, isReport, isApproved} from '../../_lib/reports.js';

export async function onRequestGet(ctx) {
  const {request, env, params} = ctx;
  if (!env.GITHUB_TOKEN) return json({error: 'unavailable'}, 503);
  const n = Number(params.n);
  if (!Number.isInteger(n) || n < 1) return json({error: 'not_found'}, 404);
  const cache = typeof caches !== 'undefined' ? caches.default : null;
  const key = new Request(new URL(`/api/reports/${n}`, request.url).toString());
  if (cache) { const hit = await cache.match(key); if (hit) return hit; }
  const r = await gh(env, `/issues/${n}`);
  if (!r.ok) return json({error: 'not_found'}, 404);
  const i = await r.json();
  if (!isReport(i) || !isApproved(i)) return json({error: 'not_found'}, 404);
  let replies = [];
  if (i.comments) {
    const c = await gh(env, `/issues/${n}/comments?per_page=100`);
    if (c.ok) replies = (await c.json()).filter(isStaff)
      .map(x => ({d: x.created_at.slice(0, 10), text: String(x.body || '').replace(/[<>]/g, '').trim()}));
  }
  const res = json({...row(i), ...publicBody(i.body), replies}, 200, {'Cache-Control': 'public, max-age=300'});
  if (cache) ctx.waitUntil(cache.put(key, res.clone()));
  return res;
}

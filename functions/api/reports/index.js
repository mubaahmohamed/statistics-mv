// GET /api/reports: the APPROVED error reports (an Admin approved them in the admin portal), for the notice on each
// series page: status, dates, and the public text (type, period, what looks wrong). No GitHub links, never the
// reporter's email. ?series=<ID> gives one series' reports. The whole list is cached for 5 minutes.
import {json, row, isApproved, publicBody, allReports} from '../../_lib/reports.js';

const ID = /^[A-Z]{3}\.\d{1,3}\.\d{3}$/;

export async function onRequestGet(ctx) {
  const {request, env} = ctx;
  if (!env.GITHUB_TOKEN) return json({error: 'unavailable'}, 503);
  const series = new URL(request.url).searchParams.get('series');
  if (series != null && !ID.test(series)) return json({error: 'series'}, 400);
  const cache = typeof caches !== 'undefined' ? caches.default : null;
  const key = new Request(new URL('/api/reports', request.url).toString());
  let res = cache ? await cache.match(key) : null;
  if (!res) {
    let all;
    try { all = (await allReports(env)).filter(isApproved).map(i => ({...row(i), ...publicBody(i.body)})); }
    catch (e) { return json({error: 'unavailable'}, 502); }
    res = json(all, 200, {'Cache-Control': 'public, max-age=300'});
    if (cache) ctx.waitUntil(cache.put(key, res.clone()));
  }
  if (series == null) return res;
  const rows = (await res.json()).filter(r => r.id === series);
  return json(rows, 200, {'Cache-Control': 'public, max-age=300'});
}

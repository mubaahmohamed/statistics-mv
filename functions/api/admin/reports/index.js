// GET /api/admin/reports: every error report for the moderation queue in the admin portal, with what the site never
// shows: reports waiting for approval and rejected ones, the "correct figure" field and the reporter's email (from KV).
// Behind Cloudflare Access; only the people in ADMIN_EMAILS or STAFF_EMAILS (see functions/_lib/reports.js).
import {json, row, moderation, parseBody, allReports, staff} from '../../../_lib/reports.js';

export async function onRequestGet(ctx) {
  const {request, env} = ctx;
  const who = await staff(request, env);
  if (!who) return json({error: 'forbidden'}, 403);
  if (!env.GITHUB_TOKEN) return json({error: 'unavailable'}, 503);
  let issues;
  try { issues = await allReports(env); } catch (e) { return json({error: 'unavailable'}, 502); }
  const out = await Promise.all(issues.map(async i => {
    const p = parseBody(i.body);
    return {...row(i), m: moderation(i), u: i.html_url, who: i.assignee ? i.assignee.login : '', replies: i.comments || 0,
      kind: p.kind || '', period: p.period || '', problem: p.problem || '', correct: p.correct || '',
      email: env.REPORTS_KV ? (await env.REPORTS_KV.get(`contact:${i.number}`)) || '' : ''};
  }));
  return json({me: who, reports: out});
}

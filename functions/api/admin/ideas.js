// /api/admin/ideas: the admin portal's "Feature ideas" (public/assets/admin-ideas.js). Behind Cloudflare Access
// (staff() in functions/_lib/reports.js): staff can read, only Admins can change. Same-site requests only.
//   GET                                      {me, statuses, ideas: [... newest first, with the visitor's email]}
//   POST {op: 'status', id, status, note?}   set the status (New, Planned, Done, Not now) and an internal note
//   POST {op: 'delete', id}                  remove the idea and its email
// Every change answers with the whole state, as GET does.
import {json, staff, clean} from '../../_lib/reports.js';
import {STATUSES, LIMITS, allIdeas, validId} from '../../_lib/ideas.js';

const state = async (env, who) => ({me: who, statuses: STATUSES, ideas: await allIdeas(env)});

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
  if (!b || !validId(b.id)) return json({error: 'bad_request'}, 400);
  const idea = await kv.get('idea:' + b.id, 'json');
  if (!idea) return json({error: 'not_found'}, 404);
  if (b.op === 'status') {
    const note = b.note == null ? idea.note : clean(b.note, LIMITS.note);
    if (!STATUSES.includes(b.status) || note == null) return json({error: 'bad_request'}, 400);
    await kv.put('idea:' + b.id, JSON.stringify({...idea, status: b.status, note, by: who.email}));
  } else if (b.op === 'delete') {
    await Promise.all([kv.delete('idea:' + b.id), kv.delete('ideamail:' + b.id)]);
  } else return json({error: 'bad_request'}, 400);
  return json(await state(env, who));
}

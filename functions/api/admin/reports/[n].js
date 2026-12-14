// POST /api/admin/reports/<n>: handle one error report from the admin portal. Body (JSON):
//   {action: 'approve'}                 show it on its series page (Admins only)
//   {action: 'reject'}                  never show it; the issue is closed as not planned (Admins only)
//   {action: 'status', status: '...'}   Open, Under review, Confirmed, Fixed or Not an error (approved reports)
//   {action: 'reply', text: '...'}      a reply from the site's team, shown under the report on the series page
// Behind Cloudflare Access (see staff() in functions/_lib/reports.js). Same-site requests only.
import {json, gh, row, moderation, isReport, clean, staff, forget} from '../../../_lib/reports.js';

const STATUS = ['Open', 'Under review', 'Confirmed', 'Fixed', 'Not an error'];

export async function onRequestPost(ctx) {
  const {request, env, params} = ctx;
  const who = await staff(request, env);
  if (!who) return json({error: 'forbidden'}, 403);
  if (!env.GITHUB_TOKEN) return json({error: 'unavailable'}, 503);
  if (request.headers.get('Origin') !== new URL(request.url).origin) return json({error: 'origin'}, 403);
  const n = Number(params.n);
  if (!Number.isInteger(n) || n < 1) return json({error: 'not_found'}, 404);
  let b;
  try { b = await request.json(); } catch (e) { return json({error: 'bad_request'}, 400); }
  const r = await gh(env, `/issues/${n}`);
  if (!r.ok) return json({error: 'not_found'}, 404);
  const i = await r.json();
  if (!isReport(i)) return json({error: 'not_found'}, 404);

  const send = (path, method, body) => gh(env, path, {method, headers: {'Content-Type': 'application/json'},
    body: body ? JSON.stringify(body) : undefined});
  const add = l => send(`/issues/${n}/labels`, 'POST', {labels: l});
  const drop = l => Promise.all(l.map(x => send(`/issues/${n}/labels/${encodeURIComponent(x)}`, 'DELETE')));   // 404 if absent: fine
  const state = (st, reason) => send(`/issues/${n}`, 'PATCH', st === 'open' ? {state: 'open'} : {state: 'closed', state_reason: reason});
  let ok = true;
  const check = res => { if (res && res.ok === false) ok = false; };

  switch (b && b.action) {
    case 'approve':
      if (!who.admin) return json({error: 'admin_only'}, 403);
      check(await add(['approved']));
      await drop(['pending', 'rejected']);
      if (moderation(i) === 'rejected' && i.state === 'closed') check(await state('open'));
      break;
    case 'reject':
      if (!who.admin) return json({error: 'admin_only'}, 403);
      check(await add(['rejected']));
      await drop(['pending', 'approved']);
      if (i.state !== 'closed') check(await state('closed', 'not_planned'));
      break;
    case 'status': {
      const s = String(b.status || '');
      if (!STATUS.includes(s)) return json({error: 'status'}, 400);
      if (moderation(i) !== 'approved') return json({error: 'not_approved'}, 409);
      await drop(['confirmed', 'under review', 'not an error'].filter(x => !(x === 'confirmed' && s === 'Confirmed') && !(x === 'under review' && s === 'Under review')));
      if (s === 'Confirmed') check(await add(['confirmed']));
      if (s === 'Under review') check(await add(['under review']));
      if (s === 'Fixed') check(await state('closed', 'completed'));
      else if (s === 'Not an error') { check(await add(['not an error'])); check(await state('closed', 'not_planned')); }
      else if (i.state === 'closed') check(await state('open'));
      break;
    }
    case 'reply': {
      const t = clean(b.text, 2000);
      if (!t) return json({error: 'text'}, 400);
      check(await send(`/issues/${n}/comments`, 'POST', {body: t}));
      break;
    }
    default: return json({error: 'action'}, 400);
  }
  if (!ok) return json({error: 'unavailable'}, 502);
  await forget(request, n);
  const now = await gh(env, `/issues/${n}`);
  if (!now.ok) return json({n});
  const j = await now.json();
  return json({...row(j), m: moderation(j)});
}

export const onRequest = () => json({error: 'method'}, 405, {Allow: 'POST'});

// POST /api/suggest: a feature idea from the "Suggest a feature" form (public/assets/suggest.js). It is kept privately
// in REPORTS_KV (functions/_lib/ideas.js) for the admin portal's "Feature ideas"; nothing is published.
// Spam checks as for error reports: Cloudflare Turnstile, a hidden trap field, a minimum time on the form, a size
// limit, at most 2 web links, same-site requests only and 5 ideas an hour per visitor.
import {json, sha} from '../_lib/reports.js';
import {LIMITS, cleanIdea, newId} from '../_lib/ideas.js';

export async function onRequestPost(ctx) {
  const {request, env} = ctx;
  if (!env.TURNSTILE_SECRET || !env.REPORTS_KV) return json({error: 'unavailable'}, 503);
  const origin = request.headers.get('Origin');
  if (!origin || origin !== new URL(request.url).origin) return json({error: 'origin'}, 403);
  if (!(request.headers.get('Content-Type') || '').startsWith('application/json')) return json({error: 'type'}, 415);
  const raw = await request.text();
  if (raw.length > LIMITS.body) return json({error: 'too_long'}, 413);
  let b;
  try { b = JSON.parse(raw); } catch (e) { return json({error: 'bad_request'}, 400); }
  if (!b || typeof b !== 'object') return json({error: 'bad_request'}, 400);
  if (b.hp || !(Number(b.ms) >= LIMITS.minMs)) return json({error: 'spam'}, 400);   // bots: the trap, and too quick
  const c = cleanIdea(b);
  if (c.error) return json({error: c.error}, 400);

  const ip = request.headers.get('CF-Connecting-IP') || '';
  const ts = new FormData();
  ts.append('secret', env.TURNSTILE_SECRET); ts.append('response', String(b.ts || '')); if (ip) ts.append('remoteip', ip);
  const tv = await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify', {method: 'POST', body: ts})
    .then(r => r.json()).catch(() => ({}));
  if (!tv.success) return json({error: 'check'}, 400);

  const kv = env.REPORTS_KV;
  const key = 'irate:' + await sha(ip + '|' + new Date().toISOString().slice(0, 13));   // per visitor, per hour
  const used = Number(await kv.get(key)) || 0;
  if (used >= LIMITS.perHour) return json({error: 'rate'}, 429);
  await kv.put(key, String(used + 1), {expirationTtl: 3600});
  if ((await kv.list({prefix: 'idea:', limit: LIMITS.keep})).keys.length >= LIMITS.keep) return json({error: 'full'}, 503);

  const id = newId();
  await kv.put('idea:' + id, JSON.stringify({id, at: new Date().toISOString(), ...c.idea, status: 'New', note: '', by: ''}));
  if (c.email) await kv.put('ideamail:' + id, c.email, {expirationTtl: 2 * 365 * 24 * 3600});   // private: only staff see it, for 2 years
  return json({ok: true}, 201);
}

export const onRequest = () => json({error: 'method'}, 405, {Allow: 'POST'});

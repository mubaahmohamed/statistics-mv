// POST /api/report: an error report from the form on statistics.mv -> a GitHub issue, made here on the server.
// Text only (no files). Spam checks: Cloudflare Turnstile, a hidden trap field, a minimum time on the form, a size
// limit, at most 2 web links, same-site requests only and 5 reports an hour per visitor.
import {KINDS, LIMITS, PREFIX, json, gh, clean, links, issueBody, sha, seriesName} from '../_lib/reports.js';

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const ID = /^[A-Z]{3}\.\d{1,3}\.\d{3}$/;

export async function onRequestPost(ctx) {
  const {request, env} = ctx;
  if (!env.GITHUB_TOKEN || !env.TURNSTILE_SECRET || !env.REPORTS_KV)
    return json({error: 'unavailable'}, 503);
  const origin = request.headers.get('Origin');
  if (!origin || origin !== new URL(request.url).origin) return json({error: 'origin'}, 403);
  if (!(request.headers.get('Content-Type') || '').startsWith('application/json')) return json({error: 'type'}, 415);
  const raw = await request.text();
  if (raw.length > LIMITS.body) return json({error: 'too_long'}, 413);
  let b;
  try { b = JSON.parse(raw); } catch (e) { return json({error: 'bad_request'}, 400); }
  if (!b || typeof b !== 'object') return json({error: 'bad_request'}, 400);

  // bots: the trap field must be empty and a person takes more than a few seconds
  if (b.hp || !(Number(b.ms) >= LIMITS.minMs)) return json({error: 'spam'}, 400);

  const f = {series: String(b.series || ''), kind: String(b.kind || ''), period: clean(b.period, LIMITS.period),
    problem: clean(b.problem, LIMITS.problem), correct: clean(b.correct, LIMITS.correct)};
  const email = String(b.email || '').trim();
  if (!ID.test(f.series)) return json({error: 'series'}, 400);
  if (!KINDS.includes(f.kind)) return json({error: 'kind'}, 400);
  if (f.period == null || f.problem == null || f.correct == null || email.length > LIMITS.email) return json({error: 'too_long'}, 400);
  if (f.problem.length < LIMITS.minProblem) return json({error: 'problem'}, 400);
  if (email && !EMAIL.test(email)) return json({error: 'email'}, 400);
  if (links(f.period + ' ' + f.problem + ' ' + f.correct) > LIMITS.links) return json({error: 'links'}, 400);

  const ip = request.headers.get('CF-Connecting-IP') || '';
  const ts = new FormData();
  ts.append('secret', env.TURNSTILE_SECRET); ts.append('response', String(b.ts || '')); if (ip) ts.append('remoteip', ip);
  const tv = await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify', {method: 'POST', body: ts})
    .then(r => r.json()).catch(() => ({}));
  if (!tv.success) return json({error: 'check'}, 400);

  const key = 'rate:' + await sha(ip + '|' + new Date().toISOString().slice(0, 13));   // per visitor, per hour
  const used = Number(await env.REPORTS_KV.get(key)) || 0;
  if (used >= LIMITS.perHour) return json({error: 'rate'}, 429);
  await env.REPORTS_KV.put(key, String(used + 1), {expirationTtl: 3600});

  const name = await seriesName(ctx, f.series);
  if (!name) return json({error: 'series'}, 400);
  const r = await gh(env, '/issues', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({title: `${PREFIX}${f.series} ${name}`, body: issueBody(f, name), labels: ['pending']})});   // hidden until an Admin approves it
  if (!r.ok) return json({error: 'unavailable'}, 502);
  const n = (await r.json()).number;
  if (email) await env.REPORTS_KV.put(`contact:${n}`, email, {expirationTtl: 2 * 365 * 24 * 3600});   // private
  return json({n}, 201);
}

export const onRequest = () => json({error: 'method'}, 405, {Allow: 'POST'});

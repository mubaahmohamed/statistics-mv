// Shared code for the error-report API (Cloudflare Pages Functions in functions/api/).
// Reports are kept as GitHub issues titled "Data error: <ID> <name>" on the site's repository; visitors only ever
// see statistics.mv. Settings (Cloudflare Pages > Settings > Variables and secrets / Bindings):
//   GITHUB_TOKEN      secret: fine-grained token, this repository only, Issues read and write
//   TURNSTILE_SECRET  secret: the Cloudflare Turnstile widget's secret key
//   REPORTS_KV        KV namespace binding: rate limits, and reporters' emails (private, never put in the issue)
// Moderation: a new report gets the label "pending" and is NOT shown on the site. An Admin approves it in the admin
// portal (label "approved": it then shows on its series page) or rejects it (label "rejected", issue closed).
// The admin API (functions/api/admin/) sits behind Cloudflare Access; it needs:
//   ACCESS_TEAM_DOMAIN  e.g. statisticsmv.cloudflareaccess.com (Zero Trust > Settings > Custom pages: team domain)
//   ACCESS_AUD          the Application Audience (AUD) tag of the Access application that protects /admin* and /api/admin*
//   ADMIN_EMAILS        comma-separated: who may approve and reject (the Admin role)
//   STAFF_EMAILS        comma-separated, optional: who may only view the queue and change the status of approved reports
export const REPO = 'mubaahmohamed/statistics-mv';
export const PREFIX = 'Data error: ';
export const LIMITS = {period: 40, problem: 2000, correct: 500, email: 200, minProblem: 20, links: 2,
  perHour: 5, body: 8192, minMs: 3000};
// the types of error the form offers (the same list as KINDS in public/assets/report.js)
export const KINDS = ['Wrong value', 'Missing value', 'Wrong time period or date', 'Chart or visualisation problem',
  'Wrong unit or data type', 'Wrong series name, label or category', 'Wrong or missing source', 'Duplicate series or values', 'Other'];
const STAFF = new Set(['OWNER', 'MEMBER', 'COLLABORATOR']);

export const json = (data, status = 200, extra = {}) => new Response(JSON.stringify(data), {status,
  headers: {'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', ...extra}});

export function gh(env, path, init = {}) {
  return fetch(`https://api.github.com/repos/${REPO}${path}`, {...init, headers: {
    Accept: 'application/vnd.github+json', Authorization: `Bearer ${env.GITHUB_TOKEN}`,
    'User-Agent': 'statistics-mv-site', 'X-GitHub-Api-Version': '2022-11-28', ...(init.headers || {})}});
}

const labelsOf = i => (i.labels || []).map(l => (l.name || l || '').toLowerCase());
// 'approved' (shown on the site), 'rejected' (never shown) or 'pending' (waiting for an Admin; also reports made
// before moderation, which have neither label)
export function moderation(i) {
  const labels = labelsOf(i);
  return labels.includes('rejected') ? 'rejected' : labels.includes('approved') ? 'approved' : 'pending';
}
export const isApproved = i => moderation(i) === 'approved';
export const seriesOf = t => (String(t).match(/^([A-Z]{3}\.\d{1,3}\.\d{3})\b/) || [])[1] || '';

// one issue -> the public row (the same as report_row() in scripts/build_pages.py); no GitHub links
export function row(i) {
  const labels = labelsOf(i);
  let s;
  if (i.state === 'closed') s = i.state_reason === 'not_planned' || labels.includes('not an error') ? 'Not an error' : 'Fixed';
  else s = labels.includes('confirmed') ? 'Confirmed' : (labels.includes('under review') || i.comments || i.assignee ? 'Under review' : 'Open');
  const t = i.title.slice(PREFIX.length);
  return {n: i.number, t, id: seriesOf(t), s, c: i.created_at.slice(0, 10),
    d: i.updated_at.slice(0, 10), x: (i.closed_at || '').slice(0, 10)};
}
// the public text of a report: its type, period and what looks wrong (never the reporter's email)
export const publicBody = b => { const p = parseBody(b); return {kind: p.kind || '', period: p.period || '', problem: p.problem || ''}; };

// every report issue (open and closed), newest first
export async function allReports(env) {
  let all = [];
  for (let p = 1; p <= 10; p++) {
    const r = await gh(env, `/issues?state=all&per_page=100&page=${p}`);
    if (!r.ok) throw new Error('github ' + r.status);
    const got = await r.json();
    all = all.concat(got.filter(isReport));
    if (got.length < 100) break;
  }
  return all;
}

// ---- the admin API: Cloudflare Access ----
const list = v => String(v || '').split(',').map(x => x.trim().toLowerCase()).filter(Boolean);
const b64u = s => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(s.length / 4) * 4, '=')), c => c.charCodeAt(0));
let certs = null, certsAt = 0;
// the signed-in person, from the JWT Cloudflare Access adds to every request it lets through. The signature, audience,
// issuer and expiry are all checked here, so the API is safe even if Access were switched off by mistake.
// Returns {email, admin} or null.
export async function staff(request, env) {
  // running on your own computer (scripts/local.py): Access can't sign anyone in on localhost, so the gitignored
  // .dev.vars names a local Admin. Both are required: the variable, and a localhost address, which no request to the
  // live site can have (Cloudflare routes by hostname), so the live site always goes through the Access check below.
  if (env.LOCAL_ADMIN && ['localhost', '127.0.0.1'].includes(new URL(request.url).hostname))
    return {email: String(env.LOCAL_ADMIN).toLowerCase(), admin: true};
  if (!env.ACCESS_TEAM_DOMAIN || !env.ACCESS_AUD) return null;
  const jwt = request.headers.get('Cf-Access-Jwt-Assertion') || '';
  const [h, p, sig] = jwt.split('.');
  if (!h || !p || !sig) return null;
  let head, claims;
  try { head = JSON.parse(new TextDecoder().decode(b64u(h))); claims = JSON.parse(new TextDecoder().decode(b64u(p))); } catch (e) { return null; }
  if (head.alg !== 'RS256') return null;
  const team = 'https://' + env.ACCESS_TEAM_DOMAIN.replace(/^https?:\/\//, '').replace(/\/$/, '');
  if (!certs || Date.now() - certsAt > 3600e3) {
    const r = await fetch(team + '/cdn-cgi/access/certs');
    if (!r.ok) return null;
    certs = (await r.json()).keys || []; certsAt = Date.now();
  }
  const jwk = certs.find(k => k.kid === head.kid);
  if (!jwk) return null;
  const key = await crypto.subtle.importKey('jwk', jwk, {name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256'}, false, ['verify']);
  const ok = await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, b64u(sig), new TextEncoder().encode(h + '.' + p));
  const aud = [].concat(claims.aud || []);
  if (!ok || !aud.includes(env.ACCESS_AUD) || claims.iss !== team || !(claims.exp * 1000 > Date.now())) return null;
  const email = String(claims.email || '').toLowerCase();
  const admin = list(env.ADMIN_EMAILS).includes(email);
  if (!admin && !list(env.STAFF_EMAILS).includes(email)) return null;
  return {email, admin};
}
// the public API's cached answers, dropped when an Admin changes a report (in this data centre; others expire in 5 minutes)
export async function forget(request, n) {
  if (typeof caches === 'undefined') return;
  const u = p => new Request(new URL(p, request.url).toString());
  await Promise.all([caches.default.delete(u('/api/reports')), caches.default.delete(u(`/api/reports/${n}`))]);
}

// plain text only: no control characters, no markup, no @-mentions that would notify anyone on GitHub.
// Returns null when the text is longer than max.
export function clean(v, max) {
  const s = String(v == null ? '' : v).replace(/\r\n?/g, '\n').replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, '')
    .replace(/[<>]/g, '').replace(/@(?=\w)/g, '@​').replace(/`/g, "'").trim();
  return s.length > max ? null : s;
}
export const links = s => (s.match(/https?:\/\/|www\./gi) || []).length;

// the issue body: fixed headings, the reporter's text in plain-text blocks so nothing in it is rendered
export function issueBody(f, name) {
  const block = t => '```text\n' + (t || '(not given)') + '\n```';
  return `Series: ${name} (${f.series})\nPage: https://statistics.mv/series/${f.series}/\n\n` +
    `### Type of error\n${block(f.kind)}\n\n### Period(s) affected\n${block(f.period)}\n\n### What looks wrong\n${block(f.problem)}\n\n` +
    `### The correct figure, and where it comes from\n${block(f.correct)}\n\n_Sent with the form on statistics.mv._`;
}
// back from the body to its parts (reports made before the form have free text, shown as it is)
export function parseBody(b) {
  const text = String(b || '').replace(/\r\n?/g, '\n');
  const part = h => { const m = text.match(new RegExp('### ' + h + '[^\\n]*\\n```text\\n([\\s\\S]*?)\\n```')); return m ? m[1] : null; };
  const problem = part('What looks wrong');
  if (problem != null) return {kind: part('Type of error'), period: part('Period'), problem, correct: part('The correct figure')};
  return {problem: text.replace(/[<>]/g, '').trim()};
}

export async function sha(s) {
  const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s));
  return [...new Uint8Array(d)].map(b => b.toString(16).padStart(2, '0')).join('').slice(0, 32);
}

// series ID -> name, from the site's own search index (so a report can only name a real series, with its real name)
export async function seriesName(ctx, id) {
  const r = await ctx.env.ASSETS.fetch(new URL('/search.json', ctx.request.url));
  if (!r.ok) return null;
  const hit = (await r.json()).find(x => x.i === id);
  return hit ? hit.n : null;
}
export const isStaff = c => STAFF.has(c.author_association);
// an error report: an issue with the report title, opened by the form (which posts as the site's own account) or
// by the site's team. The repository is public, so anyone on GitHub can open an issue: those are not listed
export const isReport = i => !i.pull_request && String(i.title || '').startsWith(PREFIX) && isStaff(i);

// Shared code for the error-report API (Cloudflare Pages Functions in functions/api/).
// Reports are kept as GitHub issues titled "Data error: <ID> <name>" on the site's repository; visitors only ever
// see statistics.mv. Settings (Cloudflare Pages > Settings > Variables and secrets / Bindings):
//   GITHUB_TOKEN      secret: fine-grained token, this repository only, Issues read and write
//   TURNSTILE_SECRET  secret: the Cloudflare Turnstile widget's secret key
//   REPORTS_KV        KV namespace binding: rate limits, and reporters' emails (private, never put in the issue)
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

// one issue -> the public row (the same as report_row() in scripts/build_pages.py); no GitHub links
export function row(i) {
  const labels = (i.labels || []).map(l => (l.name || '').toLowerCase());
  let s;
  if (i.state === 'closed') s = i.state_reason === 'not_planned' || labels.includes('not an error') ? 'Not an error' : 'Fixed';
  else s = labels.includes('confirmed') ? 'Confirmed' : (i.comments || i.assignee ? 'Under review' : 'Open');
  return {n: i.number, t: i.title.slice(PREFIX.length), s, c: i.created_at.slice(0, 10),
    d: i.updated_at.slice(0, 10), x: (i.closed_at || '').slice(0, 10)};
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

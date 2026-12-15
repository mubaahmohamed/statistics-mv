// Feature ideas from visitors ("Suggest a feature", public/assets/suggest.js): the checks and the storage, shared by
// functions/api/suggest.js (the public form) and functions/api/admin/ideas.js (the admin portal's "Feature ideas").
// Kept in the REPORTS_KV namespace, never published:
//   idea:<id>       {id, at, kind, title, details, page, status, note, by}   (id sorts by time: newest is largest)
//   ideamail:<id>   the visitor's email, if they gave one: only staff see it, to reply
//   irate:<hash>    ideas sent from one connection this hour
import {clean, links} from './reports.js';

export const KINDS = ['New data or series', 'A new tool or feature', 'Make something easier', 'Other'];
export const STATUSES = ['New', 'Planned', 'Done', 'Not now'];
export const LIMITS = {title: 90, minTitle: 5, details: 1500, minDetails: 20, email: 200, page: 200, note: 300,
  body: 6000, minMs: 3000, perHour: 5, links: 2, keep: 500};
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

// the form's fields, checked: {idea, email} or {error}
export function cleanIdea(b) {
  const kind = String(b.kind || ''), title = clean(b.title, LIMITS.title), details = clean(b.details, LIMITS.details);
  const email = String(b.email || '').trim(), page = String(b.page || '').slice(0, LIMITS.page);
  if (!KINDS.includes(kind)) return {error: 'kind'};
  if (title == null || details == null || email.length > LIMITS.email) return {error: 'too_long'};
  if (title.replace(/\n/g, ' ').trim().length < LIMITS.minTitle) return {error: 'title'};
  if (details.length < LIMITS.minDetails) return {error: 'details'};
  if (email && !EMAIL.test(email)) return {error: 'email'};
  if (links(title + ' ' + details) > LIMITS.links) return {error: 'links'};
  return {idea: {kind, title: title.replace(/\n/g, ' ').trim(), details, page: /^\/[\w\-./#]*$/.test(page) ? page : ''}, email};
}

export const newId = (now = Date.now()) => now.toString(36).padStart(9, '0') + Math.random().toString(36).slice(2, 6).padEnd(4, '0');
export const validId = id => /^[0-9a-z]{13}$/.test(String(id || ''));

// every idea, newest first, each with the visitor's email (for the admin portal only)
export async function allIdeas(env) {
  const kv = env.REPORTS_KV, keys = [];
  let cursor;
  do {
    const page = await kv.list({prefix: 'idea:', cursor});
    keys.push(...page.keys.map(k => k.name));
    cursor = page.list_complete ? null : page.cursor;
  } while (cursor);
  const ideas = (await Promise.all(keys.map(k => kv.get(k, 'json')))).filter(Boolean);
  const mails = await Promise.all(ideas.map(i => kv.get('ideamail:' + i.id)));
  return ideas.map((i, n) => ({...i, email: mails[n] || ''})).sort((a, b) => (a.id < b.id ? 1 : -1));
}

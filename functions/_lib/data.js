// Shared code for the admin portal's Data imports (functions/api/admin/data/). Every change to the data goes through
// the repository, exactly like the existing pipeline: a file is saved into public/data/manual/inbox/ on main, the
// "Import data" workflow checks it (scripts/import_data.py; nothing is saved if any row is wrong), saves the figures,
// gives new series their IDs and records the revision history, and the push rebuilds the database, the data warehouse
// and the site. API sources (public/data/manual/sources.json) are read by the "Sync API sources" workflow.
// Settings (Cloudflare Pages > Settings > Variables and secrets), besides the Access ones in reports.js:
//   GITHUB_DATA_TOKEN  secret: fine-grained token, this repository only, Contents: read and write, Actions: read and write
//   CF_API_TOKEN, CF_ACCOUNT_ID, CF_PAGES_PROJECT   optional: to show when the rebuilt site went live
import {REPO} from './reports.js';

export const DIR = 'public/data/manual';
export const MAX_BYTES = 15 * 1024 * 1024;
export const EXT = ['csv', 'tsv', 'txt', 'xlsx', 'xlsm', 'json', 'db', 'sqlite', 'sqlite3', 'parquet'];
export const WORKFLOWS = {import: 'import-data.yml', api: 'sync-api-sources.yml', mma: 'sync-mma.yml', yearbook: 'sync-yearbook.yml'};

export function ghd(env, path, init = {}) {
  return fetch(`https://api.github.com/repos/${REPO}${path}`, {...init, headers: {
    Accept: 'application/vnd.github+json', Authorization: `Bearer ${env.GITHUB_DATA_TOKEN}`,
    'User-Agent': 'statistics-mv-admin', 'X-GitHub-Api-Version': '2022-11-28', ...(init.headers || {})}});
}
export async function raw(env, path) {                     // a file's text, or null if it is not there
  const r = await ghd(env, `/contents/${path}?ref=main`, {headers: {Accept: 'application/vnd.github.raw'}});
  return r.ok ? r.text() : null;
}
export async function list(env, path) {
  const r = await ghd(env, `/contents/${path}?ref=main`);
  return r.ok ? (await r.json()).filter(x => x.type === 'file') : [];
}
const b64 = bytes => { let s = ''; for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000)); return btoa(s); };
export async function put(env, path, bytes, message) {      // create or replace a file on main -> the commit
  const old = await ghd(env, `/contents/${path}?ref=main`);
  const sha = old.ok ? (await old.json()).sha : undefined;
  const r = await ghd(env, `/contents/${path}`, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({message, branch: 'main', content: b64(bytes), sha,
      committer: {name: 'statistics-mv admin', email: 'actions@users.noreply.github.com'}})});
  if (!r.ok) throw new Error('github ' + r.status);
  return (await r.json()).commit.sha;
}

// a safe file name for the inbox: <yyyymmdd-hhmmss>-<name>.<ext>, letters, digits, dot, dash and underscore only
export function inboxName(name, now = new Date()) {
  const m = String(name || '').trim().match(/^(.*?)\.([A-Za-z0-9]+)$/);
  if (!m || !EXT.includes(m[2].toLowerCase())) return null;
  const base = m[1].normalize('NFKD').replace(/[^\w.-]+/g, '-').replace(/^[-.]+|[-.]+$/g, '').slice(0, 60) || 'data';
  return `${now.toISOString().slice(0, 19).replace(/[-:]/g, '').replace('T', '-')}-${base}.${m[2].toLowerCase()}`;
}

// CSV: parse (quotes, commas, new lines in quotes) and write
export function parseCsv(text) {
  const rows = []; let row = [], cell = '', q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"' && text[i + 1] === '"') { cell += '"'; i++; } else if (c === '"') q = false; else cell += c; }
    else if (c === '"') q = true;
    else if (c === ',') { row.push(cell); cell = ''; }
    else if (c === '\n' || c === '\r') { if (c === '\r' && text[i + 1] === '\n') i++; row.push(cell); rows.push(row); row = []; cell = ''; }
    else cell += c;
  }
  if (cell !== '' || row.length) { row.push(cell); rows.push(row); }
  return rows.filter(r => r.some(x => x !== ''));
}
export const toCsv = rows => rows.map(r => r.map(v => { const s = v == null ? '' : String(v); return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; }).join(',')).join('\n') + '\n';

// imports.csv -> per file: {rows, imported (date), actions {add: n, ...}, series (count)}
export function importLog(text) {
  const rows = parseCsv(text || ''), out = {};
  if (!rows.length) return out;
  const h = rows[0], ix = k => h.indexOf(k);
  for (const r of rows.slice(1)) {
    const f = r[ix('file')], o = out[f] || (out[f] = {rows: 0, imported: r[ix('imported')], actions: {}, series: new Set()});
    o.rows++; o.actions[r[ix('action')]] = (o.actions[r[ix('action')]] || 0) + 1; o.series.add(r[ix('series')]);
    if (r[ix('imported')] > o.imported) o.imported = r[ix('imported')];
  }
  for (const f in out) out[f].series = out[f].series.size;
  return out;
}

// the rows that take an imported file back, from imports.csv (before and after of every row it changed):
//   hand-entered series (man-): add -> delete, correct -> correct to the old figure, delete -> add the old figure back
//   source series: add, correct and delete -> revert (the source's own figure shows again)
// A revert can't be taken back automatically (the old correction isn't logged); those rows are listed in `skipped`.
export function undoRows(text, file) {
  const rows = parseCsv(text || ''), h = rows[0] || [], ix = k => h.indexOf(k);
  const out = [], skipped = [], seen = new Set(), note = `Undo of the import ${file}`;
  for (const r of rows.slice(1).filter(r => r[ix('file')] === file)) {   // the first row of a figure has its state before
    const a = r[ix('action')], code = r[ix('series')], p = r[ix('period')], before = r[ix('before')], k = code + '|' + p;
    if (seen.has(k)) continue;
    seen.add(k);
    if (a === 'revert') { skipped.push(`${code} ${p}`); continue; }
    if (code.startsWith('man-')) {
      if (a === 'add' && before === '') out.push(['delete', code, p, '', note]);
      else if (a === 'delete') out.push(['add', code, p, before, note]);
      else out.push(['correct', code, p, before, note]);
    } else out.push(['revert', code, p, '', note]);
  }
  return {rows: [['action', 'series', 'period', 'value', 'note'], ...out], skipped};
}

// an API source's answer -> records (the same rules as records() in scripts/api_sources.py)
export function records(src, body) {
  if ((src.format || 'json') === 'csv') {
    const rows = parseCsv(body.replace(/^﻿/, ''));
    if (!rows.length) return [];
    const h = rows[0].map(x => x.trim());
    return rows.slice(1).map(r => Object.fromEntries(h.map((k, i) => [k, r[i]])));
  }
  let doc;
  try { doc = JSON.parse(body); } catch (e) { throw new Error('the answer is not JSON'); }
  for (const part of String(src.records || '').split('.').filter(Boolean))
    doc = Array.isArray(doc) && /^\d+$/.test(part) ? doc[+part] : doc && typeof doc === 'object' && !Array.isArray(doc) ? doc[part] : undefined;
  if (!Array.isArray(doc)) throw new Error(`no list of records at ${src.records ? `"${src.records}"` : 'the top level'}`);
  return doc.filter(r => r && typeof r === 'object' && !Array.isArray(r));
}
export const field = (rec, name) => String(name).split('.').reduce((v, k) => v && typeof v === 'object' ? v[k] : undefined, rec);

// a source as the portal sends it -> the stored source, or an error message (a string)
const SID = /^[a-z0-9][a-z0-9-]{0,40}$/, CODE = /^((mma|mbs|man)-[\w.-]+|SRC\.[A-Z]+\.\d+)$/;
export function cleanSource(s) {
  if (!s || typeof s !== 'object') return 'bad source';
  const str = (v, n) => String(v == null ? '' : v).trim().slice(0, n);
  const o = {id: str(s.id, 41), name: str(s.name, 120), enabled: s.enabled !== false, url: str(s.url, 500),
    format: s.format === 'csv' ? 'csv' : 'json', records: str(s.records, 120), period: str(s.period, 80), value: str(s.value, 80)};
  if (!SID.test(o.id)) return 'the id: lower-case letters, digits and dashes';
  if (!o.name) return 'a name is needed';
  let u; try { u = new URL(o.url); } catch (e) { return 'the address is not a web address'; }
  if (u.protocol !== 'https:') return 'the address must start with https://';
  if (!o.period || !o.value) return 'say which fields hold the period and the value';
  if (s.series) { o.series = str(s.series, 60); if (!CODE.test(o.series)) return 'the series: a source line such as mma-104 or SRC.MBS.00012'; }
  else {
    const n = s.new || {};
    o.new = Object.fromEntries(['theme', 'table', 'name', 'unit', 'frequency', 'source', 'place'].map(k => [k, str(n[k], 160)]));
    if (!o.new.theme || !o.new.name || !o.new.unit || !o.new.source || !/^[AQMD]$/.test(o.new.frequency)) return 'a new series needs theme, name, unit, frequency and source';
  }
  if (s.header) {
    o.header = str(s.header, 60); o.secret = str(s.secret, 60).toUpperCase();
    if (!/^[A-Za-z0-9-]+$/.test(o.header) || !/^API_SOURCE_[A-Z0-9_]+$/.test(o.secret)) return 'the key: a header name, and the name of a GitHub secret starting with API_SOURCE_ (A–Z, 0–9, _)';
  }
  return o;
}

// a response's text, reading at most max bytes (stops and cancels the download past that); null when it is larger
export async function readCapped(r, max) {
  if (!r.body) return '';
  const reader = r.body.getReader(), parts = [];
  let n = 0;
  for (;;) {
    const {done, value} = await reader.read();
    if (done) break;
    n += value.length;
    if (n > max) { await reader.cancel().catch(() => {}); return null; }
    parts.push(value);
  }
  const all = new Uint8Array(n);
  let at = 0;
  for (const p of parts) { all.set(p, at); at += p.length; }
  return new TextDecoder().decode(all);
}

export const runOf = r => ({id: r.id, status: r.status, conclusion: r.conclusion, at: r.created_at, done: r.updated_at,
  url: r.html_url, event: r.event, sha: r.head_sha, title: r.display_title});

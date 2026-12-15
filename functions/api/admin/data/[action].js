// POST /api/admin/data/<action>, from the admin portal's Data imports. Behind Cloudflare Access (staff() in
// functions/_lib/reports.js); same-site requests only. Body (JSON):
//   upload    {name, data (base64)}   save a file into the inbox: the "Import data" workflow checks and imports it
//   undo      {file}                  Admins: save the rows that take an imported file back (from imports.csv)
//   run       {workflow, source?}     start a data workflow now: import, api, mma or yearbook
//   workflow  {workflow, enabled}     Admins: pause or resume a scheduled workflow (api, mma, yearbook)
//   sources   {sources: [...]}        Admins: save the API sources (public/data/manual/sources.json)
//   test      {source}                read an API source once and show the first records as they would be imported
import {json, staff} from '../../../_lib/reports.js';
import {DIR, MAX_BYTES, WORKFLOWS, ghd, raw, put, inboxName, undoRows, toCsv, records, field, cleanSource, readCapped} from '../../../_lib/data.js';

const enc = s => new TextEncoder().encode(s);
const TEST_BYTES = 2 * 1024 * 1024;

export async function onRequestPost(ctx) {
  const {request, env, params} = ctx;
  const who = await staff(request, env);
  if (!who) return json({error: 'forbidden'}, 403);
  if (request.headers.get('Origin') !== new URL(request.url).origin) return json({error: 'origin'}, 403);
  if (!env.GITHUB_DATA_TOKEN) return json({error: 'unavailable'}, 503);
  let b;
  try { b = await request.json(); } catch (e) { return json({error: 'bad_request'}, 400); }
  const adminOnly = ['undo', 'workflow', 'sources'];
  if (adminOnly.includes(params.action) && !who.admin) return json({error: 'admin_only'}, 403);
  try {
    switch (params.action) {
      case 'upload': {
        const name = inboxName(b.name);
        if (!name) return json({error: 'type'}, 400);
        let bytes;
        try { bytes = Uint8Array.from(atob(String(b.data || '')), c => c.charCodeAt(0)); } catch (e) { return json({error: 'bad_request'}, 400); }
        if (!bytes.length) return json({error: 'empty'}, 400);
        if (bytes.length > MAX_BYTES) return json({error: 'too_big'}, 413);
        const sha = await put(env, `${DIR}/inbox/${name}`, bytes, `Data import uploaded in the admin portal: ${name}`);
        if (env.REPORTS_KV) await env.REPORTS_KV.put(`import:${name}`, JSON.stringify({by: who.email, at: new Date().toISOString(),
          sha, size: bytes.length, kind: b.kind === 'manual' ? 'manual' : 'upload'}), {expirationTtl: 3 * 365 * 24 * 3600});
        return json({name, sha}, 201);
      }
      case 'undo': {
        const file = String(b.file || '');
        if (!/^[\w.-]{1,120}$/.test(file)) return json({error: 'bad_request'}, 400);
        const log = await raw(env, `${DIR}/imports.csv`);
        const {rows, skipped} = undoRows(log, file);
        if (rows.length < 2) return json({error: 'nothing', skipped}, 404);
        const name = inboxName(`undo-${file.replace(/\.[^.]+$/, '')}.csv`);
        const sha = await put(env, `${DIR}/inbox/${name}`, enc(toCsv(rows)), `Undo of the data import ${file}`);
        if (env.REPORTS_KV) await env.REPORTS_KV.put(`import:${name}`, JSON.stringify({by: who.email, at: new Date().toISOString(), sha, kind: 'undo', of: file}));
        return json({name, rows: rows.length - 1, skipped}, 201);
      }
      case 'run': {
        const file = WORKFLOWS[b.workflow];
        if (!file) return json({error: 'workflow'}, 400);
        const inputs = b.workflow === 'api' && b.source ? {source: String(b.source).slice(0, 41)} : undefined;
        const r = await ghd(env, `/actions/workflows/${file}/dispatches`, {method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({ref: 'main', ...(inputs ? {inputs} : {})})});
        return r.ok ? json({started: true}) : json({error: 'unavailable'}, 502);
      }
      case 'workflow': {
        const file = WORKFLOWS[b.workflow];
        if (!file || b.workflow === 'import') return json({error: 'workflow'}, 400);
        const r = await ghd(env, `/actions/workflows/${file}/${b.enabled ? 'enable' : 'disable'}`, {method: 'PUT'});
        return r.ok ? json({enabled: !!b.enabled}) : json({error: 'unavailable'}, 502);
      }
      case 'sources': {
        if (!Array.isArray(b.sources) || b.sources.length > 100) return json({error: 'bad_request'}, 400);
        const clean = b.sources.map(cleanSource), bad = clean.findIndex(x => typeof x === 'string');
        if (bad >= 0) return json({error: 'source', message: `Source ${bad + 1}: ${clean[bad]}`}, 400);
        if (new Set(clean.map(x => x.id)).size !== clean.length) return json({error: 'source', message: 'Two sources have the same id'}, 400);
        const old = JSON.parse((await raw(env, `${DIR}/sources.json`)) || '{}');
        await put(env, `${DIR}/sources.json`, enc(JSON.stringify({about: old.about || 'API sources connected in the admin portal.', sources: clean}, null, 1) + '\n'),
          'API sources changed in the admin portal');
        return json({sources: clean});
      }
      case 'test': {
        const src = cleanSource({id: 'test', name: 'test', ...(b.source || {})});
        if (typeof src === 'string') return json({error: 'source', message: src}, 400);
        if (src.header) return json({error: 'source', message: 'A source with a key can only be tested by running it (the key is a GitHub secret).'}, 400);
        const ctl = new AbortController(), t = setTimeout(() => ctl.abort(), 10000);
        const r = await fetch(src.url, {signal: ctl.signal, headers: {Accept: 'application/json, text/csv, */*', 'User-Agent': 'statistics-mv-importer'}})
          .catch(e => ({ok: false, status: 0}));
        clearTimeout(t);
        if (!r.ok) return json({error: 'source', message: `The address answered ${r.status || 'nothing (timed out or refused)'}`}, 400);
        const body = await readCapped(r, TEST_BYTES);
        if (body == null) return json({error: 'source', message: 'The answer is larger than 2 MB: test it by running it.'}, 400);
        let recs;
        try { recs = records(src, body); } catch (e) { return json({error: 'source', message: e.message}, 400); }
        return json({records: recs.length, fields: Object.keys(recs[0] || {}).slice(0, 30),
          sample: recs.slice(0, 8).map(x => ({period: field(x, src.period), value: field(x, src.value)}))});
      }
      default: return json({error: 'action'}, 404);
    }
  } catch (e) {
    return json({error: 'unavailable'}, 502);
  }
}

export const onRequest = () => json({error: 'method'}, 405, {Allow: 'POST'});

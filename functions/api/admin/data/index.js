// GET /api/admin/data: everything the admin portal's Data imports shows. Files waiting in the inbox (and their error
// lists), files imported, what each import changed (imports.csv), the API sources, the recent runs of the data
// workflows and whether each is paused, and (if set up) the latest deployment of the site. Behind Cloudflare Access.
import {json, staff} from '../../../_lib/reports.js';
import {DIR, WORKFLOWS, ghd, raw, list, importLog, runOf} from '../../../_lib/data.js';

export async function onRequestGet(ctx) {
  const {request, env} = ctx;
  const who = await staff(request, env);
  if (!who) return json({error: 'forbidden'}, 403);
  if (!env.GITHUB_DATA_TOKEN) return json({error: 'unavailable'}, 503);
  const [inbox, imported, log, sources] = await Promise.all([list(env, `${DIR}/inbox`), list(env, `${DIR}/imported`),
    raw(env, `${DIR}/imports.csv`), raw(env, `${DIR}/sources.json`)]);
  const errs = Object.fromEntries(await Promise.all(inbox.filter(f => f.name.endsWith('.errors.txt'))
    .map(async f => [f.name.slice(0, -'.errors.txt'.length), (await raw(env, f.path)) || ''])));
  const runs = {}, workflows = {};
  await Promise.all(Object.entries(WORKFLOWS).map(async ([k, file]) => {
    const [r, w] = await Promise.all([ghd(env, `/actions/workflows/${file}/runs?per_page=10`), ghd(env, `/actions/workflows/${file}`)]);
    runs[k] = r.ok ? (await r.json()).workflow_runs.map(runOf) : [];
    workflows[k] = w.ok ? (await w.json()).state : 'unknown';
  }));
  const meta = {};
  if (env.REPORTS_KV) for (const f of inbox.concat(imported)) {
    const name = f.name.replace(/^\d{4}-\d{2}-\d{2}-/, '');
    const m = await env.REPORTS_KV.get(`import:${name}`);
    if (m) try { meta[name] = JSON.parse(m); } catch (e) {}
  }
  let deploy = null;
  if (env.CF_API_TOKEN && env.CF_ACCOUNT_ID && env.CF_PAGES_PROJECT) {
    const r = await fetch(`https://api.cloudflare.com/client/v4/accounts/${env.CF_ACCOUNT_ID}/pages/projects/${env.CF_PAGES_PROJECT}/deployments?per_page=1`,
      {headers: {Authorization: `Bearer ${env.CF_API_TOKEN}`}}).catch(() => null);
    const d = r && r.ok ? (await r.json()).result[0] : null;
    if (d) deploy = {at: d.created_on, status: d.latest_stage && d.latest_stage.status, stage: d.latest_stage && d.latest_stage.name,
      sha: d.deployment_trigger && d.deployment_trigger.metadata && d.deployment_trigger.metadata.commit_hash};
  }
  let src = [];
  try { src = JSON.parse(sources || '{}').sources || []; } catch (e) {}
  return json({me: who, live: true,
    inbox: inbox.filter(f => !f.name.endsWith('.errors.txt') && f.name !== 'README.md').map(f => ({name: f.name, size: f.size, error: errs[f.name] || ''})),
    imported: imported.map(f => ({name: f.name, file: f.name.replace(/^\d{4}-\d{2}-\d{2}-/, ''), date: f.name.slice(0, 10)})).reverse().slice(0, 200),
    log: importLog(log), sources: src, runs, workflows, meta, deploy});
}

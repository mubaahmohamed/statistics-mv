// The admin portal's "Feature ideas" (admin.js calls window.smvIdeasArea): ideas sent with the "Suggest a feature"
// form (suggest.js). On the live site it reads and writes /api/admin/ideas (functions/api/admin/ideas.js, behind
// Cloudflare Access; staff can read, only Admins change anything); anywhere else (the prototype) it uses the ideas
// kept in this browser ('ideasDemo', shared with suggest.js).
(() => {
  window.smvIdeasArea = function (ctx) {
    const {esc, flash, log, render, dialog, fld} = ctx;
    const base = window.SMV_BASE != null ? window.SMV_BASE : '/';
    const API = base + 'api/admin/ideas', STATUSES = ['New', 'Planned', 'Done', 'Not now'];
    const store = () => (window.smvIdeas || {}).demo;
    let D = null, view = 'New', busy = false;
    const can = () => D && D.live ? !!(D.me && D.me.admin) : ctx.level() === 2;
    const when = d => new Date(d).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Indian/Maldives'});
    const site = () => (!window.PROTO && (document.getElementById('admin') || {dataset: {}}).dataset.site) || '';

    async function load() {
      try {
        const r = await fetch(API, {credentials: 'same-origin', headers: {Accept: 'application/json'}});
        const d = r.ok && (r.headers.get('Content-Type') || '').includes('json') ? await r.json() : null;
        if (d && Array.isArray(d.ideas)) D = {live: true, me: d.me, ideas: d.ideas};
      } catch (e) {}
      if (!D) D = {live: false, ideas: store() ? store().all() : []};
      render();
    }
    const reload = () => { if (D && !D.live && store()) D.ideas = store().all(); };
    async function post(body, demoChange) {
      if (!D.live) { demoChange(); store().save(D.ideas); render(); return true; }
      busy = true; render();
      try {
        const r = await fetch(API, {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json', Accept: 'application/json'}, body: JSON.stringify(body)});
        const d = await r.json().catch(() => ({}));
        if (!r.ok) { flash(d.error === 'admin_only' ? 'Only Admins can change ideas.' : `The server said no (${r.status}). Nothing was changed.`); return false; }
        D = {live: true, me: d.me, ideas: d.ideas};
        return true;
      } catch (e) { flash('Could not reach the server. Nothing was changed.'); return false; }
      finally { busy = false; render(); }
    }

    // for the Overview and the menu: how many in each status, and the newest ideas
    function counts() {
      if (!D) return null; reload();
      const by = Object.fromEntries(STATUSES.map(s => [s, D.ideas.filter(i => i.status === s).length]));
      return {new: by.New, all: D.ideas.length, by, latest: D.ideas.slice(0, 3)};
    }
    // the Overview's "Feature ideas" card
    function card() {
      const c = counts(); if (!c) return '';
      const max = Math.max(1, ...Object.values(c.by));
      return `<div class="acard ideacard"><div class="ahead"><h3>Feature ideas</h3><button type="button" class="alink" data-tab="Feature ideas">Open all ${c.all} →</button></div>
${STATUSES.map(s => `<div class="ahb"><span>${s}</span><i><em class="ib-${s.toLowerCase().replace(/ /g, '-')}" style="width:${c.by[s] / max * 100}%"></em></i><b>${c.by[s]}</b></div>`).join('')}
${c.latest.length ? `<h4 class="asub2">Newest</h4><ul class="ilatest">${c.latest.map(i => `<li><span class="es es-${i.status.toLowerCase().replace(/ /g, '-')}">${esc(i.status)}</span> <b>${esc(i.title)}</b> <small class="u">${when(i.at)}</small></li>`).join('')}</ul>` : '<p class="aempty">No ideas yet. They come from the Suggest a feature form.</p>'}</div>`;
    }

    function viewHtml() {
      if (!D) { load(); return '<p class="cnt">Loading…</p>'; }
      reload();
      const ed = can() && !busy, n = {All: D.ideas.length};
      STATUSES.forEach(s => n[s] = D.ideas.filter(i => i.status === s).length);
      const shown = D.ideas.filter(i => view === 'All' || i.status === view);
      const tabs = `<div class="seg eseg" role="group" aria-label="Ideas">${['New', 'Planned', 'Done', 'Not now', 'All'].map(k => `<button type="button" data-a="id:view" data-v="${k}" aria-pressed="${k === view}">${k} <b>${n[k]}</b></button>`).join('')}</div>`;
      const card = i => `<article class="ecard icard"><header><h3>${esc(i.title)}</h3><span class="es es-${i.status.toLowerCase().replace(/ /g, '-')}">${esc(i.status)}</span></header>
<p class="ikind u">${esc(i.kind)} · ${when(i.at)}${i.page ? ` · sent from <a href="${esc(site() + i.page)}" target="_blank" rel="noopener">${esc(i.page)}</a>` : ''}</p>
<p class="idet">${esc(i.details)}</p>
<dl class="edl"><dt>From</dt><dd>${i.email ? `<a href="mailto:${esc(i.email)}">${esc(i.email)}</a> <small class="u">(private, never shown)</small>` : '<span class="u">No email given</span>'}</dd>
${i.note ? `<dt>Team note</dt><dd>${esc(i.note)}${i.by ? ` <small class="u">· ${esc(i.by)}</small>` : ''}</dd>` : ''}</dl>
<div class="eact">${ed ? `<label class="istat">Status <select data-a="id:status" data-id="${esc(i.id)}" aria-label="Status of ${esc(i.title)}">${STATUSES.map(s => `<option${s === i.status ? ' selected' : ''}>${s}</option>`).join('')}</select></label>
<button type="button" data-a="id:note" data-id="${esc(i.id)}">${i.note ? 'Edit note' : 'Add note'}</button><button type="button" class="adanger" data-a="id:del" data-id="${esc(i.id)}">Delete</button>` : '<span class="u asmall">Only Admins can change ideas.</span>'}</div></article>`;
      return `<div class="ahead"><h2>Feature ideas</h2></div>
<p class="lede2 asmall">${D.live ? 'Ideas sent with the <b>Suggest a feature</b> form on statistics.mv.' : '<b>Prototype:</b> sample ideas, plus any you send with the Suggest a feature form in this browser.'}
Ideas are <b>never shown on the site</b>. Set a status to keep track: New, Planned, Done or Not now. Emails are private: use them only to reply.</p>
${tabs}
${shown.length ? `<div class="equeue">${shown.map(card).join('')}</div>` : `<p class="aempty">${view === 'New' ? 'No new ideas. New ones from the form appear here first.' : 'No ideas here.'}</p>`}`;
    }

    function act(a, el) {
      const i = D && D.ideas.find(x => x.id === el.dataset.id);
      if (a === 'view') { view = el.dataset.v; render(); return; }
      if (!can()) { flash('Only Admins can change ideas.'); render(); return; }
      if (!i) return;
      if (a === 'status') {
        const s = el.value;
        post({op: 'status', id: i.id, status: s}, () => { i.status = s; i.by = 'you'; })
          .then(ok => { if (ok) { log(`Set the idea “${i.title}” to ${s}`); flash(`Marked as ${s}.`); } });
      } else if (a === 'note') {
        dialog('Team note', `<p class="asmall u">${esc(i.title)}</p>` + fld('Note (only staff see it)', `<textarea name="note" rows="3" maxlength="300">${esc(i.note || '')}</textarea>`), f => {
          const note = f.note.trim();
          post({op: 'status', id: i.id, status: i.status, note}, () => { i.note = note; i.by = 'you'; })
            .then(ok => { if (ok) flash('Note saved.'); });
        }, 'Save note');
      } else if (a === 'del') {
        if (!confirm(`Delete the idea “${i.title}”? This cannot be undone.`)) return;
        post({op: 'delete', id: i.id}, () => { D.ideas = D.ideas.filter(x => x !== i); })
          .then(ok => { if (ok) { log(`Deleted the idea “${i.title}”`); flash('Idea deleted.'); } });
      }
    }

    return {load, view: viewHtml, act, counts, card, reset() { if (store()) store().reset(); if (D && !D.live) D.ideas = store().all(); }};
  };
})();

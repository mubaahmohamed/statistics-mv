// The admin portal's "Home ads & social links" (admin.js calls window.smvPromoArea): the square sponsored cards in the
// home page's carousel (up to three live at a time, in the order set here) and the footer's Facebook, X and Instagram
// links. On the live site it reads and writes /api/admin/promo (functions/api/admin/promo.js, behind Cloudflare
// Access; only Admins change anything); anywhere else (the prototype) it edits the sample kept in this browser
// ('promoDemo'), which the prototype's home page shows (promo.js).
(() => {
  window.smvPromoArea = function (ctx) {
    const {esc, flash, log, render, dialog, fld} = ctx;
    const P = new Proxy({}, {get: (o, k) => (window.smvPromo || {})[k]});    // promo.js: the sample and its storage key
    const base = window.SMV_BASE != null ? window.SMV_BASE : '/';
    const API = base + 'api/admin/promo', MAXB = 1024 * 1024, SIDE = 1080;
    const NAMES = {facebook: ['Facebook', 'https://www.facebook.com/…'], x: ['X', 'https://x.com/…'], instagram: ['Instagram', 'https://www.instagram.com/…'], linkedin: ['LinkedIn', 'https://www.linkedin.com/company/…']};
    // each box takes an address on its own site only (the same lists as SOCIAL in functions/_lib/promo.js)
    const HOSTS = {facebook: /^(www\.|m\.)?(facebook\.com|fb\.com)$/, x: /^(www\.)?(x\.com|twitter\.com)$/, instagram: /^(www\.)?instagram\.com$/, linkedin: /^(www\.)?linkedin\.com$/};
    const okSocial = (k, v) => { try { const u = new URL(v); return u.protocol === 'https:' && HOSTS[k].test(u.hostname.toLowerCase()) && u.pathname.length > 1; } catch (e) { return false; } };
    let D = null, busy = false, pending = null;
    const day = () => P.day ? P.day() : new Date().toISOString().slice(0, 10);
    const when = d => d ? new Date(d + 'T00:00:00Z').toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'}).replace(/ /g, ' ') : 'no end';
    const can = () => D && D.live ? !!(D.me && D.me.admin) : ctx.level() === 2;
    const isLive = a => !a.paused && !!a.src && a.start <= day() && (!a.end || day() <= a.end);
    const max = () => (D && D.max) || 3;

    function shape(d) {                        // the live answer -> the shape the view uses (src: the picture's address)
      return {live: true, me: d.me, max: d.max, social: d.social,
        ads: d.ads.map(a => ({...a, src: a.img ? `${base}api/promo/img/${a.id}?v=${a.img}` : ''}))};
    }
    async function load() {
      try {
        const r = await fetch(API, {credentials: 'same-origin', headers: {Accept: 'application/json'}});
        const d = r.ok && (r.headers.get('Content-Type') || '').includes('json') ? await r.json() : null;
        if (d && Array.isArray(d.ads)) D = shape(d);
      } catch (e) {}
      if (!D) D = {live: false, ...(P.demo ? P.demo() : {social: {}, ads: []})};
      render();
    }
    const saveDemo = () => { try { localStorage.setItem(P.KEY, JSON.stringify({v: 1, social: D.social, ads: D.ads})); } catch (e) { flash('This browser could not keep the change (storage is full).'); } };
    async function post(body, done) {
      if (!D.live) { done(); saveDemo(); render(); return true; }
      busy = true; render();
      try {
        const r = await fetch(API, {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json', Accept: 'application/json'}, body: JSON.stringify(body)});
        const d = await r.json().catch(() => ({}));
        if (!r.ok) { flash(why(d, r.status)); return false; }
        D = shape(d); try { localStorage.removeItem('promoCache'); } catch (e) {}
        return true;
      } catch (e) { flash('Could not reach the server. Nothing was changed.'); return false; }
      finally { busy = false; render(); }
    }
    const FIELD = {sponsor: 'the sponsor (up to 60 characters)', title: 'the advert text (up to 90 characters)', link: 'the link: a full https:// address',
      start: 'the start date', end: 'the end date: on or after the start', image: 'the picture: a PNG, JPEG or WebP file',
      facebook: 'the Facebook address (https://www.facebook.com/…)', x: 'the X address (https://x.com/…)', instagram: 'the Instagram address (https://www.instagram.com/…)',
      linkedin: 'the LinkedIn address (https://www.linkedin.com/company/…)'};
    const why = (d, s) => d.error === 'field' ? `Check ${FIELD[d.field] || d.field}.` : d.error === 'admin_only' ? 'Only Admins can change adverts and links.'
      : d.error === 'too_big' ? 'The picture is over 1 MB.' : d.error === 'full' ? 'There are 30 adverts already: delete an old one first.' : `The server said no (${s}). Nothing was changed.`;

    function state(a, rank) {
      if (a.paused) return 'Paused';
      if (a.start > day()) return 'Scheduled';
      if (a.end && a.end < day()) return 'Ended';
      if (!a.src) return 'No picture';
      return rank < max() ? 'Live' : 'Waiting';
    }
    function counts() { if (!D) return null; const l = D.ads.filter(isLive).length; return {live: Math.min(l, max()), waiting: Math.max(0, l - max()), scheduled: D.ads.filter(a => !a.paused && a.start > day()).length}; }

    function view() {
      if (!D) { load(); return '<p class="cnt">Loading…</p>'; }
      const live = D.ads.filter(isLive), rank = new Map(live.map((a, i) => [a.id, i])), on = live.slice(0, max()), ed = can() && !busy;
      const row = (a, i) => {
        const st = state(a, rank.has(a.id) ? rank.get(a.id) : 99);
        return `<tr><td class="s"><div class="prow"><span class="pthumb">${a.src ? `<img src="${esc(a.src)}" alt="" width="56" height="56" loading="lazy">` : ''}</span><span><b>${esc(a.sponsor)}</b><br><small class="u">${esc(a.title)}</small><br><small class="u"><a href="${esc(a.link)}" target="_blank" rel="noopener">${esc(a.link.replace(/^https:\/\//, '').slice(0, 48))}</a></small></span></div></td>
<td>${when(a.start)} – ${when(a.end)}</td><td><span class="es es-${st.toLowerCase().replace(/ /g, '-')}">${st}</span></td><td class="n">${(a.clicks || 0).toLocaleString('en-US')}</td>
<td class="aact">${ed ? `<button type="button" data-a="pr:up" data-id="${esc(a.id)}" aria-label="Show ${esc(a.sponsor)} earlier"${i ? '' : ' disabled'}>↑</button><button type="button" data-a="pr:down" data-id="${esc(a.id)}" aria-label="Show ${esc(a.sponsor)} later"${i < D.ads.length - 1 ? '' : ' disabled'}>↓</button>` +
          `<button type="button" data-a="pr:edit" data-id="${esc(a.id)}">Edit</button><button type="button" data-a="pr:${a.paused ? 'resume' : 'pause'}" data-id="${esc(a.id)}">${a.paused ? 'Resume' : 'Pause'}</button><button type="button" data-a="pr:del" data-id="${esc(a.id)}">Delete</button>` : ''}</td></tr>`;
      };
      const soc = Object.entries(NAMES).map(([k, [n, ph]]) => fld(n, `<input name="${k}" type="url" inputmode="url" placeholder="${ph}" value="${esc(D.social[k] || '')}"${ed ? '' : ' disabled'}>`)).join('');
      return `<div class="ahead"><h2>Home ads &amp; social links</h2>${ed ? '<button type="button" class="abtn" data-a="pr:new">New advert</button>' : ''}</div>
<p class="lede2 asmall">Square adverts from direct sponsors, shown on the home page in a carousel: up to ${max()} at a time, in the order below. While fewer than ${max()} are live, the free place shows a quote about statistics (a different one each day). Pictures are served from statistics.mv, with no tracking cookies; clicks are counted on our side. ${D.live ? '' : '<b>Sample data in this browser.</b>'}${can() ? '' : ' Only Admins can change these.'}</p>
<h3 class="asub">On the home page now</h3>
<div class="pnow">${on.map((a, i) => `<figure><img src="${esc(a.src)}" alt="${esc(a.sponsor)}" width="120" height="120"><figcaption>${i + 1}. ${esc(a.sponsor)}</figcaption></figure>`).join('')}${on.length < max() ? `<figure><span class="pqmini" aria-hidden="true">“</span><figcaption>${on.length + 1}. A quote about statistics</figcaption></figure>` : ''}
<a class="pview2" href="${esc((!window.PROTO && (document.getElementById('admin') || {dataset: {}}).dataset.site) || '')}/#promo" target="_blank" rel="noopener">See it on the home page →</a></div>
${live.length > max() ? `<p class="asmall u">${live.length - max()} more live advert${live.length - max() > 1 ? 's wait' : ' waits'}: only the first ${max()} are shown. Move one up, or pause another.</p>` : ''}
<h3 class="asub">Adverts</h3>
${D.ads.length ? `<div class="dtw"><table class="dt atable"><thead><tr><th class="s">Sponsor and advert</th><th>Runs</th><th>Status</th><th class="n">Clicks</th><th></th></tr></thead><tbody>${D.ads.map(row).join('')}</tbody></table></div>` : '<p class="cnt">No adverts yet.</p>'}
<h3 class="asub">Social media links</h3>
<p class="asmall u">Shown as icons in the footer of every page. Leave one empty to hide it.</p>
<form class="psoc" data-pf="social">${soc}${ed ? '<div><button type="submit" class="abtn">Save links</button></div>' : ''}</form>`;
    }

    // a picture -> a square (the middle of it), at most 1080 px, as WebP (or JPEG), under 1 MB: {data (base64), url}
    function square(file) {
      return new Promise((ok, no) => {
        if (!/^image\/(png|jpeg|webp)$/.test(file.type)) return no('Use a PNG, JPEG or WebP picture.');
        if (file.size > 15 * MAXB) return no('That picture is over 15 MB.');
        const img = new Image(), u = URL.createObjectURL(file);
        img.onload = () => {
          URL.revokeObjectURL(u);
          const s = Math.min(img.naturalWidth, img.naturalHeight), side = Math.min(SIDE, s);
          if (s < 300) return no('The picture is too small: at least 300 × 300 pixels.');
          const c = document.createElement('canvas'); c.width = c.height = side;
          c.getContext('2d').drawImage(img, (img.naturalWidth - s) / 2, (img.naturalHeight - s) / 2, s, s, 0, 0, side, side);
          let url = '';
          for (const [t, q] of [['image/webp', .88], ['image/webp', .75], ['image/jpeg', .85], ['image/jpeg', .7]]) {
            url = c.toDataURL(t, q);
            if (url.startsWith('data:' + t) && url.length * .75 < MAXB) break;
          }
          if (url.length * .75 >= MAXB) return no('Could not make the picture smaller than 1 MB.');
          ok({data: url.split(',')[1], url, note: img.naturalWidth !== img.naturalHeight ? 'Not square: the middle of it is used.' : ''});
        };
        img.onerror = () => { URL.revokeObjectURL(u); no('That file is not a picture this browser can read.'); };
        img.src = u;
      });
    }

    function adDialog(a) {
      pending = null;
      const t = day(), plus = n => { const d = new Date(t + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
      const n = a || {sponsor: '', title: '', link: 'https://', start: t, end: plus(30), src: ''};
      dialog(a ? 'Edit advert' : 'New advert',
        `<div class="ppic"><span class="pthumb big" id="ppv">${n.src ? `<img src="${esc(n.src)}" alt="" width="120" height="120">` : '<span>No picture</span>'}</span>` +
        `<label class="af">Picture, square (PNG, JPEG or WebP)<input type="file" id="ppf" accept="image/png,image/jpeg,image/webp"${a ? '' : ' required'}><small class="u" id="ppn">At least 300 × 300 pixels. A picture that is not square is cut to its middle.</small></label></div>` +
        `<p class="pswat">To match the site, ask for these colours: ${[['#08161e', 'Night blue'], ['#0d6b6f', 'Teal'], ['#19c2b4', 'Lagoon'], ['#eef6f6', 'Mist']].map(([c, n]) => `<span><i style="background:${c}"></i>${n} <code>${c}</code></span>`).join('')}, with white or very dark text and little else on the picture.</p>` +
        fld('Sponsor', `<input name="sponsor" required maxlength="60" value="${esc(n.sponsor)}">`) +
        fld('Advert text', `<input name="title" maxlength="90" value="${esc(n.title)}">`) +
        fld('Link (https only)', `<input name="link" type="url" required pattern="https://.+" value="${esc(n.link)}">`) +
        `<div class="af2">${fld('Starts', `<input name="start" type="date" required value="${esc(n.start)}">`)}${fld('Ends (empty: no end)', `<input name="end" type="date" value="${esc(n.end || '')}">`)}</div>`,
        f => {
          if (f.end && f.end < f.start) { alert('The end date is before the start date.'); return false; }
          if (!/^https:\/\/[^\s]+\.[^\s]+/.test(f.link)) { alert('The link must be a full https:// address.'); return false; }
          if (!a && !pending) { alert('Choose a picture.'); return false; }
          const ad = {sponsor: f.sponsor.trim(), title: f.title.trim(), link: f.link.trim(), start: f.start, end: f.end || '', paused: a ? !!a.paused : false};
          const img = pending;
          post({op: 'save', id: a ? a.id : undefined, ad, image: img ? img.data : undefined}, () => {
            if (a) Object.assign(a, ad, img ? {src: img.url} : {});
            else D.ads.push({id: 'a' + Math.random().toString(36).slice(2, 9), ...ad, src: img.url, clicks: 0});
          }).then(ok => { if (ok) { log(`${a ? 'Edited' : 'Added'} the advert for ${ad.sponsor}`); flash(a ? 'Advert saved.' : 'Advert added.'); } });
        }, a ? 'Save' : 'Add advert');
      const inp = document.getElementById('ppf');
      if (inp) inp.addEventListener('change', async () => {
        const note = document.getElementById('ppn'), pv = document.getElementById('ppv');
        pending = null;
        if (!inp.files[0]) return;
        try { pending = await square(inp.files[0]); pv.innerHTML = `<img src="${pending.url}" alt="" width="120" height="120">`; note.textContent = pending.note || 'Ready.'; inp.setCustomValidity(''); }
        catch (e) { note.textContent = String(e); inp.setCustomValidity(String(e)); }
      });
    }

    function act(a, el) {
      if (!can() || busy) return;
      const ad = D.ads.find(x => x.id === el.dataset.id), at = D.ads.indexOf(ad);
      switch (a) {
        case 'new': return adDialog(null);
        case 'edit': return ad && adDialog(ad);
        case 'pause': case 'resume':
          return post({op: 'pause', id: ad.id, paused: a === 'pause'}, () => { ad.paused = a === 'pause'; })
            .then(ok => ok && log(`${a === 'pause' ? 'Paused' : 'Resumed'} the advert for ${ad.sponsor}`));
        case 'up': case 'down': {
          const to = at + (a === 'up' ? -1 : 1);
          return post({op: 'move', id: ad.id, dir: a === 'up' ? -1 : 1}, () => { [D.ads[at], D.ads[to]] = [D.ads[to], D.ads[at]]; });
        }
        case 'del':
          if (!confirm(`Delete the advert for ${ad.sponsor}? Its picture and click count go too.`)) return;
          return post({op: 'delete', id: ad.id}, () => { D.ads.splice(at, 1); }).then(ok => ok && log(`Deleted the advert for ${ad.sponsor}`));
      }
    }
    function after(scope) {
      const f = scope.querySelector('form[data-pf=social]');
      if (f) f.addEventListener('submit', e => {
        e.preventDefault();
        if (!can()) return;
        const s = Object.fromEntries(Object.keys(NAMES).map(k => [k, f.elements[k].value.trim()]));
        const bad = Object.keys(NAMES).find(k => s[k] && !okSocial(k, s[k]));
        if (bad) { flash(`Check ${FIELD[bad]}.`); f.elements[bad].focus(); return; }
        post({op: 'social', social: s}, () => { D.social = s; }).then(ok => { if (ok) { log('Changed the social media links'); flash('Links saved.'); } });
      });
    }
    function reset() { try { localStorage.removeItem(P.KEY || 'promoDemo'); } catch (e) {} if (D && !D.live && P.demo) D = {live: false, ...P.demo()}; }
    return {view, act, after, counts, reset, load};
  };
})();

// A drop-down with an icon and a one-line hint per choice, styled like the site's other drop-downs (.dd in site.css,
// .kp-* for the icons and hints). It sits over a native <select>, which keeps the value and gets a 'change' event.
// Used by report.js (Type of error), admin.js (every select in the admin portal) and places.js (Atolls & Islands). Loaded
// on every page by page() in scripts/build_pages.py.
//   smvPicker(select, items, {placeholder, minWidth, label, search}) -> {draw, close, focus}
//   items: [{value, name, hint, icon, badge, group}]: icon is the inside of a 24x24 line SVG; badge a short code shown
//   in its place (an atoll's code); group a heading the choice sits under. search: a placeholder for a filter box.
(() => {
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const svg = (inner, n = 18) => `<svg class="kp-i" width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${inner}</svg>`;
  const CHEV = '<svg class="kp-chev" width="12" height="8" viewBox="0 0 12 8" aria-hidden="true"><path d="M1 1.5l5 5 5-5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  let n = 0;
  const mark = k => (k.icon ? svg(k.icon) : k.badge ? `<span class="kp-i kp-bd">${esc(k.badge)}</span>` : '');

  window.smvPicker = function (select, items, o = {}) {
    const id = 'kp' + (++n), wrap = document.createElement('div'), btn = document.createElement('button');
    wrap.className = 'dd kp'; btn.type = 'button'; btn.className = 'dd-btn kp-btn';
    btn.setAttribute('aria-haspopup', 'listbox'); btn.setAttribute('aria-expanded', 'false');
    select.classList.add('dd-native'); select.tabIndex = -1; select.setAttribute('aria-hidden', 'true');
    select.after(wrap); wrap.append(btn);
    const lab = select.closest('label');
    const label = o.label || (lab && lab.firstChild.textContent.trim()) || '';
    if (lab) lab.addEventListener('click', e => { if (!btn.contains(e.target)) { e.preventDefault(); btn.focus(); if (!pop && e.target === lab) open(); } });   // the caption opens the list, not the hidden select
    let pop = null;
    const draw = () => {
      const k = items.find(x => x.value === select.value);
      btn.innerHTML = (k && (k.value || !o.placeholder) ? `<span class="kp-v">${mark(k)}<span class="dd-t">${esc(k.name)}</span></span>`
        : `<span class="dd-t kp-ph">${esc(o.placeholder || '')}</span>`) + CHEV;
      btn.setAttribute('aria-label', `${label}: ${k && (k.value || !o.placeholder) ? k.name : 'not chosen'}`);
    };
    const onScroll = e => { if (pop && !pop.contains(e.target)) close(false); };
    const onResize = () => close(false);
    const onDoc = e => { if (pop && !pop.contains(e.target) && !btn.contains(e.target)) close(false); };
    function close(focus) {
      if (!pop) return;
      pop.remove(); pop = null; wrap.classList.remove('open'); btn.setAttribute('aria-expanded', 'false');
      removeEventListener('scroll', onScroll, true); removeEventListener('resize', onResize); document.removeEventListener('pointerdown', onDoc, true);
      if (focus) btn.focus();
    }
    const pick = i => {
      const v = items[i].value, changed = select.value !== v;
      select.value = v; draw(); close(true);
      if (changed) select.dispatchEvent(new Event('change', {bubbles: true}));
    };
    function open() {
      pop = document.createElement('div');
      pop.className = 'dd-pop kp-pop'; pop.id = id; pop.setAttribute('role', 'listbox');
      if (label) pop.setAttribute('aria-label', label);
      let g;
      pop.innerHTML = (o.search ? `<div class="kp-qw"><input class="kp-q" type="search" placeholder="${esc(o.search)}" aria-label="${esc(o.search)}" autocomplete="off"></div>` : '') +
        items.map((k, i) => {
          const on = k.value === select.value, head = k.group && k.group !== g ? `<div class="kp-g" role="presentation">${esc(k.group)}</div>` : '';
          g = k.group;
          return head + `<div class="dd-o kp-o${on ? ' on' : ''}${mark(k) ? '' : ' kp-ni'}" role="option" tabindex="-1" data-i="${i}" data-n="${esc(k.name.toLowerCase())}" aria-selected="${on}">${mark(k)}` +
            `<span class="kp-tx"><b>${esc(k.name)}</b>${k.hint ? `<small>${esc(k.hint)}</small>` : ''}</span><i aria-hidden="true">${on ? '✓' : ''}</i></div>`;
        }).join('') + (o.search ? '<div class="kp-none" hidden>Nothing matches</div>' : '');
      (select.closest('dialog') || document.body).append(pop);       // a modal dialog is the only part that takes clicks
      // in the page's own pixels: the page may be shown zoomed (site.css), and rects are in screen pixels
      const z = parseFloat(getComputedStyle(document.documentElement).zoom) || 1, br = btn.getBoundingClientRect();
      const r = {top: br.top / z, bottom: br.bottom / z, left: br.left / z, width: br.width / z}, vw = innerWidth / z, vh = innerHeight / z;
      const below = vh - r.bottom - 12, above = r.top - 12;
      const up = below < 260 && above > below, w = Math.min(Math.max(r.width, o.minWidth || 0), vw - 24);
      pop.style.width = w + 'px'; pop.style.left = Math.max(12, Math.min(r.left, vw - w - 12)) + 'px';
      pop.style.maxHeight = Math.max(160, Math.min(440, up ? above : below) - 6) + 'px';
      if (up) { pop.classList.add('up'); pop.style.bottom = (vh - r.top + 6) + 'px'; } else pop.style.top = (r.bottom + 6) + 'px';
      wrap.classList.add('open'); btn.setAttribute('aria-expanded', 'true'); btn.setAttribute('aria-controls', id);
      const all = [...pop.querySelectorAll('.kp-o')], q = pop.querySelector('.kp-q');
      let list = all;
      const filter = () => {                       // the filter box: hide choices (and headings) that do not match
        const t = q.value.trim().toLowerCase();
        all.forEach(x => { x.hidden = !!t && !x.dataset.n.includes(t); });     // by name, not the code or hint
        pop.querySelectorAll('.kp-g').forEach(h => {
          let x = h.nextElementSibling, any = false;
          while (x && !x.classList.contains('kp-g')) { if (x.classList.contains('kp-o') && !x.hidden) any = true; x = x.nextElementSibling; }
          h.hidden = !any;
        });
        list = all.filter(x => !x.hidden);
        pop.querySelector('.kp-none').hidden = list.length > 0;
      };
      if (q) {
        q.addEventListener('input', filter);
        q.addEventListener('keydown', e => {
          if (e.key === 'ArrowDown' && list.length) { e.preventDefault(); list[0].focus(); }
          else if (e.key === 'Enter') { e.preventDefault(); if (list.length) pick(+list[0].dataset.i); }
          else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(true); }
          else if (e.key === 'Tab') close(false);
        });
        q.focus();
        const on = pop.querySelector('.kp-o.on');
        if (on) on.scrollIntoView({block: 'nearest'});
      } else (pop.querySelector('.kp-o.on') || list[0]).focus();
      pop.addEventListener('click', e => { const x = e.target.closest('.kp-o'); if (x) pick(+x.dataset.i); });
      pop.addEventListener('keydown', e => {
        const i = list.indexOf(document.activeElement);
        if (e.target === q) return;
        if (e.key === 'ArrowDown') { e.preventDefault(); (list[i + 1] || list[0]).focus(); }
        else if (e.key === 'ArrowUp') { e.preventDefault(); if (q && i === 0) q.focus(); else (i > 0 ? list[i - 1] : list[list.length - 1]).focus(); }
        else if (e.key === 'Home') { e.preventDefault(); list[0].focus(); }
        else if (e.key === 'End') { e.preventDefault(); list[list.length - 1].focus(); }
        else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); if (i >= 0) pick(i); }
        else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(true); }
        else if (e.key === 'Tab') close(false);
        else if (q && e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); q.value += e.key; filter(); q.focus(); }
        else if (/^[a-z]$/i.test(e.key)) {          // type-ahead: the next choice starting with that letter
          const l = e.key.toLowerCase(), m = list.length;
          for (let j = 1; j <= m; j++) { const x = list[(i + j + m) % m]; if (x.textContent.trim().toLowerCase().startsWith(l)) { x.focus(); break; } }
        }
      });
      addEventListener('scroll', onScroll, true); addEventListener('resize', onResize); document.addEventListener('pointerdown', onDoc, true);
    }
    btn.addEventListener('click', () => (pop ? close(true) : open()));
    btn.addEventListener('keydown', e => { if (!pop && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) { e.preventDefault(); open(); } });
    const dlg = select.closest('dialog');
    if (dlg) dlg.addEventListener('close', () => close(false));
    draw();
    return {draw, close, focus: () => btn.focus()};
  };
})();

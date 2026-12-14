// A drop-down with an icon and a one-line hint per choice, styled like the site's other drop-downs (.dd in site.css,
// .kp-* for the icons and hints). It sits over a native <select>, which keeps the value and gets a 'change' event.
// Used by report.js (Type of error) and errors.js (the Status filter on /errors/). Loaded on every page by page() in
// scripts/build_pages.py.
//   smvPicker(select, items, {placeholder, minWidth, label}) -> {draw, close, focus}
//   items: [{value, name, hint, icon}], icon being the inside of a 24x24 line SVG
(() => {
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const svg = (inner, n = 18) => `<svg class="kp-i" width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${inner}</svg>`;
  const CHEV = '<svg class="kp-chev" width="12" height="8" viewBox="0 0 12 8" aria-hidden="true"><path d="M1 1.5l5 5 5-5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  let n = 0;

  window.smvPicker = function (select, items, o = {}) {
    const id = 'kp' + (++n), wrap = document.createElement('div'), btn = document.createElement('button');
    wrap.className = 'dd kp'; btn.type = 'button'; btn.className = 'dd-btn kp-btn';
    btn.setAttribute('aria-haspopup', 'listbox'); btn.setAttribute('aria-expanded', 'false');
    select.classList.add('dd-native'); select.tabIndex = -1; select.setAttribute('aria-hidden', 'true');
    select.after(wrap); wrap.append(btn);
    const lab = select.closest('label');
    const label = o.label || (lab && lab.firstChild.textContent.trim()) || '';
    if (lab) lab.addEventListener('click', e => { if (!btn.contains(e.target)) e.preventDefault(); });   // not the hidden select
    let pop = null;
    const draw = () => {
      const k = items.find(x => x.value === select.value);
      btn.innerHTML = (k && (k.value || !o.placeholder) ? `<span class="kp-v">${svg(k.icon)}<span class="dd-t">${esc(k.name)}</span></span>`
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
      pop.innerHTML = items.map((k, i) => {
        const on = k.value === select.value;
        return `<div class="dd-o kp-o${on ? ' on' : ''}" role="option" tabindex="-1" data-i="${i}" aria-selected="${on}">${svg(k.icon)}` +
          `<span class="kp-tx"><b>${esc(k.name)}</b>${k.hint ? `<small>${esc(k.hint)}</small>` : ''}</span><i aria-hidden="true">${on ? '✓' : ''}</i></div>`;
      }).join('');
      (select.closest('dialog') || document.body).append(pop);       // a modal dialog is the only part that takes clicks
      const r = btn.getBoundingClientRect(), below = innerHeight - r.bottom - 12, above = r.top - 12;
      const up = below < 260 && above > below, w = Math.min(Math.max(r.width, o.minWidth || 0), innerWidth - 24);
      pop.style.width = w + 'px'; pop.style.left = Math.max(12, Math.min(r.left, innerWidth - w - 12)) + 'px';
      pop.style.maxHeight = Math.max(160, Math.min(440, up ? above : below) - 6) + 'px';
      if (up) { pop.classList.add('up'); pop.style.bottom = (innerHeight - r.top + 6) + 'px'; } else pop.style.top = (r.bottom + 6) + 'px';
      wrap.classList.add('open'); btn.setAttribute('aria-expanded', 'true'); btn.setAttribute('aria-controls', id);
      const list = [...pop.querySelectorAll('.kp-o')];
      (pop.querySelector('.kp-o.on') || list[0]).focus();
      pop.addEventListener('click', e => { const x = e.target.closest('.kp-o'); if (x) pick(+x.dataset.i); });
      pop.addEventListener('keydown', e => {
        const i = list.indexOf(document.activeElement);
        if (e.key === 'ArrowDown') { e.preventDefault(); (list[i + 1] || list[0]).focus(); }
        else if (e.key === 'ArrowUp') { e.preventDefault(); (i > 0 ? list[i - 1] : list[list.length - 1]).focus(); }
        else if (e.key === 'Home') { e.preventDefault(); list[0].focus(); }
        else if (e.key === 'End') { e.preventDefault(); list[list.length - 1].focus(); }
        else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); if (i >= 0) pick(i); }
        else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(true); }
        else if (e.key === 'Tab') close(false);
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

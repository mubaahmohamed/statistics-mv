// The Data gaps page (/gaps/, scripts/build_pages.py gaps_page()): narrows the table, which is complete without
// JavaScript, to one theme.
(() => {
  const theme = document.getElementById('gTheme');
  if (!theme) return;
  const rows = [...document.querySelectorAll('.gtab tbody tr')];
  const count = document.getElementById('gCount'), empty = document.getElementById('gEmpty'), reset = document.getElementById('gReset');
  const wrap = document.querySelector('.gtw');
  const apply = () => {
    let n = 0, per = 0;
    for (const r of rows) {
      const show = !theme.value || r.dataset.theme === theme.value;
      r.hidden = !show;
      if (show) { n++; per += +r.querySelector('[data-l="missing"]').textContent.replace(/,/g, ''); }
    }
    const series = new Set(rows.filter(r => !r.hidden).map(r => r.querySelector('small').textContent)).size;
    count.textContent = `${series} series · ${per.toLocaleString('en-US')} missing periods`;
    empty.hidden = n > 0;
    wrap.hidden = n === 0;
    reset.hidden = !theme.value;
  };
  theme.addEventListener('change', apply);
  reset.addEventListener('click', () => { theme.value = ''; apply(); theme.focus(); });
  apply();
})();

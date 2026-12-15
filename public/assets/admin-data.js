// The admin portal's Data imports (admin.js calls window.smvDataArea). Everything goes through the importer that
// already keeps the site's data (scripts/import_data.py): a file, the figures typed in here, or what an API source
// returns becomes a file in public/data/manual/inbox/; the "Import data" workflow checks every row (nothing is saved if
// one is wrong), saves the figures, gives new series their IDs and records the revision history, and the push
// rebuilds the database, the data warehouse and the site.
//   Upload a file   CSV, TSV, Excel, JSON, a SQLite database or Parquet; CSV, TSV and JSON are checked here first
//   Enter figures   any series on the site -> its source lines -> add, correct, delete or revert figures; or a new series
//   API sources     the built-in syncs (MMA hourly, MBS weekly) and connected APIs: run now, pause, test, connect
//   History         every import with its status, who sent it, its errors, and Undo
//   Data health     the series whose latest figure is overdue
// On the live site this reads and writes through /api/admin/data (functions/api/admin/data/, behind Cloudflare
// Access); anywhere else (the prototype) it works on sample data kept in this browser ('dataDemo').
(() => {
  window.smvDataArea = function (ctx) {
    const {esc, flash, log, render, signedIn} = ctx;
    const base = window.SMV_BASE != null ? window.SMV_BASE : '/';
    const API = base + 'api/admin/data', DKEY = 'dataDemo', REPO = 'mubaahmohamed/statistics-mv';
    const EXT = ['csv', 'tsv', 'txt', 'xlsx', 'xlsm', 'json', 'db', 'sqlite', 'sqlite3', 'parquet'], MAX = 15 * 1024 * 1024;
    const COLS = ['action', 'series', 'period', 'value', 'note', 'theme', 'table', 'name', 'unit', 'frequency', 'source', 'place'];
    const ALIAS = {id: 'series', 'series id': 'series', series_id: 'series', date: 'period', year: 'period', figure: 'value',
      comment: 'note', group: 'table', label: 'name', 'series name': 'name', freq: 'frequency', atoll: 'place'};
    const FREQ = {a: 'A', annual: 'A', yearly: 'A', year: 'A', q: 'Q', quarterly: 'Q', quarter: 'Q', m: 'M', monthly: 'M', month: 'M', d: 'D', daily: 'D', day: 'D'};
    const FNAME = {A: 'Annual', Q: 'Quarterly', M: 'Monthly', D: 'Daily', F: 'Fiscal year'};
    const MON = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];
    const SUBS = [['upload', 'Upload a file'], ['enter', 'Enter figures'], ['sources', 'API sources'], ['history', 'History'], ['health', 'Data health']];
    const ACTS = {add: 'Add new periods', correct: 'Correct figures', delete: 'Delete figures', revert: 'Revert to the source'};
    const KIND = {upload: 'Upload', manual: 'Entered here', api: 'API source', undo: 'Undo'};

    let D = null, meta = null, names = {}, sub = 'upload', up = null, srcEdit = null, srcTest = null, poll = null, loading = false;
    const ent = {mode: 'existing', sid: '', lines: null, line: '', action: 'add', rows: [], note: '', nw: {theme: '', table: '', name: '', unit: '', frequency: 'M', source: '', place: ''}};
    let batch = [];
    const health = {theme: '', status: 'due'};
    const lineCache = {};

    // ---------- small helpers ----------
    const num = v => { const t = String(v == null ? '' : v).replace(/[\s,]/g, ''); return t !== '' && isFinite(+t) ? +t : null; };
    const fmt = v => v == null || v === '' ? '—' : typeof v === 'number' ? v.toLocaleString('en-US', {maximumFractionDigits: 6}) : esc(v);
    const size = n => n < 1024 ? n + ' B' : n < 1048576 ? (n / 1024).toFixed(1) + ' KB' : (n / 1048576).toFixed(1) + ' MB';
    const when = t => { if (!t) return '—'; const d = new Date(t); return isNaN(d) ? esc(t) : d.toLocaleString('en-GB', {day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'}); };
    const ago = t => { const s = (Date.now() - new Date(t)) / 1000; return s < 90 ? 'just now' : s < 5400 ? Math.round(s / 60) + ' min ago' : s < 129600 ? Math.round(s / 3600) + ' h ago' : Math.round(s / 86400) + ' days ago'; };
    const chip = (t, c) => `<span class="es es-${(c || t).replace(/ /g, '-').toLowerCase()}">${esc(t)}</span>`;
    const admin = () => D && D.live ? !!(D.me && D.me.admin) : (signedIn() || {}).role === 'Admin';
    const can = () => ctx.level() === 2;
    const stamp = (d = new Date()) => d.toISOString().slice(0, 19).replace(/[-:]/g, '').replace('T', '-');
    const display = n => String(n).replace(/^\d{8}-\d{6}-/, '').replace(/^\d{4}-\d{2}-\d{2}-/, '');

    // periods: as typed -> code (the forms scripts/import_data.py accepts), the next periods, and how late a series is
    function period(v) {
      const t = String(v == null ? '' : v).trim().replace(/\s+/g, ' ');
      let m;
      if (/^\d{4}$/.test(t)) return t;
      if ((m = t.match(/^(\d{4})[- ]?Q([1-4])$/i))) return `${m[1]}-Q${m[2]}`;
      if ((m = t.match(/^Q([1-4])[ -/]?(\d{4})$/i))) return `${m[2]}-Q${m[1]}`;
      if ((m = t.match(/^(\d{4})-(\d{1,2})$/)) && +m[2] >= 1 && +m[2] <= 12) return `${m[1]}-${m[2].padStart(2, '0')}`;
      if ((m = t.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/)) && +m[2] >= 1 && +m[2] <= 12 && +m[3] >= 1 && +m[3] <= 31) return `${m[1]}-${m[2].padStart(2, '0')}-${m[3].padStart(2, '0')}`;
      if ((m = t.match(/^([a-z]{3})[a-z]*\.?[ -](\d{4})$/i)) && MON.includes(m[1].toLowerCase())) return `${m[2]}-${String(MON.indexOf(m[1].toLowerCase()) + 1).padStart(2, '0')}`;
      if (/^\d{4}\/\d{2}$/.test(t)) return t;
      return null;
    }
    const freqOf = p => /^\d{4}$/.test(p) ? 'A' : /Q/.test(p) ? 'Q' : /^\d{4}-\d{2}$/.test(p) ? 'M' : /^\d{4}-\d{2}-\d{2}$/.test(p) ? 'D' : /\//.test(p) ? 'F' : '';
    function next(p, f, n) {
      const out = [];
      for (let i = 1; i <= n; i++) {
        if (f === 'A' || f === 'F') out.push(String(+p.slice(0, 4) + i));
        else if (f === 'Q') { const k = +p.slice(0, 4) * 4 + +p.slice(-1) - 1 + i; out.push(`${Math.floor(k / 4)}-Q${k % 4 + 1}`); }
        else if (f === 'M') { const k = +p.slice(0, 4) * 12 + +p.slice(5, 7) - 1 + i; out.push(`${Math.floor(k / 12)}-${String(k % 12 + 1).padStart(2, '0')}`); }
        else if (f === 'D') { const d = new Date(p + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + i); out.push(d.toISOString().slice(0, 10)); }
      }
      return out;
    }
    function monthsLate(p, f) {                       // months from the end of period p to today
      const y = +String(p).slice(0, 4), now = new Date();
      if (f === 'D') return (Date.now() - new Date(p + 'T00:00:00Z')) / 2.63e9;
      const end = f === 'Q' ? y * 12 + (+String(p).slice(-1)) * 3 - 1 : f === 'M' ? y * 12 + +String(p).slice(5, 7) - 1 : y * 12 + 11;
      return now.getUTCFullYear() * 12 + now.getUTCMonth() - end;
    }
    const DUE = {M: 3, Q: 6, A: 24, F: 24, D: 0.5};

    // CSV, TSV and JSON -> {cols, rows: [[row number, {column: value}]]}
    function parseCsv(text, sep) {
      const rows = []; let row = [], cell = '', q = false;
      for (let i = 0; i < text.length; i++) {
        const c = text[i];
        if (q) { if (c === '"' && text[i + 1] === '"') { cell += '"'; i++; } else if (c === '"') q = false; else cell += c; }
        else if (c === '"') q = true;
        else if (c === sep) { row.push(cell); cell = ''; }
        else if (c === '\n' || c === '\r') { if (c === '\r' && text[i + 1] === '\n') i++; row.push(cell); rows.push(row); row = []; cell = ''; }
        else cell += c;
      }
      if (cell !== '' || row.length) { row.push(cell); rows.push(row); }
      return rows;
    }
    const col = c => { const k = String(c == null ? '' : c).trim().toLowerCase(); return ALIAS[k] || k; };
    function table(name, text) {
      const ext = name.split('.').pop().toLowerCase();
      text = text.replace(/^﻿/, '');
      if (ext === 'json') {
        let doc; try { doc = JSON.parse(text); } catch (e) { return {fatal: 'This is not valid JSON.'}; }
        const recs = Array.isArray(doc) ? doc : doc && (doc.data || doc.rows);
        if (!Array.isArray(recs) || !recs.every(r => r && typeof r === 'object' && !Array.isArray(r))) return {fatal: 'Expected a list of records, e.g. [{"series": …, "period": …, "value": …}].'};
        const keys = [...new Set(recs.flatMap(r => Object.keys(r)))];
        return {cols: keys.map(col), rows: recs.map((r, i) => [i + 2, Object.fromEntries(keys.map(k => [col(k), r[k]]))])};
      }
      const first = text.slice(0, 4096).split(/\r?\n/)[0] || '', n = c => first.split(c).length;
      const sep = ext === 'tsv' || n('\t') > n(',') ? '\t' : n(';') > n(',') ? ';' : ',';
      const all = parseCsv(text, sep);
      if (!all.length) return {fatal: 'The file is empty.'};
      const cols = all[0].map(col);
      return {cols, rows: all.slice(1).map((r, i) => [i + 2, Object.fromEntries(cols.map((c, j) => [c, r[j]]))])
        .filter(([, r]) => Object.values(r).some(v => String(v == null ? '' : v).trim()))};
    }
    // the importer's rules that can be checked without the data files. Errors stop the import; warnings are checked
    // again on the server, which knows every series
    function check(t) {
      if (t.fatal) return {errors: [t.fatal], warnings: [], rows: [], cols: [], rowErr: {}};
      const errors = [], warnings = [], seen = {}, rowErr = {};
      if (!t.cols.includes('period')) errors.push('The first row must name the columns, with one called "period" (the template has every column).');
      const unknown = t.cols.filter(c => c && !COLS.includes(c));
      if (unknown.length) warnings.push(`Columns the importer does not use: ${unknown.join(', ')}.`);
      const themes = (meta && meta.themes || []).map(x => x.toLowerCase()), places = new Set((meta && meta.places || []).map(x => x[0]));
      for (const [n, r] of t.rows) {
        const bad = m => { (rowErr[n] = rowErr[n] || []).push(m); errors.push(`Row ${n}: ${m}`); };
        const s = k => String(r[k] == null ? '' : r[k]).trim();
        const a = s('action').toLowerCase() || 'add', ser = s('series');
        if (!['add', 'correct', 'delete', 'revert'].includes(a)) bad(`action "${s('action')}": use add, correct, delete or revert`);
        let f = '';
        if (ser) {
          if (/^cur-/i.test(ser)) bad(`${ser} is a combined series: change the source lines it is made from (Enter figures lists them)`);
          if (meta && meta.series[ser.toUpperCase()]) warnings.push(`Row ${n}: ${ser} is a website series; if it is made from several source lines the importer asks for the line (Enter figures lists them).`);
          if (!/^man-/i.test(ser) && a !== 'revert' && !s('note')) bad(`${a} on a source series needs a note: where the figure comes from`);
        } else if (a !== 'add') bad(`${a} needs the series (its ID or code)`);
        else {
          if (!s('theme')) bad('a new series needs a theme');
          else if (themes.length && !themes.includes(s('theme').toLowerCase())) bad(`theme "${s('theme')}" is not one of the site's themes`);
          f = FREQ[s('frequency').toLowerCase()] || '';
          if (!f) bad('frequency must be A, Q, M or D');
          for (const k of ['name', 'unit', 'source']) if (!s(k)) bad(`a new series needs a ${k}`);
          if (s('place') && places.size && !places.has(s('place').toUpperCase())) bad(`place "${s('place')}" is not an atoll or city code`);
        }
        const p = period(r.period);
        if (!s('period')) bad('period is empty');
        else if (!p) warnings.push(`Row ${n}: period "${s('period')}" is not in a form this page knows (2024, 2024-Q1, 2024-03, 2024-03-15); the server checks it.`);
        else if (f && freqOf(p) !== f && !(f === 'A' && freqOf(p) === 'F')) bad(`period ${p} is ${FNAME[freqOf(p)].toLowerCase()}, but the series is ${FNAME[f].toLowerCase()}`);
        if (!['delete', 'revert'].includes(a) && num(r.value) == null) bad(s('value') ? `value "${s('value')}" is not a number` : 'value is empty');
        const key = (ser || [s('theme'), s('table'), s('name'), f, s('place')].join('|')).toLowerCase() + '|' + (p || s('period'));
        if (seen[key]) bad(`the same figure is also on row ${seen[key]}`); else seen[key] = n;
      }
      return {errors, warnings, rows: t.rows, cols: t.cols, rowErr};
    }

    // ---------- data: live, or this browser's sample ----------
    function seed() {
      const h = 3600e3, now = Date.now(), iso = ms => new Date(now - ms).toISOString();
      return {v: 1, live: false, imports: [
        {name: `api-tourism-arrivals-${stamp(new Date(now - 6 * h)).slice(0, 13)}.csv`, kind: 'api', by: 'Sync API sources', at: iso(6 * h), rows: 1, actions: {add: 1}, status: 'live'},
        {name: `${stamp(new Date(now - 50 * h))}-tourist-arrivals-by-nationality-nov.csv`, kind: 'upload', by: 'Hassan Ali', at: iso(50 * h), rows: 24, actions: {add: 24}, status: 'live'},
        {name: `${stamp(new Date(now - 74 * h))}-fisheries-2025.xlsx`, kind: 'upload', by: 'Hassan Ali', at: iso(74 * h), rows: 0, status: 'failed',
          error: 'Nothing was imported. Fix these rows and upload the file again:\n\nfisheries-2025.xlsx row 7: value \'n/a\' is not a number\nfisheries-2025.xlsx row 12: period \'2025-13\' is not a period: write 2024, 2024-Q1, 2024-03 or 2024-03-15'},
        {name: `${stamp(new Date(now - 98 * h))}-figures-entered-by-hand.csv`, kind: 'manual', by: 'Aisha Ibrahim', at: iso(98 * h), rows: 3, actions: {correct: 3}, status: 'live'},
      ], sources: [
        {id: 'tourism-arrivals', name: 'Ministry of Tourism: monthly arrivals (sample)', enabled: true, url: 'https://api.example.org/tourism/arrivals', format: 'json',
          records: 'data', period: 'month', value: 'arrivals', series: 'mma-104'},
      ], runs: {mma: [{status: 'completed', conclusion: 'success', at: iso(0.4 * h)}], yearbook: [{status: 'completed', conclusion: 'success', at: iso(70 * h)}],
        api: [{status: 'completed', conclusion: 'success', at: iso(6 * h)}], import: []},
      workflows: {mma: 'active', yearbook: 'active', api: 'active'}};
    }
    const demo = {
      get() { let d = null; try { d = JSON.parse(localStorage.getItem(DKEY)); } catch (e) {} if (!d || d.v !== 1) { d = seed(); demo.save(d); } return d; },
      save(d) { try { localStorage.setItem(DKEY, JSON.stringify(d)); } catch (e) {} },
    };
    // a sample import moves on by itself: waiting -> checking -> imported (or errors) -> live
    function tick(d) {
      let moving = false;
      for (const x of d.imports) {
        if (!x.t0) continue;
        const s = (Date.now() - x.t0) / 1000;
        const st = s < 3 ? 'waiting' : s < 7 ? 'checking' : x.fail ? 'failed' : s < 14 ? 'imported' : 'live';
        if (st !== x.status) { x.status = st; if (st === 'failed') { x.error = x.fail; x.rows = 0; } if (st === 'imported') x.rows = x.rows0; }
        if (['failed', 'live'].includes(st)) delete x.t0; else moving = true;
      }
      return moving;
    }

    async function load() {
      if (loading) return;
      loading = true;
      try {
        const r = await fetch(API, {credentials: 'same-origin', headers: {Accept: 'application/json'}});
        const j = r.ok && (r.headers.get('Content-Type') || '').includes('json') ? await r.json() : null;
        if (j && j.live) D = fromLive(j);
      } catch (e) {}
      if (!D || !D.live) D = demo.get();
      if (!meta) {
        const [m, s] = await Promise.all([fetch(base + 'admin/meta.json').then(r => r.json()).catch(() => null),
          fetch(window.SEARCH_URL || base + 'search.json').then(r => r.json()).catch(() => [])]);
        meta = m || {themes: [], places: [], series: {}};
        names = Object.fromEntries(s.map(x => [x.i, x]));
      }
      loading = false;
      watch();
      render();
    }
    // the live answer -> the shape of the sample: one list of imports, each with a status
    function fromLive(j) {
      const run = (j.runs.import || [])[0], busy = run && run.status !== 'completed';
      const items = j.inbox.map(f => {
        const m = j.meta[f.name] || {};
        return {name: f.name, kind: m.kind || (f.name.startsWith('api-') ? 'api' : 'upload'), by: m.by || '', at: m.at || '', of: m.of,
          status: f.error ? 'failed' : busy ? 'checking' : 'waiting', error: f.error, rows: 0};
      }).concat(j.imported.map(f => {
        const m = j.meta[f.file] || {}, l = j.log[f.file] || {};
        const live = j.deploy && j.deploy.status === 'success' && new Date(j.deploy.at) > new Date(m.at || f.date);
        return {name: f.file, stored: f.name, kind: m.kind || (f.file.startsWith('api-') ? 'api' : /undo-/.test(f.file) ? 'undo' : 'upload'), of: m.of,
          by: m.by || '', at: m.at || f.date, rows: l.rows || 0, actions: l.actions || {}, status: live ? 'live' : 'imported'};
      }));
      items.sort((a, b) => String(b.at).localeCompare(String(a.at)));
      return {live: true, me: j.me, imports: items, sources: j.sources, runs: j.runs, workflows: j.workflows, deploy: j.deploy};
    }
    function watch() {
      clearTimeout(poll);
      const moving = D.live ? D.imports.some(x => ['waiting', 'checking'].includes(x.status)) || Object.values(D.runs).some(r => r[0] && r[0].status !== 'completed') : tick(D);
      if (!D.live) demo.save(D);
      if (moving) poll = setTimeout(() => {
        if (!document.querySelector('.dx')) return;
        if (D.live) load(); else { render(); watch(); }
      }, D.live ? 15000 : 1500);
    }
    async function post(action, body) {
      const r = await fetch(`${API}/${action}`, {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.message || ({forbidden: 'Not allowed.', admin_only: 'Only an Admin can do this.', type: 'This kind of file cannot be imported.',
        too_big: 'The file is larger than 15 MB.', nothing: 'Nothing to undo.'}[j.error]) || 'That did not work. Try again.');
      return j;
    }

    // sending a file (or rows typed here) to the importer's inbox
    async function send(name, bytes, kind, chk) {
      const by = (signedIn() || {}).name || '';
      if (D.live) {
        const b64 = await new Promise(ok => { const fr = new FileReader(); fr.onload = () => ok(String(fr.result).split(',')[1] || ''); fr.readAsDataURL(new Blob([bytes])); });
        const j = await post('upload', {name, data: b64, kind});
        log(`Sent ${name} to the importer`); flash(`${display(j.name)} sent: it is checked and imported in a few minutes.`);
        await load(); return;
      }
      const errs = chk && chk.errors.length ? chk.errors : null;
      const acts = chk ? chk.rows.reduce((o, [, r]) => { const a = String(r.action || 'add').toLowerCase(); o[a] = (o[a] || 0) + 1; return o; }, {}) : {};
      D.imports.unshift({name: `${stamp()}-${name}`, kind, by, at: new Date().toISOString(), rows: 0, rows0: chk ? chk.rows.length : Math.max(1, Math.round(bytes.length / 60)),
        status: 'waiting', t0: Date.now(), fail: errs ? 'Nothing was imported. Fix these rows and upload the file again:\n\n' + errs.join('\n') : '', actions: acts});
      demo.save(D); log(`Sent ${name} to the importer`); flash(`${name} sent (sample: nothing is saved). Follow it under History.`); watch();
    }

    // ---------- views ----------
    function view() {
      if (!D) { load(); return '<div class="dx"><h2>Data imports</h2><p class="aempty">Loading…</p></div>'; }
      const failed = D.imports.filter(x => x.status === 'failed').length, busy = D.imports.filter(x => ['waiting', 'checking'].includes(x.status)).length;
      const body = {upload, enter, sources, history, health: healthView}[sub]();
      return `<div class="dx"><div class="ahead"><h2>Data imports</h2>${D.live ? '' : '<span class="u asmall">Sample data in this browser</span>'}</div>
<p class="lede2 asmall">Add and update the site's figures. Files, figures typed here and API sources all go through the same importer: every row
is checked and nothing is saved if one is wrong; then the database, the data warehouse and the site are rebuilt (usually 3–5 minutes).</p>
${failed || busy ? `<p class="dxbar">${busy ? `<b>${busy}</b> import${busy > 1 ? 's' : ''} in progress. ` : ''}${failed ? `<b>${failed}</b> import${failed > 1 ? 's have' : ' has'} errors to fix. ` : ''}${sub === 'history' ? '' : '<button type="button" class="alink" data-a="di:sub" data-v="history">See History</button>'}</p>` : ''}
<div class="seg eseg dxsub" role="group" aria-label="Data imports">${SUBS.map(([k, t]) => `<button type="button" data-a="di:sub" data-v="${k}" aria-pressed="${k === sub}">${t}</button>`).join('')}</div>
${can() ? '' : '<p class="aview">View only for your role.</p>'}${body}</div>`;
    }

    function templates() {
      return `<p class="dxt asmall">Templates: <a href="${base}admin/template.xlsx" download>Excel template</a> · <a href="${base}admin/template.csv" download>CSV template</a> ·
<a href="${base}admin/example.csv" download>Example rows</a></p>
<details class="dxhow"><summary>The columns</summary><dl class="edl">
<dt>action</dt><dd><b>add</b> (the default): a new figure, or a new series · <b>correct</b>: replace a published figure · <b>delete</b>: drop one · <b>revert</b>: take back an earlier change to a source series</dd>
<dt>series</dt><dd>The source line to change: its code (mma-104, mbs-…, man-…) or source ID (SRC.MBS.00012). <b>Enter figures</b> shows the lines of every series on the site. Leave it empty for a new series.</dd>
<dt>period</dt><dd>2024 · 2024-Q1 · 2024-03 · 2024-03-15 (Q1 2024 and Mar 2024 also work)</dd>
<dt>value</dt><dd>The figure (1,234.5 is fine). Not needed for delete and revert.</dd>
<dt>note</dt><dd>Where the figure comes from. Needed for every change to a source series.</dd>
<dt>new series only</dt><dd>theme, table, name (use › to nest: Male › Age 15-24), unit, frequency (A, Q, M or D), source, place (an atoll or city code, optional)</dd>
</dl><p class="asmall">A database file (.db, .sqlite) is read from its table called <code>data</code> (or the first table with a <code>period</code> column), a Parquet file the same way;
JSON is a list of records with these fields.</p></details>`;
    }

    function upload() {
      let card = '';
      if (up) {
        const c = up.check, ok = c && !c.errors.length, shown = c ? COLS.filter(k => c.cols.includes(k)) : [];
        const pv = c && c.rows.length ? `<div class="dtw dxpv"><table class="dt atable"><thead><tr><th class="n">Row</th>${shown.map(k => `<th>${esc(k)}</th>`).join('')}<th class="s">Problem</th></tr></thead><tbody>
${c.rows.slice(0, 15).map(([n, r]) => `<tr${c.rowErr[n] ? ' class="dxbad"' : ''}><td class="n">${n}</td>${shown.map(k => `<td>${esc(r[k] == null ? '' : r[k])}</td>`).join('')}<td class="s">${c.rowErr[n] ? `<small>${esc(c.rowErr[n].join('; '))}</small>` : ''}</td></tr>`).join('')}
</tbody></table></div>${c.rows.length > 15 ? `<p class="asmall u">The first 15 of ${c.rows.length} rows.</p>` : ''}` : '';
        card = `<div class="acard dxfile"><div class="dxfh"><div><b>${esc(up.name)}</b><br><small class="u">${size(up.size)} · ${esc(up.kind)}</small></div><button type="button" class="alink" data-a="di:clear">Remove</button></div>
${c ? `<p class="dxsum">${c.errors.length ? `<span class="dxno">${c.errors.length} problem${c.errors.length > 1 ? 's' : ''} to fix</span>` : '<span class="dxok">Looks right</span>'} · ${c.rows.length} row${c.rows.length === 1 ? '' : 's'}${c.cols.length ? ' · columns: ' + esc(c.cols.filter(Boolean).join(', ')) : ''}</p>
${c.errors.length ? `<ul class="dxerr">${c.errors.slice(0, 12).map(x => `<li>${esc(x)}</li>`).join('')}${c.errors.length > 12 ? `<li>…and ${c.errors.length - 12} more</li>` : ''}</ul>` : ''}
${c.warnings.length ? `<details class="dxwarn"><summary>${c.warnings.length} note${c.warnings.length > 1 ? 's' : ''} for the server to check</summary><ul>${c.warnings.slice(0, 20).map(x => `<li>${esc(x)}</li>`).join('')}</ul></details>` : ''}${pv}`
          : '<p class="dxsum">This kind of file is checked on the server when it is imported: if any row is wrong, nothing is saved and the errors are listed under History.</p>'}
<div class="eact"><button type="button" class="abtn" data-a="di:send"${can() && (!c || ok) ? '' : ' disabled'}>Import this file</button>${c && !ok ? '<span class="u asmall">Fix the problems, then choose the file again.</span>' : ''}</div></div>`;
      }
      return `<div class="dxzone${up ? ' dxsmall' : ''}" tabindex="0" role="button" aria-label="Choose a file to import"><input type="file" id="dxfile" accept=".${EXT.join(',.')}" hidden>
<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 15V4M7.5 8.5 12 4l4.5 4.5"/><path d="M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/></svg>
<p><b>Drop a file here</b> or <span class="dxpick">choose a file</span></p><small>CSV, TSV, Excel (.xlsx), JSON, a SQLite database (.db, .sqlite) or Parquet · up to 15 MB</small></div>
${card}${templates()}`;
    }

    // Enter figures: a series on the site -> one of its source lines -> the rows
    function linesOf(id) {
      if (lineCache[id]) return Promise.resolve(lineCache[id]);
      const u = window.PROTO ? `admin/lines-${id.slice(0, 3)}.json` : `${base}admin/lines/${id}.json`;
      return fetch(u).then(r => r.json()).then(j => (lineCache[id] = (Array.isArray(j) ? j : j[id] || []).slice())).catch(() => []);
    }
    const curLine = () => (ent.lines || []).find(l => l[0] === ent.line);
    const lastOf = l => l[4].length ? l[4][l[4].length - 1][0] : '';
    function freshRows() {
      const l = curLine();
      if (ent.mode === 'new') return [0, 1, 2].map(() => ({p: '', v: '', n: ''}));
      if (!l) return [];
      if (ent.action === 'add') return (lastOf(l) ? next(lastOf(l), l[3], 3) : ['', '', '']).map(p => ({p, v: '', n: ''}));
      if (ent.action === 'revert') { const c = l[4].filter(x => x[2]); return c.length ? c.map(x => ({p: x[0], v: '', n: ''})) : [{p: '', v: '', n: ''}]; }
      return [{p: lastOf(l), v: '', n: ''}];
    }
    const hintP = f => ({A: '2025', Q: '2025-Q1', D: '2025-01-31'}[f] || '2025-01');
    function enter() {
      const l = curLine(), isNew = ent.mode === 'new', ro = !can(), nw = ent.nw;
      const ids = Object.keys(meta.series || {}).sort((a, b) => ((names[a] || {}).t || '').localeCompare((names[b] || {}).t || '') || ((names[a] || {}).n || a).localeCompare((names[b] || {}).n || b));
      let step2 = '';
      if (!isNew && ent.sid) {
        if (!ent.lines) step2 = '<p class="aempty">Loading the source lines…</p>';
        else if (!ent.lines.length) step2 = '<p class="aempty">This series has no source lines that can be changed here.</p>';
        else step2 = `<label class="af">Source line <small class="u">(${ent.lines.length} line${ent.lines.length > 1 ? 's' : ''}: the figures this series is built from)</small><select id="dxline">${ent.lines.map(x => `<option value="${esc(x[0])}"${x[0] === ent.line ? ' selected' : ''}>${esc(x[2])}</option>`).join('')}</select></label>`;
      }
      const lineCard = l ? `<div class="dxline"><div><b>${esc(l[2])}</b><br><small class="u">${esc(l[0])}${l[1] ? ' · ' + esc(l[1]) : ''} · ${FNAME[l[3]] || '—'}${lastOf(l) ? ' · latest ' + esc(lastOf(l)) : ''}</small></div>
<div class="dxlast">${l[4].slice(-6).map(x => `<span><small>${esc(x[0])}</small><b>${fmt(x[1])}</b>${x[2] ? '<i>corrected</i>' : ''}</span>`).join('')}</div></div>` : '';
      const needNote = !isNew && l && !l[0].startsWith('man-') && ent.action !== 'revert';
      const acts = isNew ? ['add'] : l && l[0].startsWith('man-') ? ['add', 'correct', 'delete'] : ['add', 'correct', 'delete', 'revert'];
      const noVal = ['delete', 'revert'].includes(ent.action);
      const cur = p => { const x = l && l[4].find(y => y[0] === period(p)); return x ? fmt(x[1]) : l && p ? '<span class="u">not in the last 12</span>' : ''; };
      const grid = isNew || l ? `<div class="seg eseg" role="group" aria-label="What to do">${acts.map(a => `<button type="button" data-a="di:act" data-v="${a}" aria-pressed="${a === ent.action}">${ACTS[a]}</button>`).join('')}</div>
<div class="dtw"><table class="dt atable dxgrid"><thead><tr><th class="s">Period</th>${isNew ? '' : '<th>Now on the site</th>'}${noVal ? '' : '<th>New figure</th>'}<th class="s">Note <small class="u">(optional, this row only)</small></th><th></th></tr></thead><tbody>
${ent.rows.map((r, i) => `<tr><td class="s"><input data-dx="p" data-i="${i}" value="${esc(r.p)}" placeholder="${hintP(isNew ? nw.frequency : l[3])}" aria-label="Period, row ${i + 1}"></td>
${isNew ? '' : `<td class="n dxcur">${cur(r.p)}</td>`}${noVal ? '' : `<td><input data-dx="v" data-i="${i}" value="${esc(r.v)}" inputmode="decimal" aria-label="New figure, row ${i + 1}"></td>`}
<td class="s"><input data-dx="n" data-i="${i}" value="${esc(r.n)}" aria-label="Note, row ${i + 1}"></td><td><button type="button" class="alink" data-a="di:rmrow" data-i="${i}" aria-label="Remove row ${i + 1}">✕</button></td></tr>`).join('')}
</tbody></table></div>
<div class="eact"><button type="button" data-a="di:addrow">Add a row</button></div>
<label class="af">Where these figures come from${needNote ? '' : ' <small class="u">(optional)</small>'}<input id="dxnote" value="${esc(ent.note)}" placeholder="e.g. Tourism Yearbook 2026, table 2.1"></label>
<p class="dxmsg" id="dxmsg" role="alert"></p>
<div class="eact"><button type="button" class="abtn" data-a="di:stage"${ro ? ' disabled' : ''}>Add to the batch</button><span class="u asmall">Collect rows for several series, then import them together.</span></div>` : '';
      const newForm = `<div class="dxnew">
<label class="af">Theme<select id="dxn-theme"><option value="">Choose…</option>${(meta.themes || []).map(t => `<option${t === nw.theme ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></label>
<label class="af">Frequency<select id="dxn-frequency">${['A', 'Q', 'M', 'D'].map(f => `<option value="${f}"${f === nw.frequency ? ' selected' : ''}>${FNAME[f]}</option>`).join('')}</select></label>
<label class="af">Table <small class="u">(the group it sits under)</small><input id="dxn-table" value="${esc(nw.table)}" placeholder="Tourist arrivals by nationality"></label>
<label class="af">Name <small class="u">(use › to nest)</small><input id="dxn-name" value="${esc(nw.name)}" placeholder="Germany"></label>
<label class="af">Unit<input id="dxn-unit" value="${esc(nw.unit)}" placeholder="Persons"></label>
<label class="af">Place <small class="u">(optional)</small><select id="dxn-place"><option value="">The whole country</option>${(meta.places || []).map(([c, n]) => `<option value="${esc(c)}"${c === nw.place ? ' selected' : ''}>${esc(n)}</option>`).join('')}</select></label>
<label class="af dxwide">Source<input id="dxn-source" value="${esc(nw.source)}" placeholder="Ministry of Tourism, Tourism Yearbook 2026"></label></div>`;
      const staged = batch.length ? `<div class="acard dxbatch"><div class="dxfh"><h3>Batch: ${batch.length} row${batch.length > 1 ? 's' : ''}</h3><button type="button" class="alink" data-a="di:clearbatch">Clear</button></div>
<div class="dtw"><table class="dt atable"><thead><tr><th class="s">Series</th><th>Action</th><th>Period</th><th>Figure</th><th class="s">Note</th><th></th></tr></thead><tbody>
${batch.map((b, i) => `<tr><td class="s"><b>${esc(b.label)}</b><br><small class="u">${esc(b.row.series || 'new series')}</small></td><td>${esc(b.row.action)}</td><td>${esc(b.row.period)}</td><td class="n">${b.row.value === '' ? '—' : fmt(num(b.row.value))}</td><td class="s"><small>${esc(b.row.note)}</small></td><td><button type="button" class="alink" data-a="di:unstage" data-i="${i}" aria-label="Remove from the batch">✕</button></td></tr>`).join('')}
</tbody></table></div><div class="eact"><button type="button" class="abtn" data-a="di:sendbatch"${ro ? ' disabled' : ''}>Import ${batch.length} row${batch.length > 1 ? 's' : ''}</button><button type="button" data-a="di:dlbatch">Download as CSV</button></div></div>` : '';
      return `<div class="seg eseg" role="group" aria-label="Which series"><button type="button" data-a="di:mode" data-v="existing" aria-pressed="${!isNew}">A series on the site</button><button type="button" data-a="di:mode" data-v="new" aria-pressed="${isNew}">A new series</button></div>
${isNew ? newForm : `<label class="af">Series <small class="u">(all ${ids.length})</small><select id="dxsid"><option value="">Choose a series…</option>${ids.map(id => `<option value="${esc(id)}"${id === ent.sid ? ' selected' : ''}>${esc((names[id] || {}).n || id)}</option>`).join('')}</select></label>${step2}${lineCard}`}
${grid}${staged}`;
    }

    function sources() {
      const runOf = k => (D.runs[k] || [])[0];
      const state = (r, on) => !on ? chip('Paused') : !r ? chip('Not run yet', 'hidden') : r.status !== 'completed' ? chip('Running', 'under-review') : r.conclusion === 'success' ? chip('Working', 'active') : chip('Last run failed', 'open');
      const card = (k, name, sched, what, on, one) => {
        const r = runOf(k);
        return `<div class="acard dxsrc"><div class="dxfh"><div><h3>${esc(name)}</h3><small class="u">${esc(sched)}${r && r.at ? ` · last run ${ago(r.at)}` : ''}</small></div>${state(r, on)}</div>
<p class="asmall">${what}</p><div class="eact">${can() ? `<button type="button" data-a="di:run" data-v="${k}"${one ? ` data-s="${esc(one)}"` : ''}>Run now</button>` : ''}
${admin() && !one ? `<button type="button" data-a="di:pause" data-v="${k}">${on ? 'Pause' : 'Resume'}</button>` : ''}${r && r.url ? `<a href="${esc(r.url)}" target="_blank" rel="noopener">Run log ›</a>` : ''}</div></div>`;
      };
      const apiOn = D.workflows.api !== 'disabled_manually';
      const custom = D.sources.map(s => card('api', s.name, apiOn ? 'Every day' : 'Every day (API sources are paused)',
        `<code>${esc(s.url)}</code> → ${s.series ? `line <code>${esc(s.series)}</code>` : `the new series “${esc((s.new || {}).name || '')}”`}. Period from <code>${esc(s.period)}</code>, figure from <code>${esc(s.value)}</code>${s.records ? ` in <code>${esc(s.records)}</code>` : ''}${s.header ? `; key from the GitHub secret <code>${esc(s.secret)}</code>` : ''}.
${admin() ? `<br><button type="button" class="alink" data-a="di:editsrc" data-v="${esc(s.id)}">Edit</button> · <button type="button" class="alink" data-a="di:togglesrc" data-v="${esc(s.id)}">${s.enabled !== false ? 'Pause this source' : 'Resume this source'}</button> · <button type="button" class="alink adanger" data-a="di:delsrc" data-v="${esc(s.id)}">Remove</button>` : ''}`,
        s.enabled !== false && apiOn, s.id)).join('');
      return `<h3 class="dxh">Built in</h3><div class="dxsrcs">
${card('mma', 'Maldives Monetary Authority Statistics API', 'Every hour', 'Every MMA series (about 4,700): new months and revised figures. The token is a GitHub secret (MMA_API_TOKEN).', D.workflows.mma !== 'disabled_manually')}
${card('yearbook', 'MBS Statistical Yearbook and Data Explorer Portal', 'Every Monday', 'Every table of every Yearbook edition, and the portal\'s GDP, population projections, ECPI and public finance.', D.workflows.yearbook !== 'disabled_manually')}</div>
<div class="ahead dxh"><h3>Connected APIs</h3><div class="eact">${admin() ? `<button type="button" data-a="di:pause" data-v="api">${apiOn ? 'Pause all' : 'Resume all'}</button>` : ''}${admin() && !srcEdit ? '<button type="button" class="abtn" data-a="di:newsrc">Connect an API source</button>' : ''}</div></div>
${srcEdit ? srcForm() : ''}
${D.sources.length ? `<div class="dxsrcs">${custom}</div>` : srcEdit ? '' : '<p class="aempty">No API sources connected yet. Connect one that returns JSON or CSV, and its new and changed figures are imported every day.</p>'}`;
    }
    function srcForm() {
      const s = srcEdit, t = srcTest;
      const ids = Object.keys(meta.series || {}).sort((a, b) => ((names[a] || {}).n || a).localeCompare((names[b] || {}).n || b));
      const lineSel = s._lines ? `<select id="dxs-series">${s._lines.map(x => `<option value="${esc(x[0])}"${x[0] === s.series ? ' selected' : ''}>${esc(x[2])}</option>`).join('')}</select>`
        : `<input id="dxs-series" value="${esc(s.series || '')}" placeholder="choose a series, or type a code: mma-104">`;
      return `<div class="acard dxform"><h3>${s._old ? 'Edit the' : 'Connect an'} API source</h3>
<div class="dxnew"><label class="af">Name<input id="dxs-name" value="${esc(s.name)}" placeholder="Ministry of Tourism: monthly arrivals"></label>
<label class="af">Short id <small class="u">(a–z, 0–9, -)</small><input id="dxs-id" value="${esc(s.id)}" placeholder="tourism-arrivals"${s._old ? ' readonly' : ''}></label>
<label class="af dxwide">Web address (https)<input id="dxs-url" value="${esc(s.url)}" placeholder="https://api.example.org/arrivals?format=json"></label>
<label class="af">The answer is<select id="dxs-format"><option value="json"${s.format !== 'csv' ? ' selected' : ''}>JSON</option><option value="csv"${s.format === 'csv' ? ' selected' : ''}>CSV</option></select></label>
<label class="af">Where the records are <small class="u">(JSON, e.g. data.items)</small><input id="dxs-records" value="${esc(s.records)}" placeholder="empty: the top level"></label>
<label class="af">Field with the period<input id="dxs-period" value="${esc(s.period)}" placeholder="month"></label>
<label class="af">Field with the figure<input id="dxs-value" value="${esc(s.value)}" placeholder="arrivals"></label>
<label class="af">Figures go into the series<select id="dxs-sid"><option value="">Choose a series…</option>${ids.map(id => `<option value="${esc(id)}"${id === s._sid ? ' selected' : ''}>${esc((names[id] || {}).n || id)}</option>`).join('')}</select></label>
<label class="af">…and its source line${lineSel}</label>
<label class="af">Key header <small class="u">(optional)</small><input id="dxs-header" value="${esc(s.header || '')}" placeholder="X-Api-Key"></label>
<label class="af">GitHub secret with the key<input id="dxs-secret" value="${esc(s.secret || '')}" placeholder="API_SOURCE_TOURISM"></label></div>
<p class="asmall u">A key is never kept here: add it on GitHub (Settings → Secrets and variables → Actions) under the secret's name, which must start with <code>API_SOURCE_</code>. New figures become <b>add</b> rows and changed ones <b>correct</b> rows, noted with this source.</p>
${t ? `<div class="dxtest">${t.error ? `<p class="dxno">${esc(t.error)}</p>` : `<p class="dxok">${t.records} records · fields: ${esc(t.fields.join(', '))}</p><table class="dt atable"><thead><tr><th>Period</th><th>Figure</th></tr></thead><tbody>${t.sample.map(x => `<tr><td>${esc(x.period)}</td><td class="n">${fmt(num(x.value) == null ? x.value : num(x.value))}</td></tr>`).join('')}</tbody></table>`}</div>` : ''}
<p class="dxmsg" id="dxsmsg" role="alert"></p>
<div class="eact"><button type="button" data-a="di:testsrc">Test</button><button type="button" class="abtn" data-a="di:savesrc">Save the source</button><button type="button" class="alink" data-a="di:cancelsrc">Cancel</button></div></div>`;
    }

    function history() {
      const ST = {waiting: ['Waiting', 'invited'], checking: ['Checking', 'under-review'], failed: ['Errors', 'open'], imported: ['Imported', 'confirmed'], live: ['Live', 'fixed']};
      const steps = x => { const i = {waiting: 0, checking: 1, failed: 1, imported: 2, live: 4}[x.status];
        return `<ol class="dxsteps">${['Sent', 'Checked and imported', 'Database and warehouse rebuilt', 'Live on the site'].map((t, k) => `<li class="${k < i ? 'on' : k === i ? (x.status === 'failed' ? 'bad' : 'now') : ''}">${t}</li>`).join('')}</ol>`; };
      const acts = a => Object.entries(a || {}).map(([k, v]) => `${v} ${k}`).join(', ');
      return `<div class="dtw"><table class="dt atable dxhist"><thead><tr><th>Sent</th><th class="s">File</th><th>By</th><th>Rows</th><th>Status</th><th></th></tr></thead><tbody>
${D.imports.map(x => `<tr><td>${when(x.at)}</td><td class="s"><b>${esc(display(x.name))}</b><br><small class="u">${KIND[x.kind] || ''}${x.of ? ' of ' + esc(display(x.of)) : ''}</small>${['waiting', 'checking', 'imported'].includes(x.status) ? steps(x) : ''}
${x.error ? `<details class="dxwarn"><summary>What to fix</summary><pre>${esc(x.error)}</pre></details>` : ''}</td>
<td>${esc(x.by || '—')}</td><td class="n">${x.rows ? `${x.rows}<br><small class="u">${esc(acts(x.actions))}</small>` : '—'}</td><td>${chip(...(ST[x.status] || ['—', 'hidden']))}</td>
<td class="aact">${['imported', 'live'].includes(x.status) && x.kind !== 'undo' && admin() ? `<button type="button" data-a="di:undo" data-v="${esc(x.name)}">Undo</button>` : ''}${D.live && x.stored ? `<a href="https://github.com/${REPO}/blob/main/public/data/manual/imported/${encodeURIComponent(x.stored)}" target="_blank" rel="noopener">File ›</a>` : ''}</td></tr>`).join('') || '<tr><td colspan="6" class="s aempty">Nothing imported yet.</td></tr>'}
</tbody></table></div>
<p class="asmall u">Every figure an import changes is logged with its value before and after (public/data/manual/imports.csv), so an import can be undone: Undo sends the rows that put the figures back, through the same checks.
${D.live ? '' : 'Sample imports move through the steps by themselves here.'}</p>`;
    }

    function healthView() {
      const rows = Object.entries(meta.series || {}).map(([id, [f, , last]]) => {
        const late = last ? monthsLate(last, f) : 0, due = late > (DUE[f] || 24), old = late > Math.max(60, (DUE[f] || 24) * 4);
        const x = names[id] || {};
        return {id, f, last, late, st: old ? 'stopped' : due ? 'due' : 'ok', n: x.n || id, t: x.t || '', s: x.s || ''};
      });
      const cnt = {ok: 0, due: 0, stopped: 0}; rows.forEach(r => cnt[r.st]++);
      const shown = rows.filter(r => (!health.theme || r.t === health.theme) && (health.status === 'all' || r.st === health.status)).sort((a, b) => b.late - a.late);
      const lateTxt = r => r.late < 24 ? `${Math.round(r.late)} month${Math.round(r.late) === 1 ? '' : 's'}` : `${Math.round(r.late / 12)} years`;
      const themes = [...new Set(rows.map(r => r.t))].filter(Boolean).sort();
      return `<div class="estat"><span><b>${cnt.ok}</b> up to date</span><span><b>${cnt.due}</b> overdue</span><span><b>${cnt.stopped}</b> not updated for years</span></div>
<p class="asmall u">Overdue: the newest figure is older than the usual delay (monthly series 3 months, quarterly 6, annual 2 years).</p>
<div class="viz-ctl ftr"><label>Show<select id="dxh-status">${[['due', 'Overdue'], ['stopped', 'Not updated for years'], ['ok', 'Up to date'], ['all', 'All']].map(([k, t]) => `<option value="${k}"${health.status === k ? ' selected' : ''}>${t}</option>`).join('')}</select></label>
<label>Theme<select id="dxh-theme"><option value="">All themes</option>${themes.map(t => `<option${t === health.theme ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></label><span class="cnt">${shown.length} series</span></div>
<div class="dtw"><table class="dt atable"><thead><tr><th class="s">Series</th><th>Frequency</th><th>Latest</th><th>Late by</th><th></th></tr></thead><tbody>
${shown.slice(0, 200).map(r => `<tr><td class="s"><b><a href="${esc((!window.PROTO && (document.getElementById('admin') || {dataset: {}}).dataset.site || ''))}/series/${esc(r.id)}/">${esc(r.n)}</a></b> <small class="u">${esc(r.id)}</small><br><small class="u">${esc(r.s)}</small></td><td>${FNAME[r.f] || esc(r.f)}</td><td>${esc(r.last)}</td><td>${r.st === 'ok' ? '<span class="u">—</span>' : lateTxt(r)}</td>
<td class="aact">${can() ? `<button type="button" data-a="di:fix" data-v="${esc(r.id)}">Enter figures</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="5" class="s aempty">None.</td></tr>'}
</tbody></table></div>`;
    }

    // ---------- after each render: the file drop, the inputs and the pickers ----------
    function after(scope) {
      const zone = scope.querySelector('.dxzone'), inp = scope.querySelector('#dxfile');
      if (zone) {
        zone.addEventListener('click', e => { if (e.target !== inp) inp.click(); });
        zone.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); inp.click(); } });
        zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('on'); });
        zone.addEventListener('dragleave', () => zone.classList.remove('on'));
        zone.addEventListener('drop', e => { e.preventDefault(); zone.classList.remove('on'); if (e.dataTransfer.files[0]) pick(e.dataTransfer.files[0]); });
        inp.addEventListener('change', () => { if (inp.files[0]) pick(inp.files[0]); });
      }
      scope.querySelectorAll('[data-dx]').forEach(el => el.addEventListener('input', () => {
        const r = ent.rows[+el.dataset.i]; if (r) r[el.dataset.dx] = el.value;
        const td = el.dataset.dx === 'p' && el.closest('tr').querySelector('.dxcur');
        if (td) { const l = curLine(), x = l && l[4].find(y => y[0] === period(el.value)); td.innerHTML = x ? fmt(x[1]) : el.value ? '<span class="u">not in the last 12</span>' : ''; }
      }));
      const note = scope.querySelector('#dxnote'); if (note) note.addEventListener('input', () => { ent.note = note.value; });
      ['table', 'name', 'unit', 'source'].forEach(k => { const el = scope.querySelector('#dxn-' + k); if (el) el.addEventListener('input', () => { ent.nw[k] = el.value; }); });
      ['theme', 'frequency', 'place'].forEach(k => { const el = scope.querySelector('#dxn-' + k); if (el) el.addEventListener('change', () => { ent.nw[k] = el.value; if (k === 'frequency') render(); }); });
      ['name', 'id', 'url', 'records', 'period', 'value', 'header', 'secret'].forEach(k => { const el = scope.querySelector('#dxs-' + k); if (el) el.addEventListener('input', () => { srcEdit[k] = el.value; }); });
      const fm = scope.querySelector('#dxs-format'); if (fm) fm.addEventListener('change', () => { srcEdit.format = fm.value; });
      const sl = scope.querySelector('#dxs-series'); if (sl) sl.addEventListener(sl.tagName === 'SELECT' ? 'change' : 'input', () => { srcEdit.series = sl.value; });
      const ss = scope.querySelector('#dxs-sid');
      if (ss) ss.addEventListener('change', async () => { srcEdit._sid = ss.value; srcEdit._lines = ss.value ? await linesOf(ss.value) : null; srcEdit.series = srcEdit._lines && srcEdit._lines[0] ? srcEdit._lines[0][0] : ''; render(); });
      const hs = scope.querySelector('#dxh-status'), ht = scope.querySelector('#dxh-theme');
      if (hs) hs.addEventListener('change', () => { health.status = hs.value; render(); });
      if (ht) ht.addEventListener('change', () => { health.theme = ht.value; render(); });
      if (!window.smvPicker) return;
      const seriesItems = sel => [{value: '', name: 'Choose a series…'}].concat([...sel.options].slice(1).map(o => {
        const m = meta.series[o.value] || [];
        return {value: o.value, name: o.textContent, hint: `${o.value} · ${FNAME[m[0]] || ''} · ${m[1] || ''}–${m[2] || ''}`, group: (names[o.value] || {}).t || ''};
      }));
      const sid = scope.querySelector('#dxsid'), line = scope.querySelector('#dxline');
      if (sid) { window.smvPicker(sid, seriesItems(sid), {label: 'Series', search: 'Find a series', minWidth: 420}); sid.addEventListener('change', () => chooseSeries(sid.value)); }
      if (line) {
        window.smvPicker(line, ent.lines.map(x => ({value: x[0], name: x[2], hint: `${x[0]} · ${FNAME[x[3]] || ''}${lastOf(x) ? ' · latest ' + lastOf(x) : ''}`})),
          {label: 'Source line', search: ent.lines.length > 8 ? 'Find a line' : '', minWidth: 460});
        line.addEventListener('change', () => { ent.line = line.value; ent.action = 'add'; ent.rows = freshRows(); render(); });
      }
      if (ss) window.smvPicker(ss, seriesItems(ss), {label: 'Series', search: 'Find a series', minWidth: 400});
      if (sl && sl.tagName === 'SELECT') window.smvPicker(sl, srcEdit._lines.map(x => ({value: x[0], name: x[2], hint: x[0]})), {label: 'Source line', search: srcEdit._lines.length > 8 ? 'Find a line' : '', minWidth: 400});
    }
    async function chooseSeries(id) {
      ent.sid = id; ent.lines = null; ent.line = ''; ent.rows = []; render();
      if (!id) return;
      const ls = await linesOf(id);
      if (ent.sid !== id) return;
      ls.sort((a, b) => (lastOf(b) || '').localeCompare(lastOf(a) || '') || a[2].localeCompare(b[2]));
      ent.lines = ls; ent.line = ls[0] ? ls[0][0] : ''; ent.action = 'add'; ent.rows = freshRows(); render();
    }
    function pick(file) {
      const ext = file.name.split('.').pop().toLowerCase();
      if (!EXT.includes(ext)) { flash('Choose a CSV, TSV, Excel, JSON, SQLite or Parquet file.'); return; }
      if (file.size > MAX) { flash('The file is larger than 15 MB: split it into smaller files.'); return; }
      up = {name: file.name, size: file.size, file, check: null, kind: {csv: 'CSV', tsv: 'TSV', txt: 'Text (CSV)', xlsx: 'Excel', xlsm: 'Excel', json: 'JSON',
        db: 'SQLite database', sqlite: 'SQLite database', sqlite3: 'SQLite database', parquet: 'Parquet'}[ext]};
      if (['csv', 'tsv', 'txt', 'json'].includes(ext)) file.text().then(t => { up.check = check(table(file.name, t)); render(); });
      else render();
    }

    // ---------- actions (data-a="di:...") ----------
    async function act(a, el) {
      const v = el.dataset.v;
      const manage = ['send', 'stage', 'sendbatch', 'run', 'fix'].includes(a), adm = ['pause', 'undo', 'newsrc', 'editsrc', 'savesrc', 'delsrc', 'togglesrc'].includes(a);
      if ((manage || adm) && !can()) { flash('Your role can only view this section.'); return; }
      if (adm && !admin()) { flash('Only an Admin can do this.'); return; }
      try {
        switch (a) {
          case 'sub': sub = v; render(); return;
          case 'clear': up = null; render(); return;
          case 'send': {
            if (!up) return;
            const bytes = new Uint8Array(await up.file.arrayBuffer());
            await send(up.name, bytes, 'upload', up.check); up = null; sub = 'history'; render(); return;
          }
          case 'mode': ent.mode = v; ent.action = 'add'; ent.rows = freshRows(); render(); return;
          case 'act': ent.action = v; ent.rows = freshRows(); render(); return;
          case 'addrow': ent.rows.push({p: '', v: '', n: ''}); render(); return;
          case 'rmrow': ent.rows.splice(+el.dataset.i, 1); render(); return;
          case 'stage': return stage();
          case 'unstage': batch.splice(+el.dataset.i, 1); render(); return;
          case 'clearbatch': if (confirm('Clear the batch?')) { batch = []; render(); } return;
          case 'dlbatch': return download(batchCsv(), `figures-${stamp().slice(0, 8)}.csv`);
          case 'sendbatch': {
            const csv = batchCsv(), t = check(table('figures.csv', csv));
            if (t.errors.length) { flash(t.errors[0]); return; }
            await send('figures-entered-by-hand.csv', new TextEncoder().encode(csv), 'manual', t);
            batch = []; sub = 'history'; render(); return;
          }
          case 'fix': sub = 'enter'; ent.mode = 'existing'; await chooseSeries(v); return;
          case 'run': {
            const name = v === 'api' ? (el.dataset.s ? `the API source ${el.dataset.s}` : 'every API source') : v === 'mma' ? 'the MMA sync' : 'the MBS Yearbook sync';
            if (D.live) { await post('run', {workflow: v, source: el.dataset.s || ''}); flash(`Started ${name}. It shows here when it has run.`); log(`Started ${name}`); setTimeout(load, 4000); return; }
            D.runs[v] = [{status: 'in_progress', at: new Date().toISOString()}].concat(D.runs[v] || []); demo.save(D); log(`Started ${name}`); flash(`Started ${name} (sample).`); render();
            setTimeout(() => { D.runs[v][0] = {status: 'completed', conclusion: 'success', at: D.runs[v][0].at}; demo.save(D); if (document.querySelector('.dx')) render(); }, 4000);
            return;
          }
          case 'pause': {
            const on = D.workflows[v] === 'disabled_manually', label = {mma: 'the MMA sync', yearbook: 'the MBS Yearbook sync', api: 'the API sources'}[v];
            if (!on && !confirm(`Pause ${label}? No new figures come in from it until it is resumed.`)) return;
            if (D.live) await post('workflow', {workflow: v, enabled: on});
            D.workflows[v] = on ? 'active' : 'disabled_manually'; if (!D.live) demo.save(D);
            log(`${on ? 'Resumed' : 'Paused'} ${label}`); render(); return;
          }
          case 'undo': {
            const x = D.imports.find(y => y.name === v);
            if (!confirm(`Undo the import ${display(v)}? The figures it changed are put back as they were, through the importer's checks.`)) return;
            if (D.live) { const j = await post('undo', {file: v}); flash(`Undo sent: ${j.rows} figure${j.rows === 1 ? '' : 's'}${j.skipped.length ? `; ${j.skipped.length} revert${j.skipped.length > 1 ? 's' : ''} can't be undone automatically` : ''}.`); log(`Undid the import ${display(v)}`); await load(); return; }
            D.imports.unshift({name: `${stamp()}-undo-${display(v)}`, kind: 'undo', of: v, by: (signedIn() || {}).name, at: new Date().toISOString(), rows: 0, rows0: x.rows || 1, actions: {revert: x.rows || 1}, status: 'waiting', t0: Date.now()});
            demo.save(D); log(`Undid the import ${display(v)}`); flash('Undo sent (sample).'); watch(); render(); return;
          }
          case 'newsrc': srcEdit = {id: '', name: '', url: '', format: 'json', records: '', period: '', value: '', series: '', enabled: true}; srcTest = null; render(); return;
          case 'editsrc': srcEdit = {...D.sources.find(s => s.id === v), _old: v}; srcTest = null; render(); return;
          case 'cancelsrc': srcEdit = null; srcTest = null; render(); return;
          case 'testsrc': return testSrc();
          case 'savesrc': return saveSrc();
          case 'togglesrc': { const list = D.sources.map(s => s.id === v ? {...s, enabled: s.enabled === false} : s); await saveSources(list, `${list.find(s => s.id === v).enabled ? 'Resumed' : 'Paused'} the API source ${v}`); return; }
          case 'delsrc': if (!confirm(`Remove the API source ${v}? Figures it already brought in stay.`)) return; await saveSources(D.sources.filter(s => s.id !== v), `Removed the API source ${v}`); return;
          default: return;
        }
      } catch (e) { flash(e.message || 'That did not work.'); }
    }
    function stage() {
      const msg = m => { const el = document.getElementById('dxmsg'); if (el) el.textContent = m; };
      const l = curLine(), isNew = ent.mode === 'new', nw = ent.nw;
      if (!isNew && !l) return msg('Choose a series and a source line first.');
      if (isNew) { const miss = ['theme', 'name', 'unit', 'source'].filter(k => !String(nw[k]).trim()); if (miss.length) return msg(`A new series needs: ${miss.join(', ')}.`); }
      const f = isNew ? nw.frequency : l[3], noVal = ['delete', 'revert'].includes(ent.action),
        rows = ent.rows.filter(r => noVal ? r.p.trim() : String(r.v).trim());   // pre-filled periods without a figure are skipped
      if (!rows.length) return msg('Fill in at least one row.');
      const needNote = !isNew && !l[0].startsWith('man-') && ent.action !== 'revert';
      const out = [];
      for (const [i, r] of rows.entries()) {
        const p = period(r.p);
        if (!p) return msg(`Row ${i + 1}: "${r.p}" is not a period (2024, 2024-Q1, 2024-03, 2024-03-15).`);
        if (f && freqOf(p) !== f && !(f === 'A' && freqOf(p) === 'F')) return msg(`Row ${i + 1}: ${p} is ${FNAME[freqOf(p)].toLowerCase()}; this series is ${FNAME[f].toLowerCase()}.`);
        if (!['delete', 'revert'].includes(ent.action) && num(r.v) == null) return msg(`Row ${i + 1}: the new figure must be a number.`);
        const now = l && l[4].find(x => x[0] === p);
        if (ent.action === 'add' && now) return msg(`Row ${i + 1}: ${p} already has a figure (${num(now[1]) == null ? now[1] : now[1].toLocaleString('en-US')}): use Correct figures.`);
        if (ent.action === 'revert' && now && !now[2]) return msg(`Row ${i + 1}: ${p} was not changed by hand, so there is nothing to revert.`);
        const note = (r.n || ent.note).trim();
        if (needNote && !note) return msg('Say where these figures come from (the note): every change to a source series needs one.');
        const key = (isNew ? 'new|' + nw.name : l[0]) + '|' + p;
        if (batch.some(b => b.key === key) || out.some(b => b.key === key)) return msg(`Row ${i + 1}: ${p} is already in the batch for this series.`);
        const row = isNew ? {action: 'add', series: '', period: p, value: String(num(r.v)), note, theme: nw.theme, table: nw.table || nw.name.split('›')[0].trim(), name: nw.name, unit: nw.unit, frequency: nw.frequency, source: nw.source, place: nw.place}
          : {action: ent.action, series: l[0], period: p, value: ['delete', 'revert'].includes(ent.action) ? '' : String(num(r.v)), note};
        out.push({key, label: isNew ? `New: ${nw.name}` : `${(names[ent.sid] || {}).n || ent.sid} › ${l[2]}`, row});
      }
      batch.push(...out); ent.rows = freshRows();
      flash(`${out.length} row${out.length > 1 ? 's' : ''} added to the batch.`); render();
    }
    const batchCsv = () => [COLS].concat(batch.map(b => COLS.map(c => b.row[c] == null ? '' : b.row[c])))
      .map(r => r.map(v => { const s = String(v); return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; }).join(',')).join('\n') + '\n';
    async function download(text, name) {
      if (window.PROTO && window.claude && window.claude.use) { try { await (await window.claude.use('downloads')).save({filename: name, data: text}); } catch (e) {} return; }
      const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], {type: 'text/csv'})); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    }
    function srcValue() {
      const s = srcEdit, o = {id: s.id.trim(), name: s.name.trim(), enabled: s.enabled !== false, url: s.url.trim(), format: s.format, records: (s.records || '').trim(),
        period: s.period.trim(), value: s.value.trim(), series: (s.series || '').trim()};
      if ((s.header || '').trim()) { o.header = s.header.trim(); o.secret = (s.secret || '').trim().toUpperCase(); }
      if (!/^[a-z0-9][a-z0-9-]{0,40}$/.test(o.id)) return 'The short id: lower-case letters, digits and dashes.';
      if (!o.name) return 'Give the source a name.';
      if (!/^https:\/\/\S+$/.test(o.url)) return 'The web address must start with https://.';
      if (!o.period || !o.value) return 'Say which fields hold the period and the figure.';
      if (!/^((mma|mbs|man)-[\w.-]+|SRC\.[A-Z]+\.\d+)$/.test(o.series)) return 'Choose the series and the source line the figures go into.';
      if (o.header && !/^API_SOURCE_[A-Z0-9_]+$/.test(o.secret)) return 'Give the name of the GitHub secret that holds the key: it must start with API_SOURCE_ (A–Z, 0–9, _).';
      if (!s._old && D.sources.some(x => x.id === o.id)) return 'There is already a source with that id.';
      return o;
    }
    async function testSrc() {
      const o = srcValue(), m = document.getElementById('dxsmsg');
      if (typeof o === 'string' && !/series|secret|already/.test(o)) { m.textContent = o; return; }
      if (D.live) { try { srcTest = await post('test', {source: {...srcEdit, series: srcEdit.series || 'mma-1'}}); } catch (e) { srcTest = {error: e.message}; } render(); return; }
      const l = srcEdit._lines && srcEdit._lines.find(x => x[0] === srcEdit.series);
      const pts = l ? l[4].slice(-6) : [['2026-09', 148801], ['2026-10', 190774]];
      srcTest = {records: pts.length, fields: [srcEdit.period || 'period', srcEdit.value || 'value'], sample: pts.map(x => ({period: x[0], value: x[1]}))};
      flash('Sample test: on the live site the address is read once and its first records are shown.'); render();
    }
    async function saveSrc() {
      const o = srcValue(); if (typeof o === 'string') { document.getElementById('dxsmsg').textContent = o; return; }
      const list = srcEdit._old ? D.sources.map(s => s.id === srcEdit._old ? o : s) : D.sources.concat([o]);
      const what = `${srcEdit._old ? 'Changed' : 'Connected'} the API source ${o.name}`;
      srcEdit = null; srcTest = null;
      await saveSources(list, what);
    }
    async function saveSources(list, what) {
      if (D.live) { const j = await post('sources', {sources: list}); D.sources = j.sources; } else { D.sources = list; demo.save(D); }
      log(what); flash(what + '.'); render();
    }

    return {view, act, after, load, counts: () => D ? {failed: D.imports.filter(x => x.status === 'failed').length, busy: D.imports.filter(x => ['waiting', 'checking'].includes(x.status)).length} : null,
      reset() { try { localStorage.removeItem(DKEY); } catch (e) {} D = null; batch = []; up = null; srcEdit = null; }};
  };
})();

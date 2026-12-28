<?php

namespace App\Stats;

/** Constants of the site, generated from scripts/build_pages.py (keep the two in step). */
final class Site
{
    public const SITE_URL = 'https://statistics.mv';
    public const MMA_TERMS = 'https://database.mma.gov.mv/api/terms';
    public const THEME_ABOUT = ['GEO' => 'Sunshine, rainfall, temperature, wind; land area and population density by island.', 'ENV' => 'Incidents and disaster-related cases by atoll; waste collected in Greater Malé.', 'POP' => 'Census series since 1911, registered population, births, deaths, projections, marriages.', 'HOU' => 'Buildings authorised and completed in Malé, by floor area and month.', 'EMP' => 'Civil servants by rank, age, atoll, job type and salary.', 'HEA' => 'Medical staff, outpatient and inpatient care, thalassaemia, reported diseases, immunisation.', 'EDU' => 'Enrolment by level, grade, sector and atoll; schools and teachers; enrolment ratios.', 'HED' => 'Technical education, higher-education institutions, graduates, scholarships and loans.', 'LAW' => 'Logged cases by type and atoll, detainees, victims, police personnel.', 'FIS' => 'Fish catch by species, month and vessel; tuna purchases; crop imports; farmers.', 'TOU' => 'Arrivals by nationality and month, bed capacity and occupancy, resorts by atoll.', 'TRA' => 'Airport passengers, flights and cargo; telecommunication services.', 'ELW' => 'Electricity use and production, fuel use, water consumption in Greater Malé.', 'PFI' => 'Revenue, spending, the fiscal balance and public debt.', 'MON' => 'Central bank and banking surveys, interest rates, financial soundness, insurance.', 'TRD' => 'Imports by country and product, exports, the balance of payments and external debt.', 'NAC' => 'GDP by industry at constant and current prices, growth rates, shares, deflators.', 'PRI' => 'Consumer Price Index by group and month, inflation for Malé and atolls, exchange rates.', 'PEN' => 'Pension payouts and beneficiaries, contributions, social protection spending.', 'HRT' => 'Human rights cases reported and completed.', 'POL' => 'Registered parties, election spending, presidential and parliamentary results.'];
    public const HEADLINES = [['POP.35.001', 'Census population', 'latest'], ['TOU.24.003', 'Tourist arrivals', 'year_total'], ['NAC.25.004', 'Real GDP growth', 'latest'], ['PRI.18.002', 'Inflation', 'latest']];
    public const FEATURED = [['TOU.24.003', 'Tourist arrivals by month', 'Seasonal peaks in the northern winter; the 2020 border closure and the recovery since.', null], ['PRI.18.002', 'Inflation, change over 12 months', 'Consumer prices in the Maldives, all items, since 2010.', '2010']];
    public const TOPICS_FIRST = ['NAC.25'];
    public const MOON = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>';
    public const SUN = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4.5"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
    public const LOGO = '<svg class="mark" width="30" height="30" aria-hidden="true" viewBox="0 0 40 40"><defs><clipPath id="lgA"><circle cx="20" cy="20" r="12.2"/></clipPath></defs><g fill="none" stroke-width="6.5" transform="rotate(-90 20 20)"><circle cx="20" cy="20" r="16" stroke="#19c2b4" stroke-dasharray="70.88 29.65"/><circle cx="20" cy="20" r="16" stroke="var(--ink)" stroke-dasharray="26.65 73.88" stroke-dashoffset="-72.38"/></g><g clip-path="url(#lgA)"><path d="M6 28 L12 23 L17 25.5 L22 18 L27 21 L34 13 V34 H6Z" fill="#19c2b4"/></g></svg>';
    public const SEARCH_I = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/></svg>';
    public const MENU_I = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path class="m1" d="M4 7h16"/><path class="m2" d="M4 12h16"/><path class="m3" d="M4 17h16"/></svg>';
    public const NAV = [['Themes', '/#themes'], ['Atolls &amp; Islands', '/places/'], ['Query', '/query/'], ['Data gaps', '/gaps/'], ['About', '/about/']];
    public const GOV_LINKS = [['Maldives Bureau of Statistics', 'https://statisticsmaldives.gov.mv/yearbook/'], ['Maldives Monetary Authority', 'https://database.mma.gov.mv/viya/explore'], ['Ministry of Finance and Public Enterprises', 'https://finance.gov.mv/Statistical-Releases'], ['Maldives Inland Revenue Authority', 'https://www.mira.gov.mv/ContentItems/View/revenueseries'], ['Maldives Customs Service', 'https://www.customs.gov.mv/Statistics'], ['Ministry of Tourism and Civil Aviation', 'https://www.tourism.gov.mv/en/statistics/publications'], ['Ministry of Health, Family and Welfare', 'https://health.gov.mv/en/publications/maldives-health-statistics-2021'], ['Ministry of Education, Higher Education and Skills Development', 'https://moe.gov.mv/en/schools-stats'], ['Maldives Police Service', 'https://www.police.gov.mv/statistics'], ['Elections Commission', 'https://stat.elections.gov.mv/']];
    public const AI_NOTE = '<b>AI Use Declaration.</b> Some features of this website were developed with the help of AI. The figures are not generated by AI: they are the numbers reported by the sources named on every series.';
    public const STOCK = ['EDU.36.001', 'EDU.36.002', 'EDU.36.003', 'EDU.36.005', 'EDU.36.006', 'EDU.37.001', 'EDU.37.004', 'EDU.37.005', 'ELW.26.002', 'EMP.20.001', 'EMP.20.002', 'EMP.20.003', 'EMP.20.004', 'EMP.20.005', 'EMP.20.006', 'EMP.20.007', 'EMP.20.008', 'EMP.21.001', 'EMP.21.002', 'EMP.21.003', 'EMP.22.001', 'ENV.16.001', 'ENV.16.002', 'ENV.16.003', 'ENV.17.005', 'FIS.27.003', 'FIS.31.001', 'FIS.32.001', 'HEA.35.003', 'HEA.35.005', 'HEA.37.001', 'HEA.37.002', 'HEA.38.008', 'HED.09.001', 'HED.10.001', 'HED.10.002', 'LAW.71.006', 'LAW.73.008', 'LAW.73.009', 'LAW.75.001', 'LAW.75.002', 'LAW.75.006', 'LAW.76.004', 'MON.38.001', 'MON.38.002', 'PEN.37.002', 'PEN.38.004', 'PEN.38.005', 'PEN.38.006', 'PEN.38.008', 'PEN.38.009', 'PEN.39.003', 'PEN.39.004', 'PFI.34.001', 'PFI.34.004', 'PFI.35.001', 'POL.11.002', 'POL.11.003', 'POL.12.002', 'POL.13.001', 'POP.35.001', 'POP.35.003', 'POP.35.004', 'TOU.22.002', 'TOU.22.004', 'TOU.25.001', 'TOU.25.002', 'TOU.25.003', 'TOU.25.004', 'TOU.25.005', 'TOU.25.006', 'TRA.36.001', 'TRA.36.002', 'TRA.36.004', 'TRA.37.002', 'TRA.38.002', 'TRA.38.003'];
    public const NOT_STOCK = ['TRD.28.001'];
    public const NOT_STACKED = [];
    public const SOURCE_SPELLING = ['Aniti Corruption Commision' => 'Anti-Corruption Commission', 'Anti Corruption Commision' => 'Anti-Corruption Commission', 'Anti Corruption Commission' => 'Anti-Corruption Commission', 'Civil Service Commision' => 'Civil Service Commission', 'Center for Commununity Health Disease Control' => 'Centre for Community Health and Disease Control', 'Presidents Office' => 'President\'s Office', 'Prosecutor General\'s office' => 'Prosecutor General\'s Office', 'Telecom Operators – Dhiraagu and Ooredhoo' => 'Telecom Operators – Dhiraagu and Ooredoo', 'Ministry Tourism and Civil Aviation' => 'Ministry of Tourism and Civil Aviation', 'Data provided by Atolls Offices and Island Offices' => 'Atoll and Island Offices', 'Health Protection Agency / EPI program' => 'Health Protection Agency', 'Maldives Pension Administration Office' => 'Maldives Pension Administration', 'Aasandha' => 'Aasandha Pvt Ltd'];
    public const SOURCE_OVERRIDE = ['TOU.22.001' => 'Ministry of Tourism and Environment'];
    public const ERR_ICON = '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 12l2 2 4-4"/><path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6l7-3Z"/></svg>';
    public const ADMIN_URL = 'https://admin.statistics.mv';
    public const NOT_FOUND = '<section class="band nf"><div class="wrap nfw">
<figure class="nfart" aria-hidden="true"><svg viewBox="0 0 300 220"><rect x="18" y="128" width="30" height="68" rx="7" class="nfbar"/><rect x="64" y="92" width="30" height="104" rx="7" class="nfbar"/><rect x="110" y="108" width="30" height="88" rx="7" class="nfbar"/><rect x="156" y="56" width="30" height="140" rx="7" class="nfgap"/><rect x="202" y="56" width="30" height="140" rx="7" class="nfbar"/><rect x="248" y="76" width="30" height="120" rx="7" class="nfbar"/><text x="171" y="138" text-anchor="middle" class="nfq">?</text>
<line x1="6" y1="200" x2="294" y2="200" class="nfaxis"/></svg><figcaption>Error 404 · NA, not available</figcaption></figure>
<div class="nftext"><p class="nfk">Page not found</p>
<h1>This page is a missing value</h1>
<p class="lead">There is nothing at <code id="nfpath">this address</code>. The link may be old, or the address may have a typo.
Series IDs never change, so a series is always at <code>/series/</code> and its ID.</p>
<form class="nfsearch" action="/search/" role="search"><label class="sr" for="nfq">Search series</label>
<input id="nfq" name="q" type="search" placeholder="Search: tourists, inflation, GDP…" autocomplete="off"><button type="submit">Search</button></form>
<div id="nfsug" class="nfsug" hidden><h2>Were you looking for</h2><ul></ul></div>
<p class="nflinks"><a href="/">Home</a><a href="/#themes">Browse themes</a><a href="/places/">Atolls &amp; islands</a><a href="/query/">Query</a><a href="/warehouse/">Data downloads</a></p>
</div></div></section>';
    /** pages with no figures in them: [title, body, description, path, extra head, scripts] */
    public const STATIC_PAGES = [
        'places' => ['Atolls & Islands – statistics.mv', '<section class="band"><div class="wrap">
<div class="crumbs"><a href="/">Home</a> › Atolls &amp; Islands</div>
<h1>Atolls &amp; Islands</h1>
<p class="lede2">Every series with figures for a location. Pick an atoll or city, a type of island or an island to see what we hold about it.</p>
<div class="pfil" id="pfilters"><label>Atoll or City<select id="pAtoll"><option value="">All atolls and cities</option></select></label>
<label>Type of island<select id="pKind"><option value="">All types</option></select></label>
<label>Island<select id="pIsland"><option value="">All islands</option></select></label>
<button type="button" class="pclear" id="pClear" hidden>Clear</button></div>
<p class="psrc">Types of island from the island register of 1 November 2021.</p>
<div class="chipsel" id="pThemes"></div>
<div class="cnt" id="pCount" role="status"></div>
<div class="plist" id="pList"><div class="pempty">Choose an atoll or city to see its series.</div></div>
<noscript><p>This page needs JavaScript. Browse the <a href="/#themes">themes</a> instead.</p></noscript>
</div></section>', 'Maldives statistics by atoll, city and island.', '/places/', '', ['/assets/series.js', '/assets/places.js']],
        'query' => ['Query – statistics.mv', '<section class="band"><div class="wrap qx">
<div class="crumbs"><a href="/">Home</a> › Query</div>
<h1>Query</h1>
<p class="lede2">Pick one series, then compare its places, breakdowns and years in one chart. Download exactly what you see.</p>
<div class="qstep">
<label class="qlab" for="qfind">1 · What do you want to look at?</label>
<div class="qfind" id="qbox">
<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
<input type="search" id="qfind" placeholder="Search for a series, e.g. tourist arrivals" autocomplete="off" role="combobox" aria-expanded="false" aria-controls="qsug" aria-autocomplete="list">
<div class="qpick" id="qpick" hidden><span class="qpn" id="qpn"></span><span class="qpm" id="qpm"></span></div>
<button type="button" class="qchange" id="qchange" hidden>Change series</button>
<ul class="qsug" id="qsug" role="listbox" aria-label="Series" hidden></ul>
</div>
<div class="qbrowse" id="qbrowse"><span class="qor">Or browse by theme</span>
<label>Theme<select id="qtheme" aria-label="Theme"><option value="">Choose a theme</option></select></label>
<label>Series<select id="qser" aria-label="Series"><option value="">Choose a series</option></select></label></div>
<p class="qpop" id="qpop">Popular: <button type="button" data-id="PRI.18.002">Inflation rate</button> · <button type="button" data-id="TOU.24.003">Tourist arrivals</button> · <button type="button" data-id="NAC.25.002">GDP</button> · <button type="button" data-id="POP.35.003">Population projections</button> · <button type="button" data-id="TRD.27.004">Imports by origin</button></p>
</div>
<div id="qwork" hidden>
<section class="qcmp" aria-labelledby="qcmph"><h2 class="qlab" id="qcmph">2 · Compare</h2><div id="qrows"></div></section>
<section class="qres" id="qres">
<div class="qhd"><h2 id="qtitle"></h2><span class="qmeta" id="qmeta"></span></div>
<p class="chnote" id="chnote" hidden></p>
<div class="sxchart"><div class="legend" id="lines"></div><div class="viz" id="qviz" role="img" aria-label="Chart of the series picked; the values are in the table below"></div></div>
<div class="qfoot"><p class="qsrc" id="qsrc"></p><div class="qtools"><button type="button" class="qdl" data-act="csv">Download CSV</button></div></div>
<h2 class="qnum">The numbers</h2>
<div class="sxtable"><div id="vtable"></div></div>
<div id="ctl" hidden></div>
</section>
</div>
<p class="sr" id="qlive" role="status" aria-live="polite"></p>
<noscript><p>The query page needs JavaScript.</p></noscript>
</div></section>', 'Chart any Maldives statistical series: compare its places, breakdowns and years, and download what you see.', '/query/', '', ['/assets/series.js', '/assets/query.js']],
        'errors' => ['Report an error – statistics.mv', '<section class="band"><div class="wrap">
<div class="crumbs"><a href="/">Home</a> › Report an error</div>
<h1>Report an error</h1>
<p class="lede2">Spotted a figure that looks wrong? Choose <b>Report an error</b> on the series page, or use the button below.
No account is needed.</p>
<p class="ereport"><a class="rbtn" href="/errors/#report" data-report="" data-name="">Report an error</a></p>
<noscript><p class="lede2">The report form needs JavaScript. You can also email <b>hello@statistics.mv</b> with the series and what looks wrong.</p></noscript>
<h2 style="margin-top:34px;font-size:22px">What happens to a report</h2>
<ol class="esteps">
<li><b>You send it.</b> It names the series, the period and what looks wrong. Your email, if you give one, is only used to reply to you and is never published.</li>
<li><b>An admin checks it.</b> Every report waits for one of the site\'s admins, who approves it or, for spam and reports that are not about the data, rejects it.</li>
<li><b>It is shown on the series page.</b> An approved report appears under the series title with its status, and is updated as the figure is checked against the original source.</li>
</ol>
<h2 style="margin-top:34px;font-size:22px">What the statuses mean</h2>
<dl class="meta">
<dt>Open</dt><dd>Reported, not yet looked at.</dd>
<dt>Under review</dt><dd>Being checked against the original source.</dd>
<dt>Confirmed</dt><dd>The figure is wrong here; a correction is on the way.</dd>
<dt>Fixed</dt><dd>Corrected on the site.</dd>
<dt>Not an error</dt><dd>The figure matches the original source; the reason is given in the report.</dd>
</dl>
</div></section>', 'How to report an error in a statistics.mv series, and what happens next.', '/errors/', '', []],
        'search' => ['Search – statistics.mv', '<section class="band"><div class="wrap">
<h1>Search</h1>
<form class="bigsearch" role="search" id="sform"><label class="sr" for="sq">Search series</label>
<input id="sq" name="q" type="search" placeholder="e.g. inflation, tourist arrivals, NAC.25.004"><button type="submit">Search</button></form>
<p class="lede2" id="scount" role="status"></p>
<div class="results" id="results"></div>
<noscript><p>Search needs JavaScript. Browse the <a href="/#themes">themes</a> instead.</p></noscript>
</div></section>', 'Search Maldives statistics by name, topic or series ID.', '/search/', '', ['/assets/search.js']],
    ];
}

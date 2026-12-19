# statistics.mv

Maldives statistics, made simple. Data refresh automatically from the MMA Statistics API.

## How the automatic updates work

1. Every hour, GitHub Actions runs `scripts/mma_sync.py` (see `.github/workflows/sync-mma.yml`).
2. The script downloads the series listed in `scripts/series.json` and compares them with the
   copies already in `public/data/`.
3. Only if something changed (a new month, or a revised value) does it save the new files, add a
   line to `public/data/updates.json`, and commit.
   The same push gives any new series its permanent ID and records revised values in the revision
   history (`scripts/save_data.sh`, also used by the Yearbook sync and the importer), so the site build
   never meets a series without an ID.
4. That commit triggers your host (Cloudflare Pages or Netlify) to redeploy the site, usually in
   under a minute.

MMA has no "notify me" feature, so hourly checking is how the site stays current. 40 series cost
about 4 API requests per hour, far below MMA's limit of 60 requests per minute.

## Entering figures by hand

For figures no sync brings in (a table from a report, a figure a source corrected in a PDF, a projection),
use the importer. Everything is checked first, and nothing is saved if any row is wrong.

1. Download the template: `public/data/manual/template.xlsx` (or `template.csv`). The **Examples** sheet and
   `example.csv` show each kind of row, and the **How to** sheet explains every column.
2. Fill in one row per figure on the **Data** sheet:
   - **A new series**: leave `series` empty, and fill in theme, table, name, unit, frequency, source, period and
     value. Rows with the same theme, table, name, frequency and place make one series.
   - **A figure missing from a source series**: `action` = add, `series` = its ID (e.g. `NAC.02.01.04.01.01.002`,
     `SRC.MMA.00012`) or code (`mma-10`), plus period, value and a note. When the source publishes that period, its
     own figure is used.
   - **A wrong published figure**: `action` = correct (or delete), plus the series, period, value and a note saying
     where the right figure comes from. It stays corrected after every sync. `action` = revert takes a correction back.
3. On GitHub, open `public/data/manual/inbox/`, choose **Add file → Upload files** and commit to `main`.
   The **Import data** workflow imports the file, gives new series their IDs, records the change in the revision
   history and moves the file to `public/data/manual/imported/`. The site redeploys a minute later.
   If a row is wrong, the file stays in the inbox with `<file>.errors.txt` next to it listing every wrong row: fix
   them and upload the file again.

Combined website series (built from several sources) can't be corrected directly: correct the source series they
are made from. On your own computer, `python3 scripts/import_data.py my-file.xlsx --check` checks a file without
saving anything. Every import is logged in `public/data/manual/imports.csv` (before and after values).

### Monthly releases: upload the file as published

Two monthly releases need no template: upload the workbook exactly as it is published, into the inbox or through
**Data imports**, each month (`scripts/releases.py` reads them).

- **Monthly Indicator of Economic Growth** (the MIEG tables, e.g. `MIEG-OCT2026-Tables.xlsx`). Two series of their own
  under National Accounts › Gross domestic product, by industry: Table 1 is *Monthly GDP at constant 2019 prices*,
  Table 3 is *Monthly GDP growth, compared with the same month a year earlier*. *GDP at constant 2019 prices*
  (NAC.25.001) keeps its figures from the MMA and the Data Explorer Portal.
- **Maldives in Figures** (e.g. `MIF-Oct-2026.xlsx`). Only the release sheet (the first, named like "Oct 2026") is
  read; every row with figures is its own series, under "Maldives in Figures: …" in its theme (tourism, consumer
  prices, public finance, trade, fisheries, money and banking, reserves, exchange rate, fuel prices, transport,
  water and electricity, pension, offences, public sector investment). Empty sections, the GDP table at the end and
  the "% share" rows (worked out from the rows above) are not read.

Next month's file updates the same series: new months are added, months the release revised are replaced (logged in
`imports.csv`), and unchanged months are left alone. A month missing from the new file ("NA") keeps its figure.

### From the admin portal (Data imports)

The admin portal's **Data imports** area does the same without GitHub, for Admins and Editors (Support can look):

- **Upload a file**: CSV, TSV, Excel (.xlsx), JSON, a SQLite database (.db, .sqlite: its table `data`, or the first
  table with a `period` column) or Parquet, up to 15 MB. CSV and JSON are checked in the browser first, row by row.
- **Enter figures**: pick any of the site's series, then the source line to change (every series lists the lines it
  is made from, with their latest figures), then add new periods, correct, delete or revert figures. Rows for several
  series go into one batch and are imported together (or downloaded as a CSV). A new series can be made here too.
- **API sources**: the built-in syncs (MMA every hour, the MBS Yearbook and portal every Monday) can be run now or
  paused. Other APIs that answer JSON or CSV can be connected: the address, where the records are, the period and
  value fields and the source line they go into. **Test** reads the address once and shows the first records.
  `scripts/api_sources.py` (workflow **Sync API sources**, daily) turns their new and changed figures into add and
  correct rows for the importer. The sources are kept in `public/data/manual/sources.json`. An API key is never kept
  there: add it as a GitHub secret (Settings → Secrets and variables → Actions) under the name given in the source,
  which must start with `API_SOURCE_`: no other secret (such as `MMA_API_TOKEN`) can ever be sent to an API source.
- **History**: every import with its state (waiting, checking, errors to fix, imported, live), the rows it changed,
  and **Undo** (Admins): it sends the rows that put each figure back as it was, from `imports.csv`. Taking back a
  *revert* can't be done automatically; those rows are listed so they can be entered again by hand.
- **Data health**: the series whose newest figure is overdue (monthly series 3 months, quarterly 6, annual 2 years),
  with a button to enter their figures.

Everything goes through the same importer and checks: an upload is committed to `public/data/manual/inbox/`, the
**Import data** workflow imports it and rebuilds the database and the warehouse, and the site redeploys. Uploaded
files are committed to the repository, so they are as public as the repository; who uploaded a file is kept only in
the `REPORTS_KV` namespace (`import:<file>`), never in a commit.

Setup (Cloudflare Pages → Settings → Variables and secrets):
- `GITHUB_DATA_TOKEN`: a fine-grained GitHub token for this repository only, with **Contents** and **Actions**
  read and write. It is what saves files and starts the workflows.
- The same Cloudflare Access setup and `ADMIN_EMAILS` / `STAFF_EMAILS` as the error reports.
- Optional, to show the deploy state in History: `CF_API_TOKEN` (Pages read), `CF_ACCOUNT_ID`, `CF_PAGES_PROJECT`.

## One-time setup

1. **Create a private GitHub repository** and upload this folder.
2. **Add your MMA token as a secret:** repository → Settings → Secrets and variables → Actions →
   New repository secret. Name: `MMA_API_TOKEN`. Value: your token.
   Never put the token in any file, commit, issue or message.
3. **Choose your series:** add the MMA series IDs to `scripts/series.json`
   (find IDs in the MMA query tool).
4. **Run it once by hand:** Actions tab → "Sync MMA data" → Run workflow. Check that
   `public/data/` fills up.
5. **Host the site:** in Cloudflare Pages, connect the repository, set the build command to
   `python3 scripts/build_site.py` and the output directory to `dist`. Then add the custom domain `statistics.mv`.

## MBS Statistical Yearbook (all editions, 2004 onwards)

`scripts/mbs_yearbook.py` collects every table from every Yearbook edition and merges them into
long time series. `.github/workflows/sync-yearbook.yml` runs it every Monday.

- **Most recent wins:** when editions overlap, the newest edition's figure is used for each year;
  older editions fill in the years newer ones no longer show. Every value records its edition.
- **Matching across editions** is by table title and row label (table numbers change between editions).
- **Output:** `public/data/mbs/catalog.json`, one file per series in `public/data/mbs/series/`,
  `all_points.csv` (everything in one file) and `report.json` (tables that need a manual look).
- **First run** downloads about 5,000 files and takes roughly an hour. Later runs only recheck the two
  newest editions, so they take a few minutes.

Run it yourself:

    pip install openpyxl xlrd
    python3 scripts/mbs_yearbook.py               # everything
    python3 scripts/mbs_yearbook.py --editions 2026 2025

Not read automatically yet (listed in report.json): tables with no year axis (e.g. by atoll or island
for a single year), month-by-month layouts, and editions that only publish PDFs.

## The database (all series in one place)

`scripts/build_db.py` combines everything the syncs collect (MMA + MBS Yearbook) into one relational
SQLite database. It is **not stored in git**: Cloudflare Pages rebuilds it on every deploy
(`scripts/build_site.py`). `scripts/reference.py` holds the atoll and island lists (MBS Yearbook 2026, Table 3.5).

Shared reference tables, used by every series:

| Table | What it holds |
|---|---|
| `periods` | one row per year, quarter, month or day: code (`2025`, `2025-Q3`, `2025-09`, `2025-09-30`, `2019/20`), frequency, year, quarter, month, day, start and end date |
| `atolls` | Maldives (the whole country), all atolls, Malé City, the 20 administrative atolls and cities (code, name, official name, kind) |
| `islands` | the 188 inhabited islands and Malé's wards, each linked to its atoll |
| `themes` / `categories` | 21 themes (the Yearbook chapters) and the topic tree under each |
| `dimensions` / `members` | other breakdowns: sex, country, world region, industry, age group, item… |
| `sources`, `editions`, `yearbook_tables`, `table_editions` | where data comes from; which Yearbook tables exist and in which editions |

Facts:

| Table | What it holds |
|---|---|
| `series` | one row per series, with its permanent **series ID** (e.g. `GEO.0012`), pointing at its theme, category, source, atoll, island, Yearbook table and first/last period |
| `series_members` | which dimension members each series is about (e.g. Sex = Female, Country = China) |
| `observations` | every data point: series, period, location (atoll, island), breakdown item (`member_id`, e.g. "Fire incidents"), second breakdown (`member2_id`, usually sex), value, edition, flag (`p` = projection / budget figure) |
| `series_search` | full-text search over names, categories and places |

Views: `series_full`, `observations_full` (values with period, year, month, atoll, island and breakdown item spelled out),
`series_dimensions`.

Text in Dhivehi script, and Dhivehi typed in legacy Latin-mapped fonts, is ignored.

**IDs.** Every category and every series has a permanent ID, kept in `public/data/ids.json`:
themes have a three-letter code (`GEO`), categories add a two-digit number (`GEO.01` = Climate) and
series add a three-digit number to their category (`GEO.01.003` = Rainfall). The "Assign series IDs"
workflow registers new categories and series after each sync. An ID is never changed or reused.
Theme codes: GEO Geography, ENV Environment, POP Population, HOU Housing, EMP Employment, HEA Health,
EDU Education, HED Higher Education, LAW Law & Order, FIS Fisheries & Agriculture, TOU Tourism,
TRA Transport & Communication, ELW Electricity & Water, PFI Public Finance, MON Money & Banking,
TRD Foreign Trade & BoP, NAC National Accounts, PRI Prices, PEN Pension & Social Protection,
HRT Human Rights, POL Political Parties & Elections.

**Series and values.** A series is one measure with one unit (e.g. Rainfall, millimetres). Each value
in `observations` is tied to a period (`periods`: year, quarter, month or day) and, where relevant, a
location (`atoll_id`, `island_id`) and a breakdown item (`member_id` → `members`, e.g. Type of incident =
Fire incidents). So Rainfall is one series holding every station, every month and each year's total, and
Disaster incidents one series holding every type of incident for every atoll. Themes are being
reorganised this way one at a time (`scripts/curate.py`):
- Geography: 6 series (rainfall, sunshine, maximum and minimum temperature, humidity, wind speed) for
  the five weather stations, back to 1975.
- Environment: 13 series in 4 categories: Natural disasters (incidents by type, people and households
  affected, displaced people, by atoll), Waste (waste transported to Thilafushi by origin and by type,
  waste disposed, registrations for collection, islands with waste management centres), Protected
  areas and species, and Environmental issues (islands reporting severe erosion). Table 2.7 (Greater Malé monthly waste) is left out until its
  column headings can be read.
- Population: 14 series in 3 categories: Population size (census population by sex, growth rate, sex
  ratio by atoll, population projections: 2022 census base to 2062 by atoll from the Data Explorer
  Portal, and 2014 census base to 2030 by area; both by population group and sex; mid-year population
  estimates for 2003–2021 from the MMA Statistics Database, revised to the 2022 census), Births and
  deaths (live births, deaths by age group, sex and atoll, natural increase, infant deaths, infant
  mortality rate, life expectancy, accidental and violent deaths), and Marriages registered. Values carry
  a second breakdown (`member2_id`, usually sex). Tables left out because their columns were misread:
  marriages and divorces by island and by age, number of times married, population by island (archive)
  and inhabited islands by size.
- National Accounts: 7 series in 2 categories, all from the latest MBS release (2019 base year):
  Gross domestic product (GDP at current prices and at constant 2019 prices by industry, annual and
  quarterly from the MMA Statistics Database, monthly constant-price GDP from the MMA Statistics Database
  and the MBS Data Explorer Portal combined: the MMA's copy is the newer release, so it is kept where the two
  differ and it adds the latest months; implicit price deflator by industry; real GDP growth rate) and GDP in US dollars and per
  person. Values for a period that has not ended are flagged as projections. Yearbook national accounts
  tables (older base years, unreadable quarterly columns) are left out.
- Public Finance: 15 series in 5 categories, all from the MMA Statistics Database (Ministry of Finance
  and Planning figures): revenue and grants and expenditure (annual government finance statistics and
  monthly fiscal developments kept apart, as their classifications differ), fiscal balance and financing, public and publicly guaranteed debt
  (quarterly, also as % of GDP), claims on central government by instrument and holder, and treasury
  bills by maturity. Percentages the MMA publishes as fractions are shown as percentages. Fiscal data
  is taken from the MMA only: Yearbook and Data Explorer Portal fiscal tables are left out.
- Housing & Public Infrastructure: 7 series in 3 categories: building construction in Malé (floor area
  of buildings authorised, annual from 1999 and monthly, and completed, by residential and
  non-residential; dwellings authorised and completed), housing loans from the Housing Development
  Finance Corporation (number and value by loan size) and housing units supplied in Hulhumalé.
- Employment: 13 series in 3 categories: civil service (civil servants by locality and sex, and by job
  rank, occupation, nationality, sector, type of contract and basic salary; political posts),
  expatriate employment (by nationality, industry and occupation) and labour market (job vacancies, job
  seekers). Tables with unreadable column headings (Column N) are left out.
- Education and Higher Education (curated together; tables of both themes): 16 Education series in 3
  categories (students: enrolment by level, sex and atoll, government schools of the atolls, by type of
  school, gross and net enrolment ratios; schools and teachers: schools by type and level, single-session
  schools, teachers by training, origin and sex, teachers by level, students per teacher; examinations)
  and 4 Higher Education series (technical education by course and sex, higher education institutions,
  enrolment in universities and colleges, scholarships). Technical education figures copied into
  several years of the Polytechnic tables are dropped.
- Health: 26 series in 5 categories: diseases (reported cases of selected diseases by atoll and age,
  tuberculosis by status, sex and age, filaria, thalassaemia patients, cases by age, screening and
  results), drug abuse (cases and arrests by age group), health workforce (personnel by category, sex
  and locality; by origin), hospital services (IGMH in-patients, in-patient days, length of stay, bed
  occupancy, out-patients, beds, out- and in-patients by speciality and sex, surgery by type and age,
  dental services, Dhamana Veshi services) and immunisation and family planning (vaccine doses by atoll,
  contraceptive user rate). Disease cases by island (island names lost) and Column N tables are left out.
- Law & Order: 48 series in 7 categories: police cases logged (by type, atoll and island; monthly and
  annual; theft, assault, drug cases, deaths, completed cases), offenders, victims and enforcement
  (detainees, victims by offence and sex, sexual offence victims by age, drugs seized, traffic and
  parking violations, police personnel and spending), courts (cases by court and category, drug court,
  High Court, judges, magistrates by court, human trafficking), prosecution, anti-corruption, corrections
  (prison arrivals and releases by month, persons sentenced) and child and family protection. Column N
  tables, percentage rows and tables whose row headings were lost are left out. Negative or fractional
  values in count series (percent changes read as counts) are dropped, and tables that repeat every row's
  value across all years keep only their latest year.
- Fisheries & Agriculture: 16 series in 6 categories. Fish catch, fresh fish purchased by processors, fish
  prices and fish export volumes are monthly series from the MMA Statistics Database (export products in the
  MMA's order). From the Yearbook: catch by atoll, by species and fishing method, by type of vessel, landings
  by atoll and species, fish production by use, fishing trips by vessel, fishermen and registered farmers by
  atoll, imports of fresh crops also grown locally (kg and MVR, by country; latest table only, since older
  tables mix up the two columns) and uninhabited islands by status. Agricultural trade in Male' market,
  vessels engaged per month and islands leased for agriculture are left out (units unclear or headings lost).
- Tourism: 15 series in 4 categories. Monthly from the MMA Statistics Database: tourist arrivals by
  nationality (region > sub-region > country, in the MMA's order), arrival flights, average stay, bed-nights,
  bed-night capacity, occupancy rate, registered and operational beds and establishments by type, and travel
  receipts (USD million). From the Yearbook: resorts and resort beds by atoll, and tourist establishments and
  beds by island and type. The MMA's daily arrivals by country (from January 2025) are daily values of the same
  arrivals series; countries the monthly figures count under "Other ..." follow the tree. Yearbook tables that
  repeat the MMA series are left out.
- Transport & Communication: 14 series in 4 categories, all from the Yearbook (the MMA has no transport or
  telecom statistics). Air transport: passengers, aircraft movements, cargo and mail by airport (Velana, Gan,
  Hanimaadhoo, Maafaru and the domestic airports), monthly where months are labelled; where a table lost its
  month labels, only the year total is kept (the row equal to the sum of the other twelve). Sea transport: ferry
  passengers in the Greater Malé area, registered vessels by type (to 2015) and dhonis by length and atoll. Land
  transport: registered and newly registered vehicles. Communication: subscriptions (mobile, internet, fixed
  lines), call minutes (older editions published in thousands are converted to minutes), postal mail and
  licensed broadcasters. Airline detail, per-person telecom rates and vehicle/vessel tables whose registered
  and newly registered columns cannot be told apart are left out.
- Electricity & Water: 14 series in 4 categories, all from the Yearbook (the MMA has no utility statistics).
  Electricity: consumption in Malé by type of user (MWh), consumption and sales in Malé by tariff and monthly
  units band, and monthly electricity production and fuel use by island (public sector). From the 2024 figures
  the Yearbook gives kWh and litres instead of thousands; those values are converted so each series keeps one
  unit, and lubrication-oil figures filed in the fuel table are dropped. Water: water distributed (monthly),
  billed consumption and customers by type of user for Malé, Villimalé and Hulhumalé; emergency water supply
  (islands, tonnes, cost); imports of mineral water by country. Lubrication oil (island names lost), emergency
  water by atoll (atoll names lost), tariff rates and percentage rows are left out.
- Money & Banking: 39 series in 7 categories, all from the MMA Statistics Database (the Yearbook tables are
  copies of it). Monetary surveys (depository, central bank, other depository, other financial and financial
  corporations surveys; dollarization ratio) and balance sheets (MMA, banks, other financial corporations),
  each as the MMA's own item tree and order; loans and advances by economic activity for each lender group,
  with the borrower or currency as a second breakdown; deposit and lending rates (average, lowest and highest,
  in local and foreign currency), treasury bill rates, monetary policy rates and the stock exchange index;
  financial soundness indicators; financial access; insurance (balance sheet, financial position, income
  statement, premiums, claims and ratios by class, penetration and density). Values in rufiyaa are shown in
  MVR million and rates in %. Balances take the end-of-year value for a year, flows the year total, rates the
  year average. The FSI underlying series (the figures behind the soundness indicators, on the IMF's FSI basis)
  are their own series: balance sheet, income and expenses (cumulative from January) and memorandum items of
  deposit takers and of insurance corporations, reference interest rates, financial system assets by sector,
  household debt and the Herfindahl index of asset concentration.
- Pension & Social Protection: 22 series in 4 categories, all from the Yearbook. Pensions: beneficiaries by
  scheme and sex, beneficiaries by age (monthly), pension paid out by scheme (monthly and annual). Retirement
  pension scheme: contributions by sector and by industry (monthly), contributing members by sector and sex,
  employers, contributing employees and establishments by industry (monthly), registered employees by type of
  employer and sex, and employees and establishments by size of employer. Health insurance (Aasandha):
  expenditure by atoll, island, in Malé / atolls / overseas, by type of institution and service, and services
  provided. Social protection: government expenditure by scheme (year totals; the monthly rows lost their
  month labels), persons covered by scheme and atoll, electricity subsidy expenditure and meters by atoll.
  Tables whose atoll names were lost, the Malé electricity subsidy table (its years do not match the atoll
  table) and percentage rows are left out.
- Foreign Trade & Balance of Payments: 20 series in 5 categories, all from the MMA Statistics Database (the
  Yearbook tables are copies of it). Balance of payments (analytical and IMF standard presentations, and as %
  of GDP; years not yet ended are shown as projections); monthly exports and imports by commodity, by
  destination / origin, by HS chapter and by sector, and fish exports by product and country, each in the MMA's
  own tree and order; official reserves; external debt (quarterly), central government debt disbursements and
  debt service, external debt as % of GDP and the debt service ratio; exchange rates (monthly averages; the US
  dollar is published daily and is averaged by month) and US dollars per SDR; crude oil price. US dollar values are shown in USD
  million.
- Prices: 5 series in 3 categories. The consumer price index and the inflation rate (change over 12 months)
  for the Maldives, Malé and the atolls, monthly from the MMA Statistics Database, with the full group tree
  (all items, groups, sub-groups and 'excluding' aggregates). From the Yearbook: monthly petrol and diesel
  prices, annual diesel prices (open market and fishermen's rate) and price and quantity indices of selected
  export items. Yearbook CPI and exchange-rate tables (copies of the MMA series) are left out.
- Political Parties & Elections: 10 series in 5 categories, from the Yearbook: presidential election
  voters, votes and turnout by round (the latest table repeats the 2013 results as 2023, so repeated values
  are kept only at their first year), members of parliament by area and sex, the parliament budget and
  expenditure per member, local council members by type of council and sex, councils, members and budgets by
  atoll, expenditure on elections and persons registered in political parties. The ballot-box table (box
  names lost) is left out.
- Human Rights: 2 series from the Yearbook: cases submitted, completed and not completed at the Human Rights
  Commission, and completed cases by the right concerned. The build report lists values where sources disagree, year figures
that do not match their months, and unusual years.

Example queries:

    -- every series about one island
    SELECT s.code, s.full_name FROM series s JOIN islands i ON i.id = s.island_id WHERE i.name = 'Kalaidhoo';

    -- monthly values for 2025
    SELECT p.code, a.name AS place, o.value FROM observations o JOIN periods p ON p.id = o.period_id
    LEFT JOIN atolls a ON a.id = o.atoll_id
    WHERE o.sid = (SELECT sid FROM series WHERE series_id = 'GEO.01.003') AND p.year = 2025 ORDER BY place, p.code;

    -- search
    SELECT s.code, s.full_name FROM series_search JOIN series s USING (code)
    WHERE series_search MATCH 'inflation male' ORDER BY rank LIMIT 10;

Build it yourself: `python3 scripts/build_db.py` → `public/db/statistics.db` (open it with
"DB Browser for SQLite").

### Website pages

The pages are built from the database on every deploy (`scripts/build_pages.py`, run by `scripts/build_site.py`),
so they are never out of date and nothing is typed in by hand:

- `/`: headline figures (`HEADLINES` in the script), the 21 themes, two charts (`FEATURED`), the latest figures.
- `/theme/<CODE>/`: every series of a theme by category, with its latest value and a sparkline.
- `/series/<ID>/`: one series: latest value, chart with frequency, place and breakdown menus and up to five lines to
  compare, the values table, sources (with the MMA terms link where MMA data is used), CSV download.
- `/search/`: search by name, topic or ID. Also `/about/`, `/privacy/` (text in `site/`), `/sitemap.xml`, `/404.html`.

Theme icons: every theme shows an icon on the home page cards, in the sector list and on its theme page. A theme's
own icon is `public/assets/icons/themes/<CODE>.svg`. A new theme without one gets an icon automatically, picked by
keywords in its name and description from `public/assets/icons/library/` (the keywords are in `keywords.json`; a bar
chart if nothing matches), and the build log says which. To choose one, add `icons/themes/<CODE>.svg`. The icons are
from [Lucide](https://lucide.dev) (ISC licence, kept next to them).

Look and behaviour: `public/assets/site.css`, `series.js` (charts), `search.js`.

### Run it on your computer (localhost)

`scripts/local.py` runs the whole site on your own computer, with the forms, home adverts, click counting and the
admin portal working, using Cloudflare's own tool Wrangler. Nothing is sent to the live site.

On Windows (once):
1. Install **Python 3.12** from https://www.python.org/downloads/ (tick **Add python.exe to PATH**), **Node.js LTS**
   from https://nodejs.org and **Git** from https://git-scm.com. Open a new PowerShell window afterwards.
2. `git clone https://github.com/mubaahmohamed/statistics-mv.git`, then `cd statistics-mv`
3. `py -m pip install -r requirements.txt`

Then, each time:
- `py scripts\local.py` builds the site (a few minutes) and starts it. Open http://localhost:8788; the admin
  portal is at http://localhost:8788/admin/. **Ctrl+C** stops it.
- `py scripts\local.py --quick` starts it again without rebuilding (fine after changing only `functions/`).
- `git pull` first to get the latest changes. (Mac or Linux: `python3 scripts/local.py`.)

How it differs from the live site:
- The first run writes `.dev.vars` (kept out of git): Cloudflare's public Turnstile **test** keys, which always
  pass, and `LOCAL_ADMIN`, which signs you in to the admin API as an Admin **on localhost only**
  (`staff()` in `functions/_lib/reports.js`; the live site always goes through Cloudflare Access).
- Adverts, ideas and click counts are kept in a local store in `.wrangler/` (delete the folder to start empty).
- Error reports are GitHub issues, so the form says reporting is unavailable locally. Data imports and deploy
  buttons stay in sample mode. Never put real tokens in `.dev.vars`.

### Cloudflare Pages settings

- Build command: `python3 scripts/build_site.py`
- Build output directory: `dist`
- `requirements.txt` installs `duckdb`, which builds the data downloads at `/warehouse/` (Parquet, CSV, manifest).
  Without it the downloads are left out and the rest of the site still deploys.

### The admin portal's address

The admin portal is served at **https://admin.statistics.mv** by the same Pages project
(`functions/_middleware.js`, which runs only for the paths in `public/_routes.json`). There, `/` is the portal and the
admin API is under `/api/admin/`. On `statistics.mv`, `/admin…` redirects to the admin address and `/api/admin/…`
answers 404, so the portal and its API are only reachable on the address Cloudflare Access protects. The `*.pages.dev`
preview addresses are left as they are (the admin API still refuses any request without an Access sign-in). To use
another address, set the variable `ADMIN_HOST` (and `PUBLIC_HOST` for the public site) and change `ADMIN_URL` in
`scripts/build_pages.py`.

### "Coming soon" mode

Before launch, the site can show only a "coming soon" page (`site/coming-soon.html`). In the Pages project →
Settings → Variables and secrets, add the variable `COMING_SOON` (any value, for example `on`) **for Production
only**, then redeploy. The deployed site is then only that page, at `/` and at every other address, plus the
privacy policy (`/privacy/`) and the admin portal; the APIs keep working. Preview deployments (`*.pages.dev`) don't
have the variable, so they still show the whole site for checking. To launch, delete the variable and redeploy.
The page is always built at `/coming-soon/` too (hidden from search engines), so it can be checked at any time.

### Test site (test.statistics.mv)

`.github/workflows/deploy-test.yml` builds the full site from `main` with `TEST_SITE=1` and publishes it to its own
Cloudflare Pages project, `statistics-mv-test`, on every push to `main`, after each data workflow, and from the
"Run workflow" button. The test copy has a "Test version" strip on every page, no admin portal (`/admin` and
`/api/admin` answer 404), and is hidden from search engines (`robots.txt` and `X-Robots-Tag`). It needs the GitHub
secrets `CLOUDFLARE_API_TOKEN` (Account › Cloudflare Pages › Edit) and `CLOUDFLARE_ACCOUNT_ID`, and the variable
`TURNSTILE_SITEKEY`. In the `statistics-mv-test` project, add the custom domain `test.statistics.mv`, a separate
KV namespace bound as `REPORTS_KV`, and the secret `TURNSTILE_SECRET`; add `test.statistics.mv` to the Turnstile
widget's hostnames.

### Home page adverts and social media links

The admin portal's **Advertisements** area manages two things:
- **Square adverts**, shown as a carousel on the home page: at most three live at a time, in the order set there.
  - An advert is live while it isn't paused and today (Maldives time) is between its dates.
  - It hides when none is live.
- **The Facebook, X, Instagram and LinkedIn addresses**, shown as icons in the footer of every page. An empty one is hidden.

Only Admins (`ADMIN_EMAILS`) can change them; staff can look. Nothing new needs setting up: everything is kept in the `REPORTS_KV` namespace (`promo:*` keys) and served by Pages Functions:

| Path | Who | What |
|---|---|---|
| `/api/promo` | public | the live adverts and the links. Cached for 5 minutes at the edge, and for 10 minutes in each browser. |
| `/api/promo/img/<id>` | public | an advert's picture. The admin portal cuts it to a square of at most 1080 px, under 1 MB. PNG, JPEG or WebP only (checked on the server). |
| `/api/promo/go/<id>` | public | a click: counts it (only from a page of the site, once per visitor and hour, no cookies), then redirects to the sponsor's https address |
| `/api/admin/promo` | Access | read, add, edit, order, pause and delete adverts; save the social links |

After a change, the live site can take up to 10 minutes to show it in browsers that already loaded it.

### Feature ideas (the "Suggest a feature" form)

Visitors suggest new data or features with a form (`public/assets/suggest.js`), opened from **Suggest a feature** in
the footer of every page and on the About page. Ideas are **never published**: they wait in the admin portal's
**Feature ideas** area (`public/assets/admin-ideas.js`), where staff can read them and Admins set a status (New,
Planned, Done or Not now), add a team note or delete them.

| Path | Who | What |
|---|---|---|
| `/api/suggest` | public | sends an idea. Same spam checks as error reports: Turnstile, a hidden trap field, time on the form, at most 2 links, same-site only, 5 an hour per visitor. |
| `/api/admin/ideas` | Access | read the ideas (with the visitor's email, to reply); Admins change the status or note, or delete |

Nothing new needs setting up: it uses `TURNSTILE_SECRET`, `TURNSTILE_SITEKEY` and the `REPORTS_KV` namespace
(`idea:<id>`, and `ideamail:<id>` for an email, kept privately for two years). At most 500 ideas are kept; delete old
ones in the admin portal.

### Error reports (the "Report an error" form)

Visitors report errors with a form on the site (`public/assets/report.js`); they never see GitHub. The form sends the
report to a Cloudflare Pages Function (`functions/api/report.js`), which files it as a GitHub issue titled
`Data error: <ID> <name>` in this repository, with the label `pending`. **A new report is hidden from the site until an
Admin approves it** in the admin portal (Reported errors): an approved report is shown on its series page, under the title,
with its status and the team's replies (`functions/api/reports/`, drawn by `report.js`); a rejected one is never shown.
`/errors/` explains how reporting works; it does not list reports. The form takes text only (no files) and is protected against spam by Cloudflare Turnstile, a
hidden trap field, a minimum time on the form, at most 2 web links and 5 reports an hour per visitor. A reporter's email
is optional and private: it is kept in Cloudflare KV (`contact:<issue number>`, deleted after 2 years), never in the
issue.

One-time setup in Cloudflare (until it is done, the form says reporting is unavailable and gives the email address):

1. GitHub → Settings → Developer settings → Fine-grained tokens: a token for **this repository only**, with
   **Issues: Read and write** and nothing else.
2. Cloudflare → Turnstile: add a widget for `statistics.mv` (mode "Managed"). Note the site key and the secret key.
3. Cloudflare → Workers & Pages → KV: create a namespace, for example `statistics-mv-reports`.
4. In the Pages project → Settings:
   - Variables and secrets: add the **secrets** `GITHUB_TOKEN` (the token from step 1) and `TURNSTILE_SECRET`, and
     the variable `TURNSTILE_SITEKEY` (the site key; the build writes it into the pages).
   - Bindings: add a KV namespace binding named `REPORTS_KV` for the namespace from step 3.
5. Redeploy.

#### Approving reports (the admin portal's moderation queue)

The admin portal (`https://admin.statistics.mv`) → Reported errors has three lists: **Waiting for approval**, **On the site** and **Rejected**. Only an Admin
can approve or reject; Editors can change the status of approved reports and reply. The portal reads and changes reports
through `functions/api/admin/reports/`, which checks the Cloudflare Access sign-in itself. Setup:

1. Cloudflare Pages → the project → Custom domains: add `admin.statistics.mv` (the admin portal's own address).
   Then Cloudflare Zero Trust → Access → Applications: add a self-hosted application for the whole hostname
   `admin.statistics.mv` (no path), with a policy that allows only the site's staff (and 2-step verification). Note its
   **Application Audience (AUD) tag** and the team domain (`<team>.cloudflareaccess.com`).
2. In the Pages project → Settings → Variables: `ACCESS_TEAM_DOMAIN`, `ACCESS_AUD`, `ADMIN_EMAILS` (comma-separated:
   who may approve and reject) and, optionally, `STAFF_EMAILS` (who may only update approved reports).
3. Redeploy. Until this is set up, the portal shows its sample reports.

The same can be done on GitHub: approving is the label `approved` (and removing `pending`), rejecting is the label
`rejected` and closing the issue. On an approved report: the label `confirmed` for Confirmed, `under review` for Under
review, close as completed for Fixed, close as not planned for Not an error. Comments by the repository owner or
collaborators appear on the series page as replies. The site shows changes within 5 minutes (its cache).
**The repository is public**, so a report waiting for approval can be read on GitHub, though never on the site; the
reporter's email is never in the issue. To see a reporter's email: the admin portal, or Cloudflare → KV → the
namespace → key `contact:<issue number>`.
Tests: `node --test tests/*.test.mjs` and `python3 -m unittest discover -s tests -p 'test_*.py'`.

## Rules from the MMA API terms

- The token is personal: do not share it. Anyone else working on the site registers their own.
- Credit the source on every chart (each data file includes an `attribution` field).
- Link to the MMA API Terms of Use on the site (each data file includes a `terms` field).
- Do not state or imply that statistics.mv is endorsed by MMA.

## If something goes wrong

- **GitHub emails you** when the workflow fails.
- "Token rejected" → the secret is missing or wrong, or the token was revoked.
- A series shows "no data returned" → check its ID in `scripts/series.json`.

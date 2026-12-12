# statistics.mv data warehouse: plan

Status: phase 1 (staging) built, 2026-12-10. Later phases are proposals. See section 10.

## 1. Why

Today the data reaches users through one SQLite file (`scripts/build_db.py`), rebuilt on every deploy. All 20
themes are curated (`scripts/curate.py`): source series are folded into 314 consolidated measures, each holding many
places and breakdowns. Source series that curation can't place are left out:

| Source | Collected in `public/data/` | Values |
|---|---|---|
| MMA Statistics Database (`mma_sync.py`) | 4,673 series (51 MB of JSON) | 903,627 |
| MBS Statistical Yearbook + Archive (`mbs_yearbook.py`) | 69,408 series (360 MB) | 417,992 |
| MBS Data Explorer Portal (`mbs_dataportal.py`) | 514 series | 30,008 |
| **Total collected** | **74,595 series** | **1,351,627** |
| **In the database** | 25,957 source series folded into 314 measures; **48,638 left out** | 865,709 |

Only the latest value of each data point is kept. Earlier values survive only in git history.

The warehouse will:

1. hold **every series from every source** in one model, with permanent IDs;
2. keep **every value ever published** (revision history), by source vintage and Yearbook edition;
3. publish **bulk downloads and a query interface** for researchers;
4. run **quality checks** on every build;
5. stay **free and static** (no server), built by GitHub Actions like the rest of the site.

## 2. Technology

- **DuckDB** builds the warehouse in GitHub Actions. It is a single Python package with no server, fast on
  millions of rows, and reads and writes Parquet natively.
- **Parquet** files are what we publish. They are compressed and columnar, and pandas, R, Excel (Power Query),
  Stata, Python and DuckDB can all open them.
- **DuckDB-WASM** in the browser lets the website and researchers run SQL directly on the published Parquet, using
  HTTP range requests, so nothing is downloaded whole.
- **SQLite stays** for the website's search and chunks, but is generated *from* the warehouse, so there is one
  source of truth.
- **Hosting:** Parquet goes on Cloudflare Pages next to the site while every file is under 25 MiB. History files
  and anything larger go to **Cloudflare R2** (free tier: 10 GB stored, no egress fees), under a
  `data.statistics.mv` subdomain.

## 3. Layers

```
 MMA API ─┐                    ┌────────────┐   ┌──────────────────────┐   ┌───────────────────────┐
 Yearbook ┼─► public/data/*.json ─► staging   ├─► core warehouse        ├─► published             │
 Portal  ─┘   (unchanged syncs)  │ (one shape)│   │ (DuckDB star schema) │   │ Parquet, CSV, SQLite,  │
                                 └────────────┘   └──────────────────────┘   │ checks report         │
                       git history of public/data ─► history backfill ─┘     └───────────────────────┘
```

### 3.1 Landing (exists)

The three sync scripts keep writing JSON to `public/data/` exactly as now. No change to the hourly or weekly
jobs.

### 3.2 Staging (new)

One small extractor per source turns its JSON into the same long shape:

| column | example |
|---|---|
| `source` | `mma`, `mbs_yearbook`, `mbs_portal` |
| `source_code` | `mma-410`, `mbs-c6202ee3dd`, `p1a45533ceb` |
| `period_code` | `2025`, `2025-Q3`, `2025-09`, `2019/20` |
| `place`, `member`, `member2` | atoll/island, breakdown item, second breakdown (sex) |
| `value`, `unit`, `flag` | value; `p` = projection/budget |
| `vintage` | the date the source published it (MMA `last_updated_at`, sync date) or the Yearbook edition |

Staging stays faithful to the source: it normalises periods and values but keeps labels as published. Places and
breakdown items are resolved in phase 2, reusing the parsing already in `build_db.py` (`facets`, `title_places`)
and `curate.py` (`place_of`, station and theme rules) rather than rewriting it.

### 3.3 Core warehouse (new): a star schema

**Dimensions.** These are mostly today's reference tables, renamed and given surrogate keys:

| table | grain | from |
|---|---|---|
| `dim_series` | one series, permanent ID (`GEO.01.001`) | `series` + `ids.json` |
| `dim_date` | the one calendar: every year, quarter, month and day (and fiscal year). Every date in the warehouse links here | `periods`, generated |
| `dim_place` | Republic → atoll/city → island/ward (one table, with parent) | `atolls`, `islands`, `reference.py` |
| `dim_member` | breakdown item, with its dimension (sex, country, industry…) | `dimensions`, `members` |
| `dim_theme`, `dim_category` | 21 themes and the topic tree | `themes`, `categories` |
| `dim_source` | source (Yearbook edition and sync vintage are `dim_date` links on each fact) | `sources` |
| `bridge_series_member` | which members a series is about | `series_members` |

**Facts:**

| table | grain | notes |
|---|---|---|
| `fact_observation_history` | series × period × place × member × member2 × **vintage** | append-only; every value ever published; `valid_from`, `valid_to` |
| `fact_observation` | same, latest vintage only | what the site and most users want; a view or a materialised table |
| `fact_conflict` | same point, sources/editions disagree | from the "newest edition wins" rule |

**Series tiers.** `dim_series.tier` is one of:

- `curated`: hand-built measures from `curate.py`.
- `source`: MMA and Portal series as published.
- `raw`: Yearbook rows that are not curated yet.

A source series points to the curated measure it was folded into (`superseded_by`). That way all 74,595 source
series are in the warehouse, including the 48,638 that curation leaves out today, and nothing disappears.
`curate.py` reports only *how many* series it used per theme. Phase 2 makes it record *which* ones.

**Permanent IDs.** `ids.json` keeps covering curated and source series. Raw Yearbook series get IDs in a separate
register (`ids_raw.json`, prefix `RAW.`), so the public ID space stays clean.

### 3.4 Marts (published)

| output | contents |
|---|---|
| `observations/theme=<THEME>/part-*.parquet` | latest values, partitioned by theme |
| `history/source=<SRC>/year=<Y>/*.parquet` | every vintage (on R2) |
| `series.parquet`, `dims/*.parquet` | catalogue and dimension tables |
| `latest.parquet` | last two values of every series (headline tables, "what changed") |
| `csv/<theme>.csv.gz` | the same as CSV for spreadsheet users |
| `statistics.db` + chunks | the website's SQLite, generated from the warehouse |
| `checks/report.json` + page | quality results (section 5) |
| `manifest.json` | file list, row counts, checksums, build time, schema version |

## 4. Revision history

- **Backfill.** Every earlier version of every JSON file is already in git. A one-off script walks
  `git log -- public/data/` and replays each commit's series files through staging. Each value gets the commit
  date (or Yearbook edition) as its vintage. This recovers history back to when the repo started.
- **Going forward.** Each warehouse build compares the new staging data with the previous `fact_observation`. It
  appends only changed or new points to `fact_observation_history`, closing the old row's `valid_to`.
- **Yearbook editions** are history too: each edition's figure for a year is a vintage. That replaces today's
  "keep only the newest edition" loss of information.
- **Size control.** History files go to R2, not git. The repo (already 419 MB of JSON) stops growing faster.

## 5. Quality checks

Run in `scripts/warehouse/qa.py` after every build (built: see section 13). `build.py`'s hard checks fail the build;
the QA report lists everything else for a person to look at.

| check | level |
|---|---|
| Schema, types, primary-key uniqueness, all foreign keys resolve | error |
| Every series has a permanent ID, unit, frequency and theme | error |
| A build drops more than 1% of series or values compared with the last build | error |
| Gaps in regular series (a missing month or quarter) | warning |
| Stale series (no new period when one is due) | warning |
| Months that don't add up to the published year (extends `curate.py`'s `year_checks`) | warning |
| Unusual values (more than 4 robust standard deviations from the series' own history) | warning |
| Large revisions between vintages | warning |
| The same indicator from two sources disagrees (e.g. MMA vs MBS GDP) | warning |
| Unread Yearbook tables (today's `report.json`) | warning |

## 6. Public access ("API")

- **Bulk:** the Parquet and CSV files in section 3.4, with stable URLs and `manifest.json`.
- **SQL in the browser:** a "Query" page on statistics.mv running DuckDB-WASM against the published Parquet,
  with example queries.
- **Per-series JSON:** the existing `public/data/...` files keep working. Add `/api/series/<ID>.json` keyed by
  permanent ID.
- **Later, if needed:** a Cloudflare Worker for filtered queries (e.g. `?series=…&from=2020`). The free tier
  covers 100,000 requests a day.
- **Licensing:** each file carries source attribution and the MMA terms link, as today.

## 7. Code layout

```
scripts/warehouse/
  extract_mma.py, extract_yearbook.py, extract_portal.py   # landing JSON -> staging
  parsing.py            # shared period/place/member parsing, moved from build_db.py
  build.py              # staging -> core (DuckDB), history merge
  backfill_history.py   # one-off: git history -> history facts
  checks.py             # section 5
  export.py             # marts: Parquet, CSV, SQLite, manifest
.github/workflows/build-warehouse.yml   # after each sync; uploads history to R2
```

`build_db.py` becomes a thin step in `export.py`, and `build_site.py` calls it the same way as now.

## 8. Phases

| # | phase | done when |
|---|---|---|
| 1 | **Staging for all three sources**; measure the real row count and size | every JSON file loads; counts match the files; report of what failed to parse |
| 2 | **Core star schema + latest facts**, all tiers; IDs for every series | `fact_observation` holds every series; SQLite for the site generated from it; website unchanged |
| 3 | **Quality checks** + report page | build fails on errors; report published |
| 4 | **Exports**: Parquet/CSV/manifest on Pages (R2 later, with history) | files downloadable; DuckDB query from a laptop works (done 2026-12-10, section 14) |
| 5 | **Revision history**: backfill from git, then incremental | history queryable "as published on date X" (done 2026-12-12, section 15) |
| — | **Figures entered by hand**: CSV/Excel importer | `import_data.py`, corrections kept apart from synced files (done 2026-12-12, section 16) |
| 6 | **Query page** (DuckDB-WASM) and `/api/series/<ID>.json` | researchers can run SQL on the site |
| 7 | **Continue curation** theme by theme (`curate.py`), raw → curated | curated share of Yearbook series reported each build |

Phases 1–3 need no new accounts. Phase 4 needs a Cloudflare R2 bucket and an API token, stored as a GitHub
Actions secret.

## 9. Open questions

1. ~~Why does the current build load only 88 of ~4,670 MMA series?~~ Answered: it is deliberate. Curation folds
   them into consolidated measures, and series it can't place are left out.
2. Should the source series that curation leaves out be visible on the website, or only in downloads?
3. Custom domain for the R2 files (`data.statistics.mv`)?
4. How far back must history go? Git backfill covers only the repo's lifetime. Yearbook editions cover 2004
   onwards.

## 10. Phase 1 results (staging), 2026-12-10

`scripts/warehouse/stage.py` (run: `pip install duckdb && python3 scripts/warehouse/stage.py`, about 20 seconds)
writes `build/warehouse/staging/`, which is not stored in git.

| | MMA | Yearbook | Portal | total |
|---|---|---|---|---|
| series | 4,673 | 69,408 | 514 | **74,595** |
| values | 903,627 | 417,992 | 30,008 | **1,351,627** |
| unreadable files / rejected values | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |

- **Checks passed:** table counts match the files; no repeated series codes; no repeated series + period. Six
  random series match their source files value for value. The reject rules were tested on synthetic bad input
  (missing, text, NaN, unreadable period, year out of range, repeated period).
- **Size:** `observations.parquet` 6.1 MB and `series.parquet` 2.0 MB (zstd). The whole history of every source
  fits easily on Cloudflare Pages. R2 is needed only once revision history grows.
- **To handle in phase 2:**
  - 40 MMA series have no values at all.
  - 540 Yearbook values marked annual are monthly periods (mixed tables).
  - 18 Yearbook values use fiscal years (`2019/20`).
  - Portal series have no publication date, so their vintage is empty until history tracking starts.

## 11. Flows, stocks and averages (added 2026-12-10)

Every series carries an **aggregation method**. The method says how its values turn into a longer period (day → month
→ quarter → year) wherever the warehouse aggregates one (on request):

| method | kind of series | year value | examples |
|---|---|---|---|
| `sum` | flow | total of the months/quarters | arrivals, exports, revenue, GDP, fish catch, rainfall |
| `last` | stock | **end-of-period value** (December / Q4), never a sum | loans, deposits, assets, debt outstanding, exchange rates, registered resorts |
| `average` | level averaged over the period | mean of the months | CPI and other indices, interest rates, temperatures, occupancy |
| `none` | can't be aggregated | only as published, or recomputed from parts | inflation, growth, % change, % of GDP, shares, average stay, loss ratios |

**How a series gets its method** (`scripts/warehouse/aggregation.py`). The first match wins:

1. A hand decision in `scripts/warehouse/aggregation_overrides.json`.
2. Words that settle it anywhere in the text: change, growth, share, % of GDP, "end of period", "(average)".
3. Unit "Index" → `average`.
4. The table and its groups, before the row label. A row of a balance-sheet table (Loans and Advances,
   Assets and Liabilities, … Survey, …outstanding) is a stock whatever its label says.
5. The row label, then its groups, then the table title, against the flow / stock / average patterns.
6. The unit alone (Tourists → `sum`, Beds → `last`, Percent → `average`).

Every series records the rule that decided it (`aggregation_rule`).

**Checked against published figures.** Where a source publishes both the finer and the coarser figure, each
method is tried and compared with what was published. This covers quarterly and annual MMA GDP/GVA, external debt
disbursements and debt service, and Yearbook tables with months and a year. All 38 testable pairs agree, and none
disagree. Exchange rates were settled the same way: MVR per SDR ÷ USD per SDR equals the month's **last** daily
MVR/USD rate in 142 of 142 months, so MMA's exchange-rate table is end of period. "MVR per USD (average)" equals
the mean of the daily rates. The check runs on every staging build and is in `report.json`.

**Coverage today:**

| | sum | last | average | none | unknown |
|---|---|---|---|---|---|
| MMA, monthly/quarterly/daily (4,145) | 1,285 | 970 | 908 | 982 | 0 |
| Portal, monthly/quarterly (307) | 128 | 8 | 57 | 114 | 0 |
| Yearbook, monthly (45) | 29 | 1 | 15 | 0 | 0 |
| Yearly-only series (~70,100) | 35,133 | 7,628 | 2,173 | 5,216 | 19,948 |

The method matters most for series published more often than yearly, and all of those are classified. A
yearly-only series is never aggregated over time. Its method matters only for fiscal years and for checks, so
its unknowns can be filled in gradually.

**Rules for aggregating values (phase 2):**

- The warehouse stores published values only. Months, quarters and years worked out from finer values are
  computed on request (the view `agg_observation`), never stored as facts. Where the source publishes that
  period too, the published value wins and the two are compared (a quality check).
- `sum` and `average` need every sub-period: all 12 months, 4 quarters, or every day of the month.
- `last` needs the final sub-period (December, Q4, the last day). The value is that sub-period's value.
- `none` and `unknown` are never aggregated.
- Curated measures (`curate.py`) already say `year_value: total | average`. Phase 2 maps total → `sum` and
  average → `average`, adds `last` for curated stocks (e.g. Treasury bills outstanding), and checks that each
  measure agrees with the methods of the source series it is built from.

## 12. Phase 2 results (core star schema), 2026-12-10

`scripts/warehouse/build.py` (run: `python3 scripts/warehouse/build.py --rebuild`, about 1½ minutes from scratch)
writes `build/warehouse/core/`: `warehouse.duckdb`, a Parquet file per table (zstd) and `report.json`.

**How it is built.** The core is built from the website's database (the curated measures, with places and
breakdowns already resolved) plus staging (every source series). The website's own build is unchanged. A hard
check makes the curated tier equal to the website's database, value for value, so there is one source of truth
without rewriting `build_db.py`. Generating the site's SQLite *from* the warehouse can come later as a pure
refactor.

**Changes to existing code:**

- `curate.py` records which source series each measure is built from (`sources_used`).
- `build_db.py` stores that as a new table `series_sources`. The website ignores it, and everything else in the
  database is unchanged (checked: same series, IDs, values and members).
- Portal series use the same code everywhere (`mbs-p…`).

**Contents:**

| | |
|---|---|
| `dim_series` | 314 curated measures + 74,595 source series, each with a permanent ID, tier, aggregation method and `folded_into` (the curated measures a source series feeds) |
| `bridge_lineage` | 25,957 links: 25,936 source series feed curated measures; 48,659 feed none (kept, not on the website yet) |
| `fact_observation` | published values only: 2,198,088, plus 19,248 projections the Portal publishes (flag `p`) |
| `agg_observation` (view) | 524,440 months, quarters and years that can be aggregated where the source publishes none, worked out on request |
| `check_aggregated` (view) | 4,779 aggregates that have a published counterpart: 4,488 match (94%) |
| `series_values(id, freq)` (macro) | one series at one frequency: published values, filled in with aggregates (column `origin`) |

**Schema diagram.** [`docs/warehouse-schema.svg`](warehouse-schema.svg) shows every table and view with its
columns, and a line from each key column to the table it links to. It is drawn from the built warehouse by
`python3 scripts/warehouse/schema_diagram.py` (needs Graphviz), so redraw it after a schema change.

**One calendar (`dim_date`).** Changed on 2026-12-10: years, quarters, months and days are one table, and every
date in the warehouse comes from it. That covers an observation's period (`date_id`), the Yearbook edition
(`edition_id`, a year row), the vintage (`vintage_id`, a day row), a series' first and last period
(`first_date_id`, `last_date_id`) and every aggregate. It has every day from 1 January 1911 to 31 December 2062
(55,518 days, 1,824 months, 608 quarters, 152 years), plus the fiscal year 2021/22. Each row has `year_id`,
`quarter_id` and `month_id`: the rows it falls in. A day of May 2025 points to May 2025, 2025-Q2 and 2025. This is
how the aggregation view finds the period to aggregate to. Ids the website's database already uses are kept. A
hard check makes sure every edition, vintage and first or last period is in the calendar. `dim_period` and
`dim_edition` are gone.

**Islands from the official island list.** Added on 2026-12-10. `public/data/reference/IslandList_20211101.csv` is
the island register of 1 November 2021: 1,560 islands. `dim_island` now has every one of them. Each island has:
- its code (`island_code`, LD0001 …) and its name in Thaana script (`name_dv`);
- `category`: residential, tourism, industrial, institutional or uninhabited;
- `sector`, `usage` and the agency responsible;
- whether it is the atoll capital;
- latitude and longitude, in decimal degrees;
- `area_ha`.

The website's 191 inhabited islands and 7 Malé wards keep their ids and all match the list
(`scripts/warehouse/places.py`): by atoll and spelling-tolerant name, or by a short table of spellings where the list
differs (Uligamu = Uligan, L. Gamu = Gan, Addu Meedhoo …). Malé's wards point to Malé, Hulhumalé and Vilimalé. The
other 1,366 islands (342 tourism, 60 industrial, 963 uninhabited, …) are added after them. A hard check fails the
build if a website island is not in the list. One row (Ariyadhoo, A.Dh.) has category "l" in the list, a typo, so
its category is left blank.

**Permanent IDs.** Source series keep the IDs `ids.json` gave them before curation (71,588 + 514 Portal codes
reconciled). The 2,493 that had none now have one in `public/data/ids_source.json` (`SRC.MBS.00001`, …). The
"Assign series IDs" workflow now gives new source series an ID after each sync, and an ID in that file never
changes.

**Aggregation on request.** Changed on 2026-12-10, because every value in the warehouse should be a published value.
Nothing derived is stored. `agg_observation` works out, each time it is queried (about 1½ seconds for everything),
every longer period a series' own published values add up to with its method. It uses the finest complete route:
days, then months, then quarters.

| route | values available (no published value) |
|---|---|
| month → quarter | 413,068 |
| month → year | 96,023 |
| quarter → year | 8,763 |
| day → month | 4,812 |
| day → quarter | 1,538 |
| day → year | 236 |

Example: `SELECT * FROM series_values('TOU.19.04.001', 'Q')` gives tourist arrivals by quarter. A series whose
aggregates match its published values in under half of at least 3 comparisons gets `aggregate_ok = false` and no
aggregates. Spot checks:

- Euro rate 2025 = the December rate (stock).
- MVR per USD (average) 2025 = mean of the months.
- Tourist arrivals 2025 = sum of the months (2,246,516).
- 2026 gets no yearly value yet (only January–October), and no Q4.

**Hard checks, all passed:**

- unique fact keys;
- unique series keys and IDs;
- every fact's series, period, place and member resolves;
- every series has a permanent ID;
- every lineage link resolves;
- curated tier = website database;
- source tier = staging.

**Found by comparing aggregated with published values.** These go to the phase 3 quality report:

- *GDP in US dollars* (`NAC.24.001`) mixes units: quarterly values are in US dollars, annual in millions. Aggregated
  years differ by exactly 1,000,000. Aggregation was switched off automatically. **Bug in `curate.py`.**
- *Pension paid out by scheme* (`PEN.37.003`): the monthly values repeat across years (2014 and 2015 give the same
  total). Aggregation was switched off automatically. **Period-reading bug in the curated pension table.**
- *Disaster incidents* (`ENV.15.001`): monthly sums match the published year in 1 of 3 years. Aggregation was
  switched off automatically. To look at in phase 3.
- *GDP at constant 2019 prices* (`NAC.25.001`): 87% match. The method is right (median difference 0.0003%). A few
  quarters disagree between Portal's monthly GDP and the quarterly accounts (e.g. Fisheries 2023-Q4: months sum to
  1,105, the quarter published is 435).

**Curated measures where `year_value` disagreed with their sources.** These are settled in
`scripts/warehouse/aggregation_overrides.json` (decided 2026-12-10):

| ID | measure | decision |
|---|---|---|
| TOU.22.002 / TOU.22.004 | Beds in operation / Registered beds | `last`: December value (curated said average) |
| TOU.25.001 / TOU.25.006 | Registered / operating tourist establishments | `last`: December value (curated said average) |
| TOU.24.001 | Average stay of tourists | `none`: published years only |
| PRI.18.002 | Inflation rate (change over 12 months) | `none`: published years only |
| TRA.38.001 | Ferry passengers in the Greater Malé area | `sum`: a flow (no rule matched) |

Still open, so not aggregated:

| ID | measure | curated says | sources say |
|---|---|---|---|
| MON.39.003 | Spread between lending and deposit rates | last | average |
| MON.41.004 | Monetary policy rates | last | average |
| TRD.28.004 | External debt as % of GDP | last | none |

`curate.py` still says `year_value: average` for beds and establishments. The website doesn't use `year_value` for
any calculation, so the override is enough. The two can be aligned when `curate.py` is next touched.

## 13. Phase 3 results (quality checks and units), 2026-12-10

**QA script.** `scripts/warehouse/qa.py` reads the core warehouse and writes `build/warehouse/core/qa.json` and
`qa_report.md` (every check, rows found and up to 15 examples). `build.py` runs it after each build. It never fails
the build: the basic integrity checks there already do. Run it alone with `python3 scripts/warehouse/qa.py`.

- **Integrity** (should find nothing): primary keys unique; every key column resolves (generated from the schema
  diagram's key maps, so a new table is covered when it is drawn); the calendar has every day, the right day counts
  and parent links; editions are years and vintages are days; no missing, NaN or infinite values; nothing marked
  published for a period that has not ended; islands in the atoll they are stored with; one capital per atoll;
  `folded_into` matches lineage; every website series has a source. All pass.
- **Data** (leads, not proof): first/last dates, missing units, unit spellings, all-zero series, 0 or 1 among large
  monthly values (missing months), hundredfold jumps and tiny values in website series, the same value in two years,
  series without values, stale "active" series, stray spaces, aggregates that disagree with the published total,
  negative or extreme percentages, header rows read as values (all values are years), website islands that the
  island list does not class as residential.

First run:

| check | found | what it is |
|---|---:|---|
| first-last-date | 4 | source series that start yearly and end monthly |
| unit-missing | 1 | one source (Yearbook): 19,556 series |
| all-zero | 6,661 | blank cells read as 0, mostly Yearbook; 2,017 feed the website |
| placeholders | 446 | e.g. PEN.37.001, TRA.35.x; some are real zeros (COVID months) |
| hundredfold-jumps | 56 | website series; e.g. EDU.37.004 (2012-14 enrolment), COVID tourism |
| tiny-values | 22 | e.g. traffic fines, mineral water imports |
| repeated-years | 492 | e.g. EDU.37.004 2008 = 2011 |
| no-values | 42 | 40 MMA series empty, 2 projections only |
| stale-active | 2 | status is never set for source series |
| stray-whitespace | 7 | 7 names |
| aggregates-disagree | 11 | NAC.25.001, TRA.35 airports |
| negative-growth-or-share | 25 | percent series summed or averaged |
| extreme-percent | 100 | changes from a tiny base; some counts under a % heading |
| years-as-values | 72 | Yearbook header rows stored as data: fixed, see below |
| website-islands-not-residential | 5 | Kandolhudhoo, Vaani, Kadhdhoo, Kaadedhdhoo, S. Gan |

**Units.** `scripts/warehouse/units.py` gives every unit one spelling (`%`, `percent` → Percent; `Rufiyaa` → MVR;
`persons`, `People` → Persons …) and reads the unit of a Yearbook series, whose files have no unit field, from its
row label and table title. `dim_series.unit_rule` says where each unit came from:

| unit_rule | meaning | Yearbook series |
|---|---|---:|
| `label: written` | the row label writes it, e.g. "Value (MVR)", "% share" | 7,892 |
| `title: written` / `title: names a rate` | the title writes it ("in million MVR") or names a rate ("growth rates") | 5,719 |
| `subject: …` | no unit written, but the table counts something ("STUDENT ENROLMENT" → Students) | 36,241 |
| none | nothing clear: left blank rather than guessed | 19,556 |

Coverage: Yearbook 72% (was 0%), MMA, Portal and curated 100%. The rules prefer a blank to a wrong unit: a table
about money, prices, rates, quantities or catches gets no head-count unit, and a table that counts two things
("employees and establishments") takes the unit from the row only. What is still blank is mostly money tables that
do not say MVR or MVR million, fish catch and landings, cargo and mail, electricity, and trade by country.

The aggregation methods do not use the units read from titles: they still use only units as the source publishes
them, so the methods and the 38/38 evidence pairs are unchanged.

**Calendar fix.** The fiscal-year row 2021/22 had no dates. It now spans both years (2021-01-01 to 2022-12-31,
because the dates are not published) and links to the year 2021.

**Year headings read as data (fixed).** In 72 Yearbook series every value was the year of its own period
(2009 = 2009, 2010 = 2010 …): the reader had taken a table's year heading, often a year column repeated on the right
of the table, for a row or column of data. One rule, `is_year_echo()` in `scripts/mbs_yearbook.py`, now catches
them: 2+ values, all whole years 1950-2035, at least half equal to their own period's year (a real column of years,
such as "year of opening", differs from the period and is kept).
- The reader drops such series when it reads a table, so the next Yearbook sync stops writing them
  (`year_headings_dropped` in its report).
- Staging rejects the values already in the data (545 values in 72 series, reason "header row read as values
  (years)" in `rejects.parquet`). The series rows stay, empty, so their permanent IDs and lineage still resolve; QA
  lists them under `no-values` and `years-as-values` finds 0.
- The website was not affected: the 11 that feed HEA.35.008 and LAW.74.003 had been left out by curation, and the
  build's check that the curated tier equals the website database still passes.

## 14. Phase 4 results (public downloads), 2026-12-10

`scripts/warehouse/export.py` writes the warehouse as files the website serves at **/warehouse/**, and
`scripts/build_site.py` runs it on every deploy (after `build.py --rebuild`, which also runs the QA). The site is
hosted on Cloudflare Pages: no new account is needed while each file is under 25 MiB. `requirements.txt` asks the
build for `duckdb`; if it cannot be installed, the downloads are left out and the site still deploys.

| what | files | size |
|---|---:|---:|
| `parquet/<table>.parquet`: every table (facts 2,216,791 rows) | 12 | 13.3 MB |
| `csv/series.csv.gz`: every series, with ID, name, unit, frequency, method, first and last period | 1 | 1.0 MB |
| `csv/website/<THEME>.csv.gz`, `csv/source/<THEME>.csv.gz`: values with names instead of keys | 42 | 19.3 MB |
| `csv/series/<ID>.csv`: one plain CSV per website series, for Excel | 314 | 62.7 MB |
| `load.sql`, `manifest.json`, `index.html`, `schema.svg`, `qa_report.md`, `qa.json` | 6 | |

The largest file is 11.9 MB; the full site build takes under two minutes.

- **The page** (`/warehouse/`) lists every file with rows and size, a data dictionary for every column, the schema
  diagram, the QA summary, and the sources to credit (with MMA's terms of use). The site's footer links to it.
- **manifest.json** gives each file's path, description, rows, columns, bytes and sha256, so scripts can check what
  changed between builds.
- **Query without downloading**: `load.sql` creates DuckDB views over the Parquet files on the website, plus the
  aggregation view (`agg_observation`, `check_aggregated`) and the `series_values(id, freq)` macro exactly as in the
  warehouse. Tested from a fresh DuckDB session: 2,216,791 facts, `series_values('TOU.24.003', 'A')` gives the yearly
  sums of months, and `check_aggregated` has the same 4,747 rows as the warehouse.

Next: R2 is needed only when revision history (phase 5) makes files larger than Pages allows.

## 15. Phase 5 results (revision history), 2026-12-12

Every version of every value is now kept, in the git repository (`public/data/history/`, decided 2026-12-12; R2 only
if it grows too large). `scripts/warehouse/history.py` writes it; `build.py` loads it on every build.

**Event files.** `0000-baseline.parquet` is the first full snapshot (2,216,791 values, 8.9 MB). Each later run writes
`<date>.parquet` with only the values that are new, changed, or gone from the source, so the repository grows only by
what changed (a run with no changes writes nothing). Events are keyed by codes and names that never change
(series ID, period code, atoll code, island list code and name, `dimension=member`), never by the warehouse's internal
numbers, which are renumbered when series or years are added.

**Dates.** A value from a Yearbook edition dates from 1 January of that edition's year (the day an edition was
published is not recorded). Everything else dates from the day it was first seen at a sync; the baseline is
2026-12-12, so "as published on" works from that day on (and back to each edition for Yearbook figures).

**Yearbook editions.** The reader (`cluster()` in `scripts/mbs_yearbook.py`) still uses the newest edition's figure,
and now also writes `revisions` into the series file: each earlier edition's figure that differs from the next newer
one (identical repeats are left out). Staging puts them in a `revisions` table and history.py records each as an
`edition` version. They appear at the next Yearbook sync, which has the cache of all editions.

**In the warehouse and the downloads.**
- `history_event`: every event; `fact_history`: one row per version with `valid_from` and `valid_to` (empty = current);
  `fact_history_keyed`: the same with warehouse keys; `values_as_of(series_id, day)`: a series as published on a day.
- QA: `history-behind` (history.py has not run since the data changed), `large-revisions` (over 10% and over 1),
  `revised-website-series`.
- The downloads include `parquet/history_event.parquet`; `load.sql` creates the views and both macros.

**After each sync.** `.github/workflows/assign-ids.yml` (it already runs after the MMA and Yearbook syncs) rebuilds
the warehouse, runs `history.py` and commits `public/data/history/` with the ID files.

**Backfill (run once, 2026-12-12).** `history.py --backfill` on a full clone. The repo's data history starts on
2026-11-30, and only 10 commits changed `public/data`, on 3 days. The last commit of each day stands for that day (two
commits on one day can't be ordered by date alone). Result: `backfill.parquet`, 1,353,021 events; in all 3,569,812
events, 2,230,183 versions, 2,216,791 current (= `fact_observation`), 11,996 values with more than one version.
Longer history comes from the Yearbook editions at the next Yearbook sync.

## 16. Figures entered by hand (data importer), 2026-12-12

Some figures reach no sync: tables in PDF reports, corrections a source makes in a bulletin, early figures. They are
entered with a template (`public/data/manual/template.xlsx` / `.csv`) and `scripts/import_data.py`; on GitHub, by
uploading the file to `public/data/manual/inbox/` (workflow `import-data.yml`). How to fill it in: README, "Entering
figures by hand".

- **New series** go to `public/data/manual/series/<id>.json` (the Data Portal format; code `man-<id>`, source
  `manual`, attributed to the publisher named on each row). They are on the website (a website ID from `ids.json`) and
  in the warehouse as a source series (`SRC.MAN.nnnnn`), joined by lineage.
- **Corrections** of source series (`correct`, `add`, `delete`, `revert`) go to `public/data/manual/corrections.json`,
  never into the synced files, so the next sync doesn't undo them. `scripts/manual_data.py` applies them as the site
  database and the warehouse staging read the files, so curated website series built from a corrected source series
  change too. `add` only fills a period the source lacks: once the source publishes it, its own figure is used.
  Corrections of a combined (curated) series are refused: the source series it comes from is corrected instead.
- **Checks**: every row (series known, period readable and of the series' frequency, number, a note for every change to
  a source figure, add vs correct, no row twice); one error saves nothing. Each import is logged with the before and
  after values in `public/data/manual/imports.csv`; history records the change on the import day.
- The workflow gives new series their IDs and records history in the same commit, so the site build (which fails
  when a series has no permanent ID) never sees an unnumbered series.

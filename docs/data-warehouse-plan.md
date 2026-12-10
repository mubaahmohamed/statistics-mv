# statistics.mv data warehouse: plan

Status: proposal, 2026-12-10. Nothing in this plan is built yet.

## 1. Why

Today the data reaches users through one SQLite file (`scripts/build_db.py`), rebuilt on every deploy. That file
holds only part of what the syncs collect:

| Source | Collected in `public/data/` | In the database today |
|---|---|---|
| MMA Statistics Database (`mma_sync.py`) | ~4,670 series (51 MB of JSON) | 88 series |
| MBS Statistical Yearbook + Archive (`mbs_yearbook.py`) | ~69,400 raw series (360 MB) | 226 curated series (from ~600+ raw, three themes so far) |
| MBS Data Explorer Portal (`mbs_dataportal.py`) | 514 series | not loaded |
| **Total** | **~74,600 series** | **314 series, 865,709 values** |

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

This reuses the parsing already in `build_db.py` (`norm_period`, `period_row`, `facets`, `title_places`) and
`curate.py` (`place_of`, station and theme rules). It moves that parsing into a module instead of rewriting it.

### 3.3 Core warehouse (new): a star schema

**Dimensions.** These are mostly today's reference tables, renamed and given surrogate keys:

| table | grain | from |
|---|---|---|
| `dim_series` | one series, permanent ID (`GEO.01.001`) | `series` + `ids.json` |
| `dim_period` | year / quarter / month / day / fiscal year | `periods` |
| `dim_place` | Republic → atoll/city → island/ward (one table, with parent) | `atolls`, `islands`, `reference.py` |
| `dim_member` | breakdown item, with its dimension (sex, country, industry…) | `dimensions`, `members` |
| `dim_theme`, `dim_category` | 21 themes and the topic tree | `themes`, `categories` |
| `dim_source`, `dim_edition` | source, Yearbook edition, sync vintage | `sources`, `editions` |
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

A raw series points to the curated series that replaces it (`superseded_by`). That way all ~69,400 Yearbook
series are in the warehouse from day one, curation can keep going theme by theme, and nothing disappears.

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

Run in `scripts/warehouse/checks.py` on every build. Hard errors fail the build; warnings go to the report.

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
| 4 | **Exports**: Parquet/CSV/manifest on Pages, R2 bucket set up | files downloadable; DuckDB query from a laptop works |
| 5 | **Revision history**: backfill from git, then incremental | history queryable "as published on date X" |
| 6 | **Query page** (DuckDB-WASM) and `/api/series/<ID>.json` | researchers can run SQL on the site |
| 7 | **Continue curation** theme by theme (`curate.py`), raw → curated | curated share of Yearbook series reported each build |

Phases 1–3 need no new accounts. Phase 4 needs a Cloudflare R2 bucket and an API token, stored as a GitHub
Actions secret.

## 9. Open questions

1. Why does the current build load only 88 of ~4,670 MMA series? Phase 1 should confirm whether this is
   deliberate filtering or a bug.
2. Should raw Yearbook series be visible on the website, or only in downloads?
3. Custom domain for the R2 files (`data.statistics.mv`)?
4. How far back must history go? Git backfill covers only the repo's lifetime. Yearbook editions cover 2004
   onwards.

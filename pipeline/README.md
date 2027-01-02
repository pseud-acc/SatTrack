# SatTrack data pipeline

Builds the satellite data behind [SatTrack](https://www.sattrackapp.com): it downloads orbital elements from
Space-Track, launch/owner details from GCAT and constellation groups from CelesTrak, models them with dbt on DuckDB, and publishes the two CSV files
the Dash app reads, plus a health page and a data summary report.

- **Runs:** every 6 hours on GitHub Actions ([`pipeline.yml`](../.github/workflows/pipeline.yml); 03:17, 09:17,
  15:17 and 21:17 UTC, D-078); state lives in a
  private S3 bucket ([`infra/`](../infra/aws/README.md)).
- **Unattended and fail-closed:** a stage that fails keeps the last good data; the app never sees a half-built
  database.
- **Documented columns:** every column's definition is quoted from the publisher and cited. Docs site:
  https://pseud-acc.github.io/SatTrack/

## Contents

- [Architecture](#architecture)
- [Directory layout](#directory-layout)
- [What a run does](#what-a-run-does)
- [Outputs](#outputs)
- [Running it](#running-it)
- [Configuration](#configuration)
- [Testing and checks](#testing-and-checks)
- [Data sources and terms](#data-sources-and-terms)

## Architecture

```mermaid
flowchart LR
  subgraph sources[Sources]
    ST[Space-Track<br/>GP elements, boxscore]
    GC[GCAT<br/>satcat, launchlog, orgs, sites, lv, ...]
    REF[pycountry, geonames]
    CT[CelesTrak<br/>constellation groups]
  end
  subgraph run[run_pipeline.py]
    ING[ingestion/<br/>land raw, all VARCHAR]
    DBT[transform/ dbt<br/>staging, intermediate, marts]
    REP[scripts/<br/>health, summary, app CSVs]
  end
  subgraph store[DuckDB files]
    BUILD[(sattrack_build.duckdb)]
    LIVE[(sattrack.duckdb)]
    OPS[(sattrack_ops.duckdb<br/>Elementary + audit)]
  end
  ST & GC & REF & CT --> ING --> BUILD
  BUILD --> DBT --> BUILD
  BUILD -- swap on success --> LIVE
  DBT -. results .-> OPS
  LIVE --> REP
  REP --> APP[app/satcat_tle.csv<br/>app/last_data_update.csv]
  APP --> S3[(S3 app/)] --> HEROKU[Dash app on Heroku]
```

On GitHub Actions the run is wrapped by [`infra/state/sattrack_state.py`](../infra/state/sattrack_state.py):
`pull` downloads the last committed DuckDB files from S3 before the run, and `push` promotes the new ones
(and the app CSVs) only when the run succeeded. The app reads `app/current.json`, which names the exact object
versions of a matching pair of CSVs.

## Directory layout

| Path | What |
|---|---|
| `run_pipeline.py` | The entry point: runs every stage in order (below) and writes the run log |
| `ingestion/sattrack_ingest/` | Python package that fetches each source and lands it raw (`extractors.py`, `celestrak_groups.py`, `raw_writer.py`), the shared CelesTrak HTTP client (`celestrak.py`), Space-Track credentials (`credentials.py`), the audit tables (`audit.py`), the run log (`runlog.py`), paths (`config.py`) |
| `ingestion/tests/` | pytest suites for credentials, audit flags and the run log |
| `transform/` | The dbt project: models, tests, macros, analyses, docs. See [transform/README.md](transform/README.md) |
| `scripts/` | Report builders run after dbt: `build_health_page.py`, `build_data_summary.py`, `export_app_csvs.py`; the close-pass screen `screen_close_passes.py` (stage 4a, D-097), the close-pass history `close_pass_history.py` (re-screen and day files, stages 4a2 and 4a3, D-111) and its one-off backfill `close_pass_backfill.py` (days from 16 Nov 2026 and the predictions since 18 Dec, run only by `.github/workflows/close-pass-backfill.yml`), the owner's one-off `data_copies_backfill.py stage` (D-122's "before v1" day copies staged from the 30-day `app/` versions, admin profile) and its distance ranges `close_pass_error.py` (D-099, from the measured table `prediction_error`, kept in the bucket and pinned in `reference/files.json`: D-136); the prediction-error test bench `analysis/prediction_error.py` (D-099, run by hand); `celestrak_fetch.py` (the on-demand analysis download, `.github/workflows/celestrak-fetch.yml`); docs helpers `build_docs_registry.py`, `codegen_contracts.py`, `erd/` (docs-site diagram) |
| `docs/column_definitions/` | The sourced column definitions (review copy); `scripts/build_docs_registry.py` turns them into the dbt doc blocks in `transform/docs/columns/` |
| `pyproject.toml`, `uv.lock` | One uv project, four environments (dependency groups), below |

The pipeline is separate from the app: its packages never reach Heroku (`.slugignore` drops `pipeline/`).

## What a run does

`run_pipeline.py` works on a **copy** of the live database and only replaces the live file at the end.

| # | Stage | What happens | On failure |
|---|---|---|---|
| 1 | Working copy | Copies `sattrack.duckdb` to `sattrack_build.duckdb` | — |
| 2 | Ingest | Space-Track (GP + boxscore, and its TIP re-entry forecasts, appended by message ID: D-076), GCAT (9 TSV files, its code labels and its phase status codes; its people tables and auxiliary catalogue in a stage of their own, D-156), pycountry, geonames and CelesTrak's constellation groups are landed unchanged into `raw_*` schemas, each with load metadata; every call is logged to `audit.ingestion_call`. A copy of each raw table goes to `raw_history/` (Parquet, 90 days) | The dbt unit that needs the source is **held**; CelesTrak, the reference files and GCAT's people tables and auxiliary catalogue never hold a unit (they keep their last copy) |
| 2a | Orbit history | The GP element sets not kept before (by `GP_ID`) are written once, typed, to `orbit_history/`, the single historical record; `ingest_state.orbit_history_seen_gp_id` holds the last stored landing's GP_IDs (D-087 part (a); no warehouse copy or mart since 14 Dec 2026) | A warning; holds no unit. The next run keeps the same sets again |
| 2b | Source freshness | `dbt source freshness`, recorded in `audit.source_freshness` | Warn only |
| 3 | dbt build | Two **swap units** in order: `tracking` (GP elements and re-entry forecasts → `marts_tracking`; the orbit history store is not read by dbt), then `enrichment` (GCAT + reference data → `marts`). Each is `dbt build --selector <unit>`, so its models and tests run together | A failing unit is held; enrichment is held whenever tracking fails |
| 4 | Publish | A held unit's marts are restored from the live file, so it keeps its last good build | — |
| 4a | Close passes | `scripts/screen_close_passes.py --stage` (D-097): SatTrack's own SGP4 screen of the next 24 hours, every pair of low-orbit objects in the objects dataset (read through the export's own objects analysis, so exactly what the app shows), in 4 parallel worker processes, each pass with its distance range from the measured prediction errors (D-099); stored in the warehouse as `screen.close_pass` and `screen.close_pass_run` in one transaction, which also appends the passes to the history's `screen.close_pass_prediction` (D-111, with the GP pull time). No new download | A warning; holds no unit. The stored screen copied from the live file (the last good one) is kept; the screen is stopped past its 20-minute budget |
| 4a2 | Close-pass re-screen | `scripts/close_pass_history.py rescreen` (D-111): re-screens the span from where the last re-screen ended to 18 hours before the run (normally 6 hours; catch-up up to 48 hours in 24-hour sub-windows, older spans recorded as gaps) with each object's earliest element set dated after the span (the orbit history store's recent months, prefetched by `pipeline.yml`, and this run's pull), re-checks shown predictions it no longer finds, stores `screen.close_pass_rescreen*` and `screen.rescreen_covered_until` per sub-window in one transaction. No new download | A warning; holds no unit. The stored history is unchanged (a skip or a budget failure only adds its run row); the next run catches up. 20-minute budget, 25-minute process timeout |
| 4a3 | Close-pass history days | `scripts/close_pass_history.py days` (D-111): one file per UTC day not yet frozen, prediction and re-screen paired, written to `DATA_DIR/app_close_pass_history/` and recorded in `screen.close_pass_history_day` (never deleted; the index dataset) | A warning; the published day files stay |
| 4b | Orphan cleanup | Drops tables and views of models that were renamed or removed, and `raw_*` tables no source declares (then any empty `raw_*` schema) | — |
| 5 | Swap | Renames the build file over `sattrack.duckdb`; records row counts and the run in `audit.*` | — |
| 6–8 | Reports | Health page, data summary, app CSV export (the CSVs, the browser datasets and the stored close-pass screen). Each one keeps its last good output on error | Never fails the run |

The run's result is `ok` (both units published), `warn` (one unit held, or a stage warned) or `error` (no unit
published). Exit codes: `0` for ok/warn, `1` for error, `3` when a local run is refused (see the guard below).

Source limits are built in: a landed copy younger than its limit is reused instead of downloaded again
(Space-Track GP 55 minutes, boxscore 23 hours, GCAT 20 hours, CelesTrak groups 20 hours). With a run every 6 hours
(D-078) that means GP and TIP on every run, and boxscore, GCAT and CelesTrak on one run a day each (the first run to find
the copy old enough, then the same run every day); the other three runs reuse the landed copies and rebuild from
them. Space-Track's TIP
forecasts are asked for at most once in 55 minutes, judged from the call log, because their table only changes when
a new message arrives; a TIP problem is a warning on the stage and keeps the messages already landed.

**CelesTrak constellation and system groups** (D-026, D-047, D-008, D-039, D-040). `sattrack_ingest/celestrak_groups.py`
downloads CelesTrak's GP index page and the 17 groups listed in `sattrack_ingest/config.py` (constellations, satellite
systems, the hosted `sarsat` and `sbas` groups, and `stations`; every other group is excluded), as CSV with gzip, 5 seconds apart, only on GitHub's runners. Any non-200
response (301 included) or a body that isn't the expected CSV stops the download at once with no retry, is recorded in
`audit.source_refusal` (ops DB), and blocks every CelesTrak request for 20 hours; the policy's 15-minute pause after a
5xx is covered. Tables are replaced only when the index and every group arrive and parse, so a refusal or a layout
change keeps the last good copy; a first run with nothing to keep creates empty tables (the constellation and CelesTrak system fields are then empty).
Constellations and satellite systems combine these groups with GCAT's programme family and a small ad-hoc seed of
sourced definitions CelesTrak lacks (`transform/seeds/manual_satellite_grouping.csv`, D-047).
The stage reports `skipped` with the reason and never fails the run. A refusal that lasts 3 days shows as the
`celestrak` source's freshness warning (emailed, D-037); a group CelesTrak lists that the config doesn't know is a
warn-severity dbt check (`assert__stg__celestrak__gp_group_index__groups_in_config`); a GCAT mission category code that
no purpose group names is another (`assert__int__jsr__satellite_status__mission_categories_in_purpose_group`, D-088). The shared HTTP rules live in
`sattrack_ingest/celestrak.py`, for SupGP (plan 4.2) to reuse. After 3 consecutive failed Space-Track logins,
runs stop trying to log in, so an unattended job can't get the account locked, and keep the last good tracking
data until the counter in `audit.login_state` (ops database) is reset by hand.

**US satellite filings** (D-140). `sattrack_ingest/fcc_notices.py` (stage `ingest:fcc`, last, holding no unit) reads the US regulator's (FCC)
numbered documents on from the last one found and keeps the text of its satellite notices in `raw_fcc.notice`; `raw_fcc.read_progress`
says how far it got. One request at a time, at most 500 numbers or 8 minutes a run: every run while it catches up on 2026 (about a week), then
once a day. A failure keeps what was read; a refusal stops requests for 20 hours. All checks on this data warn, never fail.

**US satellite filings from the FCC's filing system** (D-146). `sattrack_ingest/fcc_icfs.py` (stage `ingest:fcc_icfs`, just before the
notices, holding no unit) reads the FCC's own list of satellite filings (ICFS), 100 a page, newest first, into `raw_fcc.icfs_filing`, one row
per file number, replaced when read again; `raw_fcc.icfs_read_progress` says how far it got. The FCC publishes no terms for the address, so:
at most 6 requests a run, 10 seconds apart, never retried; the FCC's allowance header is obeyed; a refusal stops requests for 20 hours and is
never worked around. Every run reads the newest page; the rest of the run walks the older pages, every run until the history has been read
once (15 runs, about four days), then once a day (each old filing about every 15 days). A page whose shape changed stores nothing. The file
number joins it to the notices in `int__fcc__application_request`; the two sources' fields are kept apart (`icfs_` for the filing system).

**Reference files for the Passes page** (D-082, amended 8 Dec 2026). `sattrack_ingest/reference_data.py` (stage
`ingest:reference`) brings three public-domain files, each a fixed version pinned in `config.py` (`REFERENCE_FILES`:
version, an HTTPS address that names it, SHA-256), into the warehouse table `reference_data.source_file`: IANA's
tzdata (`data.iana.org`), Natural Earth's populated places (its repository's release tag on `raw.githubusercontent.com`)
and NOAA's World Magnetic Model (`www.ncei.noaa.gov`). A pin already stored with the same version, address and hash
makes no request, so each file is downloaded once; a network error, a wrong hash or a file its transform can't read
keeps the stored copy and makes the stage `warn`. The export (step 8) turns them into the datasets `zones`, `places`
and `wmm` (docs/app-data-contract.md). Upgrading one is a pin change in `config.py`.

## Outputs

Everything is written under the data folder (`SATTRACK_DATA_DIR`, default `pipeline/data/`, git-ignored):

```text
<data dir>/
├── warehouse/
│   ├── sattrack.duckdb          live database: raw_*, staging, intermediate, marts, marts_tracking, reference_data
│   ├── sattrack_build.duckdb    the run's working copy (renamed over the live file at the end)
│   └── sattrack_ops.duckdb      permanent: Elementary results + audit.* run history
├── raw_history/<schema>/<table>/<run_id>.parquet    raw copies, kept 90 days
├── orbit_history/spacetrack_gp/year=YYYY/month=MM/<run_id>.parquet   each GP element set once, typed; never pruned (D-087)
├── app/
│   ├── satcat_tle.csv           one row per tracked satellite with its element set (OMM + TLE; what the app plots)
│   ├── last_data_update.csv     freshness rows: SpaceTrack_GP, GCAT
│   ├── objects.json.br / .gz    the browser's objects dataset, pre-compressed (docs/app-data-contract.md); schema 5
│   │                            adds GCAT's size and an estimated standard magnitude for the Passes page (D-084)
│   ├── object_detail.json.br / .gz, reentries_recent, reentry_summary, reentry_launch_cohorts, reentry_predictions, groupings (.json.br / .gz)
│   │                            the other datasets; the three re-entry ones are optional (D-064)
│   ├── zones, places, wmm (.json.br / .gz)   the Passes page's reference datasets (optional, D-082)
│   ├── close_passes (.json.br / .gz)   the stored close-pass screen (optional, D-097; the last good one when a run's screen fails)
│   ├── close_pass_history_index (.json.br / .gz)   one record per close-pass history day (D-111; never drops a day)
│   └── manifest.json            rows, SHA-256 and as-of dates of every file above
├── app_close_pass_history/YYYY-MM-DD.json.br / .gz   close-pass history days changed this run (D-111); uploaded
│                                         to app/close_passes/history/ before the app pointer
├── health/health.html, health.json      pipeline health page
├── reports/data_summary.html            data summary dashboard (dbt Charts)
└── logs/YYYY/MM/DD/<run_id>.log         run summary: command, stage results, mart row changes
```

In production the same files are kept in S3 (`warehouse/`, `app/`, `reports/`, `raw_history/`, `orbit_history/`, `logs/`); the
run log goes to S3 only, never to the public Actions log. The workflow's last step prints a short public run report
(result, stage statuses, names of checks not passing, data dates) and fails the job on any problem, so GitHub
emails the owner: see `.github/scripts/pipeline_report.py`.

## Running it

In production nothing needs running by hand: the workflow is dispatched every 6 hours (or from Actions →
*sattrack-pipeline* → *Run workflow*, with `dry_run` to run without committing anything).

### Setup

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12. From `pipeline/`:

```bash
uv sync                          # the `pipeline` environment: dbt-oss 2.0.8, DuckDB 2.0, ingestion
cd transform && uv run dbt deps --profiles-dir . && cd ..    # dbt packages (dbt_utils, elementary, ...)
```

The four environments in `uv.lock` are mutually exclusive, so each gets its own folder:

| Group | Used for | Install |
|---|---|---|
| `pipeline` | ingestion, dbt build, health page, app export | `uv sync` (default) |
| `charts` | data summary dashboard (dbt-charts) | `UV_PROJECT_ENVIRONMENT=.venv-charts uv sync --only-group charts` |
| `docs` | docs-site ERD (dbterd) | `UV_PROJECT_ENVIRONMENT=.venv-docs uv sync --only-group docs` |
| `bouncer` | dbt-bouncer and the pytest suites (needs DuckDB < 2) | `UV_PROJECT_ENVIRONMENT=.venv-bouncer uv sync --only-group bouncer` |

### A local run

```bash
export SATTRACK_DATA_DIR=/path/outside/the/repo     # private: holds the warehouse and outputs
export SPACETRACK_USER=... SPACETRACK_PASS=...      # e.g. from a git-ignored .env.sh
uv run python run_pipeline.py                       # add --quiet for a one-line summary
```

A local run calls Space-Track for real and counts against its limits. Once the scheduled run is live, an
empty file named `remote_live` in the data folder makes local runs refuse to start (exit 3) unless
`--allow-local` is given. For local work on the app or the models, download a copy of the state instead:
the app runs from `tests/app_data/` or a downloaded `app/` folder (see the root README).

### dbt on its own

To iterate on models against an existing warehouse copy (no downloads), see
[transform/README.md](transform/README.md#running-dbt).

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `SATTRACK_DATA_DIR` | `pipeline/data` | Data folder (warehouse, outputs, logs) |
| `SPACETRACK_USER`, `SPACETRACK_PASS` | — | Space-Track login for local runs |
| `SATTRACK_SPACETRACK_SECRET_ID` | — | AWS Secrets Manager secret (ARN) with the login; the only source in CI |
| `SATTRACK_CREDENTIAL_SOURCE` | — | `secretsmanager` to ignore env-var credentials (always the case in CI) |
| `SATTRACK_DBT_BIN` | `dbt` | dbt executable |
| `SATTRACK_REPORTS_PYTHON` | — | Python of the `charts` environment; without it the data summary is skipped |
| `SATTRACK_RAW_HISTORY_DAYS` | `90` | Raw-history retention |
| `SATTRACK_QUIET` | — | `1` = `--quiet` |
| `SATTRACK_ALLOW_LOCAL` | — | `1` = `--allow-local` |
| `SATTRACK_TRIGGER`, `SATTRACK_GIT_SHA` | `manual`, — | Recorded in `audit.pipeline_run` (set by the workflow) |

Credentials are never logged; error text in logs and audit tables is scrubbed of URLs, tokens and paths.

## Testing and checks

Every pull request runs these in CI ([`pipeline-checks.yml`](../.github/workflows/pipeline-checks.yml)), with no
data or secrets needed:

```bash
# from pipeline/, in the bouncer environment
.venv-bouncer/bin/python -m pytest ingestion/tests -q -p no:cacheprovider
cd transform
../.venv-bouncer/bin/python -m pytest bouncer/tests -q -p no:cacheprovider
dbt parse --profiles-dir .                                   # pipeline environment
../.venv-bouncer/bin/dbt-bouncer --config-file bouncer/dbt-bouncer.yml
```

(On Windows the environment's executables are under `Scripts\` instead of `bin/`.) Each run also executes the
dbt data tests and Elementary checks inside `dbt build`; their results are on the health page.

## Data sources and terms

| Source | Data | Terms |
|---|---|---|
| [Space-Track.org](https://www.space-track.org/) (USSPACECOM) | GP orbital elements, SATCAT fields, country boxscore | Basic SSA data; credit "USSPACECOM via Space-Track.org"; public element sets must not be used for conjunction assessment |
| [GCAT](https://planet4589.org/space/gcat/) (J. McDowell) | satellite, launch, organisation, site and launch-vehicle catalogues | Credit GCAT (J. McDowell) |
| [pycountry](https://pypi.org/project/pycountry/) | ISO 3166 countries | LGPL-2.1 |
| [GeoNames](https://www.geonames.org/) via geonamescache | cities, countries | CC BY 4.0 |
| [IANA Time Zone Database](https://www.iana.org/time-zones) | time zones' principal places (`zones`) | Public domain |
| [Natural Earth](https://www.naturalearthdata.com/) | populated places (`places`) | Public domain; credited on the Sources page |
| [NOAA NCEI World Magnetic Model](https://www.ncei.noaa.gov/products/world-magnetic-model) | magnetic field coefficients (`wmm`) | Public domain (US Government work) |
| [CelesTrak](https://celestrak.org/) (Dr T.S. Kelso) | constellation, satellite system and space station group lists (GP groups) | [Usage policy](https://celestrak.org/usage-policy.php); credit "Constellation groups: CelesTrak (Dr T.S. Kelso)" wherever shown (D-026) |

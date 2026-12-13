# SatTrack improvement plan

> **For Claude Code.** This is the working improvement plan for SatTrack (`pseud-acc/SatTrack`). Work through phases in order unless told otherwise. Each phase is planned at **10 to 15 hours a week** of the owner's time (revised on 12 Dec 2026 from about 5); treat each numbered task as roughly one PR. Read the "Working rules" before starting any task.

---

> **Revised 2026-11-18** with the roadmap review of 17 Nov 2026: Phase 0 updated (0.2 done, 0.3 and 0.4 added), corrections on six-digit catalogue numbers, the Cesium spike moved straight after 2.1, a +25% buffer on Phases 3 and 6, new tasks 5.4 and 7.2, and Phase 7 reordered.

## Status at 12 Dec 2026

Checked against the pull requests merged to `main` up to #155 (open: #154, the fleet purpose groups, D-088; #156, a version per visible pull request, D-089; and this revision). Each task below carries its own mark.

| Phase | Done | Open |
|---|---|---|
| 0 Housekeeping | 0.1, 0.2, 0.3, 0.5, 0.6 | 0.4 (owner to confirm the non-repo items) |
| 1 OMM propagation | all | none |
| 2 Data contract + filter spec | 2.1, 2.2, 2.3 | 2.4 (AG Grid list view) |
| 3 Cesium migration | 3.1, 3.2, 3.3a to 3.3c, 3.4, 3.4b, 3.4c, 3.8, 3.10, 3.12 to 3.18 (3.14 less its popovers), 3.5's time controls and view switch (PR #131), 3.6 (the Plotly removal, PR #132, D-080; the enforced CSP, PR #167), 3.9's search, 3.20 (fleet purpose groups, PR #154, D-088 Accepted), 3.7 (licence AGPL-3.0-only with a CLA, PR #165, D-036) | 3.5 (the rest of the share link, phone bottom sheet; camera presets moved to 7.22), 3.9 (Save image), 3.14b (groupings dataset), 3.19 (look refresh, with the seven-tab menu; added 12 Dec 2026); 3.11 moved to Phase 7 (day and night in 3.19, shadow dimming as 7.21) |
| 4 Freshness & SupGP | 4.1's schedule, gate and app reload (PRs #108, #128); the 6-hourly schedule is live (scheduler stack applied 10 Dec 2026); the visitor-facing wording (PRs #152, #155) | 4.2, 4.3; the rest of 4.4 |
| 5 Detail enrichment | 5.4, 5.5; most of 5.2 through 3.4 | 5.1, the rest of 5.2, 5.3 (optional) |
| 6 Plain-English query | none | all (widened on 12 Dec 2026 to the "Search or ask" box with three kinds of answer, then rebuilt on two new foundation tasks, the semantic layer 6.0a and the page index 6.0b; needs re-estimating) |
| 7 Backlog | 7.5b; 7.5's data and Explore views; 7.1's Passes page, Look now, Replay, all-satellites passes, Natural Earth place names and size-based brightness order (PRs #133, #140 to #145); 7.2 (inside the Passes page, PR #133) | 7.1's McCants magnitudes and "Next visible from <place>" on the tracker card; 7.5's tracker mode, details-panel line and CSV download; 7.3 (orbit history: decision record D-087 merged in PR #151, Proposed; the archive for the backfill is downloaded and complete), 7.4, 7.6 (close approaches: in scope, not scheduled), 7.7, 7.8; 7.9 to 7.19 (added 12 Dec 2026, none started); 7.20 to 7.22 (added 13 Dec 2026, none started) |

**13 Dec 2026:** owner decided to close phases 0–3 once the look refresh merges; remaining: 0.4 confirmations, 2.4 AG Grid, 3.5 share link, 3.6 CSP enforce, 3.9 save image (3.7 licence done, D-036), 3.14b groupings dataset.

The hour totals in "Timeline" below were last reconciled on 28 Nov 2026 and are not recomputed here.

**Added 12 Dec 2026 (owner's choices):** the look refresh as 3.19, with its seven-tab menu; the fleet purpose groups as 3.20 (pipeline); eleven new backlog items, 7.9 to 7.19 (the last two are the watchlist and the classroom pack); the "Search or ask" box and three kinds of answer in Phase 6; and more scope on 7.3 (orbit history per satellite, D-087), 7.5 (re-entry uncertainty on the globe) and 7.6 (close approaches: now in scope, not yet scheduled). None is started, and none is in the hour totals. Their sizes are first estimates, not scoped: S is about a day, M a few days, L a week or more.

**Order (owner, 12 Dec 2026):** the look refresh (3.19, app) and the satellite lifecycle mart (pipeline; D-086, PR #149, Proposed) are built in parallel. The backlog items that read the lifecycle mart (7.13, 7.15) wait for it.

**13 Dec 2026:** the satellite lifecycle mart is built (`fct__satellite_lifecycle`, branch `chore/lifecycle-mart`; D-086 stays Proposed until the owner accepts it). 7.13 and 7.15 can build on it once it merges; the mass totals (pipeline part) are stacked on it.

**Direction (owner, 12 Dec 2026, later the same day):**
- **The look refresh has no fixed date.** Owner: "as this is a refresh, I'd prefer to get it right rather than rush decisions im not satisfied with". Preview rounds continue until the owner is satisfied; only then is it split into pull requests (3.19).
- **The bet that makes SatTrack one of a kind** is three data features together: orbit history per satellite with decades of backfill (7.3), re-entries shown with honest uncertainty (7.5, 7.5b) and pages built to be cited (7.16), all "accessed via an intuitive self serve AI tool that reaches out into the app" (Phase 6). So Search or ask is the front door to those features, not a last extra: its foundations (6.0a, 6.0b) are built alongside them, and each new feature arrives with its metrics and page entries defined.
- **Close approaches (7.6)** have a quality bar: see 7.6.
- **Hosting.** Until 12 Dec 2026 the live app ran on Heroku's Eco plan: 512 MB, asleep after 30 minutes without visitors, so the first visit after that waited for it to start. On 12 Dec 2026 the owner moved it to **Basic** ($7 a month, never sleeps, the same 512 MB). D-069 measured 449 of 512 MB in use. Heroku's published prices (pages read 12 Dec 2026, undated) for more memory: Standard-2X $50 a month (1 GB), Performance-M $250 (2.5 GB). Orbit history, fleet scorecards and close approaches add per-object data that cannot all sit in memory; a move to more memory is the owner's call when one of them needs it.

## Where we are (baseline, v2.1.0 + 17 Nov 2026)

- **Pipeline** (`pipeline/`): Space-Track GP + GCAT ingestion → dbt on DuckDB → app CSVs via `pipeline/scripts/export_app_csvs.py` and `transform/analyses/app_export/app__satcat_tle.sql`. Ran **once daily** at the baseline (EventBridge, 03:17 UTC, `infra/aws/sattrack-scheduler.yaml`); every 6 hours since 10 Dec 2026 (4.1, D-078).
- **Marts**: rich, tested descriptive model (`fct__satellite_master`, org/launch/geography dims and bridges, uncertainty flags, source lineage). Tracking mart `fct__gp_elements` holds mean elements + TLE lines.
- **App** (`app/`): Dash + Plotly. Positions computed **server-side** with `sgp4` from TLE lines (`app/helper/helper__satellite_position.py::compute_satloc`), refreshed by `dcc.Interval` (3D every 20 s, 2D every 3 s). Export scope is **payloads only**. Hosted on Heroku.
- **Delivery**: PR checks (Heroku-identical build, pipeline tests + dbt checks) required on `main`; deploy to Heroku on merge when app files change; the app reads the private S3 bucket's `app/` folder at start-up.
- **3D traffic**: responses compressed and position-only patches on refresh (28.7 MB → 0.31 MB per 3D refresh, PR #37). A stopgap that Phase 3 retires.
- **Legacy pipeline** (`src/`, `dat/`, root `run_pipeline.py`): removed in PR #30.

## Target state

1. Positions from **OMM** fields (6-digit catalogue numbers safe), with **SupGP** preferred where available, refreshed several times a day.
2. **CesiumJS** globe with smooth, client-side real-time propagation, one viewer for 3D and 2D, and payloads + rocket bodies + debris.
3. A deep satellite detail panel: physical detail (bus, shape, dimensions, power, payload, equipment) alongside SatTrack's multi-org roles, uncertainty and lineage.
4. **Plain-English query** from one "Search or ask" box on every page, which compiles to a validated spec (never raw SQL) and answers with a link into the site, an event list or a data summary; the interpretation is shown and editable, with an eval suite in CI.

## Capability plan

Where SatTrack is today in each area, what it should do, and the work to get there. Hours are rough estimates of the owner's time.

| Area | SatTrack today | Target | Work | Phase | Est. h |
|---|---|---|---|---|---|
| Multi-org ownership (owners, manufacturers, launch agencies, with roles) | Bridge tables, role + order, split rules | All co-owners and roles visible per satellite | Show them in the detail panel | 5.2 | incl. |
| Data quality & lineage | Uncertainty flags, `_source` columns, date precision, link method | Visible to users | Data-quality section in the panel; caveats in plain-English answers | 5.2, 6.3 | incl. |
| Launch context | Vehicle family/capacity/thrust, site coords, nearest city, org/site dates | Visible per satellite | Site map pin, launch section in the panel | 5.2 | incl. |
| Documented, tested data model | dbt docs site, model-health tests, contracts | Keep | Reuse the docs as context for plain-English query | 6 | — |
| Core identity & orbit summary | Names, IDs, apogee/perigee, inclination, period, RCS, orbit class | Keep | — | — | — |
| Mission, purpose, status | GCAT-based, tested status model | Status with its source | Show the status source and "stopped transmitting" vs "stopped operating" | 5.2 | incl. |
| Element source / accuracy | Space-Track GP only | Most accurate set per object | Ingest SupGP, precedence rule, show the source | 4.2–4.4 | 8 |
| Data freshness | Daily run at the baseline; a run every 6 hours since 10 Dec 2026 | Several runs a day | Multi-run schedule, GP-only mode, hot reload | 4.1 | 4 |
| Six-digit catalogue readiness | TLE-line propagation; works today via Alpha-5 TLEs (1,492 GP objects above 99,999 on 16 Nov, all 1,040 such app payloads parse) but Alpha-5 stops at 339,999 and SupGP is OMM-only | Propagation from OMM | Switch to OMM | 1 | 8 |
| Object coverage | Payloads only in the app (19,721 of 32,672 GP objects on 16 Nov) | Payloads, rocket bodies and debris | Widen the export, UI toggles | 2.1, 3.3 | 2 |
| 3D/2D visualisation | Plotly, server-side propagation every 3–20 s | Smooth WebGL globe, propagated in the browser | Cesium viewer + Web Worker propagation | 3 | 30 |
| Physical spacecraft detail | Mass, dry mass, span | Bus, shape, length, diameter, power, payload, equipment, motor | Add the remaining GCAT fields | 5.1 | 5 |
| Rollup views (by bus/owner/constellation) | Filters only | Views per group | Rollup views driven by the filter spec | 5.3 | 3 |
| Natural-language query | None | Plain-English questions from a "Search or ask" box, answered with a link into the site, an event list or a data summary | Spec-based NLQ with editable interpretation, uncertainty caveats, eval suite | 6 | 20 (needs re-estimating) |
| Element history / trends | Latest set only | History per object | Append-only GP snapshots, decay/manoeuvre plots | 7 | 8 |
| Pass predictions & visibility | None | Passes for an observer's location | Client-side passes, McCants magnitude | 7 | 10 |
| Radio frequencies | None | Frequencies per satellite | SatNOGS DB ingest, panel section | 7 | 4 |
| Re-entry predictions | Decay filtered out | Objects re-entering soon | Re-entry layer | 7 | 4 |
| Conjunctions | None | Close approaches, listed under Events, from sources more accurate than public element sets | Decision record first (sources, access and redistribution terms, method, honest uncertainty, the conjunction caution), then the event list | 7.6 | not estimated |

**Summary:** SatTrack's strengths are modelling depth and data trust. The plan adds live accuracy and freshness (Phases 1, 4), a modern globe (Phase 3), deeper per-object detail (Phase 5) and plain-English query (Phase 6), then observer features from the Phase 7 backlog.

---

## Timeline at 10 to 15 h/week

The pace was revised on 12 Dec 2026 from about 5 hours a week (owner: "the hours per week are closer to 10-15 hours considering how fast the app has developed"). No task's hour estimate changed; only the weeks were recomputed, each shown as a range from 15 h a week to 10 h a week. They are estimates.

| Phase | Theme | Est. hours | Est. weeks (at 15 h to at 10 h a week) |
|---|---|---|---|
| 0 | Housekeeping & guardrails | 12 (done) | about 1 |
| 1 | OMM propagation | 8 (done) | under 1 |
| 2 | Client data contract + filter spec | 11.5 (incl. 2.4, the one task left) | about 1 |
| 3 | Cesium migration | 85.5 (spike 3.1: 3, done; core 63.5 incl. 3.3a/3.3b, 3.7, 3.12, 3.13; extensions 19 incl. 3.14; +15% buffer → ~98) | 7–10 |
| 4 | Freshness & SupGP | 12 | about 1 |
| 5 | Detail enrichment | 14 (incl. 5.4, 5.5 and the optional 5.3) | 1–1.5 |
| 6 | Natural-language query | 20 (+25% buffer → 25); needs re-estimating after the wider scope of 12 Dec 2026 | 2–2.5 |
| 7 | Backlog (pick as wanted) | — | — |

Each phase's hours are the sum of its task estimates, done tasks included; the plan adds the stated buffers (Phase 3 +15%, Phase 6 +25%). To the end of Phase 6 that is **163 h of estimates, ~181 h with the buffers: an estimated 12 weeks at 15 h a week to 18 weeks at 10 h a week (about 3 to 4 months)**, of which ~56 h was done when this was written (Phases 0 and 1, 2.1 to 2.3, 3.1, 3.2, 3.8 and 3.12; see "Status at 12 Dec 2026" for what has merged since), leaving ~121 h with the buffers (an estimated 8 weeks at 15 h a week to 12 weeks at 10 h a week; the ~121 h is the figure of 28 Nov 2026 and is not recomputed for what has merged since, nor for the items added on 12 Dec 2026). On 26 Nov 2026 3.3 was split into 3.3a and 3.3b (~11 h against ~6 h, D-048) and the constellation and system filters were added as 3.14 (~3 h, D-047). It includes the tasks added by the review, the Phase 3 scope set after the Cesium spike (D-028; 93 h as originally written) and the design and "Colour by" tasks added on 24 Nov 2026 (3.12, 3.13; D-044, D-045). Phases 4 and 5 are independent of 3 and can be swapped in if Cesium work stalls. On 28 Nov 2026 3.4 grew to ~13 h (detail dataset, citation, share link, GEO longitude), 5.5 was added (~2 h), and 5.4, 5.5, 5.3 and 7.5 were moved straight after 3.4 for the analyst and journalist audience; 7.4 rose to ~6–8 h, behind a coverage check.

---

## Working rules (apply to every task)

- **Branch/PR naming** per `CHANGELOG.md`: `feature/`, `fix/`, `refactor/`, `chore/`, `docs/`, `test/`, `major/`. A PR that changes what visitors see or use sets its own version and dated `CHANGELOG.md` heading (D-089; `CHANGELOG.md`, "How versions work").
- **Dependencies** via `uv` (app: root `pyproject.toml`; pipeline: `pipeline/pyproject.toml`). Keep `uv.lock` committed.
- **dbt**: every new/changed column gets a schema YAML entry and a doc block; keep `model_health` tests and contracts passing (`dbt build`). Regenerate contracts with `pipeline/scripts/codegen_contracts.py` if it applies.
- **Space-Track quota**: GP at most once per hour. Never add loops or retries that could exceed this. No credentials in code, logs or the public Actions log.
- **Infra** (`infra/`, `.github/workflows/`): propose changes in the PR description; do not deploy or alter AWS resources without the owner's explicit go-ahead.
- **Tests**: add/extend tests with each change; parity tests for anything that changes satellite positions.
- **Keep PRs small** (one task each) so that each fits within a week of the owner's time (10 to 15 hours since 12 Dec 2026), including review.
- When a task's assumption turns out wrong (e.g. a library lacks a feature), stop and write up options in the PR rather than working around it silently.
- **Accessibility** (owner, 28 Nov 2026: essential, for every task): everything works from the keyboard with a visible focus; controls have names a screen reader can read; text meets WCAG AA contrast and colour is never the only signal (colour-blind-safe palettes); tap targets are at least 24 px (WCAG 2.2); motion respects `prefers-reduced-motion`. Check these in the PR for anything a visitor sees.
- **UX choices** are discussed with the owner and tried on a laptop and a phone before they're decided (owner, 28 Nov 2026). Keep the app sleek and uncluttered: one panel open at a time, nothing shown that wasn't asked for, depth inside sections that open.

---

## Phase 0 — Housekeeping & guardrails (~12 h)

**Goal:** a clean base for agent-driven work.

0.1 `chore/claude-md` — **Done** in PR #38 (18 Nov 2026). Add `CLAUDE.md` at repo root summarising architecture, commands (`uv sync`, `dbt build`, run app locally, run pipeline locally with a dev profile), and the Working rules above. Commit this roadmap as `docs/ROADMAP.md`. (~2 h)

0.2 `chore/retire-legacy-pipeline` — **Done** in PR #30 (16 Nov 2026): `src/`, `dat/` and root `run_pipeline.py` deleted; the app reads S3 or a local folder (`SATTRACK_APP_DATA_DIR`); CI uses `tests/app_data`. (~2 h)

0.3 `test/app-ci` — **Done** in PR #39 (18 Nov 2026). Add an app pytest job to the PR and merge checks, running app tests against `tests/app_data`. Without it, 1.4 (parity) and 2.3 (filter spec) would never run in CI. (~1.5 h)

0.4 `chore/cleanup` — **Partly done:** the Dependabot alerts were cleared in PRs #45 and #49. The other items (the two IAM Access Analyzer findings, stale branches, the laptop clean-up) are the owner's to confirm; nothing in the repo records them. Open clean-up items: Dependabot alerts (app lockfile), archive the two expected IAM Access Analyzer findings, delete stale branches, laptop clean-up (Task Scheduler entry, `SPACETRACK_*` in the local env file, leftover untracked files). (~1 h)

0.5 `test/app-e2e` — **Done** in PR #40 (18 Nov 2026). A small browser (E2E) test set: Playwright + headless Chromium on the sample, four journeys (home → tracker, 3D draws the selected satellites, one satellite's 2D track, list view), failing on any JS/console error. Checks by counts and rows so they carry over to Cesium; Phase 3 extends them. Runs before each deploy. (~1 h)

0.6 `major/dash-4` — **Done** in PR #49 (21 Nov 2026, Dash 4.5.1). Planned major upgrade: Dash 2.18 → 4.5 (the current release; Dash 3 is skipped), which allows the patched Flask and Werkzeug and clears the last 5 Dependabot alerts (the other 123 were cleared in #45). Upgrade only; new Dash features are separate tasks. Known changes: `app.run_server` becomes `app.run` (`run_app.py`, `run_app_dev.py`); dash-bootstrap-components 1.x → the 2.x release that supports Dash 4 (confirm first); Dash 4's redesigned core components (Dropdown, RangeSlider, Checklist) change how the sidebar looks, so compare screenshots before and after; `dash_table.DataTable` (list view) is deprecated but still works, so it stays; review deprecated component props. The app unit, integration and browser tests are the safety net; check the 3D payload size again (PR #37). About 4.5 h. Do it before Phase 3, which builds the Cesium viewer into the Dash shell.

**Done when:** `CLAUDE.md` exists, legacy code is removed, app unit/integration and E2E tests run in CI, clean-up items closed or listed, the app is on Dash 4.5 with no open Dependabot alerts, CI green.

---

## Phase 1 — OMM propagation (~8 h)

**Why first:** a prerequisite, not an emergency. Space-Track already gives objects above 99,999 TLE lines in Alpha-5 format and the app reads them correctly, but Alpha-5 ends at 339,999, SupGP data for new objects is OMM-only (Phase 4), and the browser propagator reads OMM directly (Phase 3).

1.1 `feature/omm-fields-in-marts` — **Done** in PR #50 (21 Nov 2026). Carry `mean_motion_dot`, `mean_motion_ddot`, `rev_at_epoch`, `element_set_no`, `ephemeris_type`, `classification_type` from `stg__spacetrack__gp` through `int__spacetrack__satellite_catalogue` into `fct__gp_elements` (tracking). Not into `fct__satellite_master`: since #42 the app export takes elements from the tracking mart, which updates every run, and only descriptive fields from the master, which is held when GCAT enrichment fails. Schema YAML + doc blocks (reused from staging). Keep TLE columns. A warn-level check flags any `ephemeris_type` other than 0 (SGP4). (~2 h)

1.2 `feature/omm-app-export` — **Done** in PR #54 (21 Nov 2026). In `app__satcat_tle.sql`: add OMM columns; take `mean_motion`/`eccentricity` from columns instead of `substr(tle_line_2, …)`; replace `tle_line_1/2 is not null` filter with a check on the element columns; format epoch explicitly as `%Y-%m-%dT%H:%M:%S.%f`. Add new columns to `APP_COLUMNS["satcat_tle.csv"]` in `export_app_csvs.py`. Update the CI sample `tests/app_data` to the new columns. (~2 h)

1.3 `refactor/omm-propagation` — **Done** in PR #56 (22 Nov 2026), with WGS 84 geodetic latitude/altitude and a per-element-set propagator cache (D-004 to D-006). In `compute_satloc`, build `Satrec` via `sgp4.omm.initialize(Satrec(), fields)` (available in pinned `sgp4>=2.21`). Update callers in `helper__app_data.py` (lines ~111, ~140). Also build the `Satrec` once outside the time loop in the orbit-path branch. Keep a TLE fallback for one release. Building `Satrec` once per satellite also speeds up the 2D/3D callbacks until Cesium replaces them. (~2.5 h)

1.4 `test/omm-parity` — **Done** in PR #56 (22 Nov 2026): its OMM-vs-TLE parity test covers every sample object incl. Alpha-5 at −24 h, 0 and +24 h; checked against NASA's ISS ephemeris and wheretheiss.at. Test propagating a sample of objects via TLE and via OMM over ±24 h; assert position difference under a small tolerance (expect metres, OMM carries more precision). Include objects above 99,999 (Alpha-5) in the sample. Runs in CI via 0.3. (~1.5 h)

**Done when:** app runs entirely off OMM fields, parity test passes, no object is dropped for lacking TLE lines.

---

## Phase 2 — Client data contract + filter spec (~11.5 h)

**Goal:** define what the browser receives and how selections are expressed, so Cesium (Phase 3) and NL query (Phase 6) plug into the same contracts.

2.1 `feature/app-data-json` — **Done** in PR #58 (22 Nov 2026). The `objects` dataset for the browser, built to the data contracts decided on 22 Nov 2026 (`docs/DECISIONS.md` D-009 to D-012, `docs/app-data-contract.md`): one record per tracked object with the warehouse's field names, the full OMM element set and the filter fields; every object type (payloads, rocket bodies, debris, and `UNKNOWN` hidden by default in the UI); a shared envelope (dataset, schema version, count, run, attribution, caution); every record validated against `app/contracts/objects.schema.json` before publishing; pre-compressed (Brotli and gzip) and listed in `app/current.json` with the CSVs. The app serves it at `/data/objects.json` with an ETag, on threaded gunicorn workers so slow downloads can't block callbacks. The shape of the second core dataset, `object_detail`, is documented now; its file ships with the detail panel (3.4). (~3.5 h)

2.2 `feature/filter-spec` — **Done** in PR #64 (23 Nov 2026). Define a **filter spec** as a JSON Schema (`app/contracts/filter_spec.schema.json`): a list of `{field, op, value}` clauses with an allowlist of fields and ops, generated from dbt schema YAML + `accepted_values` where possible (script in `pipeline/scripts/`). Write a Python function that applies a spec to the app dataframe and refactor the existing sidebar callbacks to build a spec and call it. Behaviour must be unchanged. This is also the NLQ safety boundary in Phase 6, so keep the allowlist strict. (~3 h)

2.3 `test/filter-spec` — **Done** in PR #64 (23 Nov 2026). Unit tests: each existing sidebar filter → spec → same result set as before. Runs in CI via 0.3. (~1.5 h)

2.4 `feature/list-view-ag-grid` — **Open** (the List View still uses `dash_table.DataTable`, 6 Dec 2026). Replace the list view's `dash_table.DataTable` (deprecated in Dash 3.3, to be removed in a future major) with AG Grid (`dash[ag-grid]`): virtual scrolling instead of 20-row pages, column filters, built-in CSV export. Keep the export's columns, order, hidden columns and the ±180° longitudes (#41); restyle for the dark theme; update `callback_table.py`, its integration tests and the E2E list journey (which reads table rows). About 3.5 h; independent of 2.1–2.3.

**Order:** run the Cesium spike (3.1) straight after 2.1; it needs only the JSON export, not the filter spec, so the biggest risk is tested early.

**Done when:** sidebar filters run through the spec; JSON export produced by the pipeline; contracts documented.

---

## Phase 3 — Cesium migration (~85.5 h: spike ~3 h (done), core ~63.5 h, extensions ~19 h; plan for ~98 h)

**Goal:** replace Plotly 3D/2D with a CesiumJS viewer, propagating in the browser.

**Architecture (decided after the 3.1 spike; `docs/cesium-architecture.md`, decisions D-013 to D-029):**
- Keep **Dash** as the shell (sidebar, table, routing, detail panel).
- A plain JS module in **`static/viewer/`** (never `assets/`, which Dash loads on every page), loaded only on the tracker page, mounts Cesium in an empty `html.Div(id="globe")` that no callback writes to. Filters go in through a `dcc.Store` and a clientside callback; the selected object comes back through `dash_clientside.set_props` (D-013).
- **Self-host** CesiumJS and satellite.js: `vendor/cesium.lock` pins versions and npm tarball hashes; the Heroku and CI builds download, verify and extract the files used (~10.2 MB) into a versioned `static/vendor/` path. No CDN at runtime, **no Cesium ion account or token**. CSP `'self'` plus `worker-src 'self'` (D-014).
- Propagate with **satellite.js** from the OMM fields of `/data/objects.json`, in a **Web Worker** on an adaptive time grid (0.25–10 s of simulation time); the main thread interpolates between samples (D-015). JavaScript engine now, WASM when shadow dimming lands (D-029). Render with one `PointPrimitiveCollection`.
- One viewer for 3D, 2D and Columbus: it replaces both Plotly tabs (D-021). Natural Earth II imagery, self-hosted (D-022, provisional).
- **Colour by object type** by default, with a "Colour by" menu (orbit class, status, owner, constellation) and a legend (D-017; the menu is its own task, 3.13, D-045). Payloads by default; rocket bodies and debris one switch away ("space junk mode") (D-016).
- Performance budget (D-027): laptop 60 fps, main thread ≤ 5 ms a frame, first positions ≤ 1.5 s, heap ≤ 80 MB; at 4× CPU with payloads ≥ 24 fps; at 6× with all objects ≥ 20 fps; phones capped at 30 fps. CI checks main-thread time, load time and heap; frame rates are a release check on the reference laptop.
- **Design (D-044):** deep navy chrome with one teal accent (`#2bb3a3`) kept clear of the data colours, 6 px corners, hairline borders, no card shadows; plain Bootstrap 5 plus SatTrack's own `tokens.css` (colours, type scale, spacing, radius) shared by the Dash shell and the viewer; filters in a left panel, collapsible to a thin strip (phones keep the bottom sheet, D-025). Any satellite search offers a browsable list as well as typing.
- Credits in the viewer: USSPACECOM via Space-Track.org with the conjunction caution, GCAT (CC-BY), CelesTrak groups (D-026), CesiumJS, satellite.js, Natural Earth.

3.1 `docs/cesium-spike` — **Done** (22–23 Nov 2026). Spike page and measurements in `docs/cesium-spike/` and `docs/cesium-architecture.md`: parity with Python sgp4 within 9.5 m; the worker gives 20–32 fps at 4–6× CPU against 2–11 fps on the main thread; a real phone ran 59–60 fps with every object. Decisions D-013 to D-029. (~3 h)

**Core (~54.5 h, counting 3.12 at 9 h)**

**Order:** 3.2 → 3.12 → 3.3 → 3.13 → 3.4 → 3.5 → 3.6; 3.7 at any point before Phase 3 is done. 3.12 and 3.13 were added on 24 Nov 2026 (D-044, D-045) and numbered after 3.11 so that existing task references don't change.

3.2 `feature/cesium-viewer` — **Done** in PR #70 (flag off in production; the globe goes on with 3.3). Viewer behind a feature flag (env var): vendoring script and lock file with CI checks (hash mismatch, off-site requests, CSP violations), the worker with the adaptive step and `compute(dates)` engine interface, points coloured by type with the legend, type toggles and space junk mode, CSP (report-only first) and HSTS, credits, clock offset from the server's `Date` header. CI parity test against Python sgp4 (50 m tolerance, same failures on both sides). Budget checks in Playwright. (~12 h)

3.12 `feature/design-tokens-shell` — **Done** in PR #78 (26 Nov 2026). The design direction (D-044), before 3.3: remove `assets/bootstrap.css` and `assets/bootstrap.min.css` (an old Bootstrap 4.5 Cyborg build that Dash loads on every page) and `dbc.themes.CYBORG` (Bootstrap 5.3 from the jsDelivr CDN); plain Bootstrap 5 plus `tokens.css` (colours, type scale, spacing, radius) shared by the Dash shell and the viewer; deep navy chrome with the one teal accent `#2bb3a3`; Bootstrap 5.3's CSS and the Source Sans 3 font committed under `assets/`, each pinned by a SHA-256 unit test; inline SVG icons instead of Font Awesome's CDN (shortens the CSP, D-041); 15 px app text, 16 px reading text; no inline font sizes or colours in Python layouts. Also the globe size: a compact top bar, the globe filling the rest of the window (instead of Plotly's `calc(70vh - 100px)`) and a full-screen button. (~8–10 h)

3.3a `feature/cesium-filters` — **Done** in PR #82 (26 Nov 2026). The panel drives the globe (D-048 to D-050): one page-level filter-spec store read by the globe, Plotly 3D/2D and the list; object-type switches and Space junk mode in the panel (junk mode also ticks Inactive), with a note that almost all junk is inactive; the browser's filter spec (`static/viewer/filter_spec.js`) runs the shared conformance cases and masks in the worker with no data reload; opens on every active satellite in any orbit; points coloured by status with no outline. Flag stays off. (~5.5 h)

3.3b `feature/filter-panel` — **Done** in PR #84 (27 Nov 2026); the globe went on in production with 3.3c. The rest of the panel (D-044, D-048, D-051): live match count ("16,576 of 32,652 objects", computed on the server), type counts "matching / total", segmented status and orbit controls, "More filters" rows showing their values, active-filter chips with "Clear all", no Update button, Clear Orbits into the Plotly 3D tab, search lists set once at load (Q8 S2), a hint when a shown type matches 0, a filter-change budget test, the D-027 release check, then the globe switched on with the Heroku config var (owner's go-ahead). (~5.5 h)

3.3c `feature/globe-usable` — **Done** in PR #85 (D-052; owner, 27 Nov 2026: production close to unusable on a phone after 3.3b). The globe on by default and Plotly 3D removed (ahead of 3.6); only the open tab holds a view; search as 3.9's browsable list (`/data/search.json`; fly-to and Save image stay in 3.9); Filters open in the browser; the globe drawn on demand, on a darker Earth with smaller red dots; hover labels (3.4's first tier); a loading bar; a phone budget test in CI. Merging it switches the globe on in production.

3.13 `feature/cesium-colour-by` — **Done** in PR #115 (D-072, 5 Dec 2026): Colour by status (default), type, orbit, owner country or constellation, with a key. The "Colour by" menu and legend (D-017), straight after 3.3 (D-045): object type (default), orbit class, status and owner. (~3 h)

3.4 `feature/cesium-selection` — **Done** in PR #88 (D-054; owner tried every part on a phone, 28 Nov 2026). Three tiers (D-018): throttled hover label, click panel, "More" → the list view. Single selection with toggles for orbit path (one period, past faded), follow camera and ground track (D-019). Labels on the selection and the ~20 nearest when zoomed in (D-023). Every data string through `textContent`. **Scope widened (owner, 28 Nov 2026)** for two audiences, children and casual visitors, and analysts and journalists in comms, tech and space: the panel is fed by an on-demand per-object detail dataset (a pipeline export) and shows a plain headline (name, type, status with operating vs transmitting and end dates, owner, operator and manufacturer with roles, live altitude and speed, for GEO objects the live longitude, launch) with exact values only (masses in kg, no comparisons), then sections in which every fact carries its source and as-of date and uncertain values show a marker in place; a short "Copy citation" link; a share link that opens the globe with the satellite selected (D-024's hash, version and satellite only; 3.5 adds the other fields). Search pick → select + fly-to (from 3.9) and a compact phone bottom card (until 3.5's sheet) are tried by the owner on a local test server before they're decided. (~13 h)

3.4b `feature/card-sections-fullscreen` — **Done** in PR #89 (D-055; owner, 28 Nov 2026): the card's sections open on their own with a description line, and a full-screen mode with the filter panel as a drawer. (~3 h)

**Next after 3.4 (owner, 28 Nov 2026): the analyst track.** 5.4 (page per satellite), 5.5 (CSV download), 5.3 (counts by owner, country, constellation), then 7.5 (re-entry), then the rest of Phase 3. These serve the analyst and journalist audience sooner; each is small and uses data already ingested.

3.5 `feature/cesium-modes-time-mobile` — **Time controls done** with 3.15 (D-065, PR #107): the slider of ±1 day, Back to live, pause/play and 1×–1000× with a keep-up guard, and everything that reads the time made to follow it. **View switch done** in PR #131 (D-079; owner on the local previews, 6 Dec 2026): the tabs Globe | Flat map | List with the map tools in their row, no Columbus view, ground tracks only on the flat map, a Follow that leaves the zoom free and "Only this" on the details card. **Remaining:** the other fields of the share link (D-024; links carry no time for now, D-065) and the phone bottom sheet (D-025; the time bar's controls fold on phones until then; the look refresh, 3.19, decides it). Camera presets: moved to Phase 7 as 7.22, owner 13 Dec 2026. Original text: 3D / 2D / Columbus switch with ground tracks split at ±180°; camera presets (Earth, LEO close-up, GEO belt); own time scrubber ±1 day with Now, play/pause and 1×–1000× (D-020); shareable links in the URL hash with allowlist parsing (D-024); the phone bottom sheet (D-025) with Playwright tests at phone sizes. (~11 h)

3.6 `refactor/remove-plotly-viz` — **Done.** Plotly 3D went in PR #85 (3.3c); the Plotly 2D tab left the production page in PR #131 (D-079: the Flat map tab replaces it). **Done:** the 2D removal, in PR #132 (`chore/remove-plotly-2d`, merged 7 Dec 2026; D-080; owner, 6 Dec 2026: "remove the old 2d view code"): the Plotly 2D view's layout, figure helpers, callbacks, 3 s `dcc.Interval` and server-side positions (`filter_satellite_data`, `generate_orbital_path`, the app CSV's propagators), the `app/styles` Plotly colours, and the viewer flag `SATTRACK_CESIUM_VIEWER` with every path it gated; the security headers are sent on every response. Without WebGL or without verified vendor files the viewer's area shows a message pointing to the List tab (no fallback map; open point for the owner in D-080). `compute_satloc` stays for the list. **Done:** the Content-Security-Policy switched from report-only to enforced and the USGS tile host dropped (D-041), in this PR (PR #167, `chore/csp-enforce`, 13 Dec 2026); every page opens with no violation (`tests/e2e/test_csp_enforced.py`). This retires the 3D payload stopgap (PR #37).

3.7 `feature/licence-agpl-cla` — **Done** in PR #165 (D-036; a `feature/` branch with version 2.4.0 because the About page gains the licence line and source link). Open-source licence and contributor agreement (~1.5 h). Built: `LICENSE` (unchanged AGPL-3.0 text), `NOTICE.md`, the README's Licence section, `THIRD_PARTY_NOTICES.md`, `CLA.md` at the repo root (not `docs/legal/`, so the bot and contributors find it at once), `CONTRIBUTING.md`, `.github/workflows/cla.yml` (CLA Assistant Lite pinned to v2.6.1's commit SHA) and the `cla-signatures` branch, `license = "AGPL-3.0-only"` in `pyproject.toml`, the About page's source link to the running commit (from `app/build_info.txt`, D-066, rather than Heroku's `SOURCE_VERSION`), and the CLAUDE.md rule. No `SPDX-License-Identifier` headers in source files: one line in the README and `NOTICE.md` (owner, 13 Dec 2026). Agreement text: the Harmony Individual CLA with Option Five ("any licence"), England and Wales; see D-036 for the two owner-only settings the workflow still needs (the `pull_request_target` exception and the Actions allow-list) and the points to revisit before any licence sale.
- **Decided (owner, 13 Dec 2026):** AGPL-3.0-only, with a Contributor Licence Agreement signed through a one-click bot (CLA Assistant Lite, a GitHub Action, or cla-assistant.io; which one is chosen when 3.7 is built). Still to settle in 3.7: the agreement text (recommended: based on the Apache individual contributor agreement plus an explicit relicensing clause, checked by a lawyer before any revenue use).
- `LICENSE` with the unchanged AGPL-3.0 text; `license` field in `pyproject.toml`; `SPDX-License-Identifier` headers in new files only.
- AGPL source offer: the About page links to the repo at the deployed commit (Heroku `SOURCE_VERSION`).
- `THIRD_PARTY_NOTICES.md`, plus the CesiumJS licence and NOTICE files shipped with the self-hosted build in `static/`; keep the satellite.js MIT licence text.
- `CONTRIBUTING.md` and `docs/legal/CLA.md`; `.github/workflows/cla.yml` (pinned actions), proposed in the PR.
- README licence section, stating that data licences are separate (GCAT CC-BY, Space-Track citation, CelesTrak credit); CLAUDE.md rule: no outside PR is merged until the CLA check passes.
- Decision record D-036 in `DECISIONS.md` and `docs/decisions/`.
- After merge, owner only: make the CLA check a required status check (GitHub settings change).

**Extensions (~16 h, D-028)**

3.8 `feature/constellation-field` — **Done** in PR #69 (24 Nov 2026); its `constellation` field was replaced by D-047's constellation and system fields in PR #81 (25 Nov 2026), with the space station flag (D-043) and decisions D-039, D-040. Pipeline task, parallel to 3.2: download CelesTrak's constellation and operator groups under D-008 and the usage policy (CSV, compressed, once per update, stop on any non-200), keep the last good copy on failure, add a documented `constellation` field to `objects`; a test warns when CelesTrak's index shows a new group (D-026). Also CelesTrak's space station group as `flag_space_station` (D-043). (~4 h)

3.9 `feature/cesium-search-image` — **Search done** in PRs #85 and #88 (the browsable list, type-to-search and fly-to; D-052, D-054). **Remaining:** "Save image". Search by name or SATCAT number with fly-to; "Save image" (PNG) from the canvas with the credits drawn in. Search must offer a browsable list (e.g. newest launches, stations first via `flag_space_station`, D-043) as well as type-to-search (D-044): users include children and casual visitors. Dash 4's `dcc.Dropdown` indexes every option in the browser (2.2 s for ~32k options, measured 24 Nov 2026), so the list is built in the worker, not as Dropdown options. (~4 h)

3.10 `feature/cesium-constellations` — **Done** in PR #116 (D-073, 5 Dec 2026): Colour by constellation (PR #115) and system, with the CelesTrak credit; #116 also added Colour by operator. Adds "constellation" and "satellite system" to 3.13's "Colour by" menu and legend, from the D-047 fields (`satellite_constellation_name`, `primary_satellite_system_name`), with the CelesTrak credit. (~2 h)

3.4c `feature/list-view-all-types` — **Done** in PR #91 (D-057; owner, 27 Nov 2026): the List View shows every object type from the objects dataset, with a Type column. (~3 h)

3.14 `feature/constellation-system-filters` — **Done** in PR #90 (D-056; owner, 28 Nov 2026: a priority), except the definition popovers (3.14b). Constellation and satellite system filters (D-047): multi-selects on `satellite_constellation_name` and `satellite_system_names`, a "primary system only" switch, and info popovers showing each grouping's definition and source link (`dim__satellite_constellation`, `dim__satellite_system`). Follows 3.3b. (~3 h, estimate)

3.18 `feature/home-page` — **Done** in PR #93 (D-059; owner's choices of 28 and 29 Nov 2026): a minimal home page with grouped quick links; the Explore menu, summary and eight drawn views (the counts of 5.3, brought forward, plus launches and space junk); tracker links that carry filters in the query string (the part of 3.5 the views need); Sources; a 29-question FAQ with published sources. Follow-ups: chart colours onto design tokens; restyle `explore_render.py`. (~6 h planned; the redesign took it well past that)

3.14b `feature/groupings-dataset` — **Open.** A small `groupings` dataset from `dim__satellite_constellation` and `dim__satellite_system` (name, kind, definition, source name and link, member and active counts), for the filter rows' definition and source popovers and the Explore pages (definition and source per grouping). The home page's tiles turned out not to need it (D-059). (~2 h)

3.15 `feature/live-clock-bar` — **Done** in PR #107 (D-065; reshaped as a player in PR #113, D-070; owner tried the prototype on 29 Nov 2026), together with 3.5's time controls: the bar has its own strip under the globe, so satellite hover never reaches it. A slim bar on the globe: "LIVE · 28 Nov 2026 02:44:52 UTC", always visible; it becomes the home of 3.5's time controls (owner, 28 Nov 2026, from comparing with other trackers). (~1.5 h)

3.17 `feature/filter-panel-redesign` — **Done** in PR #115 (D-072; owner chose option B from the mock-ups, 5 Dec 2026): Filter / Colour / Find tabs and a phone sheet. A full redesign of the filter panel once 3.5's time controls and the clock bar (3.15) are in: clearer segments per group of filters, closer to the segmented layouts of professional trackers, while staying sleek and uncluttered (owner, 28 Nov 2026). Options are mocked up and tried by the owner first. Triggered also by D-056's revisit note (six rows in "More filters"). (~6 h, estimate)

3.16 `feature/orbit-on-hover` — **Done** in PR #92 (D-058). On desktop, resting the pointer on a dot for about 300 ms draws its orbit (the selection's orbit code); phones keep tap-to-select. Never while dragging; honours `prefers-reduced-motion`. (~1.5 h)

3.11 `feature/cesium-daylight` — Moved to Phase 7 as 7.21, owner 13 Dec 2026 (the shadow dimming and its WASM work; day and night shading and city lights ship with 3.19, PR #162).

3.19 `feature/look-refresh` — **Open, not started on `main`** (added 12 Dec 2026; a design preview is on the local branch `design/look-refresh`). A refresh of the tracker's look: the globe from edge to edge with a rail and one drawer, one record card, a new menu, a real star background with day and night, and the Moon. Built in parallel with the lifecycle mart (owner, 12 Dec 2026; see "Order" under the status table). (L, a week or more; first estimate, not scoped; not in the Phase 3 hour totals)
- Decided so far (owner, on the preview): panels may float over the sky but never over the Earth at the opening zoom, and together take no more than one-fifth of the view; the drawer and the card may both be open above about 1270 px wide. On phones the card and the drawer run slightly over that cap (about 22%), which the owner accepted for the card. The sky is NASA's Deep Star Maps 2020 with the full Milky Way, with small stars kept dimmer than any object. The Moon is drawn three times its true size, with a note behind Sources. Inactive objects are sky blue instead of grey, which supersedes D-050 when built and needs its decision record. The colour key stays visible when a panel opens. On phones the Filter / Colour / Find rail is vertical, with icons. The opening view is at the visitor's longitude, taken from the device's time zone.
- **The top menu (owner, 12 Dec 2026):** seven tabs, each with one rule for what belongs in it.
  - **Tracker**: the live picture.
  - **Fleets**: shortcuts into the tracker, grouped by purpose (3.20); later each fleet's scorecard (7.13). It lists fleets with 10 or more working satellites; the count shown is working satellites, with the inactive count as secondary information. A Space stations entry is driven by the station flag (`flag_space_station`, D-043), which must first be added to the filter contract: a contract change that needs a decision record.
  - **Events**: one row per event. Re-entries coming down and re-entered objects now; later launches, orbit changes (7.3), close approaches (7.6) and the recap (7.15).
  - **Tools**: take the visitor's input (a place, a satellite, a date) and work out an answer. Passes now; later height history (7.3), compare, and the embed builder (7.17).
  - **Explore**: aggregations only. The re-entries overview page is split: its aggregate view goes under Explore, and its event lists (re-entered objects, coming down soon) stay in Events, so that "explore is purely about aggregations".
  - **Data**: "only downloads, definitions, API, feeds", plus Sources as the data's provenance.
  - **Site info**: About, FAQ, the changelog and roadmap, feedback, and later the classroom pack (7.19). The changelog becomes an in-app "What's new" page (owner, 12 Dec 2026): one plain-English line per change visitors would notice (New, Improved or Fixed, a sentence, a link to the feature), grouped by month with the latest open and older months folded to one line each, a highlights view and a type filter, the version shown small; fed by a short entry each visible pull request adds. Built in a later pull request after a mock-up; the version rules are D-089 (PR #156).
  - At the right of the bar on every page: the "Search or ask" box (Phase 6; no tab of its own) and, later, the watchlist control (7.18).
- **Decided on preview rounds 4 and 5 (owner, 12 Dec 2026):** city lights kept ("Happy with the City lights"); the opening view uses the visitor's longitude and latitude when the browser already has them without asking (a saved Passes place, or location permission already granted), else the time zone, and Reset view and the flat map follow the same rule; the record card shows Follow, Orbit, Ground track and More on one line in every state, with the rest behind More in an aligned layout; no ragged rows of buttons or pills anywhere (audited page by page); theme B's blue darkened; the drawer and the card open together above 1270 px; Fleets lists indented under their group; a Hosted systems group in Fleets (SARSAT at today's threshold of 10 working satellites; 3.20); a slightly darker night side; a smaller sky set for phones.
- **Re-entries placed by intent (owner, 12 Dec 2026):** "always consider the intent of what a plot is presenting". The map of where objects came down is event-grain, so it moves to Events as a rotatable globe with a filter above the re-entered objects table; "Re-entries in numbers" under Explore answers the aggregate question (do objects come down over land or sea?) as an aggregate, with its precision stated and no claim the data cannot support. The numbers page and the event pages link to each other plainly. A first mock is in preview round 5.
- **Pace:** no fixed date (see "Direction" under the status table).
- Overlaps: day and night is 3.11's terminator, so do it once, not twice; the drawer and the card replace the panel of 3.17 and the card of 3.4 and 3.4b, and decide the phone sheet left in 3.5 (D-025); the menu replaces 3.18's. Both panels open on a wide screen is a change to the "one panel open at a time" working rule, so record it. The star map and the Moon need a credit in Sources.
- Needs: splitting into PRs that can each be merged on their own, with the existing tests updated in each, and decision records for the choices above (they change D-044's design and D-050; the menu replaces D-059's). Menu entries for things not yet built are not shipped (no dead controls): each arrives with its feature.

3.20 `feature/fleet-purpose-groups` — **Done** in PR #154 (D-088 Accepted, owner 13 Dec 2026) (added 12 Dec 2026; pipeline). Nine higher-level purpose groups for fleets, mapped from GCAT's mission category codes (owner, 12 Dec 2026), for the Fleets menu of 3.19. Needs a decision record before it is built. (S to M; first estimate, not scoped; not in the Phase 3 hour totals)
- The groups: Communications (COM); Navigation (NAV); Earth observation (IMG, IMG-R, EOSCI); Weather (MET, MET-RO); Science (AST, SCI, BIO, MGRAV, GEOD, PLAN); Technology (TECH, EDU, CAL); Defence (SIG, EW, WEAPON, TARG); Human spaceflight (SS); Other (every remaining code, and any new one).
- Defined in dbt as explicit SQL, with a warn-level test for codes that fall into no named group, and a majority-group column on the constellation and system dimensions (`dim__satellite_constellation`, `dim__satellite_system`): the group most of a fleet's satellites belong to. Each group's definition cites GCAT's own description of the codes.
- **Owner's decisions (12 Dec 2026, D-088):** Communications stays one group (no hand-written split, D-047 unchanged); hosted systems (no primary members, D-047) get no purpose group and their own Hosted systems listing; a fleet counts each satellite once under the first category GCAT lists, which is SatTrack's rule since GCAT does not say the order means anything, so QZSS is Navigation; each satellite carries a list of every group its categories map to (`purpose_group_names`); the fleet's group is `majority_purpose_group` on the two dimensions; marts only for now, the app datasets change with the real Fleets menu.
- On the 7 Dec 2026 build only Communications (8 fleets), Navigation (4) and Earth observation (2) have a fleet with 10 or more working satellites; the other six groups have none, which the Fleets menu design must allow for.

**Done when:** Cesium is the only viewer, in the 3.12 design; filters (with the live match count), the "Colour by" menu (3.13), selection, orbit paths, 2D/3D, time controls and the phone layout all work; the D-027 budget passes (CI checks plus the release check on the reference laptop); the Heroku slug grows by no more than 15 MB; the extensions 3.8–3.10 are merged (3.11 moved to Phase 7 as 7.21, owner 13 Dec 2026); the repo is licensed AGPL-3.0-only with a contributor agreement in force (3.7).

---

## Phase 4 — Freshness & SupGP (~12 h)

**Goal:** positions as fresh and accurate as the best free trackers.

4.1 `feature/pipeline-cadence` — **Done** (the 6-hourly schedule is live since 10 Dec 2026). Propose (do not apply) a schedule change to several runs per day within Space-Track limits, and a lighter "GP-only" run mode that skips GCAT (GCAT updates ~monthly). Make the app pick up new data **without redeploying** (e.g. app reads the export from S3/HTTPS with cache invalidation keyed on `last_data_update`). Infra changes need owner sign-off. Three changes: the pipeline's 12-hour gate (`--min-hours` in `infra/state/sattrack_state.py`), the EventBridge schedule (`sattrack-scheduler` stack update), and the app reloading `app/current.json` while it runs. GP stays at most once an hour; lower the gate deliberately. (~4 h) **Schedule and gate: done in PR #128, D-078** (a run every 6 hours, a 3-hour gate, GCAT still fetched once a day by its own guard in place of a "GP-only" mode; the owner applies the scheduler stack by hand). **Schedule live:** the scheduler stack was applied on 10 Dec 2026 and four scheduled runs were verified that day. **App reload: done** in PR #108 (D-069; built 30 Nov 2026, un-parked by the owner 5 Dec 2026, option A of D-078's open point): the app checks `app/current.json` every 5 minutes per worker and loads a new run without a redeploy (workers restart one at a time; fail closed on a bad run). **Wording: done** in PRs #152 and #155 (12 Dec 2026): the FAQ, About, Sources and re-entry forecast pages say every six hours (catalogue details once a day).

4.2 `feature/supgp-ingest` — Ingest CelesTrak SupGP (OMM JSON) per source group (start with SpaceX, OneWeb, Kuiper, Planet, Iridium, GPS). Respect CelesTrak's usage policy (no more than needed; one fetch per group per run). Design a fetch budget first: CelesTrak enforces download limits on large sets such as Starlink. If a fetch is refused, GP stays the fallback (4.3). Staging model `stg__celestrak__supgp`. (~3.5 h)

**CelesTrak access risk (Nov 2026).** CelesTrak blocks IP addresses that download more than its usage policy allows; the owner's home IP was blocked after old local scripts (no longer run) fetched too often. Rules for 4.2:
- **Never fetch locally.** SupGP is downloaded only by the pipeline on GitHub Actions. Development and tests use a saved sample file, not live requests.
- **One download per group per CelesTrak update.** Skip a group whose data has not changed since the last run (check the update time first), and use the bulk group files, never one request per satellite.
- **No retries on refusal.** A 403/429 or a tiny/HTML body means "no SupGP this run": record it, keep GP for those objects, don't fail the run.
- **Shared runner IPs.** GitHub-hosted runners share IP addresses with other users, so a block may not be caused by us. Warn (report, not a failed run) only when SupGP has been refused for 3 days in a row; lifting a lasting block needs an email to CelesTrak, which is acceptable because GP keeps the app working without it.

4.3 `feature/element-source-precedence` — Intermediate model choosing one element set per object: SupGP if newer than GP epoch and within a sanity bound of GP, else GP. Add `element_source` (`spacetrack_gp` / `celestrak_supgp:<source>`) and `element_epoch` to `fct__gp_elements` and the export. Note: SupGP can have multiple rows per object (multiple sources/epochs) — pick deterministically and document the rule. (~3 h)

4.4 `feature/freshness-ui` — **Partly done:** the details card shows the age of the orbit data (3.4, PR #88). **Remaining:** the element source, which needs 4.3, and the optional colour mode. Show element age and source in the detail panel; optional legend/colour mode by element age. (~1.5 h)

**Done when:** most active payloads propagate from SupGP; data refreshes several times a day; UI shows age/source.

---

## Phase 5 — Detail enrichment (~14 h)

**Goal:** deep per-object detail, using data already ingested from GCAT where possible.

5.1 `feature/gcat-physical-fields` — (Pipeline-only, no dependency on Cesium: a good task to swap in if Phase 3 stalls.) From GCAT satcat/psatcat: `bus`, `shape`, `length_m`, `diameter_m`, `power`, `payload`, `equipment`, `motor`, design life where available, with precision/uncertainty handling consistent with existing columns. Add to `fct__satellite_master`. (~3 h)

5.2 `feature/detail-panel` — **Largely delivered by 3.4 and 3.4b** (PRs #88 and #89, D-054, D-055): the details card has Identity, Organisations, Launch, Orbit, Physical, Status and Group sections, each with its source. **Not yet checked item by item against this list** (6 Dec 2026): the launch-site map pin, a data-quality section and the 5.1 fields are the likely gaps. Detail panel sections: identity, mission, ownership (all co-owners with roles), manufacture, launch (vehicle, site with map pin), physical, orbit, data quality (uncertainty flags, sources, element age). Surface uncertainty visibly — this is a differentiator. (~5 h)

5.3 `feature/rollup-views` (optional) — Simple views by owner, manufacturer, bus, constellation that set the filter spec and fly the camera to the selection. (~2 h)

5.4 `feature/satellite-page` — **Done** in PR #100 (D-062): `/satellite/<SATCAT number>`, written in full by the server (title, description, canonical address; reads without JavaScript), linked from the details card ("Page") and linking back into the tracker with the object selected; `/sitemap.xml` and `/robots.txt`. Follow-ups in D-062: links from the search list's rows, the list view and the Explore pages; structured data. Original scope: A shareable page per satellite (`/satellite/<id>`) built from the detail panel, linkable from search results and the globe, and indexable by search engines (README planned item "Satellite informational page"). Do it before 5.3. First on the analyst track, straight after 3.4. (~2 h)

5.5 `feature/list-download` — **Done** in PR #103 (29 Nov 2026, D-063): a "Download CSV" button above the List View; 76 contract-named columns from `objects` and `object_detail`; notes in `#` lines; OWASP formula guard. Download the objects matching the current filters as CSV, with the field names of the data contract, the as-of dates and the citation (USSPACECOM via Space-Track.org with the conjunction caution; GCAT CC-BY; CelesTrak for groupings) in the file. Added 28 Nov 2026 for analysts and journalists. (~2 h)

**Done when:** detail panel covers the fields above with sources/uncertainty shown; each satellite has its own page.

---

## Phase 6 — Natural-language query (~20 h, plan for ~25 h)

**Goal:** "Ask in plain English → see it on the globe", reliable and safe for a public app. The owner has built a self-serve analytics tool before; their learnings (12 Dec 2026) are below and shape the tasks.

**Scope widened (owner, 12 Dec 2026). Not started.** The plain-English query gets no tab of its own. It is one "Search or ask" box at the right of the top bar on every page (the menu of 3.19): find a satellite by name, or ask a question. A question produces one of three things:

1. **A link into the site**: for example the tracker showing the OneWeb constellation, or the passes tool for "what is passing over me tomorrow night".
2. **An event list**: for example "which satellites have closest approach in next week" (that one needs 7.6's data; re-entries and launches can be answered sooner).
3. **A data summary**: for example "how many satellites are owned by the US" or "how many satellites have starlink launched in the last year".

Owner: "this tool has a lot of flexibility because all it needs to do is generate a url or query the data assets". The safety design below stays and covers all three kinds: the model never writes raw SQL or a free-form address. It returns a validated spec that names the kind of answer and, within it, a filter spec (Phase 2), an allowlisted page with allowlisted parameters, or an allowlisted summary (a measure, groupings and filters over the published data assets); the server builds the link or runs the query from that spec. The interpretation is always shown and editable. Open points for 6.1: the cost of each question, a free daily limit per visitor, and which data assets a summary may read. Tasks 6.1 to 6.4 were written for the filter spec only and their hours (~20 h) are not adjusted here: the phase **needs re-estimating** once 6.1 has outlined the three kinds.

**Learnings from the owner's earlier self-serve analytics tool (12 Dec 2026).** The foundations decide the result: in the owner's measurement the same model answered 99.3% of test runs correctly with them, against 50.6% for plain text-to-SQL. In order: marts first; each metric defined once in a semantic layer kept in the dbt repo (a description, synonyms, example questions, when to use it and its caveats, an owner), reviewed like code; routing that follows an analyst's steps (clarify when the question is vague, find the area, read an index, match a metric, run and check, answer stating the path taken), with marts only as a fallback and raw sources never; evals seeded from real questions, run blind 10 to 20 times each and marked by an independent judge, every handoff a schema-checked file, with guardrails so fixes do not overfit the tests; release one area at a time. SatTrack has the marts; it lacks the semantic layer and an index of its pages, so those come first:

6.0a `feature/semantic-layer` — **New, not started** (12 Dec 2026). Define SatTrack's metrics once in the dbt repo (for example working satellites, objects in orbit, re-entries per year, fleet size), each with a definition from the publishers' documentation, synonyms, example questions, when to use it and its caveats, over the marts. The pages, the CSV downloads and Search or ask read the same definitions, so their figures agree (7.9's "why published totals differ" then has one source). Needs a decision record: dbt's semantic layer or a lighter YAML of SatTrack's own, and what works with DuckDB. (M; first estimate, not scoped)

6.0b `feature/page-index` — **New, not started** (12 Dec 2026). An allowlisted index of the site's pages and their address parameters (tracker filters, fleets, events, passes, Explore views), each with a description and example questions, generated from the code where possible and tested so it cannot drift. Search or ask builds links only from this index. (S to M; first estimate, not scoped)

**Release order:** one area at a time, each with its own eval cases: links into the site first (on 6.0b), then data summaries (on 6.0a), then event lists. 6.2's eval set follows the learnings above (blind, repeated runs, an independent judge).

6.1 `docs/nlq-design` — Design doc: LLM returns a **filter spec** (Phase 2 schema), never raw SQL. Context = field allowlist + descriptions generated from dbt doc blocks + accepted values. Ambiguity policy (e.g. "Chinese satellites": owner vs manufacturer vs launch site — default + show interpretation, or ask). Model choice (small/cheap: a small, fast model such as Claude Haiku is enough for producing specs), daily spending cap, caching, rate limits per session, server-side API key (Heroku config), prompt-injection considerations. (~3 h)

6.2 `test/nlq-eval-set` — Build ~50 question → expected-satcat-ID-set cases (include ambiguous ones and ones that need SatTrack's multi-org and status data: built in one country/operated by another, co-owned, launched outside owner's country, stopped transmitting but in orbit). Scorer reports precision/recall per case. Run in CI with recorded responses; live runs on demand. Labelling is the expensive part: start with 25 cases and grow the set. (~5 h)

6.3 `feature/nlq-backend` — Endpoint: question → LLM → spec → JSON-Schema validation → (retry once with validation errors) → apply spec. Return spec + interpretation text + counts + uncertainty summary (e.g. "4 matches have uncertain ownership"). (~7 h)

6.4 `feature/nlq-ui` — The "Search or ask" box in the top bar on every page (owner, 12 Dec 2026; it takes over the satellite name search of 3.9, keeping the browsable list), in place of the box above the sidebar first written here. Original text: Query box above the sidebar; resulting spec rendered as editable filter chips in the existing sidebar; globe updates via the same store as Phase 3; example prompts. (~5 h)

**Done when:** eval suite ≥ agreed threshold (set in 6.1), costs capped, interpretation always shown and editable.

---

## Phase 7 — Backlog (pick as wanted)

Recommended order: passes first (README planned items; the main feature for people watching from the ground), then element history and radio.

- **7.1 Passes & visibility**: observer location (browser geolocation, opt-in), client-side pass prediction; add standard magnitude (McCants) for visual passes. (~10 h)
  - *Progress (7 Dec 2026):* PR 1 of 3 built (D-081, D-082): the Passes page (`/passes`), the card's "Passes over me" link, location by time zone, geolocation, map or dials, pass cards and table with CSV and calendar reminders, "Worth looking up for tonight", the FAQ topic. PR 2 built (D-083): Look now, the compass view for the moment of the pass, with the phone's compass corrected to true north (NOAA's World Magnetic Model); to be tried outdoors on a phone. After the owner's first preview (7 Dec 2026): Replay, Which satellites and When in every mode, Back closes a screen, Show on globe, the "Coordinates" tile, Look now on visible passes only. Then (D-085): All satellites, Choose (several) and Filter (the tracker's filters), with a pool of workers and a fast path for visible passes, long lists 50 at a time, brightness ranking ready for D-084's data, and the left panel as settings rows. Still to do: PR 3, McCants magnitudes (its own decision record); place names and big-city chips from Natural Earth, with the time zones, places and magnetic model published by the pipeline as app data (D-082 amended, 8 Dec 2026; built, awaiting review); "Next visible from <place>" on the tracker card.
  - *Live (8 Dec 2026):* the Passes page (PR #133), Look now (PR #140), passes for every satellite by filter or by choice (PR #141, D-085), the reference data (time zones, Natural Earth places, magnetic model) published by the pipeline (PR #142, D-082 amended), Replay with Use my compass (PRs #143, #145, D-083), and object sizes with an estimated brightness from GCAT, used for ordering only (PR #144, D-084). Took well past the ~10 h estimate. **Still to do:** McCants magnitudes (its own decision record) and "Next visible from <place>" on the tracker card; an outdoor compass test on a phone over HTTPS.
- **7.2 Pass export** — **Done** inside the Passes page (PR #133): pass lists download as CSV and add calendar reminders (`.ics`). A pass list as CSV and as calendar events (`.ics`). README planned item. (~2 h)
- **7.3 Element history**: append-only GP snapshot table (incremental model) → altitude/decay and manoeuvre plots per object. `raw_history` already keeps 90 days of GP in S3 to seed it. (~8 h)
  - *Scope set (owner, 12 Dec 2026):* orbit history per satellite, shown as height over time, from the snapshots the pipeline keeps plus a one-off backfill of earlier data. Orbit-change alerts depend on this and are not scheduled. **Not started.** (M, a few days, plus storage; the backfill is separate work; first estimate, not scoped)
  - *Decisions (owner, 12 Dec 2026; D-087, merged as Proposed in PR #151):* each element set is kept once, keyed by Space-Track's `GP_ID`; the full element set is kept, not a summary; it is kept for ever in a write-once store outside the warehouse, with a small dbt mart of the recent window; a one-off backfill from Space-Track's yearly archive files covers the objects in orbit today; the height chart waits for the backfill; published under Space-Track's blanket approval for basic SSA data, with the USSPACECOM citation and the conjunction caution.
  - *Progress (13 Dec 2026):* part (a), keeping every element set from each run, **built** in PR #160 (D-087): the write-once store `orbit_history/` in S3, the state upload, and `fct__gp_element_history` (the owner's "90 days, full kept columns"). The bucket rule for the new prefix is in the template, for the owner to apply after merge; until then the run skips the upload with a warning. **Still to do:** apply the template; seed the store from `raw_history/`, then lower `RawHistoryDays`; the backfill from the archive; the app's history file and the height chart.
  - *Stopgap applied (12 Dec 2026):* the `RawHistoryDays` stack parameter went from 91 to 400, so the raw copies (the oldest is from 16 Nov 2026) do not expire before the store exists. Lower it again once the store is seeded.
- **7.4 Radio**: SatNOGS DB frequencies/transmitters in the detail panel. SatNOGS DB data is CC BY-SA 4.0 (share-alike: the republished frequencies keep that licence, so a separate file) and SatNOGS is a community catalogue, not the original publisher, so it needs a recorded sourcing exception like CelesTrak's. **First count its coverage of active GEO and commercial communications satellites** (owner, 28 Nov 2026: analysts in comms are an audience; SatNOGS is likely strongest on amateur and CubeSat missions). (~6–8 h)
- **7.5 Re-entry**: Space-Track decay/TIP predictions as a "re-entering soon" layer. Brought forward onto the analyst track after 5.3 (28 Nov 2026). Decided in D-064 (owner, 29 Nov 2026): TIP is treated as covered by Space-Track's redistribution approval for "Satellite Decay and Reentry Data", cited to USSPACECOM; fetched daily with the existing run for now, so the view can be up to a day old and shows the message time (every 6 hours possible later, within Space-Track's limits; since 10 Dec 2026 the run is every 6 hours and D-078 has the forecasts fetched with each run, and the pages say so since PR #152); messages are appended in the warehouse, one row per message, in the tracking unit. **Data done** in PR #127 (D-076): the `tip` query in the Space-Track session, `raw_spacetrack.tip` appended by message ID, `fct__reentry_prediction`, and the `reentry_predictions` dataset; real messages have been published since 5 Dec 2026. **Views to build** (owner, 5 Dec 2026, on the prototype): Explore → Re-entries as an overview of "Coming down soon" and "History", a map with the latitude band and orbit path, a re-entry mode on the tracker, and a line on the satellite details. The spike's estimate was ~8 to 10 h. **Explore views done** in PR #129 (D-077): the overview, "Coming down soon" (map with band and path, timeline, table, just came down), a page per forecast object, History, and the lines on the Explore card, the home page and the satellite page; the longitude settled as degrees east from the first real messages. **Still to do:** the tracker's "Coming down soon" mode and details-panel line, and the forecasts' CSV download. (~4 h as first written)
  - *Added (owner, 12 Dec 2026):* re-entry uncertainty drawn on the globe, as part of the tracker's "Coming down soon" mode above: objects coloured by time left (with a word or a key as well, never colour alone), fall zones that fade as they get less certain, and wording that a prediction is not an impact point. Uses the `reentry_predictions` dataset already published; best built after the look refresh (3.19) so it is drawn once. **Not started.** (M, a few days; first estimate, not scoped)
- **7.5b Re-entry history** (owner, 29 Nov 2026): what has come down, for the analyst audience. Decided in D-064. **Data done** in PR #105: `fct__satellite_reentry` (every object GCAT records as having come down to Earth, read from its Current Catalog, because `satcat.tsv` lists an earlier phase for 779 of them), `dim__reentry_status` (GCAT's own wording, parsed from its phases page), `fct__satellite_launch_cohort`, sourced column definitions, and three GCAT-only datasets the app already serves: `reentries_recent` (the last 12 months, keyed by `jcat`), `reentry_summary` (per year by kind and by how they came down, with the median time in orbit) and `reentry_launch_cohorts` (share still in orbit by decade of launch). **Remaining:** the Explore tab that shows them (re-entries per year by kind, how they came down, time in orbit, share still in orbit by decade of launch, the most recent), which needs a UX discussion and a local preview with the owner first, must cope with a dataset being absent, and moves the FAQ's re-entry answers onto SatTrack's own figures (~5 h). Re-entered objects are summarised only, not searchable in the tracker; a tracker view of decaying orbits may be mocked up later. Separate from 7.5, which is predictions of what is about to come down. Mocked up 29 Nov 2026. **Explore view done** in PRs #122, #125 and #126 (D-075; owner's choices on the mock-up of 5 Dec 2026), with GCAT's programme and status wording added to the datasets. (~10 h)
- **7.6 Close approaches (conjunctions)** — **In scope, not yet scheduled; not started** (owner, 12 Dec 2026: "now firmly in scope"). Users have asked for them. In the menu they appear under Events (3.19), one row per close approach. (Not estimated; the ~8 h first written was for a different approach.)
  - *Data:* they will use "much more accurate data sources" than public element sets, because "TLEs/OMM are far too inaccurate". This replaces the first plan here, which was to draw CelesTrak's SOCRATES pairs. SatTrack's own element sets are not used to work out close approaches, in line with the caution that public orbit data must not be used for conjunction assessment.
  - *Quality bar (owner, 12 Dec 2026):* publicly available ephemerides with a propagator more accurate than SGP4 on public element sets, run on a much smaller set of objects than the tracker, so the app's performance is not seriously affected; not for commercial use, which leaves some leeway on sources. Every result carries plain commentary on its uncertainty, and an approach is not shown when its uncertainty swamps it (owner: "If close approaches are calculated as 100m but the uncertainty is 10km, this isn't something that should be presented").
  - *Candidate sources to investigate* (from the owner's research notes; none verified so far, so what each offers, who may use it and whether it may be republished are all **to be verified**): operator ephemerides and covariance data, for example the US Office of Space Commerce's TraCSS open data, operators' own published ephemerides (see 7.8), and CelesTrak SupGP (4.2).
  - *Needs its own decision record before anything is built,* covering: the sources, access and redistribution terms; how the probability or the miss distance is worked out; how it is shown with honest uncertainty; and the conjunction caution.
- **7.7 Deep-space view** (optional): JWST and other L1/L2/lunar/interplanetary craft from JPL Horizons, at a scale where L2 fits (SGP4 can't propagate these). (~8 h)
- **7.8 Operator ephemerides direct** (optional; Starlink files on Space-Track) — only if independence from CelesTrak SupGP is wanted; check licensing before republishing. (~6 h)

**Ideas chosen by the owner on 12 Dec 2026.** None is started. Sizes are first estimates, not scoped: S is about a day, M a few days, L a week or more. No order is set among them beyond what each depends on. Each is discussed and tried with the owner first (see the UX rule in "Working rules"). Three more of that day's choices extend existing lines: 7.3 (orbit history), 7.5 (re-entry uncertainty on the globe) and 7.6 (close approaches); the look refresh and its menu are 3.19, the fleet purpose groups 3.20, and the "Search or ask" box is in Phase 6. Where each item sits in the seven-tab menu is set by the rules in 3.19.

- **7.9 "How many satellites are in orbit?" page** — **Not started.** One headline number with its date, then the split into working, inactive, rocket bodies and debris, and a plain explanation of why published totals differ (what is counted, on which date, from which catalogue). Uses data already published; the figures must agree with the Explore summary (3.18) and the FAQ, and carry the Space-Track and GCAT citations. (S)
- **7.10 Hide-everything mode on the tracker** — **Not started.** One action hides every control over the globe and another brings them back, for screenshots and classroom screens. The credits and the caution stay visible; it works from the keyboard and on a phone, and the way back is always obvious. Goes with full screen (3.4b) and "Save image" (3.9); build it after the look refresh (3.19), which changes the controls it hides. (S)
- **7.11 The time bar shows when you have left "now"** — **Not started.** Past and future are each marked with a word and a colour (never colour alone), and speeds are named steps instead of bare multipliers. Extends the time bar of 3.15 and 3.5 (D-065, D-070); build it after the look refresh (3.19) if that moves the bar. (S)
- **7.12 Every chart links into the globe and copies as a picture** — **Not started.** "See these on the globe" on each chart opens the tracker with the same selection, and each chart can be copied or saved as a picture with its credits drawn in. The links use the filters in the tracker address that 3.18 added (the rest of the share link is in 3.5); a chart whose selection the filters cannot express needs a new filter field first. The picture shares its approach with "Save image" (3.9). (S to M)
- **7.13 A scorecard page for each large fleet** — **Not started.** For each large constellation: how many are in orbit, launches and re-entries in the last year, mass, and a 13-month trend. Depends on the satellite lifecycle mart (D-086, Proposed; built on branch `chore/lifecycle-mart`, 13 Dec 2026); fleets come from the CelesTrak groupings (3.14b's dataset gives the definition and source). Licensed targets (how many satellites a fleet is allowed) are shown only if a published, machine-readable source is found, since the pipeline keeps no hand-made lists. It is the same page as 7.16's page per fleet, and the fuller form of 5.3's views by constellation. (M to L)
- **7.14 Constellation shells** — **Not started.** Colour a fleet by shell (its groups of satellites at one height and tilt), with an expanded view that pulls the shells apart so each can be seen. Adds to the "Colour by" menu (3.13, 3.10). Depends on a rule, not yet designed, that puts each satellite in a shell from its orbit data alone; that rule is a pipeline field with its own decision record. (M)
- **7.15 A daily and weekly recap** — **Not started.** What reached orbit and what came down, by day and by week. Depends on the satellite lifecycle mart (D-086, Proposed; built on branch `chore/lifecycle-mart`, 13 Dec 2026); sits beside the launches view (3.18) and re-entry history (7.5b). (S to M)
- **7.16 Pages built to be cited** — **Not started.** A page per fleet, per country and per orbit, written in full by the server like the page per satellite (5.4): headings phrased as the questions people ask, a "last updated" date, and a "cite this page" block. Takes up 5.4's follow-ups (structured data, the sitemap) and the citation wording of 3.4's "Copy citation". The page per fleet is 7.13's scorecard, one page not two; the parts that need the lifecycle mart wait for it. (M)
- **7.17 An embeddable live view** — **Not started.** A small frame of the globe, or a live count, that other sites can place on their own pages. The credits and the caution stay visible inside the frame. Depends on a decision about the security headers, which today are written for SatTrack's own pages only (see the enforced CSP in 3.6), and on a check of the load each frame adds to the app. (M)
- **7.18 Watchlist** — **Not started, not scheduled.** A control at the right-hand end of the top bar that works across tabs: the visitor marks satellites, then an "only my watchlist" filter applies on the tracker, the events lists and passes; later, alerts and a digest. Kept in the browser first; accounts come later. No other roadmap line covers accounts or saved views, so this item is where they start, and accounts need their own decision record (what is stored, and privacy). (M for the browser-only version; first estimate, not scoped)
- **7.19 Classroom pack** — **Not started, not scheduled.** Material for teachers built on the site's own pages and data, listed under Site info in the menu (3.19). Goes with the hide-everything mode (7.10). Contents to be discussed with the owner. (Not sized)

**Added 13 Dec 2026 (owner),** so that phases 0–3 can close: manoeuvre detection, and two parts moved out of Phase 3. None is started.

- **7.20 Manoeuvre detection** — **Not started.** Manoeuvre detection from orbit history: orbit changes between consecutive element sets beyond decay and each object's own noise, persisting across later sets, shown as a time window with stated confidence; marks on the height chart, a recent-manoeuvres list under Events, per-fleet activity for 7.13; needs 7.3 and its own decision record on thresholds; not sized (first guess M–L).
- **7.21 Satellites dimmed in Earth's shadow** (from 3.11) — **Not started.** Satellites in Earth's shadow drawn dimmer; switches the worker to satellite.js's WASM `BulkPropagator` (zero-vector guard, parity-test row, `'wasm-unsafe-eval'` in the CSP) (D-029), with the performance measured against D-027's budget. The day and night shading of 3.11 ships with the look refresh (3.19, PR #162). (part of 3.11's ~6 h)
- **7.22 Camera presets** (from 3.5) — **Not started.** Preset views such as Earth, LEO close-up and GEO belt. 3.5's share link and phone sheet stay in Phase 3.

---

## Licensing & attribution checklist

- GCAT: CC-BY — cite "data from GCAT (J. McDowell, planet4589.org/space/gcat)" in the app footer/about page.
- Space-Track and CelesTrak: follow their user agreement / usage policy; attribute in the about page.
- Take data only from its original publishers; never republish another tracker's compiled data.
- CesiumJS: Apache 2.0; its `LICENSE.md` (which holds the third-party notices; the npm package has no NOTICE file) and `ThirdParty.json` ship with the self-hosted build (D-014, 3.7). Cesium ion (if used): check free-tier terms.
- SatTrack code: AGPL-3.0-only with a Contributor Licence Agreement (`CLA.md`) signed through CLA Assistant Lite (D-036, built in 3.7). Documentation written for SatTrack: CC BY 4.0. Every third-party component's licence and notice: `THIRD_PARTY_NOTICES.md`. The code licence does not change any data licence above.
- Space-Track fields in public outputs: cite "USSPACECOM via Space-Track.org" and keep the caution that public TLEs must not be used for conjunction assessment.
- CelesTrak SupGP: CelesTrak's usage policy.
- Close-approach sources (7.6): access and redistribution terms not yet verified; settle them in 7.6's decision record before any use.
- SatNOGS DB (radio, 7.4): CC BY-SA, attribute.
- Not yet verified: "SupGP covers ~77% of active satellites". Check it before quoting it anywhere public.

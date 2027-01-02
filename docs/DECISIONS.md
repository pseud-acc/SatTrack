# Architecture decisions

Why SatTrack's components are built the way they are. Each entry records the context, the decision, why it was
made, the options that were rejected and what follows from it. Add an entry in the PR that makes an architecture
decision. Don't rewrite an accepted entry: when a decision changes, add a new one that supersedes it and mark the
old one **Superseded by D-NNN**.

Entries D-001 to D-008 were recorded retrospectively on 22 Nov 2026 from the PRs that made them. D-013 to D-029
are reserved for the Cesium spike (plan 3.1).

Each entry has a record in [`decisions/`](decisions/) with the full trade-off analysis and when to revisit it.
Read the records a feature touches before scoping it.

| ID | Decision | Status | Date | Record |
|---|---|---|---|---|
| [D-001](#d-001-count-the-12-hour-gate-from-the-last-promoted-run) | Count the 12-hour gate from the last promoted run | Accepted; the gate's length amended by D-078 (3 hours) | 2026-11-20 | [record](decisions/D-001-gate-from-last-promoted-run.md) |
| [D-002](#d-002-keep-the-first-row-of-a-repeated-gcat-jcat) | Keep the first row of a repeated GCAT JCAT | Accepted | 2026-11-21 | [record](decisions/D-002-first-row-of-repeated-gcat-jcat.md) |
| [D-003](#d-003-carry-omm-elements-in-the-tracking-mart-only) | Carry OMM elements in the tracking mart only | Accepted | 2026-11-21 | [record](decisions/D-003-omm-elements-in-tracking-mart.md) |
| [D-004](#d-004-propagate-from-omm-keep-tle-lines-as-a-one-release-fallback) | Propagate from OMM; keep TLE lines as a one-release fallback | Accepted | 2026-11-21 | [record](decisions/D-004-propagate-from-omm.md) |
| [D-005](#d-005-build-each-propagator-once-per-element-set) | Build each propagator once per element set | Accepted | 2026-11-21 | [record](decisions/D-005-build-propagators-once.md) |
| [D-006](#d-006-show-wgs-84-geodetic-latitude-and-altitude) | Show WGS 84 geodetic latitude and altitude | Accepted | 2026-11-22 | [record](decisions/D-006-wgs84-geodetic-latitude-altitude.md) |
| [D-007](#d-007-stay-on-sgp4-improve-accuracy-through-fresher-elements) | Stay on SGP4; improve accuracy through fresher elements | Accepted | 2026-11-22 | [record](decisions/D-007-stay-on-sgp4.md) |
| [D-008](#d-008-fetch-celestrak-data-only-from-the-pipeline-never-retry-a-refusal) | Fetch CelesTrak data only from the pipeline; never retry a refusal | Accepted | 2026-11-21 | [record](decisions/D-008-celestrak-only-from-pipeline.md) |
| [D-009](#d-009-browser-data-file-one-record-per-object-with-the-warehouses-field-names) | Browser data file: one record per object, with the warehouse's field names | Accepted | 2026-11-22 | [record](decisions/D-009-browser-data-file-records.md) |
| [D-010](#d-010-data-contracts-two-core-datasets-feature-datasets-one-envelope) | Data contracts: two core datasets, feature datasets, one envelope | Accepted | 2026-11-22 | [record](decisions/D-010-data-contracts.md) |
| [D-011](#d-011-objects-file-covers-every-tracked-object-unknown-hidden-by-default) | Objects file covers every tracked object; UNKNOWN hidden by default | Accepted | 2026-11-22 | [record](decisions/D-011-objects-cover-every-tracked-object.md) |
| [D-012](#d-012-the-app-serves-the-data-files-with-threaded-workers-no-extra-cdn-account) | The app serves the data files, with threaded workers; no extra CDN account | Accepted | 2026-11-22 | [record](decisions/D-012-app-serves-data-files.md) |
| [D-013](#d-013-cesium-runs-as-a-js-module-inside-the-dash-page) | Cesium runs as a JS module inside the Dash page | Accepted | 2026-11-22 | [record](decisions/D-013-cesium-js-module-in-dash.md) |
| [D-014](#d-014-self-host-cesiumjs-and-satellitejs-fetched-and-hash-checked-at-build) | Self-host CesiumJS and satellite.js, fetched and hash-checked at build | Accepted | 2026-11-22 | [record](decisions/D-014-self-host-cesium.md) |
| [D-015](#d-015-propagate-in-a-web-worker-and-interpolate-on-the-main-thread) | Propagate in a Web Worker and interpolate on the main thread | Accepted | 2026-11-23 | [record](decisions/D-015-worker-propagation-interpolation.md) |
| [D-016](#d-016-payloads-by-default-rocket-bodies-and-debris-one-switch-away) | Payloads by default; rocket bodies and debris one switch away | Accepted; amended by D-049 | 2026-11-22 | [record](decisions/D-016-payloads-by-default.md) |
| [D-017](#d-017-colour-by-object-type-with-a-colour-by-menu) | Colour by object type, with a "Colour by" menu | Accepted; default superseded by D-050 | 2026-11-22 | [record](decisions/D-017-colour-by-type.md) |
| [D-018](#d-018-three-information-tiers-hover-click-panel-full-record) | Three information tiers: hover, click panel, full record | Accepted | 2026-11-22 | [record](decisions/D-018-three-information-tiers.md) |
| [D-019](#d-019-single-selection-with-per-satellite-toggles) | Single selection with per-satellite toggles | Accepted | 2026-11-22 | [record](decisions/D-019-single-selection-toggles.md) |
| [D-020](#d-020-time-scrubber-of-1-day) | Time scrubber of ±1 day | Accepted | 2026-11-22 | [record](decisions/D-020-time-scrubber-one-day.md) |
| [D-021](#d-021-one-viewer-for-3d-2d-and-columbus-retire-the-plotly-2d-tab) | One viewer for 3D, 2D and Columbus; retire the Plotly 2D tab | Accepted; Columbus dropped by D-079 | 2026-11-22 | [record](decisions/D-021-one-viewer-retire-plotly-2d.md) |
| [D-022](#d-022-natural-colour-earth-from-self-hosted-imagery) | Natural-colour Earth from self-hosted imagery | Provisional; point outline updated by D-050 | 2026-11-22 | [record](decisions/D-022-natural-colour-earth.md) |
| [D-023](#d-023-label-the-selected-satellite-and-close-up-the-nearest-20) | Label the selected satellite and, close up, the nearest 20 | Accepted | 2026-11-22 | [record](decisions/D-023-labels-selected-and-nearest.md) |
| [D-024](#d-024-shareable-links-carry-the-core-view-in-the-url-hash) | Shareable links carry the core view in the URL hash | Accepted | 2026-11-22 | [record](decisions/D-024-shareable-links-url-hash.md) |
| [D-025](#d-025-bottom-sheet-on-phones) | Bottom sheet on phones | Accepted | 2026-11-22 | [record](decisions/D-025-mobile-bottom-sheet.md) |
| [D-026](#d-026-constellations-from-celestraks-group-lists-credited) | Constellations from CelesTrak's group lists, credited | Accepted; partly superseded by D-043; amended by D-046; `constellation` field and operator groups superseded by D-047 | 2026-11-22 | [record](decisions/D-026-constellations-from-celestrak-groups.md) |
| [D-027](#d-027-a-measured-performance-budget-for-the-viewer) | A measured performance budget for the viewer | Accepted; how CI measures the main-thread budget superseded by D-110, the heap budget by D-117 | 2026-11-23 | [record](decisions/D-027-performance-budget.md) |
| [D-028](#d-028-phase-3-scope-the-core-plus-four-extensions) | Phase 3 scope: the core plus four extensions | Accepted | 2026-11-22 | [record](decisions/D-028-phase-3-scope.md) |
| [D-029](#d-029-javascript-sgp4-in-the-worker-now-wasm-when-shadow-dimming-lands) | JavaScript SGP4 in the worker now; WASM when shadow dimming lands | Accepted | 2026-11-22 | [record](decisions/D-029-worker-engine-js-then-wasm.md) |
| [D-030](#d-030-filter-spec-field-names-are-the-objects-datasets-labels-come-from-dbt-meta) | Filter spec field names are the objects dataset's; labels come from dbt `meta` | Accepted | 2026-11-22 | [record](decisions/D-030-filter-spec-field-names-and-labels.md) |
| [D-031](#d-031-filter-spec-shape-a-versioned-flat-and-list-of-clauses) | Filter spec shape: a versioned flat AND list of clauses | Accepted | 2026-11-22 | [record](decisions/D-031-filter-spec-shape-flat-and-list.md) |
| [D-032](#d-032-missing-values-in-the-filter-spec-are-explicit) | Missing values in the filter spec are explicit | Accepted | 2026-11-22 | [record](decisions/D-032-filter-spec-missing-values.md) |
| [D-033](#d-033-filterable-fields-are-hand-picked-types-values-and-labels-generated-from-dbt) | Filterable fields are hand-picked; types, values and labels generated from dbt | Accepted | 2026-11-22 | [record](decisions/D-033-filter-spec-allowlist-generated-schema.md) |
| [D-034](#d-034-one-set-of-conformance-cases-for-every-filter-spec-implementation) | One set of conformance cases for every filter spec implementation | Accepted | 2026-11-22 | [record](decisions/D-034-filter-spec-shared-conformance-cases.md) |
| [D-035](#d-035-the-servers-sidebar-filters-the-objects-dataset-no-fallback) | The server's sidebar filters the objects dataset; no fallback | Accepted | 2026-11-22 | [record](decisions/D-035-sidebar-filters-the-objects-dataset.md) |
| [D-036](#d-036-licence-agpl-30-only-with-a-contributor-agreement-signed-through-cla-assistant-lite) | Licence: AGPL-3.0-only, with a contributor agreement signed through CLA Assistant Lite | Accepted | 2026-12-13 | [record](decisions/D-036-licence-agpl-and-cla.md) |
| [D-037](#d-037-pipeline-warnings-email-a-summary-without-failing-the-run) | Pipeline warnings email a summary without failing the run | Accepted | 2026-11-23 | [record](decisions/D-037-pipeline-warnings-email-without-failing.md) |
| [D-038](#d-038-fetch-the-self-hosted-viewer-files-in-the-buildpacks-binpost_compile-hook) | Fetch the self-hosted viewer files in the buildpack's `bin/post_compile` hook | Accepted | 2026-11-24 | [record](decisions/D-038-vendor-fetch-in-post-compile-hook.md) |
| [D-039](#d-039-celestrak-groups-at-most-once-a-day-and-no-request-for-20-hours-after-a-refusal) | CelesTrak groups: at most once a day, and no request for 20 hours after a refusal | Accepted | 2026-11-23 | [record](decisions/D-039-celestrak-group-fetch-cadence.md) |
| [D-040](#d-040-celestrak-groups-raw-tables-in-the-warehouse-replaced-all-or-nothing-never-holding-a-unit) | CelesTrak groups: raw tables in the warehouse, replaced all or nothing, never holding a unit | Accepted | 2026-11-23 | [record](decisions/D-040-celestrak-groups-storage-and-failure.md) |
| [D-041](#d-041-security-headers-ship-with-the-viewer-flag-cesium-needs-a-decision-before-the-csp-is-enforced) | Security headers ship with the viewer flag; Cesium needs a decision before the CSP is enforced | Accepted | 2026-11-24 | [record](decisions/D-041-security-headers-report-only.md) |
| [D-042](#d-042-ci-checks-the-viewers-start-up-with-fixed-budgets-and-a-same-runner-comparison-against-the-target-branch) | CI checks the viewer's start-up with fixed budgets and a same-runner comparison against the target branch | Accepted; comparison rule amended 2026-12-07 (proposed, #136) | 2026-11-24 | [record](decisions/D-042-ci-first-positions-threshold.md) |
| [D-043](#d-043-flag-space-stations-from-celestraks-stations-group) | Flag space stations from CelesTrak's `stations` group | Accepted | 2026-11-24 | [record](decisions/D-043-space-station-flag-from-celestrak.md) |
| [D-044](#d-044-app-design-direction-deep-navy-left-filter-panel-own-design-tokens-on-plain-bootstrap-5) | App design direction: deep navy, left filter panel, own design tokens on plain Bootstrap 5 | Accepted | 2026-11-24 | [record](decisions/D-044-app-design-direction.md) |
| [D-045](#d-045-colour-by-menu-gets-its-own-task-straight-after-33) | "Colour by" menu gets its own task straight after 3.3 | Accepted | 2026-11-24 | [record](decisions/D-045-colour-by-menu-own-task.md) |
| [D-046](#d-046-tdrss-keeps-only-relay-satellites-constellation-membership-checked-against-names) | TDRSS keeps only relay satellites; constellation membership checked against names | Accepted; amended by D-047 | 2026-11-24 | [record](decisions/D-046-tdrss-relay-satellites-and-name-check.md) |
| [D-047](#d-047-constellations-and-satellite-systems-celestrak-first-completed-from-gcat) | Constellations and satellite systems: CelesTrak first, completed from GCAT | Accepted | 2026-11-25 | [record](decisions/D-047-constellations-and-satellite-systems.md) |
| [D-048](#d-048-one-filter-spec-store-drives-every-view-the-browser-filters-in-the-worker) | One filter-spec store drives every view; the browser filters in the worker | Accepted | 2026-11-26 | [record](decisions/D-048-one-filter-spec-store-drives-every-view.md) |
| [D-049](#d-049-the-tracker-opens-on-every-active-satellite-space-junk-mode-adds-inactive) | The tracker opens on every active satellite; Space junk mode adds Inactive | Accepted | 2026-11-26 | [record](decisions/D-049-tracker-defaults-active-satellites-junk-mode-adds-inactive.md) |
| [D-050](#d-050-the-globe-is-coloured-by-status-by-default-with-no-point-outline) | The globe is coloured by status by default, with no point outline | Accepted | 2026-11-26 | [record](decisions/D-050-globe-coloured-by-status-no-outline.md) |
| [D-051](#d-051-the-filter-panel-shows-its-own-state-count-segments-rows-and-chips) | The filter panel shows its own state: count, segments, rows and chips | Accepted | 2026-11-26 | [record](decisions/D-051-filter-panel-behaviour.md) |
| [D-137](#d-137-google-analytics-removed-a-privacy-page-a-cookie-free-count-off-until-it-can-save) | Google Analytics removed; a privacy page; a cookie-free count, off until it can save | Proposed; storage open; replaces D-094's decision 1 | 2026-12-30 | [record](decisions/D-137-privacy-and-visitor-count.md) |

---

## D-001 Count the 12-hour gate from the last promoted run
**Status:** Accepted, 2026-11-20 (#48). **Component:** pipeline state (`infra/state/sattrack_state.py`).

**Context.** The gate stops a run within 12 hours of the last one, to protect the Space-Track quota. It counted from
the last fully OK run, so after a run that promoted data with warnings, the next scheduled run could start again too soon.

**Decision.** Count from `last_promoted_at`: the last run whose data went live, OK or with warnings. Fall back to
`last_ok_at` for manifests written before the key existed.

**Why.** What should space runs out is new data going live, not a clean result. Counting from promotion keeps runs
apart whenever data actually changed.

**Consequences.** `--force` still skips the gate for manual runs. Lowering the gate for several runs a day is a
separate, deliberate change (plan 4.1).

## D-002 Keep the first row of a repeated GCAT JCAT
**Status:** Accepted, 2026-11-21 (#51). **Component:** dbt `int__jsr__launch_events`.

**Context.** GCAT's launch log gave two failed-launch Kuiper payloads each the same JCAT (F01824, F01834) on 15 Nov.
The primary-key test failed and the pipeline held all GCAT details for five days.

**Decision.** Keep the first row per JCAT in GCAT's own file order (`_source_row_number`). Report a repeated JCAT as a
warning; more than 10 still stop the update.

**Why.** GCAT's maintainer adds corrections after the original entry, so the first row is the valid one. A fixed rule
from source order needs no hand-maintained list and keeps details flowing.

**Rejected.** Dropping every duplicated row: it lost valid launches. A manual exclusion list: it breaks the rule that
the pipeline runs unattended.

## D-003 Carry OMM elements in the tracking mart only
**Status:** Accepted, 2026-11-21 (#50). **Component:** dbt `fct__gp_elements`.

**Decision.** The full OMM element set (mean motion derivatives, revolution number, element set number, ephemeris type,
classification) goes into the tracking mart, not `fct__satellite_master`.

**Why.** Since #42 the app takes elements from the tracking mart, which updates every run. The master is held whenever
GCAT enrichment fails, so elements there would go stale.

**Consequences.** A warning-level check flags any `ephemeris_type` other than 0 (SGP4).

## D-004 Propagate from OMM; keep TLE lines as a one-release fallback
**Status:** Accepted, 2026-11-21 (#54, #56). **Component:** app export and `helper__satellite_position.py`.

**Context.** TLE lines cannot hold catalogue numbers above 339,999 (Alpha-5's limit). SupGP is published only as OMM,
and the browser propagator planned for Phase 3 (satellite.js) reads OMM directly.

**Decision.** Export the OMM fields in `satcat_tle.csv` and build each propagator with `sgp4.omm.initialize`. TLE lines
are used only when a row has no complete OMM set, for one release. A satellite without TLE lines is still exported.
sgp4 refuses satellite numbers above 339,999, so those are built with number 0, which is only a label.

**Why.** It removes the catalogue-number ceiling and puts the app on the format every later phase uses.

**Evidence.** Across 19,736 satellites the position change is median 0.00 m, 99th percentile 5.6 m, maximum 236 m
(high-drag LEO two days after epoch, from OMM's extra digits of B* and eccentricity). For the ISS, TLE and OMM land
within 0.2 m of each other, both about 1.1 km from NASA's ephemeris.

## D-005 Build each propagator once per element set
**Status:** Accepted, 2026-11-21 (#56). **Component:** `helper__satellite_position.py`.

**Context.** Building a propagator costs about 15× more than propagating it, and every callback rebuilt all of them.

**Decision.** Cache the propagators in each worker process, keyed by the catalogue number plus every value they are
built from. Build them at start-up, and propagate all satellites in one vectorised `SatrecArray` call.

**Why.** Updating all ~19,700 satellites went from 188 ms to 116 ms per callback, and the 2D ground track from 71 ms
to 42 ms, for about 20 MB per worker. The full-value key means a corrected element set republished with the same
epoch can't be served from a stale propagator.

**Rejected.** Keying by (satellite, epoch) only (Copilot review). Fully vectorised construction: the sgp4 library builds
one propagator per call, and the cache already takes construction out of the callbacks.

## D-006 Show WGS 84 geodetic latitude and altitude
**Status:** Accepted, 2026-11-22 (#56). **Component:** `helper__satellite_position.py`.

**Context.** Positions were converted to latitude and altitude on a sphere. Checked against outside data, the ISS showed
about 19 km off on the map and up to 13 km low in altitude.

**Decision.** Geodetic latitude and height above the WGS 84 ellipsoid (Kelso's iteration, vectorised). Longitude is
unchanged. The 3D globe still draws a sphere.

**Why.** Maps and other trackers use WGS 84. With the same TLE as wheretheiss.at, SatTrack now gives identical
latitude, longitude and altitude. Against NASA's ISS ephemeris the displayed position went from 18.8 km to 0.97 km
(median).

## D-007 Stay on SGP4; improve accuracy through fresher elements
**Status:** Accepted, 2026-11-22. **Component:** propagation (server now, browser from Phase 3).

**Decision.** Keep SGP4. Improve accuracy with fresher element sets (several runs a day, plan 4.1) and SupGP
(plans 4.2–4.3), not with another propagator.

**Why.** Space-Track's GP elements are fitted for SGP4; another propagator would misread them. SGP4-XP needs its own
element sets and a licensed binary library. Operator ephemerides (OEM) cover only a few hundred objects for a few days.
The measured ISS error grows from 0.75 km in the first 12 h after epoch to about 2 km at 36–48 h, so element age is
the main source of error.

**Revisit.** OEM for a few objects (e.g. the ISS from NASA) in pass prediction (Phase 7).

## D-008 Fetch CelesTrak data only from the pipeline; never retry a refusal
**Status:** Accepted, 2026-11-21 (#55). **Component:** plan 4.2 SupGP ingest.

**Context.** CelesTrak blocked the owner's home IP after old local scripts fetched too often.

**Decision.** Only the pipeline on GitHub Actions downloads SupGP. Download each group at most once per CelesTrak
update, using the bulk files. Treat a 403, a 429 or an HTML body as "no SupGP this run": keep GP and don't retry. Warn
only after 3 refused days in a row, because GitHub's runners share IP addresses with other users.

**Why.** A block is hard to lift, and GP keeps the app working without SupGP.

## D-009 Browser data file: one record per object, with the warehouse's field names
**Status:** Accepted, 2026-11-22 (plan 2.1). **Component:** the app's browser data file and its reader in the browser.

**Context.** From Phase 3 the browser propagates every tracked object itself (32,652 on 21 Nov: payloads, rocket
bodies, debris). It needs one file holding each object's OMM element set and the fields the filters use. Planned uses
mix bulk work (propagating, filtering, grouping all objects) with single-object work (click, detail panel, pass
prediction, per-satellite pages, API).

**Decision.**
- The file holds one record per object, sorted by `satcat_id`, under a header with `schema`, `count`, `generated_at`
  and `run_id`.
- Field names are the dbt mart column names (`satcat_id`, `mean_motion`, `operational_status`, …), with no renaming
  and no lookup tables. The browser gets satellite.js's OMM names by uppercasing the element fields' names, a fixed
  rule rather than a table.
- On load the browser builds its own columns (typed arrays) and an id index, in a Web Worker. That form is derived
  each time and never stored.

**Why.**
- Each record stands on its own: a bad value affects one object, every record can be checked against a JSON Schema
  before publishing, and any older file can serve as the fallback.
- Bulk operations run equally fast once the browser has built its columns: filtering all objects takes about 1 ms
  either way.
- The columnar file's only advantage is first load: +26 ms on a laptop, +152 ms at 4× CPU (mid-range phone) and
  +0.33 MB to download with Brotli (1.70 against 1.37 MB). That's paid once per new dataset and stays off the page's
  main thread.

**Rejected.**
- One list per field with lookup codes (smallest, 1.61 MB gzip): the codes couple two structures that can drift
  apart, and a missing or reordered entry silently shifts values onto the wrong objects.
- One list per field with real names: the same alignment risk, and single-record work (clicks, pass prediction, the
  list view, debugging) needs a rebuild step.
- NDJSON (one record per line): slower to parse (+17 ms laptop, +35 ms at 4×), with no header for the object count.

**Evidence.** Measured on the warehouse of 21 Nov (32,652 objects, 27 fields) in headless Chromium, best of 3:

| | records | columns, real names | NDJSON |
|---|---|---|---|
| Raw / gzip / Brotli | 23.7 / 2.44 / 1.70 MB | 8.8 / 1.63 / 1.37 MB | 23.7 / ≈2.44 / ≈1.70 MB |
| Parse + build columns, laptop / 4× CPU | 43 / 271 ms | 17 / 119 ms | 60 / 306 ms |
| Browser memory once loaded | 15.1 MB | 13.4 MB | 15.1 MB |
| Filter all objects, 4× CPU | 1.2 ms | 1.0 ms | 1.5 ms |
| Read one full record, 4× CPU | 8 µs | 27 µs | 13 µs |

**Consequences.** The pipeline validates every record against a JSON Schema and checks the count and unique, sorted
ids. Lists stay JSON arrays (empty, not null, when there are none). Element numbers are never rounded. The format is
documented in `docs/app-data-contract.md`. Scope and delivery are separate decisions.

## D-010 Data contracts: two core datasets, feature datasets, one envelope
**Status:** Accepted, 2026-11-22 (plan 2.1). **Component:** every data file the pipeline publishes for the app.

**Context.** The roadmap and growth plan need many datasets over time: the globe, the detail panel, re-entries,
conjunctions, radio frequencies, element history, the replay and event pages. Defining them one by one risks
incompatible shapes and files that can drift between runs.

**Decision.**
- **Core datasets:** `objects` (every tracked object, loaded on every page) and `object_detail` (loaded per satellite
  on demand). `object_detail`'s shape is documented in 2.1; its file ships with the detail panel (3.4).
- **Feature datasets** are added with the feature that needs them: `reentries`, `conjunctions`, `transmitters`,
  `element_history`, `catalogue_history`, `launch_sites`, `organisations`, `events`.
- **The envelope every dataset shares:**
  - a header with `dataset`, `schema`, `count`, `generated_at`, `run_id`, `key`, `attribution` and `caution`;
  - records keyed by `satcat_id`, with the warehouse's field names;
  - lists as arrays and gaps as `null`;
  - additive changes only, so a renamed field or a changed meaning raises `schema`;
  - one JSON Schema per dataset in `app/contracts/`, every record validated before publishing.
- **One manifest:** `app/current.json` lists every dataset of a run with its path, SHA-256 and schema version, and the
  app loads all of a run's files or none.

**Why.** Datasets can be added and changed independently without breaking readers. `satcat_id` joins them without
relying on position. Each file carries its own licence, so SatNOGS's CC BY-SA data never mixes with CC BY or
Space-Track data. A run is always loaded as a consistent whole.

**Rejected.** One growing file with everything: it would slow the first load and mix licences. Separate ad-hoc formats
per feature: they drift apart and each needs its own reader.

## D-011 Objects file covers every tracked object; UNKNOWN hidden by default
**Status:** Accepted, 2026-11-22 (plan 2.1). **Component:** the `objects` dataset.

**Decision.** Include every object in the GP feed (32,652 on 21 Nov: 19,742 payloads, 10,179 debris, 2,219 rocket
bodies, 512 `UNKNOWN`), each with Space-Track's `object_type`. The 512 `UNKNOWN` objects are Space-Track analyst
objects named "TBA - TO BE ASSIGNED", with no international designator, GCAT match, launch year or owner. They are
included, and the UI hides them unless switched on. Display defaults for debris and rocket bodies are set by the
Cesium spike (3.1).

**Why.** The re-entry layer, conjunctions, statistics, the replay and bright passes all need rocket bodies and
debris. Including them costs 0.72 MB against payloads only (1.70 against 0.98 MB with Brotli). The `UNKNOWN` rule
comes straight from the source data, costs 0.03 MB, and keeps real tracked objects available.

**Consequences.** The filter spec (2.2) needs a fixed rule for missing values. It's needed anyway, for the 2 payloads
without a launch year and the 515 objects without an owner.

## D-012 The app serves the data files, with threaded workers; no extra CDN account
**Status:** Accepted, 2026-11-22 (plan 2.1). **Component:** delivery of the data files; `Procfile`.

**Context.** The S3 bucket is private and also holds the warehouse, logs and state. Heroku's router buffers only 1 MB
of each response; gunicorn's default sync workers (2) handle one request each, so a download the buffers can't
absorb holds a whole worker until the client has read it.

**Measured** (CI build check, 22 Nov, PR #59 control): with sync workers, four slow downloads of a 3 MB file
blocked nothing (the socket buffers took it all; pages answered in 1 ms), but a 24 MB file held both workers and a
page request timed out after 20 s. With `--threads 4`, pages answered in 1 ms during the 24 MB downloads. So at
today's 1.70 MB the risk is small; it grows with the data files (all `object_detail` records ≈ 8–15 MB).

**Decision.** The pipeline writes the pre-compressed file beside the CSV, listed in `app/current.json`. The app loads
it at start-up and serves it with an ETag. gunicorn runs threaded workers (`--threads 4`), so a slow download
occupies one thread and not the worker.

**Why.**
- No AWS changes, the bucket stays private, and the file always comes from the same run as the CSV.
- Local runs and CI use it the same way as the CSV.
- The threads remove the slow-client risk before the data files grow, at no memory cost, and CI's build check
  tests it at a size that does block sync workers.

**Rejected.**
- Cloudflare in front: one more account and a DNS move to maintain, which the owner rejected for its management overhead.
- A public S3 file or CloudFront now: new AWS resources, CORS and cache invalidation, with no need at today's traffic.
- Short-lived S3 links: CORS on the private bucket, links that break when the key is rotated, and awkward caching.
- Splitting the file below 1 MB: multi-part loads add failure modes.

**Revisit.** If traffic needs a CDN (e.g. the growth plan's launch posts), use AWS CloudFront in the existing account
through CloudFormation: no new account and no DNS change.

## D-013 Cesium runs as a JS module inside the Dash page
**Status:** Accepted, 2026-11-22 (plan 3.1). **Component:** the tracker page.

**Context.** Phase 3 replaces the Plotly 3D and 2D figures with a CesiumJS globe. The sidebar, list view and routing
stay in Dash. The viewer needs the filters from Dash and has to report clicks back.

**Decision.** Dash renders an empty `html.Div(id="globe")` that no callback ever writes to. Code in
`static/viewer/`, loaded only on the tracker page, mounts the Cesium viewer in it. Filters reach the viewer through
a `dcc.Store` and a clientside callback; a click goes back through `dash_clientside.set_props` on a second store,
which server callbacks read for the detail panel and list.

**Why.** The module has the whole Cesium API, so hover labels, orbit paths and every planned extension are possible.
No npm toolchain. Frame rate is the same as with the alternatives because the same Cesium code runs either way.

**Rejected.** A custom Dash component: adds an npm build to the repo, CI and Heroku for no feature the viewer needs.
A separate page in an iframe: a second document in memory on phones, and selection sync through `postMessage`.

**Consequences.** A test asserts that no callback outputs to the globe div. Viewer logic is tested with Playwright
against state the viewer exposes. Viewer code never goes in `assets/`, which Dash adds to every page.

## D-014 Self-host CesiumJS and satellite.js, fetched and hash-checked at build
**Status:** Accepted, 2026-11-22 (plan 3.1). Supersedes the roadmap's "load CesiumJS from a CDN".
**Component:** front-end dependencies; the Heroku and CI builds.

**Context.** Subresource Integrity covers only the script tag's file. Cesium then loads its workers, assets and
imagery from its base URL, which SRI doesn't check. The app serves Plotly itself today and has no CSP yet.

**Decision.** `vendor/cesium.lock` pins Cesium and satellite.js versions and their npm tarball hashes. A script run
by the Heroku build and CI's Heroku-identical build downloads each tarball, verifies the hash, extracts the files
the viewer uses (about 10.2 MB of Cesium's 22.8 MB build) and writes a manifest of per-file hashes. They're served
from a versioned `static/vendor/` path with long-lived caching. A hash mismatch fails the build and the live release
stays. No Cesium ion account or token.

**Why.** No third-party server at runtime; every file is verified, not just Cesium.js; the CSP stays `'self'`
(plus `worker-src 'self'`, and `'wasm-unsafe-eval'` once WASM is used, D-029); upgrades happen only through a PR.

**Rejected.** jsDelivr with SRI: unverified workers and assets, and a runtime dependency on the CDN. Committing the
files: about 10 MB of git history per upgrade. An npm bundle: a new toolchain.

**Consequences.** The slug grows by about 10 MB, so Phase 3's "slug not materially increased" check becomes a budget
(within 15 MB). Dependabot can't see the versions, so a weekly workflow (proposed in its PR) opens an issue for new
releases. CI fails on any off-site request and on CSP violations.

## D-015 Propagate in a Web Worker and interpolate on the main thread
**Status:** Accepted, 2026-11-23 (plan 3.1; provisional on 22 Nov until the real-phone run). **Component:** the viewer.

**Context.** Propagating all 32,652 objects takes 19–30 ms on a laptop's main thread; phones are 4–6× slower.

**Decision.** A Web Worker loads the data, builds the satellite.js records and computes positions on a fixed grid of
simulation time. The main thread interpolates linearly between the two samples around the current time. A small
controller widens the step (0.25–10 s of simulation time) when worker passes or frames are slow, or play speed is
high. The engine inside the worker is D-029.

**Why.** Linear interpolation over 1 s is off by about 1 m in low orbit (midpoint error s²/8R; 110 m at 10 s),
against ~15 km per pixel at a whole-globe view, so the calculation rate can drop freely. One code path degrades
gracefully on slow devices.

**Rejected.** Main thread every frame: 2–11 fps at 4–6× CPU. Worker at a fixed 1 Hz: fast play speeds and very slow
devices degrade badly. Two code paths: double testing for no visible gain.

**Evidence.** Laptop at 4–6× CPU: 20–32 fps and first positions in 1–1.7 s with the worker, against 2–11 fps and
3–12 s without. Real phone (Adreno 740), 23 Nov: 59–60 fps with payloads and with all 32,652 objects, main thread
1.6–2.8 ms a frame. Detail in `docs/cesium-architecture.md`.

## D-016 Payloads by default; rocket bodies and debris one switch away
**Status:** Accepted, 2026-11-22 (plan 3.1). Completes D-011's display defaults. **Component:** the viewer.

**Decision.** The globe opens with payloads (19,742). Rocket bodies and debris have their own toggles and a "space
junk mode" switch turns both on. UNKNOWN stays hidden (D-011).

**Why.** The owner's call: use cases vary, and people should switch space junk on rather than be met with a cluttered
first view. It also lightens first render on phones.

## D-017 Colour by object type, with a "Colour by" menu
**Status:** Accepted, 2026-11-22 (plan 3.1); debris colour superseded by D-100 (17 Dec 2026). **Component:** the viewer.

**Decision.** Points are coloured by type by default, matching the D-016 toggles. A menu switches to orbit class,
status, owner or constellation (D-026), with a legend that follows it.

**Rejected.** Type only (loses today's owner and status views); orbit class by default.

## D-018 Three information tiers: hover, click panel, full record
**Status:** Accepted, 2026-11-22 (plan 3.1). **Component:** the viewer and the list view.

**Decision.** Hover: name, type, orbit, owner. Click: a panel with altitude, speed, period, element age and launch.
"More" opens the full record in the list view. A tap replaces hover on touch screens. Hover picking is throttled to
about 20 a second. Every data string is written with `textContent`.

## D-019 Single selection with per-satellite toggles
**Status:** Accepted, 2026-11-22 (plan 3.1). **Component:** the viewer.

**Decision.** One selected satellite at a time. Its panel has three toggles: orbit path (one period, past faded; 3D),
follow camera (3D) and ground track (switches the view to 2D).

**Why.** The owner's call: each is the user's choice for the selected satellite, not a fixed behaviour.
Multi-select is left for later.

## D-020 Time scrubber of ±1 day
**Status:** Accepted, 2026-11-22 (plan 3.1). **Component:** the viewer.

**Decision.** Our own scrubber covering ±1 day from now, with a Now button, play/pause and speeds 1×–1000×. The panel
shows element age at the displayed time.

**Why.** SGP4 drifts by roughly 1–3 km a day from the element epoch in low orbit; the owner chose a window tighter than
the ±3 days proposed. Look-ahead stops at 24 h.

**Rejected.** Now-only controls (no replay); Cesium's timeline widget (dated, poor on phones, unbounded range).

## D-021 One viewer for 3D, 2D and Columbus; retire the Plotly 2D tab
**Status:** Accepted, 2026-11-22 (plan 3.1). **Component:** the tracker page.

**Decision.** Cesium's scene modes replace both Plotly tabs. Every satellite shows in 2D.

**Why.** One renderer and one position path; D-019's ground-track toggle needs it.

**Consequences.** PNG export is rebuilt from the Cesium canvas (D-028). Ground tracks split at ±180°.

## D-022 Natural-colour Earth from self-hosted imagery
**Status:** Accepted (provisional), 2026-11-22 (plan 3.1). **Component:** the viewer.

**Decision.** Natural Earth II, which ships with Cesium (public domain). No external tile servers and no Cesium ion.

**Why.** The owner's call, to revisit with point styling. Brightness and saturation are runtime layer settings, so a
muted look later is a small change or a user toggle.

**Rejected.** NASA GIBS tiles: a runtime third-party dependency, against D-014.

## D-023 Label the selected satellite and, close up, the nearest 20
**Status:** Accepted, 2026-11-22 (plan 3.1). **Component:** the viewer.

**Decision.** The selected satellite is always labelled. When zoomed in, the ~20 nearest objects are labelled too;
the worker finds them with each sample. N and the zoom threshold are set within the performance budget (D-027).

## D-024 Shareable links carry the core view in the URL hash
**Status:** Accepted, 2026-11-22 (plan 3.1). **Component:** the viewer.

**Decision.** The hash carries a format version, satellite, time, 2D/3D mode, colour mode and type toggles. The camera
follows from the selection. Each field is parsed against an allowlist, the hash is capped in length, nothing from it is
written as HTML, and the user's location is never included. A time outside the ±1-day window shows "now" with a
notice.

**Why.** Reproduces what matters with a small format that's easy to validate. The hash never reaches the server.

**Rejected.** Full state with camera (larger format to maintain); short links stored on the server (storage and
abuse handling).

**Consequences.** Check before release whether Google Analytics records the hash.

## D-025 Bottom sheet on phones
**Status:** Accepted, 2026-11-22 (plan 3.1). **Component:** the tracker page.

**Decision.** On phones the globe fills the screen and one bottom sheet holds time (peek), filters or the selected
satellite (half) and details (full). Desktop keeps the sidebar.

**Rejected.** Today's collapsible sidebar (covers the globe); floating buttons with separate overlays.

## D-026 Constellations from CelesTrak's group lists, credited
**Status:** Accepted, 2026-11-22 (plan 3.1); partly superseded by D-043 (the `stations` group is downloaded as a flag); amended by D-046 (`tdrss` counts only members named TDRS); the `constellation` field and the operator groups superseded by D-047. **Component:** pipeline; the `objects` dataset; the viewer's credits.

**Context.** Colouring by constellation (D-017) needs membership the data doesn't have. GCAT matches CelesTrak for
the broadband fleets but has no plane labels for Galileo, GLONASS or Globalstar and few for Iridium; CelesTrak's
groups reflect new launches within hours.

**Decision.** The pipeline downloads CelesTrak's groups under D-008 and CelesTrak's usage policy (CSV, compressed,
once per update, stop on any non-200, wait 15 minutes after a 5xx) and adds a `constellation` field to each object.
Groups come from a config list: constellations (starlink, oneweb, kuiper, qianfan, hulianwang, iridium-NEXT,
globalstar, orbcomm, gps-ops, glo-ops, galileo, beidou, tdrss, dmc), then operators (planet, spire, intelsat, ses,
eutelsat, telesat); every other group is excluded. An object in two groups takes the first in config order. Display
names are CelesTrak's group titles without "Operational". A test warns when CelesTrak's index shows a new group. The
viewer credits "Constellation groups: CelesTrak (Dr T.S. Kelso)". CLAUDE.md records this as the one exception to
"never republish another tracker's compiled data".

**Why.** Membership comes from the source rather than rules SatTrack writes, and it's current. CelesTrak's usage
policy (16 Nov 2026) covers download behaviour and is silent on redistribution; the owner treats that silence as
permission, with credit.

**Rejected.** GCAT families only (gaps above); name-prefix rules (a hand-maintained list); an automatic threshold on
name prefixes (misgroups COSMOS, OBJECT and USA).

**Consequences.** Risk accepted: the permission rests on an interpretation. If CelesTrak objects, fall back to the
GCAT rule (a family from the leading letters of psatcat's `Program`, counted when at least 50 active payloads carry
plane labels). Delivered as a pipeline task parallel to 3.2; a manual workflow (#62) provides the same files for
local testing, because the owner's IP is blocked by CelesTrak.

## D-027 A measured performance budget for the viewer
**Status:** Accepted, 2026-11-23 (plan 3.1; provisional on 22 Nov until the real-phone run); how CI measures the
main-thread budget superseded by D-110 (median of at least 120 frames; the 5 ms limit stands), the heap budget by D-117
(read after a full garbage collection; the 80 MB limit stands). **Component:** the viewer;
its tests.

**Decision.** Laptop (reference: Intel Iris Xe): 60 fps, main thread ≤ 5 ms a frame, first positions ≤ 1.5 s, heap
≤ 80 MB. At 4× CPU with payloads: ≥ 24 fps and first positions ≤ 2 s. At 6× CPU with all objects: ≥ 20 fps. Phones
capped at 30 fps. If frames stay below 20 fps for 5 s with space junk mode on, the viewer suggests switching debris
off; it never switches it off itself.

**Why.** Set from the spike's numbers with a margin, so a regression shows as a failed check rather than an opinion.

**Evidence.** Spike matrix in `docs/cesium-architecture.md`. Real phone (Adreno 740, 23 Nov): 59–60 fps uncapped,
main thread 1.6–2.8 ms, first positions 0.9–1.2 s, with payloads and with all objects. A high-end phone, so the
throttled targets still stand in for mid-range and low-end.

**Consequences.** CI has no GPU: main-thread time, load time and heap are CI checks; frame rates are a release step on
the reference laptop (median of 3 runs, 2 fps tolerance). Each feature PR reports its main-thread cost; raising the
budget needs a decision entry.

## D-028 Phase 3 scope: the core plus four extensions
**Status:** Accepted, 2026-11-22 (plan 3.1). **Component:** the roadmap.

**Decision.** Phase 3 is the core (3.2–3.6 and D-013 to D-027) plus search and fly-to, save image (PNG), constellation
colouring (D-026) and day/night with shadow dimming. Re-estimated at ~55–65 h, split into core and extension tasks in
the roadmap.

**Why.** The owner's call: each fills a gap the review found (PNG export was the one feature that would be lost) or
uses data already in hand.

**Consequences.** Constellation colouring waits for the pipeline task that adds the `constellation` field. Shadow
dimming is the trigger to move the worker to WASM (D-029).

## D-029 JavaScript SGP4 in the worker now; WASM when shadow dimming lands
**Status:** Accepted, 2026-11-22 (plan 3.1). **Component:** the viewer's worker.

**Decision.** The worker hides the engine behind one interface, `compute(dates) → positions`. 3.2 ships satellite.js's
JavaScript `propagate()`. Switch to its WASM `BulkPropagator` when day/night shadow dimming is built (D-028), or
earlier if a real phone shows high-speed play degrading.

**Why.** JavaScript wins on safety and upkeep: failed objects come back as NaN (WASM returns a silent (0, 0, 0)), the
CSP needs no `'wasm-unsafe-eval'`, and it's easier to debug. WASM wins on bulk work: 2–3× faster (20 against 51 ms a
pass on the laptop), built-in sun and shadow calculators, less battery. Tally across 24 areas: JS 7, WASM 8, tie 9.

**Consequences.** The switch adds a zero-vector guard, a parity-test row and `'wasm-unsafe-eval'` in the CSP. In a
worker, import maps don't apply: import the WASM runtime and module by path.

## D-030 Filter spec field names are the objects dataset's; labels come from dbt `meta`
**Status:** Accepted, 2026-11-22 (plan 2.2). **Full analysis:** [decisions/D-030](decisions/D-030-filter-spec-field-names-and-labels.md).

Spec clauses use the `objects` dataset's field names (D-010). The label people see comes from the mart column's
`config: meta: label:` in the dbt YAML, written into the schema as the field's `title`; the build fails without one.
Users never see a snake_case name.

## D-031 Filter spec shape: a versioned flat AND list of clauses
**Status:** Accepted, 2026-11-22 (plan 2.2). **Full analysis:** [decisions/D-031](decisions/D-031-filter-spec-shape-flat-and-list.md).

`{"version": 1, "clauses": [{"field", "op", "value"}]}`, AND-ed; ops `eq`, `in`, `not_in`, `between`,
`contains_any`, `is_missing`. A nested tree waits for evidence: the analysis file lists the NL-query and UI
triggers that would justify a version 2.

## D-032 Missing values in the filter spec are explicit
**Status:** Accepted, 2026-11-22 (plan 2.2). **Full analysis:** [decisions/D-032](decisions/D-032-filter-spec-missing-values.md).

No clause matches a missing value unless it says so (`null` in an `in` or `contains_any` list, `include_missing` on
`between`, or `is_missing`); `not_in` is the exact complement of `in`. "Unknown" in the UI is `null` in the spec.

## D-033 Filterable fields are hand-picked; types, values and labels generated from dbt
**Status:** Accepted, 2026-11-22 (plan 2.2). **Full analysis:** [decisions/D-033](decisions/D-033-filter-spec-allowlist-generated-schema.md).

`app/contracts/filter_fields.yml` lists the nine filterable fields; `pipeline/scripts/build_filter_spec_schema.py`
generates `app/contracts/filter_spec.schema.json` from it and the mart YAML; a pipeline test fails CI if the committed
schema is stale.

## D-034 One set of conformance cases for every filter spec implementation
**Status:** Accepted, 2026-11-22 (plan 2.2). **Full analysis:** [decisions/D-034](decisions/D-034-filter-spec-shared-conformance-cases.md).

`tests/contracts/filter_spec_cases.json` (records, specs, hand-worked expected ids, invalid specs) is run by pytest
now and by the browser implementation in Phase 3.

## D-035 The server's sidebar filters the objects dataset; no fallback
**Status:** Accepted, 2026-11-22 (plan 2.2). **Full analysis:** [decisions/D-035](decisions/D-035-sidebar-filters-the-objects-dataset.md).

At start-up the app builds a filter table from the `objects` dataset and the sidebar selects the CSV's rows by
`satcat_id`: no name mapping. Measured on the full export: 0.86 s, ~81 MB peak and ~15 MB kept per worker. A missing
or bad dataset stops start-up with a `FATAL` log line (and fails CI's build check); there is no fallback. Rejected:
renaming the CSV's columns until 3.6, and falling back to that. Merged only after production published `objects.json`.

## D-036 Licence: AGPL-3.0-only, with a contributor agreement signed through CLA Assistant Lite
**Status:** Accepted, 2026-12-13 (owner; roadmap 3.7, PR #165). **Component:** `LICENSE`, `NOTICE.md`,
`THIRD_PARTY_NOTICES.md`, `CLA.md`, `CONTRIBUTING.md`, `.github/workflows/cla.yml`, the About page. Record:
[D-036](decisions/D-036-licence-agpl-and-cla.md).

**Context.** The repo had no licence, so the code was "all rights reserved"; `pyproject.toml` named MIT from an
earlier version. The owner wants the code open, hosted forks to share their changes, and the option of other terms
later (for example a paid tier) without asking every past contributor again.

**Decision.** Code AGPL-3.0-only ("Copyright (C) 2026 Francis Obiora Nwobu", `SPDX-License-Identifier:
AGPL-3.0-only` in the README and `NOTICE.md`, no per-file headers); the About page links to the source of the
running commit (section 13). Documentation CC BY 4.0; third-party material and data keep their own terms. Outside
contributors sign `CLA.md`, the Harmony Individual CLA v1.0 with outbound Option Five ("any licence", while the
contribution also stays under the licence in use when it was submitted), adapted under CC BY 3.0, governing law
England and Wales. Signing through CLA Assistant Lite, pinned to v2.6.1's commit
`ca4a40a7d1004f18d9960b404b97e5f30a505a08`, signatures on the unprotected orphan branch `cla-signatures`. No company
CLA for now (employer approval under section 3(c)) and the bot's record as the signature: both **revisit before any
licence sale**, as is a lawyer's review of the agreement.

**Why.** AGPL is the copyleft that reaches a hosted service. Harmony Option Five states the relicensing right in
words and promises the AGPL version stays; the Apache ICLA is written for the ASF and relicenses only implicitly.

**Rejected.** MIT or Apache-2.0 (closed hosted copies allowed); GPL-3.0 (no hosted-copy obligation); a DCO (no
relicensing right); cla-assistant.io (third-party app with repo access, signatures outside the repo).

**Consequences.** No outside PR merges until the CLA check passes; the owner makes it required after merge. The
workflow needs two owner-approved exceptions before it can run: `pull_request_target` (the only trigger that gives
fork PRs the write token the action needs; the job never checks out PR code) and `contributor-assistant/github-action`
on the repo's Actions allow-list. The action is archived: if it breaks, fork it or move to cla-assistant.io.

**Evidence.** AGPL text from gnu.org (sha256 in the record); Harmony and Apache texts; CLA Assistant Lite README;
the repo's Actions settings; PyPI and Cesium licence metadata in `THIRD_PARTY_NOTICES.md`; `tests/app/test_pages.py`.

## D-037 Pipeline warnings email a summary without failing the run
**Status:** Accepted, 2026-11-23. **Component:** the run report and the `notify` job in `pipeline.yml`.

**Context.** Any result other than OK failed the job so GitHub would email the owner. On 23 Nov a run published all
its data but failed on a source-freshness warning: a misleading alert. Warn-severity checks didn't alert at all.

**Decision.** A unit not published, a non-zero exit or stale data is still a problem and fails the job. A warn check
or a stale source in a run with no problem is a warning: the job passes, and a separate `notify` job (only
`issues: write`) comments the public summary on the open "Pipeline warnings" issue, or opens it, so GitHub emails the
owner on every such run. The next run without warnings closes it. Each warning shows how long it has lasted, from
Elementary's per-run results and `audit.source_freshness`.

**Why.** A red run should mean data didn't go live. The issue needs no new account or AWS change.

**Rejected.** Email through AWS SES (new AWS resources); an annotation only (warnings go unseen); emailing only when
the warnings change (the owner chose every run).

**Consequences.** A permanent warning emails every run, so it gets fixed or its severity changed by decision (#65).

## D-038 Fetch the self-hosted viewer files in the buildpack's `bin/post_compile` hook
**Status:** Accepted, 2026-11-24 (owner, after comparing the process flows of each option). **Component:** the Heroku build and CI's Heroku-identical build.

**Context.** D-014 has the builds download, verify and extract Cesium and satellite.js but not how a build runs the
script. The pinned classic `heroku/python` buildpack (v362) runs an app's `bin/post_compile` after installing the
dependencies with uv, from the app root, with the app's Python on `PATH` and `CACHE_DIR` set; a non-zero exit fails
the build.

**Decision.** `bin/post_compile` runs `python vendor/fetch.py --cache "$CACHE_DIR/sattrack-vendor"`: npm registry only,
sha512 checked against `vendor/cesium.lock`, listed files only, pre-compressed copies, a manifest of SHA-256s. The app
re-verifies the manifest at start-up and leaves the viewer off if anything differs.

**Why.** Supported by the pinned buildpack with uv; no Heroku config change; CI's build check runs it unchanged.

**Rejected.** A second (Node) buildpack (config change, npm toolchain); fetching at start-up (runtime registry
dependency); release phase (files don't reach the slug); committing the files (D-014).

**Consequences.** About +6.8 MB of compressed slug (limit 15 MB, enforced by the build check). A registry outage fails
a build and the live release stays.

## D-039 CelesTrak groups: at most once a day, and no request for 20 hours after a refusal
**Status:** Accepted, 2026-11-23. **Component:** `sattrack_ingest/celestrak_groups.py` and
`config.py`; reused by SupGP (4.2).

**Context.** D-026 and D-008 say once per update, stop on any non-200, wait 15 minutes after a 5xx, never retry a
refusal. They don't say how often the daily run downloads, or what "never retry" means across runs.

**Decision.** Download only when the landed copy is at least 20 hours old. Any refusal stops the download at once,
is recorded in `audit.source_refusal`, and blocks every CelesTrak request for 20 hours; the last copy stays.
A refusal that lasts 3 days shows as the source's freshness warning (D-008, D-037).

**Why.** Membership changes slowly; one download a day holds whatever the schedule becomes (4.1) and never repeats a
refusal the same day, which more than covers the 15-minute rule.

**Rejected.** Every 2-hour update (load for no gain); weekly (new batches uncoloured for days); a human reset after a
refusal (breaks the 14-day rule).

**Consequences.** Membership up to a day old; both limits are one-line config changes.

## D-040 CelesTrak groups: raw tables in the warehouse, replaced all or nothing, never holding a unit
**Status:** Accepted, 2026-11-23. **Component:** `raw_celestrak`, the `celestrak` dbt source,
`fct__satellite_master`.

**Context.** D-026 says keep the last good copy; it doesn't say where, what a partial download does, or how a first
run with nothing to keep behaves.

**Decision.** Land the group CSVs (with CelesTrak's `GROUP` value in front), the index page's groups and titles, and
the config list (`config.py`) as `raw_celestrak.*` tables, like every other source, carried by the warehouse and
`raw_history`. Replace members and index only when the index and every configured group arrive and parse; a first run
with nothing creates empty tables. The models run in the enrichment unit and every CelesTrak check warns.

**Why.** No state-script or infra change; precedence always sees one snapshot; CelesTrak can never hold positions or
details.

**Rejected.** Files in S3 (infra change); per-group replacement (mixed snapshots); a dbt seed for the config
(breaks the layering rules).

**Consequences.** The index title parser is tested on a trimmed copy of the live page (23 Nov 2026, run 45099334610).

## D-041 Security headers ship with the viewer flag; Cesium needs a decision before the CSP is enforced
**Status:** Accepted, 2026-11-24 (owner; B chosen after a prototype); headers on every response since D-080; enforced since roadmap 3.6 (13 Dec 2026; the USGS tile host dropped; see the record). **Component:** response headers
(`app/core/viewer.py`) and `vendor/cesium.lock`.

**Context.** 3.2 asks for a report-only CSP (`'self'`, `worker-src 'self'`, no `'wasm-unsafe-eval'`) and HSTS. The
page shell already loads Google Analytics, the Bootswatch theme, Font Awesome, Google Fonts and (2D tab) USGS tiles.
Measured: Cesium 1.147.0 compiles five WebAssembly modules and runs `(0,eval)("this")` as it loads; under an enforced
policy without `'unsafe-eval'` Cesium doesn't load.

**Decision.** With `SATTRACK_CESIUM_VIEWER` on only: `Content-Security-Policy-Report-Only` (same origin, inline scripts
by hash, the shell's existing third parties listed, `'wasm-unsafe-eval'`, never `'unsafe-eval'`) and
`Strict-Transport-Security: max-age=86400` (no subdomains, no preload). Cesium's one `(0,eval)("this")` is patched to
`globalThis` at vendoring (a `[[package.patch]]` in the lock; the build fails unless it matches exactly once). The
policy is enforced at roadmap 3.6, when Plotly's `blob:` workers go.

**Why.** Production unchanged until the flag flips; report-only can't break a page; a one-day HSTS is reversible.

**Rejected.** Headers on every page now (changes production in a flag-off release); allowing `'unsafe-eval'`
(weaker for every script; the patch works: prototype 24 Nov); enforcing before 3.6 (breaks the Plotly 2D map).

**Consequences.** Browser tests fail on any CSP violation except the Plotly map's `blob:` workers (removed in 3.6).
Each Cesium upgrade re-checks the patch; 3.7 lists the patched file in the notices.

## D-042 CI checks the viewer's start-up with fixed budgets and a same-runner comparison against the target branch
**Status:** Accepted, 2026-11-24 (owner). **Component:** `tests/e2e/test_viewer.py`, `.github/workflows/app-e2e.yml`.

**Context.** D-027: first positions <= 1.5 s on the reference laptop, checked in CI. GitHub's runners render the globe in
software on the CPUs the worker needs (CI 1.40-1.98 s, laptop 0.84-1.48 s), so raw time on a runner is a weak signal;
a fixed 3.0 s limit would let start-up degrade by up to 50% unseen.

**Decision.** Fixed budgets that don't depend on runner speed (bytes before first positions <= 5 MB, only the shown
types' records built first, heap <= 80 MB, main thread <= 5 ms a frame, first positions <= 3.0 s as a backstop), plus,
on pull requests, three cold visits each to this branch and the target branch (checked out by CI), interleaved on the
same runner and compared phase by phase: a phase fails when over 20% and over 150 ms slower. Both tables go to the
job summary. 1.5 s stays the laptop release check.

**Why.** Runner speed cancels out in the comparison, the fixed budgets catch extra work and downloads directly, and a
failure names the phase.

**Rejected.** 3.0 s alone (drift unseen); 1.5 s in CI (flaky); warn only (ignorable); a calibration benchmark
(approximate); two workers (optimises for CI).

**Consequences.** ~2 minutes more CI on pull requests. #70 has no baseline (main has no viewer). Issue #72: anchored
baseline for gradual drift, data-growth checks, #70's laptop figures as the first anchor.

**Amended 2026-12-07 (accepted by the owner, issue #136).** The comparison failed 5 of 105 PR runs on unchanged start-up code: a
visit on a busy runner now and then gains 200-500 ms building the records, and the median of 3 moved when two of the
three were hit. Now: 5 visits a side, each phase compared on the lower quartile (second fastest), and a flagged round
confirmed by 5 more visits a side before failing, the verdict from all 10. Limits unchanged (20% and 150 ms). On a noise
model fitted to those 105 runs: false failures from ~5% to under 0.01% (0.3% if slow patches last a
whole round); a +300 ms slow-down still fails 99% of the time
(+250 ms: 90%). ~10-20 s more CI, ~20 s more on a flagged run. Rule and simulation: `tests/e2e/startup_stats.py`,
`tests/e2e/test_startup_stats.py`; evidence in the record.

## D-043 Flag space stations from CelesTrak's `stations` group
**Status:** Accepted, 2026-11-24 (owner). Partly supersedes D-026 ("every other group is excluded"). **Component:**
pipeline (`sattrack_ingest/config.py`, `int__celestrak__space_station`, `fct__satellite_master`); the `objects` dataset.

**Context.** D-026 excludes CelesTrak's "Space Stations" group (`stations`: the ISS and Tiangong modules and the
spacecraft visiting them, 17 objects on 22 Nov 2026). The owner wants it.

**Decision.** Download `stations` with the other included groups, as its own kind `station`, and add
`flag_space_station` (integer 1/0, never null) to `fct__satellite_master` and the `objects` dataset. Station groups
never name a constellation.

**Why.** The constellation field keeps its meaning, and the flag works whatever the colour mode (labels, search, a
filter later).

**Rejected.** `stations` as a constellation value (mixes the two; a docked Dragon would be a "constellation"); a later
separate PR (a second contract change).

**Consequences.** One more CelesTrak request per download; a new required field in `objects.schema.json`.

## D-044 App design direction: deep navy, left filter panel, own design tokens on plain Bootstrap 5
**Status:** Accepted, 2026-11-24 (owner, from mock-ups of three looks, three filter layouts and three build
approaches). Superseded in part by [D-090](#d-090-the-look-refresh-theme-b-ibm-plex-sans-and-the-nasa-sky-and-city-lights-as-committed-pictures) (colours and font). **Component:** every app page: the Dash shell, the tracker's filter panel and the viewer's chrome.

**Context.** The viewer (3.2) and its filters (3.3) are about to go into the Dash shell. An audit of the live site on
24 Nov found two Bootstrap versions on every page (Dash auto-loads `assets/bootstrap.css` and `bootstrap.min.css`, an
old Bootstrap 4.5 Cyborg build, beside `dbc.themes.CYBORG`, Bootstrap 5.3 from the jsDelivr CDN), five accent colours,
white inputs on black, inline font sizes in Python, a header pushing the viewer down ~240 px (globe 958 × 530 px in a
1366 × 900 window, from Plotly's `calc(70vh - 100px)`), and filters with no match count.

**Decision.** Look B "Deep navy": blue-black chrome, one teal accent `#2bb3a3` kept clear of the data colours (payloads
`#56B4E9`, rocket bodies `#E69F00`, debris `#CC79A7`, D-017), 6 px corners, hairline borders, no card shadows. Filters
F1: a left panel, collapsible to a thin strip, with a live match count, changes applied at once, type toggles with
swatches and counts, segmented status and orbit controls, "More filters" rows showing their value, active-filter chips
with "Clear all", and no "Clear Orbits" (D-019); phones keep the bottom sheet (D-025). Any satellite search offers a
browsable list as well as typing (users include children and casual visitors; PR #73 closed). Build: plain Bootstrap 5
plus SatTrack's own `tokens.css` (colours, type scale, spacing, radius) shared by the shell and the viewer; remove the
two `assets/` Bootstrap files and `dbc.themes.CYBORG`; commit Bootstrap 5.3's CSS and the font under `assets/`, each
pinned by a SHA-256 unit test; inline SVGs replace Font Awesome. Tokens (`--st-*`, full table in the record): Source Sans
3, 15 px app base and 16 px reading text, type sizes 12–28 px, 4 px spacing steps, text and accent at least 6.3:1 on the
panel, `#04201c` text on teal. A new task 3.12 before 3.3 (~8–10 h), which also makes the globe fill the window below a
compact top bar, with a full-screen button.

**Why.** One accent can't be mistaken for data; a left panel has room for the filters phases 4–6 add without covering
the globe; one Bootstrap and one tokens file end the conflicts and give the viewer the same colours as the shell.

**Rejected.** Look A neutral graphite and C light shell (two themes to maintain); filters F2 floating on the globe
(covers it) and F3 top bar (crowds as filters grow); keeping Cyborg and overriding it (keeps the conflict and
`!important` chains); another component library such as Mantine (rewrites every layout); an empty type-to-search box;
fonts Inter and IBM Plex Sans; a 14 px app base; fetching the CSS and font through `vendor/cesium.lock` (with the
viewer flag off the app reads no vendor files); self-hosting Font Awesome or keeping its CDN.

**Consequences.** Phase 3 grows by ~10–12 h (3.12, and 3.3 from ~4 h to ~6 h). Every page changes look in one release.
The CSP drops the theme, font and icon hosts (D-041 option E). ~330 KB of committed CSS and font, upgraded by hand.

## D-045 "Colour by" menu gets its own task straight after 3.3
**Status:** Accepted, 2026-11-24 (owner). **Component:** roadmap Phase 3 (the viewer's "Colour by" menu and legend).

**Context.** D-017 asks for a "Colour by" menu (orbit class, status, owner, constellation), but only the constellation
option was scheduled (3.10).

**Decision.** A new task, 3.13 `feature/cesium-colour-by` (~3 h), straight after 3.3: the menu and legend with object
type (default), orbit class, status and owner. 3.10 then adds constellation to it.

**Why.** The core ships the menu D-017 asks for, in the 3.3 panel's look, as a PR small enough for one week.

**Rejected.** Folding it into 3.10 (an extension; ties the menu to CelesTrak work); folding it into 3.3 (too big for
one week).

**Consequences.** Phase 3 core grows by ~3 h; 3.10 depends on 3.13.

## D-046 TDRSS keeps only relay satellites; constellation membership checked against names
**Status:** Accepted, 2026-11-24 (owner); amended by D-047 (no prefix is needed any more, the dmc exception is gone, and the name check
excludes members of system groups). Amends D-026 (membership is the group's CSV, except for groups with a
member-name prefix). **Component:** pipeline (`sattrack_ingest/config.py`, `stg__celestrak__group_config`,
`int__celestrak__satellite_constellation`, a warning check); `constellation` values in the `objects` dataset.

**Context.** CelesTrak's `tdrss` group ("Tracking and Data Relay Satellite System (TDRSS)") lists the 8 TDRS relay
satellites and 17 spacecraft that use them (HST, ISS (ZARYA), TERRA, AQUA, MMS 1-4, NOAA 20, ...; fetch run
45061938995), so the first run with #69 gave those 17 the TDRSS constellation. An audit of all 20 constellation and
operator groups found no other group mixing in other spacecraft.

**Decision.** The config gives a group an optional member-name prefix (`CELESTRAK_MEMBER_NAME_PREFIX`; only
`tdrss`: `TDRS`), landed in `raw_celestrak.group_config` and staged as `celestrak_group_member_name_prefix`; the
intermediate model counts a member of such a group only when its CelesTrak `OBJECT_NAME` starts with the prefix. A
warning check (D-037) flags constellation memberships whose name lacks the group's prefix, else the group's most
common leading word, and a prefix that matches no member. Operator groups are not name-checked. The check's
exceptions (owner, 24 Nov 2026) live in one logic macro, `helper__flag_member_name_fits_group`, a `case when` with one
branch each: dmc is not checked (CelesTrak's "Disaster Monitoring" group spans several programmes; its 5 non-DMC
members keep the constellation), and hulianwang also accepts names starting GUOWANG. Remove the GUOWANG branch when
Space-Track renames those objects; revisit dmc if CelesTrak narrows the group.

**Why.** The owner keeps TDRSS but only for the relay satellites; one config entry, visible in the warehouse, is
deterministic and needs no list of NORAD ids. The data-derived leading word handles COSMOS (GLONASS) and GSAT
(Galileo) without exceptions.

**Rejected.** Dropping `tdrss` (the owner wants it); a hand list of the 17 NORAD ids (goes stale); the title's first
word as the check's expected string (76 warnings today and a list of exceptions); checking operator groups (~125
warnings on legitimate fleet names); accepting 13 known warnings a day (they would hide new ones).

**Consequences.** 17 objects lose the TDRSS name at the next CelesTrak download; no contract change. With the macro's
exceptions the check is quiet on today's data (it would otherwise warn on 8 GUOWANG-30 objects and 5 dmc members);
dmc is not name-checked while its exception stands.

## D-047 Constellations and satellite systems: CelesTrak first, completed from GCAT
**Status:** Accepted, 2026-11-25 (owner). Supersedes D-026's `constellation` field and its operator groups; amends
D-046. **Component:** pipeline (config, the ad-hoc seed `manual_satellite_grouping`, the constellation and system
models, `dim__satellite_constellation`, `dim__satellite_system`, `fct__satellite_system`, `fct__satellite_master`); the
`objects` dataset (schema 2). Record: [D-047](decisions/D-047-constellations-and-satellite-systems.md).

**Context.** `constellation` mixed constellations (Starlink), systems (GPS, TDRSS) and operator fleets (SES). The
owner's definitions: a constellation is near-identical satellites working together; a system is non-identical
satellites working together, and a satellite can belong to several.

**Decision.** Three fields replace `constellation`: `satellite_constellation_name`, `primary_satellite_system_name`,
`satellite_system_names` (primary first). CelesTrak is the golden source: constellations are its constellation groups;
systems are its system groups, keeping members whose names fit the group (exclusion) and completed with every own GCAT
payload sharing a kept member's programme family; `sarsat` gives hosted Cospas-Sarsat memberships; `sbas` is an
umbrella term whose members name their system before "/PRN" (EGNOS, WAAS, GAGAN, SDCM, SOUTHPAN). An ad-hoc seed holds
the few CelesTrak lacks, each with its publisher's quote: PlanetScope, Sentinel-1/2/3; NavIC, QZSS, JPSS, GOES,
Copernicus Sentinels; hosted MSAS and BDSBAS (GPS.gov PRN register). `gnss` and the operator groups are not downloaded.
Accepted-values warnings flag new names.

**Why.** The owner's rule (25 Nov 2026): the publisher's grouping first, no hand-maintained list beyond a handful of
sourced rows, deterministic SQL, new values flagged by tests. GCAT keeps retired members a CelesTrak list drops.

**Rejected.** A seed of every grouping (drifts; owner rejected it); systems from GCAT alone (no system field); systems
split from CelesTrak's `gnss` (it lists SBAS hosts; GNSS is an umbrella term); one "SBAS" system (also an umbrella term).

**Consequences.** `objects` schema 1 → 2. 17 CelesTrak groups downloaded instead of 21. System names are CelesTrak's
titles. Dev build on 21 Nov data: GPS 80 (37 active), GLONASS 142, Galileo 33, BeiDou 63, TDRSS 12, DMC 12, Starlink
11,203, PlanetScope 120.

## D-048 One filter-spec store drives every view; the browser filters in the worker
**Status:** Accepted, 2026-11-26 (owner's 3.3 answers of 24 Nov 2026; built in 3.3a). **Component:** the filter panel,
the Cesium viewer and worker, the Plotly 3D/2D and list callbacks. Record:
[D-048](decisions/D-048-one-filter-spec-store-drives-every-view.md).

**Decision.** A page-level `filter-spec` store, built and validated in Python from the panel's controls and rendered
with the starting spec, is the one input of the globe (through the clientside bridge), Plotly 3D, 2D and the list.
Object types are panel switches and an `object_type` clause; the globe's overlay toggles go. The browser's
`static/viewer/filter_spec.js` (no imports, no eval; rules generated from the schema) runs in the worker, which masks
its records without reloading; it passes the shared conformance cases in Chromium. Q8 (search S2), Q4 (server count),
Q9 (flag via config var at the end of 3.3b), Q10 (Clear Orbits into Plotly 3D) are for 3.3b.

**Why.** One spec builder; every view agrees; filtering off the main thread; no data reload; D-042 unchanged.

**Rejected.** A JavaScript spec builder (no conformance cases); eight inputs per Plotly callback; main-thread
filtering; Ajv (needs `new Function`, blocked by D-041's policy).

## D-049 The tracker opens on every active satellite; Space junk mode adds Inactive
**Status:** Accepted, 2026-11-26 (owner). Amends D-016; replaces the 24 Nov 3.3 answer Q1. Record:
[D-049](decisions/D-049-tracker-defaults-active-satellites-junk-mode-adds-inactive.md).

**Decision.** Opens on status Active, every orbit class, payloads, the whole launch-year range (16,576 objects on the
21 Nov data). Space junk mode on also ticks Inactive and off restores the status, because almost all rocket bodies
and debris are Inactive (all but 6 of 12,398); a note under the type switches says so.

**Rejected.** Active + LEO + GEO (hides the MEO navigation systems); all payloads in any status (24 Nov Q1);
status for payloads only (OR across fields, D-031's version-2 trigger).

## D-050 The globe is coloured by status by default, with no point outline
**Status:** Accepted, 2026-11-26 (owner's choice of 24 Nov 2026; built in 3.3a). Supersedes D-017's default; updates
D-022's provisional outline. Record: [D-050](decisions/D-050-globe-coloured-by-status-no-outline.md).

**Decision.** Points take `--st-active` (soft red) and `--st-inactive` (grey) from the design tokens, with no
outline. Colour by type becomes an option of 3.13's "Colour by" menu.

## D-051 The filter panel shows its own state: count, segments, rows and chips
**Status:** Accepted, 2026-11-26 (owner's 3.3 answers of 24 Nov 2026; details built in 3.3b). **Component:** the filter
panel. Record: [D-051](decisions/D-051-filter-panel-behaviour.md).

**Decision.** One server callback turns the panel's control values (through the spec's own builder) into the live
count, "matching / total" per type, zero-match hints, chips and "More filters" summaries. Status is one choice
(Active / Inactive / All); orbit any combination. A chip's remove button widens its control; the type chip has none;
"Clear all" restores the opening values (D-049). "More filters" rows are native `<details>`. One callback owns chip
removal, Clear all and junk mode. No Update button; search lists set once (Q8 S2); Clear orbits in the Plotly 3D tab.

**Why.** The count can't disagree with the spec; nothing runs at load; no callback per row; no property set twice.

**Rejected.** Summaries from the `filter-spec` store (empty when no type or orbit is on); chips that reset to the
default; collapse components with a callback per row.

## D-052 The globe goes on in production now, Plotly 3D goes, and the tracker is made usable on phones
**Status:** Accepted, 2026-11-27 (owner, after #84 went live and the tracker was close to unusable on a phone); the off
switch removed by D-080.
**Component:** the tracker page, the Cesium viewer, the filter panel, search. Record:
[D-052](decisions/D-052-globe-on-and-usable-on-phones.md).

**Decision.** The globe is on unless `SATTRACK_CESIUM_VIEWER` switches it off (kept as an off switch until 3.6);
Plotly 3D is removed; only the open tab holds a view (the 2D map built on open, the list not re-sent unchanged).
Search is a browsable list drawn in the page from `/data/search.json`, derived by the app from the objects dataset
(stations first, newest launches first; type to narrow), replacing both dropdowns. Filters open in the browser. The
globe draws on demand (request-render mode, ~4 draws a second untouched), with a dimmed Earth (the owner's "shade 2"),
a navy base colour, 3 px distance-scaled dots in a darker red (#e8564a), hover/tap labels (3.4's first tier) and a
loading bar rendered with the page in `div#globe` (amends D-013's empty div). The panel's type swatches give way to an
Active/Inactive key.

**Why.** Measured on full data at phone size with a 4x-slowed CPU: the main thread was busy 98% of the time (every
frame drawn, every tab rendered), the dropdowns cost 5 s, a filter change took 5.7 s and opening Filters 2.5 s;
after: 32%, 0.2 s, 1.1-1.5 s and 0.8-0.9 s. A Plotly zoom fix was tried and dropped (little effect at full scale).

**Rejected.** Keeping Plotly 3D beside the globe (keeps the slowest view); more Plotly fixes (redraw cost of ~16,600
points); type-only search (owner rejected in #73); full dropdown lists loaded on first open (still freezes on a phone).


## D-053 Rocket bodies and debris are always Inactive
**Status:** Accepted, 2026-11-27 (owner). Updates D-049's note. Record:
[D-053](decisions/D-053-rocket-bodies-and-debris-always-inactive.md).

**Decision.** In `fct__satellite_master`, Space-Track's `ROCKET BODY` and `DEBRIS` objects are always
`operational_status = 'Inactive'`; where GCAT had said Active, `operational_status_source` is
`space_track_object_type`. The panel note says "always" instead of "almost all".

**Why.** Status came from GCAT only and fell through to its current catalog for non-payloads, making 6 of 12,398
rocket bodies and debris Active (26 Nov data). One deterministic rule; no manual list.

**Rejected.** Keeping GCAT's status (junk shown as working satellites); a manual exceptions list (breaks the
unattended pipeline rule).

## D-054 Selecting a satellite: a sourced detail panel, the object_detail file, and search that follows the filters
**Status:** Accepted, 2026-11-28 (owner, after trying each part on a laptop and a phone). Updates D-010, D-018, D-019,
D-024 and D-052. Record: [D-054](decisions/D-054-selection-panel-and-object-detail.md).

**Decision.** A click, tap, search pick or shared link (`#v=1&sat=25544`) selects one object: a ring and name label,
and a panel with a plain headline (status with operating/transmitting dates, owner, operator, manufacturer, live
height with orbit type, speed, GEO longitude, launch, constellation count; exact values only) and "More details"
sections that each show their source and date, with uncertainty marked in place. Link and Cite copy a share link and
a citation; Orbit, Ground track and Follow toggles; "–" minimises to a pill, "×" clears. On phones a small card that
expands and drags, its top always in view. The details come from a new `object_detail` dataset (same keys as
`objects`), fetched once by the worker on the first selection: 0.72 MB Brotli on 28 Nov 2026. On the globe a search
pick selects and flies without changing the filters (an object the filters hide is pinned); browsing the search list
shows what the filters show, typing finds the rest under "Hidden by your filters", and group headings with jump links
reach the debris in one tap.

**Why.** Two audiences (children and casual visitors; analysts and journalists who need facts they can cite); every
UX choice tried by the owner on a phone first. The whole-file fetch reuses D-012's delivery and keeps the server's
memory flat; a per-object route would make each worker hold ~33k parsed records.

**Rejected.** A per-object route; comparisons ("as heavy as 3 cars"); the full card at once on phones; an unlabelled
"Clear"-only control; the search list following the filters strictly; type buttons inside the search; junk first in
junk mode.

## D-055 The selection card's sections open on their own, and the tracker has a full-screen mode
**Status:** Accepted, 2026-11-28 (owner). Updates D-054. Record:
[D-055](decisions/D-055-card-sections-and-full-screen.md).

**Decision.** The card's sections (Identity, Organisations, Launch, Orbit, Physical, Status, Group) each open on
their own, and the browser remembers which a visitor keeps open. A description line under the name, built only from
the data ("Active satellite · Communications · SpaceX"; "Rocket body · launched 2018"). A "Full screen" button makes
the tracker fill the window (and the screen where allowed), with the filter panel as a drawer; Esc leaves it.

**Why.** Scan headings and open only what's needed; the globe boxed inside the page on a laptop (owner's comparison
with KeepTrack, 28 Nov 2026).

**Rejected.** One "More details" (all or nothing); summary lines per section (busier); a separate full-screen page; a
hand-made phrase per GCAT mission category.

## D-056 Filtering by constellation and satellite system
**Status:** Accepted, 2026-11-28 (owner). Builds on D-047. Record:
[D-056](decisions/D-056-constellation-and-system-filters.md).

**Decision.** `satellite_constellation_name`, `primary_satellite_system_name` and `satellite_system_names` join the
filter spec's fields. The panel's "More filters" opens with two rows: Constellation (any of) and Satellite systems
(any system the object is part of, hosted payloads included; a switch keeps only the objects built for it). Options
come from the data. Each row has one line saying what it is.

**Why.** Constellations and systems are a priority to show (owner); the home page's hero promises exploring by
constellation. The same pattern as the existing rows keeps the panel uncluttered.

**Rejected.** A separate "Groups" section; one combined control; two system rows.

**Deviation.** The roadmap's definition and source popovers need a groupings dataset: with the home page (3.14b).

## D-057 The List View shows every object type, from the objects dataset
**Status:** Accepted, 2026-11-28 (owner request of 27 Nov 2026). Builds on D-011, D-035, D-052. Record:
[D-057](decisions/D-057-list-view-every-object-type.md).

**Decision.** The list's rows come from the objects dataset (every type), selected by the filter spec and placed
with the same SGP4 code using the dataset's field names; a "Type" column; "Not yet named (designator)" for unnamed
objects. The 2D map keeps the app CSV until roadmap 3.6.

**Why.** The globe drew rocket bodies and debris but the list couldn't. Measured on the full 28 Nov data: 271 MB at
rest against 268 MB, start-up 4.8 s against 3.4 s, payloads share their propagators (32,631 cached, none doubled).

**Rejected.** Widening the app CSV (being retired); a browser-built table (a second implementation).
## D-058 Resting the pointer on a dot draws its orbit
**Status:** Accepted, 2026-11-28 (owner). Builds on D-018, D-019, D-052. Record:
[D-058](decisions/D-058-orbit-on-hover.md).

**Decision.** On devices with a hovering pointer, resting on a dot for 300 ms draws its orbit (one period) as a thin
muted line until the pointer leaves or the camera moves. Phones keep tap-to-select and the card's Orbit toggle.

**Why.** See an orbit without selecting; the rest keeps a pointer sweep from flickering lines.

**Rejected.** Drawing on every hover at once; drawing on tap.

## D-059 The home page, the Explore pages, Sources and FAQ
**Status:** Accepted in two steps (owner): the top bar, hero wording and structure on 2026-11-28; the redesign of the
home page, Explore pages and FAQ on 2026-11-29, over four rounds of mockups and a local preview, then their wording
and the blue used for working satellites. Builds on D-044, D-047, D-053, D-054, D-056.
Record: [D-059](decisions/D-059-home-page-and-explore.md). The home-page part is superseded by D-103 (17 Dec 2026).

**Decision.** The top bar is Overview, Tracker, an Explore menu, Sources and FAQ. The home page is minimal: "<N>
tracked objects in Earth orbit." and the agreed sub-line (both numbers read from the data), one button, carded quick
links in four groups, one row into Explore. Explore is a summary of eight cards and a view each for countries,
launches, orbits, missions, constellations, satellite systems, operators and space junk, drawn as maps, area charts,
counted squares, dot rings and icon tiles rather than ranked tables. The FAQ is 29 questions in seven topics, each
answer with SatTrack's own figure and its published sources; up to four of them also sit under each Explore view.
Views are drawn once at start-up as HTML fragments and fetched into the page. Tracker links carry filters in the
query string, limited to values the panel offers.

**Why.** A professional front door for casual visitors and for analysts and journalists. The first build was "the
bare minimum for data communication"; the old page made claims the app couldn't back.

**Rejected.** Six top-bar tabs or a second row of tabs; index tiles, a records strip and ranked tables (the first
build); bar previews on the summary cards; operator and kind of operator in one chart; a wrapped, scrolling or
drop-down topic picker for the FAQ; a typed-in headline number; "open source" before the licence task; a second font.

**Deviations and open points.** Operator names are grouped in the pipeline (D-061), not by a rule in the app; working
satellites are blue here and red on the globe
(accepted); chart colours are not yet design tokens; the
drawing code is ported from the mockup generator (figures and links tested; restyle is follow-up); "space junk" now
includes inactive satellites; ESA's and NASA's totals in the FAQ are dated quotes that will age. Re-entry history
is roadmap 7.5b.

## D-060 Keep the first row of a repeated JCAT in GCAT's Current Catalog
**Status:** Accepted, 2026-11-29 (owner). **Component:** dbt `int__jsr__satellite_current`. Builds on D-002.
Record: [D-060](decisions/D-060-first-row-of-repeated-jcat-in-current-catalog.md).

**Context.** GCAT's Current Catalog of 29 Nov gave the temporary keys S100518 and S100519 to two objects each (two
Starlinks of 26 Aug, then the two stages of the Electron launch of 27 Nov). The key test failed and enrichment was
held; the second GCAT key fault to do so.

**Decision.** Keep the first row per JCAT in GCAT's file order, as D-002 does for the launch log. The staging key test
warns on any repeat and fails above 10. The row-count test becomes `lte` with `min_ratio: 0.999`.

**Why.** The owner has seen GCAT take a while to correct such faults. A fixed rule from source order keeps details
flowing without a hand-kept list, and three GCAT models already follow it.

**Rejected.** Waiting for GCAT; dropping every row of a repeated key; a manual exclusion list.

## D-061 A grouped operator name, from GCAT's own organisation codes plus a small seed
**Status:** Accepted, 2026-11-29 (owner). **Component:** seed `manual_operator_group`, dbt
`int__xsrc__org_operator_group`, `fct__satellite_master.operator_group_name`, `object_detail` (schema 2).
Record: [D-061](decisions/D-061-operator-group-name.md).

**Context.** GCAT names an organisation once per phase and site ("SpaceX/Seattle"; three names for OneWeb). D-059's
Operators view joined them with a hand-written rule in the app; the owner asked for the grouping to live in the
pipeline.

**Decision.** Group an operator by GCAT's `UCode` (the "unified Org Code for all phases for this organization"); name
the group after its current phase; a three-row seed joins SpaceX's sites and names OneWeb. New field
`operator_group_name`; `operator_name` is unchanged; `object_detail` moves to schema 2.

**Why.** The source does the grouping, so new phases join on their own; the seed only fills what GCAT lacks (D-047's
pattern).

**Rejected.** A seed of every join (hand-kept); UCode alone (SpaceX split, OneWeb as "Eut. One Web"); rolling up to
parent organisations (a different question: OneWeb's parent is Eutelsat).

## D-062 A page per object, written in full by the server
**Status:** Accepted, 2026-11-29 (owner, after trying the page on a local server; the sitemap lists every object).
**Component:** `app/core/satellite_page.py`, `static/pages/satellite.js`, `assets/08_satellite.css`, the details
card's "Page" link. Builds on D-054, D-059, D-061, D-024. Record: [D-062](decisions/D-062-satellite-page.md).

**Context.** Roadmap 5.4: a shareable, citable page per satellite that search engines can index. Every other page is
built in the browser by Dash, so its first response holds no content; and D-054 chose not to hold ~33,000 parsed
detail records in each worker.

**Decision.** `GET /satellite/<SATCAT number>` is a complete HTML document from a Flask route, not a Dash page: the
details card's content with each section's source and date, a citation, the credits and the conjunction caution, a
title, a description and a canonical address; the app's own stylesheets and analytics snippet; one small script for
the phone menu and two copy buttons. It links into the tracker with the object selected, and the card links to it
("Page"). The page's fields are kept as JSON in compressed blocks of 32 objects and one block is read per request.
Anything else under `/satellite/` is a 404 marked `noindex`. `/sitemap.xml` lists every page; `/robots.txt` names it.

**Why.** The facts are in the first response, so indexing and link previews do not depend on scripts, and the page is
a few KB instead of the Dash bundle. The block store keeps D-054's memory reasoning.

**Rejected.** The Explore pattern (content fetched by a script: not in the first response); writing the content into
the Dash shell as well (drawn twice, depends on Dash internals); pages published by the pipeline; holding the parsed
records; drawing every page at start-up.

**Consequences.** The top bar and the card's wording each exist twice (Dash and plain HTML; JavaScript and Python).
An object that leaves the element-set feed loses its page (404) until `catalogue_history` exists. Search engines are
invited to ~33,000 pages. Open for the owner: the page's layout and labels, the "Page" link's name and whether it
opens a new tab, analytics on these pages, the sitemap's scope (every object, debris included).

## D-063 The list download: a CSV of the filtered objects that carries its own sources
**Status:** Proposed, 2026-11-29 (built in roadmap 5.5; the owner's choices are listed in the record). **Component:**
the List View, `app/core/list_download.py` (`POST /download/objects.csv`), `app/core/sources.py`. Builds on D-010,
D-012, D-048, D-054, D-057. Record: [D-063](decisions/D-063-list-download-csv.md).

**Context.** Roadmap 5.5: analysts and journalists need the filtered objects as a file they can cite. The list's only
export was Dash's own button: 11 columns under display labels, no sources, dates or caution, no formula guard.

**Decision.** A "Download CSV" button above the list posts the list's filter spec to a server route, which streams
the objects the spec selects (the panel's count, SATCAT order) with every field of `objects` and `object_detail`
under the contract's names (76 columns). Lines beginning `#` above the header carry the download time, the as-of
dates, the filters in words, the three credits with the licence, and the conjunction caution; `pandas.read_csv(path,
comment="#")` skips them. Text is always quoted; a cell starting with `=`, `+`, `-` or `@` gets a single quote in
front (OWASP), also after a semicolon and in the notes; UTF-8 with a byte-order mark so Excel reads accented names.
Rows are rendered once at start-up and kept as compressed blocks. Dash's export button is removed.

**Why.** One code path on the server, tested over HTTP; flat memory per request; the citation cannot be separated
from the data; the contract's names mean no mapping layer.

**Rejected.** Keeping Dash's export; `dcc.Download` (the whole file as one JSON string in memory); building it in the
browser (a second implementation; `object_detail` is not loaded there until a selection); parsing `object_detail`
per request; notes after the data, in a second file, or as columns.

**Consequences.** ~3.5 MB kept per worker and 1.5 to 2.7 s more start-up on the laptop; the file layout is now a
public format; a contract field must be added to the column list (a test fails until it is). **Amended by D-105**
(17 Dec 2026): the List tab's export sheet adds optional "As filtered" rows and "As shown" columns; the file name
gains the minute.

**Evidence.** Full 28 Nov 2026 snapshot (32,631 objects): 20.7 MB plain, 3.22 MB gzip, 0.45 to 1.2 s CPU compressed,
under 2 MB of allocations per request; row counts equal plain pandas counts. Not measured on the dyno; Excel not run.

## D-064 Re-entry data: history from GCAT's Current Catalog, a status dimension, datasets keyed by `jcat`
**Status:** Accepted, 2026-11-29 (owner). Amends D-010 for the re-entry datasets. **Component:** pipeline (GCAT
phases-page ingestion; `fct__satellite_reentry`, `dim__reentry_status`, `fct__satellite_launch_cohort`; the export);
the datasets `reentries_recent`, `reentry_summary`, `reentry_launch_cohorts`; later Space-Track `decay` / `tip`.
Record: [D-064](decisions/D-064-reentry-data-model.md).

**Context.** Roadmap 7.5b and 7.5; the owner asked for re-entry data as new fact and dimension tables. GCAT's main
catalogue file lists one phase per object, so its `Status` misses 779 of the 35,871 standard-catalogue objects that
came down (capsules and cargo ships that docked first); the Current Catalog has every fate, as text. 296 of those
objects have no SATCAT number in GCAT, 64 of them among the last year's re-entries.

**Decision.**
- `fct__satellite_reentry`: one row per GCAT object that came down to Earth, from the Current Catalog, with a status
  code derived from GCAT's wording by a fixed rule and checked on every build against the main catalogue's own code.
  `dim__reentry_status`: the codes with GCAT's description and interpretation, parsed from phases.html at ingestion.
- Headline figures count standard-catalogue objects that came down on their own; landings are their own kind.
- Three small datasets for the app, GCAT only: `reentries_recent` keyed by `jcat` (`satcat_id` is a field),
  `reentry_summary` and `reentry_launch_cohorts` keyed by the list of fields that identify a record. D-010's
  `satcat_id` key does not apply to them; their `caution` is null and their attribution is GCAT's alone.
- Re-entered objects are summarised only (a later Explore tab); not searchable in the tracker.
- For predictions (7.5, not built): TIP is treated as covered by Space-Track's "Satellite Decay and Reentry Data"
  redistribution approval, cited to USSPACECOM; fetched daily with the existing run for now.
- Lead's defaults, owner to confirm: a failed phases-page fetch keeps the last landed copy; the re-entry datasets are
  optional in the export; "reentry" for tables, "descent" for date and location columns; prediction messages will be
  appended in the warehouse.

**Why.** Complete fates from data already downloaded; the publisher's own wording; deterministic and tested. A key
that every record has. A re-entry fault can never stop positions from updating.

**Rejected.** `satcat.tsv` status alone (incomplete); GCAT's full phase history (several times the work); Space-Track
`decay` for history (needs the login; no "how"); columns on `fct__satellite_master` (wrong grain); `satcat_id` as the
key (drops objects Space-Track has not numbered).

**Consequences.** The pipeline fetches one more GCAT page. The export's manifest lists `skipped_datasets`. The app
serves the three files at `/data/<name>.json` before any page reads them. Built on 29 Nov 2026 GCAT data: 44,948
objects in the fact, 35,871 in the standard catalogue; the rule agrees with GCAT's code on all 35,076 comparable
objects; `reentries_recent` 1,366 records (33 kB Brotli).

## D-065 A time bar under the globe: live clock, play speeds and a slider of ±1 day
**Status:** Accepted, 2026-11-29 (owner, after trying the prototype: "ship all features"). **Component:** the viewer (`static/viewer/`).
Record: [D-065](decisions/D-065-globe-time-bar.md).

**Context.** The globe always showed "now" in a small status line. Roadmap 3.15 asked for an always-visible clock bar
and 3.5 for time controls (D-020). The owner had both spiked, tried the prototype and asked for all of it, with one
requirement: satellite hover text must never get in the way of the bar.

**Decision.** A strip of its own under the globe (the canvas ends above it): LIVE / NOT LIVE / PAUSED, the date and
time (UTC, one press for local), Pause/Play, 1×–1000×, a slider of ±1 day and "Back to live". Cesium's clock stays the
one clock; every change of time or speed fetches fresh samples at the spacing the new speed needs. Above 1× samples
are up to 300 s apart with each dot kept at its interpolated distance from the Earth's centre. A keep-up guard lowers
a play speed to what the worker can keep and says so. Orbit lines turn with the Earth each frame; the element set's
age is its age at the time shown; Follow is released above 100×. Away from now the bar says how far and "estimated".

**Why.** One clock already drove everything, so simulated time needed no new one; nearly all the cost was making
every reader of the time correct away from "now at 1×", which the slider shares with the speeds. A speed that holds
and jumps is worse than a slower smooth one.

**Rejected.** The clock bar alone, or speeds without the slider (most of the cost for part of the use); the bar
floating over the globe (hover text fought it); straight-line interpolation at long spacings (87 km inside a typical
orbit at 300 s); hiding 1000× on slow devices (the guard is one rule for every device); "replay" wording (nothing is
a recording); a time in share links, for now.

**Consequences.** The canvas is shorter by the bar; above 1× the globe draws every frame; fast-play positions are a
few km off between samples and exact when paused. Share links carry no time and the 2D and List tabs show "now"
(lead's defaults, owner to confirm).

**Evidence.** Drawn dots against the Python sgp4 library at a moved time: about 8 m. Drift, interpolation and
play-speed measurements in the record.

## D-066 A release version and a build stamp, shown on every page
**Status:** Accepted, 2026-11-29 (owner); superseded in part by [D-089](#d-089-each-pull-request-that-visitors-would-notice-sets-its-own-version-no-unreleased-section)
(when the version changes). The build stamp and the footer stand. **Component:** `app/core/version.py`, `app/build_info.txt`, the page footer.
Record: [D-066](decisions/D-066-app-version-and-build-stamp.md).

**Context.** Five deploys in a day, and a last release two weeks behind what was live; nothing on the site said which
build a visitor was seeing.

**Decision.** Two identifiers, shown together in a footer on every page and linked to the changelog: the release
version (`pyproject.toml`, cut when a batch of work is complete) and a build stamp (the deploy's commit and date).
The stamp is filled in by `git archive` through `export-subst`, since every deploy already sends `git archive HEAD`.
2.2.0 is cut from everything merged since 2.1.0.

**Why.** The version maps to a changelog section; the build says exactly what is live between releases. `export-subst`
needs no build step, no Heroku setting and no change to the deploy script.

**Rejected.** Bumping the version on every deploying PR (the number would move several times a day); showing it on
the Sources page only; Heroku dyno metadata; a file written by the deploy script.

## D-068 Eight threads per gunicorn worker (amends D-012)
**Status:** Accepted, 2026-11-29 (owner). **Component:** `Procfile`.
Record: [D-068](decisions/D-068-gunicorn-eight-threads.md).

**Context.** PR #105's first Heroku build check failed: with 4 slow downloads running, one page answered in 0.002 s
and the next got no answer in 20 s; the re-run passed. Workers accept connections at random, so all 4 slow downloads
can land on one worker of 4 threads (about one run in sixteen), and requests that worker accepts then wait. The same
can happen in production.

**Decision.** gunicorn runs `--threads 8` (was 4, D-012). The build check keeps 4 slow clients; a test checks that a
worker has more threads than the check has slow clients.

**Why.** Four slow clients can no longer fill a worker; threads share the worker's memory, so the 512 MB dyno is not
at risk.

**Rejected.** Retrying the check (hides a real stall); more workers (each holds its own copy of the data); gevent
workers (new dependency and patching under Dash, larger than the problem).

## D-067 Five orbit classes by period, with GCAT's edges and codes and NASA's names; "highly elliptical" as a shape line
**Status:** Accepted, 2026-11-30 (owner); 127-min edge and shape-not-a-filter provisional.
**Component:** `helper__classify_orbit_class`, `fct__satellite_master`, the `objects` dataset (schema 3), the orbit
filter, details card, satellite page, List View, CSV. Record: [D-067](decisions/D-067-five-orbit-classes.md).

**Context.** The old rule (LEO < 128 min and e < 0.25 ... else HEO) had no published source, and its "HEO" mixed very
high orbits with some highly elliptical ones while most elliptical orbits sat in MEO.

**Decision.** `orbit_class` is one of `LEO` (< 127 min, GCAT "Up to 2:07"), `MEO` (127 to < 1380 min), `GSO` (1380
to 1500 min), `GEO` (GCAT GEO/S: 1435.5 to 1436.5 min, i ≤ 3°, e ≤ 0.01; checked first) or `VHEO` (> 1500 min, GCAT's
code); null when the period is null. The app shows NASA Earth Observatory's full names from one small lookup (owner:
"revert to short names with small lookup", as they are very unlikely to change).
New `flag_highly_elliptical` = eccentricity ≥ 0.50 (GCAT's MEO/HEO boundary), shown only when it applies, not a
filter. The filter's buttons show the codes (owner's option a), the hover cards name each class in full; never a
bare "HEO". Objects schema 3; `?orbit=HEO` links and schema 2 data read `HEO` as `VHEO`.

**Why.** Every edge and code is published (GCAT), the names are NASA Earth Observatory's, one selector (owner: "this
would simplify things significantly"), and the data matches what people see.

**Rejected.** Keeping the old rule with a new label; two selectors for height and type (owner: "not too keen on the
multiple selectors"); two rows or shortened words in the filter; full names as values (the data would not match the
buttons); `vHEO` (not GCAT's spelling; mixed case).

**Evidence.** 28 Nov 2026 warehouse, 32,631 in orbit: Low 28,436, Medium 2,406, Geosynchronous 1,274, Geostationary
430, Very high 85; highly elliptical 1,353 (32 active); 141 objects (60 active) change class. Rebuilt with codes:
the same counts.

## D-069 The app picks up newly published data while it runs
**Status:** Accepted, 2026-12-05 (owner: "Fix conflicts and then merge 108"). Parked from 30 Nov until then; un-parked
because pipeline runs are about to become more frequent than daily (PR #128), one of the record's revisit triggers.
**Component:** `app/core/data_reload.py`, `app/core/state.py`.
Record: [D-069](decisions/D-069-live-data-reload.md).

**Context.** The app loaded `app/current.json` and its files once per worker, so data published after start-up (the
re-entry datasets on 30 Nov 2026) stayed unseen until a redeploy. Roadmap 4.1, app part. The dyno uses 449 MB of
512 MB at rest; building a second copy of the data in a worker peaks at +244 MB (tracemalloc, full data).

**Decision.** Each worker checks the pointer at request time, at most every 5 minutes (`SATTRACK_DATA_CHECK_SECONDS`),
in a background thread, and reloads only when the pointer's bytes (S3) or the folder's files change. In production
(gunicorn + S3) the worker restarts itself gracefully and its replacement loads the new run, one worker at a time;
with a local folder the new copy is built in the worker and swapped in with one assignment
(`SATTRACK_DATA_RELOAD` overrides). Each request keeps one copy throughout. A run whose files are missing, unpinned or
corrupt, whose datasets break their contract's envelope, or which drops a dataset the app serves, is refused and
remembered; the last good data stays, and a restarted worker falls back to the dyno's last good pointer. New datasets
are served once their run is accepted. The top bar's "Data updated" renders per page load.

**Why.** A swap in the worker would take the dyno to ~690 MB even one worker at a time (and freed memory was not
returned in measurements); a restart frees the old process first, so its peak is an ordinary worker boot. Request-time
checks cost nothing while the dyno is idle. About $0.007 a month in S3 requests.

**Rejected.** Swap in production (memory, above); redeploying by hand; reading datasets from S3 per request; gunicorn
`--max-requests` (restarts regardless of data, no fail closed); a larger dyno (owner decision, kept as a revisit).

## D-070 The time bar as a player: skip a day either side of play, and a tape you slide (amends D-065)
**Status:** Accepted, 2026-12-01 (owner). **Component:** the time bar (`static/viewer/timebar.js`, `viewer.css`).
Record: [D-070](decisions/D-070-time-bar-skip-and-tape.md). (D-069 is used by the parked PR #108.)

**Context.** The owner asked for a rework of D-065's controls for laptop and phone, tried three rounds of mock-ups and
found the Â±1 day slider "isn't great": ~12 minutes a pixel on a phone, and silent about where you are.

**Decision.** One player row on every device: skip back a day Â· play/pause Â· skip forward a day, the badge, the clock,
Speed (fast-forward icon; "I'm fine with the fast forward"). Under it, rows that fold: away from live (with Back to
live), the speeds, and a tape marked in clock times that slides under a pointer (1 h = 120 px; drag, or keys). The
clock is the tape's button (T6b) and a skip opens it too; skips move exactly a day from the time shown, kept within a
day of now. Back to live keeps the tape open ("Back to live - keep tape open. Agree"); every row starts folded on every
device ("Bands start folded - agree"). Narrow bars are laid out by the bar's own width, so raised text behaves like a
narrower screen.

**Why.** Owner, 1 Dec 2026: "Mixture of T3 (1 day ahead buttons on left hand side) + time slider in T4. Preference is
to be able to slide but can click ahead"; the tape "should be foldable"; skips should open the same view as the
clock; T6b over T6a.

**Rejected.** T1 the slider made usable, T2 step buttons, T5 an exact-time field, T6a the tape behind a third button
(it overflowed the owner's 412 px phone at 115% text whenever not live).

**Evidence.** Player row on one line at 360/390/412 px with 100% and 115% text, live and not live, except 360 px at
115% not live (needs ~300 px of ~275; strict xfail). Dots at +6 h and âˆ’24 h set through the tape and the skips match
Python sgp4 within 7.3 m.

## D-071 An About page: who made SatTrack, the code, how to get in touch (amends D-059)
**Status:** Accepted, 2026-12-01 (owner). **Component:** the pages and top bar (`app/layouts/layout_pages.py`,
`layout_navbar.py`). Record: [D-071](decisions/D-071-about-page.md).

**Context.** The owner asked for a basic About page linking the GitHub repo and naming them as creator; the first
mock-up repeated the Sources page's credits ("sources page and about page have duplicated info").

**Decision.** Keep both pages with one job each ("A is preference"). About, after FAQ in the top bar: a one-line
intro; Francis Nwobu, "Creator and maintainer", with no picture and no LinkedIn or email; the GitHub repo; one line
pointing to Sources for the data; GitHub Issues for contact. Sources is unchanged.

**Rejected.** Merging Sources into About (moves the N2 Sources tab, changes every `/sources` link).

**Evidence.** Page, router, active-link and link tests include `/about`; the e2e journey and the phone-fit check
cover it.

## D-072 The filter panel as tabs, a sheet on phones, and "Colour by" with a key (amends D-044, D-050)
**Status:** Accepted, 2026-12-04 (owner). **Component:** the filter panel, `callback_filters.py`, the viewer's point
colours and key. Record: [D-072](decisions/D-072-panel-tabs-and-colour-by.md).

**Context.** Roadmap 3.17 (panel redesign) and 3.13 (Colour by and legend) were mocked up together; the owner tried
three layouts (sections, tabs, toolbar) on a laptop and a phone.

**Decision.** Option B on every device: the count and chips above Filter / Colour / Find tabs; on phones a bar (count,
colour button, Filters) and the panel as a sheet over the bottom 58% of the screen. Colour by status (default),
type, orbit, owner country or constellation; owner and constellation colour the six largest among the objects shown
and grey the rest. A key with counts on the globe and in the Colour tab, crediting CelesTrak for constellations.
`?colour=` opens a colouring. The mock-up's colours as `--st-cat-*` tokens.

**Rejected.** Folding sections (still one long scroll); a pill toolbar (filters hidden from casual visitors);
colouring by operator company (needs the operator name in the globe's data first).

**Evidence.** `tests/e2e/test_panel_tabs.py` (dot colours and key counts against the sample with pandas, phone
sheet); callback wiring tests; token contrast tests.

## D-073 The operator in the globe's data file, and "Colour by" operator and system (amends D-072)
**Status:** Accepted, 2026-12-05 (owner). **Component:** the objects dataset (schema 4), the Colour tab, the viewer.
Record: [D-073](decisions/D-073-operator-in-objects-and-colour-by.md).

**Context.** The owner asked for colouring by the organisation running each object; `operator_group_name` (D-061) was
only in `object_detail`, which the globe does not load.

**Decision.** Add `operator_group_name` to `objects` (schema 4) and a sixth Colour by choice, Operator: the six
operators with the most objects shown, the rest grey, credited to GCAT. Keep Owner (country) as well (owner: "keep
both"). The choice is offered only when the served file has the field, so it stays hidden until the pipeline publishes
schema 4. The List View CSV gives the field once, in `object_detail`'s place. A seventh choice, System
(`primary_satellite_system_name`, already in `objects`), colours by the system an object was built for, credited to
CelesTrak groups as constellations are (owner asked, 5 Dec 2026).

**Rejected.** Fetching `object_detail` when Operator is chosen (about 0.7 MB more and a wait on first use); replacing
Owner with Operator (the six largest owners cover ~91% of objects, the six largest operators ~63%).

**Evidence.** Owner vs operator comparison on the 30 Nov 2026 warehouse (in the record); export, viewer and e2e tests.

## D-074 Plain HTTP is redirected to HTTPS inside the app (HSTS unchanged)
**Status:** Accepted, 2026-12-05 (owner). **Component:** every request (`app/core/viewer.py`).
Record: [D-074](decisions/D-074-https-redirect-in-app.md).

**Context.** `http://www.sattrackapp.com/` is served over plain HTTP (200, 5 Dec 2026); Heroku's router ends TLS
and does not redirect. The HSTS header D-041 sends is ignored by browsers on an HTTP response, so it only protects
someone who has already been on the HTTPS site. D-041 raises HSTS to a year "once every host name is confirmed
HTTPS-only", which needs this redirect first.

**Decision.** A Flask `before_request` hook on every request, flag or not: when `X-Forwarded-Proto` is `http`, redirect
to the same host, path and query string (as sent) over HTTPS; 301 for GET and HEAD, 308 for any other method (keeps a
POST a POST). No header (local runs, tests) or `https`: served as before. HSTS stays `max-age=86400`; raising it is a
separate step for the owner.

**Why.** No new dependency or Heroku setting; tested with the Flask test client; Heroku documents the header as the
way to detect the scheme.

**Rejected.** Flask-Talisman (a dependency that also sets headers D-041 already owns); trusting the header via
`ProxyFix` and redirecting on `request.scheme` (more moving parts for the same result); doing nothing (visitors who
type the address without `https` stay on HTTP).

**Evidence.** `tests/app/test_app.py` (http to 301/308 with path and query kept; https and no header served).

## D-075 The Re-entries Explore view, with GCAT's programme and status wording in the re-entry datasets
**Status:** Accepted, 2026-12-05 (owner, on the mock-up). **Component:** `app/core/explore_reentries.py`, the Explore
summary and menu, `fct__satellite_reentry`, the `reentries_recent` and `reentry_summary` datasets.
Record: [D-075](decisions/D-075-reentries-explore-view.md).

**Context.** D-064 published the re-entry datasets for a later Explore tab; the owner reviewed a mock-up drawn from the
live files. GCAT's status wording was unpublished, and a "Starlink" figure needed a name match.

**Decision.** A view at `/explore/reentries`: headline figures, re-entries per year by type, how they came down (all
time / last 12 months), every object's time in orbit with a labelled median ("median: …"), share still in orbit by
launch decade, a map (type / how), the newest 40, unlinked. GCAT's parts count as debris. `fct__satellite_reentry`
gains GCAT's programme; the datasets gain it and GCAT's status interpretation (additive). The page shows GCAT's wording
with only its shorthand read (P, C, t1, t2). No view, card or menu entry without `reentry_summary`.

**Rejected.** A section of Space junk; parts in their own colour; since 2000 only; median bars; linking rows to GCAT;
matching "Starlink" by name; writing our own status definitions.

**Evidence.** The owner's two mock-up rounds; local export validated against the contracts (548 Starlink re-entries by
GCAT programme); app, browser and pipeline tests.

## D-076 Re-entry forecasts: Space-Track TIP messages appended by ID, one fact row per message
**Status:** Accepted, 2026-12-05 (owner: the source and the views; the data model follows D-064). **Component:** the
Space-Track ingest, `raw_spacetrack.tip`, `fct__reentry_prediction`, the `reentry_predictions` dataset.
Record: [D-076](decisions/D-076-reentry-prediction-data.md).

**Context.** D-064 set the terms for Space-Track's re-entry forecasts and left the build to roadmap 7.5. The owner
chose TIP messages only and agreed the app's views on a prototype. Nothing can be fetched from a laptop.

**Decision.** One `tip` query a run in the existing Space-Track session (messages uploaded in the last 10 days, no
retry, at most one in 55 minutes), appended to `raw_spacetrack.tip` by Space-Track's message `ID`; landed rows never
change. A TIP failure is a warning and keeps GP. `fct__reentry_prediction`, one row per message, in the tracking
unit, with `flag_latest_message`; its value checks warn so a message can never hold the tracker's positions. The
dataset `reentry_predictions` holds every message of each object forecast in the last 10 days, keyed by
`tip_message_id`, cites USSPACECOM and carries Space-Track's 10 km sentence as its caution; with no forecasts it is
published empty.

**Rejected.** The 60-day decay forecast as well; asking "since the last run"; updating landed messages; failing the
Space-Track stage on a TIP problem; a unit of its own; one record per object; converting the longitude.

**Evidence.** Space-Track's published example (the fixture), 18 ingest tests with a fake session, a local build of
the models on a warehouse copy, export tests. No real response yet: the first scheduled run is the proof.

## D-077 Re-entry forecast views: Explore › Re-entries as an overview, "Coming down soon" and History
**Status:** Accepted, 2026-12-05 (owner: the views on the prototype, and four build choices). **Component:**
`app/core/explore_forecasts.py`, the Explore pages, the home page's Re-entries row, the satellite page.
Record: [D-077](decisions/D-077-reentry-forecast-views.md).

**Context.** D-076 published Space-Track's TIP messages and recorded the views the owner chose on the prototype. It
left open which way `LON` is measured. The first real run (5 Dec 2026: 157 messages of 42 objects) settled that and
showed where the prototype's rules did not fit real messages.

**Decision.** With `reentry_predictions` published, `/explore/reentries` is an overview; `/soon` holds every forecast
(a map of the 10 km points where a dot or timeline row shows that object's latitude band and path, a timeline of 4 to
10 days, a table, and the final messages of the last 2 days); `/soon/<SATCAT number>` one object (its forecast, map,
how it narrowed, every message); `/history` the D-075 view. Came down = the latest message was issued after its own
forecast time. Past its window with no such message = "Due: awaiting confirmation", kept while the object is in the
element sets. Longitude is degrees east from 0 to 360. The path is SatTrack's SGP4 calculation from the object's
element set, labelled as such; `DIRECTION` is shown as given and never drawn from. Space-Track's caution and credit
on every forecast page. The Explore card, the home row and the satellite page (its own section) mention forecasts.
Without the dataset everything is as D-075 left it. Owner, 5 Dec 2026: "covers 2 days - ok, yes for came down, yes for
forecast own sectoion, timeline stretching out is fine".

**Rejected.** "Came down" by a window of a minute or less (real final messages run to 120 minutes); a fixed 4-day
timeline (one forecast lay 6 days ahead); a row inside the satellite page's Status section (absent without a detail
record); drawing from `DIRECTION`; shipping buttons for the tracker mode and the CSV download before they exist
(they follow in their own PR).

**Evidence.** Of 33 messages whose object had an element set within 24 hours, 30 lie within 1° of the object's own
ground track with the longitude read as east, none within 3° read as west; `DIRECTION` matched the direction of
travel for 10 of those 30. 26 app tests on 53 real messages (pandas, sgp4) and 8 browser tests; the slowest page
draws in 85 ms on the full data.

## D-078 The pipeline runs every 6 hours
**Status:** Accepted for the schedule, 2026-12-05 (owner: "Yes - go for it"); the numbers that follow from it are
proposed in the PR. **Component:** the EventBridge rule and its alarm (`infra/aws/sattrack-scheduler.yaml`), the run
gate (`infra/state/sattrack_state.py`), the run report's limits, GCAT's fetch guard, the Space-Track freshness limits.
Record: [D-078](decisions/D-078-pipeline-every-6-hours.md). Amends D-001 (the gate's length). (D-077 is reserved
for another PR.)

**Context.** One run a day at 03:17 UTC. The owner wants fresher element sets for low orbits and fresher re-entry
forecasts (D-076). Seven numbers were set for a daily run: left alone, the 12-hour gate would skip three runs in
four and the boxscore freshness limit would email a false warning on two.

**Decision.** Dispatch at 03:17, 09:17, 15:17 and 21:17 UTC (`cron(17 3,9,15,21 * * ? *)`), applied by the owner
as a stack update that passes the schedule as a parameter; nothing changes in production until then. The gate is 3
hours (half the interval, as before). The "no successful dispatch" alarm looks at 8 hours and is renamed `...-8h`;
the rule keeps the name `sattrack-daily-dispatch`, because renaming it would replace it and restart its metrics.
Positions older than 8 hours are a problem. Freshness: `gp` 8 hours, `boxscore` its own 30 hours, the rest
unchanged. GCAT is fetched once a day (guard 20 hours, was 6, which sat exactly on the new interval); boxscore and
CelesTrak already were. Space-Track is asked for GP and TIP four times a day against a limit of once an hour each.

**Open.** A running app does not load what a run publishes: it reads its data when a dyno starts, and nothing
restarts it after a run. Visitors who wake a sleeping dyno get the latest run; visitors on an awake dyno keep what
it started with until Heroku's daily restart or a deploy. Options in the record: un-park PR #108 (D-069,
recommended), restart the dynos from the workflow, or leave it. Visitor-facing "updated daily" wording is left
until that is decided.

**Rejected.** A 5-hour or 1-hour gate, or none; GCAT on every run; renaming the rule; `rate(6 hours)`; other times
of day.

**Consequences.** Up to four failure emails a day in an outage; a standing warning would email four times a day
(D-037's trigger, nothing warns today); about 24 GB in S3 where there were about 7 (estimated from one run's
measured upload sizes), still well under a dollar a month at list price. Merge before applying the stack.

**Evidence.** `pipeline/ingestion/tests/test_run_cadence.py` (the cron, the alarm, the gate and every source's
guard and freshness limit against the 6-hour interval, with two simulated weeks of runs), the state script's and
the report's tests; run sizes and durations from the public logs of the 1 to 5 Dec runs. Not shown: the stack
update and a real 6-hourly day.

## D-079 The tracker's two views: Globe and Flat map, with "Only this"
**Status:** Accepted for what the owner decided on the local previews, 2026-12-06; four points are open (in the
record). **Component:** the tracker's viewer (`static/viewer/`).
Record: [D-079](decisions/D-079-globe-and-flat-map.md). Amends D-021 (no Columbus view), D-019 (Follow on the flat
map) and D-023 (nearby names are globe-only for now).

**Context.** D-021 decided one viewer with 3D, 2D and Columbus modes; roadmap 3.5 still owed the switch. The owner
tried a local preview and raised five things.

**Decision.** A **Globe / Flat map** switch in the globe's status box; no tilted Columbus view (owner: "Remove it").
On the flat map: ground tracks only, for the card and for hover, because a flattened orbit follows no real path
(owner: "confusing for the user if they expect the 2d view to show them what path a satellite follows on the actual
map"); Follow slides the map and leaves the zoom free (owner: "doesnt allow me to zoom in or out when following a
satellite"); the selected name is page text, because Cesium cuts labels off where the map's two halves meet at 180°
(owner: "the object name disappears when you cross the map split"); no nearby names. An **Only this** button on the
details card hides every other object in both views (owner: "a 2d view on a single satellite without all the
noice").

**Second round (same day, phone and laptop).** The switch became the view tabs **Globe | Flat map | List**, with icons
on phones too (owner: "Tabs and tools in row looks good. Also retain the globe and flat view icons"); the old Plotly
2D tab goes with the viewer on. The map tools (+, -, Reset view, Full screen) are plain icons at the end of the tabs'
row, which full screen keeps, so nothing but the key sits on the map (owner: "minimise any overlap of
functionality/feature buttons with the visual itself"); no + / - on touch screens (owner: "intuitive to pinch on a
phone"). The flat map opens filling the viewer top to bottom, zooms out to the whole world and stops at the poles.
Fixed on the phone: the open card scrolls from its name, the folded pill sits beside the key, and full screen keeps
clear of rounded corners.

**Rejected.** Three views; the orbit line on the flat map; the globe's Follow camera there; Cesium's label there; a
switch in the status box, a pill over the map or a corner tile; boxed tool buttons and a "more" menu on phones.

**Open.** Dot size on the flat map; a fallback map for devices without the globe; the wording and place of "Only this"; camera presets
and the rest of roadmap 3.5.

**Consequences.** The filter panel's count and the colour key do not follow Only this. Share links open on the
globe. The Plotly "2D View" tab stays until roadmap 3.6.

**Evidence.** Five browser tests in `tests/e2e/test_selection.py` ("the flat map"); the preview on full data. Not
shown: a real-time crossing of 180°, pinch-zoom on a phone, flat-map frame rates.

## D-080 The Plotly 2D view and the viewer's off switch are removed; without WebGL the viewer's area says so
**Status:** Accepted for the removal (owner, 2026-12-06: "Yes - remove the old 2d view code"); what a device without
WebGL sees is proposed, open for the owner. **Component:** the tracker page and the Cesium viewer.
Record: [D-080](decisions/D-080-remove-plotly-2d-and-viewer-flag.md). Amends D-052 (the off switch) and D-041 (headers
on every response); answers D-079 open point 3 provisionally.

**Context.** After D-079 the Plotly 2D tab, its callbacks, its 3 s timer and its server-side positions were reachable
only with `SATTRACK_CESIUM_VIEWER=0` or without verified vendor files. Roadmap 3.6 removes them.

**Decision.** The Plotly 2D view's layout, figure helpers, callbacks, timer, colour module and server-side positions
are removed, with their tests. The viewer flag is removed: the tabs are always Globe | Flat map | List, every panel
control is always shown, and the security headers go on every response (the CSP is unchanged and still
report-only). Without WebGL, or when the map fails to load before it is ready, the viewer's area shows a message
pointing to the List tab (checked before the data downloads; no map tools are added). Without verified vendor files
the server renders a "map isn't available" message in the same place. `plotly` stays a dependency: Dash requires it.

**Why.** The owner asked for the code to go; one layout tested in the production configuration; the fallback drew
payloads only, so most controls did nothing on it (#83). Before this, a failure before the globe was up left the
loading bar pulsing for ever.

**Rejected.** Keeping the Plotly 2D map as the no-WebGL fallback; a server-drawn picture; refusing to start without
the vendor files; hiding the map tabs when the viewer is unavailable.

**Consequences.** A device without WebGL has the list and the filters but no map. The Heroku config var
`SATTRACK_CESIUM_VIEWER`, if set, does nothing now. Enforcing the CSP, and dropping the unused USGS tile host, stays
a separate decision (roadmap 3.6).

**Evidence.** `tests/app` 641 passed, 1 skipped; e2e journeys (with a no-WebGL browser test), viewer, production
controls, panel tabs and selection suites all pass; no CSP report remains on the tracker page.

## D-081 Pass predictor: worked out in the browser, the visitor's place never leaves it
**Status:** Accepted for the owner's decisions of 6 and 7 Dec 2026; five points open for the owner (in the record).
**Component:** the Passes page (`/passes`, `static/passes/`), the tracker card's "Passes over me" link, the top bar.
Record: [D-081](decisions/D-081-pass-predictor-in-the-browser.md). Related: D-043, D-052, D-062, D-082.

**Context.** Roadmap 7.1. The owner decided the screens over four rounds of mock-ups: a Passes tab and a card button
whose link carries the satellite and "never the location"; "all three options, with a sleek entry point" for the
place, under a rough guess from the time zone; the location "never goes to the server, never appears in the URL, and
is never logged"; cards that open into numbers plus a table with a CSV; "Only passes that rise higher than" for the
angle, never "height"; the tab opened directly lists what is "worth looking up for tonight" from the space stations
group, not a hand-written list.

**Decision.** `/passes` is a Dash-routed host element that no callback reads or writes; `static/passes/passes.js`
builds the page and a Web Worker predicts passes with satellite.js from the tracker's `/data/objects.json`. The place
is rounded to 0.01 degrees before use, held in the page, and written to localStorage only while "Remember on this
device" is ticked. A pass is the time above 10, 20 or 40 degrees; it is visible while it is above that angle, the
Sun is at least 6 degrees below the horizon and the satellite is lit, for at least 30 seconds; stars come from the
highest angle and the visible time. "Tonight" lists the visible passes of every `flag_space_station` object, objects
flying together listed once. The picker is the tracker's browsable list.

**Why.** Predicting in the browser makes the privacy promise true by construction and costs the server nothing; the
data file and the library are already there.

**Rejected.** A server endpoint taking a latitude and longitude (the place in a request and in logs); a Dash page
with stores and callbacks (every input is posted to the server); a server-written page like `/satellite/<id>`.

**Consequences.** No predictions without JavaScript module workers. The page downloads the full objects file. Times
are in the device's time zone. The CelesTrak stations group includes three cubesats that are listed like the stations
until magnitudes arrive (open point 1). "Next visible from <place>" on the tracker card is not built (open point 4).

**Evidence.** The worker against Python's sgp4 with independent geometry: rise and set within 2 s, highest angle
within 0.05 degrees, the same passes visible (12 satellites, 2 days, 3 places). A recorded visit carries the place
in no request. Device checklist at 360, 390 and 430 px with real touch events.

**Amended 2026-12-07** (owner, after the first preview; details in the record): the side panel asks "Which
satellites" (Worth looking up | One satellite) and "When" (Tonight | 3 | 5 | 10 days) in both modes, with Visible |
All passes in both; the phone's Back button closes a screen opened on the page through history entries at the same
address (the address still carries only the satellite); every pass links to the tracker. **Later the same day**
(D-085): All satellites, Choose (several) and Filter; the left panel as settings rows (layout B).

## D-082 Reference data for the pass predictor: IANA time zones pinned; GeoNames not yet pinnable
**Status:** Accepted for the IANA Time Zone Database and the mechanism; **open** for GeoNames (owner to choose).
**Component:** `vendor/cesium.lock`, `vendor/fetch.py`, `static/vendor/`, the Passes page's location screen.
Record: [D-082](decisions/D-082-pass-predictor-data-sources.md). Extends D-014. Related: D-081.

**Context.** The owner chose "IANA for the time-zone suggestion, plus GeoNames cities15000 for names and chips,
credited", pinned and fetched at build like Cesium, and: "If GeoNames can't be fetched reproducibly with a hash, stop
and report the options."

**Decision.** `vendor/cesium.lock` gains `[[data]]` entries: one versioned file from its publisher's host, pinned by
SHA-256, turned by a named transform in `vendor/fetch.py` into the small JSON file the browser reads, in
`static/vendor/<name>-<version>/`. The IANA database (tzdata 2026f, public domain, `data.iana.org`) is pinned:
549 zone names with their principal place and coordinates, 7.9 kB compressed. GeoNames is **not** pinned: it
publishes one address that is rewritten daily, so no hash holds. Its transform, the "near <town>" naming and the
big-city chips are built and tested with a stand-in file and stay switched off until a source is chosen.

**Why.** One mechanism for every third-party file; a wrong hash fails the build and the live release stays.

**Rejected.** Committing the files; fetching from the publisher in the browser; an npm repackaging of GeoNames
(not the original publisher). For GeoNames the record lists six options with measurements (an Internet Archive
snapshot of GeoNames' own file, a copy in the project's bucket, Natural Earth instead, and others).

**Consequences.** The build contacts `data.iana.org` when its cache is cold. Without the place list the page shows
coordinates for a map or dial place. A GeoNames credit is added with the list, not before.

**Evidence.** `python vendor/fetch.py` on 7 Dec 2026 downloaded and verified tzdata 2026f; `test_vendor_fetch.py`
covers the mechanism and both transforms.

**Amended 2026-12-08 (accepted by the owner).** 7 Dec 2026: place names from Natural Earth instead of GeoNames ("Yes -
queue Natural Earth after #133 and #134"): 1:10m Populated Places (simple) v5.1.2, public domain, from Natural Earth's
own repository at the release tag (4,932,147 bytes, sha256 `fd3fa867…a55ac42f`); 7,342 places in 225 countries;
"near <town>" within 100 km and six big-city chips per country. 8 Dec 2026: "Can it not be stored in S3 - feels like
this is a dataset, no data should be stored as code": all three reference files (IANA tzdata, Natural Earth's places,
NOAA's WMM of D-083) move from `[[data]]` entries in `vendor/cesium.lock` to the pipeline. Pins (version, address,
SHA-256) in `pipeline/ingestion/sattrack_ingest/config.py`; the ingest step downloads a pin once, verifies it and keeps
the publisher's file in the warehouse (a failure keeps the last good copy and warns); the export publishes the datasets
`zones`, `places` and `wmm` with a `source` block, validated against new contracts, through the existing S3 publish
(no workflow or IAM change); the app serves them at `/data/<name>.json` like objects.json and leaves out what a missing
one feeds. `vendor/cesium.lock` pins code only. Rejected: keeping the build-time entries (data as code), storing only
the trimmed JSON (a transform change would need a new download). Details in the record's amendment.

## D-083 Look now: a compass with the sky in it, from the phone's sensors, true north from NOAA's model
**Status:** Accepted for the design the owner chose on 7 Dec 2026; the sensor details await a check outdoors on a
real phone. **Component:** `static/passes/look.js`, `static/passes/wmm.js`, the WMM entry in `vendor/cesium.lock`.
Record: [D-083](decisions/D-083-look-now-compass-view.md). Builds on D-081 and D-082.

**Context.** For the moment of a pass, outdoors, on a phone. The owner chose the "B+" compass after asking for the
horizon view to have "some kind of blend to make it look a bit more engaging and compass-like", and the teardrop as
its direction marker.

**Decision.** A "Look now" button on every pass opens a view drawn as SVG: the top half of a circle is the sky
ahead, the bottom half the ground; a ring with N, E, S, W turns with the heading; a gold mark on the ring is always
at the satellite's bearing; the path is gold, dimmed where travelled, grey and dashed in the Earth's shadow. A big
instruction follows the pass ("Rises in m:ss", "Turn left 40°", "Look up 3 fists", "Gone into Earth's shadow", "Pass
over"). The heading comes from `deviceorientationabsolute` (Android) or `webkitCompassHeading` after a permission tap
(iPhone), treated as magnetic and corrected with NOAA's World Magnetic Model 2025, whose coefficient file is pinned
and fetched like D-082's data. Worse than ±20° asks for a figure of 8. With no compass, north is at the top and the
visitor taps the way they face. Night mode, the Screen Wake Lock and a buzz at the start. Nothing is sent anywhere.

**Why.** The owner's design; the model costs under 1 kB compressed and removes an error of up to 20° in places.

**Rejected.** A camera (AR) view for now; trusting the device for true north; an npm magnetic-model library.

**Consequences.** Not yet tried on a real phone: whether each platform's heading is magnetic, and the feel of the
smoothing, are to check outdoors. Sensors need HTTPS or localhost. The model is valid to 2030.

**Evidence.** `wmm.js` within 0.005° of NOAA's ten published test values; with mocked sensors the instruction, ring,
gold mark and numbers agree with the independent Python predictor; 360 and 390 px layouts.

**Amended 2026-12-07** (owner, after the first preview; details in the record): **Replay**, the same view on a clock
of its own (Play/Pause, a slider, Real time/×10/×60), facing the pass's highest point, with no sensors, wake lock or
buzz; and the teardrop turned so its round head leads and its point trails.

**Amended 2026-12-08** (with D-082's amendment): NOAA's coefficient file is no longer pinned in `vendor/cesium.lock`;
the pipeline publishes it as the `wmm` dataset (`/data/wmm.json`, a `model` block and one record per coefficient), which
`wmm.js` reads through `modelFrom()`. Without it Look now uses the compass's magnetic north and says so.

## D-084 Object size from GCAT, and a brightness estimated from it, in the objects file
**Status:** Accepted for the data, 2026-12-07 (owner: "GCAT size estimate - can put McCants data pull on the
backlog"), and the same day: threshold 4.0, stations ranked first, "Rank only, for now", GCAT's 0 m sizes "Show as
unknown". **Component:** `fct__satellite_master`,
the objects dataset (schema 5), the List View download. Record:
[D-084](decisions/D-084-object-size-and-estimated-brightness.md).

**Context.** The Passes page (roadmap 7.1) ranks passes by brightness and should leave faint objects (e.g. the
cubesats DUPLEX, KNACKSAT-2 and GXIBA-1 in CelesTrak's space-stations group) out of its suggestions. `objects` had no
size or brightness.

**Decision.** `fct__satellite_master` and `objects` gain GCAT satcat `Length`, `Diameter`, `Span` and `Shape`
(`length_m`, `diameter_m`, `span_m`, `shape`) and `estimated_standard_magnitude`: the visual magnitude at 1,000 km and
90° phase angle of a diffuse sphere with the main body's cross-section (Length × Diameter) and albedo 0.175, the NASA
Orbital Debris Program Office's size model run the other way (Hostetler & Cowardin 2019; Williams & McCue 1966):
m_std = 8.08 − 2.5·log10(Length × Diameter), rounded to 0.1, null when GCAT gives no size. The app gets the apparent
magnitude as m_std + 5·log10(range_km/1000) − 2.5·log10(sin β + (π − β)·cos β), β the phase angle. Objects schema 5. Owner's follow-up decisions: "Worth looking up" takes passes with a peak
apparent magnitude of 4.0 or brighter, and space stations always rank first (both built on the app side); the
estimate ranks only and is not shown to users or downloaded for now; a size GCAT gives as 0 is published by the app
export as null (shown as unknown) while the warehouse keeps GCAT's value.

**Rejected.** Observed standard magnitudes from McCants' lists (a new source; on the backlog); Space-Track's
three-bin RCS size; ranking by elevation only.

**Consequences.** A rough guide (±1–2 magnitudes). A space station's tracked number is one GCAT module, so its
estimate is far too faint (ISS 3.8), though bright enough to pass the 4.0 threshold, which drops the cubesats. The List View
CSV gains three columns (`length_m`, `diameter_m`, `shape`).

**Evidence.** Coverage, sanity checks and the threshold proposal on the 28 Nov 2026 warehouse (in the record); export,
contract and sample tests.

## D-085 Passes for many satellites: a pool of workers, a fast path for visible passes, the tracker's filters
**Status:** Accepted for the owner's decisions of 7 Dec 2026; four points open for the owner (in the record).
**Component:** `static/passes/` (selection, the pool, `findVisiblePasses`, the Filter screen), `app/core/viewer.py`.
Record: [D-085](decisions/D-085-passes-for-many-satellites.md). Builds on D-081, D-083, D-084; uses D-030 to D-034.

**Context.** The owner: "Default: all passes tonight - any satellite ... it should be easy to select: Date range,
Specific satellites, Selection of satellites based on a filter"; after the cost was measured (about 150 s on one
laptop thread for the whole catalogue tonight): "Cap at tonight and 3 days" for all satellites, "Yes - implement" the
speed work; the Filter "must offer EVERY filter the tracker has"; Worth looking up = magnitude 4.0 or brighter plus
the stations, "Rank only, for now".

**Decision.** Which satellites: Worth looking up, All satellites, Choose (several) and Filter. The worker with the data
selects the objects (the tracker's filter spec, built as the tracker builds it and applied by its browser
implementation) and drops those that can never rise above the angle here; a pool of workers (one per spare core, at
most 6) scans them in chunks and the list grows as passes arrive. Above 100 satellites only visible passes, through a
fast path that gives exactly the plain path's visible passes: it scans only while a visible pass is possible (the sky
dark, and not every reachable point in the Earth's shadow: geometric bounds with margins) and jumps ahead while the
satellite is far from the observer's sky. Above 5,000 the span is tonight or 3 days. Long lists: 50 at a time, Soonest
| Best, a CSV of everything. Brightness ranks and chooses; it isn't shown.

**Why.** It keeps D-081's privacy promise (nothing leaves the browser) and uses the device's cores; the bounds come
from geometry, so no real visible pass is lost.

**Rejected.** A server endpoint or precomputed passes per city (the place in a request); one worker without the fast
path (minutes on a phone); a coarse screening that could miss passes.

**Consequences.** A long search keeps the cores busy for seconds to minutes and stops on any change. 3 days of all
satellites is over 100,000 passes (about 150 MB of page memory). A new tracker filter must be added to the Passes
Filter screen too (a parity test catches a drifting spec).

**Evidence.** Both paths on every sample object at three places: the same visible passes, under half the SGP4 calls; a
helper's scan against the independent Python predictor; the Filter spec equal to the tracker's for eight settings
and selecting exactly what the tracker's rules keep; timings in the record.

**Amended 2026-12-07** (owner, details in the record): links by mode (up to 20 satellites, a filter as the tracker's
link parameters, or the mode; never a long list, never the place); visible-only for Worth looking up and All
satellites, every pass for Choose and Filter up to 5,000; Best order first for the first two, Soonest for the others;
the Filter starts from the space stations, with quick picks derived from the data.

## D-086 A satellite lifecycle mart: every catalogued object from launch to its end, from GCAT alone
**Status:** Accepted, 2026-12-20 (owner, with the nine build choices of PR #172); proposed 2026-12-10, open points
decided 2026-12-11 (below). **Component:** a new mart `fct__satellite_lifecycle` from the GCAT intermediate models; a new
per-object app dataset; a planned fleet growth Explore tab. Record: [D-086](decisions/D-086-satellite-lifecycle.md).
Builds on D-064, D-047, D-061.

**Context.** The owner (10 Dec 2026): "a new master dataset of all satellites ever in orbit with launch, inactivity
and decay date", for counts and mass going into and leaving orbit each month by group, country and operator. The
master holds only objects in Space-Track's GP feed; the re-entry fact only objects that came down to Earth.

**Decision (proposed).** One row per object of GCAT's standard catalogue (71,886 on 27 Nov 2026), keyed by `jcat` with
`satcat_id`, built from GCAT alone: launch date, end of operation and of transmission (payloads), descent date, each
with its precision; how it ended (`orbit_end_kind`: in orbit, came down to Earth with `reentry_status_code`, or
another end with GCAT's wording); type; owner, operator group and `State` country; `mass_kg` and whether it is
estimated; GCAT programme and family; GCAT's orbit category `orbit_regime` (added 11 Dec for orbit shells).

**Owner's decisions (11 Dec 2026).** Membership by GCAT family for all of history, shown under the CelesTrak
constellation name most of the family's in-orbit members carry today ("CelesTrak name by rule": Flock shows as
PlanetScope; families with nothing in orbit keep GCAT's name; both names stored; mapping tested each run). Dates known
only to the year go in a "month not known" band. Inactive payloads without an end date: the case does not arise. The
app gets the per-object file if a phone parse test passes, else a monthly summary. Owner at launch and current owner
both kept; charts group by the current owner. Country from GCAT's current `State` (follow-up), international bodies
labelled as organisations; the launch `State` is kept too. Mass charts cover payloads and rocket stages only.
`flag_earth_orbit` from GCAT's status wording; "in orbit" on charts means Earth orbit. Scope: the standard catalogue,
as a default the owner can change.

**Follow-up decisions (11 Dec 2026).** Naming: a strict majority of a programme's tracked members picks the CelesTrak
name, programmes with none tracked take the family's; a family whose programmes resolve to different names is split
("Split by GCAT programme"). On the 27 Nov files only Iridium splits (Iridium 96 payloads stay "Iridium", Iridium Next
80 show as "Iridium NEXT"). "Lost" (1,211) is its own `orbit_end_kind` value, neither in Earth orbit nor come down, so
totals still add up to GCAT's; `flag_earth_orbit` counts "In Earth orbit" and objects docked with or attached to one,
and a test warns on new wording. Country uses the current `State`. Proposed for the build, not ruled on: keep the last
good name mapping when CelesTrak's groups are missing for a run.

**Why.** Joining the master and the re-entry fact drops 3,928 standard-catalogue objects (in orbit without public
elements, lost, beyond Earth orbit, or ended another way), mixes the NORAD number and `jcat` as keys, and takes launch
date and country from Space-Track for some objects and GCAT for others.

**Rejected.** The join; CelesTrak's names for objects in orbit with GCAT's after (two definitions); operator only;
widening `fct__satellite_reentry` or `fct__satellite_master` to every object; a monthly aggregate as the only output.

**Evidence.** Read-only queries on the 28 Nov 2026 warehouse copy (GCAT files of 27 Nov): coverage of every column by
type and end, date precisions, and a draft per-object dataset of 71,886 records is 0.84 MB Brotli, 1.58 MB gzip (42 MB
of JSON to parse); a monthly aggregate 0.27 MB (in the record).

**As built (13 Dec 2026, still Proposed).** `fct__satellite_lifecycle` (public, contract) with the rules in
`int__jsr__satellite_lifecycle`, the naming rule in `int__xsrc__satellite_program_display_name` and State names in
`int__xsrc__geo_state_name`; pipeline only, no app dataset yet. On the 27 Nov files: 71,886 rows; in orbit 34,674 (Earth
orbit 34,392), lost 1,211, came down 35,865, other end 136. Choices left open by the record (tracked members are own
payload records; no last-good name mapping yet; the operator group of the current owner; State names) are listed in the
record's "As built" for the owner.

## D-087 Orbit history per satellite: keep element sets from every run, and backfill once from Space-Track's gp_history
**Status:** Accepted (13 Dec 2026, owner). Proposed 2026-12-12; the owner decided choices 1 to 6 and the sequencing
the same day, and the mart and the backfill choices on 13 Dec 2026 (below). Part (a), the forward capture, is merged
in PR #160; part (b), the backfill, is PR #161 (run locally on samples; the owner runs the full backfill, and the S3
upload waits for its summary). The app's history-file design is its own later decision. **Superseded in part
(14 Dec 2026, owner):** the 90-day mart and its 2-day table are removed (below).
**Component:** pipeline ingestion, a new never-expired S3 prefix, a per-object
app dataset (`element_history`), the satellite's record card. Record: [D-087](decisions/D-087-orbit-history.md).
Roadmap 7.3. Answers D-010's trigger (dense time series) and D-086's (which key the history hangs off).

**Context.** The owner wants a height-over-time chart per satellite and, later, orbit-change alerts, and on 12 Dec
2026 chose to plan the forward capture and a one-off backfill together. The GP query returns only the newest element
set per object (about 32,600 rows, every 6 hours, D-078). Each run's raw copy goes to `raw_history/` and expires
after 90 days. Space-Track's `gp_history` class ("over 138 Million elsets") may be downloaded once: "do not download
it again".

**Decision (proposed).** (a) From every run, keep each element set not seen before (by `GP_ID`), 18 typed fields, in
write-once Parquet files under a new S3 prefix with no expiry, outside the versioned warehouse file; a small dbt
incremental mart holds a rolling recent window with a contract. Keyed by `satcat_id`. (b) Backfill once, by hand,
from a stored, untouched copy of Space-Track's archive, with a script that can be re-run from that copy; rows carry
`flag_from_gp_history`; one row per object and epoch, the forward row winning. (a) ships first and alone; (b) waits
on seeing the archive files.

**Owner's decisions (12 Dec 2026).** Each element set once, keyed by `GP_ID`. The full element set (18 typed fields)
plus `_run_id` and the source flag. Kept for ever in a new prefix that never expires; `raw_history` stays at 91 days.
A write-once Parquet store outside dbt plus a small incremental dbt mart for a rolling recent window. Backfill from
the yearly zip files, objects in orbit today first. Terms: rely on Space-Track's blanket approval for basic SSA data,
with the citation and the conjunction caution, without asking first; the risk that neither the agreement nor the
approval mentions historical data is accepted, with a revisit trigger. A design assumption, not an owner decision:
a later gap-fill is treated as not allowed, so gaps are permanent.

Stopgap: raise the `RawHistoryDays` stack parameter so the oldest raw GP copies do not expire while the store is
built (applied 12 Dec 2026, 91 to 400), and lower it again once the store is seeded. The height chart waits for the backfill; snapshot-keeping is still built first.

Mart (owner, 13 Dec 2026): "90 days, full kept columns": `fct__gp_element_history`, one row per kept element set
(`GP_ID`) with an epoch in the last 90 days, all 18 fields, `_run_id` and `flag_from_gp_history`. Superseded on
14 Dec 2026 (next paragraph).

**Superseded in part (14 Dec 2026).** The owner: "Yes, drop the 90 day mart and 2-day table, seems redundant now.
Keep upload state push." Removed: `fct__gp_element_history`, `int__spacetrack__gp_element_recent`,
`stg__orbit_history__spacetrack_gp`, the dbt source `orbit_history` (and its freshness check), the table
`raw_orbit_history.spacetrack_gp` and the var `gp_element_history_days`. The write-once store `orbit_history/` is the
single historical record; stage 2a and the state script's create-only push are unchanged, and "not kept before"
still comes from `ingest_state.orbit_history_seen_gp_id` alone. Stage 4b's orphan cleanup drops the old objects
from the production warehouse on the first run after merge. The tracker reads `fct__gp_elements`, unchanged.

**Part (a) as built (PR #160).** Each run writes the sets not kept before to
`orbit_history/spacetrack_gp/year=YYYY/month=MM/<run_id>.parquet` (write-once, folders by the run's UTC month, so a
finished month is never touched again). "Not kept before" comes from a list of the last stored landing's GP_IDs in
the warehouse (`ingest_state.orbit_history_seen_gp_id`), replaced only after the file is written and read back, so a
failure repeats sets (harmless, readers de-duplicate on `GP_ID`) and never skips them. The same rows go to
`raw_orbit_history.spacetrack_gp` (last 2 days), the source of the incremental mart (`delete+insert` by `gp_id`,
`full_refresh: false`, a post-hook trims the window). The state script uploads the folder create-only before the
warehouse, and skips it with a warning while the bucket rule is missing. Template change (not deployed): write and
read on `orbit_history/*`, read on `source_archive/spacetrack_gp_history/*`, a lifecycle rule with only a 1-day
noncurrent expiry; cfn-lint passes. Sizes (measured 58 to 66 bytes a row): the store about 2.1 GB a year; the 90-day
mart about 490 MB (estimated), which passes the record's 250 MB warehouse trigger: put to the owner.

**Part (b) as built (PR #161; run locally, nothing uploaded).** `pipeline/scripts/backfill_gp_history.py`, by hand, on
a local copy of `source_archive/spacetrack_gp_history/`: checks `SHA256SUMS` first, reads the 29 separately fetched
yearly files (all of `TLEs.zip`'s inner zips are damaged), checksums every TLE line, keeps objects in orbit today (from
a given GP landing), keys rows by (`NORAD_CAT_ID`, `EPOCH`) with a checksummed set first, then the later set in file
order, winning, and writes the
capture's schema to `orbit_history/spacetrack_gp_history/year=YYYY/month=MM/<run_id>.parquet` (epoch month),
`GP_ID` and `CREATION_DATE` NULL, `flag_from_gp_history` true. Owner, 13 Dec 2026, on the derived fields: "Compute
them, flagged": Space-Track's FAQ formulas (mu 398600.4418, Earth radius 6378.135 km) match GP's values to its printed
rounding (mean difference 0.00025, at most 0.001 km below 10,000 km semi-major axis, 0.043 km above 50,000 km, on
358,231 GP rows). Sets in the archive's padded layout (68 characters, no checksum) are kept, flagged
`flag_without_checksum`, `REV_AT_EPOCH` NULL, a checksummed set winning over a padded one on the same key (owner,
13 Dec 2026, decision 13; `--reject-padded` opts out). The run is resumable, one unit per source file. Analyst objects
(NORAD 80000 to 89999, numbers reused by Space-Track) are left out of its scope (owner, 13 Dec 2026, decision 14).

**Still open.** The design of the app's history file: its own later decision.

**Why.** Element sets not kept cannot be fetched again. All history inside the warehouse would be uploaded whole
every run and kept in about 120 versions (about 250 GB after a year, estimated). Raising the 90-day window keeps
every column as text at 207 bytes a row against 61 typed.

**Rejected.** Repeating the backfill; snapshots only; `raw_history` as the history; fetching history from
Space-Track per visitor; CelesTrak's request form and McDowell's TLE archive as sources; one request per object.

**Consequences.** A template change for the owner to apply (prefix, read rule, no expiry); the first incremental
dbt model; permanent gaps where runs are missed; one recorded exception to "unattended" (the backfill, once);
backfilled history published on the blanket approval alone.

**Evidence.** Read-only measurements on five local GP landings (25 Oct to 27 Nov 2026): 56% to 92% of objects had a
new element set in the 6 hours before a run, about 90% in 24 hours; `ELEMENT_SET_NO` is always 999; Parquet bytes a
row. Space-Track's public pages read 12 Dec 2026. Sizes per year and all costs are estimates. The archive as the
owner downloaded it on 12 Dec: 29 yearly zips (2004 to 2025) of two-line element text, without `GP_ID`; 14 arrived
truncated and are being fetched again one at a time. Not verified: S3's price (in the record).

## D-088 Purpose groups: nine broad purposes from GCAT's mission category, for satellites and for fleets
**Status:** Accepted (owner, 13 Dec 2026); the owner decided the groups, the rules around them and the choices the
record first left open on 12 Dec 2026 (below), and accepted the record as a whole on 13 Dec 2026. PR #154.
**Component:** pipeline: the macro `helper__classify_purpose_group`, `int__jsr__satellite_status`, a new
`int__xsrc__satellite_grouping_purpose`, new columns on `dim__satellite_constellation`, `dim__satellite_system` and
`fct__satellite_master`. No app dataset changes. Record: [D-088](decisions/D-088-fleet-purpose-groups.md).
Roadmap 3.20. D-047 is not changed.

**Context.** The Fleets menu (3.19) lists fleets (constellations and satellite systems) by purpose. The pipeline had
no purpose for a fleet, only GCAT's mission category per satellite: "It describes the general purpose of the
satellite. A satellite may have one or two categories" (25 codes).

**Owner's decisions (12 Dec 2026).** Purpose comes from GCAT's mission category. Nine groups: Communications (COM),
Navigation (NAV), Earth observation (IMG, IMG-R, EOSCI), Weather (MET, MET-RO), Science (AST, SCI, BIO, MGRAV, GEOD,
PLAN), Technology (TECH, EDU, CAL), Defence (SIG, EW, WEAPON, TARG), Human spaceflight (SS), Other. Defined in dbt,
with a warning test for codes in no group. Communications stays one group. Hosted systems (e.g. SARSAT) are listed
apart and kept out of the groups. The menu lists fleets with 10 or more working satellites; counts are working
satellites. No hand-kept list of fleets; unknown codes fall to Other. Then, on the record's open choices: "First
listed decides" (each satellite counts once for its fleet, under the first category GCAT lists); the fleet's group
is a column on the two dims, `majority_purpose_group`; per satellite "Yes, as a list"; marts only, no app dataset
change. Not an explicit decision: GCAT's codes INF, MISC, RB and RV are named in the rule as Other (proposed; the
owner was told and did not object).

**Decision.** One explicit `case` in a macro maps a code to a group. Each satellite gets `purpose_group_names`, a
list: the group of each of its categories, in GCAT's order, each once (`COM/MET-RO` is Communications and Weather).
Each constellation and system gets its working and inactive counts, `majority_purpose_group` (the group most working
satellites are in, each counted once under its first-listed category), a runner-up and a tie flag; a system gets
`flag_hosted_system` (no member has it as its primary system) and, when hosted, no group. A tie goes to the group
more satellites name in any category, then by name. "First listed decides" is SatTrack's rule, not GCAT's: GCAT's
page (Release 1.8.9, read 12 Dec 2026) says only that two categories are "concatenated with a slash between them",
with nothing on their order.

**Why.** On the measured build every fleet that is not hosted has all its working satellites in one group; only QZSS
names two (each satellite is `NAV/COM`). Counting every category ties it 6 to 6 and an alphabetical tie-break calls
it Communications; the first-listed rule calls it Navigation with no tie. GCAT writes `NAV/COM` 38 times and
`COM/NAV` never. The list keeps what the single value would lose: Weather is 220 working satellites by the list
against 157 by first-listed category (Spire's 61 `COM/MET-RO` satellites).

**Rejected.** A hand-written purpose per fleet (the seed's `definition_purpose` covers 11 groupings only); a mapping
model (breaks the bouncer's lineage rules; the master is at its six-parent limit); a split of Communications; ties
by alphabet, by a fixed order, or left without a group; one group per satellite on the master; an app dataset change
now.

**Consequences.** Contract changes on three marts (+1, +6, +7 columns); the app exports are unaffected. Counts by
group from the list add up to more than the number of satellites. A new GCAT code never fails a build: Other, plus
an emailed warning. Two error-level tests keep the fleet counts equal to the master's. Six of the nine groups have
no fleet of 10 or more today (Communications 8, Navigation 4, Earth observation 2, plus SARSAT as a hosted system).

**Evidence.** Local build on a copy of the 7 Dec 2026 warehouse (GCAT files of 27 Nov 2026; 16,619 working payloads,
132 with two categories, 129 in two groups): every new model and test passed; the one error and 15 skips come from a
table that copy predates. `dbt parse`, dbt-bouncer (3,575 checks) and the pipeline pytest suites passed. Code
meanings are GCAT's text as landed on 27 Nov, and match the live page read on 12 Dec 2026. Not verified: a build on
today's warehouse.

## D-089 Each pull request that visitors would notice sets its own version; no "Unreleased" section
**Status:** Accepted, 2026-12-12 (owner): the rule, and four follow-up points answered the same day (below).
**Component:** `CHANGELOG.md`, `pyproject.toml`, the PR check `version / version + changelog`
(`.github/scripts/version_check.py`). Record: [D-089](decisions/D-089-version-per-visible-pr.md). Supersedes D-066
in part (when the version changes).

**Context.** Every merge of app files deploys at once, but the version was cut by hand per batch (D-066). On 12 Dec
2026 the Passes feature and more (54 entries) were live yet listed under "Unreleased", and the footer still
read 2.2.0, cut on 29 Nov. The owner: "What does this even mean in this context considering they're already live on
the site? I think how changes are documented and assigned to app version needs to be aligned."

**Decision.** The owner chose "Each user-visible PR sets its version": `feature/` sets the next minor number, `fix/`
the next patch, `major/` the next major, in `pyproject.toml` and `uv.lock`, with its entries under a new dated heading
at the top of `CHANGELOG.md`. No `[Unreleased]` section. `docs/`, `test/`, `chore/` and `refactor/` PRs set no
version and add one dated line to a `## Maintenance` list at the end of the changelog. A PR check enforces the
version rules for PRs whose files reach the app. 2.3.0 is cut from everything that was Unreleased.

**Why.** Merging is releasing, so the version in the footer should be the version that is live, and nothing that is
live should be called unreleased.

**Rejected.** Dated releases without version numbers (the footer and citations lose a short name for what is live);
a routine release cut (changes stay "unreleased but live" between cuts).

**Consequences.** Many small version numbers. Two open PRs can pick the same number: the first to merge keeps it,
and the second, which must be up to date with `main` to merge, fails the check and takes the next. The check is
required only once the owner adds it to the `protect-main` ruleset.

**Follow-up points, answered by the owner on 12 Dec 2026.** A heading date that is not the merge day: "Warn only"
(CI fails only on an impossible date). Notes for PRs without a version: "A 'Maintenance' list" in the changelog
(chosen over the draft's recommendation of none): one section below every version heading, one dated line per PR,
newest first, no version numbers, never read as a version. A pipeline change visitors notice takes a version:
"Yes". Automatic tags (`merge.yml` tags `v<version>` after a successful deploy): "Keep". Still open: whether CI
should require the Maintenance line; it does not.

**Evidence.** `pipeline/ingestion/tests/test_version_check.py`, `test_pr_changes.py`, `tests/app/test_version.py`.
The workflows have not run: they cannot run locally.

## D-090 The look refresh: theme B, IBM Plex Sans, and the NASA sky and city lights as committed pictures
**Status:** Proposed (the owner's choices, 13 Dec 2026, from the design preview and the round 10 options page; to be
accepted with the pull request). **Supersedes in part:** D-044, on the colours (deep navy and teal become black,
slate and blue) and the font (Source Sans 3 becomes IBM Plex Sans). D-044's plain Bootstrap 5, own tokens, self-hosted
files and no third-party styles stand. D-050 (grey for inactive objects) is unchanged.
**Component:** `assets/03_tokens.css`, `assets/02_ibm-plex-sans.css`, `assets/fonts/`, `static/sky/`, `static/lights/`,
`static/viewer/viewer.js`. Record: [D-090](decisions/D-090-look-refresh.md).

**Context.** The look refresh was tried in a design preview (`SATTRACK_DESIGN_PREVIEW=1`, a Preview control and
address switches) from 11 to 13 Dec 2026. The owner: "this PR is for deployment not shipping a beta toggle"; "I was
happy with the B-theme (slate + blue) and IBM plex Sans"; "Sky and city lights are approved"; city lights "On by
default, no switch".

**Decision.** One look for everyone, the preview and its switches removed. Theme B's colours are the tokens; the blue
accent `#2563eb` fills buttons and marks the active state and is never a text colour (3.3:1 on the panel), text in
that hue uses `#7ab0ff`. IBM Plex Sans (npm `@fontsource-variable/ibm-plex-sans` 5.3.1, OFL 1.1) is self-hosted and
pinned by SHA-256. The sky (NASA/Goddard SVS Deep Star Maps 2020, 2048 px faces and a 1024 px set for narrow screens,
3.4 MB with the Moon) and the city lights (NASA Earth Observatory Black Marble 2016, 0.8 MB) are committed under
`static/`, with the scripts that made them in `vendor/`; credited on Sources, in About and in the globe's Sources panel.

**Why.** The owner chose them after comparing three themes, three fonts and eleven skies on the real app. Committed
pictures are fixed assets like the fonts, not data that changes (D-014 fetches code at build; the pictures need no
fetch and add about 4.2 MB to the slug).

**Rejected.** Shipping the Preview control as a visitor setting (owner: no beta toggle); loading the font from Google
Fonts (a third-party host, against D-044); fetching the sky at build from NASA (an extra build dependency for a file
that never changes).

**Consequences.** The pictures are fetched after the first positions, outside D-042's 5 MB start-up budget. The
view tabs' row with D-079's map tools floats in the globe's top right corner, on the map, and the time bar floats along
the bottom; the canvas runs under both.

**Note, 15 Dec 2026 (software drawing).** Owner: "yes build it, detect WARP too - and show before/after screenshots".
When the unmasked WebGL renderer names a software renderer (SwiftShader, "Microsoft Basic Render Driver" or WARP,
llvmpipe, softpipe), the globe is drawn at `resolutionScale` 0.74 (main's pixel count on the edge-to-edge canvas) and
without the Sun's bloom. With a graphics card nothing changes. The reason: on GitHub's GPU-less runners the 1.85 times
larger canvas slowed start-up against main, and the D-027 frame budget failed on slower runners. Detail in the record.

**Revisit when.** The slug nears Heroku's limit; a light theme is wanted; NASA publishes a newer star map or night
lights; GitHub's runners get a GPU.

## D-091 CelesTrak SupGP element sets: land them, choose one set per object, precedence off until the app names the source
**Status:** Proposed, 2026-12-13; decision 6 decided by the owner on 14 Dec 2026 (analysis only). **Component:** pipeline (`sattrack_ingest/celestrak_supgp.py`, `stg__celestrak__supgp`,
`int__xsrc__tracking_element_set`, `fct__gp_elements`). Record: [D-091](decisions/D-091-supgp-element-sets.md).

**Context.** Roadmap 4.2–4.3. CelesTrak fits Supplemental GP sets to orbit data that operators publish (SpaceX,
OneWeb, Amazon Kuiper, Planet, Iridium, GPS). They are often newer than Space-Track's GP sets. CelesTrak blocks IP
addresses that download too much, and showing positions drawn from a CelesTrak-fitted set would be a second
exception to "data only from its original publishers".

**Decision (proposed).** Land six SupGP files as CSV, downloading only files whose `FILE_MTIME` changed, never
retrying a refusal, and keeping each file's last copy. Choose SupGP over GP only when it is newer and its position
is within 25 km of the GP set's propagated position (SGP4 secular terms in SQL). Several rows: the latest epoch at or
before the download, then the lower fit RMS. `fct__gp_elements` gains `element_source` and `gp_epoch`. Precedence is
**off**. **Owner, 14 Dec 2026: analysis only for now** ("Agree - #1 for now. Can revisit later"): no position is drawn
from SupGP, so the republishing exception is not taken; SupGP feeds analysis such as manoeuvre detection (7.20). With
precedence on, about 13,000 objects would change, by a median 1-4 km (worst 127 km after manoeuvres); revisit when
7.20 can measure both sets against operators' ephemerides.

**Why.** Testing the rule on real data costs nothing visible. One var turns it on later.

**Rejected.** GP only (stays behind after manoeuvres); SupGP whenever present (no sanity check); JSON downloads
(about 3 times the size, by CelesTrak's usage policy).

**Consequences.** One more CelesTrak request per run, plus one per changed file. A refusal stops both CelesTrak
downloads for the shared cool-down.

**Evidence.** 12,495 real SupGP/GP pairs (13 Dec 2026, fetched on GitHub Actions): the SQL distance was within
0.25 km of the `sgp4` library's for 99% of them, and gave the same decision at 25 km for 12,492. Tests:
`pipeline/ingestion/tests/test_celestrak_supgp.py`. Not verified: a build on today's warehouse.

## D-092 Manoeuvre detection: each object's own noise, a multiplier calibrated on objects that cannot manoeuvre, and three later sets that agree
**Status:** Accepted, 2026-12-17 (owner decided, after the 2026 ISS check); Proposed 2026-12-13; re-run on the full backfill 14 Dec 2026 and with 2026 added 17 Dec 2026. PR #170
(record and an analysis script only).
**Component:** a future model over the orbit history store (D-087), the height chart, a recent-manoeuvres list
under Events, per-fleet activity (7.13). Record: [D-092](decisions/D-092-manoeuvre-detection-thresholds.md).
Roadmap 7.20.

**Context.** 7.20 asks for orbit changes beyond decay and each object's own noise, persisting across later sets,
with a stated confidence; the owner's rule is never to show an event its uncertainty swamps. GP sets carry no
uncertainty, so it was measured on the backfill's 2019 sample (6.0 M sets, 13,943 objects) and its 2001 sample.

**Proposed.** Per object, sigma = 1.4826 x MAD of the detrended consecutive change in semi-major axis; a step is
flagged when the next 3 sets all sit more than k x sigma beyond the median of the previous 3 (or the inclination
moves by more than a class value). k and the inclination value are calibrated per orbit class and per year as the
99.99th percentile on debris and rocket bodies (objects that cannot manoeuvre); a class-year with fewer than 100
of them publishes nothing. A separate rule catches continuous low-thrust raising in LEO. Flags within 1.5 days are
one event; the window starts 24 h before the last set showing the old orbit. Shown for payloads only, in classes
whose estimated precision is at least 90%, with the class's measured false rate as the confidence line.

**Why.** Consecutive-set noise is heavy-tailed: the literature's |z| > 5 gives 5 to 46 false events per
object-year on debris. The calibrated rule gives 0.03 to 0.05 a year in LEO on held-out debris, and finds all five
ISS reboost days of 2019 that NASA's PIMS handbook records, with matching sizes (1.75 km against "about 1.8 km";
4.70 against "about 4.4 km"). Every burn fell before the epoch of the last old set (by 0.3 to about 3.5 h), hence
the window's lead. Thresholds moved 2.6-fold between 2001 and 2019, so they cannot be constants.

**Rejected (proposed).** Fixed heights per class (misses small manoeuvres of quiet satellites; GEO station keeping
0.61 against 3.41 events per payload-year); a per-object 99th-percentile scale (blind to busy satellites: 3 of
the ISS's 9 large reboosts); the 5-sigma rule; deferring until SupGP (D-091) covers some fleets.

**Consequences.** MEO shows nothing (payload rate no higher than the false rate); LEO 650-2000 km needs a higher
multiplier, set on the full backfill. Sizes are changes in mean height between published sets, not delta-v.

**Evidence.** `pipeline/scripts/analysis/manoeuvre_noise.py` on the `sample_padded` store, 13 Dec 2026; NASA PIMS
handbook records of the 2019 ISS reboosts; the papers listed in the record. Not verified: any non-ISS manoeuvre.

**Full-backfill re-run (14 Dec 2026).** Every year 1959-2025 of the finished store (164.5 M sets), no sampling. The
calibration had used an approximate percentile that was wrong by up to 47 times at the 99.99th percentile and not
repeatable; with exact values the 2019 650-1000 km multiplier is 78 (not 3,598) and that band reaches 93% precision.
Across 2004-2025 the multiplier is stable at 650-2000 km (43-143) but jumps by orders of magnitude where calibration
sets are small (LEO below 650 km, GEO, MEO); a multiplier pooled over all years removes those blind years. At 90%:
LEO below 1000 km from 2015, 1000-2000 km from 2015 only with k of about 500, GEO in almost every year, MEO never.
LEO below 650 km breaks the 0.1 false-rate trigger in 11 of 22 years. The ISS reboosts are all still found; the
per-object tail rule (Q3) now finds 8 of 9, weakening its rejection. The low-thrust rule needs a floor (its
calibrated rate is negative in solar-maximum years). Status stays Proposed; the record lists what the owner decides.
**With 2026 (17 Dec 2026):** 17.15 M sets, 32,930 objects (D-096 fill plus SatTrack's capture). Pooled
multipliers over 2004-2026 barely move except LEO < 650 km (54.6 to 66.9). 2026 passes at 97-99% precision in all
three LEO bands; GEO's held-out false rate is above 0.1 in 2026 (a cluster on 15 Oct, unexplained) and HEO falls to
83-88%. Owner's choices: satellites only; LEO < 650 km shown with its confidence stated; slow raising stated as a
known gap.
**Accepted 17 Dec 2026:** one pooled table (2004 to the latest full year) refreshed when Space-Track's yearly file
arrives; LEO < 650 km at k = 200 with its confidence stated; GEO hidden until a cluster of false events on 15 Oct 2026
is explained; MEO hidden. Condition met: all 8 ISS steps found in 2026 match NASA's station-blog reboosts on the day.
D-102 (#189) uses this table.

## D-095 Fill 2026's orbit history from SatTrack's saved CelesTrak snapshots until Space-Track's 2026 yearly file arrives
**Status:** Superseded by D-096 (16 Dec 2026) for the CelesTrak fill; the raw-copy seed stands (D-087 choice 4).
Accepted 2026-12-14 (owner decided). **Component:** the orbit history store (D-087): new prefix
`orbit_history/celestrak_snapshots/`, seed files in `orbit_history/spacetrack_gp/`, two hand-run scripts
(`seed_orbit_history_from_raw.py`, `backfill_celestrak_snapshots.py`). Record:
[D-095](decisions/D-095-celestrak-snapshots-fill-2026.md). Roadmap 7.3.

**Context.** The store holds Space-Track's yearly files for 1959-2025 and the pipeline's capture from 13 Dec 2026, so
1 Jan to 13 Dec 2026 is empty. The right long-term source is Space-Track's 2026 yearly file, expected after the year
closes (not verified); Space-Track's guidance rules out its API for this ("1 / lifetime" for `gp_history`; "For
queries of many objects or large date ranges, download TLEs bundled as zip files by year"). Two sources need no
request to anyone: the pipeline's 47 raw GP copies (16 Nov to 13 Dec 2026) and the 136 snapshots of
`dat/clean/satcat_tle.csv` (CelesTrak two-line element sets) the old pipeline committed to this repo in 2026.

**Decision.** Owner, 14 Dec 2026: "Happy to mix - considering this is for analyst data rather than the tracker".
(1) Seed `spacetrack_gp/` from the raw copies in the capture's schema, one `seed-raw_history-<run_id>.parquet` per
copy, each `GP_ID` once. (2) Fill 1 Jan to early Nov 2026 from the snapshots, parsed and checked as the backfill
parses the archive, objects in orbit today, each object's rows ending where its Space-Track rows begin, one row per
object and epoch, in their own prefix with `source` = `celestrak_snapshot` and the snapshot's commit. A **third
recorded exception** to "data only from its original publishers" (after the CelesTrak groups, D-026/D-043/D-047;
D-091 kept SupGP analysis-only): orbit history for 1 Jan to 15 Nov 2026 only, analyst views only (height chart,
orbit changes), never the tracker's positions; credited "2026 element sets (Jan–Nov): CelesTrak (Dr T.S. Kelso),
from SatTrack's saved snapshots" wherever shown. Space-Track wins: once its 2026 yearly file is loaded, every
CelesTrak 2026 row is excluded from all views.

**Why.** It fills the most recent year for analysts with data SatTrack already holds, at no cost to any publisher,
and is replaced by the original publisher's record as soon as that exists.

**Rejected.** Leaving the gap (a 10-month hole in the year analysts look at first); Space-Track's API (against its
guidance); fetching CelesTrak's or another tracker's archives (a network call, and republishing compiled data).

**Consequences.** Snapshot spacing is a median 22.5 h Jan–Mar and 62.5 h Apr–Nov (max 27.8 days); per object, one
set about every 24 h, then every 87 h, so 2026 orbit-change detection is weaker and must say so. Payloads only:
18,615 of 32,422 objects in scope (94% of payloads). A 2 Nov to mid-Nov seam (median 15.3 days per object). Readers
take the source from the prefix or `source`, never from `flag_from_gp_history`. After the seed's upload, lower
`RawHistoryDays` (D-087). No dbt model reads the store yet; a staging model for these rows waits for the app's
history file.

**Evidence.** Run locally 14 Dec 2026, nothing uploaded: seed 1,081,583 rows, 45 files, 33,154 objects; fill
1,713,943 rows, 11 files, 115.7 MB, 1 set rejected, 14,888 same-epoch re-renderings collapsed (140 of them refits).
Tests: `pipeline/ingestion/tests/test_orbit_seed.py`, `test_celestrak_snapshots.py`.

**Superseded, 16 Dec 2026.** Owner: "yes drop the snapshots and supersede D-095". The CelesTrak fill is dropped before
upload (code, script and tests removed in #177; no `celestrak_snapshots/` file uploaded); the seed stays. Measured
against D-096's SatChecker fill: only 1,912 of 1,713,943 snapshot rows would still be shown under its precedence; the
snapshots alone hold 58,886 object-days, 0.7% of SatChecker's 7,975,193, mostly on SatChecker's outage days, left as
gaps until Space-Track's 2026 yearly file.

## D-096 Fill 2026's orbit history with Space-Track's element sets as kept by the IAU CPS SatChecker
**Status:** Accepted, 2026-12-14 (owner decided); supersedes D-095's CelesTrak fill (owner, 16 Dec 2026).
**Component:** the orbit history store (D-087): new prefix `orbit_history/satchecker_spacetrack/` and its reader
precedence, a hand-run script
(`backfill_satchecker_2026.py`). Record: [D-096](decisions/D-096-satchecker-spacetrack-fill-2026.md). Roadmap 7.3.

**Context.** When decided, 1 Jan to mid-Nov 2026 had only D-095's fill from SatTrack's saved CelesTrak snapshots: payloads only, one set
a day per object at best (every 3 to 4 days after March), ending 1 Nov. Space-Track's 2026 yearly file is the right
source, expected Jan to Mar 2027 (not confirmed); the owner chose not to ask Space-Track for a `gp_history` backfill.
The IAU CPS SatHub's SatChecker keeps every set it polls from Space-Track with its source label. A 20-object check (late
Nov to early Dec 2026) matched the store's Space-Track sets on mean motion at TLE precision for 99.2% of 507 shared
epochs, with valid checksums, Alpha-5 numbers kept and about twice the store's density. COMSPOC Spacebook's terms
(section 6) forbid copying and distribution to non-licensed users; a Hugging Face mirror is lossy, drops Alpha-5 and is
gated.

**Decision.** Owner, 14 Dec 2026: "Approve now, credit them"; Spacebook dropped on its terms. Fetch once, by hand, one
request per object in scope (objects in orbit in the 27 Nov 2026 landing; analyst objects out), at most one request
starting a second, each response saved untouched with its SHA-256. Keep only `data_source = 'spacetrack'`; check the
lines as the archive is; each object's rows end where its Space-Track rows in `spacetrack_gp/` begin; one row per
object and epoch (earliest `date_collected` wins); own prefix with `source` = `satchecker_spacetrack`,
`date_collected` and `flag_tle_rendered_from_omm` (from 13 Jul 2026 SatChecker returns lines written by sgp4's
exporter from Space-Track's OMM values). Another recorded exception to "data only from its original publishers":
analyst views only, never the tracker's positions. Wherever shown, it carries "2026 element sets: USSPACECOM via
Space-Track.org, retrieved through the IAU CPS SatHub SatChecker" and SatChecker's acknowledgement, copied verbatim
in the record from https://satchecker.readthedocs.io/en/latest/acknowledgements.html (read 16 Dec 2026); that page
asks only for the acknowledgement and does not credit upstream sources. Precedence, as a reader rule: Space-Track's
yearly files, then `spacetrack_gp/`, then SatChecker; once Space-Track's 2026 yearly file is loaded, every SatChecker
2026 row drops out. **16 Dec 2026**, owner: "yes drop the snapshots and supersede D-095": D-095's CelesTrak rows are
not uploaded or read; SatChecker's 11 outage days and the 58,886 object-days only the snapshots held are accepted
gaps until the yearly file.

**Why.** Space-Track's own sets, for every object type, at close to Space-Track's density, with no request to
Space-Track, replaced by the yearly file when it exists.

**Rejected.** D-095 alone (no 2026 history for debris and rocket bodies; sparse for payloads); asking Space-Track
(owner's choice; its guidance); Spacebook (terms); the Hugging Face mirror (lossy, no Alpha-5, gated).

**Consequences.** No published data licence: the acknowledgements page asks only for the acknowledgement and states
no licence, redistribution terms or permission requirement, so no email is planned; the owner chose to proceed. The service may change or vanish: nothing depends on it after the
fetch, raw responses are kept, files are written once. SatChecker polls about every 8 hours and had outages, so some
sets are missing; objects decayed before 27 Nov are out of scope.

**Evidence.** Run locally 14 to 16 Dec 2026, nothing uploaded: 32,422 objects fetched in 32,694 calls (272 retries,
none failed); 16,184,280 `spacetrack`-labelled sets, 39 rejected; **16,119,158 rows**, 11 files, 1.03 GB; 32,319 of
32,422 objects in scope (99.7%: 19,695 payloads, 2,218 rocket bodies, 10,108 debris); median per-object spacing 11.2 h
Jan–Mar and 11.1 h Apr–Nov (D-095: 23.9 h and 86.9 h). Against the store's Space-Track rows on 60,622 shared epochs,
mean motion matched to within 1e-8 in 99.99%. Against D-095's snapshots: only 1,912 of their 1,713,943 rows would
have stayed visible under a span rule; they alone held 58,886 object-days, 0.7% of SatChecker's 7,975,193, nearly all
on SatChecker's 11 outage days. Tests:
`pipeline/ingestion/tests/test_satchecker_fill.py`.

## D-103 The front-page refresh: split hero with the live globe, "Right now" from live data only
**Status:** Superseded in part by D-129 (27 Dec 2026: the hero layout, Cesium globe and choice of satellites). Design
accepted on the options page, 17 Dec 2026: B · Balanced, layout L1; supersedes the home-page part of D-059. Record: [D-103](decisions/D-103-front-page-refresh.md).

**Context.** D-059's minimal home page said what SatTrack holds, not what it does. Its triggers have fired (the AGPL
licence, a site-wide search), and Events now exist.

**Decision.** A split hero (headline, data-built line, the satellite search, "Open the tracker", "See today's events",
quick links) beside the live globe: the tracker's Earth and worker, the tracker's opening objects where they are now,
no input and no controls, the whole globe a link to the tracker. "Right now": one card per Events feature whose data
and page the app has (Re-entries now; Close passes when its dataset and page exist), never a sample figure or dead
link. Then four doors matching the menu, two audience bands and the credits.

**Why.** Shows the product working first, gives a dated reason to return, and grows by one card per Events feature.

**Rejected.** A · Minimal (says least about Events); C · Maximal (most upkeep, heaviest on phones).

**Consequences.** Each home visit loads Cesium and the objects dataset; leaving stops the worker. The quick-link cards
fragment is no longer shown on the home page.

**Evidence.** Local preview (17 Dec 2026): 16,583 of 16,615 working satellites placed at 1366, 390 and 360 px on a
graphics card, no errors. Tests: `tests/app/test_home.py`, `tests/e2e/test_home.py`.

## D-097 Close passes from SatTrack's own SGP4 screen of the objects dataset (PARTLY DECIDED)
**Status:** Partly decided, 2026-12-17 (owner: publish as screening; 1 km with 200 m and 500 m bands; no probability of collision, ever; every pair, debris x debris included); the rest Proposed (#185). **Component:** `pipeline/scripts/screen_close_passes.py`,
the `close_passes` dataset, Events > Close passes. Full record: [D-097](decisions/D-097-close-passes-screen.md).

**Context.** Design round 19 picked the close-pass view (K3 crossing ticks, V1 close-up); the close-approach review of
15 Dec 2026 holds eleven open decisions, decision 1 being whether a list from public element sets is shown at all.

**Proposal.** SGP4 screen of every LEO object every 5 s over 72 h (3D grid, SGP4 refinement), cut-off 1 km (Space-Track's
own operator-notification distance), at least one working payload, no same-constellation pairs, relative speed at least
1 km/s, each pass with both objects' facts, place, ground direction and Earth-fixed position and velocity. "Meaningful
distance" (round 19) is replaced in round 22 by the uncertainty itself: the two measured typical errors combined (e.g.
±290 m), on the card, in the table and as a filter whose ranges are the thirds of the passes' uncertainties (provisional).
A preview-only `--scope all` screens every pair for the debris x debris group. Not in the scheduled run; the page exists
only when the dataset is published.

**Why.** Original publisher's data only, deterministic, and the geometry the chosen view needs.

**Rejected (for now).** SOCRATES (compiled tracker data, no velocities); operator ephemerides only (later tier).

## D-098 The close-pass screen runs in every pipeline run, stored in the warehouse, last good kept (PROPOSED)
**Status:** Proposed, 2026-12-17 (draft PR). **Component:** `pipeline/run_pipeline.py` stage 4a,
`pipeline/scripts/screen_close_passes.py`, `screen.close_pass`/`screen.close_pass_run`, the `close_passes` dataset.
Full record: [D-098](decisions/D-098-close-pass-screen-in-the-pipeline-run.md). Builds on D-097 (#185).

**Context.** The owner chose, 16 Dec 2026: "a - every run" (the next 24 hours each 6-hourly run, each run replacing
the last) and "Keep every pair, including debris x debris". The app refuses a run whose datasets lack a contract, and
a reload that drops a dataset it serves.

**Decision.** A stage after the units' publish step and before the swap screens the objects dataset's records (read
through the export's own analysis, no new download), 24 hours, every pair, in 4 parallel worker processes, and stores
the passes in the warehouse in one transaction. Any failure, or the 20-minute budget running out, keeps the stored
screen copied from the live DB (the last good one) and warns. The export publishes the stored screen as the optional
`close_passes` dataset, even when old, so the app never sees it dropped.

**Why.** The swap's fail-closed rule gives the last good screen for free; one export, one manifest, one publish.

**Rejected.** Screening inside the export or after it (no last good copy, so a failure would drop the dataset and the
app would refuse the whole run); a dbt unit over the stored table (more models, no extra check).

**Evidence.** Laptop, 4 workers, full catalogue (29,130 objects), 24 hours: 301 s, 1,171 passes, 137 KB Brotli and
192 KB gzip. Not yet measured on a GitHub runner. Tests: `pipeline/ingestion/tests/test_close_pass_screen.py`.

## D-099 A measured error bar for each close pass, from a re-runnable test bench (PROPOSED)
**Status:** Proposed, 2026-12-17 (#190, stacked on #186). **Component:** `pipeline/scripts/analysis/prediction_error.py`,
`pipeline/reference/prediction_error.csv`, `pipeline/scripts/close_pass_error.py`, the `close_passes` dataset.
Full record: [D-099](decisions/D-099-close-pass-error-bar-and-test-bench.md). Builds on D-097 and D-098.

**Context.** The owner, 16 Dec 2026: no collision probability, "just provide an evaluation of how close two objects will
potentially get"; approved a per-pass error bar and a test bench, with no new data source.

**Decision.** A deterministic test bench measures SGP4-on-GP prediction error against later GP sets (pairwise
differencing) by object class x height band x element-set age, from the orbit-history store; its table is committed and
refreshed by hand (yearly, or when a source is assessed). Each pass gets a distance range at the 68th and 95th
percentile levels: the two objects' per-axis errors added as covariances and projected onto the encounter plane, then
the nearest and farthest the closest point can be. The page shows the 68% range, worded as "typical" ("usually
between A and B"), with a default uncertainty filter of 5 km range width (owner, 17 Dec 2026).

**Why.** Measured, repeatable, and geometry-aware: a head-on pass's along-path errors move the moment, not the distance.
The bench is the yardstick for every later source (SupGP, operator ephemerides, TraCSS).

**Rejected.** Root-sum-square of total errors (ignores geometry); operator ephemerides as the reference now (terms and
volume open; next step); running the bench every run (errors change over months, not hours).

**Consequences.** Optional fields in the dataset, null when not measured; short-age errors likely understated (stated);
one table to refresh yearly.

## D-100 Debris colour: violet across the site, and what re-entered takes instead
**Status:** Accepted, 2026-12-17 (owner chose option 1, the swap); supersedes D-017's debris colour and D-075's re-entered colour. **Component:** data colours (`assets/03_tokens.css`), tracker, re-entry views, close
passes. Record: [D-100](decisions/D-100-debris-colour-violet.md).

The owner chose violet `#A78BFA` for debris (17 Dec 2026), which is already re-entered's colour (`--st-how-re`, D-075,
whose owner rule keeps ways of coming down clear of type colours). Recommended: swap, so debris takes violet and
re-entered takes pink `#CC79A7`. The owner chose the swap on 17 Dec 2026; this PR makes it.

## D-101 Capture every element set: an hourly GP capture beside the 6-hourly run, and raw history back to 91 days
**Status:** Accepted, 2026-12-17 (owner: option (a) and `RawHistoryDays` = 91; (b) revisited after the test bench).
Not implemented or deployed: a separate implementation PR and the owner's go for each AWS step.
**Component:** the GP fetch and its guard, the orbit history capture (D-087), the scheduler stack, `pipeline.yml`, the
`raw-history-retention` rule. Record: [D-101](decisions/D-101-capture-every-element-set.md). Roadmap 7.3, 7.20, 7.6.

**Context.** GP returns only the newest set per object, so sets replaced between fetches are lost until Space-Track's
yearly file. The "misses about 40%" figure came from a window that was mostly the old daily schedule.

**Decision.** (a): a GP-only capture job at :17 of the 20 hours the 6-hourly run does not use, appending
new sets to `orbit_history/spacetrack_gp/` and the raw copy, with one GP guard shared by both jobs (never two GP
queries in an hour), failing closed. The 6-hourly run, the close-pass screen and the app are unchanged.
`RawHistoryDays` back to 91 (the D-087 trigger has fired; nothing in the pipeline reads `raw_history/`).

**Why.** Against Space-Track's complete 2025 archive (October, 1 in 10 objects), 6-hourly polling keeps 77.6–78.8% of
sets and hourly 87.9–96.0%; the recent orbit-change views cannot wait for the yearly file. About 77 Space-Track
requests a day, at most 5 in an hour; about $0.30 a month more S3.

**Rejected.** (b) the full pipeline hourly: close passes only about 2.5 h fresher on average, for about 6 times the
runner time and every other cost (revisit with the test bench). (c) `gp_history` deltas: against "1 / lifetime".

## D-102 Orbit history and manoeuvres reach the app: per-object files on demand, recent manoeuvres in memory
**Status:** Accepted, 17 to 18 Dec 2026 (owner): frozen files plus recent blocks; full daily detail; re-entered objects included (the store was widened by D-104, #192); an 8 MB cache per worker; manoeuvres only after D-092. **Component:** pipeline export and a manoeuvre step after the capture, `app/history/`,
the app's data routes. Record: [D-102](decisions/D-102-orbit-history-delivery.md). Roadmap 7.3, 7.20. Settles D-087
choice 7.

**Context.** The decided Orbit changes designs (options rounds 23 to 25) need a catalogue-wide list of recent
manoeuvres and each satellite's whole-life height history. The owner's constraint (17 Dec 2026) is to stay within
Heroku's 512 MB, about 63 MB of headroom (D-069). The store holds 116.6 million object-days for 33,154 objects
(measured).

**Decision.** Recent manoeuvres become a feature dataset built each run by a pipeline step (D-098 pattern)
and held in memory: 161 KB Brotli, 1.8 MB in memory. Per-object history is served on demand:
- a frozen file per object under `app/history/frozen/`, full daily detail, 17.8 KB on average and 48 KB at most,
  rebuilt monthly;
- 128 recent blocks under `app/history/recent/`, rewritten every run;
- a route `/data/history/<id>.json` that joins the two, with an 8 MB per-worker cache.

No infra change, and no DuckDB in the app. The D-096 credit and the Space-Track citation and caution go in every
envelope.

**Rejected.** Whole-file rewrites every run (about 4 million PUTs a month); blocks with byte ranges (more parts for
little gain); downloading to dyno disk at boot (slows D-069's restarts); DuckDB over the store at request time
(excluded from the app, and the reader key covers only `app/*`); a public CDN path (D-012, infra); holding history
in memory (beyond the headroom).

## D-104 Widen the orbit history store to objects that have come down, and extend D-096's SatChecker fill to the 2026 re-entries
**Status:** Accepted, 2026-12-17 (owner decided). Extends D-087 (scope) and D-096 (the exception's scope); neither is
superseded. Record: [D-104](decisions/D-104-orbit-history-reentered-objects.md). Roadmap 7.3; D-102 decision 3.

**Decision.** Owner, 17 Dec 2026: "Yes, PR + local run", "Yes, after I see the summary" (upload), "Second SatChecker
fetch now". (1) A second backfill run re-reads the stored copy of Space-Track's yearly files with
`--complement-of` the 27 Nov 2026 landing: every non-analyst object not in orbit then. No download, no Space-Track
request; same checks, terms and credit as D-087. (2) A second SatChecker fetch, D-096's rules unchanged, for the 1,147
objects GCAT dates as ending in 2026 that were not in the first fetch. D-096's credit and its "dropped once
Space-Track's 2026 yearly file is loaded" stand. (3) Upload create-only after the owner sees the summary.

**Why.** Orbit history (D-102) is wanted for re-entered objects at launch; the stored copy already holds them.

**Rejected.** `--all-objects` (would write the 164.5 million rows already kept again); waiting for Space-Track's 2026
file for the 2026 re-entries (owner's choice).

**Consequences.** The store covers every catalogued, non-analyst object in the yearly files. SatChecker holds only what
it polled, so early-2026 re-entries may have few sets.

**Evidence.** Run locally 17 Dec 2026, nothing uploaded. Complement backfill: 49,570,992 rows, 36,509 objects, 802
files, 3.68 GB, none of its objects in the 13 Dec run. SatChecker: 1,147 objects fetched in 1,147 calls (no retries,
none failed); 318,520 rows for 1,114 objects, 11 files, 23.7 MB, none of its objects in the 16 Dec fill.

## D-105 The List tab on AG Grid Community, with an export sheet and phone cards
**Status:** Proposed, 2026-12-17 (built in roadmap 2.4 to the owner's 13 Dec 2026 picks: export B "as a sheet", phone
cards). Amends D-063. **Component:** the tracker's List tab (`viz_table.py`, `callback_table.py`,
`app/core/list_view.py`, `assets/14_list.js`, `14_list.css`), `app/core/list_download.py`. Record:
[D-105](decisions/D-105-list-tab-ag-grid.md).

**Context.** `dash_table.DataTable` is deprecated (Dash 3.3), paged in 20s, with no column filters. The CSP is
enforced without `unsafe-eval` (D-041); 512 MB per dyno (D-069); AGPL-3.0.

**Decision.** AG Grid Community only (`dash-ag-grid` 34.3.0): virtual scroll, sorting, pinned Name; the filters
("Show (any of)", "Contains", "From / To") and the Columns panel are our own components. Named grid functions and the
theming API with the site's tokens, so the CSP holds. Search (name, NORAD id, owner, constellation) and column filters
run in the browser; `list_view` applies the same written rules on the server, so the export's "As filtered" holds
exactly the rows shown. The export sheet posts the panel's spec, the list's state and the list's position time to
D-063's route: rows "As filtered" or "Whole list" (D-063's rows), columns "As shown" (contract names; heights and
positions as shown, at the list's time) or "Every field"; a preview route shows the file's first lines. File name
`sattrack-objects-YYYY-MM-DD-HHMMutc.csv`. Phones: a card per object, Sort… in the menu. A row opens the object on the
globe.

**Rejected.** Enterprise (licence); keeping DataTable; a hand-written list; the grid's browser CSV export (a second
format without the notes).

**Consequences.** D-063's format gains two optional layouts and a new file name; the rules live in Python and
JavaScript (an E2E test compares the file with the grid); 0.41 MB more per worker; `dash_table` is no longer used.
**18 Dec 2026, owner:** the operator is searched too; yes to the file name with the time and to "As shown"; "Whole
list" keeps the objects without a position and the sheet says how many; the grid's script loads only when the List
tab opens (`app/core/lazy_grid.py`: taken out of every page, added by a clientside callback; rows through a store, so
no callback names the grid), about 323 KB less script on the home and Events pages, CSP unchanged.

**Evidence.** 17 Dec 2026 snapshot (32,648 objects): 16,583 rows in the grid; headless Chromium at 1366/390/360 px
with no console or CSP errors; bundle 1,174 KB (315 KB gzip), Enterprise chunk never requested. Not measured on the
dyno.

## D-106 Orbit history and manoeuvres, as built: monthly derived products, a pipeline stage, held-back routes
**Status:** Accepted, 2026-12-19 (owner; choice 7 changed, earlier-years calibration and unknown types deferred to
#200). Builds D-102 (Accepted) with D-092's accepted thresholds; supersedes nothing.
Record: [D-106](decisions/D-106-orbit-history-data-build.md). Roadmap 7.3, 7.20.

**Decision.** (1) Write-once monthly products under `orbit_history/_derived/`: daily summary, per-object
noise over the trailing 365 days, the month's payload manoeuvre events. (2) Each 6-hourly run rebuilds the 128
recent blocks and the recent-manoeuvres file; a separate monthly workflow (`orbit-history-monthly.yml`, owner
18 Dec 2026; a monthly EventBridge rule approved, applied after merge) builds the closed month's derived files and
every frozen file. (3) The state script publishes `app/history/` with `index.json` last; the app keys its 8 MB cache
by the index's build stamps. (4) Recent manoeuvres live beside the history files, not in `app/current.json`. (5) The
6-hourly stage is on from the merge (owner, 19 Dec 2026; its S3 reads happen before the long run, and it needs
`s3:GetObject` on `app/history/index.json`), and the routes answer 404 (`SATTRACK_ORBIT_CHANGES`) until the pages
ship (#196). (6) Which bands show in which years comes from the tables: LEO from 2004, MEO and GEO never, HEO only
in years whose measured precision reaches 90%; before 2004 a band shows only in a measured year at 90% on at least
100 held-out objects, and the table has none yet, so no manoeuvre before 2004 is shown (height history is);
calibrating 1959-2003 and counting unknown types as non-payloads is #200. (7) The page states each shown band's
measured rate for the year from the committed per-year table: LEO < 650 km keeps k = 200 and states 0.120 false
alarms per object-year and 94% precision in 2026 (D-092: 0.062, 97%; the difference is re-entered decaying debris now
in the held-out sample). D-092 is unchanged.

**Why.** D-102's design within 512 MB, without a twelve-month read every 6 hours, and nothing public before the pages.

**Rejected.** Recent manoeuvres in the app pointer (would load held-back data at start-up); per-run noise from two
months of sets (departs from D-092's 365 days).

**Consequences.** The one-off bootstrap's files (1,110, 3.83 GB) were uploaded create-only on 19 Dec 2026; both
parts report "skipped" until the monthly workflow has published its first build. Scheduling the monthly workflow is
an EventBridge change, the index read an IAM change (both proposed in #195), turning the routes on a Heroku config
change.

**Evidence.** Measured 18 Dec 2026 on the local store: a run's recent products in about 16 s at 466 MB peak; the
monthly noise table in 138 s at 548 MB. Details in the record.

## D-107 Events > Orbit changes pages: trails from the tracker's element sets, history on demand
**Status:** Proposed, 2026-12-18. Builds the owner's round 23-24 designs on D-102 and D-106.
Record: [D-107](decisions/D-107-orbit-changes-pages.md). Roadmap 7.3, 7.20.

**Decision (proposed).** Recent manoeuvres draws each satellite's trail in the browser from the tracker's own element
sets (`/data/objects.json`, satellite.js): a dot where it is now, a trail behind it whose length shows the size of
the change and whose opacity shows its age. "How long ago" counts from the file's `generated_at`. Orbit history
fetches one satellite's history when opened, at `/events/orbit-history/<id>`. The shells' busy heights are computed
from the current element sets, not typed in, and drawn only inside the drawn range; every line is named (a key
takes any name the drawing has no room for), with a tooltip on each, and Orbit history adds a date slider over the
chart's span, its range covering every height the slider can reach; its buttons step through manoeuvres, gradual
changes and steady spells (within ±2 km for at least 7 days), and the busy heights' names never move (19 Dec 2026). Pages and menu
entry exist only with `SATTRACK_ORBIT_CHANGES=1`.
Both height charts shade gradual climbs and descents (owner's pick, 19 Dec 2026, round 3 "E") with faint amber bands,
details on tap, hover or focus, no text on the chart. The rule runs in the browser on the daily mean heights the
history route returns, separate from manoeuvre detection: over 3 days the height moves at least 0.5 km a day; such days
at most 3 days apart join; a stretch of at least 5 days and 10 km net is kept; same-direction stretches less than 8
days apart merge.

**Why.** No new data or server memory; the same positions as the tracker; nothing unverified on the page.

**Rejected.** Positions in the recent-manoeuvres file (stale between runs, a contract change); trails at the place of
the manoeuvre (needs old element sets; the owner asked for when and how much).

**Consequences.** A cold visit fetches the objects file (about 2.2 MB). Satellites no longer in the catalogue get no
trail but stay in the table.

**Evidence.** Local preview on real data, 18 Dec 2026: 790 manoeuvres in the last 7 days, 697 trails drawn, no
console errors at desktop and phone sizes.

## D-108 The Events pages live under /events/; the old /explore/ addresses redirect permanently
**Status:** Accepted, 2026-12-19 (owner: "Move to /events/, redirect old"). Moves the addresses of D-075, D-077 and
the close-pass page (design round 19); nothing else in those decisions changes. Menu bullet for `/events/reentries`
superseded by D-115 (22 Dec 2026). **Component:** the router
(`app/callbacks/callback_navbar.py` `EVENT_VIEWS`, `moved_to`, `view_key`, `section_for`; `run_app.py`), the links
that name these pages. Record: [D-108](decisions/D-108-events-urls.md).

**Context.** Re-entries began as an Explore view (`/explore/reentries`, D-075) and its forecast parts were added under
it (D-077); Close passes followed the same pattern. The 12 Dec 2026 menu put the dated records in an Events menu, so
the addresses no longer matched the menus. Orbit changes (#196) is built straight on `/events/`.

**Decision.** `/explore/reentries[/...]` → `/events/reentries[/...]` (overview, `soon`, `soon/<SATCAT number>`,
`history`) and `/explore/close-passes` → `/events/close-passes`. The old addresses answer, before Dash renders, with a
permanent redirect: 301 for GET and HEAD, 308 for any other method (as D-074), keeping the rest of the path, a trailing
slash and the query string as sent; the browser keeps the `#hash`. Plain HTTP goes to HTTPS first. Every in-app link
(menus, home cards, Explore cards and links, FAQ, sitemap) names the new address. Re-entries in numbers keeps its place
in the Explore menu (12 Dec 2026) at `/events/reentries`, so that address lights Explore; the others light Events. The
fragment endpoints (`/explore/fragment/...`) are internal and stay.

**Rejected.** Leave the addresses as they are (menus and addresses disagree, and every new Events page would have to
choose); only new Events pages under `/events/` (two schemes side by side for the same menu); a client-side redirect
in Dash (search engines and link previews see a 200 page at the old address, and the page draws twice).

**Consequences.** Old links and search-engine entries keep working through one redirect; a test fails if any rendered
page, fragment, the sitemap or a shipped source file names an old address. The redirect stays as long as old links
may be around (no end date). New Events pages go under `/events/` and add their key to `EVENT_VIEWS`.

**Evidence.** 19 Dec 2026, local run on the sample data: each old address 301 to the new one with its sub-path and
query; each new address 200; headless Chromium lands on the new address with the query and hash
(`tests/app/test_events_urls.py`, `tests/e2e/test_explore_forecasts.py`, `tests/e2e/test_close_passes.py`).

## D-109 Explore pages get Now and Over time tabs; Now keeps today's pictures, cleaned up
**Status:** Accepted, 2026-12-22 (owner's picks in the Explore and History mock rounds, 21 and 22 Dec 2026).
**Component:** the Explore layout and renderers (`app/core/explore_render.py`, `app/core/explore_data.py`), the
History landing page, the `history_yearly` and `history_summary` datasets (#208, #209).
Record: [D-109](decisions/D-109-explore-now-and-over-time.md).

**Context.** The site's narrative (20 Dec 2026) is the lifecycle of everything in orbit and the growth of humanity's
footprint in space since 1957, for casual and specialist readers. The nine Explore pages show only what is up now.

**Decision.** Every Explore view page gets a finding sentence, two tabs (Now, Over time) and a Data button that opens
the rows behind the page (the tracker list with filters set; later the data workbench). The landing is the lifecycle
page from History round 3. Amended 22 Dec 2026: the Data button stays hidden until the data workbench ships (owner). Amended 24 Dec 2026
(v2.35.0, owner's go-ahead): shown again as "Get this data", opening the Data section page of the dataset behind
the page with its filter chosen (D-122, D-124); on Over time it opens the yearly history.
Over time uses the History round 6 style, counts countries by owner at launch, and dates
debris from its break-up. Now keeps today's pictures with a common clean-up (finding titles, one figures strip,
legend in the panel header, one-line caption plus "How this is counted", normal-case names, hover on every mark), with
three changes: Countries becomes four small maps (one per kind) above today's owner squares card; Operators becomes a
dot field with operator-kind counts; Orbits' all-objects card becomes grouped bars. Page-by-page detail in the record.

**Rejected.** A now/all-time toggle on each chart (then and now never side by side); three tabs with the data as the
third (a tab that leaves the page); new pictures for every Now page (round 2: they lost information today's carry);
filled-country bands or stripes, spike maps, grids of marks and dot maps for Countries; the round 7 Over time restyles.

**Consequences.** Build in PRs: Now clean-up and tab shell first, then the landing, then Over time one page per PR.
Finding sentences are computed from the data. E2E covers both tabs and the Data button on every page.

**Evidence.** Mock pages built on the live data of 20 and 21 Dec 2026, checked headless at 1280 and 390 px with no
script errors; figures checked against `build_explore` on that data (links in the record).

## D-110 CI judges the main-thread frame budget on the median of at least 120 frames
**Status:** Accepted, 2026-12-22 (owner approved). Supersedes in part D-027 (how CI measures "main thread ≤ 5 ms a
frame"; the limit and the laptop release checks stand). **Component:** the viewer's CI budget check
(`tests/e2e/test_viewer.py::test_budget_full_catalogue`). Record:
[D-110](decisions/D-110-frame-budget-median-of-120-frames.md).

**Context.** The check took the mean main-thread time a frame over a fixed 8 s (payloads) and 5 s (space junk mode).
In request-render mode (D-052) on CI's software WebGL that is about 38 frames, so one or two slow frames on a shared
runner pushed the mean past 5 ms now and then, with no change to the viewer.

**Decision.** CI measures each view over at least 120 drawn frames (waiting for them, up to 120 s, instead of a fixed
wait), keeps the 5 ms limit and judges it on the median frame, and reports the median, the slowest frame and the mean
with the frame count in the measurement output. The slowest frame is reported, not limited. The test asserts at least
120 frames were measured (was 10).

**Why.** A median over 120 frames is not moved by a single slow frame, while a real regression moves the typical
frame and still fails; reporting the slowest frame keeps the tail visible.

**Rejected.** A longer mean (still pulled by outliers); a higher CI limit (weakens D-027); retrying the test (hides
regressions too); a 90th-percentile limit (12 frames decide it at 120: as noisy as before on software WebGL).

**Consequences.** The test takes about 40–50 s longer on CI (within the 300 s per-test limit). A regression only in
rare frames shows in the slowest-frame figure, not as a failure. Raising the 5 ms budget still needs a decision.

**Evidence.** CI 22 Dec 2026 (run 50965293697): 38 frames in 8 s, 209 ms a frame. Local, 22 Dec 2026, software
WebGL: payloads median 1.90 ms, slowest 4.70 ms over 120 frames; space junk mode median 2.30 ms, slowest 5.30 ms.

## D-111 Close-pass history: every prediction kept, the previous day re-screened with newer element sets
**Status:** Accepted, 2026-12-22 (owner: route B; then "For close passes. Agree with all except 8 - 48 hours recovery
time instead of 24." and "For predicted vs. rescreened - keep the badge/indicator light as i dont want there to be
too much visual bloat"). Record only; the build follows in two PRs (pipeline, then the page after a mock round). **Component:** `pipeline/run_pipeline.py` stage 4a and a new re-screen stage, `pipeline/scripts/screen_close_passes.py`,
warehouse schema `screen`, the `close_passes` dataset, new day files under `app/close_passes/history/` and an index
dataset, `infra/state/sattrack_state.py`, Events > Close passes. Record: [D-111](decisions/D-111-close-pass-history.md).
Builds on D-097, D-098, D-099, D-087, D-102, D-106.

**Context.** Each run replaces the stored screen (D-098), so past passes vanish and are never looked at again. The owner
(22 Dec 2026): "Close pass history - preference is B. So each run does a rescreen of the previous day (or 6 hours from
last run - i.e. covers the newest "historic" orbital data). Distinction is always - any pass in the future calculated
as of the last TLE pull should be clearly flagged as a prediction (even if time has now passed). And then any pass
calculated as part of a rescreen should be flagged as such (however, caveat being TLEs are extracted every 6 hours - so
there could have been a more precise TLE that shows the actual pass and/or element sets from operators)".

**Decision.** Each run appends its forward passes to `screen.close_pass_prediction`, labelled predicted with the GP
pull time; the last prediction before a pass is the one shown. A new stage re-screens, once per moment, the span from
where the last re-screen ended to 18 hours before the run (normally 6 hours; catch-up up to 48 hours (owner), run as
24-hour sub-windows oldest first, older spans recorded as gaps), with each object's earliest stored element set dated after the span (no new Space-Track request),
plus a re-check of predicted passes it no longer finds under 1 km; stored append-only, labelled re-screened with the
epochs used. Prediction and re-screen pair on the same two objects within 600 s; neither is overwritten. Warehouse
tables kept 92 days (about 110 MB, estimated); published as one file per UTC day (about 0.32 MB Brotli) served on
demand through a 4 MB per-worker cache, with a small index dataset that is never dropped once published. Own budget:
20 minutes screen, 25 minutes process (raised from the proposed 10 / 12.5 for the 48-hour catch-up, about 11 minutes);
about 1.5 to 2 minutes a normal run, worst-case job under about 60 minutes against the 120-minute timeout.
The page shows Predicted / Re-screened as a light badge or indicator: no extra columns or panels. Fail closed in one transaction; deterministic.

**Why.** At run time no object's newest element set is dated within the last 5.5 hours (22 Dec 2026, 29,958 objects),
so re-screening the last 6 hours only re-predicts; 18 to 24 hours after a pass, 75 to 83% of objects have a set dated
after it. One slice per run gets that for a quarter of a full re-screen's cost.

**Rejected.** Re-screening the 6 hours since the last run (no set post-dates those passes); the whole previous
day every run (4x the cost and rows for the same final data); predictions only (no feedback); re-screening only pairs
with newer sets (kept as a flag instead); the newest set rather than the earliest after the span (carries later
manoeuvres back).

**Evidence.** Runner: 24-hour screen at most 314 s (live envelope, run of 22 Dec 15:18 UTC); job median 5.6 min before
the screen, 9.4 min after (`gh run list`); one screen 1,226 passes, 166,395 B Brotli. Laptop: 301 s (D-098). The owner's
answers are in the record's decisions log.

**As built (23 Dec 2026, PR 1: pipeline).** As accepted, plus two tables (`screen.close_pass_prediction_run`,
`screen.close_pass_history_day`, the never-deleted index state), day files built before the swap by their own stage,
and run rows kept for skipped and budget-failed re-screens (the two-failures rule reads them). Measured on the laptop
(2 workers, 29,888 objects): 6-hour slice 76 s, 24-hour sub-window 354 s; 92 days about +85 MB; one day 193 KB
Brotli. A day file that fails its check holds back only the history (the pointer keeps the previous index; the
next good run republishes what S3 lacks), owner 23 Dec 2026; the route is public from merge. Detail in the
record's "As built" section.

**Amended (owner, 23 Dec 2026): "backfill from 16 Nov, plus predictions since 18 Dec".** Decision 7 changes from "none"
to a one-off backfill (`close-pass-backfill.yml`): predictions since 18 Dec recovered from earlier published versions,
and re-screens labelled "re-screened (backfill)" of every day from 16 Nov to where the scheduled re-screen began.
Detail in the record's "Backfill (owner, 23 Dec 2026)" section.

## D-112 /events is the Events page: one card per kind of event
**Status:** Accepted, 2026-12-22 (owner: "events-entry=A", "next-card-button=events"). Fires D-108's `/events`
revisit trigger; nothing else in D-108 changes. **Component:** the router (`page_for`, `display_page`,
`create_events_layout`), the Events menu, `app/layouts/layout_events.py`, `app/core/events_entry.py`, the front page's
Next card, the sitemap. Record: [D-112](decisions/D-112-events-entry-page.md).

**Context.** D-108 left `/events` as the home page. Nothing offered the choice between Re-entries, Close passes and
Orbit changes; the front page's Next card could only send people to one of them.

**Decision.** `/events` draws a page of story cards (the front page's style), one per kind of event, each only while its
section is drawn and its data is held; with none, one plain sentence. The Events menu starts with "All events"; the
menu is lit on `/events`. The front page's Next card button reads "See all events" and opens `/events`.

**Rejected.** Leaving `/events` as the home page; two large panels with lists (option B: duplicates the sections'
lists); redirecting `/events` to one section.

**Consequences.** A new kind of event adds a card and a menu entry under the same conditions. `/events` is in the
sitemap.

**Evidence.** 22 Dec 2026: `tests/app/test_events_entry.py`, `tests/e2e/test_events_entry.py` (equal tiles on a laptop,
text inside tiles and buttons at 1280 to 360 px, every link answers).

## D-113 Sea launch sites take the country of their operator's state
**Status:** Accepted, 2026-12-22 (owner: "Launches - go with B", 22 Dec 2026).
**Component:** the launch-site country rule (`int__jsr__launch_site_states`, `int__jsr__launch_sites`; #225), and through it
`dim__launch_site`, `fct__satellite_master` and the app's launch-site country.
Record: [D-113](decisions/D-113-sea-launch-site-country.md).

**Context.** The 2026-10-25 rule (dbt migration plan §15.1, not logged here before) names a launch site's country
from the nearest GeoNames city, and "At sea" for GCAT launch cruises and remote ocean or sea sites. That put Sea
Launch (36 orbital launches) and the East China Sea zone (2) under "At sea", while Huang Hai (20), 148.8 km from
Qingdao, counted as China. GCAT's site `StateCode` gives Kiribati for Sea Launch's Kiritimati area.

**Decision.** A sea site (`site_location_method` `launch_cruise` or `at_sea`) takes the country of the state
responsible for its operator: GCAT sites `Parent`, then that org's `StateCode`. If that doesn't resolve, it takes the
site's own `StateCode`; if neither resolves, "Unknown". The state resolves to a country through
`int__xsrc__geo_state_country`. The country is then named and keyed like a land site's: the current pycountry name
for an ISO 3166-1 code, or the matched name and former-country key for an ISO 3166-3 one. So GCAT "USA" and the
nearest city's "United States" are one country. Land sites, `site_location_method` and `site_state` are unchanged.
This supersedes only the "At sea" part of the 2026-10-25 rule.

**Rejected.** A: the site's own `StateCode` (Sea Launch would become Kiribati). C: each launch's agency state (changes
the column's grain; possible later as a separate field). D: keeping "At sea" and moving Huang Hai into it (no rule
from source data catches it).

**Consequences.** New model `int__jsr__launch_site_states`, needed for the bouncer's LIN-06 and LIN-07 rules. Tests
fail if "At sea" returns, if a sea site has no country, or if one country key carries two names. 23 suborbital Soviet
AANII cruises read "Russian Federation", because GCAT keeps AANII as one RU phase. Sample app data was edited to
match.

**Evidence.** In the local 14 Dec 2026 build (no pipeline run), orbital launches by launch-site country:

| Site | Before | After |
|---|---|---|
| KLA (Sea Launch) | At sea: 36 | United States: 36 |
| ECS (East China Sea) | At sea: 2 | China: 2 |
| Country totals | United States 2,305; China 805 | United States 2,341; China 807 |

The 482 land sites are unchanged.

## D-114 Missions and operators on one page: a labelled grid of operators by kind against missions
**Status:** Accepted, 2026-12-22 (owner's pick "B2" in the Missions and operators mock round 3). Replaces D-109's
Missions and Operators Now designs; the rest of D-109 stands. **Component:** `app/core/explore_render.py` (the Missions
page), `app/core/explore_data.py` (`mission_grid`), the router (`app/callbacks/callback_navbar.py` `MERGED_VIEWS`,
`moved_to`), the Explore menu (`app/layouts/layout_pages.py`). Record: [D-114](decisions/D-114-missions-and-operators.md).

**Context.** Missions and Operators each answered half of one question: who runs the working satellites, what kind of
operator they are, and what the satellites do. One operator (SpaceX) runs two in three working satellites and hundreds
run one to five, which defeats area-based pictures.

**Decision.** `/explore/missions` becomes "Missions and operators". Now view: a figures strip (working satellites and
their operators; the four kinds with satellites, share and operators), then a grid with mission names over the columns
(ordered by satellites; both meteorology categories as Weather; the eleven largest named, the rest as Other missions),
rows grouped by kind (6, 3, 4 and 2 named operators, then "N others" with dashed dots) and a totals row; dots of radius
3 + 17·(v / largest cell)^0.35 px coloured by kind, with figures on hover, tap and keyboard focus. One counting rule:
each operator counts, with all its working satellites, under the ownership class most of them carry (ties to the first
of commercial, civil, defence, academic), so the strip adds up to the grid's groups; a satellite with two jobs counts
in both columns. `/explore/operators` redirects permanently to `/explore/missions` (301, or 308 for other methods, as
D-108). Amended 23 Dec 2026 (owner, round 4): the summary is the total, one strip split by kind (a 1.2% minimum
sliver per kind, figures on hover, tap and focus) and four colour-edged cards leading with the share; below 1,008 px
of page width the same grid is squeezed to fit with no sideways scrolling (upright mission names, smaller dots,
wrapping names, whole-cell targets); faint grid lines at every width.

**Rejected.** A mosaic (the long tail becomes unlabelled slivers); Parallel Sets (small operators' bands are hairlines,
labels collide, hard on phones); keeping two pages; on phones, a card per operator listing its jobs (round 4 A) and
a sideways-scrolling grid (the first build); a hundred-square waffle for the summary (round 4 S1).

**Consequences.** One fewer Explore page; the Operators dot field and list and the Missions lead card and tiles go. Per
kind counts follow the operator, not each satellite's own class. A browser test fails if any text in the strip or grid
overflows its box at 1440 to 320 px.

**Evidence.** Live data of 22 Dec 2026: Commercial 434 operators / 14,711 satellites, Civil 102 / 910, Defence 59 / 735,
Academic and non-profit 160 / 273, adding up to 16,629 working satellites. Tests: `tests/app/test_explore.py`,
`tests/e2e/test_explore_missions_operators.py`.

## D-115 Every page under /events/ is an Events page; Re-entries on /events opens the dated pages
**Status:** Accepted, 2026-12-22 (owner: "its odd that clicking on reentries take you to explore", then approved the
fix). Supersedes D-108's menu bullet ("`/events/reentries` lights Explore"); the rest of D-108 stands. **Component:**
`section_for`, the Events pages' crumbs, `app/core/explore_ui.py` `page`, the Events page's Re-entries card. Record:
[D-115](decisions/D-115-events-pages-light-events.md).

**Context.** The Events page's Re-entries button opened Re-entries in numbers, which said "Explore / ..." and lit Explore.

**Decision.** The card's button ("See what's coming down") and figure open Coming down soon, its since-1957 row
Re-entered objects, its last-year row Re-entries in numbers. Every Events page's crumbs read "Events / ..." with
"Events" linking to `/events`, and every Events page under `/events/` lights Events, `/events/reentries` included.
Explore pages keep "Explore". Re-entries in numbers keeps its address and its place in the Explore menu.

**Rejected.** Repointing the card only (the numbers page would still say Explore); moving the numbers page back under
`/explore/` (undoes D-108).

**Evidence.** 22 Dec 2026: `tests/app/test_events_urls.py`, `tests/app/test_events_entry.py`,
`tests/e2e/test_events_entry.py`, `tests/e2e/test_journeys.py`.

## D-116 Rocket families: a brand that starts with its GCAT launch-vehicle family takes the family
**Status:** Accepted, 2026-12-22 (owner: "yes build rule D with Thor Delta as Thor"). Changes the 2026-10-25 brand rule
(dbt migration plan): its name step stays, a family step follows. **Component:** `launch_vehicle_brand`
(`helper__derive_lv_brand`, `helper__derive_lv_family_brand`, `int__jsr__launch_vehicles`, `int__jsr__launch_events`),
so `history_yearly`, `objects`, `satcat_tle.csv` and the Launch vehicle filter. Record:
[D-116](decisions/D-116-rocket-families-from-gcat-lv-family.md).

**Context.** The name rule kept 9 Thor and 11 Atlas brands apart (Thor Agena, Thor Delta, Atlas Centaur, ...), hiding
that Thor led the 1960s with 264 orbital launches. GCAT's `LV_Family` is "Launch vehicle family - base stage"
(https://planet4589.org/space/gcat/web/lvs/lv/index.html); its families page groups "launch vehicles into families based
on their first stage type".

**Decision.** After the name step, a brand that starts with the vehicle's own GCAT `LV_Family` (plain, case-sensitive
prefix) becomes the family: Thor Delta, Thor Agena, Thorad SLV-2G Agena → Thor; Atlas Centaur → Atlas; Mu-3S-II → Mu;
R-36O 8K69 → R-36; Vulcan Centaur → Vulcan. Other brands are kept (Delta, Soyuz, Vostok, Voskhod, Chang Zheng, Falcon).
138 orbital groups become 113.

**Rejected.** `LV_Family` as is (merges Soyuz with Vostok, Voskhod and Molniya, Delta with Thor, PSLV with GSLV; splits
Chang Zheng and Falcon; code labels); `GenericName` (undocumented, never forms Thor or Atlas); a whole-word prefix
(leaves Thorad and R-36O apart); a hand-made mapping (CLAUDE.md: no lists).

**Consequences.** The Launch vehicle filter loses the merged names after the next pipeline run; no field, header or
breakdown name changes. `tests/app_data` brand values relabelled by the same rule.

**Evidence.** 22 Dec 2026, GCAT lv.tsv and launchlog.tsv (data update 21 Dec): per-decade counts for all four options in
the record; local dbt build of the launch models on those files with all their tests passing;
`pipeline/ingestion/tests/test_launch_vehicle_brand.py`.

## D-117 CI reads the heap budget after a full garbage collection
**Status:** Accepted, 2026-12-23 (owner: "yes make the memory-check fix PR"). Supersedes in part D-027 (how CI measures
"heap ≤ 80 MB"; the limit and the laptop release checks stand). **Component:** the viewer's CI budget check
(`tests/e2e/test_viewer.py::test_budget_full_catalogue`, `heap_mb`). Record:
[D-117](decisions/D-117-heap-budget-after-garbage-collection.md).

**Context.** The check read Chromium's used JS heap straight after load, garbage included, so the figure followed the
collector's timing: the same code read 51 to 81 MB on CI (main 51.0–55.5 MB; #228, links only, 75.1 and 81.0 MB, failing
at 81.0 and passing on re-run).

**Decision.** The test asks Chromium for a full garbage collection, then reads the heap; the 80 MB limit is kept.

**Why.** The budget is about the memory the page keeps; uncollected garbage made the check fail at random.

**Rejected.** A median of readings (still reads collector timing); a higher CI limit (weakens D-027); retrying the test
(hides regressions too).

**Evidence.** 23 Dec 2026: heap readings from the CI logs of main's last five merges and of #213's, #218's and #228's PR
runs (table in the record); readings after the change in the PR.

## D-118 Upcoming launches come from Launch Library 2, a third recorded exception, credited; past launches stay GCAT and Space-Track
**Status:** Accepted, 2026-12-23 (owner's picks: "source=B", "exception=yes", "permission=go", "key=free",
"horizon=30+later", "layout=B", "payload=show", "crosscheck=later"). Fires D-112's "fourth kind of event" trigger, answered
by layout B. **Component:** a new pipeline ingestion step and dataset, the Events page, a new page `/events/launches`,
CLAUDE.md "Security and data". Record: [D-118](decisions/D-118-upcoming-launches-source.md).

**Context.** The owner wants upcoming launches as a companion to Events. No original publisher issues a world launch
schedule: providers publish their own (most as web pages), China and Russia publish none, and the lists that cover every
launch are compiled by others. CLAUDE.md allows only original publishers unless an exception is recorded.

**Decision.** Upcoming launches from The Space Devs' Launch Library 2 (API 2.3.0, `launches/upcoming`), fetched only by
the pipeline, one request per run on the free tier, no retry, last good data kept on any failure; upcoming launches only;
credited "Upcoming launches: Launch Library 2 (The Space Devs)" with the fetch time wherever shown. `/events` gets a
full-width Coming up strip above its three cards; `/events/launches` lists the next 30 days by day and later launches
grouped by month, quarter, half and fiscal year; times only as exact as LL2's `net_precision`; LL2's status in plain words;
"Unknown Payload" launches listed as "payload not announced".

**Rejected.** A composite of providers' pages and hazard notices (at most 9 of next month's 14 launches, none for China or
Russia, six or more scrapers); a hybrid with provider cross-checks (kept as a revisit trigger); not doing it.

**Consequences.** CLAUDE.md records the third exception. Permission rests on "The whole database is open to everyone, for
free" with no published licence; if The Space Devs object, the strip and page are switched off.

**Evidence.** 23 Dec 2026: LL2 listed 14 launches in the next 30 days and 471 upcoming; its 27 November 2026 launches
matched GCAT's 27 orbital launches one for one; providers' own sites covered at most 9 of the 14 (2 confirmed that day);
thespacedevs.com/llapi and the LL2 FAQ read for limits and terms.

## D-119 The close-pass error bench measures sets run backwards, so re-screened passes get a measured ±
**Status:** Accepted, 2026-12-23 (#235; owner, 23 Dec 2026: "Extend the error bench", then (1) "D119 accepted"; (2) "Yes - stay at today's figures" (forward cells kept until the yearly refresh); (3) re-screen ± worded "measured for re-screens" and the new buckets listed in the contract, in the D-111 page PR, "but minimise visual clutter. There should be an indicator but it shouldnt dominate"). Amends D-099; serves D-111. Revisit: the yearly refresh re-measures the forward cells.
**Component:** `pipeline/scripts/analysis/prediction_error.py`, `pipeline/reference/prediction_error.csv`,
`pipeline/scripts/close_pass_error.py`. Record: [D-119](decisions/D-119-close-pass-error-backward.md).

**Context.** D-111's re-screens run, per object, the earliest set dated after the slice's end back to the pass: a
negative age, which D-099's forward-only table did not cover, so re-screened passes had no ±.

**Decision.** Bench method 2: forward unchanged; backward, each sampled set run back to the nearest earlier set in each
"hours after" bucket (`after_0_6`, `after_6_12`, `after_12_24`, `after_24_48`, `after_48_72`), same classes, bands,
percentiles and minimum cell. The lookup takes the bucket from the signed age. Table
`m2-spacetrack_gp-vs-spacetrack_gp_at_epoch-2025-o250-s60`: method 1's 156 forward cells as committed, 110 backward.

**Why.** A measured figure for the re-screen's own case, from the same data and method; forward cells kept so the live
screen's ± does not move.

**Rejected.** The forward figure at the same hours (1.5-5 times too wide for most objects at 12-24 h); "–" on
re-screens (owner); the forward 0-6 h figure for every later set (not measured for the case); re-measuring the forward
cells now (left for the yearly refresh).

**Evidence.** 23 Dec 2026, 2025 store, 5,007 objects sampled: 756,627 backward comparisons, 280 s for both directions.
95th percentile at 12-24 h, forward / backward: debris 650-1,000 km 2.29 / 0.62 km; rocket bodies 650-1,000 km 0.36 /
0.25 km; working satellites 450-650 km 5.8 / 1.8 km; Starlink 450-650 km 26 / 14 km; Starlink under 450 km 140 / 93 km.

## D-120 The Fleets section: /fleets and a server-written page per fleet, GCAT's count everywhere
**Status:** Accepted for the owner's decisions, 2026-12-23 (mock round "Fleet dashboards mocks"; owner, 23 Dec 2026:
picks `fleet1-layout: A` tabs, `fleet1-index: A` league table, `fleet1-count: B` GCAT's count with the change this year
small beside one headline figure, `fleet1-cadence: A` yearly now; Q5 own section at /fleets; Q6 every operator once
the lifecycle dataset lands; Q7 current operator with a note about the operator at launch; Q8 Galileo family Earth
orbit only (#237); Q9 now-only pages for fleets without history; Q10 server-written. Follow-ups, same day: operators
"go with (a)", by operator at launch with a note, each with a page; menu entries open the pages, "Yes, but have a see
on globe button in easy reach"; Dash pages' frame "leave for now and wait for minimalist redesign"; renames "keep old
addresses and redirect"; the three words defined from published sources). Proposed: the pipeline half of the
redirects (former names by CelesTrak group code). Revisit: the lifecycle dataset reaches the app.
**Component:** `app/core/fleet_pages.py`, `app/core/page_shell.py`, `static/pages/fleets.js`, `assets/08_fleets.css`.
Record: [D-120](decisions/D-120-fleets-section.md).

**Context.** Analysts and journalists want one address per fleet with its figures, yearly history, sources and the
series behind the chart; roadmap 7.13 and 7.16 describe that page. D-062's trigger "a second kind of server-written
page" fires.

**Decision.** `/fleets` (sortable league tables of constellations, systems and, by operator at launch, operator groups)
and `/fleets/<slug>` (slug: the name, lower case, letters and digits joined by hyphens) for each constellation and
system with a working payload, `/fleets/operator/<slug>` for each operator group; tabs Now / Over time / Data; `/fleets/<slug>.csv` for the yearly series. Headline:
GCAT's working payloads at the latest year end in `history_yearly`; the tracker's count, marked, where a fleet has no
history (a now-only page). Server-written like D-062, sharing `Shell` from `app/core/page_shell.py`. Every page names
GCAT (CC BY), CelesTrak's groups and Space-Track with the conjunction caution. Each page rendered on first request and
cached per worker. Sitemap lists them; Fleets > All fleets opens the index.

**Why.** Citable figures need one stable address, a stated source and a date; GCAT counts satellites with no public
orbit (NRO: 345 working by GCAT, 0 in the tracker), so its count is the one to cite.

**Rejected.** Dash pages (not readable by search engines and link previews); one long page (owner picked tabs); cards
for the index (owner picked a table); the tracker's count everywhere (misses satellites with no public orbit); waiting
for monthly history (owner: yearly now).

**Evidence.** 22 Dec 2026 live data: 31 fleets (19 with history), 29 operator groups; store 0.40 MB per worker with
every page cached, build 144 ms, 0.4 ms per page (tracemalloc).

**As built (current operator), 24 Dec 2026** (appended; the entry above is unchanged; the record's section of that
name has the detail). With `fleet_yearly` (#241) operators count by GCAT's current owner, with the count by operator
at launch beside it (a line on Now where they differ, a column on Data, both in the CSV); every operator it covers
(1,374 on the sample) has a page and /fleets/operator lists them all; pages and CSVs sit in a 1.5 MiB least-recently-
used cache (store at most about 4.8 MB per worker). Operator pages open the tracker through a new Operator filter
(`operator_group_name`, `?operator=`), which supersedes decision 5's "no globe button"; every fleet and operator page
has a Satellites tab (first 100 rows written by the server, the rest loaded, sorted and paged by the page script, CSV
with definitions). Later the same day (owner's answers): operators found only at launch get pages too; the Data tab gave way
to "Show as table", the chart's CSV and the citation under the chart plus one "All SatTrack data" link
(recommendation A); and the objects file gained `current_operator_group_name` (schema 6), so operator pages, their
Satellites tab and the Operator filter all go by today's operator.

**As built (24 Dec 2026, rename redirects; owner: "start the automatic rename redirects").** Decision 11's pipeline
half, automatic and with no hand list. Each fleet is keyed by the code its publisher keeps when only the name changes:
CelesTrak's `GROUP` (`celestrak:gps-ops`), GCAT's operator group code (`gcat:ONEWEB`, D-061), a seed grouping's name
(`seed:QZSS`). State between runs: one dbt incremental model, `int__xsrc__fleet_group_name_history` (delete+insert on
kind, code and name; `full_refresh: false`; dbt-bouncer MAT-06 allows exactly this model), which adds each new name
and moves each seen name's last run, never deletes; it lives in the warehouse with the enrichment unit, so a failed
unit is restored from the live file and a failed run is never promoted (fail closed). Published as a new optional
dataset `fleet_names` (one record per fleet code and name, with the current name on the record) rather than a list
inside `groupings`, because operators are not in `groupings`. The app (`app/core/fleet_redirects.py`) answers a former
name's slug with a 301 to the current page; a live page's slug is never redirected (the fleet that has a name now
wins), a fleet with no live page has no target (404), and an old slug two fleets once had goes to the most recent
holder, so every redirect is one hop. Rejected: a Python state table written after dbt (outside dbt's tests and
lineage); slugs in the history (the slug rule lives in the app, and a second copy could drift). Evidence: two simulated
runs on a copy of the 7 Dec warehouse with dbt 2.0.8 (a CelesTrak title and a GCAT phase name changed; the old names
kept as former names; `--full-refresh` left the 3,169 rows as they were); tests in
`pipeline/ingestion/tests/test_fleet_names.py`, `test_export_app_csvs.py` and `tests/app/test_fleet_pages.py`.
Full detail: the record's "As built (rename redirects)".

## D-121 Minimalist redesign, direction B: five labels and a Tools menu, one search; home, Events and tracker picks
**Status:** Accepted, 2026-12-24 (owner's minimalist mocks: round 1 direction B for the bar, home, tracker and Events;
round 2 min2-fleets=A, min2-stamp=B; on the first preview, 24 Dec: "It should go back to tools > passes (as other tools
may pop up)", "Space stations is far too hidden"). Supersedes D-059's top-bar option N2, the look refresh's menu (12 Dec
2026), D-103's home Jump to row and story cards on home, D-112's Events cards. **Component:** the top bar, footer, home,
Events page, Fleets index's Space stations card, tracker controls. Record: [D-121](decisions/D-121-minimal-top-bar.md).

**Context.** Seven labels, six drop-downs, 39 entries; three taps to any page on a phone. D-081 gave Passes a tab; the
20 Dec research argued against vague containers; ROADMAP defines a tool (takes the visitor's input, works out an answer).

**Decision.** One definition drawn by the Dash and the server pages: Tracker, Fleets, Events, History (`/explore`), Tools
(the bar's only drop-down, by ROADMAP's rule: Passes over me) and Data (`/sources`); a search that finds satellites,
fleets and pages, with ISS, Hubble, Tiangong, Starlink and Space stations as its first suggestions; "Data updated" in
the bar (hidden in full screen); six tabs on phones. Space stations always shown: pinned on `/fleets`, first in search,
its switch at the top of the tracker's Filter panel (already in the filter spec). Home: hero with one button and one row of
four linked figures. Events: one list of equal rows, Upcoming launches first (always shown). Tracker: the rail and key stay top left (the
first build's Show chip withdrawn, owner 24 Dec), one time chip bottom centre, a slim column top right with More (zoom, reset, Sources). Site info in
the footer. No address moves.

**Rejected.** Keeping the menus; option A's six plain labels; Passes inside Events (the owner found it buried).

**Evidence.** 24 Dec 2026: `tests/app/test_top_bar.py`, `tests/app/test_callback_navbar.py`, `tests/app/test_fleet_pages.py`,
`tests/e2e/test_top_bar.py`, `tests/e2e/test_production_controls.py`.

## D-122 Dated data copies and the open JSON API under /data/v1
**Status:** Accepted, 2026-12-24 (owner's picks, review page round 1: q1 B "hold the whole API until CelesTrak's usage
policy has been read"; q2 A the file's own dataset names; q3 A cite the run address, 410 to the day copy after 7 days;
q4 A 30 days' notice for breaking changes; q5 A keep Brotli and gzip; q6 A backfill the 30-day versions once as "before
v1" day copies, an owner-run admin step, oldest day lost first (25 Nov goes about 25 Dec 2026); q7 A go for the 7-day
lifecycle rule when the build PR proposes it; with the data workbench answers of 23 Dec 2026). CelesTrak's usage policy
was read the same day ("by Dr. T.S. Kelso, 2026 May 15, Updated 2026 Nov 16"): an access policy only, silent on
republishing, attribution and commercial use, so q1's hold is lifted and v1 carries CelesTrak's names with its credit.
Revisit: the policy changes to address redistribution; Heroku bandwidth over 500 GB a month or the download cap refusing over 1 %
of requests (move to CloudFront).
**Component:** `infra/state/sattrack_state.py`, `pipeline/scripts/export_app_csvs.py`, `app/core/data_files.py` and a
new `/data/v1` route module, `app/contracts/`, `infra/aws/sattrack-core.yaml` (one lifecycle rule).
Record: [D-122](decisions/D-122-dated-data-copies-and-api.md).
**Amended 2026-12-24** (owner: "Yes - drop the 7 day rule"): every copy is kept for good, with no lifecycle rule and no 410. This reverses q3's 410 and q7. The index the app holds lists the last 31 days and names one month file per older month. See the record's amendment section.

**Context.** The owner wants citable, downloadable data. The pointer and S3 versions (D-069) keep superseded files only
30 days (`RollbackDays`, shared with the warehouse) and give them no address, so dated copies must be real objects.

**Decision.** Copies as S3 objects under `app/copies/v1/runs/` (expire after 7 days by a lifecycle rule) and
`app/copies/v1/kept/` (the day's first run; never expire), both encodings, written create-only by the publish step
before the pointer; a copy failure holds back only the copies (D-111's pattern). An index dataset in the pointer maps
`/data/v1/{dataset}/latest|runs|daily|monthly` addresses to keys. The app serves `latest` from memory (same bytes as
`/data/<name>.json`, which stays) and streams dated copies from S3 with `If-Match` on the recorded ETag, immutable
caching, a per-worker download cap and `robots.txt`; addresses use each file's own dataset name. Each envelope gains `citation` and `citation_url` (its run address;
a run past 7 days answers 410 naming the day copy). CloudFront is the agreed path if load triggers fire.

**Why.** No IAM change (the pipeline writes and the app reads `app/*`), the bucket stays private, addresses stay on
`www.sattrackapp.com` so a later CDN is a redirect, and the copies are the export's own bytes (no extra compression).

**Rejected.** S3 versions as copies (expire, no address); dyno disk or memory; a public bucket; committing data; a
Lambda or second workflow as writer (a second actor); presigned links (D-012); Object Lock (irreversible settings).

**Evidence.** 24 Dec 2026, live run of 22 Dec: one run's copies 7.6 MB (Brotli + gzip), one day copy 13.5 MB (with Full
history), 4.9 GB a year kept, about $0.12 a month after a year and $0.60 after five at S3 Standard; publish adds 16 to
18 PUTs a run (est. 1 to 3 s, not measured on the runner). Heroku soft limit 2 TB a month; uncompressed bodies are the
risk (33 MB `objects`, 139 MB Full history). CelesTrak's usage policy (`celestrak.org/usage-policy.php`, read 24 Dec 2026)
asks for compressed CSV requests, one download per update and a stop on any non-200; the pipeline already does all
three.

## D-124 Data downloads as URLs, organised by intent
**Status:** Accepted, 2026-12-24 (owner: "Yes - should go in as URLs", on two intents: one satellite, where a specific
link per satellite "is generally the expectation", and a group of satellites; round 5 picks dw5-sat B, a "Get this
satellite's data" button under the title, and dw5-group B, "Your link" at the top of the side panel). Filter names
(the columns' own) are provisional: the owner has not answered that question.
**Component:** `app/core/data_api.py` (`/data/v1`), `app/core/data_pages.py`, `app/core/list_download.py`,
`app/core/fleet_pages.py`, the satellite pages.
Record: [D-124](decisions/D-124-data-downloads-as-urls-by-intent.md).

**Decision.** One satellite at `/data/v1/objects/{satcat_id}.json|csv` (catalogue and detail fields, each
dataset's record kept whole in JSON), with D-122's dated forms. Fleets and operators at
`/data/v1/fleets/{slug}/satellites.json|csv` and `/data/v1/fleets/operator/{slug}/satellites.json|csv`. Any other group
as query filters on the dataset's address by the fields' own names (the tracker's filterable fields), exact match,
repeat a name for either, unknown names or values answer 400 with a plain message, fixed column order. Pages show
"Your link" and "Get this satellite's data". Object details stops being a separate dataset in the Data section (its
`/data/v1` addresses stay). No upcoming-launches dataset (D-118).

**Rejected.** Filters in a POST body (not linkable, citable or cacheable; the tracker's export keeps it for long
specs); static files per satellite (tens of thousands of files a run); short filter aliases (a second set of names).

**Evidence.** 22 Dec data, one loaded app process: one satellite 6 ms, Starlink 11,136 rows 35 ms, working satellites
16,629 rows 59 ms, about 1 MB added at most; filtering uses only what the app already holds.


## D-125 Debris grouped by break-up, named from GCAT's Parent field
**Status:** Accepted, 2026-12-25 (owner, 24 Dec 2026: "yes, add the named break-ups in this PR").
**Component:** new mart `fct__satellite_parent` (`parent_jcat`, `parent_gcat_name`), `app__debris_breakups.sql`,
`pipeline/scripts/export_app_csvs.py`, `app/contracts/debris_breakups.schema.json`.
Record: [D-125](decisions/D-125-debris-breakups-export.md).

**Decision.** A new optional dataset `debris_breakups` (schema 1, key `["launch_cospar_id", "separation_year"]`) for
the Space junk page's break-up notes: GCAT debris (type D; components, parts released on purpose, left out) grouped by
the launch part of the international designator and the separation year (the later of launch and GCAT `SDate`, as
`history_yearly`), groups of 50 or more pieces, with pieces catalogued and still in Earth orbit. The name is the
group's most common GCAT `Parent`, by that object's GCAT satcat `Name`, else the launch's COSPAR id; the parent's
owner State at launch. A new public mart `fct__satellite_parent` carries GCAT `Parent` and the parent's satcat name
(not on the lifecycle mart, whose every column Full history publishes).

**Why.** Grouping and names by rule from GCAT alone (no hand-kept list, no general knowledge); the satcat name
because GCAT's current catalogue renames a broken parent ("FY-1C main debris").

**Rejected.** The parent's current name; the launch's piece A name (wrong for stage break-ups); stripping "main
debris" from names; a hand-kept list; grouping by parent alone (splits secondary fragments); counting components.

**Evidence.** 27 Nov 2026 GCAT files: 87 groups; Feng Yun 1C 2007 3,572, Kosmos-1408 2021 1,805, Kosmos-2251 2009
1,722, CZ-6A Y2 2022 800, Pegasus F05 1996 754, CZ-6A Y21 2024 705, Iridium 33 2009 680, matching the owner's counts
from the 22 Dec lifecycle file; every standard-catalogue debris object has a GCAT Parent.


## D-126 Amateur radio: frequencies from SatNOGS DB, a fourth recorded exception; "last heard" from AMSAT's reports
**Status:** Accepted, 2026-12-26 (owner: yes to all six questions in the record). **Component:** new pipeline ingestion
for SatNOGS DB and AMSAT, CelesTrak's `amateur` group, new feature datasets, satellite pages, Passes, the Sources page,
CLAUDE.md "Security and data". Record: [D-126](decisions/D-126-amateur-radio-sources.md).

**Context.** Amateur radio operators are the next audience. They ask which satellites are working and on what
frequency, and SatTrack publishes neither. SatNOGS DB is a volunteer catalogue, not the original publisher, so it needs
an exception; AMSAT collects its own reports and does not.

**Decision.** Frequencies from SatNOGS DB for amateur satellites only, in their own CC BY-SA 4.0 dataset, credited, with
each entry's edit date. "Last heard" from AMSAT's reports, once per pipeline run, as counts and times only. The
operator's name leads ("SO-50 (SAUDISAT 1C)"), from CelesTrak's `amateur` group and AMSAT. RS-44 stays a rocket body,
with "carries a working radio payload". No GEO or commercial frequencies. The first release comes before the wider
search work.

**Rejected.** AMSAT's and IARU's frequency pages (no reuse terms that allow it; linked instead); JE9PEL's list
(copyright, no reuse terms found); reports without frequencies.

**Evidence.** 26 Dec 2026: 183 amateur satellites in SatTrack have an active frequency entry; 18 of 20 AMSAT listings
match SatNOGS; matching by catalogue number keeps 89% of AMSAT's 6,591 reports in 30 days; only 11 of 416 active GEO
satellites have an active entry.

## D-127 Missions and operators: the summary says what for, the grid says who
**Status:** Accepted, 2026-12-26 (owner's pick "G", round 3, with notes). Replaces D-114's summary (S2) and totals row.
**Component:** the Missions page's Now view (`app/core/explore_render.py`, `explore_data.mission_grid`,
`assets/08_explore_more.css`). Record: [D-127](decisions/D-127-missions-summary-what-then-who.md).

**Decision.** The summary's strip and cards split the working satellites by mission: the seven largest, then the rest
together. The split by kind of operator is only in the grid's group headings, as bands in the kind's colour with its
share. The grid's totals row is removed. Mission colours never reuse an operator kind's colour. The Over time tab has a
switch, By mission or By operator type, showing one set of charts at a time.

**Why.** The page gave the operator split twice and buried the mission mix in small grey totals.

**Rejected.** A second strip and cards under the first (duplication, clashing colours); moving the totals row to the
top of the grid (its dot scale understates how far communications leads); neutral grey blocks (too little colour).

## D-128 Radio: the amateur answer first, every recorded signal underneath
**Status:** Accepted, 2026-12-26 (owner). Replaces D-126's "amateur satellites only", "no GEO or commercial frequencies" and
"Doppler follows". **Component:** the radio datasets, satellite pages, the amateur radio page, Passes. Record:
[D-128](decisions/D-128-radio-scope-every-signal.md).

**Decision.** Publish every active signal SatNOGS DB records for every satellite tracked, in two groups by rule: amateur
(labelled Amateur, or Unknown inside an allocated amateur-satellite band) and other signals. The amateur answer comes
first; the rest is one tap down. Flagged entries are shown with a label. Doppler and "overhead now" are in scope.

**Why.** satellitemap already shows every signal and Orbital Radar already gives Doppler. SatTrack wins on accessibility: a
simple entry point with full depth beneath it, never a smaller scope for ease of deployment.

**Rejected.** Amateur-labelled entries only (SO-50 and FO-29 blank); one mixed list (41 entries on the ISS); other signals
only on amateur satellites (687 of 2,340 signals).

## D-129 The front page: the live globe tells the stories
**Status:** Accepted, 2026-12-27 (owner). Replaces D-103's hero layout, Cesium globe and choice of satellites, and D-121's
story cards on the front page. **Component:** the front page, its dataset, the `launches_upcoming` export. Record:
[D-129](decisions/D-129-front-page-stories-on-the-globe.md).

**Decision.** The globe turns to one of eight stories in four sections (Right now, Coming up, Near you, So far), by
scrolling or by choosing; each is a heading, a sentence or two and one link, from the data at the time. The page draws every
tracked object with a small WebGL globe of its own instead of Cesium. The launches export gains the pad's position.

**Why.** The globe was the page's strongest visual and answered nothing, while the cards under it read like a list.

**Rejected.** Reworked cards (still a list); choosing only (a horizontal list); scrolling only (hides the tools); keeping
Cesium here (heavy for dots, lines and labels).

## D-130 Upcoming launches: one at a time on a globe, then month by month
**Status:** Accepted, 2026-12-27 (owner). Its layout is replaced by D-135. Replaces D-118's page layout; its source, credit and 48-hour rule stand.
**Component:** `/events/launches`. Record: [D-130](decisions/D-130-launches-on-the-globe.md).

**Decision.** The next 30 days' launches one at a time over the front page's globe, then the later ones month by month beside a
globe of their own, those without a month last. The globes never turn from scrolling. A launch's path is estimated by rule from the
past year's launches from its site and says so; when there is none the page says why.

## D-131 Fleets: growth by day, as running totals
**Status:** Proposed, 2026-12-27 (the owner asked for it; awaiting their look). Changes D-120's yearly chart; the rest of D-120 stands.
**Component:** `/fleets/<slug>` Over time, dataset `fleet_daily`. Record: [D-131](decisions/D-131-fleet-growth-by-day.md).

**Decision.** One chart by day: launched so far above what is in orbit, working and not. A new optional dataset holds a record for
each day a fleet's counts changed, by `fleet_yearly`'s rules; until it is published the chart stays by year. The table and its
CSV stay by year end, and every day is in a new CSV. Dates known only to the month or year count on their first day.

## D-133 GCAT's launch list: every launch, and why the failed ones failed
**Status:** Accepted, 2026-12-28 (owner).
**Component:** pipeline, marts `fct__launch` and `fct__launch_failed_payload`. Record: [D-133](decisions/D-133-gcat-launch-list.md).

**Decision.** The pipeline also downloads GCAT's launch list, its failed-to-orbit catalog and its page of failure codes. One mart has a
row per launch with its outcome and cause in GCAT's own words, the other a row per payload lost. No app dataset until the Launches
page is redesigned.

## D-132 Every page says what it is before any script runs
**Status:** Accepted, 2026-12-28 (owner, after seeing the preview).
**Component:** every Dash page's first HTML. Record: [D-132](decisions/D-132-words-before-scripts.md).

**Decision.** The server writes each Dash page's title, description, canonical address, preview tags and a short plain text into
the shell it already sends. The text is what everyone sees while the page loads, then it goes. Unknown addresses answer 404.
D-062's reasons against drawing a page twice still hold for whole pages; this is a few sentences beside Dash's element, not in it.

## D-134 Fleets: a full page per fleet, from a dataset of its own
**Status:** Proposed, 2026-12-28 (the owner chose the design; awaiting their look at the build). Extends D-120 and D-131.
**Component:** `/fleets/<slug>`, dataset `fleet_profiles`. Record: [D-134](decisions/D-134-fleet-profiles.md).

**Decision.** A new optional dataset holds one record per fleet with everything its page shows, worked out by the pipeline; the
sourced facts (plans, licences, dates) sit in one file, each with its address, words and date, and every run checks that file
against our own data. The step runs last and never fails the run: on a problem the last published dataset stays. The server writes every section
in words and tables and a script draws the pictures. A fleet without a record keeps the shorter page.

## D-135 Upcoming launches: one filtered list beside a globe, with every rocket's record and every failure
**Status:** Accepted, 2026-12-29 (owner). Replaces D-130's page layout; its path estimates, and D-118's source, credit and 48-hour rule, stand.
**Component:** `/events/launches`, datasets `launches_past` and `launch_records`. Record: [D-135](decisions/D-135-launches-with-records.md).

**Decision.** One list of planned launches, soonest first, filtered by purpose and rocket, beside a globe whose launch sites can be pressed. Below it,
every rocket still flying ranked by a cautious failure rate, and every failed launch since 1957 with GCAT's own words for the cause. The
pipeline publishes one optional dataset of past launches; the app works out the records from it. Without it the page is the list alone.

## D-136 SatTrack's own reference files are kept in the bucket, not in the repository
**Status:** Accepted, 2026-12-30 (the owner approved the move, the upload and the merge; the files are in the bucket). Amends D-099, D-106, D-119 and D-134.
**Component:** `pipeline/reference/files.json`, `warehouse/reference/`, dataset `fleet_facts`. Record: [D-136](decisions/D-136-own-reference-files-in-the-bucket.md).

**Decision.** The fleets' facts and two measured tables move from the repository to the private bucket. The repository keeps a pin for
each: its version and SHA-256. A run fetches the pinned version, checks it and keeps it in the warehouse; when one can't be used, the
last good copy stays and the run warns. The facts reach the site as a dataset. Keeping them in the repository (D-134) was an exception
to "no data in the repo" that the owner had not been asked about; it is closed.

## D-137 Google Analytics removed; a privacy page; a cookie-free count, off until it can save
**Status:** Proposed, 2026-12-30 (the owner approved the change; where the totals are saved is open). Replaces decision 1 of D-094 (PR #175).
**Component:** every page's head, `/privacy`, `app/core/visit_count.py`. Record: [D-137](decisions/D-137-privacy-and-visitor-count.md).

**Decision.** No page contacts another site or sets a cookie, and the old `_ga` cookies are cleared as visitors return. A server-side count of
page loads keeps daily totals only, with no address, User-Agent or hash stored or logged. It stays off until the owner picks a store; the
recommendation is write-only access to one new S3 prefix. The privacy page follows that setting.

## D-138 Re-entries: one subject with shared tabs, and a page for every re-entry
**Status:** Accepted, 2026-12-30 (the owner chose the design and approved the build from a local preview). Replaces the layouts of D-077 and D-115.
**Component:** `/events/reentries/*`, `/explore/reentries`, datasets `reentries_past`, `reentry_messages`, `reentry_objects`. Record: [D-138](decisions/D-138-reentries-one-subject.md).

**Decision.** The three re-entry pages share one set of tabs and keep their addresses. The pipeline publishes everything that came down since 1957 and 12 months
of forecast messages, so a re-entry's page outlives its forecast. A fall that Space-Track confirms counts at once and is marked until GCAT lists it.

## D-139 Google Analytics only after a yes, beside our own cookie-free count
**Status:** Accepted, 2026-12-30 (owner: "go for C"); the AWS and Heroku changes wait for their own approval. Replaces decisions 1 and 2 of D-137.
**Component:** `assets/12_analytics_choice.js`, `/privacy`, `app/core/visit_count.py`, `gunicorn.conf.py`, `infra/aws/sattrack-core.yaml`. Record: [D-139](decisions/D-139-analytics-with-consent.md).

**Decision.** A strip under the menu asks once; Google's tag is added only after "Allow", and "No thanks" deletes its cookies. Our own count covers everyone, keeps daily
totals only, and saves them to a write-only S3 prefix once it is switched on.

## D-140 US satellite filings, read from the FCC's own notices
**Status:** Accepted, 2026-12-30 (the owner chose the design and approved the merge).
**Component:** pipeline, marts `fct__fcc_application` and `fct__fcc_notice_entry`, dataset `fcc_filings`. Record: [D-140](decisions/D-140-fcc-satellite-filings.md).

**Decision.** Once a day the pipeline reads the US regulator's new document numbers in order and keeps its satellite notices: requests, decisions
and rulings since January 2026. Fixed rules read them, and the file number joins a decision to its request. A satellite count is given only
where the FCC states one for a new system; otherwise its own sentence stands alone. Changes to licences never count as new fleets. A
failure keeps what was read and holds nothing else up. One optional dataset; no page shows it yet.

## D-141 The visits dashboard is one private page the pipeline builds
**Date:** 2026-12-30 · **Status:** Accepted (owner)
**Component:** `infra/state/visits_page.py`, `infra/state/sattrack_state.py`. Record: [D-141](decisions/D-141-private-visits-dashboard.md).
The pipeline builds `reports/visits.html` in the private bucket from the site's daily totals, laid out like Google Analytics: overall views and
growth by page, sources, clicks and devices. `python infra/state/visits_page.py` builds and opens it from the newest totals.

## D-142 Count how often a few actions are used, without cookies
**Date:** 2026-12-30 · **Status:** Accepted (owner)
**Component:** `assets/12_click_count.js`, `app/core/visit_count.py`. Record: [D-142](decisions/D-142-count-a-few-actions.md).
Pages tell the server when one of a closed list of actions is done; it adds one to the day's total. Only the action's name is sent.

## D-143 Launches: one subject with four tabs, every launch since 1957, and a page for each
**Status:** Accepted, 2026-12-30 (the owner chose the design and approved the build from a local preview). Replaces the single page of D-135 and Launches' Over time tab (D-109).
**Component:** `/events/launches/*`, `/explore/launches`, datasets `launches_past`, `history_yearly`. Record: [D-143](decisions/D-143-launches-one-subject.md).

**Decision.** Coming up, Every launch, Rockets and failures, and Left in orbit share one set of tabs. On Every launch one search and one set of filters drive the globe and
the list together. Each launch has a page under its number. The globe is one size everywhere, still or playing. The app holds the records compressed and reads one block for a page.

## D-144 What satellites do, the front page's six uses, and Who it's for
**Date:** 2026-12-30 · **Status:** Accepted (owner, on the mock-ups)
**Component:** `app/core/satellite_uses.py`, `app/core/who_its_for.py`. Record: [D-144](decisions/D-144-what-satellites-do-and-who-its-for.md).
A menu entry and front-page links for six everyday uses, each with a live page, and a guide for each kind of visitor from the foot of every page. Every
figure and named satellite is counted or chosen by rule from the current data. On a phone, Tools and Data share a More tab.

## D-146 US satellite filings: the FCC's filing system becomes the record, its notices keep the counts
**Status:** Proposed, awaiting the owner's approval of the PR. **Date:** 2026-12-31. Builds on D-140, which stays in force.
**Component:** pipeline, `sattrack_ingest/fcc_icfs.py`, mart `fct__fcc_application`, dataset `fcc_filings`. Record: [D-146](decisions/D-146-fcc-filing-system.md).

**Decision.** The pipeline also reads the FCC's own filing system (ICFS), which lists every satellite filing since 1960 with its status and
dates. The FCC publishes no terms for the address, so it is asked gently: at most 6 requests a run, 10 seconds apart, never retried, stopping
at once on a refusal and never working round one. The newest filings are read every run; the history arrives over about four days and is then
read again about every 15 days. The file number joins it to D-140's notices, which stay because only their text states how many satellites a
request asks for. The two sources are never mixed in one field: the filing system's fields keep the FCC's own names behind `icfs_`. A changed
answer stores nothing and keeps the last good data. 25 fields are added to `fcc_filings`; none is renamed or removed.

## D-147 The menu by topic, and every address under its topic
**Date:** 2026-12-31 · **Status:** Proposed (the owner chose the design from the mock-ups; awaiting their look at the preview); what the In orbit page holds, its list's length and the lack of lists on phones superseded by D-153
**Component:** `app/layouts/layout_navbar.py`, `app/core/addresses.py`. Record: [D-147](decisions/D-147-menu-by-topic.md).
Seven labels, each a subject: Tracker, Passes, Launches, In orbit, Re-entries, What satellites do, Data. No list has more than six entries. The Events
page is retired and every page's address moves under its subject, each old address answering 301. Where the bar has no room the last labels fold into
More; no name is shrunk. Launches has a short page of its own at `/launches`, written by the server (the next launch counting down, a row per
page); Coming up is at `/launches/upcoming`. Supersedes the menu parts of D-121 and D-144; fires D-143's "menu arranged by topic" trigger.

## D-148 Every area with several pages has a short page of its own; Re-entries gets one
**Date:** 2026-12-31 · **Status:** Accepted (owner, on the preview); what it says of In orbit superseded by D-153
**Component:** `app/core/entry_page.py`, `app/core/reentries_entry.py`. Record: [D-148](decisions/D-148-entry-page-for-every-tabbed-area.md).
The rule (UX rule N8): an area with several pages has a short, server-written page that its label opens in one press, with one focal
thing and a row per page with one figure. One builder writes them all. Re-entries' is `/re-entries`: the next object to fall with its
margin, no countdown; Coming down soon moves to `/re-entries/soon`, its old addresses redirecting in one hop. Builds on D-147.

## D-151 US satellite filings on the site: a page in Data, and what each fleet has asked for
**Date:** 2026-12-31 · **Status:** Proposed (the owner chose the design from the mock-ups; awaiting their look at the preview)
**Component:** `int__fcc__fleet_or_single_satellite`, dataset `fcc_filings`, `app/core/fcc_filings_page.py`. Record: [D-151](decisions/D-151-fcc-filings-pages.md).
A fixed rule says whether a filing is about a fleet or a single satellite and which part of it says so; a filing that doesn't say is left unknown and counted as
such. The list at `/data/fcc_filings` is searched and narrowed by the server, its downloads hold the rows shown, and an outcome is given only where the
FCC's own list, or the labelled grant stamp on a ruling, gives one; an order the FCC withdrew and reissued gives way to the new one by rule. Amends D-146's "No fleet flag". On the Fleets pages a filing is matched to its fleet by four fixed rules, never a list; a switch hides
the filings on all of them; planned fleets have one ruler at `/fleets/planned`; a fleet's page has a tower of what flies, is allowed and is asked for.

## D-153 In orbit opens on the live globe; its totals and its chart are pages of their own; phone tabs open their lists
**Date:** 2027-01-02 · **Status:** Accepted (owner, on the preview)
**Component:** `app/core/in_orbit_entry.py`, `static/viewer/in_orbit.js`, `app/layouts/layout_navbar.py`. Record: [D-153](decisions/D-153-in-orbit-globe-first.md).
`/in-orbit` is written by the server: the front page's live globe with every object coloured by kind and a key beside it, a tile per live tool, a row with one
figure per page of totals. The chart since 1957 is `/in-orbit/growth`. One definition of the two groups feeds the page and In orbit's list, which holds all
of them in two columns, an exception to D-147's six. On a phone a tab with several pages opens its list, the tab's own page in it. Supersedes those parts of D-147 and D-148.

## D-154 Tracker opens a page of what to watch; its list has two steps, filled from the data; the tracker keeps its address
**Date:** 2027-01-02 · **Status:** Accepted (owner, on the preview)
**Component:** `app/core/tracker_entry.py`, `static/viewer/tracker_entry.js`, `app/layouts/layout_navbar.py`. Record: [D-154](decisions/D-154-tracker-entry-page-and-menu.md).
The bar's Tracker label opens `/tracker`: six well-known spacecraft and six groups beside the front page's live globe, and one main button to the full tracker, which stays at
`/sat_visualisation`. Tracker's list has two steps: eight things satellites are for, then the fleets and satellites the tracker can show of each, chosen and counted by rule
from `fleet_profiles`, GCAT's purposes and `satellite_uses`. Supersedes the parts of D-147 and D-153 that gave Tracker no list.

## D-155 Measured sea ice on every globe: one picture over Natural Earth
**Date:** 2027-01-02 · **Status:** Accepted (owner: March, and the picture kept in the repository, an exception for this one file)
**Component:** `static/ice/`, `static/viewer/story_globe.js`, `static/viewer/globe_look.js`, `app/core/viewer.py`. Record: [D-155](decisions/D-155-sea-ice-on-every-globe.md).
Natural Earth II has no sea ice, so the Arctic Ocean was blue on every globe. One 46 KB picture with transparency, a typical March at both Poles measured from
space (NASA AMSR2, 2013 to 2024), is blended by the site's own globe and added as a second layer on the Cesium globes. Builds on D-022.

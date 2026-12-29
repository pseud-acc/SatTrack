# D-098 The close-pass screen runs in every pipeline run, stored in the warehouse, last good kept

**Status:** Proposed · **Date:** 2026-12-17 · **PRs:** this draft PR (with #185, which builds the page)
**Component:** `pipeline/run_pipeline.py` stage 4a, `pipeline/scripts/screen_close_passes.py`, `screen.close_pass` and
`screen.close_pass_run` in the warehouse, the `close_passes` dataset (`pipeline/scripts/export_app_csvs.py`,
`app/contracts/close_passes.schema.json`) · **Tier:** full (it adds 5 or more minutes to every run, and a public data file)

## Context
D-097 (proposed, in #185) describes SatTrack's own SGP4 close-pass screen of the objects dataset, built as a script for
the page's local preview. The owner chose, on 16 Dec 2026, how it runs: "5. a - every run" (each 6-hourly run screens
the next 24 hours, each run replacing the last) and "Keep every pair, including debris x debris". The pipeline's rules
(CLAUDE.md, "Pipeline design"): unattended and deterministic, fail closed and keep the last good data, nothing that
needs a human. The owner also asked that the step leaves room for a more accurate source later (a separate assessment
covers SupGP, operator ephemerides and TraCSS): "Any data pull should align with the ingestion/transform/load
standards within the pipeline architecture".

Two facts of the app shape the design (`app/core/data_reload.py`):
- Every dataset the pipeline publishes must have a contract in `app/contracts/`, or the app refuses the whole new run
  (and keeps serving the last good one).
- The app refuses a reload that drops a dataset it serves. Once `close_passes` is published, leaving it out of a later
  export would hold back every other file (positions included) until a deploy.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| A. A stage after the dbt units and before the swap: screen the build DB's objects, store the passes in the warehouse (schema `screen`); the export publishes the stored screen (chosen) | The swap's own fail-closed rule gives "last good" for free: a failed screen leaves the copy taken from the live DB; the export stays one atomic publish with one manifest; no new download | A Python step writing to the warehouse outside dbt (like the orbit-history store and the reference files) | A better source per object is merged in `records_from_db`; Pc or covariance columns would be added to the stored table |
| B. Screen inside the export (step 8) | One place | The export would hold up the tracker's files for 5+ minutes; no last good copy (the app folder is rebuilt each run), so a failed screen drops the dataset, which the app refuses | Poor |
| C. A script after the export, adding its file to the export's manifest | Keeps the export unchanged | Two writers of one manifest; same "no last good copy" problem as B | Poor |
| D. A dbt unit over a Python-landed raw table | Fits the dbt layering | The screen's output is computed, not a source; three more models, contracts and doc blocks for no check that the stage's own contract test doesn't already make | Possible later, if the stored screen is joined to other marts |

## Decision (proposed)
- **Stage 4a `screen:close_passes`** in `run_pipeline.py`, after the units' publish step and before orphan cleanup and
  the swap. It runs `scripts/screen_close_passes.py --stage` in its own process.
- **Input:** the objects dataset's records, read from the build DB through the export's own analysis
  (`transform/analyses/app_export/app__objects.sql`), so the screen sees exactly the objects and element sets the app
  shows. No Space-Track or CelesTrak request.
- **Window:** the next 24 hours from the run's whole minute (UTC), every pair (scope `all`), the rules of D-097
  (1 km cut-off, 5 s steps, relative speed at least 1 km/s, element sets at most 10 days old judged at the window start,
  no two members of one constellation), all still provisional with D-097.
- **Parallel:** the window is cut into 4 equal slices, one worker process each (spawned), and merged and sorted. A pass
  on a slice boundary is found by both neighbours and kept by exactly one, so the result equals one serial screen
  (tested). Workers: `SATTRACK_CLOSE_PASS_WORKERS`, default 4 (GitHub's standard Linux runner has 4 cores).
- **Stored:** `screen.close_pass` (one row per pass, the dataset's record with its own field names: each object a
  typed STRUCT) and `screen.close_pass_run` (one row: run, window, rules, counts, workers, duration), replaced in one
  transaction. Schema `screen` is neither dbt-managed nor `raw_*`, so orphan cleanup leaves it.
- **Fail closed:** any error, a store that fails half way (rolled back), a screen past its 20-minute budget (workers
  stopped) or a process past 25 minutes (killed) leaves the stored screen as it was: the copy taken from the live DB,
  the last good one. The stage then warns (the run's result is `warn`, so the workflow emails the owner); it never
  holds a unit.
- **Published:** the export turns the stored screen into the optional `close_passes` dataset (contract checked, key
  `closest_utc, a.satcat_id, b.satcat_id` unique and sorted, count matching the run row). A stored screen is published
  even when its window has ended, because the app refuses a reload that drops a served dataset; the window's start and
  the run id say how old it is. It is left out only when no screen is stored yet or it fails its checks (a bug).
- **Later sources:** `records_from_db` is the one place element sets come from; the dataset names its
  `element_source` (`spacetrack_gp` today).

## Evidence
- Laptop, 16 Dec 2026, Windows, 12 logical cores (other work running): the full catalogue from the 13 Dec 2026 15:18
  UTC Space-Track pull (29,130 objects in low orbit screened), 24 hours from 15 Dec 2026 00:00 UTC, scope `all`, 4
  workers: **301 s** for the screen, 310 s wall including the file write. 1,171 passes under 1 km: 522 satellite x
  satellite, 315 satellite x debris or rocket body, 334 debris x debris. Each worker held about 133 MB.
- Dataset size for that screen: 1,225,291 bytes as JSON, 137,110 bytes Brotli, 191,678 bytes gzip. The app keeps
  both compressed copies of each dataset in memory: about 0.33 MB, against D-069's 449 of 512 MB.
- **Not measured on a GitHub runner.** D-097's single-core figure (about 99 s per hour of window) gives about 10 minutes
  for 24 hours on 4 cores if a runner core is that fast; the 20-minute budget leaves room for slower ones.
- Tests (`pipeline/ingestion/tests/test_close_pass_screen.py`, `test_export_app_csvs.py`): the screen against brute
  force with the sgp4 library's own OMM reader; parallel slices equal to one serial screen, a pass on a slice boundary
  kept once, ages judged at the window start; the budget stopping the workers; the stored screen's round trip and
  contract; the stage replacing the screen, and keeping the last good one when the screen fails, runs past its budget or
  the store fails half way; the stage reading the export's objects analysis; the run's wrapper warning when the script
  crashes or times out; the export publishing a stored screen, and leaving only `close_passes` out when there is none or
  it fails its checks.

## Consequences
- Every run takes about 5 to 10 minutes longer (unmeasured on the runner: see Evidence). `pipeline.yml`'s job timeout
  should be checked against that (proposed in the PR, not changed).
- The pipeline environment gains numpy and sgp4 (sgp4 2.27, the app's version); the tests' environment too.
- Once merged, `close_passes` is published every run and served at `/data/close_passes.json`, before #185 adds a page
  that reads it. Its envelope says "provisional" and carries the Space-Track citation and caution.
- The contract must reach the app before the pipeline publishes the dataset. This PR carries both: merging deploys the
  contract within minutes, and the next scheduled run is up to 6 hours later. If a run published first, the running app
  would refuse that run until the deploy restarts it (fail closed, self-healing).
- After a long outage of the stage, the page would show an old window; the run warns on each failed screen.

## Revisit when
- The first runs on GitHub's runner: if the stage takes more than about 15 minutes, cut the window, raise the step,
  or move the screen to its own scheduled job.
- The owner answers the close-approach review's decisions (D-097): scope, cut-off and wording follow them.
- A more accurate source is adopted for any object (the separate assessment): merge it in `records_from_db` and name it
  in `element_source`, per object if mixed.
- The pass count grows past a few thousand a day: check the dataset size against the app's memory.

## Related
D-097 (the screen and the page, #185), D-087 (orbit history), D-091 (SupGP), D-069 (app memory and reload), D-078
(6-hourly schedule), D-008 (no compiled tracker data).

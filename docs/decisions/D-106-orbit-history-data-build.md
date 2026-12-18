# D-106 Orbit history and manoeuvres, as built: monthly derived products, a gated pipeline stage, held-back routes

**Status:** Proposed (the as-built choices below), 18 Dec 2026 · **Date:** 2026-12-18 · **PRs:** #195
**Component:** `pipeline/ingestion/sattrack_ingest/orbit_history_products.py` (new), `pipeline/run_pipeline.py`
(stage 9), `infra/state/sattrack_state.py` (`publish_history`), `app/core/orbit_history.py` (routes),
`app/contracts/orbit_history.schema.json`, `app/contracts/recent_manoeuvres.schema.json`,
`pipeline/reference/manoeuvre_thresholds.csv`, `pipeline/scripts/orbit_history_bootstrap.py`
· **Tier:** full (a new published layout and two contracts; how a public "manoeuvre" is produced)
**Builds on:** D-102 (Accepted: frozen per-object files plus recent blocks, full daily detail, re-entered objects,
8 MB cache per worker, manoeuvres only once D-092 is accepted), D-092 (Accepted 17 Dec 2026: K3, the threshold table,
shown classes), D-087 (store), D-096 and D-104 (the SatChecker fill and its credit), D-098 (a held-back stage),
D-010 (envelope), D-069 (memory).
**Number:** D-105 is taken by #193; D-097 to D-104 by other PRs. Renumber at merge if needed.

## Context
The owner asked on 18 Dec 2026 to "Start pipeline + data route now" (pages after close passes merges). D-102 set the
shape; building it raised choices D-102 left open, recorded here.

## Choices made while building (each to confirm)
1. **Monthly derived products in the store** (`orbit_history/_derived/`, write-once, one file per closed month):
   the daily summary, each object's noise over the trailing 365 days, and the month's manoeuvre events (payloads).
   D-102 suggested keeping the daily summary as a store product; the noise and events follow the same pattern so a
   6-hourly run reads two months of sets, not twelve. Uploaded create-only by the state script.
2. **Per-object noise for forward runs comes from the monthly table** (D-092 item 2: "the surrounding 365 days";
   forward: the trailing 365 days to the end of the last closed month). The historical events (bootstrap) use each
   calendar year's own noise, as D-092 calibrated them.
3. **No events before 2004.** D-092's thresholds are pooled over 2004 onwards; earlier years show height history
   only.
4. **HEO stays hidden in every year.** D-092 item 8 shows HEO only in years at 90% precision; the table has one
   `shown` flag per class, so per-year gating is not built yet (HEO is 88% in 2026). Revisit at the yearly refresh.
5. **The threshold table is a committed CSV** (`pipeline/reference/manoeuvre_thresholds.csv`), versioned by the
   first 12 hex digits of its SHA-256, carried in every file (`thresholds_version`).
6. **Recent manoeuvres are served from `app/history/`, not the app pointer.** D-102 proposed a feature dataset held
   in memory and published with the export; instead it sits beside the history files and the app reads it on demand
   through the same 8 MB cache (re-read when the build changes). This keeps the held-back data out of
   `app/current.json`, so nothing reaches the app's start-up or the export's checks until the pages ship, and costs
   about 50 KB of cache instead of about 2 MB of memory.
7. **The pipeline stage is off by default** (`SATTRACK_ORBIT_HISTORY_PRODUCTS=1` turns it on). Merging this PR
   changes no run and writes nothing to S3. Turning it on is a workflow change, proposed below.
8. **The routes are held back** (`SATTRACK_ORBIT_CHANGES=1` turns them on): until then
   `/data/history/<id>.json` and `/data/recent_manoeuvres.json` answer 404. A Heroku config change, for the pages PR.
9. **The index is the switch.** `app/history/index.json` is written last; the app keys every cached file by the
   index's build stamps (`frozen_through`, `generated_at`), re-reading the index at most every 5 minutes, so a new
   build is picked up without a restart and frozen files survive in the cache between runs.
10. **Store reads are by epoch month.** The store's partition is the month a set was kept (our capture) or its epoch's
    month (the yearly files); readers take the neighbouring partitions and keep only the epochs asked for, so a day
    is never split across two monthly files.
11. **Brotli quality 5 for frozen files and recent blocks** (11 for the small recent-manoeuvres file). On 300 real
    frozen files (2024-2025 days) quality 11 took 67.8 ms a file for 3.4 KB, quality 9 took 9.2 ms for 4.9 KB and
    quality 5 took 1.2 ms for 5.0 KB (raw 29.7 KB). At about 70,000 files a month, 11 would spend about 80 minutes
    compressing; 5 spends under 2. D-102's sizes were measured at quality 11, so files are about 1.5 times its
    figures, and the 8 MB cache holds proportionally fewer objects.
12. **A missing file is "no history"** (404 with a short JSON message); an unreadable bucket is 503 with Retry-After,
    never a 500 (D-102).

## Measurements (18 Dec 2026, laptop, local store read-only, DuckDB at 450 MB and 2 threads)
Script in the PR description; outputs in the session scratch folder only (nothing uploaded).

| Step | Input | Time | Peak memory (process) | Output |
|---|---|---|---|---|
| Recent blocks (every run) | 531,179 sets, 1-17 Dec 2026 → 347,150 object-days | 4.1 s | 284 MB | 128 files, 3.3 MB |
| Recent manoeuvres (every run) | 1,949,250 sets, Nov-Dec 2026 | 12 s (load 2.9, noise 2.6, detect 7.7, write 1.4) | 466 MB | 2,288 payload events in shown classes over the loaded span; 2,097 in the 30 days; 48 KB Brotli |
| Noise table (monthly) | 19,030,799 sets, Dec 2025-Nov 2026 | 138 s (load 68, noise 70) | 548 MB | 34,283 objects |
| Daily summary | 2024-2025, month by month | 62 s | 561 MB | 16,409,698 object-days, 34,005 objects |
| Frozen files (quality 5) | 2024-2025 daily (16.4 M object-days) | 510 s | 586 MB | 34,005 files, 143 MB (4.2 KB average) |

**App memory:** the cache is capped at 8 MB of compressed bytes per worker (tested); recent manoeuvres add about
50 KB to it. No dataset is added at start-up, so the D-069 reload peak is unchanged.

**Not measured:** the full bootstrap (every month since 1959, then every object's frozen file) end to end, S3
transfer times from the GitHub runner, and the route's latency from the dyno. Estimates below.

## Estimates (arithmetic from the measurements above; not measured)
- **Every run:** about 20 s of compute, plus downloading two months of the store (about 200 MB, D-102) and uploading
  128 blocks plus 3 small files.
- **The first run of each month:** plus the noise table (about 2.5 min and about 1.3 GB of downloads), the month's
  daily and events (seconds), and every frozen file (about 85 minutes at the measured 31 µs an object-day over about 166 million object-days: too long for the 6-hourly workflow, so the monthly part should be its own job; see Revisit and the PR's proposal), with about 70,000 uploads at 8 in parallel.
- **Bootstrap:** the daily summary for 1959-2026 (D-102 measured about 7 minutes for every source, year by year) and
  events for 2004-2026 (D-092 measured about 3 minutes a year: about 70 minutes), then the first frozen build.

## Revisit when
- Any of D-102's triggers fire (memory at rest above 480 MB, first-pick latency above 1 s at p90, S3 bill above $5).
- D-092's yearly refresh: rebuild every event file and frozen file (a new `thresholds_version`), and add per-year
  gating for HEO if it reaches 90%.
- Space-Track's 2026 yearly file is loaded (D-096): rebuild 2026's derived files and the frozen files.
- Before the stage is turned on: the frozen rebuild (about 85 minutes estimated, mostly Python building the column
  arrays row by row) either moves to its own monthly job or is made faster by building each object's arrays in
  DuckDB (`list(... order by day)`) instead of row by row; measure again either way.

## Related
D-102, D-092, D-087, D-096, D-104, D-098, D-010, D-069.

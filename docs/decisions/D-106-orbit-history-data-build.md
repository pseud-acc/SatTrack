# D-106 Orbit history and manoeuvres, as built: monthly derived products, a gated pipeline stage, held-back routes

**Status:** Accepted, 19 Dec 2026 (the owner's decisions below; choice 7 changed, choices 3 and 14 follow in #200) · **Date:** 2026-12-18 · **PRs:** #195
**Component:** `pipeline/ingestion/sattrack_ingest/orbit_history_products.py` (new), `pipeline/run_pipeline.py`
(stage 9, recent part), `infra/state/sattrack_state.py` (`publish_history`, `push-history`),
`app/core/orbit_history.py` (routes), `app/contracts/orbit_history.schema.json`,
`app/contracts/recent_manoeuvres.schema.json`, `pipeline/reference/manoeuvre_thresholds.csv` and
`manoeuvre_precision_by_year.csv`, `pipeline/scripts/orbit_history_bootstrap.py`, `orbit_history_monthly.py`,
`.github/workflows/orbit-history-monthly.yml` (new)
· **Tier:** full (a new published layout and two contracts; how a public "manoeuvre" is produced)
**Builds on:** D-102 (Accepted: frozen per-object files plus recent blocks, full daily detail, re-entered objects,
8 MB cache per worker, manoeuvres only once D-092 is accepted), D-092 (Accepted 17 Dec 2026: K3, the threshold table,
shown classes), D-087 (store), D-096 and D-104 (the SatChecker fill and its credit), D-098 (a held-back stage),
D-010 (envelope), D-069 (memory).
**Number:** D-105 is taken by #193; D-097 to D-104 by other PRs. Renumber at merge if needed.
**Owner decisions, 18 Dec 2026:** (a) the monthly rebuild runs as its own monthly workflow, the 6-hourly run keeps
only the recent part (choice 13); (b) HEO follows D-092: shown only in years at 90% precision, data-driven from a
per-class, per-year table (choice 4, replacing "hidden every year"); (c) run the one-off bootstrap locally now and
prepare a create-only upload summary for the owner's final go (Measurements); (d) later the same day: LEO < 650 km
keeps k = 200 and the page states the measured false-alarm rate instead of re-tuning k (choice 16); the upload is
approved, run by the coordinator after the owner's AWS sign-in is renewed.
**Owner decisions, 19 Dec 2026 (accepting this record):** choices 1, 2, 4, 5, 6, 8-13, 15 and 16 accepted as built
(6, 11 and 15 stay as built for now). **7** changed: the pipeline step is on when #195 merges (the pages stay behind
`SATTRACK_ORBIT_CHANGES` until #196). **3** and **14**: the owner first asked to calibrate the years before 2004 with
D-092's method and to count objects of unknown type as non-payloads, then (about 03:00) deferred both to a separate
PR, issue **#200**, so #195 ships with the calibration as uploaded (2004-2026). Manoeuvres before 2004 are hidden
(fail closed: no measured year), the height history before 2004 is shown. The one-off derived build was uploaded
on 19 Dec 2026 (Measurements).

*Since D-136 (29 Dec 2026) `manoeuvre_precision_by_year.csv` is kept in the private bucket and pinned in `pipeline/reference/files.json`, not in
the repository.*

## Context
The owner asked on 18 Dec 2026 to "Start pipeline + data route now" (pages after close passes merges). D-102 set the
shape; building it raised choices D-102 left open, recorded here.

## Choices (accepted 19 Dec 2026)
1. **Monthly derived products in the store** (`orbit_history/_derived/`, write-once, one file per closed month):
   the daily summary, each object's noise over the trailing 365 days, and the month's manoeuvre events (payloads).
   D-102 suggested keeping the daily summary as a store product; the noise and events follow the same pattern so a
   6-hourly run reads two months of sets, not twelve. Uploaded create-only by the state script.
2. **Per-object noise for forward runs comes from the monthly table** (D-092 item 2: "the surrounding 365 days";
   forward: the trailing 365 days to the end of the last closed month). The historical events (bootstrap) use each
   calendar year's own noise, as D-092 calibrated them.
3. **No manoeuvres before 2004, for now** (owner, 19 Dec 2026; calibrating earlier years is #200). D-092's
   thresholds and the per-year table cover 2004-2026; earlier years show height history only. The mechanism for
   earlier years is in place and fails closed: a band shown "always" is shown from its `calibrated_from` year (2004),
   and before it only in a year that `manoeuvre_precision_by_year.csv` measures at 90% precision on at least 100
   held-out objects (D-092 item 4's minimum), as for HEO. The committed table has no year before 2004, so nothing
   before 2004 is published (tested). #200 measures 1959-2003 with D-092's method, commits those rows and uploads
   their event and calibration files; the years that reach the bar then show without a code change.
4. **Shown bands and years come from the tables, not code** (owner, 18 Dec 2026, following D-092 item 8). The
   threshold table's `shown` is `true` (LEO bands), `false` (MEO; GEO until the 15 Oct 2026 cluster is explained) or
   `by_year` (HEO), with `min_precision` 0.90. A `by_year` class is shown in a year only if
   `manoeuvre_precision_by_year.csv` has that year at 0.90 or more; a year not in the table (e.g. January before the
   yearly refresh) is hidden: fail closed. The per-year table is measured by the bootstrap with D-092's method
   (choice 15) and committed beside the thresholds; both files' bytes make `thresholds_version`. The condition is
   applied when the app files are written (frozen manoeuvres and recent manoeuvres); the derived event files keep
   every class, so a change of table needs only an app-file rebuild.
5. **The threshold table is a committed CSV** (`pipeline/reference/manoeuvre_thresholds.csv`), versioned by the
   first 12 hex digits of its SHA-256, carried in every file (`thresholds_version`).
6. **Recent manoeuvres are served from `app/history/`, not the app pointer.** D-102 proposed a feature dataset held
   in memory and published with the export; instead it sits beside the history files and the app reads it on demand
   through the same 8 MB cache (re-read when the build changes). This keeps the held-back data out of
   `app/current.json`, so nothing reaches the app's start-up or the export's checks until the pages ship, and costs
   about 50 KB of cache instead of about 2 MB of memory.
7. **The pipeline stage is on when this PR merges** (owner, 19 Dec 2026, changing "off by default";
   `SATTRACK_ORBIT_HISTORY_PRODUCTS=0` turns it off). Nothing becomes public: the routes stay behind
   `SATTRACK_ORBIT_CHANGES` (choice 8) until #196 merges. In the 6-hourly run it builds only the recent part
   (`mode="recent"`), with the noise table of the last closed month (or the month before, until the monthly job has
   built it); it reports "skipped" (not a warning) until the monthly job has published a build. The run's
   credentials (15 minutes) have expired by step 9, so `pipeline.yml` downloads what the step reads right after the
   state pull (`orbit_history_monthly.py fetch --mode recent`: the published index's `frozen_through`, the store
   months since then and the last 33 days, the noise tables; read-only), and step 9 reads only that cache. A failed
   prefetch, or a failed publish after the manifest commit, is a warning: the run goes on and the last published
   history files stay. The pipeline role needs one more permission for this: `s3:GetObject` on
   `app/history/index.json` (in `infra/aws/sattrack-core.yaml` in this PR; to deploy before or with the merge).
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
13. **The monthly part is its own workflow** (`orbit-history-monthly.yml`, owner 18 Dec 2026): `workflow_dispatch`
    only, with a monthly EventBridge rule proposed (not deployed), the same OIDC role and `production` environment,
    and pipeline.yml's concurrency group (`sattrack-production`), so the two never overlap. AWS is used in two
    steps, each with a fresh 1-hour session (the role's MaxSessionDuration is already 3600 s, so no raise is needed): pull the warehouse and download the inputs (`orbit_history_monthly.py
    fetch`, read-only), build with no AWS access (`build`), then fresh credentials to publish
    (`sattrack_state.py push-history`: private log, new derived files create-only, app files, `index.json` last; no
    manifest). The build writes the recent part too, so its index describes one consistent build. A skipped or
    failed build fails the job (GitHub emails the owner); the last published build stays.
14. **The bootstrap types every object the store holds.** The warehouse's Space-Track catalogue lists objects in
    orbit only, so the 36,000 re-entered objects (D-104) would be neither payloads nor held-out objects. The
    bootstrap takes Space-Track's type where it has one, else GCAT's (first letter of `Type`: P payload, R rocket
    stage, D debris; anything else, such as C components, is UNKNOWN and left out of both). The owner asked on
    19 Dec 2026 for unknown types to count as non-payloads (in the noise and held-out sample, never shown); that
    changes the measured 2004-2026 figures, so it follows with #200, together with a re-measured table. Forward months
    use the run's catalogue (`fct__satellite_master`), which holds every object in orbit that month.
15. **The per-year precision table is measured with D-092's method on today's store**: each calendar year's own
    noise, payloads' events per object-year, and false alarms per object-year on held-out debris and rocket bodies
    (odd NORAD numbers), counting objects with at least 30 pairs; precision = 1 - false / payload. It differs from
    D-092's own figures because the store now holds re-entered objects (D-104) and they are typed (choice 14): the
    held-out sample includes decaying debris D-092 could not see. Comparison under Measurements.
16. **The page states each band's measured rate for the year** (owner, 18 Dec 2026). For LEO < 650 km, k stays 200
    and the stated figures are the measured 2026 ones: 0.120 false alarms per object-year, 2.17 payload manoeuvres per
    object-year, precision 94%, not D-092's 0.062 / 2.29 / 97%. The difference is the re-entered, decaying debris now
    in the held-out sample (choice 15). D-092 stays as accepted: its k and inclination values are unchanged and its
    pooled figures stay in the threshold table for the record; only the figures stated to visitors come from the
    per-year table. If a threshold value itself had to change, a new record would supersede D-092's entry. The
    recent-manoeuvres file carries, for each shown band, `false_per_object_year`, `payload_per_object_year`,
    `precision` and `measured_year` (the newest shown year in its 30-day window), from that year's row of
    `manoeuvre_precision_by_year.csv` for every band, else the pooled figures with `measured_year` null; the contract
    `app/contracts/recent_manoeuvres.schema.json` requires `measured_year`. #196's page states them.

## Measurements (18 Dec 2026, laptop, local store read-only, DuckDB at 450 MB and 2 threads)
Script in the PR description; outputs in the session scratch folder only (nothing uploaded).

| Step | Input | Time | Peak memory (process) | Output |
|---|---|---|---|---|
| Recent blocks (every run) | 531,179 sets, 1-17 Dec 2026 → 347,150 object-days | 4.1 s | 284 MB | 128 files, 3.3 MB |
| Recent manoeuvres (every run) | 1,949,250 sets, Nov-Dec 2026 | 12 s (load 2.9, noise 2.6, detect 7.7, write 1.4) | 466 MB | 2,288 payload events in shown classes over the loaded span; 2,097 in the 30 days; 48 KB Brotli |
| Noise table (monthly) | 19,030,799 sets, Dec 2025-Nov 2026 | 138 s (load 68, noise 70) | 548 MB | 34,283 objects |
| Daily summary | 2024-2025, month by month | 62 s | 561 MB | 16,409,698 object-days, 34,005 objects |
| Frozen files (quality 5, the first writer, since replaced) | 2024-2025 daily (16.4 M object-days) | 510 s | 586 MB | 34,005 files, 143 MB (4.2 KB average) |

### The one-off bootstrap, measured (18 Dec 2026, laptop, local store read-only, DuckDB 350 MB, 2 threads)
Output beside the store (`sattrack-backfill/orbit_history_derived/`), nothing uploaded.

| Part | Time | Peak memory (process) | Output |
|---|---|---|---|
| Daily summary, Apr 1959 to Nov 2026 (812 months) | 18.3 min | under 350 MB DuckDB cap | 812 files, 3.6 GB |
| Events and calibration, 2004-2019 | 30.0 min | (first part ended here: out of memory in 2020's held-out detection at 8 object buckets) | |
| Events and calibration, 2020-Nov 2026 (resumed at 32 object buckets; 2020's payload pass ran twice) | 57.4 min | 566 MB | 104,650 payload events over 2004-2026 |
| **Total** | **about 1 h 48 min** (about 1 h 45 min without the repeat) | | 1,110 files: daily 3.6 GB, events 5.3 MB (275 months), calibration 100 KB (23 years) |

The slowest years are the newest (2025 13 min, Nov 2026 13 min: about 20 million sets each, twice through detection).
The object buckets (`--buckets 32`, now the bootstrap's default) do not change any result; they cap memory.

**The per-year table against D-092.** HEO reaches 90% in 2015-2019, 2022, 2024 and 2025 (8 years; D-092: 9, "most of
2015-2025") and is 88.6% in 2026 (D-092: 88%), so HEO shows in those 8 years and not in 2026. 2026 for the other
bands (false / payload per object-year, precision; D-092's 2026 in brackets): GEO 0.262 / 2.07, 87% (0.256 / 2.13,
88%); MEO 0.012 / 0.19, 94% (0.011 / 0.18, 94%); LEO 1000-2000 km 0.013 / 1.83, 99% (0.012 / 1.83, 99%); LEO
650-1000 km 0.078 / 2.28, 97% (0.072 / 2.40, 97%); LEO < 650 km 0.120 / 2.17, 94% (0.062 / 2.29, 97%). The LEO < 650
km false rate doubles because decaying re-entered debris is now in the held-out sample (choice 15); its precision
stays above 90%, and the band is shown regardless (D-092: "shown with its confidence stated"); the owner chose to keep
k = 200 and state 0.120 and 94% (choice 16). Committed as
`pipeline/reference/manoeuvre_precision_by_year.csv` (138 rows, 2004-2026, six classes).

### The monthly build on the full history, measured (18 Dec 2026, same laptop and limits)
`run_stage(mode="monthly")` for Nov 2026 on the bootstrap's output (the Nov 2026 noise table already built, 138 s
above), writing beside the store.

| Step | Time | Output |
|---|---|---|
| Split the daily files into 256 object buckets (8 passes of 32; one pass of 256 ran out of memory) | 8.9 min | temporary, removed after |
| Frozen files, 1959 to Nov 2026, one bucket at a time, arrays built in DuckDB | 21.9 min | 69,085 files, 1.14 GB (16.5 KB average) |
| Recent blocks and recent manoeuvres | 35 s | 128 blocks (3.4 MB), 2,599 manoeuvres (58 KB Brotli) |
| Index as first written (a SHA-256 per frozen file) | 16.1 min | a 6.5 MB index: **fixed** (next line) |
| Index as now written (recent files hashed; the frozen build as a count and bytes) | 43 s | 12 KB |
| **Whole build as run** | **56 min**, peak 582 MB | |

With the index fix the build is about **41 minutes** (56 less 16.1 plus 0.7; not re-run end to end). About 9 minutes
of the run are outside the timed steps (loading the event files, removing the temporary buckets, file-system work on
Windows). The first frozen writer, which held every day in a table and built rows in Python, ran out of memory at
this size; the streaming writer above replaced it (same bytes, tested). The workflow allows 180 minutes: over four
times the measured build, for a slower runner and the downloads (3.6 GB of daily files) and uploads (69,085 files).

**The one-off upload, done 19 Dec 2026** (by the coordinator with the owner's go, `sattrack-backfill/upload_derived.py`):
1,110 files, 3.83 GB, to `s3://<bucket>/orbit_history/_derived/`, create-only (`IfNoneMatch: *`), each with its
SHA-256 for S3 to check on arrival and a HEAD check after, 0 problems: daily 812 files (3.83 GB), manoeuvre events
275 (Jan 2004 to Nov 2026, 4.8 MB), calibration 23 (2004-2026, 28 KB). The per-year CSV is in the repo, not the
bucket. Nothing uploaded needs regenerating for #195: the code that ships computes the same events and the same
calibration as these files.

**For #200 (not used by #195; partial, 19 Dec 2026).** A first run of the earlier-years calibration, with unknown types
counted as non-payloads, measured 1959-2021 before it was stopped by the owner's deferral (same laptop and limits,
DuckDB 350 MB): 1959-2003 events and calibration in 25.7 min (6-174 s a year); 2004-2021 held-out detection only (the
payload events reused) in 68.9 min, the slowest years 2019 (16 min), 2020 (10 min) and 2021 (25 min), so 2022-Nov 2026
would take roughly 1.5-2.5 hours more. Peak memory not recorded (stopped). On those partial figures only one year
before 2004 reaches 90% precision on at least 100 held-out objects (HEO 1982). Kept on the laptop
(`sattrack-backfill/orbit_history_derived/calibration/method=2/`, and payload event files for 1959-2003), not
uploaded and not committed. With unknown types counted, the 2004-2021 per-year results differ from the committed
table (e.g. LEO < 650 km reaches 90% in none of those years), so #200 re-measures 2004-2026 too and, if it ships,
adds new calibration files (create-only, a new path) and the 1959-2003 event files; the uploaded files stay.

**App memory:** the cache is capped at 8 MB of compressed bytes per worker (tested); recent manoeuvres add about
50 KB to it. No dataset is added at start-up, so the D-069 reload peak is unchanged.

**Not measured:** S3 transfer times from the GitHub runner, the monthly build on the runner itself, and the route's
latency from the dyno. Estimates below.

## Estimates (arithmetic from the measurements above; not measured)
- **Every 6-hourly run:** about 20-35 s of compute, plus downloading the store months after `frozen_through` and the
  last 33 days (about 200 MB, D-102) and uploading 128 blocks plus 3 small files.
- **The monthly job:** about 41 minutes of build on this laptop, plus downloading 3.6 GB of daily files and 13 months
  of the store (about 1.3 GB) in its 1-hour credential window, and uploading 69,085 files (1.14 GB) at 32 in
  parallel in the next one (not measured from a runner: at about 0.1 s a request, about 4 minutes; with 1.14 GB at
  20-50 MB/s, under a minute more). The role's MaxSessionDuration is already 1 hour, so no change is needed.

## Revisit when
- #200 (calibrate 1959-2003; unknown types as non-payloads): commit the re-measured table, upload the new files,
  rebuild the app files; restate the figures the page gives if they change.
- Any of D-102's triggers fire (memory at rest above 480 MB, first-pick latency above 1 s at p90, S3 bill above $5).
- D-092's yearly refresh: re-measure the per-year table (the bootstrap's calibration for the new year), commit it
  (a new `thresholds_version`) and rebuild the app files; until then the new year's HEO manoeuvres are hidden.
- Space-Track's 2026 yearly file is loaded (D-096): rebuild 2026's derived files and the frozen files.
- The monthly job's first runs on GitHub: if the build passes 90 minutes or the upload does not fit its credential
  window, revisit the bucket count, the parallel uploads or the role's session length.

## Related
D-102, D-092, D-087, D-096, D-104, D-098, D-010, D-069.

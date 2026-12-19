# D-102 How orbit history and manoeuvres reach the app: per-object files on demand, recent manoeuvres in memory

**Status:** Accepted (owner, 17 to 18 Dec 2026: decisions 1 to 5 below: frozen files plus recent blocks, full daily detail, re-entered objects included, an 8 MB cache per worker, manoeuvres only after D-092). The widened store that decision 3 needs is done: D-104 (#192, merged) · **Date:** 2026-12-17 · **PRs:** #189
**Component:** pipeline export (a new history export step and a manoeuvre step after the run's capture), the private
bucket's `app/` prefix, the app's data routes (`app/core/data_files.py`) and data loading (`app/core/state.py`)
· **Tier:** full (hard to reverse: a new published file layout under `app/`, a new contract, and how the app's memory
budget is spent)
**Builds on:** D-087 choice 7 (the outline this record settles), D-010 (feature datasets, one envelope), D-012 (the app
serves the data files, no CDN account), D-062 (blocks read on demand), D-069 (memory, reload by worker restart),
D-092 (manoeuvre thresholds, Accepted 17 Dec 2026, PR #170), D-096 (the 2026 fill and its credit), D-098 (a screen step in the run,
PR #186).
**Number:** D-102, checked on 19 Dec 2026: no other record or open PR uses it.

## Context
The decided designs (options page rounds 23 to 25, 17 Dec 2026) need two kinds of data:

1. **Events › Orbit changes › Recent manoeuvres:** a globe of every payload with a likely manoeuvre in the last 7 days
   (filters to 24 hours or 30 days), a table grouped by recency, and a card with the latest change, the height before
   and after, and a "how sure" line. This is a catalogue-wide list, a few thousand rows.
2. **Events › Orbit changes › Orbit history:** one satellite at a time, chosen by search or a browsable list: its
   height over its whole life (lifetime, past year, since a date), its manoeuvres as steps, the S1 shells card, its
   changes and its close passes. Cross-links from the close-pass card and the tracker card open it on one object.

The owner's constraint (17 Dec 2026): **stay within Heroku's 512 MB**, serving per-satellite history on demand
rather than upgrading the dyno. D-069 measured 449 MB at rest (RSS 445 MB, 2 workers), so the headroom is about
63 MB, and a reload already peaks by booting one worker at a time.

The source is the write-once store `orbit_history/` (D-087): every element set, 18 typed fields, from the 1959 to 2025
backfill (Space-Track's `gp_history`), the 2026 SatChecker fill (D-096) and our own capture from 16 Nov 2026. The
app's read-only key can read only `app/*` (`DenyAppReaderOutsideAppPrefix` in `infra/aws/sattrack-core.yaml`), and
the app's slug carries no data and no DuckDB (CLAUDE.md, the Heroku build check).

## Operations (what each page does per request)
| Page action | Data it needs | How often |
|---|---|---|
| Open Recent manoeuvres | every likely manoeuvre in the last 30 days (payloads only), with object name, operator, time window, size, confidence | every visit; must be instant |
| Pick a satellite in Orbit history | that object's whole-life height series (thinned for the chart) plus its manoeuvre events | a few per visit |
| Change the span (lifetime / year / since) | the same object's series at more detail for the shorter span | a few per visit |
| Open the S1 shells card | height before and after the latest change, reference heights | from the same files |
| Close-pass card → "Orbit history" | the same per-object file | occasional |

## Measurements
Measured on 17 Dec 2026 from the local copy of `orbit_history/` (all three sources: `spacetrack_gp_history`
1959–2025, `satchecker_spacetrack` 2026, `spacetrack_gp` from 16 Nov 2026), DuckDB with one or two threads, on a
laptop. Scripts in the PR description. Brotli quality 11 for single files, 9 for the 300-object sample.

**The daily summary.** One row per object per day: mean height ((apogee + perigee) / 2), lowest perigee, highest
apogee, mean inclination, number of sets.

| Quantity | Value |
|---|---|
| Objects with history | 33,154 (the backfill's scope: objects in orbit at the 27 Nov 2026 landing, D-087 and D-096) |
| Object-days, 28 Apr 1959 to 17 Dec 2026 | 116,616,704 |
| Days per object, median / 90th / 99th percentile / max | 1,431 / 11,971 / 14,189 / 15,799 |
| Whole summary as zstd Parquet | 1.07 GB |
| Build time, every source, year by year | about 7 minutes (one thread; 2026 had to run month by month at a 600 MB DuckDB limit) |

**One object's file** (column arrays under real field names, with the envelope's attribution text):

| Object | Days | Plain JSON | Brotli | Gzip | Thinned to ~700 buckets (lowest and highest kept), Brotli | Last 365 days, Brotli |
|---|---|---|---|---|---|---|
| ISS (25544) | 10,199 | 344 KB | **42.9 KB** | 82.1 KB | 9.1 KB (1,295 points) | 1.8 KB |
| Vanguard 1 (5), the oldest | 13,319 | 476 KB | **47.5 KB** | 84.8 KB | 5.4 KB | 1.6 KB |
| Hubble (20580) | 11,768 | 397 KB | 39.3 KB | 81.1 KB | 6.2 KB | 1.7 KB |
| GOES 16 (41866) | 3,495 | 139 KB | 17.2 KB | 28.1 KB | 6.8 KB | 2.0 KB |
| FENGYUN 1C DEB (29228) | 7,406 | 250 KB | 22.5 KB | 50.7 KB | 5.0 KB | 1.7 KB |

A deterministic sample of 300 objects (ordered by a hash of the catalogue number) averaged **17.8 KB** for the whole
daily series and 5.6 KB thinned. Scaled to 33,154 objects: **about 590 MB** of full daily files, or about 185 MB
thinned. D-087's arithmetic estimate (about 215 KB of plain JSON for the ISS) is in line with the measured 344 KB,
which carries two more columns.

**Recent block** (every object's last 45 days, for the "frozen plus recent" split): 1,153,363 rows; 128 blocks
(catalogue number mod 128) of 48.5 KB on average (53.1 KB max) with Brotli; 6.4 MB in all; built in 15 s.

**Recent manoeuvres dataset** (product 1), from the 2026 detection run used for the mocks (D-092's K3 rule as
proposed): 5,930 likely manoeuvres in the 30 days to 13 Dec 2026; 985 KB of JSON, **161 KB** Brotli. Parsed into a
pandas frame in the app's Python: **1.8 MB kept, 3.7 MB peak** (`tracemalloc`).

**What the pipeline reads each run.** The store's last two months: one month of the 2026 fill is about 106 MB of
Parquet. The pipeline role can already read `orbit_history/*` and write `app/*`
(`ReadOrbitHistoryAndItsSource`, `WriteOwnPrefixesNoDelete`), and the app's key can already read `app/*`, so neither
option A variant needs an infra change.

**Not measured:**
- S3 request latency from the dyno: the admin SSO session had expired, and the laptop isn't the dyno. Heroku's EU
  region is where the app runs (`docs/architecture.md`); the bucket is in eu-west-1. AWS's S3 performance guidance,
  as recalled and **not re-read today**, puts small-object first-byte latency at roughly 100–200 ms. Expect a first
  pick of 0.1–0.3 s, and cached picks with no S3 call at all (estimate).
- S3 prices: $0.023 per GB-month (D-078's recollection, unverified per D-087) and about $0.005 per 1,000 PUTs
  (recalled, **unverified**). The cost lines below use them and should be checked against the bill.

**Writes per month, by arithmetic from the counts above (four runs a day, RollbackDays = 30, versioned bucket):**

| Way of updating per-object files | PUTs a month | Old versions kept (30 days) | Cost a month (unverified prices) |
|---|---|---|---|
| (i) Rewrite each changed object's whole file every run (nearly every object gets new sets daily) | about 4.0 million | about 70 GB (33,154 × 17.8 KB × 120) | about $20 for PUTs + $1.60 storage |
| (ii) Frozen file per object rewritten once a month + 128 recent blocks every run | about 33,000 + 15,000 | about 1.4 GB | about $0.25 for PUTs + $0.05 storage |

## Options
Two data products, chosen separately.

**Product 1, recent manoeuvres (catalogue-wide, small).** One option is sensible: a feature dataset in the existing
envelope (D-010), built by a pipeline step after the run's capture (the D-098 pattern), published with the other app
files under `app/`, held in memory like `reentry` or `close_passes`, reloaded by D-069's worker restart. The
alternative of reading it on demand saves a few MB but makes the most visited view wait on S3; rejected.

**Product 2, per-object history (catalogue-wide, large, read one object at a time):**

| Option | Memory in the dyno | Latency per pick (first view) | Cost | Robustness | Pipeline fit | Against |
|---|---|---|---|---|---|---|
| **A. One compressed file per object under `app/history/`, fetched by the app server on demand, small LRU cache (recommended)** | Cache cap, e.g. 8 MB per worker | One S3 GET in-region plus transfer of a few KB (estimate below) | PUTs only for objects whose file changed; storage below a dollar a month | Each file self-contained with its own build stamp; a failed export leaves the previous files in place; a missing file shows "history not available" | An export script after the run, like D-098; reads the store and the latest sets | One request per pick goes through the app; many small objects in S3 |
| B. Blocks of objects (e.g. 256 a block) with an index; the app reads one byte range per pick | Index in memory (~1 MB) plus cache | Same as A (one ranged GET) | Fewer, larger PUTs; a changed object rewrites its whole block | A torn block is worse than a torn file: needs a pointer per build | More code: block writer, index, ranged reads | More moving parts for little gain at this size |
| C. Download the whole history set to the dyno's disk at worker start, read locally | Small, but disk use and boot time grow | Fastest after boot | S3 GETs at every worker start (several a day, D-069) | Boot fails or slows if S3 is slow; every restart pays it | As A for writing | Lengthens the restart D-069 relies on; dyno disk is ephemeral and its size isn't guaranteed |
| D. DuckDB over the store's Parquet at request time | DuckDB in the dyno; scan buffers | Seconds: scans many partitions per object | S3 GET per partition touched | Store reads from the app widen the reader key beyond `app/*` | None needed | DuckDB is excluded from the app (build check); infra change; slow |
| E. Public static path (CloudFront or a public bucket) fetched by the browser | None | Lowest | A new CDN account or public bucket | Good | As A | D-012 chose no CDN account; makes part of the private bucket public; an infra change the owner must approve |
| F. Hold every history in memory | Far beyond 63 MB headroom (below) | Instant | None | — | — | Breaks the 512 MB constraint |

Within option A, two sub-choices:

- **What one file holds.** The daily summary (mean height, lowest perigee, highest apogee, mean inclination) for the
  whole life, thinned for the lifetime view, plus full daily detail for the last year, plus the object's manoeuvre
  events. One file, so one GET serves every span and the shells card.
- **Frozen plus recent.** Frozen history (to the end of last month) changes only when an object's past changes,
  which after the backfill is never, so it is written once and then monthly. Each run rewrites only the recent
  part. Two ways to do that: (i) rewrite each changed object's whole file each run, or (ii) keep a frozen file per
  object plus one recent block file for all objects (one GET of a shared recent file per pick, cached). Measured PUT
  counts are below.

## Decision
**Product 1, recent manoeuvres:** a feature dataset `recent_manoeuvres` in the D-010 envelope, built each run by a
pipeline step after the capture (`screen:manoeuvres`, the D-098 pattern: a time limit, keep the last good result
on any failure, warn rather than hold a unit). It reads the store's recent months plus the run's own new sets,
applies D-092's rule (Accepted 17 Dec 2026, #170), and publishes every likely manoeuvre of the last 30 days for
payloads only, under real field names, with `attribution` and `caution`. The app holds it in memory (about 2 MB).
Each event is also appended to a write-once event store under `orbit_history/` so the per-object files can carry
their whole event list.

**Product 2, per-object history:** option **A (ii)**, **decided by the owner on 17 Dec 2026** (frozen per-object files plus recent blocks, the recommendation):

- `app/history/frozen/<satcat_id>.json.br`: the object's whole daily summary up to the end of the last full month,
  plus its manoeuvre events, at full daily detail (no thinning: 17.8 KB on average, 48 KB at most). Written once at
  launch from the store, then once a month by the same export. A file carries its own `built_at` and `through` date.
- `app/history/recent/<n>.json.br`, n = catalogue number mod 128: every object's daily summary after the frozen
  file's `through` date. Rewritten every run (128 files).
- The app adds a route, `GET /data/history/<satcat_id>.json`, which fetches the object's frozen file and its recent
  block from S3 (or from `SATTRACK_APP_DATA_DIR` locally), joins them and returns one envelope. A per-worker LRU
  cache holds recently used files up to a cap (8 MB per worker, decision 4, so 16 MB of the 63 MB headroom with the
  2 MB of product 1). A missing or unreadable file returns a clean "no history for this object" response, never a
  500; the page shows that text.
- The browser thins the lifetime view for drawing; the file stays lossless.
- Wherever 2026 values are shown, the envelope's attribution carries D-096's credit ("2026 element sets: USSPACECOM
  via Space-Track.org, retrieved through the IAU CPS SatHub SatChecker") and SatChecker's acknowledgement verbatim;
  every file carries "USSPACECOM via Space-Track.org" and the conjunction caution.

## Consequences
- **Memory:** about 18 MB at most across both workers (two 8 MB caches and the 2 MB dataset), inside the 63 MB
  headroom. No change to the reload peak, because history isn't loaded at start-up.
- **New contracts:** `recent_manoeuvres` (a feature dataset), and a history-file contract checked by the export and
  by the route.
- **Pipeline time:** each run reads about two months of the store (~200 MB) and writes 128 small files: seconds to a
  minute (estimate). The monthly frozen rebuild writes 33,154 files: minutes at modest concurrency (estimate). Its
  daily summary can be kept as a store product so the monthly job reads one month, not 12 GB.
- **Never-deleting role:** files of objects that later decay stay in place with their final history. That is
  correct, and nothing needs deleting.
- **Scope:** only objects in the backfill's scope have history (33,154). An object launched later gets a frozen file
  at the first monthly rebuild after its first sets; until then the recent block alone draws it.
- **Public route:** like other datasets, history becomes fetchable at `/data/history/<id>.json`. That's allowed for
  basic SSA data with citation (Space-Track documentation) and for the 2026 fill with D-096's credit.
- **No infra change** (the roles already cover `orbit_history/*` and `app/*`), and no DuckDB in the app.

## Revisit when
- The dyno's memory at rest passes 480 MB, or the cache cap has to shrink below 4 MB per worker.
- A measured first-pick latency above 1 s at the 90th percentile in production.
- The S3 bill for `app/history/` passes $5 a month.
- Space-Track's 2026 yearly file replaces the SatChecker fill (D-096): rebuild every frozen file and drop the 2026
  credit where it no longer applies.
- D-092 changes its rule or thresholds: rebuild the event store and the frozen files.
- History is wanted for objects that re-entered before the backfill's scope date: widen the backfill first (D-087).
- A move to a larger dyno or a CDN (D-012) for other reasons: compare option E.

## Owner's decisions (17 Dec 2026)
1. **Frozen per-object files plus recent blocks** (option A (ii)). Rejected: A (i), rewriting each object's whole file
   every run (about 4 million PUTs and 70 GB of old versions a month).
2. **Full daily detail in each file**, not thinned. The browser thins for drawing.
3. **Widen coverage before launch: re-entered objects get history too.** The store's scope was objects in orbit
   at the 27 Nov 2026 landing. The plan is below; it was carried out as D-104 (#192, merged 17 Dec 2026).
4. **An 8 MB cache per worker.**
5. **Manoeuvres publish only once D-092 is accepted.** The owner has accepted it, pending an ISS sanity check in #170.
   The step stays off until #170 merges.

## Plan: widen the store to re-entered objects (decision 3)
**Feasibility: yes, with no new download and no Space-Track request.**

- **The archive is still here.** Space-Track's yearly `gp_history` files that the owner downloaded on 12 to 13 Dec
  2026 are still on the laptop at `Development/SatTrack_dev/space-track_gp-history/`: `TLEs.zip` (5.2 GB, the years
  up to 2003), `tle2004_1of8` to `8of8`, and `tle2005` to `tle2025`. That's 17 GB with its `SHA256SUMS`, the copy
  the 13 Dec run read.
  - The untouched copy should also be in S3 at `source_archive/spacetrack_gp_history/` (D-087). That wasn't checked
    on 17 Dec, because the admin SSO session had expired.
- **Space-Track's rules.** The API class `gp_history` allows "1 / lifetime" per object, and "once you download an
  object's history, you need to store it on your own" (quoted in D-087). The stored copy is what that asks for.
  - D-087 chose the yearly files partly because "one stored copy covers every scope below, so scope can be widened
    later without downloading again".
  - Re-reading the stored copy is not a new download. **No re-download is needed or planned**, and none should be
    made without the owner.
- **How the 13 Dec run scoped objects** (`pipeline/ingestion/sattrack_ingest/orbit_backfill.py`, PR #161):
  - `--in-orbit-from` read the 27 Nov 2026 GP landing: 32,631 objects without a decay date.
  - Analyst objects, NORAD 80000 to 89999, were always left out (D-087 decision 14: their numbers are reused).
  - The script also has `--all-objects`.
  - The run's report (`_reports/backfill-gp_history-2026-12-13.json`): 231,799,298 element sets parsed; 177,722,964
    in scope; 123,734 analyst sets left out; 164,546,557 rows written after de-duplication; 28,128 objects; 11.17 GB
    in 801 files; 6,044 s in its last session at a 691 MB peak (two DuckDB threads, 512 MB limit).
- **What widening adds (estimates from that report and GCAT's catalogue in the same landing file):**
  - **Element sets:** about 54 million more parsed (231.8M − 177.7M − 0.12M). At the run's de-duplication ratio (0.926)
    that's about 50 million rows.
  - **Objects:** GCAT lists 33,228 numbered, non-analyst objects with status re-entered (36,426 with any end date),
    so roughly 30,000 to 36,000 more objects.
  - **Size:** about 3.4 GB at the run's 68 bytes a row; the store would grow from 12.3 GB to about 15.7 GB in S3.
  - **Run time:** two to three hours on the laptop, because every source file is parsed again (scope is applied while
    parsing). Peak memory as before, about 0.7 GB.
- **Script change needed (small, in a PR):** a complement scope, `--exclude-scope-from <landing>`. It keeps every
  non-analyst object **not** in the 27 Nov scope, so the new run writes only the objects the store lacks. Re-running
  with `--all-objects` would duplicate the 164.5 million rows already kept.
  - New files go under the same prefix with a new run id (`backfill-gp_history-<date>-reentered`). The store stays
    write-once.
  - Tests: the scope hash, the complement, and that no key in the new run is already in the store.
- **Credit and provenance:** unchanged. These are the same Space-Track files under the same terms (basic SSA data,
  redistributable with "USSPACECOM via Space-Track.org" and the conjunction caution). No new exception, and no change
  to D-096.
- **A gap that remains:** 1,152 objects (GCAT) came down in 2026. The SatChecker fill (D-096) fetched only the objects
  in orbit at 27 Nov, so these objects' 2026 sets before re-entry are missing; their history ends at 31 Dec 2025.
  - Space-Track's 2026 yearly file, expected Jan to Mar 2027 (not confirmed), covers them with no new exception.
  - A second SatChecker fetch would cover them sooner, but extends D-096's exception.
- **After the run:** build the daily summary again, about 7 minutes plus a third more for the new objects
  (estimate). The per-object frozen files then grow by about 30,000 to 36,000 files that never change, written once.
- **Upload:** create-only with SHA-256, the same script as the 13 Dec upload, after a summary to the owner (the
  summary-first rule).

**Approvals needed from the owner (in order):**
1. Re-read the stored local archive with the complement scope. This is a local run of two to three hours, with no
   download and no Space-Track request. It runs after the script change PR.
2. Upload the new files to `orbit_history/spacetrack_gp_history/`: create-only, about 800 files and about 3.4 GB
   (estimate). A summary comes first; the owner signs in with `aws sso login --profile admin`.
3. The 2026 re-entries (1,152 objects): wait for Space-Track's 2026 yearly file (recommended), or a second SatChecker
   fetch for those objects (one request a second, about 20 minutes, extending D-096's exception).

## Related

D-087 (store, choice 7), D-092 and PR #170 (thresholds), D-096 (credit text), D-098 and PR #186 (step pattern), D-069
(memory and reload), D-012 (no CDN account), D-062 (on-demand blocks), D-010 (envelope), roadmap 7.3 and 7.20.

# D-069 The app picks up newly published data while it runs

**Status:** Accepted (owner, 5 Dec 2026); parked 30 Nov to 5 Dec 2026 · **Date:** 2026-11-30 · **PRs:** #108

**Un-parked and merged (owner, 5 Dec 2026: "Fix conflicts and then merge 108").** The trigger "runs become more frequent than daily" fired: the 6-hourly schedule (PR #128) would not reach visitors on a running dyno without this. Merged with the defaults as built (restart mode on the Eco dyno, the 2-second drain, `gunicorn.conf.py`, a run that drops a served dataset is refused); the owner gave the merge go without changing them. Brought up to date with main first: main's About link in the satellite page's top bar kept, the transitional `upgrade_pre_d067` import dropped (main removed the helper). The earlier note follows.

**Parked (owner, 30 Nov 2026):** not merged. The app already gets new data when its Eco dyno wakes from sleep, and at Heroku's daily restart (e.g. the 30 Nov 14:10 run was live by the 17:07 wake), so reloading in place only pays off once traffic keeps the dyno awake. Revisit when app traffic increases (the dyno rarely sleeps), runs become more frequent than daily, or stale data is seen on the live site.
**Component:** `app/core/data_reload.py`, `app/core/state.py`, `run_app.py` · **Tier:** full (shared by every page,
the data contract and the dyno's memory)

## Context
The app read `app/current.json` and every file it names once, when a worker started (D-012). On 30 Nov 2026
the pipeline published three new datasets (`reentries_recent`, `reentry_summary`, `reentry_launch_cohorts`, D-064)
and a new run, but the running app kept the data it had loaded: `/data/reentries_recent.json` answered 404 until a
redeploy. Roadmap 4.1 (app part): pick up new data without a redeploy or restart by hand. The 12-hour gate and the
EventBridge schedule are separate (proposals in the PR, not here).

Constraints: gunicorn with 2 workers × 8 threads (D-012, D-068), each worker holding its own copy; an Eco dyno with
512 MB; unattended and fail closed (CLAUDE.md: a failing build keeps the last good data); one pointer written last,
pinning every file's object version and checksum (`publish_app` in `infra/state/sattrack_state.py`); one envelope per
dataset (D-010); no secrets or bucket name in logs.

### What the app holds and who reads it
Everything is built at start-up into one dict, `app_data` (`app/core/state.py`), and read through `get_app_data()` at
request time: the CSV frame (2D map), the objects filter table and list rows, the compressed browser datasets
(`/data/<name>.json`, ETag = SHA-256), the search list, the Explore fragments and summary, the per-object pages,
the list download, and the propagator cache (D-005, module-level, keyed by element set). Two things were built once
outside it: the top bar's "Data updated" time (`app.layout` was a static tree) and the server-written page's copy of
that bar (`satellite_page.Shell`). Both now render per request.

## Measurements (30 Nov 2026)
- **Production at rest:** Heroku `log-runtime-metrics` for `sattrackapp`: `memory_total` 449 MB of the 512 MB quota
  (RSS 445 MB, swap 4 MB), 2 workers. Headroom: ~63 MB.
- **One copy of the data** (full 29 Nov export with the re-entry datasets, 32,631 objects; `tracemalloc`, so
  independent of the allocator): 111 MB kept after the build; **peak 300 MB above the imports during the build**. The
  peak is the parsed JSON held while everything is derived from it: `objects` 61 MB and `object_detail` 117 MB, plus
  ~55 MB of propagators.
- **A second copy built in the same worker** with the first still in service: +53 MB kept (propagators and strings
  shared when element sets are unchanged; a real daily run changes nearly all element sets, so ~+110 MB), and a
  **peak of +244 MB** over the steady state.
- **Creep:** on Windows (working set), three successive in-process swaps left the process 115, 260 and 257 MB above
  its post-start size: freed memory was not returned. glibc on Linux behaves similarly for small objects; not
  measured on Linux (no Linux machine or WSL here), hence `malloc_trim` in the swap path.
- **Contract check** of every dataset envelope (one parsed at a time): 4.3 s and a 158 MB peak under `tracemalloc`
  on the full data (faster without it); below the build's own peak, so it does not raise the start-up peak.
- **Check cost:** S3: one GET of `current.json` (~3 KB). Folder: one `scandir` (10 ms on the full copy).

Estimated dyno totals during a reload (steady 449 MB; worker ≈ 210 MB; master ≈ 25 MB):

| Way of reloading | Peak | vs 512 MB | Afterwards |
|---|---|---|---|
| In-process swap, both workers at once | ~940 MB | 184 % (R15 kill at 200 %) | creep: more than 449 MB |
| In-process swap, one worker at a time | ~690 MB | 135 % (R14, swapping) | creep, as above |
| Worker restart, one at a time | ~635 MB (= one worker booting, as after any worker restart today) | 124 % for the boot | exactly 449 MB again |

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A. Restart the worker gracefully when the pointer changes, one worker at a time (chosen for production)** | Never two copies in one process; the old process's memory is freed completely, so no creep; per-process data is trivially atomic and thread-safe; reuses start-up code that runs daily anyway | The worker's capacity is gone for its boot (~20–40 s, the other worker serves); needs gunicorn; fail closed needs a fallback at start-up (below); in-flight requests get gunicorn's graceful timeout (30 s) | Several runs a day (4.1 schedule) = a few restarts a day; independent of data size |
| **B. In-process double buffer and atomic swap (chosen for local folders and dev; available in production by setting)** | No capacity loss; immediate; testable without gunicorn | Over the dyno quota by the measurements above; allocator creep; the propagator cache must be pruned | Becomes the better choice once the build's peak shrinks or the dyno grows (Revisit) |
| C. Reload by hand / redeploy (status quo) | Nothing to build | The 30 Nov bug; a human in the loop daily | Blocks 4.1 |
| D. Read datasets from S3 on each request (no copy) | No reload at all | An S3 GET per page view (cost, latency), and the derived data (filter table, pages, Explore) still has to be built | Contradicts D-010/D-012 |
| E. gunicorn `--max-requests` or a timed restart | No app code | Restarts whether or not data changed; both workers can restart together; no fail closed | — |
| F. Bigger dyno (Standard-2X, 1 GB) and option B | No capacity loss | ~$50/month against Eco | Possible later; owner decision |

**Check on an interval vs at request time with a TTL.** Chosen: at request time with a TTL (`before_request` → if
the interval has passed and no check is running, start one in a background thread; the request is not delayed). A
poller thread per worker would check while the dyno has no visitors, and an Eco dyno sleeps after 30 minutes idle
anyway (it then starts fresh on the next visit, with the current data). Request-time checks cost nothing when idle and
need no thread at import time (tests and `run_app` imports stay quiet). The cost: the first visitor after a publish
gets the old run; the next ones get the new one within the reload time.

**Change key.** S3: the SHA-256 of the pointer's bytes. The pointer pins every file's version and checksum, so the
same bytes always load the same data, and the pointer that was checked is the one loaded (no time-of-check gap).
Folder: names, sizes and modification times; if they change while the folder is read, the reload is abandoned and
retried at the next check (a copy in progress), not refused.

## Decision
1. `app/core/data_reload.py`: each worker checks the source at most once per `SATTRACK_DATA_CHECK_SECONDS` (default
   300; 0 turns checks off), at request time, in a background thread. Owner, 30 Nov 2026: keep 5 minutes ("if the
   cost is only $0.007 a month for 5 mins and it has no noticeable impact on users then happy to use it"). 30 minutes
   was considered: it would save under a cent a month, but the two workers check independently, so they could serve
   different runs for up to one or two intervals.
2. `SATTRACK_DATA_RELOAD`: `auto` (default) = `restart` under gunicorn with S3 (production), `swap` otherwise (local
   folders: CI's Heroku build check, development); `restart`, `swap`, `off` override. `restart` without gunicorn
   falls back to `swap`.
3. **Restart:** on a changed pointer that lists every app file pinned, the worker takes the dyno's reload slot and
   sends itself SIGTERM; gunicorn finishes its requests and starts a replacement, which loads the new run. The
   replacement frees the slot; the other worker then does the same at its next check. One worker always serves.
   Before the SIGTERM the worker stops accepting (its listener leaves gunicorn's poller, under the worker's lock) and
   waits 2 s: gunicorn's gthread worker closes connections it has accepted but not yet read when it stops, which
   reset a request in the first CI run of the gunicorn test. The app gets its worker from gunicorn's
   `post_worker_init` hook in a new `gunicorn.conf.py` (gunicorn reads it from the working directory, so the Procfile
   is unchanged; Dash wraps the SIGTERM handler, so the handler can't be used to find the worker). This uses
   gthread's attributes (`poller`, `_lock`, `sockets`; gunicorn is pinned `<24`); with another worker class it is
   skipped and the plain SIGTERM remains.
4. **Swap:** the worker takes the slot, builds and checks the new copy, puts it in service with one assignment, prunes
   the propagator cache to the new element sets (`keep_satrecs`), collects and `malloc_trim`s, frees the slot.
5. **Request pinning:** `get_app_data()` returns the same copy for the whole request (`flask.g`), so a page or callback
   never mixes two runs even if a swap lands in the middle. Dash callbacks run inside a Flask request.
6. **Fail closed:** a pointer is refused (warning in the log, remembered in the dyno's state folder so it is not
   downloaded again) when its files are missing, unpinned or fail their checksum; when a dataset has no contract in
   `app/contracts`, has no gzip copy, does not parse, or its envelope breaks its contract (dataset name, schema
   number, key, attribution, caution, `count` = number of records); when a dataset the app serves now is missing
   from the new run; or when the build fails. Records are not re-validated: the pipeline validates every record
   against the same contract before it publishes (`export_app_csvs.py`). New datasets are served as soon as their
   run is accepted.
7. **Start-up:** the current run, checked the same way. If it fails and the dyno has a **last good pointer** (written
   after every successful S3 load; it pins its versions, which the bucket keeps for the rollback window), the worker
   starts on that and refuses the new pointer. With no last good pointer (a fresh dyno), it loads as before 4.1: a
   warning for envelope problems, and a missing objects dataset still stops start-up (D-035).
8. The top bar is rendered per page load (`app.layout = serve_layout`), and the server-written page's bar per
   request, so "Data updated" follows the data. ETags are content hashes, so they change with the data by
   construction.
9. Logs name keys, versions, run ids and exception types, never the bucket (the start-up lines that printed
   `s3://<bucket>/...` no longer do). The state folder is named by a hash of the source.

## Browser caches
`/data/*.json` is served `no-cache` with an ETag (D-012): every page load revalidates and gets the new run. An **open**
page keeps what it loaded: the globe's `objects`, and whatever it fetches later in the same page (`object_detail` on
the first selection, `search` after the first positions) may then come from the newer run. The effects are small:
a selected object missing from the newer detail file shows "no details"; a search hit for an object launched in the
newer run is not on the globe. Recommendation: **no change now**. If several runs a day make it noticeable, the
viewer's existing HEAD request on the data file (clock offset, `viewer.js serverClock`) can compare the ETag and offer
"New data: reload", or the page can request `/data/<name>.json?run=<id>` for the run it started with.

## Evidence
- `tests/app/test_data_reload.py`: change detection (unchanged pointer reads nothing; one GET per check on a fake S3,
  the checked pointer is the loaded one), swap with a new dataset, each way of refusing (schema, count, unreadable,
  no contract, dropped dataset, failing read, precheck, start-up fallback), unreachable pointer retried, folder
  changing during the read retried, one worker at a time, stale slot taken over, restart hand-over, mode choice,
  TTL poke; 8 threads reading while a swapper swaps as fast as it can (no request sees two runs, 200 requests); the
  whole path on the sample in a temp folder (new dataset served, objects ETag changes, "Data updated" changes in the
  top bar and on `/satellite/<id>`, propagator cache pruned, a broken publish afterwards refused); and, on Linux in CI,
  gunicorn with 2 workers in restart mode: the dataset the pipeline adds is served by both workers after both restart,
  with no failed request.
- Measurements above: Heroku runtime metrics (30 Nov 2026), `tracemalloc` and Windows working-set counters on the
  full 28/29 Nov exports.

## Consequences
- **S3 cost:** at most one GET of ~3 KB per worker per 5 minutes while visitors arrive: 2 × 288 = 576 a day if the
  dyno never sleeps, ~17,000 a month ≈ **$0.007/month** at $0.0004 per 1,000 GETs (eu-west-1); none while asleep. Each
  accepted run costs a reload per worker: ~13 GETs and ~14 MB per worker, ~$0.00001 in requests; the dyno is in the
  EU region with the bucket, so no transfer charge.
- Each run (restart mode) costs each worker a boot: ~20–40 s of one worker's capacity, and the start-up memory peak
  that boots already have. With several runs a day (the 4.1 schedule proposal), several such restarts a day.
- An in-flight request longer than gunicorn's graceful timeout (30 s) on a restarting worker is cut (a very slow
  download of a data file).
- The dyno's state folder (`$TMPDIR/sattrack-reload-<hash>`) is lost when the dyno restarts; refused pointers are then
  tried once more by the first worker, and a fresh dyno has no last good pointer (point 7).
- The propagator cache no longer depends on its 100,000-entry clear to bound memory after reloads (D-005's revisit
  note); `satrecs_for` reads each key once, so a concurrent prune or clear can't make it fail.

## Update, 30 Dec 2026: one worker, and less memory held
The live app runs **one** gunicorn worker (`WEB_CONCURRENCY=1`), not the two this record was written for: read "one
worker at a time" above as "the only worker". While it restarts, no second worker serves.

Heroku then reported 563 MB just after a restart and up to 829 MB later, over the 512 MB limit (R14: it swaps to disk
and slows down; R15 stops it at twice the limit). Four changes, none of which alters a page or a file:
- `app/core/shared_json.py` reads a dataset with each repeated text value held once. The catalogue repeats a few
  thousand names across its records, and `json.loads` makes a new string for each.
- The Data section's page cache holds its pages compressed.
- After start-up the memory used only for building is handed back to the system (`release_memory`, before used only
  after a swap).
- In restart mode the start-up data is then frozen (`gc.freeze`): it lives as long as the worker, so the garbage
  collector need not walk it, which also read it back from swap. Swap mode doesn't freeze, as it must free old copies.

The effect on Linux is an estimate until it is live. If the app still sits above 512 MB a day after the deploy, the
next step is fewer allocator arenas (`MALLOC_ARENA_MAX=2`, a Heroku setting), then a larger dyno.

## Revisit when
- The build's peak shrinks (e.g. `object_detail` parsed once into what each consumer keeps, or streamed), or the dyno
  grows: the swap's peak then fits, and `SATTRACK_DATA_RELOAD=swap` gives reloads without capacity loss.
- Heroku shows R14 (memory quota exceeded) around restarts: lower the start-up peak first (above).
- Runs become frequent enough (hourly) that restarts cost visible capacity, or open pages mixing runs is reported:
  the browser options above.
- The app moves off gunicorn or off Heroku: restart mode depends on gunicorn's graceful worker exit.
- gunicorn is upgraded (24+) or the worker class changes: re-check `stop_accepting` against the gthread worker; the
  Linux gunicorn test in `tests/app/test_data_reload.py` fails if requests are reset again.

## Related
D-005 (propagator cache), D-010 (dataset contracts and envelope), D-012 and D-068 (gunicorn workers and threads),
D-035 (objects dataset required at start-up), D-064 (the re-entry datasets), roadmap 4.1.

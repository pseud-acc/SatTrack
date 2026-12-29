# D-111 Close-pass history: every prediction kept, the previous day re-screened with newer element sets

**Status:** Accepted (owner, 22 Dec 2026: route B, then the design with one change: a 48-hour catch-up instead of 24, and a light Predicted / Re-screened indicator) · **Date:** 2026-12-22 · **PRs:** #223 (record only)
**Component:** `pipeline/run_pipeline.py` stage 4a and a new re-screen stage after it, `pipeline/scripts/screen_close_passes.py`,
warehouse schema `screen`, the `close_passes` dataset and its contract, new history files under `app/close_passes/`,
`infra/state/sattrack_state.py` (publishing them), the app's data routes, Events > Close passes · **Tier:** full (hard to
reverse: a public record of past near-misses that, once published, can't be taken back by the app's reload rule; a
new stage in every run; storage that grows every day)
**Builds on:** D-097 (the screen and the page), D-098 (the screen in every run, last good kept), D-099 (the error bar
and test bench), D-087 and D-101 (the orbit history store and the hourly capture), D-102 and D-106 (per-object files
on demand, the `app/history/` publish pattern), D-069 (app memory, reload refuses a dropped dataset), D-078 (6-hourly
schedule, 3-hour gate), D-108 (Events URLs).
**Number:** D-111, checked on 22 Dec 2026: D-110 is used by #220 (`test/budget-median-frames`); no other open PR uses
D-111.

## Context
Today each 6-hourly run screens the next 24 hours and **replaces** the stored screen (D-098). A pass that has happened
is shown faded until the next run drops it, and then it is gone: SatTrack keeps no record of what it predicted, and
never looks again once newer element sets arrive. Two routes were put to the owner: (A) keep the predicted passes from
now on, or (B) keep them and also re-screen the recent past with newer data. The owner chose **B** (22 Dec 2026):

> "Close pass history - preference is B. So each run does a rescreen of the previous day (or 6 hours from last run -
> i.e. covers the newest "historic" orbital data). Distinction is always - any pass in the future calculated as of the
> last TLE pull should be clearly flagged as a prediction (even if time has now passed). And then any pass calculated
> as part of a rescreen should be flagged as such (however, caveat being TLEs are extracted every 6 hours - so there
> could have been a more precise TLE that shows the actual pass and/or element sets from operators)"

So this record designs:
1. **Predictions:** every run's forward passes kept, labelled *predicted*, with the time of the element-set pull they
   came from, kept after their moment has passed.
2. **Re-screens:** each run also screens a recent past window again with newer element sets, labelled *re-screened*,
   with each object's element-set epoch.
3. How the two relate and how the page tells them apart; the caveat wording; storage, publishing, memory, run time,
   failure handling and backfill.

Constraints that shape it:
- **No new Space-Track request.** GP stays at most once an hour (CLAUDE.md). The re-screen reads element sets the
  pipeline already holds: the build DB's objects records (this run's pull) and the orbit history store's recent months,
  which `pipeline.yml` already downloads before each run (`orbit_history_monthly.py fetch --mode recent`).
- **Unattended, deterministic, fail closed** (CLAUDE.md "Pipeline design"): same inputs, same output; a failure keeps
  the last good data and warns.
- **The app refuses a reload that drops a dataset it serves** (`app/core/data_reload.py`, D-069, D-098), and every
  published dataset needs a contract in `app/contracts/`.
- **Memory:** Heroku dyno 512 MB, 2 workers; D-069 measured 449 MB at rest (about 63 MB headroom), since spent in part by
  D-102 (an 8 MB per-worker history cache and the 1.8 MB recent-manoeuvres dataset).
- **The caution** on every output carrying Space-Track fields: public TLEs must not be used for conjunction assessment;
  close passes are screening, not collision predictions, and never carry a collision probability (D-097, decided).

## Evidence (measured 22 Dec 2026 unless stated)

### What the screen costs and weighs today
| Figure | Value | Source |
|---|---|---|
| 24 h screen, laptop, 4 workers, 29,130 objects | **301 s**, 1,171 passes | D-098 evidence (16 Dec 2026) |
| 24 h screen, GitHub runner, 4 workers, 29,958 objects | **at most 314 s** for screen + store + orphan cleanup + swap: the stage's window starts 15:20:00 (the stage's start minute) and the export's `generated_at` is 15:25:14 | live `close_passes` envelope of run `run_2026-12-22T151829Z`, read from `https://www.sattrackapp.com/data/close_passes.json` |
| Pipeline job wall time, before the screen | median **5.6 min** (8 scheduled runs, 16–17 Dec) | `gh run list --workflow pipeline.yml` |
| Pipeline job wall time, after the screen | median **9.4 min**, range 7.5–11.9 (19 scheduled runs, 18–22 Dec; also includes the orbit-history step of #195) | same |
| Passes in one 24 h screen | **1,226** (300 debris x debris) on 22 Dec; 1,171 and 1,188 in D-098 and D-099's runs | live envelope; D-098; D-099 |
| Published size of one screen | **166,395 B** Brotli, **245,087 B** gzip, 1,799,952 B JSON: 136 / 200 / 1,468 B per pass | the 22 Dec 15:17 run's public log (`uploaded app/close_passes.json.br`) and the live file |
| Warehouse size of one screen | about **195 B per pass** as zstd Parquet (238,470 B for 1,226 passes); DuckDB 524 KB for the same table (256 KB block granularity), 138 B per pass when 31 copies are stored | the live records loaded into DuckDB 1.5 / Parquet locally (scratch measurement, not committed) |
| A paired history record (prediction + re-screen of one pass, both geometries, object facts once) | about **259 B** Brotli, **382 B** gzip, 2,676 B JSON per pass | the live records paired with a jittered copy as the re-screen (scratch measurement) |

### How fresh the newest element sets are at run time
The 22 Dec 15:18 run's objects dataset (also from the live site), the 29,958 low-orbit objects with sets at most 10 days
old (the same 29,958 the screen used): age of each object's newest element set when the run started.

| Age under | 7 h | 9 h | 12 h | 15 h | 18 h | 21 h | 24 h | 36 h | 48 h |
|---|---|---|---|---|---|---|---|---|---|
| Objects | 0.0% | 16.3% | 46.7% | 66.0% | 74.6% | 79.5% | 83.3% | 91.5% | 94.3% |
| Pairs, both objects (if independent) | 0.0% | 2.7% | 21.8% | 43.6% | 55.6% | 63.2% | 69.4% | 83.7% | 89.0% |

The youngest set was **5.5 hours** old; the median **12.5 h** (payloads 11.5 h, rocket bodies 11.4 h, debris 15.1 h,
unknown 34.6 h). Space-Track publishes a set some hours after its epoch, so **at run time no object has an element set
dated within the last 5.5 hours.** Read the other way: for a pass L hours before the run, the share of objects with a
set dated after the pass is the "Objects" row at L. A set dated after the pass was fitted on tracking that spans the
pass (GP doesn't publish the fit span; the epoch after the pass is the proxy), so the pass is inside its data rather
than extrapolated. One run's snapshot: to be re-measured over a week in the build PR.

### Timing errors, for matching
D-099's bench puts almost all error along the path. Along-path error divided by orbital speed (about 7.6 km/s) gives
the timing shift: the worst cell, Starlink under 450 km at 48–72 h, 95th percentile 1,249 km, is about **164 s**; at
12–48 h (the age of most sets at a pass) the same cell's 95th percentile is 140–401 km, about **18–53 s**. Two separate
crossings of one pair are about half an orbit apart (about 45 minutes in low orbit).

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **O1. Re-screen the window since the previous run** (about the last 6 h; the owner's "6 hours from last run") | Quarter of a 24 h screen (about 1.3 min); the re-screened result appears 0–6 h after the pass | **No object has a set dated after any pass in that window** (0% under 7 h, above): every re-screen extrapolates forward from sets older than the pass. It is a prediction 6 h fresher, not hindsight. Pairs where neither object got a new set repeat the prediction exactly | Weak for the accuracy objectives: it measures little the forward screen doesn't |
| **O2. Re-screen the whole previous day every run** (rolling 24 h; the owner's "previous day") | Each moment re-screened four times, the last at 18–24 h with sets dated after the pass for 75–83% of objects | A full second 24 h screen each run (+ about 5 min); four re-screens of every moment (4x the rows, or overwrites, against "never overwritten"); the first three are as weak as O1 | Same data quality as O3 at four times the cost |
| **O3. Re-screen the previous day one slice per run, lagged (chosen)**: each run re-screens from where the last re-screen ended up to 18 h before the run, normally a 6 h slice that ended 18–24 h ago | Each moment re-screened **once**, when 75–83% of objects (56–69% of pairs, both) have a set dated after it; quarter cost; covers the previous day over four runs, as the owner asked; "newest historic data" for that slice | The re-screened figure appears 18–24 h after the pass, not straight away (the page shows the prediction meanwhile, labelled) | Best for the accuracy objectives: predicted vs re-screened at a fixed lag is a clean, repeatable measurement; the same slice logic takes SupGP or operator sets later |
| O4. Keep predictions only (route A) | Cheapest: a table append | Never looks again; no check of what was predicted | Leaves the accuracy objectives without a feedback loop |
| O5. Re-screen only where a newer element set exists for either object | Skips pairs whose result can't change | A catalogue screen can't skip pairs cheaply (one grid for all objects); new pairs, the ones the prediction missed, come from objects with new sets anyway; adds a rule with little saving. Kept instead as a **flag** on every re-screened pass (O3 includes it) | The flag lets the page say "same element sets as the prediction" |
| O1 + O3 together (quick and final re-screen) | A first look straight away, a better one a day later | Half a 24 h screen per run; two re-screens per moment to show and explain | Possible later if the owner wants a same-day look |

**Element sets for the re-screen:**
| Option | For | Against |
|---|---|---|
| **E1. Per object, the earliest set dated at or after the slice's end; the newest if there is none (chosen)** | Shortest backward span across the pass; least chance a manoeuvre after the pass is propagated back across it (a burn makes the newest set wrong for the past) | Reads the recent store months already downloaded each run (no new request); one more input to check |
| E2. Per object, the newest set (the build DB's objects records, as the forward screen) | No new input at all | At the 18 h lag the newest set is a median of about 6–12 h after the pass; for manoeuvring satellites (Starlink) a burn in that gap moves the re-screen the wrong way |

## Decision (accepted, 22 Dec 2026)

### 1. Predictions: every run's forward screen kept, labelled
- The forward screen is unchanged (D-098: 24 h, every pair, 1 km). In the same transaction that replaces
  `screen.close_pass`, the run **appends** its passes to `screen.close_pass_prediction`, each with `run_id`,
  `element_pull_utc` (the time of this run's Space-Track GP request, from the ingest stage), `pass_key`, and
  `lead_h` (hours from the pull to the pass). Nothing in it is ever updated or deleted except by the retention rule.
- `pass_key` = closest moment to the whole second (UTC) + the lower catalogue number + the higher one, e.g.
  `2026-12-22T17:03:41Z|25544|48274`. Unique within a run; the same pass predicted by two runs has two keys a few
  seconds apart, matched by the rule in 3.
- The **prediction shown for a past pass is the last one made before it** (the run whose pull came last before the
  moment, lead 0–6 h plus the sets' own age): the owner's "calculated as of the last TLE pull". The earlier runs'
  predictions of it stay in the warehouse for analysis (how a prediction changes with lead time) and are not published.
- It stays labelled **Predicted** after its moment has passed, in the data (`record_kind: "prediction"`) and on the page.

### 2. Re-screens: the previous day, one slice per run (O3), with the earliest later sets (E1)
- **New stage `screen:close_pass_rescreen`**, right after the forward screen (4a) and before orphan cleanup and the swap,
  in its own process like 4a.
- **Window:** from `rescreen_covered_until` (stored in the warehouse) to **18 hours before this run's start minute**
  (`RESCREEN_LAG_H = 18`). Normally 6 h; after the 3-hour gate's shortest spacing, 3 h.
- **Catch-up when runs are skipped or the stage fails:** the next run's window simply starts where the last good
  re-screen ended, so nothing is screened twice and nothing is skipped, **up to 48 hours** (`RESCREEN_MAX_H = 48`,
  owner, 22 Dec 2026: "48 hours recovery time instead of 24"; about twice a forward screen's cost). If more than 48
  hours are uncovered, the newest 48 hours are re-screened and the older span is recorded as a gap
  (`screen.close_pass_rescreen_gap`), never filled by the scheduled run (only by a backfill, section 9). This keeps
  every run inside its budget, however long an outage was.
- **A catch-up longer than 24 hours runs as consecutive sub-windows of at most 24 hours, oldest first, each in its
  own transaction** that stores its rows and advances `rescreen_covered_until`. Each sub-window is cut into the same 4
  worker slices as a forward screen, so no worker holds more than the forward screen's 6-hour slice (about 133 MB,
  D-098), and a budget that runs out part way keeps the sub-windows already done.
- **First run:** `rescreen_covered_until` starts at the stage's first run minus 18 h, so history begins then; nothing
  earlier is re-screened automatically.
- **Element sets:** per object, the earliest set dated at or after the window's end, from the orbit history store's
  recent months (already downloaded before the run) and this run's pull (the build DB's objects records); if an object
  has none, its newest set. Ties: the higher `GP_ID`. The objects screened are the same as the forward screen's (the
  objects analysis), so the catalogue facts and rules (LEO, sets at most 10 days old judged at the window end, 1 km,
  1 km/s, no same-constellation pairs, every pair) are identical. If the store's recent months did not download, the
  stage **skips** (warns, coverage not advanced; the next run catches up) rather than fall back to E2: results never
  depend on which input happened to arrive.
- **Targeted re-check:** every pass whose last prediction falls in the window and is not matched by the re-screen (it
  is no longer under 1 km) is re-computed for that pair alone with the same sets, refining the closest moment within
  ±10 minutes of the predicted one, and stored with its re-screened distance up to 50 km (beyond that, or no minimum
  in the interval: "no close approach"). About 1,200 single-pair refinements a day: seconds.
- **Stored:** `screen.close_pass_rescreen` (append-only): the same record as the forward screen (D-098/D-099 fields,
  ranges included) plus `rescreen_run_id`, `element_pull_utc` of this run, `pass_key`, `found_by` (`screen` or
  `recheck`), and per object `epoch` (already in the record), `flag_set_after_pass` (the set is dated after the pass)
  and `flag_newer_than_prediction` (a later set than the one the last prediction used). One row per run in
  `screen.close_pass_rescreen_run`: window start and end, lag, catch-up hours, gap if any, objects screened, passes
  found, re-checks, share of objects with a set after the window end, element choice rule version, duration, status.
- Labelled **Re-screened** in the data (`record_kind: "rescreen"`) and on the page. A re-screen is never written over a
  prediction.

### 3. How a prediction and a re-screen are paired
- **Same pass** = the same two objects (unordered) with closest moments **within 600 s** of each other. 600 s is more
  than three times the worst 95th-percentile timing shift measured by D-099 (about 164 s) and well under the 45
  minutes between two crossings of one pair. Matching is one-to-one, nearest moment first (ties: the smaller distance).
- Each published history record is **one pass event** with two parts, either of which can be missing:
  `predicted` (the last prediction: moment, distance, ranges, both objects' epochs and ages, `element_pull_utc`,
  `lead_h`) and `rescreened` (the same fields from the re-screen, plus `found_by` and the two flags). The pair's
  catalogue facts are written once. Event id: the prediction's `pass_key`, or the re-screen's when there was no
  prediction.
- Cases the page can name:
  - both, and both under 1 km: "Predicted 640 m · Re-screened 410 m";
  - predicted, re-checked farther: "Predicted 640 m · Re-screened 3.2 km, no longer within 1 km";
  - re-screen only: "Found on re-screen; not in the predictions (they put this pair more than 1 km apart, or an
    element set was too old to screen)";
  - prediction only, re-screen not yet run: "Re-screen due about [time]"; re-screen gap: "Not re-screened (no data
    for this period)";
  - neither object has a newer set: "Re-screened with the same element sets as the prediction".
- Never overwritten: a later re-screen of the same moment (only from a backfill or a method change) is appended with
  its own run and method version; the page shows the latest re-screen and says which method made it.

### 4. What the page says (wording accepted 22 Dec 2026)
Layout and controls go through a design round (mocks on real data, A/B) before the build; this record fixes the labels,
the caveat and one presentation constraint.

**Presentation constraint (owner, 22 Dec 2026):** "For predicted vs. rescreened - keep the badge/indicator light as i
dont want there to be too much visual bloat". The Predicted / Re-screened distinction is shown with a **light badge or
indicator of minimal visual weight**: no extra table columns, no extra panels or cards. The full wording below lives
where the page already explains itself (the folded "How this is worked out" panel and the card's existing detail), not
as new blocks. The mock round must respect this; a mock that adds a column or panel for the distinction is out.

Wording:

> **Predicted:** worked out ahead of time from the public element sets SatTrack collected from Space-Track at
> [pull time, UTC]. It stays a prediction after the moment has passed.
>
> **Re-screened:** worked out again about a day later, from the element sets SatTrack had by then, most of them dated
> after the pass. SatTrack collects element sets every 6 hours, so a more precise set from in between, or the
> operator's own orbit data, could show a different distance. A re-screen is still SGP4 on public element sets: a
> better estimate, not a measurement of what happened.
>
> Public element sets must not be used for conjunction (collision) assessment. These close passes are SatTrack's own
> screening of them, not collision predictions. Orbital data: USSPACECOM via Space-Track.org.

The ± uncertainty (D-099) is shown on both parts, each for its own element-set ages; a re-screen with sets dated after
the pass is outside the bench's measured ages (it interpolates), so its ± is labelled "measured for predictions; likely
smaller here" until the bench measures that case. No collision probability on either, ever (D-097).

### 5. Storage and retention (warehouse, schema `screen`)
| Table | Rows | Kept |
|---|---|---|
| `close_pass`, `close_pass_run` | the current forward screen (unchanged, D-098) | replaced each run |
| `close_pass_prediction` | every run's forward passes: about 4 runs x 1,226 = **4,900 a day** | 92 days |
| `close_pass_rescreen`, `close_pass_rescreen_run`, `close_pass_rescreen_gap` | about **1,226 a day** (one re-screen of each moment) plus re-checks | 92 days |
| `rescreen_covered_until` | one row | always |

Estimated size at about 195 B per pass (Parquet figure above; DuckDB is close at scale): predictions about 29 MB a
month, re-screens about 7 MB a month, **steady state about 110 MB at 92 days**. Schema `screen` is neither dbt-managed
nor `raw_*`, so orphan cleanup leaves it (D-098). The warehouse file is downloaded and uploaded every run, so its
current size and that transfer time are to be measured in the build PR (decision 5: 92 days accepted; if the transfer grows noticeably, move closed months out to
Parquet rather than shorten what is published).
Beyond 92 days the published day files (6) are the record, and any day can be recomputed from the orbit history store
(the same sets, the same code version), which keeps every element set for good (D-087).

### 6. Published: day files on demand plus a small index (the D-102/D-106 pattern)
- `close_passes` (in memory, unchanged in shape): gains optional `element_pull_utc` in the envelope and
  `record_kind: "prediction"` on each record. Contract `app/contracts/close_passes.schema.json` updated (optional
  fields, so a stored screen without them is still published).
- **New `app/close_passes/history/YYYY-MM-DD.json` (.br and .gz)**: one UTC day's pass events (section 3), with the
  Space-Track citation, GCAT and CelesTrak credits, the caution, the method versions (screen rules, error table,
  element choice rule), the day's coverage (hours predicted, hours re-screened, gaps) and `status`: `open` until the
  day's last re-screen slice is done (normally by the end of the next day), then `frozen`. A frozen day is never
  rewritten by the scheduled run. About 1,226 events a day: **about 0.32 MB Brotli and 0.47 MB gzip a day, about
  24 MB a month for both** in S3 (a few cents a year). Each run rewrites only the open days it touched (2 to 3 files).
  Contract `app/contracts/close_pass_history_day.schema.json`.
- **New optional dataset `close_pass_history_index`** (in `current.json`, in memory): one row per published day
  (date, status, counts by group, coverage, file checksums), about 365 rows a year, a few KB compressed. Being a
  dataset, it is pinned by the pointer and **can never be dropped once published** (D-069): the pipeline always
  publishes it once it exists, and never removes a day from it. Contract
  `app/contracts/close_pass_history_index.schema.json`.
- **App:** a route `/data/close_passes/history/<date>.json` answers from the published day files through a per-worker
  cache of at most 4 MB (about five days in both encodings), as D-102's history route does; 404 for a day not in the
  index. Memory added: the cache cap plus the index, about 4 MB per worker, inside the headroom left after D-102. No
  history is held in memory.
- **Publishing:** `infra/state/sattrack_state.py` gains a step like D-106's `push-history`: upload changed day files,
  then the index dataset with the run's pointer (index last). A code change in the build PR; no AWS resource changes
  (the files live under the existing `app/` prefix the reader key can read).

### 7. Run time
- **Re-screen of a 6 h slice:** a quarter of the 24 h screen, about **75–80 s** on the runner (a quarter of at most
  314 s; 75 s on the laptop from 301 s), plus about 10–20 s to read the store's recent months, choose sets and start
  the workers, plus seconds for the re-checks: **about 1.5–2 minutes a run**. The job's median would go from 9.4 to
  about 11 minutes.
- **Largest catch-up (48 h, decision 8):** two 24-hour sub-windows, each about a forward screen: at most about
  2 x 314 s = **10.5 minutes** on the runner (2 x 301 s = 10 minutes on the laptop), plus about 10–20 s of set
  choice and worker start-up per sub-window and seconds of re-checks: **about 11 minutes**. A 24-hour catch-up is
  about 5.5 minutes.
- **Budgets:** the same as the forward stage, since a 48-hour catch-up would not fit the 10 minutes first proposed for
  24: **20 minutes** for the screen (workers stopped past it) and **25 minutes** for the process (killed past it), i.e.
  `RESCREEN_BUDGET_S = 1200`, timeout 1500 s. That is about 1.9 times the 48-hour estimate, and about 10 times a normal
  6-hour slice.
- **Whole job:** normal runs about 11 minutes (median 9.4 today plus 1.5–2). A run after an outage with a full 48-hour
  catch-up about **21 minutes** (9.4 + 11). Worst case, both screen stages at their process limits: 9.4 + 25 + 25,
  **under about 60 minutes** (an upper bound: the 9.4 already includes the forward screen's own few minutes), half the
  job's **120-minute timeout** and far inside the 6-hour interval. The **3-hour gate** (D-078) is unaffected: it
  counts from the last promoted run, runs still start 6 hours apart, and even a 60-minute run ends 5 hours before the
  next. D-078's revisit trigger (runs *regularly* over an hour) is not reached: a long catch-up happens only after an
  outage, and even then the estimate is about 21 minutes.
- If the budget runs out part way, the sub-windows already committed stay and the next run carries on from there with
  the same bounded window; after two budget failures in a row on the same sub-window the run re-screens only the
  newest 6 hours and records the rest as a gap, so a slow runner can't stall history (deterministic: the rule reads
  the run table).

### 8. Failure handling, determinism, unattended running
- The re-screen stage writes its rows, its run row and the new `rescreen_covered_until` in **one transaction**; any
  error, the budget, or a half-written store leaves all three as they were and the stage warns (the run is `warn`, the
  owner gets the usual email; never holds a unit). The forward screen and the tracker's data are unaffected.
- Predictions are appended in the forward screen's own transaction, so a failed forward screen appends nothing (and
  keeps the last good screen, D-098).
- A whole run that fails before the swap discards the build DB, appended rows and coverage pointer together, so the
  next run's catch-up covers the span. Consistent by construction.
- Deterministic: window, set choice, matching and ids depend only on the run's start minute, the stored coverage and
  the element sets; ties are broken by catalogue number and `GP_ID`. Same inputs, same rows (tested in the build PR).
- Unattended: no list, review or lookup; nothing needs a human more often than every 14 days.
- The export publishes day files from what the warehouse holds; a failure building a day file leaves the published one
  and warns; the index is published every run once it exists.

### 9. Backfill (not asked for; none for now, decision 7; the options for later)
| Option | What it gives | Cost |
|---|---|---|
| (a) Predictions since 18 Dec 2026 from earlier versions of `app/close_passes.json` in the bucket (the pointer pins object versions, D-069) | The forecasts already published since #186, labelled as predictions | Needs the owner's go to read S3 versions; depends on how long noncurrent versions are kept (lifecycle rule not checked here) |
| (b) Re-screens of past days from the orbit history store (our capture since 16 Nov 2026, the 2026 SatChecker fill, the yearly archive before) | A re-screened record for any past day, labelled "re-screened (backfill)" | About 5 minutes of runner time a day (24 h screen): a month about 2.5 hours, 16 Nov to today about 3 hours, a year about 30 hours; a hand-run job or one-off workflow (workflow change: owner's go) |
| (c) None (chosen for now, decision 7) | History starts the day the build ships | Nothing |

### 10. Not changed
The forward screen's rules, window and budget (D-097, D-098); the error bar method (D-099); the GP fetch and its
guard; the schedule and gate (D-078); no new source.

## Consequences
- Every run takes about 1.5–2 minutes longer (about 11 after a 48-hour outage), with its own 20 / 25-minute budget.
- Schema `screen` gains five append-only tables, bounded at 92 days (about 110 MB, to be measured against the
  warehouse's current size).
- A new published file family (`app/close_passes/history/`), a new index dataset and two new contracts; once the index
  is published it must be published in every later run (the app refuses a run that drops it).
- The page gains past passes with two clearly separate labels, shown as a light badge or indicator (no extra columns
  or panels); the wording above goes in the page's existing explanation and in each day file.
- The history becomes a validation set for the accuracy objectives: predicted vs re-screened distance and moment by
  lead time, object class and set age, beside D-099's bench.
- Build in two PRs: (1) pipeline (tables, re-screen stage, day files, index, contracts, state script,
  tests: matching, catch-up and gaps, determinism, fail closed, the app refusing a dropped index); (2) the page, after a
  mock round.

## Revisit when
- **D-101's hourly capture goes live:** sets every hour, not every 6; rerun the freshness table, consider a shorter lag
  (more objects have a set after the pass sooner), and update the caveat ("every 6 hours").
- **SupGP precedence (D-091) or operator ephemerides are adopted** for any object: the re-screen takes the better source
  per object in the same set-choice step and names it per object; the caveat changes for those objects.
- **The freshness table, re-measured over a week, differs** much from 22 Dec's (e.g. under 70% of objects with a set
  dated after the pass at 18–24 h): change `RESCREEN_LAG_H`.
- **The re-screen stage takes over 5 minutes** in normal runs, or a 48-hour catch-up takes over 15 minutes, or catch-ups hit the budget twice in a month.
- **Passes grow past about 3,000 a day:** day files pass about 1 MB Brotli; consider splitting by group.
- **The warehouse transfer time grows noticeably** with the 92-day tables: move closed months out to Parquet in the
  store.
- **D-092 manoeuvre detection is wired into the run:** flag re-screens where an object manoeuvred between the pass and
  its chosen set.
- **The owner asks for a same-day look** at past passes: add O1 as a quick re-screen beside O3.

## Decisions log (owner, 22 Dec 2026)
The owner's answers to the nine questions put in this PR: "For close passes. Agree with all except 8 - 48 hours
recovery time instead of 24." and "For predicted vs. rescreened - keep the badge/indicator light as i dont want there
to be too much visual bloat".

| # | Question | Decided | Why (from the analysis above) |
|---|---|---|---|
| 1 | Which re-screen window? | **O3**: the previous day, one slice per run, 18 hours behind (as recommended) | At run time no object has a set dated within the last 5.5 hours, so O1 only re-predicts; at 18–24 hours 75–83% of objects have a set dated after the pass; a quarter of O2's cost, each moment re-screened once |
| 2 | Which element sets? | **E1**: per object the earliest set dated after the slice, else the newest (as recommended) | Shortest span back to the pass; less risk of carrying a later manoeuvre backwards; no new download |
| 3 | Which prediction sits beside the re-screen? | **The last one made before the pass** (as recommended); earlier runs' predictions kept in the warehouse, not shown | The owner's "as of the last TLE pull" |
| 4 | Re-check predicted passes no longer under 1 km? | **Yes, re-screened distance up to 50 km** (as recommended) | Otherwise a pass that turned out farther apart disappears |
| 5 | Retention | **92 days in the warehouse; published day files kept for good**, frozen once the day's re-screen is done (as recommended) | Bounded warehouse (about 110 MB); the public record stays; any day can be recomputed from the store |
| 6 | Publishing shape | **One file per day on demand plus a small index dataset**; no history in memory (as recommended) | About 0.3 MB a day Brotli; about 4 MB of cache per worker |
| 7 | Backfill | **None for now** (as recommended) | Revisit after a month of live history |
| 8 | Catch-up limit | **Changed: 48 hours per run** (recommended 24); anything older recorded as a gap | Owner: "48 hours recovery time instead of 24". Run as 24-hour sub-windows, oldest first; budget raised to 20 / 25 minutes (section 7) |
| 9 | Page wording | **Draft accepted** as the starting point; **plus a presentation constraint**: the Predicted / Re-screened distinction is a light badge or indicator, minimal visual weight, no extra columns or panels; the mock round must respect it | Owner: "keep the badge/indicator light as i dont want there to be too much visual bloat" |

## Related
D-097 (the screen and the page), D-098 (the screen in every run), D-099 (the error bar and test bench), D-087 (orbit
history store), D-101 (hourly capture), D-091 (SupGP), D-092 (manoeuvre detection), D-102 and D-106 (files on demand,
`app/history/` publishing), D-069 (memory and reload), D-078 (schedule and gate), D-108 (Events URLs: the history lives
under `/events/close-passes`), D-008 (no compiled tracker data). The owner's saved close-approach sources (TODD,
Starlink ephemerides, SupGP, CARA, Orekit; unverified) bear on the "later or operator ephemeris" caveat, not on this
design.

## As built (PR 1, pipeline; 23 Dec 2026)
Built as accepted in sections 1 to 8, in `pipeline/scripts/screen_close_passes.py` (predictions appended in the
forward screen's own transaction), the new `pipeline/scripts/close_pass_history.py` (stage `screen:close_pass_rescreen`
after 4a, and stage `screen:close_pass_history` for the day files), `pipeline/scripts/export_app_csvs.py` (the index
dataset), `infra/state/sattrack_state.py` (day files after the export's checks and before its files and the pointer),
`app/core/close_pass_history.py` (the route) and three contracts. The page is the next PR. Where the build had to choose:

- **Two more tables in `screen`:** `close_pass_prediction_run` (each forward run's window, so "the last run that
  covered a moment" works when that run found nothing, and a day's predicted hours can be stated) and
  `close_pass_history_day` (one row per published day with its files' SHA-256s; never deleted). The index must outlive
  the 92-day retention and the export reads the live file read-only after the swap, so the day files are built before
  the swap by their own stage and recorded there; the export publishes the index from it.
- **The shown prediction:** from the run whose forward window covers the moment and started last before it (a later
  covering run that found nothing means none is shown). A pass on a run boundary predicted by both runs (same pair
  within 600 s) keeps the later run's.
- **Matching at re-screen time** sees 600 s either side of the sub-window (the previous window's stored rows, and the
  screen run 10 minutes past the window's end, for matching only), so a pass on a boundary is not re-checked for nothing.
- **Why not re-screened** is recorded per pass: `rescreen_state` due / gap / not_rescreened / rescreened, with the gap's
  reason (`more_than_48_h_uncovered`, `budget_failed_twice`) or the object's (`no_set_within_10_days`,
  `catalogue_number_gone`, `not_in_low_orbit`); a skipped stage shows as "due" plus the day's `latest_rescreen`
  (status and reason). Re-checks record `beyond_50_km` or `no_minimum_in_interval`.
- **Run rows on a skip or a budget failure:** the two-failures rule reads the run table, so these two paths add their
  run row (nothing else). Any other error leaves every table as it was (tested).
- **E1 candidates:** the store's `spacetrack_gp` and `spacetrack_gp_history` sets, this run's `raw_spacetrack.gp`
  (with GP_IDs) and the objects record's own set; SatChecker's copies are left out (D-096 keeps them to analyst views).
  "Store months not downloaded" = no `orbit_history_cache/recent_plan.json` in a run with the bucket, or a month before
  the run's own with no store file.
- **`element_pull_utc`:** the start of the newest successful GP request in the ops DB's `audit.ingestion_call` (an
  earlier run's when GP was skipped as fresh).
- **`flag_newer_than_prediction`** compares epochs to the second, as the records carry them.
- **Publishing (owner, 23 Dec 2026: "Hold back history files"; "Yes, leave public"):** every day in the run's index
  must have both files either from this run, with the SHA-256 the index names, or already in S3 with it. If not, only
  the history is held back: no day file is uploaded, the pointer names the previous index (its exact versions) and
  the rest of the run goes live. The same applies when the export lost the index, so the app's D-069 reload never
  sees the index dropped. What is in S3 is recorded in `warehouse/close_pass_history_published.json`
  (day -> SHA-256s, the index's pointer entries), written after the pointer; the pipeline role can read `warehouse/`
  but not `app/`, so no permission change is needed. `pull` copies the record into the data dir, and the day step
  writes out again, with the same bytes, every day the record lacks, frozen days included. So the next good run
  catches up within the 92-day retention. A frozen day that was never published may be replaced; a published one never
  is. The route is public from merge, with no flag. The version is 2.22.0 because the index and day URLs are new
  public data.

**Measured (laptop, 2 workers, the live 20 Dec objects: 32,721 records, 29,888 screened; the live 19 Dec 21:20 screen
as the predictions):** a 6-hour slice **76 s** (307 passes, every prediction matched), a 24-hour sub-window **354 s**
(1,224 passes; 5 not re-screened: an object's set too old at the window end or its number gone); day step 5 to 9 s.
Warehouse: +0.8 MB (6 h) and +1.05 MB (24 h) on a 2.4 MB file at this scale (256 KB blocks); with 92 days of copies
(447,356 predictions, 111,839 re-screens) **+85 MB** (about 152 B a row; copied rows, so likely a little optimistic),
inside the 110 MB estimate. Day files: a 21-hour day of 1,224 paired events **193 KB Brotli, 291 KB gzip**. Not
measured here: the freshness table over a week and the warehouse transfer time (both need the live bucket; to check
after the first week live).

**Decisions log (as built).** 23 Dec 2026, owner on PR #238: (1) a day file that fails its check holds back only the
history files (day files and index) for that run, and the rest of the publish goes ahead. (2) The day route stays
public from merge, with no flag.

## Backfill (owner, 23 Dec 2026)
The owner, 23 Dec 2026: **"backfill from 16 Nov, plus predictions since 18 Dec"**. This changes decision 7 ("Backfill:
none for now") to section 9's options (a) and (b) together. Built in `pipeline/scripts/close_pass_backfill.py` and the
one-off `.github/workflows/close-pass-backfill.yml` (workflow_dispatch only, pipeline.yml's concurrency group and role,
no new secrets; the owner's go for the workflow is this decision, as section 9 required).

- **(a) Predictions since 18 Dec 2026** are recovered from the earlier versions of `app/close_passes.json.gz` (D-069:
  fixed key, versioned; superseded `app/` versions are kept `RollbackDays`, 30 by default, so the 18 Dec versions expire
  about 17 Jan 2027). Each run's file is appended as that run would have appended it: its own `run_id`, window, pass
  keys and lead, `element_pull_utc` from the file or, for files older than that field, the newest good GP request at or
  before the window from the ops DB's `audit.ingestion_call`. Idempotent by `run_id` (a run already stored, or the same
  run re-published after a failed screen, is skipped). They stay **predictions** (`record_kind: "prediction"`); the day
  files add `prediction_source: "recovered_from_published_file"` and the file's `generated_at`. Where the versions came
  from is kept in `screen.close_pass_backfill_prediction_source`.
- **(b) Re-screens of every day from 16 Nov 2026** (the first day of our own capture) up to where the scheduled
  re-screen began (its first run's `covered_until`), labelled **"re-screened (backfill)"** (`rescreened.method:
  "backfill"`, run ids `backfill_...`), by sections 2 and 3 exactly: the forward screen's objects and rules, E1 sets,
  pairing within 600 s with the shown predictions (from (a)), the ±10-minute re-check to 50 km, and D-119's backward
  error buckets for the ±. E1 reads the store **as it stood 18 hours after each day** (sets dated later, and each
  record's own newer set, are left out), so the choice is the one the scheduled stage would have made then. One 24-hour
  sub-window per UTC day, oldest first, one transaction each, append only. A day with no element sets captured in it
  or in the 18 hours after is a gap (`no_store_data`). Days before 18 Dec have re-screens only; every day file carries
  the wording "SatTrack kept no predictions before 18 December 2026, so passes before then have a re-screen only".
- **Never touched:** time the scheduled re-screen covers; a frozen day (if the day the scheduled re-screen began is
  already frozen when the backfill first runs, the plan stops at that day's start). **Held open:** a day inside the
  backfill's plan is not frozen until the backfill has re-screened it or recorded it as a gap, so a partial chunk, or
  predictions loaded before their day is re-screened, never freezes a day early.
- **Fail closed and resumable:** days from 18 Dec wait until the predictions are loaded (so the re-check sees them),
  unless `--without-predictions` is given (an owner decision); a re-run skips days already done; a budget stops before
  a day starts; an error in a day keeps the days before it.
- **Publishing:** the scheduled run's own path (day step, swap, `audit.pipeline_run` row with trigger `backfill`, app
  export, `sattrack_state.py push`), with one new push flag, `--keep-run-gate`, which leaves `last_promoted_at` /
  `last_ok_at` as they were so the next scheduled run's 3-hour gate (D-078) is not moved by a job that never calls
  Space-Track.
- **Objects that came down since** (owner, 23 Dec 2026: "Yes, fix that - any historic passes should be captured"):
  every object with element sets in the store is screened, not only today's objects records. One no longer in them
  takes its catalogue facts from `marts.fct__satellite_master`, and its passes are kept only before its descent (GCAT's
  descent date in `marts.fct__satellite_reentry`, the end of its range when given; without one, a day after its newest
  element set).
- **Found while building:** the pipeline role cannot read the versions: it has no `s3:ListBucketVersions` and no read of
  `app/close_passes.json.*` (only `app/history/index.json` under `app/`). No IAM change was made.
- **One-off exception (owner, 23 Dec 2026):** "For 1b - it only needs to be done once, no? So its not an ongoing
  violation of the rule - strictly just a backfill". The owner runs `close_pass_backfill.py stage-predictions` **once**,
  from the laptop with their own admin AWS profile: it lists and reads the versions of `app/close_passes.json.gz` since
  18 Dec (read-only) and copies them, create-only, to `warehouse/close_pass_backfill/predictions/` with a manifest,
  which the pipeline role already reads (no IAM change). Idempotent; `--dry-run` only lists. It must run before the
  versions expire, about **17 Jan 2027** (`RollbackDays`, 30). This is a one-off human step for a one-off backfill, not
  something the scheduled pipeline depends on (CLAUDE.md "Pipeline design" is unaffected). The days from 18 Dec wait
  for it.

**Decisions log (backfill).** 23 Dec 2026, owner: "backfill from 16 Nov, plus predictions since 18 Dec" (decision 7
changed from "none for now" to section 9 (a) and (b)).
23 Dec 2026, owner, on the four questions in PR #242: (1) the predictions since 18 Dec come from a one-off copy the owner
makes from the laptop ("For 1b - it only needs to be done once, no? So its not an ongoing violation of the rule -
strictly just a backfill"); (2) "Yes, change to publish step is fine" (`push --keep-run-gate`); (3) the day-file
wording: "provisionally yes, wording is fine" (18 Dec 2026 is when the close passes went live, #186); (4) objects that
came down since: "Yes, fix that - any historic passes should be captured".

## As built (PR 2, the page; 24 Dec 2026)
Built from the owner's picks on the close-pass history mocks (24 Dec 2026: `cph3-range=A`, `cph1-badge=A`; `cph1-reach`
and `cph2-year` left blank, superseded by the range row), in `static/viewer/close_passes.js`, `app/core/close_passes.py`
and `assets/08_explore_close_passes.css`. No new route and no server memory: the browser reads the index dataset and the
day files through the routes of PR 1.

- **One row of buttons** above the picture: Next 24 hours (the page as before) · Last day · Last 7 days · Last 30 days ·
  Choose dates (a month calendar under the row, two taps, each day with its count, an open day dashed, days without
  data disabled). The range is kept in the address (`?days=YYYY-MM-DD..YYYY-MM-DD`).
- **The tag** (section 4's light indicator): Predicted or Re-screened, for the whole row. Owner, 24 Dec 2026 (14:23): a
  tag under the time "infers that it's only the time that's predicted"; then (15:00) "keep the status column for all
  instances" and less space between time and status. So every list, Next 24 hours included, has a Status column
  right after the time (a word, not a coloured edge: at 360 px each row is a stack of labelled lines, so it reads
  without a legend). Time and Status are sized to their content and Objects takes the spare width (about 30 px from
  the time to its status at 768-1680 px); from 701 to 1100 px the numbers narrow and the time and headers wrap. Before that change: one word after the time; the distance is the
  best figure (the re-screen when there is one), amber when the pass is now farther than 1 km; the predicted figure and
  the reason a pass has no re-screen are in its card. Owner, 24 Dec 2026: "Rescreened is the only tag that's needed
  'backfill' isn't necessary": re-screens from the one-off backfill carry the same tag, and the days before 18 Dec get
  one quiet note when the range includes them.
- **The ±** of a re-screened figure is worded "measured for re-screens" (D-119, replacing section 4's interim
  "measured for predictions; likely smaller here"); the contracts' `error_age_bucket` descriptions list D-119's
  backward buckets (descriptions only: the schema numbers are unchanged, as no field or meaning changed).
- **Loading and counting (owner, 24 Dec 2026: counts that ignore the Filter "will be misleading"; coordinator: a month
  must not stall a phone).** Every count on the page (the summary under the row, the filter's counts, the band, the
  section counts) covers the same passes as the list and the globe; with a filter or search on, the summary reads "14 of
  36,289 close passes match your filter (…)" with a Clear filter button. "Last day" is the newest day with re-screens,
  its date on the button.
  - Up to a week (by the calendar) the browser loads every day file of the range and counts in the page.
  - Over a week the app counts: `GET /data/close_passes/history/query.json?from&to&grp&dist&unc&q&sort&dir&n&thr`
    (`app/core/close_pass_query.py`) returns the range's totals, the matching totals, each filter choice's count with
    the other filters applied, each section's count, and that section's first rows in the chosen order (each the day
    file's own record). The page asks again on every filter, search, order or "Show more". The rules repeat the page
    script's (the pass's kind, best figure, distance bands from the screen's threshold, uncertainty caps, order); tests
    work them out again from the sample.
    Since 2.44.0 it also takes `sub` (the kind of pair, such as working × dead), `fleet`, `wreck` (the 2007 and 2009
    breakups) and the order `sure` (closest with the uncertainty added), and returns the counts for the first two.
  - Server cost: a compact copy of each day (numpy columns plus the search text and where each record starts, about
    0.17 MB a day) per worker, LRU-capped at 6 MB, keyed by the day file's SHA-256; rows are read from the day files
    through the 4 MB history cache. Ranges are capped at 31 days (the calendar disables days further away). Measured
    on the laptop, live files of 24 Dec: first request for 30 days about 1 s (building the compact days), then about
    0.01–0.13 s a request; 5.2 MB of compact days for 30 days.
  - Phone (390 px headless Chromium, live files of 24 Dec): Last 7 days 2.41 MB downloaded, JS heap 86 MB in all;
    Last 30 days 0.15 MB downloaded (two answers, about 7 KB gzip each), JS heap 59 MB in all (+3 MB for the range).
    Loading every file for 30 days had been 6.6 MB and about 240 MB.
  - Rejected: per-day aggregates in the index (a pipeline export and contract change): counts by pair x band x
    uncertainty cannot answer the search box, and the list still needs rows across the range in order.
- **The globe** for ranges longer than 3 days shows only the passes listed in the table (its billboards are made when
  first shown and cleared on a new range), never a whole month.
- **Past ranges open the uncertainty filter on "Any"** (the forward screen keeps ±5 km): a record of what happened
  lists every pass. A "Now farther than 1 km" distance choice appears in past ranges only.
- **The daily timeline** drawn in the first build was taken out before review (owner, 24 Dec 2026: "This plot isnt
  needed for close passes - its clunky"); the summary line and the calendar's counts carry it.
- **Visitor text** (owner, 24 Dec 2026): "How this is worked out" no longer shows the decision-log line or the error
  table's version; it says plainly that this is a screen, not a collision forecast, and the sources sit behind an ⓘ.

## Fix: the globe and the split follow the summary (25 Dec 2026)
Found on the live page (26 Nov to 25 Dec): the summary counted 814 passes while the globe drew about 20, and "158
predicted, 778 re-screened" added up to 936. Owner, 25 Dec 2026: "start the fix PR". This changes two points of the
"As built (PR 2)" list above (UX rule W5: every count on a page describes the same set):

- **The globe** for ranges longer than 3 days draws every matching pass: the listed rows as crossings, as before, and
  every other match as a small half-clear dot, coloured by the pair's second object (the satellite is first, so this
  is the debris or rocket body when there is one), 10 km below the crossings and not pickable. A line under the globe
  gives its count ("On the globe: all N, the K listed below as crossings (tap one) and the rest as dots"); up to 3 days
  every pass is a crossing and the band keeps its usual hint, as the count beside it already covers the globe (owner,
  25 Dec 2026: one colour per dot is fine; no repeated count on short ranges). Over a week the dots come from query.json with `&pts=1`: per match the
  latitude and longitude in hundredths of a degree (int16) and one colour byte, packed column by column and base64,
  5 bytes a pass (7 since 2.44.0, which adds the height for the By height picture and the globe). The page asks for them only when the range, filter or search changes, not for a new order or more
  rows. Up to a week the page makes the dots from the passes it has loaded.
- **The split** under the range follows each row's Status tag (Re-screened, or Predicted for a pass still due or not
  re-screened), so the two parts add up to the count. A pass with both a kept prediction and a re-screen counts once,
  as Re-screened. Before, each figure counted every pass with that part, so a pass with both was counted twice.
- **Measured** (390 px headless Chromium, live files of 24 Dec, 25 Nov to 24 Dec: 36,289 passes): the first answer is
  170 KB compressed (was about 7 KB), 0.35 MB for the page's data in all with the next-24-hours file; JS heap 82 MB
  with the dots, 60 MB with the same page's dots removed (+22 MB); a camera frame renders in a few ms either way.
  The 7-day path, which already ships, uses 86 MB, so a month with every dot stays under the page's own worst case:
  **no cap**. Server: the compact days gain the dot (5 bytes a pass) and the tag, and lose the two old flags; 31 days
  take 5.3 MB, under the 6 MB cap. If passes grow so that a month's heap passes about 100 MB on a phone, cap the dots
  with wording on the globe ("Showing N of M: narrow the range or filter to see all") or draw density shading.

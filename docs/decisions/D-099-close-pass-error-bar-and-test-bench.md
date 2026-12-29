# D-099 A measured error bar for each close pass, from a re-runnable test bench

**Status:** Proposed (the level shown decided by the owner, 17 Dec 2026); amended by D-119 (accepted 23 Dec 2026: backward buckets for sets dated after the moment) · **Date:** 2026-12-17 · **PRs:** #190 (stacked on #186; the page is #185)
**Component:** `pipeline/scripts/analysis/prediction_error.py` (the test bench), `pipeline/reference/prediction_error.csv`
(its table), `pipeline/scripts/close_pass_error.py` (lookup and range), `pipeline/scripts/screen_close_passes.py`,
`app/contracts/close_passes.schema.json` · **Tier:** light (a table and fields beside the screen, easy to change)

*Since D-136 (29 Dec 2026) `prediction_error.csv` is kept in the private bucket and pinned in `pipeline/reference/files.json`, not in
the repository.*

## Context
The close-pass page (#185, D-097) showed one "typical error" per kind of object, from a one-off measurement on 2025
element sets kept only in a review page (15 Dec 2026). The owner, 16 Dec 2026, ruled collision probability out: "I'm
not trying to claim a collision probability - just provide an evaluation of how close two objects will potentially
get", and approved two steps of the accuracy plan: **(1) a per-pass error bar** and **(3) a test bench**, so that every
later source (SupGP, operator ephemerides, TraCSS) is judged on measured numbers, not claims. Both use data SatTrack
already holds (the orbit-history store, D-087): no new source, no new request.

Published reference points (the accuracy research page, 16 Dec 2026):
- NASA Conjunction Assessment Handbook Vol. 2 (Aug 2026), App. E: public TLE/GP errors in LEO above 500 km, epoch to
  72 h, "from 600 m to 3 km".
- ESA (Flohrer et al. 2009, as read for D-092): at epoch, LEO, 1-sigma about 0.10 / 0.47 / 0.13 km radial / in-track /
  cross-track. Most of the error is along the path.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **Truth:** A. Later GP sets as the reference ("pairwise differencing", Osweiler 2006; described for SOCRATES by Kelso & Alfano 2005) (chosen for now) | Every object, every class, debris included; data already held; a published method | Not truth: the reference's own error is inside every figure and errors the two sets share are missed, so short-age figures are likely too small | The bench is pluggable: B replaces the reference for the satellites it covers |
| B. Operator ephemerides as the reference (Starlink, TraCSS OCMs) | Near truth (operators' own GPS) | Satellites of those operators only; terms and volume still open (accuracy research) | The next step for satellites, same bench |
| **Range:** C. Add the two objects' total errors (root-sum-square) and put it either side of the miss | Simple; what #185 shows today | Ignores geometry: in a head-on pass the large along-path errors only move the moment, not the distance | Superseded here |
| D. Combine the two objects' per-axis errors as covariances and project onto the encounter plane (chosen) | The standard geometry of conjunction analysis (Foster & Estes 1992, NASA JSC-25898; Alfano 2005; NASA CARA handbook); uses the measured radial / in-track / cross-track split | Per-axis percentiles combined as if independent and Gaussian, which they are not exactly | Covariance from an operator would drop in for that object |

## Decision (proposed)
**Test bench** (`scripts/analysis/prediction_error.py`):
- For each sampled object, an even stride of its element sets through the year (60 by default) is each run forward
  with SGP4 to the epoch of the first later set in each age bucket (0-6, 6-12, 12-24, 24-48, 48-72, 72-120, 120-264 h),
  and compared with that set's own position at its epoch, in the reference's radial / in-track / cross-track frame.
- Sample: today's catalogue (the app's objects dataset), low Earth orbit only, by object class (Starlink, other working
  satellites, dead satellites, rocket bodies, debris) x height band (mean height under 450, 450-650, 650-1,000,
  1,000-2,000 km, or "eccentric": perigee under 2,000 km, apogee at or above), up to 250 objects per cell drawn by a
  fixed hash of the catalogue number. Duplicate sets in the store: the checked one wins (D-087 decision 13).
- Output: one row per class x band x age: comparisons, objects, and the 50th / 68th / 95th percentiles of the total
  error and of each axis's size; plus the check against NASA's band. Deterministic: same store and arguments, same
  table. The table names its version (method, source, reference, year, sample).
- Pluggable: a source gives element sets per object, a reference gives the points to compare with. SupGP as a source
  or operator ephemerides as a reference are new classes with the same two methods.

**Where it lives (proposed):** an analysis script run by hand when the table needs refreshing (yearly, or when a new
source is assessed), its table committed as `pipeline/reference/prediction_error.csv`, the way D-092's
`manoeuvre_noise.py` keeps its analysis beside the record. Not in the 6-hourly run: the errors move with the solar
cycle over months and years, not hours, and the bench reads a year of the orbit-history store (about 2 minutes on this
laptop from local Parquet). Nothing breaks if the table is old; a missing table makes every object "not measured".
Alternative for the owner: run it monthly on GitHub Actions from S3 and store the table beside the orbit history
(needs a workflow change and S3 write access: not done).

**Per-pass range** (`scripts/close_pass_error.py`, used by the screen):
1. Each object's cell: its class (today's catalogue type and status), the height band of its element set, and the
   set's age at the closest moment. Cells with fewer than 50 comparisons or 5 objects give no figure ("not measured").
2. Each object's error is a box sized by its cell's percentile on each axis, turned from its own orbit's axes into
   SGP4's inertial frame; the two are added as covariances (independent errors).
3. Projected onto the encounter plane (at right angles to the relative velocity at the closest moment).
4. The range: the nearest and farthest the closest-approach point can be from the other object inside that ellipse (0
   when the ellipse reaches it). Written at two levels, `p68` and `p95`, per pass:
   `distance_min_p68_km`, `distance_max_p68_km`, `distance_min_p95_km`, `distance_max_p95_km`.
- Per object: `error_class`, `error_height_band`, `error_age_bucket`, `error_p50_km`, `error_p95_km`; per dataset:
  `error_table` (the table's version). All optional in the contract and null when not measured, so a screen stored
  before this change is still published (tested).
- **The level shown: decided by the owner, 17 Dec 2026: the 68% range, worded as "typical"** ("usually between A
  and B"). The 95% fields stay in the dataset for analysts and later use. Neither level is a probability.
- **The page's default uncertainty filter: 5 km** of 68% range width (owner, 17 Dec 2026). In the 24-hour run below,
  769 of the 1,159 measured passes (66.4%; 64.7% of all 1,188) have a 68% range no wider than 5 km, and 390 (33.6%;
  32.8% of all) no wider than 1 km.
- **Still as proposed, unless the owner says otherwise:** the bench is run by hand with its table committed, and the
  page states that figures for element sets under a day old may understate the error.
- **The "meaningful distance" rule** (round 19: error at most half the gap) is not in the pipeline; #185 already
  replaced it with the uncertainty figure. With a range per pass it has no remaining use, and nothing is removed here.

## Evidence
- **The bench, 17 Dec 2026** (this laptop, local store, `--year 2025 --objects-per-cell 250 --sources-per-object 60`,
  classes from the app's objects dataset of 5 Dec 2026): 5,007 objects sampled, 4,036 with 2025 sets, **1,202,536
  comparisons, 156 cells, 121 s** (74 s on a second run). Table version
  `m1-spacetrack_gp-vs-spacetrack_gp_at_epoch-2025-o250-s60`.
- **Headline figures** (total error, km, median / 95th percentile; comparisons in brackets):

  | Class, band | 12-24 h | 24-48 h | 48-72 h |
  |---|---|---|---|
  | Debris, 650-1,000 km | 0.24 / 2.3 (9,672) | 0.51 / 6.8 (14,682) | 1.1 / 18 (14,320) |
  | Debris, 450-650 km | 0.46 / 3.1 (5,482) | 1.1 / 8.7 (8,467) | 3.5 / 26 (8,373) |
  | Dead satellites, 650-1,000 km | 0.09 / 0.48 (11,805) | 0.15 / 0.86 (14,577) | 0.28 / 2.0 (14,595) |
  | Rocket bodies, 650-1,000 km | 0.08 / 0.36 (11,180) | 0.14 / 0.61 (13,614) | 0.26 / 1.2 (13,610) |
  | Working satellites (not Starlink), 450-650 km | 0.40 / 5.8 (16,248) | 0.99 / 19 (18,111) | 3.1 / 62 (18,088) |
  | Starlink, 450-650 km | 4.4 / 26 (14,034) | 6.7 / 51 (16,609) | 11 / 113 (16,602) |
  | Starlink, under 450 km (climbing or coming down) | 11 / 140 (5,733) | 26 / 401 (7,223) | 106 / 1,249 (7,093) |

  In every cell the in-track part carries almost all of the error; radial and cross-track stay at tens to a few
  hundred metres up to 3 days (matching ESA's split at epoch). Manoeuvring satellites (Starlink, working satellites at
  450-650 km) have long tails: comparisons across a burn are kept.
- **Check against NASA's 600 m to 3 km** (LEO above 500 km, epoch to 72 h): over every comparison in the circular bands
  above 450 km up to 72 h (616,936), the median is 0.23 km, the 68th percentile 0.59 km and the 95th 11 km (without
  Starlink: 0.20 / 0.42 / 5.1 km). By age, the 68th percentile is 0.06 km at 0-6 h, 0.37 km at 12-24 h, 0.75 km at
  24-48 h and **1.8 km at 48-72 h**. So the bench **agrees with NASA's band at 1 to 3 days and sits below it under a
  day**, which is the expected bias of differencing (a fresh set compared with the next one shares most of its error).
- **The ranges on real passes:** the full catalogue from the 13 Dec 2026 15:18 UTC pull, 24 hours from 16:00 UTC,
  every pair, 4 workers: 1,188 passes in 240 s (no measurable cost from the ranges). 1,159 (97.6%) have a range; the 29
  others involve an object of unknown type, all analyst objects (catalogue numbers 80000-89999) that the orbit-history
  backfill leaves out (D-087 decision 14), so they have no history to measure. Median width of the range: 2.4 km at the
  68% level, 12.9 km at 95%. The nearest end reaches 0 in 248 passes at 68% and 781 at 95%. Examples (median pass of
  each kind):
  - Debris x debris (SL-12 DEB x CZ-6A DEB, 14.9 km/s, sets 62 and 30 h old): 702 m apart; 68%: 0 m to 1.7 km; 95%:
    0 m to 11.8 km.
  - Dead satellite x rocket body (METEOR 2-6 x CZ-4B R/B, 12.3 km/s, 34 and 29 h): 565 m apart; 68%: 403 m to 0.73 km;
    95%: 0 m to 1.2 km.
  - Working satellite x Starlink (FLOCK 4G 26 x STARLINK-37820, 14.2 km/s, 36 and 30 h): 693 m apart; 68%: 435 m to
    4.7 km; 95%: 0 m to 20.7 km.
  - Starlink x debris (STARLINK-6113 x CZ-2C DEB, 8.1 km/s, both 30 h): 682 m apart; 68%: 430 m to 10.4 km; 95%: 0 m to
    44 km.
  For comparison, #185's root-sum-square of the two medians gives a median of 3.6 km on the same passes, the same for
  every geometry.
- **Tests** (`pipeline/ingestion/tests/test_prediction_error.py`): buckets, bands and classes; the bench's error equal
  to the sgp4 library's own OMM reader differenced with numpy; the bench on a two-object Parquet store (duplicate sets
  resolved, every comparison checked against sgp4 directly); determinism; the committed table's form; the range
  against geometry worked out by hand (head-on in-track error gives no range; a right-angle crossing turns half the
  in-track error into the plane; radial error along the miss shrinks and widens it, down to 0); an unmeasured object
  gives no range; the screen's records meet the contract with and without the table; a screen stored before this change
  is still read and published.

## Consequences
- The close_passes dataset gains optional fields; the page (#185) needs to read them (listed in the PR).
- The bench and its table are the yardstick for the next accuracy steps: SupGP and operator data are measured on it
  before any is adopted.
- Short-age errors are likely understated (the reference's own error and shared errors, above). The page wording
  should say the range is "from SatTrack's measurement of past predictions", not a guarantee.
- One more file to refresh by hand, yearly.

## Revisit when
- Operator ephemerides become usable as a reference (accuracy research, steps 4-5): re-measure the satellites they
  cover against them, and compare with this table to size the differencing bias.
- A year passes (errors follow the solar cycle; 2025 was near its maximum) or the screen's window or age limit changes.
- The owner asks for a different level or convention (68% "typical" chosen 17 Dec 2026).
- More than about 10% of passes come out "not measured" (a class or band without enough comparisons).

## Related
D-097 (the screen and page, #185), D-098 (the screen in every run, #186), D-087 (orbit history), D-091 (SupGP),
D-092 (manoeuvre thresholds: the same store, a related noise measurement), the accuracy research page (16 Dec 2026).

# D-119 The close-pass error bench measures sets run backwards, so re-screened passes get a measured ±

**Status:** Accepted (owner, 23 Dec 2026) · **Date:** 2026-12-23 · **PRs:** #235
**Component:** `pipeline/scripts/analysis/prediction_error.py` (the bench), `pipeline/reference/prediction_error.csv`
(its table), `pipeline/scripts/close_pass_error.py` (`age_bucket`) · **Tier:** light (a table and a lookup; the
forward screen's figures are unchanged)
**Amends:** D-099 (adds backward buckets to its bench and table; its method, levels and range stay). **Serves:** D-111.

*Since D-136 (29 Dec 2026) `prediction_error.csv` is kept in the private bucket and pinned in `pipeline/reference/files.json`, not in
the repository.*

## Context
D-111 (accepted) re-screens each past slice about 18-24 h later with, per object, the earliest element set dated at or
after the slice's end (E1). Most re-screens therefore run a set **backwards** from a moment after the pass: its age at
the pass (moment minus epoch) is negative. D-099's bench only measured sets dated before the moment, so
`close_pass_error.age_bucket` returned nothing for a negative age and the re-screened pass had no ± ("not measured").
D-111 worded the stop-gap as "measured for predictions; likely smaller here". On 23 Dec 2026 the owner chose to
**extend the error bench** rather than show "–".

How often this happens, measured on the 2025 orbit-history store for the bench's sample (5,007 objects; every 6-hour
slice of 2025, moments 1, 3 and 5 h before each slice's end, sets published within 18 h of the slice's end):

| Class | Set dated 0-6 h after | 6-12 h after | 12-24 h after | No later set (runs forward, the existing table) |
|---|---|---|---|---|
| Debris | 14.1% | 24.5% | 23.3% | 38.1% |
| Dead satellites | 24.7% | 38.4% | 25.6% | 11.2% |
| Rocket bodies | 22.8% | 36.4% | 26.6% | 14.2% |
| Working satellites (not Starlink) | 28.9% | 41.9% | 21.0% | 8.3% |
| Starlink | 22.2% | 35.5% | 29.4% | 13.0% |

So 62-92% of objects in a normal re-screen use a later set, never more than 24 h after the moment. After an outage,
D-111's 48-hour catch-up can reach about 72 h. (69 s on this laptop; the query is in the PR description.)

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A. Measure backwards on the same bench (chosen)**: run later sets back to earlier sets' epochs, by how long after the moment the set is dated | The same method, data and cells as D-099; no new source or request; the figure on a re-screen is measured for exactly that case | 110 more cells; the bench takes about 280 s instead of about 160-180 s | A SupGP source or operator reference (D-091, accuracy research) is measured both ways by the same code |
| B. Use the forward figure at the same number of hours | No new measurement | Measured below: 1.5 to 5 times too wide for most objects at 12-24 h; it would hide the gain the re-screen is for | None |
| C. Show "–" / "not measured" on re-screens (D-111's stop-gap) | Honest | Nearly every re-screened pass loses its ±; the owner rejected it, 23 Dec 2026 | None |
| D. Use the forward 0-6 h figure for every backward set | Simple | Not measured for this case; too small at 12-24 h for satellites that manoeuvre | None |

**Within A, the forward cells:** A1. keep method 1's committed numbers as they are (chosen) — the live forward screen's
± does not move; A2. re-measure them on today's store, which has gained sets since 17 Dec (e.g. debris 1,000-2,000 km,
0-6 h: 1,975 comparisons now against 1,947), moving many figures in the fourth decimal and a few by a few per cent —
left for the yearly refresh (D-099's revisit trigger).

## Decision
1. **The bench, method 2.** Forward exactly as method 1 (D-099). Backward, the mirror: for each sampled object an even
   stride of its sets (60 by default, over sets 2..k rather than 1..k-1), each run back with SGP4 to the epoch of the
   **nearest earlier set** in each "hours after" bucket, and compared with that earlier set at its own epoch, in its
   radial / in-track / cross-track frame. Same classes, height bands (of the set that is run, as the screen does),
   sample, percentiles (p50, p68, p95) and minimum cell (50 comparisons, 5 objects).
2. **Buckets for a negative age**, named by how long after the moment the set is dated: `after_0_6`, `after_6_12`,
   `after_12_24`, `after_24_48`, `after_48_72` (lower edge included: a set dated exactly 6 h after is `after_6_12`).
   72 h or more after: not measured. Age 0 and above: the forward buckets, unchanged. The screen already passes the
   signed age (moment minus epoch), so `screen_close_passes.py` is not changed; the new buckets reach
   `error_age_bucket` in the dataset.
3. **"Same set as the prediction"** (no set dated after the slice's end, E1's fallback): the set is dated before the
   moment, its age is positive and the forward table applies, as for a prediction. No separate cell is needed.
4. **The table:** version `m2-spacetrack_gp-vs-spacetrack_gp_at_epoch-2025-o250-s60`, 266 cells: method 1's 156
   forward cells with their numbers as committed (A1; tested by checksum) and 110 backward cells measured on 23 Dec
   2026. Made with `--forward-from` the method-1 table; `--measured-out` keeps the run's own both-ways table for
   comparison.

## Evidence
- **The run, 23 Dec 2026** (this laptop, 2 DuckDB threads, one process, local store
  `%LOCALAPPDATA%/sattrack-backfill/orbit_history`, objects dataset of 5 Dec 2026 (`app-forecast-preview`: 5,007
  objects sampled, the same count as D-099), `--year 2025 --objects-per-cell 250 --sources-per-object 60`): 4,054
  objects with 2025 sets, **1,960,989 comparisons** (1,204,362 forward, 756,627 backward), **280 s**. 108 of 110
  backward cells are measured; the two that are not (debris under 450 km, 0-6 and 6-12 h after) are not measured
  forwards either.
- **Is backward error really smaller? Mostly, by a lot where drag dominates; not for Starlink under 450 km.** Total
  error, 95th percentile, km, forward (set dated N h before) / backward (set dated N h after), both from the same run
  and store:

  | Class, band | 6-12 h | 12-24 h | 24-48 h |
  |---|---|---|---|
  | Debris, 650-1,000 km | 1.10 / 0.51 | 2.29 / 0.62 | 6.8 / 1.9 |
  | Debris, 450-650 km | 1.34 / 0.47 | 3.13 / 0.69 | 8.7 / 2.9 |
  | Dead satellites, 450-650 km | 0.86 / 0.43 | 2.38 / 0.65 | 5.8 / 1.5 |
  | Dead satellites, 650-1,000 km | 0.28 / 0.20 | 0.48 / 0.27 | 0.86 / 0.40 |
  | Rocket bodies, 650-1,000 km | 0.21 / 0.16 | 0.36 / 0.25 | 0.61 / 0.37 |
  | Working satellites (not Starlink), 450-650 km | 2.08 / 0.94 | 5.8 / 1.8 | 19 / 8.5 |
  | Starlink, 450-650 km | 14.7 / 12.4 | 26 / 13.9 | 51 / 28 |
  | Starlink, under 450 km | 46 / 32 | 140 / 93 | 401 / 335 |

  At the 68th percentile (the level the page shows) the backward figure is 0.2-0.5 of the forward one in the 450-650
  km and under-450 km bands at 12-48 h (every class but Starlink), 0.3-0.95 at 650-2,000 km, 0.40-0.46 for Starlink at
  450-650 km and 0.64-0.90 for Starlink under 450 km. At 0-6 h the two are close (0.7-0.97). Backward is larger than forward only in a few
  thin or manoeuvring cells: Starlink under 450 km at 0-6 h (p68 2.66 against 2.46 km) and at 48-72 h (p95), and
  working satellites on eccentric orbits (154-520 comparisons).
- **Why smaller:** a GP set is fitted to several days of observations up to its epoch, so running it back to a moment
  inside that span interpolates; running a set forward extrapolates drag and manoeuvres it has not seen. Starlink under
  450 km are raising or lowering their orbits continuously, so neither direction follows them.
- **Bias, as D-099:** the reference is another GP set, not the truth. Backward pairs share data in the same way as
  forward pairs (the same earlier/later pair is compared either way), so the forward/backward ratio is a fair
  comparison; the absolute backward figures, like the forward ones under a day, are likely too small.
- **Tests** (`pipeline/ingestion/tests/test_prediction_error.py`): bucket choice for signed ages against a hand-written
  list (edges at 0, -6, -12, -24, -48, -72 h); the screen's lookup with a set dated before, at and after the moment;
  the backward comparisons against sgp4 + numpy computed independently on a two-object store; adding backward leaves
  the forward rows and cells exactly as they were; `--forward-from` copies method 1's numbers and refuses a table of
  another sample; the committed table's version string, its backward cells for every class and band, and a checksum of
  its forward rows equal to method 1's table (commit 0e6738a).

## Consequences
- Re-screened passes (D-111) get a ± measured for their case; D-111's interim wording ("measured for predictions;
  likely smaller here") can become "measured for re-screens" in the page PR.
- The live forward screen's ± is unchanged (forward cells identical); only the table version shown on the page's
  provenance line changes, to `m2-...`.
- `error_age_bucket` can now be `after_*`. The contract (`app/contracts/close_passes.schema.json`) describes the
  forward buckets only; its description should list the new ones in the D-111 page PR (a change to an app file).
- The bench's yearly refresh takes about 5 minutes instead of 2-3.

## Decisions log
- **Decided, owner, 23 Dec 2026:** (1) "D119 accepted"; (2) "Yes - stay at today's figures" (forward cells kept until the yearly refresh); (3) re-screen ± worded "measured for re-screens" and the new buckets listed in the contract, in the D-111 page PR, "but minimise visual clutter. There should be an indicator but it shouldnt dominate".

## Revisit when
- **The yearly refresh re-measures the forward cells** (decided 23 Dec 2026: today's figures stay until then): run
  both directions on the year's store without `--forward-from`, and record how far the forward cells moved.
- D-111's re-screen lag or catch-up changes so sets dated more than 72 h after a moment are used.
- More than about 10% of re-screened passes come out "not measured".
- A SupGP source or operator ephemerides are measured: run them both ways.

## Related
D-099 (amended), D-111 (served), D-097, D-098, D-087 and D-101 (the store), D-091 (SupGP).

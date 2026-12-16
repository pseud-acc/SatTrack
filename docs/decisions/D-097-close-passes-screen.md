# D-097 Close passes: SatTrack's own SGP4 screen of the objects dataset (PROPOSED)

**Status:** Proposed · **Date:** 2026-12-16 · **PRs:** this draft PR
**Component:** `pipeline/scripts/screen_close_passes.py`, `close_passes` dataset, Events > Close passes · **Tier:** full (hard to reverse: what the public site says about near-collisions)

## Context
Design round 19 (owner, 16 Dec 2026): "r19-close=V1 ... high level this is v. good". Design round 22 (owner, 16 Dec
2026: "r22-details=D1 ... The visualisation itself is perfect") set the layout: full-screen globe, filter rail top
left, key bottom right, filters in use in a band under the picture, one card at the right third with the replay. The view needs data: pairs of
objects passing close to each other, with enough geometry to draw K3's two crossing ticks (each object's direction over
the ground) and V1's to-scale close-up (each object's position and motion at the closest moment).

The close-approach review (15 Dec 2026, "Close approaches: how to calculate them") holds eleven open decisions. The
most important, decision 1, is whether a list built from public element sets is shown at all, given Space-Track's
caution: "A TLE AVAILABLE TO THE PUBLIC SHOULD NOT BE USED FOR CONJUNCTION ASSESSMENT PREDICTION." **Nothing in this
record is decided.** It records how the draft PR builds the data so the owner can judge the view with real data.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| T1: SatTrack's own SGP4 screen of the `objects` dataset (this draft) | Original publisher's data only; deterministic; positions and velocities for K3 and V1; no new source or account | The use Space-Track's caution names; kilometre-scale uncertainty for most pairs | The review's recommended first tier; T2 (operator ephemerides) can replace positions per object later |
| CelesTrak SOCRATES list | Ready-made | Another tracker's compiled data (needs a new exception); no velocities; same inputs and model, so no more accurate | Internal check only (review decision 6) |
| No list (T2 only) | Avoids the caution | Starlink and TraCSS pairs only; large downloads | Later |

## Decision (proposed, every item open)
- Screen: every object with perigee below 2,000 km and an element set at most 10 days old, SGP4 every 5 s over 72 h,
  candidates from a 3D grid whose cell guarantees nothing inside the cut-off is missed, closest moment refined with
  SGP4 by Newton steps. Checked against brute force (every pair, every second) in `tests/app/test_close_pass_screen.py`.
- **Cut-off 1 km** (review decisions 5 and 11): the distance at which Space-Track itself notifies operators (within
  3 days and 1 km, near-Earth; conjunction handbook 2020, as quoted in the review). The mock's 10 km gave about 3,200
  passes an hour on the whole catalogue (13 Dec 2026 element sets).
- **Scope** (decision 10, recommended answer): at least one working payload; not two members of the same constellation;
  relative speed at least 1 km/s.
- **Scope "all"** (preview only, `--scope all`): any two objects, so the round-22 table's debris x debris group has
  rows (owner, 16 Dec 2026: groupings "satellite x satellite; satellite x debris; debris x debris"). Whether the
  published dataset keeps the working-payload rule or screens every object is open (it raises the pass count).
- **Uncertainty** (round 22, owner 16 Dec 2026: "Need to add actual uncertainty - might be useful as a filter"): each
  pass shows the two objects' typical prediction errors combined at right angles, e.g. "±290 m", from SatTrack's own
  measurement of how far 2025's public element sets were out a day or two ahead, by kind of object and height (the
  close-approach review's table; not a published figure). It replaces round 19's "how sure" wording and the
  "meaningful distance" rule. A typical value, not a limit, and not a probability.
- **Uncertainty filter ranges (provisional):** the thirds (33rd and 67th percentiles) of the shown passes'
  uncertainties, rounded to one significant figure (two if one would merge them), plus "Not measured". Worked out in
  the page from the published dataset, so a given dataset always gives the same ranges. Alternative for the owner:
  fixed ranges written into the record once the owner picks them.
- Wording: "screening only, not collision predictions", the Space-Track citation and the caution on the page and in
  every card; no probability (decision 4's recommended answer).
- Not wired into `run_pipeline.py`. If accepted, it would run after the app export in each 6-hourly run, from the
  objects dataset it has just written: no extra Space-Track request.

## Evidence
- 13 Dec 2026 15:18 UTC element sets (SatTrack's own Space-Track pull, from the orbit history store), 29,130 objects in
  LEO: 1 h at 10 km gave 3,202 passes; the same hour at 1 km gave 38, the same 38 as the 10 km run's passes under 1 km.
- Brute-force check on the sample: every pass found, closest moment within 1.5 s and distance within 5 m.
- Round-22 preview, scope "all", 72 h from 15 Dec 2026 00:00 UTC on the same 13 Dec element sets: 28,821 objects screened, 3,389 passes under 1 km
  (1,588 satellite x satellite, 871 satellite x debris or rocket body, 930 debris x debris; 2,197 of them with a
  working payload, the same 2,197 the working-payload scope gave). 12 parallel 6-hour windows took 681 s on 12 cores.
  Uncertainty thirds on this data: ±800 m and ±9 km (1,106, 733 and 1,278 passes; 272 not measured: uneven, because
  the measured errors come in a few classes).

## Consequences
- A new dataset, `close_passes`, PROVISIONAL, contract `app/contracts/close_passes.schema.json`. The page and its menu
  entry exist only when the dataset is published, so production is unchanged until the pipeline writes it.
- The screen needs numpy and sgp4 in the pipeline's environment when it is wired in.

## Revisit when
- The owner answers the review's eleven decisions (this record is then accepted, changed or dropped).
- Measurement 1 of the review (screen cost on a GitHub runner) is taken: the local run took about 99 s per hour of
  window on one core.
- Operator ephemerides (T2) are adopted for any object.

## Related
D-008 (no compiled tracker data), D-087 (orbit history), D-091 (SupGP), the close-approach review, design round 19.

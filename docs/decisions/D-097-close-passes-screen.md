# D-097 Close passes: SatTrack's own SGP4 screen of the objects dataset (PARTLY DECIDED)

**Status:** Partly decided (owner, 17 Dec 2026: the four items under "Decided" below); the rest Proposed · **Date:** 2026-12-16, decisions 2026-12-17 · **PRs:** #185
**Component:** `pipeline/scripts/screen_close_passes.py`, `close_passes` dataset, Events > Close passes · **Tier:** full (hard to reverse: what the public site says about near-collisions)

## Context
Design round 19 (owner, 16 Dec 2026): "r19-close=V1 ... high level this is v. good". Design round 22 (owner, 16 Dec
2026: "r22-details=D1 ... The visualisation itself is perfect") set the layout: full-screen globe, filter rail top
left, key bottom right, filters in use in a band under the picture, one card at the right third with the replay. The view needs data: pairs of
objects passing close to each other, with enough geometry to draw K3's two crossing ticks (each object's direction over
the ground) and V1's to-scale close-up (each object's position and motion at the closest moment).

The close-approach review (15 Dec 2026, "Close approaches: how to calculate them") holds eleven open decisions. The
most important, decision 1, is whether a list built from public element sets is shown at all, given Space-Track's
caution: "A TLE AVAILABLE TO THE PUBLIC SHOULD NOT BE USED FOR CONJUNCTION ASSESSMENT PREDICTION." On 17 Dec 2026 the
owner decided four things (below, "Decided"): publish the list as screening, the 1 km cut-off with its 200 m and 500 m
bands, no probability of collision ever, and every pair including debris x debris. Everything else here is still
proposed.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| T1: SatTrack's own SGP4 screen of the `objects` dataset (this draft) | Original publisher's data only; deterministic; positions and velocities for K3 and V1; no new source or account | The use Space-Track's caution names; kilometre-scale uncertainty for most pairs | The review's recommended first tier; T2 (operator ephemerides) can replace positions per object later |
| CelesTrak SOCRATES list | Ready-made | Another tracker's compiled data (needs a new exception); no velocities; same inputs and model, so no more accurate | Internal check only (review decision 6) |
| No list (T2 only) | Avoids the caution | Starlink and TraCSS pairs only; large downloads | Later |

## Decision

### Decided (owner, 17 Dec 2026)
- **Publish the close-pass list, as screening.** Shown with Space-Track's caution, the cited error bar (NASA's, from the
  error-bar PR) and the words "not a collision prediction" on the page and in every card. This answers the review's
  decision 1.
- **Cut-off 1 km, with bands under 200 m, 200 to 500 m and 500 m to 1 km** (the Closest distance filter).
- **No probability of collision, ever.** Public element sets carry no covariance, so a probability would be invented.
- **Every pair, including debris x debris** (the screen's scope "all"): the working-payload rule below is dropped for the
  published dataset, and the table keeps its three groups.
- **The uncertainty on each pass is the 68% level** of D-099's error bar, shown as "±X km" beside the closest distance
  (never a probability). First worded "usually between A and B"; the owner dropped that the same day because the
  lower end "always goes down to zero". X is `distance_max_p68_km` minus the predicted distance: how much farther apart
  (or closer) the two could typically be. Passes with an object D-099 has not measured show "not measured".
- **The uncertainty filter opens at up to ±5 km**, and visitors can narrow it (±1 km) or widen it (±25 km, or any,
  which also shows the not measured ones).
- **Table** (owner, 17 Dec 2026): Objects, Closest distance, Uncertainty, Time of closest approach (UTC); the last
  three sort by number or time within each pair section; the re-entries table's header style.
- **SOCRATES is an internal check only**: never shown on the page. Showing "also listed by CelesTrak" stays an option
  for later (owner: it "adds some level of credibility so shouldn't be excluded as an option outright"); it would need
  a recorded exception.

### Still proposed
The items below that the decisions above don't settle stay open.
- Screen: every object with perigee below 2,000 km and an element set at most 10 days old, SGP4 every 5 s over 72 h,
  candidates from a 3D grid whose cell guarantees nothing inside the cut-off is missed, closest moment refined with
  SGP4 by Newton steps. Checked against brute force (every pair, every second) in `tests/app/test_close_pass_screen.py`.
- **Cut-off 1 km** (decided 17 Dec 2026; review decisions 5 and 11): the distance at which Space-Track itself notifies operators (within
  3 days and 1 km, near-Earth; conjunction handbook 2020, as quoted in the review). The mock's 10 km gave about 3,200
  passes an hour on the whole catalogue (13 Dec 2026 element sets).
- **Scope:** every pair (decided above; `--scope all`); still proposed: not two members of the same constellation, and
  a relative speed of at least 1 km/s. The working-payload rule (`--scope working`, the script's default) stays only
  as an option; the published run would pass `--scope all`.
- **Uncertainty** (round 22, owner 16 Dec 2026: "Need to add actual uncertainty - might be useful as a filter"; level,
  wording and default decided 17 Dec 2026): from the dataset's D-099 fields (each object's measured error for its
  kind, height and element-set age, combined on the encounter plane). The card and the table show "±X km"; "More about
  both" gives each object's own typical error (`error_p50_km`, 1 in 20 above `error_p95_km`). This replaces the
  page's own error table and the thirds of round 22.
- Wording: "screening only, not collision predictions", the Space-Track citation and the caution on the page and in
  every card (decided 17 Dec 2026); no probability, ever (decided 17 Dec 2026; decision 4).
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

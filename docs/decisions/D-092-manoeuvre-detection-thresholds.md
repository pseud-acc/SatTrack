# D-092 Manoeuvre detection: each object's own noise, a multiplier calibrated on objects that cannot manoeuvre, and three later sets that agree

**Status:** Accepted, 17 Dec 2026 (owner decided; see "Accepted, 17 Dec 2026"). Proposed 13 Dec 2026; re-run on
the full backfill 14 Dec 2026 and with 2026 added 17 Dec 2026; accepted after the 2026 ISS check against NASA's
station blog · **Date:** 2026-12-13 · **PRs:** #170 (record and an
analysis script only; no app or pipeline change)
**Component:** a future dbt model over the orbit history store of D-087 (`orbit_history/spacetrack_gp_history/` and
the forward capture), the height chart on the record card, a recent-manoeuvres list under Events, per-fleet
activity (7.13), the Search or ask metric entries (6.0a) · **Tier:** full (the rule decides what SatTrack publicly
calls a manoeuvre, with a stated confidence; the owner's uncertainty rule applies; journalists may cite it)
**Roadmap:** 7.20. **Builds on:** D-087 (the store, padded sets, analyst objects left out), D-007 (stay on SGP4).
**Related, not changed:** D-091 (SupGP, being written separately).

## Context
7.20 asks for orbit changes between consecutive element sets "beyond decay and each object's own noise,
persisting across later sets, shown as a time window with stated confidence". The owner's rule (12 Dec 2026, for
close approaches, applied to every derived figure): never present an event that its uncertainty swamps. The
pipeline rule: deterministic, unattended, no hand-kept lists, no external lookups. Space-Track publishes no
uncertainty with a GP element set, so the noise has to be measured from the history itself.

This record answers three questions with measurements: how noisy consecutive element sets are, per orbit class;
what a detection rule flags on objects that cannot manoeuvre (the false-alarm rate); and whether it finds
manoeuvres whose dates are published.

## What the published methods do (read 13 Dec 2026)
Only what was read is cited; a paper known only from another paper's description says so.

| Source | Method | Threshold | Notes for SatTrack |
|---|---|---|---|
| Lemmens & Krag (ESA Space Debris Office), COSPAR 2012 slides PEDAS1-0016-12, read in full. Their 2014 paper (J. Guidance, Control and Dynamics 37, 860-868) was not read (paywalled) | (1) "TLE Consistency Check": propagate each TLE to the next and filter the differences (LOWESS); (2) "TLE Time Series Analysis": in a moving window remove a line fitted with the Theil-Sen-Siegel estimator ("breakdown point: 50%"), remove periodic signals found with a Lomb periodogram, extrapolate the window to the next TLEs | "The interquartile range of the remaining time series ... defines the minimum detection threshold"; locally "the maximum of the local IQR and minimum threshold". "The detection threshold can be made more accurate by the use of a reference population" | Robust, per object, windowed; a reference population sets the threshold. "Window sizes depend on the update frequency". Applied to semi-major axis for LEO payloads. Our rule follows the same shape |
| Shorten, Yang, Maclean, Roughan, arXiv 2212.08662 (2022), read | Review plus a benchmark of 15 satellites with operator manoeuvre times | n/a | Recommends comparing **mean elements** rather than SGP4-propagated or osculating states ("using this model in its entirety introduces substantial noise"); says ground truth in earlier work is "sometimes ... obtained from inspection of the same data being used to perform detection". Describes Song et al. 2012 (Adv. Space Res. 49, 386-391, not read) as "outlier detection methods [on] changes in the semi-major axis between subsequent epochs". We use mean elements |
| Shorten, Karunarathne, Roughan, "How Is Starlink Manoeuvring?" (SciTePress 2024), read | Particle filter on mean elements; anomaly = negative log predictive density | τ_anom = 100, "hand-tuned to produce roughly the same rate of anomalies as the manoeuvres SpaceX reported" | The threshold was tuned to an operator's own count, which SatTrack does not have for most fleets |
| Buitrago Montenegro, arXiv 2611.29531 (Cosmos 2612 / ICEYE-X36, Dec 2026), read | Changes in a and i between consecutive TLEs as a robust score (median, 1.4826 x MAD) over each object's manoeuvre-free reference period | "Pairs with \|z\| > 5 were flagged, a more conservative threshold than the indicative value of 2.5, to limit false alarms due to TLE noise"; "Flagged pairs less than 1.5 days apart are grouped into one event" | Two objects, a reference period picked by hand. We measured what \|z\| > 5 does across the catalogue (rule A below): 5 to 25 false events per object-year. We keep the 1.5-day grouping |
| Ghosh, AAS 16-303 (2016), read | Robust exponential and Holt forecasting of each element | Normalised prediction error against upper and lower thresholds, with the gap since the previous set checked against the median gap | Describes Kelecy et al. 2007 (AMOS, not read): "comparing the difference between adjacent filtered segments with a user specified threshold factor of the fit-error standard deviation", and Patera 2008 (J. Spacecraft and Rockets 45, not read) as polynomial moving-window filtering |
| Lim & Colombo, ESA SDC9 paper 241, read | Least-squares estimate of the manoeuvre from element changes, after outlier filtering (drop sets that correct the previous one, inconsistent inclinations, ...) | n/a | Filtering before detection is normal practice |
| Wang, Cao, Luo, ESA SDC9 paper 48 (Starlink), read | Segmented optimisation on semi-major axis | A threshold "related to the orbit of the satellite ... calculated using the historical data or satellite data with the same inclination and altitude" | Same idea as a per-class calibration |
| Ngo & Yanez (CNES), ESA SDC8 paper 57, read | GEO station keeping: longitude drift and eccentricity vector against a model (STELA) | A deviation "exceeds a predefined threshold" | GEO needs its own model to do well; not attempted here |
| Flohrer, Krag, Klinkrad, Bastida Virgili, Früh (ESA), SDC5 paper 111 (2009), read | TLE position error estimated against orbits fitted to TLE pseudo-observations | Averaged sigma on 1 Jan 2008: LEO 0.102 / 0.471 / 0.126 km (radial / along-track / out-of-plane); MEO 0.073 / 0.131 / 0.054; GTO 1.960 / 3.897 / 1.808; HEO 0.824 / 1.367 / 1.059; GEO 0.359 / 0.432 / 0.086 | The published accuracy guidance we found. A radial error of about 100 m in LEO is far larger than the set-to-set scatter we measure (below): consecutive sets share most of their observations, so they agree with each other much better than with the truth. A detected step is a change between sets, not an absolute height |

Space-Track's documentation (FAQ, read for D-087) gives no accuracy figure for GP sets; the Cosmos 2612 paper also
notes "TLEs do not include a formal estimate of their uncertainty (covariance)".

## Operations the choice must serve
1. **Detect** (pipeline, unattended): for each object, compare each element set with those before and after it.
   Backfill: once over 2004-2025 (D-087). Forward: every 6-hourly run, a few hundred new sets an hour.
2. **Calibrate**: derive thresholds from the data, with no hand-set constants that drift (solar cycle, tracking
   changes; see 2001 against 2019 below).
3. **Show on the height chart** (7.3): a mark per event at its time window.
4. **List recent manoeuvres** under Events: newest first, payloads only, with size, window and confidence.
5. **Per-fleet activity** (7.13): counts per fleet per month; needs a rate of false events that is low and stated.
6. **Answer questions** (Search or ask, 6.0a): one metric definition with its caveats.
7. **Say how sure we are**, in words a casual visitor can read, and drop anything the uncertainty swamps.

## Measurements
Script: `pipeline/scripts/analysis/manoeuvre_noise.py` (in this PR), run on the finished sample store
`sample_padded` (two archive files, `tle2004_1of8` and `tle2019`, all objects without a decay date on 27 Nov 2026,
padded sets kept as D-087 decided), with DuckDB at 512 MB, 13 Dec 2026. Main sample: **2019**, 6,005,471 element
sets, 13,943 objects, 53.8% padded, median gap 17 h (90th percentile 31 h). Second sample: **2001** (solar
maximum), 1,371,805 sets, 6,598 objects, all padded, median gap 24 h. Object type from the warehouse's
`int__spacetrack__satellite_catalogue`. Orbit class from each object's median elements in the year.

**Quantities.** GP mean elements as published (Shorten et al.'s advice). Semi-major axis a (the store's
`SEMIMAJOR_AXIS`; a change in a is a change in mean height) detrended by a rolling median of da/dt over the 21
surrounding pairs; inclination as is; node residual after the J2 drift; eccentricity as is. Noise per object:
sigma = 1.4826 x MAD of its consecutive residuals, and q99 = the 99th percentile of their absolute size.

### Noise per orbit class, 2019 (objects with at least 30 pairs)
| Orbit class | Objects | sigma a p10 / p50 / p90 (m) | q99 a, p50 (m) | sigma i p50 (deg) | sigma e p50 | node residual p50 (deg) | trend in a, p50 / p10 (m/day) |
|---|---|---|---|---|---|---|---|
| LEO < 650 km | 734 | 0.08 / 0.24 / 1.0 | 1.7 | 0.00015 | 4.0e-6 | 0.0005 | -1.2 / -2.6 |
| LEO 650-1000 km | 6,273 | 0.06 / 0.19 / 0.73 | 1.0 | 0.00015 | 4.4e-6 | 0.0005 | -1.3 / -4.7 |
| LEO 1000-2000 km | 3,213 | 0.08 / 0.23 / 1.5 | 1.2 | 0.00015 | 3.2e-6 | 0.0004 | -0.27 / -3.0 |
| MEO | 491 | 0.24 / 1.1 / 4.7 | 10 | 0.00015 | 1.5e-6 | 0.0007 | 0 / -0.37 |
| GEO | 1,497 | 1.2 / 8.6 / 108 | 201 | 0.00045 | 2.5e-6 | 0.0018 | 0 / -81 |
| HEO (e >= 0.1) | 1,635 | 0.8 / 7.9 / 66 | 73 | 0.00089 | 1.3e-5 | 0.0028 | -3.3 / -126 |

- **The set-to-set scatter in LEO is tens of centimetres in a**, hundreds of times below ESA's ~100 m radial error.
  Consecutive sets are fitted to overlapping observations, so they move together.
- **Inclination is quantised.** 0.00015 deg is 1.4826 x 0.0001 deg, the last decimal of the TLE format: for most
  LEO objects the inclination noise is the format, so it needs a calibrated floor, not a per-object sigma.
- **2001 is 5 to 10 times noisier** in LEO (sigma a p50: 2.7 m below 650 km, 1.5 m at 650-1000 km, 0.5 m at
  1000-2000 km; GEO 100 m) with stronger decay (-12.8 m/day p50 below 650 km). Thresholds cannot be constants.

### The noise is heavy-tailed (2019, detrended consecutive change in a)
| Class | Type | p50 (m) | p99 (m) | p99.9 (m) | p99.99 (m) |
|---|---|---|---|---|---|
| LEO 650-1000 km | DEBRIS | 0.13 | 3.2 | 16 | 89 |
| LEO 650-1000 km | ROCKET BODY | 0.05 | 0.85 | 3.9 | 6,237 |
| LEO 1000-2000 km | ROCKET BODY | 0.06 | 1.1 | 4.7 | 328 |
| LEO < 650 km | PAYLOAD | 0.19 | 34 | 1,341 | 29,228 |
| GEO | ROCKET BODY | 3.8 | 203 | 1,374 | 102,299 |

A Gaussian would put p99.99 at about 4 sigma. Here it sits at hundreds or thousands of sigma, even for objects that
cannot manoeuvre (cross-tagging, refits after a gap, a catalogue correction). This is why the textbook 5-sigma
rule fails (rule A, B3 below).

### Padded and checked sets (D-087)
LEO debris and rocket bodies, 2019: pairs of two checked sets have the heaviest tail (p99.9 247 m), pairs of two
padded sets 13 m, mixed pairs 21 m. So mixing the two layouts does not create false steps by itself. The groups
are not like for like (the layouts come in blocks, by object and period), so this is an observation, not a
property of the padded layout.

### Candidate rules
Every rule groups flags less than 1.5 days apart into one event (Buitrago Montenegro). "Persistence N" means the
next N sets **all** sit beyond the median of the previous 3 sets, on one side. **Calibrated** values are, per
orbit class, the 99.99th percentile of the measure over **debris and rocket bodies with even NORAD numbers** (they
cannot manoeuvre); those with **odd** numbers are held out and give the false-alarm rate. Every calibrated rule
also fires on an inclination step above its calibrated value.

| Rule | Test |
|---|---|
| A | one pair, \|change\| > 5 sigma (the literature's \|z\| > 5, no persistence) |
| B3 | persistence 3, step > 5 sigma |
| K3, K5 | persistence 3 (5), step > k x sigma, k calibrated per class |
| Q3, Q5 | persistence 3 (5), step > q x q99, q calibrated per class |
| C3 | persistence 3, step > a fixed height per class, calibrated |
| R | LEO only: the rolling trend in a rises faster than a calibrated rate (continuous low-thrust raising, which a step test cannot see because the trend absorbs it) |

**Calibrated values, 2019** (k and q are multipliers; t3 in metres; ti3 in degrees; rise in m/day). *These and the
event rates below came from an approximate percentile (DuckDB's `approx_quantile`), which the re-run found to be
wrong at the 99.99th percentile and not repeatable; exact values are under "Full-backfill re-run".*

| Class | Calibration objects | k3 | q3 | t3 | ti3 | rise |
|---|---|---|---|---|---|---|
| LEO < 650 km | 116 | 48 | 9.6 | 44 | 0.0068 | 3.5 |
| LEO 650-1000 km | 2,663 | 3,598 | 64 | 1,727 | 0.0066 | 77 |
| LEO 1000-2000 km | 1,222 | 150 | 112 | 3,134 | 0.022 | 216 |
| MEO | 93 | 232,981 | 7,402 | 129,371 | 0.070 | 97 |
| GEO | 163 | 149 | 13 | 3,774 | 0.098 | 374 |
| HEO | 718 | 8,732 | 54 | 29,765 | 0.17 | 1,609 |

In 2001 the same calibration gives t3 = 654 m at 650-1000 km (2019: 1,727 m) and 847 m at 1000-2000 km (3,134 m),
and fails below 650 km (44 calibration objects; t3 = 497 km), because few low objects from 2001 are still in orbit
to be in the sample.

**Events per object-year, 2019** (held-out debris and rocket bodies = false alarms; payloads = what would be shown):

| Class | Held-out objects / payloads | A false / payload | B3 false / payload | **K3 false / payload** | Q3 false / payload | C3 false / payload | R false / payload |
|---|---|---|---|---|---|---|---|
| LEO < 650 km | 131 / 487 | 5.9 / 10.6 | 9.9 / 13.8 | **0.053 / 1.78** | 0.046 / 0.33 | 0.031 / 1.74 | 0.031 / 1.15 |
| LEO 650-1000 km | 2,625 / 985 | 5.4 / 5.9 | 11.5 / 10.0 | **0.033 / 0.126** | 0.056 / 0.122 | 0.033 / 0.110 | 0 / 0.005 |
| LEO 1000-2000 km | 1,155 / 836 | 4.7 / 5.5 | 11.0 / 14.6 | **0.038 / 0.205** | 0.024 / 0.069 | 0.003 / 0.097 | 0 / 0.033 |
| MEO | 81 / 317 | 6.3 / 12.0 | 27 / 34 | **0.049 / 0.041** | 0.049 / 0.019 | 0.049 / 0.066 | n/a |
| GEO | 155 / 1,179 | 10.4 / 24.8 | 42 / 46 | **0.17 / 3.41** | 0.058 / 0.22 | 0.19 / 0.61 | n/a |
| HEO | 716 / 201 | 9.9 / 12.0 | 25 / 31 | **0.063 / 0.89** | 0.067 / 0.95 | 0.10 / 1.00 | n/a |

K5 and Q5 (five later sets) are within a few per cent of K3 and Q3. In 2001, K3's held-out false rate is 0.025
(650-1000 km), 0.029 (1000-2000 km), 0.012 (GEO) and 0.17 (HEO) per object-year.

Reading it:
- **A and B3 are unusable**: 5 to 46 events per object-year on debris, as many as on payloads.
- **K3, Q3 and C3 hold the held-out false rate near the 1-in-10,000-sets target** (about 0.03 to 0.06 a year in
  LEO), which confirms the calibration transfers between halves of the catalogue.
- **A rough precision** (1 minus false rate over payload rate, assuming payloads are as noisy as debris; in LEO
  they are quieter) for K3: LEO < 650 km 97%, GEO 95%, HEO 93%, LEO 1000-2000 km 81%, LEO 650-1000 km 74%,
  **MEO about 0%** (the payload rate is no higher than the false rate).
- *The precision figures in this list and the Q3 finding below were measured with the approximate percentile; see
  "Full-backfill re-run" for the exact ones (650-1000 km 93%, 1000-2000 km 75%; Q3 finds 8 of the ISS's 9).*
- **Q3 is blind to busy satellites**: an object that manoeuvres often has manoeuvres in its own 99th percentile
  (the ISS's q99 is 224 m), so its threshold rises over them (3 of the ISS's 9 large reboosts found).
- **C3 misses small manoeuvres on quiet objects**: one height per class (1.7 km at 650-1000 km) is set by the
  noisiest debris; in GEO it finds 0.61 events per payload-year against K3's 3.41 (station keeping).
- **R finds low-thrust raising** (all 11 Starlink satellites of the 11 Nov 2019 launch in the sample, 25 events;
  the step rules find 4 at most), at a false rate of 0.031 below 650 km.

### Validation against published manoeuvres: the ISS (NORAD 25544), 2019
NASA's PIMS acceleration handbook records each reboost (read 13 Dec 2026, `gipoc.grc.nasa.gov/pims/pimsdocs/public/ISS Handbook/`):

| NASA record | Published | K3 event (jump between sets) | Step found | Burn inside the window? |
|---|---|---|---|---|
| Progress 71P reboost 2019-01-18 | began 18:01 GMT, ~8 min; "the ISS climbed about 1.8 km" | 01-18 20:19 → 01-19 01:08 | +1,754 m | yes, with a 1-day lead (burn 2.3 h before the first set's epoch) |
| Progress 71P reboost 2019-02-26 | began 02:21:05 GMT, ~8 min | 02-26 02:43 → 08:20 | +1,598 m | yes, with the lead (0.4 h) |
| Progress 71P reboost 2019-05-23 | began 16:08 GMT, ~20 min; "climbed about 4.4 km" | 05-23 16:28 → 23:10 | +4,702 m | yes, with the lead (0.3 h) |
| Service Module reboost 2019-07-03 | began 00:18:15 GMT, ~38 s | 07-03 01:56 → 03:48 | +933 m | yes, with the lead (1.6 h) |
| Progress 73P double reboost 2019-08-15 | two burns "about three hours apart"; the second starting 08:55 GMT, ~9 min 45 s | 08-15 09:22 → 12:22 (one event) | +2,647 m | the second, with the lead (0.5 h); the first, about 3.5 h before |

All five published reboost days are found by K3 and C3, with sizes matching NASA's (1.75 against "about 1.8" km,
4.70 against "about 4.4" km). **The burn always came before the epoch of the last set that still showed the old
orbit** (by 0.3 to about 3.5 h): an element set's epoch is a reference time, and a set fitted to observations from
before a burn can carry an epoch after it. So the shown window must start earlier than the last old set (see
Decision). K3 also finds four more large ISS steps (23 Mar +1,364 m, 14 Sep +1,145 m, 7-9 Nov +760 m, 26 Dec
+1,754 m) whose dates were not checked against a NASA record, and two small ones (22 Apr -177 m, 3 Sep -42 m)
that are unexplained and not checked against any record (noise, or effects such as docking or venting, are
possibilities). 11 K3 events on the ISS in 2019; 40 under rule A.

**Starlink.** Spaceflight Now (24 May 2019) quotes the plan: deployed at 440 km, raised to 550 km by "krypton ion
propulsion". Those first 60 have all come down, so they are not in the sample; the 11 of the November 2019 launch
that remain are. Their rolling trend in November 2019 has a median of +5.9 km/day: continuous raising, invisible to
a step test (K3: 4 events) and caught by R.

**Not validated.** No GEO, MEO or HEO manoeuvre with a published date was checked; no collision avoidance
manoeuvre (ESA's Aeolus avoidance of 2 Sep 2019 is a known case, but Aeolus re-entered in 2023 and is not in the
store's scope). The 2001 sample has no published dates checked.

## Full-backfill re-run (14 Dec 2026)
**What was run.** The same script on the finished store (`orbit_history/spacetrack_gp_history/`, run
`backfill-gp_history-2026-12-13`: 164,546,557 element sets, 28,128 objects, epochs 1959-2025), **every year 1959 to
2025, every object, no sampling**, DuckDB at 1 GB and 2 threads, object types from the 28 Nov 2026 warehouse.
Compute: 48 min for the 67 years (no year over 4 min), plus 8 min of reruns after two fixes: exact calibration
(below), and 2025 (16.2 M sets, 3.3 min), whose per-object medians ran out of memory until done in buckets. 2019 now has 6,016,002 sets (the sample had 6,005,471), so the 2019 changes
below come from the method fix, not from new data.

**A method fix changes the thresholds.** The calibration took the 99.99th percentile with an approximate
algorithm (`approx_quantile`). Checked against the exact value (`quantile_cont`) on 2019, it was wrong by up to 47
times and gave a different answer on each run: 650-1000 km k3 was 3,598 in the sample, then 3,651, 2,077 and 2,083
on three runs over the same full-store data, and is **78 exactly**. A threshold must be exact and repeatable (the pipeline is deterministic),
so the script now uses exact percentiles, one orbit class at a time to stay inside the memory limit. Every figure
in this section is exact.

**2019, earlier (approximate) against now (exact).** Events per object-year under K3; precision as defined above
(1 minus false rate over payload rate).

| Class | k3 earlier / now | Held-out false, earlier / now | Payload, earlier / now | Precision, earlier / now |
|---|---|---|---|---|
| LEO < 650 km | 48 / 36 | 0.053 / 0.099 | 1.78 / 2.08 | 97% / 95% |
| LEO 650-1000 km | 3,598 / 78 | 0.033 / 0.078 | 0.126 / 1.08 | 74% / **93%** |
| LEO 1000-2000 km | 150 / 107 | 0.038 / 0.054 | 0.205 / 0.213 | 81% / 75% |
| MEO | 232,981 / 224,716 | 0.049 / 0.049 | 0.041 / 0.041 | ~0% / below 0 |
| GEO | 149 / 120 | 0.17 / 0.20 | 3.41 / 4.11 | 95% / 95% |
| HEO | 8,732 / 999 | 0.063 / 0.089 | 0.89 / 1.10 | 93% / 92% |

The lower 650-1000 km multiplier finds about 8 times as many payload events at a little over twice the false rate,
so that class passes 90% in 2019. 2001 on the full store (2,592,420 sets, 6,600 objects, 52.9% padded) against the
sample: K3 held-out false 0.068 (sample 0.025) at 650-1000 km, 0.065 (0.029) at 1000-2000 km, 0.024 (0.012) in GEO,
0.27 (0.17) in HEO; t3 371 m (654 m) and 702 m (847 m).

**Known cases, re-checked (2019).**
- ISS: K3 still finds **all five** PIMS reboost days, with the same windows and sizes as the table above; 12 K3
  events in 2019 (earlier 11; the new one is a 39 m drop on 30 Jun, unexplained, like 22 Apr and 3 Sep). C3 gives
  24 ISS events, most of the extra ones steps of 30 to 90 m.
- **Q3 is no longer blind to the ISS:** with exact values it finds 8 of the 9 large reboosts (all but 7-9 Nov),
  against 3 earlier. The reason given for rejecting option C rested on the approximate threshold.
- Starlink, November 2019 launch: R still finds all 11 satellites (25 events); K3 finds 8 events on 6 of them
  (earlier 4 on 4).
- No other published manoeuvre was checked; 2020-2025 have none checked.

**Across 2004-2025** (the backfill years D-087 targets; 22 years, per-year calibration as proposed):

| Class | Calibration objects (2004 → 2025) | k3, lowest to highest | Years with at least 100 calibration objects | Years at 90% precision or more | Years with held-out false rate above 0.1 |
|---|---|---|---|---|---|
| LEO < 650 km | 50 → 336 | 12 to 5,038 | 8 (2018 on) | 14 | 11 |
| LEO 650-1000 km | 907 → 3,242 | 43 to 119 | 22 | 11 (every year 2015-2025) | 0 |
| LEO 1000-2000 km | 922 → 1,248 | 49 to 143 | 22 | 5 (2010, 2021-2023, 2025) | 1 |
| MEO | 52 → 99 | 34 to 347,500 | 1 (2024) | 6 | 8 |
| GEO | 94 → 198 | 58 to 10,130 | 19 (2007 on) | 21 | 5 |
| HEO | 302 → 801 | 244 to 1,401 | 22 | 9 | 8 |

Reading it:
- **The per-class multiplier is stable where the calibration set is large** (650-2000 km: k3 between 43 and 143 in
  every year) and **jumps by orders of magnitude where it is small** (LEO < 650 km 5,038 in 2018; GEO 10,130 in 2015;
  MEO up to 347,500): a 99.99th percentile of a few tens of thousands of steps is set by a handful of steps, often
  one object. In such a year the rule goes nearly blind (LEO < 650 km 2018: 0.28 payload events per payload-year
  against 2.1 in 2019).
- **LEO < 650 km** passes 90% precision in most years, but has fewer than 100 calibration objects before 2018 (it
  fails closed there under item 4 of the Decision), and its held-out false rate is above the record's 0.1 trigger in
  11 of 22 years, including 2020 (0.14), 2021 (0.18), 2024 (0.11) and 2025 (0.11). That revisit trigger fires.
- **650-1000 km reaches 90% in every year from 2015 with the per-year multiplier**; before 2015 it never does
  (29% to 89%).
- **1000-2000 km** reaches 90% in 5 years only; a higher multiplier helps (next table).
- **MEO** still cannot be shown: the false rate is above 0.1 in 8 years, and 0.51 to 0.83 per object-year in 2021,
  2022, 2024 and 2025, at or above the payload rate. Not explained.
- **GEO** passes in 21 of 22 years and HEO in 9 (most of 2015-2025).
- The literature's |z| > 5 (rule A) gives **0.9 to 23.6 false events per object-year** on held-out debris across
  the 22 years and six classes. Still unusable.

**One multiplier for all years (tested, not proposed yet).** Since sigma is per object and already follows the solar
cycle (LEO < 650 km median sigma: 0.21 m in 2018, 26 m in 2022), a multiplier pooled over 2004-2025 was tried: exact
99.99th percentile over all even-numbered debris and rocket bodies of the 22 years, per class (k: LEO < 650 km 55,
650-1000 km 73, 1000-2000 km 97, MEO 351, GEO 315, HEO 577; inclination value pooled the same way). Events per
object-year, mean over the 22 years:

| Class | k | Mean held-out false | Highest year | Mean payload | Years at 90% or more |
|---|---|---|---|---|---|
| LEO < 650 km | pooled 55 | 0.093 | 0.30 | 1.19 | 14 |
| LEO < 650 km | 200 | 0.072 | 0.28 | 0.71 | 15 |
| LEO 650-1000 km | pooled 73 | 0.073 | 0.21 | 0.66 | 11 (2015-2025) |
| LEO 650-1000 km | 200 | 0.049 | 0.20 | 0.35 | 10 |
| LEO 1000-2000 km | pooled 97 | 0.059 | 0.19 | 0.39 | 7 |
| LEO 1000-2000 km | 500 | 0.038 | 0.18 | 0.21 | **11 (2015-2025)** |
| MEO | pooled 351 | 0.111 | 0.44 | 0.33 | 9 |
| GEO | pooled 315 | 0.053 | 0.36 | 1.15 | 20 |
| GEO | 500 | 0.034 | 0.13 | 0.75 | 21 |
| HEO | pooled 577 | 0.093 | 0.24 | 0.49 | 9 |

- A pooled multiplier does as well as yearly ones where the yearly ones are stable, and removes the blind years
  (GEO 20 years at 90% against 18 with at least 100 calibration objects per year).
- **The multiplier asked for in the earlier text** (650-2000 km at 90%): 650-1000 km needs none higher than its own
  (73 pooled, 43-119 yearly), and passes 2015-2025; 1000-2000 km needs about **500**, and then passes every year
  2015-2025. **No multiplier reaches 90% in either band before 2015**: raising k lowers the payload rate faster
  than the false rate.
- **The false rate has a floor that k does not lower** (in LEO about 0.04-0.07 per object-year at k = 20,000): what
  remains is the inclination test (calibrated separately) or steps beyond 20,000 sigma (cross-tagging, refits); the
  two were not split.

**New caveats.**
- **Low-thrust rule R**: the calibrated "rise" below 650 km is negative in 2013-2015 and 2022-2025 (-2.9 m/day in
  2024: in a solar maximum every debris object decays). R then fires on any satellite that holds its height, so
  payloads below 650 km get 12.7 to 20.2 R events per payload-year in 2022-2025 (Starlink keeping station against
  drag), at a held-out false rate of 0 to 0.09. R needs a floor, for example a rise above zero, or above the
  object's own decay; not yet measured.
- **Padded sets** (D-087) are only in some years: 41.9% of 2004's sets, none in 2005-2014, 29.9-75.4% in 2015-2020,
  none in 2021-2025 (and 52.9% of 2001). Padded pairs were not noisier than checked ones where both exist (LEO debris
  and rocket bodies, 99.9th percentile of the change: 2004 padded 64 m, checked 95 m; 2019 padded 12 m, checked
  171 m). Same caution as before: the groups are not like for like.
- **Sets without a checksum that are not in the padded layout** are not in the store: the backfill rejected them
  (36,118 in scope, run report). Their effect is a few missing sets, not measured here.
- **Sparse years**: 2013 and 2014 have about 2.2 to 2.4 M sets against 4.0 M in 2012, a median gap of 36 h (90th
  percentile 71 h) against about 21 h, and per-object sigma 3 to 5 times higher in LEO. Three later sets then span
  about 4.5 days, not 2.
- **Early decades**: a class-year first has 100 calibration objects in 1971 (1000-2000 km), 1973 (650-1000 km),
  1984 (HEO), 2007 (GEO), 2018 (LEO < 650 km) and 2024 (MEO, 100 exactly). Before then, under item 4, nothing is
  published; with a pooled multiplier the per-object sigma still needs 30 pairs per object. The store holds only
  objects in orbit today, so early low orbits are almost empty (LEO < 650 km: 1 calibration object in 1970, 20 in
  1985, 44 in 2001).
- **Precision still assumes payloads are as noisy as debris.** Before 2015 few payloads in the store manoeuvre (most
  are dead satellites still in orbit), so a low payload rate there reads as low precision.

## Full history with 2026 (17 Dec 2026)
**What was run.** The same script (exact percentiles, unchanged) on 2026: SatChecker's Space-Track sets for 1 Jan to
mid-Nov (D-096; from 13 Jul SatChecker's rendering of Space-Track's OMM values) plus SatTrack's own capture and seed
from 6 Nov, deduplicated on (object, epoch): **17,150,341 sets, 32,930 objects, median gap 11.0 h** (2025: 16.2 M sets,
27,894 objects, 9.9 h). Run 16 Dec 2026 for the round-20 mock (4 min at 1.5 GB, 2 threads); the cross-year summary and
the pooled test were re-run over 2004-2026 on 17 Dec. 2026 covers 1 Jan to about 13 Dec, so its rates are per
object over 0.96 of a year (not scaled up). Object types from the warehouse as before.

**2026, per-year calibration (item 4 as written), against 2025.** K3 events per object; precision as above.

| Class | Calibration objects 2025 / 2026 | k3 2025 / 2026 | Held-out false 2025 / 2026 | Payload 2025 / 2026 | Precision 2025 / 2026 |
|---|---|---|---|---|---|
| LEO < 650 km | 336 / 493 | 44 / 118 | 0.106 / **0.072** | 2.09 / 2.94 | 95% / **98%** |
| LEO 650-1000 km | 3,242 / 3,235 | 59 / 87 | 0.065 / 0.078 | 1.85 / 2.34 | 96% / 97% |
| LEO 1000-2000 km | 1,248 / 1,273 | 71 / 70 | 0.050 / 0.089 | 1.77 / 2.68 | 97% / 97% |
| MEO | 99 / 99 | 68 / 69 | 0.75 / 0.126 | 0.45 / 0.29 | below 0 / 56% |
| GEO | 198 / 206 | 356 / 757 | 0.032 / **0.128** | 2.42 / 0.90 | 99% / **86%** |
| HEO | 801 / 830 | 455 / 456 | 0.043 / 0.098 | 0.63 / 0.57 | 93% / 83% |

With 2026 the cross-year counts (2004-2026, 23 years) become: years at 90% or more: LEO < 650 km 15 (was 14 of 22),
650-1000 km 12 (11), 1000-2000 km 6 (5), MEO 6, GEO 21, HEO 9; years with a held-out false rate above 0.1: LEO
< 650 km 11 (unchanged; 2026 is below), 650-1000 km 0, 1000-2000 km 1, MEO 9 (8), **GEO 6 (5)**, HEO 8. Years with at
least 100 calibration objects: LEO < 650 km 9 (8), MEO still 1 (2026 has 99). The k3 ranges are unchanged.

**One multiplier for all years, re-pooled over 2004-2026.** Same method as above, with 2026 in the pool.

| Class | Pooled k 2004-2025 → 2004-2026 | Inclination value → | Mean held-out false (23 years) | Highest year | Mean payload | Years at 90% or more (of 23) | 2026: false / payload / precision |
|---|---|---|---|---|---|---|---|
| LEO < 650 km | 54.6 → **66.9** | 0.0078 → 0.0077 | 0.085 | 0.28 | 1.21 | 15 | **0.122** / 3.66 / 97% |
| LEO < 650 km, k = 200 | | | 0.071 | 0.28 | 0.78 | 16 | 0.062 / 2.29 / 97% |
| LEO 650-1000 km | 73.2 → 75.8 | 0.0158 → 0.0154 | 0.073 | 0.21 | 0.73 | 12 | 0.072 / 2.40 / 97% |
| LEO 650-1000 km, k = 200 | | | 0.050 | 0.21 | 0.42 | 11 | 0.009 / 1.88 / 99% |
| LEO 1000-2000 km | 97.5 → 96.3 | 0.0388 → 0.0380 | 0.060 | 0.20 | 0.48 | 8 | 0.035 / 2.52 / 99% |
| LEO 1000-2000 km, k = 500 | | | 0.039 | 0.19 | 0.28 | 12 | 0.012 / 1.83 / 99% |
| MEO | 351 → 335 | 0.0571 → 0.0571 | 0.108 | 0.44 | 0.32 | 10 | 0.011 / 0.18 / 94% |
| GEO | 315 → 346 | 0.104 → 0.112 | 0.055 | 0.29 | 1.09 | 18 | **0.256** / 2.13 / 88% |
| GEO, k = 500 | | | 0.036 | 0.17 | 0.77 | 21 | 0.169 / 1.30 / 87% |
| HEO | 577 → 566 | 0.208 → 0.205 | 0.093 | 0.24 | 0.49 | 9 | 0.058 / 0.49 / 88% |

Reading it:
- **The pooled multipliers barely move with a 23rd year** (650-2000 km within 4%, HEO 2%), except LEO < 650 km, whose
  pool gains the most 2026 rows (54.6 → 66.9): the pool is still small there. The pooled table is stable enough to
  commit and recalibrate once a year.
- **LEO < 650 km in 2026 passes comfortably** (97-98% precision). Its held-out false rate is 0.072 with the per-year
  k but **0.122 with the pooled k**, above the record's 0.1 trigger; k = 200 brings it to 0.062 for a third fewer
  payload events. Across the 23 years it stays above 0.1 in about half of them, so the stated-confidence wording
  matters (owner's choice below).
- **650-1000 km and 1000-2000 km pass in 2026** with any of the multipliers (97-99%); 1000-2000 km at k = 500 now
  passes in 12 of 23 years (every year 2015-2026).
- **GEO is worse in 2026**: held-out false 0.128 (per-year k), 0.256 (pooled), 0.169 (k = 500), all above the 0.1
  trigger, and precision 86-88%. 9 of GEO's 2026 held-out false events (per-year k) fall on one day, 15 Oct 2026,
  which is not one of SatChecker's outage days. Unexplained (a catalogue-wide GEO refit is one possibility; not
  checked). The revisit trigger fires for GEO in 2026.
- **MEO** passes in 2026 only with the pooled k (94%, on 0.18 payload events per object); one year is not a pattern,
  and with the per-year k it is 56%. It stays hidden.
- **HEO** falls to 83-88% in 2026, below the 90% bar.
- **No seam at the source change** (SatChecker to SatTrack's capture, 6-16 Nov) stands out: 650-1000 km had 28
  held-out false events in November 2026 against 25 in November 2025, and month-to-month clusters of that size occur
  in other years (October 2024: 73; January 2025: 32). The 13 Jul switch to SatChecker's OMM rendering shows no step
  in the monthly counts either. Neither is tested beyond these counts.
- **Known cases, 2026:** K3 finds 8 large ISS steps in 2026 (446 m to 4.3 km, e.g. 23-24 Jan +4,297 m, 27-28 Aug
  +2,187 m). Their dates were **not checked** against NASA's records; no other 2026 manoeuvre was checked.

**The owner's choices, 17 Dec 2026** (on the round-20 to round-24 mock-ups; the thresholds were accepted later the
same day, see "Accepted, 17 Dec 2026"):
- **Satellites only**: steps on debris and rocket bodies are never shown (item 8 already says so).
- **The lowest band (LEO < 650 km) is shown with its confidence stated, not hidden.** Hiding it would remove the
  Starlink satellites and the space stations, which orbit below 650 km: 854 of the 1,124 likely
  manoeuvres in the 7 days to 13 Dec 2026 are Starlink. The card states the band's measured rate in words.
- **Slow raising is stated on the page as a known gap for now.** Rule R stays off until it has a floor (see "New
  caveats": its calibrated rate is negative in solar-maximum years and it fires on station keeping), so a satellite
  climbing slowly with electric thrust is mostly not caught; the page's "How satellites manoeuvre" note says so.

**How this record feeds D-102 (PR #189, how orbit history reaches the app).** D-102 proposes a pipeline step
(`screen:manoeuvres`, the D-098 pattern: a time limit, keep the last good result) that applies this record's rule
once accepted and publishes a `recent_manoeuvres` dataset (every likely manoeuvre of the last 30 days, payloads only,
each with its window, size and confidence line), plus each object's manoeuvre events inside its per-object history
file. What D-102 needs from here: the rule (K3, persistence 3, grouping 1.5 days, the 24-hour window lead), a
threshold table per orbit class (pooled k and inclination value, committed and recalibrated yearly, like D-099's
error table, or per-year as item 4 says), the list of classes shown, and the false rate per class for the
confidence wording. The thresholds were accepted on 17 Dec 2026: D-102 takes the table in "Accepted, 17 Dec 2026" (GEO, MEO
and HEO-in-2026 not shown).

## Accepted, 17 Dec 2026
The owner accepted the thresholds on 17 Dec 2026, on condition that the 8 ISS steps K3 finds in 2026 match NASA's own
published reboosts. They do (table below), so this record is Accepted with these choices, which replace the
bracketed proposals in "Decision" where they differ:

1. **One threshold table, refreshed yearly** (replaces item 4's per-year calibration): a single pooled multiplier k
   and inclination value per orbit class, the exact 99.99th percentile over even-numbered debris and rocket bodies
   (at least 30 pairs) pooled over 2004 to the latest full year. Recalculated when Space-Track's yearly file arrives
   and is loaded into the store; committed with the run that uses it. Per-object noise (item 2) stays per object.
2. **The lowest band, LEO < 650 km, uses k = 200** (stricter than its pooled 66.9) and is shown with its confidence
   stated: in 2026, 0.062 held-out false events per object against 2.29 payload events, 97% precision.
3. **GEO is hidden** until the 15 Oct 2026 cluster is explained (investigation note below).
4. **Thresholds as accepted** (pooled 2004-2026):

| Class | k | Inclination value (deg) | Shown | 2026 held-out false / payload / precision |
|---|---|---|---|---|
| LEO < 650 km | **200** (pooled 66.9) | 0.0077 | yes, confidence stated | 0.062 / 2.29 / 97% |
| LEO 650-1000 km | 75.8 | 0.0154 | yes | 0.072 / 2.40 / 97% |
| LEO 1000-2000 km | 500 (pooled 96.3; the record's measured value for this band, every year 2015-2026 at 90% or more) | 0.0380 | yes | 0.012 / 1.83 / 99% |
| MEO | 335 | 0.0571 | no (never reliably 90%) | 0.011 / 0.18 / 94% |
| GEO | 346 | 0.112 | **no, until the 15 Oct 2026 cluster is explained** | 0.256 / 2.13 / 88% |
| HEO | 566 | 0.205 | only in years at 90% or more (item 8); 2026 is 88%, so not for 2026 | 0.058 / 0.49 / 88% |

Items 1-3 and 5-9 of "Decision" stand, with these choices: satellites (payloads) only; R (raising) stays off until it
has a floor, and the page states slow raising as a known gap; the 90% precision gate of item 8 is applied to each
year at the yearly refresh.

### ISS check, 2026 (NASA's station blog, read 17 Dec 2026)
K3 windows are in UTC: from 24 hours before the last set still showing the old orbit to the first set showing the new
one. NASA's posts give the day (and once a time); a burn on that day inside the window counts as a match. Sizes:
K3's step is the change in mean height; NASA gives apogee and perigee changes in statute miles (1 mile = 1.609 km).

| # | K3 window (UTC) | K3 step | NASA post (date published) | What NASA says | Match |
|---|---|---|---|---|---|
| 1 | 23 Jan 09:35 to 24 Jan 19:40 | +4,297 m | [23 Jan 2026](https://www.nasa.gov/blogs/spacestation/2026/01/23/crew-studies-cardiac-research-artificial-intelligence-as-dragon-boosts-stations-orbit/) | Dragon, Friday 23 Jan, 26 min 11 s; +3.1 mi apogee, +2.3 mi perigee (mean about 4.3 km) | yes |
| 2 | 18 Feb 05:10 to 19 Feb 19:53 | +1,662 m | [19 Feb 2026](https://www.nasa.gov/blogs/spacestation/2026/02/19/thursday-packed-with-human-research-as-stations-orbit-is-boosted/) | Progress 93, "on Wednesday" (18 Feb), 10 min 55 s; +2 mi perigee (apogee not given) | yes |
| 3 | 12 Mar 19:18 to 16 Mar 20:53 | +1,038 m | [13 Mar 2026](https://www.nasa.gov/blogs/spacestation/2026/03/13/week-wraps-with-space-biology-spacewalk-preps-and-space-station-reboost/) | Progress 93, 11:58 a.m. EDT (15:58 UTC, 13 Mar), 10 min 30 s; +0.5 mi apogee, +0.9 mi perigee (mean about 1.1 km) | yes |
| 4 | 15 Apr 19:29 to 16 Apr 20:16 | +446 m | [16 Apr 2026](https://www.nasa.gov/blogs/spacestation/2026/04/16/station-orbits-higher-as-crew-runs-new-science-experiments/) | Progress 93, "Wednesday night" (15 Apr), just over 5 min; no size given (the photo caption says 19 Nov 2025, which contradicts the text) | yes (on the text) |
| 5 | 9 Jun 12:19 to 10 Jun 09:59 | +1,567 m | [10 Jun 2026](https://www.nasa.gov/blogs/spacestation/2026/06/10/expedition-74-works-scientific-installs-suit-prep-ahead-of-canadarm2-repair-spacewalk/) | Progress 95, "early Wednesday" (10 Jun), over 8 min; "raising its altitude by 1.9 miles" (not split) | yes (day; no time given) |
| 6 | 1 Jul 02:54 to 4 Jul 02:07 | +1,900 m | [2 Jul 2026](https://www.nasa.gov/blogs/spacestation/2026/07/02/cartilage-cardiac-studies-and-cargo-ops-wrap-up-week-aboard-station/) | Progress 95, "on Wednesday" (1 Jul), nine and a half min; no size given | yes |
| 7 | 27 Aug 03:27 to 28 Aug 15:03 | +2,187 m | [27 Aug 2026](https://www.nasa.gov/blogs/spacestation/2026/08/27/nasa-northrop-grumman-complete-cygnus-xl-space-station-reboost/) | Cygnus XL, "today", 20 min 43 s; +0.2 mi apogee, +2.6 mi perigee (mean about 2.3 km) | yes |
| 8 | 25 Sep 04:10 to 26 Sep 00:18 | +1,951 m | [25 Sep 2026](https://www.nasa.gov/blogs/spacestation/2026/09/25/nasa-northrop-grumman-complete-cygnus-xl-space-station-reboost-2/) | Cygnus XL, "today", 18 min; +1.5 mi apogee, +0.8 mi perigee (mean about 1.9 km) (the photo caption says 27 Aug) | yes (on the text) |

All 8 match on the day; where NASA gives both apogee and perigee, K3's size is within about 10% of their mean.
Caveats: weekdays were turned into dates from each post's date; two posts have photo captions that contradict their
text (rows 4 and 8); NASA's times are mostly not given, so "inside the window" is checked to the day. Not checked:
whether NASA reported any 2026 reboost that K3 missed (the search found none outside these 8, but the June and later
archives were not read in full), and any manoeuvre other than the ISS.

### GEO investigation note (open)
9 of GEO's 2026 held-out false events (per-year k) have their first new set on 15 Oct 2026; no other GEO day in 2026
has more than one. 15 Oct is not one of SatChecker's outage days (D-096), and it falls in the SatChecker part of 2026
(the OMM-rendered period from 13 Jul). Possible causes, none checked: a catalogue-wide refit of GEO objects by the
publisher on that day, a SatChecker collection or rendering artefact, or real events. To check: whether the same
objects step on 15 Oct in Space-Track's 2026 yearly file once it is loaded (which separates a SatChecker artefact
from the publisher's data), and whether payloads also step that day. GEO stays hidden until then.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A. Per-object scale, multiplier calibrated per class and per year on objects that cannot manoeuvre, persistence over 3 later sets; inclination with a calibrated floor; plus a separate low-thrust raising rule (proposed)** | Uses each object's own noise (the roadmap's wording), so a quiet satellite's small burn counts and a noisy one needs a big one; the false-alarm rate is measured, not assumed (0.03-0.05 a year in LEO, held out, on the 2019 sample; 0.05-0.10 exact on the full 2019, 0 to 0.27 in LEO across 2004-2025); finds every published ISS reboost of 2019 with the right size; recalibrates itself as the solar cycle and tracking change; no hand-kept lists | Two rules (steps and raising) to explain; needs at least ~100 calibration objects per class and year, so some classes and early years fail closed; precision on the 2019 sample was only about 75-80% between 650 and 2000 km (exact, full store: 93% at 650-1000 km, 75% at 1000-2000 km) and about zero in MEO, so those need a higher bar or stay hidden | Height chart marks, recent list, per-fleet counts with a stated false rate; one metric for Search or ask; MEO and HEO wait |
| B. Fixed threshold per class (C3) | Simplest to explain ("a change of more than 1.7 km"); same false rate by construction | Misses small manoeuvres of quiet objects (GEO station keeping: 0.61 against 3.41 events per payload-year); the constants are not constant (650-1000 km: 1,727 m in 2019, 654 m in 2001), so it needs the same yearly calibration anyway | Fewer, larger events; per-fleet activity undercounted in GEO |
| C. Per-object tail scale (Q3) | Lowest false rate in some classes (GEO 0.058 approximate, 0.071 exact) | Blind to the satellites that manoeuvre most (ISS: 3 of 9 large reboosts) with the approximate threshold; **with the exact one it finds 8 of 9**, so this objection is weaker than first written and C needs a fresh comparison | Breaks the "recent manoeuvres" list for busy fleets if the blindness holds |
| D. The literature's 5-sigma (A, B3) | Familiar; one line | 5 to 46 false events per object-year: every object "manoeuvres" monthly | Rejected on the numbers |
| E. Defer until better data (SupGP, D-091; operator ephemerides) | Better accuracy for the fleets that publish them | Covers only some fleets; the 22-year backfill can only ever use GP; 7.20 waits indefinitely | Option A can switch input per object later; it is not either-or |

### Impact breakdown (option by operation)
| Operation | A (proposed) | B fixed | C tail | D 5-sigma | E defer |
|---|---|---|---|---|---|
| Detect, unattended | yes; ~3 min for a year of 6 M sets at 512 MB on the laptop (sets 40 s, pairs 47 s, noise 8 s, steps 80 s, events 15 s); forward runs touch only new sets | same | same | same | nothing to run |
| Calibrate | yearly per class, from data; fails closed below ~100 calibration objects | same calibration, coarser use | same | none (and wrong) | n/a |
| Height chart marks | yes, LEO and GEO; window and size | fewer marks | misses busy satellites | unreadable | none |
| Recent list | payloads, LEO and GEO, with confidence | yes | misses ISS-like objects | flooded | none |
| Per-fleet activity (7.13) | counts with a stated false rate; Starlink-like fleets need R | undercounts GEO | undercounts busy fleets | meaningless | none |
| Search or ask (6.0a) | one metric with caveats | same | same | no | none |
| Uncertainty rule | measured per class; classes failing the bar hidden | measured | measured | fails it | met by showing nothing |
| Maintenance | none day to day; a yearly summary of calibration counts | same | same | n/a | n/a |

## Decision (as proposed 13 Dec 2026; accepted with the changes in "Accepted, 17 Dec 2026")
Option A, as follows. Values in brackets are proposals to confirm.

1. **Input**: GP mean elements from the orbit history store, both layouts (D-087), analyst objects excluded.
2. **Per-object noise**: sigma = 1.4826 x MAD of the detrended consecutive change in a over the object's
   surrounding [365] days, floored at the class's 10th percentile; objects with fewer than [30] pairs take the
   class median. Detrending: rolling median of da/dt over the [21] surrounding pairs.
3. **Step**: the next [3] sets all sit beyond the median of the previous 3 sets by more than k x sigma, on one side;
   or the inclination does the same by more than the class's inclination value.
4. **Calibration**: per orbit class (LEO < 650, 650-1000, 1000-2000 km, MEO, GEO, HEO) and per calendar year
   (forward: the trailing 12 months), k and the inclination value are the [99.99th] percentile of the same measure
   on debris and rocket bodies with at least 30 pairs. A class-year with fewer than [100] calibration objects
   publishes nothing.
5. **Raising**: in LEO, a rolling trend in a above the class's calibrated rate is a "raising" event (continuous
   thrust), shown separately from steps.
6. **Grouping and window**: flags less than 1.5 days apart are one event. The window shown runs from [24 hours]
   before the epoch of the last set showing the old orbit to the epoch of the first set showing the new one
   (validated: every published ISS burn of 2019 falls inside it; the tightest needed lead was about 3.5 h).
7. **Size**: the median of the 3 sets after minus the median of the 3 before, in km of mean height, rounded to the
   uncertainty (about 3 sigma, so a whole number of metres to tens of metres in LEO).
8. **What is shown**: payloads only (a step on debris or a rocket body is a fragmentation, a tagging error or noise,
   never a manoeuvre); only in classes whose estimated precision for the year is at least [90%] (on 2019: LEO
   below 650 km, GEO and HEO; LEO 650-2000 km only with a higher multiplier, to be measured on the full backfill;
   MEO not shown).
9. **Confidence, stated**: the class's measured false rate, in words, for example: "Orbit raised by about 1.6 km
   between 25 Feb 02:43 and 26 Feb 08:20 UTC. Found by comparing public element sets (USSPACECOM via
   Space-Track.org); in this orbit band about 1 in 30 changes found this way may be noise." A raising event reads
   "Raising its orbit by about N km a day from DATE". No event is shown without its window and its confidence line.

### What the re-run suggested for the decision (14 and 17 Dec 2026; settled in "Accepted, 17 Dec 2026")
- Calibration percentiles must be **exact** (done in the script); the build must not use an approximate quantile.
- Consider a **multiplier pooled over all years per class** (per-object sigma still yearly), instead of item 4's
  per-year multiplier: as good where yearly values are stable, and no blind years. Item 4's "at least 100 calibration
  objects per class-year" would then apply to the pooled set.
- Item 8, which classes are shown at 90%: on the exact numbers, LEO < 650 km and 650-1000 km from 2015 (per-year or
  pooled k); 1000-2000 km from 2015 only with k of about 500; GEO in almost every year from 2004; HEO in most years
  from 2015; MEO in none reliably. Before 2015 no LEO band above 650 km reaches 90%.
- LEO < 650 km breaks the 0.1 false-rate trigger in 11 of 23 years (2026 included: 0.072 per-year k, 0.122 pooled).
  The owner chose (17 Dec 2026) to show it with its confidence stated, not hidden; see "Full history with 2026".
- GEO breaks the 0.1 trigger in 2026 (0.128 to 0.256 depending on k), with a cluster on 15 Oct 2026 not explained;
  the revisit trigger fires for GEO.
- Slow raising: the owner chose (17 Dec 2026) to state it on the page as a known gap while R has no floor.
- R needs a floor before it is used (see caveats); C (Q3) needs a second look now that it finds the ISS reboosts.

## Evidence
Full-backfill re-run, 14 Dec 2026: `manoeuvre_noise.py` (exact percentiles) on every year 1959-2025 of the finished
store, plus two one-off queries over its outputs (the cross-year summary and the pooled-multiplier test), outputs in
the session scratch folder, not committed. Earlier measurements: `manoeuvre_noise.py` on `sample_padded` (2019 and
2001), 13 Dec 2026; outputs kept in the
session's scratch folder, not committed (no data in the repo). NASA PIMS handbook PDFs for the five ISS reboosts,
Spaceflight Now on Starlink, and the papers in the literature table, all read 13 Dec 2026. Not verified: any
manoeuvre outside the ISS and the November 2019 Starlink launch; any published manoeuvre after 2019; payload noise
equal to debris noise (the precision estimate assumes it).

## Consequences
- A new mart and an app dataset later (7.20 build); this record changes nothing now.
- Calibration counts and the yearly thresholds become part of the run summary, so a class that fails closed is
  visible, never silent (the 18 Nov 2026 rule).
- The detected sizes are changes in **mean** height between published element sets; they are not delta-v, not
  absolute heights, and not usable for conjunction assessment (the Space-Track caution applies).
- Survivorship: the backfill holds only objects still in orbit, so early years and low orbits have few
  calibration objects; those class-years publish nothing.

## Revisit when
- ~~The full backfill finishes~~: done 14 Dec 2026 (see "Full-backfill re-run"). It found the approximate-percentile
  error and fired the 0.1 false-rate trigger below for LEO < 650 km.
- The forward capture adds a year, or the store is re-backfilled: rerun the cross-year summary; check the pooled
  multiplier still holds.
- D-091 (SupGP) or operator ephemerides arrive for a fleet: compare detections on the same objects; switch input
  per object if better. (SupGP landing merged in #171 on 14 Dec 2026 for analysis only, which is this case: the
  comparison is now possible for SpaceX, OneWeb, Kuiper, Planet, Iridium and GPS.)
- A held-out false rate above [0.1] per object-year in any shown class, in any year.
- A published manoeuvre of a satellite in scope is missed, or a published "no manoeuvre" period has a detection.
- The forward capture's cadence changes (D-078), since the persistence of 3 sets is then a different time span.
- A fleet raises or lowers with low thrust in MEO or GEO (all-electric GEO satellites): R is LEO-only today.
- **GEO is shown again only when the 15 Oct 2026 cluster is explained**: when Space-Track's 2026 yearly file is
  loaded, rerun 2026 GEO on it; if the cluster is gone (a SatChecker artefact) or explained, apply item 8's 90% gate to
  GEO as for any class.
- The yearly refresh: when Space-Track's yearly file arrives, recalculate the pooled table, rerun the year's 90% gate
  per class, and repeat the ISS check against NASA's posts for that year.
- GEO precision matters more: a model-based detector (CNES-style longitude and eccentricity vector) is the next
  step, not a looser threshold.

## Related
D-087 (store), D-007 (SGP4), D-091 (SupGP, separate), roadmap 7.3, 7.13, 7.20, 6.0a.

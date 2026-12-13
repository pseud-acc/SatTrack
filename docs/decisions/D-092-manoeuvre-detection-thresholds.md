# D-092 Manoeuvre detection: each object's own noise, a multiplier calibrated on objects that cannot manoeuvre, and three later sets that agree

**Status:** Proposed (13 Dec 2026; the owner has not seen it) · **Date:** 2026-12-13 · **PRs:** #TBD (record and
an analysis script only; no app or pipeline change)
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

**Calibrated values, 2019** (k and q are multipliers; t3 in metres; ti3 in degrees; rise in m/day):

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

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A. Per-object scale, multiplier calibrated per class and per year on objects that cannot manoeuvre, persistence over 3 later sets; inclination with a calibrated floor; plus a separate low-thrust raising rule (proposed)** | Uses each object's own noise (the roadmap's wording), so a quiet satellite's small burn counts and a noisy one needs a big one; the false-alarm rate is measured, not assumed (0.03-0.05 a year in LEO, held out); finds every published ISS reboost of 2019 with the right size; recalibrates itself as the solar cycle and tracking change; no hand-kept lists | Two rules (steps and raising) to explain; needs at least ~100 calibration objects per class and year, so some classes and early years fail closed; precision is only about 75-80% between 650 and 2000 km and about zero in MEO, so those need a higher bar or stay hidden | Height chart marks, recent list, per-fleet counts with a stated false rate; one metric for Search or ask; MEO and HEO wait |
| B. Fixed threshold per class (C3) | Simplest to explain ("a change of more than 1.7 km"); same false rate by construction | Misses small manoeuvres of quiet objects (GEO station keeping: 0.61 against 3.41 events per payload-year); the constants are not constant (650-1000 km: 1,727 m in 2019, 654 m in 2001), so it needs the same yearly calibration anyway | Fewer, larger events; per-fleet activity undercounted in GEO |
| C. Per-object tail scale (Q3) | Lowest false rate in some classes (GEO 0.058) | Blind to the satellites that manoeuvre most (ISS: 3 of 9 large reboosts), the ones visitors look for | Breaks the "recent manoeuvres" list for busy fleets |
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

## Decision (proposed; the owner decides)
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

## Evidence
All measurements above: `manoeuvre_noise.py` on `sample_padded` (2019 and 2001), 13 Dec 2026; outputs kept in the
session's scratch folder, not committed (no data in the repo). NASA PIMS handbook PDFs for the five ISS reboosts,
Spaceflight Now on Starlink, and the papers in the literature table, all read 13 Dec 2026. Not verified: any
manoeuvre outside the ISS; the full backfill (running); payload noise equal to debris noise (the precision estimate
assumes it).

## Consequences
- A new mart and an app dataset later (7.20 build); this record changes nothing now.
- Calibration counts and the yearly thresholds become part of the run summary, so a class that fails closed is
  visible, never silent (the 18 Nov 2026 rule).
- The detected sizes are changes in **mean** height between published element sets; they are not delta-v, not
  absolute heights, and not usable for conjunction assessment (the Space-Track caution applies).
- Survivorship: the backfill holds only objects still in orbit, so early years and low orbits have few
  calibration objects; those class-years publish nothing.

## Revisit when
- The full backfill finishes: rerun the script on every year 2004-2025; replace the 2019 tables; set the
  LEO 650-2000 km multiplier that reaches 90% precision; check which class-years fail closed.
- D-091 (SupGP) or operator ephemerides arrive for a fleet: compare detections on the same objects; switch input
  per object if better.
- A held-out false rate above [0.1] per object-year in any shown class, in any year.
- A published manoeuvre of a satellite in scope is missed, or a published "no manoeuvre" period has a detection.
- The forward capture's cadence changes (D-078), since the persistence of 3 sets is then a different time span.
- A fleet raises or lowers with low thrust in MEO or GEO (all-electric GEO satellites): R is LEO-only today.
- GEO precision matters more: a model-based detector (CNES-style longitude and eccentricity vector) is the next
  step, not a looser threshold.

## Related
D-087 (store), D-007 (SGP4), D-091 (SupGP, separate), roadmap 7.3, 7.13, 7.20, 6.0a.

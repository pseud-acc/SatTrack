# D-067 Orbit classes: GSO is 23 to 25 hours; HEO is High Earth orbit

**Status:** Accepted (owner, 29 Nov 2026) · **Date:** 2026-11-29 · **PRs:** this PR
(`fix/orbit-classes-gso-window-heo-name`)
**Component:** dbt macro `helper__classify_orbit_class` (`orbit_class` on `fct__gp_elements` and
`fct__satellite_master`), the filter panel's orbit help (`app/layouts/components/filters/orbit_filter.py`), the
details card, the Explore pages and the FAQ · **Tier:** contained (a rule's boundaries and a label; no new field)

## Context
The owner noticed geosynchronous objects shown as HEO, for example TITAN 3C TRANSTAGE DEB (SATCAT 43513): a
near-circular orbit of 25 h 12 min, some 1,250 to 1,700 km above the geostationary ring, labelled "Highly
elliptical orbit". An analysis of the 28 Nov 2026 data against GCAT's Current Catalog found two faults.

1. **The GSO window was narrower than the published one.** SatTrack used ±3% of 1,436 min (1,392.92 to 1,479.08).
   GCAT's orbit categories give 23:00 to 25:00 for near-synchronous orbits (its GEO/NS and GEO/D rows). 42 objects
   GCAT classes as geosynchronous fell outside SatTrack's window: 29 were HEO and 13 MEO. None is a working
   satellite; most are retired geostationary satellites and stages in graveyard orbits.
2. **HEO did not mean what its label said.** In the rule, HEO is "everything slower than the GSO window". Of 114 HEO
   objects, 86 had an eccentricity under 0.25. Meanwhile about 1,300 objects GCAT classes as highly elliptical,
   Molniya or transfer orbits were MEO, because the rule goes by period.

## Published definitions (read 29 Nov 2026)
| Source | Relevant text |
|---|---|
| GCAT, Orbital categories (https://planet4589.org/space/gcat/web/intro/orbits.html) | GEO/NS "Near-sync" 23:00 - 25:00; GEO/D "Drift GEO" 23:00 - 25:00; VHEO "Very High Earth Orbit", "Above 25:00"; HEO "Highly Elliptical orbit", 4:03 - 23:00, eccentricity 0.50-0.92; MEO "Medium Earth Orbit", 2:07 - 23:00 |
| Space-Track.org documentation (public page) | Names "Highly Elliptical Orbit (HEO)" once, with no definition; its only numeric rule is a "Geosynchronous Report" for periods "between 1430-1450 minutes". Regime definitions sit behind its login and were not read |
| NASA Earth Observatory, Catalog of Earth Satellite Orbits (https://science.nasa.gov/earth/earth-observatory/catalog-of-earth-satellite-orbits) | "three types of Earth orbits: high Earth orbit, medium Earth orbit, and low Earth orbit"; "This special, high Earth orbit is called geosynchronous." |

**Conflicts, reported to the owner before building:**
- Neither GCAT nor Space-Track uses "High Earth orbit" for the letters HEO; both mean highly elliptical. NASA uses
  "high Earth orbit", but as a class that starts at geosynchronous, not above it.
- Space-Track's 1,430 to 1,450 min is a report's search setting, close to SatTrack's GEO; it is not a definition of
  near-synchronous orbits. GCAT's is the only published window found for those.

## Options
| Option | Objects that change (28 Nov) | Working satellites | Note |
|---|---|---|---|
| **A. GSO = GCAT's 23:00 to 25:00** | 42 | 0 | Published basis; fixes the reported fault |
| B. Also class by eccentricity (HEO = e ≥ 0.5) | about 1,323 | 21 | Makes HEO "highly elliptical"; changes what MEO and HEO return |
| C. A graveyard class or a wider GSO (to 1,560 or 1,600 min) | 67 to 76 | 0 | No published source for any cut above 25:00 |
| D. Adopt GCAT's category outright | 1,434 | 80 | 623 objects would have no class; lags the live elements |

## Decision
Owner, 29 Nov 2026: widen GSO to 23 to 25 hours citing GCAT, and rename HEO to **High Earth orbit**, not highly
elliptical.

- **Rule, by period (minutes), first match wins:** LEO under 128; GEO when mean motion is 0.99 to 1.01 rev/day with
  e < 0.01 and i < 1°; GSO 1,380 to 1,500; MEO 128 to under 1,380; HEO anything slower.
- **HEO is "High Earth orbit": slower than 25 hours, beyond geosynchronous.** That is exactly GCAT's VHEO ("Above
  25:00"). The stored code stays `HEO` (no contract change); the name and help text change everywhere it is shown.
- **Highly elliptical orbits are not a class.** They are counted by their period, mostly under MEO, and the MEO help
  text now says so.
- **LEO loses its "and e < 0.25" condition.** It was never decisive: an orbit of under 128 min has a semi-major axis
  under 8,413 km, so an eccentricity of 0.242 already puts its perigee at the Earth's surface. No object met the old
  branch (period < 128 with e ≥ 0.25, which fell to HEO), and under the new name that branch would have been wrong.

## Evidence
- The macro, evaluated on the 28 Nov 2026 elements (32,631 objects): 42 change class, all to GSO (29 from HEO, 13 from
  MEO); 21 are inactive satellites, 16 rocket bodies, 5 debris; no working satellite changes. New totals: LEO 28,463,
  MEO 2,379, GSO 1,322, GEO 382, HEO 85. SATCAT 43513 (1,511.5 min) stays HEO, now truthfully named; Chinasat 22
  (26058) and GSAT 1 (26745) become GSO.
- dbt unit test `ut__int__spacetrack__satellite_catalogue__orbit_class`: 17 rows covering each boundary (1,379.9 /
  1,380 / 1,500 / 1,500.1 min) and six real objects. Its rows were also run through the macro's SQL directly in
  DuckDB: all 17 match. The unit test itself runs in the pipeline's `dbt build`, not in CI's parse-only check.
- App tests hold the orbit names in the filter panel, the details card and the Explore pages to one another.

## Consequences
- Takes effect at the next pipeline run; the app's wording changes on deploy. Between the two, the 42 objects carry
  the new name for HEO with their old class.
- The 38 objects just above 25 hours (old geostationary satellites further out) remain HEO, correctly described.
- "HEO" in SatTrack no longer matches GCAT's or Space-Track's use of the letters. The help text and the column
  definition say so.
- 61 objects GCAT calls stationary are GSO in SatTrack (tilt between 1° and 3°), and 19 sit either side of the
  LEO/MEO line (128 min against GCAT's 2,000 km). Unchanged here.

## Revisit when
- A separate "highly elliptical" class is wanted (option B): it changes two filter buttons for about 1,300 objects.
- GCAT changes its orbit categories, or Space-Track's regime definitions are read and differ.
- The GEO tilt limit (1° against GCAT's 3°) or the LEO boundary is questioned.

## Related
D-053 (object type and status), D-056 (filters); the orbit help text of 26 Nov 2026; roadmap 3.17.

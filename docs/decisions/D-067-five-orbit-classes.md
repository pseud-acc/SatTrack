# D-067 Five orbit classes by period, with GCAT's edges and codes and NASA's names; "highly elliptical" as a shape line

**Status:** Accepted (owner, 29 to 30 Nov 2026), two items provisional (below) · **Date:** 2026-11-30 ·
**PRs:** this PR (`feature/orbit-classes-five`)
**Component:** `pipeline/transform/macros/tracking/helper__classify_orbit_class.sql`, `int__spacetrack__satellite_catalogue`,
`fct__satellite_master` (`orbit_class`, new `flag_highly_elliptical`), the `objects` dataset (schema 3), the orbit
filter (`app/layouts/components/filters/orbit_filter.py`, `assets/05_panel.css`), the details card, satellite page,
List View, CSV download and Explore · **Tier:** full (changes a public data value and the CSV's contents)
**Replaces** the rule ported on 2026-10-25 from the old app (`export_app_data.py`), which had no decision record.

## Context
The old rule (LEO: period < 128 min and e < 0.25; GEO: mean motion 0.99 to 1.01 rev/day, e < 0.01, i < 1°; GSO:
period within 0.97 to 1.03 × 1436 min; MEO: 128 min up to 0.97 × 1436; everything else HEO) had no published source.
Its "HEO" mixed two different things: very high orbits (over a day) and highly elliptical ones that happened to fall
outside the other bands, while most highly elliptical orbits (Molniya, transfer orbits) were counted as MEO. "HEO"
also means "highly elliptical orbit" in most sources, so the label read wrongly for a third of its members.

The owner's rules for this: definitions only from published sources, cited (the owner, 29 Nov 2026: "NASA is the
right source - can be trusted. GCAT - fine to use"); robust, self-describing values (no lookup layer, but see
decision 1: the owner chose codes with a small lookup for this field); UX choices
discussed and mocked up first; no control that does nothing in production.

Sources (read 29 Nov 2026):
- **GCAT orbit classes**, J. McDowell, https://planet4589.org/space/gcat/web/intro/orbits.html (table "Code | Name |
  Period (hr:min) | Height (km) | Inclination (deg) | Eccentricity"): LEO/P, LEO/S, LEO/R "Up to 2:07"; MEO "Medium
  Earth Orbit" 2:07 - 23:00, eccentricity 0.00-0.50; HEO "Highly Elliptical orbit" 4:03 - 23:00, 0.50-0.92; GTO
  10:00 - 12:30, 0.50 - 0.77; GEO/S "Stationary" 23:55.5-23:56.5, inclination 0.0 - 3.0, eccentricity 0.00 - 0.01;
  GEO/D "Drift GEO" and GEO/NS "Near-sync" 23:00 - 25:00; VHEO "Very High Earth Orbit" Above 25:00. The page does not
  say whether range ends are inclusive, and has no rule for missing values.
- **NASA Earth Observatory, "Catalog of Earth Satellite Orbits"** (H. Riebeek, 2009, updated 14 Nov 2025),
  https://science.nasa.gov/earth/earth-observatory/catalog-of-earth-satellite-orbits/: names the low, medium and high
  Earth orbit bands (no numeric edges); "This special, high Earth orbit is called geosynchronous"; geostationary is a
  "circular geosynchronous orbit directly over the equator (eccentricity and inclination at zero)"; Molniya and
  semi-synchronous (GPS) orbits are medium Earth orbits.

## Options

Classification:

| Option | For | Against | Fit with planned features |
|---|---|---|---|
| Keep the old rule, rename HEO | No data change | Unsourced edges; "HEO" still mixes very high and elliptical; most elliptical orbits still in MEO | Explore and NL query would keep quoting a rule nobody published |
| Two groups: height band and orbit type (owner's first choice: "To be unambiguous, I think there's no option but to have two separate groups based on height and type") | Unambiguous | Two selectors in the panel; the owner later: "I'm not too keen on the multiple selectors" | Two fields to filter by everywhere |
| **Five classes by period, GCAT's edges, NASA's names; shape as a separate flag** (owner: "LEO - Low, MEO - Medium, GSO - Geo synchronous, GEO - Geo stationary, vHEO - very High -> to distinguish from HEO" … "this would simplify things significantly") | One selector; every edge sourced; "very high" can't be read as "highly elliptical" | GEO is a subset of the geosynchronous ring, shown as two options; a few classes change for existing objects | One field to filter by; the flag is available to later views |

Filter layout (the trial showed the five full names cut off and the control 53 to 65 px tall; owner, 30 Nov 2026:
"Filter looks awful - names are cut out and the pill is too deep with loads of whitespace. Need to rethink keeping it
on one line - or potentially bring back the abbreviations"):

| Option | For | Against |
|---|---|---|
| **a. Codes on the buttons (LEO · MEO · GSO · GEO · VHEO), full name in each hover card** (chosen) | One row the height of the Status control; the names in full one hover away | Abbreviations need the card to be understood |
| b. Two rows of full words | Words visible | A tall control; the row break splits the geosynchronous ring |
| c. Shorter words (Geosync, Geostat) | Words visible | Not sourced names; still tight on a phone |

Values (owner, 30 Nov 2026, after the first version of this PR stored full names): "can we revert back to LEO etc.
since that's what is being shown?" and "revert to short names with small lookup (as this is something v unlikely to
change/drift)"; on the case: "happy with VHEO".

| Option | For | Against |
|---|---|---|
| Full names as values (first version of this PR) | A record explains itself; no lookup | The data says "Low Earth orbit" while every button and chip says "LEO"; every CSV value changes; old data needs every code mapped |
| **Codes as values, full names from one small lookup** (chosen) | The data matches what people see; three codes unchanged from before, so old data and scripts mostly still work; smaller files | A lookup (`ORBIT_NAMES`, mirrored in `selection.js`, held together by a test); five rows that are very unlikely to change |
| `vHEO` (lowercase v) | Reads as "very" | Mixed case invites case-folding bugs in links and filters; not GCAT's spelling |
| **`VHEO`** (chosen) | GCAT's own code, cited; upper case like the other four | Close to "HEO" at a glance (the hover card names it in full) |

## Decision
1. **`orbit_class`** holds one of five codes; the app shows NASA Earth Observatory's full names from one lookup
   (`ORBIT_NAMES` in `app/helper/helper__app_data.py`, the same table in `static/viewer/selection.js`). First match
   wins:
   - `GEO`, Geostationary orbit: GCAT GEO/S, period 1435.5 ≤ p ≤ 1436.5 min, inclination ≤ 3°, eccentricity ≤ 0.01;
   - `LEO`, Low Earth orbit: p < 127 min (GCAT "Up to 2:07");
   - `MEO`, Medium Earth orbit: 127 ≤ p < 1380 min (GCAT MEO 2:07 - 23:00);
   - `GSO`, Geosynchronous orbit: 1380 ≤ p ≤ 1500 min (GCAT GEO/D, GEO/NS 23:00 - 25:00), when not geostationary;
   - `VHEO`, Very high Earth orbit: p > 1500 min (GCAT VHEO "Above 25:00").
2. **Boundaries** (GCAT doesn't say): a value on an edge goes to the class whose range starts there: 127 min is
   Medium ("Up to 2:07" read as below 2:07, MEO starts at 2:07), 1380 min is Geosynchronous, 1500 min stays
   Geosynchronous (VHEO is "Above 25:00"). GEO/S's three ranges include both ends. The flag includes 0.50 (GCAT's
   HEO range starts at 0.50).
3. **Nulls**, following the old macro: a null period gives a null class. A null inclination or eccentricity can't be
   shown to be geostationary, so the object is classed by its period alone. A null eccentricity gives
   `flag_highly_elliptical` 0. (On 28 Nov 2026 no in-orbit object had a null period, inclination or eccentricity.)
   The export gives an object without a satellite-mart row a null class (as before) and flag 0.
4. **`flag_highly_elliptical`** = 1 when eccentricity ≥ 0.50 (GCAT's MEO/HEO boundary), at any period, else 0. It is
   shown only when it applies (owner: "SHow only when it applies"): "Shape: Highly elliptical" on the details card,
   the satellite page (and ", highly elliptical" in its headline), the List View's Shape column; the CSV carries the
   0/1 column under its contract name. **It is not a filter** (owner: "But I dont know whether its worth having on the
   filter"; lead recommended card/page/List/CSV only).
5. **Filter: option a.** Buttons `LEO`, `MEO`, `GSO`, `GEO`, `VHEO`, which are also the values; each hover card is
   titled with the full name and the code, e.g. "Very high Earth orbit (VHEO)", with height and rule. The chip shows
   the codes ("Orbit: LEO, GEO"), the phone's small card and the List View too; the details card and the satellite
   page give the full name with the code. Never a bare "HEO" user-facing. The GEO/GSO caveat (owner: "include the caveat re. GEO vs. GSO, but the orbits are multi-select
   anyways so a user can always pick both") is in the GSO card and the Explore Orbits caption.
6. **Segmented-control CSS** (bug fix): `.st-seg .dash-options-list-option` gets `min-width: 0; white-space: nowrap`,
   so a label never wraps or grows the control (it had grown to 53 px because flex items keep `min-width: auto`). The
   base keeps `flex: 1 1 0`, so Status keeps three equal buttons (`1 1 auto` would make "All" narrower); the orbit
   control adds the class `st-seg-fit` (`flex: 1 1 auto`). A browser test holds both controls to one row of the same
   height (32 px) with no label clipped, at the desktop sidebar and at 390 px.
7. **Contracts.** The `objects` envelope goes to **schema 3** (a field changed meaning). `orbit_class` gets an enum of
   the five codes in `objects.schema.json` and an `accepted_values` test on `fct__satellite_master` (which also makes
   the generated filter spec enforce them, the step D-033 noted for the backlog); `flag_highly_elliptical` is
   required, integer 0/1, not null.
8. **Old tracker links** with `?orbit=HEO` open `VHEO` (`OLD_ORBIT_CODES`, the one code that changed); the other
   codes are the same as before.
9. **Transitional read of schema 2 data.** The app deploys when this merges, but S3 keeps the last good data until the
   next pipeline run (and longer if runs fail), and the dyno reads data only at start-up. Without help, the orbit
   filter would match nothing in that window, a dead control. At start-up, a schema 1 or 2 objects file is upgraded
   in memory (`upgrade_pre_d067`): `HEO` read as `VHEO`, the flag set from the record's eccentricity,
   and the served `objects.json` re-encoded. Remove it once production has served schema 3 data for a while.

Provisional (lead's defaults, owner to confirm; each is one constant or one line to change):
- GCAT's 127-min (2:07) low edge, not the old 128 min: `helper__classify_orbit_class.sql` and the app's card text.
- Shape (highly elliptical) not in the filter.

## Evidence
Warehouse of 28 Nov 2026, rebuilt locally with this PR's models (`flag_in_orbit = 1`, 32,631 objects):

| Class | Objects | Active |
|---|---|---|
| LEO, Low Earth orbit | 28,436 | 15,840 |
| MEO, Medium Earth orbit | 2,406 | 194 |
| GSO, Geosynchronous orbit | 1,274 | 156 |
| GEO, Geostationary orbit | 430 | 419 |
| VHEO, Very high Earth orbit | 85 | 10 |

Rebuilt again with codes (30 Nov 2026, `int__spacetrack__satellite_catalogue+` on the same copy): the same counts per
class, active and highly elliptical; the unit test and both `accepted_values` tests pass.

The same as the measurements made with plain SQL before the build; a plain-Python version of the rule disagrees with
the model on 0 rows. Highly elliptical: 1,353 objects (32 active): 1,322 Medium (590 of them in GCAT's GTO window),
6 Geosynchronous, 25 Very high. Before: LEO 28,463, MEO 2,392, GSO 1,280, GEO 382 (369 active), HEO 114.
141 objects (60 active) change class against the old code mapped to its new name: GSO → Geostationary 60 (GCAT's 3°
allows more tilt than the old 1°), HEO → Geosynchronous 29, LEO → Medium 27 (the 127-min edge; 2 active), MEO →
Geosynchronous 13, GEO → Geosynchronous 12. With 128 min instead, Low would be 28,463 and Medium 2,379.
The objects file (Brotli) grew 3.5 KB (0.2%) with the full names and the flag: 1,726,364 bytes against 1,722,868;
with codes, only the flag is added.

## Consequences
- The CSV's `orbit_class` (and `satcat_tle.csv`'s `OrbitClass`) keep codes; `HEO` becomes `VHEO`, and 141 objects
  change class under the new edges. The CHANGELOG and the CSV's notes say so.
- A filter spec naming `HEO` is rejected by the schema (shared conformance case).
- The full names live in one lookup, `ORBIT_NAMES`, with a copy in `static/viewer/selection.js`; a test holds the two
  together and to the contract's enum.
- The app carries a schema 2 upgrade path until it is removed (decision 9).

## Revisit when
- GCAT changes its orbit-class table (edges or codes), or NASA publishes numeric edges.
- People ask to filter by shape, or highly elliptical objects become a view of their own (e.g. transfer orbits).
- Near-circular orbits beyond the GEO belt (IADC's protected region) are wanted as their own class (not decided).
- Production has served schema 3 data for 14 days: remove `upgrade_pre_d067` and its test.
- Codes confuse people in testing (then: option b or c above).
- A sixth class is added, or GCAT renames a code: the lookup and the enum change together.

## Related
D-033 (filter spec schema from dbt: the orbit enum now flows into it), D-047 (constellation vs system), D-049
(defaults: every orbit class), D-051 (orbit hover cards), D-062 (satellite page uses the cards' wording), D-063 (CSV
download). Review artifact with the before/after mock-ups and decision log: https://claude.ai/artifact/HGUs9steiQa5TK5fdLx8YK

## Follow-ups
- 2026-12-05: decision 9's transitional read removed (`upgrade_pre_d067`, its start-up re-encoding and its tests) in
  PR #118, to merge on or after 14 Dec 2026 (14 days after the first schema 3 publish, the 30 Nov 14:06 UTC run).
  `OLD_ORBIT_CODES` and the `?orbit=HEO` link handling stay (decision 8).

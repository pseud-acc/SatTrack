# D-084 Object size from GCAT, and a brightness estimated from it, in the objects file

**Status:** Accepted for the data (owner, 7 Dec 2026: "GCAT size estimate - can put McCants data pull on the
backlog"), with the owner's follow-up decisions of the same day (Decision 5 to 8) · **Date:** 2026-12-07
· **PRs:** this PR (`feature/object-size-brightness`)
**Component:** `int__jsr__satellite_catalogue` → `int__xsrc__satellite_gcat_matched` → `fct__satellite_master` →
`analyses/app_export/app__objects.sql`, the objects dataset (`app/contracts/objects.schema.json`, schema 5), the List
View download (`app/core/list_download.py`) · **Tier:** light (fields added to a versioned file; the estimate can be
replaced by a better source without touching the app's code)
**Builds on:** D-009 to D-011 (the objects dataset), D-073 (the last field added to it), D-081 (the Passes page).

## Context
The Passes page (roadmap 7.1, D-081) predicts passes in the browser from `objects`. To rank passes by how bright the
object will look, and to keep faint objects out of its "Worth looking up" suggestions, it needs a brightness for each
object. CelesTrak's space-stations group, which the page starts from, holds three cubesats (DUPLEX, KNACKSAT-2,
GXIBA-1) that no one will see with the naked eye. `objects` had no size or brightness field; `fct__satellite_master`
had `mass_kg`, `dry_mass_kg` and `span_m` but not GCAT's `Length`, `Diameter` or `Shape`, which staging and
`int__jsr__satellite_catalogue` already read.

Visual satellite observers describe brightness by the **standard magnitude**: "the brightness of a half-illuminated
satellite at 1000 km distance" (Mallama 2021, arXiv:2101.00374), i.e. at 1,000 km range and 90° phase angle. Observed
standard magnitudes exist for a few thousand objects (Mike McCants' lists, used by trackers), but taking them would
need a new data source.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| A. Observed standard magnitudes (McCants' qs.mag / vsnames lists) | Measured by observers; the convention the hobby uses | A new source: licence and the "original publishers" rule to settle, a hand-curated list, covers only objects someone observed | **Backlog** (owner); could override the estimate per object later through the same field's consumers |
| **B. Estimate from GCAT's size (chosen)** | GCAT is already a source (CC BY); deterministic, no new download, no hand list; every payload and rocket body GCAT sizes gets a value | A model, not a measurement: about ±1–2 magnitudes; ignores solar panels, surfaces and attitude; a station's tracked number is one module | Passes ranking (7.1); the satellite page could show size later (5.1) |
| C. Space-Track RCS size (SMALL/MEDIUM/LARGE) | Already in the warehouse | A radar measure in three bins, not an optical one | Too coarse to rank passes |
| D. No brightness: rank passes by elevation only | Nothing to build | Keeps the three cubesats in the suggestions, which the owner wants gone | – |

## Decision
1. **Size fields.** `fct__satellite_master` gains GCAT satcat `Length` (`length_m`), `Diameter` (`diameter_m`) and
   `Shape` (`shape`) beside `span_m`, through `int__xsrc__satellite_gcat_matched`; `objects` gains `length_m`,
   `diameter_m`, `span_m`, `shape` and `estimated_standard_magnitude` (schema 5). The warehouse keeps GCAT's values as
   published (GCAT gives 0 for most debris); the app export shows a 0 as unknown (null, Decision 8); null also when
   GCAT does not list the object. `mass_kg` stays in `object_detail` only (the
   brightness doesn't use it).
2. **Estimated standard magnitude** (`int__jsr__satellite_catalogue`, rounded to 0.1). The object is treated as a
   diffuse (Lambertian) sphere with the cross-section of its main body, the published size-from-brightness model of
   NASA's Orbital Debris Program Office, run the other way:

   m = M☉ − 2.5·log10(ρ·A·F(φ)) + 5·log10(R)

   - sphere model: Williams & McCue (1966), written as eqs. 4–6 of Romero-Colmenares et al. 2026, arXiv:2603.21859;
   - phase function F(φ) = 2/(3π²)·(sin φ + (π − φ)·cos φ) (Barker et al., as eq. 10 of Hostetler & Cowardin 2019,
     "Experimentally-Derived Phase Function Approximations in Support of the Orbital Debris Program Office", First Int.
     Orbital Debris Conf., NASA NTRS 20190033905), so F(90°) = 2/(3π²);
   - M☉ = −26.74, the Sun's V magnitude (Hostetler & Cowardin, eq. 7);
   - ρ = 0.175: "A geometric albedo of 0.175 is assumed for all objects, a value found to minimize the fractional error
     in resulting size estimations" (Hostetler & Cowardin, §2.1);
   - R = 1,000 km = 10⁶ m and φ = 90° (the standard magnitude);
   - A = GCAT `Length` × `Diameter` (m²): GCAT defines them as the longest and second longest dimensions of the main
     body, so A is the main body seen side-on. Appendages (`Span`) are left out: see Evidence (Starlink).

   This gives **m_std = 8.08 − 2.5·log10(Length × Diameter)**, null when either is 0 or missing. Never guessed.
3. **For the app: apparent magnitude during a pass**, from the same model (the ratio F(β)/F(90°)):

   **m = m_std + 5·log10(range_km / 1000) − 2.5·log10(sin β + (π − β)·cos β)**

   with range_km the observer–object distance in km and β the phase angle in radians (the angle at the object between
   the directions to the Sun and to the observer; 0 = fully lit, toward π the object is a thin crescent). The last
   term is −1.24 at β = 0, 0 at 90°, +3.3 at 150°; clamp β below about 175° (the term tends to infinity). The object is
   visible only when it is sunlit (outside Earth's shadow) and the observer's sky is dark; atmospheric extinction is
   not included. The observers' own convention (Mallama 2021, eq. 1) uses the illuminated fraction instead:
   m = m_std + 5·log10(range_km/1000) − 2.5·log10((1 + cos β)/2) − 0.753; it agrees at 90° and differs by under 0.5
   magnitudes from 0° to 120° (1.2 at 150°). Use the diffuse-sphere form, which is the model the estimate comes from.
4. **The threshold for "Worth looking up" is the owner's** (a choice of what users see). Proposal under Evidence;
   decided in 5.

Owner's decisions on the proposal (7 Dec 2026):

5. **Threshold 4.0.** A pass goes in "Worth looking up" when its peak apparent magnitude is 4.0 or brighter (owner:
   threshold 4.0). Built on the app side (the Passes page).
6. **Stations first.** Objects in the space-station group are always ranked first (owner: stations always ranked
   first). App side.
7. **Rank only.** The estimate ranks and filters passes; it is not shown to users for now (owner: "Rank only, for
   now"). It stays in `objects` for the Passes page, but the List View download leaves it out; `length_m`,
   `diameter_m` and `shape` are in the download.
8. **GCAT's 0 m is shown as unknown** (owner: "Show as unknown"). The app export turns a 0 `length_m`, `diameter_m`
   or `span_m` into null, in `objects` and in `object_detail` (`span_m`), so the app, its object details and the
   download show a blank. The warehouse (staging, intermediate, `fct__satellite_master`) keeps GCAT's value as
   published. The objects contract now requires a size to be above 0 or null.

## Evidence
(28 Nov 2026 warehouse copy, `run_2026-11-27T203808Z`, rebuilt locally with this change; trial dataset
`%LOCALAPPDATA%/sattrack-data/app-full-size-trial`.)

Coverage (32,631 objects in `objects`):

| Object type | Objects | GCAT row | Length and Diameter > 0 (an estimate) |
|---|---|---|---|
| Payload | 19,776 | 19,776 | 19,755 (99.9%); all 16,619 active payloads |
| Debris | 10,125 | 10,125 | 320 (3%): GCAT gives 0 for the rest |
| Rocket body | 2,221 | 2,221 | 2,217 |
| Unknown | 509 | 0 | 0 (Space-Track analyst objects GCAT doesn't list) |

Sanity checks:

| Object | GCAT L × D (m) | Estimate | Compared with |
|---|---|---|---|
| ISS (25544, Zarya) | 12.6 × 4.2 | 3.8 | A standard magnitude of −1.3 to −1.8 is commonly quoted (no primary source found); Sky & Telescope ("Watch the International Space Station"): it reaches −3.9. The estimate covers the Zarya module only (see Consequences) |
| Tiangong (48274, Tianhe; Wentian, Mengtian tracked separately) | 16.6 × 4.2 | 3.5 (3.4 each for Wentian, Mengtian) | Same limitation as the ISS |
| DUPLEX (66906) | 0.3 × 0.2 | 11.1 | A cubesat: far below naked-eye brightness, as expected |
| KNACKSAT-2 (67683) | 0.3 × 0.1 | 11.9 | As DUPLEX |
| GXIBA-1 (67685) | 0.1 × 0.1 | 13.1 | As DUPLEX |
| Starlink (e.g. 56823; 11,186 objects, median) | 0.3 × 4.1 | 7.9 (7.1–8.7) | Mallama 2021: VisorSat Starlinks average 7.22 at 1,000 km (5.92 at 550 km); original design 1.29 brighter |
| OneWeb (e.g. 44057) | 1.3 × 1.0 | 7.8 | Mallama 2020, arXiv:2012.05100: mean 7.18 at 1,000 km |
| SL-16 rocket body (e.g. 22566) | 11.1 × 3.9 | 4.0 | Bright rocket stage, known to observers; no published standard magnitude found to compare |
| Hubble (20580) | 13.1 × 4.3 | 3.7 | No published standard magnitude found to compare |

So the estimate is about 0.6 magnitudes too faint for the two constellations with published averages, roughly right in
ranking, and badly wrong only for stations (one module of a larger complex). Using `Span` instead of `Diameter` was
tried and rejected: it makes a Starlink 2.9, five magnitudes brighter than observed, because its 29 m span is a solar
array that mostly faces away from observers.

Threshold proposal (accepted by the owner, Decision 5; built on the app side): suggest a pass in "Worth looking up" when its **peak apparent
magnitude, from the formula above, is 4.0 or brighter**. Best case per object (overhead at perigee, phase angle 60°)
over the 18,964 LEO objects with an estimate:

| Peak brighter than | Objects that can qualify | Active payloads | Starlinks | Space-station group |
|---|---|---|---|---|
| 3.0 | 258 (192 rocket bodies) | 39 | 0 | all 15 large modules and visiting craft; no cubesat |
| **4.0** | **623** (324 rocket bodies) | **192** | **9** | same |
| 4.5 | 1,028 | 356 | 64 | same |
| 5.0 | 2,440 | 1,257 | 821 | same |
| 6.0 | 11,040 | 9,485 | 8,523 | same |

At 4.0 the three cubesats are out (DUPLEX at its very best is about 8), every station module and visiting craft stays
in, and Starlink, which observers report at about 5.9 overhead, mostly drops out. 4.5 or 5.0 would let in more
Starlinks; 3.0 keeps mainly rocket bodies and stations.

Tests: `pipeline/ingestion/tests/test_export_app_csvs.py` (`test_objects_carry_gcat_size_and_estimated_brightness`, a
negative size fails the contract, schema 5); `tests/app/test_data_files.py` (the sample carries the fields and its
estimates match the formula worked out independently with `math`); `tests/app/test_list_download.py` (columns are the
contracts' field names); dbt `accepted_range` on the mart column; contracts. Run on 7 Dec 2026: pipeline ingestion
tests 225 passed, bouncer tests 126 passed, state tests 33 passed, `dbt parse` and dbt-bouncer (3,512 checks) clean,
docs registry check clean, `tests/app` 642 passed, 1 skipped; the changed models built and their 38 dbt tests passed
on the warehouse copy (the only errors were Elementary's and the re-entry models', absent from that copy).

## Consequences
- The objects file grows by five fields per record: 1.77 MB Brotli for the 28 Nov data, about 28 kB (1.6%) more than
  the same run's file without them (the D-073 operator trial).
- The estimate is a rough guide. Ranking by it is fair between similar objects; between a bright-panelled satellite
  and a bare cylinder it can be wrong by a magnitude or two. For now it only ranks (Decision 7); if it is ever shown,
  say "estimated" and credit GCAT for the size.
- **Space stations are underestimated.** GCAT lists a station's modules separately and the tracked number is the core
  module (ISS: Zarya, 12.6 × 4.2 m; Tiangong: Tianhe), so the estimate leaves out the rest of the station and is about
  five magnitudes too faint for the ISS (3.8 against the −1.3 to −1.8 commonly given). It still clears any threshold that drops the cubesats. Summing docked
  modules from GCAT's `Dest`/`Status` was checked and rejected: GCAT's satcat keeps `DK` with the station as the
  status of visiting craft long departed, so the sum would count every Soyuz since 2000.
- The List View download gains `length_m`, `diameter_m` and `shape` (not the estimate, Decision 7); `span_m` stays
  in `object_detail`'s place, given once. Sizes GCAT gives as 0 are blank there and in the object details.
- `object_detail`'s `span_m` now has null where it had 0, without a schema change (its type already allowed null);
  the Passes page and the object details treat both the same, as unknown.
- The FAQ ("Seeing satellites pass") explains how "Worth looking up" chooses satellites (the stations, always first,
  plus those estimated bright enough from their GCAT size; the number isn't shown; GCAT and Hostetler & Cowardin
  cited) and what "All satellites" shows.
- Deploy order (tested: `tests/app/test_data_reload.py::test_schema_4_objects_load_with_a_warning_then_schema_5_swaps_in`,
  and the Passes e2e journeys on a schema 4 file through `without_brightness`): the app's contract expects schema 5. Until the first pipeline run after merge the app is served a
  schema 4 file: it starts with a contract warning (as for D-073) and the new fields are absent; the Passes page must
  treat a missing estimate as unknown.

## Revisit when
- The owner wants the magnitude shown to users (then add it to the download and the object details, labelled
  "estimated", Decision 7).
- The McCants pull (backlog) is taken up: observed magnitudes should win over the estimate where they exist.
- Observers or users report a pass ranking that is clearly wrong (e.g. Starlink suggested, or a bright rocket body
  missed).
- GCAT changes how it fills `Length`/`Diameter` (e.g. starts sizing debris), or adds whole-station dimensions.
- NASA ODPO publishes a new default albedo or phase function (the OMC work in Hostetler & Cowardin is meant to replace
  the Lambertian assumption).

## Related
D-009 to D-011, D-043 (space stations), D-073, D-081, D-082; roadmap 7.1.

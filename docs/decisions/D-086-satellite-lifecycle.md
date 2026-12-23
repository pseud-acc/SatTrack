# D-086 A satellite lifecycle mart: every catalogued object from launch to its end, from GCAT alone

**Status:** Accepted, 2026-12-20 (owner: "Accept all", with the nine build choices listed under "As built"); the
owner decided the open points on 11 Dec 2026 (see "Owner's decisions") · **Date:** 2026-12-10, decisions 2026-12-11,
built 2026-12-13, accepted 2026-12-20 · **PRs:** #149 (record), #172 (the mart; see "As built (13 Dec 2026)")
**Component:** pipeline: a new mart `fct__satellite_lifecycle` (`pipeline/transform/models/marts/satellite/`), reading
`int__jsr__satellite_current`, `int__jsr__satellite_catalogue`, `int__jsr__satellite_status`,
`int__jsr__satellite_reentry`, `int__jsr__org_satellite_org_lists` and `int__xsrc__geo_state_country`; possibly a new
app dataset (point 4); a planned Explore tab on fleet growth · **Tier:** full (a long-lived data contract that later
views, a dataset and roadmap 7.3 would build on)
**Builds on:** D-064 (GCAT's Current Catalog as the source of an object's fate; records keyed by `jcat`; amends
D-010), D-002 and D-060 (first row of a repeated JCAT), D-047 and D-026 (CelesTrak is the golden source for
constellations and systems), D-061 (the operator group), D-075 (GCAT's programme and status wording in the re-entry
datasets), D-084 (GCAT's 0 shown as unknown).

## Context
The owner (10 Dec 2026) asked for "a new master dataset of all satellites ever in orbit with launch, inactivity and
decay date". It would back a planned Explore tab on fleet growth: how many objects, and how much mass, go into and
leave orbit each month, by constellation, system, country and operator. It would also give "mass re-entered per
year", and later a base for element history (roadmap 7.3).

No mart holds that today:

- **`fct__satellite_master`** has one row per object in Space-Track's current GP feed (through
  `int__xsrc__satellite_gcat_matched`). Objects that have come down are not in the feed, so they are not in the
  master. Its launch date is Space-Track's where there is one, and its owner country is Space-Track's country code
  with two GCAT rules.
- **`fct__satellite_reentry`** has one row per GCAT object that came down to Earth (D-064). Objects in orbit, and
  objects that ended another way, are not in it.
- **`int__jsr__satellite_current`** (GCAT's Current Catalog) has every catalogued object with its launch and descent
  dates. GCAT: `DDate` is "the time when the object reentered the atmosphere or landed. If blank, the object is still
  in orbit" (https://planet4589.org/space/gcat/web/cat/curcols.html). `int__jsr__satellite_launch_cohort` already
  counts from it, filtered to the standard catalogue (`jcat like 'S%'`).
- **`int__jsr__satellite_status`** has `end_operation_date` and `end_transmission_date`, each with a precision, for
  payloads (GCAT psatcat `TOp`, `TDate`).
- **`mass_kg`** reaches the app in `object_detail`. In the warehouse it is GCAT satcat `Mass`: "Mass of this GCAT
  object in kg, at launch (meaning, at initial orbital insertion), not including mass of attached objects"
  (https://planet4589.org/space/gcat/web/cat/cols.html), read in `int__jsr__satellite_catalogue` with
  `flag_mass_estimated` from `MassFlag` ("If the MassFlag is '?' then the value is an estimate, hopefully good to about
  20 percent"), then carried through `int__xsrc__satellite_gcat_matched` to `fct__satellite_master`. So it is GCAT's,
  and available for every object GCAT's satcat lists, not only those in the GP feed.

### Why not join `fct__satellite_master` and `fct__satellite_reentry`
The obvious shortcut is to join the two marts. On the 27 Nov 2026 GCAT files (Evidence) it fails three ways:

1. **It drops objects.** Of 71,886 objects in GCAT's standard catalogue, the master holds 32,122 and the re-entry
   fact 35,871. **3,928 are in neither**: 3,768 that GCAT says are still in orbit but that the GP feed doesn't carry
   (debris and payloads GCAT lists as "Lost" or in Earth orbit without public elements, objects in solar or Mars
   orbit), and 160 that ended another way (impacted the Moon or Venus, landed on Mars, exploded). A fleet count that
   loses 5% of objects, unevenly by type and decade, is wrong in a way nobody would notice.
2. **It mixes two keys.** The master is keyed by the NORAD number (`satcat_id`); 509 of its rows have no GCAT record.
   The re-entry fact is keyed by `jcat`; 639 standard-catalogue objects have no NORAD number in GCAT, and D-064 found
   objects that came down before Space-Track numbered them. A join on either key loses rows on the other side.
3. **It gives two sources for some dates and fields.** The master's launch date is Space-Track's for all 32,122
   linked objects and differs from GCAT's for 207 of them; the re-entry fact's is GCAT's. 35 objects are in both (still
   in the GP feed, though GCAT has them down). The master's owner country is Space-Track's: it differs from the country
   of GCAT's `State` for 676 objects (e.g. "Globalstar" or "Intelsat" against "United States"). A monthly series built
   across the two would switch definitions at the moment an object comes down.

## Options
The main choice: where the per-object lifecycle lives.

| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A. A new mart `fct__satellite_lifecycle`, one row per standard-catalogue object, from GCAT alone (proposed)** | One source, one key, one definition of every date across all time; every object counted once whatever its end; GCAT already ingested, CC BY; no new download | A third satellite mart beside the master and the re-entry fact; GCAT's grouping (programme) is not CelesTrak's (point 1); the master and this mart can show different countries or launch dates for the same object | Fleet growth tab (counts, mass, by group, country, operator); mass re-entered per year; satellite pages for objects no longer tracked; a GCAT-side base for 7.3 |
| B. Join `fct__satellite_master` and `fct__satellite_reentry` (in an analysis or in the browser) | No new model | Drops 3,928 objects, two keys, two sources for dates and country (above) | Wrong counts on the fleet growth tab |
| C. Widen `fct__satellite_reentry` to every object | One mart fewer | Changes a published mart's grain and meaning (D-064's contract and three datasets read it); "reentry" would name rows that never came down | Breaks D-075's views' assumptions |
| D. Widen `fct__satellite_master` to every object ever catalogued | One satellite table | The master's grain is the tracker's (the objects dataset, D-009 to D-011): 40,000 more rows the tracker would have to filter out on every load; Space-Track-first composite rules don't apply to objects not in the feed | Slows and complicates the tracker for a tab that doesn't need it |
| E. Only a pre-aggregated monthly mart, no per-object table | Smallest output | Every new cut (a new group, a new chart) needs a pipeline change; nothing for per-object pages or 7.3 | Point 4 keeps this open as an app dataset built on top of A |

## Decision
Option A, as below (accepted 20 Dec 2026). The points once open under "For the owner" were decided on 11 Dec 2026; see "Owner's decisions".

**Grain and key.** One row per object of GCAT's standard catalogue (`jcat like 'S%'`, GCAT's S catalogue, "in
one-to-one correspondence with the US SATCAT catalog numbers"), from `int__jsr__satellite_current` (so a repeated JCAT
keeps its first row, D-060). Key `jcat`; `satcat_id` as a field (null for the 639 GCAT has not numbered). Objects with
no launch date (72) stay in, with a null date. GCAT's spurious entries (type `Z`, 5 objects) stay in with their type,
so counts can leave them out by rule rather than by a missing row. Built from GCAT alone: no Space-Track or CelesTrak
field.

**Columns** (names are the existing GCAT-derived columns', so the same field means the same thing in every mart):

| Group | Columns | From |
|---|---|---|
| Identity | `jcat`, `satcat_id`, `cospar_id`, `gcat_name`, `sat_type`, `sat_type_class` | `int__jsr__satellite_current` |
| Launch | `gcat_launch_date`, `gcat_launch_date_start`, `gcat_launch_date_end`, `gcat_launch_date_precision` | `int__jsr__satellite_current` (GCAT `LDate`) |
| End of operation (payloads) | `flag_still_operating`, `end_operation_date` (+ `_start`, `_end`, `_precision`), `flag_still_transmitting`, `end_transmission_date` (+ `_start`, `_end`, `_precision`), `operational_status` | `int__jsr__satellite_status` (GCAT psatcat `TOp`, `TDate`; the status rule of 25 Oct 2026) |
| Descent and how it ended | `flag_gcat_in_orbit`, `descent_date` (+ `_start`, `_end`, `_precision`), `orbit_end_kind` (`in_orbit`, `came_down_to_earth`, `other_end`; `lost` added by decision 11), `flag_earth_orbit` (decision 9), `reentry_status_code` (when it came down to Earth), `current_status` (GCAT's wording, e.g. "Impacted Luna") | `int__jsr__satellite_current` (GCAT `DDate`, `ExpandedStatus`); `int__jsr__satellite_reentry` |
| Owner and operator | `owner_code`, `operator_name`, `operator_group_name`, `owner_state_code`, `owner_country` (point 5) | `int__jsr__satellite_catalogue`, `int__jsr__org_satellite_org_lists` (D-061), `int__xsrc__geo_state_country` |
| Mass | `mass_kg`, `flag_mass_estimated` (point 7) | `int__jsr__satellite_catalogue` (GCAT satcat `Mass`, `MassFlag`) |
| Programme | `satellite_program`, `satellite_program_family`, `mission_details_source` (`own`, `inherited_parent`, `none`) | `int__jsr__satellite_status` (GCAT psatcat `Program`; a stage or debris takes its parent payload's) |
| Partial dates | one band column per date for monthly counts (point 2) | derived from the precision |
| Orbit (added 11 Dec 2026) | `orbit_regime` (GCAT's orbit category: LLEO, LEO, MEO, GEO, HEO, GTO, EEO, VHEO, DSO, CLO, SO, TA) | `int__jsr__satellite_catalogue` (the part of GCAT satcat `OpOrbit` before the `/`) |

`orbit_end_kind` is derived by one rule: `came_down_to_earth` when the object is in `int__jsr__satellite_reentry`,
else `in_orbit` when GCAT's `DDate` is blank, else `other_end`. Its definition will say that "in orbit" is GCAT's rule
and so includes objects GCAT lists as lost and objects orbiting the Sun or Mars.

**How it keeps the project's rules.**
- *Unattended and deterministic.* Every column comes from GCAT's files by fixed rules already in the intermediate
  models. No hand list, review or lookup. An unknown value is null with its own band or state (points 2, 3, 7); a new
  GCAT code passes through as GCAT writes it. The mart is in the GCAT unit, so a failing build keeps the last good
  data and never holds the tracker's positions (as D-064's datasets).
- *Robust data contracts.* Real GCAT-derived field names, the same as in the master and the re-entry fact; each record
  carries its own dates, precisions, owner and programme (no lookup table to join); `jcat` is the key, as D-064 set for
  GCAT-only records. A dbt contract, `access: public`, uniqueness and not-null tests on `jcat`, accepted values on
  `orbit_end_kind` and the band columns.
- *dbt style.* `cte_<ref'd model>` per `ref()` with explicit columns, named transform CTEs (`cte_orbit_end_kind`,
  `cte_date_bands`), `cte_final` with `{{ helper__audit_fields() }}`, `select * from cte_final`; every column cast in
  the mart, written out, no generated column lists; dbt-bouncer must pass.
- *Sourced definitions.* Almost every column already has a doc block quoting GCAT (`col__gcat_launch_date`,
  `col__end_operation_date`, `col__end_transmission_date`, `col__descent_date`, `col__mass_kg`, `col__mass_flag`,
  `col__satellite_program`, `col__owner_state_code`, `col__sat_type`, ...). New ones (`orbit_end_kind`, the bands) are
  SatTrack-derived and will say so, name the GCAT fields they read, about 30 words with a real example (e.g. Starlink
  1465, NORAD 45731, came down to Earth; Luna 2, impacted the Moon).
- *Credit.* Any dataset from it carries GCAT's citation alone ("GCAT (J. McDowell, planet4589.org), CC BY 4.0") and no
  Space-Track caution, as D-064 set for GCAT-only datasets.

## Open points (for the owner)
Each is laid out with its trade-offs; "Recommended" is the lead engineer's view, not a decision.

### 1. Grouping for objects that have come down
**Decided 11 Dec 2026:** GCAT family for membership, CelesTrak's name by rule (Owner's decisions, 1).

CelesTrak's constellation and system groups list only objects in orbit now. CelesTrak is the golden source for
constellations and systems (D-026, D-047), and D-047 already completes system membership from GCAT for retired
members. On the 27 Nov data, CelesTrak's constellations map almost one to one onto GCAT's programme family for objects
in the GP feed: Starlink 11,186 → Starlink; OneWeb 651 → OneWeb; Kuiper 427 → Kuiper; Qianfan 274 → Qianfan (1 EUHT);
but the names differ (PlanetScope → Flock, Hulianwang Digui → HWD), Iridium NEXT shares the family Iridium with the
first Iridiums, and Sentinel-1, -2 and -3 share the family Sentinel.

| Option | For | Against | Fit |
|---|---|---|---|
| **(a) GCAT programme and family for the whole history, documented as programme, not constellation (Recommended)** | One definition for every month from 1957 to now; deterministic; covers payloads that came down (8,461 of 8,462) and, through the parent chain, about 60% of debris; already defined (`col__satellite_program_family`: "a naming group, not an official constellation") | Not the tracker's constellations: different names, coarser in places (Sentinel, Iridium); rocket stages have almost none (41 of 6,348); 1,693 families, so charts need a top-N | Fleet growth "by programme"; labels must not say "constellation" |
| (b) Operator only | Complete (every payload and stage has one); D-061's grouping already tidies renames | No Starlink-against-OneWeb split beyond the operator; military series run together (e.g. all VVKO VKS) | Fleet growth by operator only |
| (c) CelesTrak for objects in orbit, GCAT programme for the rest | Tracker names for today's fleet | Two definitions in one series: a Starlink counts under "Starlink" (CelesTrak) while in orbit and under "Starlink" (GCAT family) after; for PlanetScope/Flock the series breaks at the moment of descent; harder to explain and test | Fits the tracker's "Colour by" names; misleading over time |

### 2. Partial dates in monthly counts
**Decided 11 Dec 2026:** a separate "month not known" band (Owner's decisions, 2).

GCAT writes vague dates (`1967 Jun?`, `1970?`). Launch dates are nearly all to the day; descent dates mostly; end of
operation often only to the year (Evidence).

| Option | For | Against | Fit |
|---|---|---|---|
| **A separate "known only to the year / month" band (Recommended)** | Honest: no month gets objects it may not own; the band's size is visible on the chart; deterministic from the precision | One more series or note on the chart; monthly totals don't add up to the year's without the band | Fleet growth's monthly chart, with a "date known to the year only" bar per year |
| The first month the date allows | Simple; totals add up | Piles 1,659 end-of-operation dates into Januaries (and decade dates into January of the decade's first year): false spikes | Misleading for "became inactive" |
| Spread across the possible months | Totals add up; no spikes | Fractional objects in a count; a made-up distribution GCAT doesn't give; harder to explain to a casual visitor | Analysts might accept it; children wouldn't |

### 3. Inactive payloads with no end date
**Closed 11 Dec 2026:** the case does not arise; the precision case follows decision 2 (Owner's decisions, 3).

**On the 27 Nov data this case does not arise**: every payload GCAT records as no longer operating has an
end-of-operation date (0 without). The real gap is precision: of the 3,418 payloads in orbit that are no longer
operating, 1,083 have only an uncertain year (`year?`). Two smaller oddities: 106 payloads in orbit have an
end-of-operation date but are Active through GCAT's Current Catalog (`Active = 'A'`), and 57 are zombies (`Z`).

| Option | For | Against | Fit |
|---|---|---|---|
| **An "inactive, date unknown" state (Recommended)** | Costs nothing today (0 rows); keeps a future GCAT gap visible instead of silently missing; deterministic | A state the app must label though it is empty now | Robust if GCAT's coverage changes |
| Treat the descent date as the end | Fills gaps for objects that came down | Claims an object worked until it fell, which GCAT doesn't say; does nothing for objects still in orbit | Distorts "working lifetime" |
| Leave them out | Simplest | A silent undercount if the case ever appears | — |

### 4. What the app receives
**Decided 11 Dec 2026:** the per-object file, subject to a parse test on a phone (Owner's decisions, 4).

| Option | For | Against | Fit |
|---|---|---|---|
| **The per-object table as a new app dataset, aggregated in the browser (Recommended, subject to the measurement)** | Any cut (by month, group, country, operator, type) without a pipeline change; the same file serves per-object pages and a CSV download | Size: see Evidence; parsing about 72,000 records on a phone | Fleet growth tab, mass re-entered per year, later per-object pages |
| A pre-aggregated monthly dataset | Small, fast on any device | The cut is fixed in the pipeline; a new chart needs a pipeline PR and a schema change; group × country × operator × month explodes the row count | Fleet growth only, as first designed |
| Both | Fast first paint from the aggregate; detail on demand | Two contracts to keep in step; twice the tests | Worth it only if the per-object file is too big for phones |

## Evidence
Measured on 10 Dec 2026, read only, on local warehouse copies; nothing fetched and the pipeline not run.

- **Source files.** `%LOCALAPPDATA%/sattrack-data/size-trial-build/sattrack_build.duckdb` (the 28 Nov 2026 warehouse
  copy, run `run_2026-11-27T203808Z`, rebuilt with the D-084 models on 7 Dec; GCAT Current Catalog updated 27 Nov
  2026 02:13 UTC) for every intermediate model and `fct__satellite_master`; `fct__satellite_reentry` from
  `%LOCALAPPDATA%/sattrack-data/reentry-spike/export/wh.duckdb` (built from the same GCAT files). Query scripts kept
  outside the repo.
- **Rows.** GCAT Current Catalog 83,924 objects; standard catalogue 71,886 (71,247 with a NORAD number); in GCAT's
  satcat 71,494 (the other 392 have no satcat row, so no mass, owner or state).

| Type | In orbit | Came down to Earth | Other end | Total |
|---|---|---|---|---|
| Payload (P) | 20,581 | 8,462 | 120 | 29,163 |
| Rocket stage (R) | 2,190 | 4,144 | 14 | 6,348 |
| Component (C) | 1,371 | 6,557 | 6 | 7,934 |
| Debris (D) | 11,711 | 16,703 | 22 | 28,436 |
| Spurious (Z) | 0 | 5 | 0 | 5 |

  "Other end" by GCAT wording: Impacted Luna 56, Lost 26, Impacted Venus 15, Exploded 14, On Luna inactive 9, Landed
  on Venus 9, Landed on Luna 7, others under 7.
- **Join of master and re-entry fact** (standard catalogue): in the master 32,122; in the re-entry fact 35,871; in
  both 35; in neither 3,928 (3,768 in orbit by GCAT's rule, 160 other end). Largest groups in neither: debris "In
  Earth orbit" 1,477, debris "Lost" 1,090, payloads "In Earth orbit" 670, components "In Earth orbit" 127, rocket
  stages "In solar orbit" 100, payloads "In solar orbit" 90, payloads "Impacted Luna" 47. The master's launch date is
  Space-Track's for all 32,122 linked objects; it differs from GCAT's for 207.
- **Launch date precision:** day 71,791, `day?` 5, `year?` 18, none 72.
- **Descent date precision** (objects with a `DDate`, 36,027): day 30,178, `minute?` 2,588, minute 2,439, second 371,
  `day?` 267, `month?` 76, `year?` 68, `decade?` 17, month 12, `second?` 9, `quarter?` 2. Coarser than a month: 87.
- **End of operation** (payloads, 11,992 dated): day 7,537, `month?` 1,841, `year?` 1,554, month 526, `day?` 429,
  year 70, `quarter?` 29, quarter 3, `decade?` 3. Coarser than a month: 1,659 (14%). Payloads still operating:
  17,163 in orbit, 6 that came down (TOp `*` kept after descent). Not operating and no date: 0.
- **End of transmission** (payloads, 11,842 dated): day 4,550, `month?` 1,853, `day?` 1,816, `year?` 1,529, `minute?`
  950, minute 560, month 441, year 59, second 45, `quarter?` 29, others under 5.
- **Mass** (`mass_kg` above 0; GCAT writes 0 when it doesn't know):

| Type | Objects | Mass above 0 | 0 | No satcat row | Estimated (`?`) | Total (t) |
|---|---|---|---|---|---|---|
| Payload | 29,163 | 29,153 | 9 | 1 | 4,729 | 36,577 |
| Rocket stage | 6,348 | 6,348 | 0 | 0 | 1,792 | 23,685 |
| Component | 7,934 | 3,775 | 4,157 | 2 | 1,619 | 2,583 |
| Debris | 28,436 | 56 | 27,991 | 389 | 32 | 35 |

  So mass "into" and "out of" orbit is complete for payloads and rocket stages, half known for components and
  essentially unknown for debris (point 7).
- **Operator and owner coverage** (an owner organisation and operator group; a `State` code):

| Type | In orbit | Came down to Earth | Other end |
|---|---|---|---|
| Payload | 20,581 of 20,581 | 8,461 of 8,462 | 120 of 120 |
| Rocket stage | 2,190 of 2,190 | 4,144 of 4,144 | 14 of 14 |
| Component | 1,370 of 1,371 | 6,556 of 6,557 | 6 of 6 |
| Debris | 11,348 of 11,711 | 16,684 of 16,703 | 15 of 22 |

  Coverage for objects that have come down is as good as for those in orbit; the gaps are the 392 objects with no
  satcat row, almost all recent debris in orbit. Top `State` codes: US 29,845, SU 16,141, CN 9,631, RU 9,228, F 1,498.
  GCAT's owner at launch (satcat `Owner`) and its current owner (currentcat `Owner`: "the organization which currently
  owns the object if it is still in space, otherwise the organization which owned the object at the time of
  reentry", curcols.html) differ in code for 5,916 payloads, mostly renames of one organisation (GUKOSR → VVKOV,
  ONEWEBN → ONEWEBE); 446 payloads changed organisation (a different GCAT UCode); the `State` differs for 156 (point 5).
- **Programme coverage** (`satellite_program`, own or inherited): payloads 29,161 of 29,163; debris 16,179 of 28,436;
  components 4,378 of 7,934; rocket stages 47 of 6,348. 1,693 families, 2,346 programmes. Largest payload families:
  Starlink 13,052, Flock 666, OneWeb 656, Strela 571, ESO 570, Zenit 504, Kuiper 434.
- **CelesTrak constellation against GCAT family** (objects in the GP feed): listed under point 1.
- **Family and CelesTrak name, payloads in the GP feed** (measured 11 Dec 2026 for decision 1, same files): Flock:
  PlanetScope 121 of 121; HWD: Hulianwang Digui 248 of 249; Kuiper 427 of 428; OneWeb 651 of 654; Qianfan 274 of 275;
  Starlink 11,186 of 11,188; Iridium: Iridium NEXT 80 of 107 (27 first-generation Iridiums still tracked; 176 Iridium
  payloads in all); Globalstar: Globalstar 36 of 93; Orbcomm: Orbcomm 14 of 61; Sentinel: Sentinel-1 4, Sentinel-2 3,
  Sentinel-3 3, none 3 (13).
- **Orbit category** (`orbit_regime`, standard catalogue joined to GCAT's satcat; in brackets, still in orbit by GCAT's
  rule): LLEO 38,711 (15,235); LEO 24,158 (14,238); HEO 2,274 (1,278); MEO 2,090 (1,497); GEO 1,803 (1,793); GTO
  1,709 (962); EEO 223 (179); CLO 199 (99); VHEO 141 (96); DSO 56 (14); TA 18 (0); SO 9 (1); none 495 (467: the 392
  with no satcat row and 103 with no `OpOrbit`).
- **GCAT's wording for objects "in orbit"** (11 Dec): 98 distinct values. Besides "In Earth orbit": "Lost" 1,185
  (by `orbit_regime`: LEO 522, MEO 237, HEO 227, GTO 142, CLO 24, LLEO 12, GEO 10, VHEO 10), "In solar orbit" 207,
  "In Mars orbit" 16, "In lunar orbit" 15, "In SEL1 orbit" 8, "In SEL2 orbit" 4, and wordings such as "Docked with
  S48274 Tianhe" or "Attached to A11994 OSSIE dispenser" (in Earth orbit, attached to another object).
- **Size of a draft per-object dataset** (point 4). Built in memory from the same models in the app's envelope
  (D-010: `dataset`, `count`, `key` `jcat`, GCAT attribution, `records`), serialised as the export does (compact JSON,
  gzip level 9, Brotli quality 11, window 24), 21 fields per record (`jcat`, `satcat_id`, `gcat_name`, type, the four
  dates as `YYYY-MM-DD` with their precisions, `orbit_end_kind`, `reentry_status_code`, `operational_status`,
  `operator_group_name`, `owner_country`, `mass_kg`, `flag_mass_estimated`, programme and family):

| Variant | Records | JSON | gzip | Brotli |
|---|---|---|---|---|
| Per-object, with `gcat_name` | 71,886 | 42.0 MB | 1.58 MB | **0.84 MB** |
| Per-object, without `gcat_name` | 71,886 | 40.0 MB | 1.28 MB | 0.70 MB |
| Monthly aggregate (month × type × family × country × operator × event: launch, end of operation, descent) | 37,751 | 7.1 MB | 0.45 MB | 0.27 MB |

  For comparison, the tracker's `objects` file of the same run is 1.77 MB Brotli (D-084). The per-object file is under
  half that to download, but about 42 MB of JSON to parse (the field names repeat in every record): the cost to test on
  a phone is parsing and memory, not transfer. Without the start and end of each vague date (precision only) the
  aggregation in the browser has to apply point 2's rule itself. The monthly aggregate is smaller, but already 37,751
  rows for one fixed set of cuts.
- **Monthly bands** (point 2): launch dates coarser than a month 18 (`year?`), plus 72 with none; descent 87; end of
  operation 1,658 (`year?` 1,555, year 71, quarter 32), about 750 t of payload mass, against 2,368 to the month.
- **Mass re-entered per year** (the owner's second use; GCAT `Mass` of standard-catalogue objects that came down to
  Earth, by year of `DDate`): 2020 244 t, 2021 421 t, 2022 496 t, 2023 442 t, 2024 681 t, 2025 649 t, 2026 (to 27 Nov)
  855 t. All time by type: payloads 21,699 t, rocket stages 11,920 t, components 1,236 t, debris 12 t (37 of 16,703
  with a mass).
- **Country from GCAT's `State`** (through `int__xsrc__geo_state_country`): resolves for 71,078 of 71,886. Not
  resolved: 392 with no satcat row and 416 whose `State` is an international organisation or a territory (I-ESA 177,
  I-INT 72, I-EU 42, I-EUM 25, I-EUT 18, HK 16, I-ARAB 15, I-ESRO 15, ...). Those need a label, not a guessed country
  (point 6).

## Consequences
- A third satellite mart. The master stays the tracker's (Space-Track first); the lifecycle mart is GCAT's. The same
  object can show a different launch date (207 objects, usually a day at the UTC boundary, not checked) or owner
  country (676) in the two. Every page built on the lifecycle mart says its figures are GCAT's.
- Fleet growth by "constellation" would read "programme" if point 1 goes to (a); the tracker keeps CelesTrak's
  constellations. The FAQ needs a line on the difference.
- Mass charts cover payloads and rocket stages unless point 7 decides otherwise, and say so.
- If point 4 adds a dataset: a contract (`app/contracts/satellite_lifecycle.schema.json`), an export step, the
  optional-dataset handling of D-064 (a lifecycle fault never stops the tracker's files), a sample in
  `tests/app_data/`, and the app must cope with its absence.
- `fct__satellite_reentry` and `fct__satellite_launch_cohort` could later be read from this mart; not part of this
  decision.

## Revisit when
- A family's programmes resolve to two CelesTrak names other than Iridium's, or Sentinel's programme gains a
  majority name (decision 10's split rule starts to act elsewhere).
- GCAT adds a wording for objects in orbit that the `flag_earth_orbit` rule does not know (decision 11's test warns).
- A family's CelesTrak display name changes between runs (its in-orbit majority moved).
- The phone parse test of the per-object file fails (decision 4: move to the monthly summary).
- GCAT changes the Current Catalog's columns or `DDate` rule, or starts giving debris a mass.
- CelesTrak publishes historical (decayed) members of its groups: point 1's option (c) would no longer mix sources.
- The per-object dataset passes 3 MB Brotli, or the fleet growth tab takes more than 1 s to first draw on a mid-range
  phone: move to option "both" of point 4.
- Roadmap 7.3 (element history) is scoped: decide whether its per-object history hangs off `jcat` (this mart) or the
  NORAD number (the GP feed).
- An end-of-operation date ever goes missing for a payload GCAT no longer lists as operating (point 3's state stops
  being empty).

## For the owner
1. **Grouping for objects that have come down:** (a) GCAT programme / family for all time (Recommended), (b) operator
   only, (c) CelesTrak in orbit plus GCAT programme after.
2. **Partial dates in monthly counts:** a separate "known only to the year / month" band (Recommended), the first
   possible month, or spread across months.
3. **Inactive payloads with no end date:** an "inactive, date unknown" state (Recommended; empty today), the descent
   date, or leave out.
4. **What the app receives:** the per-object table, aggregated in the browser (Recommended, on the measured size), a
   monthly aggregate, or both.

All nine points were answered on 11 Dec 2026 (point 8 as a default): see "Owner's decisions (11 Dec 2026)".

Further points the measurements raised (not in the original question):

5. **Owner and country at launch or now.** GCAT gives both. Recommended: at launch (satcat `Owner`, `State`), which is
   what the master's `operator_group_name` uses (D-061) and what "going into orbit" means; the current owner as extra
   columns (`current_owner_code`, `current_owner_state_code`) for "leaving orbit by its last owner". Alternative: the
   current owner only (GCAT's view at descent), or both as equal columns.
6. **Country from GCAT's `State`, not Space-Track's code.** The lifecycle mart is GCAT-only, so its country is GCAT's
   `State` through `int__xsrc__geo_state_country`; the tracker's is Space-Track's. They differ for 676 tracked objects.
   GCAT's `State` is an international organisation or a territory for 416 objects (`I-ESA`, `I-INT`, `HK`, ...):
   label those as the organisation, never a guessed country. Recommended: accept the difference and say on the page
   which source it is. Alternative: apply the master's rule to objects in the feed (mixes sources again, the problem
   this record avoids).
7. **Mass of debris and components.** GCAT gives 0 for nearly all debris and half the components. Recommended: mass
   charts count payloads and rocket stages and say so; 0 is shown as unknown (as D-084 does for sizes). Alternative:
   show all types with the unknown share stated.
8. **Scope: the standard catalogue only.** Recommended: GCAT's S catalogue (71,886), as `fct__satellite_launch_cohort`
   and the re-entry headline figures do. Alternative: add GCAT's other catalogues (auxiliary objects, stages that were
   never numbered) behind a flag, as `fct__satellite_reentry` does (83,924 rows in the Current Catalog in all).
9. **"In orbit" is GCAT's rule.** It includes 1,185 objects GCAT lists as "Lost", 207 in solar orbit and about 60
   elsewhere beyond Earth orbit (Mars, the Moon, Sun–Earth L1 and L2, on the surface of Mars or the Moon).
   Recommended: keep GCAT's rule and show GCAT's wording (`current_status`) beside it; fleet growth counts Earth orbit
   only by a rule on that wording. Alternative: a separate `flag_earth_orbit`, which needs a wording rule like D-064's.

## Owner's decisions (11 Dec 2026)
Given by the owner through the question dialog in the main session. The record stays **Proposed** until the owner
accepts it as a whole.

1. **Grouping: GCAT family for membership, CelesTrak's name by rule** (open point 1). The owner: "Preference is (1) -
   I'd like consistent naming wherever possible. How feasible is it to get historic celestrak data?" It is not
   practical: CelesTrak's group lists hold only objects in orbit now, it publishes no past versions, and SatTrack has
   kept copies only since Nov 2026. The owner then chose **"CelesTrak name by rule"**:
   - membership is GCAT's programme family for all of history (option (a));
   - the display name is the CelesTrak constellation name that most of the family's in-orbit members carry today, so
     GCAT's "Flock" shows as "PlanetScope"; a family with nothing left in orbit keeps GCAT's name;
   - the table stores both names (`satellite_program_family` and the display name); no hand-kept list; the mapping is
     tested each run (an accepted-values or change warning, as D-047).
   The variant that also splits families CelesTrak keeps apart (Iridium against Iridium NEXT) was not chosen at
   first; the follow-up decision 10 below splits them after all. Because the display name comes from CelesTrak, the mart is no longer GCAT-only
   for that one column: it reads the tracker's constellation through the GP feed, and any dataset that shows the name
   carries "Constellation groups: CelesTrak (Dr T.S. Kelso)" beside GCAT's citation (D-026, D-047).
2. **Partial dates: a separate "month not known" band** (open point 2). A date known only to the year (or quarter,
   or decade) is counted in its year's "month not known" band, never in a month.
3. **Inactive payloads with no end date: closed** (open point 3). On the 27 Nov data the case does not arise (0
   payloads). Dates known only to the year (1,083 inactive payloads in orbit) follow decision 2.
4. **App dataset: the per-object file** (open point 4), subject to a parse test on a phone (about 42 MB of JSON, 0.84
   MB Brotli). If the test fails, fall back to the monthly summary.
5. **Owner: keep both** (point 5): the owner at launch (satcat `Owner`) and the current owner (currentcat `Owner`).
   Charts group by the **current owner**.
6. **Country from GCAT's `State`** (point 6); international bodies (`I-ESA`, `I-INT`, ...) are labelled as the
   organisation, never a guessed country.
7. **Mass: payloads and rocket stages only** (point 7); mass charts say so.
8. **Scope: the standard catalogue only, as a default** (point 8). Not asked; the build proceeds with GCAT's S
   catalogue. The owner can change it; this is not an owner decision.
9. **"In orbit": add `flag_earth_orbit`** (point 9), from GCAT's status wording. The chart's "in orbit" counts Earth
   orbit only; lost and deep-space objects stay in the table.

**Orbit shells (owner, 11 Dec 2026).** The owner asked for orbit shells in the growth view's design. The mart gains
`orbit_regime`, GCAT's orbit category, which `int__jsr__satellite_catalogue` already reads for every object in
GCAT's satcat, including those that came down. Definition (to go in the doc block): GCAT's orbit codes are "the
abbreviations I use to summarize different orbital categories (notably, in the OpOrbit field of the object catalogs.)"
(https://planet4589.org/space/gcat/web/intro/orbits.html, read 11 Dec 2026); `OpOrbit` is the "Orbit type of the
canonical orbit" (https://planet4589.org/space/gcat/web/cat/cols.html). From the orbits page's table: "LLEO is Lower
LEO, below 600 km" (height 80 to 600 km) and LEO is upper LEO (600 to 2,000 km); MEO "Medium Earth Orbit", period
2:07 to 23:00, eccentricity 0.00 to 0.50; HEO "Highly Elliptical orbit", 4:03 to 23:00, 0.50 to 0.92; GTO
"Geotransfer", 10:00 to 12:30; GEO the geosynchronous classes (GEO/S "Stationary", 23:55.5 to 23:56.5); VHEO "Very
High Earth Orbit", above 25:00; DSO "Deep Space Orbit", height 145,688 to 318,200 km; CLO "Cislunar/Translunar", 318,200
km to 1.5 million km; EEO "Earth Escape", eccentricity above 1.0; SO "Suborbital" (perigee below 0, apogee above 80
km); TA "Trans-Atm." (perigee 0 to 80 km, apogee above 80 km). "Height" is "geocentric semi-major axis minus Earth
equatorial radius". E.g. `LLEO` for the ISS (NORAD 25544).

How it relates to decision 9: `orbit_regime` is where GCAT puts the object's canonical (working) orbit, fixed per
object; `flag_earth_orbit` is where the object is now, from the Current Catalog's wording. They answer different
questions and can disagree: 151 objects "In solar orbit" have `EEO`, but 5 have `LLEO` (a parking orbit before
departure), and "Lost" objects keep their Earth category. So the growth view takes "is it in Earth orbit now?" from
`flag_earth_orbit` and "which shell?" from `orbit_regime`. SO and TA (27 objects) were never in orbit by GCAT's
definition; deep-space categories (DSO, CLO, EEO) are shells only in name. The tracker's orbit classes (D-067: LEO,
MEO, GSO, GEO, VHEO, by period from Space-Track's elements) are a different set of edges: GCAT splits LEO at 600 km
and has no GSO, so the two views' shells won't match one to one, and each page must say whose they are.

### Follow-up decisions (11 Dec 2026)
Given by the owner through the question dialog in the main session, the same day, after the points below were raised.
They settle three of them; the record stays **Proposed**.

10. **Naming rule and Iridium: "Split by GCAT programme".** A strict majority of the tracked members (objects in the
    GP feed) decides the CelesTrak display name, and a family that spans two CelesTrak constellations is split by
    GCAT's finer programme field (psatcat `Program`, "This field identifies groups of related satellites", pcols.html),
    so first-generation Iridiums stay "Iridium" and the new ones show as "Iridium NEXT". This replaces decision 1's
    "merged families stay merged" and its revisit trigger. **The rule in data terms**, applied to each GCAT programme
    (`satellite_program`), no hand-kept list:
    - a programme with tracked members takes the CelesTrak constellation name that more than half of its tracked
      members carry (`satellite_constellation_name` in `fct__satellite_master`, joined by `jcat`); with no such name,
      it takes GCAT's family name;
    - a programme with no tracked members (all came down, or never numbered) takes its family's name: the CelesTrak
      name that more than half of the family's tracked members carry, else GCAT's family name;
    - so a family is split exactly when its programmes resolve to different names; the mart keeps
      `satellite_program`, `satellite_program_family` and the display name side by side.
    **Which families it splits** (27 Nov 2026 files, payloads of the standard catalogue; tracked = in the GP feed):

    | Family | Programme | Payloads | Tracked | CelesTrak names among tracked | Display name |
    |---|---|---|---|---|---|
    | Iridium | Iridium | 96 | 27 | none 27 | Iridium (GCAT) |
    | Iridium | Iridium Next | 80 | 80 | Iridium NEXT 80 | Iridium NEXT |

    Iridium is the only family split. Every other family with a CelesTrak name resolves to one name across its
    programmes: Flock (7 programmes, 666 payloads; Flock-4 120 of 120 and Flock Dove 1 of 1 tracked as PlanetScope;
    Flock-1, -2 and -3, none tracked, take the family's PlanetScope); Starlink (21 programmes; the two with none
    tracked, Starlink 0.9 and Starlink 0, take Starlink); Globalstar (Globalstar 3 of 60 named, Globalstar-2 33 of 33,
    both "Globalstar"); Orbcomm (6 of 41, 8 of 17, 0 of 3 named: all keep GCAT's "Orbcomm"); Qianfan (Qianfan 274 of
    274; Qianfan DTC 0 of 1 keeps GCAT's "Qianfan"); HWD, Kuiper, OneWeb (one programme each). Two cases the rule
    can't help: **Sentinel** is one GCAT programme ("Sentinel", 13 payloads) whose tracked members carry Sentinel-1
    (4), Sentinel-2 (3) and Sentinel-3 (3), with 3 unnamed, so no majority and it stays "Sentinel"; and the
    one-member family **EUHT** (programme EUHT, tracked as Qianfan) shows as "Qianfan", which is CelesTrak's own
    membership. Note that the first-generation Iridiums carry no CelesTrak constellation at all (27 tracked, none
    named), so Iridium splits because one programme has a name and the other has none, not because it spans two
    CelesTrak constellations.
    *Build proposal, not ruled on:* when CelesTrak's groups are missing for a run, keep the last good mapping rather
    than falling back to GCAT's names for every family (as a failing build keeps the last good data).
11. **"Lost" objects: "Own band, not in orbit".** "Lost" is a state of its own: not counted as in Earth orbit, not
    counted as come down, shown as a separate "lost" figure so the totals still add up to GCAT's. In the mart:
    - `orbit_end_kind` gains the value `lost`, set when GCAT's Current Catalog wording (`current_status`) is "Lost",
      whatever `DDate` says. Values: `in_orbit`, `lost`, `came_down_to_earth`, `other_end`. Order of the rule:
      came down to Earth (in `int__jsr__satellite_reentry`), then lost, then in orbit (`DDate` blank), then other end.
      On the 27 Nov files: 1,211 lost (1,185 with `DDate` blank, 26 with a `DDate`, which were "other end" before).
    - `flag_earth_orbit` is 1 only for `in_orbit` objects whose wording is "In Earth orbit" (34,319), or "Docked with
      <object>" (13) or "Attached to <object>" (78) when that host object is itself in Earth orbit (one step through
      the wording's GCAT catalogue number, in the same table); 0 for lost objects and every other wording ("In solar
      orbit" 207, "In Mars orbit" 16, "In lunar orbit" 15, "In SEL1 orbit" 8, ...).
    - A test warns on any `current_status` wording the rule does not know (D-064's guard), so a new GCAT wording is
      seen at the next run and is never silently counted as Earth orbit.
12. **Country: the current `State`.** The growth view's country uses GCAT's current `State` (currentcat `State`,
    `current_owner_state_code`), matching the choice to chart by current owner (decision 5). Both the launch `State`
    (`owner_state_code`) and the current one stay in the table and in the CSV. On the 27 Nov files the current `State`
    is present for all 71,886 objects (the launch `State` lacks the 392 with no satcat row) and resolves to a country
    for 71,517; the 369 left are international bodies and other non-country codes (I-ESA 175, I-EU 42, UNK 37, I-EUM 25,
    HK 21, ...), labelled as the organisation (decision 6). The two differ for 157 objects (e.g. I-INT to US 53:
    Intelsat's satellites under their later US owner).

**Points the decisions leave for the build (raised 11 Dec 2026, not yet put to the owner):**
- *Names that move.* The display name follows today's fleet, so a family's history can be renamed when its tracked
  majority changes. Together with the last-good-mapping proposal under decision 10.
- *Current owner and the tracker's operator.* Charts group by the current owner, but `operator_group_name` (D-061) and
  the tracker are built on the owner at launch: 446 payloads changed organisation, so the growth view and the tracker
  will name a different operator for them. The operator group map is keyed by organisation code, so it can be applied
  to the current owner too.


## As built (13 Dec 2026)
Built on branch `chore/lifecycle-mart`, exactly as the decisions above say; the record stays **Proposed** until the
owner accepts it. Pipeline only: no app dataset and nothing on the site changes.

**Models.**
- `int__jsr__satellite_lifecycle` (intermediate): one row per standard-catalogue object from
  `int__jsr__satellite_current`, with the lifecycle rules: `orbit_end_kind` (decision 11's order), `flag_earth_orbit`
  (decision 11's wording rule, one step through the host's JCAT in the same table), a `<date>_month_band` per date
  (decision 2) by the new macro `helper__classify_month_band`, and `current_operator_group_name`.
- `int__xsrc__satellite_program_display_name` (intermediate): one row per GCAT programme with
  `satellite_program_display_name` and `satellite_program_display_name_source` by decision 10's rule.
- `int__xsrc__geo_state_name` (intermediate): one row per GCAT Org Code read as a `State`: the country's ISO name,
  else GCAT's English name for the organisation (decision 6), with `flag_state_is_org`.
- `fct__satellite_lifecycle` (mart, `access: public`, contract enforced): the columns of the table under "Decision",
  with names joined and every column cast. Marts only join and cast (dbt-bouncer MRT-01), so the rules sit in the
  intermediate models rather than in `cte_orbit_end_kind` / `cte_date_bands` inside the mart as first sketched.

**Tests.** Unique and not-null `jcat`; row counts (mart = intermediate, intermediate <= Current Catalog); accepted
values on `orbit_end_kind`, the four bands, `satellite_program_display_name_source`, `mission_details_source` and the
flags; `satcat_id` unique where present; `reentry_status_code` against `dim__reentry_status`. Singular tests:
`assert__fct__satellite_lifecycle__came_down_matches_reentry` (error: "came down to Earth" is exactly the
standard-catalogue rows of `fct__satellite_reentry`), `assert__int__jsr__satellite_lifecycle__in_orbit_wording_known`
(warn: decision 11's guard) and `assert__int__xsrc__satellite_program_display_name__one_celestrak_name_per_family`
(warn: decision 10's revisit trigger, without a hand-kept list: a family whose programmes take two different CelesTrak
names).

**Trial on the 28 Nov 2026 warehouse copy** (GCAT files of 27 Nov; models rebuilt on a scratch copy, nothing
fetched): 71,886 rows, 71,247 with a NORAD number. `orbit_end_kind`: in orbit 34,674, lost 1,211, came down to Earth
35,865, other end 136. `flag_earth_orbit` 34,392: 18 fewer than the 34,410 estimated on 11 Dec, because a docked or
attached object counts only when its host is itself "In Earth orbit" (hosts given as a deep space number, "/D00992",
or attached to a third object, don't). Month bands: launch 18 `month_not_known` and 72 `no_date`; end of operation
1,661 `month_not_known`; end of transmission 1,625; descent 87. Display names: 27 programmes take their own CelesTrak
majority, 7 their family's (Flock-1 to -3 and Starlink 0 and 0.9), 2,312 keep GCAT's family name; Iridium splits into
"Iridium" (27 tracked, none named) and "Iridium NEXT" as decision 10's table says, EUHT shows as "Qianfan", Sentinel
stays "Sentinel". All 49 data tests of the new models passed; dbt-bouncer passed (3,911 checks). Not run locally: the
`dim__reentry_status` relationship test (the trial copy lacks GCAT's phase-status table) and Elementary's run hooks.

**Choices the build made where the record left a detail open** (each the record's own recommendation or the nearest
reading of it; confirmed by the owner on 20 Dec 2026, "Accept all"):
1. *Tracked members* for decision 10 are payloads with their own GCAT payload record (`mission_details_source` =
   `own`) in the GP feed, as decision 10's table counts them. Debris that inherits a programme does not vote.
2. *No last-good mapping yet.* Decision 10's build proposal (keep the last good name mapping when CelesTrak's groups
   are missing for a run) is not built: it needs state kept between runs and was not ruled on. Today a run without
   CelesTrak's groups shows GCAT's family names for that run.
3. *Current operator group.* `current_operator_group_name` applies D-061's operator-group map to the first
   organisation of currentcat `Owner` (the point raised under "Points the decisions leave for the build"), so charts
   that group by the current owner (decision 5) get a readable name. The owner at launch keeps `operator_name` and
   `operator_group_name`.
4. *State names.* `owner_state_name` and `current_owner_state_name` with `flag_owner_state_is_org` and
   `flag_current_owner_state_is_org`; an organisation is named by GCAT's English full name ("European Space Agency").
   The names differ from the tracker's `owner_country` on purpose (a different source, decision 6).
5. *Bands.* Three values: `month_known`, `month_not_known`, `no_date`. A decade date counts in the band of the year
   GCAT writes it as (its first year), as decision 2 says for "year (or quarter, or decade)".
6. *Mass as GCAT writes it.* `mass_kg` keeps GCAT's 0 (GCAT's "not known"), the same column as in the master; the mass
   totals built on this mart treat 0 as unknown and count it (D-093).
7. *Status.* `operational_status` is GCAT's (`int__jsr__satellite_status`), not the tracker's rule that rocket bodies
   and debris are always inactive (D-053).
8. *Spurious objects.* The 5 type `Z` entries stay with their `sat_type`; `sat_type_class` is null for them, as in the
   other marts.
9. *App dataset* (decision 4) is not in this build: it belongs with the fleet growth view and needs the phone parse
   test first. The mart is ready for it.

## As built: the app dataset (23 Dec 2026)
Decision 4's per-object file, built on branch `feature/lifecycle-export` after the owner's "yes, start the lifecycle
data export" (23 Dec 2026); the pages that read it (the Data section's "Full history", the Fleets section's current
operators) come later. Named `satellite_lifecycle`, shown as "Full history" ("everything catalogued since 1957", the
owner's data workbench picks of 23 Dec 2026).

**What was built.** The analysis `app__satellite_lifecycle` (one record per row of `fct__satellite_lifecycle`: every
column but the audit fields, the mart's names and order, dates as text: launch dates to the day, the others to the
second); the contract `app/contracts/satellite_lifecycle.schema.json` (schema 1, key `jcat`); an optional dataset in
`scripts/export_app_csvs.py` with a new check, `rows_of`, that the record count equals the mart's row count; GCAT's
citation and CelesTrak's credit, no caution (no Space-Track field). The column definitions are the mart's existing doc
blocks (no new column). The publish step (`infra/state/sattrack_state.py`) needed no change: it publishes every file
the export's manifest lists.

**Measured** on the 21 Dec 2026 local build of the warehouse (GCAT files of 27 Nov 2026; nothing fetched, the
pipeline not run): 71,886 records, 60 fields; 139 MB of JSON, 4.13 MB gzip, **1.81 MB Brotli** at quality 9 (the
owner's choice, below; 1.64 MB at quality 11), under the 3 MB revisit trigger. Export time on the laptop: 20 to 51 s to
query, validate every record and serialise, about 1 s for Brotli at quality 9 (67 s at 11), 1 to 3 s for gzip, 1 s for
the zipped CSV. The draft measured on 10 Dec (21 fields, 42 MB of JSON) left out the date ranges, separation date, both
owners' codes and names, status wording and the programme display name; the field names repeating in every record are
most of the size.

**The app serves it and never parses it.** Parsing the file in Python peaks at about 400 MB (tracemalloc: 409 MB
peak, 254 MB held), against 512 MB for the dyno's two workers, and the reload check (D-069) used to parse every
dataset whole. So `app/core/data_reload.py` lists it in `SERVED_ONLY`: its check streams the gzip copy, reads and
checks the envelope's fields before `records` against the contract, and counts the records by `{"jcat":` (only a
record can hold it: a quote inside a JSON string is escaped), so `jcat` must stay the first field. Measured: 0.35 s,
14 MB peak. The app keeps the files as published, as for every dataset: at start-up on the 22 Dec live files with
this PR's three new files (the two JSON copies, the zipped CSV and `fleet_yearly`) the Python heap held 143 MB against
135 MB without them (peak 334 against 326 MB), so about 8 MB per worker and 16 MB per dyno. `/data/satellite_lifecycle.json` serves it like any dataset; the uncompressed copy (a client that
accepts neither Brotli nor gzip) is now decompressed as it is sent, a chunk at a time, for every dataset. A reload that
drops the file is refused (D-069's rule), so the address never disappears once published.

**Owner and operator fields, for the pages that follow.**
- *Current operator* is `current_operator_group_name`: D-061's operator-group rule applied to the first organisation
  of GCAT's currentcat `Owner` ("the organization which currently owns the object if it is still in space, otherwise
  the organization which owned the object at the time of reentry", curcols.html); its code is `current_owner_code`.
  `operator_group_name` is the owner at launch (satcat `Owner`). They differ for 775 objects on the 27 Nov files.
- *Owner field of "Full history".* The mart carries no Space-Track field, so objects that came down have no
  Space-Track country code (the pipeline loads only Space-Track's GP feed of objects in orbit). The owner fields are
  GCAT's: `owner_state_name` (at launch, satcat `State`) and `current_owner_state_name` (now, currentcat `State`), each
  with `flag_*_is_org` for international bodies. They must be labelled apart from the tracker's `owner_country`
  (Space-Track's code with GCAT for CIS and TBD).

**The owner's answers on the PR (23 Dec 2026).**
1. *Brotli: the faster setting.* Quality 9 for this file (spec `brotli_quality`): 1.81 MB in about 1 to 4 s instead of
   1.64 MB in 67 s. Every other dataset keeps 11.
2. *A small summary for the Fleets pages: `fleet_yearly`.* The full file stays download only; no page parses it (the
   phone parse test of decision 4 is not needed for it). `app__fleet_yearly` counts payloads per year for each
   CelesTrak constellation, satellite system and operator group, by current owner (`current_operator_group_name`,
   the basis the Fleets pages count by) and by owner at launch (`operator_group_name`) side by side, with
   `history_yearly`'s rules: launched, came down, and in Earth orbit and working on 31 December. 33,225 records, 5 MB
   of JSON, 94 kB Brotli; the app parses it in its reload check (19 MB peak, 14 MB if a page holds it). Built in this
   PR rather than its own: the same mart, export step and review, and the Fleets PR (#240) can switch to it at once.
   The export tests check every count against the Full history records counted again in plain Python.
3. *Full history as a zipped CSV with its definitions.* `satellite_lifecycle.csv.zip` (spec `csv_zip`): the same
   records and fields, a definitions file built from the dbt docs blocks the analysis's YAML names, and a README with
   the count, run and citation. 31 MB of CSV, 2.3 MB zipped; served at `/data/satellite_lifecycle.csv.zip`; checked
   (members, CRC) and never dropped by a reload.
4. *Keep the date ranges* (`_start`, `_end`).

**Not built here** (each its own change): the pages; the "cite as" line and dated copies (a later PR with its own
record). Found on the way, not changed: `col__satcat_id`'s doc block says "From Space-Track GP `NORAD_CAT_ID`", which
is the master's source; in the lifecycle mart (and so in Full history's definitions file) the number is GCAT's.

## Related
D-002, D-009 to D-011, D-026, D-047, D-060, D-061, D-064, D-075, D-084; roadmap 7.3, 7.5b; the planned fleet growth
Explore tab.

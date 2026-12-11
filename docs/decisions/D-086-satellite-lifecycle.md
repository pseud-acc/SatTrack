# D-086 A satellite lifecycle mart: every catalogued object from launch to its end, from GCAT alone

**Status:** Proposed (owner to decide points 1 to 9 under "For the owner") · **Date:** 2026-12-10 · **PRs:** none
yet (branch `docs/d-086-satellite-lifecycle`, record only; nothing is built)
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

## Decision (proposed)
Option A, as below. Points 1 to 9 under "For the owner" are open; where a column depends on one, it says so.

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
| Descent and how it ended | `flag_gcat_in_orbit`, `descent_date` (+ `_start`, `_end`, `_precision`), `orbit_end_kind` (`in_orbit`, `came_down_to_earth`, `other_end`), `reentry_status_code` (when it came down to Earth), `current_status` (GCAT's wording, e.g. "Impacted Luna") | `int__jsr__satellite_current` (GCAT `DDate`, `ExpandedStatus`); `int__jsr__satellite_reentry` |
| Owner and operator | `owner_code`, `operator_name`, `operator_group_name`, `owner_state_code`, `owner_country` (point 5) | `int__jsr__satellite_catalogue`, `int__jsr__org_satellite_org_lists` (D-061), `int__xsrc__geo_state_country` |
| Mass | `mass_kg`, `flag_mass_estimated` (point 7) | `int__jsr__satellite_catalogue` (GCAT satcat `Mass`, `MassFlag`) |
| Programme | `satellite_program`, `satellite_program_family`, `mission_details_source` (`own`, `inherited_parent`, `none`) | `int__jsr__satellite_status` (GCAT psatcat `Program`; a stage or debris takes its parent payload's) |
| Partial dates | one band column per date for monthly counts (point 2) | derived from the precision |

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
GCAT writes vague dates (`1967 Jun?`, `1970?`). Launch dates are nearly all to the day; descent dates mostly; end of
operation often only to the year (Evidence).

| Option | For | Against | Fit |
|---|---|---|---|
| **A separate "known only to the year / month" band (Recommended)** | Honest: no month gets objects it may not own; the band's size is visible on the chart; deterministic from the precision | One more series or note on the chart; monthly totals don't add up to the year's without the band | Fleet growth's monthly chart, with a "date known to the year only" bar per year |
| The first month the date allows | Simple; totals add up | Piles 1,659 end-of-operation dates into Januaries (and decade dates into January of the decade's first year): false spikes | Misleading for "became inactive" |
| Spread across the possible months | Totals add up; no spikes | Fractional objects in a count; a made-up distribution GCAT doesn't give; harder to explain to a casual visitor | Analysts might accept it; children wouldn't |

### 3. Inactive payloads with no end date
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

## Related
D-002, D-009 to D-011, D-026, D-047, D-060, D-061, D-064, D-075, D-084; roadmap 7.3, 7.5b; the planned fleet growth
Explore tab.

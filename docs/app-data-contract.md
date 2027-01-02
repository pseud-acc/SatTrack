# App data contract

The data files the pipeline publishes for the app and the browser: what each dataset holds, the envelope they share,
and the rules for changing them. The reasons are in [DECISIONS.md](DECISIONS.md) (D-009 to D-012, and D-064 for the
re-entry datasets).

The Dash app's CSVs (`satcat_tle.csv`, `last_data_update.csv`) are covered in [app/README.md](../app/README.md);
they stay until the Cesium viewer replaces the Plotly views (Phase 3).

## Datasets

**Core datasets** are what every feature builds on. **Feature datasets** are added with the feature that needs them,
to the same envelope.

| Dataset | Kind | Contents | Access | Status |
|---|---|---|---|---|
| `objects` | Core | Every tracked object: identity, type, full OMM element set, filter fields | Whole file, every page load | **Published** (plan 2.1) |
| `object_detail` | Core | What the selection panel shows (shape below) | Whole file, fetched by the worker on the first selection (D-054) | **Published** (plan 3.4) |
| `reentries_recent` | Feature | Objects that came down to Earth on their own in the last 12 months (GCAT) | Whole file | **Published** (plan 7.5b, D-064); no page reads it yet |
| `reentry_summary` | Feature | Re-entries per year by kind of object and how they came down, with the median time in orbit (GCAT) | Whole file | **Published** (plan 7.5b, D-064); no page reads it yet |
| `reentry_launch_cohorts` | Feature | Objects by decade of launch: still in orbit, came down, ended another way (GCAT) | Whole file | **Published** (plan 7.5b, D-064); no page reads it yet |
| `reentry_predictions` | Feature | Space-Track's re-entry forecasts (TIP messages) for objects forecast in the last 10 days | Whole file | **Published** (plan 7.5, D-076); no page reads it yet |
| `reentries_past` | Feature | Everything that has come down on its own since 1957: when, how, where, what it was, its size and its launch (GCAT) | By the app's server; the browser gets a shorter list on demand | **Published** (D-138) |
| `reentry_messages` | Feature | Every re-entry forecast message for objects with one in the last 12 months | By the app's server | **Published** (D-138) |
| `reentry_objects` | Feature | What each object in `reentry_messages` is (GCAT) | By the app's server | **Published** (D-138) |
| `groupings` | Feature | Every constellation and satellite system: kind, definition and source where its publisher gives one, member and working counts (CelesTrak groups and the ad-hoc seed, D-047) | Whole file | **Published** (plan 3.14b); no page reads it yet (the filter popovers and Explore pages follow the look refresh, #164) |
| `history_summary` | Feature | Every object catalogued since Sputnik 1, counted by kind of object and how its time in orbit ended (in orbit, lost, came down, other end), with launch date range, CelesTrak constellation counts and the working payloads with and without a public Space-Track orbit by owner (GCAT, D-086) | Whole file, with the home page | **Published** (D-086, home page History card); the app PR that reads it follows |
| `history_yearly` | Feature | Yearly counts since 1957: objects in Earth orbit at each year end, entering orbit and coming down each year (by type, payloads working or inactive; every object by owner at launch and orbit class; payloads by mission group, CelesTrak constellation, satellite system, ownership class and the 30 biggest operator groups) and orbital launches (by site, site country, vehicle brand) (GCAT, D-086) | Whole file, with the History pages | **Published** (D-086, History "Over time" tabs); the app PR that reads it follows |
| `zones` | Feature | Each time zone name with its principal place and coordinates (IANA Time Zone Database) | Whole file, when the Passes page's location screen opens | **Published** (plan 7.1, D-082 amended) |
| `places` | Feature | Cities and towns with country and population (Natural Earth's populated places) | Whole file, when the Passes page's location screen opens | **Published** (plan 7.1, D-082 amended) |
| `wmm` | Feature | The World Magnetic Model's coefficients (NOAA NCEI) | Whole file, with the Passes page | **Published** (plan 7.1, D-082 amended, D-083) |
| `close_passes` | Feature | Pairs of low-orbit objects predicted to pass within 1 km of each other in the next 24 hours, from SatTrack's own SGP4 screen of the `objects` dataset (every pair, debris included): time, distance, speed, the distance range from SatTrack's measured prediction errors (D-099), each object's facts (orbit class included), place, direction, measured error and Earth-fixed motion at the closest moment | Whole file, with Events > Close passes | **Published, provisional** (D-097 Proposed, D-098): screened in each pipeline run (`pipeline/scripts/screen_close_passes.py --stage`), stored in the warehouse, the last good screen kept when a run's screen fails; read by Events > Close passes (#185); contract `app/contracts/close_passes.schema.json`. Each record is labelled `record_kind: "prediction"` and the envelope gives `element_pull_utc` (D-111, optional) |
| `close_pass_history_index` | Feature | One record per close-pass history day: status (open, then frozen), event counts by group, hours predicted, re-screened and in gaps, and the SHA-256 of the day's two files | Whole file (a few KB) | **Published** (D-111) once the first history day exists, then in every run (never drops a day); contract `app/contracts/close_pass_history_index.schema.json`. The day files themselves (`app/close_passes/history/YYYY-MM-DD.json.br/.gz`, contract `close_pass_history_day.schema.json`) are served one at a time at `/data/close_passes/history/YYYY-MM-DD.json` |
| `launches_upcoming` | Feature | Upcoming launches from The Space Devs' Launch Library 2 (the third recorded exception, D-118): NET and its precision, window, status, provider, rocket, mission, target orbit, pad, site and country, and when SatTrack fetched the list | Whole file, read by the server for the Events page's Coming up strip and Events > Upcoming launches | **Published** (D-118); contract `app/contracts/launches_upcoming.schema.json` |
| `launches_past` | Feature | Every launch attempt since 1957 meant to reach orbit: the rocket and its size, site, outcome, cause of failure in GCAT's words, height reached, and what was aboard (GCAT; constellation names: CelesTrak) | Whole file, read by the server for Events > Launches: each rocket's record, the failed launches, how many satellites regular flights carry, and the page of every launch. From it and `satellite_lifecycle` the app builds `launch_list` and `launch_names`, which Every launch reads (D-143) | **Published** (D-133, D-135, D-143); contract `app/contracts/launches_past.schema.json` |
| `fcc_filings` | Feature | Satellite filings with the US FCC: every filing in its filing system (ICFS) with status and dates, since 1960 (D-146), and for filings named in its notices since January 2026 the request, its latest outcome and every notice, with the FCC's own sentence (D-140) | Whole file; no page reads it yet | **Published** (D-140); the ICFS fields arrive with the first pipeline run after D-146 merges and fill over about four days; contract `app/contracts/fcc_filings.schema.json` |
| `conjunctions` | Feature | Close-approach pairs (CelesTrak SOCRATES; D-008 rules) | Whole file | With plan 7 |
| `transmitters` | Feature | Every active radio signal SatNOGS DB records on a tracked satellite, in two groups, amateur and other (SatNOGS DB, CC BY-SA 4.0, so its own file; D-126, D-128) | Whole file; the radio pages will read it | **Published** (D-128) |
| `amateur_reports` | Feature | AMSAT's status reports of the last 30 days: counts and latest times per satellite and mode (AMSAT, CC BY 4.0; D-126) | Whole file; the radio pages will read it | **Published** (D-126) |
| `amateur_names` | Feature | The names radio operators use, e.g. SO-50 for SAUDISAT 1C (AMSAT, CelesTrak; D-126) | Whole file; the radio pages will read it | **Published** (D-126) |
| `element_history` | Feature | Past element sets per object | One object at a time | With plan 7; needs a per-object store |
| `satellite_lifecycle` | Feature | "Full history": everything catalogued since 1957, one record per object of GCAT's standard catalogue in orbit or not (launch, end of operations and transmissions, descent and how its time in orbit ended, owner at launch and current owner, mass, programme, orbit category) (GCAT, D-086) | Whole file, downloaded (also as `satellite_lifecycle.csv.zip`); the app serves it, and reads it once at start-up, a record at a time, for what became of what each launch carried (D-143) | **Published** (D-086 decision 4); the Data page that offers it follows |
| `fleet_yearly` | Feature | Yearly payload counts per CelesTrak constellation, satellite system and operator group (by current owner and by owner at launch): launched, came down, in orbit and working at year end (GCAT, D-086) | Whole file, with the Fleets pages | **Published** (the owner, 23 Dec 2026); the Fleets pages that read it follow |
| `fleet_daily` | Feature | The same fleets by day: launched and came down so far, in orbit and working, on each day one changed (GCAT, D-131) | Whole file, with the Fleets pages | Published by the first pipeline run after its merge |
| `fleet_profiles` | Feature | One record per fleet with everything its full page shows: growth, plans, orbits, coverage, launches, close passes, trains, night sky (D-134) | Server at start-up; one fleet's record to its page | Published by the first pipeline run after its merge |
| `fleet_facts` | Feature | What operators and regulators say about each fleet: purpose, plans, licences, deadlines and dates, each with its page, words and date (D-134, D-136) | Server at start-up, with the Fleets pages | Published by the first pipeline run after its merge |
| `station_crews` | Feature | Everyone who has been to a space station: who, when they went up and came down, in which ships, and whether they were still in space on the tables' own date (GCAT, D-156) | Server at start-up, with the Satellite stories pages | Published by the first pipeline run after its merge |
| `station_components` | Feature | The pieces space stations are made of: when each joined, its weight and size (GCAT, D-156) | Server at start-up, with the Satellite stories pages | Published by the first pipeline run after its merge |
| `satellite_stories` | Feature | What the site tells of satellites and space stations in words, with the page behind each statement and each photo's credit and licence (D-136, D-156) | Server at start-up, with the Satellite stories pages | Published by the first pipeline run after its merge |
| `fleet_names` | Feature | Every name each constellation, satellite system and operator group has had, by the code its publisher keeps (CelesTrak's group code, GCAT's operator group code), with the current name; for the Fleets pages' rename redirects (D-120 as built) | Whole file, at start-up (server only) | **Published** (owner, 24 Dec 2026: "start the automatic rename redirects") |
| `debris_breakups` | Feature | Catalogued debris grouped by the break-up it came from (launch and separation year, groups of 50 or more pieces): the parent object's GCAT ID, name and owner State, pieces catalogued and still in Earth orbit (GCAT, D-125) | Whole file, with the Space junk page | **Published** (owner, 24 Dec 2026: "yes, add the named break-ups in this PR"); the page's break-up notes read it |
| `launch_sites`, `organisations` | Feature | Reference lists | Whole file | With plan 5.2 |
| `events` | Feature | Launched this week, newly catalogued, re-entered | Whole file | With event pages |

Not data contracts: the filter spec (`app/contracts/filter_spec.schema.json`, plan 2.2) versions with the app's code;
filter options are computed in the browser from `objects`; user data (accounts, watchlists) belongs in an app
database, never in the pipeline.

## The envelope

Every dataset is one JSON document:

```json
{
  "dataset": "objects",
  "schema": 3,
  "count": 32652,
  "generated_at": "2026-11-21T14:24:40+00:00",
  "run_id": "run_2026-11-21T142334Z",
  "key": "satcat_id",
  "attribution": [
    "Orbital data: USSPACECOM via Space-Track.org",
    "Launch, owner and mission details: GCAT (J. McDowell, planet4589.org), CC BY 4.0",
    "Constellation groups: CelesTrak (Dr T.S. Kelso)"
  ],
  "caution": "Public element sets must not be used for conjunction (collision) assessment.",
  "records": [ { "satcat_id": 5, "...": "..." } ]
}
```

| Field | Meaning |
|---|---|
| `dataset` | The dataset's name; also its file name and URL (`/data/<dataset>.json`) |
| `schema` | Version of the record shape. Any change to it raises the number: an added field (as D-073 and D-084 did), a renamed one or one whose meaning changes; a reader rejects a version it doesn't know |
| `count` | Number of records; a reader checks it equals `len(records)` |
| `generated_at` | When the export wrote the file (UTC) |
| `run_id` | The pipeline run that built the data (the tracking mart's run, for `objects`) |
| `key` | The field that identifies a record and joins datasets: `satcat_id`. The re-entry datasets differ (D-064, amending D-010): `jcat` for `reentries_recent`, because an object can come down before Space-Track numbers it; and for an aggregate, the list of fields that identify a record together, e.g. `["launch_decade", "sat_type_class"]` |
| `attribution`, `caution` | The citation and the Space-Track caution every public output carries; each dataset has its own, so licences never mix. A dataset with no Space-Track field (the re-entry datasets: GCAT only) cites GCAT alone and has `caution` `null` |
| `citation_url`, `citation` | D-122: the file's own address for citing it and a ready-made "cite as" line, placed just before `records`. A dataset with dated copies names its run's copy, `https://www.sattrackapp.com/data/v1/<dataset>/runs/<YYYY-MM-DDTHHMMZ>.json` (the run that publishes the file; the minute of its run id), the Full history (`satellite_lifecycle`, day copies only) its day, `.../daily/<YYYY-MM-DD>.json`, any other dataset `.../latest.json`. The line is "SatTrack (year). dataset, run [data set]. address." followed by the `attribution` lines and the `caution`, nothing else (`pipeline/ingestion/sattrack_ingest/citation.py`). Envelope fields, not record fields, so the `schema` numbers stay; optional in the contracts, as files published before 24 Dec 2026 lack them |
| `records` | One record per object (per group, in an aggregate dataset), sorted by the key, which is unique and never null |

**Rules**
- Field names are the dbt mart column names. Their definitions are in the [column docs](https://pseud-acc.github.io/SatTrack/).
  There is no renaming or lookup layer.
- Gaps are `null`; label lists are always arrays (`[]` when there are none); element numbers are never rounded.
- One JSON Schema per dataset in `app/contracts/<dataset>.schema.json`. The pipeline validates every record against
  it, checks the count and that the key is unique and sorted, and refuses to publish otherwise. The last good files
  stay live.
- All of a run's files (CSVs and datasets) are listed with their SHA-256 in `app/current.json` and go live together.
- **Optional datasets** (D-064: the three re-entry datasets). A feature dataset marked optional never holds back the
  files the tracker needs: when its marts are not in the warehouse yet (a first run, or the enrichment unit held
  before it built them) or its records fail their checks, it alone is left out of that run's files and named, with
  the reason, in the export manifest's `skipped_datasets`. A reader of an optional dataset must cope with a 404.

## `objects` (schema 6)

Written by `pipeline/transform/analyses/app_export/app__objects.sql` through `scripts/export_app_csvs.py`.
One record per object in the Space-Track GP feed with a full element set, of every type (D-011). Elements come
from `fct__gp_elements` (tracking, updated every run). Descriptive fields come from `fct__satellite_master`
(enrichment), through a left join: an object new to the GP feed appears at once, with null details until
enrichment next succeeds.

| Field | Type | Null? | Source column |
|---|---|---|---|
| `satcat_id` | integer | no | `fct__gp_elements.satcat_id` |
| `object_id` | string | yes | `fct__gp_elements.object_id` (`UNKNOWN` for analyst objects) |
| `object_name` | string | yes | `fct__satellite_master.object_name`, else `fct__gp_elements.object_name` |
| `object_type` | string | no | `fct__gp_elements.object_type`: `PAYLOAD`, `ROCKET BODY`, `DEBRIS`, `UNKNOWN` |
| `epoch` | string | no | `fct__gp_elements.epoch`, as `%Y-%m-%dT%H:%M:%S.%f` UTC |
| `mean_motion` | number | no | `fct__gp_elements.mean_motion` (rev/day) |
| `eccentricity` | number | no | `fct__gp_elements.eccentricity` |
| `inclination` | number | no | `fct__gp_elements.inclination` (deg) |
| `ra_of_asc_node` | number | no | `fct__gp_elements.ra_of_asc_node` (deg) |
| `arg_of_pericenter` | number | no | `fct__gp_elements.arg_of_pericenter` (deg) |
| `mean_anomaly` | number | no | `fct__gp_elements.mean_anomaly` (deg) |
| `bstar` | number | no | `fct__gp_elements.bstar` |
| `mean_motion_dot` | number | no | `fct__gp_elements.mean_motion_dot` |
| `mean_motion_ddot` | number | no | `fct__gp_elements.mean_motion_ddot` |
| `rev_at_epoch` | integer | no | `fct__gp_elements.rev_at_epoch` |
| `element_set_no` | integer | no | `fct__gp_elements.element_set_no` |
| `ephemeris_type` | integer | no | `fct__gp_elements.ephemeris_type` (0 = SGP4) |
| `classification_type` | string | no | `fct__gp_elements.classification_type` |
| `orbital_period` | number | no | `fct__gp_elements.orbital_period` (min) |
| `operational_status` | string | yes | `fct__satellite_master.operational_status` |
| `orbit_class` | string | yes | `fct__satellite_master.orbit_class`: one of `LEO`, `MEO`, `GSO` (geosynchronous), `GEO` (geostationary), `VHEO` (very high Earth orbit), by orbital period with GCAT's edges (D-067; the app shows NASA Earth Observatory's full names); null without a satellite-mart row |
| `flag_highly_elliptical` | integer | no | `fct__satellite_master.flag_highly_elliptical`: 1 when the eccentricity is 0.50 or more (GCAT's boundary for its Highly Elliptical class), at any period, else 0; 0 without a satellite-mart row (D-067) |
| `owner_country` | string | yes | `fct__satellite_master.owner_country` |
| `operator_group_name` | string | yes | `fct__satellite_master.operator_group_name`: the operating organisation, one name per organisation across its phases and sites (D-061), e.g. `SpaceX` for every Starlink; null when GCAT lists no owner (D-073) |
| `current_operator_group_name` | string | yes | `fct__satellite_master.current_operator_group_name` (from `int__jsr__satellite_lifecycle` by `jcat`, through `int__jsr__org_satellite_org_lists`): the organisation that owns the object now (or owned it when it came down), GCAT currentcat `Owner` grouped the same way, e.g. `SpaceX` for Starlink 1465; null when GCAT lists no current owner or does not catalogue the object (schema 6, D-120 as built) |
| `launch_year` | integer | yes | `fct__satellite_master.launch_year` |
| `mission_category_labels` | array of strings | no (may be `[]`) | `fct__satellite_master.mission_category_labels` |
| `ownership_class_labels` | array of strings | no (may be `[]`) | `fct__satellite_master.ownership_class_labels` |
| `launch_vehicle_brand` | string | yes | `fct__satellite_master.launch_vehicle_brand` |
| `site_location_country` | string | yes | `fct__satellite_master.site_location_country` |
| `satellite_constellation_name` | string | yes | `fct__satellite_master.satellite_constellation_name`: the constellation (near-identical satellites working together), from CelesTrak's groups or the ad-hoc seed (D-047), e.g. `Starlink`, `Sentinel-2`; null when none. Anything that shows it carries the credit "Constellation groups: CelesTrak (Dr T.S. Kelso)" |
| `primary_satellite_system_name` | string | yes | `fct__satellite_master.primary_satellite_system_name`: the satellite system the object was built for (D-047), e.g. `GPS`; null when none |
| `satellite_system_names` | array of strings | no (may be `[]`) | `fct__satellite_master.satellite_system_names`: every system, primary first, then hosted ones (e.g. `Search & Rescue (SARSAT)`, `EGNOS`) |
| `flag_space_station` | integer | no | `fct__satellite_master.flag_space_station`: 1 when the object is in CelesTrak's Space Stations group (D-043), else 0 |
| `length_m`, `diameter_m`, `span_m` | number | yes | `fct__satellite_master`: GCAT satcat `Length` (longest dimension of the main body), `Diameter` (second longest) and `Span` (largest dimension across all appendages), in metres, e.g. 12.6, 4.2 and 23.9 for the ISS Zarya module. Null when GCAT gives no size (it writes 0, e.g. for most debris; the export turns that into null so it shows as unknown, while the warehouse keeps GCAT's 0) or does not list the object (D-084) |
| `shape` | string | yes | `fct__satellite_master.shape`: GCAT satcat `Shape`, e.g. `Cyl + 2 Pan` (D-084) |
| `estimated_standard_magnitude` | number | yes | `fct__satellite_master.estimated_standard_magnitude`: how bright the object looks from 1,000 km when half lit by the Sun (phase angle 90°), estimated from `length_m` × `diameter_m` as a matt sphere of albedo 0.175 (NASA ODPO); lower is brighter; rounded to 0.1; null when GCAT gives no size (D-084) |

Schema 2 (D-047, 25 Nov 2026) replaced schema 1's `constellation` (CelesTrak's constellation or operator group, D-026)
with the three fields above; a reader that knows only schema 1 rejects the file, as the contract requires.

Schema 3 (D-067, 30 Nov 2026) changed the meaning of `orbit_class`: new edges (LEO below 127 min, not 128; GSO 23 to
25 h; GEO by GCAT's GEO/S rule; VHEO above 25 h), `HEO` became `VHEO`, and `flag_highly_elliptical` was added. The app
read schema 2 files too while the pipeline caught up (`upgrade_pre_d067`, removed after 14 days of schema 3 data);
old tracker links with `?orbit=HEO` still open `VHEO` (`OLD_ORBIT_CODES`). The app CSV `satcat_tle.csv`
column `OrbitClass` carries the same five codes.

Schema 4 (D-073, 5 Dec 2026) added `operator_group_name`, which the globe's "Colour by" reads. Nothing else changed;
the app hides the Operator choice while it is served an older file.

Schema 5 (D-084, 7 Dec 2026) added GCAT's size (`length_m`, `diameter_m`, `span_m`, `shape`) and
`estimated_standard_magnitude`, which the Passes page (roadmap 7.1) uses to rank passes by brightness; it is not shown
to users or in the list download for now (owner: "Rank only, for now"). Nothing else changed. The apparent magnitude during a pass follows from it, the range and the phase angle (formula in D-084). A
reader of an older file finds the fields absent and must cope (no estimate).

Schema 6 (D-120 as built, 24 Dec 2026; owner: "yes add today's operator") added `current_operator_group_name`, which
the tracker's Operator filter, the globe's "Colour by operator" and the Fleets operator pages read. Nothing else changed. A reader of a schema 5 file
uses `operator_group_name` in its place (`app/core/state.py` `upgrade_pre_today_operator`, `static/viewer/worker.js`),
as the app did before; to be removed 14 days after schema 6 data, as `upgrade_pre_d067` was.

**Using it in the browser.** satellite.js's `json2satrec` takes the OMM keywords in capitals. The element fields'
names are those keywords in lower case, so the browser builds the OMM record by uppercasing them (`mean_motion` →
`MEAN_MOTION`, `satcat_id` → `NORAD_CAT_ID`): a fixed rule, not a lookup table. On load the browser builds its own
columns (typed arrays) and an index by `satcat_id`, in a Web Worker. That form is rebuilt on every load and never saved.

**Size** (21 Nov 2026, 32,652 records): 23.7 MB raw, 1.70 MB Brotli, 2.44 MB gzip.

## `search` (derived by the app, D-052)

Not published by the pipeline: the app builds it at start-up from the `objects` dataset of the same run
(`app/core/search_index.py`) and serves it at `/data/search.json` like a published dataset (Brotli or gzip, ETag).
It feeds the tracker's satellite search list (`assets/07_search.js`).

- Envelope: `dataset` "search", `derived_from` "objects", and the objects dataset's `generated_at`, `run_id`,
  `attribution` and `caution` (the names come from Space-Track and GCAT); `key` `satcat_id`; `count`.
- One record per object with the objects dataset's own field names: `satcat_id`, `object_name`, `object_type`,
  `operational_status`, `launch_year`, `flag_space_station`.
- Order, which is the list's browsing order: space stations first, then payloads, then rocket bodies, debris and
  unknown objects; within each, the newest launches first, then the highest SATCAT number.

## `object_detail` (published, plan 3.4, D-054)

One record per object in `objects` (the same GP scope, so the same keys), keyed by `satcat_id`, in the same envelope.
The browser's worker fetches the whole file on the first selection and looks records up by `satcat_id` (0.72 MB
Brotli on 28 Nov 2026; D-054 measured it against a per-object route). Contract: `app/contracts/object_detail.schema.json`;
query: `pipeline/transform/analyses/app_export/app__object_detail.sql`. Field groups, all taken from
`fct__satellite_master` with their mart names:

- **Identity:** `satcat_id`, `jcat`, `object_name`, `object_id`, `satellite_program`, `satellite_program_family`,
  `constellation_plane`.
- **Organisations:** `owner_org_codes` / `owner_org_names`, `operator_name`, `operator_group_name` (schema 2, D-061:
  one name for every GCAT phase or site of the operator, e.g. "SpaceX" for "SpaceX/Seattle"),
  `current_operator_group_name` (today's operator group, as in `objects` schema 6; added in schema 2 as an additive
  field: readers fall back to `objects`' value, then `operator_group_name`, for files before it), `manufacturer_org_codes` /
  `manufacturer_org_names`, `launch_agency_org_codes` / `launch_agency_org_names` (ordered lists), and
  `owner_country_codes`.
- **Launch:** `launch_date` with `launch_datetime_precision`, `site_code`, `site_name`, `site_latitude`,
  `site_longitude`, `launch_vehicle_type`, `launch_vehicle_family`, `flight_id`.
- **Physical:** `mass_kg` (with `flag_mass_estimated`), `dry_mass_kg`, `span_m` (null where GCAT gives 0, no size:
  D-084); bus, shape, dimensions, power and
  payload are added in plan 5.1.
- **Status:** `operational_status` with `operational_status_source`, `flag_still_operating`,
  `flag_still_transmitting`, `end_operation_date` and `end_transmission_date` with their precision, `end_of_life_code`.
- **Data quality:** `object_type_source`, `launch_details_source`, `mission_details_source`,
  `flag_catalog_match_uncertain`, `flag_orbit_conflict`, `jcat_link_method`.

Also, so every panel section can name its source and date: `apoapsis`, `periapsis`, `rcs_size` (Space-Track),
`owner_country_source`, `operational_status_source`, `launch_datetime` (replacing `launch_date`) and `gcat_updated_at`
(the as-of date of the GCAT fields). Dates are ISO text with their GCAT precision (`second` ... `millennium`,
`current`, `unknown`, a trailing `?` for an uncertain date). 5.1's physical fields will be additive.

## The list download (roadmap 5.5, D-063)

`POST /download/objects.csv` is not a dataset: it is the two core datasets joined on `satcat_id` and written as CSV
for the objects a filter spec selects. Its columns are these contracts' field names, unchanged: every `objects`
field, then every `object_detail` field but the key (`current_operator_group_name`, in both, is given once, in
`object_detail`'s place, with the `objects` value). Its notes repeat the envelope's `attribution` and `caution` in
the Sources page's wording. Details: [app/README.md](../app/README.md).

## The re-entry datasets (published, plan 7.5b, D-064)

What has come down to Earth, from GCAT's Current Catalog (`fct__satellite_reentry`, `dim__reentry_status`,
`fct__satellite_launch_cohort`). GCAT data only: the attribution is "Re-entry history: GCAT (J. McDowell,
planet4589.org), CC BY 4.0" and `caution` is `null`. `run_id` is the enrichment unit's run. All three are optional
datasets (rules above), schema 1, and count **objects of GCAT's standard catalogue** (JCAT prefix `S`, the
Space-Track catalogue) **that came down on their own**, not attached to or inside another object; landings are
included and marked (`flag_landed` 1). No page reads them yet: the Explore tab is a later task.

Dates keep GCAT's precision: show only as much of a date as its `_precision` field allows (`second`, `minute`, `day`,
`month`, `year` ...; a trailing `?` marks a date GCAT is unsure of).

**`reentries_recent`** — key `jcat`. Query: `analyses/app_export/app__reentries_recent.sql`; contract:
`app/contracts/reentries_recent.schema.json`. One record per object that came down in the 12 months before GCAT's own
update time (so the same data always gives the same file). 1,366 records, 33 kB Brotli on 29 Nov 2026.

| Field | Type | Null? | Meaning |
|---|---|---|---|
| `jcat` | string | no | GCAT's catalogue identifier, e.g. `S45731`; the key |
| `satcat_id` | integer | yes | Space-Track catalogue number; null until GCAT has one for the object (63 records on 29 Nov 2026) |
| `cospar_id`, `gcat_name` | string | yes | International designator and GCAT's name |
| `sat_type_class` | string | yes | `P` payload, `R` rocket stage, `C` component, `D` debris |
| `gcat_launch_date`, `gcat_launch_date_precision` | string | yes | Launch date `%Y-%m-%d` and its GCAT precision |
| `reentry_status_code`, `reentry_status_name` | string | no | GCAT's status code and its own description: `R` Reentered, `D` Deorbited, `L` Landed, `LF` Failed landing |
| `reentry_status_interpretation` | string | no | GCAT's interpretation of the status code, verbatim from phases.html, in GCAT's shorthand (P the object it separated from, C the world it came down on, t1 and t2 the times), e.g. "Sep from P at t1, destroyed in C's atmosphere at t2 after natural decay" (D-075) |
| `flag_landed` | integer 1/0 | no | 1 when the object reached the surface |
| `flag_reentry_status_uncertain` | integer 1/0 | no | 1 when GCAT marks the fate as uncertain |
| `descent_date`, `descent_date_precision` | string | no | When it came down, `%Y-%m-%dT%H:%M:%S` UTC, and the GCAT precision |
| `days_from_launch_to_descent` | integer | yes | Whole days from launch to descent (for debris, from the parent's launch) |
| `descent_location` | string | yes | GCAT's location as written (`104W 18S?`, `POR`); null for most objects |
| `descent_longitude`, `descent_latitude` | number | yes | Degrees, east and north positive, when GCAT gives coordinates |
| `flag_descent_location_uncertain` | integer 1/0 | yes | 1 when GCAT marks the location as uncertain; null without a location |
| `current_owner_state_code` | string | yes | GCAT's code for the owner's country or body at re-entry (GCAT codes, not ISO) |
| `satellite_program`, `satellite_program_family` | string | yes | GCAT's programme (psatcat `Program`, e.g. `Starlink 2MO S1`) and its family (the leading letters, e.g. `Starlink`); for a stage, part or debris, those of the payload its GCAT Parent chain leads to; null when GCAT gives none (D-075) |

**`reentry_summary`** — key `["descent_year", "sat_type_class", "reentry_status_code"]`. Query:
`app__reentry_summary.sql`; contract: `reentry_summary.schema.json`. One record per year of descent, kind of object
and status code, with `reentry_status_name`, `reentry_status_interpretation` (D-075), `flag_landed`, `object_count` and
`median_days_from_launch_to_descent` (null when no object of the group has both dates). Behind re-entries per year by
kind, how they came down and time in orbit. 424 records, 2.7 kB Brotli. Objects without a readable descent date or
a broad type are left out.

**`reentry_launch_cohorts`** — key `["launch_decade", "sat_type_class"]`. Query: `app__reentry_launch_cohorts.sql`;
contract: `reentry_launch_cohorts.schema.json`. One record per decade of launch (its first year, e.g. `2020`) and
kind of object: `object_count`, `in_orbit_count` (GCAT gives no descent date; includes objects orbiting other bodies
and objects lost without a date), `descended_to_earth_count` (attached ones included) and `other_end_count` (another
world, exploded, lost with a date). The three add up to `object_count`. Behind share still in orbit by decade of
launch. 31 records, 0.6 kB Brotli.

## `transmitters`, `amateur_reports` and `amateur_names` (published, D-126, D-128)

Three files, because their licences differ. All are schema 1 and optional, may hold no records, cover only satellites in
`objects`, and have a null `caution`; `run_id` is the enrichment unit's run. Times are UTC, `YYYY-MM-DDTHH:MM:SS`, and
`fetched_at` is when SatTrack fetched the source.

**`transmitters`** (key `satnogs_transmitter_id`; query `app__transmitters.sql`): one record per active signal in SatNOGS DB,
the fourth recorded exception. **CC BY-SA 4.0: never add another source's field to this file.** Frequencies are in Hz, before
Doppler shift. `signal_group` is `amateur` or `other`, and `signal_group_rule` says why. `satcat_id_source` is `followed`
when SatNOGS files a new launch under a temporary number and has matched it to the satellite, which can change. Always show
`satnogs_updated_at` beside a frequency. Show `flag_frequency_violation` as "Not coordinated with the IARU" (or "Declined by
the IARU", from `satnogs_iaru_coordination`). A satellite's SatNOGS page is
`https://db.satnogs.org/satellite/<satnogs_satellite_id>`. 2,624 records on 1,409 satellites on 26 Dec 2026.

**`amateur_reports`** (key `amsat_listing_name`; query `app__amateur_reports.sql`): one record per AMSAT listing, a satellite
and mode, with its report counts over 30 days and the latest time of each kind. `latest_signal_time` is the latest of Heard,
Telemetry Only and Crew Active. Nothing about an operator is ever included. The app hides reports two days old or more.

**`amateur_names`** (key `satcat_id`; query `app__amateur_names.sql`): one record per satellite with a name operators use,
from AMSAT's listings, else CelesTrak's `amateur` group.

## `launches_upcoming` (published, D-118)

Upcoming launches from The Space Devs' Launch Library 2 (LL2), the third recorded exception to taking data only from
original publishers (D-118): one record per launch in LL2's upcoming list (the first 100, soonest first) that has not
happened (`fct__launch_upcoming`). Key `ll2_launch_id`, schema 1, optional; it may hold no records. Query:
`analyses/app_export/app__launches_upcoming.sql`; contract: `app/contracts/launches_upcoming.schema.json`. `run_id` is
the enrichment unit's run. The attribution is "Upcoming launches: Launch Library 2 (The Space Devs)", shown wherever a
launch is shown; `caution` is null. Times are UTC, `YYYY-MM-DDTHH:MM:SS`; `ll2_net` is only as exact as
`ll2_net_precision` says (LL2's codes `SEC`, `MIN`, `HR`, `DAY`, `M`, `Q1`-`Q4`, `H1`, `H2`, `FY`). `fetched_at` is
when the pipeline fetched the list, the same in every record: the app hides the list once it is 48 hours old. Launches
whose time has passed are kept in the file; the app decides what is still to come from its own clock.
`ll2_pad_latitude` and `ll2_pad_longitude` (degrees, null when LL2 gives none) were added on 27 Dec 2026 for the globes;
the schema stays 1 (additive), and files written before then lack them.

## `fcc_filings` (D-140, D-146)

Satellite filings with the US Federal Communications Commission: one record per FCC file number (`fct__fcc_application`),
from two FCC sources joined by the file number and never mixed in one field.

- **The filing system, ICFS (D-146).** Every satellite filing since 1960. Its fields keep the FCC's own names behind
  `icfs_`: `icfs_filing_type`, `icfs_applicant_name`, `icfs_applicant_frn`, `icfs_application_description`, `icfs_call_sign`,
  `icfs_sat_satellite_name`, `icfs_312_class_of_station`, `icfs_312_nature_of_service_list`, `icfs_state`,
  `icfs_last_action`, `icfs_last_action_date`, `icfs_date_filed`, `icfs_grant_date`, `icfs_term_begin`, `icfs_term_end`,
  `icfs_accepted_pn_date`, `icfs_action_pn_date`. Worked out from them by fixed rule: `fcc_request_kind`,
  `fcc_orbit_type`, `fcc_frequency_bands`. `flag_icfs_record` is 0 for a file number ICFS has not given us.
- **The notices (D-140).** For filings named in a notice since January 2026: the request in the FCC's own sentence, its
  latest outcome, and every notice that names it in `notices`, oldest first (`fct__fcc_notice_entry`). These fields are
  unchanged: they say what a notice printed. `notices` is empty for a filing no notice read so far names.

Key `fcc_file_number`, schema 1, optional; it may hold no records. Query: `analyses/app_export/app__fcc_filings.sql`;
contract: `app/contracts/fcc_filings.schema.json`. `run_id` is the enrichment unit's run. The attribution is "Satellite
filings: US Federal Communications Commission (FCC)" and "Source: FCC, International Communications Filing System (ICFS)";
`caution` is null. The FCC publishes no terms for the filing system's address (D-146).

**Changed on 31 Dec 2026 (D-146), schema kept at 1 (additive).** Added, 25 fields: the 17 `icfs_` fields above,
`fcc_request_kind`, `fcc_orbit_type`, `fcc_frequency_bands`, `fcc_satellite_count_source`, `flag_icfs_record`,
`icfs_read_at`, `flag_icfs_caught_up`, `icfs_fetched_at`. Removed or renamed: none. Loosened: `notices` may be empty,
and `fetched_at` may be null before the notices are first read. The file now also holds filings from before January
2026, which have no notice fields. Files written before then lack the new fields.

**Changed again on 31 Dec 2026 (D-151), schema kept at 1 (additive).** Added: `fcc_fleet_or_single_satellite` (`fleet`,
`single_satellite` or null) and `fcc_fleet_or_single_satellite_basis` (the fixed rule that decided). An email address or US phone
number typed into `icfs_application_description` is replaced by `[email removed]` or `[phone removed]`. Also added:
`fcc_grantee_name` (the company on a ruling's grant stamp), `fcc_latest_reissued_date` and `fcc_latest_reissued_notice_id`
(the latest decision was reissued, when, and as which document), and `fcc_replaced_by_notice_id` in each of `notices` (the
FCC rescinded this document and reissued it as that one) beside `fcc_adopted_date` (the day a ruling was made). `fcc_latest_decided_date`, `fcc_latest_outcome`,
`fcc_latest_outcome_group` and `fcc_latest_outcome_notice_id` are now also filled from a ruling's grant stamp, and never
from a replaced document. Files written before then lack the new fields.

Rules for anything that shows it:

- Put the FCC's sentence beside every figure. `fcc_satellite_count` is filled only when a notice's sentence states one
  total for a new system, in figures or in millions (`fcc_satellite_count_source`); when it is null, show the sentence and no number.
  **ICFS holds no satellite count, height or tilt**, so a filing without a notice has none: never work one out.
- Add up requests only where `flag_new_system_request` is 1. Amendments, modifications, temporary authority and transfers
  have file numbers of their own and are changes, not new fleets. Whether a filing is for
  a fleet or one satellite is `fcc_fleet_or_single_satellite` (D-151); null means nothing says, so show it as not known.
- A filing is permission asked for or given, not satellites built. No outcome does not mean pending: a ruling's outcome is
  read only from its grant stamp, which not every ruling has (a notice with
  `fcc_adopted_date` and no `fcc_outcome` is such a ruling: link it), and while `flag_fcc_caught_up` is 0 the download is still reading the year.
- `icfs_state` "Closed" is not an outcome, and `icfs_last_action` is the FCC's code, which it does not explain: show them
  as given. `icfs_grant_date`, `icfs_term_begin` and `icfs_term_end` can be older than the filing and seem to describe the
  licence it is about: never show one as the day the filing was granted.
- A reissued decision keeps its first date in `fcc_latest_decided_date`: say both ("approved 25 Nov 2026, reissued 28 Dec
  2026") and link `fcc_latest_outcome_notice_id`, the document in force.
- `icfs_applicant_name` and `icfs_application_description` are the applicant's words. There is no short company name;
  `icfs_applicant_frn` groups one company's filings.
- Say how old it is: `icfs_read_at` is when that filing was last read (every run for the newest hundred, about every 15
  days for the rest), `icfs_fetched_at` when ICFS last answered, `fetched_at` when the notices were last read. While
  `flag_icfs_caught_up` is 0 the history is still arriving and an absent filing means nothing.

A record that breaks the contract is left out alone and counted in the manifest (`records_left_out`); when more than one
in ten do, the dataset is left out.

## `launches_past` (published, D-133, D-135)

One record per launch attempt since 1957 that was meant to reach orbit (GCAT's category O) or go beyond it (D), from
`fct__launch`. Key `launch_tag`, schema 1, optional. Tests meant to fall short of orbit (N) are left out. Query:
`analyses/app_export/app__launches_past.sql`; contract: `app/contracts/launches_past.schema.json`. `run_id` is the
enrichment unit's run. Names are GCAT's own, so Long March rockets are Chang Zheng here. `launch_outcome` follows GCAT's
score: below 0.75 is a failure. `launch_failure_meaning` is GCAT's sentence with its letters n and m, which
`launch_failure_stage` and `launch_failure_burn` fill. `payloads` is filled for a failed launch or a pad explosion only,
and is null for the rest; `payload_count` is given for every launch. A GCAT height marked `?` is an estimate.

Since D-143 each record also says what the page of a launch needs: `launch_pad`; the launching organisation's full name and state (`launch_agency_full_name`,
`launch_agency_state_code`, `launch_agency_state_name`, of the first organisation where GCAT gives two); the tilt and height of the orbit it reached
(`launch_orbit_inclination_deg`, `launch_orbit_apogee_km`: the middle value of its satellites' first recorded orbits, or of its rocket stages' when it left no
satellite; null for a failure and when GCAT has no orbit; the height is null too on a path away from the Earth); and `objects_catalogued_elsewhere`, the
`jcat` of anything it carried that is numbered under another launch, such as satellites let go from the space station. The schema stays 1 (additive), and
files written before then lack them.

## `reentries_past`, `reentry_messages`, `reentry_objects` (published, D-138)

`reentries_past` holds one record per object that came down on its own, by the rule `reentry_summary` counts by, so the two agree. Key `jcat`, schema 1,
optional, at least 20,000 records. `mass_kg` is the weight without fuel where GCAT gives one. `launch_payload_names` holds the first two other payloads.

`reentry_messages` has the fields of `reentry_predictions` without the object's name and type, for every object whose latest message is under 12 months old.
Key `tip_message_id`, schema 1, optional; it may hold no records. The same `caution` applies wherever a forecast is shown.

`reentry_objects` says what each of those objects is. Key `satcat_id`, schema 1, optional. It keeps a name on the page between the day an object leaves the
element sets and the day GCAT lists its fall.

Queries: `analyses/app_export/app__<name>.sql`; contracts: `app/contracts/<name>.schema.json`.

## `reentry_predictions` (published, plan 7.5, D-076)

Space-Track's TIP (Tracking and Impact Prediction) messages: its forecasts of when and above where an object will
re-enter, several per object as the re-entry nears (`fct__reentry_prediction`). Key `tip_message_id`, schema 1,
optional (rules above); it may hold no records. Query: `analyses/app_export/app__reentry_predictions.sql`; contract:
`app/contracts/reentry_predictions.schema.json`. `run_id` is the tracking unit's run. The attribution is "Re-entry
forecasts: USSPACECOM via Space-Track.org (TIP messages)" and `caution` is Space-Track's own sentence, to be shown
wherever a forecast is shown: "In the TIP class, LAT / LON values show the location above which an object is
predicted to arrive at 10km altitude during its descent, not the predicted Earth impact location."

One record per message, for every object whose most recent message was generated in the 10 days before the newest
element-set download: all of that object's messages, so a page can show how its forecast narrowed. The record with
`flag_latest_message` 1 is the object's forecast in force. Times are UTC, `YYYY-MM-DDTHH:MM:SS`.

| Field | Type | Null | Meaning |
|---|---|---|---|
| `tip_message_id` | integer | no | Space-Track's message ID |
| `satcat_id` | integer | no | The object; joins to `objects` while it is in orbit |
| `object_name`, `object_type` | string | yes | Space-Track's name and type from the element sets; null once the object has left them |
| `message_epoch`, `message_insert_epoch` | string | yes | When the message was generated, and when it was uploaded to Space-Track |
| `predicted_decay_epoch` | string | yes | Predicted re-entry time |
| `decay_window_minutes` | integer | yes | Space-Track's "uncertainty in predicted reentry time in minutes", read as plus or minus |
| `decay_rev_number`, `decay_direction` | integer, string | yes | Orbit number, and `ascending` or `descending` at the predicted time |
| `predicted_latitude`, `predicted_longitude` | number | yes | Where the object is predicted to arrive at 10 km altitude (see `caution`). The longitude is as Space-Track gives it and can exceed 180; which way it is measured is an open point of D-076 |
| `tip_inclination` | number | yes | Orbital inclination given in the message, degrees |
| `next_report_hours` | integer | yes | Hours to Space-Track's next report |
| `flag_high_interest` | integer | yes | 1 when Space-Track marks the re-entry high interest |
| `flag_latest_message` | integer | no | 1 for the object's latest message |

## `groupings` (published, plan 3.14b)

Every constellation and satellite system SatTrack shows (D-047), for the filter rows' definition and source popovers
and the Explore pages. Key `["grouping_kind", "grouping_name"]` (a name is unique within its kind), schema 1, optional
(rules above). Query: `analyses/app_export/app__groupings.sql`, reading the mart `dim__satellite_grouping`; contract:
`app/contracts/groupings.schema.json`; reader: `app/core/groupings.py` (`load` returns `None` when the file is absent
or unreadable, so a page leaves the definition out). `run_id` is the enrichment unit's run. Attribution: "Constellation
groups: CelesTrak (Dr T.S. Kelso)", GCAT's citation (the working status) and a pointer to each record's own definition
source; `caution` is `null` (no Space-Track field). About 20 to 30 records, sorted by kind, then name.

**Definitions are only ever the publisher's.** A `manual` row (the ad-hoc seed `manual_satellite_grouping`: PlanetScope,
Sentinel-1/2/3, GOES, JPSS, NavIC, QZSS, Copernicus Sentinels, MSAS, BDSBAS) carries the operator, purpose, a ~30-word
description written from its publisher's page, and the page's name, link and a quote. A `celestrak` row (Starlink,
GPS, Galileo and the rest) has all six `definition_*` fields `null`: CelesTrak publishes the group's title only, and
SatTrack writes no definition of its own (CLAUDE.md; D-047). A dbt test holds this (`definition_only_on_manual_rows`).
`grouping_source_name` and `grouping_source_url` are never null, so every grouping can say where it comes from.

| Field | Type | Null | Meaning |
|---|---|---|---|
| `grouping_kind` | string | no | `constellation` (near-identical satellites working together) or `system` (non-identical) |
| `grouping_name` | string | no | The name the objects dataset uses in `satellite_constellation_name` / `satellite_system_names`, e.g. `Starlink`, `GPS` |
| `grouping_origin` | string | no | `celestrak` or `manual` |
| `definition_operator`, `definition_purpose` | string | yes | Who runs it and what it is for, from its publisher; null for CelesTrak rows |
| `definition_description` | string | yes | About 30 words written from the publisher's page; null for CelesTrak rows |
| `definition_source_name`, `definition_source_url`, `definition_source_quote` | string | yes | The publisher, its https page and the words quoted from it; null for CelesTrak rows |
| `grouping_source_name`, `grouping_source_url` | string | no | Who names or lists it: "CelesTrak (Dr T.S. Kelso)" and https://celestrak.org/NORAD/elements/ for CelesTrak rows, else the definition's publisher and page |
| `satellite_count` | integer | no | Objects in the GP feed it names (for a system, primary and hosted together) |
| `active_satellite_count` | integer | no | How many of those are working (`operational_status` Active, from GCAT) |
| `flag_hosted_system` | integer | no | 1 for a system carried only as a guest payload (e.g. Search & Rescue (SARSAT), MSAS); 0 for every constellation |

## `history_summary` (published, D-086)

Whole-history counts for the home page's History card: every object of GCAT's standard catalogue (JCAT prefix `S`, the
Space-Track catalogue) since 4 Oct 1957, from the lifecycle mart `fct__satellite_lifecycle` (D-086; GCAT's Current
Catalog, one row per object, whatever its end). Key `["sat_type_class", "orbit_end_kind", "flag_earth_orbit",
"flag_attached"]`, schema 1, optional (rules above). Query: `analyses/app_export/app__history_summary.sql`, reading
`fct__satellite_lifecycle`, `dim__reentry_status` and `fct__satellite_master`; contract:
`app/contracts/history_summary.schema.json`. `run_id` is the enrichment unit's run. Attribution: "Catalogue history:
GCAT (J. McDowell, planet4589.org), CC BY 4.0", "Constellation groups: CelesTrak (Dr T.S. Kelso)" (the constellation
names) and "Public orbits: USSPACECOM via Space-Track.org" (which objects the GP feed carries); `caution` is `null` (no
Space-Track field: no element set or orbit, only whether the feed has the object). 21 records, 1.7 kB Brotli on the
27 Nov 2026 GCAT files.

**What counts.** Every object of the mart except GCAT's 5 spurious entries (type `Z`, no broad type), left out as
`reentry_summary` leaves them out. Objects that came down attached to or inside another object stay in with
`flag_attached` 1, so the records add up to the catalogue; `reentry_summary`'s "came down on its own" is
`orbit_end_kind` `came_down_to_earth` with `flag_attached` 0. "In orbit" is GCAT's rule (it includes objects orbiting
the Sun, Mars or the Moon); "in Earth orbit now" is `flag_earth_orbit` 1. Objects without a launch date (72 on 27 Nov
2026) are counted and give no launch date. The home card's figures are sums of `object_count`: all records (in the
catalogue); `sat_type_class` `P` (payloads launched); `orbit_end_kind` `came_down_to_earth` (came down), `lost`
(lost); `flag_earth_orbit` 1 (in Earth orbit); `constellation_object_counts` entries named `Starlink` in `P` records
(Starlink payloads); the earliest `first_launch_date` and latest `last_launch_date` of the `P` records (the years).

**Public orbits.** A working payload in Earth orbit (`P`, `flag_earth_orbit` 1, GCAT still operating: psatcat `TOp`
`*`) has a public orbit when its JCAT is in `fct__satellite_master`, the mart with one row per object in the Space-Track
GP feed the pipeline loads (the newest element set of each object not decayed, epoch in the last 10 days), linked to
GCAT by `jcat_link_method`. The tracker shows only those, so GCAT's "working now" is larger than the tracker's count;
`working_public_orbit_counts` says by how much and whose: 17,099 working, 598 with no public orbit, 553 of them United
States (sample build: GCAT 27 Nov, GP feed 7 Dec 2026). Sums: the `breakdown` `all` entries (all working), those with
`flag_space_track_orbit` 0 (no public orbit); `owner_state` entries per owner at launch. Other records' lists are `[]`.

| Field | Type | Null | Meaning |
|---|---|---|---|
| `sat_type_class` | string | no | `P` payload, `R` rocket stage, `C` component, `D` debris (the first letter of GCAT's `Type`) |
| `orbit_end_kind` | string | no | How the object's time in orbit ended, if it has, as the mart names it: `in_orbit`, `lost` (GCAT's status "Lost"), `came_down_to_earth`, `other_end` (e.g. "Impacted Luna") |
| `flag_earth_orbit` | integer 1/0 | no | 1 when GCAT says the object is in Earth orbit now (also docked with or attached to an object that is); only `in_orbit` records can be 1 |
| `flag_attached` | integer 1/0 | no | 1 when the object came down attached to or inside another object (GCAT externality `External` or `Internal`, e.g. status `AR`); 0 otherwise, including every object that has not come down |
| `object_count` | integer | no | Number of objects |
| `first_launch_date`, `last_launch_date` | string | yes | Earliest and latest GCAT launch date (`%Y-%m-%d`, UTC) of the record's objects; null when none has one |
| `constellation_object_counts` | list | no | `{celestrak_constellation_name, object_count}` for each CelesTrak constellation among the record's objects, sorted by name; `[]` when none. The name is the mart's `satellite_program_display_name` where it comes from CelesTrak (D-086 decisions 1 and 10), so a Starlink that has come down still counts as Starlink |
| `working_public_orbit_counts` | list | no | `{breakdown, group_name, flag_space_track_orbit, object_count}` for the record's working payloads in Earth orbit: `breakdown` `all` (`group_name` `all`) or `owner_state` (`group_name` the owner at launch, `owner_state_name`, as in `history_yearly`); `flag_space_track_orbit` 1 when the object is in the Space-Track GP feed (public orbit), 0 when not (e.g. USA 37, NORAD 19976); zero counts left out, payloads without an owner State in `all` only; sorted by the first three; `[]` for every record but `P`, `in_orbit`, Earth orbit |

## `history_yearly` (published, D-086)

Yearly counts behind the History pages' Over time tabs, from the lifecycle mart `fct__satellite_lifecycle` and the
launch marts `fct__launch_event` and `dim__launch_site`. Key `["measure", "breakdown", "group_name", "object_kind", "year"]`, schema 1,
optional (rules above). Query: `analyses/app_export/app__history_yearly.sql`; contract:
`app/contracts/history_yearly.schema.json`. `run_id` is the enrichment unit's run. Attribution as `history_summary`;
`caution` is `null` (no Space-Track field); the CelesTrak credit covers the constellation and satellite system names.
About 24,200 records (64 kB Brotli) on the 27 Nov 2026 GCAT files.

**What counts.** An object enters orbit in its GCAT launch year, except debris and components with a GCAT separation
date (`SDate`), which enter at the later of launch and separation: the Fengyun 1C test's debris counts from 2007, not
from its parent's 1999 launch. It is in orbit at the end of a year from its entry year until the year before it came
down, or to now when it is in Earth orbit (`flag_earth_orbit` 1). Objects whose time in orbit ended without a date
(lost, or left Earth orbit) count in no past year; objects without a launch date (72 on 27 Nov 2026) count in no year.
Every object record names its kind (`object_kind`, from GCAT's type): `rocket_stage`, `component`, `debris`, or
`payload`; payloads in orbit at a year end are `payload_working` when GCAT says they were still operating on
31 December (end of operations `TOp` '*', or in a later year) and `payload_inactive` otherwise. `all`, `owner_state`
(owner at launch, so the USSR stays the USSR) and `orbit_class` (GCAT's `OpOrbit` in SatTrack's five classes, D-067)
cover every object; `purpose_group`, `constellation`, `satellite_system` (today's CelesTrak or manual system members'
GCAT programme family, carried back to every payload of that family, so retired GPS satellites count),
`ownership_class` (each GCAT `Class` label; a payload with two counts in both) and `operator_group` (owner at launch;
only the 30 groups with the most payloads ever) cover payloads only. Objects with no group are left out of that
breakdown only, so "others" is `all` minus the named groups. Zero counts are left out: a missing record means 0. `orbital_launches` counts the
launches `launches_past` lists (GCAT categories `O` and `D`, so launches to the Moon and beyond count too), failures included and
rockets lost or stopped before lift-off left out, once per `launch_tag` (D-143; before it, category `O` only).

| Field | Type | Null | Meaning |
|---|---|---|---|
| `measure` | string | no | `in_orbit_end_of_year`, `entered_orbit`, `came_down`, `orbital_launches` |
| `breakdown` | string | no | `all`, `owner_state`, `orbit_class`, `purpose_group`, `constellation`, `satellite_system`, `ownership_class`, `operator_group`, `launch_site`, `launch_site_country`, `launch_vehicle_brand` |
| `group_name` | string | no | `all`, or the mart's name (owner State, orbit class code, mission group, CelesTrak constellation, system, GCAT Class label, operator group, site, site country, vehicle brand) |
| `object_kind` | string | no | `payload`, `payload_working`, `payload_inactive` (in orbit at a year end only), `rocket_stage`, `component`, `debris`; `orbital_launch` for launches |
| `year` | integer | no | Calendar year, 1957 to the latest entry year |
| `object_count` | integer | no | Objects counted (launches for `orbital_launches`); at least 1 |

## `satellite_lifecycle` (published, D-086): "Full history"

Everything catalogued since 1957: one record per object of GCAT's standard catalogue (the objects of the US SATCAT),
in orbit or not, from the lifecycle mart `fct__satellite_lifecycle`, one record per mart row (the export checks the
count against the mart's row count). Key `jcat` (GCAT has not numbered a few hundred objects: `satcat_id` null),
schema 1, optional (rules above). Query: `analyses/app_export/app__satellite_lifecycle.sql`; contract:
`app/contracts/satellite_lifecycle.schema.json`. `run_id` is the enrichment unit's run. Attribution as `history_summary`
without its Space-Track line: GCAT's citation and CelesTrak's credit for the programme display names and satellite
systems; `caution` is `null` (no Space-Track field).

**Fields.** Every column of the mart but its audit fields, under the mart's names and in its order (their definitions
are the dbt docs blocks the analysis's YAML names): identity, GCAT's launch, separation, end of operations, end of
transmissions and descent dates, each with its range (`_start`, `_end`), GCAT's precision and the monthly band
(D-086 decision 2), the GCAT parent (`parent_jcat`, `parent_gcat_name`: what the object was attached to at the start
of its phase, by the parent's satcat name, e.g. `S25730` Feng Yun 1C for the 2007 test's debris; added 25 Dec 2026,
additive, schema 1 kept), `orbit_end_kind` and `flag_earth_orbit` (decisions 9 and 11), status, owner, mass, programme
(with its CelesTrak display name, decisions 1 and 10), satellite system, ownership classes and orbit category.
Dates are text: launch dates to the day (`YYYY-MM-DD`; GCAT's launch dates carry no time), every other date to the
second (`YYYY-MM-DDTHH:MM:SS`); the precision says how much of it GCAT knows.

**Owners.** Two owners per record, both GCAT's, never Space-Track's country code (the mart carries no Space-Track
field, so objects that came down have none): the owner at launch (`owner_code`, `operator_name`,
`operator_group_name`, `owner_state_code`, `owner_state_name`; GCAT satcat `Owner` and `State`) and the current owner,
or the owner when it came down (`current_owner_code`, `current_operator_group_name`, `current_owner_state_code`,
`current_owner_state_name`; GCAT currentcat `Owner` and `State`). The tracker's `owner_country` (`objects`) is
Space-Track's country code with two GCAT rules: pages label the two differently.

**Zipped CSV.** The export also writes `satellite_lifecycle.csv.zip` (the owner, 23 Dec 2026), served at
`/data/satellite_lifecycle.csv.zip` as a download: `satellite_lifecycle.csv` (the same records and fields in the same
order; a list joined with `; `, null as an empty cell), `satellite_lifecycle_definitions.csv` (`column`, `definition`,
`source`, from the dbt docs blocks the analysis's YAML names) and `README.txt` (count, run, citation). The manifest
lists it under the dataset's name; a reload that drops it is refused, and its members' CRCs are checked.

**Size and delivery.** 71,886 records on the 27 Nov 2026 GCAT files: about 139 MB of JSON, 4.1 MB gzip, 1.81 MB
Brotli (quality 9, the owner's choice of 23 Dec 2026: about 1 s against 67 s for 1.64 MB at 11), 2.3 MB zipped CSV
(31 MB of CSV). The app keeps the three files as published (8.2 MB per worker) and serves them at
`/data/satellite_lifecycle.json` and `.csv.zip`; it never parses the file, which would take about 400 MB at its peak in Python against
512 MB for the dyno's two workers. Its reload check (`app/core/data_reload.py`, `SERVED_ONLY`) reads the gzip copy as a
stream: the envelope's fields before `records` against the contract, and the records counted by `{"jcat":`, so `jcat`
stays each record's first field. Pages read `fleet_yearly` instead (below); none parses this file.

## `fleet_daily` (D-131): the Fleets pages' chart by day

`fleet_yearly`'s fleets and counting rules, by day: one record for each day one of a fleet's counts changed, with
`launched_total` and `came_down_total` (so far), `in_orbit` and `working` at the end of that day. Between two records nothing
changed, so the latest record on or before a day is that day's figure, and the last of a year equals `fleet_yearly`'s. A
date GCAT gives only to the month or year counts on its first day. Key `["fleet_kind", "fleet_name", "date"]`, schema 1,
optional: without it the chart is drawn by year. Query: `analyses/app_export/app__fleet_daily.sql`; contract:
`app/contracts/fleet_daily.schema.json`. About 45,800 records (198 kB Brotli, 6.6 MB of JSON; 28 MB at its peak to parse,
about 2 MB held) on the 24 Dec 2026 files.

## `fleet_profiles` (D-134): the fleets' full pages

One record per constellation, satellite system or operator named in `fleet_facts` or in CelesTrak's groups. Key
`["fleet_kind", "fleet_name"]`, schema 1, optional: a fleet without a record keeps the shorter page. Made by
the pipeline's last step (`pipeline/scripts/fleet_profiles_stage.py`, which runs `export_fleet_profiles.py`) from that run's
other app datasets, past element sets from the orbit history store, and GCAT's launch and model tables; contract:
`app/contracts/fleet_profiles.schema.json`. A field is `null` or empty when its input is absent. When the step fails, the pointer
keeps naming the last one published, so its `as_of` can be older than the other datasets'. 39 records, 250 kB Brotli, 3.1 MB of JSON on the 28 Dec 2026 files.

## `fleet_facts` (D-134, D-136): what operators and regulators say about the fleets

One record per fleet: what it is for, its plans, licences, deadlines and dates. Key `fleet_name`, schema 1, optional: without it the
Fleets pages keep their own figures. Every fact has `url`, `quote` and `date`; `date_is` says when the date is the day we read the page.
The envelope also has `checked_on`, `services`, `night_sky` and `source` (as the reference datasets below; `source.url` is the file's
place in private storage, not a public address). Kept by hand in the bucket, pinned in `pipeline/reference/files.json`; contract:
`app/contracts/fleet_facts.schema.json`. The weekly watch on the sources reads it at `/data/fleet_facts.json`. 39 records, 33 kB
Brotli, 155 kB of JSON on the 28 Dec 2026 file.

## `station_crews`, `station_components` and `satellite_stories` (D-156): space stations and the stories

All are schema 1 and optional: without them the pages say less, and none breaks. `caution` is `null`. Times are UTC, `YYYY-MM-DDTHH:MM:SS`.

**`station_crews`** (key `["station_satcat_id", "person_id", "launch_datetime"]`; query `app__station_crews.sql`): one record per person and
launch to a space station, any of the twelve since 1971. Crews that docked and could not go aboard are included. `landing_datetime` is `null` while the
person is in space. `flag_aboard` is only true on `people_updated_at`, the day GCAT issued its people tables: always show that day beside it.
A record that breaks the contract is left out alone. 791 records, 13 kB Brotli on GCAT's files of 25 Dec 2026.

**`station_components`** (key `["component_name", "joined_datetime"]`; query `app__station_components.sql`): one record per piece. GCAT's
auxiliary numbers are not published, because it says they may come to mean other objects. `total_mass_kg` counts fuel and what was launched
inside the piece. 130 records, 3 kB Brotli on GCAT's files of 1 Jan 2027.

**`satellite_stories`** (key `story_key`): one record per story, per list of comparisons, and one of people's names as they write them. `kind`
says which. Every field is in every record, `null` or empty where it doesn't apply, so a spacecraft that never went round the Earth has
`flag_circles_earth` 0 and no `height`. `{braces}` in the words take figures worked out from the data. `sources` name the page or dataset behind
the words; `quote` is filled only for plans that may change. Kept by hand in the bucket, pinned in `pipeline/reference/files.json`, checked
against its contract before it replaces the last good version. 16 records, 14 kB Brotli on the file of 2 Jan 2027.

## `fleet_yearly` (published, D-086): the Fleets pages' summary

Yearly payload counts per fleet, so the Fleets pages never parse Full history (the owner, 23 Dec 2026). From the
lifecycle mart; key `["fleet_kind", "fleet_name", "year"]`, schema 1, optional. Query:
`analyses/app_export/app__fleet_yearly.sql`; contract: `app/contracts/fleet_yearly.schema.json`. Attribution as
`satellite_lifecycle`; `caution` is `null`. About 33,200 records (94 kB Brotli, 5 MB of JSON; 19 MB at its peak to
parse in Python, 14 MB held) on the 27 Nov 2026 GCAT files.

`fleet_kind` is `constellation` (the mart's programme display name where CelesTrak gives it, so the groupings
dataset's constellation names, carried back through each programme), `satellite_system`
(`lifecycle_satellite_system_name`), `current_operator` (`current_operator_group_name`: GCAT's current owner, or the
owner when the payload came down; the basis the Fleets pages count operators by) or `launch_operator`
(`operator_group_name`, the owner at launch), the last two side by side for every operator group. Payloads only, by
`history_yearly`'s rules: `entered_orbit` by launch year, `came_down` by descent year (came down to Earth), and on
31 December `in_orbit_end_of_year` (in Earth orbit; lost payloads count in no past year) and `working_end_of_year`
(GCAT says still operating). A year with all four counts 0 has no record. The export tests check every count against
the Full history records counted again with plain Python.

## `debris_breakups` (published, D-125): the Space junk page's break-up notes

Catalogued debris grouped by the break-up it came from, worked out by rule from GCAT alone, for the numbered notes on
the Space junk page ("2007 · Feng Yun 1C: 3,572 pieces, 2,126 still in orbit"). From the lifecycle mart and the parent mart
`fct__satellite_parent` (GCAT `Parent` per object, with the parent's satcat name); key
`["launch_cospar_id", "separation_year"]`, schema 1, optional (rules above). Query:
`analyses/app_export/app__debris_breakups.sql`; contract: `app/contracts/debris_breakups.schema.json`. `run_id` is the
enrichment unit's run. Attribution: GCAT's citation only (no CelesTrak or Space-Track field); `caution` is `null`.
87 records (17 kB of JSON, 2 kB Brotli) on the 27 Nov 2026 GCAT files; fewer than 20 means a break.

**What counts.** Objects of GCAT's standard catalogue whose type is debris (`sat_type_class` D). Components (C) are
left out: GCAT gives that type to parts released on purpose (lens covers, adapters, the West Ford needles of
1963-014, items set loose from Salyut 7 and Mir), not to fragments of a break-up; the big break-up groups hold at most
a handful (6 beside 281 debris pieces for 1992-093 in 1992). A piece belongs to the group of its launch, the launch part of its international designator (GCAT `Piece`:
`1999-025` from `1999-025ABC`; for the old Greek-letter form, the designator without its piece number, `1961 OMI`),
and its separation year, the later of launch and GCAT's separation date (`SDate`), the entry rule `history_yearly`
uses. Only groups of at least 50 catalogued pieces are published. A launch with two break-ups in different years has
two records; two break-ups of one launch in the same year share one, named after the commoner parent.

**The parent.** `parent_jcat` is the most common GCAT `Parent` among the group's pieces (the object each was
attached to at the start of its phase; ties to the lower ID), and `parent_name` that object's GCAT satcat `Name`
(`Feng Yun 1C`, not the current catalogue's `FY-1C main debris`). When GCAT gives no usable name, `parent_name` is
the launch's COSPAR id, so every record has a label. No name comes from anywhere but GCAT; there is no hand-kept list.
`parent_owner_state` is the parent's owner State at launch (as `history_yearly`'s `owner_state`, so the USSR stays the
USSR); for a parent outside the standard catalogue, the pieces' most common owner State.

| Field | Type | Null | Meaning |
|---|---|---|---|
| `launch_cospar_id` | string | no | Launch part of the pieces' international designator, e.g. `1999-025` |
| `separation_year` | integer | no | Later of launch year and GCAT separation year, e.g. 2007 |
| `parent_jcat` | string | yes | GCAT ID of the most common parent, e.g. `S25730`; null when no piece has a parent |
| `parent_name` | string | no | GCAT satcat `Name` of the parent, else `launch_cospar_id` |
| `parent_owner_state` | string | yes | Parent's owner State at launch, e.g. `China`; null when GCAT gives none |
| `debris_pieces` | integer | no | Catalogued debris pieces in the group; at least 50 |
| `debris_pieces_in_orbit` | integer | no | Of those, pieces in Earth orbit now (`flag_earth_orbit` 1) |

## `fleet_names` (published, D-120 decision 11 as built): the Fleets pages' rename redirects

Every name each fleet has had since the history started (the first run after this dataset), so an address made from a
former name keeps working. From the mart `dim__fleet_group_name`, kept from run to run by the incremental model
`int__xsrc__fleet_group_name_history` and never deleted; key `["fleet_group_kind", "fleet_group_code",
"fleet_group_name"]`, schema 1, optional. Query: `analyses/app_export/app__fleet_names.sql`; contract:
`app/contracts/fleet_names.schema.json`; reader: `app/core/fleet_redirects.py` (`load` returns `None` when absent or
inconsistent, and nothing is redirected). Attribution: CelesTrak's credit and GCAT's citation; `caution` is `null`.
About 3,200 records (3,136 operator groups and 31 groupings on the 7 Dec 2026 warehouse).

| Field | Meaning |
|---|---|
| `fleet_group_kind` | `constellation`, `system` (pages at `/fleets/<slug>`) or `operator` (`/fleets/operator/<slug>`) |
| `fleet_group_code` | The code kept when only the name changes: `celestrak:<GROUP>` (`celestrak:sbas:<token>` for an SBAS system), `gcat:<UCode>`, `seed:<name>` |
| `fleet_group_name` | A name the fleet has had, as the app shows it and makes its slug from |
| `current_fleet_group_name` | The fleet's name in the latest run; `null` when the latest run did not see the fleet |
| `flag_current_name` | 1 for the current name, 0 for a former one |
| `first_seen_at`, `last_seen_at` | When the name was first and last seen, UTC (`YYYY-MM-DDTHH:MM:SS`) |

The app answers a former name's slug with a 301 to the current page. A live page's slug is never redirected (the fleet
that has the name now wins), a fleet with no live page has no target, and an old slug two fleets once had goes to the
most recent holder (`last_seen_at`, then the smaller code), so every redirect is one hop.

## The reference datasets: `zones`, `places`, `wmm` (published, plan 7.1, D-082 amended 8 Dec 2026)

Fixed versions of three public-domain files, for the Passes page. They are not built by dbt: each publisher's file is
pinned (version, HTTPS address naming the version, SHA-256) in `pipeline/ingestion/sattrack_ingest/config.py`
(`REFERENCE_FILES`), downloaded once by the ingest step and kept in the warehouse (`reference_data.source_file`); a
failed download or a wrong hash keeps the last good copy. The export turns each into records with the transforms in
`sattrack_ingest/reference_data.py`. All three are optional (rules above), schema 1, `caution` `null`, `run_id` the run
that downloaded the file, `attribution` the publisher's credit, e.g. "Place names: Natural Earth, 1:10m Populated
Places (simple) 5.1.2 (Public domain)". The envelope has one more field, `source`: the file the records come from.

| `source` field | Meaning |
|---|---|
| `publisher`, `title`, `version` | e.g. Natural Earth, 1:10m Populated Places (simple), 5.1.2 |
| `url`, `sha256` | Where the file was downloaded from and its SHA-256 (the export manifest lists both too) |
| `licence`, `homepage` | Public domain, and the publisher's page for the data (the credit's link) |

Field definitions are in the contracts (`app/contracts/zones.schema.json`, `places.schema.json`, `wmm.schema.json`),
from each publisher's documentation.

| Dataset | Key | Record fields | Source |
|---|---|---|---|
| `zones` | `zone` | `zone`, `place`, `country` (ISO 3166), `latitude`, `longitude` (0.01°) | IANA tzdata `zone1970.tab`, `zone.tab`, `backward` |
| `places` | `ne_id` | `ne_id`, `name`, `country` (ISO 3166 or null), `latitude`, `longitude` (0.01°, the feature's point), `population` (`pop_max`, 0 when none) | Natural Earth `ne_10m_populated_places_simple` |
| `wmm` | `["n", "m"]` | `n`, `m`, `g`, `h` (nT), `g_change`, `h_change` (nT/year); plus an envelope `model` block: `name`, `epoch`, `released`, `valid_until`, `degree` | NOAA `WMM.COF` |

## Delivery

- **Publishing:** the pipeline writes `<dataset>.json.br` and `<dataset>.json.gz` next to the CSVs in the private
  bucket's `app/` prefix, and lists them in `app/current.json`.
- **Serving:** the app loads them at start-up (checksums verified) and serves `GET /data/<dataset>.json` exactly as
  compressed:
  - the encoding follows the browser's `Accept-Encoding` preferences (RFC 9110 §12.5.3): Brotli or gzip, Brotli
    on a tie. The response is decompressed when no compressed coding is acceptable or the browser prefers
    `identity`, and `406 Not Acceptable` when all three are refused;
  - an `ETag` (the SHA-256 of the bytes sent), `Cache-Control: no-cache` and `Vary: Accept-Encoding`;
  - a repeat visit downloads nothing (304, weak comparison, `*` accepted) until a run publishes new data. The 304
    is decided before any decompression.
- **Workers:** gunicorn runs threaded workers (`--threads 8` in the Procfile). The file is larger than Heroku's 1 MB
  router buffer, so a slow download holds one thread, not a whole worker. CI's Heroku build check tests this with
  slow clients (D-012).
- **Local runs and CI:** `SATTRACK_APP_DATA_DIR` works the same way. `tests/app_data/objects.json.{br,gz}` is a
  384-record sample.

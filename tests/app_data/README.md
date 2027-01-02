# App test data

A small fixed sample of the pipeline's app files, used to run the app without AWS access:

- `satcat_tle.csv`: 341 satellites (up to 40 per status and orbit class) from the pipeline run
  `run_2026-11-15T124939Z`, in the same 29-column shape the pipeline publishes to S3. That run predates the
  OMM columns (`Epoch` ... `ObjectId`), so they were added later from each row's own `TLE1`/`TLE2` with
  `sgp4.exporter.export_omm`, rounded to the TLE's printed precision, and `Inclination` set to the TLE value
  (the export no longer rounds it). The OMM and TLE fields describe the same element set: positions from
  either agree to about 1 cm.
- `last_data_update.csv`: that run's freshness rows.
- `objects.json.br`, `objects.json.gz`: the browser's objects dataset (docs/app-data-contract.md), cut from the
  21 Nov 2026 export (`run_2026-11-21T142334Z`): the CSV sample's satellites still in the GP feed (339) plus the
  20 lowest-numbered rocket bodies and debris and the 5 lowest-numbered `UNKNOWN` objects, 384 records. Built with
  the export's own envelope, schema validation and compression. Its element sets are newer than the CSV's.
  On 23 Nov 2026 (plan 3.8) the additive `constellation` field was added to every record as `null` and the
  CelesTrak credit to the attribution: the export predates the field, so the sample carries no constellation
  values (real exports do). On 24 Nov 2026 `flag_space_station` (D-043) was added the same way, from the `stations`
  group of CelesTrak fetch run 45061938995: no sample object is in it, so it is 0 everywhere.
  On 25 Nov 2026 (D-047) the file moved to schema 2: `constellation` was replaced by `satellite_constellation_name`,
  `primary_satellite_system_name` and `satellite_system_names`, filled from a dev build of the 21 Nov warehouse with
  CelesTrak fetch run 45061938995 (32 records with a constellation, 56 with a system); nothing else changed.
  On 30 Nov 2026 (D-067) the file moved to schema 3: `orbit_class` was set to one of the five codes (LEO, MEO, GSO,
  GEO, VHEO) by the rule
  in `helper__classify_orbit_class` (written out again in `tests/app/test_orbit_classes.py`) from each record's own
  period, inclination and eccentricity, and `flag_highly_elliptical` (eccentricity 0.50 or more) was added after it
  (32 records); nothing else changed. `satcat_tle.csv`'s `OrbitClass` was set to the same codes: the objects record's
  class for the 339 satellites in it, else the class of the row's own elements (2 rows).
  On 5 Dec 2026 (D-073) the file moved to schema 4: `operator_group_name` was added after `owner_country`, copied from
  `object_detail`'s field of the same name for the same satcat_id (375 records named; null for the 4 objects with no
  detail record and the 5 whose detail has none); nothing else changed.
  On 7 Dec 2026 (D-084) the file moved to schema 5: `length_m`, `diameter_m`, `span_m`, `shape` and
  `estimated_standard_magnitude` were added at the end of each record, copied by satcat_id from a local export of the
  28 Nov 2026 warehouse rebuilt with D-084 (`run_2026-11-27T203808Z`; 380 of the 384 records found, null for the 4
  that had left the GP feed; 356 with an estimate, the rest debris and `UNKNOWN` objects GCAT gives no size for);
  nothing else changed. GCAT's 0 m sizes were then set to null (55 values), as the export now does (owner's
  decision, D-084: "Show as unknown").
  On 24 Dec 2026 (D-120 as built, today's operator) the file moved to schema 6: `current_operator_group_name` was added
  after `operator_group_name`, copied by satcat_id from `satellite_lifecycle.csv.zip` here (the lifecycle sample, a
  pipeline export: 377 of the 384 records found, null for the 7 it lacks; 41 differ from `operator_group_name`), and
  the file rebuilt with the export's own `check_envelope` and compression; nothing else changed.

- `object_detail.json.br`, `object_detail.json.gz`: the selection panel's dataset (roadmap 3.4, D-054), cut from the
  28 Nov 2026 export (`run_2026-11-27T203808Z`) for the objects sample's satcat_ids: 380 records, as 4 sample
  objects (28361, 40350, 59228, 66586) had left the GP feed by then, which keeps the panel's "no details" path
  covered. Built with the export's envelope, contract validation and compression.
  On 29 Nov 2026 (D-061) the file moved to schema 2: `operator_group_name` was added after `operator_name`, filled
  from the pipeline's own `int__xsrc__org_operator_group` built on GCAT's orgs table of 29 Nov (looked up by each
  record's first owner org code; 175 of the 380 records get a name different from `operator_name`); nothing else
  changed. On 7 Dec 2026 (D-084) `span_m` 0 (GCAT's "no size") was set to null in 18 records, as the export now
  does; the schema stays 2. On 24 Dec 2026 (D-120 as built, point 10) `current_operator_group_name` was added after
  `operator_group_name`, copied from the objects sample's field for the same satcat_id (373 records named, 35 of
  them differ from `operator_group_name`); the schema stays 2 (an additive field).

- `launches_upcoming.json.br`, `launches_upcoming.json.gz`: upcoming launches (D-118), The Space Devs' Launch Library 2
  list of 23 Dec 2026, 17:33 UTC (`/2.3.0/launches/upcoming/?limit=100&mode=normal`, one public request on the free
  tier), put through the pipeline's own ingest (`launch_library.py`), the dbt models' SQL (rendered as in
  `pipeline/ingestion/tests/test_launch_library.py`), the export query and the export's envelope check: 99 records (the
  Electron of 05:16 UTC that day had flown and was dropped). The app tests freeze the launches' clock 20 minutes after
  the fetch (`_support.launches_time`). On 27 Dec 2026 `ll2_pad_latitude` and `ll2_pad_longitude` were added after
  `ll2_pad_name`, from the same day's saved LL2 answer for the 5 launches it holds and null for the rest; the schema
  stays 1. Credit: "Upcoming launches: Launch Library 2 (The Space Devs)".

- `launches_past.json.br`, `launches_past.json.gz`: past launches (D-135), from GCAT (J. McDowell, planet4589.org, CC BY 4.0), made on 29 Dec
  2026 by the export's own query over a local build of the marts, then cut to every launch that didn't fully succeed
  since 1957 and every launch from 2022. Cut again the same way on 30 Dec 2026 to add the pad, who launched it, and the
  orbit's tilt and height (D-143; every earlier field unchanged), with the launches that left two or more of the
  `satellite_lifecycle` sample's objects, so that some launch pages have objects. Its run and time are those of the
  `launches_upcoming` sample. `history_yearly` here still counts orbital launches the old way (324 in 2025, not 329).

- `transmitters.json.br/.gz`, `amateur_reports.json.br/.gz`, `amateur_names.json.br/.gz`: satellite radio (D-126, D-128),
  cut on 27 Dec 2026 from the radio datasets of 26 Dec 2026 (SatNOGS DB and AMSAT, fetched once each and put through the
  dbt models' SQL): every record of the ten sample objects with a signal, plus the ISS, SO-50 and RS-44, which are not in
  the objects sample (the unit tests add stand-in objects for them; the app must ignore them). Every report and fetch time
  was moved back by 35 days and 4 hours, so the reports sit beside the element sets of 21 Nov 2026; nothing else changed.
  The tests freeze the radio pages' clock 20 minutes after that fetch (`_support.radio_time`). Credits: "Radio
  frequencies: SatNOGS DB (db.satnogs.org), CC BY-SA 4.0"; "Satellite status data: AMSAT, https://status.amsat.org";
  "Amateur radio satellite names: CelesTrak (Dr T.S. Kelso)".

CI's Heroku build check (`.github/scripts/heroku_build_check.sh`) starts the app with
`SATTRACK_APP_DATA_DIR` pointing here. For a local run without S3:

```bash
SATTRACK_APP_DATA_DIR=tests/app_data uv run python run_app.py
```

On 22 Dec 2026 (D-116) the launch-vehicle brand values were relabelled by the new family rule (a brand that starts
with its GCAT `LV_Family` takes the family: Thor Delta, Thor Agena, ... → Thor; Atlas Agena, Atlas Centaur, ... → Atlas;
29 brands in all, the mapping worked out from GCAT's lv.tsv and launchlog.tsv of 21 Dec 2026): `launch_vehicle_brand` in
54 `objects` records, `LaunchVehicleClass` in 18 `satcat_tle.csv` rows, and the `launch_vehicle_brand` breakdown of
`history_yearly`, whose merged groups were summed per year (24,176 records became 24,091). Nothing else changed.

The folder is in `.slugignore`, so it never ships to Heroku. The positions drift as the element sets age;
that doesn't matter for the checks.

**Sources:** orbital data (GP element sets, SATCAT) from USSPACECOM via
[Space-Track.org](https://www.space-track.org/); launch, owner and mission details from
[GCAT](https://planet4589.org/space/gcat/) (J. McDowell). Public element sets must not be used for
conjunction (collision) assessment.

The re-entry datasets (D-064, D-075): `reentry_summary` and `reentry_launch_cohorts` in full, and 120 of the
`reentries_recent` records (every record that did not simply re-enter, and an even spread of the rest), exported from a
local build of the 29 Nov 2026 GCAT warehouse with the D-075 fields (GCAT's programme and status wording). GCAT data
only (CC BY 4.0).

The re-entry forecasts (D-076, D-077): `reentry_predictions.json.br/.gz` holds 53 of the 157 TIP messages the live
site published on 5 Dec 2026 (`run_2026-12-05T170405Z`): every message of 14 of the 42 objects, no value changed,
with the export's own envelope, contract validation and compression. The 14 cover every case the pages draw: six
forecasts still open (payloads and rocket bodies, two marked high interest, one six days ahead), two past their
window and still tracked (55786, 48593), three confirmed down within two days of the export (59586, 48555, and 48596
which had already left the element sets), two confirmed down earlier (53639, 69095) and one past its window and no
longer tracked (32730). The forecast pages' clock is frozen at the file's `generated_at` in the tests
(`forecast_time()` in `tests/app/_support.py`).

`reentry_forecast_elements.json` is not a dataset the app reads: it holds the `objects` records of the same run for
the 10 of those objects still in the element sets, unchanged, so the tests can check the drawn path against the sgp4
library. The sample's own `objects` dataset (21 Nov) holds none of them, so the sample app draws the forecast maps
without a path. Space-Track data: cite USSPACECOM via Space-Track.org; not for conjunction assessment.

The Passes page's reference datasets (D-082, amended 8 Dec 2026): `zones.json.br/.gz`, `places.json.br/.gz` and
`wmm.json.br/.gz`, built on 8 Dec 2026 by the pipeline's own code (`sattrack_ingest/reference_data.py` and
`scripts/export_app_csvs.py`: transform, envelope, contract validation, compression) from the pinned publishers' files
(tzdata 2026f, Natural Earth 5.1.2, WMM2025; versions and SHA-256 in each file's `source` block), with `run_id` null.
`zones` (549 zone names) and `wmm` (90 coefficients) are whole. `places` is cut to 943 of the 7,342 places: every place
in GB, IE, DE, AU, JP, KE, IS and FJ (the countries the browser journeys visit, both sides of the antimeridian
included) and every place of a million people or more elsewhere; the records are unchanged. All three are public
domain (IANA, Natural Earth, NOAA NCEI).

`close_passes.json.br`, `close_passes.json.gz` (design rounds 19 and 22, D-097 proposed): one hour (15 Dec 2026 00:00
to 01:00 UTC) of `pipeline/scripts/screen_close_passes.py --scope all` (every pair, so the round-22 table's debris x
debris group has rows) run on the whole catalogue: each object's newest Space-Track element set as of SatTrack's 13 Dec
2026 15:18 UTC pull (from the orbit history store) with the 26 Nov 2026 export's facts. 59 passes under 1 km: 25
satellite x satellite, 18 satellite x debris or rocket body, 16 debris x debris (objects: 68 payloads, 44 debris, 6
rocket bodies), unchanged from the script's output apart from keeping the first hour. The objects are not in the
objects sample: the page reads each pass's own facts. USSPACECOM via Space-Track.org; GCAT (J. McDowell,
planet4589.org), CC BY 4.0.
- `close_pass_history_index.json.br`, `.gz` and `close_passes/history/<day>.json.br`, `.gz` (24 Dec 2026, Events >
  Close passes, past passes, D-111): five days cut from the live files of the index generated 24 Dec 2026 01:25 UTC
  (16, 18, 20, 22 and 23 Dec 2026; 23 Dec open, the rest frozen; 16 Dec from before predictions were kept). Each day
  keeps a few of its real events, chosen so every case the page words occurs (still within 1 km, now farther, no close
  approach on re-screen, found on re-screen, re-screen only, re-screen due, not re-screened) and the longest name
  (FOREST-18 MANGOSHRIKHAND); records unchanged. Each day file's `count` and `counts`, and the index's counts and
  SHA-256s and sizes, were recomputed for the cut. USSPACECOM via Space-Track.org; GCAT (J. McDowell, planet4589.org),
  CC BY 4.0; CelesTrak groups.
- `history/` (18 Dec 2026, Events > Orbit changes, D-102 and D-106): the orbit-history files the app serves at
  `/data/history/<id>.json` and `/data/recent_manoeuvres.json` (only with `SATTRACK_ORBIT_CHANGES=1`), in the
  layout the pipeline publishes under `app/history/`. Cut from a local build of the orbit-history store (Space-Track's
  yearly files plus our own capture, 1959 to 30 Nov 2026), written by `pipeline/ingestion/sattrack_ingest/
  orbit_history_products.py`: the frozen files of the 7 sample satellites that have history (10019, 10095, 55781,
  55927, 62611, 67173, 68694), and the recent-manoeuvres file as of 30 Nov 2026 23:59:59 UTC cut to the 4 records of
  those satellites; `index.json`'s file list rehashed. No recent blocks (an object without one has no days after the
  frozen files' date).

`history_summary.json.br`, `history_summary.json.gz` (20 Dec 2026, home page History card, D-086): the whole dataset
(21 records), built by the export's own `build_dataset` (envelope, contract validation, compression) from a local build
of the warehouse on the 27 Nov 2026 GCAT files (`fct__satellite_lifecycle` built 13 Dec 2026, `run_id` "manual",
`generated_at` set to that build time). That build has no `dim__reentry_status`, so a stand-in table carried its
`flag_attached` rule (GCAT externality External or Internal: codes AR, AL, AR IN, AL IN). Sums: 71,881 objects,
29,163 payloads, 35,860 came down to Earth (331 attached), 1,211 lost, 34,392 in Earth orbit, 13,052 Starlink payloads.
Rebuilt 22 Dec 2026 the same way from the same build (every earlier field unchanged) to add
`working_public_orbit_counts`, with that build's `fct__satellite_master` (7 Dec 2026, the GP feed): 17,099 working
payloads in Earth orbit, 598 of them with no public orbit (553 United States, 12 Japan, 6 France, 6 Germany), over 94
owner States; 1.7 kB Brotli. GCAT (J. McDowell, planet4589.org), CC BY 4.0; constellation names: CelesTrak (Dr T.S.
Kelso); public orbits: USSPACECOM via Space-Track.org.

`history_yearly.json.br`, `history_yearly.json.gz` (21 Dec 2026, History "Over time" tabs, D-086): the whole dataset
(24,176 records), built by the export's own `build_dataset` (envelope, contract validation, compression) from a local
build of the warehouse on the 27 Nov 2026 GCAT files (`fct__satellite_lifecycle` rebuilt 21 Dec 2026 with
`first_separation_date`, `purpose_group`, `operational_orbit_class`, `ownership_class_labels` and
`satellite_system_name`; `run_id` "manual", `generated_at` set to that build time). Checks: 34,328 objects in Earth
orbit at the end of 2026, of them 17,099 working and 3,290 inactive payloads; 4,985 pieces of debris at the end of
1994 (debris dated from its separation); 324 orbital launches in 2025; 80 GPS satellites in orbit. 64 kB Brotli. GCAT (J. McDowell, planet4589.org), CC BY 4.0; constellation
and satellite system names: CelesTrak (Dr T.S. Kelso).
On 22 Dec 2026 (D-113) the sea launch sites took the country of their operator's state, in `history_yearly`,
`objects` and `satcat_tle.csv`. The 16 `launch_site_country` "At sea" records of `history_yearly` were merged into
United States (1999-2014, Sea Launch's Kiritimati area) and China (2026, the East China Sea zone), leaving 24,160 (24,075 after the D-116 relabel)
records. The three Sea Launch satellites (satcat_id 26451, 28899, 37816; Zenit, 2000, 2005, 2011) read "United
States" in `objects` (`site_location_country`) and `satcat_tle.csv` (`LaunchSiteCountry`). Nothing else changed.

`satellite_lifecycle.json.br`, `satellite_lifecycle.json.gz` (23 Dec 2026, "Full history", D-086 decision 4): 419 of
the 71,886 records, built by the export's own `build_dataset` (envelope, contract validation, the count against the
mart) from the same local build of the warehouse as `history_summary` (`fct__satellite_lifecycle` built 21 Dec 2026 on
the 27 Nov 2026 GCAT files), then cut with the export's `check_envelope` and compression: every object of the
`objects` sample GCAT lists (377), three of each type and end (`sat_type_class` x `orbit_end_kind`, including the
spurious entries with no type), and Sputnik 1's body (S00002), Luna 2 (S00114, "Impacted Luna"), the ISS Zarya module
(S25544) and Starlink 1465 (S45731, came down). Records unchanged; `run_id` "manual", `generated_at` set to that build
time. GCAT data (CC BY 4.0) with CelesTrak's constellation and system names. 25 Dec 2026: `parent_jcat` and
`parent_gcat_name` added to every record after `first_separation_date_precision`, from the same warehouse build's
`fct__satellite_parent` (D-125), and the three files re-encoded with the export's own `check_envelope`, compression
and `build_csv_zip`; nothing else changed. 30 Dec 2026: the 15 objects of launch 2023-102 added (434 records), so that one
launch page lists more objects than fit under named lines (D-143); the zip's definitions are those of that day.

`satellite_lifecycle.csv.zip` (23 Dec 2026): the same records as `satellite_lifecycle.json.*`, written by the
export's own `build_csv_zip` (CSV, definitions from the dbt docs blocks, README). `fleet_yearly.json.br`,
`fleet_yearly.json.gz` (23 Dec 2026, the Fleets pages' summary): the whole dataset (33,225 records), built by the
export's own `build_dataset` from the same local warehouse build (`run_id` "manual", `generated_at` that build time),
so its counts cover the whole catalogue, not only the lifecycle sample's records.

`fleet_daily.json.br`, `fleet_daily.json.gz` (27 Dec 2026, the Fleets pages' daily chart, D-131): the whole dataset (45,779
records), built by the export's own `build_dataset` from the published Full history CSV of 24 Dec 2026
(`satellite_lifecycle.csv.zip`; `run_id` "manual"), so it runs about four weeks past `fleet_yearly`'s sample. GCAT (CC BY
4.0) with CelesTrak's names.

`debris_breakups.json.br`, `debris_breakups.json.gz` (25 Dec 2026, the Space junk page's break-up notes, D-125): the
whole dataset (87 records, 2 kB Brotli), built by the export's own `build_dataset` (envelope, contract validation)
and compression from a local build of the warehouse on the 27 Nov 2026 GCAT files (`fct__satellite_lifecycle` and the
new `fct__satellite_parent` built 25 Dec 2026; `run_id` "manual", `generated_at` that build time). Checks: Feng Yun 1C
(1999-025, 2007) 3,572 pieces, 2,117 in Earth orbit; Kosmos-1408 1,805; Kosmos-2251 1,722; CZ-6A Y2 Stage 2 800;
Pegasus F05 Stage 4 754; CZ-6A Y21 Stage 2 705; Iridium 33 680. GCAT (J. McDowell, planet4589.org), CC BY 4.0.

- `fleet_profiles/fleet_profiles.json.br`, `.gz`: the fleets' full pages (D-134), cut from a local export of 28 Dec 2026: GPS, OneWeb
  and SDCM whole; Starlink with every 37th satellite, the first 60 of each longer list and every launch. In a folder of its own, so
  the app loads it only where a test copies it beside the other files (`fleets_url`); the rest of the sample tests the shorter pages.

- `fleet_facts.json.br`, `.gz`: what operators and regulators say about the fleets (D-136), 5 of the 39 records (Starlink, OneWeb, GPS, SDCM
  and Kuiper) of the 28 Dec 2026 file, built by the export's own code.
- `reentries_past`, `reentry_messages`, `reentry_objects` (`.json.br`, `.json.gz`; D-138): cut on 30 Dec 2026 from an export of the
  pipeline's own warehouse with these models built: 383, 53 and 14 records, chosen to go with `reentries_recent` and `reentry_predictions`
  here, plus the named big objects. Built with the export's own envelope, contract check and compression.
- `fcc_filings.json.br`, `.gz`: 49 real US satellite filings (D-140, D-146, D-151), chosen for the page's kinds, outcomes and fleets, built on
  31 Dec 2026 by the project's own models and export query from FCC notices and filing-system answers already saved. `run_id` "sample".
  Satellite filings: US Federal Communications Commission (FCC).

`station_crews.json.br/.gz` (791 records), `station_components.json.br/.gz` (130) and `satellite_stories.json.br/.gz` (D-156): made on 2 Jan 2027
by the export's own code over a local build of the marts, from GCAT's people tables of 25 Dec 2026 and its satellite and auxiliary
catalogues of 1 Jan 2027 (J. McDowell, planet4589.org, CC BY 4.0). The first two are whole. The stories are 9 of the 16 records of the version
pinned in `pipeline/reference/files.json`: the five stations, Hubble, one famous satellite, one comparison and the spellings of names.

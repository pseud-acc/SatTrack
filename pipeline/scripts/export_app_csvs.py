"""Export the files the SatTrack app reads, from the app marts: the CSVs the Dash app loads today and the JSON
datasets the browser loads (docs/app-data-contract.md; decisions D-009 to D-012).

The queries are dbt analyses in transform/analyses/app_export/ (one per file, documented in
_app_export__analyses.yml); this script holds no query logic. For each analysis it:
  1. reads the .sql file and resolves every {{ ref('<model>') }} to that model's table in the live DB
     (it must be a mart: schema marts or marts_tracking);
  2. runs it on a read-only connection with DuckDB's own COPY ... TO csv (header, ',' delimiter, '"' quote only
     where needed, LF line ends: the old pandas export's format);
  3. checks the written file against the app's column contract (names and order) and that no cell is empty
     (the app drops any row with a missing value), and that the satellite file has at least MIN_SATELLITE_ROWS rows.
A dataset analysis (a name in DATASETS, e.g. app__objects) instead returns one row per record: the rows are
wrapped in the dataset envelope (dataset, schema, count, generated_at, run_id, key, attribution, caution, records),
every record is validated against its JSON Schema in app/contracts/, the count and the key (unique, sorted) are
checked, and the file is written pre-compressed twice: <dataset>.json.br (Brotli) and <dataset>.json.gz (gzip).
Only when every file passes are the temp files renamed over the published ones (os.replace), followed by
manifest.json (file, rows, sha256, generated_at, run id, as-of dates). On any failure nothing is replaced, so the
last good files stay in place.
A feature dataset marked `optional` (the re-entry datasets, D-064 and D-076, groupings, history_summary, history_yearly,
fleet_yearly, fleet_daily, fleet_names, debris_breakups and satellite_lifecycle) never stops the files the tracker needs: when its
marts are not in the database yet, or its records fail their checks, it alone is left out of this export, named in
the manifest's `skipped_datasets` with the reason and reported on stderr. fcc_filings (D-140, D-146), read from free text, goes one
step further (`leave_out_bad_records`): a record that breaks its contract is left out alone and counted in the manifest.
The reference datasets (zones, places, wmm: D-082, amended) come from the publishers' files the ingest step keeps in
the warehouse (sattrack_ingest/reference_data.py), not from an analysis: each is turned into records, wrapped in the
same envelope plus a `source` block (publisher, version, address, SHA-256, licence), validated against its contract and
published the same way. They are optional like the re-entry datasets; the manifest entry names the source's version
and SHA-256.

Output: DATA_DIR/app/: satcat_tle.csv, last_data_update.csv, objects.json.{br,gz}, object_detail.json.{br,gz},
reentries_recent.json.{br,gz}, reentry_summary.json.{br,gz}, reentry_launch_cohorts.json.{br,gz},
reentry_predictions.json.{br,gz}, groupings.json.{br,gz}, history_summary.json.{br,gz}, history_yearly.json.{br,gz},
fleet_yearly.json.{br,gz}, fleet_daily.json.{br,gz}, fleet_names.json.{br,gz}, debris_breakups.json.{br,gz}, satellite_lifecycle.json.{br,gz} and
satellite_lifecycle.csv.zip (the same records as a CSV with their definitions), zones.json.{br,gz}, places.json.{br,gz},
wmm.json.{br,gz}, launches_upcoming.json.{br,gz} (D-118; optional), launches_past.json.{br,gz} (D-133, D-135; optional), fcc_filings.json.{br,gz} (D-140; optional),
close_passes.json.{br,gz} (from the screen stored by scripts/screen_close_passes.py --stage, D-097;
optional), close_pass_history_index.json.{br,gz} (D-111: one record per close-pass history day, from
screen.close_pass_history_day; optional until the first day exists, then published by every run, as the app refuses
a reload that drops it), manifest.json. The history's day files themselves are written before the swap by
scripts/close_pass_history.py days (into DATA_DIR/app_close_pass_history) and uploaded by the state script.

Why read the analyses directly rather than `dbt compile`: the only Jinja allowed is ref(), which resolves to a
table in the live DB, so no dbt run (and no project-wide parse) is needed at export time. `dbt parse` still sees
the files as analyses, so they appear in the docs and lineage.

Run with the pipeline venv's Python:
  python scripts/export_app_csvs.py                       # live DB -> DATA_DIR/app/
  python scripts/export_app_csvs.py --out <dir> --db <file>
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import brotli
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ingestion"))
from sattrack_ingest import reference_data  # noqa: E402
from sattrack_ingest.citation import citation_line, with_citation  # noqa: E402
from sattrack_ingest.config import DATA_DIR, LIVE_DB, OWN_REFERENCE_FILES, REFERENCE_FILES as PUBLISHERS_FILES, connect  # noqa: E402

ANALYSES_DIR = ROOT / "transform" / "analyses" / "app_export"
ANALYSES_YML = ANALYSES_DIR / "_app_export__analyses.yml"
PREFIX = "app__"
MART_SCHEMAS = ("marts", "marts_tracking")
MIN_SATELLITE_ROWS = 1000   # the old pipeline's own sanity floor for a catalogue download
CONTRACTS_DIR = ROOT.parent / "app" / "contracts"   # JSON Schemas of the datasets (the app owns the contract)

# Carried in every dataset's header (CLAUDE.md: public outputs with Space-Track fields cite the source and keep the
# caution; GCAT is CC BY; CelesTrak's group lists are credited wherever shown, D-026).
ATTRIBUTION = [
    "Orbital data: USSPACECOM via Space-Track.org",
    "Launch, owner and mission details: GCAT (J. McDowell, planet4589.org), CC BY 4.0",
    "Constellation groups: CelesTrak (Dr T.S. Kelso)",
]
CAUTION = "Public element sets must not be used for conjunction (collision) assessment."
# The re-entry datasets hold GCAT data only (D-064): GCAT's citation, and no Space-Track caution (null).
GCAT_ATTRIBUTION = ["Re-entry history: GCAT (J. McDowell, planet4589.org), CC BY 4.0"]

# The browser datasets (D-010): analysis app__<name> -> files <name>.json.br and <name>.json.gz, validated against
# app/contracts/<name>.schema.json.
#   schema: the envelope's version (raise it when a field is renamed or changes meaning);
#   key: the field that identifies a record, or a list of fields when it takes several (D-064);
#   min_records: a sanity floor like MIN_SATELLITE_ROWS;
#   attribution, caution: the header's citation and caution (default: ATTRIBUTION and CAUTION);
#   run: whose run id the header carries, "tracking" (default) or "details" (the enrichment unit's);
#   optional: a feature dataset that is left out, not fatal, when its marts are missing or its checks fail;
#   leave_out_bad_records: leave out a record that fails the contract (up to MAX_BAD_RECORDS of them all), not the dataset;
#   rows_of: a mart the dataset has one record per row of: the record count must equal its row count;
#   brotli_quality: Brotli's quality for this dataset (default 11, the smallest file; a large file may take a faster one);
#   csv_zip: also publish <name>.csv.zip: the same records as a CSV, with their definitions (build_csv_zip).
# Re-entry forecasts (D-064, D-076): Space-Track's TIP messages. Its own caution about the location fields, verbatim
# (https://www.space-track.org/documentation).
TIP_ATTRIBUTION = ["Re-entry forecasts: USSPACECOM via Space-Track.org (TIP messages)"]
TIP_CAUTION = ("In the TIP class, LAT / LON values show the location above which an object is predicted to arrive at "
               "10km altitude during its descent, not the predicted Earth impact location.")

# The groupings dataset (3.14b) carries CelesTrak's names (credited, D-026), its definitions' own publishers (named in
# each record) and counts over the GP feed with GCAT's working status; no Space-Track field, so no caution (null).
GROUPINGS_ATTRIBUTION = [
    "Constellation groups: CelesTrak (Dr T.S. Kelso)",
    "Working status: GCAT (J. McDowell, planet4589.org), CC BY 4.0",
    "Definitions: the publisher named in each record (definition_source_name, definition_source_url)",
]

# The history_summary dataset (D-086, the home page's History card): counts over GCAT's whole catalogue, with
# CelesTrak's constellation names (credited, D-026) for the programmes the lifecycle mart gives one; no Space-Track field.
HISTORY_ATTRIBUTION = [
    "Catalogue history: GCAT (J. McDowell, planet4589.org), CC BY 4.0",
    "Constellation groups: CelesTrak (Dr T.S. Kelso)",
]
# history_summary also says which working payloads have a public orbit: whether Space-Track's GP feed carries them
# (fct__satellite_master). No Space-Track field (no element set), so still no caution, but Space-Track is credited.
HISTORY_SUMMARY_ATTRIBUTION = [
    *HISTORY_ATTRIBUTION,
    "Public orbits: USSPACECOM via Space-Track.org",
]

# The fleet_names dataset (D-120 decision 11, as built): CelesTrak's group codes and titles (credited, D-026) and GCAT's
# operator group codes and names (cited); no Space-Track field, so no caution (null).
FLEET_NAMES_ATTRIBUTION = [
    "Constellation groups: CelesTrak (Dr T.S. Kelso)",
    "Operator groups: GCAT (J. McDowell, planet4589.org), CC BY 4.0",
]

# The debris_breakups dataset (D-125): GCAT fields only (type, designator, separation date, Parent and its Name, State,
# whether in Earth orbit), so GCAT's citation alone; no CelesTrak or Space-Track field, so no caution (null).
DEBRIS_ATTRIBUTION = ["Catalogue history: GCAT (J. McDowell, planet4589.org), CC BY 4.0"]

# Upcoming launches (D-118): Launch Library 2's list, the third recorded exception to "take data only from its original
# publishers", credited wherever shown. No Space-Track field, so no caution (null).
LAUNCHES_ATTRIBUTION = ["Upcoming launches: Launch Library 2 (The Space Devs)"]
# Past launches (D-133, D-135): GCAT's launch list, with CelesTrak's constellation names; no Space-Track field.
PAST_LAUNCHES_ATTRIBUTION = ["Past launches: GCAT (J. McDowell, planet4589.org), CC BY 4.0",
                             "Constellation groups: CelesTrak (Dr T.S. Kelso)"]

# US satellite filings (D-140, D-146): the FCC's own notices and its own filing system, US government works. No Space-Track
# field, so no caution (null). The FCC publishes no terms for the filing system's address (D-146).
FCC_ATTRIBUTION = ["Satellite filings: US Federal Communications Commission (FCC)",
                   "Source: FCC, International Communications Filing System (ICFS)"]
MAX_BAD_RECORDS = 0.1   # leave_out_bad_records: more than this share failing is a break, not a few odd notices

# Radio (D-126, D-128): three datasets, one per licence. transmitters holds SatNOGS DB's data alone and keeps its CC BY-SA
# 4.0; amateur_reports is AMSAT's (CC BY 4.0, its own credit wording); amateur_names takes names from AMSAT and CelesTrak.
# No Space-Track field but the catalogue number, so no caution (null).
TRANSMITTERS_ATTRIBUTION = ["Radio frequencies: SatNOGS DB (db.satnogs.org), CC BY-SA 4.0"]
AMSAT_ATTRIBUTION = ["Satellite status data: AMSAT, https://status.amsat.org"]
AMATEUR_NAMES_ATTRIBUTION = [*AMSAT_ATTRIBUTION, "Amateur radio satellite names: CelesTrak (Dr T.S. Kelso)"]

# Space stations (D-156): GCAT's people tables and catalogues alone, so its citation; no Space-Track field, no caution.
CREWS_ATTRIBUTION = ["People in space: GCAT (J. McDowell, planet4589.org), CC BY 4.0"]
COMPONENTS_ATTRIBUTION = ["Space station pieces: GCAT (J. McDowell, planet4589.org), CC BY 4.0"]

# Everything that has come down since 1957 (D-138): GCAT's records with CelesTrak's constellation names.
PAST_REENTRIES_ATTRIBUTION = [*GCAT_ATTRIBUTION, "Constellation groups: CelesTrak (Dr T.S. Kelso)"]

REENTRY = {"schema": 1, "attribution": GCAT_ATTRIBUTION, "caution": None, "run": "details", "optional": True}
DATASETS = {
    "objects": {"schema": 6, "key": "satcat_id", "min_records": MIN_SATELLITE_ROWS},   # 2: D-047; 3: D-067; 4: D-073; 5: D-084; 6: D-120
    "object_detail": {"schema": 2, "key": "satcat_id", "min_records": MIN_SATELLITE_ROWS},   # 3.4, D-054; 2: D-061
    # Re-entry history (7.5b, D-064): GCAT only, keyed by GCAT's JCAT or by the fields of an aggregate
    "reentries_recent": {**REENTRY, "key": "jcat", "min_records": 1},
    "reentry_summary": {**REENTRY, "key": ["descent_year", "sat_type_class", "reentry_status_code"],
                        "min_records": 100},
    "reentry_launch_cohorts": {**REENTRY, "key": ["launch_decade", "sat_type_class"], "min_records": 10},
    # Re-entry forecasts (7.5, D-076): Space-Track only, keyed by its message ID, built by the tracking unit.
    # No floor: on a day without forecasts the file is published with no records, so the app shows none.
    "reentry_predictions": {"schema": 1, "key": "tip_message_id", "min_records": 0, "attribution": TIP_ATTRIBUTION,
                            "caution": TIP_CAUTION, "optional": True},
    # Everything that has come down since 1957 (D-138, the Re-entered objects page): one record per object, by
    # reentry_summary's rule. 35,630 on GCAT's 24 Dec 2026 files: fewer than 20,000 means a break.
    "reentries_past": {**REENTRY, "key": "jcat", "min_records": 20_000, "attribution": PAST_REENTRIES_ATTRIBUTION,
                       "brotli_quality": 9},
    # The re-entry forecasts of the last 12 months, for the page each re-entry keeps after its messages have left
    # reentry_predictions (D-138). Same source, credit and caution; no floor, as there.
    "reentry_messages": {"schema": 1, "key": "tip_message_id", "min_records": 0, "attribution": TIP_ATTRIBUTION,
                         "caution": TIP_CAUTION, "optional": True},
    # What each object in reentry_messages is (D-138): its name and facts before GCAT lists its fall, and after.
    "reentry_objects": {**REENTRY, "key": "satcat_id", "min_records": 0,
                        "attribution": [*PAST_REENTRIES_ATTRIBUTION, *TIP_ATTRIBUTION]},
    # Constellations and satellite systems (3.14b): one record per grouping, keyed by kind and name together, built by
    # the enrichment unit. Optional: a missing mart or a failed check leaves only this dataset out.
    "groupings": {"schema": 1, "key": ["grouping_kind", "grouping_name"], "min_records": 10,
                  "attribution": GROUPINGS_ATTRIBUTION, "caution": None, "run": "details", "optional": True},
    # Whole-history counts (D-086, home page History card): one record per broad type and end state, keyed by the four
    # fields together, from the lifecycle mart (enrichment unit), with the working payloads in Earth orbit split by
    # whether the master mart (the GP feed) has them, i.e. a public orbit. Optional: a missing mart or a failed check
    # leaves only this dataset out. About 20 records: fewer than 8 (the four types, each in and out of orbit) means a
    # break.
    "history_summary": {"schema": 1, "key": ["sat_type_class", "orbit_end_kind", "flag_earth_orbit", "flag_attached"],
                        "min_records": 8, "attribution": HISTORY_SUMMARY_ATTRIBUTION, "caution": None, "run": "details",
                        "optional": True},
    # Yearly counts since 1957 (D-086, the History pages' Over time tabs): objects in orbit at each year end (payloads
    # split working / inactive by GCAT's end of operations), objects that entered orbit and came down each year, each by
    # type; by owner at launch and orbit class for every object; for payloads by mission group, CelesTrak constellation,
    # satellite system, ownership class and the 30 biggest operator groups; and orbital launches by site, site country
    # and vehicle brand. From the lifecycle and launch marts (enrichment unit); optional. About 24,000 records: fewer
    # than 200 means a break.
    "history_yearly": {"schema": 1, "key": ["measure", "breakdown", "group_name", "object_kind", "year"],
                       "min_records": 200, "attribution": HISTORY_ATTRIBUTION, "caution": None, "run": "details",
                       "optional": True},
    # Full history, "everything catalogued since 1957" (D-086 decision 4): one record per object of GCAT's standard
    # catalogue, every column of the lifecycle mart but its audit fields, keyed by jcat, one record per mart row (checked
    # against the mart's row count). From the enrichment unit; optional. About 72,000 records (71,886 on GCAT's 27 Nov
    # 2026 files): fewer than 50,000 means a break. Large (about 139 MB of JSON): the app serves the file and never parses
    # it (app/core/data_reload.py, SERVED_ONLY). Brotli quality 9 (the owner, 23 Dec 2026): 1.81 MB in about 4 s, where
    # 11 gives 1.64 MB in about 67 s. Also published as a zipped CSV with its definitions (the owner, 23 Dec 2026).
    "satellite_lifecycle": {"schema": 1, "key": "jcat", "min_records": 50_000, "attribution": HISTORY_ATTRIBUTION,
                            "caution": None, "run": "details", "optional": True,
                            "rows_of": "fct__satellite_lifecycle", "brotli_quality": 9, "csv_zip": True},
    # Yearly payload counts per fleet (D-086, the Fleets pages; the owner, 23 Dec 2026): CelesTrak constellations,
    # satellite systems and every operator group, by GCAT's current owner and by its owner at launch side by side, so no
    # page parses the Full history file. From the lifecycle mart (enrichment unit); optional. About 33,000 records
    # (94 kB Brotli) on the 27 Nov 2026 GCAT files: fewer than 1,000 means a break.
    "fleet_yearly": {"schema": 1, "key": ["fleet_kind", "fleet_name", "year"], "min_records": 1_000,
                     "attribution": HISTORY_ATTRIBUTION, "caution": None, "run": "details", "optional": True},
    # The same fleets by day (D-131, the Fleets pages' Over time chart; the owner, 27 Dec 2026): running totals on each day
    # one changed, by fleet_yearly's rules, so a year's last record equals its fleet_yearly figures. From the lifecycle
    # mart; optional (without it the chart is by year). 45,779 records on the 24 Dec 2026 files: fewer than 1,000 means a break.
    "fleet_daily": {"schema": 1, "key": ["fleet_kind", "fleet_name", "date"], "min_records": 1_000,
                    "attribution": HISTORY_ATTRIBUTION, "caution": None, "run": "details", "optional": True},
    # Every name each constellation, satellite system and operator group has had (D-120 decision 11, as built): one
    # record per fleet code and name, kept from run to run, so the app can redirect a former name's address to the
    # current one. From the enrichment unit; optional: a missing mart or a failed check leaves only this dataset out
    # (and the app, which refuses a reload that drops a dataset it serves, keeps the last good copy). About 3,200
    # records (3,136 operator groups, 31 groupings on the 7 Dec 2026 warehouse): fewer than 10 means a break.
    "fleet_names": {"schema": 1, "key": ["fleet_group_kind", "fleet_group_code", "fleet_group_name"],
                    "min_records": 10, "attribution": FLEET_NAMES_ATTRIBUTION, "caution": None, "run": "details",
                    "optional": True},
    # Debris by break-up (D-125, the Space junk page's break-up notes): one record per launch (COSPAR launch part) and
    # separation year with at least 50 catalogued debris pieces (GCAT type D), named from GCAT's Parent field, keyed by
    # the two together. From the lifecycle and parent marts (enrichment unit); GCAT only, so its citation alone.
    # Optional: a missing mart or a failed check leaves only this dataset out. 87 records on the 27 Nov 2026 GCAT files:
    # fewer than 20 means a break.
    "debris_breakups": {"schema": 1, "key": ["launch_cospar_id", "separation_year"], "min_records": 20,
                        "attribution": DEBRIS_ATTRIBUTION, "caution": None, "run": "details", "optional": True},
    # Upcoming launches (D-118): one record per launch in Launch Library 2's upcoming list that has not happened, keyed by
    # LL2's id, built by the enrichment unit. Optional, no floor: a missing mart or a failed check leaves only this
    # dataset out, and the app then shows no launches.
    "launches_upcoming": {"schema": 1, "key": "ll2_launch_id", "min_records": 0, "attribution": LAUNCHES_ATTRIBUTION,
                          "caution": None, "run": "details", "optional": True},
    # Every orbital launch attempt since 1957 with its rocket, outcome, cause and payloads (D-133, D-135, the Launches
    # page). Optional: a missing mart or a failed check leaves only this dataset out. 7,481 records on GCAT's list of
    # 21 Dec 2026: fewer than 5,000 means a break.
    "launches_past": {"schema": 1, "key": "launch_tag", "min_records": 5_000, "attribution": PAST_LAUNCHES_ATTRIBUTION,
                      "caution": None, "run": "details", "optional": True},
    # Satellite filings with the US FCC (D-140: its notices since January 2026; D-146: its filing system, every filing), built by the enrichment unit. Optional, no floor (a first
    # run may get nothing). Read from free text: a record that breaks the contract is left out alone.
    "fcc_filings": {"schema": 1, "key": "fcc_file_number", "min_records": 0, "attribution": FCC_ATTRIBUTION,
                    "caution": None, "run": "details", "optional": True, "leave_out_bad_records": True},
    # Radio (D-126, D-128): SatNOGS DB's active signals, AMSAT's report counts and the names operators use, built by the
    # enrichment unit. Optional, no floor (a first run may get nothing): a missing mart or a failed check leaves only that
    # dataset out. 2,624 signals, 47 listings and 37 names on the 26 Dec 2026 data.
    "transmitters": {"schema": 1, "key": "satnogs_transmitter_id", "min_records": 0,
                     "attribution": TRANSMITTERS_ATTRIBUTION, "caution": None, "run": "details", "optional": True},
    "amateur_reports": {"schema": 1, "key": "amsat_listing_name", "min_records": 0, "attribution": AMSAT_ATTRIBUTION,
                        "caution": None, "run": "details", "optional": True},
    "amateur_names": {"schema": 1, "key": "satcat_id", "min_records": 0, "attribution": AMATEUR_NAMES_ATTRIBUTION,
                      "caution": None, "run": "details", "optional": True},
    # Space stations (D-156): who went to each and when, and the pieces each is made of, built by the enrichment unit.
    # Optional: a missing mart or a failed check leaves only that dataset out; one odd record is left out alone. 791 visits and
    # 130 pieces on GCAT's files of 25 Dec 2026 and 1 Jan 2027: fewer than 500 or 60 means a break.
    "station_crews": {"schema": 1, "key": ["station_satcat_id", "person_id", "launch_datetime"], "min_records": 500,
                      "attribution": CREWS_ATTRIBUTION, "caution": None, "run": "details", "optional": True,
                      "leave_out_bad_records": True},
    "station_components": {"schema": 1, "key": ["component_name", "joined_datetime"], "min_records": 60,
                           "attribution": COMPONENTS_ATTRIBUTION, "caution": None, "run": "details", "optional": True,
                           "leave_out_bad_records": True},
}

# The zipped CSV of a dataset (csv_zip): its definitions come from the dbt docs blocks its analysis's YAML names
DOCS_DIR = ROOT / "transform" / "docs"
_DOC_REF = re.compile(r"-\s+name:\s+([a-z_0-9]+)\s*\n\s+description:\s*'\{\{\s*doc\(\s*\"([a-z_0-9]+)\"\s*\)\s*\}\}'")
_DOC_BLOCK = re.compile(r"\{%\s*docs\s+([a-z_0-9]+)\s*%\}(.*?)\{%\s*enddocs\s*%\}", re.S)


# The close-pass screen (D-097): stored in the warehouse by scripts/screen_close_passes.py --stage (run_pipeline.py
# stage 4a), published here as an optional dataset: left out, alone, when there is no stored screen yet or it fails its
# contract. An old stored screen (the stage failed since) is still published: the app refuses a reload that drops a
# dataset it serves.
CLOSE_PASSES = "close_passes"
PUBLISH_CLOSE_PASSES = True   # tests of the other datasets switch it off, as they leave REFERENCE_FILES empty
# The close-pass history's index (D-111 section 6): published from the day table the history step keeps; schema 1.
HISTORY_INDEX = "close_pass_history_index"
HISTORY_INDEX_SCHEMA = 1

# The reference datasets (D-082, amended): dataset -> the envelope's schema version and the credit line's label
REFERENCE = {"zones": {"schema": 1, "label": "Time zones"}, "places": {"schema": 1, "label": "Place names"},
             "wmm": {"schema": 1, "label": "Magnetic model"},
             "fleet_facts": {"schema": 1, "label": "Fleet facts"},   # SatTrack's own files (D-136, D-156)
             "satellite_stories": {"schema": 1, "label": "Satellite stories"}}
REFERENCE_FILES = PUBLISHERS_FILES + [p for p in OWN_REFERENCE_FILES if p.dataset in REFERENCE]


def dataset_files(name: str) -> list[str]:
    """The published files of a dataset: Brotli for browsers that accept it, gzip for the rest."""
    return [f"{name}.json.br", f"{name}.json.gz"]

# The app's column contract per file: names and order the Dash app reads (SatTrack app/core/state.py and helpers).
APP_COLUMNS = {
    "satcat_tle.csv": [
        "SatCatId", "ObjectName", "LaunchYear", "OrbitalPeriod", "LaunchMass", "Inclination", "Status",
        "LaunchSiteCountry", "Owner", "UseType", "Purpose", "LaunchVehicleClass",
        "TLE1", "TLE2", "MeanMotion", "Eccentricity", "OrbitClass",
        # OMM elements (plan 1.2): with MeanMotion, Eccentricity and Inclination, a full element set
        "Epoch", "RaOfAscNode", "ArgOfPericenter", "MeanAnomaly", "Bstar", "MeanMotionDot", "MeanMotionDdot",
        "RevAtEpoch", "ElementSetNo", "EphemerisType", "ClassificationType", "ObjectId",
    ],
    "last_data_update.csv": ["Source", "Last Download", "Last Update"],
}
# Columns allowed to hold empty cells: the app never reads Last Download, and reads TLE1/TLE2 only as a fallback
# for a satellite without OMM elements (which the export never writes).
NULLABLE = {"last_data_update.csv": {"Last Download"}, "satcat_tle.csv": {"TLE1", "TLE2"}}

_REF = re.compile(r"\{\{\s*ref\(\s*'([^']+)'\s*\)\s*\}\}")
_JINJA = re.compile(r"\{\{|\{%|\{#")


class ExportError(Exception):
    pass


class MissingMart(ExportError):
    """An analysis refers to a mart that is not in the database (its unit has not built it yet)."""


def _sql_path(path: Path) -> str:
    return path.as_posix().replace("'", "''")


def load_analyses() -> dict[str, str]:
    """{csv file name or dataset name: raw SQL}, checking each analysis is documented and uses no Jinja other than
    ref()."""
    files = sorted(ANALYSES_DIR.glob(f"{PREFIX}*.sql"))
    if not files:
        raise ExportError(f"no analyses found in {ANALYSES_DIR}")
    yml = ANALYSES_YML.read_text(encoding="utf-8") if ANALYSES_YML.exists() else ""
    problems, out = [], {}
    for f in files:
        name = f.stem
        stem = name.removeprefix(PREFIX)
        output = stem if stem in DATASETS else stem + ".csv"
        sql = f.read_text(encoding="utf-8").replace("\r\n", "\n").strip()
        if not re.search(rf"-\s+name:\s+{re.escape(name)}\s*\n\s+description:\s*\S", yml):
            problems.append(f"{name}: no description in {ANALYSES_YML.name}")
        if _JINJA.search(_REF.sub("", sql)):
            problems.append(f"{name}: uses Jinja other than ref()")
        if not _REF.search(sql):
            problems.append(f"{name}: reads no model via ref()")
        if output not in APP_COLUMNS and output not in DATASETS:
            problems.append(f"{name}: {output} is not a file the app reads (no column contract or dataset)")
        out[output] = sql
    missing = (set(APP_COLUMNS) | set(DATASETS)) - set(out)
    if missing:
        problems.append(f"no analysis for {sorted(missing)}")
    if problems:
        raise ExportError("analysis rules broken:\n  " + "\n  ".join(problems))
    return out


def resolve_refs(con, sql: str) -> str:
    """Replace each ref() with the model's table in the live DB; it must exist in exactly one mart schema."""
    def table_for(m: re.Match) -> str:
        model = m.group(1)
        rows = con.execute(
            "select schema_name from duckdb_tables() where database_name = current_database() "
            "and table_name = ? and schema_name in (?, ?)", [model, *MART_SCHEMAS]).fetchall()
        if not rows:
            raise MissingMart(f"ref('{model}'): no such mart table in the database")
        if len(rows) != 1:
            raise ExportError(f"ref('{model}'): expected one mart table, found {len(rows)}")
        return f'"{rows[0][0]}"."{model}"'
    return _REF.sub(table_for, sql)


def check_file(con, path: Path, csv_name: str) -> int:
    """The written file must have the app's columns in order and no empty cell outside NULLABLE. Returns rows."""
    src = f"read_csv('{_sql_path(path)}', header = true, all_varchar = true)"
    cols = [r[0] for r in con.execute(f"select column_name from (describe select * from {src})").fetchall()]
    if cols != APP_COLUMNS[csv_name]:
        raise ExportError(f"{csv_name}: columns {cols} do not match the app's {APP_COLUMNS[csv_name]}")
    required = [c for c in cols if c not in NULLABLE.get(csv_name, set())]
    empty = " or ".join(f'"{c}" is null' for c in required)
    rows, bad = con.execute(f"select count(*), count(*) filter (where {empty}) from {src}").fetchone()
    if bad:
        raise ExportError(f"{csv_name}: {bad} rows have an empty cell (the app would drop them)")
    if csv_name == "satcat_tle.csv" and rows < MIN_SATELLITE_ROWS:
        raise ExportError(f"{csv_name}: only {rows} rows (< {MIN_SATELLITE_ROWS})")
    return rows


def check_envelope(name: str, envelope: dict, key, min_records: int) -> bytes:
    """The envelope as UTF-8 JSON, after checking it against app/contracts/<name>.schema.json, its key (one field,
    or several taken together) unique and sorted, and the count above the floor. Raises ExportError."""
    records = envelope["records"]
    schema = json.loads((CONTRACTS_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))
    errors = sorted(Draft202012Validator(schema).iter_errors(envelope), key=lambda e: list(e.absolute_path))
    if errors:
        shown = [f"{'/'.join(map(str, e.absolute_path)) or '(envelope)'}: {e.message}" for e in errors[:5]]
        raise ExportError(f"{name}: {len(errors)} contract violations, e.g.\n    " + "\n    ".join(shown))
    keys = [tuple(r[k] for k in key) if isinstance(key, list) else r[key] for r in records]
    if any(k is None or (isinstance(k, tuple) and None in k) for k in keys) or keys != sorted(set(keys)):
        raise ExportError(f"{name}: {key} is not unique and sorted")
    if len(records) < min_records:
        raise ExportError(f"{name}: only {len(records)} records (< {min_records})")
    # allow_nan=False: NaN/Infinity are not JSON; the schema's number checks already exclude them
    return json.dumps(envelope, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def build_reference(con, name: str, generated_at: str, copy_run: str | None = None) -> tuple[bytes, int, dict]:
    """A reference dataset from the warehouse's copy of its publisher's file: (envelope JSON, records, source).
    Raises MissingMart when the ingest step has not stored the file yet, ExportError when it fails its checks."""
    have = reference_data.stored(con, name)
    if have is None:
        raise MissingMart(f"{name}: no {reference_data.TABLE} row (the ingest step has not fetched it yet)")
    if reference_data.sha256(have["body"]) != have["sha256"]:
        raise ExportError(f"{name}: the stored file does not match its recorded SHA-256")
    try:
        records, extra = reference_data.records(name, have["body"])
    except Exception as exc:  # noqa: BLE001 - a file that no longer reads is left out, not fatal
        raise ExportError(f"{name}: {type(exc).__name__}: {exc}") from None
    source = {k: have[k] for k in ("publisher", "title", "version", "url", "sha256", "licence", "homepage")}
    key = reference_data.KEYS[name]
    envelope = {"dataset": name, "schema": REFERENCE[name]["schema"], "count": len(records),
                "generated_at": generated_at, "run_id": have["run_id"], "key": key,
                "attribution": [f"{REFERENCE[name]['label']}: {have['publisher']}, {have['title']} {have['version']} "
                                f"({have['licence']})"],
                "caution": None, "source": source, **extra, "records": records}
    envelope = with_citation(envelope, copy_run)
    return check_envelope(name, envelope, key, 1), len(records), source


def _screen_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("screen_close_passes", Path(__file__).with_name("screen_close_passes.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_close_passes(con, generated_at: str, copy_run: str | None = None) -> tuple[bytes, int, int]:
    """The close_passes dataset from the stored screen: (envelope JSON, records, schema version). Raises MissingMart
    when no screen is stored yet, ExportError when it fails its checks: the contract
    (app/contracts/close_passes.schema.json), the count, and the key (closest_utc, a.satcat_id, b.satcat_id) unique
    and sorted."""
    try:
        mod = _screen_module()
    except Exception as exc:  # noqa: BLE001 - e.g. numpy or sgp4 missing: the dataset alone is left out
        raise ExportError(f"{CLOSE_PASSES}: screen module not loadable: {type(exc).__name__}: {exc}") from None
    try:
        envelope = mod.stored_document(con, generated_at)
    except LookupError as exc:
        raise ExportError(f"{CLOSE_PASSES}: {exc}") from None
    if envelope is None:
        raise MissingMart(f"{CLOSE_PASSES}: no stored screen (the screen stage has not run yet)")
    envelope = with_citation(envelope, copy_run or envelope.get("run_id"))
    schema = json.loads((CONTRACTS_DIR / f"{CLOSE_PASSES}.schema.json").read_text(encoding="utf-8"))
    errors = sorted(Draft202012Validator(schema).iter_errors(envelope), key=lambda e: list(e.absolute_path))
    if errors:
        shown = [f"{'/'.join(map(str, e.absolute_path)) or '(envelope)'}: {e.message}" for e in errors[:5]]
        raise ExportError(f"{CLOSE_PASSES}: {len(errors)} contract violations, e.g.\n    " + "\n    ".join(shown))
    records = envelope["records"]
    keys = [(r["closest_utc"], r["a"]["satcat_id"], r["b"]["satcat_id"]) for r in records]
    if keys != sorted(set(keys)):
        raise ExportError(f"{CLOSE_PASSES}: (closest_utc, a.satcat_id, b.satcat_id) is not unique and sorted")
    if envelope["count"] != len(records):
        raise ExportError(f"{CLOSE_PASSES}: count {envelope['count']} but {len(records)} records")
    body = json.dumps(envelope, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    return body, len(records), envelope["schema"]


def _history_module():
    import importlib.util
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    spec = importlib.util.spec_from_file_location("close_pass_history", Path(__file__).with_name("close_pass_history.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_history_index(con, generated_at: str, run_id: str | None, copy_run: str | None = None) -> tuple[bytes, int]:
    """The close_pass_history_index dataset (D-111): every row of screen.close_pass_history_day, sorted by day.
    Raises MissingMart when there is no day table yet, ExportError when it fails its contract or key check."""
    try:
        mod = _history_module()
    except Exception as exc:  # noqa: BLE001 - e.g. numpy or sgp4 missing
        raise ExportError(f"{HISTORY_INDEX}: history module not loadable: {type(exc).__name__}: {exc}") from None
    records = mod.index_records(con)
    if records is None:
        raise MissingMart(f"{HISTORY_INDEX}: no history day table (the history step has not run yet)")
    envelope = {"dataset": HISTORY_INDEX, "schema": HISTORY_INDEX_SCHEMA, "count": len(records),
                "generated_at": generated_at, "run_id": run_id, "key": "day", "attribution": mod.scp.ATTRIBUTION,
                "caution": mod.scp.CAUTION, "records": records}
    envelope = with_citation(envelope, copy_run or run_id)
    return check_envelope(HISTORY_INDEX, envelope, "day", 0), len(records)


def drop_bad_records(name: str, records: list[dict]) -> tuple[list[dict], int]:
    """(the records valid under the contract's $defs/record, how many were left out). Raises ExportError when more than
    MAX_BAD_RECORDS of them fail: then the source or the rules broke, and the last good file is the better answer."""
    schema = json.loads((CONTRACTS_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator({"$defs": schema["$defs"], "$ref": "#/$defs/record"})
    good, problems = [], []
    for record in records:
        error = next(validator.iter_errors(record), None)
        if error is None:
            good.append(record)
        else:
            problems.append(f"{'/'.join(map(str, error.absolute_path)) or '(record)'}: {error.message[:200]}")
    if len(problems) > MAX_BAD_RECORDS * len(records):
        raise ExportError(f"{name}: {len(problems)} of {len(records)} records break the contract, e.g. {problems[0]}")
    if problems:
        print(f"app export: {name}: {len(problems)} of {len(records)} records left out, e.g. {problems[0]}", file=sys.stderr)
    return good, len(problems)


def query_records(con, sql: str, name: str) -> list[dict]:
    """A dataset analysis's rows as records, after checking (rows_of) one record per row of its mart."""
    spec = DATASETS[name]
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    records = [dict(zip(cols, row)) for row in cur.fetchall()]
    if spec.get("rows_of"):
        mart = resolve_refs(con, "{{ ref('" + spec["rows_of"] + "') }}")
        (mart_rows,) = con.execute(f"select count(*) from {mart}").fetchone()
        if mart_rows != len(records):
            raise ExportError(f"{name}: {len(records)} records but {spec['rows_of']} has {mart_rows} rows")
    return records


def column_definitions(name: str) -> list[tuple[str, str, str]]:
    """(column, definition, source) for each column of analysis app__<name>, in the YAML's order, from the dbt docs
    block its description names (transform/docs). Raises ExportError when a column has none."""
    yml = ANALYSES_YML.read_text(encoding="utf-8").replace("\r\n", "\n")
    start = yml.index(f"- name: {PREFIX}{name}\n")
    nxt = re.search(r"\n  - name: ", yml[start + 1:])
    entry = yml[start:start + 1 + nxt.start()] if nxt else yml[start:]
    blocks = {}
    for f in sorted(DOCS_DIR.rglob("*.md")):
        for block, text in _DOC_BLOCK.findall(f.read_text(encoding="utf-8").replace("\r\n", "\n")):
            blocks[block] = text.strip()
    out = []
    for column, block in _DOC_REF.findall(entry):
        if block not in blocks:
            raise ExportError(f"{name}: no docs block {block} for column {column}")
        text = blocks[block]
        definition, _, source = text.rpartition("\n\nSource:")
        out.append((column, " ".join((definition or text).split()), source.strip() if definition else ""))
    return out


def _csv_value(value) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "; ".join(str(v) for v in value)
    return str(value)


def build_csv_zip(name: str, records: list[dict], envelope_head: dict) -> bytes:
    """<name>.csv.zip: <name>.csv (the dataset's records, the same fields in the same order; a list joined with '; ',
    null as an empty cell), <name>_definitions.csv (column, definition, source, from the dbt docs blocks) and README.txt
    (the dataset, its count, run and citation). Deterministic for the same records and generated_at."""
    columns = list(records[0]) if records else []
    definitions = column_definitions(name)
    if [c for c, _, _ in definitions] != columns:
        raise ExportError(f"{name}: the definitions' columns do not match the records' fields")
    data = io.StringIO(newline="")
    writer = csv.writer(data, lineterminator="\n")
    writer.writerow(columns)
    for r in records:
        writer.writerow([_csv_value(r[c]) for c in columns])
    defs = io.StringIO(newline="")
    writer = csv.writer(defs, lineterminator="\n")
    writer.writerow(["column", "definition", "source"])
    writer.writerows(definitions)
    readme = "\n".join([
        f"{name}.csv: {envelope_head['count']} records, one per object, keyed by {envelope_head['key']}.",
        f"Generated {envelope_head['generated_at']} by pipeline run {envelope_head['run_id']} (SatTrack, sattrackapp.com).",
        f"Column definitions: {name}_definitions.csv. The same records as JSON: /data/{name}.json.",
        "", "Sources:", *envelope_head["attribution"], "",
        *(["Cite as:", envelope_head["citation"], ""] if envelope_head.get("citation") else [])])
    when = datetime.fromisoformat(envelope_head["generated_at"]).timetuple()[:6]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        for member, text in ((f"{name}.csv", data.getvalue()), (f"{name}_definitions.csv", defs.getvalue()),
                             ("README.txt", readme)):
            info = zipfile.ZipInfo(member, date_time=when)
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, text.encode("utf-8"), compresslevel=9)
    return out.getvalue()


def build_dataset(con, sql: str, name: str, run_id: str | None, generated_at: str,
                  records: list[dict] | None = None, copy_run: str | None = None) -> tuple[bytes, int]:
    """Run a dataset analysis (or take its records, already queried by query_records) and return (the envelope as
    UTF-8 JSON, record count) after checking it against the contract: every record valid under
    app/contracts/<name>.schema.json, the key (one field, or several taken together) unique and sorted, the count above
    the dataset's floor, and (rows_of) one record per row of its mart. Raises ExportError with the first few
    problems. `copy_run`: the publishing run, whose dated address the citation names (default `run_id`)."""
    spec = DATASETS[name]
    if records is None:
        records = query_records(con, sql, name)
    envelope = {
        "dataset": name,
        "schema": spec["schema"],
        "count": len(records),
        "generated_at": generated_at,
        "run_id": run_id,
        "key": spec["key"],
        "attribution": spec.get("attribution", ATTRIBUTION),
        "caution": spec.get("caution", CAUTION),
        "records": records,
    }
    envelope = with_citation(envelope, copy_run or run_id)
    return check_envelope(name, envelope, spec["key"], spec["min_records"]), len(records)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _iso(ts) -> str | None:
    return ts.isoformat() if ts else None


def export(out_dir: Path, db: Path, copy_run_id: str | None = None) -> Path:
    """Write the app files into out_dir. `copy_run_id`: the pipeline run publishing them (run_pipeline.py passes its
    own run id), whose dated addresses the datasets' citations name (D-122); default the tracking build's run."""
    analyses = load_analyses()
    out_dir.mkdir(parents=True, exist_ok=True)
    temps: dict[str, Path] = {}
    files = []
    skipped = []
    try:
        generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with connect(db, read_only=True) as con:
            # Positions come from the tracking mart, details from the enrichment mart (see app__satcat_tle.sql);
            # each is reported with the run that built it, so a held enrichment unit shows as an older details run.
            tracking = resolve_refs(con, "{{ ref('fct__gp_elements') }}")
            details = resolve_refs(con, "{{ ref('fct__satellite_master') }}")
            pos = con.execute(f"""
                select
                    max(_loaded_at) as positions_as_of
                    , max(inserted_by) as run_id
                    , max(inserted_date_time) as built_at
                from {tracking}
            """).fetchone()
            det = con.execute(f"""
                select
                    max(gcat_updated_at) as gcat_updated_at
                    , max(inserted_by) as run_id
                    , max(inserted_date_time) as built_at
                from {details}
            """).fetchone()
            copy_run = copy_run_id or pos[1]
            for output, raw in analyses.items():
                analysis = f"transform/analyses/app_export/{PREFIX}{output.removesuffix('.csv')}.sql"
                spec = DATASETS.get(output, {})
                try:
                    sql = resolve_refs(con, raw)
                    zipped, left_out = None, 0
                    if output in DATASETS:
                        run_id = det[1] if spec.get("run") == "details" else pos[1]
                        records = query_records(con, sql, output)
                        if spec.get("leave_out_bad_records"):
                            records, left_out = drop_bad_records(output, records)
                        body, rows = build_dataset(con, sql, output, run_id, generated_at, records=records,
                                                   copy_run=copy_run)
                        if spec.get("csv_zip"):
                            zipped = build_csv_zip(output, records, {
                                "count": rows, "key": spec["key"], "generated_at": generated_at, "run_id": run_id,
                                "attribution": spec.get("attribution", ATTRIBUTION),
                                "citation": citation_line(output, copy_run, generated_at,
                                                          spec.get("attribution", ATTRIBUTION),
                                                          spec.get("caution", CAUTION))})
                        del records
                except ExportError as exc:
                    if not spec.get("optional"):
                        raise
                    # a feature dataset never holds back the tracker's files: left out of this export, and said so
                    reason = "marts not built yet" if isinstance(exc, MissingMart) else "failed its checks"
                    skipped.append({"dataset": output, "reason": reason, "detail": str(exc)[:500]})
                    print(f"app export: {output} left out ({reason}): {exc}", file=sys.stderr)
                    continue
                if output in DATASETS:
                    encoded = {f"{output}.json.br": brotli.compress(body, quality=spec.get("brotli_quality", 11),
                                                                    lgwin=24),
                               f"{output}.json.gz": gzip.compress(body, compresslevel=9, mtime=0)}
                    if zipped is not None:
                        encoded[f"{output}.csv.zip"] = zipped
                    for file_name, data in encoded.items():
                        tmp = out_dir / f".{file_name}.tmp"
                        temps[file_name] = tmp
                        tmp.write_bytes(data)
                        files.append({"file": file_name, "rows": rows, "sha256": sha256(tmp), "dataset": output,
                                      "schema": DATASETS[output]["schema"], "analysis": analysis,
                                      **({"records_left_out": left_out} if left_out else {})})
                    continue
                tmp = out_dir / f".{output}.tmp"
                temps[output] = tmp
                con.execute(f"copy ({sql}) to '{_sql_path(tmp)}' "
                            "(format csv, header true, delimiter ',', quote '\"', new_line '\\n')")
                rows = check_file(con, tmp, output)
                files.append({"file": output, "rows": rows, "sha256": sha256(tmp), "analysis": analysis})
            # the reference datasets (D-082, amended): optional, from the publishers' files kept in the warehouse
            for pin in REFERENCE_FILES:
                name = pin.dataset
                try:
                    body, rows, source = build_reference(con, name, generated_at, copy_run)
                except ExportError as exc:
                    reason = "not fetched yet" if isinstance(exc, MissingMart) else "failed its checks"
                    skipped.append({"dataset": name, "reason": reason, "detail": str(exc)[:500]})
                    print(f"app export: {name} left out ({reason}): {exc}", file=sys.stderr)
                    continue
                encoded = {f"{name}.json.br": brotli.compress(body, quality=11, lgwin=24),
                           f"{name}.json.gz": gzip.compress(body, compresslevel=9, mtime=0)}
                for file_name, data in encoded.items():
                    tmp = out_dir / f".{file_name}.tmp"
                    temps[file_name] = tmp
                    tmp.write_bytes(data)
                    files.append({"file": file_name, "rows": rows, "sha256": sha256(tmp), "dataset": name,
                                  "schema": REFERENCE[name]["schema"], "source_version": source["version"],
                                  "source_sha256": source["sha256"], "source_url": source["url"]})
            # the close-pass screen (D-097): optional, from the screen the pipeline stored in the warehouse
            close = None
            if PUBLISH_CLOSE_PASSES:
                try:
                    close = build_close_passes(con, generated_at, copy_run)
                except ExportError as exc:
                    reason = "no stored screen" if isinstance(exc, MissingMart) else "failed its checks"
                    skipped.append({"dataset": CLOSE_PASSES, "reason": reason, "detail": str(exc)[:500]})
                    print(f"app export: {CLOSE_PASSES} left out ({reason}): {exc}", file=sys.stderr)
            if close is not None:
                body, rows, schema_version = close
                encoded = {f"{CLOSE_PASSES}.json.br": brotli.compress(body, quality=11, lgwin=24),
                           f"{CLOSE_PASSES}.json.gz": gzip.compress(body, compresslevel=9, mtime=0)}
                for file_name, data in encoded.items():
                    tmp = out_dir / f".{file_name}.tmp"
                    temps[file_name] = tmp
                    tmp.write_bytes(data)
                    files.append({"file": file_name, "rows": rows, "sha256": sha256(tmp), "dataset": CLOSE_PASSES,
                                  "schema": schema_version, "source": "scripts/screen_close_passes.py"})
            # the close-pass history's index (D-111): optional until the day table exists; then every run publishes it
            if PUBLISH_CLOSE_PASSES:
                try:
                    body, rows = build_history_index(con, generated_at, pos[1], copy_run)
                except ExportError as exc:
                    reason = "no history yet" if isinstance(exc, MissingMart) else "failed its checks"
                    skipped.append({"dataset": HISTORY_INDEX, "reason": reason, "detail": str(exc)[:500]})
                    print(f"app export: {HISTORY_INDEX} left out ({reason}): {exc}", file=sys.stderr)
                else:
                    encoded = {f"{HISTORY_INDEX}.json.br": brotli.compress(body, quality=11, lgwin=24),
                               f"{HISTORY_INDEX}.json.gz": gzip.compress(body, compresslevel=9, mtime=0)}
                    for file_name, data in encoded.items():
                        tmp = out_dir / f".{file_name}.tmp"
                        temps[file_name] = tmp
                        tmp.write_bytes(data)
                        files.append({"file": file_name, "rows": rows, "sha256": sha256(tmp), "dataset": HISTORY_INDEX,
                                      "schema": HISTORY_INDEX_SCHEMA, "source": "scripts/close_pass_history.py"})
        manifest = {
            "generated_at": generated_at,
            "source_db": db.name,
            "run_id": pos[1],
            # D-122: the run whose dated addresses the datasets' citations name; the publish step writes the copies
            # at those addresses (infra/state/sattrack_state.py)
            "copy_run_id": copy_run,
            "mart_built_at": _iso(pos[2]),
            "positions_as_of": _iso(pos[0]),
            "details_run_id": det[1],
            "details_built_at": _iso(det[2]),
            "gcat_updated_at": _iso(det[0]),
            "skipped_datasets": skipped,
            "files": files,
        }
        mtmp = out_dir / ".manifest.json.tmp"
        temps["manifest.json"] = mtmp
        mtmp.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        # every file passed: publish (the CSVs and datasets first, then the manifest that describes them)
        for name, tmp in temps.items():
            os.replace(tmp, out_dir / name)
        temps.clear()
        return out_dir
    finally:
        for tmp in temps.values():   # failure: drop temp files, keep the last good published ones
            tmp.unlink(missing_ok=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=DATA_DIR / "app", help="output directory (default DATA_DIR/app)")
    ap.add_argument("--db", type=Path, default=LIVE_DB, help="DuckDB file to read, read-only (default the live DB)")
    ap.add_argument("--run-id", default=None, help="the pipeline run publishing these files (run_pipeline.py passes "
                                                   "its own): the datasets' citations name its dated addresses (D-122)")
    args = ap.parse_args()
    try:
        print(f"app export: {export(args.out, args.db, args.run_id)}")
        return 0
    except Exception as exc:  # noqa: BLE001 - reported; the last good files are kept
        print(f"app export: FAILED - {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

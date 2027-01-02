"""Integration tests: the app export (scripts/export_app_csvs.py running transform/analyses/app_export/*.sql) on a
small fixture warehouse, and the health page's data dates (scripts/build_health_page.py).

The fixture reproduces 18 Nov 2026: the enrichment mart (fct__satellite_master) is an older build, from a run
whose enrichment unit was later held, holding stale TLE lines; the tracking mart (fct__gp_elements) is from the
current run. The app must get positions and "Last updated" from tracking and the descriptive fields from
enrichment. Expected values are written out here, not computed with the code under test.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import importlib.util
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import brotli
import duckdb
import pytest

PIPELINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PIPELINE / "ingestion"))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, PIPELINE / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


export_app_csvs = _load("export_app_csvs")
build_health_page = _load("build_health_page")
from sattrack_ingest import reference_data  # noqa: E402
from sattrack_ingest.config import RunContext  # noqa: E402

import _reference_files as ref_files  # noqa: E402

# Hand-edited, ISS-like TLE lines (catalogue 25544) at two epochs: the stale set sits in the enrichment mart, the
# fresh one in tracking. They are not real element sets (checksums not valid); the export copies them as text.
# The tracking mart's OMM element columns (gp_row) hold the fresh set's values; the export takes the numbers from
# those columns, never from the TLE text.
STALE = ("1 25544U 98067A   26320.50000000  .00016717  00000-0  10270-3 0  9990",
         "2 25544  51.6400 208.9163 0006317  69.9862  25.2906 15.49000000 10001")
FRESH = ("1 25544U 98067A   26322.13000000  .00016717  00000-0  10270-3 0  9991",
         "2 25544  51.6416 247.4627 0006703 130.5360 325.0288 15.50103472 10002")
OTHER = ("1 20580U 90037B   26322.10000000  .00000600  00000-0  29000-4 0  9993",
         "2 20580  28.4700 120.0000 0002500 100.0000 260.0000 15.10000000 10003")

ENRICH_RUN, ENRICH_BUILT = "run_2026-11-16T234648Z", datetime(2026, 11, 16, 23, 47, 29)
TRACK_RUN, TRACK_BUILT = "run_2026-11-18T031752Z", datetime(2026, 11, 18, 3, 18, 9)
GP_LOADED = datetime(2026, 11, 18, 3, 17, 52)
GCAT_UPDATED = datetime(2026, 11, 15, 10, 18, 40)

MASTER_COLS = ("satcat_id, object_name, object_type, flag_in_orbit, operational_status, launch_year, owner_country, "
               "site_location_country, ownership_class_labels, mission_category_labels, launch_vehicle_brand, "
               "orbit_class, flag_highly_elliptical, orbital_period, inclination, mass_kg, tle_line_1, tle_line_2, positions_as_of, "
               "gcat_updated_at, satellite_constellation_name, primary_satellite_system_name, satellite_system_names, "
               "flag_space_station, inserted_by, inserted_date_time, "
               # the object_detail dataset's columns (D-054), ISS-like by default
               "jcat, jcat_link_method, object_type_source, operational_status_source, flag_still_operating, flag_still_transmitting, end_operation_date, end_operation_date_precision, end_transmission_date, end_transmission_date_precision, end_of_life_code, flag_orbit_conflict, owner_country_codes, owner_country_source, owner_org_codes, owner_org_names, operator_name, operator_group_name, current_operator_group_name, manufacturer_org_codes, manufacturer_org_names, launch_agency_org_codes, launch_agency_org_names, launch_datetime, launch_datetime_precision, launch_details_source, flag_catalog_match_uncertain, site_code, site_name, site_latitude, site_longitude, launch_vehicle_type, launch_vehicle_family, flight_id, satellite_program, satellite_program_family, constellation_plane, mission_details_source, apoapsis, periapsis, rcs_size, flag_mass_estimated, dry_mass_kg, span_m, "
               # GCAT's size and the brightness estimated from it (D-084), the ISS Zarya module's by default
               "length_m, diameter_m, shape, estimated_standard_magnitude")


def master_row(satcat_id, **kw):
    row = dict(satcat_id=satcat_id, object_name=f"SAT {satcat_id}", object_type="PAYLOAD", flag_in_orbit=1,
               operational_status="Active", launch_year=1998, owner_country="United States",
               site_location_country="Kazakhstan", ownership_class_labels=["Government", "Civil"],
               mission_category_labels=["Space Science", "Technology"], launch_vehicle_brand="Proton",
               orbit_class="LEO", flag_highly_elliptical=0, orbital_period=92.9, inclination=51.64, mass_kg=420000.0,
               tle_line_1=STALE[0], tle_line_2=STALE[1], positions_as_of=datetime(2026, 11, 16, 23, 46, 48),
               gcat_updated_at=GCAT_UPDATED, satellite_constellation_name=None,
               primary_satellite_system_name=None, satellite_system_names=[], flag_space_station=0, inserted_by=ENRICH_RUN,
               inserted_date_time=ENRICH_BUILT, jcat="S25544", jcat_link_method="s_norad", object_type_source="spacetrack", operational_status_source="gcat_psatcat", flag_still_operating=1, flag_still_transmitting=1, end_operation_date=None, end_operation_date_precision="current", end_transmission_date=None, end_transmission_date_precision="current", end_of_life_code=None, flag_orbit_conflict=0, owner_country_codes=["US", "RU"], owner_country_source="iso_exact", owner_org_codes=["NASA", "RKA"], owner_org_names=["NASA", "Roskosmos"], operator_name="NASA", operator_group_name="NASA", current_operator_group_name="NASA", manufacturer_org_codes=["KHRU"], manufacturer_org_names=["Khrunichev"], launch_agency_org_codes=["RVSN"], launch_agency_org_names=["Strategic Rocket Forces"], launch_datetime=datetime(1998, 11, 20, 6, 40), launch_datetime_precision="minute", launch_details_source="own", flag_catalog_match_uncertain=0, site_code="NIIP-5", site_name="Baikonur", site_latitude=45.92, site_longitude=63.342, launch_vehicle_type="Proton-K", launch_vehicle_family="Proton", flight_id="1998-067", satellite_program="ISS", satellite_program_family="ISS", constellation_plane=None, mission_details_source="own", apoapsis=423.8, periapsis=416.1, rcs_size="LARGE", flag_mass_estimated=0, dry_mass_kg=None, span_m=109.0,
               length_m=12.6, diameter_m=4.2, shape="Cyl + 2 Pan", estimated_standard_magnitude=3.8)
    row.update(kw)
    return row


GP_COLS = ("satcat_id, object_id, object_name, object_type, epoch, mean_motion, eccentricity, inclination, "
           "ra_of_asc_node, arg_of_pericenter, mean_anomaly, bstar, mean_motion_dot, mean_motion_ddot, rev_at_epoch, "
           "element_set_no, ephemeris_type, classification_type, orbital_period, tle_line_1, tle_line_2, _loaded_at, "
           "inserted_by, inserted_date_time")


def gp_row(satcat_id, tle=FRESH, period=92.88, **kw):
    """The fresh ISS-like set as OMM fields (epoch 26322.13000000 = 18 Nov 2026 03:07:12)."""
    row = dict(satcat_id=satcat_id, object_id="1998-067A", object_name=f"GP {satcat_id}", object_type="PAYLOAD",
               epoch=datetime(2026, 11, 18, 3, 7, 12),
               mean_motion=15.50103472, eccentricity=0.0006703, inclination=51.6416, ra_of_asc_node=247.4627,
               arg_of_pericenter=130.536, mean_anomaly=325.0288, bstar=0.0001027, mean_motion_dot=0.00016717,
               mean_motion_ddot=0.0, rev_at_epoch=1000, element_set_no=999, ephemeris_type=0,
               classification_type="U", orbital_period=period, tle_line_1=tle[0], tle_line_2=tle[1],
               _loaded_at=GP_LOADED, inserted_by=TRACK_RUN, inserted_date_time=TRACK_BUILT)
    row.update(kw)
    return row


# The re-entry marts (D-064), as the three re-entry analyses read them. GCAT_UPDATED (15 Nov 2026) is the "now" the
# recent dataset counts 12 months back from.
REENTRY_COLS = ("jcat, satcat_id, flag_standard_catalogue, cospar_id, gcat_name, sat_type, sat_type_class, gcat_launch_date, "
                "gcat_launch_date_precision, reentry_status_code, flag_reentry_status_uncertain, descent_date, "
                "descent_date_precision, days_from_launch_to_descent, descent_location, descent_longitude, "
                "descent_latitude, flag_descent_location_uncertain, current_owner_state_code, satellite_program, "
                "satellite_program_family, gcat_updated_at")
# GCAT's interpretations, verbatim from phases.html (as dim__reentry_status carries them)
R_INTERP = "Sep from P at t1, destroyed in C's atmosphere at t2 after natural decay"
L_INTERP = "Sep from P at t1, landed or splashed down on C's surface at t2"
STATUSES = [("R", "Reentered", R_INTERP, 0, 0),
            ("D", "Deorbited", "Sep from P at t1, destroyed in C's atmosphere at t2 via active deorbit maneuver", 0, 0),
            ("L", "Landed", L_INTERP, 0, 1), ("AR", "Reentered attached", "Attached to P from t1 to t2 when P reentered", 1, 0)]
COHORTS = [(2010, "P", 10, 6, 3, 1), (2020, "D", 4, 1, 3, 0), (2020, "P", 50, 45, 5, 0)]


def reentry_row(jcat, **kw):
    """A payload that re-entered on 1 Sep 2026, 100 days after launch, with a Space-Track number and no location."""
    row = dict(jcat=jcat, satcat_id=int(jcat[1:]), flag_standard_catalogue=1, cospar_id="2026-100A",
               gcat_name=f"Sat {jcat}", sat_type="P", sat_type_class="P", gcat_launch_date=datetime(2026, 5, 24),
               gcat_launch_date_precision="day", reentry_status_code="R", flag_reentry_status_uncertain=0,
               descent_date=datetime(2026, 9, 1), descent_date_precision="day", days_from_launch_to_descent=100,
               descent_location=None, descent_longitude=None, descent_latitude=None,
               flag_descent_location_uncertain=None, current_owner_state_code="US", satellite_program="Starlink 2MO S1",
               satellite_program_family="Starlink", gcat_updated_at=GCAT_UPDATED)
    row.update(kw)
    return row


# How each object is built and which launch it left on (D-138), as reentries_past and reentry_objects read it
BUILD_TYPES = {"jcat": "varchar", "launch_tag": "varchar", "manufacturer_code": "varchar", "bus": "varchar", "dry_mass_kg": "double",
               "length_m": "double", "diameter_m": "double", "span_m": "double", "shape": "varchar", "canonical_perigee_km": "double",
               "canonical_apogee_km": "double", "canonical_inclination_deg": "double"}


def add_build_mart(con, builds: list[dict]) -> None:
    con.execute("create table marts.fct__satellite_build (" + ", ".join(f"{c} {t}" for c, t in BUILD_TYPES.items()) + ")")
    for r in builds:
        con.execute(f"insert into marts.fct__satellite_build values ({', '.join('?' * len(BUILD_TYPES))})", [r.get(c) for c in BUILD_TYPES])


def add_reentry_marts(con, reentries: list[dict]) -> None:
    con.execute("""create table marts.fct__satellite_reentry (jcat varchar, satcat_id integer,
        flag_standard_catalogue integer, cospar_id varchar, gcat_name varchar, sat_type varchar, sat_type_class varchar,
        gcat_launch_date timestamp, gcat_launch_date_precision varchar, reentry_status_code varchar,
        flag_reentry_status_uncertain integer, descent_date timestamp, descent_date_precision varchar,
        days_from_launch_to_descent integer, descent_location varchar, descent_longitude double,
        descent_latitude double, flag_descent_location_uncertain integer, current_owner_state_code varchar,
        satellite_program varchar, satellite_program_family varchar, gcat_updated_at timestamp)""")
    cols = [c.strip() for c in REENTRY_COLS.split(",")]
    for r in reentries:
        con.execute(f"insert into marts.fct__satellite_reentry ({REENTRY_COLS}) values ({', '.join('?' * len(cols))})",
                    [r[c] for c in cols])
    con.execute("""create table marts.dim__reentry_status (reentry_status_code varchar, reentry_status_name varchar,
        reentry_status_interpretation varchar, flag_attached integer, flag_landed integer)""")
    con.executemany("insert into marts.dim__reentry_status values (?, ?, ?, ?, ?)", STATUSES)
    con.execute("""create table marts.fct__satellite_launch_cohort (launch_decade integer, sat_type_class varchar,
        object_count integer, in_orbit_count integer, descended_to_earth_count integer, other_end_count integer)""")
    con.executemany("insert into marts.fct__satellite_launch_cohort values (?, ?, ?, ?, ?, ?)", COHORTS)


# The forecast mart (D-076), as the reentry_predictions analysis reads it. GP_LOADED (18 Nov 2026 03:17) is the "now"
# the dataset counts 10 days back from.
PREDICTION_COLS = ("tip_message_id, satcat_id, message_epoch, message_insert_epoch, predicted_decay_epoch, "
                   "decay_window_minutes, decay_rev_number, decay_direction, predicted_latitude, predicted_longitude, "
                   "tip_inclination, next_report_hours, flag_high_interest, flag_latest_message")


def prediction_row(tip_message_id, satcat_id=40589, **kw):
    """Space-Track's example message 5143 for object 40589, moved to the day before GP_LOADED."""
    row = dict(tip_message_id=tip_message_id, satcat_id=satcat_id, message_epoch=datetime(2026, 11, 17, 16, 52),
               message_insert_epoch=datetime(2026, 11, 17, 16, 58, 3), predicted_decay_epoch=datetime(2026, 11, 17, 19, 2),
               decay_window_minutes=120, decay_rev_number=129, decay_direction="descending", predicted_latitude=34.3,
               predicted_longitude=10.3, tip_inclination=51.6, next_report_hours=0, flag_high_interest=1,
               flag_latest_message=1)
    row.update(kw)
    return row


def add_prediction_mart(con, predictions: list[dict]) -> None:
    con.execute("""create table marts_tracking.fct__reentry_prediction (tip_message_id integer, satcat_id integer,
        message_epoch timestamp, message_insert_epoch timestamp, predicted_decay_epoch timestamp,
        decay_window_minutes integer, decay_rev_number integer, decay_direction varchar, predicted_latitude double,
        predicted_longitude double, tip_inclination double, next_report_hours integer, flag_high_interest integer,
        flag_latest_message integer)""")
    cols = [c.strip() for c in PREDICTION_COLS.split(",")]
    for r in predictions:
        con.execute(f"insert into marts_tracking.fct__reentry_prediction ({PREDICTION_COLS}) "
                    f"values ({', '.join('?' * len(cols))})", [r[c] for c in cols])


# The groupings mart (roadmap 3.14b), as the groupings analysis reads it: a CelesTrak constellation (no definition:
# CelesTrak publishes the group title only) and a manual system with its publisher's details, from the seed.
GROUPING_COLS = ("grouping_kind, grouping_name, grouping_origin, definition_operator, definition_purpose, "
                 "definition_description, definition_source_name, definition_source_url, definition_source_quote, "
                 "grouping_source_name, grouping_source_url, satellite_count, active_satellite_count, flag_hosted_system")
GOES_URL = "https://www.nesdis.noaa.gov/our-satellites/currently-flying/geostationary-satellites"


def grouping_row(grouping_kind="constellation", grouping_name="Starlink", **kw):
    """A CelesTrak grouping by default; manual=True-style details are passed as keywords."""
    row = dict(grouping_kind=grouping_kind, grouping_name=grouping_name, grouping_origin="celestrak",
               definition_operator=None, definition_purpose=None, definition_description=None,
               definition_source_name=None, definition_source_url=None, definition_source_quote=None,
               grouping_source_name="CelesTrak (Dr T.S. Kelso)",
               grouping_source_url="https://celestrak.org/NORAD/elements/", satellite_count=9000,
               active_satellite_count=8800, flag_hosted_system=0)
    row.update(kw)
    return row


GOES = grouping_row("system", "GOES", grouping_origin="manual", definition_operator="NOAA",
                    definition_purpose="Weather", definition_description="NOAA's Geostationary Operational "
                    "Environmental Satellites, which NASA builds and launches and NOAA operates.",
                    definition_source_name="NOAA NESDIS; NASA", definition_source_url=GOES_URL,
                    definition_source_quote="NASA builds and launches the satellites for NOAA, which operates them",
                    grouping_source_name="NOAA NESDIS; NASA", grouping_source_url=GOES_URL, satellite_count=20,
                    active_satellite_count=4)
GROUPINGS = [grouping_row(), GOES]


def add_grouping_mart(con, groupings: list[dict]) -> None:
    con.execute("""create table marts.dim__satellite_grouping (grouping_kind varchar, grouping_name varchar,
        grouping_origin varchar, definition_operator varchar, definition_purpose varchar,
        definition_description varchar, definition_source_name varchar, definition_source_url varchar,
        definition_source_quote varchar, grouping_source_name varchar, grouping_source_url varchar,
        satellite_count integer, active_satellite_count integer, flag_hosted_system integer)""")
    cols = [c.strip() for c in GROUPING_COLS.split(",")]
    for r in groupings:
        con.execute(f"insert into marts.dim__satellite_grouping ({GROUPING_COLS}) values ({', '.join('?' * len(cols))})",
                    [r[c] for c in cols])


# The fleet names mart (D-120 decision 11, as built): every name each fleet has had, by the code its publisher keeps.
# GPS was renamed once (a former name and the current one); SpaceX has had one name.
FLEET_NAME_COLS = ("fleet_group_kind, fleet_group_code, fleet_group_name, current_fleet_group_name, flag_current_name, "
                   "first_seen_at, first_seen_run_id, last_seen_at, last_seen_run_id")


def fleet_name_row(kind="system", code="celestrak:gps-ops", name="GPS", current="GPS", first=datetime(2026, 12, 24, 1),
                   last=datetime(2026, 12, 24, 7)):
    return dict(fleet_group_kind=kind, fleet_group_code=code, fleet_group_name=name, current_fleet_group_name=current,
                flag_current_name=int(name == current), first_seen_at=first,
                first_seen_run_id="run_" + first.strftime("%Y-%m-%dT%H%M%SZ"), last_seen_at=last,
                last_seen_run_id="run_" + last.strftime("%Y-%m-%dT%H%M%SZ"))


FLEET_NAMES = [
    fleet_name_row(name="NAVSTAR GPS", current="GPS", last=datetime(2026, 12, 24, 1)),
    fleet_name_row(),
    fleet_name_row("operator", "gcat:SPX", "SpaceX", "SpaceX"),
]


def add_fleet_name_mart(con, rows: list[dict]) -> None:
    con.execute("""create table marts.dim__fleet_group_name (fleet_group_kind varchar, fleet_group_code varchar,
        fleet_group_name varchar, current_fleet_group_name varchar, flag_current_name integer, first_seen_at timestamp,
        first_seen_run_id varchar, last_seen_at timestamp, last_seen_run_id varchar, inserted_date_time timestamp,
        inserted_by varchar)""")
    cols = [c.strip() for c in FLEET_NAME_COLS.split(",")]
    for r in rows:
        con.execute(f"insert into marts.dim__fleet_group_name ({FLEET_NAME_COLS}) values ({', '.join('?' * len(cols))})",
                    [r[c] for c in cols])


# The lifecycle mart (D-086), every column, as fct__satellite_lifecycle builds it: one row per standard-catalogue
# object. history_summary and history_yearly read a few columns, satellite_lifecycle all of them.
LIFECYCLE_TYPES = {
    "jcat": "varchar", "satcat_id": "integer", "cospar_id": "varchar", "gcat_name": "varchar", "sat_type": "varchar",
    "sat_type_class": "varchar", "gcat_launch_date": "timestamp", "gcat_launch_date_start": "timestamp",
    "gcat_launch_date_end": "timestamp", "gcat_launch_date_precision": "varchar",
    "gcat_launch_date_month_band": "varchar", "first_separation_date": "timestamp",
    "first_separation_date_precision": "varchar", "parent_jcat": "varchar", "parent_gcat_name": "varchar",
    "flag_still_operating": "integer", "end_operation_date": "timestamp",
    "end_operation_date_start": "timestamp", "end_operation_date_end": "timestamp",
    "end_operation_date_precision": "varchar", "end_operation_date_month_band": "varchar",
    "flag_still_transmitting": "integer", "end_transmission_date": "timestamp",
    "end_transmission_date_start": "timestamp", "end_transmission_date_end": "timestamp",
    "end_transmission_date_precision": "varchar", "end_transmission_date_month_band": "varchar",
    "operational_status": "varchar", "flag_gcat_in_orbit": "integer", "descent_date": "timestamp",
    "descent_date_start": "timestamp", "descent_date_end": "timestamp", "descent_date_precision": "varchar",
    "descent_date_month_band": "varchar", "orbit_end_kind": "varchar", "flag_earth_orbit": "integer",
    "reentry_status_code": "varchar", "current_status": "varchar", "owner_code": "varchar", "operator_name": "varchar",
    "operator_group_name": "varchar", "owner_state_code": "varchar", "owner_state_name": "varchar",
    "flag_owner_state_is_org": "integer", "current_owner_code": "varchar", "current_operator_group_name": "varchar",
    "current_owner_state_code": "varchar", "current_owner_state_name": "varchar",
    "flag_current_owner_state_is_org": "integer", "mass_kg": "double", "flag_mass_estimated": "integer",
    "satellite_program": "varchar", "purpose_group": "varchar", "satellite_program_family": "varchar",
    "satellite_program_display_name": "varchar", "satellite_program_display_name_source": "varchar",
    "mission_details_source": "varchar", "lifecycle_satellite_system_name": "varchar",
    "ownership_class_labels": "varchar[]", "orbit_regime": "varchar", "operational_orbit_class": "varchar",
    "gcat_updated_at": "timestamp", "inserted_date_time": "timestamp", "inserted_by": "varchar",
}


def lifecycle_row(jcat, sat_type_class="P", launch=datetime(2020, 1, 29), end="in_orbit", earth=1, status=None,
                  name=None, name_source=None, separation=None, descent=None, owner=None, purpose=None, regime=None,
                  operating=None, op_end=None, operator=None, classes=None, system=None, **other):
    """operating: GCAT still operating (TOp '*'); payloads default to 1 unless op_end (end of operations) is given.
    other: any further mart column by name (the rest are null, or the mart's not-null defaults below)."""
    if operating is None:
        operating = 1 if sat_type_class == "P" and op_end is None else 0
    row = dict.fromkeys(LIFECYCLE_TYPES)
    row.update(sat_type=sat_type_class or "Z", gcat_launch_date_month_band="month_known" if launch else "no_date",
               end_operation_date_month_band="no_date", end_transmission_date_month_band="no_date",
               flag_gcat_in_orbit=1 if end in ("in_orbit", "lost") else 0,
               descent_date_month_band="month_known" if descent else "no_date",
               current_status="In Earth orbit" if earth else "Reentered Earth atmosphere",
               mission_details_source="own", gcat_updated_at=GCAT_UPDATED, inserted_by=ENRICH_RUN,
               inserted_date_time=ENRICH_BUILT)
    row.update(jcat=jcat, sat_type_class=sat_type_class, gcat_launch_date=launch, orbit_end_kind=end,
               flag_earth_orbit=earth, reentry_status_code=status, satellite_program_display_name=name,
               satellite_program_display_name_source=name_source, first_separation_date=separation,
               descent_date=descent, owner_state_name=owner, purpose_group=purpose, operational_orbit_class=regime,
               flag_still_operating=operating, end_operation_date=op_end, operator_group_name=operator,
               ownership_class_labels=classes or [], lifecycle_satellite_system_name=system)
    unknown = set(other) - set(LIFECYCLE_TYPES) - set(PARENT_TYPES)
    assert not unknown, f"not a lifecycle or parent mart column: {unknown}"
    row.update(other)
    return row


# The parent mart (D-125), every column but the audit fields: one row per GCAT object with its GCAT Parent, built here
# from the lifecycle rows' parent_jcat / parent_gcat_name (null unless a row gives them), which Full history also
# carries (the same intermediate feeds both marts).
PARENT_TYPES = {"parent_ref": "varchar", "parent_jcat": "varchar", "parent_gcat_name": "varchar"}


LIFECYCLE = [lifecycle_row("S25544", launch=datetime(1998, 11, 20), name="ISS", name_source="gcat_family",
                           current_operator_group_name="NASA JSC")]


def add_lifecycle_mart(con, lifecycle: list[dict]) -> None:
    con.execute("create table marts.fct__satellite_lifecycle ("
                + ", ".join(f"{c} {t}" for c, t in LIFECYCLE_TYPES.items()) + ")")
    cols = list(LIFECYCLE_TYPES)
    for r in lifecycle:
        con.execute(f"insert into marts.fct__satellite_lifecycle ({', '.join(cols)}) values ({', '.join('?' * len(cols))})",
                    [r[c] for c in cols])
    con.execute("create table marts.fct__satellite_parent (jcat varchar, sat_type_class varchar, "
                + ", ".join(f"{c} {t}" for c, t in PARENT_TYPES.items()) + ", inserted_date_time timestamp, "
                "inserted_by varchar)")
    for r in lifecycle:
        con.execute("insert into marts.fct__satellite_parent values (?, ?, ?, ?, ?, ?, ?)",
                    [r["jcat"], r["sat_type_class"], r.get("parent_jcat"), r.get("parent_jcat"),
                     r.get("parent_gcat_name"), ENRICH_BUILT, ENRICH_RUN])


# The launch marts, as the history_yearly analysis reads them: launch events (one per payload of a launch) and sites.
LAUNCH_COLS = "launch_tag, launch_datetime, launch_category, site_code, launch_vehicle_brand"
SITES = [dict(site_code="TTMTR", site_display_name="Baikonur", site_location_country="Kazakhstan"),
         dict(site_code="AFETR", site_display_name="Cape Canaveral", site_location_country="United States"),
         # A sea site takes the country of its operator's state (D-113): Sea Launch's Kiritimati area, GCAT Parent BOSL.
         dict(site_code="KLA", site_display_name="Kirimati", site_location_country="United States")]


def launch_row(tag, when, category="O", site="AFETR", brand="Falcon"):
    return dict(launch_tag=tag, launch_datetime=when, launch_category=category, site_code=site,
                launch_vehicle_brand=brand)


LAUNCHES = [launch_row("1998-067", datetime(1998, 11, 20), site="TTMTR", brand="Proton")]


def add_launch_marts(con, launches: list[dict]) -> None:
    con.execute("""create table marts.fct__launch_event (launch_tag varchar, launch_datetime timestamp,
        launch_category varchar, site_code varchar, launch_vehicle_brand varchar, jcat varchar, gcat_name varchar,
        pre_launch_name varchar, current_owner_code varchar)""")
    con.execute("""create table marts.dim__launch_site (site_code varchar, site_display_name varchar,
        site_location_country varchar, site_latitude double, site_longitude double)""")
    for r in launches:
        con.execute(f"insert into marts.fct__launch_event ({LAUNCH_COLS}) values (?, ?, ?, ?, ?)",
                    [r[c.strip()] for c in LAUNCH_COLS.split(",")])
    for r in SITES:
        con.execute("insert into marts.dim__launch_site values (?, ?, ?, 28.5, -80.6)",
                    [r["site_code"], r["site_display_name"], r["site_location_country"]])


# The launch list's marts (D-133), as the launches_past analysis reads them: Proton with Zarya, a success; Falcon 9's
# Starlink launch of July 2024, whose satellites reached an orbit too low to stay in; and Vulcan's of November 2026.
PAST_TYPES = {"launch_tag": "varchar", "launch_datetime": "timestamp", "launch_datetime_precision": "varchar",
              "launch_vehicle_type": "varchar", "launch_vehicle_brand": "varchar", "launch_vehicle_variant": "varchar", "launch_vehicle_generic_name": "varchar",
              "launch_vehicle_family": "varchar", "launch_vehicle_length_m": "double", "launch_vehicle_diameter_m": "double",
              "launch_vehicle_min_stage": "integer", "launch_vehicle_max_stage": "integer", "launch_flight_name": "varchar",
              "launch_mission_name": "varchar", "site_code": "varchar", "launch_pad": "varchar", "launch_agency_code": "varchar",
              "launch_category": "varchar", "launch_outcome": "varchar", "launch_success_fraction": "double",
              "launch_failure_type": "varchar", "launch_failure_meaning": "varchar", "launch_failure_stage": "integer",
              "launch_failure_burn": "integer", "flag_failure_cause_uncertain": "integer", "insertion_apogee_km": "double",
              "insertion_apogee_flag": "varchar", "launch_notes": "varchar"}


def past_row(tag, when, rocket="Falcon 9", **kw):
    row = dict.fromkeys(PAST_TYPES)
    row.update(launch_tag=tag, launch_datetime=when, launch_datetime_precision="second", launch_vehicle_type=rocket, launch_vehicle_brand=rocket,
               launch_vehicle_generic_name=rocket, launch_vehicle_family=rocket, launch_vehicle_length_m=68.4,
               launch_vehicle_diameter_m=3.65, launch_vehicle_min_stage=1, launch_vehicle_max_stage=2, site_code="AFETR",
               launch_agency_code="SPX", launch_category="O", launch_outcome="Success", launch_success_fraction=1.0,
               flag_failure_cause_uncertain=0)
    row.update(kw)
    return row


PAST = {"launches": [past_row("1998-067", datetime(1998, 11, 20, 6, 40), rocket="Proton-K", site_code="TTMTR")],
        "payloads": [("1998-067", "S25544", "Zarya", None, "NASA")], "failed": [], "orgs": [("NASA", "NASA", "National Aeronautics and Space Administration", "US"), ("SPX", "SpaceX", "SpaceX", "US"),
                 ("US", "USA", "United States of America", "US")]}


def add_past_marts(con, past: dict) -> None:
    con.execute("create table marts.fct__launch (" + ", ".join(f"{c} {t}" for c, t in PAST_TYPES.items()) + ")")
    for r in past["launches"]:
        con.execute(f"insert into marts.fct__launch values ({', '.join('?' * len(PAST_TYPES))})", [r[c] for c in PAST_TYPES])
    con.execute("""create table marts.fct__launch_failed_payload (launch_tag varchar, jcat varchar, sat_type varchar,
        gcat_name varchar, pre_launch_name varchar, owner_code varchar)""")
    for r in past["failed"]:
        con.execute("insert into marts.fct__launch_failed_payload values (?, ?, ?, ?, ?, ?)", list(r))
    con.execute("create table marts.dim__org (org_code varchar, org_display_name varchar, org_display_full_name varchar, org_state_code varchar)")
    for r in past["orgs"]:
        con.execute("insert into marts.dim__org values (?, ?, ?, ?)", list(r))
    # the launch log's payloads: a launch event row of the launch where there is one, else a row of its own, with no
    # launch category, so history_yearly's counts stay as they are
    for tag, *payload in past["payloads"]:
        if con.execute("select 1 from marts.fct__launch_event where launch_tag = ? and jcat is null", [tag]).fetchone():
            con.execute("""update marts.fct__launch_event set jcat = ?, gcat_name = ?, pre_launch_name = ?, current_owner_code = ?
                where launch_tag = ? and jcat is null""", [*payload, tag])
        else:
            con.execute("""insert into marts.fct__launch_event (launch_tag, jcat, gcat_name, pre_launch_name, current_owner_code)
                values (?, ?, ?, ?, ?)""", [tag, *payload])


# The upcoming-launches mart (D-118), as the launches_upcoming analysis reads it: Launch Library 2's Starlink Group 15-21
# of 23 Dec 2026, fetched at 17:33 UTC.
UPCOMING_COLS = ("ll2_launch_id, ll2_launch_name, ll2_net, ll2_net_precision, ll2_window_start, ll2_window_end, "
                 "ll2_status_code, ll2_status_name, ll2_launch_provider_name, ll2_rocket_full_name, ll2_mission_name, "
                 "ll2_mission_type, ll2_orbit_name, ll2_orbit_code, ll2_pad_name, "
                 "ll2_pad_latitude, ll2_pad_longitude, ll2_location_name, ll2_country_name, "
                 "ll2_country_code, ll2_last_updated, flag_payload_announced, flag_date_confirmed, _loaded_at")


def upcoming_row(**kw):
    row = dict(ll2_launch_id="3cdb9dee-b5cb-406c-bbd1-06a219930fb7", ll2_launch_name="Falcon 9 Block 5 | Starlink Group 15-21",
               ll2_net=datetime(2026, 12, 23, 22, 49, 25), ll2_net_precision="SEC",
               ll2_window_start=datetime(2026, 12, 23, 22, 49, 25), ll2_window_end=datetime(2026, 12, 24, 2, 49, 25),
               ll2_status_code="Go", ll2_status_name="Go for Launch", ll2_launch_provider_name="SpaceX",
               ll2_rocket_full_name="Falcon 9 Block 5", ll2_mission_name="Starlink Group 15-21",
               ll2_mission_type="Communications", ll2_orbit_name="Low Earth Orbit", ll2_orbit_code="LEO",
               ll2_pad_name="Space Launch Complex 4E", ll2_pad_latitude=34.632, ll2_pad_longitude=-120.611,
               ll2_location_name="Vandenberg SFB, CA, USA",
               ll2_country_name="United States of America", ll2_country_code="US",
               ll2_last_updated=datetime(2026, 12, 23, 12, 0), flag_payload_announced=1, flag_date_confirmed=1,
               _loaded_at=datetime(2026, 12, 23, 17, 33, 11))
    row.update(kw)
    return row


def add_upcoming_mart(con, rows: list[dict]) -> None:
    con.execute("""create table marts.fct__launch_upcoming (ll2_launch_id varchar, ll2_launch_name varchar,
        ll2_net timestamp, ll2_net_precision varchar, ll2_window_start timestamp, ll2_window_end timestamp,
        ll2_status_code varchar, ll2_status_name varchar, ll2_launch_provider_name varchar, ll2_rocket_full_name varchar,
        ll2_mission_name varchar, ll2_mission_type varchar, ll2_orbit_name varchar, ll2_orbit_code varchar,
        ll2_pad_name varchar, ll2_pad_latitude double, ll2_pad_longitude double, ll2_location_name varchar, ll2_country_name varchar, ll2_country_code varchar,
        ll2_last_updated timestamp, flag_payload_announced integer, flag_date_confirmed integer, _loaded_at timestamp)""")
    cols = [c.strip() for c in UPCOMING_COLS.split(",")]
    for r in rows:
        con.execute(f"insert into marts.fct__launch_upcoming ({UPCOMING_COLS}) values ({', '.join('?' * len(cols))})",
                    [r[c] for c in cols])


# The FCC filing marts (D-140): Blue Origin's Project Sunrise, as DOC-420864 accepted it on 17 Apr 2026.
FCC_URL = "https://docs.fcc.gov/public/attachments/DOC-420864A1.txt"
FCC_SENTENCE = "Blue Origin requests authority to deploy and operate a constellation of up to 51,600 satellites."


def filing(number="SAT-LOA-20260310-00118", **kw) -> dict:
    row = dict(fcc_file_number=number, fcc_filing_kind_code="LOA", fcc_filing_type="Launch and Operating Authority",
               flag_new_system_request=1, fcc_applicant_name="Blue Origin, LLC", fcc_call_sign="S00830",
               fcc_filed_date=date(2026, 3, 19), fcc_accepted_date=date(2026, 4, 17), fcc_request_notice_id="DOC-420864",
               fcc_request_notice_url=FCC_URL, fcc_request_sentence=FCC_SENTENCE, fcc_satellite_count=51600,
               flag_satellite_count_is_maximum=1, fcc_latest_decided_date=None, fcc_latest_outcome=None,
               fcc_latest_outcome_group=None, fcc_latest_outcome_notice_id=None, flag_fcc_caught_up=1,
               fcc_last_read_at=datetime(2026, 12, 30, 10, 0),
               # the filing system's side (D-146), as ICFS gave this filing's neighbours on 31 Dec 2026
               fcc_satellite_count_source="fcc_notice_sentence", flag_icfs_record=1, fcc_request_kind="new_licence",
               icfs_filing_type="Launch and Operating Authority", icfs_applicant_name="Blue Origin, LLC",
               icfs_applicant_frn="0025985060", icfs_application_description="A constellation.", icfs_call_sign="S00830",
               icfs_sat_satellite_name="Project Sunrise", icfs_312_class_of_station="Non-Geostationary Space Station",
               icfs_312_nature_of_service_list=["Fixed-Satellite Service"], fcc_orbit_type="NGSO",
               fcc_frequency_bands=["Ku", "Ka"], icfs_state="Pending Review", icfs_last_action=None,
               icfs_last_action_date=None, icfs_date_filed=datetime(2026, 3, 19, 21, 4, 50), icfs_grant_date=None,
               icfs_term_begin=None, icfs_term_end=None, icfs_accepted_pn_date=date(2026, 4, 17), icfs_action_pn_date=None,
               icfs_read_at=datetime(2026, 12, 31, 4, 0), flag_icfs_caught_up=1, icfs_fetched_at=datetime(2026, 12, 31, 10, 0),
               fcc_fleet_or_single_satellite="fleet", fcc_fleet_or_single_satellite_basis="satellite_count", fcc_grantee_name=None,
               fcc_latest_reissued_date=None, fcc_latest_reissued_notice_id=None)
    row.update(kw)
    return row


def add_fcc_marts(con, rows: list[dict]) -> None:
    """The filings, each named by one notice of the same day."""
    con.execute("""create table marts.fct__fcc_application (fcc_file_number varchar, fcc_filing_kind_code varchar,
        fcc_filing_type varchar, flag_new_system_request integer, fcc_applicant_name varchar, fcc_call_sign varchar,
        fcc_filed_date date, fcc_accepted_date date, fcc_request_notice_id varchar, fcc_request_notice_url varchar,
        fcc_request_sentence varchar, fcc_satellite_count integer, flag_satellite_count_is_maximum integer,
        fcc_latest_decided_date date, fcc_latest_outcome varchar, fcc_latest_outcome_group varchar,
        fcc_latest_outcome_notice_id varchar, flag_fcc_caught_up integer, fcc_last_read_at timestamp,
        fcc_satellite_count_source varchar, flag_icfs_record integer, fcc_request_kind varchar, icfs_filing_type varchar,
        icfs_applicant_name varchar, icfs_applicant_frn varchar, icfs_application_description varchar, icfs_call_sign varchar,
        icfs_sat_satellite_name varchar, icfs_312_class_of_station varchar, icfs_312_nature_of_service_list varchar[],
        fcc_orbit_type varchar, fcc_frequency_bands varchar[], icfs_state varchar, icfs_last_action varchar,
        icfs_last_action_date date, icfs_date_filed timestamp, icfs_grant_date date, icfs_term_begin date, icfs_term_end date,
        icfs_accepted_pn_date date, icfs_action_pn_date date, icfs_read_at timestamp, flag_icfs_caught_up integer,
        icfs_fetched_at timestamp, fcc_fleet_or_single_satellite varchar, fcc_fleet_or_single_satellite_basis varchar,
        fcc_grantee_name varchar, fcc_latest_reissued_date date, fcc_latest_reissued_notice_id varchar)""")
    con.execute("""create table marts.fct__fcc_notice_entry (fcc_file_number varchar, fcc_entry_order integer,
        fcc_notice_id varchar, fcc_notice_kind varchar, fcc_released_date date, fcc_notice_url varchar, flag_fcc_note integer,
        fcc_decided_date date, fcc_outcome varchar, fcc_outcome_group varchar, fcc_sentence varchar,
        fcc_adopted_date date, fcc_replaced_by_notice_id varchar)""")
    for i, r in enumerate(rows, 1):
        con.execute(f"insert into marts.fct__fcc_application ({', '.join(r)}) values ({', '.join('?' * len(r))})", list(r.values()))
        if r["fcc_request_sentence"] is None:     # a filing only the filing system holds: no notice names it
            continue
        con.execute("insert into marts.fct__fcc_notice_entry values (?, ?, 'DOC-420864', 'accepted_list', date '2026-04-17', ?, 0, "
                    "null, null, null, ?, null, null)", [r["fcc_file_number"], i, FCC_URL, r["fcc_request_sentence"]])


# The radio marts (D-126, D-128): SO-50's voice channel and a signal of a satellite outside the GP feed (never published),
# AMSAT's SO-50 [FM] listing and one without a catalogue number, and SO-50's name. Values of 26 Dec 2026. The ISS stands in
# for SO-50, as it is the satellite most tests here build.
RADIO_LOADED = datetime(2026, 12, 26, 18, 0)


def signal_row(**kw):
    row = dict(satnogs_transmitter_id="Y9P45XRJH8yAsbDDe4qHnE", satcat_id=25544, satcat_id_source="own",
               signal_group="amateur", signal_group_rule="unknown_in_amateur_band",
               satnogs_description="Mode V/U FM Voice CTCSS 67.0 Hz", satnogs_transmitter_type="Transceiver",
               satnogs_uplink_low_hz=145850000, satnogs_uplink_high_hz=None, satnogs_downlink_low_hz=436795000,
               satnogs_downlink_high_hz=None, satnogs_downlink_drift_ppb=-4579, satnogs_downlink_mode="FM",
               satnogs_uplink_mode="FM", flag_inverted_transponder=0, satnogs_baud=None,
               satnogs_satellite_id="IRES-5964-9687-1982-0089", satnogs_service="Unknown",
               satnogs_iaru_coordination="N/A", satnogs_iaru_coordination_url=None, flag_frequency_violation=0,
               flag_unconfirmed=0, satnogs_citation="https://example.org", satnogs_updated_at=datetime(2019, 6, 15, 17, 55, 11),
               _loaded_at=RADIO_LOADED)
    row.update(kw)
    return row


def report_row(**kw):
    row = dict(amsat_listing_name="SO-50_[FM]", amsat_listing_display_name="SO-50 [FM]", satcat_id=25544,
               amsat_website=None, heard_report_count=524, telemetry_report_count=0, crew_active_report_count=0,
               not_heard_report_count=17, latest_heard_time=datetime(2026, 12, 26, 17, 18), latest_telemetry_time=None,
               latest_crew_active_time=None, latest_not_heard_time=datetime(2026, 12, 25, 4, 0),
               latest_signal_time=datetime(2026, 12, 26, 17, 18), _loaded_at=RADIO_LOADED)
    row.update(kw)
    return row


RADIO = {"fct__radio_signal": [signal_row(), signal_row(satnogs_transmitter_id="elsewhere", satcat_id=11)],
         "fct__radio_report": [report_row(), report_row(amsat_listing_name="CO-128_[TLM]", satcat_id=None)],
         "dim__radio_satellite_name": [dict(satcat_id=25544, radio_satellite_name="SO-50",
                                            radio_satellite_name_source="amsat")]}
RADIO_TYPES = {"satcat_id": "integer", "satnogs_baud": "double", "satnogs_updated_at": "timestamp", "_loaded_at": "timestamp"}


def add_radio_marts(con, radio: dict[str, list[dict]]) -> None:
    for mart, rows in radio.items():
        kind = {c: RADIO_TYPES.get(c) or ("bigint" if c.endswith("_hz") else "timestamp" if c.endswith("_time") else
                                          "integer" if c.endswith(("_count", "_ppb")) or c.startswith("flag_") else "varchar")
                for c in rows[0]}
        con.execute(f"create table marts.{mart} ({', '.join(f'{c} {t}' for c, t in kind.items())})")
        con.executemany(f"insert into marts.{mart} values ({', '.join('?' * len(kind))})", [list(r.values()) for r in rows])


# Space stations (D-156): one stay that has ended, one still going on, one at a station with no number yet; and two pieces.
STAY_TYPES = {"station_satcat_id": "integer", "station_name": "varchar", "person_id": "varchar", "given_name": "varchar", "family_name": "varchar",
              "flag_family_name_first": "integer", "citizen_country_code": "varchar", "launch_ship_name": "varchar", "launch_datetime": "timestamp",
              "landing_datetime": "timestamp", "landing_ship_name": "varchar", "flag_aboard": "integer", "_source_updated_at": "timestamp"}
PIECE_TYPES = {"jcat": "varchar", "satcat_id": "integer", "component_name": "varchar", "joined_datetime": "timestamp", "mass_kg": "double",
               "total_mass_kg": "double", "length_m": "double", "diameter_m": "double", "_source_updated_at": "timestamp"}
ISSUED = datetime(2026, 12, 25, 11, 14)
STAYS = [(25544, "International Space Station", "AS-00900", "Test", "Person", 0, "US", "Soyuz MS-99", datetime(2026, 12, 1, 8), None, None, 1, ISSUED),
         (16609, "Mir", "AS-00214", "Valeriy", "Polyakov", 0, "RU", "Soyuz TM-18", datetime(1994, 1, 8, 10, 5, 34), datetime(1995, 3, 22, 4, 4, 5),
          "Soyuz TM-20", 0, ISSUED),
         (None, "New Station", "AS-00901", "Other", "Person", 0, "US", "Dragon", datetime(2026, 12, 2), None, None, 1, ISSUED)]
PIECES = [("S26400", 26400, "Zvezda", datetime(2000, 7, 26, 0, 44), 20295.0, 20295.0, 13.1, 4.2, ISSUED),
          ("A01234", None, "Z1", datetime(2000, 10, 14), 8755.0, 8755.0, 4.9, 4.2, ISSUED)]


def add_station_marts(con, stays=STAYS, pieces=PIECES) -> None:
    for mart, types, rows in (("fct__station_crew_stay", STAY_TYPES, stays), ("fct__station_component", PIECE_TYPES, pieces)):
        con.execute(f"create table marts.{mart} (" + ", ".join(f"{c} {t}" for c, t in types.items()) + ")")
        con.executemany(f"insert into marts.{mart} values ({', '.join('?' * len(types))})", [list(r) for r in rows])


def build_db(path: Path, master: list[dict], gp: list[dict], reentries: list[dict] | None = None,
             predictions: list[dict] | None = (), groupings: list[dict] | None = GROUPINGS,
             lifecycle: list[dict] | None = LIFECYCLE, launches: list[dict] | None = LAUNCHES,
             upcoming: list[dict] | None = (upcoming_row(),), fleet_names: list[dict] | None = FLEET_NAMES,
             radio: dict[str, list[dict]] = RADIO, past: dict | None = PAST, builds: list[dict] = (),
             filings: list[dict] | None = (filing(),)) -> Path:
    """reentries: rows of the re-entry fact; None leaves the three re-entry marts out, as in a warehouse whose
    enrichment unit has not built them yet. predictions: rows of the forecast fact (none by default: the mart is
    there and empty, as on a day without forecasts); None leaves the mart out. groupings: rows of the groupings mart
    (a CelesTrak constellation and a manual system by default); None leaves the mart out. lifecycle: rows of the
    lifecycle fact (one object by default; history_summary also needs dim__reentry_status, a re-entry mart); None
    leaves the mart out. launches: rows of the launch event fact, with the two sites above (one launch by default;
    history_yearly reads them); None leaves both launch marts out. upcoming: rows of the upcoming-launches mart (one
    by default, D-118); None leaves it out. fleet_names: rows of the fleet names mart (three by default); None leaves it
    out. radio: rows of each radio mart (D-126); a mart not named is left out. past: the launch list's
    marts (D-133); None leaves them out, as does launches=None. builds: rows of the build mart (D-138), which is there
    whenever the re-entry marts are. filings: rows of the FCC filing marts (one by default, D-140); None leaves them out."""
    con = duckdb.connect(str(path))
    con.execute("create schema marts; create schema marts_tracking")
    con.execute("""create table marts.fct__satellite_master (satcat_id integer, object_name varchar, object_type varchar,
        flag_in_orbit integer, operational_status varchar, launch_year integer, owner_country varchar,
        site_location_country varchar, ownership_class_labels varchar[], mission_category_labels varchar[],
        launch_vehicle_brand varchar, orbit_class varchar, flag_highly_elliptical integer, orbital_period double, inclination double, mass_kg double,
        tle_line_1 varchar, tle_line_2 varchar, positions_as_of timestamp, gcat_updated_at timestamp,
        satellite_constellation_name varchar, primary_satellite_system_name varchar, satellite_system_names varchar[],
        flag_space_station integer, inserted_by varchar, inserted_date_time timestamp, jcat varchar, jcat_link_method varchar, object_type_source varchar, operational_status_source varchar, flag_still_operating integer, flag_still_transmitting integer, end_operation_date timestamp, end_operation_date_precision varchar, end_transmission_date timestamp, end_transmission_date_precision varchar, end_of_life_code varchar, flag_orbit_conflict integer, owner_country_codes varchar[], owner_country_source varchar, owner_org_codes varchar[], owner_org_names varchar[], operator_name varchar, operator_group_name varchar, current_operator_group_name varchar, manufacturer_org_codes varchar[], manufacturer_org_names varchar[], launch_agency_org_codes varchar[], launch_agency_org_names varchar[], launch_datetime timestamp, launch_datetime_precision varchar, launch_details_source varchar, flag_catalog_match_uncertain integer, site_code varchar, site_name varchar, site_latitude double, site_longitude double, launch_vehicle_type varchar, launch_vehicle_family varchar, flight_id varchar, satellite_program varchar, satellite_program_family varchar, constellation_plane varchar, mission_details_source varchar, apoapsis double, periapsis double, rcs_size varchar, flag_mass_estimated integer, dry_mass_kg double, span_m double,
        length_m double, diameter_m double, shape varchar, estimated_standard_magnitude double)""")
    con.execute("""create table marts_tracking.fct__gp_elements (satcat_id integer, object_id varchar,
        object_name varchar, object_type varchar, epoch timestamp,
        mean_motion double, eccentricity double, inclination double, ra_of_asc_node double, arg_of_pericenter double,
        mean_anomaly double, bstar double, mean_motion_dot double, mean_motion_ddot double, rev_at_epoch integer,
        element_set_no integer, ephemeris_type integer, classification_type varchar, orbital_period double,
        tle_line_1 varchar, tle_line_2 varchar, _loaded_at timestamp, inserted_by varchar,
        inserted_date_time timestamp)""")
    for r in master:
        con.execute(f"insert into marts.fct__satellite_master ({MASTER_COLS}) values ({', '.join('?' * len(MASTER_COLS.split(',')))})",
                    [r[c.strip()] for c in MASTER_COLS.split(",")])
    for r in gp:
        con.execute(f"insert into marts_tracking.fct__gp_elements ({GP_COLS}) values ({', '.join('?' * 24)})",
                    [r[c.strip()] for c in GP_COLS.split(",")])
    if reentries is not None:
        add_reentry_marts(con, reentries)
    if reentries is not None or (launches is not None and past is not None):
        add_build_mart(con, list(builds))
    if predictions is not None:
        add_prediction_mart(con, list(predictions))
    if groupings is not None:
        add_grouping_mart(con, list(groupings))
    if lifecycle is not None:
        add_lifecycle_mart(con, list(lifecycle))
    if launches is not None:
        add_launch_marts(con, list(launches))
        if past is not None:   # the launch list holds every launch the events are of
            listed = {r["launch_tag"] for r in past["launches"]}
            more = {r["launch_tag"]: past_row(r["launch_tag"], r["launch_datetime"], rocket=r["launch_vehicle_brand"], site_code=r["site_code"],
                                              launch_category=r["launch_category"]) for r in launches if r["launch_tag"] not in listed}
            add_past_marts(con, {**past, "launches": [*past["launches"], *more.values()]})
    if upcoming is not None:
        add_upcoming_mart(con, list(upcoming))
    if filings is not None:
        add_fcc_marts(con, list(filings))
    if fleet_names is not None:
        add_fleet_name_mart(con, list(fleet_names))
    add_radio_marts(con, radio)
    add_station_marts(con)
    con.close()
    return path


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


@pytest.fixture
def run_export(tmp_path, monkeypatch):
    monkeypatch.setattr(export_app_csvs, "MIN_SATELLITE_ROWS", 1)   # the real floor (1,000) is for full catalogues
    for name in export_app_csvs.DATASETS:
        spec = export_app_csvs.DATASETS[name]
        monkeypatch.setitem(export_app_csvs.DATASETS, name, {**spec, "min_records": min(1, spec["min_records"])})
    # debris_breakups keeps only groups of 50 or more debris pieces (D-125), which most fixtures here don't hold: an
    # empty file is published, not skipped, so their manifests stay as they are. Its own tests restore a floor.
    monkeypatch.setitem(export_app_csvs.DATASETS, "debris_breakups",
                        {**export_app_csvs.DATASETS["debris_breakups"], "min_records": 0})

    def go(master, gp, out=None, reentries=None, predictions=(), reference=None, groupings=GROUPINGS, close_passes=None,
           lifecycle=LIFECYCLE, launches=LAUNCHES, upcoming=(upcoming_row(),), fleet_names=FLEET_NAMES,
           copy_run_id=None, radio=RADIO, past=PAST, builds=(), filings=(filing(),)):
        """reference: {dataset: publisher file bytes} the ingest step stores first (D-082); None leaves the
        reference datasets out of the export altogether, as most tests here don't concern them.
        close_passes: a function given the warehouse path, to store a screen in it first (D-097); None leaves the
        close_passes dataset out of the export altogether (test_close_pass_screen.py covers it)."""
        db = build_db(tmp_path / f"wh{len(list(tmp_path.glob('wh*')))}.duckdb", master, gp, reentries, predictions,
                      groupings, lifecycle, launches, upcoming, fleet_names, radio, past, builds, filings)
        monkeypatch.setattr(export_app_csvs, "PUBLISH_CLOSE_PASSES", close_passes is not None)
        if close_passes is not None:
            close_passes(db)
        if reference is None:
            monkeypatch.setattr(export_app_csvs, "REFERENCE_FILES", [])
        else:
            pins = [ref_files.pin(name, body, "1.0") for name, body in reference.items()]
            monkeypatch.setattr(export_app_csvs, "REFERENCE_FILES", pins)
            monkeypatch.setattr(reference_data, "MIN_ZONES", 5)
            monkeypatch.setattr(reference_data, "MIN_PLACES", 3)
            with duckdb.connect(str(db)) as con:
                reference_data.ingest_reference_data(con, None, RunContext("run_ref", "x"), pins=pins,
                                                     fetch=lambda pin: reference[pin.dataset])
        out = out or tmp_path / "app"
        export_app_csvs.export(out, db, copy_run_id)
        return {f.name: f for f in out.iterdir()}
    return go


def test_positions_from_tracking_details_from_enrichment(run_export):
    files = run_export([master_row(25544, object_name="ISS (ZARYA)", owner_country="Multinational")], [gp_row(25544)])
    (row,) = read_csv(files["satcat_tle.csv"])
    # where it is: the current tracking build
    assert (row["TLE1"], row["TLE2"]) == FRESH
    assert float(row["MeanMotion"]) == 15.50103472 and float(row["Eccentricity"]) == 0.0006703
    assert float(row["OrbitalPeriod"]) == 92.88 and float(row["Inclination"]) == 51.6416   # not rounded
    # what it is: the enrichment build
    assert row["ObjectName"] == "ISS (ZARYA)" and row["Owner"] == "Multinational" and row["Status"] == "Active"
    assert row["Purpose"] == "Space Science/Technology" and row["UseType"] == "Civil/Government"
    assert row["LaunchVehicleClass"] == "Proton" and row["OrbitClass"] == "LEO" and row["LaunchYear"] == "1998"


def test_last_updated_is_the_gp_download_not_the_enrichment_build(run_export):
    files = run_export([master_row(25544)], [gp_row(25544)])
    rows = {r["Source"]: r for r in read_csv(files["last_data_update.csv"])}
    assert rows["SpaceTrack_GP"]["Last Update"] == "18/11/2026, 03:17:52"
    assert rows["SpaceTrack_GP"]["Last Download"] == "18/11/2026, 03:17:52"
    assert rows["GCAT"]["Last Update"] == "15/11/2026, 10:18:40" and rows["GCAT"]["Last Download"] == ""


def test_manifest_reports_tracking_and_details_runs(run_export):
    files = run_export([master_row(25544)], [gp_row(25544)], predictions=None)
    m = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    assert m["run_id"] == TRACK_RUN and m["mart_built_at"] == TRACK_BUILT.isoformat()
    assert m["positions_as_of"] == GP_LOADED.isoformat()
    assert m["details_run_id"] == ENRICH_RUN and m["details_built_at"] == ENRICH_BUILT.isoformat()
    assert m["gcat_updated_at"] == GCAT_UPDATED.isoformat()
    assert {f["file"]: f["rows"] for f in m["files"]} == {"last_data_update.csv": 2, "satcat_tle.csv": 1,
                                                          "objects.json.br": 1, "objects.json.gz": 1,
                                                          "object_detail.json.br": 1, "object_detail.json.gz": 1,
                                                          "groupings.json.br": 2, "groupings.json.gz": 2,
                                                          # the ISS's year (1998): in orbit and entered, each for all
                                                          # and for payloads; its launch for all, site, country, brand
                                                          "history_yearly.json.br": 6, "history_yearly.json.gz": 6,
                                                          # one record per lifecycle mart row, and as a CSV
                                                          "satellite_lifecycle.json.br": 1,
                                                          "satellite_lifecycle.json.gz": 1,
                                                          "satellite_lifecycle.csv.zip": 1,
                                                          # the ISS under its current operator, 1998
                                                          "fleet_yearly.json.br": 1, "fleet_yearly.json.gz": 1,
                                                          "fleet_daily.json.br": 1, "fleet_daily.json.gz": 1,
                                                          "launches_upcoming.json.br": 1, "launches_upcoming.json.gz": 1,
                                                          "launches_past.json.br": 1, "launches_past.json.gz": 1,
                                                          "fcc_filings.json.br": 1, "fcc_filings.json.gz": 1,
                                                          "fleet_names.json.br": 3, "fleet_names.json.gz": 3,
                                                          # radio (D-126): only what is on a tracked satellite
                                                          "transmitters.json.br": 1, "transmitters.json.gz": 1,
                                                          "amateur_reports.json.br": 1, "amateur_reports.json.gz": 1,
                                                          "amateur_names.json.br": 1, "amateur_names.json.gz": 1,
                                                          "station_crews.json.br": 2, "station_crews.json.gz": 2,   # D-156
                                                          "station_components.json.br": 2, "station_components.json.gz": 2,
                                                          # no break-up of 50 debris pieces: an empty file
                                                          "debris_breakups.json.br": 0, "debris_breakups.json.gz": 0}


def test_scope(run_export):
    """Only Earth-orbiting payloads present in BOTH marts, with a positive period and a launch year."""
    master = [master_row(1), master_row(2), master_row(3, object_type="ROCKET BODY"), master_row(4, flag_in_orbit=0),
              master_row(5, launch_year=None), master_row(6)]
    gp = [gp_row(1), gp_row(3), gp_row(4), gp_row(5), gp_row(6, period=0.0), gp_row(7, tle=OTHER)]
    files = run_export(master, gp)
    ids = [r["SatCatId"] for r in read_csv(files["satcat_tle.csv"])]
    # 1 kept; 2 left the GP feed (decayed) -> gone; 3 not a payload; 4 not in orbit; 5 no launch year;
    # 6 non-positive period; 7 new in GP, not yet enriched -> appears after the next good enrichment build
    assert ids == ["1"]


def test_omm_elements_exported_unchanged(run_export):
    """Every field sgp4.omm.initialize reads, copied from the tracking mart: numbers unrounded, the epoch with its
    microseconds in the format sgp4.omm.initialize parses."""
    files = run_export([master_row(25544)], [gp_row(25544, epoch=datetime(2026, 11, 19, 17, 18, 6, 560064),
                                                    mean_motion_ddot=1.2345e-11, bstar=-0.00011606)])
    (row,) = read_csv(files["satcat_tle.csv"])
    assert row["Epoch"] == "2026-11-19T17:18:06.560064"
    assert datetime.strptime(row["Epoch"], "%Y-%m-%dT%H:%M:%S.%f") == datetime(2026, 11, 19, 17, 18, 6, 560064)
    numbers = ("RaOfAscNode", "ArgOfPericenter", "MeanAnomaly", "Bstar", "MeanMotionDot", "MeanMotionDdot")
    assert [float(row[k]) for k in numbers] == [247.4627, 130.536, 325.0288, -0.00011606, 0.00016717, 1.2345e-11]
    assert (row["RevAtEpoch"], row["ElementSetNo"], row["EphemerisType"]) == ("1000", "999", "0")
    assert row["ClassificationType"] == "U" and row["ObjectId"] == "1998-067A"


def test_epoch_without_fraction_keeps_the_microsecond_field(run_export):
    """A whole-second epoch still carries '.000000': sgp4.omm.initialize's format requires the fraction."""
    files = run_export([master_row(25544)], [gp_row(25544)])
    (row,) = read_csv(files["satcat_tle.csv"])
    assert row["Epoch"] == "2026-11-18T03:07:12.000000"


@pytest.mark.parametrize("field", ["object_id", "epoch", "mean_motion", "eccentricity", "inclination",
                                   "ra_of_asc_node", "arg_of_pericenter", "mean_anomaly", "bstar",
                                   "mean_motion_dot", "mean_motion_ddot", "rev_at_epoch", "element_set_no",
                                   "ephemeris_type", "classification_type"])
def test_a_satellite_without_a_full_element_set_is_left_out(run_export, field):
    files = run_export([master_row(1), master_row(2)], [gp_row(1), gp_row(2, **{field: None})])
    assert [r["SatCatId"] for r in read_csv(files["satcat_tle.csv"])] == ["1"]


def test_a_satellite_without_tle_lines_is_still_exported(run_export):
    """The app propagates from the OMM elements, so a satellite Space-Track gives no TLE lines for (e.g. a catalogue
    number above 339,999, beyond Alpha-5) is exported with empty TLE cells instead of being dropped."""
    files = run_export([master_row(1), master_row(2)], [gp_row(1), gp_row(2, tle=(None, None))])
    rows = {r["SatCatId"]: r for r in read_csv(files["satcat_tle.csv"])}
    assert set(rows) == {"1", "2"}
    assert rows["2"]["TLE1"] == "" and rows["2"]["TLE2"] == "" and rows["2"]["Epoch"] != ""
    assert rows["1"]["TLE1"] == FRESH[0]


def test_gaps_filled_so_the_app_keeps_every_row(run_export):
    """The app drops a row with any empty cell, so text gaps are 'Unknown' and number gaps -1.0."""
    files = run_export([master_row(25544, object_name=None, owner_country=None, mass_kg=None, inclination=None,
                                   ownership_class_labels=[], mission_category_labels=None)],
                       [gp_row(25544)])
    (row,) = read_csv(files["satcat_tle.csv"])
    assert row["ObjectName"] == "Unknown" and row["Owner"] == "Unknown"
    assert row["UseType"] == "Unknown" and row["Purpose"] == "Unknown" and float(row["LaunchMass"]) == -1.0
    assert all(v != "" for k, v in row.items() if k not in ("TLE1", "TLE2"))


def test_a_failed_export_keeps_the_last_good_files(run_export, monkeypatch, tmp_path):
    out = tmp_path / "app"
    first = run_export([master_row(25544)], [gp_row(25544)], out=out)
    before = {n: p.read_bytes() for n, p in first.items()}
    monkeypatch.setattr(export_app_csvs, "MIN_SATELLITE_ROWS", 1000)
    with pytest.raises(export_app_csvs.ExportError, match="only 1 rows"):
        run_export([master_row(25544)], [gp_row(25544, tle=OTHER)], out=out)
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before   # published files untouched, no temp files


def test_analyses_follow_the_export_rules():
    """Each analysis is documented, uses only ref() and maps to a file the app reads."""
    assert set(export_app_csvs.load_analyses()) == {"satcat_tle.csv", "last_data_update.csv", "objects",
                                                    "object_detail", "reentries_recent", "reentry_summary",
                                                    "reentry_launch_cohorts", "reentry_predictions", "groupings",
                                                    "reentries_past", "reentry_messages", "reentry_objects",
                                                    "history_summary", "history_yearly", "satellite_lifecycle",
                                                    "fleet_yearly", "fleet_daily", "launches_upcoming", "launches_past", "fleet_names",
                                                    "fcc_filings", "debris_breakups", "transmitters", "amateur_reports",
                                                    "amateur_names", "station_crews", "station_components"}


def read_dataset(files, name="objects"):
    """Both published encodings, decoded; they must hold the same bytes."""
    br = brotli.decompress(files[f"{name}.json.br"].read_bytes())
    gz = gzip.decompress(files[f"{name}.json.gz"].read_bytes())
    assert br == gz
    return json.loads(br)


def test_objects_dataset_envelope(run_export):
    """The header every dataset carries (D-010): name, schema version, count, run, key, attribution, caution."""
    files = run_export([master_row(25544)], [gp_row(25544)])
    data = read_dataset(files)
    assert {k: data[k] for k in ("dataset", "schema", "count", "run_id", "key")} == {
        "dataset": "objects", "schema": 6, "count": 1, "run_id": TRACK_RUN, "key": "satcat_id"}
    assert any("Space-Track" in a for a in data["attribution"]) and any("GCAT" in a for a in data["attribution"])
    assert "conjunction" in data["caution"]
    assert datetime.fromisoformat(data["generated_at"]).tzinfo is not None
    assert len(data["records"]) == data["count"]


def test_objects_record_uses_warehouse_names_and_exact_elements(run_export):
    """One record per object with the marts' column names; elements exactly as in the tracking mart (D-009)."""
    files = run_export([master_row(25544, object_name="ISS (ZARYA)", ownership_class_labels=["Government", "Civil"])],
                       [gp_row(25544, epoch=datetime(2026, 11, 19, 17, 18, 6, 560064), bstar=-0.00011606)])
    (rec,) = read_dataset(files)["records"]
    assert rec == {
        "satcat_id": 25544, "object_id": "1998-067A", "object_name": "ISS (ZARYA)", "object_type": "PAYLOAD",
        "epoch": "2026-11-19T17:18:06.560064", "mean_motion": 15.50103472, "eccentricity": 0.0006703,
        "inclination": 51.6416, "ra_of_asc_node": 247.4627, "arg_of_pericenter": 130.536, "mean_anomaly": 325.0288,
        "bstar": -0.00011606, "mean_motion_dot": 0.00016717, "mean_motion_ddot": 0.0, "rev_at_epoch": 1000,
        "element_set_no": 999, "ephemeris_type": 0, "classification_type": "U", "orbital_period": 92.88,
        "operational_status": "Active", "orbit_class": "LEO", "flag_highly_elliptical": 0,
        "owner_country": "United States", "operator_group_name": "NASA", "current_operator_group_name": "NASA",
        "launch_year": 1998,
        "mission_category_labels": ["Space Science", "Technology"], "ownership_class_labels": ["Government", "Civil"],
        "launch_vehicle_brand": "Proton", "site_location_country": "Kazakhstan", "satellite_constellation_name": None,
        "primary_satellite_system_name": None, "satellite_system_names": [],
        "flag_space_station": 0, "length_m": 12.6, "diameter_m": 4.2, "span_m": 109.0, "shape": "Cyl + 2 Pan",
        "estimated_standard_magnitude": 3.8}


def test_objects_carry_constellation_and_systems_and_credit_celestrak(run_export):
    """D-047 (schema 2): the constellation, primary system and system list from the satellite mart (null / empty
    when none; a null list becomes []), and the envelope credits CelesTrak."""
    master = [master_row(44714, satellite_constellation_name="Starlink"),
              master_row(35491, primary_satellite_system_name="GOES",
                         satellite_system_names=["GOES", "Search & Rescue (SARSAT)"]),
              master_row(25544, satellite_system_names=None)]
    files = run_export(master, [gp_row(44714), gp_row(35491), gp_row(25544)])
    data = read_dataset(files)
    got = {r["satcat_id"]: (r["satellite_constellation_name"], r["primary_satellite_system_name"],
                            r["satellite_system_names"]) for r in data["records"]}
    assert got == {25544: (None, None, []), 35491: (None, "GOES", ["GOES", "Search & Rescue (SARSAT)"]),
                   44714: ("Starlink", None, [])}
    assert "constellation" not in data["records"][0]                  # schema 1's field is gone
    assert "Constellation groups: CelesTrak (Dr T.S. Kelso)" in data["attribution"]


def test_objects_carry_the_grouped_operator(run_export):
    """D-073 (schema 4): the grouped operator from the satellite mart (D-061), null when there is none and for an
    object with no satellite-mart row."""
    files = run_export([master_row(44714, operator_name="SpaceX/Seattle", operator_group_name="SpaceX"),
                        master_row(25544, operator_group_name=None)],
                       [gp_row(44714), gp_row(25544), gp_row(99999)])
    data = read_dataset(files)
    assert data["schema"] == 6   # 4: D-073; 5: D-084 added the size fields; 6: today's operator (D-120)
    got = {r["satcat_id"]: r["operator_group_name"] for r in data["records"]}
    assert got == {25544: None, 44714: "SpaceX", 99999: None}


def test_objects_carry_todays_operator_beside_the_one_at_launch(run_export):
    """D-120 as built (schema 6; owner, 24 Dec 2026: "yes add today's operator"): the satellite mart's operator group of
    GCAT's owner today, beside the one at launch; null when there is none and for an object with no satellite-mart row."""
    files = run_export([master_row(1317, operator_group_name="INTELSAT", current_operator_group_name="Intelsat SA (US)"),
                        master_row(44714, operator_group_name="SpaceX", current_operator_group_name="SpaceX"),
                        master_row(25544, current_operator_group_name=None)],
                       [gp_row(1317), gp_row(44714), gp_row(25544), gp_row(99999)])
    data = read_dataset(files)
    assert data["schema"] == 6
    got = {r["satcat_id"]: (r["operator_group_name"], r["current_operator_group_name"]) for r in data["records"]}
    assert got == {1317: ("INTELSAT", "Intelsat SA (US)"), 25544: ("NASA", None), 44714: ("SpaceX", "SpaceX"),
                   99999: (None, None)}
    keys = list(data["records"][0])
    assert keys.index("current_operator_group_name") == keys.index("operator_group_name") + 1   # the contract's order


def test_object_detail_carries_todays_operator_beside_the_one_at_launch(run_export):
    """The details card shows today's operator (owner, 24 Dec 2026), from the same mart column as objects; an additive
    field, so object_detail keeps schema 2; null when GCAT gives no owner today."""
    files = run_export([master_row(1317, operator_group_name="INTELSAT", current_operator_group_name="Intelsat SA (US)"),
                        master_row(25544, current_operator_group_name=None)],
                       [gp_row(1317), gp_row(25544)])
    data = read_dataset(files, "object_detail")
    assert data["schema"] == 2
    got = {r["satcat_id"]: (r["operator_group_name"], r["current_operator_group_name"]) for r in data["records"]}
    assert got == {1317: ("INTELSAT", "Intelsat SA (US)"), 25544: ("NASA", None)}
    objects = {r["satcat_id"]: r["current_operator_group_name"] for r in read_dataset(files)["records"]}
    assert objects == {k: v[1] for k, v in got.items()}   # the same value in both files
    keys = list(data["records"][0])
    assert keys.index("current_operator_group_name") == keys.index("operator_group_name") + 1   # the contract's order


def test_objects_carry_gcat_size_and_estimated_brightness(run_export):
    """D-084 (schema 5): GCAT's Length, Diameter, Span and Shape and the standard magnitude estimated from them, as
    the satellite mart has them; null for an object GCAT gives no size (the estimate is null, never guessed) and for an
    object with no satellite-mart row."""
    master = [master_row(25544),
              master_row(66906, length_m=0.3, diameter_m=0.2, span_m=0.3, shape="Box", estimated_standard_magnitude=11.1),
              master_row(40001, object_type="DEBRIS", length_m=0.0, diameter_m=0.0, span_m=0.0, shape=None,
                         estimated_standard_magnitude=None)]
    files = run_export(master, [gp_row(25544), gp_row(66906), gp_row(40001, object_type="DEBRIS"), gp_row(99999)])
    data = read_dataset(files)
    assert data["schema"] == 6
    got = {r["satcat_id"]: (r["length_m"], r["diameter_m"], r["span_m"], r["shape"], r["estimated_standard_magnitude"])
           for r in data["records"]}
    # GCAT's 0 m means no size: published as null, shown as unknown (owner, 7 Dec 2026: "Show as unknown")
    assert got == {25544: (12.6, 4.2, 109.0, "Cyl + 2 Pan", 3.8), 40001: (None, None, None, None, None),
                   66906: (0.3, 0.2, 0.3, "Box", 11.1), 99999: (None, None, None, None, None)}
    detail = {r["satcat_id"]: r["span_m"] for r in read_dataset(files, "object_detail")["records"]}
    assert {k: v for k, v in detail.items() if k != 99999} == {25544: 109.0, 40001: None, 66906: 0.3}
    assert detail.get(99999) is None


def test_a_negative_size_fails_the_objects_contract(run_export):
    """D-084: sizes are metres, never negative; a bad value stops the export (the last good files stay)."""
    with pytest.raises(export_app_csvs.ExportError, match=r"objects: 1 contract violations[\s\S]*length_m"):
        run_export([master_row(25544, length_m=-1.0)], [gp_row(25544)])


def test_objects_flag_space_stations(run_export):
    """D-043: the space station flag from the satellite mart, 1/0, never null; an object without a satellite-mart row
    is not flagged."""
    files = run_export([master_row(25544, flag_space_station=1), master_row(44714)],
                       [gp_row(25544), gp_row(44714), gp_row(99999)])
    data = read_dataset(files)
    assert {r["satcat_id"]: r["flag_space_station"] for r in data["records"]} == {25544: 1, 44714: 0, 99999: 0}


def test_objects_carry_the_orbit_class_and_highly_elliptical_flag(run_export):
    """D-067 (schema 3): the five orbit class names and the highly elliptical flag, 1/0, as the satellite mart has
    them; an object without a satellite-mart row has no class and is not flagged. The contract rejects an old code."""
    master = [master_row(25544), master_row(25867, orbit_class="VHEO", flag_highly_elliptical=1),
              master_row(40296, orbit_class="GEO")]
    files = run_export(master, [gp_row(25544), gp_row(25867), gp_row(40296), gp_row(99999)])
    got = {r["satcat_id"]: (r["orbit_class"], r["flag_highly_elliptical"]) for r in read_dataset(files)["records"]}
    assert got == {25544: ("LEO", 0), 25867: ("VHEO", 1),
                   40296: ("GEO", 0), 99999: (None, 0)}


def test_an_old_orbit_code_fails_the_objects_contract(run_export):
    """D-067: orbit_class must be one of the five codes; the pre-D-067 code "HEO" (now VHEO) stops the export."""
    with pytest.raises(export_app_csvs.ExportError, match=r"objects: 1 contract violations[\s\S]*orbit_class"):
        run_export([master_row(25544, orbit_class="HEO")], [gp_row(25544)])


def test_objects_cover_every_type_and_unenriched_objects(run_export):
    """Every object in the GP feed with a full element set (D-011): rocket bodies, debris and UNKNOWN too, unlike the
    payload-only CSV. An object without an enrichment row keeps Space-Track's name, null details and empty lists."""
    master = [master_row(1), master_row(2, object_type="ROCKET BODY"), master_row(3, object_type="DEBRIS",
                                                                                     mission_category_labels=None)]
    gp = [gp_row(1), gp_row(2, object_type="ROCKET BODY"), gp_row(3, object_type="DEBRIS"),
          gp_row(270449, object_type="UNKNOWN", object_id="UNKNOWN", object_name="TBA - TO BE ASSIGNED"),
          gp_row(5, epoch=None)]    # no full element set: left out
    files = run_export(master, gp)
    recs = {r["satcat_id"]: r for r in read_dataset(files)["records"]}
    assert list(recs) == [1, 2, 3, 270449]                       # sorted by key; 5 has no element set
    assert [recs[i]["object_type"] for i in recs] == ["PAYLOAD", "ROCKET BODY", "DEBRIS", "UNKNOWN"]
    assert recs[3]["mission_category_labels"] == []               # null list in the mart -> empty list
    unknown = recs[270449]
    assert unknown["object_name"] == "TBA - TO BE ASSIGNED"
    assert unknown["launch_year"] is None and unknown["owner_country"] is None
    assert unknown["mission_category_labels"] == [] and unknown["ownership_class_labels"] == []
    assert [r["SatCatId"] for r in read_csv(files["satcat_tle.csv"])] == ["1"]   # the CSV stays payloads only


def test_objects_manifest_lists_both_encodings(run_export):
    files = run_export([master_row(25544)], [gp_row(25544)])
    manifest = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    listed = {f["file"]: f for f in manifest["files"]}
    for name in ("objects.json.br", "objects.json.gz"):
        assert listed[name]["dataset"] == "objects" and listed[name]["schema"] == 6 and listed[name]["rows"] == 1
        assert listed[name]["sha256"] == export_app_csvs.sha256(files[name])


def test_a_contract_violation_keeps_the_last_good_files(run_export, tmp_path):
    """A record that breaks app/contracts/objects.schema.json (here an eccentricity of 1.5) stops the whole export:
    nothing is replaced, so the app keeps the last good, consistent set of files."""
    out = tmp_path / "app"
    first = run_export([master_row(25544)], [gp_row(25544)], out=out)
    before = {n: p.read_bytes() for n, p in first.items()}
    with pytest.raises(export_app_csvs.ExportError, match="contract violations"):
        run_export([master_row(25544)], [gp_row(25544, eccentricity=1.5)], out=out)
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before


@pytest.mark.parametrize("name", ["objects", "object_detail", "reentries_recent", "reentry_summary",
                                  "reentry_launch_cohorts", "reentry_predictions", "groupings", "history_summary",
                                  "history_yearly", "satellite_lifecycle", "fleet_yearly", "fleet_daily", "fleet_names",
                                  "transmitters", "amateur_reports", "amateur_names", "station_crews", "station_components"])
def test_dataset_schema_matches_the_analysis_columns(name):
    """The contract and the query can't drift: the schema requires exactly the columns the analysis selects, in the
    same names (the marts' own)."""
    import re
    schema = json.loads((export_app_csvs.CONTRACTS_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))
    record = schema["$defs"]["record"]
    sql = (PIPELINE / "transform" / "analyses" / "app_export" / f"app__{name}.sql").read_text(encoding="utf-8")
    final = sql[sql.index("cte_final as ("):]
    selected = re.findall(r"\bas ([a-z_]+)\s*$", final, flags=re.M)
    assert selected == record["required"]
    assert set(record["properties"]) == set(record["required"])


def test_health_page_dates(tmp_path):
    db = build_db(tmp_path / "wh.duckdb", [master_row(1), master_row(2, operational_status="Inactive")], [gp_row(1)])
    with duckdb.connect(str(db), read_only=True) as con:
        d = build_health_page.as_of(con)
    assert d["positions_as_of"] == GP_LOADED          # tracking, not the enrichment build's positions_as_of
    assert d["gcat_updated_at"] == GCAT_UPDATED
    assert (d["objects"], d["active"]) == (2, 1)


def test_object_detail_record_uses_warehouse_names(run_export):
    """D-054: the selection panel's fields with the marts' names; dates as ISO text beside their GCAT precision;
    organisations as ordered lists."""
    files = run_export([master_row(25544)], [gp_row(25544)])
    data = read_dataset(files, "object_detail")
    assert {k: data[k] for k in ("dataset", "schema", "count", "run_id", "key")} == {
        "dataset": "object_detail", "schema": 2, "count": 1, "run_id": TRACK_RUN, "key": "satcat_id"}
    assert "conjunction" in data["caution"] and any("GCAT" in a for a in data["attribution"])
    (rec,) = data["records"]
    assert rec == {
        "satcat_id": 25544, "jcat": "S25544", "jcat_link_method": "s_norad", "object_type_source": "spacetrack",
        "operational_status_source": "gcat_psatcat", "flag_still_operating": 1, "flag_still_transmitting": 1,
        "end_operation_date": None, "end_operation_date_precision": "current", "end_transmission_date": None,
        "end_transmission_date_precision": "current", "end_of_life_code": None, "flag_orbit_conflict": 0,
        "owner_country_codes": ["US", "RU"], "owner_country_source": "iso_exact",
        "owner_org_codes": ["NASA", "RKA"], "owner_org_names": ["NASA", "Roskosmos"], "operator_name": "NASA",
        "operator_group_name": "NASA", "current_operator_group_name": "NASA",
        "manufacturer_org_codes": ["KHRU"], "manufacturer_org_names": ["Khrunichev"],
        "launch_agency_org_codes": ["RVSN"], "launch_agency_org_names": ["Strategic Rocket Forces"],
        "launch_datetime": "1998-11-20T06:40:00", "launch_datetime_precision": "minute", "launch_details_source": "own",
        "flag_catalog_match_uncertain": 0, "site_code": "NIIP-5", "site_name": "Baikonur", "site_latitude": 45.92,
        "site_longitude": 63.342, "launch_vehicle_type": "Proton-K", "launch_vehicle_family": "Proton",
        "flight_id": "1998-067", "satellite_program": "ISS", "satellite_program_family": "ISS",
        "constellation_plane": None, "mission_details_source": "own", "apoapsis": 423.8, "periapsis": 416.1,
        "rcs_size": "LARGE", "mass_kg": 420000.0, "flag_mass_estimated": 0, "dry_mass_kg": None, "span_m": 109.0,
        "gcat_updated_at": "2026-11-15T10:18:40"}


def test_object_detail_has_the_objects_keys(run_export):
    """The panel looks a selected object up by satcat_id, so object_detail holds exactly the objects dataset's keys:
    an object without an enrichment row has null details, empty lists and 0 flags; one without a full element set
    is in neither."""
    master = [master_row(1), master_row(2, object_type="DEBRIS", owner_org_names=None, end_of_life_code="X",
                                        end_operation_date=datetime(1960, 1, 1), end_operation_date_precision="year?")]
    gp = [gp_row(1), gp_row(2, object_type="DEBRIS"), gp_row(270449, object_type="UNKNOWN"), gp_row(5, epoch=None)]
    files = run_export(master, gp)
    objects = [r["satcat_id"] for r in read_dataset(files)["records"]]
    detail = {r["satcat_id"]: r for r in read_dataset(files, "object_detail")["records"]}
    assert list(detail) == objects == [1, 2, 270449]
    assert detail[2]["owner_org_names"] == [] and detail[2]["end_of_life_code"] == "X"
    assert (detail[2]["end_operation_date"], detail[2]["end_operation_date_precision"]) == ("1960-01-01T00:00:00", "year?")
    bare = detail[270449]
    assert bare["jcat"] is None and bare["operator_name"] is None and bare["launch_datetime"] is None
    assert bare["operator_group_name"] is None
    assert bare["owner_org_names"] == [] and bare["manufacturer_org_names"] == []
    assert (bare["flag_mass_estimated"], bare["flag_catalog_match_uncertain"], bare["flag_orbit_conflict"]) == (0, 0, 0)
    assert bare["flag_still_operating"] is None and bare["gcat_updated_at"] is None


# ---- the re-entry datasets (roadmap 7.5b, D-064): GCAT only, keyed by jcat or by an aggregate's fields

REENTRY_DATASETS = ("reentries_recent", "reentry_summary", "reentry_launch_cohorts")
PAGE_DATASETS = ("reentries_past", "reentry_objects")   # D-138: they read the re-entry, build, lifecycle and launch marts
ISS = ([master_row(25544)], [gp_row(25544)])


def test_reentry_datasets_carry_gcats_citation_only_and_the_enrichment_run(run_export):
    files = run_export(*ISS, reentries=[reentry_row("S70001")])
    keys = {"reentries_recent": "jcat", "reentry_summary": ["descent_year", "sat_type_class", "reentry_status_code"],
            "reentry_launch_cohorts": ["launch_decade", "sat_type_class"]}
    for name in REENTRY_DATASETS:
        doc = read_dataset(files, name)
        assert doc["dataset"] == name and doc["schema"] == 1 and doc["count"] == len(doc["records"])
        assert doc["key"] == keys[name]
        assert doc["attribution"] == ["Re-entry history: GCAT (J. McDowell, planet4589.org), CC BY 4.0"]
        assert doc["caution"] is None               # no Space-Track field, so no Space-Track caution
        assert doc["run_id"] == ENRICH_RUN          # built by the enrichment unit, not the tracking run
    manifest = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    assert manifest["skipped_datasets"] == []
    listed = {f["file"]: f for f in manifest["files"]}
    for name in REENTRY_DATASETS:
        for ext in (".json.br", ".json.gz"):
            assert listed[name + ext]["dataset"] == name and listed[name + ext]["schema"] == 1


def test_recent_reentries_record_and_scope(run_export):
    """Standard-catalogue objects that came down on their own in the 12 months before GCAT's update (15 Nov 2026)."""
    files = run_export(*ISS, reentries=[
        reentry_row("S70001", descent_date=datetime(2026, 9, 25, 6, 38, 12), descent_date_precision="second",
                    descent_location="104W 18S?", descent_longitude=-104.0, descent_latitude=-18.0,
                    flag_descent_location_uncertain=1),
        reentry_row("S100971", satcat_id=None, sat_type_class="R"),            # not numbered by Space-Track yet: kept
        reentry_row("S70002", reentry_status_code="L"),                         # a landing
        reentry_row("S60000", descent_date=datetime(2025, 11, 16)),             # just inside the 12 months
        reentry_row("S50000", descent_date=datetime(2025, 11, 14)),             # just outside
        reentry_row("S70003", reentry_status_code="AR"),                        # came down attached: not its own re-entry
        reentry_row("A09999", satcat_id=None, flag_standard_catalogue=0),       # GCAT auxiliary catalogue
        reentry_row("S70004", descent_date=None, descent_date_precision="unparsed"),   # a date that could not be read
    ])
    records = read_dataset(files, "reentries_recent")["records"]
    assert [r["jcat"] for r in records] == ["S100971", "S60000", "S70001", "S70002"]     # sorted by the key, as text
    by_jcat = {r["jcat"]: r for r in records}
    assert by_jcat["S70001"] == {
        "jcat": "S70001", "satcat_id": 70001, "cospar_id": "2026-100A", "gcat_name": "Sat S70001",
        "sat_type_class": "P", "gcat_launch_date": "2026-05-24", "gcat_launch_date_precision": "day",
        "reentry_status_code": "R", "reentry_status_name": "Reentered", "reentry_status_interpretation": R_INTERP,
        "flag_landed": 0, "flag_reentry_status_uncertain": 0, "descent_date": "2026-09-25T06:38:12",
        "descent_date_precision": "second",
        "days_from_launch_to_descent": 100, "descent_location": "104W 18S?", "descent_longitude": -104.0,
        "descent_latitude": -18.0, "flag_descent_location_uncertain": 1, "current_owner_state_code": "US",
        "satellite_program": "Starlink 2MO S1", "satellite_program_family": "Starlink"}
    assert by_jcat["S100971"]["satcat_id"] is None
    assert (by_jcat["S70002"]["reentry_status_name"], by_jcat["S70002"]["flag_landed"]) == ("Landed", 1)
    assert by_jcat["S60000"]["descent_location"] is None and by_jcat["S60000"]["flag_descent_location_uncertain"] is None


def test_recent_reentries_carry_gcats_programme_or_null(run_export):
    """GCAT's programme and its family come through as the fact has them (a stage's or debris's from its parent
    payload, done in the mart); null when GCAT gives none."""
    files = run_export(*ISS, reentries=[
        reentry_row("S70001"),
        reentry_row("S70002", sat_type_class="R", satellite_program="CZ-6A", satellite_program_family="CZ"),
        reentry_row("S70003", sat_type_class="D", satellite_program=None, satellite_program_family=None),
    ])
    got = {r["jcat"]: (r["satellite_program"], r["satellite_program_family"])
           for r in read_dataset(files, "reentries_recent")["records"]}
    assert got == {"S70001": ("Starlink 2MO S1", "Starlink"), "S70002": ("CZ-6A", "CZ"), "S70003": (None, None)}


def test_reentry_summary_counts_by_year_type_and_status(run_export):
    files = run_export(*ISS, reentries=[
        reentry_row("S70001", days_from_launch_to_descent=10),
        reentry_row("S70002", days_from_launch_to_descent=30),
        reentry_row("S70003", days_from_launch_to_descent=None),                # no launch date: counted, not in the median
        reentry_row("S70004", reentry_status_code="L", days_from_launch_to_descent=7),
        reentry_row("S40000", sat_type_class="D", descent_date=datetime(1999, 3, 1), days_from_launch_to_descent=2001),
        reentry_row("S70005", reentry_status_code="AR"),                        # attached: left out
        reentry_row("A09999", flag_standard_catalogue=0),                       # auxiliary catalogue: left out
        reentry_row("S70006", sat_type_class=None),                             # a spurious entry: left out
        reentry_row("S70007", descent_date=None),                               # no readable date: left out
    ])
    assert read_dataset(files, "reentry_summary")["records"] == [
        {"descent_year": 1999, "sat_type_class": "D", "reentry_status_code": "R", "reentry_status_name": "Reentered",
         "reentry_status_interpretation": R_INTERP, "flag_landed": 0, "object_count": 1, "median_days_from_launch_to_descent": 2001},
        {"descent_year": 2026, "sat_type_class": "P", "reentry_status_code": "L", "reentry_status_name": "Landed",
         "reentry_status_interpretation": L_INTERP, "flag_landed": 1, "object_count": 1, "median_days_from_launch_to_descent": 7},
        {"descent_year": 2026, "sat_type_class": "P", "reentry_status_code": "R", "reentry_status_name": "Reentered",
         "reentry_status_interpretation": R_INTERP, "flag_landed": 0, "object_count": 3, "median_days_from_launch_to_descent": 20},
    ]


def test_launch_cohorts_are_the_marts_rows(run_export):
    files = run_export(*ISS, reentries=[reentry_row("S70001")])
    assert read_dataset(files, "reentry_launch_cohorts")["records"] == [
        {"launch_decade": 2010, "sat_type_class": "P", "object_count": 10, "in_orbit_count": 6,
         "descended_to_earth_count": 3, "other_end_count": 1},
        {"launch_decade": 2020, "sat_type_class": "D", "object_count": 4, "in_orbit_count": 1,
         "descended_to_earth_count": 3, "other_end_count": 0},
        {"launch_decade": 2020, "sat_type_class": "P", "object_count": 50, "in_orbit_count": 45,
         "descended_to_earth_count": 5, "other_end_count": 0},
    ]


def test_without_the_reentry_marts_the_tracker_files_are_still_published(run_export, capsys):
    """The first run after this change, or any run whose enrichment unit is held before it has built the re-entry
    marts: the three re-entry datasets are left out and named in the manifest, and history_summary with them (it reads
    dim__reentry_status); everything else is published."""
    files = run_export(*ISS)                                                    # no re-entry marts in the warehouse
    assert set(files) == {"satcat_tle.csv", "last_data_update.csv", "manifest.json", "objects.json.br",
                          "objects.json.gz", "object_detail.json.br", "object_detail.json.gz",
                          "reentry_predictions.json.br", "reentry_predictions.json.gz",   # the tracking unit's
                          "reentry_messages.json.br", "reentry_messages.json.gz",
                          "reentry_objects.json.br", "reentry_objects.json.gz",          # the messages and how each object is built
                          "groupings.json.br", "groupings.json.gz",
                          "history_yearly.json.br", "history_yearly.json.gz",   # reads no re-entry mart
                          "satellite_lifecycle.json.br", "satellite_lifecycle.json.gz", "satellite_lifecycle.csv.zip",
                          "fleet_yearly.json.br", "fleet_yearly.json.gz", "fleet_daily.json.br", "fleet_daily.json.gz",
                          "launches_upcoming.json.br", "launches_upcoming.json.gz",   # nor these (D-118)
                          "launches_past.json.br", "launches_past.json.gz",           # nor these (D-133)
                          "fcc_filings.json.br", "fcc_filings.json.gz",               # nor these (D-140)
                          "fleet_names.json.br", "fleet_names.json.gz",               # nor these (D-120)
                          "transmitters.json.br", "transmitters.json.gz",             # nor these (D-126)
                          "amateur_reports.json.br", "amateur_reports.json.gz",
                          "amateur_names.json.br", "amateur_names.json.gz",
                          "station_crews.json.br", "station_crews.json.gz",           # nor these (D-156)
                          "station_components.json.br", "station_components.json.gz",
                          "debris_breakups.json.br", "debris_breakups.json.gz"}       # nor these (D-125)
    manifest = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    assert [(s["dataset"], s["reason"]) for s in manifest["skipped_datasets"]] == [
        (name, "marts not built yet") for name in sorted(["history_summary", *REENTRY_DATASETS, "reentries_past"])]
    assert not any(f.get("dataset") in {*REENTRY_DATASETS, "reentries_past", "history_summary"} for f in manifest["files"])
    assert "reentries_recent left out (marts not built yet)" in capsys.readouterr().err


# ---- everything that came down, and what keeps a re-entry's page (D-138)

def test_the_past_holds_the_objects_reentry_summary_counts(run_export):
    """Every period, not 12 months; the same rule as reentry_summary, so the two totals agree. GCAT's 0 for a size or a
    weight means not given: null. The weight is the one without fuel where there is one."""
    files = run_export(*ISS, reentries=[
        reentry_row("S00005", gcat_name="Old one", descent_date=datetime(1964, 3, 1), descent_date_precision="month", reentry_status_code="D"),
        reentry_row("S70001"), reentry_row("S70002", reentry_status_code="L"),
        reentry_row("S70003", reentry_status_code="AR"),                        # attached: not its own re-entry
        reentry_row("A09999", satcat_id=None, flag_standard_catalogue=0),       # the auxiliary catalogue
        reentry_row("S70004", descent_date=None), reentry_row("S70005", sat_type_class=None)],
        lifecycle=[lifecycle_row("S70001", mass_kg=800.0, flag_mass_estimated=1), lifecycle_row("S70002", mass_kg=500.0)],
        builds=[dict(jcat="S70001", launch_tag="1998-067", manufacturer_code="NASA", dry_mass_kg=730.0, length_m=0.0, span_m=9.5),
                dict(jcat="S70002", launch_tag="1998-067", manufacturer_code="XYZ", dry_mass_kg=0.0)],
        past={**PAST, "payloads": [("1998-067", "S25544", "Zarya", None, "NASA"), ("1998-067", "S70001", "Itself", None, "NASA"),
                                   ("1998-067", "S80000", None, "Named before launch", "NASA"), ("1998-067", "S80001", "Third", None, "NASA")]})
    records = read_dataset(files, "reentries_past")["records"]
    assert [r["jcat"] for r in records] == ["S00005", "S70001", "S70002"]
    assert len(records) == sum(r["object_count"] for r in read_dataset(files, "reentry_summary")["records"])
    old, one, two = records
    assert (old["descent_date"], old["descent_date_precision"], old["mass_kg"], old["launch_payload_count"]) == ("1964-03-01T00:00:00", "month", None, 0)
    assert (one["mass_kg"], one["flag_mass_estimated"], one["length_m"], one["span_m"]) == (730.0, 1, None, 9.5)
    assert (one["manufacturer_name"], one["launch_site_name"], one["launch_vehicle_type"]) == ("NASA", "Baikonur", "Proton-K")
    assert (one["launch_payload_names"], one["launch_payload_count"]) == (["Zarya", "Named before launch"], 3)   # itself left out
    assert (two["mass_kg"], two["manufacturer_name"], two["launch_payload_count"]) == (500.0, "XYZ", 4)


def test_messages_are_kept_for_a_year_with_what_each_object_is(run_export):
    """An object whose latest message is 11 months old has left reentry_predictions but keeps all its messages here, an
    older one too; one whose latest is 13 months old is gone. Only a catalogued object has facts."""
    kept = [prediction_row(1, 70001, message_epoch=datetime(2025, 10, 1), flag_latest_message=0),
            prediction_row(2, 70001, message_epoch=datetime(2025, 12, 20)), prediction_row(4, 40589)]
    files = run_export(*ISS, reentries=[reentry_row("S70001")], predictions=[*kept, prediction_row(3, 60000, message_epoch=datetime(2025, 10, 18))],
                       lifecycle=[lifecycle_row("S70001", satcat_id=70001, gcat_name="Sat S70001"), lifecycle_row("S60000", satcat_id=60000)])
    doc = read_dataset(files, "reentry_messages")
    assert [r["tip_message_id"] for r in doc["records"]] == [1, 2, 4]
    assert doc["caution"] == read_dataset(files, "reentry_predictions")["caution"] and doc["attribution"] == ["Re-entry forecasts: USSPACECOM via Space-Track.org (TIP messages)"]
    assert [r["tip_message_id"] for r in read_dataset(files, "reentry_predictions")["records"]] == [4]
    objects = read_dataset(files, "reentry_objects")["records"]
    assert [(r["satcat_id"], r["gcat_name"], r["launch_payload_count"]) for r in objects] == [(70001, "Sat S70001", 0)]


def test_a_reentry_dataset_that_fails_its_checks_is_left_out_alone(run_export):
    """A record that breaks app/contracts/reentries_recent.schema.json (a latitude of 95) leaves that dataset, and
    reentries_past with the same record, out of the export; the tracker's files and the other re-entry datasets are published."""
    files = run_export(*ISS, reentries=[reentry_row("S70001", descent_location="10E 95N", descent_longitude=10.0,
                                                    descent_latitude=95.0, flag_descent_location_uncertain=0)])
    assert "reentries_recent.json.br" not in files and "reentries_recent.json.gz" not in files
    assert {"objects.json.br", "object_detail.json.br", "reentry_summary.json.br",
            "reentry_launch_cohorts.json.br", "satcat_tle.csv"} <= set(files)
    skipped = json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"]
    assert [(s["dataset"], s["reason"]) for s in skipped] == [("reentries_past", "failed its checks"), ("reentries_recent", "failed its checks")]
    assert "contract violations" in skipped[0]["detail"]


def test_a_core_dataset_is_never_optional():
    """Only the feature datasets (re-entry history and forecasts, groupings) may be left out; objects and
    object_detail still stop the export (tests above)."""
    assert {n for n, spec in export_app_csvs.DATASETS.items() if spec.get("optional")} == {
        *REENTRY_DATASETS, "reentry_predictions", "reentries_past", "reentry_messages", "reentry_objects", "groupings", "history_summary", "history_yearly",
        "satellite_lifecycle", "fleet_yearly", "fleet_daily", "launches_upcoming", "launches_past", "fleet_names", "debris_breakups",
        "transmitters", "amateur_reports", "amateur_names", "fcc_filings", "station_crews", "station_components"}


def test_an_aggregate_key_must_be_unique_sorted_and_complete(tmp_path, monkeypatch):
    """The composite key check (D-064): the fields taken together are unique, sorted and never null."""
    monkeypatch.setitem(export_app_csvs.DATASETS, "reentry_launch_cohorts",
                        {**export_app_csvs.DATASETS["reentry_launch_cohorts"], "min_records": 1})
    db = build_db(tmp_path / "wh.duckdb", *ISS, reentries=[reentry_row("S70001")])
    con = duckdb.connect(str(db), read_only=True)
    ok = "select * from (values (2010, 'P', 1, 1, 0, 0), (2020, 'D', 1, 1, 0, 0)) as t(launch_decade, sat_type_class, object_count, in_orbit_count, descended_to_earth_count, other_end_count)"
    body, rows = export_app_csvs.build_dataset(con, ok, "reentry_launch_cohorts", "run", "2026-11-29T00:00:00+00:00")
    assert rows == 2 and json.loads(body)["key"] == ["launch_decade", "sat_type_class"]
    for bad in (ok.replace("(2020, 'D'", "(2010, 'P'"),            # the same key twice
                ok.replace("(2010, 'P'", "(2030, 'P'")):            # not sorted
        with pytest.raises(export_app_csvs.ExportError, match="not unique and sorted"):
            export_app_csvs.build_dataset(con, bad, "reentry_launch_cohorts", "run", "2026-11-29T00:00:00+00:00")


# ---- reentry_predictions: Space-Track's TIP messages (roadmap 7.5, D-076)

TIP_CAUTION = ("In the TIP class, LAT / LON values show the location above which an object is predicted to arrive at "
               "10km altitude during its descent, not the predicted Earth impact location.")


def test_predictions_cite_space_track_carry_its_10km_sentence_and_the_tracking_run(run_export):
    files = run_export(*ISS, predictions=[prediction_row(5143)])
    doc = read_dataset(files, "reentry_predictions")
    assert (doc["dataset"], doc["schema"], doc["count"], doc["key"]) == ("reentry_predictions", 1, 1, "tip_message_id")
    assert doc["attribution"] == ["Re-entry forecasts: USSPACECOM via Space-Track.org (TIP messages)"]
    assert doc["caution"] == TIP_CAUTION            # Space-Track's own sentence, verbatim (D-064)
    assert doc["run_id"] == TRACK_RUN               # built by the tracking unit
    manifest = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    listed = {f["file"]: f for f in manifest["files"]}
    for ext in (".json.br", ".json.gz"):
        assert listed["reentry_predictions" + ext]["rows"] == 1


def test_a_prediction_record_uses_the_marts_names_and_space_tracks_values(run_export):
    files = run_export(*ISS, predictions=[prediction_row(5143)])
    assert read_dataset(files, "reentry_predictions")["records"] == [{
        "tip_message_id": 5143, "satcat_id": 40589, "object_name": None, "object_type": None,
        "message_epoch": "2026-11-17T16:52:00", "message_insert_epoch": "2026-11-17T16:58:03",
        "predicted_decay_epoch": "2026-11-17T19:02:00", "decay_window_minutes": 120, "decay_rev_number": 129,
        "decay_direction": "descending", "predicted_latitude": 34.3, "predicted_longitude": 10.3,
        "tip_inclination": 51.6, "next_report_hours": 0, "flag_high_interest": 1, "flag_latest_message": 1}]


def test_predictions_scope_every_message_of_an_object_with_a_recent_one(run_export):
    """GP_LOADED is 18 Nov 2026 03:17:52; an object counts when its latest message is from the 10 days before."""
    files = run_export([master_row(25544), master_row(50001)],
                       [gp_row(25544), gp_row(50001, object_name="STARLINK-1234", object_type="PAYLOAD")],
                       predictions=[
        # still in the element sets: name and type from Space-Track's element set; both its messages, old one too
        prediction_row(9001, 50001, message_epoch=datetime(2026, 11, 1), flag_latest_message=0),
        prediction_row(9005, 50001, message_epoch=datetime(2026, 11, 17, 3, 0)),
        # gone from the element sets (it came down): kept, without a name
        prediction_row(9002, 40589, message_epoch=datetime(2026, 11, 8, 3, 18), flag_latest_message=0),
        prediction_row(9004, 40589, message_epoch=datetime(2026, 11, 8, 3, 18)),          # just inside the 10 days
        # latest message just outside the 10 days: the object and all its messages are left out
        prediction_row(9000, 60001, message_epoch=datetime(2026, 11, 1), flag_latest_message=0),
        prediction_row(9003, 60001, message_epoch=datetime(2026, 11, 8, 3, 17)),
        # a message whose time could not be read is never "recent"
        prediction_row(9006, 60002, message_epoch=None),
    ])
    records = read_dataset(files, "reentry_predictions")["records"]
    assert [(r["tip_message_id"], r["satcat_id"], r["object_name"], r["object_type"], r["flag_latest_message"])
            for r in records] == [
        (9001, 50001, "STARLINK-1234", "PAYLOAD", 0), (9002, 40589, None, None, 0), (9004, 40589, None, None, 1),
        (9005, 50001, "STARLINK-1234", "PAYLOAD", 1)]


def test_a_day_without_forecasts_publishes_an_empty_dataset(run_export):
    files = run_export(*ISS, reentries=[reentry_row("S70001")])           # the forecast mart is there, with no rows
    doc = read_dataset(files, "reentry_predictions")
    assert doc["count"] == 0 and doc["records"] == [] and doc["caution"] == TIP_CAUTION
    assert json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"] == []


def test_values_space_track_left_empty_stay_null(run_export):
    files = run_export(*ISS, predictions=[prediction_row(
        5143, predicted_decay_epoch=None, decay_window_minutes=None, decay_rev_number=None, decay_direction=None,
        predicted_latitude=None, predicted_longitude=None, tip_inclination=None, next_report_hours=None,
        flag_high_interest=None, message_insert_epoch=None)])
    (record,) = read_dataset(files, "reentry_predictions")["records"]
    assert record["tip_message_id"] == 5143 and record["predicted_decay_epoch"] is None
    assert record["predicted_longitude"] is None and record["flag_high_interest"] is None


def test_a_longitude_above_180_is_published_as_space_track_gives_it(run_export):
    files = run_export(*ISS, predictions=[prediction_row(5140, predicted_longitude=215.5)])
    assert read_dataset(files, "reentry_predictions")["records"][0]["predicted_longitude"] == 215.5


def test_without_the_forecast_mart_only_the_datasets_that_read_it_are_left_out(run_export, capsys):
    files = run_export(*ISS, reentries=[reentry_row("S70001")], predictions=None)
    assert "reentry_predictions.json.br" not in files and "objects.json.br" in files
    assert "reentries_recent.json.br" in files
    manifest = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    assert [(s["dataset"], s["reason"]) for s in manifest["skipped_datasets"]] == [
        (name, "marts not built yet") for name in ("reentry_messages", "reentry_objects", "reentry_predictions")]
    assert "reentry_predictions left out (marts not built yet)" in capsys.readouterr().err


def test_a_prediction_that_breaks_the_contract_leaves_only_the_message_datasets_out(run_export):
    files = run_export(*ISS, reentries=[reentry_row("S70001")],
                       predictions=[prediction_row(5143, decay_window_minutes=-5)])   # a window can't be negative
    assert "reentry_predictions.json.br" not in files and "objects.json.br" in files
    skipped = json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"]
    assert [(s["dataset"], s["reason"]) for s in skipped] == [("reentry_messages", "failed its checks"), ("reentry_predictions", "failed its checks")]



# ---- reference datasets (D-082, amended 8 Dec 2026): from the publishers' files the ingest step keeps -------------

REFERENCE_FILES = {"zones": ref_files.tz_archive(),
                   "places": ref_files.ne_file([ref_files.ne_feature(10, "London", "GB", -0.118668, 51.501941, 8567000),
                                                ref_files.ne_feature(20, "Pristina", "-99", 21.165984, 42.66671, 465186),
                                                ref_files.ne_feature(30, "Guildford", "GB", -0.57427, 51.23536, 77057)]),
                   "wmm": ref_files.wmm_archive()}


def test_reference_datasets_are_published_with_their_source(run_export):
    files = run_export(*ISS, reentries=[reentry_row("S70001")], reference=REFERENCE_FILES)
    manifest = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    assert manifest["skipped_datasets"] == []
    listed = {f["file"]: f for f in manifest["files"]}
    labels = {"zones": "Time zones", "places": "Place names", "wmm": "Magnetic model"}
    for name, body in REFERENCE_FILES.items():
        doc = read_dataset(files, name)
        sha = hashlib.sha256(body).hexdigest()
        assert doc["dataset"] == name and doc["schema"] == 1 and doc["count"] == len(doc["records"])
        assert doc["run_id"] == "run_ref" and doc["caution"] is None
        assert doc["attribution"] == [f"{labels[name]}: Publisher of {name}, Title of {name} 1.0 (Public domain)"]
        assert doc["source"]["version"] == "1.0" and doc["source"]["sha256"] == sha
        for ext in (".json.br", ".json.gz"):
            entry = listed[name + ext]
            assert (entry["dataset"], entry["schema"], entry["source_version"], entry["source_sha256"]) == (name, 1, "1.0", sha)
    places = read_dataset(files, "places")
    assert places["key"] == "ne_id" and places["records"][1] == {
        "ne_id": 20, "name": "Pristina", "country": None, "latitude": 42.67, "longitude": 21.17, "population": 465186}
    zones = read_dataset(files, "zones")
    assert zones["key"] == "zone" and {"zone": "Europe/London", "place": "London", "country": "GB",
                                       "latitude": 51.51, "longitude": -0.13} in zones["records"]
    wmm = read_dataset(files, "wmm")
    assert wmm["key"] == ["n", "m"] and wmm["model"]["epoch"] == 2025.0 and len(wmm["records"]) == 90


def test_reference_datasets_not_fetched_yet_are_left_out_alone(run_export, monkeypatch, capsys):
    files = run_export(*ISS, reentries=[reentry_row("S70001")], reference={"zones": REFERENCE_FILES["zones"]})
    pins = list(export_app_csvs.REFERENCE_FILES) + [ref_files.pin("places", b"p"), ref_files.pin("wmm", b"w")]
    monkeypatch.setattr(export_app_csvs, "REFERENCE_FILES", pins)
    db = sorted(files["manifest.json"].parent.parent.glob("wh*.duckdb"))[-1]
    out = files["manifest.json"].parent
    export_app_csvs.export(out, db)
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert [(s["dataset"], s["reason"]) for s in manifest["skipped_datasets"]] == [
        ("places", "not fetched yet"), ("wmm", "not fetched yet")]
    assert "zones.json.br" in {f["file"] for f in manifest["files"]} and "objects.json.br" in {f["file"] for f in manifest["files"]}
    assert "places left out (not fetched yet)" in capsys.readouterr().err


def test_a_stored_reference_file_that_breaks_the_contract_is_left_out(run_export, monkeypatch):
    bad = ref_files.ne_file([ref_files.ne_feature(10, "London", "GB", -0.12, 51.5, 1)] * 3)   # a repeated ne_id
    files = run_export(*ISS, reentries=[reentry_row("S70001")], reference={"places": bad})
    manifest = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    assert [(s["dataset"], s["reason"]) for s in manifest["skipped_datasets"]] == [("places", "failed its checks")]
    assert "places.json.br" not in files and "objects.json.br" in files


# ---- groupings: constellations and satellite systems (roadmap 3.14b)

def test_groupings_carry_the_marts_rows_by_kind_and_name_with_their_credit(run_export):
    """One record per grouping, the mart's own names and values, sorted by kind then name; a CelesTrak grouping keeps
    its null definition and names CelesTrak as its source; the envelope credits CelesTrak and GCAT, has no Space-Track
    caution and carries the enrichment run."""
    kuiper = grouping_row(grouping_name="Kuiper", satellite_count=150, active_satellite_count=150)
    sarsat = grouping_row("system", "Search & Rescue (SARSAT)", satellite_count=60, active_satellite_count=40,
                          flag_hosted_system=1)
    files = run_export(*ISS, groupings=[sarsat, GOES, grouping_row(), kuiper])
    doc = read_dataset(files, "groupings")
    assert (doc["dataset"], doc["schema"], doc["count"]) == ("groupings", 1, 4)
    assert doc["key"] == ["grouping_kind", "grouping_name"]
    assert doc["attribution"] == ["Constellation groups: CelesTrak (Dr T.S. Kelso)",
                                  "Working status: GCAT (J. McDowell, planet4589.org), CC BY 4.0",
                                  "Definitions: the publisher named in each record (definition_source_name, "
                                  "definition_source_url)"]
    assert doc["caution"] is None and doc["run_id"] == ENRICH_RUN
    assert [(r["grouping_kind"], r["grouping_name"]) for r in doc["records"]] == [
        ("constellation", "Kuiper"), ("constellation", "Starlink"), ("system", "GOES"),
        ("system", "Search & Rescue (SARSAT)")]
    assert doc["records"][1] == grouping_row()           # every field, the mart's names and values
    assert doc["records"][2] == GOES
    assert doc["records"][3]["flag_hosted_system"] == 1
    listed = {f["file"]: f for f in json.loads(files["manifest.json"].read_text(encoding="utf-8"))["files"]}
    assert listed["groupings.json.br"]["dataset"] == "groupings" and listed["groupings.json.gz"]["schema"] == 1


def test_without_the_groupings_mart_only_that_dataset_is_left_out(run_export, capsys):
    """The first run after this change, before the enrichment unit has built dim__satellite_grouping."""
    files = run_export(*ISS, reentries=[reentry_row("S70001")], groupings=None)
    assert "groupings.json.br" not in files and {"objects.json.br", "object_detail.json.br"} <= set(files)
    skipped = json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"]
    assert [(s["dataset"], s["reason"]) for s in skipped] == [("groupings", "marts not built yet")]
    assert "groupings left out (marts not built yet)" in capsys.readouterr().err


def test_a_grouping_that_breaks_the_contract_leaves_only_that_dataset_out(run_export):
    """A source link that isn't https (the contract allows https only) leaves the groupings out, nothing else."""
    bad = grouping_row(grouping_source_url="http://celestrak.org/NORAD/elements/")
    files = run_export(*ISS, reentries=[reentry_row("S70001")], groupings=[bad])
    assert "groupings.json.gz" not in files and "objects.json.gz" in files
    skipped = json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"]
    assert [(s["dataset"], s["reason"]) for s in skipped] == [("groupings", "failed its checks")]
    assert "contract violations" in skipped[0]["detail"]


def test_the_groupings_floor_is_set():
    """The real floor: CelesTrak alone lists eight constellation groups and more systems, so fewer than 10 records
    means something upstream broke (the fixture above lowers it to 1)."""
    assert export_app_csvs.DATASETS["groupings"]["min_records"] == 10


# ---- close passes: the screen the pipeline stored in the warehouse (D-097)

def _store_screen(passes, pass_count=None):
    """A function that stores a close-pass screen in a warehouse (scripts/screen_close_passes.py's own store())."""
    mod = export_app_csvs._screen_module()
    start = datetime(2026, 11, 18, 4, 0, tzinfo=timezone.utc)

    def go(db):
        run = {"run_id": "run_screen", "screened_at": start, "window_start": start, "window_hours": 24.0,
               "threshold_km": 1.0, "step_s": 5.0, "min_relative_speed_km_s": 1.0, "objects_screened": 2,
               "scope": "all", "element_source": "spacetrack_gp",
               "pass_count": len(passes) if pass_count is None else pass_count, "workers": 4, "duration_s": 1.0}
        with duckdb.connect(str(db)) as con:
            mod.store(con, passes, run)
    return go


def _pass(when, a, b, miss=0.5):
    def obj(i):
        return {"satcat_id": i, "object_name": f"SAT {i}", "object_type": "PAYLOAD", "operational_status": "Active",
                "owner_country": "United States", "operator_group_name": None, "satellite_constellation_name": None,
                "flag_space_station": 0, "launch_year": 1998, "orbit_class": "LEO", "epoch": "2026-11-18T02:07:12Z", "set_age_h": 2.0,
                "height_km": 420.0, "latitude": 10.0, "longitude": 20.0, "ground_heading_deg": 45.0,
                "position_ecef_km": [6000.0, 1000.0, 2000.0], "velocity_ecef_km_s": [1.0, 7.0, 0.5],
                # the measured prediction error (D-099)
                "error_class": "payload_active", "error_height_band": "lt450", "error_age_bucket": "0_6",
                "error_p50_km": 0.07, "error_p95_km": 0.9}
    return {"closest_utc": when, "miss_km": miss, "relative_speed_km_s": 10.0, "a": obj(a), "b": obj(b),
            "distance_min_p68_km": 0.3, "distance_max_p68_km": 0.7, "distance_min_p95_km": 0.0, "distance_max_p95_km": 1.4}


def test_a_stored_close_pass_screen_is_published_with_its_window(run_export):
    passes = [_pass("2026-11-18T05:00:00.000Z", 25544, 20580), _pass("2026-11-18T06:00:00.000Z", 20580, 25544, 0.2)]
    files = run_export(*ISS, reentries=[reentry_row("S70001")], close_passes=_store_screen(passes))
    doc = json.loads(gzip.decompress(files["close_passes.json.gz"].read_bytes()))
    assert json.loads(brotli.decompress(files["close_passes.json.br"].read_bytes())) == doc
    assert (doc["dataset"], doc["count"], doc["run_id"], doc["window_start"], doc["window_hours"], doc["scope"]) == \
        ("close_passes", 2, "run_screen", "2026-11-18T04:00:00Z", 24.0, "all")
    assert doc["records"] == [{**p, "record_kind": "prediction"} for p in passes]   # labelled predictions (D-111)
    assert doc["attribution"][0] == "Orbital data: USSPACECOM via Space-Track.org" and "conjunction" in doc["caution"]
    manifest = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    entry = {f["file"]: f for f in manifest["files"]}["close_passes.json.gz"]
    assert (entry["dataset"], entry["schema"], entry["rows"]) == ("close_passes", 1, 2)
    # the history's index is left out until the history step has built a day (D-111)
    assert [(s["dataset"], s["reason"]) for s in manifest["skipped_datasets"]] == [
        ("close_pass_history_index", "no history yet")]


def test_without_a_stored_screen_only_close_passes_is_left_out(run_export, capsys):
    files = run_export(*ISS, reentries=[reentry_row("S70001")], close_passes=lambda db: None)
    manifest = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    assert [(s["dataset"], s["reason"]) for s in manifest["skipped_datasets"]] == [
        ("close_passes", "no stored screen"), ("close_pass_history_index", "no history yet")]
    assert "close_passes.json.br" not in files and "objects.json.br" in files and "satcat_tle.csv" in files


def test_a_stored_screen_that_breaks_its_checks_is_left_out_alone(run_export):
    files = run_export(*ISS, reentries=[reentry_row("S70001")],
                       close_passes=_store_screen([_pass("2026-11-18T05:00:00.000Z", 25544, 20580)], pass_count=2))
    manifest = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    assert [(s["dataset"], s["reason"]) for s in manifest["skipped_datasets"]] == [
        ("close_passes", "failed its checks"), ("close_pass_history_index", "no history yet")]
    assert "close_passes.json.br" not in files and "objects.json.br" in files


def _store_history_days(rows):
    """A function that writes rows of screen.close_pass_history_day (the table the history step keeps, D-111)."""
    def go(db):
        hist = export_app_csvs._history_module()
        with duckdb.connect(str(db)) as con:
            hist.ensure_tables(con)
            hist._insert(con, "screen.close_pass_history_day", hist.DAY_COLUMNS, rows)
    return go


def _day_row(day, status="frozen", events=3):
    return {"day": day, "status": status, "events": events, "predicted": 2, "rescreened": 2, "sat_sat": 1, "sat_deb": 1,
            "deb_deb": 1, "predicted_h": 24.0, "rescreened_h": 24.0 if status == "frozen" else 6.0, "gap_h": 0.0,
            "content_sha256": "c" * 64, "br_sha256": "a" * 64, "br_bytes": 100, "gz_sha256": "b" * 64, "gz_bytes": 120,
            "updated_by_run_id": "run_1", "frozen_by_run_id": "run_1" if status == "frozen" else None}


def test_the_close_pass_history_index_lists_every_day_in_the_table(run_export):
    """Every row of the day table is published, sorted by day, with its file checksums (D-111); content_sha256 (the
    pipeline's own change check) is not."""
    rows = [_day_row("2026-11-19", "open", 1), _day_row("2026-11-17"), _day_row("2026-11-18")]

    def both(db):
        _store_screen([_pass("2026-11-18T05:00:00.000Z", 25544, 20580)])(db)
        _store_history_days(rows)(db)
    files = run_export(*ISS, reentries=[reentry_row("S70001")], close_passes=both)
    doc = json.loads(gzip.decompress(files["close_pass_history_index.json.gz"].read_bytes()))
    assert json.loads(brotli.decompress(files["close_pass_history_index.json.br"].read_bytes())) == doc
    assert [r["day"] for r in doc["records"]] == ["2026-11-17", "2026-11-18", "2026-11-19"]
    want = {k: v for k, v in rows[0].items() if k != "content_sha256"}
    assert doc["records"][2] == want
    assert (doc["dataset"], doc["schema"], doc["count"], doc["key"]) == ("close_pass_history_index", 1, 3, "day")
    manifest = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    entry = {f["file"]: f for f in manifest["files"]}["close_pass_history_index.json.gz"]
    assert (entry["dataset"], entry["schema"], entry["rows"]) == ("close_pass_history_index", 1, 3)
    assert manifest["skipped_datasets"] == []


def test_a_history_index_that_breaks_its_contract_is_left_out_alone(run_export):
    bad = {**_day_row("2026-11-17"), "status": "maybe"}
    files = run_export(*ISS, reentries=[reentry_row("S70001")], close_passes=_store_history_days([bad]))
    manifest = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    assert ("close_pass_history_index", "failed its checks") in \
        [(s["dataset"], s["reason"]) for s in manifest["skipped_datasets"]]
    assert "close_pass_history_index.json.gz" not in files and "objects.json.br" in files


# ---- history_summary: whole-history counts from the lifecycle mart (D-086, home page History card)

# One object per case; the expected records below are written out by hand from these rows.
HISTORY_ROWS = [
    lifecycle_row("S00002", launch=datetime(1957, 10, 4), end="came_down_to_earth", earth=0, status="R"),
    lifecycle_row("S00001", "R", launch=datetime(1957, 10, 4), end="came_down_to_earth", earth=0, status="R"),
    lifecycle_row("S45731", launch=datetime(2020, 6, 13), end="came_down_to_earth", earth=0, status="R",
                  name="Starlink", name_source="celestrak_program_majority"),
    lifecycle_row("S44714", launch=datetime(2019, 5, 24), name="Starlink", name_source="celestrak_program_majority",
                  owner="United States"),
    lifecycle_row("S99001", launch=datetime(2026, 11, 26), name="Starlink", name_source="celestrak_family_majority",
                  owner="United States"),
    lifecycle_row("S45131", launch=datetime(2020, 2, 7), name="OneWeb", name_source="celestrak_program_majority",
                  owner="United Kingdom"),
    lifecycle_row("S25544", launch=datetime(1998, 11, 20), name="ISS", name_source="gcat_family"),   # not CelesTrak's;
    # no owner State, so counted in the public-orbit list's 'all' only
    lifecycle_row("S00004", launch=datetime(1958, 2, 1), end="came_down_to_earth", earth=0, status="AR"),  # attached
    lifecycle_row("S24796", launch=datetime(1997, 5, 5), end="lost", earth=0, name="Iridium", name_source="gcat_family"),
    lifecycle_row("S00114", launch=datetime(1959, 9, 12), end="other_end", earth=0),                # impacted the Moon
    lifecycle_row("S99002", "D", launch=None, earth=0),                       # in solar orbit, no launch date
    lifecycle_row("S99003", None, end="came_down_to_earth", earth=0, status="R"),   # a spurious entry: left out
]
HISTORY_KEY = ["sat_type_class", "orbit_end_kind", "flag_earth_orbit", "flag_attached"]
# The Space-Track GP feed, as the master mart holds it: the ISS (S25544) and Starlink S44714 have a public orbit; the
# other working payloads in Earth orbit (S99001, S45131) do not.
HISTORY_GP = ([master_row(25544), master_row(44714, jcat="S44714")], [gp_row(25544), gp_row(44714)])


def history_record(t, kind, earth, attached, count, first, last, constellations=(), public_orbit=()):
    return {"sat_type_class": t, "orbit_end_kind": kind, "flag_earth_orbit": earth, "flag_attached": attached,
            "object_count": count, "first_launch_date": first, "last_launch_date": last,
            "constellation_object_counts": [{"celestrak_constellation_name": n, "object_count": c}
                                            for n, c in constellations],
            "working_public_orbit_counts": [{"breakdown": b, "group_name": g, "flag_space_track_orbit": f,
                                             "object_count": c} for b, g, f, c in public_orbit]}


def test_history_summary_counts_every_object_by_type_and_end(run_export):
    files = run_export(*HISTORY_GP, reentries=[reentry_row("S70001")], lifecycle=HISTORY_ROWS)
    doc = read_dataset(files, "history_summary")
    assert doc["records"] == [
        history_record("D", "in_orbit", 0, 0, 1, None, None),
        history_record("P", "came_down_to_earth", 0, 0, 2, "1957-10-04", "2020-06-13", [("Starlink", 1)]),
        history_record("P", "came_down_to_earth", 0, 1, 1, "1958-02-01", "1958-02-01"),
        history_record("P", "in_orbit", 1, 0, 4, "1998-11-20", "2026-11-26", [("OneWeb", 1), ("Starlink", 2)],
                       [("all", "all", 0, 2), ("all", "all", 1, 2), ("owner_state", "United Kingdom", 0, 1),
                        ("owner_state", "United States", 0, 1), ("owner_state", "United States", 1, 1)]),
        history_record("P", "lost", 0, 0, 1, "1997-05-05", "1997-05-05"),
        history_record("P", "other_end", 0, 0, 1, "1959-09-12", "1959-09-12"),
        history_record("R", "came_down_to_earth", 0, 0, 1, "1957-10-04", "1957-10-04"),
    ]
    # the home card's figures, summed as the app will: 11 objects (the spurious entry left out), 9 payloads,
    # 4 came down (1 attached), 1 lost, 4 in Earth orbit, 3 Starlink payloads
    records = doc["records"]
    assert sum(r["object_count"] for r in records) == 11
    assert sum(r["object_count"] for r in records if r["sat_type_class"] == "P") == 9
    assert sum(r["object_count"] for r in records if r["orbit_end_kind"] == "came_down_to_earth") == 4
    assert sum(r["object_count"] for r in records if r["flag_earth_orbit"] == 1) == 4
    assert sum(c["object_count"] for r in records if r["sat_type_class"] == "P"
               for c in r["constellation_object_counts"] if c["celestrak_constellation_name"] == "Starlink") == 3
    # the landing's "working now, of them N with no public orbit", summed from the 'all' entries
    public = [c for r in records for c in r["working_public_orbit_counts"] if c["breakdown"] == "all"]
    assert sum(c["object_count"] for c in public) == 4
    assert sum(c["object_count"] for c in public if c["flag_space_track_orbit"] == 0) == 2


def test_history_summary_public_orbit_counts_only_working_payloads_in_earth_orbit(run_export):
    """Inactive payloads, rocket stages and payloads out of Earth orbit are not in the list, even when the GP feed has
    them; a GP object GCAT has no record for (no jcat) matches nothing; the record's object_count is unchanged."""
    rows = [lifecycle_row("S25544", owner="United States"),                              # working, public orbit
            lifecycle_row("S19976", owner="United States"),                              # working, no public orbit
            lifecycle_row("S20000", owner="United States", op_end=datetime(2020, 1, 1)),  # inactive, public orbit
            lifecycle_row("S30000", "R", owner="United States"),                         # rocket stage, public orbit
            lifecycle_row("S40000", owner="United States", end="lost", earth=0)]         # lost, public orbit
    master = [master_row(25544), master_row(20000, jcat="S20000"), master_row(30000, jcat="S30000"),
              master_row(40000, jcat="S40000"), master_row(50000, jcat=None, jcat_link_method="none")]
    files = run_export(master, [gp_row(n) for n in (25544, 20000, 30000, 40000, 50000)],
                       reentries=[reentry_row("S70001")], lifecycle=rows)
    records = read_dataset(files, "history_summary")["records"]
    lists = {(r["sat_type_class"], r["orbit_end_kind"]): r["working_public_orbit_counts"] for r in records}
    assert lists == {
        ("P", "in_orbit"): [
            {"breakdown": "all", "group_name": "all", "flag_space_track_orbit": 0, "object_count": 1},
            {"breakdown": "all", "group_name": "all", "flag_space_track_orbit": 1, "object_count": 1},
            {"breakdown": "owner_state", "group_name": "United States", "flag_space_track_orbit": 0, "object_count": 1},
            {"breakdown": "owner_state", "group_name": "United States", "flag_space_track_orbit": 1, "object_count": 1}],
        ("P", "lost"): [],
        ("R", "in_orbit"): [],
    }
    assert next(r["object_count"] for r in records if r["sat_type_class"] == "P" and r["orbit_end_kind"] == "in_orbit") == 3


def test_history_summary_envelope_cites_gcat_celestrak_space_track_and_the_enrichment_run(run_export):
    files = run_export(*HISTORY_GP, reentries=[reentry_row("S70001")], lifecycle=HISTORY_ROWS)
    doc = read_dataset(files, "history_summary")
    assert doc["dataset"] == "history_summary" and doc["schema"] == 1 and doc["count"] == len(doc["records"]) == 7
    assert doc["key"] == HISTORY_KEY
    assert doc["attribution"] == ["Catalogue history: GCAT (J. McDowell, planet4589.org), CC BY 4.0",
                                  "Constellation groups: CelesTrak (Dr T.S. Kelso)",
                                  "Public orbits: USSPACECOM via Space-Track.org"]
    assert doc["caution"] is None                 # no Space-Track field (no element set), only GP-feed membership
    assert doc["run_id"] == ENRICH_RUN
    listed = {f["file"]: f for f in json.loads(files["manifest.json"].read_text(encoding="utf-8"))["files"]}
    assert listed["history_summary.json.br"]["dataset"] == "history_summary"
    assert listed["history_summary.json.gz"]["schema"] == 1


def test_without_the_lifecycle_mart_only_the_history_datasets_are_left_out(run_export, capsys):
    files = run_export(*ISS, reentries=[reentry_row("S70001")], lifecycle=None)
    assert "history_summary.json.br" not in files and {"objects.json.br", "reentry_summary.json.br"} <= set(files)
    assert "history_yearly.json.br" not in files
    skipped = json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"]
    assert [(s["dataset"], s["reason"]) for s in skipped] == [("debris_breakups", "marts not built yet"),
                                                               ("fleet_daily", "marts not built yet"),
                                                               ("fleet_yearly", "marts not built yet"),
                                                               ("history_summary", "marts not built yet"),
                                                               ("history_yearly", "marts not built yet"),
                                                               ("launches_past", "marts not built yet"),
                                                               ("reentries_past", "marts not built yet"),
                                                               ("reentry_objects", "marts not built yet"),
                                                               ("satellite_lifecycle", "marts not built yet")]
    assert "history_summary left out (marts not built yet)" in capsys.readouterr().err


def test_an_end_kind_the_contract_does_not_know_leaves_only_the_datasets_that_carry_it_out(run_export):
    """orbit_end_kind is the mart's four values; a fifth breaks history_summary's and satellite_lifecycle's contracts,
    so those two alone are left out (history_yearly and fleet_yearly carry no end kind and are published)."""
    files = run_export(*ISS, reentries=[reentry_row("S70001")],
                       lifecycle=[lifecycle_row("S00114", end="exploded", earth=0, current_operator_group_name="OKB-1")])
    assert "history_summary.json.gz" not in files and "satellite_lifecycle.json.gz" not in files
    assert {"objects.json.gz", "history_yearly.json.gz", "fleet_yearly.json.gz"} <= set(files)
    skipped = json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"]
    assert [(s["dataset"], s["reason"]) for s in skipped] == [("history_summary", "failed its checks"),
                                                               ("satellite_lifecycle", "failed its checks")]
    assert all("contract violations" in s["detail"] for s in skipped)


def test_the_history_summary_floor_is_set():
    """Four broad types, each with objects in orbit and objects that came down: fewer than 8 records means a break."""
    assert export_app_csvs.DATASETS["history_summary"]["min_records"] == 8


# ---- history_yearly: yearly counts since 1957 from the lifecycle and launch marts (D-086, History "Over time")

# One object per case; the expected counts below are worked out by hand from these rows. The last entry year is 2020,
# so the years run 1957 to 2020.
YEARLY_ROWS = [
    lifecycle_row("S00002", launch=datetime(1957, 10, 4), end="came_down_to_earth", earth=0, status="R",
                  descent=datetime(1958, 1, 4), owner="USSR", purpose="Science", regime="LEO",
                  op_end=datetime(1958, 1, 4), operator="OKB-1", classes=["Civil"]),
    lifecycle_row("S00001", "R", launch=datetime(1957, 10, 4), end="came_down_to_earth", earth=0, status="R",
                  descent=datetime(1957, 12, 1), owner="USSR"),
    # Fengyun 1C debris: launched 1999 with its parent, made by the 2007 test, so it enters orbit in 2007
    lifecycle_row("S29700", "D", launch=datetime(1999, 5, 10), separation=datetime(2007, 1, 11), owner="China",
                  regime="LEO"),
    lifecycle_row("S45131", launch=datetime(2020, 2, 7), owner="United States", purpose="Communications",
                  regime="LEO", name="Starlink", name_source="celestrak_program_majority", operator="SpaceX",
                  classes=["Business (commercial)"]),
    # a GPS satellite that stopped working in 2010 and is still up: working at the end of 1978 to 2009 only
    lifecycle_row("S10684", launch=datetime(1978, 2, 22), owner="United States", purpose="Navigation", regime="MEO",
                  op_end=datetime(2010, 3, 1), system="GPS", operator="USSF SSC", classes=["Civil", "Defense"]),
    lifecycle_row("S24796", launch=datetime(1997, 5, 5), end="lost", earth=0, owner="United States"),   # no end date
    lifecycle_row("S99002", launch=None, owner="Japan"),                        # no launch date: no year to count in
    lifecycle_row("S99003", None, launch=datetime(2000, 1, 1)),                 # a spurious entry: left out
]
YEARLY_LAUNCHES = [
    launch_row("1957-001", datetime(1957, 10, 4), site="TTMTR", brand="Sputnik"),
    launch_row("2020-010", datetime(2020, 2, 7)),
    launch_row("2020-010", datetime(2020, 2, 7)),                               # a second payload of the same launch
    launch_row("2020-S01", datetime(2020, 3, 1), category="S"),                 # suborbital: not a launch to orbit
    launch_row("2020-049", datetime(2020, 7, 23), category="D"),                # to Mars: beyond orbit, and a launch (D-143)
]


def yearly(files):
    """The dataset, and its counts summed over object_kind, keyed (measure, breakdown, group, year)."""
    doc = read_dataset(files, "history_yearly")
    d = {}
    for r in doc["records"]:
        k = (r["measure"], r["breakdown"], r["group_name"], r["year"])
        d[k] = d.get(k, 0) + r["object_count"]
    return doc, d


def yearly_detail(files):
    """Counts keyed by the full record key (measure, breakdown, group, object_kind, year)."""
    doc = read_dataset(files, "history_yearly")
    return {(r["measure"], r["breakdown"], r["group_name"], r["object_kind"], r["year"]):
            r["object_count"] for r in doc["records"]}


def test_history_yearly_counts_objects_in_orbit_at_each_year_end(run_export):
    _, d = yearly(run_export(*ISS, lifecycle=YEARLY_ROWS, launches=YEARLY_LAUNCHES))
    in_orbit = {y: d.get(("in_orbit_end_of_year", "all", "all", y), 0) for y in range(1957, 2021)}
    # Sputnik 1 at the end of 1957 (it came down in 1958); the rocket stage came down in 1957; nothing from 1958 to
    # 2006 (the lost payload has no end date, so no past year counts it); the debris from 2007; the Starlink in 2020
    # (and the GPS satellite from 1978 on)
    gps = {y: int(y >= 1978) for y in range(1957, 2021)}
    assert in_orbit[1957] == 1 and all(in_orbit[y] == gps[y] for y in range(1958, 2007))
    assert all(in_orbit[y] == 1 + gps[y] for y in range(2007, 2020)) and in_orbit[2020] == 3
    assert max(y for (_, _, _, y) in d) == 2020                                 # the latest entry year


def test_history_yearly_dates_debris_from_its_separation_not_its_parents_launch(run_export):
    d = yearly_detail(run_export(*ISS, lifecycle=YEARLY_ROWS, launches=YEARLY_LAUNCHES))
    assert ("entered_orbit", "all", "all", "debris", 1999) not in d
    assert d[("entered_orbit", "all", "all", "debris", 2007)] == 1
    assert ("in_orbit_end_of_year", "all", "all", "debris", 2006) not in d
    assert d[("in_orbit_end_of_year", "all", "all", "debris", 2007)] == 1


def test_history_yearly_counts_entries_and_descents_by_year(run_export):
    _, d = yearly(run_export(*ISS, lifecycle=YEARLY_ROWS, launches=YEARLY_LAUNCHES))
    assert d[("entered_orbit", "all", "all", 1957)] == 2 and d[("entered_orbit", "all", "all", 1997)] == 1
    assert d[("came_down", "all", "all", 1957)] == 1 and d[("came_down", "all", "all", 1958)] == 1
    assert yearly_detail(run_export(*ISS, lifecycle=YEARLY_ROWS, launches=YEARLY_LAUNCHES))[
        ("came_down", "all", "all", "rocket_stage", 1957)] == 1
    assert sum(v for (m, b, _, _), v in d.items() if m == "entered_orbit" and b == "all") == 6   # no date, spurious


def test_history_yearly_breaks_payloads_down_by_owner_mission_orbit_and_constellation(run_export):
    _, d = yearly(run_export(*ISS, lifecycle=YEARLY_ROWS, launches=YEARLY_LAUNCHES))
    assert d[("in_orbit_end_of_year", "owner_state", "USSR", 1957)] == 1     # owner at launch
    assert d[("in_orbit_end_of_year", "purpose_group", "Communications", 2020)] == 1
    assert d[("came_down", "orbit_class", "LEO", 1958)] == 1
    assert d[("in_orbit_end_of_year", "orbit_class", "MEO", 1990)] == 1
    assert d[("in_orbit_end_of_year", "constellation", "Starlink", 2020)] == 1
    assert d[("in_orbit_end_of_year", "satellite_system", "GPS", 1978)] == 1
    assert d[("entered_orbit", "operator_group", "SpaceX", 2020)] == 1
    assert not any(b == "owner_state" and g is None for (_, b, g, _) in d)


def test_history_yearly_owner_and_orbit_cover_every_kind_of_object(run_export):
    d = yearly_detail(run_export(*ISS, lifecycle=YEARLY_ROWS, launches=YEARLY_LAUNCHES))
    assert d[("entered_orbit", "owner_state", "China", "debris", 2007)] == 1           # debris by owner
    assert d[("in_orbit_end_of_year", "orbit_class", "LEO", "debris", 2007)] == 1      # debris by orbit
    assert d[("came_down", "owner_state", "USSR", "rocket_stage", 1957)] == 1                # a rocket stage by owner
    assert not any(b in ("purpose_group", "constellation", "satellite_system", "ownership_class", "operator_group")
                   and not k.startswith("payload") for (_, b, _, k, _) in d)   # payload-only breakdowns


def test_history_yearly_splits_payloads_in_orbit_into_working_and_not(run_export):
    d = yearly_detail(run_export(*ISS, lifecycle=YEARLY_ROWS, launches=YEARLY_LAUNCHES))
    gps = ("in_orbit_end_of_year", "satellite_system", "GPS")
    # its operations ended in 2010: working on 31 December up to 2009, inactive from 2010
    assert d[(*gps, "payload_working", 1978)] == 1 and d[(*gps, "payload_working", 2009)] == 1
    assert (*gps, "payload_inactive", 2009) not in d and d[(*gps, "payload_inactive", 2010)] == 1
    assert (*gps, "payload_working", 2010) not in d
    assert d[("in_orbit_end_of_year", "all", "all", "payload_working", 2020)] == 1      # the Starlink
    assert d[("in_orbit_end_of_year", "all", "all", "payload_inactive", 2020)] == 1     # the GPS satellite
    # the split is for objects in orbit only; entries and descents count "payload", launches "orbital_launch"
    assert not any(k in ("payload_working", "payload_inactive") for (m, _, _, k, _) in d if m != "in_orbit_end_of_year")
    assert all(k == "orbital_launch" for (m, _, _, k, _) in d if m == "orbital_launches")


def test_history_yearly_counts_a_payload_in_each_of_its_ownership_classes(run_export):
    _, d = yearly(run_export(*ISS, lifecycle=YEARLY_ROWS, launches=YEARLY_LAUNCHES))
    assert d[("entered_orbit", "ownership_class", "Civil", 1978)] == 1
    assert d[("entered_orbit", "ownership_class", "Defense", 1978)] == 1


def test_history_yearly_counts_orbital_launches_once_each(run_export):
    _, d = yearly(run_export(*ISS, lifecycle=YEARLY_ROWS, launches=YEARLY_LAUNCHES))
    assert d[("orbital_launches", "all", "all", 1957)] == 1
    assert d[("orbital_launches", "all", "all", 2020)] == 2                  # two payloads, one launch; Mars counts; suborbital out
    assert d[("orbital_launches", "launch_site", "Baikonur", 1957)] == 1
    assert d[("orbital_launches", "launch_site_country", "United States", 2020)] == 2
    assert d[("orbital_launches", "launch_vehicle_brand", "Falcon", 2020)] == 2


def test_history_yearly_counts_the_launches_the_launch_list_does(run_export):
    """D-143: failures count, rockets lost or stopped before lift-off don't, and the two datasets give one total."""
    past = past_with_failures()
    past["launches"] += [past_row("2026-F08", datetime(2026, 11, 8), launch_outcome="Pad explosion"),
                         past_row("2026-F09", datetime(2026, 11, 9), launch_outcome="Pad abort")]
    files = run_export(*ISS, past=past)
    _, d = yearly(files)
    listed = [r for r in read_dataset(files, "launches_past")["records"] if not r["launch_outcome"].startswith("Pad")]
    counted = {y: sum(r["launch_datetime"].startswith(str(y)) for r in listed) for y in (1998, 2024, 2026)}
    assert counted == {1998: 1, 2024: 1, 2026: 1}
    assert {y: d.get(("orbital_launches", "all", "all", y), 0) for y in counted} == counted


def test_history_yearly_counts_a_sea_launch_under_its_operators_country(run_export):
    # D-113: Sea Launch's Kiritimati area reads United States (its operator's state), so its launches join Cape
    # Canaveral's under one country, and no "At sea" group appears.
    launches = YEARLY_LAUNCHES + [launch_row("2020-SEA", datetime(2020, 5, 1), site="KLA", brand="Zenit")]
    _, d = yearly(run_export(*ISS, lifecycle=YEARLY_ROWS, launches=launches))
    assert d[("orbital_launches", "launch_site_country", "United States", 2020)] == 3
    assert d[("orbital_launches", "launch_site", "Kirimati", 2020)] == 1
    assert not any(k[1] == "launch_site_country" and k[2] == "At sea" for k in d)


def test_history_yearly_envelope_and_key(run_export):
    doc, _ = yearly(run_export(*ISS, lifecycle=YEARLY_ROWS, launches=YEARLY_LAUNCHES))
    assert doc["dataset"] == "history_yearly" and doc["schema"] == 1 and doc["count"] == len(doc["records"])
    assert doc["key"] == ["measure", "breakdown", "group_name", "object_kind", "year"]
    assert doc["attribution"] == ["Catalogue history: GCAT (J. McDowell, planet4589.org), CC BY 4.0",
                                  "Constellation groups: CelesTrak (Dr T.S. Kelso)"]
    assert doc["caution"] is None and doc["run_id"] == ENRICH_RUN
    assert all(r["object_count"] > 0 for r in doc["records"])               # zero counts left out


def test_without_the_launch_marts_only_the_datasets_that_read_them_are_left_out(run_export):
    files = run_export(*ISS, reentries=[reentry_row("S70001")], launches=None)
    assert "history_yearly.json.br" not in files and "history_summary.json.br" in files
    skipped = json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"]
    assert [(s["dataset"], s["reason"]) for s in skipped] == [("history_yearly", "marts not built yet"),
                                                               ("launches_past", "marts not built yet"),
                                                               ("reentries_past", "marts not built yet"),
                                                               ("reentry_objects", "marts not built yet")]


def test_upcoming_launches_are_published_with_launch_library_2s_credit(run_export):
    """D-118: the launches_upcoming dataset, keyed by LL2's id, its times in the contract's form, fetched_at from the
    mart's load time, and the credit as the envelope's attribution (no caution: no Space-Track field)."""
    files = run_export(*ISS, reentries=[reentry_row("S70001")])
    doc = json.loads(gzip.decompress(files["launches_upcoming.json.gz"].read_bytes()))
    assert doc["key"] == "ll2_launch_id" and doc["count"] == 1 and doc["caution"] is None
    assert doc["attribution"] == ["Upcoming launches: Launch Library 2 (The Space Devs)"]
    r = doc["records"][0]
    assert r["ll2_net"] == "2026-12-23T22:49:25" and r["fetched_at"] == "2026-12-23T17:33:11"
    assert r["ll2_mission_name"] == "Starlink Group 15-21" and r["flag_date_confirmed"] == 1
    assert (r["ll2_pad_latitude"], r["ll2_pad_longitude"]) == (34.632, -120.611)   # Space Launch Complex 4E, for the globes


def test_without_the_upcoming_launches_mart_only_launches_upcoming_is_left_out(run_export):
    files = run_export(*ISS, reentries=[reentry_row("S70001")], upcoming=None)
    assert "launches_upcoming.json.br" not in files and "history_yearly.json.br" in files
    skipped = json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"]
    assert [(s["dataset"], s["reason"]) for s in skipped] == [("launches_upcoming", "marts not built yet")]


def test_an_upcoming_launch_that_breaks_the_contract_leaves_only_that_dataset_out(run_export):
    files = run_export(*ISS, reentries=[reentry_row("S70001")], upcoming=[upcoming_row(ll2_status_code=None)])
    assert "launches_upcoming.json.br" not in files and "objects.json.br" in files
    skipped = json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"]
    assert [s["dataset"] for s in skipped] == ["launches_upcoming"]


def test_fcc_filings_are_published_with_the_fccs_sentence_and_credit(run_export):
    """D-140: one record per file number, the FCC's sentence beside the figure, its notices nested, fetched_at from the last
    reading, the FCC credited and no caution (no Space-Track field)."""
    doc = read_dataset(run_export(*ISS), "fcc_filings")
    assert doc["key"] == "fcc_file_number" and doc["count"] == 1 and doc["caution"] is None and doc["run_id"] == ENRICH_RUN
    assert doc["attribution"] == ["Satellite filings: US Federal Communications Commission (FCC)",
                                  "Source: FCC, International Communications Filing System (ICFS)"]
    r = doc["records"][0]
    assert (r["fcc_satellite_count"], r["fcc_request_sentence"], r["fcc_accepted_date"]) == (51600, FCC_SENTENCE, "2026-04-17")
    assert r["fetched_at"] == "2026-12-30T10:00:00"
    assert [(n["fcc_notice_id"], n["fcc_notice_url"], n["fcc_sentence"]) for n in r["notices"]] == [("DOC-420864", FCC_URL, FCC_SENTENCE)]
    # the filing system's fields (D-146) ride beside the notice's, under the FCC's own names, and say when they were read
    assert (r["flag_icfs_record"], r["icfs_state"], r["icfs_applicant_frn"], r["fcc_orbit_type"]) == (1, "Pending Review", "0025985060", "NGSO")
    assert (r["icfs_312_nature_of_service_list"], r["fcc_frequency_bands"]) == (["Fixed-Satellite Service"], ["Ku", "Ka"])
    assert (r["icfs_date_filed"], r["icfs_read_at"], r["icfs_fetched_at"]) == ("2026-03-19T21:04:50", "2026-12-31T04:00:00", "2026-12-31T10:00:00")
    assert r["fcc_satellite_count_source"] == "fcc_notice_sentence"


def test_a_filing_only_the_filing_system_holds_is_published_without_notices(run_export):
    """D-146: most filings are older than the notices read (January 2026 on). They are published with an empty `notices`,
    no sentence and no count, never left out and never given a count from anywhere else."""
    old = filing("SAT-LOA-20200526-00055", fcc_filing_type=None, fcc_applicant_name=None, fcc_call_sign=None, fcc_filed_date=None,
                 fcc_accepted_date=None, fcc_request_notice_id=None, fcc_request_notice_url=None, fcc_request_sentence=None,
                 fcc_satellite_count=None, flag_satellite_count_is_maximum=None, fcc_satellite_count_source=None,
                 icfs_applicant_name="Space Exploration Holdings, LLC", icfs_state="Closed", icfs_last_action="DIP")
    records = read_dataset(run_export(*ISS, filings=[filing(), old]), "fcc_filings")["records"]
    assert [r["fcc_file_number"] for r in records] == ["SAT-LOA-20200526-00055", "SAT-LOA-20260310-00118"]
    r = records[0]
    assert r["notices"] == [] and r["fcc_satellite_count"] is None and r["fcc_request_sentence"] is None
    assert (r["icfs_applicant_name"], r["icfs_state"], r["icfs_last_action"]) == ("Space Exploration Holdings, LLC", "Closed", "DIP")


def test_a_filing_that_breaks_the_contract_is_left_out_alone(run_export, capsys):
    """Read from free text, so one odd notice must not cost the dataset: the record goes, the file and the rest stay, and the
    manifest says how many went."""
    rows = [filing(f"SAT-LOA-20260310-{n:05d}") for n in range(20)]
    rows[3]["fcc_satellite_count"] = 0
    files = run_export(*ISS, reentries=[reentry_row("S70001")], filings=rows)
    numbers = [r["fcc_file_number"] for r in read_dataset(files, "fcc_filings")["records"]]
    assert numbers == [r["fcc_file_number"] for i, r in enumerate(rows) if i != 3]
    manifest = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    assert manifest["skipped_datasets"] == []
    assert {f["file"]: f["records_left_out"] for f in manifest["files"] if "records_left_out" in f} == {
        "fcc_filings.json.br": 1, "fcc_filings.json.gz": 1}
    assert "fcc_filings: 1 of 20 records left out" in capsys.readouterr().err


@pytest.mark.parametrize("filings, reason", [
    (None, "marts not built yet"),
    ([filing(f"SAT-LOA-20260310-{n:05d}", fcc_satellite_count=0) for n in range(20)], "failed its checks")])
def test_without_usable_filings_only_fcc_filings_is_left_out(run_export, filings, reason):
    files = run_export(*ISS, reentries=[reentry_row("S70001")], filings=filings)
    assert "fcc_filings.json.br" not in files and {"objects.json.br", "launches_past.json.br", "satcat_tle.csv"} <= set(files)
    skipped = json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"]
    assert [(s["dataset"], s["reason"]) for s in skipped] == [("fcc_filings", reason)]


def past_with_failures():
    return {"launches": [*PAST["launches"],
                         past_row("2024-129", datetime(2024, 7, 12, 2, 35), launch_vehicle_variant="FT5", launch_mission_name="Starlink Group 9-3",
                                  launch_outcome="Failure", launch_success_fraction=0.4, launch_failure_type="SnR",
                                  launch_failure_meaning="Failure of stage n to restart for burn 2 or later",
                                  launch_failure_stage=2, launch_notes="Stage 2 no restart"),
                         past_row("2026-F07", datetime(2026, 11, 3, 12, 0), rocket="Vulcan", launch_agency_code="ULAX",
                                  launch_outcome="Failure", launch_success_fraction=0.0, insertion_apogee_km=120.0, insertion_apogee_flag="?"),
                         past_row("2026-N01", datetime(2026, 11, 4), launch_category="N")],
            "payloads": [*PAST["payloads"], ("2024-129", "S60235", "Starlink 11253", None, "SPX"), ("2024-129", "S60236", "Starlink 11254", "?", "SPX"),
                         ("2024-129", "A11255", "Starlink 11255", None, "SPX")],
            # no launch log entry for Vulcan's: the failed payloads stand in, without the rocket's own parts
            "failed": [("2026-F07", "F01901", "P", "Kuiper KA-05", "KA05", "KUIP"), ("2026-F07", "F01902", "R2", "Centaur", None, "ULAX")],
            "orgs": [*PAST["orgs"], ("KUIP", "Kuiper Systems", "Kuiper Systems", "US")]}


def test_past_launches_say_how_each_ended_and_what_was_lost(run_export):
    """D-133, D-135: one record per launch meant to reach orbit, sorted by tag. A failed one lists its payloads: those that
    reached a wrong orbit with what became of them, and those that reached none; a success gives only their number."""
    life = [*LIFECYCLE, lifecycle_row("S60235", name="Starlink", end="came_down_to_earth", earth=0, descent=datetime(2024, 7, 20)),
            lifecycle_row("S60236", name="Starlink")]
    doc = read_dataset(run_export(*ISS, past=past_with_failures(), lifecycle=life), "launches_past")
    assert doc["key"] == "launch_tag" and doc["caution"] is None and doc["attribution"][0].startswith("Past launches: GCAT")
    rows = {r["launch_tag"]: r for r in doc["records"]}
    assert list(rows) == ["1998-067", "2024-129", "2026-F07"]      # no near-orbital test (N)
    zarya, starlink, vulcan = rows.values()
    assert (zarya["launch_site_name"], zarya["payload_count"], zarya["payload_owner_name"], zarya["payloads"]) == ("Baikonur", 1, "NASA", None)
    assert (starlink["payload_count"], starlink["payload_constellation_name"], starlink["launch_agency_name"]) == (3, "Starlink", "SpaceX")
    assert [(p["payload_name"], p["flag_reached_orbit"], p["flag_in_orbit"], p["descent_date"]) for p in starlink["payloads"]] == [
        ("Starlink 11255", 1, None, None), ("Starlink 11253", 1, 0, "2024-07-20"), ("Starlink 11254", 1, 1, None)]
    assert vulcan["payloads"] == [{"payload_name": "KA05", "owner_name": "Kuiper Systems", "flag_reached_orbit": 0, "flag_in_orbit": None,
                                   "descent_date": None}]
    assert (vulcan["payload_count"], vulcan["launch_agency_name"], vulcan["insertion_apogee_flag"]) == (1, "ULAX", "?")


def test_past_launches_say_who_launched_them_and_where_they_went(run_export):
    """D-143: the pad, the launching organisation's state, the middle of the satellites' first orbits (the stages' only without
    satellites), and what a launch carried that is numbered under the space station's launch."""
    past = {"launches": [*PAST["launches"], past_row("2020-010", datetime(2020, 2, 7), launch_pad="LC40"),
                         past_row("2018-101", datetime(2018, 12, 5)), past_row("2021-001", datetime(2021, 1, 5), launch_agency_code="SPX/NASA"),
                         past_row("2022-001", datetime(2022, 1, 5), launch_agency_code="ZZZ")],
            "payloads": PAST["payloads"], "failed": [], "orgs": PAST["orgs"]}
    life = [*LIFECYCLE, *(lifecycle_row(j, c, cospar_id=n) for j, c, n in (
        ("S1", "P", "2020-010A"), ("S2", "P", "2020-010B"), ("S3", "P", "2020-010C"), ("S4", "R", "2020-010D"),
        ("S5", "P", "1998-067PY"), ("S6", "R", "2018-101B"), ("S7", "D", None), ("S8", "P", "2021-001A")))]
    orbit = lambda j, t, i, a: {"jcat": j, "launch_tag": t, "canonical_inclination_deg": i, "canonical_apogee_km": a}  # noqa: E731
    builds = [orbit("S1", "2020-010", 53.0, 280), orbit("S2", "2020-010", 53.2, 290), orbit("S3", "2020-010", 97.0, 900),
              orbit("S4", "2020-010", 10.0, 30000), orbit("S5", "2018-101", None, None), orbit("S6", "2018-101", 51.6, 400),
              orbit("S7", None, 51.6, 400), orbit("S8", "2021-001", 28.5, float("inf"))]
    rows = {r["launch_tag"]: r for r in read_dataset(run_export(*ISS, past=past, lifecycle=life, builds=builds), "launches_past")["records"]}
    where = lambda t: (rows[t]["launch_orbit_inclination_deg"], rows[t]["launch_orbit_apogee_km"])  # noqa: E731
    assert where("2020-010") == (53.2, 290) and where("2018-101") == (51.6, 400) and where("2021-001") == (28.5, None)
    assert where("2022-001") == (None, None)
    assert (rows["2020-010"]["launch_pad"], rows["2020-010"]["launch_agency_state_code"], rows["2020-010"]["launch_agency_state_name"]) == ("LC40", "US", "USA")
    assert rows["2021-001"]["launch_agency_state_code"] == "US" and rows["2021-001"]["launch_agency_full_name"] == "SpaceX"
    assert rows["2022-001"]["launch_agency_state_code"] is None and rows["2022-001"]["launch_agency_full_name"] is None
    assert rows["2018-101"]["objects_catalogued_elsewhere"] == ["S5"] and rows["2020-010"]["objects_catalogued_elsewhere"] == []


def test_without_the_launch_list_only_the_datasets_that_read_it_are_left_out(run_export):
    files = run_export(*ISS, reentries=[reentry_row("S70001")], past=None)
    assert "launches_past.json.br" not in files and "launches_upcoming.json.br" in files
    skipped = json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"]
    assert [(s["dataset"], s["reason"]) for s in skipped] == [
        (name, "marts not built yet") for name in ("history_yearly", "launches_past", "reentries_past", "reentry_objects")]


def test_a_past_launch_that_breaks_the_contract_leaves_only_that_dataset_out(run_export):
    past = {**PAST, "launches": [past_row("1998-067", datetime(1998, 11, 20), launch_outcome="Lost")]}
    files = run_export(*ISS, reentries=[reentry_row("S70001")], past=past)
    assert "launches_past.json.br" not in files and "objects.json.br" in files
    skipped = json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"]
    assert [(s["dataset"], s["reason"]) for s in skipped] == [("launches_past", "failed its checks")]
    assert export_app_csvs.DATASETS["launches_past"]["optional"]


def test_the_history_yearly_floor_is_set():
    """Every year since 1957 has a launch, an object in orbit and an entry: fewer than 200 records means a break."""
    assert export_app_csvs.DATASETS["history_yearly"]["min_records"] == 200


# ---- satellite_lifecycle, "Full history": one record per lifecycle mart row (D-086 decision 4) ----------------------

# Starlink 1465 (NORAD 45731), launched 2020-01-29, came down in 2026; Luna 2, which impacted the Moon; a piece of
# debris GCAT has not numbered (no satcat_id). Values written out here, as the mart would hold them.
STARLINK = lifecycle_row(
    "S45731", launch=datetime(2020, 1, 29), end="came_down_to_earth", earth=0, status="R",
    name="Starlink", name_source="celestrak_program_majority", descent=datetime(2026, 3, 2, 14, 7, 0),
    owner="United States", purpose="Communications", regime="LEO", op_end=datetime(2025, 11, 1), operator="SpaceX",
    classes=["Business (commercial)"], satcat_id=45731, cospar_id="2020-006AR", gcat_name="Starlink 1465",
    sat_type="P", gcat_launch_date_start=datetime(2020, 1, 29), gcat_launch_date_end=datetime(2020, 1, 30),
    gcat_launch_date_precision="day", end_operation_date_precision="month?", end_operation_date_month_band="month_known",
    descent_date_precision="minute", descent_date_month_band="month_known", operational_status="Inactive",
    current_status="Reentered Earth atmosphere", owner_code="SPXS", operator_name="SpaceX", owner_state_code="US",
    flag_owner_state_is_org=0, current_owner_code="SPXS", current_operator_group_name="SpaceX",
    current_owner_state_code="US", current_owner_state_name="United States", flag_current_owner_state_is_org=0,
    mass_kg=260.0, flag_mass_estimated=1, satellite_program="Starlink", satellite_program_family="Starlink",
    mission_details_source="own", orbit_regime="LLEO", flag_still_transmitting=0)
LUNA_2 = lifecycle_row("S00114", launch=datetime(1959, 9, 12), end="other_end", earth=0, owner="Soviet Union",
                       descent=datetime(1959, 9, 13, 21, 2, 24), satcat_id=114, gcat_name="AMS Luna-2",
                       current_status="Impacted Luna", orbit_regime="CLO", mass_kg=390.2, current_owner_code="OKB1",
                       current_operator_group_name="OKB-1", current_owner_state_code="SU",
                       current_owner_state_name="Soviet Union", flag_current_owner_state_is_org=0)
UNNUMBERED = lifecycle_row("S99999", sat_type_class="D", launch=None, end="in_orbit", earth=1, satcat_id=None,
                           mass_kg=0.0, ownership_class_labels=[])


def lifecycle_records(files):
    doc = read_dataset(files, "satellite_lifecycle")
    return doc, {r["jcat"]: r for r in doc["records"]}


def test_full_history_has_one_record_per_mart_row_with_every_column(run_export):
    files = run_export(*ISS, lifecycle=[UNNUMBERED, STARLINK, LUNA_2])
    doc, records = lifecycle_records(files)
    assert [r["jcat"] for r in doc["records"]] == ["S00114", "S45731", "S99999"]   # every row, sorted by jcat
    assert doc["count"] == 3
    expected_fields = [c for c in LIFECYCLE_TYPES if c not in ("inserted_date_time", "inserted_by")]
    assert all(list(r) == expected_fields for r in doc["records"])   # the mart's names and order, jcat first
    s = records["S45731"]
    assert (s["satcat_id"], s["gcat_name"], s["sat_type_class"], s["orbit_end_kind"]) == (45731, "Starlink 1465", "P",
                                                                                         "came_down_to_earth")
    # launch dates to the day; every other date to the second
    assert (s["gcat_launch_date"], s["gcat_launch_date_start"], s["gcat_launch_date_end"]) == (
        "2020-01-29", "2020-01-29", "2020-01-30")
    assert s["descent_date"] == "2026-03-02T14:07:00" and s["end_operation_date"] == "2025-11-01T00:00:00"
    assert s["gcat_updated_at"] == "2026-11-15T10:18:40"
    assert s["ownership_class_labels"] == ["Business (commercial)"] and s["mass_kg"] == 260.0
    # owner at launch and current owner side by side, both GCAT's
    assert (s["owner_code"], s["operator_group_name"], s["owner_state_name"]) == ("SPXS", "SpaceX", "United States")
    assert (s["current_owner_code"], s["current_operator_group_name"], s["current_owner_state_name"]) == (
        "SPXS", "SpaceX", "United States")
    assert records["S00114"]["current_status"] == "Impacted Luna"
    u = records["S99999"]
    assert u["satcat_id"] is None and u["gcat_launch_date"] is None and u["gcat_launch_date_month_band"] == "no_date"


def test_full_history_names_each_objects_gcat_parent(run_export):
    """Owner, 25 Dec 2026: Full history carries the GCAT parent (parent_jcat, parent_gcat_name), as the parent mart
    gives it, so a debris piece names what it broke off; null for an object with no catalogued parent."""
    piece = lifecycle_row("S31000", sat_type_class="D", launch=datetime(1999, 5, 10), parent_jcat="S25730",
                          parent_gcat_name="Feng Yun 1C")
    files = run_export(*ISS, lifecycle=[piece, UNNUMBERED])
    _, records = lifecycle_records(files)
    assert (records["S31000"]["parent_jcat"], records["S31000"]["parent_gcat_name"]) == ("S25730", "Feng Yun 1C")
    assert (records["S99999"]["parent_jcat"], records["S99999"]["parent_gcat_name"]) == (None, None)
    fields = list(records["S31000"])
    assert fields.index("parent_jcat") == fields.index("first_separation_date_precision") + 1   # beside its separation


def test_full_history_envelope_cites_gcat_and_celestrak_with_the_enrichment_run(run_export):
    files = run_export(*ISS, lifecycle=[STARLINK])
    doc, _ = lifecycle_records(files)
    assert {k: doc[k] for k in ("dataset", "schema", "key", "run_id", "caution")} == {
        "dataset": "satellite_lifecycle", "schema": 1, "key": "jcat", "run_id": ENRICH_RUN, "caution": None}
    assert doc["attribution"] == ["Catalogue history: GCAT (J. McDowell, planet4589.org), CC BY 4.0",
                                  "Constellation groups: CelesTrak (Dr T.S. Kelso)"]
    listed = {f["file"]: f for f in json.loads(files["manifest.json"].read_text(encoding="utf-8"))["files"]}
    assert listed["satellite_lifecycle.json.br"]["dataset"] == "satellite_lifecycle"
    assert listed["satellite_lifecycle.json.gz"]["rows"] == 1


def test_full_history_count_must_match_the_marts_rows(run_export, monkeypatch):
    """rows_of: the record count is checked against the mart's own row count. Pointed at another mart with a
    different count (the master's 1 row against 2 lifecycle rows), the dataset alone is left out."""
    spec = export_app_csvs.DATASETS["satellite_lifecycle"]
    assert spec["rows_of"] == "fct__satellite_lifecycle"
    monkeypatch.setitem(export_app_csvs.DATASETS, "satellite_lifecycle", {**spec, "rows_of": "fct__satellite_master"})
    files = run_export(*ISS, lifecycle=[STARLINK, LUNA_2])
    assert "satellite_lifecycle.json.gz" not in files and "history_yearly.json.gz" in files
    skipped = json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"]
    assert [(s["dataset"], s["reason"]) for s in skipped if s["dataset"] == "satellite_lifecycle"] == [
        ("satellite_lifecycle", "failed its checks")]
    assert "2 records but fct__satellite_master has 1 rows" in skipped[-1]["detail"]


def test_the_full_history_floor_is_set():
    """About 72,000 objects in GCAT's standard catalogue: fewer than 50,000 records means a break."""
    assert export_app_csvs.DATASETS["satellite_lifecycle"]["min_records"] == 50_000


def test_full_history_contract_lists_the_key_first():
    """The app counts the served file's records by their first field without parsing them (app/core/data_reload.py,
    SERVED_ONLY), so jcat must stay each record's first field."""
    schema = json.loads((export_app_csvs.CONTRACTS_DIR / "satellite_lifecycle.schema.json").read_text(encoding="utf-8"))
    assert schema["$defs"]["record"]["required"][0] == schema["properties"]["key"]["const"] == "jcat"


def test_full_history_brotli_takes_the_faster_quality():
    """The owner, 23 Dec 2026: quality 9 (about 4 s, 1.81 MB) for this large file, not 11 (about 67 s, 1.64 MB). The same
    for reentries_past (D-138), which only the app's server reads: 0.4 s and 1.09 MB, not 28 s and 0.88 MB."""
    assert export_app_csvs.DATASETS["satellite_lifecycle"]["brotli_quality"] == 9
    assert export_app_csvs.DATASETS["reentries_past"]["brotli_quality"] == 9
    assert all("brotli_quality" not in spec for name, spec in export_app_csvs.DATASETS.items()
               if name not in ("satellite_lifecycle", "reentries_past"))


# ---- satellite_lifecycle.csv.zip: the same records as a CSV, with their definitions (the owner, 23 Dec 2026) --------

def test_full_history_zip_holds_the_same_records_as_csv_with_definitions(run_export):
    import zipfile
    files = run_export(*ISS, lifecycle=[UNNUMBERED, STARLINK, LUNA_2])
    doc, _ = lifecycle_records(files)
    with zipfile.ZipFile(files["satellite_lifecycle.csv.zip"]) as zf:
        assert sorted(zf.namelist()) == ["README.txt", "satellite_lifecycle.csv", "satellite_lifecycle_definitions.csv"]
        rows = list(csv.reader(zf.read("satellite_lifecycle.csv").decode("utf-8").splitlines()))
        definitions = list(csv.DictReader(zf.read("satellite_lifecycle_definitions.csv").decode("utf-8").splitlines()))
        readme = zf.read("README.txt").decode("utf-8")
    fields = list(doc["records"][0])
    assert rows[0] == fields and len(rows) == 1 + doc["count"]          # same columns, same rows
    for row, record in zip(rows[1:], doc["records"]):
        expected = ["" if v is None else "; ".join(v) if isinstance(v, list) else str(v) for v in record.values()]
        assert row == expected
    starlink = dict(zip(fields, rows[2]))
    assert starlink["jcat"] == "S45731" and starlink["ownership_class_labels"] == "Business (commercial)"
    assert starlink["descent_date"] == "2026-03-02T14:07:00" and dict(zip(fields, rows[3]))["satcat_id"] == ""
    # one definition per column, from the dbt docs blocks, each with its source
    assert [d["column"] for d in definitions] == fields
    assert all(d["definition"] and d["source"] for d in definitions)
    orbit_end = next(d for d in definitions if d["column"] == "orbit_end_kind")
    assert "came_down_to_earth" in orbit_end["definition"] and "{%" not in orbit_end["definition"]
    assert "3 records" in readme and "GCAT (J. McDowell, planet4589.org), CC BY 4.0" in readme
    listed = {f["file"]: f for f in json.loads(files["manifest.json"].read_text(encoding="utf-8"))["files"]}
    assert listed["satellite_lifecycle.csv.zip"]["dataset"] == "satellite_lifecycle"
    assert listed["satellite_lifecycle.csv.zip"]["rows"] == 3


def test_every_full_history_column_has_a_docs_block():
    """The zip's definitions file needs a dbt docs block for every column the analysis selects."""
    import re
    sql = (PIPELINE / "transform" / "analyses" / "app_export" / "app__satellite_lifecycle.sql").read_text(encoding="utf-8")
    selected = re.findall(r"\bas ([a-z_]+)\s*$", sql[sql.index("cte_final as ("):], flags=re.M)
    assert [c for c, _, _ in export_app_csvs.column_definitions("satellite_lifecycle")] == selected


# ---- fleet_yearly: yearly payload counts per fleet, by current and launch operator (the owner, 23 Dec 2026) --------

# Payloads written out: two Starlinks launched 2020 (one came down in 2024), a GPS satellite launched 1978 that
# changed hands (launched by the US Air Force, now under the Space Force) and stopped working in 1980, a rocket stage
# (never counted: payloads only) and a lost payload (in no past year).
FLEET = [
    lifecycle_row("S45000", launch=datetime(2020, 1, 7), name="Starlink", name_source="celestrak_program_majority",
                  operator="SpaceX", current_operator_group_name="SpaceX"),
    lifecycle_row("S45001", launch=datetime(2020, 1, 7), name="Starlink", name_source="celestrak_program_majority",
                  operator="SpaceX", current_operator_group_name="SpaceX", end="came_down_to_earth", earth=0,
                  descent=datetime(2024, 5, 1), op_end=datetime(2024, 4, 1)),
    lifecycle_row("S10684", launch=datetime(1978, 2, 22), system="GPS", name="Navstar", name_source="gcat_family",
                  operator="US Air Force", current_operator_group_name="US Space Force", op_end=datetime(1980, 6, 1)),
    lifecycle_row("S10685", sat_type_class="R", launch=datetime(1978, 2, 22), operator="US Air Force",
                  current_operator_group_name="US Space Force"),
    lifecycle_row("S20000", launch=datetime(1990, 1, 1), end="lost", earth=0, operator="Lost Co",
                  current_operator_group_name="Lost Co"),
]


def fleet(files):
    doc = read_dataset(files, "fleet_yearly")
    return doc, {(r["fleet_kind"], r["fleet_name"], r["year"]): r for r in doc["records"]}


def independent_fleet_counts(records):
    """The fleet counts worked out again from the Full history records with plain Python: payloads only; entered in
    the launch year; came down in the descent year; in orbit on 31 December from launch until the year before descent,
    or to now when in Earth orbit; working while the end of operations is in a later year or GCAT says operating."""
    last = max(int(r["gcat_launch_date"][:4]) for r in records if r["gcat_launch_date"] and r["sat_type_class"] == "P")
    out = {}
    for r in records:
        if r["sat_type_class"] != "P" or not r["gcat_launch_date"]:
            continue
        launch = int(r["gcat_launch_date"][:4])
        down = int(r["descent_date"][:4]) if r["orbit_end_kind"] == "came_down_to_earth" else None
        now = r["orbit_end_kind"] == "in_orbit" and r["flag_earth_orbit"] == 1
        fleets = [("constellation", r["satellite_program_display_name"]
                   if r["satellite_program_display_name_source"] in ("celestrak_program_majority",
                                                                     "celestrak_family_majority") else None),
                  ("satellite_system", r["lifecycle_satellite_system_name"]),
                  ("current_operator", r["current_operator_group_name"]), ("launch_operator", r["operator_group_name"])]
        for kind, name in fleets:
            if name is None:
                continue
            def bump(year, field):
                rec = out.setdefault((kind, name, year), dict.fromkeys(
                    ("entered_orbit", "came_down", "in_orbit_end_of_year", "working_end_of_year"), 0))
                rec[field] += 1
            bump(launch, "entered_orbit")
            if down is not None:
                bump(down, "came_down")
            for year in range(launch, last + 1):
                if (down is not None and year < down) or (down is None and now):
                    bump(year, "in_orbit_end_of_year")
                    end = r["end_operation_date"]
                    if r["flag_still_operating"] == 1 or (end and int(end[:4]) > year):
                        bump(year, "working_end_of_year")
    return out


def test_fleet_counts_equal_the_full_historys_counted_independently(run_export):
    files = run_export(*ISS, lifecycle=FLEET)
    doc, by_key = fleet(files)
    full = read_dataset(files, "satellite_lifecycle")["records"]
    expected = independent_fleet_counts(full)
    got = {k: {f: v for f, v in r.items() if f not in ("fleet_kind", "fleet_name", "year")} for k, r in by_key.items()}
    assert got == expected and doc["count"] == len(expected)


def test_fleet_counts_by_current_and_launch_operator_side_by_side(run_export):
    files = run_export(*ISS, lifecycle=FLEET)
    _, f = fleet(files)
    assert f[("current_operator", "US Space Force", 1978)]["entered_orbit"] == 1     # the GPS satellite, not its stage
    assert f[("launch_operator", "US Air Force", 1978)]["entered_orbit"] == 1
    assert ("current_operator", "US Air Force", 1978) not in f
    assert f[("satellite_system", "GPS", 1979)] == {"fleet_kind": "satellite_system", "fleet_name": "GPS", "year": 1979,
                                                    "entered_orbit": 0, "came_down": 0, "in_orbit_end_of_year": 1,
                                                    "working_end_of_year": 1}
    assert f[("satellite_system", "GPS", 1980)]["working_end_of_year"] == 0         # stopped working in 1980
    # years in orbit run to the latest launch year (2020 here; the current year on real data)
    assert f[("constellation", "Starlink", 2020)]["in_orbit_end_of_year"] == 2
    assert f[("constellation", "Starlink", 2024)]["came_down"] == 1
    assert ("constellation", "Navstar", 1978) not in f                              # GCAT's own family: not CelesTrak's
    assert not any(k[1] == "Lost Co" and k[2] > 1990 for k in f)                    # lost: in no past year
    assert ("current_operator", "Lost Co", 1990) in f                               # but it entered orbit in 1990


def test_fleet_yearly_envelope_and_floor(run_export):
    files = run_export(*ISS, lifecycle=FLEET)
    doc, _ = fleet(files)
    assert {k: doc[k] for k in ("dataset", "schema", "key", "run_id", "caution")} == {
        "dataset": "fleet_yearly", "schema": 1, "key": ["fleet_kind", "fleet_name", "year"], "run_id": ENRICH_RUN,
        "caution": None}
    assert doc["attribution"] == export_app_csvs.HISTORY_ATTRIBUTION


# ---- fleet_daily: the same fleets by day (the owner, 27 Dec 2026; D-131) --------------------------------------------

def independent_day_count(records, kind, name, day):
    """One fleet's figures at the end of a day, counted from the Full history records with plain Python."""
    field = {"satellite_system": "lifecycle_satellite_system_name", "current_operator": "current_operator_group_name",
             "launch_operator": "operator_group_name", "constellation": "satellite_program_display_name"}[kind]
    out = {"launched_total": 0, "came_down_total": 0, "in_orbit": 0, "working": 0}
    for r in records:
        if r["sat_type_class"] != "P" or not r["gcat_launch_date"] or r[field] != name or r["gcat_launch_date"] > day:
            continue
        if kind == "constellation" and not (r["satellite_program_display_name_source"] or "").startswith("celestrak"):
            continue
        out["launched_total"] += 1
        down = r["descent_date"][:10] if r["orbit_end_kind"] == "came_down_to_earth" else None
        if down and down <= day:
            out["came_down_total"] += 1
        elif down or (r["orbit_end_kind"] == "in_orbit" and r["flag_earth_orbit"] == 1):
            out["in_orbit"] += 1
            end = r["end_operation_date"]
            out["working"] += r["flag_still_operating"] == 1 or bool(end and end[:10] > day)
    return out


def test_fleet_daily_is_each_days_count_and_ends_each_year_on_fleet_yearly(run_export):
    files = run_export(*ISS, lifecycle=FLEET)
    doc = read_dataset(files, "fleet_daily")
    full = read_dataset(files, "satellite_lifecycle")["records"]
    assert (doc["key"], doc["caution"], doc["attribution"]) == (["fleet_kind", "fleet_name", "date"], None,
                                                                export_app_csvs.HISTORY_ATTRIBUTION)
    counts = ("launched_total", "came_down_total", "in_orbit", "working")
    by_fleet = {}
    for r in doc["records"]:
        assert {k: r[k] for k in counts} == independent_day_count(full, r["fleet_kind"], r["fleet_name"], r["date"]), r
        by_fleet.setdefault((r["fleet_kind"], r["fleet_name"]), []).append(r)
    assert [(r["date"], *(r[k] for k in counts)) for r in by_fleet[("constellation", "Starlink")]] == [
        ("2020-01-07", 2, 0, 2, 2), ("2024-04-01", 2, 0, 2, 1), ("2024-05-01", 2, 1, 1, 1)]
    lost = by_fleet[("current_operator", "Lost Co")]   # launched, but its time in orbit has no known end
    assert [(r["date"], *(r[k] for k in counts)) for r in lost] == [("1990-01-01", 1, 0, 0, 0)]
    zero = dict.fromkeys(counts, 0)
    last_launch_year = max(int(r["gcat_launch_date"][:4]) for r in full if r["gcat_launch_date"] and r["sat_type_class"] == "P")
    for y in read_dataset(files, "fleet_yearly")["records"]:
        rows = by_fleet[(y["fleet_kind"], y["fleet_name"])]
        end, before = ([r for r in rows if r["date"] <= f"{year}-12-31"][-1:] or [zero] for year in (y["year"], y["year"] - 1))
        end, before = end[0], before[0]
        if y["year"] <= last_launch_year:   # fleet_yearly counts year ends up to the latest launch year (2020 here)
            assert (end["in_orbit"], end["working"]) == (y["in_orbit_end_of_year"], y["working_end_of_year"]), y
        assert end["launched_total"] - before["launched_total"] == y["entered_orbit"], y
        assert end["came_down_total"] - before["came_down_total"] == y["came_down"], y


def test_the_fleet_yearly_floor_is_set():
    """About 33,000 records on the 27 Nov 2026 GCAT files: fewer than 1,000 means a break."""
    assert export_app_csvs.DATASETS["fleet_yearly"]["min_records"] == 1_000


# ---- Radio (D-126, D-128) ------------------------------------------------------------------------------------------
def test_radio_datasets_keep_their_licences_apart(run_export):
    """Three files, one per licence: SatNOGS DB's (CC BY-SA) carries its credit alone and no AMSAT or name field; AMSAT's
    carries counts and times only. Signals and listings of satellites SatTrack doesn't track are left out."""
    files = run_export(*ISS)
    signals, reports, names = (read_dataset(files, n) for n in ("transmitters", "amateur_reports", "amateur_names"))
    assert signals["attribution"] == ["Radio frequencies: SatNOGS DB (db.satnogs.org), CC BY-SA 4.0"]
    assert reports["attribution"] == ["Satellite status data: AMSAT, https://status.amsat.org"]
    assert names["attribution"] == [*reports["attribution"], "Amateur radio satellite names: CelesTrak (Dr T.S. Kelso)"]
    (signal,), (report,), (name,) = signals["records"], reports["records"], names["records"]
    assert signal["satnogs_downlink_low_hz"] == 436795000 and signal["signal_group"] == "amateur"
    assert signal["satnogs_updated_at"] == "2019-06-15T17:55:11" and signal["fetched_at"] == "2026-12-26T18:00:00"
    assert not [f for f in signal if "amsat" in f or "name" in f or "object" in f]
    assert report["latest_signal_time"] == "2026-12-26T17:18:00" and report["heard_report_count"] == 524
    assert not [f for f in report if "call" in f or "grid" in f]
    assert name == {"satcat_id": 25544, "radio_satellite_name": "SO-50", "radio_satellite_name_source": "amsat"}


def test_a_radio_mart_that_is_missing_or_breaks_its_contract_leaves_only_its_dataset_out(run_export):
    files = run_export(*ISS, reentries=[reentry_row("S70001")],
                       radio={"fct__radio_signal": [signal_row(signal_group="unsure")],
                              "dim__radio_satellite_name": RADIO["dim__radio_satellite_name"]})
    skipped = json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"]
    assert {(s["dataset"], s["reason"]) for s in skipped} == {("transmitters", "failed its checks"),
                                                              ("amateur_reports", "marts not built yet")}
    assert "amateur_names.json.br" in files and "objects.json.br" in files


# ---- D-122: the "cite as" line in every envelope ------------------------------------------------------------------
API = "https://www.sattrackapp.com/data/v1"
PUBLISHING_RUN = "run_2026-11-18T091702Z"


def test_every_dataset_cites_the_publishing_runs_dated_copy(run_export):
    """Each envelope's citation_url is its own dated address under /data/v1 for the run that publishes it (not the run
    that built the mart), placed before records; the citation is built from the envelope's own credits."""
    files = run_export(*ISS, reentries=[reentry_row("S70001")], copy_run_id=PUBLISHING_RUN)
    objects = read_dataset(files)
    assert objects["run_id"] == TRACK_RUN                                       # unchanged: who built the data
    assert objects["citation_url"] == f"{API}/objects/runs/2026-11-18T0917Z.json"
    assert list(objects)[-3:] == ["citation_url", "citation", "records"]
    assert objects["citation"] == (
        f"SatTrack (2026). objects, run 2026-11-18T0917Z [data set]. {API}/objects/runs/2026-11-18T0917Z.json. "
        + " ".join(a + "." for a in objects["attribution"]) + " " + objects["caution"])
    lifecycle = read_dataset(files, "satellite_lifecycle")                      # day copies only: cites the day
    assert lifecycle["citation_url"] == f"{API}/satellite_lifecycle/daily/2026-11-18.json"
    assert lifecycle["citation"].startswith("SatTrack (2026). satellite_lifecycle, 2026-11-18 [data set].")
    assert "conjunction" not in lifecycle["citation"]                           # no caution in its envelope
    summary = read_dataset(files, "reentry_summary")                            # no dated copies: latest
    assert summary["citation_url"] == f"{API}/reentry_summary/latest.json"
    manifest = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    assert manifest["copy_run_id"] == PUBLISHING_RUN and manifest["run_id"] == TRACK_RUN


def test_without_a_publishing_run_the_citation_names_the_tracking_run(run_export):
    files = run_export(*ISS)
    assert read_dataset(files)["citation_url"] == f"{API}/objects/runs/2026-11-18T0317Z.json"
    assert json.loads(files["manifest.json"].read_text(encoding="utf-8"))["copy_run_id"] == TRACK_RUN


def test_the_zipped_csv_carries_the_cite_as_line(run_export):
    import zipfile
    files = run_export(*ISS, copy_run_id=PUBLISHING_RUN)
    with zipfile.ZipFile(files["satellite_lifecycle.csv.zip"]) as zf:
        readme = zf.read("README.txt").decode("utf-8")
    assert f"Cite as:\nSatTrack (2026). satellite_lifecycle, 2026-11-18 [data set]. {API}/satellite_lifecycle/daily/" \
           "2026-11-18.json." in readme


# ---- fleet_names: every name each fleet has had, for the rename redirects (D-120 decision 11, as built) --------------

def test_fleet_names_carry_every_name_with_the_current_one_and_their_credit(run_export):
    files = run_export(*ISS)
    doc = read_dataset(files, "fleet_names")
    assert (doc["dataset"], doc["schema"], doc["count"]) == ("fleet_names", 1, 3)
    assert doc["key"] == ["fleet_group_kind", "fleet_group_code", "fleet_group_name"] and doc["caution"] is None
    assert doc["attribution"] == ["Constellation groups: CelesTrak (Dr T.S. Kelso)",
                                  "Operator groups: GCAT (J. McDowell, planet4589.org), CC BY 4.0"]
    assert doc["records"] == [   # sorted by the key; the run ids stay in the warehouse
        {"fleet_group_kind": "operator", "fleet_group_code": "gcat:SPX", "fleet_group_name": "SpaceX",
         "current_fleet_group_name": "SpaceX", "flag_current_name": 1, "first_seen_at": "2026-12-24T01:00:00",
         "last_seen_at": "2026-12-24T07:00:00"},
        {"fleet_group_kind": "system", "fleet_group_code": "celestrak:gps-ops", "fleet_group_name": "GPS",
         "current_fleet_group_name": "GPS", "flag_current_name": 1, "first_seen_at": "2026-12-24T01:00:00",
         "last_seen_at": "2026-12-24T07:00:00"},
        {"fleet_group_kind": "system", "fleet_group_code": "celestrak:gps-ops", "fleet_group_name": "NAVSTAR GPS",
         "current_fleet_group_name": "GPS", "flag_current_name": 0, "first_seen_at": "2026-12-24T01:00:00",
         "last_seen_at": "2026-12-24T01:00:00"}]
    assert doc["run_id"] == ENRICH_RUN   # the enrichment unit builds the mart


def test_a_fleet_the_latest_run_did_not_see_is_published_with_no_current_name(run_export):
    gone = fleet_name_row("constellation", "celestrak:old-group", "Old Group", None, last=datetime(2026, 12, 24, 1))
    doc = read_dataset(run_export(*ISS, fleet_names=[*FLEET_NAMES, gone]), "fleet_names")
    (rec,) = [r for r in doc["records"] if r["fleet_group_code"] == "celestrak:old-group"]
    assert rec["current_fleet_group_name"] is None and rec["flag_current_name"] == 0


def test_without_the_fleet_names_mart_only_that_dataset_is_left_out(run_export):
    files = run_export(*ISS, fleet_names=None)
    assert "fleet_names.json.gz" not in files and {"objects.json.gz", "groupings.json.gz", "fleet_yearly.json.gz"} <= set(files)
    skipped = json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"]
    assert [(s["dataset"], s["reason"]) for s in skipped if s["dataset"] == "fleet_names"] == [
        ("fleet_names", "marts not built yet")]
    assert {s["dataset"] for s in skipped} - {"fleet_names"} == {*REENTRY_DATASETS, "reentries_past", "history_summary"}   # as without it


def test_a_fleet_code_without_its_publisher_prefix_leaves_fleet_names_out(run_export):
    """The contract names who sets each code (celestrak:, gcat:, seed:); a bare code fails it, and only this dataset
    is left out."""
    files = run_export(*ISS, fleet_names=[*FLEET_NAMES, fleet_name_row("operator", "SPX2", "SpaceX 2", "SpaceX 2")])
    assert "fleet_names.json.gz" not in files and "objects.json.gz" in files
    skipped = json.loads(files["manifest.json"].read_text(encoding="utf-8"))["skipped_datasets"]
    assert [(s["dataset"], s["reason"]) for s in skipped if s["dataset"] == "fleet_names"] == [
        ("fleet_names", "failed its checks")]
    assert {s["dataset"] for s in skipped} - {"fleet_names"} == {*REENTRY_DATASETS, "reentries_past", "history_summary"}


def test_the_fleet_names_floor_is_set():
    """About 3,200 records (3,136 operator groups and 31 groupings on the 7 Dec 2026 warehouse): fewer than 10 is a
    break, and leaves the dataset out."""
    assert export_app_csvs.DATASETS["fleet_names"]["min_records"] == 10


# ---- debris_breakups: debris grouped by the break-up it came from, named from GCAT's Parent field (D-125) -----------

def _pieces(prefix, launch_tag, n, launch, separation, parents, owner, earth_from=0, kind="D", start=1):
    """n GCAT-shaped pieces of one launch: designators <launch_tag><letters>, JCATs S<prefix><i>; parents: a list of
    (parent_jcat, parent_gcat_name) handed out in turn; pieces before earth_from have come down."""
    letters = lambda i: "".join(chr(65 + int(d)) for d in f"{i:03d}")   # noqa: E731 - 3 letters per piece
    rows = []
    for i in range(start, start + n):
        parent_jcat, parent_name = parents[i % len(parents)] if parents else (None, None)
        up = int(i - start >= earth_from)
        rows.append(lifecycle_row(f"S{prefix}{i:04d}", kind, launch=launch, separation=separation, owner=owner,
                                  earth=up, end="in_orbit" if up else "came_down_to_earth",
                                  descent=None if up else datetime(2015, 6, 1), cospar_id=f"{launch_tag}{letters(i)}"
                                  if "-" in launch_tag else f"{launch_tag} {i}",
                                  parent_jcat=parent_jcat, parent_gcat_name=parent_name))
    return rows


FY1C = ("S25730", "Feng Yun 1C")
BREAKUP_ROWS = [
    # Feng Yun 1C itself (the parent), as GCAT's current catalogue renames it after the test
    lifecycle_row("S25730", launch=datetime(1999, 5, 10), owner="China", cospar_id="1999-025A",
                  gcat_name="FY-1C main debris"),
    # its 2007 test: 52 pieces, 50 from Feng Yun 1C and 2 from one of its own fragments; 20 have come down
    *_pieces("71", "1999-025", 50, datetime(1999, 5, 10), datetime(2007, 1, 11), [FY1C], "China", earth_from=20),
    *_pieces("72", "1999-025", 2, datetime(1999, 5, 10), datetime(2007, 3, 1), [("S710005", "deb FY-1C")], "China",
             start=51),
    # 3 older pieces of the same launch, shed in 1999: a group under 50, so not published
    *_pieces("73", "1999-025", 3, datetime(1999, 5, 10), datetime(1999, 6, 1), [FY1C], "China", start=60),
    # a parent in no GCAT catalogue: no name, so the COSPAR id; the pieces' commonest owner State
    *_pieces("74", "1993-036", 48, datetime(1993, 6, 16), datetime(2009, 2, 10), [("S99999", None)],
             "Russian Federation"),
    *_pieces("75", "1993-036", 2, datetime(1993, 6, 16), datetime(2009, 2, 10), [("S99999", None)], "USSR", start=49),
    # the old Greek-letter designators and no parent at all
    *_pieces("76", "1961 OMI", 50, datetime(1961, 6, 29), None, [], "United States"),
    # a tie between two parents: the lower JCAT ID wins
    *_pieces("77", "2022-151", 50, datetime(2022, 11, 11), datetime(2022, 11, 12),
             [("S54236", "CZ-6A Y2 Stage 2"), ("S54237", "CZ-6A Y2 Stage 2 part")], "China"),
    # 60 components released on purpose (the West Ford needles): never a break-up
    *_pieces("78", "1963-014", 60, datetime(1963, 5, 9), None, [("S00574", "Midas 7")], "United States", kind="C"),
]


def debris_groups_by_hand(rows, floor=50):
    """The groups recomputed with plain Python, independently of the analysis: debris only, by designator launch part
    and the later of launch and separation; the commonest parent (ties: lower ID); counts."""
    from collections import Counter, defaultdict
    groups = defaultdict(list)
    for r in rows:
        if r["sat_type_class"] != "D":
            continue
        piece = r["cospar_id"]
        launch_part = piece[:8] if piece[4] == "-" else piece.rsplit(" ", 1)[0]
        start = max(d for d in (r["gcat_launch_date"], r["first_separation_date"]) if d is not None)
        groups[(launch_part, start.year)].append(r)
    by_jcat = {r["jcat"]: r for r in rows}
    out = []
    for (launch_part, year), pieces in sorted(groups.items()):
        if len(pieces) < floor:
            continue
        parents = Counter(p.get("parent_jcat") for p in pieces if p.get("parent_jcat"))
        parent = min(parents, key=lambda j: (-parents[j], j)) if parents else None
        name = (next((p.get("parent_gcat_name") for p in pieces if p.get("parent_jcat") == parent), None)
                if parent else None)
        owners = Counter(p["owner_state_name"] for p in pieces if p["owner_state_name"])
        owner = (by_jcat[parent]["owner_state_name"] if parent in by_jcat
                 else min(owners, key=lambda o: (-owners[o], o)) if owners else None)
        out.append({"launch_cospar_id": launch_part, "separation_year": year, "parent_jcat": parent,
                    "parent_name": name or launch_part, "parent_owner_state": owner, "debris_pieces": len(pieces),
                    "debris_pieces_in_orbit": sum(p["flag_earth_orbit"] for p in pieces)})
    return out


def test_debris_breakups_match_the_groups_counted_again_by_hand(run_export, monkeypatch):
    monkeypatch.setitem(export_app_csvs.DATASETS, "debris_breakups",
                        {**export_app_csvs.DATASETS["debris_breakups"], "min_records": 1})
    doc = read_dataset(run_export(*ISS, lifecycle=[*LIFECYCLE, *BREAKUP_ROWS]), "debris_breakups")
    assert doc["records"] == debris_groups_by_hand([*LIFECYCLE, *BREAKUP_ROWS])
    by_key = {(r["launch_cospar_id"], r["separation_year"]): r for r in doc["records"]}
    assert sorted(by_key) == [("1961 OMI", 1961), ("1993-036", 2009), ("1999-025", 2007), ("2022-151", 2022)]
    fy = by_key[("1999-025", 2007)]
    # named from GCAT satcat's name of the commonest parent, not the current catalogue's "FY-1C main debris"
    assert (fy["parent_jcat"], fy["parent_name"], fy["parent_owner_state"]) == ("S25730", "Feng Yun 1C", "China")
    assert (fy["debris_pieces"], fy["debris_pieces_in_orbit"]) == (52, 32)
    assert by_key[("1993-036", 2009)]["parent_name"] == "1993-036"                    # no name: the COSPAR id
    assert by_key[("1993-036", 2009)]["parent_owner_state"] == "Russian Federation"   # pieces' commonest State
    assert by_key[("1961 OMI", 1961)]["parent_jcat"] is None and by_key[("1961 OMI", 1961)]["parent_name"] == "1961 OMI"
    assert by_key[("2022-151", 2022)]["parent_jcat"] == "S54236"                      # a tie: the lower ID
    assert ("1963-014", 1963) not in by_key and ("1999-025", 1999) not in by_key      # components; under 50


def test_debris_breakups_envelope_and_key(run_export):
    doc = read_dataset(run_export(*ISS, lifecycle=[*LIFECYCLE, *BREAKUP_ROWS]), "debris_breakups")
    assert doc["dataset"] == "debris_breakups" and doc["schema"] == 1 and doc["count"] == len(doc["records"]) == 4
    assert doc["key"] == ["launch_cospar_id", "separation_year"]
    assert doc["attribution"] == ["Catalogue history: GCAT (J. McDowell, planet4589.org), CC BY 4.0"]
    assert doc["caution"] is None and doc["run_id"] == ENRICH_RUN
    assert all(0 <= r["debris_pieces_in_orbit"] <= r["debris_pieces"] for r in doc["records"])


def test_the_debris_breakups_floor_is_set():
    """87 break-ups of 50 or more pieces on the 27 Nov 2026 GCAT files: fewer than 20 is a break."""
    assert export_app_csvs.DATASETS["debris_breakups"]["min_records"] == 20


# ---- space stations (D-156)

def test_the_stations_crews_and_pieces_are_published_with_their_date(run_export):
    """Who went to each station and its pieces: a stay still going on has no landing, a station without a number is left out, and
    each record says when GCAT issued the tables. GCAT's auxiliary numbers stay out of the file: they can change."""
    files = run_export(*ISS)
    crews, pieces = read_dataset(files, "station_crews"), read_dataset(files, "station_components")
    assert [(r["station_satcat_id"], r["family_name"], r["launch_datetime"], r["landing_datetime"], r["flag_aboard"]) for r in crews["records"]] == [
        (16609, "Polyakov", "1994-01-08T10:05:34", "1995-03-22T04:04:05", 0), (25544, "Person", "2026-12-01T08:00:00", None, 1)]
    assert {r["people_updated_at"] for r in crews["records"]} == {"2026-12-25T11:14:00"}
    assert [(r["component_name"], r["satcat_id"], r["joined_datetime"]) for r in pieces["records"]] == [
        ("Z1", None, "2000-10-14T00:00:00"), ("Zvezda", 26400, "2000-07-26T00:44:00")]
    assert crews["attribution"] == ["People in space: GCAT (J. McDowell, planet4589.org), CC BY 4.0"] and crews["caution"] is None
    assert "A01234" not in json.dumps(pieces)


def test_the_stories_are_published_from_the_stored_file(tmp_path, monkeypatch):
    data = ref_files.satellite_stories_file()
    pin = ref_files.own_pin("satellite_stories", data)
    monkeypatch.setattr(reference_data, "REFERENCE_DIR", tmp_path)
    reference_data.own_path(pin).write_bytes(data)
    with duckdb.connect() as con:
        reference_data.ingest_reference_data(con, None, RunContext("run_ref", "x"), pins=[pin])
        body, count, source = export_app_csvs.build_reference(con, "satellite_stories", "2027-01-02T08:00:00+00:00")
    doc = json.loads(body)
    assert [r["story_key"] for r in doc["records"]] == ["people-names", "test-craft"] and count == 2
    assert doc["key"] == "story_key" and source["url"].startswith("warehouse/reference/satellite_stories/")

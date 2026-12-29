"""

This module defines functions to assist with generating app data

Example:

        $ python helper__app_data.py

Function:
    create_data_filters: Sidebar options
    sidebar_filter_spec: The filter spec for the sidebar's values
    list_objects: The list view's rows, placed now
Todo:
    *

"""

## Imports
# Standard libraries
import numpy as np
from datetime import datetime, timezone

# Internal modules
from app.helper.helper__satellite_position import (OMM_FIELDS_OBJECTS, compute_satloc, satrecs_for)
from app.helper.helper__constants import _radius_earth__c
from app.core import filter_spec

def create_data_filters(df):
    '''
    Sidebar options, built from the app CSV.

    @param df: (DataFrame) satellite catalogue (the app CSV)
    @return options: dict of filter options for the dropdowns, checkboxes and the launch-year slider
    '''
    options = {}
    options["orbit"] = list(ORBIT_CLASSES)
    options["owner"] = list(np.sort(df.Owner.unique()))
    options["launchvehicle"] = list(np.sort(df.LaunchVehicleClass.unique()))
    options["purpose"] = sorted(list(set(sum([a.split("/") for a in df.Purpose.unique()], []))))
    options["launchyear"] = [df.LaunchYear.min(),df.LaunchYear.max()]
    return options


# The sidebar shows "Unknown" where the objects dataset has no value (D-032): in a spec that is null.
UNKNOWN = "Unknown"

# Object types the panel offers, in display order. UNKNOWN is never offered and never put in a spec, so it stays
# hidden (D-011, D-016).
OBJECT_TYPES = ["PAYLOAD", "ROCKET BODY", "DEBRIS"]
JUNK_TYPES = ["ROCKET BODY", "DEBRIS"]

# The status control's choices (roadmap 3.3b: Active / Inactive / All, one at a time) and the statuses each one keeps.
STATUS_CHOICES = {"Active": ["Active"], "Inactive": ["Inactive"], "All": ["Active", "Inactive"]}

# The five orbit classes, in display order (D-067): the values of the data's orbit_class, which the pipeline sets from
# each object's period, inclination and eccentricity (GCAT's orbit classes). The values are the codes the filter's
# buttons show (owner, 30 Nov 2026: "revert to short names with small lookup", as the five are very unlikely to
# change); VHEO is GCAT's own code. Never a bare "HEO": GCAT's HEO is a shape (highly elliptical), not a class here.
ORBIT_CLASSES = ["LEO", "MEO", "GSO", "GEO", "VHEO"]
# Code -> full name (NASA Earth Observatory's names), for the hover cards, the details card and the satellite page.
# static/viewer/selection.js has the same table; a test holds the two together.
ORBIT_NAMES = {"LEO": "Low Earth orbit", "MEO": "Medium Earth orbit", "GSO": "Geosynchronous orbit",
               "GEO": "Geostationary orbit", "VHEO": "Very high Earth orbit"}
# The one code from before D-067 that changed: HEO (every orbit slower than 24.65 h) is now VHEO. Read in old tracker
# links (?orbit=HEO), which must keep working (D-067 decision 8).
OLD_ORBIT_CODES = {"HEO": "VHEO"}

# What the tracker opens with (owner, 26 Nov 2026; roadmap 3.3a): every active payload in any orbit class.
DEFAULT_STATUS = "Active"
DEFAULT_ORBITS = list(ORBIT_CLASSES)
DEFAULT_TYPES = ["PAYLOAD"]

# The launch-year slider's fixed bounds: 1958 (the first launches still catalogued) to the current year (UTC). The
# tracker opens on the whole range (roadmap 3.3a), so no object is hidden by the year until someone moves the slider;
# before, the range started at the app CSV's earliest payload, which could hide older rocket bodies and debris.
LAUNCH_YEAR_MIN = 1958


def launch_year_bounds():
    return [LAUNCH_YEAR_MIN, datetime.now(timezone.utc).year]


def _with_null(values):
    return [None if v == UNKNOWN else v for v in values]


def group_options(filter_table):
    '''
    The constellation and satellite system dropdowns' options (roadmap 3.14, D-047), from the objects dataset's
    own values, so a grouping the pipeline adds shows up with no code change.

    @param filter_table: (DataFrame) the objects dataset's filterable fields
    @return: (dict) constellation: sorted names; system: sorted names of every system (primary or hosted); operator:
             the operator groups
    '''
    constellations = sorted({v for v in filter_table["satellite_constellation_name"] if isinstance(v, str)})
    systems = sorted({s for v in filter_table["satellite_system_names"] if isinstance(v, (list, tuple)) for s in v})
    # operator groups (D-061): the Fleets operator pages open the tracker on one (D-120 as built, 24 Dec 2026)
    operators = sorted({v for v in filter_table["current_operator_group_name"] if isinstance(v, str)}, key=lambda v: (v.lower(), v))
    return {"constellation": constellations, "system": systems, "operator": operators}


def sidebar_filter_spec(status, orbit, satname, satcatid, owner, launchvehicle, purpose, year, types=None,
                        constellation=None, system=None, systemprimary=False, stations=False, operator=None):
    '''
    The filter spec (D-031) for the sidebar's values, in the objects dataset's field names (D-030).

    Rules, unchanged from before the spec: status is one of STATUS_CHOICES ("All" keeps both); orbit class is "any of"
    the ticked values; name and
    catalogue number are exact; owner, launch vehicle and purpose filter only when something is selected, and
    purpose matches any of an object's labels; launch year is an inclusive range. "Unknown" in a dropdown is a
    missing value. "Inactive" also covers objects with no status, as the app CSV always has (it fills a missing
    status with "Inactive").

    Constellations and systems (roadmap 3.14, D-047) filter only when something is selected: constellation is "any
    of" on `satellite_constellation_name`; system is "any of" on every system the object belongs to
    (`satellite_system_names`, hosted payloads included), or with `systemprimary` only on the system it was built
    for (`primary_satellite_system_name`).

    Operators (D-120 as built, 24 Dec 2026): `operator` is "any of" on `current_operator_group_name` (the operator
    group of GCAT's owner today; the operator at launch in data published before the field), only when something is
    selected; the Fleets operator pages open the tracker with it.

    Space stations (preview, 12 Dec 2026): `stations` keeps only the objects CelesTrak lists as space stations
    (`flag_space_station` = 1).

    Object types (roadmap 3.3a): `types` is the panel's type switches, as an `object_type in [...]` clause in display
    order; None leaves type out (the search dropdowns, which list the app CSV's payloads only).

    @return: (dict) the spec, or None when the values can select nothing (no status, orbit class or type ticked)
    '''
    statuses = STATUS_CHOICES.get(status)
    if not statuses or not orbit or (types is not None and not types):
        return None
    status_values = list(statuses) + ([None] if "Inactive" in statuses else [])
    clauses = [
        {"field": "operational_status", "op": "in", "value": status_values},
        {"field": "orbit_class", "op": "in", "value": list(orbit)},
        {"field": "launch_year", "op": "between", "value": {"min": int(year[0]), "max": int(year[1])}},
    ]
    if types is not None:
        clauses.insert(0, {"field": "object_type", "op": "in", "value": [t for t in OBJECT_TYPES if t in types]})
    if satname is not None:
        clauses.append({"field": "object_name", "op": "is_missing", "value": True} if satname == UNKNOWN
                       else {"field": "object_name", "op": "eq", "value": satname})
    if satcatid is not None:
        clauses.append({"field": "satcat_id", "op": "eq", "value": int(satcatid)})
    if owner:
        clauses.append({"field": "owner_country", "op": "in", "value": _with_null(owner)})
    if launchvehicle:
        clauses.append({"field": "launch_vehicle_brand", "op": "in", "value": _with_null(launchvehicle)})
    if purpose:
        clauses.append({"field": "mission_category_labels", "op": "contains_any", "value": _with_null(purpose)})
    if constellation:
        clauses.append({"field": "satellite_constellation_name", "op": "in", "value": list(constellation)})
    if system:
        clauses.append({"field": "primary_satellite_system_name", "op": "in", "value": list(system)} if systemprimary
                       else {"field": "satellite_system_names", "op": "contains_any", "value": list(system)})
    if operator:
        clauses.append({"field": "current_operator_group_name", "op": "in", "value": list(operator)})
    if stations:
        clauses.append({"field": "flag_space_station", "op": "eq", "value": 1})
    return {"version": 1, "clauses": clauses}


def type_matches(filter_table, base_spec):
    '''
    How many objects of each offered type match every other filter (roadmap 3.3b, Q6): the panel shows these as
    "matching / total" next to the type switches, so they answer "what will I get if I switch this on".

    @param filter_table: (DataFrame) the objects dataset's filterable fields
    @param base_spec: (dict or None) the panel's spec without its type clause (sidebar_filter_spec with types=None)
    @return: (dict) object type -> count, for OBJECT_TYPES
    '''
    if base_spec is None:
        return {t: 0 for t in OBJECT_TYPES}
    hit = filter_table.loc[filter_spec.apply(base_spec, filter_table), "object_type"]
    return {t: int(n) for t, n in hit.value_counts().reindex(OBJECT_TYPES, fill_value=0).items()}


def list_objects(objects_df, filter_table, spec, at=None, keep_unplaced=False):
    '''
    The list view's rows (owner, 27 Nov 2026: every object type, not just payloads): the objects the spec selects,
    placed now (pure function). Objects SGP4 can't place are left out, as on the globe.

    @param objects_df: (DataFrame) the objects dataset's list columns (app/core/state.py LIST_COLUMNS)
    @param filter_table: (DataFrame) the objects dataset's filterable fields (app.core.filter_spec)
    @param spec: (dict or None) the filter spec; None selects nothing
    @param at: (datetime, naive UTC, or None) when to place them; None is now. The list's download places them at
        the time the list was built (D-105), so its rows are exactly the ones the list showed
    @param keep_unplaced: (bool) keep the objects SGP4 can't place, with empty positions (the download's whole
        list is the panel's count, D-063)
    @return: (DataFrame) the selected objects with lat, lon, alt; the time used
    '''
    ids = [] if spec is None else filter_table.loc[filter_spec.apply(spec, filter_table), "satcat_id"].to_numpy()
    dff = objects_df[objects_df["satcat_id"].isin(ids)].copy()
    time_now = datetime.utcnow() if at is None else at
    dff[["x", "y", "z", "lat", "lon", "alt"]] = compute_satloc(satrecs_for(dff, OMM_FIELDS_OBJECTS), time_now,
                                                               _radius_earth__c, False)
    return (dff if keep_unplaced else dff.dropna(subset=["lat", "lon", "alt"])), time_now

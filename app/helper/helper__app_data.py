"""

This module defines functions to assist with generating app data

Example:

        $ python helper__app_data.py

Function:
    create_data_filters: Sidebar options
    sidebar_filter_spec: The filter spec for the sidebar's values
    filter_satellite_data: Filter dataframe based on user inputs, through the filter spec
    generate_orbital_path: Calculate orbital path for satellite
Todo:
    *

"""

## Imports
# Standard libraries
import pandas as pd
import numpy as np
from datetime import datetime, timedelta, timezone

# Internal modules
from app.helper.helper__satellite_position import (OMM_FIELDS_OBJECTS, compute_satloc, lla_to_xyz, satrecs_for)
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
# each object's period, inclination and eccentricity (GCAT's orbit classes; NASA Earth Observatory's names).
ORBIT_CLASSES = ["Low Earth orbit", "Medium Earth orbit", "Geosynchronous orbit", "Geostationary orbit",
                 "Very high Earth orbit"]
# What the orbit buttons and chips show for each class (owner, 30 Nov 2026: option a). Never a bare "HEO": GCAT's
# VHEO, with the owner's lowercase v so it can't be read as GCAT's HEO (a highly elliptical shape)
ORBIT_ABBREVIATIONS = {"Low Earth orbit": "LEO", "Medium Earth orbit": "MEO", "Geosynchronous orbit": "GSO",
                       "Geostationary orbit": "GEO", "Very high Earth orbit": "vHEO"}
# Tracker links made before D-067 carry the old codes (?orbit=GEO). They are read as the class that replaced each one
# (HEO was every orbit slower than 24.65 h, now "Very high Earth orbit"); links are the only place a code is accepted.
OLD_ORBIT_CODES = {"LEO": "Low Earth orbit", "MEO": "Medium Earth orbit", "GSO": "Geosynchronous orbit",
                   "GEO": "Geostationary orbit", "HEO": "Very high Earth orbit"}

# GCAT's boundary between its MEO (eccentricity 0 to 0.50) and HEO (0.50 to 0.92) classes (D-067)
HIGHLY_ELLIPTICAL_FROM = 0.50


def upgrade_pre_d067(doc):
    """Bring an objects dataset written before D-067 (envelope schema 1 or 2) up to it, in place; True when it did.

    Transitional (remove once the pipeline has published schema 3 and nothing older can be served): the app deploys
    when the PR merges, but S3 keeps the last good data until the next pipeline run, and a failing run keeps it for
    longer. Without this, that data's codes ("LEO") match none of the filter's names and the orbit filter would show
    nothing. Its codes become the classes that replaced them (OLD_ORBIT_CODES: close but not exact, as 141 objects
    move class under the new edges) and the flag is set from the record's own eccentricity, the pipeline's rule."""
    if doc.get("schema", 3) >= 3:
        return False
    for rec in doc["records"]:
        rec["orbit_class"] = OLD_ORBIT_CODES.get(rec.get("orbit_class"), rec.get("orbit_class"))
        ecc = rec.get("eccentricity")
        rec["flag_highly_elliptical"] = 1 if ecc is not None and ecc >= HIGHLY_ELLIPTICAL_FROM else 0
    return True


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
    @return: (dict) constellation: sorted names; system: sorted names of every system (primary or hosted)
    '''
    constellations = sorted({v for v in filter_table["satellite_constellation_name"] if isinstance(v, str)})
    systems = sorted({s for v in filter_table["satellite_system_names"] if isinstance(v, (list, tuple)) for s in v})
    return {"constellation": constellations, "system": systems}


def sidebar_filter_spec(status, orbit, satname, satcatid, owner, launchvehicle, purpose, year, types=None,
                        constellation=None, system=None, systemprimary=False):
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


def list_objects(objects_df, filter_table, spec):
    '''
    The list view's rows (owner, 27 Nov 2026: every object type, not just payloads): the objects the spec selects,
    placed now (pure function). Objects SGP4 can't place are left out, as on the globe.

    @param objects_df: (DataFrame) the objects dataset's list columns (app/core/state.py LIST_COLUMNS)
    @param filter_table: (DataFrame) the objects dataset's filterable fields (app.core.filter_spec)
    @param spec: (dict or None) the filter spec; None selects nothing
    @return: (DataFrame) the selected objects with lat, lon, alt; the time used
    '''
    ids = [] if spec is None else filter_table.loc[filter_spec.apply(spec, filter_table), "satcat_id"].to_numpy()
    dff = objects_df[objects_df["satcat_id"].isin(ids)].copy()
    time_now = datetime.utcnow()
    dff[["x", "y", "z", "lat", "lon", "alt"]] = compute_satloc(satrecs_for(dff, OMM_FIELDS_OBJECTS), time_now,
                                                               _radius_earth__c, False)
    return dff.dropna(subset=["lat", "lon", "alt"]), time_now


def filter_satellite_data(df_in, filter_table, spec):
    '''
    Filter the app CSV with the sidebar's values through the filter spec, then place the satellites now
    (pure function: neither input is modified).

    The spec runs on the filter table built from the objects dataset (D-035); the CSV rows with the selected
    satcat_ids are kept, so the views see the same columns as before. The app CSV holds payloads only, so with
    payloads switched off these views are empty until 3.6 retires them.

    @param df_in: (DataFrame) the app CSV
    @param filter_table: (DataFrame) the objects dataset's filterable fields (app.core.filter_spec)
    @param spec: (dict or None) the filter spec (the page's filter-spec store, roadmap 3.3a); None selects nothing
    @return: (DataFrame) filtered rows with positions, time used, status encoded 1 (Active) / 0
    '''
    if spec is None:
        ids = []
    else:
        ids = filter_table.loc[filter_spec.apply(spec, filter_table), "satcat_id"].to_numpy()
    df_in = df_in[df_in["SatCatId"].isin(ids)].copy()

    # Compute satellite locations at current time
    time_now = datetime.utcnow()

    df_in[["x","y","z","lat","lon","alt"]] = compute_satloc(satrecs_for(df_in), time_now, _radius_earth__c, False)
    
    # drop only satellites SGP4 could not place; a blank descriptive field must not hide one
    df_in = df_in.dropna(subset=["x","y","z","lat","lon","alt"])
    
    df_in["xp"], df_in["yp"], df_in["zp"] = lla_to_xyz(df_in.lat,df_in.lon,df_in.alt,_radius_earth__c)

    # Generate encoded satelite status for plotting
    sat_status_encoded = np.where(df_in["Status"] == "Active", 1, 0)
    
    return df_in, time_now, sat_status_encoded


def generate_orbital_path(df_in, res, time_now, eci):
    ''' 
    Calculate orbital path for satellite (pure function).

    @param df_in: (DataFrame) Dataframe with satellite data (single row expected)
    @param res: (int) Number of time steps to calculate (resolution)
    @param time_now: (datetime) Current timestamp
    @param eci: (bool) Whether to calculate ECI (3D) or geodetic (2D) coordinates
    @return: (DataFrame) Dataframe with orbital path coordinates
    '''      
    # Calculate delta times for orbit path
    orbit_dt = np.linspace(0,1.*float(df_in["OrbitalPeriod"].values[0]), res)

    # Generate time lapse array
    time_lapse=[]
    for dt in orbit_dt:
        time_lapse = np.append(time_lapse,(time_now + timedelta(minutes=dt)).replace(microsecond=0))
    df_path = pd.DataFrame(compute_satloc(satrecs_for(df_in.iloc[[0]])[0], time_lapse, _radius_earth__c, eci), 
                       columns =["x","y","z","lat","lon","alt"])
    df_path["Datetime"] = time_lapse
    # a satellite that decays during the period: keep only the points SGP4 could compute (hover labels need numbers)
    df_path = df_path.dropna(subset=["x","y","z","lat","lon","alt"]).reset_index(drop=True)
    df_path["xp"], df_path["yp"], df_path["zp"] = lla_to_xyz(df_path.lat,df_path.lon,df_path.alt,_radius_earth__c)    
    for col in np.setdiff1d(list(df_in.columns),list(df_path.columns)):
        df_path[col] = df_in[col].values[0]

    return df_path
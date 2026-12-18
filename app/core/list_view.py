"""The List tab (roadmap 2.4, D-105): its columns, its rows, and its own search and column filters.

The grid (AG Grid Community, `viz_table.py`) and the download (`list_download.py`) both work from the rows built here,
and the browser (`assets/14_list.js`) and this module filter them by the same rules, so "As filtered" in the export
sheet writes exactly the rows the list shows:

- Search: the text, trimmed and in lower case, is part of the name (as shown), the NORAD id, the owner, the operator
  or the constellation (owner, 18 Dec 2026: add the operator).
- A text column filter ("Contains"): the text, trimmed and in lower case, is part of the cell's text.
- A category column filter ("Show (any of)"): the cell's value is one of those picked; null is a value ("–").
- A number column filter (From / To): the cell's value as shown (height in whole km, latitude and longitude to two
  decimals) lies between them, both ends included; either end may be left open; an empty cell never passes.
  Launch date filters on the launch year.

The list state the export sheet posts is {"search": str, "filters": {column: model}, "columns": [column, ...] or
null, "rows": "filtered" | "all"}, a model being {"filterType": "contains", "text": str},
{"filterType": "anyOf", "values": [str or null, ...]} or {"filterType": "range", "from": number or null,
"to": number or null}. `validate_state` refuses anything else.
"""
from __future__ import annotations

import math

import pandas as pd

from app.helper.helper__app_data import list_objects

UNNAMED = "TBA - TO BE ASSIGNED"   # Space-Track's "not yet named"
TYPE_LABELS = {"PAYLOAD": "Payload", "ROCKET BODY": "Rocket body", "DEBRIS": "Debris"}
SHAPE_LABEL = "Highly elliptical"   # D-067: named only when it applies

# The columns, in the grid's order: key (the row field), label, the field name in the file, kind, shown at first.
# Owner's default columns (13 Dec 2026): Name, NORAD id, Type, Status, Orbit class, Height, Owner, Constellation,
# Launch date. Latitude and longitude are offered but hidden (the owner's list wins over the mock); Operator (searched,
# owner 18 Dec 2026), Shape and the position time are hidden.
COLUMNS = (
    ("name", "Name", "object_name", "text", True),
    ("id", "NORAD id", "satcat_id", "num", True),
    ("type", "Type", "object_type", "cat", True),
    ("status", "Status", "operational_status", "cat", True),
    ("orbit", "Orbit class", "orbit_class", "cat", True),
    ("alt", "Height (km)", "alt_km", "num", True),
    ("owner", "Owner", "owner_country", "text", True),
    ("cons", "Constellation", "satellite_constellation_name", "text", True),
    ("op", "Operator", "operator_name", "text", False),
    ("launch", "Launch date", "launch_date", "date", True),
    ("lat", "Latitude", "lat_deg", "num", False),
    ("lon", "Longitude", "lon_deg", "num", False),
    ("shape", "Shape", "flag_highly_elliptical", "cat", False),
    ("time", "Position time (UTC)", "position_time_utc", "time", False),
)
KEYS = tuple(c[0] for c in COLUMNS)
LABELS = {c[0]: c[1] for c in COLUMNS}
FIELDS = {c[0]: c[2] for c in COLUMNS}
KINDS = {c[0]: c[3] for c in COLUMNS}
DEFAULT_SHOWN = tuple(c[0] for c in COLUMNS if c[4])
FILTERABLE = tuple(k for k in KEYS if KINDS[k] != "time")
ROW_KEYS = tuple(k for k in KEYS if k != "time")   # the time is the same for every row: the grid's context holds it
POSITION_KEYS = ("alt", "lat", "lon", "time")

MAX_TEXT = 100
MAX_VALUES = 50
_FILTER_TYPES = {"text": "contains", "cat": "anyOf", "num": "range", "date": "range"}


# ---- the rows -----------------------------------------------------------------------------------------------------

def _launch_day(value, precision):
    """The launch's day from GCAT's launch_datetime ('1998-11-20T06:40:00'): 'YYYY-MM-DD'; coarser when GCAT gives
    only the month or the year ('YYYY-MM', 'YYYY'); None when there is no date."""
    if not value or not isinstance(value, str) or len(value) < 4:
        return None
    precision = (precision or "").rstrip("?")
    if precision == "year":
        return value[:4]
    if precision == "month":
        return value[:7]
    return value[:10]


def launch_dates(satcat_ids, detail_records):
    """Each object's launch day (see _launch_day), in the order of `satcat_ids`, as a category; all empty without
    object_detail."""
    days = {r["satcat_id"]: _launch_day(r.get("launch_datetime"), r.get("launch_datetime_precision"))
            for r in detail_records or []}
    return pd.Categorical([days.get(int(i)) for i in satcat_ids])


def operator_names(satcat_ids, detail_records):
    """Each object's operator (GCAT's operator_name, from object_detail), in the order of `satcat_ids`, as a category;
    all empty without object_detail."""
    names = {r["satcat_id"]: r.get("operator_name") or None for r in detail_records or []}
    return pd.Categorical([names.get(int(i)) for i in satcat_ids])


def _none(series):
    return series.astype(object).where(series.notna(), None)


def list_frame(objects_df, filter_table, spec, at=None, keep_unplaced=False):
    """The list's rows for a filter spec, placed at `at` (None: now), sorted by name: one column per row field, plus
    the raw values the file writes (object_name, object_type, flag_highly_elliptical).

    @return: (DataFrame, the time used)
    """
    dff, when = list_objects(objects_df, filter_table, spec, at, keep_unplaced)
    return frame_from(dff), when


def frame_from(dff):
    """The list's rows from placed objects (list_objects' columns plus launch_date and satellite_constellation_name):
    one column per row field, plus the raw values the file writes, sorted by name then NORAD id."""
    shown_name = dff["object_name"].where(
        dff["object_name"] != UNNAMED, "Not yet named (" + dff["object_id"].fillna("?") + ")")
    alt = dff["alt"].round()
    frame = pd.DataFrame({
        "id": dff["satcat_id"].astype(int),
        "name": shown_name,
        "type": dff["object_type"].map(TYPE_LABELS).fillna(dff["object_type"]),
        "status": dff["operational_status"],
        "orbit": dff["orbit_class"],
        "alt": alt.astype("Int64"),
        "owner": dff["owner_country"],
        "cons": dff["satellite_constellation_name"].astype(object) if "satellite_constellation_name" in dff else None,
        "launch": dff["launch_date"].astype(object) if "launch_date" in dff else None,
        "op": dff["operator_name"].astype(object) if "operator_name" in dff else None,
        "lat": dff["lat"].round(2),
        "lon": dff["lon"].round(2),
        "shape": dff["flag_highly_elliptical"].eq(1).map({True: SHAPE_LABEL, False: None}),
        "object_name": dff["object_name"],
        "object_type": dff["object_type"],
        "flag_highly_elliptical": dff["flag_highly_elliptical"],
    })
    for col in frame.columns:
        if col not in ("id", "lat", "lon"):
            frame[col] = _none(frame[col])
    return frame.sort_values(["name", "id"], kind="stable").reset_index(drop=True)


def row_data(frame):
    """The grid's rowData: the row fields only (ROW_KEYS), gaps as null."""
    out = frame[list(ROW_KEYS)].astype(object).where(frame[list(ROW_KEYS)].notna(), None)
    return out.to_dict("records")


# ---- the list's own search and filters ----------------------------------------------------------------------------

def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def validate_state(state):
    """The list state from the export sheet, checked field by field; ValueError for anything that isn't one."""
    if not isinstance(state, dict) or set(state) - {"search", "filters", "columns", "rows"}:
        raise ValueError("not a list state")
    search = state.get("search", "")
    if not isinstance(search, str) or len(search) > MAX_TEXT:
        raise ValueError("search")
    filters = state.get("filters") or {}
    if not isinstance(filters, dict):
        raise ValueError("filters")
    clean = {}
    for key, model in filters.items():
        if key not in FILTERABLE or not isinstance(model, dict):
            raise ValueError(f"filter {key!r}")
        kind = _FILTER_TYPES[KINDS[key]]
        if model.get("filterType") != kind:
            raise ValueError(f"filter {key!r}: type")
        if kind == "contains":
            text = model.get("text", "")
            if set(model) - {"filterType", "text"} or not isinstance(text, str) or len(text) > MAX_TEXT:
                raise ValueError(f"filter {key!r}")
        elif kind == "anyOf":
            values = model.get("values")
            if (set(model) - {"filterType", "values"} or not isinstance(values, list) or len(values) > MAX_VALUES
                    or not all(v is None or (isinstance(v, str) and len(v) <= MAX_TEXT) for v in values)):
                raise ValueError(f"filter {key!r}")
        else:
            if set(model) - {"filterType", "from", "to"} or not all(
                    model.get(end) is None or _is_number(model.get(end)) for end in ("from", "to")):
                raise ValueError(f"filter {key!r}")
        clean[key] = model
    columns = state.get("columns")
    if columns is not None and (not isinstance(columns, list) or not columns or len(columns) > len(KEYS)
                                or not all(c in KEYS for c in columns) or len(set(columns)) != len(columns)):
        raise ValueError("columns")
    rows = state.get("rows", "filtered")
    if rows not in ("filtered", "all"):
        raise ValueError("rows")
    return {"search": search, "filters": clean, "columns": columns, "rows": rows}


def _active(key, model):
    kind = model["filterType"]
    if kind == "contains":
        return bool(model.get("text", "").strip())
    if kind == "anyOf":
        return bool(model.get("values"))
    return model.get("from") is not None or model.get("to") is not None


def _lower(series):
    return series.map(lambda v: "" if v is None else str(v).lower())


def apply_state(frame, state):
    """The rows of `frame` that pass the list's search and column filters (rules at the top), in frame order."""
    keep = pd.Series(True, index=frame.index)
    q = state.get("search", "").strip().lower()
    if q:
        keep &= (_lower(frame["name"]).str.contains(q, regex=False)
                 | frame["id"].astype(str).str.contains(q, regex=False)
                 | _lower(frame["owner"]).str.contains(q, regex=False)
                 | _lower(frame["op"]).str.contains(q, regex=False)
                 | _lower(frame["cons"]).str.contains(q, regex=False))
    for key, model in state.get("filters", {}).items():
        if not _active(key, model):
            continue
        kind = model["filterType"]
        col = frame[key]
        if kind == "contains":
            keep &= _lower(col).str.contains(model["text"].strip().lower(), regex=False)
        elif kind == "anyOf":
            picked = set(model["values"])
            keep &= col.map(lambda v: v in picked)
        else:
            values = col.map(lambda v: None if v is None or (isinstance(v, float) and math.isnan(v))
                             else (int(str(v)[:4]) if key == "launch" else float(v)))
            lo, hi = model.get("from"), model.get("to")
            keep &= values.map(lambda v: v is not None and (lo is None or v >= lo) and (hi is None or v <= hi))
    return frame[keep]


def describe_state(state):
    """The list's search and filters in words, one line each (for the file's notes); [] when none is active."""
    lines = []
    if state.get("search", "").strip():
        lines.append(f'Search (name, NORAD id, owner, operator or constellation) contains "{state["search"].strip()}"')
    for key in KEYS:
        model = state.get("filters", {}).get(key)
        if not model or not _active(key, model):
            continue
        label = LABELS[key]
        kind = model["filterType"]
        if kind == "contains":
            lines.append(f'{label} contains "{model["text"].strip()}"')
        elif kind == "anyOf":
            lines.append(f"{label} is one of: " + "; ".join("– (none)" if v is None else v for v in model["values"]))
        else:
            unit = " (launch year)" if key == "launch" else ""
            lo, hi = model.get("from"), model.get("to")
            ends = [f"from {lo:g}" if lo is not None else "", f"to {hi:g}" if hi is not None else ""]
            lines.append(f"{label}{unit} " + " ".join(e for e in ends if e))
    return lines

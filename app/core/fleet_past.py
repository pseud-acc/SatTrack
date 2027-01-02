"""The satellites of a fleet the tracker doesn't hold, for the Fleets section (D-157): those that came down, were lost or
left Earth orbit, and those still up without a public orbit. From the satellite_lifecycle dataset (GCAT's whole catalogue
since 1957), by the rules fleet_yearly counts with (pipeline/transform/analyses/app_export/app__fleet_yearly.sql), so a
fleet's list and its yearly figures cover the same satellites.

The file is large, so it is read once, a record at a time, in the pass app/core/launch_history.py already makes over it
(Past.add); each satellite is then kept as one short JSON text, and a fleet as the numbers of its satellites."""
import json
import re
from array import array
from collections import defaultdict

CELESTRAK_NAMES = ("celestrak_program_majority", "celestrak_family_majority")
WORKING, IDLE, DOWN, LOST, AWAY = "Working", "Not working", "Came down", "Lost from tracking", "Left Earth orbit"   # as on a launch's page
NO_ORBIT, BEYOND = "No public orbit", "Beyond Earth orbit"
FIELDS = ("satcat_id", "name", "status", "launch", "orbit", "operator", "launch_operator", "ended", "owner", "purpose")


def ended_text(x):
    """When it came down or was destroyed, no closer than GCAT dates it: a day, a month or a year; '' when not known."""
    date, precision = x["descent_date"] or "", x["descent_date_precision"] or ""
    return date[:7] if precision.startswith("month") else date[:4] if re.match("quarter|year|decade|century", precision) else date[:10]


class Past:
    """known: the SATCAT numbers the tracker holds; those satellites come from its own rows, never from here."""

    def __init__(self, known):
        self.known = frozenset(known)
        self.rows = []
        self.fleets = defaultdict(lambda: array("i"))   # (kind, name) -> places in rows; kind "launch": by operator at launch

    def add(self, x):
        if x["sat_type_class"] != "P" or x["satcat_id"] in self.known:
            return
        number = x["jcat"][1:]   # GCAT's own number for an object it hasn't matched yet is often the tracker's: never listed twice
        if x["satcat_id"] is None and number.isdigit() and int(number) in self.known:
            return
        end, ended, orbit = x["orbit_end_kind"], "", ""
        if end == "in_orbit":
            status, orbit = WORKING if x["operational_status"] == "Active" else IDLE, NO_ORBIT if x["flag_earth_orbit"] else BEYOND
        else:
            status, ended = {"came_down_to_earth": DOWN, "lost": LOST}.get(end, AWAY), ended_text(x)
        now, launch = x["current_operator_group_name"] or "", x["operator_group_name"] or ""
        at = len(self.rows)
        self.rows.append(json.dumps([x["satcat_id"], x["gcat_name"] or "", status, (x["gcat_launch_date"] or "")[:10], orbit, now, launch, ended,
                                     x["current_owner_state_name"] or x["owner_state_name"], x["purpose_group"]], separators=(",", ":"), ensure_ascii=False))
        if x["satellite_program_display_name_source"] in CELESTRAK_NAMES:
            self.fleets[("constellation", x["satellite_program_display_name"])].append(at)
        for kind, name in (("system", x["lifecycle_satellite_system_name"]), ("operator", now), ("launch", launch)):
            if name:
                self.fleets[(kind, name)].append(at)

    def done(self):
        """Everything is read: let go of what only reading needed."""
        self.known, self.fleets = None, dict(self.fleets)
        return self

    def has(self, kind, name):
        return (kind, name) in self.fleets

    def of(self, kind, name):
        """[{FIELDS}] of one fleet."""
        rows = json.loads("[" + ",".join(self.rows[i] for i in self.fleets.get((kind, name), ())) + "]")
        return [dict(zip(FIELDS, r)) for r in rows]


def load(lifecycle_gzip, known):
    """Past from the dataset's gzip bytes on their own: when no other reader is passing over it."""
    from app.core.data_api import iter_records
    out = Past(known)
    for x in iter_records(lifecycle_gzip):
        out.add(x)
    return out

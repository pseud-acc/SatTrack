"""The satellites of a fleet the tracker doesn't hold, for the Fleets section (D-157): those that came down, were lost or
left Earth orbit, and those still up without a public orbit. From the satellite_lifecycle dataset (GCAT's whole catalogue
since 1957), by the rules fleet_yearly counts with (pipeline/transform/analyses/app_export/app__fleet_yearly.sql), so a
fleet's list and its yearly figures cover the same satellites: GCAT says what is a payload and whose it is, for those the
tracker holds too (Past.held). Space-Track types a few objects otherwise: a payload bolted to a spent stage as the rocket,
a stage or a piece as a payload.

The file is large, so it is read once, a record at a time, in the pass app/core/launch_history.py already makes over it
(Past.add); each satellite is then kept as one short JSON text, and a fleet as the numbers of its satellites."""
import json
import re
from array import array
from collections import Counter, defaultdict

CELESTRAK_NAMES = ("celestrak_program_majority", "celestrak_family_majority")
WORKING, IDLE, DOWN, LOST, AWAY = "Working", "Not working", "Came down", "Lost from tracking", "Left Earth orbit"   # as on a launch's page
BROKE = "Broke up"
NO_ORBIT, BEYOND, JOINED = "No public orbit", "Beyond Earth orbit", "Joined to another craft"
FIELDS = ("satcat_id", "name", "status", "launch", "orbit", "operator", "launch_operator", "ended", "owner", "purpose")


def ended_text(x):
    """When it came down or was destroyed, no closer than GCAT dates it: a day, a month or a year; '' when not known."""
    date, precision = x["descent_date"] or "", x["descent_date_precision"] or ""
    return date[:7] if precision.startswith("month") else date[:4] if re.match("quarter|year|decade|century", precision) else date[:10]


class Past:
    """objects: the tracker's records. A payload it holds as one comes from its own row, never from rows here."""

    def __init__(self, objects):
        self.known = {r["satcat_id"]: r["object_type"] == "PAYLOAD" for r in objects}
        self.unseen = {i for i, payload in self.known.items() if payload}   # payloads the tracker has and GCAT's list doesn't yet
        self.held = defaultdict(lambda: array("i"))     # (kind, name) -> SATCAT numbers of its payloads the tracker holds
        self.other = set()      # Space-Track's payloads that GCAT types as a stage, a part or debris
        self.broken = set()     # of those, the largest piece of a satellite that broke up, which GCAT names "<satellite> main debris"
        self.joined = set()     # held payloads docked with or bolted to another craft, which no count of satellites in orbit has
        self.signal = Counter()   # (kind, name) -> those shown as working because they still transmit, though their mission is over:
        self.rows = []            # the figures over time count them as not working
        self.fleets = defaultdict(lambda: array("i"))   # (kind, name) -> places in rows; kind "launch": by operator at launch

    def add(self, x):
        sid = x["satcat_id"]
        if sid is None and x["jcat"][1:].isdigit() and int(x["jcat"][1:]) in self.known:
            sid = int(x["jcat"][1:])   # GCAT's own number for an object it hasn't matched yet is often the tracker's: never listed twice
        payload = self.known.get(sid)   # None: the tracker doesn't hold it
        self.unseen.discard(sid)
        if x["sat_type_class"] != "P":
            if payload:
                self.other.add(sid)
                if x["sat_type_class"] == "D" and re.search(r"\bdebris$", x["gcat_name"] or ""):
                    self.broken.add(sid)
            return
        if x["operational_status"] == "Active" and not x["flag_still_operating"] and x["orbit_end_kind"] == "in_orbit" and x["flag_earth_orbit"]:
            self.signal.update(self.keys(x))
        joined = not x["flag_earth_orbit"] and re.match("Attached|Docked", x["current_status"] or "")
        if payload:
            if joined:
                self.joined.add(sid)
            for key in self.keys(x):
                self.held[key].append(sid)
            return
        end, ended, orbit = x["orbit_end_kind"], "", ""
        if end == "in_orbit":
            status = WORKING if x["operational_status"] == "Active" else IDLE
            orbit = (JOINED if joined else BEYOND if not x["flag_earth_orbit"] else NO_ORBIT if payload is None
                     else x["operational_orbit_class"] or "")   # held, but as the stage it is bolted to
        else:
            status = {"came_down_to_earth": DOWN, "lost": LOST}.get(end, BROKE if x["current_status"] == "Exploded" else AWAY)
            ended = ended_text(x)
        now, launch = x["current_operator_group_name"] or "", x["operator_group_name"] or ""
        at = len(self.rows)
        self.rows.append(json.dumps([x["satcat_id"], x["gcat_name"] or "", status, (x["gcat_launch_date"] or "")[:10], orbit, now, launch, ended,
                                     x["current_owner_state_name"] or x["owner_state_name"], x["purpose_group"]], separators=(",", ":"), ensure_ascii=False))
        for key in self.keys(x):
            self.fleets[key].append(at)

    @staticmethod
    def keys(x):
        """The fleets a payload counts in, as fleet_yearly counts them."""
        constellation = x["satellite_program_display_name"] if x["satellite_program_display_name_source"] in CELESTRAK_NAMES else None
        return [(kind, name) for kind, name in (("constellation", constellation), ("system", x["lifecycle_satellite_system_name"]),
                                                ("operator", x["current_operator_group_name"]), ("launch", x["operator_group_name"])) if name]

    def done(self):
        """Everything is read: let go of what only reading needed."""
        self.known, self.fleets, self.held, self.unseen = None, dict(self.fleets), dict(self.held), set(self.unseen)   # set(): an emptied one keeps its size
        return self

    def has(self, kind, name):
        return (kind, name) in self.fleets

    def of(self, kind, name):
        """[{FIELDS}] of one fleet."""
        rows = json.loads("[" + ",".join(self.rows[i] for i in self.fleets.get((kind, name), ())) + "]")
        return [dict(zip(FIELDS, r)) for r in rows]


def load(lifecycle_gzip, objects):
    """Past from the dataset's gzip bytes on their own: when no other reader is passing over it."""
    from app.core.data_api import iter_records
    out = Past(objects)
    for x in iter_records(lifecycle_gzip):
        out.add(x)
    return out

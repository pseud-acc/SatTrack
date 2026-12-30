"""Everything that has come down since 1957, for the re-entry pages (D-138): GCAT's records through the reentries_past dataset,
with the falls Space-Track's final messages confirm and GCAT hasn't listed yet.

Read once at start-up and on each data reload, one record at a time (the dataset is about 31 MB of JSON, never held whole).
What stays is small: each record compressed in blocks, for the page every re-entry has (get), and two derived files for the
browser, kept with the other datasets and served on addresses that move with their content:

    /data/reentry_list.json?v=<version>   every re-entry, a row each: read when a visitor searches or looks past 12 months
    /data/reentry_big.json?v=<version>    the ones of a tonne or more, with what is known about each

The last 12 months travel in the page (recent_json). The app builds these files itself, so they have no
published contract (data_reload.BUILT_BY_APP); LIST_FIELDS and BIG_FIELDS below are their fields.
Without reentries_past (before the pipeline first publishes it) the pages have reentries_recent's 12 months and no big objects.

Rules, all applied by code to whatever GCAT holds that day:
- how it came down: GCAT's class. "Fell by itself" is R (natural decay), "Steered down" is D (deorbited), "Landed" is L. A crewed
  ship GCAT marks D, and anything it marks as crashed on landing (LF), was lost in an accident. Starlink satellites are "not
  recorded": GCAT lists them all as natural decay, and SpaceX says it lowers them on purpose, so the class can't be right for all;
- awaiting its catalogue entry: the object's latest message was sent after its own predicted time (Space-Track's final message)
  and its catalogue number isn't among GCAT's falls. Matched by number, so nothing is counted twice; gone once GCAT lists it.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import zlib
from array import array
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import datetime

import brotli

from app.core.place_words import place

BLOCK = 64
BIG_KG = 1000
RECENT_DAYS = 366
FELL, STEERED, LANDED, LOST, UNKNOWN = range(5)
HOW = ("Fell by itself", "Steered down", "Landed", "Lost in an accident", "Not recorded")
KINDS = ("Satellite", "Rocket stage", "Debris", "Crewed ship", "Space station", "Starlink satellite", "Cargo ship", "Starship test ship")
SATELLITE, ROCKET, DEBRIS, CREW, STATION, STARLINK, CARGO, STARSHIP = range(8)
CARGO_NAMES = re.compile(r"^(Dragon|Cygnus|Progress|Tianzhou|HTV|Jules Verne|Johannes Kepler|Edoardo Amaldi|Albert Einstein|Georges Lemaitre)\b")
# Names people know, for the few objects GCAT lists under a part's or a stage's name (docs/decisions/D-138 lists each source)
NAMES = {6634: "Skylab’s rocket", 6633: "Skylab", 13138: "Salyut 7", 10382: "Salyut 6", 37820: "Tiangong 1", 41765: "Tiangong 2",
         21225: "Compton Observatory", 45601: "Long March 5B (2020)", 48275: "Long March 5B (2021)", 53240: "Long March 5B (July 2022)",
         54217: "Long March 5B (November 2022)"}
# GCAT's region text for objects without coordinates, in words; any other text is shown as no place recorded
REGIONS = {"POR": "the Pacific", "Pacific": "the Pacific", "SW POR": "the south-west Pacific", "S POR": "the South Pacific",
           "S Pacific": "the South Pacific", "SE Pacific": "the south-east Pacific", "W POR": "the western Pacific", "IOR": "the Indian Ocean",
           "Indian Ocean": "the Indian Ocean", "SW AOR": "the south-west Atlantic", "S AOR": "the South Atlantic", "Philipp.Sea": "the Philippine Sea",
           "E USA": "the eastern US", "Eastern US": "the eastern US", "USA": "the US", "Zhongguo": "China", "Saudi": "Saudi Arabia",
           "Saudi Ar.": "Saudi Arabia", "N Zealand": "New Zealand", "Gujarat": "Gujarat, India", "I. Mongolia": "Inner Mongolia", "KRZ": "Kazakhstan",
           "KSC SLF": "Kennedy Space Center", "Amur, Russia": "Amur, Russia",
           **{name: name for name in ("Argentina", "Hawaii", "Texas", "Brazil", "Australia", "Bolivia", "Mexico", "Indonesia", "Wisconsin", "Yukon",
                                      "Nova Scotia", "Oregon", "Utah", "Europe", "Tashkent", "Irkutsk", "Tibet", "Africa", "Aral Sea", "Black Sea")}}
SITES = {"Baykonur": "Baikonur", "Canaveral": "Cape Canaveral", "Kennedy": "Kennedy Space Center", "Kourou": "Kourou, French Guiana",
         "Pt Arguello": "Point Arguello", "Taiyuan Space Center": "Taiyuan", "Wallops I": "Wallops Island", "Vostochniy": "Vostochny",
         "Huang Hai": "a ship in the Yellow Sea", "Yasniy": "Yasny", "Kirimati": "Kiritimati"}
LIST_FIELDS = ("satcat_id", "name", "gcat_name", "type", "kind", "how", "date", "date_precision", "days_in_orbit", "days_worked", "latitude",
               "longitude", "place_uncertain", "place", "mass_kg", "mass_estimated", "owner", "operator", "launched", "awaiting_entry")
LISTED = ("date_precision", "place", "owner", "operator")   # written as positions in the file's own lists
BIG_FIELDS = LIST_FIELDS + ("rocket", "site", "maker", "model", "length_m", "width_m", "span_m", "shape", "orbit_low_km", "orbit_high_km",
                            "tilt_deg", "carried", "purpose", "same_model", "same_model_steered")


def type_letter(sat_type_class):
    """P, R or D: GCAT's components (C) are shown as debris, as on every page."""
    return sat_type_class if sat_type_class in ("P", "R") else "D"


def plain_name(satcat_id, name):
    """The object's name as the pages write it."""
    if satcat_id in NAMES:
        return NAMES[satcat_id]
    name = (name or f"Object {satcat_id}").replace("STARLINK", "Starlink").replace("ELECTRON KICK STAGE R/B", "Electron kick stage")
    name = name.replace("ELECTRON R/B", "Electron upper stage").replace("VIGORIDE", "Vigoride")
    name = re.sub(r"^Starlink (?=\d)", "Starlink-", name)
    return re.sub(r"^Kosmos-", "Cosmos ", re.sub(r"^deb ", "Debris from ", name))


def kind_of(r):
    """The position in KINDS of a reentries_past or reentry_objects record."""
    code, letter = r.get("sat_type") or "", type_letter(r["sat_type_class"])
    if code.startswith("PH"):
        return CREW
    if code.startswith("PP H M"):
        return STATION
    name = r.get("gcat_name") or ""
    if name.startswith("Starship"):
        return STARSHIP
    if letter == "P":
        if (r.get("satellite_program_display_name") or r.get("satellite_program_family")) == "Starlink":
            return STARLINK
        if CARGO_NAMES.match(name):
            return CARGO
    return {"P": SATELLITE, "R": ROCKET, "D": DEBRIS}[letter]


def how_of(r, kind):
    code = r["reentry_status_code"]
    if kind == STARLINK:
        return UNKNOWN
    if code == "LF" or (kind == CREW and code == "D"):
        return LOST
    return {"R": FELL, "D": STEERED, "L": LANDED}.get(code, UNKNOWN)


def region(text):
    return REGIONS.get((text or "").rstrip("?").strip())


def site_name(name):
    """A launch site as most people write it; None for a code GCAT gives no name for."""
    return SITES.get(name) or (None if not name or re.fullmatch(r"[A-Z0-9-]+", name) else name)


def maker_name(name):
    return re.sub(r" im\. .*", "", re.sub(r"\s*\([^)]*\)", "", name or "")).replace("?", "").split("/")[0].strip() or None


def _days(start, end):
    if not start or not end:
        return None
    return (datetime.fromisoformat(end[:10]) - datetime.fromisoformat(start[:10])).days


def _tidy(value):
    return None if value is None else int(value) if value >= 10 or value == int(value) else round(value, 1)


def row(r):
    """A record as {LIST_FIELDS: value}, from reentries_past or (fewer facts) reentries_recent."""
    kind = kind_of(r)
    lat, lon = r.get("descent_latitude"), r.get("descent_longitude")
    placed = lat is not None and lon is not None
    name = plain_name(r["satcat_id"], r["gcat_name"])
    worked = _days(r.get("gcat_launch_date"), r.get("end_operation_date"))
    days = _days(r.get("gcat_launch_date"), r["descent_date"])
    return {"satcat_id": r["satcat_id"], "name": name, "gcat_name": r["gcat_name"] if r["gcat_name"] != name else None,
            "type": type_letter(r["sat_type_class"]), "kind": kind, "how": how_of(r, kind), "date": r["descent_date"][:16],
            "date_precision": r.get("descent_date_precision") or "day", "days_in_orbit": days,
            "days_worked": worked if worked and days and 0 < worked < days and kind != STATION else None,
            "latitude": round(lat, 1) if placed else None, "longitude": round(lon, 1) if placed else None,
            "place_uncertain": int(bool(placed and r.get("flag_descent_location_uncertain"))),
            "place": place(lat, lon) if placed else region(r.get("descent_location")),
            "mass_kg": _tidy(r.get("mass_kg")), "mass_estimated": int(bool(r.get("flag_mass_estimated"))),
            "owner": r.get("owner_state_name"), "operator": (r.get("operator_name") or "").replace("SpaceX/Seattle", "SpaceX") or None,
            "launched": r.get("gcat_launch_date"), "awaiting_entry": 0}


def is_big(x):
    return (x["mass_kg"] or 0) >= BIG_KG and x["how"] in (FELL, STEERED)


def carried(r):
    """What a rocket stage took up: "Starlink 1166 and 58 more"."""
    names = [re.sub(r"\s*\([^)]*\)", "", n) for n in r.get("launch_payload_names") or []]
    if type_letter(r["sat_type_class"]) != "R" or not names:
        return None
    more = (r.get("launch_payload_count") or 0) - len(names)
    return ", ".join(names) + f" and {more:,} more" if more > 0 else " and ".join(names)


def _big(r, x):
    return {**x, "rocket": r["launch_vehicle_type"], "site": site_name(r["launch_site_name"]), "maker": maker_name(r["manufacturer_name"]),
            "model": r["bus"], "length_m": r["length_m"], "width_m": r["diameter_m"], "span_m": r["span_m"], "shape": r["shape"],
            "orbit_low_km": _tidy(r["canonical_perigee_km"]), "orbit_high_km": _tidy(r["canonical_apogee_km"]),
            "tilt_deg": r["canonical_inclination_deg"], "carried": carried(r), "purpose": r["purpose_group"],
            "same_model": None, "same_model_steered": None}


class _Table:
    """A derived file being written: its rows as text, with the repeated words held once in lists."""

    def __init__(self, fields):
        self.fields, self.lists, self.at, self.rows = fields, {k: [] for k in LISTED}, {k: {} for k in LISTED}, []

    def add(self, x):
        out = []
        for k in self.fields:
            v = x[k]
            if k in self.at and v is not None:
                if v not in self.at[k]:
                    self.at[k][v] = len(self.lists[k])
                    self.lists[k].append(v)
                v = self.at[k][v]
            out.append(v)
        self.rows.append(json.dumps(out, separators=(",", ":"), ensure_ascii=False))

    def body(self, name, generated_at):
        """The file: an envelope, then a row a line (made as bytes at once, so the text is never held twice)."""
        head = {"dataset": name, "generated_at": generated_at, "count": len(self.rows), "kinds": KINDS, "hows": HOW, "lists": self.lists,
                "fields": list(self.fields)}
        return (json.dumps(head, separators=(",", ":"), ensure_ascii=False)[:-1] + ',"records":[' + ",".join(self.rows) + "]}").encode("utf-8")


def _files(body, quality):
    digest = hashlib.sha256(body).hexdigest()
    return {"br": brotli.compress(body, quality=quality), "gzip": gzip.compress(body, 6, mtime=0)}, digest[:16]


class Records:
    """See the module's note. total, by_year, recent (count) include the falls awaiting their entry."""

    def __init__(self, generated_at):
        self.generated_at = generated_at
        self.ids, self.block_of, self.blocks = array("I"), array("I"), []   # sorted by satcat_id; which block each is in
        self.complete = False       # every fall since 1957 is here, not only the last 12 months
        self.total = self.catalogued = 0
        self.by_year, self.first_year = Counter(), None
        self.pending = []           # rows of the falls awaiting their catalogue entry, newest first
        self.recent_count = self.recent_starlink = self.recent_placed = self.recent_other = self.recent_fell = 0
        self.recent_json, self.recent_ids = None, array("I")
        self.big_count = 0
        self.files, self.versions = {}, {}

    def get(self, satcat_id):
        """The dataset's record of an object that has come down, or None."""
        i = bisect_left(self.ids, satcat_id)
        if i == len(self.ids) or self.ids[i] != satcat_id:
            return None
        return next(r for r in json.loads(zlib.decompress(self.blocks[self.block_of[i]])) if r["satcat_id"] == satcat_id)

    def __contains__(self, satcat_id):
        i = bisect_left(self.ids, satcat_id)
        return i < len(self.ids) and self.ids[i] == satcat_id


def pending_rows(forecasts, known, facts):
    """The falls Space-Track's final messages confirm that `known` (GCAT's numbers) lacks, newest first."""
    out = []
    for o in forecasts.objects.values() if forecasts is not None else ():
        m = o["last"]
        if m["issued"] <= m["due"] or o["id"] in known:
            continue
        f = facts.get(o["id"]) or {}
        kind = kind_of({"sat_type_class": {"p": "P", "r": "R", "d": "D"}.get(o["type"], "D"), "gcat_name": o["name"], **f}) if f or o["type"] != "u" else SATELLITE
        placed = m["lat"] is not None and m["lon"] is not None
        lon = (m["lon"] + 180) % 360 - 180 if placed else None
        when = m["due"].isoformat()
        out.append({"satcat_id": o["id"], "name": o["name"], "gcat_name": None, "type": type_letter(f.get("sat_type_class") or {"p": "P", "r": "R"}.get(o["type"], "D")),
                    "kind": kind, "how": UNKNOWN, "date": when[:16], "date_precision": "minute", "days_in_orbit": _days(f.get("gcat_launch_date"), when),
                    "days_worked": None, "latitude": round(m["lat"], 1) if placed else None, "longitude": round(lon, 1) if placed else None,
                    "place_uncertain": 0, "place": place(m["lat"], lon) if placed else None, "mass_kg": _tidy(f.get("mass_kg")),
                    "mass_estimated": int(bool(f.get("flag_mass_estimated"))), "owner": f.get("owner_state_name"),
                    "operator": (f.get("operator_name") or "").replace("SpaceX/Seattle", "SpaceX") or None, "launched": f.get("gcat_launch_date"),
                    "awaiting_entry": 1})
    return sorted(out, key=lambda x: (x["date"], x["satcat_id"]), reverse=True)


def load(past_gzip, recent, forecasts, facts, generated_at, quality=5):
    """Records, or None without either dataset. past_gzip: reentries_past's gzip bytes; recent: reentries_recent's records, used
    without it; facts: {satcat_id: reentry_objects record}."""
    if past_gzip is None and not recent:
        return None
    from app.core.data_api import iter_records
    out = Records(generated_at)
    out.complete = past_gzip is not None
    table, big, near, block, where = _Table(LIST_FIELDS), [], [], [], []

    def close():
        if block:
            out.blocks.append(zlib.compress(json.dumps(block, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), 9))
            block.clear()

    source = iter_records(past_gzip) if out.complete else recent
    since = None
    if recent:   # reentries_recent's own window, so the two never disagree about what the last 12 months are
        since = min(r["descent_date"] for r in recent)[:16]
    held = {r["jcat"] for r in recent or ()}
    for r in source:
        x = row(r)
        out.catalogued += 1
        out.by_year[int(x["date"][:4])] += 1
        if out.complete:
            table.add(x)
            if is_big(x):
                big.append(_big(r, x))
            if r["satcat_id"]:
                where.append((r["satcat_id"], len(out.blocks)))
                block.append(r)
                if len(block) == BLOCK:
                    close()
        elif r["satcat_id"]:
            where.append((r["satcat_id"], len(out.blocks)))
            block.append(r)
            if len(block) == BLOCK:
                close()
        if not out.complete or r["jcat"] in held:
            near.append(x)
    close()
    where.sort()
    out.ids, out.block_of = array("I", (i for i, _ in where)), array("I", (b for _, b in where))
    out.pending = pending_rows(forecasts, out, facts)
    for x in out.pending:
        out.by_year[int(x["date"][:4])] += 1
        if out.complete:
            table.add(x)
        if since is None or x["date"] >= since:
            near.append(x)
    out.total, out.first_year = sum(out.by_year.values()), min(out.by_year)
    near.sort(key=lambda x: (x["date"], x["satcat_id"] or 0), reverse=True)
    out.recent_count, out.recent_ids = len(near), array("I", (x["satcat_id"] for x in near if x["satcat_id"]))
    out.recent_starlink = sum(x["kind"] == STARLINK for x in near)
    out.recent_placed = sum(x["latitude"] is not None for x in near)
    others = [x for x in near if x["kind"] != STARLINK and not x["awaiting_entry"]]
    out.recent_other, out.recent_fell = len(others), sum(x["how"] == FELL for x in others)
    small = _Table(LIST_FIELDS)
    for x in near:
        small.add(x)
    out.recent_json = small.body("reentry_list", generated_at).decode("utf-8")
    if out.complete:
        out.files["reentry_list"], out.versions["reentry_list"] = _files(table.body("reentry_list", generated_at), quality)
        table = None
        models, steered = Counter(b["model"] for b in big if b["model"]), defaultdict(int)
        for b in big:
            steered[b["model"]] += b["how"] == STEERED
        big.sort(key=lambda b: (-b["mass_kg"], b["date"]))
        final = _Table(BIG_FIELDS)
        for b in big:
            if b["model"]:
                b["same_model"], b["same_model_steered"] = models[b["model"]], steered[b["model"]]
            final.add(b)
        out.big_count = len(big)
        out.files["reentry_big"], out.versions["reentry_big"] = _files(final.body("reentry_big", generated_at), quality)
    return out


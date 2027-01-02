"""Every launch to orbit or beyond since 1957, for the Every launch page and the page each launch has (D-143): GCAT's launches through
the launches_past dataset, and what each one left in the satellite catalogue through satellite_lifecycle.

Read once at start-up and on each data reload, one record at a time (the two files are about 90 MB of JSON, never held whole). What
stays is small: each launch with its objects, compressed in blocks, for its page (get), and two derived files for the browser, kept
with the other datasets and served on addresses that move with their content:

    /data/launch_list.json?v=<version>    every launch, a row each: the globe and the list draw from it
    /data/launch_names.json?v=<version>   the names of what each launch carried: read when a visitor types three letters or more

The app builds these files itself, so they have no published contract (data_reload.BUILT_BY_APP); LIST_FIELDS below are the fields.

Rules, all applied by code to whatever GCAT holds that day:
- a launch counts when the rocket set off for orbit or beyond, whether or not it got there, as history_yearly counts. A rocket lost or
  stopped before lift-off is kept, marked, and not counted;
- an object belongs to the launch its international number names; what GCAT numbers under another launch, such as a satellite let go
  from the space station, belongs to the rocket that carried it (objects_catalogued_elsewhere);
- what a launch was for is the purpose most of its satellites have; a country is the one that launched the rocket.

Without satellite_lifecycle the pages say how many payloads each launch carried and not what became of them. A launches_past file
written before D-143 has no orbit tilts, launching states or pads: `has_paths` is False and those parts are left out.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import zlib
from bisect import bisect_right
from collections import Counter, defaultdict

import brotli

from app.core.launch_records import cause, plain

BLOCK = 64
REACHED, PARTLY, FAILED, LOST_ON_PAD, STOPPED = range(5)
OUTCOMES = {"Success": REACHED, "Partial success": PARTLY, "Failure": FAILED, "Pad explosion": LOST_ON_PAD, "Pad abort": STOPPED}
LOW, HIGH, BEYOND, FELL, UNKNOWN = range(5)        # where it was going: the colours on the globe
HIGH_KM = 2000
SATELLITE, STAGE, PART, DEBRIS = range(4)
KINDS = {"P": SATELLITE, "R": STAGE, "C": PART, "D": DEBRIS}
UP, DOWN, LOST, AWAY, NEVER = range(5)             # where an object is now
ENDS = {"in_orbit": UP, "came_down_to_earth": DOWN, "lost": LOST}

# The launching state by GCAT's code. Europe is ESA, its member states and Arianespace, which launch together
COUNTRY = {"US": "United States", "SU": "Soviet Union", "RU": "Russia", "CN": "China", "J": "Japan", "IN": "India", "NZ": "New Zealand",
           "IR": "Iran", "IL": "Israel", "KR": "South Korea", "KP": "North Korea", "BR": "Brazil", "AU": "Australia", "CYM": "Sea Launch company",
           **{code: "Europe" for code in ("F", "I-ESA", "I-ELDO", "I", "D", "UK", "E", "S", "N")}}
_CAPE, _VAFB, _KY, _WEN = (("Cape Canaveral", "Florida, United States"), ("Vandenberg", "California, United States"),
                           ("Kapustin Yar", "Russia"), ("Wenchang", "Hainan, China"))
# GCAT's site names as most people write them, with the place. A site that isn't here is shown under GCAT's own name and country
SITES = {"Baykonur": ("Baikonur", "Kazakhstan"), "Canaveral": _CAPE, "Kennedy": _CAPE, "Spaceport Florida": _CAPE, "Vandenberg": _VAFB,
         "Pt Arguello": _VAFB, "Kourou": ("Kourou", "French Guiana"), "KY": _KY, "Kapustin Yar": _KY, "Wallops I": ("Wallops Island", "Virginia, United States"),
         "Wenchang": _WEN, "Hainan CLS": _WEN, "Kirimati": ("Sea Launch", "Pacific Ocean"), "Kagoshima": ("Uchinoura", "Japan"),
         "Vostochniy": ("Vostochny", "Russia"), "Huang Hai": ("Yellow Sea", "off China"), "Starbase": ("Starbase", "Texas, United States"),
         "Kwajalein": ("Kwajalein", "Marshall Islands"), "Yasniy": ("Yasny", "Russia"), "San Marco": ("San Marco platform", "off Kenya"),
         "Kodiak": ("Kodiak", "Alaska, United States"), "Alcantara": ("Alcântara", "Brazil"), "Barents Sea": ("Barents Sea", "off Russia"),
         "East China Sea": ("East China Sea", "off China"), "Andoya": ("Andøya", "Norway"), "Yangjiang": ("Yangjiang", "off China"),
         "Gando": ("Gran Canaria", "Spain"), "Bowen": ("Bowen", "Australia"), "Newquay": ("Newquay", "United Kingdom"),
         "Kauai": ("Kauai", "Hawaii, United States"), "China Lake": ("China Lake", "California, United States"),
         "Edwards AFB": ("Edwards", "California, United States"), "Mojave": ("Mojave", "California, United States")}
# GCAT's short names for launching organisations, in full. One that isn't here is shown under its full name in GCAT
_USAF, _SSD, _LEWIS = "US Air Force", "US Air Force Space Systems Division", "NASA Lewis Research Center and the US Air Force"
AGENCIES = {
    "RVSN": "Soviet Strategic Rocket Forces", "UNKS": "Soviet military space command (UNKS)", "UNKS RF": "Russian military space command (UNKS)",
    "MVS": "Soviet armed forces ministry", "VKS RVSN": "Russian Military Space Forces", "KVR": "Russian Space Forces", "VVKO": "Russian Aerospace Defence Forces",
    "VVKO/GKLS": "Russian Aerospace Defence Forces and GK Launch Services", "GKLS/FKA": "GK Launch Services and Roscosmos", "RKA": "Russian Aviation and Space Agency",
    "Roskosmos": "Roscosmos, the Russian space agency", "Khrunichev": "Khrunichev State Research and Production Center",
    "KTRAS/RVSNR": "Kosmotras and the Russian Strategic Rocket Forces", "ILS-K": "International Launch Services", "ILS-LMA": "International Launch Services",
    "SeaLaunch": "Sea Launch", "Energia Ltd US": "Energia Logistics", "Space Intl. Ser.": "Space International Services", "SIS/ELUS": "Space International Services",
    "USAF SSD": _SSD, "AFSSD/STGL": _SSD, "AFSSD/STG": _SSD, "SAMSO": "US Air Force Space and Missile Systems Organization", "AFSC": "US Air Force Systems Command",
    "SAC 4300SS": "US Air Force Strategic Air Command", "SAC 394ITMS": "US Air Force Strategic Air Command", "ADCOM 10ADS": "US Air Force Aerospace Defense Command",
    "3SLS/AFSMC": _USAF, "4SLS/AFSMC": _USAF, "2SLS/AFSMC": "Boeing and the US Air Force", "SMC/RSLP": "US Air Force Space and Missile Systems Center",
    "OSCC/RSLP": "Orbital Sciences Corporation and the US Air Force", "LERC/AFSSD": _LEWIS, "LERC/SAMSO": _LEWIS, "LERC/AFSMC": _LEWIS,
    "AFSSD/MSC": "US Air Force and NASA Manned Spacecraft Center", "MSC/AFSSD": "NASA Manned Spacecraft Center and the US Air Force",
    "MSFC/AFSSD": "NASA Marshall Space Flight Center and the US Air Force", "JSC/MSFC": "NASA Johnson and Marshall Space Flight Centers",
    "AFORS/SAND": "US Operationally Responsive Space Office", "NRL": "US Naval Research Laboratory", "NOTS": "US Naval Ordnance Test Station",
    "ABMA": "US Army Ballistic Missile Agency", "MICOM/WRE": "US Army Missile Command and the Weapons Research Establishment",
    "ULA": "United Launch Alliance", "ULA Decatur": "United Launch Alliance", "Boeing": "Boeing Launch Services", "MDSSC": "McDonnell Douglas",
    "LMA": "Lockheed Martin", "MMCLS": "Martin Marietta", "MMA": "Martin Marietta", "GDCLS": "General Dynamics", "NG": "Northrop Grumman",
    "NGIS SSG": "Northrop Grumman", "OATK FSG": "Orbital ATK", "Orbital Sciences": "Orbital Sciences Corporation", "OSC Chandler": "Orbital Sciences Corporation",
    "EER": "EER Systems", "CALT": "China Academy of Launch Vehicle Technology", "SAST": "Shanghai Academy of Spaceflight Technology",
    "SAST/ZHSH": "Shanghai Academy of Spaceflight Technology", "CGWIC/SAST": "China Great Wall Industry Corporation",
    "CGWIC/CALT": "China Great Wall Industry Corporation", "ZHSH/SAST": "CASC Commercial Rocket Company", "ZHSH/CALT": "CASC Commercial Rocket Company",
    "Changzheng H.": "China Long March Rocket Company", "CASIC 4th Acad": "CASIC Fourth Academy", "PLA 2nd Art.": "Second Artillery Corps, China",
    "Dongfang Kongjian": "Orienspace", "Lingyi Kongjian": "OneSpace", "iSpace": "iSpace (China)", "MHI": "Mitsubishi Heavy Industries",
    "NASDA": "NASDA, then Japan’s space development agency", "ISAS": "ISAS, Japan’s space science institute", "JAXA": "JAXA, the Japanese space agency",
    "ISRO": "ISRO, the Indian space agency", "ISRO/NSIL": "ISRO and NewSpace India", "New Space India": "NewSpace India", "CNES": "CNES, the French space agency",
    "ESA/AE": "ESA and Arianespace", "CECLES/ELDO": "European Launcher Development Organisation", "CRA": "Aerospace Research Center, University of Rome",
    "ISA": "Israel Space Agency", "IRSA": "Iranian Space Agency", "IRGC": "Iran’s Revolutionary Guard", "BSA": "Brazilian Space Agency",
    "NADA": "North Korea’s National Aerospace Development Administration", "Rocket Lab": "Rocket Lab", "SpaceX": "SpaceX", "Arianespace": "Arianespace"}
# Before 1963 a launch was named by a Greek letter, "1958 BET 2"; the 25th letter on is a pair, "1962 A ALP"
_OLD = re.compile(r"(?P<launch>\d{4} (?:[A-Z] )?[A-Z]{2,3}) \d+")
_NEW = re.compile(r"(?P<launch>\d{4}-[A-Z]?\d+)[A-Z]*")

LIST_FIELDS = ("tag", "date", "name", "other_name", "site", "launched_by", "rocket", "version", "outcome", "satellites", "satellites_up",
               "objects", "purpose", "fleet", "beyond_earth", "wrong_orbit", "payloads", "tilt_deg", "highest_km", "going")
LISTED = ("site", "launched_by", "rocket", "version", "purpose", "fleet")      # written as positions in the file's own lists


def slug(tag):
    """A launch's number as its address has it: "1958 BET" is 1958-bet."""
    return tag.lower().replace(" ", "-")


def launch_of(cospar_id):
    """The launch an international number names, or None."""
    m = _OLD.fullmatch(cospar_id or "") or _NEW.fullmatch(cospar_id or "")
    return m["launch"] if m else None


def site_of(r):
    """(name, place) of a launch's site."""
    name, lat = r["launch_site_name"] or "Site not recorded", r["launch_site_latitude"]
    if name == "Tonghae" and lat is not None and lat < 40:   # GCAT gives North Korea's two sites one name; this is the western one
        return "Sohae", "North Korea"
    return SITES.get(name) or (name, (r["launch_site_country"] or "").replace("Russian Federation", "Russia"))


def agency_of(r):
    """Who launched it, in full."""
    name = r["launch_agency_name"] or ""
    sure = name.rstrip("?")
    full = AGENCIES.get(sure) or r.get("launch_agency_full_name") or sure
    full = re.sub(r"\s*\([^)]*\)$|,? (Inc|Ltd|LLC|GmbH|Co)\.?$", "", full) if sure not in AGENCIES else full
    return (full + (", not certain" if name.endswith("?") else "")) if full else None


def rocket_of(r):
    """The kind of rocket: GCAT's generic name, as most people write it."""
    name = re.sub(r"^CZ-", "Long March ", plain(r["launch_vehicle_generic_name"] or r["launch_vehicle_type"]))
    return name.replace("/", " and ").replace("STS", "Space Shuttle")


def names_of(r, payloads):
    """[the launch's name, what else it is listed as]: its flight's, its mission's, else its first payload's."""
    out = []
    for n in (r["launch_flight_name"], r["launch_mission_name"]):
        n = plain(re.sub(r"\?+$", "", n or "")).strip()
        if n and not re.match(r"^(-|Unknown)", n) and n not in out:
            out.append(n)
    return out or [plain(n) for n in payloads[:1] if n]


def going(outcome, beyond, apogee):
    return FELL if outcome >= FAILED else BEYOND if beyond else UNKNOWN if apogee is None else HIGH if apogee >= HIGH_KM else LOW


def _dump(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


class _Table:
    """The list file: its rows as text, with the repeated words held once in lists."""

    def __init__(self):
        self.lists, self.at, self.rows = {k: [] for k in LISTED}, {k: {} for k in LISTED}, []

    def place(self, field, key, value=None):
        """The position of a word in its list; `value`: what the list holds, where it is more than the word."""
        if key is None:
            return None
        if key not in self.at[field]:
            self.at[field][key] = len(self.lists[field])
            self.lists[field].append(key if value is None else value)
        return self.at[field][key]

    def body(self, generated_at, flights):
        head = {"dataset": "launch_list", "derived_from": ["launches_past", "satellite_lifecycle"], "generated_at": generated_at,
                "count": len(self.rows), "flights": flights, "lists": self.lists, "fields": list(LIST_FIELDS)}
        return (_dump(head)[:-1] + ',"records":[' + ",".join(self.rows) + "]}").encode("utf-8")


def _files(body, quality):
    return {"br": brotli.compress(body, quality=quality), "gzip": gzip.compress(body, 6, mtime=0)}, hashlib.sha256(body).hexdigest()[:16]


class History:
    """See the module's note."""

    def __init__(self, generated_at):
        self.generated_at = generated_at
        self.flights = 0             # launches counted: not those lost or stopped before lift-off
        self.first_year = self.newest = None
        self.has_objects = self.has_paths = False
        self.firsts, self.blocks = [], []     # each launch's page data in order of its address, BLOCK to a block
        self._slugs = b""            # every address, a line each
        self.files, self.versions = {}, {}

    def get(self, ident):
        """What the page of a launch says, by the last part of its address; None when there is no such launch."""
        i = bisect_right(self.firsts, ident) - 1
        return next((r for r in json.loads(zlib.decompress(self.blocks[i])) if r["slug"] == ident), None) if i >= 0 else None

    def slugs(self):
        return zlib.decompress(self._slugs).decode("ascii").split("\n") if self._slugs else []

    def size(self):
        return sum(len(b) for b in self.blocks) + len(self._slugs)


def _objects(lifecycle_gzip, launches, elsewhere, also=None):
    """{launch tag: ([an object's page fields, as text], debris catalogued, debris still up, purposes, [satellites' names], satellites up)}."""
    from app.core.data_api import iter_records
    out = defaultdict(lambda: [[], 0, 0, Counter(), [], 0])
    for x in iter_records(lifecycle_gzip):
        if also is not None:
            also(x)
        tag = elsewhere.get(x["jcat"]) or launch_of(x["cospar_id"])
        if tag not in launches:
            continue
        kind, end, mine = KINDS.get(x["sat_type_class"], PART), ENDS.get(x["orbit_end_kind"], AWAY), out[tag]
        if kind == DEBRIS:
            mine[1] += 1
            mine[2] += end == UP
            continue
        name = plain(x["gcat_name"])
        if kind == SATELLITE:
            mine[3][x["purpose_group"]] += x["purpose_group"] is not None
            mine[4].append(name)
            mine[5] += end == UP
        mine[0].append((kind, x["satcat_id"] or 1 << 31, _dump({
            "name": name, "satcat_id": x["satcat_id"], "kind": kind, "end": end, "ended": (x["descent_date"] or "")[:10] or None,
            "ended_precision": x["descent_date_precision"], "owner": x["operator_name"], "works": int(end == UP and x["operational_status"] == "Active"),
            "purpose": x["purpose_group"], "mass_kg": x["mass_kg"] or None, "mass_estimated": x["flag_mass_estimated"] or 0})))
    return out


def load(past_gzip, lifecycle_gzip, generated_at, quality=5, also=None):
    """History, or None without launches_past. Both are the datasets' gzip bytes; satellite_lifecycle may be None. also is
    called with each of its records, so that another reader (app/core/fleet_past.py) needs no pass of its own."""
    if past_gzip is None:
        return None
    from app.core.data_api import iter_records
    rows, elsewhere = [], {}
    for r in iter_records(past_gzip):
        elsewhere.update((j, r["launch_tag"]) for j in r.get("objects_catalogued_elsewhere") or ())
        rows.append((r["launch_datetime"], r["launch_tag"], zlib.compress(_dump(r).encode("utf-8"), 1)))   # held packed until its turn
    if not rows:
        return None
    rows.sort(key=lambda x: x[:2])
    out = History(generated_at)
    found = _objects(lifecycle_gzip, {t for _, t, _ in rows}, elsewhere, also) if lifecycle_gzip is not None else {}
    out.has_objects = bool(found)
    table, names, packed, counted, chain, last = _Table(), {}, [], Counter(), {}, None
    for i, (_, tag, raw) in enumerate(rows):
        r = json.loads(zlib.decompress(raw))
        rows[i] = None
        objects, debris, debris_up, purposes, satellites, up = found.pop(tag, None) or ([], 0, 0, Counter(), [], 0)
        lost, outcome = r["payloads"] or [], OUTCOMES.get(r["launch_outcome"], REACHED)
        flew = outcome < LOST_ON_PAD
        carried = satellites or [plain(p["payload_name"]) for p in lost if p.get("payload_name")]
        name, *other = names_of(r, carried) or [None]
        (site, where), rocket, version = site_of(r), rocket_of(r), plain(r["launch_vehicle_type"])
        code, beyond = r.get("launch_agency_state_code"), int(r["launch_category"] == "D")
        by = COUNTRY.get(code) or r.get("launch_agency_state_name")
        tilt, apogee, count = r.get("launch_orbit_inclination_deg"), r.get("launch_orbit_apogee_km"), r["payload_count"] or 0
        out.has_paths = out.has_paths or tilt is not None
        if apogee is None and outcome < FAILED:
            apogee = r["insertion_apogee_km"]
        exact = not (r["launch_datetime_precision"] or "day").startswith("day")
        fleet = r["payload_constellation_name"]
        fleet = fleet if fleet and re.search("[a-z]", fleet) and fleet != "Unknown" else None      # GCAT's codes mean nothing to a visitor
        wrong = int(outcome == FAILED and (r["launch_success_fraction"] or 0) > 0)
        total = len(satellites) or count
        purpose = min(purposes, key=lambda k: (-purposes[k], k)) if purposes else None
        shape = [rocket, r["launch_vehicle_generic_name"] or r["launch_vehicle_type"], r["launch_vehicle_length_m"], r["launch_vehicle_diameter_m"],
                 r["launch_vehicle_min_stage"], r["launch_vehicle_max_stage"]]
        k = table.place("rocket", rocket, shape)
        table.lists["rocket"][k] = shape                          # drawn as the newest flight's
        values = {"tag": tag, "date": r["launch_datetime"][:16 if exact else 10], "name": name, "other_name": other[0] if other else None,
                  "site": table.place("site", site, [site, where, r["launch_site_latitude"], r["launch_site_longitude"]]),
                  "launched_by": table.place("launched_by", by), "rocket": k, "version": table.place("version", version), "outcome": outcome,
                  "satellites": total, "satellites_up": up, "objects": len(objects) + debris, "purpose": table.place("purpose", purpose),
                  "fleet": table.place("fleet", fleet), "beyond_earth": beyond, "wrong_orbit": wrong,
                  "payloads": count if satellites and count > len(satellites) else 0,
                  "tilt_deg": None if tilt is None else round(tilt, 1), "highest_km": None if apogee is None else round(min(apogee, 999999)),
                  "going": going(outcome, beyond, apogee)}
        table.rows.append(_dump([values[f] for f in LIST_FIELDS]))
        more = [n for n in carried if n and n not in (name, *other)]
        if more:
            names[tag] = "|".join(more)
        said = cause(r["launch_failure_meaning"], r["launch_failure_stage"], r["launch_failure_burn"])
        page = {**{f: values[f] for f in ("tag", "date", "name", "other_name", "outcome", "satellites", "satellites_up", "beyond_earth", "wrong_orbit",
                                          "payloads", "tilt_deg", "highest_km", "going")},
                "slug": slug(tag), "fleet": fleet, "purpose": purpose, "launched_by": by, "agency": agency_of(r), "rocket": rocket, "version": version,
                "shape": shape[1:], "site": [site, where, r["launch_site_latitude"], r["launch_site_longitude"]], "pad": r.get("launch_pad"),
                "reached_km": r["insertion_apogee_km"], "reached_estimated": int("?" in (r["insertion_apogee_flag"] or "")),
                "cause": said, "cause_uncertain": int(bool(r["flag_failure_cause_uncertain"])), "note": r["launch_notes"], "debris": [debris, debris_up]}
        if not objects and lost:
            objects = [(SATELLITE, i, _dump({
                "name": plain(p["payload_name"]) or None, "satcat_id": None, "kind": SATELLITE, "end": NEVER if not p["flag_reached_orbit"] else UP if p["flag_in_orbit"] else DOWN,
                "ended": (p["descent_date"] or "")[:10] or None, "ended_precision": None, "owner": p["owner_name"], "works": 0, "purpose": None, "mass_kg": None,
                "mass_estimated": 0})) for i, p in enumerate(lost)]
        page["objects"] = "@"
        text = _dump(page).replace('"@"', "[" + ",".join(o for *_, o in sorted(objects)) + "]")
        item = {"slug": page["slug"], "text": text, "flight": None, "before": None, "after": None, "again": None}
        short = [page["slug"], name, values["date"][:10], outcome]
        if flew:
            counted[rocket] += 1
            item["flight"] = counted[rocket]
            if last:
                item["before"], last["after"] = last["short"], short
            if rocket in chain:
                chain[rocket]["again"] = short
            item["short"], chain[rocket], last = short, item, item
        packed.append(item)
    out.flights, out.first_year, out.newest = sum(counted.values()), int(packed[0]["slug"][:4]), last["short"][2] if last else None
    rocket_total = {r: n for r, n in counted.items()}
    packed.sort(key=lambda x: x["slug"])
    for start in range(0, len(packed), BLOCK):
        part = packed[start:start + BLOCK]
        out.firsts.append(part[0]["slug"])
        texts = []
        for x in part:
            more = _dump({k: x[k] for k in ("flight", "before", "after", "again")})
            texts.append(x["text"][:-1] + "," + more[1:])
        out.blocks.append(zlib.compress(("[" + ",".join(texts) + "]").encode("utf-8"), 6))
    out.rocket_flights = rocket_total
    out._slugs = zlib.compress("\n".join(x["slug"] for x in packed).encode("ascii"), 9)
    out.count = len(packed)
    packed = None
    out.files["launch_list"], out.versions["launch_list"] = _files(table.body(generated_at, out.flights), quality)
    head = {"dataset": "launch_names", "derived_from": ["launches_past", "satellite_lifecycle"], "generated_at": generated_at, "count": len(names)}
    out.files["launch_names"], out.versions["launch_names"] = _files(_dump({**head, "names": names}).encode("utf-8"), quality)
    return out

"""The fleet_profiles dataset: what a fleet page draws beyond the yearly and daily counts, one record per fleet.

  python pipeline/scripts/export_fleet_profiles.py --data DIR --out DIR [--as-of ISO] [--element-sets FILE]
         [--gcat-records FILE] [--fleets NAME ...] [--workers N] [--budget-s SECONDS]

Reads only files that are already on disk; it makes no network call and never touches the warehouse:
  --data               the published datasets of one run (objects, object_detail, fleet_daily, satellite_lifecycle,
                       close_passes, launches_upcoming, reentry_predictions; .json, .json.gz or .json.br)
  --element-sets       every payload's orbit on past dates (.npz, see ElementSets): heights and coverage then, and, for
                       the date about a month ago, height changes. Optional. 2026 sets up to mid-November come from
                       SatChecker's copies of Space-Track's own (D-096: analyst views only) and bring its credit.
  --gcat-records       up to three tables of GCAT records the published datasets don't carry: `launches` (rocket and
                       site of launches with nothing left in orbit, and which ones failed), `failures` (the satellites
                       lost with each launch that never reached orbit) and `buses` (each satellite's model). Optional:
                       without `failures` none is listed and has_gcat_records is false.
  fleet_facts          each fleet's service, its launch names and its finished design, all with sources.

Which fleets: every constellation and satellite system with a working satellite (CelesTrak's groups, as on /fleets),
and the operators the facts file describes, by today's operator group, exactly as their pages count them.
Left out, never wrong: an optional input that is missing leaves its fields null or empty.

Satellites are linked to GCAT's history by catalogue number and, where GCAT's row has none yet, by international
designator (cospar_id): new launches wait weeks for a number in GCAT, and by number alone Chang Guang loses 33 of 72.

In the pipeline scripts/fleet_profiles_stage.py makes the two optional files and runs this (D-134). Deterministic: the
same files and --as-of give the same bytes. Past --budget-s the workers are stopped and nothing is written.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import multiprocessing
import re
import sys
import time
from bisect import bisect_right
from collections import Counter, OrderedDict, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

import numpy as np
from sgp4.api import WGS72, Satrec, SatrecArray, jday

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "app" / "contracts" / "fleet_profiles.schema.json"
NAME, SCHEMA = "fleet_profiles", 1
INDEX_OPERATORS = 50         # as many as /fleets' Operators tab lists (app/core/fleet_pages.py)
ONE_FLEET_SHARE = .85        # an operator with this much of its working satellites in one fleet has that fleet's page
MIN_ORBITS = 5               # working satellites with a public orbit, for an operator's record
HOSTED = "Search & Rescue (SARSAT)"   # equipment aboard other fleets' satellites, never an operator's own fleet
ATTRIBUTION = ["Orbital data: USSPACECOM via Space-Track.org",
               "Launch, owner and mission details: GCAT (J. McDowell, planet4589.org), CC BY 4.0",
               "Constellation groups: CelesTrak (Dr T.S. Kelso)",
               "Upcoming launches: Launch Library 2 (The Space Devs)"]
SATCHECKER = "2026 element sets: USSPACECOM via Space-Track.org, retrieved through the IAU CPS SatHub SatChecker"
CAUTION = "Public element sets must not be used for conjunction (collision) assessment."

RAD = math.pi / 180
MU, RE_KM = 398600.4418, 6378.137          # km3/s2, equatorial radius
GROUND_KM = 6371.0                          # the sphere the ground sits on
SGP4_EPOCH = datetime(1949, 12, 31)
ELEVATION_DEG = {"internet": 25, "messages": 25}   # high enough to connect; everything else 10
DEFAULT_ELEVATION_DEG = 10
CITIES = (("London", 51.5, -0.12, "Europe/London"), ("New York", 40.7, -74.0, "America/New_York"),
          ("Los Angeles", 34.05, -118.2, "America/Los_Angeles"), ("São Paulo", -23.5, -46.6, "America/Sao_Paulo"),
          ("Lagos", 6.5, 3.4, "Africa/Lagos"), ("Nairobi", -1.3, 36.8, "Africa/Nairobi"),
          ("Dubai", 25.2, 55.3, "Asia/Dubai"), ("Delhi", 28.6, 77.2, "Asia/Kolkata"),
          ("Singapore", 1.35, 103.8, "Asia/Singapore"), ("Tokyo", 35.7, 139.7, "Asia/Tokyo"),
          ("Sydney", -33.9, 151.2, "Australia/Sydney"), ("Tromsø", 69.6, 18.9, "Europe/Oslo"))
LATITUDES = list(range(-90, 91, 10))        # today's coverage by latitude
HISTORY_LATITUDES = list(range(-90, 91, 6))
LOW_ORBIT_KM, HIGH_ORBIT_KM = 2000, 30000
FULL_LAUNCH = 5                             # a network's first full launch: this many satellites or more
MOVED_KM = 20


# ------------------------------------------------------------------------------------------------------ files
def load_file(path: Path):
    raw = path.read_bytes()
    if path.suffix == ".gz":
        raw = gzip.decompress(raw)
    elif path.suffix == ".br":
        import brotli
        raw = brotli.decompress(raw)
    return json.loads(raw)


def load(folder: Path, name: str):
    """One published dataset's document, or None when the folder has no such file."""
    for suffix in (".json", ".json.gz", ".json.br"):
        path = folder / f"{name}{suffix}"
        if path.exists():
            return load_file(path)
    return None


# ------------------------------------------------------------------------------------------------------ orbits
def height_km(mean_motion: float) -> float:
    """Height of a circular orbit with this mean motion (revolutions a day) above the equator."""
    return (MU / (mean_motion * 2 * math.pi / 86400) ** 2) ** (1 / 3) - RE_KM


def satrec(r) -> Satrec:
    s, e = Satrec(), datetime.fromisoformat(r["epoch"].replace("Z", ""))
    s.sgp4init(WGS72, "i", 1, (e - SGP4_EPOCH).total_seconds() / 86400, r["bstar"], 0, 0, r["eccentricity"],
               r["arg_of_pericenter"] * RAD, r["inclination"] * RAD, r["mean_anomaly"] * RAD,
               r["mean_motion"] * 2 * math.pi / 1440, r["ra_of_asc_node"] * RAD)
    return s


class ElementSets:
    """Every payload's orbit on past dates, from one .npz file: `days` (YYYY-MM-DD, in order), `from_satchecker` (one per
    day), `month_ago` (one of the days, or ""), and one entry per set, in order of day and number: `day_index`,
    `satcat_id`, `epoch` (days since SGP4's 31 Dec 1949) and the elements in Space-Track's units (FIELDS)."""
    FIELDS = ("mean_motion", "eccentricity", "inclination", "ra_of_asc_node", "arg_of_pericenter", "mean_anomaly", "bstar")

    def __init__(self, path=None):
        self.days, self.month_ago, self.satchecker_days = [], None, set()
        if path is None:
            return
        with np.load(path, allow_pickle=False) as z:
            self.days = [str(d) for d in z["days"]]
            self.month_ago = str(z["month_ago"]) or None
            self.satchecker_days = {d for d, yes in zip(self.days, z["from_satchecker"]) if yes}
            self.number, self.epoch = z["satcat_id"], z["epoch"]
            self.of = {f: z[f] for f in self.FIELDS}
            self.edges = np.searchsorted(z["day_index"], np.arange(len(self.days) + 1))

    def find(self, day, ids):
        """{satcat_id: row} of these satellites on a day; one without a set that day is left out."""
        if day not in self.days or not len(ids):
            return {}
        k, want = self.days.index(day), np.array(sorted(ids))
        numbers = self.number[self.edges[k]:self.edges[k + 1]]
        if not len(numbers):
            return {}
        at = np.minimum(np.searchsorted(numbers, want), len(numbers) - 1)
        return {int(i): int(self.edges[k] + j) for i, j in zip(want, at) if numbers[j] == i}

    def height_km(self, row):
        return height_km(float(self.of["mean_motion"][row]))

    def satrec(self, row):
        n, e, i, node, w, m, bstar = (float(self.of[f][row]) for f in self.FIELDS)
        s = Satrec()
        s.sgp4init(WGS72, "i", 1, float(self.epoch[row]), bstar, 0, 0, e, w * RAD, i * RAD, m * RAD, n * 2 * math.pi / 1440, node * RAD)
        return s


def even_layout(layers, at: datetime):
    """A design laid out evenly: each layer's planes round the equator, each plane's satellites round the orbit."""
    out = []
    for layer in layers:
        p, q = layer["planes"], layer["satellites_per_plane"]
        n = math.sqrt(MU / (RE_KM + layer["height_km"]) ** 3) * 60
        for i in range(p):
            for j in range(q):
                s = Satrec()
                s.sgp4init(WGS72, "i", 1, (at - SGP4_EPOCH).total_seconds() / 86400, 0, 0, 0, 1e-4, 0,
                           layer["inclination_deg"] * RAD, ((j / q + i / p / q) % 1) * 2 * math.pi, n, i / p * 2 * math.pi)
                out.append(s)
    return out


def sidereal(jd):
    return ((280.46061837 + 360.98564736629 * (jd - 2451545)) % 360) * RAD


def positions(sats, start: datetime, minutes):
    """(Earth-fixed, inertial) positions in km, [satellite, minute, xyz]; NaN where SGP4 fails."""
    jd, fr = jday(*start.timetuple()[:6])
    f = fr + np.asarray(minutes, float) / 1440
    err, xyz, _ = SatrecArray(sats).sgp4(np.full(len(f), jd), f)
    xyz = np.where(err[..., None] == 0, xyz, np.nan)
    g = sidereal(jd + f)
    c, s = np.cos(g), np.sin(g)
    fixed = np.stack([xyz[..., 0] * c + xyz[..., 1] * s, -xyz[..., 0] * s + xyz[..., 1] * c, xyz[..., 2]], -1)
    return fixed, xyz


def ground(lat, lon):
    return np.array([math.cos(lat * RAD) * math.cos(lon * RAD), math.cos(lat * RAD) * math.sin(lon * RAD),
                     math.sin(lat * RAD)]) * GROUND_KM


def above(fixed, place, sine):
    v = fixed - place
    return (v @ (place / GROUND_KM)) / np.linalg.norm(v, axis=-1) > sine


def sun_direction(jd):
    """The Astronomical Almanac's low-precision Sun, inertial."""
    n = jd - 2451545
    g = (357.528 + .9856003 * n) * RAD
    lon = (280.46 + .9856474 * n + 1.915 * math.sin(g) + .02 * math.sin(2 * g)) * RAD
    e = 23.439 * RAD
    return np.array([math.cos(lon), math.cos(e) * math.sin(lon), math.sin(e) * math.sin(lon)])


# ------------------------------------------------------------------------------------------------------ coverage
def coverage(sats, elevation, start, latitudes=True):
    """Over 24 hours: per city the share of the day with one in view, the longest wait and the mean number in view;
    and the mean number by latitude (eight longitudes, every half hour)."""
    step = 3 if len(sats) > 1500 else 1
    minutes, sine = np.arange(0, 1440, step), math.sin(elevation * RAD)
    seen = {c[0]: [] for c in CITIES}
    by_lat, blocks = np.zeros(len(LATITUDES)), 0
    for i in range(0, len(minutes), 60):
        fixed, _ = positions(sats, start, minutes[i:i + 60])
        for name, lat, lon, _tz in CITIES:
            seen[name].append(np.nansum(above(fixed, ground(lat, lon), sine), 0))
        if latitudes:
            some = fixed[:, ::30]
            for q, lat in enumerate(LATITUDES):
                for lon in range(0, 360, 45):
                    by_lat[q] += above(some, ground(lat, lon), sine).sum() / some.shape[1] / 8
        blocks += 1
    cities = []
    for name, *_ in CITIES:
        count = np.concatenate(seen[name])
        gap = run = 0
        for up in np.concatenate([count, count]) > 0:   # twice round, so a wait over midnight counts whole
            run = 0 if up else run + step
            gap = max(gap, run)
        cities.append({"city": name, "in_view_percent_of_day": round(float((count > 0).mean()) * 100, 1),
                       "longest_gap_minutes": int(min(gap, 1440)), "mean_in_view": round(float(count.mean()), 1)})
    return cities, [round(float(v / blocks), 2) for v in by_lat] if latitudes else None


def coverage_by_latitude(sats, elevation, start):
    """The share of the day with one in view and the mean number, every 6 degrees of latitude."""
    n = len(sats)
    step = 6 if n > 2500 else 3 if n > 250 else 1.5
    minutes, sine = np.arange(0, 1440, step), math.sin(elevation * RAD)
    share, mean = np.zeros(len(HISTORY_LATITUDES)), np.zeros(len(HISTORY_LATITUDES))
    lons = [0, 90, 180, 270] if n <= 250 else [0, 180]
    chunk = max(8, min(200, int(6e5 / n)))
    for i in range(0, len(minutes), chunk):
        fixed = positions(sats, start, minutes[i:i + chunk])[0].astype(np.float32)
        for q, lat in enumerate(HISTORY_LATITUDES):
            for lon in lons:
                count = np.nansum(above(fixed, ground(lat, lon).astype(np.float32), sine), 0)
                share[q] += (count > 0).sum()
                mean[q] += count.sum()
    k = len(minutes) * len(lons)
    return {"in_view_percent_of_day": [round(float(v) * 100 / k, 1) for v in share],
            "mean_in_view": [round(float(v) / k, 2) for v in mean]}


def position_spread(sats, start):
    """Position dilution of precision (PDOP), the middle of 24 hours, on a 10 by 15 degree grid from 80 N, 180 W;
    null where fewer than four are usually in view. Smaller is a sharper fix."""
    fixed, _ = positions(sats, start, np.arange(0, 1440, 30))
    out = []
    for lat in range(80, -81, -10):
        row = []
        for lon in range(-180, 180, 15):
            p = ground(lat, lon)
            v = fixed - p
            u = v / np.linalg.norm(v, axis=-1)[..., None]
            up, got = (u @ (p / GROUND_KM)) > math.sin(10 * RAD), []
            for t in range(fixed.shape[1]):
                rows = u[up[:, t], t]
                if len(rows) < 4:
                    got.append(99.0)
                    continue
                h = np.c_[rows, np.ones(len(rows))]
                try:
                    q = np.linalg.inv(h.T @ h)
                    got.append(min(99.0, math.sqrt(abs(q[0, 0] + q[1, 1] + q[2, 2]))))
                except np.linalg.LinAlgError:
                    got.append(99.0)
            mid = round(float(np.median(got)), 1)
            row.append(None if mid > 20 else mid)
        out.append(row)
    return out


# ------------------------------------------------------------------------------------------------------ the night sky
def offsets(at: datetime):
    return {name: ZoneInfo(tz).utcoffset(at).total_seconds() / 3600 for name, _, _, tz in CITIES}


def magnitude(standard, range_km):
    return None if standard is None else round(float(standard) + 5 * math.log10(range_km / 1000), 1)


def sunlit_passes(r, start, days=7, step=.5, most=8):
    """One satellite's passes over each city in a dark sky while it is in sunlight, reaching 25 degrees, in local time."""
    minutes = np.arange(0, 1440 * days, step)
    fixed, xyz = positions([satrec(r)], start, minutes)
    fixed, xyz = fixed[0], xyz[0]
    jd0 = sum(jday(*start.timetuple()[:6]))
    sun = np.array([sun_direction(jd0 + m / 1440) for m in minutes[::20]]).repeat(20, 0)[:len(minutes)]
    along = (xyz * sun).sum(-1)
    lit = (along > 0) | (np.linalg.norm(xyz - along[:, None] * sun, axis=-1) > RE_KM)
    g = sidereal(jd0 + minutes / 1440)
    c, s, shift, out = np.cos(g), np.sin(g), offsets(start), {}
    for name, lat, lon, _tz in CITIES:
        p = ground(lat, lon)
        up, v = p / GROUND_KM, fixed - p
        dist = np.linalg.norm(v, axis=-1)
        elevation = np.degrees(np.arcsin((v @ up) / dist))
        solar = np.degrees(np.arcsin((sun[:, 0] * c + sun[:, 1] * s) * up[0] + (-sun[:, 0] * s + sun[:, 1] * c) * up[1]
                                     + sun[:, 2] * up[2]))
        east = np.array([-math.sin(lon * RAD), math.cos(lon * RAD), 0])
        north = np.cross(up, east)
        when, got = np.where(lit & (solar < -6) & (elevation > 10))[0], []
        for z in (np.split(when, np.where(np.diff(when) > 4)[0] + 1) if len(when) else []):
            k = z[np.argmax(elevation[z])]
            if elevation[k] < 25:
                continue
            face = [int(round(math.degrees(math.atan2(v[i] @ east, v[i] @ north))) % 360) for i in (z[0], z[-1])]
            local = start + timedelta(minutes=float(minutes[z[0]]) + shift[name] * 60)
            got.append({"start_local": local.strftime("%Y-%m-%dT%H:%M"), "minutes": round(float((z[-1] - z[0]) * step), 1),
                        "highest_deg": int(round(float(elevation[k]))), "from_azimuth_deg": face[0], "to_azimuth_deg": face[1],
                        "magnitude": magnitude(r.get("estimated_standard_magnitude"), dist[k])})
        out[name] = got[:most]
    return out


def night_sky(active, start):
    """How many are in sunlight at least 30 degrees up, and bright enough to see (magnitude 6), each half hour of local
    time while the sky is dark (null while it isn't): tonight, and in late June with today's fleet."""
    standard = np.array([float(r["estimated_standard_magnitude"]) if r["estimated_standard_magnitude"] is not None else 99.
                         for r in active])
    minutes = np.arange(0, 1440, 30.)
    jd_now = sum(jday(*start.timetuple()[:6]))
    _, xyz_all = positions([satrec(r) for r in active], start, minutes)
    out = {name: {} for name, *_ in CITIES}
    for season, day in (("tonight", start), ("late_june", datetime(start.year, 6, 21))):
        jd0, shift = sum(jday(*day.timetuple()[:6])), offsets(day)
        for q, m in enumerate(minutes):
            # the Earth as it is turned in the propagation; the Sun of the wanted season at the same solar time
            g, gs, sv = sidereal(jd_now + m / 1440), sidereal(jd0 + m / 1440), sun_direction(jd0 + m / 1440)
            c, s, cs, ss = math.cos(g), math.sin(g), math.cos(gs), math.sin(gs)
            sun = np.array([sv[0] * cs + sv[1] * ss, -sv[0] * ss + sv[1] * cs, sv[2]])
            x = xyz_all[:, q]
            fixed = np.stack([x[:, 0] * c + x[:, 1] * s, -x[:, 0] * s + x[:, 1] * c, x[:, 2]], -1)
            along = fixed @ sun
            lit = (along > 0) | (np.linalg.norm(fixed - along[:, None] * sun, axis=-1) > RE_KM)
            for name, lat, lon, _tz in CITIES:
                p, rows = ground(lat, lon), out[name].setdefault(season, [])
                hour = round((m / 60 + shift[name]) % 24, 1)
                if math.degrees(math.asin(sun @ (p / GROUND_KM))) >= -6:
                    rows.append({"local_hour": hour, "sunlit": None, "bright": None})
                    continue
                v = fixed - p
                dist = np.linalg.norm(v, axis=-1)
                up = (v @ (p / GROUND_KM)) / dist > math.sin(30 * RAD)
                rows.append({"local_hour": hour, "sunlit": int(np.nansum(up & lit)),
                             "bright": int(np.nansum(up & lit & (standard + 5 * np.log10(dist / 1000) < 6)))})
    for seasons in out.values():
        for rows in seasons.values():
            rows.sort(key=lambda r: r["local_hour"])
    return out


# ------------------------------------------------------------------------------------------------------ layers and planes
def layers_of(inclination, heights, low_orbit):
    """The heights where many gather at one tilt: ([{inclination_deg, height_km, satellites}], each one's layer, 0 for
    none). Tilts split where a gap opens; within a tilt the busiest height takes everything within the tolerance."""
    count = len(heights)
    tolerance, gap = (12, 1.2) if low_orbit else (250, 6)
    order, groups = np.argsort(inclination, kind="stable"), []
    run = [order[0]]
    for i in order[1:]:
        if inclination[i] - inclination[run[-1]] > gap:
            groups.append(run)
            run = [i]
        else:
            run.append(i)
    groups.append(run)
    found, on = [], np.zeros(count, int)
    for g in groups:
        if len(g) < max(2, .004 * count) and count > 12:
            continue
        g = np.array(g)
        hh, left = heights[g], np.ones(len(g), bool)
        for _ in range(4):
            if not left.any():
                break
            near = [((abs(hh - z) <= tolerance) & left).sum() for z in hh]
            best = int(np.argmax(near))
            if near[best] < max(1, .06 * len(g)) or (count > 30 and near[best] < max(4, .01 * count)):
                break
            take = (abs(hh - hh[best]) <= tolerance) & left
            found.append({"inclination_deg": round(float(np.median(inclination[g][take])), 1),
                          "height_km": round(float(np.median(hh[take]))), "satellites": int(take.sum())})
            left &= ~take
            on[g[take]] = len(found)
    return found, on


def planes_of(layers, on, node, low_orbit):
    """Orbital planes: layers of one tilt within 60 km taken together, split where the directions they face (right
    ascension of the ascending node) leave a gap. A count is given only when two gap sizes agree on it."""
    out, seen = [], set()
    placed = [i for i, layer in enumerate(layers, 1) if layer["state"] == "in_layer"]
    for q in sorted(placed, key=lambda i: -layers[i - 1]["satellites"]):
        if q in seen:
            continue
        mine = layers[q - 1]
        same = [z for z in placed if abs(layers[z - 1]["inclination_deg"] - mine["inclination_deg"]) < 1.6
                and abs(layers[z - 1]["height_km"] - mine["height_km"]) <= 60]
        seen |= set(same)
        v = np.sort(node[np.isin(on, same)])
        if len(v) < 6:
            continue
        gaps = np.diff(np.r_[v, v[0] + 360])
        small, large = (1.5, 2.5) if low_orbit else (5, 10)
        n1, n2, planes = int((gaps > small).sum()), int((gaps > large).sum()), []
        if n2 > 1 and abs(n1 - n2) <= .1 * n1:
            cut = np.where(gaps > large)[0]
            for z in range(len(cut)):
                a, b = cut[z] + 1, cut[(z + 1) % len(cut)] + 1
                ii = np.arange(a, b if b > a else b + len(v)) % len(v)
                planes.append({"node_deg": round(float(np.degrees(np.angle(np.exp(1j * v[ii] * RAD).mean())) % 360), 1),
                               "satellites": len(ii)})
        out.append({"inclination_deg": mine["inclination_deg"], "height_km": mine["height_km"], "satellites": len(v),
                    "planes": planes or None})
    return out


# ------------------------------------------------------------------------------------------------------ one run's data
def day_of(text, length=10):
    return (text or "")[:length]


def is_active(r):
    return r["operational_status"] == "Active"


def back(day, days):
    return (date.fromisoformat(day) - timedelta(days=days)).isoformat()


def designator(text):
    """An international designator as both catalogues write it: "2026-011A"."""
    return re.sub(r"\s", "", text or "") or None


def link(life, payloads):
    """GCAT's lifecycle rows, each with the catalogue number of the payload it is: its own, or, where GCAT gives none
    yet, the number of the payload with the same designator that no other row has. Rows are copied, never changed."""
    taken = {r["satcat_id"] for r in life if r["satcat_id"]}
    free = {designator(r["object_id"]): r["satcat_id"] for r in payloads if r["satcat_id"] not in taken and r["object_id"]}
    return [r if r["satcat_id"] else r | {"satcat_id": free.get(designator(r["cospar_id"]))} for r in life]


class Run:
    """One run's datasets, indexed once for every fleet."""

    def __init__(self, data, as_of=None, element_sets=None, gcat_records=None):
        data = Path(data)
        objects = load(data, "objects")
        self.meta = {k: objects.get(k) for k in ("run_id", "generated_at")}
        self.at = datetime.fromisoformat((as_of or objects["generated_at"]).replace("Z", "")[:19]).replace(second=0)
        self.today, self.year = self.at.date().isoformat(), self.at.year
        facts = load(data, "fleet_facts")
        if facts is None:   # the last published pages are better than ones without plans and names
            raise ValueError("fleet_facts is not in this run's export")
        self.facts = {"fleets": {r["fleet_name"]: r for r in facts["records"]}}
        self.by_id = {r["satcat_id"]: r for r in objects["records"]}
        self.payloads = [r for r in objects["records"] if r["object_type"] == "PAYLOAD"]
        self.total_working = sum(map(is_active, self.payloads))
        records = lambda name: (load(data, name) or {"records": []})["records"]
        self.detail = {r["satcat_id"]: r for r in records("object_detail")}
        self.upcoming = records("launches_upcoming")
        self.forecasts = [r for r in records("reentry_predictions") if r["flag_latest_message"]]
        self.screen = load(data, "close_passes")
        self.daily = defaultdict(list)
        for r in records("fleet_daily"):
            self.daily[(r["fleet_kind"], r["fleet_name"])].append(r)
        self.life = link([r for r in records("satellite_lifecycle") if r["sat_type_class"] == "P" and r["gcat_launch_date"]
                          and r["flag_earth_orbit"] is not None], self.payloads)
        self.launched = {r["satcat_id"]: day_of(r["gcat_launch_date"]) for r in self.life if r["satcat_id"]}
        spans = [(day_of(r["gcat_launch_date"]), self.end_of(r)) for r in self.life]
        first = int(min((a for a, _ in spans), default=str(self.year))[:4])
        self.working_at = {y: sum(a <= f"{y}-12-31" < b for a, b in spans) for y in range(first, self.year)}
        self.working_at[self.year] = self.total_working
        self.past = ElementSets(element_sets)
        self.month_ago_at = datetime.fromisoformat(self.past.month_ago) if self.past.month_ago else None
        extra = json.loads(Path(gcat_records).read_text(encoding="utf-8")) if gcat_records else {}
        self.has_gcat_records = "failures" in extra
        self.launch_tags = {r["launch_tag"]: r for r in extra.get("launches", [])}
        self.buses = {r["satcat_id"]: r["bus"] for r in extra.get("buses", [])}
        self.organisations = {r["org_code"]: r for r in extra.get("organisations", [])}
        self.operators = self._operators()
        self.fleets = self._fleets()
        self.failures = self._failures(extra.get("failures", []))

    def _operators(self):
        """The largest operators, as /fleets' Operators tab lists them, and any the facts file describes. Each has a record
        of its own, but for two kinds: one whose satellites are nearly all in one constellation or system (`main_fleet`:
        that fleet's record says it all, and the operator's page leads there), and one with no public orbits to draw,
        such as the NRO."""
        described = {n for n, f in self.facts["fleets"].items() if f["fleet_kind"] == "operator"}
        latest = {name: max(rows, key=lambda r: r["date"])["working"] for (kind, name), rows in self.daily.items()
                  if kind == "current_operator" and name}
        largest = sorted(latest, key=lambda n: (-latest[n], n))[:INDEX_OPERATORS]
        shares, up = defaultdict(Counter), defaultdict(list)
        for r in self.payloads:
            if is_active(r) and (name := r.get("current_operator_group_name")):
                up[name].append(r)
                shares[name].update({("constellation", r["satellite_constellation_name"]),
                                     *(("system", s) for s in r["satellite_system_names"] or [])} - {("constellation", None), ("system", HOSTED)})
        owner = {r["satcat_id"]: r["owner_code"] for r in self.life if r["satcat_id"]}
        ever = defaultdict(list)
        for r in self.life:
            ever[r["current_operator_group_name"]].append((r["gcat_launch_date"], r["owner_code"] or ""))
        out = []
        for name in sorted(described | set(largest)):
            rows = up[name]
            fleet, most = min(shares[name].items(), key=lambda kv: (-kv[1], kv[0]), default=(None, 0))
            if name in described or not rows or most < ONE_FLEET_SHARE * len(rows):
                fleet, most = None, 0
            # the name GCAT gives the owner of its newest satellite: a group's older codes are often its former names
            codes = ([owner.get(r["satcat_id"]) or "" for r in sorted(rows, key=lambda r: -r["satcat_id"])]
                     or [code for _, code in sorted(ever[name], reverse=True)])
            codes = [c.split("/")[0].rstrip("?") for c in codes]
            org = next((self.organisations[c] for c in codes if c in self.organisations), None)
            out.append({"operator_name": name, "organisation_name": org["name"] if org else None, "country_code": org["country_code"] if org else None,
                        "organisation_class": org.get("org_class") if org else None,
                        "working": latest.get(name, len(rows)), "working_with_public_orbit": len(rows),
                        "main_fleet_kind": fleet[0] if fleet else None, "main_fleet_name": fleet[1] if fleet else None, "main_fleet_working": most,
                        "has_record": name in described or (fleet is None and len(rows) >= MIN_ORBITS)})
        return out

    def _fleets(self):
        """{(fleet_kind, fleet_name): its payloads in the objects dataset}, as /fleets lists them."""
        out = defaultdict(list)
        operators = {o["operator_name"] for o in self.operators if o["has_record"]}
        for r in self.payloads:
            if r["satellite_constellation_name"]:
                out[("constellation", r["satellite_constellation_name"])].append(r)
            for name in r["satellite_system_names"] or []:
                out[("system", name)].append(r)
            if r.get("current_operator_group_name") in operators:
                out[("operator", r["current_operator_group_name"])].append(r)
        return {k: out[k] for k in sorted(out) if any(map(is_active, out[k]))}

    def _failures(self, launches):
        """{fleet: its launches that never reached orbit}. A lost satellite is in no fleet's list, so it goes by what it
        shares with those that are: the first word of its names ("Kuiper-00625", "Navstar 7"), its model (GLONASS's
        Uragan) or, for an operator, its owner's code. Each is a fleet's sign when at least nine in ten payloads that
        bear it, and three or more, are that fleet's own."""
        word = lambda name: (re.match(r"[^\W\d_]+", name or "") or [""])[0].lower()

        def signs(names, bus, owner):
            return {("word", w) for w in map(word, names) if w} | ({("bus", bus)} if bus else set()) | ({("owner", owner)} if owner else set())
        out = defaultdict(list)
        if not launches:
            return out
        of = lambda r: signs([r["gcat_name"]], self.buses.get(r["satcat_id"]), r["owner_code"])
        everyone = Counter(s for r in self.life for s in of(r))
        for (kind, name), rows in self.fleets.items():
            own = Counter(s for r in self.members(kind, name, rows) for s in of(r) if kind == "operator" or s[0] != "owner")
            own = {s for s, n in own.items() if n >= 3 and n >= .9 * everyone[s]}
            for f in launches:
                lost = sum(bool(own & signs(x["names"], x["bus"], x["owner_code"])) for x in f["satellites"])
                if lost:   # GCAT's launch log can list more aboard than its table of lost satellites
                    out[(kind, name)].append(f | {"carried": max(lost, f.get("payloads") or 0) if lost == len(f["satellites"]) else lost})
        return out

    @staticmethod
    def end_of(r):
        """The day a satellite stopped counting as working: GCAT's end of operations or the day it came down."""
        down = day_of(r["descent_date"]) if r["descent_date"] and not r["flag_gcat_in_orbit"] else "9999"
        if r["end_operation_date"]:
            stop = day_of(r["end_operation_date"])
        elif is_active(r):
            stop = "9999"
        else:
            stop = down if down != "9999" else day_of(r["gcat_launch_date"])
        return min(stop, down)

    def members(self, kind, name, rows):
        """Every payload the fleet has had: today's, and the lifecycle dataset's by fleet_yearly's own fields."""
        ids = {r["satcat_id"] for r in rows}
        field = {"constellation": "satellite_program_display_name", "system": "lifecycle_satellite_system_name",
                 "operator": "current_operator_group_name"}[kind]
        got = [r for r in self.life if r["satcat_id"] in ids or r[field] == name]
        if (kind, name) == ("constellation", "Globalstar"):   # its page counts the second generation, from 2010
            got = [r for r in got if r["gcat_launch_date"] >= "2010-06"]
        return got


# ------------------------------------------------------------------------------------------------------ one fleet
def working_on(run, day, ever, active=()):
    """The satellites that worked on a past day: those up by then and not yet stopped. One of today's that GCAT's
    lifecycle table doesn't have yet counts too (`active`): it has a set that day only if it was up."""
    if not day:
        return set()
    known = {r["satcat_id"] for r in ever}
    return ({r["satcat_id"] for r in ever if r["satcat_id"] and day_of(r["gcat_launch_date"]) <= day < run.end_of(r)}
            | {r["satcat_id"] for r in active if r["satcat_id"] not in known})


def profile(run: Run, kind: str, name: str) -> dict:
    rows = run.fleets[(kind, name)]
    facts = run.facts["fleets"].get(name, {})
    service = facts.get("service", "other")
    elevation = ELEVATION_DEG.get(service, DEFAULT_ELEVATION_DEG)
    active = sorted((r for r in rows if is_active(r)), key=lambda r: r["satcat_id"])
    ids = {r["satcat_id"] for r in rows}
    ever = run.members(kind, name, rows)
    heights = np.array([height_km(r["mean_motion"]) for r in active])
    middle = float(np.median(heights))
    low_orbit = middle < LOW_ORBIT_KM
    sats = [satrec(r) for r in active]
    then = [run.past.satrec(q) for _, q in sorted(run.past.find(run.past.month_ago, working_on(run, run.past.month_ago, ever, active)).items())]
    cities, by_lat = coverage(sats, elevation, run.at)
    bright = sorted(magnitude(r["estimated_standard_magnitude"], height_km(r["mean_motion"])) for r in active
                    if r["estimated_standard_magnitude"] is not None)
    return {
        "fleet_kind": kind, "fleet_name": name, "service": service, "elevation_deg": elevation, "as_of": run.today,
        "month_ago_date": run.month_ago_at.date().isoformat() if run.month_ago_at else None, "has_gcat_records": run.has_gcat_records,
        **counts(run, kind, name, rows, active, ever, service),
        "median_height_km": round(middle),
        "median_period_minutes": round(1440 / float(np.median([r["mean_motion"] for r in active])), 1),
        **orbits(run, active, heights, sats, low_orbit, middle),
        "coverage_cities": cities, "mean_in_view_by_latitude": by_lat,
        "coverage_cities_month_ago": coverage(then, elevation, run.month_ago_at, False)[0]
        if then and middle < HIGH_ORBIT_KM else None,
        "position_spread": position_spread(sats, run.at) if service == "navigation" else None,
        **through_time(run, ever, heights, sats, then, elevation, middle, facts),
        "launches": launches(run, kind, name, ever), "launches_upcoming": upcoming(run, name, facts),
        **movement(run, rows, ids, ever, low_orbit),
        "trains": trains(run, active) if low_orbit else [],
        "night_sky": night_sky(active, run.at) if low_orbit and service != "rescue" else None,
        "magnitude_overhead": {"brightest": bright[0], "typical": bright[len(bright) // 2]} if bright and low_orbit else None,
        **close_passes(run, ids),
    }


DAILY_KIND = {"constellation": "constellation", "system": "satellite_system", "operator": "current_operator"}


def counts(run, kind, name, rows, active, ever, service):
    """How many, when, and how fast: the page's headline figures, the growth chart and the forecast's two paces."""
    daily = sorted(run.daily.get((DAILY_KIND[kind], name), []), key=lambda r: r["date"])
    spans = [(day_of(r["gcat_launch_date"]), run.end_of(r),
              day_of(r["descent_date"]) if r["descent_date"] and not r["flag_gcat_in_orbit"] else "9999", r["mass_kg"] or 0)
             for r in ever]
    covered = bool(daily)
    if not covered:   # a group fleet_daily doesn't cover: counted here, by the same rule
        days = sorted({s[0] for s in spans} | {e for s in spans for e in s[1:3] if e <= run.today})
        daily = [{"date": d, "launched_total": sum(s[0] <= d for s in spans), "working": sum(s[0] <= d < s[1] for s in spans),
                  "in_orbit": sum(s[0] <= d < s[2] for s in spans), "came_down_total": sum(s[2] <= d for s in spans)} for d in days]
    dates = [r["date"] for r in daily]

    def at(day, field):
        i = bisect_right(dates, day)
        return daily[i - 1][field] if i else 0
    now, day = at(run.today, "working"), run.today
    checks = []
    for n in (1, 2, 3):   # stand at a past date, use only what was known then, compare with today
        then = back(day, 365 * n)
        was = at(then, "working")
        if was >= 5:
            checks.append({"from_date": then, "working_then": was, "working_now": now,
                           "year_pace_estimate": was + n * (was - at(back(then, 365), "working")),
                           "quarter_pace_estimate": was + n * 4 * (was - at(back(then, 91), "working"))})
    years = []
    for y in range(int(min(s[0] for s in spans)[:4]) if spans else run.year, run.year + 1):
        a, b = f"{y - 1}-12-31", f"{y}-12-31"
        years.append({"year": y, "launched": at(b, "launched_total") - at(a, "launched_total"),
                      "came_down": at(b, "came_down_total") - at(a, "came_down_total"), "working_end_of_year": at(b, "working"),
                      "percent_of_all_working": round(100 * at(b, "working") / max(run.working_at.get(y, 0), 1), 2),
                      "launched_tonnes": round(sum(s[3] for s in spans if a < s[0] <= b) / 1000, 1)})
    curve, before = [], 0
    if service == "internet":
        for r in daily:
            if r["launched_total"] - before >= FULL_LAUNCH:
                start, month = date.fromisoformat(r["date"]), 0
                while (d := start + timedelta(days=round(30.4375 * month))) <= run.at.date():
                    curve.append(at(d.isoformat(), "launched_total") - before)
                    month += 1
                break
            before = r["launched_total"]
    keep = max(1, len(daily) // 160)
    thin = [r for i, r in enumerate(daily) if i % keep == 0 or i == len(daily) - 1]
    masses = [(run.detail.get(r["satcat_id"], {}).get("mass_kg") or 0, is_active(r)) for r in rows]
    known = [m for m, _ in masses if m]
    oldest = min(active, key=lambda r: (r["launch_year"], r["satcat_id"]))
    return {"working": now if covered else len(active), "working_with_public_orbit": len(active),
            "not_working_in_orbit": at(day, "in_orbit") - now if covered else len(rows) - len(active),
            "working_change_this_year": now - at(f"{run.year - 1}-12-31", "working") if daily else None,
            "launched_total": at(day, "launched_total") if daily else None, "first_launch_date": dates[0] if daily else None,
            "percent_of_all_working": round(100 * len(active) / run.total_working, 2),
            "pace_per_year": {"past_year": now - at(back(day, 365), "working"),
                              "past_three_months": 4 * (now - at(back(day, 91), "working"))} if daily else None,
            "forecast_checks": checks, "years": years,
            "daily": [{k: r[k] for k in ("date", "launched_total", "working", "in_orbit")} for r in thin],
            "launched_by_month_since_first_full_launch": curve,
            "mass_tonnes": {"working": round(sum(m for m, w in masses if w) / 1000, 2),
                            "not_working": round(sum(m for m, w in masses if not w) / 1000, 2)},
            "median_mass_kg": round(float(median(known)), 1) if known else None,
            "oldest_working": {"object_name": oldest["object_name"], "launch_year": oldest["launch_year"]},
            "buses": [{"bus": b, "satellites": c} for b, c in Counter(
                run.buses.get(r["satcat_id"]) for r in active).most_common(8)] if run.buses else []}


def orbits(run, active, heights, sats, low_orbit, middle):
    jd, node = jday(*run.at.timetuple()[:6]), []
    for s in sats:
        s.sgp4(*jd)
        node.append(s.Om / RAD % 360)
    node, tilt = np.array(node), np.array([r["inclination"] for r in active])
    found, on = layers_of(tilt, heights, low_orbit)

    def age(r):
        day = run.launched.get(r["satcat_id"]) or ""
        return (run.at.date() - date.fromisoformat(day)).days if len(day) == 10 else (30 if r["launch_year"] == run.year else 9999)
    ages = [age(r) for r in active]
    for q, layer in enumerate(found, 1):   # below another layer of its tilt: new ones waiting, or older ones lowered
        mine = sorted(ages[i] for i in np.where(on == q)[0])
        under = low_orbit and any(abs(o["inclination_deg"] - layer["inclination_deg"]) < 1.6
                                  and o["height_km"] > layer["height_km"] + 60 for o in found)
        layer["state"] = ("waiting" if mine[len(mine) // 2] < 200 else "lowered") if under else "in_layer"
    state = ["in_layer" if on[i] and found[on[i] - 1]["state"] == "in_layer" else "climbing" if low_orbit and ages[i] < 200
             else "elsewhere" for i in range(len(active))]
    return {"plane_groups": planes_of(found, on, node, low_orbit) if middle < HIGH_ORBIT_KM else [],
            "layers": sorted(found, key=lambda s: -s["satellites"]),
            "satellites_by_state": {k: state.count(k) for k in ("in_layer", "climbing", "elsewhere")},
            # one array per field, row i of each is one satellite (as home_globe)
            "satellites": {"satcat_id": [r["satcat_id"] for r in active], "height_km": [round(float(h)) for h in heights],
                           "inclination_deg": [round(float(v), 1) for v in tilt], "node_deg": [round(float(v), 1) for v in node],
                           "state": state}}


def through_time(run, ever, heights, sats, then, elevation, middle, facts):
    past, cover, design = [], [], None
    spread = lambda v: dict(zip(("lowest_tenth_km", "middle_km", "highest_tenth_km"),
                                (round(float(z)) for z in np.percentile(v, [10, 50, 90]))))
    for day in run.past.days:
        got = list(run.past.find(day, working_on(run, day, ever)).values()) if day != run.past.month_ago else []
        if not got:
            continue
        past.append({"date": day, **spread([run.past.height_km(q) for q in got]), "satellites": len(got)})
        if middle < HIGH_ORBIT_KM and (day[5:7] in ("01", "07") or day[:4] == str(run.year)):
            cover.append({"date": day, "satellites": len(got),
                          **coverage_by_latitude([run.past.satrec(q) for q in got], elevation, datetime.fromisoformat(day))})
    past.append({"date": run.today, **spread(heights), "satellites": len(sats)})
    if middle < HIGH_ORBIT_KM:
        if then:
            cover.append({"date": run.month_ago_at.date().isoformat(), "satellites": len(then),
                          **coverage_by_latitude(then, elevation, run.month_ago_at)})
        cover.append({"date": run.today, "satellites": len(sats), **coverage_by_latitude(sats, elevation, run.at)})
        if facts.get("finished_design"):
            full = even_layout(facts["finished_design"], run.at)
            design = {"satellites": len(full), **coverage_by_latitude(full, elevation, run.at)}
    return {"height_history": past, "coverage_history": cover, "finished_network": design}


def tag_of(r):
    """GCAT's launch tag of a catalogued satellite, from its designator; its launch day when it has none."""
    c = re.match(r"(\d{4})[- ]?(\d{3})", r["cospar_id"] or "")
    return f"{c[1]}-{c[2]}" if c else day_of(r["gcat_launch_date"])


def launches(run, kind, name, ever):
    """Everything that went up, newest first, with the satellites of each still in orbit (the globe that fills launch
    by launch); with GCAT's own records also the failures and the lost rockets' names. A launch GCAT calls a failure
    whose satellites were catalogued all the same left them in the wrong orbit."""
    got = OrderedDict()
    for r in sorted(ever, key=lambda r: (r["gcat_launch_date"], r["satcat_id"] or 0)):
        tag = tag_of(r)
        d, known = run.detail.get(r["satcat_id"], {}), run.launch_tags.get(tag, {})
        q = got.setdefault(tag, {"launch_date": day_of(r["gcat_launch_date"]), "rocket": None, "site": None, "carried": 0,
                                 "in_orbit": 0, "working": 0, "outcome": "reached_orbit", "failure_cause": None,
                                 "satcat_ids_in_orbit": []})
        q["rocket"] = q["rocket"] or d.get("launch_vehicle_type") or known.get("rocket")
        q["site"] = q["site"] or d.get("site_name") or known.get("site")
        if run.has_gcat_records and known.get("failed"):
            q.update(outcome="wrong_orbit", failure_cause=known["cause"])
        q["carried"] += 1
        q["in_orbit"] += bool(r["flag_gcat_in_orbit"])
        now = run.by_id.get(r["satcat_id"])
        if now:
            q["satcat_ids_in_orbit"].append(r["satcat_id"])
        q["working"] += bool(is_active(now) if now else is_active(r) and r["flag_gcat_in_orbit"])
    if run.has_gcat_records:   # some satellites of a failed launch were never catalogued: count all aboard, if it was all this fleet's
        aboard = Counter(tag_of(r) for r in run.life if tag_of(r) in got and got[tag_of(r)]["outcome"] == "wrong_orbit")
        for tag, n in aboard.items():
            if n == got[tag]["carried"]:
                got[tag]["carried"] = max(n, run.launch_tags[tag].get("payloads") or 0)
    out = list(got.values())
    for f in run.failures.get((kind, name), []):
        if f["launch_tag"] not in got:
            out.append({k: f[k] for k in ("launch_date", "rocket", "site", "carried")}
                       | {"in_orbit": 0, "working": 0, "outcome": "failed", "failure_cause": f["cause"], "satcat_ids_in_orbit": []})
    return sorted(out, key=lambda q: q["launch_date"], reverse=True)


def upcoming(run, name, facts):
    pattern = facts.get("launch_name_pattern") or re.escape(name.split(" (")[0])
    hits = [r for r in run.upcoming if re.search(rf"(?:{pattern})\b", r["ll2_launch_name"], re.I)]
    return [{k: r[k] for k in ("ll2_net", "ll2_net_precision", "ll2_launch_name")}
            for r in sorted(hits, key=lambda r: (r["ll2_net"], r["ll2_launch_name"]))][:6]


def movement(run, rows, ids, ever, low_orbit):
    """Who climbed, who dropped, the lowest, and what has come down."""
    down = sorted(({"descent_date": day_of(r["descent_date"]), "gcat_name": r["gcat_name"],
                    "launch_date": day_of(r["gcat_launch_date"])} for r in ever
                   if r["descent_date"] and not r["flag_gcat_in_orbit"]),
                  key=lambda r: (r["descent_date"], r["gcat_name"] or ""), reverse=True)
    life = sorted((date.fromisoformat(r["descent_date"]) - date.fromisoformat(r["launch_date"])).days / 365.25
                  for r in down if len(r["descent_date"]) == 10 and len(r["launch_date"]) == 10)
    falling = sorted(({"object_name": r["object_name"], "satcat_id": r["satcat_id"],
                       "predicted_decay_epoch": r["predicted_decay_epoch"][:16], "decay_window_minutes": r["decay_window_minutes"]}
                      for r in run.forecasts if r["satcat_id"] in ids and r["predicted_decay_epoch"] > run.today),
                     key=lambda r: (r["predicted_decay_epoch"], r["satcat_id"]))
    out = {"came_down": down[:400], "came_down_count": len(down), "falling_soon": falling, "moved": [], "lowest": [],
           "median_life_years": round(life[len(life) // 2], 1) if life else None, "below_350_km": 0}
    if not low_orbit:
        return out
    new_year, last_month, moved, lowest = run.past.find(f"{run.year}-01-01", ids), run.past.find(run.past.month_ago, ids), [], []
    for r in rows:
        now, was = height_km(r["mean_motion"]), r["satcat_id"]
        month = run.past.height_km(last_month[was]) if was in last_month else None
        january = run.past.height_km(new_year[was]) if was in new_year else None
        base = {"object_name": r["object_name"], "satcat_id": r["satcat_id"], "height_km": round(now),
                "working": is_active(r), "launch_year": r["launch_year"]}
        since = january if january is not None else month
        if since is not None and abs(round(now) - round(since)) >= MOVED_KM:
            moved.append(base | {"height_km_1_january": None if january is None else round(january),
                                 "height_km_month_ago": None if month is None else round(month),
                                 "change_km": round(now) - round(since)})
        lowest.append(base | {"change_km_month": None if month is None else round(now - month, 1)})
    return out | {"moved": sorted(moved, key=lambda r: (-abs(r["change_km"]), r["satcat_id"])),
                  "lowest": sorted(lowest, key=lambda r: (r["height_km"], r["satcat_id"]))[:40],
                  "below_350_km": sum(r["height_km"] < 350 for r in lowest)}


def trains(run, active):
    """Launches of the last 75 days with four or more still in one line (within 40 degrees of the last one)."""
    launched, since, out = defaultdict(list), back(run.today, 75), []
    for r in active:
        if (run.launched.get(r["satcat_id"]) or "") >= since:
            launched[run.launched[r["satcat_id"]]].append(r)
    jd = jday(*run.at.timetuple()[:6])
    for day, group in sorted(launched.items(), reverse=True):
        if len(group) < 4:
            continue
        angle = []
        for r in group:
            s = satrec(r)
            s.sgp4(*jd)
            angle.append((s.om + s.mm) / RAD % 360)
        angle = np.array(angle)

        def ahead(u):
            return (angle - u) % 360
        last = max(angle, key=lambda u: ((ahead(u) <= 40).sum(), -(ahead(u) * (ahead(u) <= 40)).max()))
        line = [i for i in np.argsort(ahead(last), kind="stable") if ahead(last)[i] <= 40]
        if len(line) < 4:
            continue
        high = float(np.median([height_km(group[i]["mean_motion"]) for i in line]))
        spots = [round(float(ahead(last)[i]) / 360 * 2 * math.pi * (RE_KM + high)) for i in line]
        out.append({"launch_date": day, "in_line": len(line), "working": len(group), "height_km": round(high),
                    "length_km": max(spots), "offsets_km": spots, "passes": sunlit_passes(group[line[len(line) // 2]], run.at)})
    return out


CAME_CLOSE = {"ROCKET BODY": "rocket_stage", "DEBRIS": "debris"}


def close_passes(run, ids):
    if run.screen is None:
        return {"close_passes": None, "close_pass_screen": None}
    got = []
    for c in run.screen["records"]:
        a, b = c["a"], c["b"]
        if (a["satcat_id"] in ids) == (b["satcat_id"] in ids):
            continue   # not this fleet's, or two of its own
        own, other = (a, b) if a["satcat_id"] in ids else (b, a)
        what = ("working_satellite" if is_active(other) else "dead_satellite") if other["object_type"] == "PAYLOAD" \
            else CAME_CLOSE.get(other["object_type"], "unidentified")
        far = c["distance_max_p68_km"]
        got.append({"closest_utc": c["closest_utc"][:16], "miss_km": round(c["miss_km"], 3),
                    "typical_error_km": None if far is None else round(max(0, far - c["miss_km"]), 2),
                    "relative_speed_km_s": round(c["relative_speed_km_s"], 1), "own_satcat_id": own["satcat_id"],
                    "own_name": own["object_name"], "other_satcat_id": other["satcat_id"], "other_name": other["object_name"],
                    "other_kind": what, "height_km": round(own["height_km"]), "latitude_deg": round(own["latitude"])})
    # closest first once the error is added; an error over 5 km, or none, goes last
    error = lambda p: 99 if p["typical_error_km"] is None else p["typical_error_km"]
    got.sort(key=lambda p: (error(p) > 5, p["miss_km"] + error(p), p["closest_utc"], p["own_satcat_id"]))
    return {"close_passes": got, "close_pass_screen": {"window_start": run.screen["window_start"],
                                                       "window_hours": run.screen["window_hours"], "passes": len(run.screen["records"])}}


# ------------------------------------------------------------------------------------------------------ the dataset
_run = None


def _start(*inputs):
    global _run
    _run = Run(*inputs)


def _one(key):
    record = profile(_run, *key)
    print(f"{NAME}: {key[1]}, {record['working']:,} working", file=sys.stderr, flush=True)
    return record


def document(run, records):
    credit = ATTRIBUTION + ([SATCHECKER] if run.past.satchecker_days else [])
    return {"dataset": NAME, "schema": SCHEMA, "count": len(records), "generated_at": run.meta["generated_at"],
            "run_id": run.meta["run_id"], "key": ["fleet_kind", "fleet_name"], "attribution": credit, "caution": CAUTION,
            "operators": run.operators, "records": records}


def check(doc):
    """The document as JSON bytes once it meets its contract; raises ValueError otherwise (nothing is written)."""
    from jsonschema import Draft202012Validator
    errors = list(Draft202012Validator(json.loads(CONTRACT.read_text(encoding="utf-8"))).iter_errors(doc))
    if errors:
        raise ValueError(f"{NAME}: {len(errors)} contract violations, e.g. " + "; ".join(
            f"{'/'.join(map(str, e.absolute_path))}: {e.message[:160]}" for e in errors[:5]))
    keys = [(r["fleet_kind"], r["fleet_name"]) for r in doc["records"]]
    if keys != sorted(set(keys)) or not keys:
        raise ValueError(f"{NAME}: records are missing, repeated or out of order")
    return json.dumps(doc, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True, type=Path)
    for option in ("--as-of", "--element-sets", "--gcat-records"):
        ap.add_argument(option)
    ap.add_argument("--fleets", nargs="*")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--budget-s", type=float, help="stop and write nothing when the records take longer than this")
    a = ap.parse_args(argv)
    started, inputs = time.monotonic(), (a.data, a.as_of, a.element_sets, a.gcat_records)
    _start(*inputs)
    keys = [k for k in _run.fleets if not a.fleets or k[1] in a.fleets]
    largest_first = sorted(keys, key=lambda k: -len(_run.fleets[k]))
    if a.workers > 1 and len(keys) > 1:
        with multiprocessing.get_context("spawn").Pool(a.workers, initializer=_start, initargs=inputs) as pool:
            left = None if a.budget_s is None else max(1.0, a.budget_s - (time.monotonic() - started))
            try:   # leaving the block stops the workers, whatever happened
                records = pool.map_async(_one, largest_first, chunksize=1).get(left)
            except multiprocessing.TimeoutError:
                print(f"{NAME}: not finished in {a.budget_s:.0f} s; nothing written", file=sys.stderr)
                return 1
    else:
        records = [_one(k) for k in largest_first]
    body = check(document(_run, sorted(records, key=lambda r: (r["fleet_kind"], r["fleet_name"]))))
    import brotli
    a.out.mkdir(parents=True, exist_ok=True)
    for suffix, data in ((".json.br", brotli.compress(body, quality=9, lgwin=24)), (".json.gz", gzip.compress(body, 9, mtime=0))):
        tmp = a.out / f".{NAME}{suffix}.tmp"
        tmp.write_bytes(data)
        tmp.replace(a.out / f"{NAME}{suffix}")
    print(f"{NAME}: {len(records)} fleets, {len(body):,} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""The close-pass screen (pipeline/scripts/screen_close_passes.py, PROVISIONAL), checked against brute force.

Expected results come from independent code: every pair of the sample's low-orbit objects run through the sgp4 library
directly every second, the closest moments found by dense sampling, never through the script's grid or refinement.
The script runs in the app's environment (numpy, sgp4), so its tests live here.
"""
import gzip
import importlib.util
import json
import math
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from sgp4 import omm
from sgp4.api import Satrec, SatrecArray, jday

from _support import APP_DATA_DIR, REPO_ROOT

spec = importlib.util.spec_from_file_location("screen_close_passes", REPO_ROOT / "pipeline" / "scripts" / "screen_close_passes.py")
screen_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(screen_mod)

THRESHOLD = 60.0        # km: wide, so the small sample has passes to compare
HOURS = 2.0


@pytest.fixture(scope="module")
def sample():
    doc = json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))
    recs = doc["records"]
    start = max(datetime.fromisoformat(r["epoch"]).replace(tzinfo=timezone.utc) for r in recs) + timedelta(hours=1)
    return recs, start.replace(minute=0, second=0, microsecond=0)


def _omm_satrec(r):
    """A Satrec built by python-sgp4's own OMM reader, from the record's fields as strings."""
    s = Satrec()
    omm.initialize(s, {"EPOCH": r["epoch"] if "." in r["epoch"] else r["epoch"] + ".000000", "NORAD_CAT_ID": str(r["satcat_id"]),
                       "MEAN_MOTION": str(r["mean_motion"]), "ECCENTRICITY": str(r["eccentricity"]), "INCLINATION": str(r["inclination"]),
                       "RA_OF_ASC_NODE": str(r["ra_of_asc_node"]), "ARG_OF_PERICENTER": str(r["arg_of_pericenter"]),
                       "MEAN_ANOMALY": str(r["mean_anomaly"]), "BSTAR": str(r["bstar"]), "MEAN_MOTION_DOT": str(r["mean_motion_dot"]),
                       "MEAN_MOTION_DDOT": str(r["mean_motion_ddot"]), "CLASSIFICATION_TYPE": "U", "OBJECT_ID": "2000-001A",
                       "EPHEMERIS_TYPE": "0", "ELEMENT_SET_NO": "999", "REV_AT_EPOCH": "0"})
    return s


def test_satrec_matches_sgp4_omm_reader(sample):
    recs, start = sample
    jd, fr = jday(start.year, start.month, start.day, start.hour, 0, 0)
    for r in recs[:40]:
        a, b = screen_mod.satrec_from_omm(r), _omm_satrec(r)
        ea, ra, _ = a.sgp4(jd, fr)
        eb, rb, _ = b.sgp4(jd, fr)
        assert ea == eb
        if ea == 0:
            assert np.allclose(ra, rb, atol=1e-6)


def _brute(recs, start, hours, threshold):
    """Every qualifying pass by brute force: positions every second, local minima of each pair's distance refined by
    sampling every millisecond either side."""
    keep = []
    for r in recs:
        per, _ = screen_mod.perigee_apogee(r)
        age = (start - datetime.fromisoformat(r["epoch"]).replace(tzinfo=timezone.utc)).total_seconds() / 86400
        if per < 2000 and age <= screen_mod.MAX_SET_AGE_DAYS:
            keep.append(r)
    sats = [_omm_satrec(r) for r in keep]
    arr = SatrecArray(sats)
    jd0, fr0 = jday(start.year, start.month, start.day, start.hour, start.minute, start.second)
    ts = np.arange(0, hours * 3600 + 1, 1.0)
    e, r, v = arr.sgp4(np.full(ts.shape, jd0), fr0 + ts / 86400)
    found = set()
    n = len(keep)
    for i in range(n):
        d = np.linalg.norm(r[i + 1:] - r[i][None], axis=2)          # (n-i-1, t)
        bad = (e[i + 1:] != 0) | (e[i][None] != 0)
        d[bad] = np.inf
        for jj, k in zip(*np.nonzero((d[:, 1:-1] <= d[:, :-2]) & (d[:, 1:-1] <= d[:, 2:]) & (d[:, 1:-1] < threshold * 1.2))):
            j, k = i + 1 + jj, k + 1
            fine = ts[k] + np.arange(-1.0, 1.0, 0.001)
            _, ra, va = sats[i].sgp4_array(np.full(fine.shape, jd0), fr0 + fine / 86400)
            _, rb, vb = sats[j].sgp4_array(np.full(fine.shape, jd0), fr0 + fine / 86400)
            dd = np.linalg.norm(rb - ra, axis=1)
            m = int(np.argmin(dd))
            vrel = float(np.linalg.norm(vb[m] - va[m]))
            if dd[m] < threshold and vrel >= screen_mod.MIN_RELATIVE_SPEED and 0 <= fine[m] < hours * 3600 \
                    and screen_mod.keep_pair(keep[i], keep[j]):
                found.add((min(keep[i]["satcat_id"], keep[j]["satcat_id"]), max(keep[i]["satcat_id"], keep[j]["satcat_id"]), round(fine[m]), float(dd[m])))
    return found


def test_screen_finds_every_pass_brute_force_finds(sample):
    recs, start = sample
    passes, _ = screen_mod.screen(recs, start, HOURS, threshold_km=THRESHOLD, log=lambda *_: None)
    got = []
    for p in passes:
        t = (datetime.fromisoformat(p["closest_utc"].replace("Z", "+00:00")) - start).total_seconds()
        got.append((min(p["a"]["satcat_id"], p["b"]["satcat_id"]), max(p["a"]["satcat_id"], p["b"]["satcat_id"]), t, p["miss_km"]))
    want = _brute(recs, start, HOURS, THRESHOLD)
    assert want, "the sample should have passes inside the wide threshold"
    for a, b, t, miss in want:
        near = [g for g in got if g[0] == a and g[1] == b and abs(g[2] - t) < 1.5]
        assert near, f"missed {a}-{b} at +{t}s, {miss:.3f} km"
        assert abs(near[0][3] - miss) < 0.005, (a, b, near[0], t, miss)
    assert len(got) == len(want)

def test_record_facts(sample):
    recs, start = sample
    passes, _ = screen_mod.screen(recs, start, HOURS, threshold_km=THRESHOLD, log=lambda *_: None)
    p = passes[0]
    for o in (p["a"], p["b"]):
        r = np.array(o["position_ecef_km"])
        assert abs(np.linalg.norm(r) - 6371.0 - o["height_km"]) < 0.01
        assert abs(math.degrees(math.asin(r[2] / np.linalg.norm(r))) - o["latitude"]) < 0.001
        assert 0 <= o["ground_heading_deg"] < 360
    assert abs(np.linalg.norm(np.subtract(p["b"]["position_ecef_km"], p["a"]["position_ecef_km"])) - p["miss_km"]) < 0.001


def test_ground_heading_of_an_eastward_equatorial_orbit():
    # on the equator moving east (prograde, faster than the ground): heading 90 degrees
    lat, lon, hgt, heading = screen_mod.ground_facts(np.array([6771.0, 0.0, 0.0]), np.array([0.0, 7.2, 0.0]))
    assert abs(lat) < 1e-9 and abs(lon) < 1e-9 and abs(hgt - 400.0) < 1e-9 and abs(heading - 90.0) < 1e-9
    # northbound polar: heading 0
    assert abs(screen_mod.ground_facts(np.array([6771.0, 0.0, 0.0]), np.array([0.0, 0.0, 7.6]))[3]) < 1e-9


def test_pair_scope():
    sat = {"object_type": "PAYLOAD", "operational_status": "Active", "satellite_constellation_name": None}
    deb = {"object_type": "DEBRIS", "operational_status": None, "satellite_constellation_name": None}
    sl = {"object_type": "PAYLOAD", "operational_status": "Active", "satellite_constellation_name": "Starlink"}
    dead = {"object_type": "PAYLOAD", "operational_status": "Inactive", "satellite_constellation_name": None}
    assert screen_mod.keep_pair(sat, deb) and screen_mod.keep_pair(deb, sl) and screen_mod.keep_pair(sl, sat)
    assert not screen_mod.keep_pair(sl, dict(sl))          # same constellation
    assert not screen_mod.keep_pair(deb, dead)             # no working payload
    # scope "all" (the round-22 preview's debris x debris group): any two objects, still never one constellation
    assert screen_mod.keep_pair(deb, dead, "all") and screen_mod.keep_pair(deb, dict(deb), "all")
    assert not screen_mod.keep_pair(sl, dict(sl), "all")


def test_the_document_says_which_pairs_were_kept():
    from datetime import datetime, timezone
    start = datetime(2026, 12, 15, tzinfo=timezone.utc)
    assert screen_mod.document([], 0, start, 1.0, "r", "g")["scope"] == "working"
    assert screen_mod.document([], 0, start, 1.0, "r", "g", "all")["scope"] == "all"


def test_a_heading_just_under_north_is_written_as_0_not_360():
    r, v = np.array([6771.0, 0.0, 0.0]), np.array([0.0, -0.0001, 7.6])
    assert screen_mod.ground_facts(r, v)[3] > 359.95
    rec = {"satcat_id": 1, "object_name": "X", "object_type": "PAYLOAD", "operational_status": "Active", "owner_country": None,
           "operator_group_name": None, "satellite_constellation_name": None, "flag_space_station": 0, "launch_year": 2020,
           "epoch": "2026-12-14T00:00:00"}
    assert screen_mod._obj(rec, r, v, datetime(2026, 12, 15, tzinfo=timezone.utc))["ground_heading_deg"] == 0.0


def test_a_window_with_no_usable_element_sets_gives_no_passes():
    from datetime import datetime, timezone
    old = {"satcat_id": 1, "epoch": "2000-01-01T00:00:00", "mean_motion": 15.5, "eccentricity": 0.001}
    assert screen_mod.screen([old, dict(old, satcat_id=2)], datetime(2026, 12, 15, tzinfo=timezone.utc), 0.01, log=lambda *a: None) == ([], 0)


def test_each_object_carries_its_orbit_class_from_the_objects_dataset():
    r, v = np.array([6771.0, 0.0, 0.0]), np.array([0.0, 1.0, 7.5])
    rec = {"satcat_id": 1, "object_name": "X", "object_type": "PAYLOAD", "operational_status": "Active", "owner_country": None,
           "operator_group_name": None, "satellite_constellation_name": None, "flag_space_station": 0, "launch_year": 2020,
           "orbit_class": "LEO", "epoch": "2026-12-14T00:00:00"}
    when = datetime(2026, 12, 15, tzinfo=timezone.utc)
    assert screen_mod._obj(rec, r, v, when)["orbit_class"] == "LEO"
    assert screen_mod._obj({**rec, "orbit_class": None}, r, v, when)["orbit_class"] is None

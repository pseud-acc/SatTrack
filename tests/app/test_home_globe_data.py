"""The home globe's own dataset (app/core/home_globe_data.py; D-103 note, 20 Dec 2026): GET /data/home_globe.json?v=.

- It holds every object the tracker can draw (payloads, rocket bodies and debris: picked here with plain pandas over the
  sample's objects dataset), in record order, with what the front page's stories pick out: 1/0 flags and the launch year.
- Its shape is its contract (app/contracts/home_globe.schema.json): the objects dataset's envelope, one array per field
  keyed by the objects dataset's own names, values copied unchanged.
- Parity: every satellite propagates (sgp4 library, OMM) to the same place from these fields as from its full objects
  record, so the home globe and the tracker agree.
- The URL's version moves with the content; on the current version the response may be cached for good (immutable);
  on any other version, or none, it is revalidated (no-cache). Brotli and gzip, with an ETag, as every dataset.
"""
import copy
import gzip
import json
import math

import brotli
import jsonschema
import pandas as pd
import pytest
from sgp4 import omm
from sgp4.api import Satrec, jday

from _support import APP_DATA_DIR, REPO_ROOT

FIELDS = ["satcat_id", "epoch", "mean_motion", "eccentricity", "inclination", "ra_of_asc_node", "arg_of_pericenter",
          "mean_anomaly", "bstar"]
STORY_FIELDS = ["flag_working", "flag_amateur_radio", "launch_year", "flag_rocket_stage", "flag_debris", "flag_oneweb", "flag_starlink", "flag_gps",
                "flag_navigation", "flag_weather", "flag_communications", "flag_earth_observation", "flag_science"]   # what each is for (D-144)


@pytest.fixture(scope="module")
def objects_doc():
    return json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))


@pytest.fixture(scope="module")
def expected_ids(objects_doc):
    df = pd.DataFrame.from_records(objects_doc["records"])
    shown = df[df["object_type"].isin(["PAYLOAD", "ROCKET BODY", "DEBRIS"])]
    return shown["satcat_id"].tolist()


@pytest.fixture(scope="module")
def version(app_module):
    from app.core.state import get_app_data
    return get_app_data()["data"]["dataset_versions"]["home_globe"]


def get(client, version, encoding="gzip, deflate, br", **headers):
    return client.get(f"/data/home_globe.json?v={version}", headers={"Accept-Encoding": encoding, **headers})


def decoded(r):
    return json.loads(brotli.decompress(r.data) if r.headers.get("Content-Encoding") == "br" else gzip.decompress(r.data))


def test_it_holds_every_object_the_tracker_draws_in_record_order(client, version, expected_ids, objects_doc):
    doc = decoded(get(client, version))
    assert doc["columns"]["satcat_id"] == expected_ids
    assert doc["count"] == len(expected_ids) > 0
    assert len(expected_ids) < len(objects_doc["records"]), "the sample has objects of unknown type, which are never drawn (D-011)"


def test_it_matches_its_contract_and_copies_the_objects_values(client, version, objects_doc):
    doc = decoded(get(client, version))
    schema = json.loads((REPO_ROOT / "app" / "contracts" / "home_globe.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(doc, schema)
    assert doc["fields"] == list(doc["columns"]) == FIELDS + STORY_FIELDS
    assert all(len(c) == doc["count"] for c in doc["columns"].values())
    for k in ("generated_at", "run_id", "attribution", "caution"):
        assert doc[k] == objects_doc[k], k
    by_id = {r["satcat_id"]: r for r in objects_doc["records"]}
    for i, sat in enumerate(doc["columns"]["satcat_id"]):
        assert all(doc["columns"][f][i] == by_id[sat][f] for f in FIELDS), sat


def test_the_storys_flags_pick_out_the_right_satellites(client, version, objects_doc):
    doc = decoded(get(client, version))
    df = pd.DataFrame.from_records(objects_doc["records"]).set_index("satcat_id").loc[doc["columns"]["satcat_id"]]
    active = df["operational_status"] == "Active"
    assert doc["columns"]["flag_working"] == active.astype(int).tolist()
    assert doc["columns"]["launch_year"] == [None if pd.isna(y) else int(y) for y in df["launch_year"]]
    for field, kind in (("flag_rocket_stage", "ROCKET BODY"), ("flag_debris", "DEBRIS")):   # the In orbit page's colours (D-153)
        assert doc["columns"][field] == (df["object_type"] == kind).astype(int).tolist() and sum(doc["columns"][field]) > 0
        assert not ((df["object_type"] == kind) & active).any(), "a working dot is a satellite: no dot is two kinds"
    for name in ("OneWeb", "Starlink"):
        assert doc["columns"][f"flag_{name.lower()}"] == ((df["satellite_constellation_name"] == name) & active).astype(int).tolist()
    gps = df["satellite_system_names"].map(lambda v: isinstance(v, list) and "GPS" in v)
    assert doc["columns"]["flag_gps"] == (gps & active).astype(int).tolist() and sum(doc["columns"]["flag_gps"]) > 0
    signals = json.loads(gzip.decompress((APP_DATA_DIR / "transmitters.json.gz").read_bytes()))["records"]
    heard = {s["satcat_id"] for s in signals if s["signal_group"] == "amateur"}
    assert {i for i, f in zip(doc["columns"]["satcat_id"], doc["columns"]["flag_amateur_radio"]) if f} == heard & set(doc["columns"]["satcat_id"])


def _position(fields, when):
    s = Satrec()
    omm.initialize(s, {k.upper() if k != "satcat_id" else "NORAD_CAT_ID": v for k, v in fields.items()})
    err, r, _ = s.sgp4(*jday(*when))
    return None if err else r


def test_parity_every_satellite_is_placed_as_from_its_full_objects_record(client, version, objects_doc):
    """sgp4 (independent of satellite.js and the app's helpers): the dataset's fields, with the mean motion's
    derivatives at 0 as the home worker passes them, give the same position as the full OMM record."""
    doc = decoded(get(client, version))
    by_id = {r["satcat_id"]: r for r in objects_doc["records"]}
    when = (2026, 11, 15, 12, 0, 0)
    checked = 0
    for i, sat in enumerate(doc["columns"]["satcat_id"]):
        home = {f: doc["columns"][f][i] for f in FIELDS}
        home.update(mean_motion_dot=0.0, mean_motion_ddot=0.0, ephemeris_type=0, classification_type="U",
                    element_set_no=999, rev_at_epoch=0, object_id="X", object_name="X")
        full = {k: by_id[sat][k] for k in ("satcat_id", "epoch", "mean_motion", "eccentricity", "inclination",
                                           "ra_of_asc_node", "arg_of_pericenter", "mean_anomaly", "bstar",
                                           "mean_motion_dot", "mean_motion_ddot", "ephemeris_type",
                                           "classification_type", "element_set_no", "rev_at_epoch", "object_id",
                                           "object_name")}
        a, b = _position(home, when), _position(full, when)
        assert (a is None) == (b is None), sat
        if a is not None:
            assert math.dist(a, b) < 1e-6, sat   # km
            checked += 1
    assert checked > 0.8 * doc["count"]


def test_the_current_version_is_cached_for_good_and_any_other_is_revalidated(client, version):
    r = get(client, version)
    assert r.status_code == 200 and r.headers["Content-Encoding"] == "br"
    assert r.headers["Cache-Control"] == "public, max-age=31536000, immutable"
    assert r.headers["Vary"] == "Accept-Encoding" and r.headers["ETag"]
    assert get(client, version, "gzip").headers["Content-Encoding"] == "gzip"
    assert get(client, version, If_None_Match=r.headers["ETag"]).status_code == 304
    for url in ("/data/home_globe.json", "/data/home_globe.json?v=0000000000000000"):
        other = client.get(url, headers={"Accept-Encoding": "br"})
        assert other.status_code == 200 and other.headers["Cache-Control"] == "no-cache", url
        assert other.data == r.data   # the current data either way
    # the tracker's dataset is unchanged: always revalidated, whatever ?v= says
    assert client.get(f"/data/objects.json?v={version}").headers["Cache-Control"] == "no-cache"


def test_the_version_moves_with_the_content_and_only_then(objects_doc):
    from app.core.home_globe_data import home_globe_dataset
    body, v1 = home_globe_dataset(objects_doc)
    _, again = home_globe_dataset(copy.deepcopy(objects_doc))
    assert again == v1 and len(v1) == 16
    newer = copy.deepcopy(objects_doc)
    shown = next(r for r in newer["records"] if r["object_type"] == "PAYLOAD" and r["operational_status"] == "Active"
                 and r["orbit_class"] == "LEO")
    shown["mean_anomaly"] = (shown["mean_anomaly"] + 1) % 360   # the next run's element set
    _, v2 = home_globe_dataset(newer)
    assert v2 != v1
    assert set(body) == {"br", "gzip"} and brotli.decompress(body["br"]) == gzip.decompress(body["gzip"])

"""Tests: data downloads as URLs by intent (D-124, app/core/data_select.py) on the sample data (tests/app_data).
Expected results come from the sample files themselves (plain json/pandas), never from the app's helpers."""
from __future__ import annotations

import gzip
import io
import json
from pathlib import Path

import pandas as pd
import pytest

from app.core import data_api, data_select, list_download

DATA = Path(__file__).resolve().parents[1] / "app_data"


def doc(name):
    return json.loads(gzip.decompress((DATA / f"{name}.json.gz").read_bytes()))


def read_csv(body):
    return pd.read_csv(io.BytesIO(body), comment="#", encoding="utf-8-sig", keep_default_na=False)


def get(client, path):
    resp = client.get(path)
    body = resp.get_data()
    resp.close()
    return resp, body


@pytest.fixture(scope="module")
def objects():
    return pd.DataFrame(doc("objects")["records"])


def test_one_satellite_json_holds_both_records_whole(client):
    first = doc("objects")["records"][0]
    detail = {r["satcat_id"]: r for r in doc("object_detail")["records"]}
    resp, body = get(client, f"/data/v1/objects/{first['satcat_id']}.json")
    assert resp.status_code == 200 and resp.headers["Access-Control-Allow-Origin"] == "*"
    got = json.loads(body)
    assert got["satcat_id"] == first["satcat_id"]
    assert got["objects"] == first
    assert got["object_detail"] == detail.get(first["satcat_id"])
    assert got["attribution"] == doc("objects")["attribution"]


def test_one_satellite_csv_is_the_catalogue_row(client):
    first = doc("objects")["records"][0]
    resp, body = get(client, f"/data/v1/objects/{first['satcat_id']}.csv")
    assert resp.status_code == 200
    assert resp.headers["Content-Disposition"].startswith(f'attachment; filename="sattrack-objects-{first["satcat_id"]}-')
    frame = read_csv(body)
    assert list(frame.columns) == list(list_download.COLUMNS) and len(frame) == 1
    assert int(frame.loc[0, "satcat_id"]) == first["satcat_id"] and frame.loc[0, "object_name"] == first["object_name"]


@pytest.mark.parametrize("path", ["/data/v1/objects/999999999.json", "/data/v1/objects/999999999.csv"])
def test_an_untracked_number_is_404_with_a_plain_message(client, path):
    resp, body = get(client, path)
    assert resp.status_code == 404 and "No tracked object has catalogue number 999999999" in json.loads(body)["error"]


def test_the_catalogue_latest_json_without_filters_is_unchanged(client):
    resp, body = get(client, "/data/v1/objects/latest.json")
    old, old_body = get(client, "/data/objects.json")
    assert resp.status_code == 200 and body == old_body


def test_a_filtered_csv_matches_the_file(client, objects):
    want = objects[(objects.object_type == "PAYLOAD") & (objects.operational_status == "Active")]
    resp, body = get(client, "/data/v1/objects/latest.csv?object_type=PAYLOAD&operational_status=Active")
    assert resp.status_code == 200 and "-selection-" in resp.headers["Content-Disposition"]
    frame = read_csv(body)
    assert sorted(frame.satcat_id.astype(int)) == sorted(want.satcat_id)
    assert list(frame.columns) == list(list_download.COLUMNS)    # the same columns with or without filters


def test_a_name_twice_means_either_and_an_empty_value_is_a_gap(client, objects):
    resp, body = get(client, "/data/v1/objects/latest.csv?orbit_class=LEO&orbit_class=MEO")
    assert len(read_csv(body)) == int(objects.orbit_class.isin(["LEO", "MEO"]).sum())
    resp, body = get(client, "/data/v1/objects/latest.csv?satellite_constellation_name=")
    assert len(read_csv(body)) == int(objects.satellite_constellation_name.isna().sum())


def test_a_list_field_matches_when_its_list_holds_the_value(client, objects):
    label = next(v for vals in objects.mission_category_labels.dropna() for v in vals)
    want = sum(1 for vals in objects.mission_category_labels if isinstance(vals, list) and label in vals)
    resp, body = get(client, f"/data/v1/objects/latest.csv?mission_category_labels={label}")
    assert resp.status_code == 200 and len(read_csv(body)) == want


@pytest.mark.parametrize("query, words", [
    ("constellation=Starlink", '"constellation" is not a filter'),
    ("operational_status=Working", "operational_status has a value it can't take"),
    ("launch_year=nineteen", "launch_year takes whole numbers"),
])
def test_bad_filters_answer_400_in_plain_words(client, query, words):
    for path in (f"/data/v1/objects/latest.csv?{query}", f"/data/v1/objects/latest.json?{query}"):
        resp, body = get(client, path)
        assert resp.status_code == 400 and words in json.loads(body)["error"], path


def test_a_filtered_json_streams_each_objects_two_records(client, objects):
    want = objects[objects.object_type == "DEBRIS"].satcat_id.tolist()
    resp, body = get(client, "/data/v1/objects/latest.json?object_type=DEBRIS")
    got = json.loads(body)
    assert got["count"] == len(want) and got["filters"] == {"object_type": ["DEBRIS"]}
    assert [r["satcat_id"] for r in got["records"]] == sorted(want)
    first = next(r for r in doc("objects")["records"] if r["satcat_id"] == got["records"][0]["satcat_id"])
    assert got["records"][0]["objects"] == first


def test_filters_on_a_dated_copy_say_they_are_not_there_yet(client):
    resp, body = get(client, "/data/v1/objects/daily/2026-12-22.csv?object_type=DEBRIS")
    assert resp.status_code == 400 and "latest copy for now" in json.loads(body)["error"]


def test_a_fleets_list_has_an_api_address(client):
    from app.core.state import get_app_data
    fleets = get_app_data()["data"].get("fleet_pages")
    f = next(f for f in fleets.all() if fleets.has_list(f)) if hasattr(fleets, "all") else None
    if f is None:
        f = next(fl for fl in fleets.fleets if fleets.has_list(fl))
    for ext in ("csv", "json"):
        resp, body = get(client, f"/data/v1/fleets/{f.slug}/satellites.{ext}")
        old, old_body = get(client, f"/fleets/{f.slug}/satellites.{ext}")
        assert resp.status_code == 200 and body == old_body, ext
    resp, body = get(client, "/data/v1/fleets/no-such-fleet/satellites.csv")
    assert resp.status_code == 404


def test_one_satellite_from_a_dated_copy(client, monkeypatch):
    """A day copy is read record by record; the answer cites that copy and never changes."""
    gz = (DATA / "objects.json.gz").read_bytes()
    dgz = (DATA / "object_detail.json.gz").read_bytes()
    rows = {"objects": [{"dataset": "objects", "kind": "day", "date": "2026-12-22", "stamp": "2026-12-22T1518Z",
                         "before_v1": False}],
            "object_detail": [{"dataset": "object_detail", "kind": "day", "date": "2026-12-22",
                               "stamp": "2026-12-22T1518Z", "before_v1": False}]}
    monkeypatch.setattr(data_api, "rows_for", lambda datasets, name, month: rows.get(name, []))
    monkeypatch.setattr(data_api, "open_copy", lambda row, enc: iter([gz if row["dataset"] == "objects" else dgz]))
    first = doc("objects")["records"][3]
    resp, body = get(client, f"/data/v1/objects/{first['satcat_id']}/daily/2026-12-22.json")
    assert resp.status_code == 200 and resp.headers["Cache-Control"] == data_api.IMMUTABLE
    got = json.loads(body)
    assert got["objects"] == first and got["citation_url"].endswith("/data/v1/objects/daily/2026-12-22.json")
    resp, body = get(client, f"/data/v1/objects/{first['satcat_id']}/daily/2026-12-22.csv")
    frame = read_csv(body)
    assert len(frame) == 1 and int(frame.loc[0, "satcat_id"]) == first["satcat_id"]
    resp, body = get(client, "/data/v1/objects/999999999/daily/2026-12-22.json")
    assert resp.status_code == 404
    resp, body = get(client, f"/data/v1/objects/{first['satcat_id']}/daily/2026-11-01.json")
    assert resp.status_code == 404


def test_the_record_store_round_trips_every_record():
    objs, det = doc("objects"), doc("object_detail")
    store = data_select.RecordStore(objs, det["records"])
    details = {r["satcat_id"]: r for r in det["records"]}
    for rec in objs["records"]:
        got = store.get(rec["satcat_id"])
        assert got == (rec, details.get(rec["satcat_id"])), rec["satcat_id"]
    assert store.get(1) is None or store.get(1)[0]["satcat_id"] == 1

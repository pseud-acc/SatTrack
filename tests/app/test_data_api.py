"""Integration tests: the open JSON API under /data/v1 (app/core/data_api.py; D-122).

Copies are written here by hand under a temporary SATTRACK_APP_DATA_DIR/copies/v1 (the bucket's app/copies/v1 layout)
and a data_copies_index is put in service as the app holds a dataset; its records are written independently of the
publish step. A fake S3 client checks that the app asks for the exact object the index names (If-Match, ChecksumMode).
Checked:
  * latest is the same bytes, ETag and encodings as /data/<name>.json; unknown and internal datasets are 404;
  * runs/, daily/ and monthly/ send the copy the index names, immutable, in each encoding, with 304 on the ETag;
  * a run copy older than 7 days answers 410 naming its day copy, whether or not it is still stored;
  * a copy that does not match the index, or is missing, is a 503, never another file;
  * the download cap answers 503 with Retry-After once its slots are taken, and frees them when a body closes;
  * the dataset index, the API index and the schema addresses; the contract accepts the index the tests serve.
"""
import base64
import gzip
import hashlib
import io
import json
from datetime import datetime, timezone

import brotli
import jsonschema
import pytest

from app.core import data_api, state

API = "https://www.sattrackapp.com/data/v1"
NOW = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
CONTRACT = json.loads((data_api.CONTRACTS_DIR / "data_copies_index.schema.json").read_text(encoding="utf-8"))


def write_copy(root, dataset, stamp, store, n=2, etag=True):
    body = json.dumps({"dataset": dataset, "schema": 5, "count": n, "key": "satcat_id",
                       "records": [{"satcat_id": i} for i in range(n)]}).encode()
    br, gz = brotli.compress(body), gzip.compress(body, mtime=0)
    folder = root / "copies" / "v1" / store / dataset
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{stamp}.json.br").write_bytes(br)
    (folder / f"{stamp}.json.gz").write_bytes(gz)
    kind = "day" if store == "kept" else "run"
    record = {"dataset": dataset, "stamp": stamp, "kind": kind, "date": stamp[:10],
              "address": f"{API}/{dataset}/runs/{stamp}.json", "store": store, "before_v1": False, "schema": 5,
              "count": n}
    for enc, data in (("br", br), ("gz", gz)):
        record.update({f"{enc}_sha256": hashlib.sha256(data).hexdigest(), f"{enc}_bytes": len(data),
                       f"{enc}_etag": f'"{hashlib.md5(data).hexdigest()}"' if etag else None})
    return body, br, gz, record


def index_doc(records):
    return {"dataset": "data_copies_index", "schema": 1, "count": len(records),
            "generated_at": "2026-12-24T03:20:00+00:00", "run_id": "run_2026-12-24T031702Z",
            "key": ["dataset", "stamp"], "run_copy_days": 7, "attribution": ["Dated copies of SatTrack's datasets"],
            "caution": None, "records": sorted(records, key=lambda r: (r["dataset"], r["stamp"]))}


def held(doc):
    raw = json.dumps(doc).encode()
    return state._dataset_entry(doc["dataset"], {"gzip": gzip.compress(raw, mtime=0), "br": brotli.compress(raw)})


@pytest.fixture
def serve(client, tmp_path, monkeypatch):
    """Put a copies index in service (restoring the app's data afterwards); returns a function taking records."""
    monkeypatch.setenv("SATTRACK_APP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("SATTRACK_S3_BUCKET", raising=False)
    monkeypatch.setattr(data_api, "now", lambda: NOW)
    data_api.reset()
    saved = state.get_app_data()

    def put(records):
        datasets = {**saved["data"].get("datasets", {})}
        if records is None:
            datasets.pop("data_copies_index", None)
        else:
            doc = index_doc(records)
            jsonschema.Draft202012Validator(CONTRACT).validate(doc)   # what the tests serve keeps the contract
            datasets["data_copies_index"] = held(doc)
        state.set_app_data({**saved, "data": {**saved["data"], "datasets": datasets}})
    yield put
    state.set_app_data(saved)
    data_api.reset()


def test_latest_is_the_same_file_as_the_sites_own_address(client, serve):
    serve(None)
    for enc in ("br", "gzip", "identity"):
        old = client.get("/data/objects.json", headers={"Accept-Encoding": enc})
        new = client.get("/data/v1/objects/latest.json", headers={"Accept-Encoding": enc})
        assert new.status_code == 200 and new.get_data() == old.get_data()
        assert new.headers["ETag"] == old.headers["ETag"] and new.headers["Cache-Control"] == "no-cache"
        assert new.headers["Access-Control-Allow-Origin"] == "*"
        new.close()   # the WSGI server closes every response; the download slot is freed then
    etag = client.get("/data/v1/objects/latest.json", headers={"Accept-Encoding": "br"}).headers["ETag"]
    assert client.get("/data/v1/objects/latest.json", headers={"Accept-Encoding": "br",
                                                               "If-None-Match": etag}).status_code == 304


@pytest.mark.parametrize("name", ["search", "home_globe", "data_copies_index", "nothing", "Objects"])
def test_internal_or_unknown_datasets_are_404(client, serve, name):
    serve([])
    assert client.get(f"/data/v1/{name}/latest.json").status_code == 404
    assert client.get(f"/data/v1/{name}/index.json").status_code == 404


def test_a_day_copy_is_sent_at_its_run_daily_and_monthly_addresses(client, serve, tmp_path):
    body, br, gz, rec = write_copy(tmp_path, "objects", "2026-12-01T0317Z", "kept")
    serve([rec])
    for path in ("runs/2026-12-01T0317Z", "daily/2026-12-01", "monthly/2026-12"):
        resp = client.get(f"/data/v1/objects/{path}.json", headers={"Accept-Encoding": "br, gzip"})
        assert resp.status_code == 200 and resp.get_data() == br and resp.headers["Content-Encoding"] == "br"
        assert resp.headers["Cache-Control"] == "public, max-age=31536000, immutable"
        assert resp.headers["ETag"] == f'"{hashlib.sha256(br).hexdigest()}"'
        assert resp.headers["Content-Length"] == str(len(br))
        resp.close()
    resp = client.get("/data/v1/objects/daily/2026-12-01.json", headers={"Accept-Encoding": "gzip"})
    assert resp.get_data() == gz and resp.headers["Content-Encoding"] == "gzip"
    resp = client.get("/data/v1/objects/daily/2026-12-01.json", headers={"Accept-Encoding": "identity"})
    assert resp.get_data() == body and "Content-Encoding" not in resp.headers
    resp = client.get("/data/v1/objects/daily/2026-12-01.json",
                      headers={"Accept-Encoding": "br", "If-None-Match": f'"{hashlib.sha256(br).hexdigest()}"'})
    assert resp.status_code == 304


def test_monthly_is_the_first_day_copy_of_the_month(client, serve, tmp_path):
    *_, first = write_copy(tmp_path, "objects", "2026-12-02T0317Z", "kept")
    _, br2, _, second = write_copy(tmp_path, "objects", "2026-12-03T0317Z", "kept", n=5)
    _, br3, _, before = write_copy(tmp_path, "objects", "2026-12-01T0917Z", "kept", n=7)
    before.update(before_v1=True, address=f"{API}/objects/daily/2026-12-01.json")
    serve([first, second, before])
    resp = client.get("/data/v1/objects/monthly/2026-12.json", headers={"Accept-Encoding": "br"})
    assert resp.get_data() == br3                                         # a "before v1" day copy counts
    resp = client.get("/data/v1/objects/runs/2026-12-01T0917Z.json")      # no run address: gone, its day named
    assert resp.status_code == 410 and resp.json["daily"] == f"{API}/objects/daily/2026-12-01.json"
    assert client.get("/data/v1/objects/monthly/2026-11.json").status_code == 404


def test_a_recent_run_copy_is_served_and_an_old_one_is_gone_with_its_day_copy_named(client, serve, tmp_path):
    _, br, _, recent = write_copy(tmp_path, "objects", "2026-12-23T0917Z", "runs")
    *_, old = write_copy(tmp_path, "objects", "2026-12-10T0917Z", "runs")   # still stored and listed: 14 days old
    *_, day = write_copy(tmp_path, "objects", "2026-12-10T0317Z", "kept")
    serve([recent, old, day])
    assert client.get("/data/v1/objects/runs/2026-12-23T0917Z.json",
                      headers={"Accept-Encoding": "br"}).get_data() == br
    resp = client.get("/data/v1/objects/runs/2026-12-10T0917Z.json")
    assert resp.status_code == 410 and resp.json["daily"] == f"{API}/objects/daily/2026-12-10.json"
    resp = client.get("/data/v1/objects/runs/2026-12-10T1517Z.json")       # expired and dropped from the index
    assert resp.status_code == 410 and resp.json["daily"] == f"{API}/objects/daily/2026-12-10.json"
    assert client.get("/data/v1/objects/runs/2026-12-10T0317Z.json").status_code == 200   # the kept run stays
    assert client.get("/data/v1/objects/runs/2026-12-23T1517Z.json").status_code == 404   # never existed
    assert client.get("/data/v1/objects/runs/2026-11-01T1517Z.json").status_code == 404   # no day copy to name
    assert client.get("/data/v1/objects/runs/2026-12-23T9917Z.json").status_code == 404   # not a time


def test_a_copy_that_does_not_match_the_index_is_503(client, serve, tmp_path):
    *_, rec = write_copy(tmp_path, "objects", "2026-12-01T0317Z", "kept")
    (tmp_path / "copies/v1/kept/objects/2026-12-01T0317Z.json.br").write_bytes(b"other bytes")
    (tmp_path / "copies/v1/kept/objects/2026-12-01T0317Z.json.gz").unlink()
    serve([rec])
    for enc in ("br", "gzip"):
        resp = client.get("/data/v1/objects/daily/2026-12-01.json", headers={"Accept-Encoding": enc})
        assert resp.status_code == 503 and resp.headers["Retry-After"] == "60"


class FakeS3:
    """get_object honouring IfMatch, returning the stored checksum (ChecksumMode) and the body as a stream."""

    def __init__(self, objects):
        self.objects, self.calls = objects, []

    def get_object(self, Bucket, Key, ChecksumMode=None, IfMatch=None):
        self.calls.append({"Key": Key, "IfMatch": IfMatch, "ChecksumMode": ChecksumMode})
        data, etag, checksum = self.objects[Key]
        if IfMatch is not None and IfMatch != etag:
            raise RuntimeError("PreconditionFailed")

        class Body(io.BytesIO):
            def iter_chunks(self, size):
                return iter(lambda: self.read(size), b"")
        return {"Body": Body(data), "ContentLength": len(data), "ETag": etag,
                "ChecksumSHA256": checksum if ChecksumMode == "ENABLED" else None}


def test_from_s3_the_app_asks_for_the_exact_object_and_checks_its_stored_sha256(client, serve, tmp_path, monkeypatch):
    _, br, gz, rec = write_copy(tmp_path, "objects", "2026-12-01T0317Z", "kept")
    serve([rec])
    key = "app/copies/v1/kept/objects/2026-12-01T0317Z.json.br"
    b64 = base64.b64encode(hashlib.sha256(br).digest()).decode()
    fake = FakeS3({key: (br, rec["br_etag"], b64)})
    monkeypatch.setenv("SATTRACK_S3_BUCKET", "bucket")
    monkeypatch.setitem(data_api._state, "client", fake)
    resp = client.get("/data/v1/objects/daily/2026-12-01.json", headers={"Accept-Encoding": "br"})
    assert resp.status_code == 200 and resp.get_data() == br
    assert fake.calls[-1] == {"Key": key, "IfMatch": rec["br_etag"], "ChecksumMode": "ENABLED"}
    fake.objects[key] = (b"replaced", '"other"', b64)                       # overwritten: If-Match refuses it
    assert client.get("/data/v1/objects/daily/2026-12-01.json", headers={"Accept-Encoding": "br"}).status_code == 503
    fake.objects[key] = (br, rec["br_etag"], base64.b64encode(b"x" * 32).decode())   # stored checksum differs
    assert client.get("/data/v1/objects/daily/2026-12-01.json", headers={"Accept-Encoding": "br"}).status_code == 503


def test_without_an_etag_the_stored_sha256_alone_decides(client, serve, tmp_path, monkeypatch):
    _, br, _, rec = write_copy(tmp_path, "objects", "2026-12-01T0317Z", "kept", etag=False)
    serve([rec])
    key = "app/copies/v1/kept/objects/2026-12-01T0317Z.json.br"
    fake = FakeS3({key: (br, '"e"', None)})
    monkeypatch.setenv("SATTRACK_S3_BUCKET", "bucket")
    monkeypatch.setitem(data_api._state, "client", fake)
    assert client.get("/data/v1/objects/daily/2026-12-01.json", headers={"Accept-Encoding": "br"}).status_code == 503
    fake.objects[key] = (br, '"e"', base64.b64encode(hashlib.sha256(br).digest()).decode())
    resp = client.get("/data/v1/objects/daily/2026-12-01.json", headers={"Accept-Encoding": "br"})
    assert resp.status_code == 200 and fake.calls[-1]["IfMatch"] is None


def test_the_download_cap_answers_503_and_frees_its_slots(client, serve, tmp_path, monkeypatch):
    monkeypatch.setenv("SATTRACK_API_DOWNLOADS", "1")
    *_, rec = write_copy(tmp_path, "objects", "2026-12-01T0317Z", "kept")
    serve([rec])
    data_api.reset()                                                        # reads the cap
    held_slot = data_api._state["slots"]
    assert held_slot.acquire(blocking=False)                                # another download holds the only slot
    resp = client.get("/data/v1/objects/daily/2026-12-01.json", headers={"Accept-Encoding": "br"})
    assert resp.status_code == 503 and resp.headers["Retry-After"] == "30"
    assert client.get("/data/v1/objects/latest.json", headers={"Accept-Encoding": "br"}).status_code == 503
    assert client.get("/data/v1/objects/index.json").status_code == 200    # small documents are never capped
    held_slot.release()
    for _ in range(3):                                                      # each body frees its slot when it closes
        resp = client.get("/data/v1/objects/daily/2026-12-01.json", headers={"Accept-Encoding": "br"})
        assert resp.status_code == 200
        resp.close()


def test_the_dataset_index_lists_live_copies_newest_first_without_storage_details(client, serve, tmp_path):
    *_, a = write_copy(tmp_path, "objects", "2026-12-22T0317Z", "kept")
    *_, b = write_copy(tmp_path, "objects", "2026-12-22T0917Z", "runs")
    serve([a, b])
    doc = client.get("/data/v1/objects/index.json").json
    assert doc["dataset"] == "objects" and doc["count"] == 2 and doc["run_copy_days"] == 7
    assert [c["stamp"] for c in doc["copies"]] == ["2026-12-22T0917Z", "2026-12-22T0317Z"]
    assert set(doc["copies"][0]) == set(data_api.PUBLIC_FIELDS)            # no store, no ETag
    assert client.get("/data/v1/reentries_recent/index.json").json["copies"] == []


def test_the_api_index_lists_every_dataset_with_its_links(client, serve, tmp_path):
    *_, a = write_copy(tmp_path, "objects", "2026-12-22T0317Z", "kept")
    serve([a])
    doc = client.get("/data/v1/index.json").json
    names = [d["dataset"] for d in doc["datasets"]]
    assert "objects" in names and not {"search", "home_globe", "data_copies_index"} & set(names)
    obj = next(d for d in doc["datasets"] if d["dataset"] == "objects")
    assert obj["latest"] == f"{API}/objects/latest.json" and obj["copies"] == f"{API}/objects/index.json"
    assert obj["copies_live"] == 1 and obj["count"] > 0 and obj["schema"] == 5
    assert obj["schema_url"] == f"{API}/objects/schema/5.json"
    assert any("Space-Track" in a for a in obj["attribution"])
    assert doc["addresses"]["daily"] == "/data/v1/{dataset}/daily/{YYYY-MM-DD}.json"


def test_the_schema_address_serves_the_current_contract_only(client, serve):
    serve([])
    resp = client.get("/data/v1/objects/schema/5.json")
    assert resp.status_code == 200 and resp.json["properties"]["dataset"]["const"] == "objects"
    assert client.get("/data/v1/objects/schema/4.json").status_code == 404


def test_robots_keeps_crawlers_off_the_dated_copies(client):
    text = client.get("/robots.txt").get_data(as_text=True)
    assert "Disallow: /data/v1/*/runs/" in text and "Disallow: /data/v1/*/daily/" in text

"""Integration tests: orbit history and recent manoeuvres routes (app/core/orbit_history.py; D-102, D-106).

The files are written here by hand (independent of the pipeline's writer): an index, one object's frozen file, its
recent block and a recent-manoeuvres file, under a temporary SATTRACK_APP_DATA_DIR/history. Checked:
  * held back: both routes answer 404 unless SATTRACK_ORBIT_CHANGES=1;
  * the joined document: frozen days then the recent block's later days (no repeat), the frozen manoeuvres plus a
    recent one after `frozen_through`, credits merged; it matches app/contracts/orbit_history.schema.json;
  * an object with no files gets 404 with a short JSON message; an unreadable bucket gets 503, never 500;
  * ETag revalidation (304); the recent-manoeuvres file is sent exactly as published (Brotli or gzip);
  * the cache stays under its byte cap, and a new build (index) is picked up without a restart.
"""
import gzip
import json

import brotli
import pytest

from _support import REPO_ROOT
from app.core import orbit_history as oh

SID = 25544
CREDIT = "Orbital data: USSPACECOM via Space-Track.org"
SC_CREDIT = "2026 element sets: USSPACECOM via Space-Track.org, retrieved through the IAU CPS SatHub SatChecker"
CAUTION = "Public element sets must not be used for conjunction (collision) assessment."


def days(dates, h0):
    return {"day": dates, "mean_height_km": [h0 + i for i in range(len(dates))],
            "min_perigee_km": [h0 - 5 + i for i in range(len(dates))],
            "max_apogee_km": [h0 + 5 + i for i in range(len(dates))],
            "mean_inclination_deg": [51.6] * len(dates), "sets": [2] * len(dates)}


EVENT_OLD = {"window_start": "2026-11-09T00:00:00Z", "window_end": "2026-11-10T12:00:00Z",
             "orbit_class": "LEO < 650 km", "height_change_km": 1.6, "size_uncertainty_km": 0.004,
             "inclination_change_deg": 0.0, "height_before_km": 415.0, "height_after_km": 416.6, "trigger": "height"}
EVENT_NEW = dict(EVENT_OLD, window_start="2026-12-04T00:00:00Z", window_end="2026-12-05T06:00:00Z",
                 height_change_km=2.1, height_before_km=416.0, height_after_km=418.1)


def write_history(root, generated_at="2026-12-09T06:00:00Z", h0=410.0):
    h = root / "history"
    (h / "frozen").mkdir(parents=True, exist_ok=True)
    (h / "recent").mkdir(parents=True, exist_ok=True)
    frozen = {"dataset": "orbit_history_frozen", "schema": 1, "satcat_id": SID, "through": "2026-11-30",
              "generated_at": generated_at, "thresholds_version": "0123456789ab", "attribution": [CREDIT, SC_CREDIT],
              "caution": CAUTION, "days": days(["2026-11-29", "2026-11-30"], h0), "manoeuvres": [EVENT_OLD]}
    (h / "frozen" / f"{SID}.json.br").write_bytes(brotli.compress(json.dumps(frozen).encode()))
    block = {"dataset": "orbit_history_recent", "schema": 1, "block": SID % 128, "after": "2026-11-30",
             "generated_at": generated_at, "attribution": [CREDIT], "caution": CAUTION,
             "objects": {str(SID): days(["2026-11-30", "2026-12-01", "2026-12-02"], h0 + 100)}}
    (h / "recent" / f"{SID % 128}.json.br").write_bytes(brotli.compress(json.dumps(block).encode()))
    rm = {"dataset": "recent_manoeuvres", "schema": 1, "count": 1, "generated_at": generated_at, "run_id": "r",
          "key": ["satcat_id", "window_end"], "window_days": 30, "thresholds_version": "0123456789ab", "bands": [],
          "method": "m", "attribution": [CREDIT], "caution": CAUTION,
          "records": [dict(EVENT_NEW, satcat_id=SID, object_name="ISS (ZARYA)", operator_group_name="NASA",
                           owner_country="ISS")]}
    body = json.dumps(rm).encode()
    (h / "recent_manoeuvres.json.br").write_bytes(brotli.compress(body))
    (h / "recent_manoeuvres.json.gz").write_bytes(gzip.compress(body, mtime=0))
    (h / "index.json").write_text(json.dumps({"schema": 1, "generated_at": generated_at,
                                              "frozen_through": "2026-11-30", "thresholds_version": "0123456789ab"}))
    return h


@pytest.fixture
def history(tmp_path, monkeypatch):
    write_history(tmp_path)
    monkeypatch.setenv("SATTRACK_APP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("SATTRACK_S3_BUCKET", raising=False)
    monkeypatch.setenv(oh.FLAG, "1")
    oh.reset()
    yield tmp_path
    oh.reset()


def test_routes_are_held_back_without_the_flag(client, history, monkeypatch):
    monkeypatch.delenv(oh.FLAG)
    assert client.get(f"/data/history/{SID}.json").status_code == 404
    assert client.get("/data/recent_manoeuvres.json", headers={"Accept-Encoding": "br"}).status_code == 404


def test_history_joins_frozen_and_recent_days_and_manoeuvres(client, history):
    r = client.get(f"/data/history/{SID}.json")
    assert r.status_code == 200 and r.headers["Content-Type"].startswith("application/json")
    doc = json.loads(r.data)
    assert doc["days"]["day"] == ["2026-11-29", "2026-11-30", "2026-12-01", "2026-12-02"]   # 30 Nov once, frozen's
    assert doc["days"]["mean_height_km"] == [410.0, 411.0, 511.0, 512.0]
    assert [m["window_end"] for m in doc["manoeuvres"]] == ["2026-11-10T12:00:00Z", "2026-12-05T06:00:00Z"]
    assert doc["attribution"] == [CREDIT, SC_CREDIT] and doc["caution"] == CAUTION
    assert doc["frozen_through"] == "2026-11-30"


def test_history_matches_its_contract(client, history):
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((REPO_ROOT / "app" / "contracts" / "orbit_history.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(json.loads(client.get(f"/data/history/{SID}.json").data))


def test_no_history_is_a_clean_404(client, history):
    r = client.get("/data/history/99999.json")
    assert r.status_code == 404 and json.loads(r.data) == {"error": "no history for this object"}


def test_unreadable_bucket_is_503_not_500(client, history, monkeypatch):
    def boom(self, rel):
        raise oh.Unavailable("EndpointConnectionError")
    monkeypatch.setattr(oh._Source, "read", boom)
    oh.reset()
    r = client.get(f"/data/history/{SID}.json")
    assert r.status_code == 503 and r.headers["Retry-After"] == "60"
    assert client.get("/data/recent_manoeuvres.json", headers={"Accept-Encoding": "br"}).status_code == 503


def test_etag_revalidation(client, history):
    first = client.get(f"/data/history/{SID}.json")
    again = client.get(f"/data/history/{SID}.json", headers={"If-None-Match": first.headers["ETag"]})
    assert again.status_code == 304 and again.data == b""


def test_recent_manoeuvres_sent_as_published(client, history):
    br = client.get("/data/recent_manoeuvres.json", headers={"Accept-Encoding": "gzip, br"})
    assert br.status_code == 200 and br.headers["Content-Encoding"] == "br"
    assert br.data == (history / "history" / "recent_manoeuvres.json.br").read_bytes()
    gz = client.get("/data/recent_manoeuvres.json", headers={"Accept-Encoding": "gzip"})
    assert gz.headers["Content-Encoding"] == "gzip"
    assert json.loads(gzip.decompress(gz.data))["records"][0]["satcat_id"] == SID
    plain = client.get("/data/recent_manoeuvres.json", headers={"Accept-Encoding": "identity"})
    assert "Content-Encoding" not in plain.headers and json.loads(plain.data)["count"] == 1


def test_a_new_build_is_picked_up_without_a_restart(client, history, monkeypatch):
    assert json.loads(client.get(f"/data/history/{SID}.json").data)["days"]["mean_height_km"][0] == 410.0
    write_history(history, generated_at="2026-12-09T12:00:00Z", h0=420.0)
    monkeypatch.setattr(oh, "INDEX_TTL_S", 0)
    doc = json.loads(client.get(f"/data/history/{SID}.json").data)
    assert doc["generated_at"] == "2026-12-09T12:00:00Z"
    assert doc["days"]["mean_height_km"] == [410.0, 411.0, 521.0, 522.0]   # new recent block; frozen stays cached


def test_cache_stays_under_its_cap():
    cache = oh._Cache(cap=100)
    for i in range(10):
        cache.put(("s", str(i)), b"x" * 30)
    assert cache.size <= 100 and len(cache.items) == 3
    assert cache.get(("s", "9")) == (True, b"x" * 30) and cache.get(("s", "0")) == (False, None)
    cache.put(("s", "big"), b"x" * 101)   # larger than the cap: not kept
    assert cache.get(("s", "big")) == (False, None)
    cache.put(("s", "missing"), None)     # a missing file is remembered at no cost
    assert cache.get(("s", "missing")) == (True, None)
    assert oh.CACHE_BYTES == 8 * 1024 * 1024

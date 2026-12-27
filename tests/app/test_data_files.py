"""Integration tests: the browser data files (app/core/data_files.py; docs/app-data-contract.md; D-010, D-012).

The app serves each dataset the pipeline published exactly as compressed (Brotli, else gzip, else decompressed),
with an ETag for revalidation. Data: tests/app_data/objects.json.{br,gz}, a 384-record cut of the 21 Nov export.
The slow-client behaviour of the threaded workers is checked against the real Procfile in CI's Heroku build check.
"""
import gzip
import json
import math
import re
from pathlib import Path

import brotli
import pytest

from _support import APP_DATA_DIR, REPO_ROOT

URL = "/data/objects.json"


@pytest.fixture(scope="module")
def sample_objects():
    """The sample dataset, decoded from the committed gzip copy (independent of the app's code)."""
    return json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))


def test_brotli_when_accepted(client, sample_objects):
    r = client.get(URL, headers={"Accept-Encoding": "gzip, deflate, br"})
    assert r.status_code == 200 and r.headers["Content-Encoding"] == "br"
    assert r.headers["Content-Type"].startswith("application/json")
    assert r.data == (APP_DATA_DIR / "objects.json.br").read_bytes()          # sent as published, not recompressed
    assert json.loads(brotli.decompress(r.data)) == sample_objects


def test_gzip_when_brotli_is_not_accepted(client, sample_objects):
    r = client.get(URL, headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and r.headers["Content-Encoding"] == "gzip"
    assert json.loads(gzip.decompress(r.data)) == sample_objects


def test_uncompressed_when_nothing_is_accepted(client, sample_objects):
    r = client.get(URL, headers={"Accept-Encoding": "identity"})
    assert r.status_code == 200 and "Content-Encoding" not in r.headers
    assert json.loads(r.data) == sample_objects


def test_etag_revalidation_returns_304(client):
    """A browser that already has this run's file downloads nothing; the ETag differs per encoding."""
    first = client.get(URL, headers={"Accept-Encoding": "br"})
    etag = first.headers["ETag"]
    again = client.get(URL, headers={"Accept-Encoding": "br", "If-None-Match": etag})
    assert again.status_code == 304 and again.data == b"" and again.headers["ETag"] == etag
    gz = client.get(URL, headers={"Accept-Encoding": "gzip", "If-None-Match": etag})
    assert gz.status_code == 200 and gz.headers["ETag"] != etag


@pytest.mark.parametrize("validator", ["W/{etag}", "*", '"other", {etag}'])   # {etag} is the quoted header value
def test_if_none_match_uses_weak_comparison(client, validator):
    """RFC 9110 13.1.2 (Copilot review on #58): a weak validator for the current ETag, or '*', also gets 304."""
    etag = client.get(URL, headers={"Accept-Encoding": "br"}).headers["ETag"]
    r = client.get(URL, headers={"Accept-Encoding": "br", "If-None-Match": validator.format(etag=etag)})
    assert r.status_code == 304 and r.data == b""


def test_a_different_etag_gets_the_file(client):
    r = client.get(URL, headers={"Accept-Encoding": "br", "If-None-Match": '"not-this-run"'})
    assert r.status_code == 200 and len(r.data) > 0


@pytest.mark.parametrize("header", ["br;q=0, gzip;q=0, identity;q=0", "*;q=0", "gzip;q=0, identity;q=0"])
def test_406_when_every_representation_is_refused(client, header):
    """RFC 9110 12.5.3 (Copilot review on #58): refusing br, gzip and identity gets 406, not an uncompressed body."""
    r = client.get(URL, headers={"Accept-Encoding": header})
    assert r.status_code == 406 and "Content-Encoding" not in r.headers


def test_identity_304_does_not_decompress(client, monkeypatch):
    """Copilot review on #58: revalidating the uncompressed copy must not expand the ~24 MB file just to send 304."""
    first = client.get(URL, headers={"Accept-Encoding": "identity"})
    import app.core.data_files as data_files
    def no_decompress(_):
        raise AssertionError("decompressed for a 304")
    monkeypatch.setattr(data_files, "_inflate", no_decompress)
    again = client.get(URL, headers={"Accept-Encoding": "identity", "If-None-Match": first.headers["ETag"]})
    assert again.status_code == 304 and again.headers["ETag"] == first.headers["ETag"]


def test_dev_server_serves_the_data_routes():
    """Copilot review on #58: run_app_dev.py (the documented local entry point) registers /data/<name>.json too.
    Imported in a fresh interpreter, as `python run_app_dev.py` would, so it doesn't share Dash state with run_app.
    The body is checked, not just the status: Dash answers any unknown path with its page HTML (200, and Brotli via
    flask-compress), so '200 br' alone would pass without the route."""
    import os
    import subprocess
    import sys
    code = ("import json, brotli, run_app_dev\n"
            "r = run_app_dev.server.test_client().get('/data/objects.json', headers={'Accept-Encoding': 'br'})\n"
            "print(r.status_code, r.headers.get('Content-Encoding'), json.loads(brotli.decompress(r.data))['dataset'])\n")
    env = {**os.environ, "SATTRACK_APP_DATA_DIR": str(APP_DATA_DIR)}
    out = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT, env=env, capture_output=True, text=True,
                         timeout=300)
    assert out.returncode == 0, out.stderr[-2000:]
    assert out.stdout.strip().splitlines()[-1] == "200 br objects"


def test_cache_headers(client):
    r = client.get(URL, headers={"Accept-Encoding": "br"})
    assert r.headers["Cache-Control"] == "no-cache"        # always revalidate, so new data shows after a run
    assert "Accept-Encoding" in r.headers["Vary"]


def test_unknown_dataset_is_404(client):
    assert client.get("/data/not_a_dataset.json").status_code == 404


def test_the_sample_follows_the_contract(sample_objects):
    """The committed sample has the envelope and keeps every object type (D-011). The pipeline validates the full
    JSON Schema; here the parts the app relies on are checked without the pipeline's validator."""
    d = sample_objects
    assert d["dataset"] == "objects" and d["schema"] == 6 and d["key"] == "satcat_id"   # 2: D-047; 3: D-067; 4: D-073; 5: D-084; 6: D-120
    assert d["count"] == len(d["records"])
    ids = [r["satcat_id"] for r in d["records"]]
    assert ids == sorted(set(ids))
    assert {r["object_type"] for r in d["records"]} == {"PAYLOAD", "ROCKET BODY", "DEBRIS", "UNKNOWN"}
    schema = json.loads((REPO_ROOT / "app" / "contracts" / "objects.schema.json").read_text(encoding="utf-8"))
    required = schema["$defs"]["record"]["required"]
    assert all(list(r) == required for r in d["records"])                      # same fields, same order
    assert all(isinstance(r["mission_category_labels"], list) for r in d["records"])
    assert all(isinstance(r["satellite_system_names"], list) for r in d["records"])


def test_the_sample_carries_size_and_estimated_brightness(sample_objects):
    """D-084 (schema 5): GCAT's sizes, and a standard magnitude wherever GCAT gives a Length and Diameter, matching the
    published diffuse-sphere formula worked out here (Sun -26.74, albedo 0.175, phase function 2/(3 pi^2) at 90
    degrees, range 1e6 m); null otherwise, never guessed."""
    records = sample_objects["records"]
    # GCAT's 0 m (no size) is published as null: shown as unknown (owner, 7 Dec 2026: "Show as unknown")
    assert all(r[f] is None or r[f] > 0 for r in records for f in ("length_m", "diameter_m", "span_m"))
    detail = json.loads(gzip.decompress((APP_DATA_DIR / "object_detail.json.gz").read_bytes()))["records"]
    assert all(r["span_m"] is None or r["span_m"] > 0 for r in detail)
    checked = 0
    for r in records:
        length, diameter = r["length_m"], r["diameter_m"]
        if length and diameter and length > 0 and diameter > 0:
            area = length * diameter
            expected = -26.74 - 2.5 * math.log10(0.175 * area * 2 / (3 * math.pi ** 2)) + 5 * math.log10(1e6)
            assert abs(r["estimated_standard_magnitude"] - expected) <= 0.051, r["satcat_id"]
            checked += 1
        else:
            assert r["estimated_standard_magnitude"] is None, r["satcat_id"]
    assert checked > len(records) // 2
    assert any(r["estimated_standard_magnitude"] is None for r in records)   # e.g. debris and UNKNOWN objects


def test_the_detail_sample_follows_the_contract_and_is_served(client, sample_objects):
    """object_detail (roadmap 3.4, D-054): the committed sample is a cut of a real export for the objects sample's
    satcat_ids (objects that left the GP feed since have no record), every record with the contract's fields in
    order, and the app serves it like any dataset."""
    d = json.loads(gzip.decompress((APP_DATA_DIR / "object_detail.json.gz").read_bytes()))
    assert d["dataset"] == "object_detail" and d["schema"] == 2 and d["key"] == "satcat_id"
    assert d["count"] == len(d["records"]) > 0
    ids = [r["satcat_id"] for r in d["records"]]
    assert ids == sorted(set(ids)) and set(ids) <= {r["satcat_id"] for r in sample_objects["records"]}
    schema = json.loads((REPO_ROOT / "app" / "contracts" / "object_detail.schema.json").read_text(encoding="utf-8"))
    required = schema["$defs"]["record"]["required"]
    assert all(list(r) == required for r in d["records"])
    assert all(isinstance(r[k], list) for r in d["records"] for k in required if k.endswith(("_names", "_codes")))
    r = client.get("/data/object_detail.json", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and json.loads(gzip.decompress(r.data)) == d


def test_the_full_history_sample_follows_the_contract_and_is_served(client):
    """satellite_lifecycle, "Full history" (D-086 decision 4): the committed sample is a cut of a real export, every
    record valid under the contract with its fields in the contract's order, and the app serves it in all three
    encodings like any dataset, the uncompressed one streamed from the gzip copy."""
    import jsonschema
    gz_body = (APP_DATA_DIR / "satellite_lifecycle.json.gz").read_bytes()
    d = json.loads(gzip.decompress(gz_body))
    schema = json.loads((REPO_ROOT / "app" / "contracts" / "satellite_lifecycle.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(d)
    assert d["dataset"] == "satellite_lifecycle" and d["key"] == "jcat" and d["count"] == len(d["records"]) > 0
    assert all(list(r) == schema["$defs"]["record"]["required"] for r in d["records"])
    assert {r["orbit_end_kind"] for r in d["records"]} == {"in_orbit", "lost", "came_down_to_earth", "other_end"}
    br = client.get("/data/satellite_lifecycle.json", headers={"Accept-Encoding": "br"})
    assert br.status_code == 200 and br.data == (APP_DATA_DIR / "satellite_lifecycle.json.br").read_bytes()
    gz = client.get("/data/satellite_lifecycle.json", headers={"Accept-Encoding": "gzip"})
    assert gz.status_code == 200 and gz.data == gz_body
    plain = client.get("/data/satellite_lifecycle.json", headers={"Accept-Encoding": "identity"})
    assert plain.status_code == 200 and plain.is_streamed and "Content-Encoding" not in plain.headers
    assert json.loads(plain.data) == d


def test_the_full_history_csv_zip_is_served_as_an_attachment(client):
    """satellite_lifecycle.csv.zip (the owner, 23 Dec 2026): the same records as the JSON sample, as a CSV with one
    definition per column, sent exactly as published, as a download, with an ETag for revalidation."""
    import csv as csv_module
    import io
    import zipfile
    body = (APP_DATA_DIR / "satellite_lifecycle.csv.zip").read_bytes()
    r = client.get("/data/satellite_lifecycle.csv.zip")
    assert r.status_code == 200 and r.data == body and r.headers["Content-Type"] == "application/zip"
    assert r.headers["Content-Disposition"] == 'attachment; filename="satellite_lifecycle.csv.zip"'
    again = client.get("/data/satellite_lifecycle.csv.zip", headers={"If-None-Match": r.headers["ETag"]})
    assert again.status_code == 304
    doc = json.loads(gzip.decompress((APP_DATA_DIR / "satellite_lifecycle.json.gz").read_bytes()))
    with zipfile.ZipFile(io.BytesIO(r.data)) as zf:
        rows = list(csv_module.reader(io.StringIO(zf.read("satellite_lifecycle.csv").decode("utf-8"))))
        definitions = list(csv_module.DictReader(io.StringIO(zf.read("satellite_lifecycle_definitions.csv").decode())))
    assert rows[0] == list(doc["records"][0]) and [r[0] for r in rows[1:]] == [r["jcat"] for r in doc["records"]]
    assert [d["column"] for d in definitions] == rows[0]
    assert client.get("/data/objects.csv.zip").status_code == 404          # only datasets the pipeline zips


def test_the_fleet_daily_sample_follows_the_contract():
    jsonschema = pytest.importorskip("jsonschema")
    d = json.loads(gzip.decompress((APP_DATA_DIR / "fleet_daily.json.gz").read_bytes()))
    schema = json.loads((REPO_ROOT / "app" / "contracts" / "fleet_daily.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(d, schema)
    keys = [(r["fleet_kind"], r["fleet_name"], r["date"]) for r in d["records"]]
    assert len(set(keys)) == len(keys) == d["count"]
    assert all(0 <= r["working"] <= r["in_orbit"] <= r["launched_total"] - r["came_down_total"] for r in d["records"])


def test_the_fleet_yearly_sample_follows_the_contract_and_is_served(client):
    import jsonschema
    d = json.loads(gzip.decompress((APP_DATA_DIR / "fleet_yearly.json.gz").read_bytes()))
    schema = json.loads((REPO_ROOT / "app" / "contracts" / "fleet_yearly.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(d)
    assert {r["fleet_kind"] for r in d["records"]} == {"constellation", "satellite_system", "current_operator",
                                                      "launch_operator"}
    r = client.get("/data/fleet_yearly.json", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and json.loads(gzip.decompress(r.data)) == d


def test_the_debris_breakups_sample_follows_the_contract_and_is_served(client):
    """debris_breakups (D-125): the whole dataset of a real export, both copies the same, the largest break-ups the
    Space junk page names among its records, and served like any dataset."""
    import brotli
    import jsonschema
    gz = gzip.decompress((APP_DATA_DIR / "debris_breakups.json.gz").read_bytes())
    assert brotli.decompress((APP_DATA_DIR / "debris_breakups.json.br").read_bytes()) == gz
    d = json.loads(gz)
    schema = json.loads((REPO_ROOT / "app" / "contracts" / "debris_breakups.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(d)
    keys = [(r["launch_cospar_id"], r["separation_year"]) for r in d["records"]]
    assert keys == sorted(set(keys)) and d["count"] == len(keys)
    largest = sorted(d["records"], key=lambda r: -r["debris_pieces"])[:7]
    assert [r["parent_name"] for r in largest] == ["Feng Yun 1C", "Kosmos-1408", "Kosmos-2251", "CZ-6A Y2 Stage 2",
                                                   "Pegasus F05 Stage 4", "CZ-6A Y21 Stage 2", "Iridium 33"]
    r = client.get("/data/debris_breakups.json", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and json.loads(gzip.decompress(r.data)) == d


def test_uncompressed_is_sent_in_chunks_not_decompressed_whole(monkeypatch):
    """The uncompressed copy of a large dataset is decompressed as it is sent, a chunk at a time."""
    from app.core import data_files
    body = json.dumps({"records": list(range(200_000))}).encode()
    monkeypatch.setattr(data_files, "INFLATE_CHUNK", 1000)
    pieces = list(data_files._inflate(gzip.compress(body, mtime=0)))
    assert b"".join(pieces) == body and len(pieces) > 10 and max(map(len, pieces)) < len(body) / 10


@pytest.mark.parametrize("header, available, expected", [
    ("gzip, deflate, br", {"br", "gzip"}, "br"),
    ("br;q=0, gzip", {"br", "gzip"}, "gzip"),
    ("gzip;q=1, br;q=0.5", {"br", "gzip"}, "gzip"),           # the client's preference wins
    ("gzip;q=0", {"br", "gzip"}, "identity"),                 # identity unlisted: acceptable
    ("*", {"br", "gzip"}, "br"),
    ("br", {"gzip"}, "identity"),
    ("", {"br", "gzip"}, "identity"),                         # empty: no coding wanted
    (None, {"br", "gzip"}, "identity"),                       # no header
    ("identity", {"br", "gzip"}, "identity"),
    ("br;q=0, gzip;q=0, identity;q=0", {"br", "gzip"}, None),  # nothing acceptable: 406
    ("*;q=0", {"br", "gzip"}, None),
    ("*;q=0, identity", {"br", "gzip"}, "identity"),
    ("gzip;q=abc", {"br", "gzip"}, "identity"),               # malformed q counts as 0
    ("identity;q=1, gzip;q=0.1", {"br", "gzip"}, "identity"),  # listed identity competes on its rating (Copilot)
    ("identity;q=0.5, gzip", {"br", "gzip"}, "gzip"),
    ("identity, gzip", {"br", "gzip"}, "gzip"),               # tie: compressed first
])
def test_choose_encoding(header, available, expected):
    from app.core.data_files import choose_encoding
    assert choose_encoding(header, available) == expected


def test_a_data_folder_without_datasets_still_loads(tmp_path):
    """An older export (CSVs only) loads with no datasets: the app works and /data/... returns 404."""
    from app.core.state import read_app_csvs_from_dir
    for name in ("satcat_tle.csv", "last_data_update.csv"):
        (tmp_path / name).write_bytes((APP_DATA_DIR / name).read_bytes())
    satcat, metadata, datasets = read_app_csvs_from_dir(str(tmp_path))
    assert len(satcat) > 0 and datasets == {}


def test_a_dataset_the_app_does_not_use_yet_is_loaded_and_served(tmp_path, monkeypatch):
    """The pipeline published the re-entry datasets (D-064) before any page read them (the Re-entries view, D-075,
    came later). Any dataset is loaded like the others and served at /data/<name>.json, whatever its key (here an
    aggregate's list of fields) or caution (null: GCAT data only); the other datasets are untouched. The sample's
    own re-entry files are left out here so the folder holds only the one written below."""
    from app.core import data_files
    from app.core.state import read_app_csvs_from_dir
    for f in APP_DATA_DIR.iterdir():
        if f.name.endswith((".csv", ".json.br", ".json.gz")) and f.name.startswith(("objects", "object_detail", "satcat", "last_")):
            (tmp_path / f.name).write_bytes(f.read_bytes())
    doc = {"dataset": "reentry_summary", "schema": 1, "count": 1, "generated_at": "2026-11-29T19:06:16+00:00",
           "run_id": "run_2026-11-29T031752Z", "key": ["descent_year", "sat_type_class", "reentry_status_code"],
           "attribution": ["Re-entry history: GCAT (J. McDowell, planet4589.org), CC BY 4.0"], "caution": None,
           "records": [{"descent_year": 2026, "sat_type_class": "P", "reentry_status_code": "R",
                        "reentry_status_name": "Reentered", "flag_landed": 0, "object_count": 857,
                        "median_days_from_launch_to_descent": 1890}]}
    body = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    (tmp_path / "reentry_summary.json.br").write_bytes(brotli.compress(body))
    (tmp_path / "reentry_summary.json.gz").write_bytes(gzip.compress(body, mtime=0))

    satcat, metadata, datasets = read_app_csvs_from_dir(str(tmp_path))
    assert len(satcat) > 0 and set(datasets) == {"objects", "object_detail", "reentry_summary"}
    assert datasets["objects"]["br"]["body"] == (APP_DATA_DIR / "objects.json.br").read_bytes()

    monkeypatch.setattr(data_files, "get_app_data", lambda: {"data": {"datasets": datasets}})
    r = data_files.dataset_response("reentry_summary", "gzip", None)
    assert r.status_code == 200 and r.headers["Content-Encoding"] == "gzip"
    assert json.loads(gzip.decompress(r.get_data())) == doc


def test_procfile_runs_threaded_workers():
    """D-012: the objects file is larger than Heroku's 1 MB router buffer, so workers must be threaded or a slow
    download blocks a whole worker. CI's Heroku build check exercises this with real slow clients."""
    web = (REPO_ROOT / "Procfile").read_text(encoding="utf-8").strip()
    assert web.startswith("web: gunicorn run_app:server") and "--threads" in web.split()


def test_one_worker_has_more_threads_than_the_build_checks_slow_clients():
    """D-068: the kernel hands connections to workers at random, so all of the build check's slow downloads can land
    on one worker (PR #105's first CI run). That worker must still have a thread free for a page request, or the
    check fails about one run in sixteen and a visitor's request queues behind slow downloads in production."""
    args = (REPO_ROOT / "Procfile").read_text(encoding="utf-8").split()
    threads = int(args[args.index("--threads") + 1])
    check = (REPO_ROOT / ".github" / "scripts" / "heroku_build_check.sh").read_text(encoding="utf-8")
    loop = re.search(r"^\s*for _ in ([\d ]+); do\s*\n\s*curl [^\n]*--limit-rate", check, re.M)
    assert loop, "slow-client loop not found in heroku_build_check.sh"
    slow_clients = len(loop.group(1).split())
    assert slow_clients == 4
    assert threads > slow_clients

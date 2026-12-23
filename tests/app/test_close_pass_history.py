"""Integration tests: the close-pass history day route and its index (app/core/close_pass_history.py; D-111).

The day files and the index are written here by hand (independent of the pipeline's writer) under a temporary
SATTRACK_APP_DATA_DIR/close_passes/history, and the index is put in service as the app holds a dataset. Checked:
  * a day not in the index, a malformed day and every day while no index is published answer 404;
  * a listed day is sent exactly as published (Brotli or gzip, or decompressed), with its SHA-256 as the ETag (304);
  * a file that does not match the index, or is missing, gives 503, never 500 or another run's file;
  * the per-worker cache stays under its 4 MB cap, and a new version of an open day is picked up;
  * the data reload refuses a run that drops the index once it is served (D-069), and accepts one that keeps it.
"""
import gzip
import hashlib
import json

import brotli
import pytest

from app.core import close_pass_history as cph
from app.core import state

INDEX = "close_pass_history_index"
CREDIT = "Orbital data: USSPACECOM via Space-Track.org"
CAUTION = "Public element sets must not be used for conjunction (collision) assessment."


def day_doc(day, n=1, status="open"):
    return {"dataset": "close_pass_history_day", "schema": 1, "day": day, "status": status, "count": n,
            "key": "event_id", "records": [{"event_id": f"{day}T00:00:{i:02d}Z|1|2"} for i in range(n)]}


def write_day(root, doc, pad=0):
    folder = root / "close_passes" / "history"
    folder.mkdir(parents=True, exist_ok=True)
    body = json.dumps({**doc, "pad": "x" * pad}).encode()
    br, gz = brotli.compress(body), gzip.compress(body, mtime=0)
    (folder / f"{doc['day']}.json.br").write_bytes(br)
    (folder / f"{doc['day']}.json.gz").write_bytes(gz)
    return body, br, gz


def index_row(day, br, gz, status="open"):
    return {"day": day, "status": status, "events": 1, "predicted": 1, "rescreened": 0, "sat_sat": 1, "sat_deb": 0,
            "deb_deb": 0, "predicted_h": 24.0, "rescreened_h": 0.0, "gap_h": 0.0,
            "br_sha256": hashlib.sha256(br).hexdigest(), "br_bytes": len(br),
            "gz_sha256": hashlib.sha256(gz).hexdigest(), "gz_bytes": len(gz), "updated_by_run_id": "run_1",
            "frozen_by_run_id": None}


def index_doc(rows):
    return {"dataset": INDEX, "schema": 1, "count": len(rows), "generated_at": "2026-12-23T06:00:00+00:00",
            "run_id": "run_1", "key": "day", "attribution": [CREDIT], "caution": CAUTION, "records": rows}


def held(doc):
    raw = json.dumps(doc).encode()
    return state._dataset_entry(doc["dataset"], {"gzip": gzip.compress(raw, mtime=0), "br": brotli.compress(raw)})


@pytest.fixture
def serve(client, tmp_path, monkeypatch):
    """Put an index in service (and restore the app's data afterwards); returns a function taking index rows."""
    monkeypatch.setenv("SATTRACK_APP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("SATTRACK_S3_BUCKET", raising=False)
    cph.reset()
    saved = state.get_app_data()

    def put(rows):
        datasets = {**saved["data"].get("datasets", {})}
        if rows is None:
            datasets.pop(INDEX, None)
        else:
            datasets[INDEX] = held(index_doc(rows))
        state.set_app_data({**saved, "data": {**saved["data"], "datasets": datasets}})
    yield put
    state.set_app_data(saved)
    cph.reset()


def test_every_day_is_404_while_no_index_is_published(client, serve, tmp_path):
    write_day(tmp_path, day_doc("2026-12-22"))
    serve(None)
    assert client.get("/data/close_passes/history/2026-12-22.json", headers={"Accept-Encoding": "br"}).status_code == 404


def test_a_listed_day_is_sent_as_published_in_each_encoding(client, serve, tmp_path):
    body, br, gz = write_day(tmp_path, day_doc("2026-12-22", 3))
    serve([index_row("2026-12-22", br, gz)])
    resp = client.get("/data/close_passes/history/2026-12-22.json", headers={"Accept-Encoding": "br, gzip"})
    assert resp.status_code == 200 and resp.headers["Content-Encoding"] == "br" and resp.get_data() == br
    assert resp.headers["ETag"] == f'"{hashlib.sha256(br).hexdigest()}"' and resp.mimetype == "application/json"
    resp = client.get("/data/close_passes/history/2026-12-22.json", headers={"Accept-Encoding": "gzip"})
    assert resp.headers["Content-Encoding"] == "gzip" and resp.get_data() == gz
    resp = client.get("/data/close_passes/history/2026-12-22.json", headers={"Accept-Encoding": "identity"})
    assert "Content-Encoding" not in resp.headers and json.loads(resp.get_data()) == json.loads(body)
    etag = f'"{hashlib.sha256(br).hexdigest()}"'
    resp = client.get("/data/close_passes/history/2026-12-22.json", headers={"Accept-Encoding": "br",
                                                                              "If-None-Match": etag})
    assert resp.status_code == 304 and not resp.get_data()


@pytest.mark.parametrize("path", ["2026-12-21", "2026-12-2", "latest"])
def test_days_not_in_the_index_are_404(client, serve, tmp_path, path):
    _, br, gz = write_day(tmp_path, day_doc("2026-12-22"))
    write_day(tmp_path, day_doc("2026-12-21"))                 # a file on disk is not enough: the index decides
    serve([index_row("2026-12-22", br, gz)])
    assert client.get(f"/data/close_passes/history/{path}.json", headers={"Accept-Encoding": "br"}).status_code == 404


def test_a_file_that_does_not_match_the_index_or_is_missing_is_503(client, serve, tmp_path):
    _, br, gz = write_day(tmp_path, day_doc("2026-12-22"))
    write_day(tmp_path, day_doc("2026-12-22", 2))             # a newer file than the index in service names
    _, br3, gz3 = write_day(tmp_path / "elsewhere", day_doc("2026-12-23"))
    serve([index_row("2026-12-22", br, gz), index_row("2026-12-23", br3, gz3)])
    for day in ("2026-12-22", "2026-12-23"):
        resp = client.get(f"/data/close_passes/history/{day}.json", headers={"Accept-Encoding": "br"})
        assert resp.status_code == 503 and resp.headers["Retry-After"] == "60"


def test_the_cache_stays_under_4_mb_and_a_new_version_of_a_day_is_picked_up(client, serve, tmp_path):
    rows = []
    for i in range(12):                                        # 12 days x about 0.6 MB (random padding: incompressible)
        day = f"2026-12-{i + 1:02d}"
        import os
        folder = tmp_path / "close_passes" / "history"
        folder.mkdir(parents=True, exist_ok=True)
        blob = os.urandom(600_000)
        (folder / f"{day}.json.br").write_bytes(blob)
        (folder / f"{day}.json.gz").write_bytes(blob[:1000])
        rows.append(index_row(day, blob, blob[:1000]))
    serve(rows)
    for r in rows:
        assert client.get(f"/data/close_passes/history/{r['day']}.json",
                          headers={"Accept-Encoding": "br"}).status_code == 200
    cache = cph._state["cache"]
    assert cph.CACHE_BYTES == 4 * 1024 * 1024 and cache.size <= cph.CACHE_BYTES
    assert 0 < len(cache.items) < len(rows)
    # an open day rewritten by a later run: the new index names the new file, which is served
    _, br, gz = write_day(tmp_path, day_doc("2026-12-01", 5))
    serve([index_row("2026-12-01", br, gz)])
    resp = client.get("/data/close_passes/history/2026-12-01.json", headers={"Accept-Encoding": "br"})
    assert resp.status_code == 200 and resp.get_data() == br


# ---- the reload refuses a run that drops the index (D-069) -----------------------------------------------------------

def test_the_reload_refuses_a_run_that_drops_the_index(tmp_path):
    from app.core import data_reload
    from test_data_reload import GOOD, FakeSource, started
    shared = data_reload.SharedState("fake", root=tmp_path)
    with_index = {**GOOD, INDEX: held(index_doc([index_row("2026-12-22", b"a", b"b")]))}
    later = {**GOOD, INDEX: held(index_doc([index_row("2026-12-22", b"a", b"b"), index_row("2026-12-23", b"c", b"d")]))}
    source = FakeSource({"a": with_index, "b": GOOD, "c": later})
    source.now = "a"
    holder, reloader = started(source, shared)
    assert not data_reload.dataset_problems(with_index)          # the index envelope meets its contract
    source.now = "b"
    assert reloader.check_now() == "refused"
    assert INDEX in holder.snapshot["data"]["datasets"] and holder.snapshot["data"]["run"] == "a"
    source.now = "c"
    assert reloader.check_now() == "reloaded" and holder.snapshot["data"]["run"] == "c"


def test_a_run_that_carries_an_older_index_is_served_with_it(client, serve, tmp_path):
    """Owner, 23 Dec 2026: a held-back history leaves the previous index in a newer run's pointer. The index's own
    run_id is then older than the run's; the reload takes the run and the route serves the days that index names."""
    from app.core import data_reload
    from test_data_reload import GOOD, FakeSource, started
    old_index = held({**index_doc([index_row("2026-12-22", b"a", b"b")]), "run_id": "run_0"})
    source = FakeSource({"a": {**GOOD, INDEX: old_index}, "b": {**GOOD, INDEX: old_index}})
    source.now = "a"
    holder, reloader = started(source, data_reload.SharedState("fake", root=tmp_path / "shared"))
    source.now = "b"
    assert reloader.check_now() == "reloaded" and holder.snapshot["data"]["run"] == "b"
    _, br, gz = write_day(tmp_path, day_doc("2026-12-22"))
    rows = [index_row("2026-12-22", br, gz)]
    serve(rows)
    datasets = state.get_app_data()["data"]["datasets"]
    datasets[INDEX] = held({**index_doc(rows), "run_id": "run_0"})
    assert client.get("/data/close_passes/history/2026-12-22.json", headers={"Accept-Encoding": "br"}).status_code == 200

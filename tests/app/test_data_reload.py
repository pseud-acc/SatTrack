"""Newly published data while the app runs (roadmap 4.1, D-069): change detection, fail closed, the swap, the restart
hand-over, request pinning, and the whole path on the committed sample (tests/app_data copied to a temp folder).

The fakes stand in for S3 and the build; the contract checks are the real ones (app/contracts), so every dataset a
test publishes is built with its contract's envelope."""
import gzip
import hashlib
import io
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import brotli
import pandas as pd
import pytest

from _support import APP_DATA_DIR, REPO_ROOT
from app.core import data_reload, state
from app.core.data_reload import DirSource, Origin, Reloader, S3Source, SharedState

CONTRACTS = REPO_ROOT / "app" / "contracts"
SECRET_BUCKET = "bucket-name-that-must-never-be-logged"


def envelope(name, records, **override):
    """A dataset document with its contract's envelope (consts from app/contracts/<name>.schema.json)."""
    props = json.loads((CONTRACTS / f"{name}.schema.json").read_text(encoding="utf-8"))["properties"]
    doc = {"dataset": name, "schema": props["schema"]["const"], "count": len(records),
           "generated_at": "2026-11-30T01:00:00+00:00", "run_id": "run_test", "key": props["key"]["const"],
           "attribution": ["Re-entry history: GCAT (J. McDowell, planet4589.org), CC BY 4.0"],
           "caution": None if props["caution"].get("type") == "null" else "Public element sets must not be used for "
                                                                          "conjunction (collision) assessment.",
           "records": records}
    doc.update(override)
    return doc


def encoded(doc):
    raw = json.dumps(doc).encode()
    return {"gzip": gzip.compress(raw, mtime=0), "br": brotli.compress(raw)}


def held(doc):
    """A dataset as the app holds it."""
    return state._dataset_entry(doc["dataset"], encoded(doc))


REENTRY_RECORD = {"descent_year": 1957, "sat_type_class": "R", "reentry_status_code": "R",
                  "reentry_status_name": "Reentered", "flag_landed": 0, "object_count": 1,
                  "median_days_from_launch_to_descent": 58}
OBJECTS_OK = envelope("objects", [])


# ---- a fake source and build ------------------------------------------------------------------------------------

class FakeSource:
    kind = "local"

    def __init__(self, runs):
        self.runs = runs            # {fingerprint: datasets}
        self.now = None             # the fingerprint published now
        self.reads = 0
        self.fail_current = False
        self.problems = []

    def identity(self):
        return "fake"

    def current(self):
        if self.fail_current:
            raise ConnectionError("S3 unreachable")
        return Origin(self.now, run_id=self.now)

    def read(self, origin):
        self.reads += 1
        datasets = self.runs[origin.run_id]
        if isinstance(datasets, Exception):
            raise datasets
        return None, None, datasets

    def precheck(self, origin):
        return list(self.problems)


def fake_build(raw, source, origin):
    return {"origin": origin, "data": {"datasets": raw[2], "run": origin.run_id}}


class Holder:
    def __init__(self):
        self.snapshot = None
        self.installs = 0

    def install(self, snapshot):
        self.snapshot = snapshot
        self.installs += 1


@pytest.fixture
def shared(tmp_path):
    return SharedState("fake", root=tmp_path)


def started(source, shared, mode="swap", kill=None):
    holder = Holder()
    holder.snapshot = data_reload.load_initial(fake_build, source, shared)
    reloader = Reloader(source, fake_build, current=lambda: holder.snapshot, install=holder.install, mode=mode,
                        interval=60, shared=shared, kill=kill or (lambda pid, sig: None))
    return holder, reloader


GOOD = {"objects": held(OBJECTS_OK)}
WITH_REENTRY = {"objects": held(OBJECTS_OK), "reentry_summary": held(envelope("reentry_summary", [REENTRY_RECORD]))}


# ---- change detection, swap, fail closed --------------------------------------------------------------------------

def test_unchanged_pointer_reads_nothing(shared):
    source = FakeSource({"a": GOOD})
    source.now = "a"
    holder, reloader = started(source, shared)
    reads = source.reads
    assert reloader.check_now() == "unchanged"
    assert source.reads == reads and holder.installs == 0


def test_a_new_run_is_swapped_in_with_its_new_datasets(shared):
    source = FakeSource({"a": GOOD, "b": WITH_REENTRY})
    source.now = "a"
    holder, reloader = started(source, shared)
    old = holder.snapshot
    source.now = "b"
    assert reloader.check_now() == "reloaded"
    assert holder.snapshot["data"]["run"] == "b"
    assert "reentry_summary" in holder.snapshot["data"]["datasets"]
    assert old["data"]["run"] == "a"   # the old copy is untouched: requests that pinned it finish on it
    assert reloader.check_now() == "unchanged"


@pytest.mark.parametrize("bad, why", [
    ({"objects": held(OBJECTS_OK), "reentry_summary": held(envelope("reentry_summary", [], schema=99))},
     "reentry_summary: envelope breaks its contract at schema"),
    ({"objects": held(OBJECTS_OK), "reentry_summary": held(envelope("reentry_summary", [REENTRY_RECORD], count=5))},
     "reentry_summary: count 5 but 1 records"),
    ({"objects": held(OBJECTS_OK), "reentry_summary": {"gzip": {"body": b"not gzip", "sha256": "x"}}},
     "reentry_summary: unreadable (BadGzipFile)"),
    ({"objects": held(OBJECTS_OK), "mystery": held({**OBJECTS_OK, "dataset": "mystery"})},
     "mystery: no contract in app/contracts"),
    ({"reentry_summary": held(envelope("reentry_summary", [REENTRY_RECORD]))},
     "objects: served now but missing from the new data"),
    (RuntimeError("Could not read app data from S3 (ClientError)"), "RuntimeError"),
])
def test_bad_data_is_refused_and_the_last_good_stays_in_service(shared, capsys, bad, why):
    source = FakeSource({"a": GOOD, "b": bad})
    source.now = "a"
    holder, reloader = started(source, shared)
    source.now = "b"
    assert reloader.check_now() == "refused"
    assert holder.installs == 0 and holder.snapshot["data"]["run"] == "a"
    out = capsys.readouterr().out
    assert "WARNING run b refused" in out and why in out and "keeping run a" in out
    reads = source.reads
    assert reloader.check_now() == "refused before"   # not downloaded again
    assert source.reads == reads


def test_precheck_problems_refuse_without_reading(shared, capsys):
    source = FakeSource({"a": GOOD, "b": WITH_REENTRY})
    source.now = "a"
    holder, reloader = started(source, shared)
    source.now, source.problems = "b", ["objects.json.gz not listed"]
    reads = source.reads
    assert reloader.check_now() == "refused"
    assert source.reads == reads and "objects.json.gz not listed" in capsys.readouterr().out


def test_an_unreachable_pointer_keeps_the_data_and_is_retried(shared, capsys):
    source = FakeSource({"a": GOOD, "b": WITH_REENTRY})
    source.now = "a"
    holder, reloader = started(source, shared)
    source.now, source.fail_current = "b", True
    assert reloader.check_now() == "unreachable"
    assert "could not read the data pointer (ConnectionError)" in capsys.readouterr().out
    source.fail_current = False
    assert reloader.check_now() == "reloaded"   # not remembered as refused


def test_a_folder_changing_while_read_is_retried_not_refused(shared):
    source = FakeSource({"a": GOOD, "b": data_reload.SourceChanged("changed")})
    source.now = "a"
    holder, reloader = started(source, shared)
    source.now = "b"
    assert reloader.check_now() == "source changing"
    assert not shared.refused("b")


def test_one_worker_reloads_at_a_time(shared, tmp_path):
    source = FakeSource({"a": GOOD, "b": WITH_REENTRY})
    source.now = "a"
    holder, reloader = started(source, shared)
    other = SharedState("fake", root=tmp_path)   # the dyno's other worker: the same folder
    assert other.take_slot("swap")
    source.now = "b"
    assert reloader.check_now() == "waiting for another worker"
    other.release_slot(pid=os.getpid())
    assert reloader.check_now() == "reloaded"
    assert not shared.slot.exists()   # released after the swap


def test_a_stale_slot_is_taken_over(shared):
    assert shared.take_slot("restart", now=lambda: 1000.0)
    assert not shared.take_slot("swap", now=lambda: 1000.0 + data_reload.SLOT_SECONDS - 1)
    assert shared.take_slot("swap", now=lambda: 1000.0 + data_reload.SLOT_SECONDS + 1)


# ---- restart mode and start-up ------------------------------------------------------------------------------------

def test_restart_mode_restarts_the_worker_and_its_replacement_frees_the_slot(shared):
    kills = []
    source = FakeSource({"a": GOOD, "b": WITH_REENTRY})
    source.now = "a"
    holder, reloader = started(source, shared, mode="restart", kill=lambda pid, sig: kills.append((pid, sig)))
    source.now = "b"
    assert reloader.check_now() == "restarting"
    assert kills == [(os.getpid(), signal.SIGTERM)] and holder.installs == 0
    _, second = started(source, SharedState("fake", root=shared.dir.parent), mode="restart",
                        kill=lambda pid, sig: kills.append(sig))
    # the replacement started (load_initial above) and released the slot; it serves b, so nothing more to do
    assert not shared.slot.exists()
    assert second.check_now() == "unchanged" and len(kills) == 1


def test_a_restarting_worker_stops_accepting_before_it_exits():
    """gthread closes connections it accepted but hasn't read when it stops: the listener leaves the worker's poller
    first (stop_accepting), so new connections go to the other worker. Outside gunicorn it does nothing. The worker
    reaches the app through gunicorn.conf.py's post_worker_init hook (Dash wraps the SIGTERM handler, so the handler
    can't be used to find it)."""
    import importlib.util
    import selectors
    assert data_reload.stop_accepting(wait=0) is False   # no gunicorn worker in this process

    class FakeGthreadWorker:
        def __init__(self):
            self.poller, self._lock = selectors.DefaultSelector(), threading.Lock()
            self.sockets = [socket.socket()]
            self.sockets[0].bind(("127.0.0.1", 0))
            self.sockets[0].listen()
            self.poller.register(self.sockets[0], selectors.EVENT_READ)

    worker = FakeGthreadWorker()
    spec = importlib.util.spec_from_file_location("gunicorn_conf", REPO_ROOT / "gunicorn.conf.py")
    conf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conf)
    try:
        conf.post_worker_init(worker)
        assert data_reload.stop_accepting(wait=0) is True
        assert not worker.poller.get_map()
        assert data_reload.stop_accepting(wait=0) is True   # twice: nothing left to remove, no error
    finally:
        data_reload.set_gunicorn_worker(None)
        worker.sockets[0].close()
        worker.poller.close()


def test_start_up_falls_back_to_the_last_good_pointer(shared, capsys):
    good = Origin("a", "a", b'{"run_id": "a"}')
    shared.save_last_good(good)
    source = FakeSource({"a": GOOD, "b": {"reentry_summary": held(envelope("reentry_summary", [], schema=9))}})
    source.current = lambda: Origin("b", "b", b'{"run_id": "b"}')
    data = data_reload.load_initial(fake_build, source, shared)
    assert data["data"]["run"] == "a"
    assert shared.refused("b")
    assert "starting on the last good run a" in capsys.readouterr().out


def test_start_up_without_a_fallback_loads_with_a_warning_or_fails_loudly(shared, capsys):
    source = FakeSource({"b": {"objects": held(OBJECTS_OK),
                               "reentry_summary": held(envelope("reentry_summary", [], schema=9))}})
    source.now = "b"
    assert data_reload.load_initial(fake_build, source, shared)["data"]["run"] == "b"   # as before 4.1
    assert "loaded with problems, no older run to fall back to" in capsys.readouterr().out
    source.runs["b"] = RuntimeError("unreadable")
    with pytest.raises(RuntimeError):
        data_reload.load_initial(fake_build, source, shared)


@pytest.mark.parametrize("env, kind, mode", [
    ({}, "s3", "swap"),                                                         # not gunicorn: swap
    ({"SERVER_SOFTWARE": "gunicorn/23.0.0"}, "s3", "restart"),                  # production
    ({"SERVER_SOFTWARE": "gunicorn/23.0.0"}, "local", "swap"),                  # CI's Heroku build check
    ({"SERVER_SOFTWARE": "gunicorn/23.0.0", "SATTRACK_DATA_RELOAD": "swap"}, "s3", "swap"),
    ({"SATTRACK_DATA_RELOAD": "restart"}, "local", "swap"),                     # restart needs gunicorn
    ({"SATTRACK_DATA_RELOAD": "off"}, "s3", "off"),
    ({"SATTRACK_DATA_RELOAD": "sometimes"}, "local", "swap"),
])
def test_mode(env, kind, mode):
    assert data_reload.choose_mode(type("S", (), {"kind": kind})(), env) == mode


def test_poke_starts_one_background_check_when_due(shared):
    now = [0.0]
    source = FakeSource({"a": GOOD})
    source.now = "a"
    holder = Holder()
    holder.snapshot = data_reload.load_initial(fake_build, source, shared)
    started_checks = threading.Event()
    reloader = Reloader(source, fake_build, lambda: holder.snapshot, holder.install, interval=60, shared=shared,
                        clock=lambda: now[0])
    reloader.check_now = lambda: started_checks.set()
    assert not reloader.poke()            # not due yet
    now[0] = 61
    assert reloader.poke() and started_checks.wait(5)
    assert not reloader.poke()            # the next one is due 60 s later
    assert not Reloader(source, fake_build, lambda: None, None, mode="off", shared=shared).poke()


# ---- S3: one GET per check, exact versions, nothing secret in the log ---------------------------------------------

class FakeS3:
    def __init__(self):
        self.objects = {}     # (key, version) -> bytes; version None = current
        self.gets = []

    def put(self, key, body, version):
        self.objects[(key, version)] = body
        self.objects[(key, None)] = body

    def get_object(self, Bucket, Key, VersionId=None):
        assert Bucket == SECRET_BUCKET
        self.gets.append(Key)
        return {"Body": io.BytesIO(self.objects[(Key, VersionId)])}


def publish(s3, run, datasets):
    files = {}
    for name in ("satcat_tle.csv", "last_data_update.csv"):
        body = (APP_DATA_DIR / name).read_bytes()
        s3.put("app/" + name, body, run)
        files[name] = {"key": "app/" + name, "version_id": run, "sha256": hashlib.sha256(body).hexdigest()}
    for doc in datasets:
        for enc, body in encoded(doc).items():
            fname = doc["dataset"] + (".json.gz" if enc == "gzip" else ".json.br")
            s3.put("app/" + fname, body, run)
            files[fname] = {"key": "app/" + fname, "version_id": run, "sha256": hashlib.sha256(body).hexdigest(),
                            "dataset": doc["dataset"]}
    s3.put("app/current.json", json.dumps({"schema": 1, "run_id": run, "files": files}).encode(), run)


def test_s3_check_is_one_small_get_and_loads_the_pinned_versions(tmp_path, capsys):
    s3 = FakeS3()
    publish(s3, "run_a", [OBJECTS_OK])
    source = S3Source(SECRET_BUCKET, client=s3)
    shared = SharedState(source.identity(), root=tmp_path)
    holder = Holder()
    holder.snapshot = data_reload.load_initial(fake_build, source, shared)
    reloader = Reloader(source, fake_build, lambda: holder.snapshot, holder.install, shared=shared)
    s3.gets.clear()
    assert reloader.check_now() == "unchanged" and s3.gets == ["app/current.json"]
    publish(s3, "run_b", [OBJECTS_OK, envelope("reentry_summary", [REENTRY_RECORD])])
    s3.gets.clear()
    assert reloader.check_now() == "reloaded"
    assert s3.gets.count("app/current.json") == 1   # the pointer checked is the pointer loaded
    assert set(holder.snapshot["data"]["datasets"]) == {"objects", "reentry_summary"}
    assert shared.last_good().run_id == "run_b"
    out = capsys.readouterr().out
    assert SECRET_BUCKET not in out and SECRET_BUCKET not in str(shared.dir)


def test_s3_precheck_needs_every_app_file_pinned():
    source = S3Source(SECRET_BUCKET, client=FakeS3())
    pointer = {"files": {"satcat_tle.csv": {"key": "k", "version_id": "v", "sha256": "s"},
                         "objects.json.gz": {"key": "k", "version_id": None, "sha256": "s"}}}
    problems = source.precheck(data_reload.origin_from_pointer(json.dumps(pointer).encode()))
    assert problems == ["last_data_update.csv not listed", "objects.json.gz not pinned"]
    assert source.precheck(data_reload.origin_from_pointer(b"{nope")) == ["pointer unreadable (JSONDecodeError)"]


# ---- request pinning: no request sees two runs --------------------------------------------------------------------

@pytest.fixture
def restore_app_data():
    saved = state._app_data_cache
    yield
    state.set_app_data(saved)


def test_threaded_requests_never_see_two_runs(restore_app_data):
    """8 threads (as gunicorn runs, D-068) read the data several times per request while another thread swaps runs
    as fast as it can: every request sees one run throughout."""
    from flask import Flask
    runs = [{"origin": Origin(f"run{i}", f"run{i}"),
             "data": {"datasets": {n: {"run": f"run{i}"} for n in ("objects", "object_detail", "search")},
                      "satcat_df": f"run{i}", "objects_df": f"run{i}", "summary": f"run{i}", "tle_metadata": f"run{i}"},
             "filter": {"table": f"run{i}", "options": f"run{i}"}} for i in range(2)]
    state.set_app_data(runs[0])
    server = Flask(__name__)

    @server.route("/probe")
    def probe():
        seen = set()
        for _ in range(20):
            d = state.get_app_data()
            seen.update([d["data"]["satcat_df"], d["filter"]["table"], d["data"]["datasets"]["objects"]["run"],
                         d["data"]["datasets"]["search"]["run"], d["data"]["summary"]])
            time.sleep(0.0005)
        return ",".join(sorted(seen))

    stop = threading.Event()

    def swapper():
        i = 0
        while not stop.is_set():
            i += 1
            state.set_app_data(runs[i % 2])
            time.sleep(0.0002)

    results, errors = [], []

    def worker():
        client = server.test_client()
        try:
            for _ in range(25):
                results.append(client.get("/probe").get_data(as_text=True))
        except Exception as exc:   # noqa: BLE001
            errors.append(exc)

    swap = threading.Thread(target=swapper)
    swap.start()
    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    stop.set()
    swap.join()
    assert not errors and len(results) == 200
    assert set(results) <= {"run0", "run1"}, "a request saw two runs"
    assert {"run0", "run1"} <= set(results), "the swapper never ran during a request"


# ---- the whole path on the sample ---------------------------------------------------------------------------------

def layout_text(client):
    """The page shell's JSON (/_dash-layout) decoded, so its strings read as shown."""
    return json.dumps(client.get("/_dash-layout").get_json(), ensure_ascii=False)


# ---- datasets the app serves but never parses (SERVED_ONLY: satellite_lifecycle, "Full history") ----------------

LIFECYCLE_SAMPLE = APP_DATA_DIR / "satellite_lifecycle.json.gz"


def lifecycle_doc(records, **override):
    return envelope("satellite_lifecycle", records, **{
        "attribution": ["Catalogue history: GCAT (J. McDowell, planet4589.org), CC BY 4.0",
                        "Constellation groups: CelesTrak (Dr T.S. Kelso)"], **override})


def lifecycle_records(n):
    """n records shaped like the dataset's (jcat first); values vary so the gzip stream is not trivially small."""
    return [{"jcat": f"S{i:05d}", "satcat_id": i, "gcat_name": f"Object {i * 7919 % 100003}", "mass_kg": i * 0.37,
             "current_status": "In Earth orbit" if i % 3 else "Reentered Earth atmosphere \u00e9"}
            for i in range(1, n + 1)]


def gz(doc, **dumps):
    return gzip.compress(json.dumps(doc, **dumps).encode("utf-8"), mtime=0)


def test_the_served_only_datasets_list_their_key_first():
    """The streamed check counts records by `{"<key>":`, so the key must be each record's first field."""
    assert data_reload.SERVED_ONLY == {"satellite_lifecycle", "reentries_past"}
    for name in data_reload.SERVED_ONLY:
        contract = json.loads((CONTRACTS / f"{name}.schema.json").read_text(encoding="utf-8"))
        assert contract["$defs"]["record"]["required"][0] == contract["properties"]["key"]["const"]


@pytest.mark.parametrize("dumps", [{"separators": (",", ":")}, {"separators": (",", ":"), "ensure_ascii": False},
                                   {"separators": (", ", ": ")}])
def test_the_streamed_envelope_matches_a_full_parse(dumps, monkeypatch):
    """Compact as the pipeline writes it, with non-ASCII kept or escaped, or with spaces after the separators (the
    header's layout is free): the streamed header is the envelope without its records and the count is the number of
    records, with chunks small enough that the header and the markers fall across chunk boundaries."""
    monkeypatch.setattr(data_reload, "STREAM_CHUNK", 7)
    doc = lifecycle_doc(lifecycle_records(40))
    header, count = data_reload.stream_envelope(gz(doc, **dumps))
    assert header == {**doc, "records": []} and count == 40


def test_records_written_with_another_layout_are_refused_not_miscounted():
    """Each record must open with `{"jcat":` (no line break or space after the brace), as the pipeline writes it; an
    indented file counts no record, so the count check refuses it rather than letting it through unchecked."""
    body = gz(lifecycle_doc(lifecycle_records(3)), indent=2)
    assert data_reload.dataset_problems({"satellite_lifecycle": {"gzip": {"body": body, "sha256": "x"}}}) == [
        "satellite_lifecycle: count 3 but 0 records"]


def test_the_committed_sample_passes_the_streamed_check():
    body = LIFECYCLE_SAMPLE.read_bytes()
    full = json.loads(gzip.decompress(body))     # independent: the whole document
    header, count = data_reload.stream_envelope(body)
    assert count == len(full["records"]) == full["count"] and header == {**full, "records": []}
    assert data_reload.dataset_problems({"satellite_lifecycle": state._dataset_entry(
        "satellite_lifecycle", {"gzip": body})}) == []


@pytest.mark.parametrize("body, why", [
    (gz(lifecycle_doc(lifecycle_records(3), count=4)), "satellite_lifecycle: count 4 but 3 records"),
    (gz(lifecycle_doc(lifecycle_records(3), schema=2)), "satellite_lifecycle: envelope breaks its contract at schema"),
    (gz(lifecycle_doc(lifecycle_records(3)))[:-12], "satellite_lifecycle: unreadable"),          # truncated
    (gz(lifecycle_doc(lifecycle_records(3))) + b"junk", "satellite_lifecycle: unreadable"),      # trailing data
    (gzip.compress(b'{"records":[],"dataset":"satellite_lifecycle"}'), "satellite_lifecycle: unreadable"),   # not last
    (b"not gzip", "satellite_lifecycle: unreadable"),
])
def test_a_broken_served_only_dataset_is_refused(body, why):
    problems = data_reload.dataset_problems({"satellite_lifecycle": {"gzip": {"body": body, "sha256": "x"}}})
    assert len(problems) == 1 and problems[0].startswith(why)


def test_a_header_that_never_reaches_the_records_is_refused(monkeypatch):
    monkeypatch.setattr(data_reload, "HEADER_LIMIT", 1000)
    monkeypatch.setattr(data_reload, "STREAM_CHUNK", 100)
    doc = lifecycle_doc([], attribution=[hashlib.sha256(str(i).encode()).hexdigest() for i in range(200)])
    with pytest.raises(ValueError, match="header too long"):
        data_reload.stream_envelope(gz(doc))


def test_the_streamed_check_never_holds_the_document():
    """The point of SERVED_ONLY: the full Full history file is about 140 MB of JSON and about 400 MB at its peak to
    parse (D-086 as built). Here a 20 MB document: the streamed check's peak stays a small fraction of the JSON, where
    a full parse needs several times it."""
    import tracemalloc
    doc = lifecycle_doc(lifecycle_records(160_000))
    raw = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    body = gzip.compress(raw, mtime=0)
    del doc
    tracemalloc.start()
    try:
        header, count = data_reload.stream_envelope(body)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert count == 160_000 and header["count"] == 160_000
    assert len(raw) > 15_000_000 and peak < len(raw) / 5


def test_a_reload_that_drops_the_full_history_is_refused(shared, capsys):
    """Once published, satellite_lifecycle is never dropped by a reload: links to /data/satellite_lifecycle.json and
    citations rely on it."""
    with_history = {"objects": held(OBJECTS_OK), "satellite_lifecycle": held(lifecycle_doc(lifecycle_records(2)))}
    source = FakeSource({"a": with_history, "b": GOOD})
    source.now = "a"
    holder, reloader = started(source, shared)
    source.now = "b"
    assert reloader.check_now() == "refused"
    assert "satellite_lifecycle: served now but missing from the new data" in capsys.readouterr().out
    assert "satellite_lifecycle" in holder.snapshot["data"]["datasets"]


ZIP_SAMPLE = APP_DATA_DIR / "satellite_lifecycle.csv.zip"


def with_zip(zip_body):
    entry = held(lifecycle_doc(lifecycle_records(2)))
    if zip_body is not None:
        entry["zip"] = {"body": zip_body, "sha256": hashlib.sha256(zip_body).hexdigest()}
    return {"objects": held(OBJECTS_OK), "satellite_lifecycle": entry}


def test_a_good_zipped_csv_passes():
    assert data_reload.dataset_problems(with_zip(ZIP_SAMPLE.read_bytes())) == []


def _zip(members):
    import zipfile
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        for name, text in members.items():
            zf.writestr(name, text)
    return out.getvalue()


@pytest.mark.parametrize("body, why", [
    (b"not a zip", "satellite_lifecycle: zipped CSV unreadable (BadZipFile)"),
    (_zip({"satellite_lifecycle.csv": "jcat\n"}), "satellite_lifecycle: zipped CSV lacks satellite_lifecycle_definitions.csv"),
    (_zip({"satellite_lifecycle.csv": "jcat\nS25544\n", "satellite_lifecycle_definitions.csv": "column\n"}
          ).replace(b"S25544", b"S25545"), "satellite_lifecycle: zipped CSV fails its CRC"),   # stored, then altered
])
def test_a_broken_zipped_csv_is_refused(body, why):
    assert data_reload.dataset_problems(with_zip(body)) == [why]


def test_a_reload_that_drops_the_zipped_csv_is_refused(shared, capsys):
    source = FakeSource({"a": with_zip(ZIP_SAMPLE.read_bytes()), "b": with_zip(None)})
    source.now = "a"
    holder, reloader = started(source, shared)
    source.now = "b"
    assert reloader.check_now() == "refused"
    assert "satellite_lifecycle: zipped CSV served now but missing from the new data" in capsys.readouterr().out


DEBRIS_RECORD = {"launch_cospar_id": "1999-025", "separation_year": 2007, "parent_jcat": "S25730",
                 "parent_name": "Feng Yun 1C", "parent_owner_state": "China", "debris_pieces": 3572,
                 "debris_pieces_in_orbit": 2126}


@pytest.mark.parametrize("override, why", [
    ({}, None),
    ({"key": "launch_cospar_id"}, "debris_breakups: envelope breaks its contract at key"),   # the two fields together
    ({"caution": "x"}, "debris_breakups: envelope breaks its contract at caution"),          # GCAT only: no caution
    ({"count": 2}, "debris_breakups: count 2 but 1 records"),
])
def test_the_debris_breakups_dataset_is_held_against_its_contract(override, why):
    """debris_breakups (D-125) is an optional dataset like any other: the app holds it when its envelope meets
    app/contracts/debris_breakups.schema.json (the pipeline validated each record) and refuses the run otherwise."""
    doc = envelope("debris_breakups", [DEBRIS_RECORD],
                   attribution=["Catalogue history: GCAT (J. McDowell, planet4589.org), CC BY 4.0"], **override)
    assert data_reload.dataset_problems({"debris_breakups": held(doc)}) == ([why] if why else [])


def test_the_debris_breakups_contract_takes_the_exporters_records():
    """The record shape: a parent outside the catalogue (no ID, the COSPAR id as its name) is valid; a group under 50
    pieces, an empty name or a NORAD number in place of a GCAT ID is not."""
    import jsonschema
    schema = json.loads((CONTRACTS / "debris_breakups.schema.json").read_text(encoding="utf-8"))
    record = jsonschema.Draft202012Validator({**schema["$defs"]["record"], "$defs": schema["$defs"]})
    assert record.is_valid(DEBRIS_RECORD)
    assert record.is_valid({**DEBRIS_RECORD, "launch_cospar_id": "1961 OMI", "parent_jcat": None,
                            "parent_name": "1961 OMI", "parent_owner_state": None})
    for bad in ({"debris_pieces": 49}, {"parent_name": ""}, {"parent_jcat": "25730"}, {"separation_year": 1956}):
        assert not record.is_valid({**DEBRIS_RECORD, **bad}), bad


def copy_sample_before_reentries(folder):
    """The sample as an export from before the re-entry datasets (D-064): the tests below publish reentry_summary as
    the new dataset. (The sample itself has held the re-entry datasets since D-075.)"""
    shutil.copytree(APP_DATA_DIR, folder, ignore=shutil.ignore_patterns("reentr*"))


def test_a_new_dataset_and_new_data_appear_without_a_restart(tmp_path, client, app_module, restore_app_data):
    """The sample in a temp folder: the app serves it; the pipeline then adds a re-entry dataset, a new objects file
    and a new download time. One check later the app serves all three: new dataset, new ETag, new 'Data updated'."""
    from app.helper import helper__satellite_position as sp
    folder = tmp_path / "app"
    copy_sample_before_reentries(folder)
    source = DirSource(folder)
    shared = SharedState(source.identity(), root=tmp_path / "state")
    state.set_app_data(data_reload.load_initial(state.initialise_app_data, source, shared))
    reloader = Reloader(source, state.initialise_app_data, current=lambda: state._app_data_cache,
                        install=state.set_app_data, shared=shared, after_swap=state._keep_current_satrecs)

    assert client.get("/data/reentry_summary.json").status_code == 404
    old_etag = client.get("/data/objects.json", headers={"Accept-Encoding": "br"}).headers["ETag"]
    old_time = state.get_app_data()["data"]["tle_metadata"]
    assert "Data updated 15 Nov 2026, 12:49 UTC" in layout_text(client) and old_time == "15/11/2026, 12:49:39"

    # the pipeline publishes: a new dataset, a re-exported objects file, a new Space-Track download time
    for enc, body in encoded(envelope("reentry_summary", [REENTRY_RECORD])).items():
        (folder / ("reentry_summary.json.gz" if enc == "gzip" else "reentry_summary.json.br")).write_bytes(body)
    objects = json.loads(gzip.decompress((folder / "objects.json.gz").read_bytes()))
    objects["generated_at"] = "2026-11-30T02:00:00+00:00"
    for enc, body in encoded(objects).items():
        (folder / ("objects.json.gz" if enc == "gzip" else "objects.json.br")).write_bytes(body)
    new_time = "30/11/2026, 01:23:45"
    meta = pd.read_csv(folder / "last_data_update.csv")
    meta.loc[meta["Source"] == "SpaceTrack_GP", ["Last Download", "Last Update"]] = new_time
    meta.to_csv(folder / "last_data_update.csv", index=False)

    assert reloader.check_now() == "reloaded"
    r = client.get("/data/reentry_summary.json", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200
    assert json.loads(gzip.decompress(r.data))["records"] == [REENTRY_RECORD]
    assert client.get("/data/objects.json", headers={"Accept-Encoding": "br"}).headers["ETag"] != old_etag
    assert state.get_app_data()["data"]["tle_metadata"] == new_time
    assert "Data updated 30 Nov 2026, 01:23 UTC" in layout_text(client)   # the top bar (D-121's wording)
    page = client.get(f"/satellite/{objects['records'][0]['satcat_id']}").get_data(as_text=True)
    assert "Data updated 30 Nov 2026, 01:23 UTC" in page                  # the server-written page's bar
    # the propagator cache holds the current copy's element sets only
    data = state.get_app_data()["data"]
    keep = set(sp._keys(data["objects_df"], sp.OMM_FIELDS_OBJECTS))
    assert set(sp._satrec_cache) <= keep

    # a broken publish after that: refused, the good data stays
    (folder / "reentry_summary.json.gz").write_bytes(b"truncated")
    assert reloader.check_now() == "refused"
    assert client.get("/data/reentry_summary.json").status_code == 200
    assert reloader.check_now() == "refused before"


D084_FIELDS = ("length_m", "diameter_m", "span_m", "shape", "estimated_standard_magnitude")


def test_schema_4_objects_load_with_a_warning_then_schema_5_swaps_in(tmp_path, client, app_module, restore_app_data,
                                                                      capsys):
    """D-084 deploy order: the app (contract schema 5) is merged before the pipeline publishes schema 5, so it first
    starts on a schema 4 objects file. That loads with a contract warning, no crash: the tracker, the Passes page and
    /data/objects.json all work, without the brightness fields (the Passes page then falls back as D-085 says). The
    first schema 5 export is then swapped in."""
    folder = tmp_path / "app"
    shutil.copytree(APP_DATA_DIR, folder)
    schema5 = {name: (folder / name).read_bytes() for name in ("objects.json.gz", "objects.json.br")}
    old = json.loads(gzip.decompress(schema5["objects.json.gz"]))
    old["schema"] = 4
    old["records"] = [{k: v for k, v in r.items() if k not in D084_FIELDS} for r in old["records"]]
    for enc, body in encoded(old).items():
        (folder / ("objects.json.gz" if enc == "gzip" else "objects.json.br")).write_bytes(body)

    source = DirSource(folder)
    shared = SharedState(source.identity(), root=tmp_path / "state")
    state.set_app_data(data_reload.load_initial(state.initialise_app_data, source, shared))
    out = capsys.readouterr().out
    assert "loaded with problems" in out and "objects: envelope breaks its contract at schema" in out
    served = json.loads(gzip.decompress(client.get("/data/objects.json", headers={"Accept-Encoding": "gzip"}).data))
    assert served["schema"] == 4 and "estimated_standard_magnitude" not in served["records"][0]
    for path in ("/passes", "/sat_visualisation", "/in-orbit/faq"):
        assert app_module.display_page(path) is not None, path   # the pages render on this data
    assert client.post("/download/objects.csv", data={"spec": "{}"}).status_code in (200, 400)

    # the pipeline's first schema 5 run
    for name, body in schema5.items():
        (folder / name).write_bytes(body)
    reloader = Reloader(source, state.initialise_app_data, current=lambda: state._app_data_cache,
                        install=state.set_app_data, shared=shared, after_swap=state._keep_current_satrecs)
    assert reloader.check_now() == "reloaded"
    served = json.loads(gzip.decompress(client.get("/data/objects.json", headers={"Accept-Encoding": "gzip"}).data))
    assert served["schema"] >= 5 and all(f in served["records"][0] for f in D084_FIELDS)   # the sample (6 since D-120)


def test_schema_5_objects_load_with_operators_at_launch_then_schema_6_swaps_in(tmp_path, client, app_module,
                                                                               restore_app_data, capsys):
    """D-120 as built (today's operator, schema 6) deploy order: the app is merged before the pipeline publishes schema
    6, so it first starts on a schema 5 objects file. That loads with a contract warning: the tracker, the Fleets pages
    and the Operator filter work on the operator at launch (state.upgrade_pre_today_operator; the worker does the
    same). The first schema 6 export then swaps in and the operator pages go by today's operator."""
    from app.core.state import get_app_data
    folder = tmp_path / "app"
    shutil.copytree(APP_DATA_DIR, folder)
    schema6 = {name: (folder / name).read_bytes() for name in ("objects.json.gz", "objects.json.br")}
    old = json.loads(gzip.decompress(schema6["objects.json.gz"]))
    old["schema"] = 5
    old["records"] = [{k: v for k, v in r.items() if k != "current_operator_group_name"} for r in old["records"]]
    for enc, body in encoded(old).items():
        (folder / ("objects.json.gz" if enc == "gzip" else "objects.json.br")).write_bytes(body)

    source = DirSource(folder)
    shared = SharedState(source.identity(), root=tmp_path / "state")
    state.set_app_data(data_reload.load_initial(state.initialise_app_data, source, shared))
    out = capsys.readouterr().out
    assert "objects: envelope breaks its contract at schema" in out
    store = get_app_data()["data"]["fleet_pages"]
    assert store is not None and not store.today and store.op_field == "operator_group_name"
    assert "INTELSAT" in get_app_data()["filter"]["options"]["operator"]          # the operator at launch
    assert client.get("/fleets/operator").status_code == 200
    for path in ("/sat_visualisation", "/fleets"):
        assert path == "/fleets" or app_module.display_page(path) is not None

    for name, body in schema6.items():   # the pipeline's first schema 6 run
        (folder / name).write_bytes(body)
    reloader = Reloader(source, state.initialise_app_data, current=lambda: state._app_data_cache,
                        install=state.set_app_data, shared=shared, after_swap=state._keep_current_satrecs)
    assert reloader.check_now() == "reloaded"
    store = get_app_data()["data"]["fleet_pages"]
    assert store.today and store.op_field == "current_operator_group_name"
    assert "Intelsat SA (US)" in get_app_data()["filter"]["options"]["operator"]   # today's operator


def test_every_request_pokes_the_reloader(client, monkeypatch):
    pokes = []
    monkeypatch.setattr(state, "_reloader", type("R", (), {"poke": lambda self: pokes.append(1)})())
    client.get("/robots.txt")
    client.get("/data/objects.json")
    assert len(pokes) == 2


# ---- production: gunicorn workers restart one at a time (Linux only: gunicorn needs fork) -------------------------

def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.skipif(sys.platform == "win32", reason="gunicorn runs on Linux and macOS only")
def test_gunicorn_workers_restart_onto_new_data(tmp_path):
    """The Procfile's server (2 workers, threads) in restart mode, on the sample: a dataset the pipeline adds is
    served by every worker within a few check intervals, by new worker processes, with no failed request."""
    import urllib.error
    import urllib.request
    folder = tmp_path / "app"
    copy_sample_before_reentries(folder)
    port = _free_port()
    env = {**os.environ, "SATTRACK_APP_DATA_DIR": str(folder), "SATTRACK_DATA_RELOAD": "restart",
           "SATTRACK_DATA_CHECK_SECONDS": "1", "SATTRACK_RELOAD_STATE_DIR": str(tmp_path / "state"),
           "PYTHONPATH": str(REPO_ROOT)}
    env.pop("SATTRACK_S3_BUCKET", None)
    log_path = tmp_path / "gunicorn.log"
    log_file = open(log_path, "wb")   # a file, not a pipe: a full pipe would stall the server
    proc = subprocess.Popen([sys.executable, "-m", "gunicorn", "run_app:server", "--workers", "2", "--threads", "4",
                             "--bind", f"127.0.0.1:{port}", "--graceful-timeout", "5",
                             "--access-logfile", "-", "--access-logformat", "%(t)s pid %(p)s %(r)s %(s)s"],
                            cwd=REPO_ROOT, env=env, stdout=log_file, stderr=subprocess.STDOUT)

    def get(path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=30) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    try:
        deadline = time.time() + 120
        while time.time() < deadline:
            try:
                if get("/data/objects.json") == 200:
                    break
            except OSError:
                time.sleep(0.5)
        else:
            pytest.fail("gunicorn did not start")
        assert get("/data/reentry_summary.json") == 404
        for enc, body in encoded(envelope("reentry_summary", [REENTRY_RECORD])).items():
            (folder / ("reentry_summary.json.gz" if enc == "gzip" else "reentry_summary.json.br")).write_bytes(body)
        deadline = time.time() + 180
        streak = 0

        def restarts():
            return log_path.read_text(encoding="utf-8", errors="replace").count("restarting this worker to load it")

        while time.time() < deadline and not (streak >= 20 and restarts() >= 2):
            try:
                status = get("/data/reentry_summary.json")
            except OSError as exc:
                log = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
                pytest.fail(f"a request failed during the restart at {time.time():.3f} ({exc!r}); gunicorn log:\n"
                            + "\n".join(log[-60:]))
            assert status in (200, 404), f"a request failed during the restart: {status}"
            streak = streak + 1 if status == 200 else 0
            time.sleep(0.2)
        assert streak >= 20, "not every worker serves the new dataset"
    finally:
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=60)
        log_file.close()
    out = log_path.read_text(encoding="utf-8", errors="replace")
    assert out.count("restarting this worker to load it") >= 2, out[-3000:]

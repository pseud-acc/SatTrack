"""Tests: infra/state/sattrack_state.py, the script that decides what goes live (pull before a run, push after it).

Scope: the run gate (3 hours, D-078) and pull verification; which builds are promoted (ok / warn / error / crash / failed
integrity check); the manifest compare-and-swap that stops a concurrent run overwriting a newer commit; the dry
run; private logs; raw history; publishing the app data (both CSVs from one run, pointer written last, a bad
export leaves the app data untouched); the one-time seed.

S3 is a fake client (below) that keeps versions, ETags and conditional writes (If-Match / If-None-Match) the way
S3 does, checks the SHA-256 sent with each upload, and records the order of writes. The live and ops databases
are real DuckDB files. Expected outcomes are written out in each test.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.util
import io
import json
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb
import pytest

# ---- botocore: the script only catches ClientError and reads its error code. Use the real class when installed
# (CI's test environment doesn't have boto3), else a stand-in with the same .response shape.
try:
    from botocore.exceptions import ClientError
except ImportError:
    class ClientError(Exception):
        def __init__(self, error_response, operation_name):
            super().__init__(f"{operation_name}: {error_response['Error']['Code']}")
            self.response = error_response
    _exc = types.ModuleType("botocore.exceptions")
    _exc.ClientError = ClientError
    sys.modules.setdefault("botocore", types.ModuleType("botocore"))
    sys.modules["botocore.exceptions"] = _exc

SCRIPT = Path(__file__).resolve().parents[1] / "sattrack_state.py"
spec = importlib.util.spec_from_file_location("sattrack_state", SCRIPT)
state = importlib.util.module_from_spec(spec)
spec.loader.exec_module(state)

BUCKET = "test-bucket"
NOW = datetime(2026, 11, 19, 3, 17, 52, tzinfo=timezone.utc)


def _err(code, op):
    return ClientError({"Error": {"Code": code}}, op)


class FakeS3:
    """In-memory S3 with versioning: get_object, put_object (IfMatch / IfNoneMatch / ChecksumSHA256),
    download_file (by VersionId). `writes` lists every successful put in order."""

    def __init__(self):
        self.objects = {}      # key -> list of (version_id, bytes, etag); last is current
        self.writes = []
        self._n = 0

    def _current(self, key):
        return self.objects[key][-1] if self.objects.get(key) else None

    def get_object(self, Bucket, Key, VersionId=None):
        assert Bucket == BUCKET
        cur = self._current(Key)
        if cur is None:
            raise _err("NoSuchKey", "GetObject")
        return {"Body": io.BytesIO(cur[1]), "ETag": cur[2], "VersionId": cur[0]}

    def put_object(self, Bucket, Key, Body, IfMatch=None, IfNoneMatch=None, ChecksumSHA256=None, ContentType=None):
        assert Bucket == BUCKET
        data = Body if isinstance(Body, bytes) else Body.read()
        cur = self._current(Key)
        if IfNoneMatch == "*" and cur is not None:
            raise _err("PreconditionFailed", "PutObject")
        if IfMatch is not None and (cur is None or cur[2] != IfMatch):
            raise _err("PreconditionFailed", "PutObject")
        if ChecksumSHA256 is not None:
            assert base64.b64decode(ChecksumSHA256) == hashlib.sha256(data).digest(), f"bad checksum for {Key}"
        self._n += 1
        version, etag = f"v{self._n}", f'"{hashlib.md5(data).hexdigest()}"'
        self.objects.setdefault(Key, []).append((version, data, etag))
        self.writes.append(Key)
        return {"VersionId": version, "ETag": etag}

    def download_file(self, bucket, key, dest, ExtraArgs=None):
        assert bucket == BUCKET
        version = (ExtraArgs or {}).get("VersionId")
        data = next(d for v, d, _ in self.objects[key] if v == version)
        Path(dest).write_bytes(data)

    # helpers for tests
    def body(self, key):
        return self._current(key)[1]

    def json(self, key):
        return json.loads(self.body(key))

    def versions(self, key):
        return [v for v, _, _ in self.objects.get(key, [])]


# ---- databases -------------------------------------------------------------------------------------------------

def make_ops(path: Path, runs: list[tuple[str, str, datetime]]):
    """Ops DB with audit.pipeline_run rows (run_id, status, started_at)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    with duckdb.connect(str(path)) as con:
        con.execute("create schema audit")
        con.execute("create table audit.pipeline_run (run_id varchar primary key, started_at timestamp, "
                    "finished_at timestamp, status varchar, trigger varchar, git_sha varchar, versions varchar, "
                    "stages varchar)")
        for run_id, status, started in runs:
            con.execute("insert into audit.pipeline_run (run_id, started_at, status) values (?, ?, ?)",
                        [run_id, started.replace(tzinfo=None), status])


def make_live(path: Path, master_rows=3, gp_rows=4, tag="build"):
    """Live DB with the two marts the integrity check requires; `tag` makes each build's bytes distinct."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    with duckdb.connect(str(path)) as con:
        con.execute("create schema marts; create schema marts_tracking")
        con.execute("create table marts.fct__satellite_master (satcat_id integer, tag varchar)")
        con.execute("create table marts_tracking.fct__gp_elements (satcat_id integer, tag varchar)")
        for i in range(master_rows):
            con.execute("insert into marts.fct__satellite_master values (?, ?)", [i, tag])
        for i in range(gp_rows):
            con.execute("insert into marts_tracking.fct__gp_elements values (?, ?)", [i, tag])


# ---- fixtures --------------------------------------------------------------------------------------------------

PRIOR = "run_2026-11-18T231949Z"
PRIOR_AT = datetime(2026, 11, 18, 23, 19, 49)


@pytest.fixture
def env(tmp_path, monkeypatch):
    """A committed state in fake S3 (as after the 18 Nov 23:19 run), a data dir, and the script's clock."""
    s3 = FakeS3()
    monkeypatch.setattr(state, "s3", lambda: s3)
    monkeypatch.setattr(state, "utcnow", lambda: NOW)
    monkeypatch.setenv("SATTRACK_S3_BUCKET", BUCKET)
    data = tmp_path / "data"
    monkeypatch.setenv("SATTRACK_DATA_DIR", str(data))
    out = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    for var in ("GITHUB_RUN_ID", "GITHUB_SHA", "SATTRACK_TRIGGER"):
        monkeypatch.delenv(var, raising=False)

    # committed state: live + ops DBs and a manifest naming their versions
    seed = tmp_path / "seed"
    make_live(seed / "sattrack.duckdb", tag="committed")
    make_ops(seed / "sattrack_ops.duckdb", [(PRIOR, "warn", PRIOR_AT)])
    live = state.put_file(s3, state.LIVE_KEY, seed / "sattrack.duckdb")
    live["run_id"] = PRIOR
    manifest = {"schema": 1, "live": live, "ops": state.put_file(s3, state.OPS_KEY, seed / "sattrack_ops.duckdb"),
                "last_ok_at": (NOW - timedelta(hours=27)).isoformat(),
                "last_run": {"run_id": PRIOR, "status": "warn", "promoted_live": True}}
    s3.put_object(Bucket=BUCKET, Key=state.MANIFEST_KEY, Body=json.dumps(manifest).encode())
    s3.writes.clear()
    return types.SimpleNamespace(s3=s3, data=data, out=out, manifest=manifest)


def outputs(env):
    return dict(l.split("=", 1) for l in env.out.read_text().split()) if env.out.exists() else {}


def pull(force=False, min_hours=None):
    """min_hours: the script's own default, as the workflow runs it (`sattrack_state.py pull`, no --min-hours)."""
    return state.cmd_pull(argparse.Namespace(
        force=force, min_hours=state.MIN_HOURS_BETWEEN_RUNS if min_hours is None else min_hours))


def push(exit_code=0, log_file=None, dry_run=False, keep_run_gate=False):
    return state.cmd_push(argparse.Namespace(pipeline_exit=exit_code, log_file=log_file, dry_run=dry_run,
                                             keep_run_gate=keep_run_gate))


def run_pipeline(env, status="ok", run_id="run_2026-11-19T031752Z", live_ok=True, export=True, summary=True):
    """What run_pipeline.py leaves in the data dir: a new pipeline_run row, a rebuilt live DB, the run summary,
    raw history, report pages and the app export (CSVs + manifest with their SHA-256)."""
    wh = env.data / "warehouse"
    new_row = [] if run_id == PRIOR else [(run_id, status, NOW.replace(tzinfo=None))]   # PRIOR: crashed, no row
    make_ops(wh / "sattrack_ops.duckdb", [(PRIOR, "warn", PRIOR_AT)] + new_row)
    make_live(wh / "sattrack.duckdb", master_rows=3 if live_ok else 0, tag=run_id)
    if summary:
        log = env.data / "logs" / "2026" / "11" / "19" / f"{run_id}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(f"SatTrack run {run_id}\nresult    {status.upper()}\n", encoding="utf-8")
    raw = env.data / "raw_history" / "raw_spacetrack" / "gp" / f"{run_id}.parquet"
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_bytes(b"PAR1 fake parquet " + run_id.encode())
    for page in ("health/health.html", "health/health.json", "reports/data_summary.html"):
        (env.data / page).parent.mkdir(parents=True, exist_ok=True)
        (env.data / page).write_text(f"{page} {run_id}", encoding="utf-8")
    if export:
        app = env.data / "app"
        app.mkdir(parents=True, exist_ok=True)
        (app / "satcat_tle.csv").write_text("SatCatId,ObjectName\n25544,ISS (ZARYA)\n", encoding="utf-8")
        (app / "last_data_update.csv").write_text("Source,Last Download,Last Update\n", encoding="utf-8")
        for name in ("objects.json.br", "objects.json.gz"):
            (app / name).write_bytes(b"fake " + name.encode() + run_id.encode())
        files = [{"file": n, "rows": r, "sha256": state.sha256_file(app / n)}
                 for n, r in (("satcat_tle.csv", 1), ("last_data_update.csv", 0))]
        files += [{"file": n, "rows": 1, "sha256": state.sha256_file(app / n), "dataset": "objects", "schema": 1}
                  for n in ("objects.json.br", "objects.json.gz")]
        (app / "manifest.json").write_text(json.dumps({"run_id": run_id, "generated_at": NOW.isoformat(),
                                                       "files": files}), encoding="utf-8")
    return run_id


# ---- pull ------------------------------------------------------------------------------------------------------

def test_pull_without_committed_state_refuses_to_run(env):
    env.s3.objects.pop(state.MANIFEST_KEY)
    assert pull() == 1
    assert outputs(env) == {"run": "false"}
    assert not (env.data / "warehouse").exists()


def test_the_gate_is_three_hours():
    """D-078: half the 6 hours between scheduled runs. The limits it has to sit between are in
    pipeline/ingestion/tests/test_run_cadence.py; this pins the number the cases below are written for."""
    assert state.MIN_HOURS_BETWEEN_RUNS == 3.0


@pytest.mark.parametrize("hours_ago, force, runs", [
    (1, False, False),      # a manual run an hour before a scheduled one -> the scheduled run is skipped
    (2.9, False, False),
    (3.1, False, True),
    (4.9, False, True),     # the run before was dispatched an hour late (EventBridge retries for up to an hour)
    (5.9, False, True),     # the usual case: data went live 5 minutes into the run 6 hours ago
    (1, True, True),        # force overrides the gate
], ids=["1h", "2.9h", "3.1h", "4.9h-after-a-late-run", "5.9h-scheduled", "1h-forced"])
def test_pull_gate(env, hours_ago, force, runs):
    manifest = dict(env.manifest, last_promoted_at=(NOW - timedelta(hours=hours_ago)).isoformat())
    env.s3.put_object(Bucket=BUCKET, Key=state.MANIFEST_KEY, Body=json.dumps(manifest).encode())
    assert pull(force=force) == 0
    assert outputs(env) == {"run": "true" if runs else "false"}
    assert (env.data / "warehouse" / "sattrack.duckdb").exists() == runs


def test_pull_gate_length_can_be_set_for_one_run(env):
    """--min-hours still overrides the default (e.g. 12, the gate of the daily schedule before D-078)."""
    manifest = dict(env.manifest, last_promoted_at=(NOW - timedelta(hours=5.9)).isoformat())
    env.s3.put_object(Bucket=BUCKET, Key=state.MANIFEST_KEY, Body=json.dumps(manifest).encode())
    assert pull(min_hours=12.0) == 0 and outputs(env) == {"run": "false"}


def test_pull_gate_counts_from_the_last_promoted_run_not_the_last_ok_run(env):
    """A warn run 2 h ago (enrichment held) blocks the next run, though the last ok run was 27 h ago."""
    manifest = dict(env.manifest, last_promoted_at=(NOW - timedelta(hours=2)).isoformat())
    env.s3.put_object(Bucket=BUCKET, Key=state.MANIFEST_KEY, Body=json.dumps(manifest).encode())
    assert pull() == 0 and outputs(env) == {"run": "false"}


@pytest.mark.parametrize("hours_ago, runs", [(2, False), (3.1, True)], ids=["2h", "3.1h"])
def test_pull_gate_falls_back_to_last_ok_at_for_an_older_manifest(env, hours_ago, runs):
    """The manifest in S3 today has no last_promoted_at until the first push after this change."""
    manifest = dict(env.manifest, last_ok_at=(NOW - timedelta(hours=hours_ago)).isoformat())
    assert "last_promoted_at" not in manifest
    env.s3.put_object(Bucket=BUCKET, Key=state.MANIFEST_KEY, Body=json.dumps(manifest).encode())
    assert pull() == 0 and outputs(env) == {"run": "true" if runs else "false"}


def test_pull_with_no_gate_time_runs(env):
    manifest = dict(env.manifest, last_ok_at=None, last_promoted_at=None)
    env.s3.put_object(Bucket=BUCKET, Key=state.MANIFEST_KEY, Body=json.dumps(manifest).encode())
    assert pull() == 0 and outputs(env) == {"run": "true"}


def test_pull_downloads_committed_versions_and_records_the_pull(env):
    assert pull() == 0
    wh = env.data / "warehouse"
    assert state.sha256_file(wh / "sattrack.duckdb") == env.manifest["live"]["sha256"]
    assert state.sha256_file(wh / "sattrack_ops.duckdb") == env.manifest["ops"]["sha256"]
    marker = json.loads((env.data / ".state" / "pull.json").read_text())
    assert marker["etag"] == env.s3.get_object(Bucket=BUCKET, Key=state.MANIFEST_KEY)["ETag"]
    assert marker["prior_run_id"] == PRIOR and marker["manifest"] == env.manifest


def put_own_files(env, monkeypatch, tmp_path, **bodies):
    """Pins for made-up files, uploaded where the pins say."""
    pins = [{"dataset": n, "version": "v1", "file": f"{n}.csv", "sha256": hashlib.sha256(b).hexdigest()} for n, b in bodies.items()]
    path = tmp_path / "files.json"
    path.write_text(json.dumps(pins))
    monkeypatch.setattr(state, "OWN_PINS_PATH", path)
    for pin in state.own_files():
        env.s3.put_object(Bucket=BUCKET, Key=pin["key"], Body=bodies[pin["dataset"]])
    return {p["dataset"]: p["key"] for p in state.own_files()}


def test_pull_fetches_the_pinned_reference_files(env, monkeypatch, tmp_path):
    keys = put_own_files(env, monkeypatch, tmp_path, table=b"a,b\n1,2\n")
    assert keys["table"].startswith("warehouse/reference/table/v1_") and pull() == 0
    assert (env.data / "reference" / "table.csv").read_bytes() == b"a,b\n1,2\n"


@pytest.mark.parametrize("problem", ["missing", "changed"])
@pytest.mark.parametrize("earlier", [True, False])
def test_a_reference_file_that_cannot_be_used_never_stops_the_pull(env, monkeypatch, tmp_path, capsys, problem, earlier):
    key = put_own_files(env, monkeypatch, tmp_path, table=b"new")["table"]
    if problem == "missing":
        del env.s3.objects[key]
    else:
        env.s3.put_object(Bucket=BUCKET, Key=key, Body=b"other")
    if earlier:   # the warehouse holds the last good copy
        db = tmp_path / "with_copy.duckdb"
        make_live(db)
        with duckdb.connect(str(db)) as con:
            con.execute("create schema reference_data; create table reference_data.source_file (dataset varchar, version varchar, body blob)")
            con.execute("insert into reference_data.source_file values ('table', 'v0', ?)", [b"old"])
        manifest = dict(env.manifest, live=state.put_file(env.s3, state.LIVE_KEY, db))
        env.s3.put_object(Bucket=BUCKET, Key=state.MANIFEST_KEY, Body=json.dumps(manifest).encode())
    assert pull() == 0
    path = env.data / "reference" / "table.csv"
    assert path.read_bytes() == b"old" if earlier else not path.exists()
    assert ("kept v0" if earlier else "no earlier copy") in capsys.readouterr().out


def test_the_pins_give_the_same_addresses_as_the_pipelines(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "pipeline" / "ingestion"))
    from sattrack_ingest.config import OWN_REFERENCE_FILES
    assert [p["key"] for p in state.own_files()] == [p.url for p in OWN_REFERENCE_FILES]


def test_pull_refuses_a_download_that_fails_its_checksum(env):
    manifest = dict(env.manifest, live=dict(env.manifest["live"], sha256="0" * 64))
    env.s3.put_object(Bucket=BUCKET, Key=state.MANIFEST_KEY, Body=json.dumps(manifest).encode())
    with pytest.raises(SystemExit, match="checksum mismatch for warehouse/sattrack.duckdb"):
        pull()
    assert not (env.data / "warehouse" / "sattrack.duckdb").exists()   # the unverified file is deleted


# ---- push: what gets promoted ----------------------------------------------------------------------------------

def test_push_ok_run_promotes_everything_and_moves_the_gate(env):
    pull()
    run_id = run_pipeline(env, status="ok")
    assert push() == 0
    m = env.s3.json(state.MANIFEST_KEY)
    assert m["live"]["run_id"] == run_id and m["live"]["sha256"] == state.sha256_file(env.data / "warehouse" / "sattrack.duckdb")
    assert m["ops"]["version_id"] == env.s3.versions(state.OPS_KEY)[-1]
    assert m["last_ok_at"] == NOW.isoformat() and m["last_promoted_at"] == NOW.isoformat()
    assert m["last_run"] == {"run_id": run_id, "status": "ok", "promoted_live": True, "at": NOW.isoformat(),
                             "github_run_id": None, "git_sha": None, "trigger": None}
    assert env.s3.json(state.APP_POINTER_KEY)["run_id"] == run_id
    assert env.s3.body("reports/health/health.html").decode().endswith(run_id)


@pytest.mark.parametrize("status, dry_run, made", [("ok", False, True), ("error", False, True), ("ok", True, False)])
def test_the_visits_page_is_made_after_every_committed_run_but_not_a_dry_one(env, monkeypatch, status, dry_run, made):
    """D-141: it is about visits, so a held build doesn't stop it."""
    calls = []
    monkeypatch.setattr(state.visits_page, "publish", lambda client, bucket, log, now: calls.append((bucket, now)))
    pull()
    run_pipeline(env, status=status)
    push(dry_run=dry_run)
    assert calls == ([(BUCKET, NOW)] if made else [])


def test_a_backfill_push_promotes_and_publishes_but_leaves_the_run_gate(env):
    """The close-pass backfill (D-111, close-pass-backfill.yml) never calls Space-Track: its push promotes the warehouse
    and publishes the app data as usual, but the next scheduled run's 3-hour gate still counts from the last real run."""
    pull()
    run_id = run_pipeline(env, status="ok", run_id="backfill_2026-12-24T040000Z")
    assert push(keep_run_gate=True) == 0
    m = env.s3.json(state.MANIFEST_KEY)
    assert m["live"]["run_id"] == run_id and m["last_run"]["promoted_live"] is True
    assert m.get("last_promoted_at") == env.manifest.get("last_promoted_at")
    assert m.get("last_ok_at") == env.manifest.get("last_ok_at")
    assert env.s3.json(state.APP_POINTER_KEY)["run_id"] == run_id


def test_push_warn_run_is_promoted_and_moves_the_gate(env):
    """18 Nov: enrichment held -> status warn. The build (fresh tracking) goes live and the gate moves;
    last_ok_at (the last fully ok run) stays."""
    pull()
    run_id = run_pipeline(env, status="warn")
    assert push() == 0
    m = env.s3.json(state.MANIFEST_KEY)
    assert m["live"]["run_id"] == run_id and m["last_run"]["promoted_live"] is True
    assert m["last_promoted_at"] == NOW.isoformat()
    assert m["last_ok_at"] == env.manifest["last_ok_at"]
    assert env.s3.json(state.APP_POINTER_KEY)["run_id"] == run_id


@pytest.mark.parametrize("status, exit_code", [("error", 1), ("error", 0)])
def test_push_failed_run_keeps_the_last_good_build(env, status, exit_code):
    pull()
    run_id = run_pipeline(env, status=status)
    assert push(exit_code) == (1 if exit_code else 0)
    m = env.s3.json(state.MANIFEST_KEY)
    assert m["live"] == env.manifest["live"]                       # last good build stays live
    assert m["ops"]["version_id"] == env.s3.versions(state.OPS_KEY)[-1]   # login backoff etc. remembered
    assert m["last_run"]["run_id"] == run_id and m["last_run"]["status"] == status
    assert m["last_run"]["promoted_live"] is False and "last_promoted_at" not in m   # gate does not move
    assert state.APP_POINTER_KEY not in env.s3.objects and "reports/health/health.html" not in env.s3.objects


def test_push_after_a_crash_records_it_and_promotes_nothing(env):
    """The pipeline never wrote a new pipeline_run row (crashed before finishing)."""
    pull()
    run_pipeline(env, status="ok", run_id=PRIOR, summary=False)   # same newest row as before the run
    console = env.data / "console.log"
    console.write_text("Traceback ...", encoding="utf-8")
    assert push(exit_code=1, log_file=str(console)) == 1
    m = env.s3.json(state.MANIFEST_KEY)
    assert m["live"] == env.manifest["live"]
    assert m["last_run"]["status"] == "crashed" and m["last_run"]["run_id"] is None
    assert any(k.startswith("logs/2026/11/19/") and k.endswith("_console.log") for k in env.s3.objects)


def test_push_holds_a_build_that_fails_the_integrity_check(env):
    pull()
    run_pipeline(env, status="ok", live_ok=False)        # fct__satellite_master empty
    assert push() == 0
    m = env.s3.json(state.MANIFEST_KEY)
    assert m["live"] == env.manifest["live"] and m["last_run"]["promoted_live"] is False
    assert m["last_ok_at"] == env.manifest["last_ok_at"] and "last_promoted_at" not in m
    assert state.APP_POINTER_KEY not in env.s3.objects


def test_push_with_an_unreadable_ops_db_commits_nothing(env):
    pull()
    run_pipeline(env)
    (env.data / "warehouse" / "sattrack_ops.duckdb").write_bytes(b"not a database")
    before = env.s3.body(state.MANIFEST_KEY)
    assert push() == 1
    assert env.s3.body(state.MANIFEST_KEY) == before
    assert state.OPS_KEY not in [w for w in env.s3.writes]


# ---- push: commit point, ordering, dry run, logs, raw history ----------------------------------------------------

def test_push_refuses_to_overwrite_a_newer_commit(env):
    """Another run committed after this one pulled: the If-Match on the pulled ETag fails, nothing changes."""
    pull()
    run_pipeline(env)
    newer = dict(env.manifest, last_run={"run_id": "run_other", "status": "ok", "promoted_live": True})
    env.s3.put_object(Bucket=BUCKET, Key=state.MANIFEST_KEY, Body=json.dumps(newer).encode())
    assert push() == 1
    assert env.s3.json(state.MANIFEST_KEY) == newer
    assert state.APP_POINTER_KEY not in env.s3.objects            # app data only after a successful commit


def test_push_order_manifest_then_app_csvs_then_pointer_last(env):
    pull()
    run_pipeline(env)
    push()
    w = env.s3.writes
    assert w.index(state.MANIFEST_KEY) < w.index("app/satcat_tle.csv")
    assert max(w.index("app/satcat_tle.csv"), w.index("app/last_data_update.csv"), w.index("app/objects.json.br"),
               w.index("app/objects.json.gz"), w.index("app/manifest.json")) < w.index(state.APP_POINTER_KEY)
    assert w[-1] == state.APP_POINTER_KEY


def test_app_pointer_names_the_exact_versions_and_checksums(env):
    pull()
    run_id = run_pipeline(env)
    push()
    p = env.s3.json(state.APP_POINTER_KEY)
    assert p["run_id"] == run_id and p["export_run_id"] == run_id and p["published_at"] == NOW.isoformat()
    for name in state.APP_CSVS:
        entry = p["files"][name]
        assert entry["version_id"] == env.s3.versions(f"app/{name}")[-1]
        assert entry["sha256"] == hashlib.sha256(env.s3.body(f"app/{name}")).hexdigest()
    assert p["files"]["satcat_tle.csv"]["rows"] == 1
    for name in ("objects.json.br", "objects.json.gz"):        # the browser datasets go live with the CSVs
        entry = p["files"][name]
        assert entry["version_id"] == env.s3.versions(f"app/{name}")[-1]
        assert entry["sha256"] == hashlib.sha256(env.s3.body(f"app/{name}")).hexdigest()
        assert entry["dataset"] == "objects" and entry["schema"] == 1
    assert "dataset" not in p["files"]["satcat_tle.csv"]


def test_a_bad_dataset_file_leaves_the_app_data_unchanged(env):
    """A dataset file that doesn't match the export's checksum stops the whole app publish, CSVs included."""
    pull()
    run_pipeline(env)
    (env.data / "app" / "objects.json.br").write_bytes(b"truncated")
    assert push() == 0
    assert not any(k.startswith("app/") for k in env.s3.objects)


def test_a_bad_export_leaves_the_app_data_unchanged(env):
    """A CSV that doesn't match the export's own checksum: DB and manifest are committed, app data is not."""
    pull()
    run_pipeline(env)
    (env.data / "app" / "satcat_tle.csv").write_text("SatCatId,ObjectName\n", encoding="utf-8")
    assert push() == 0
    assert env.s3.json(state.MANIFEST_KEY)["last_run"]["promoted_live"] is True
    assert not any(k.startswith("app/") for k in env.s3.objects)


def test_dry_run_uploads_only_the_log(env):
    pull()
    run_id = run_pipeline(env)
    before = env.s3.body(state.MANIFEST_KEY)
    assert push(dry_run=True) == 0
    assert env.s3.writes == [f"logs/2026/11/19/{run_id}.log"]
    assert env.s3.body(state.MANIFEST_KEY) == before


def test_raw_history_is_uploaded_write_once_even_for_a_held_build(env):
    pull()
    run_id = run_pipeline(env, status="error")
    push(exit_code=1)
    assert f"raw_history/raw_spacetrack/gp/{run_id}.parquet" in env.s3.objects


ORBIT_FILE = "spacetrack_gp/year=2026/month=11/run_2026-11-19T031752Z.parquet"


def write_orbit_history(env, rel=ORBIT_FILE):
    """What run_pipeline.py's orbit_history stage leaves: one write-once file under <data>/orbit_history/."""
    f = env.data / "orbit_history" / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(b"PAR1 fake orbit history " + rel.encode())
    return f


class DenyOrbitHistory(FakeS3):
    """The bucket as it is before the D-087 template change: the role may not write orbit_history/."""

    def put_object(self, Bucket, Key, Body, **kw):
        if Key.startswith("orbit_history/"):
            raise _err("AccessDenied", "PutObject")
        return super().put_object(Bucket, Key, Body, **kw)


def test_orbit_history_is_uploaded_write_once_before_the_warehouse_even_for_a_held_build(env):
    pull()
    run_pipeline(env, status="error")
    write_orbit_history(env)
    push(exit_code=1)
    assert f"orbit_history/{ORBIT_FILE}" in env.s3.objects
    assert env.s3.writes.index(f"orbit_history/{ORBIT_FILE}") < env.s3.writes.index(state.OPS_KEY)


def test_orbit_history_upload_is_create_only(env):
    pull()
    run_pipeline(env)
    write_orbit_history(env)
    env.s3.put_object(Bucket=BUCKET, Key=f"orbit_history/{ORBIT_FILE}", Body=b"already there")
    before = env.s3.body(state.MANIFEST_KEY)
    with pytest.raises(ClientError):
        push()
    assert env.s3.body(f"orbit_history/{ORBIT_FILE}") == b"already there"
    assert env.s3.body(state.MANIFEST_KEY) == before        # nothing promoted: the next run keeps the sets again


def test_orbit_history_is_skipped_with_a_warning_while_the_bucket_rule_is_missing(env, monkeypatch, capsys):
    denying = DenyOrbitHistory()
    denying.objects, denying._n = env.s3.objects, env.s3._n
    monkeypatch.setattr(state, "s3", lambda: denying)
    pull()
    run_id = run_pipeline(env)
    write_orbit_history(env)
    write_orbit_history(env, "spacetrack_gp/year=2026/month=11/run_2026-11-19T091752Z.parquet")
    assert push() == 0                                          # the run is not failed
    assert not any(k.startswith("orbit_history/") for k in denying.objects)
    assert denying.json(state.MANIFEST_KEY)["live"]["run_id"] == run_id   # everything else promoted as usual
    printed = capsys.readouterr().out
    assert printed.count("WARNING: not allowed to write orbit_history/") == 1


def test_no_orbit_history_folder_uploads_nothing_there(env):
    pull()
    run_pipeline(env)
    push()
    assert not any(k.startswith("orbit_history/") for k in env.s3.objects)


def test_run_metadata_comes_from_the_workflow(env, monkeypatch):
    monkeypatch.setenv("GITHUB_RUN_ID", "44419709887")
    monkeypatch.setenv("GITHUB_SHA", "a730304")
    monkeypatch.setenv("SATTRACK_TRIGGER", "manual")
    pull()
    run_pipeline(env)
    push()
    last = env.s3.json(state.MANIFEST_KEY)["last_run"]
    assert (last["github_run_id"], last["git_sha"], last["trigger"]) == ("44419709887", "a730304", "manual")


# ---- seed ------------------------------------------------------------------------------------------------------

def test_seed_refuses_when_state_exists(env):
    with pytest.raises(SystemExit, match="state already exists"):
        state.cmd_seed(argparse.Namespace())


def test_seed_creates_the_first_manifest(env):
    env.s3.objects.pop(state.MANIFEST_KEY)
    wh = env.data / "warehouse"
    make_live(wh / "sattrack.duckdb", tag="laptop")
    make_ops(wh / "sattrack_ops.duckdb", [("run_laptop", "ok", PRIOR_AT)])
    assert state.cmd_seed(argparse.Namespace()) == 0
    m = env.s3.json(state.MANIFEST_KEY)
    assert m["live"]["run_id"] == "run_laptop" and m["last_ok_at"] is None and m["last_promoted_at"] is None
    assert m["last_run"]["trigger"] == "seed-from-laptop"


def test_seed_refuses_a_build_that_fails_the_integrity_check(env):
    env.s3.objects.pop(state.MANIFEST_KEY)
    wh = env.data / "warehouse"
    make_live(wh / "sattrack.duckdb", gp_rows=0)
    make_ops(wh / "sattrack_ops.duckdb", [("run_laptop", "ok", PRIOR_AT)])
    with pytest.raises(SystemExit, match="integrity check"):
        state.cmd_seed(argparse.Namespace())
    assert state.MANIFEST_KEY not in env.s3.objects


# ---- orbit history products (D-106) ------------------------------------------------------------------------------

def _history_run(data: Path, *, with_index=True, new_derived=("daily/year=2026/month=11/daily.parquet",)):
    app = data / "app_history"
    (app / "frozen").mkdir(parents=True)
    (app / "recent").mkdir(parents=True)
    (app / "frozen" / "25544.json.br").write_bytes(b"frozen")
    (app / "recent" / "0.json.br").write_bytes(b"recent")
    (app / "recent_manoeuvres.json.br").write_bytes(b"rm")
    if with_index:
        (app / "index.json").write_bytes(b'{"frozen_through": "2026-11-30"}')
    derived = data / "orbit_history_cache" / "_derived"
    derived.mkdir(parents=True, exist_ok=True)
    for rel in new_derived:
        (derived / rel).parent.mkdir(parents=True, exist_ok=True)
        (derived / rel).write_bytes(b"parquet:" + rel.encode())
    (derived / "_new_this_run.txt").write_text("\n".join(new_derived) + "\n", encoding="utf-8")


def test_history_publish_writes_index_last_and_derived_create_only(env):
    data = Path(state.data_dir())
    _history_run(data)
    s3 = FakeS3()
    got = state.publish_history(s3, data)
    assert got == {"derived": 1, "app_files": 3}
    assert s3.writes[0] == "orbit_history/_derived/daily/year=2026/month=11/daily.parquet"
    assert s3.writes[-1] == "app/history/index.json"   # last: the app never sees an index ahead of its files
    assert set(s3.writes[1:-1]) == {"app/history/frozen/25544.json.br", "app/history/recent/0.json.br",
                                    "app/history/recent_manoeuvres.json.br"}


def test_history_publish_keeps_existing_derived_files(env):
    data = Path(state.data_dir())
    _history_run(data)
    s3 = FakeS3()
    s3.put_object(Bucket=BUCKET, Key="orbit_history/_derived/daily/year=2026/month=11/daily.parquet", Body=b"older")
    got = state.publish_history(s3, data)
    assert got["derived"] == 0   # write-once: the existing file is kept, not an error
    assert s3.body("orbit_history/_derived/daily/year=2026/month=11/daily.parquet") == b"older"


def test_history_publish_without_an_index_publishes_no_app_files(env):
    data = Path(state.data_dir())
    _history_run(data, with_index=False, new_derived=())
    s3 = FakeS3()
    assert state.publish_history(s3, data) == {"derived": 0, "app_files": 0}
    assert s3.writes == []


def test_history_publish_does_nothing_when_the_stage_did_not_run(env):
    s3 = FakeS3()
    assert state.publish_history(s3, Path(state.data_dir())) == {"derived": 0, "app_files": 0}
    assert s3.writes == []


def _push_history(env, *, status="ok", dry_run=False, log=True):
    data = Path(state.data_dir())
    _history_run(data)
    if status is not None:
        (data / "app_history_report.json").write_text(json.dumps({"status": status}), encoding="utf-8")
    log_file = data / "run.log"
    log_file.write_text("private", encoding="utf-8")
    return state.cmd_push_history(argparse.Namespace(log_file=str(log_file) if log else None, dry_run=dry_run))


class DenyAppHistory(FakeS3):
    """The role without write access to app/history/ (a missing IAM change)."""

    def put_object(self, Bucket, Key, Body, **kw):
        if Key.startswith("app/history/"):
            raise _err("AccessDenied", "PutObject")
        return super().put_object(Bucket, Key, Body, **kw)


def test_a_failed_history_publish_never_fails_a_committed_run(env, monkeypatch, capsys):
    """The 6-hourly step is on by default (D-106): a history publish that fails after the commit only warns."""
    denying = DenyAppHistory()
    denying.objects, denying._n = env.s3.objects, env.s3._n
    monkeypatch.setattr(state, "s3", lambda: denying)
    pull()
    run_id = run_pipeline(env)
    _history_run(Path(state.data_dir()), new_derived=())
    assert push() == 0
    assert denying.json(state.MANIFEST_KEY)["live"]["run_id"] == run_id
    assert "app/current.json" in denying.objects and "app/history/index.json" not in denying.objects
    assert "WARNING: orbit history not published (ClientError)" in capsys.readouterr().out


def test_push_history_publishes_index_last_and_never_touches_the_manifest(env):
    before = env.s3.body(state.MANIFEST_KEY)
    env.s3.writes.clear()
    assert _push_history(env) == 0
    assert env.s3.writes[0].startswith("logs/") and env.s3.writes[0].endswith("_orbit_history_monthly.log")
    assert env.s3.writes[-1] == "app/history/index.json"
    assert "orbit_history/_derived/daily/year=2026/month=11/daily.parquet" in env.s3.writes
    assert env.s3.body(state.MANIFEST_KEY) == before
    assert not any(w.startswith(("state/", "app/") ) and not w.startswith("app/history/") for w in env.s3.writes)


@pytest.mark.parametrize("status", ["warn", None])
def test_push_history_publishes_nothing_after_a_failed_or_skipped_build(env, status):
    env.s3.writes.clear()
    assert _push_history(env, status=status) == 1
    assert all(w.startswith("logs/") for w in env.s3.writes)   # the private log only


def test_push_history_dry_run_uploads_only_the_log(env):
    env.s3.writes.clear()
    assert _push_history(env, dry_run=True) == 0
    assert all(w.startswith("logs/") for w in env.s3.writes) and len(env.s3.writes) == 1


# ---- fleet_profiles (D-134), launches_past (D-135), fcc_filings (D-140), the re-entry files (D-138): a run without one keeps naming the last one published -------

def add_dataset(env, dataset, text="one"):
    app = env.data / "app"
    m = json.loads((app / "manifest.json").read_text(encoding="utf-8"))
    for n in state.kept_files(dataset):
        (app / n).write_bytes(f"{text} {n}".encode())
        m["files"].append({"file": n, "rows": 39, "sha256": state.sha256_file(app / n), "dataset": dataset, "schema": 1})
    (app / "manifest.json").write_text(json.dumps(m), encoding="utf-8")


def entries(env, dataset):
    return {n: e for n, e in env.s3.json(state.APP_POINTER_KEY)["files"].items() if n in state.kept_files(dataset)}


@pytest.mark.parametrize("dataset, other", [("fleet_profiles", "launches_past"), ("launches_past", "fleet_profiles"),
                                            ("fcc_filings", "launches_past"), ("reentries_past", "reentry_messages"),
                                            ("reentry_messages", "reentry_objects"), ("reentry_objects", "reentries_past")])
def test_a_run_without_a_kept_dataset_keeps_naming_the_last_one(env, capsys, dataset, other):
    pull()
    run_pipeline(env)
    add_dataset(env, dataset)
    add_dataset(env, other)
    assert push() == 0
    first, others = entries(env, dataset), entries(env, other)
    assert set(first) == set(state.kept_files(dataset)) and first[f"{dataset}.json.gz"]["dataset"] == dataset
    assert env.s3.json(state.kept_key(dataset))["files"] == first
    env.s3.writes.clear()

    next_run(env, "run_2026-11-19T091752Z")
    add_dataset(env, other, "two")   # only `dataset` is missing: the other one still moves on
    assert push() == 0
    p = env.s3.json(state.APP_POINTER_KEY)
    assert p["run_id"] == "run_2026-11-19T091752Z" and entries(env, dataset) == first and entries(env, other) != others
    assert not any(dataset in w for w in env.s3.writes)
    assert f"{dataset} is not in this run's export: the pointer keeps naming the last one published" in capsys.readouterr().out

    next_run(env, "run_2026-11-19T151752Z")
    add_dataset(env, dataset, "three")
    assert push() == 0
    assert entries(env, dataset) != first and env.s3.json(state.kept_key(dataset))["files"] == entries(env, dataset)


@pytest.mark.parametrize("dataset", state.KEPT_DATASETS)
def test_before_the_first_kept_dataset_the_pointer_names_none(env, dataset):
    pull()
    run_pipeline(env)
    assert push() == 0
    assert not entries(env, dataset) and state.kept_key(dataset) not in env.s3.writes


def test_the_fleets_record_keeps_its_published_address():
    assert state.kept_key("fleet_profiles") == "warehouse/fleet_profiles_published.json"   # written by runs since 28 Dec 2026


# ---- close-pass history day files (D-111): checked against the run's index, uploaded before the pointer -----------

def add_close_pass_history(env, days=("2026-11-18", "2026-11-19"), tamper=None):
    """What the pipeline's history step and export leave: day files in DATA_DIR/app_close_pass_history and the
    close_pass_history_index dataset (with the files' SHA-256s) in the export, listed in its manifest."""
    import gzip
    folder = env.data / state.CLOSE_PASS_HISTORY_DIR
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for day in days:
        br, gz = f"br {day}".encode(), f"gz {day}".encode()
        (folder / f"{day}.json.br").write_bytes(br)
        (folder / f"{day}.json.gz").write_bytes(gz)
        rows.append({"day": day, "br_sha256": hashlib.sha256(br).hexdigest(), "gz_sha256": hashlib.sha256(gz).hexdigest()})
    if tamper:
        (folder / tamper).write_bytes(b"something else")
    app = env.data / "app"
    body = json.dumps({"dataset": "close_pass_history_index", "records": rows}).encode()
    (app / "close_pass_history_index.json.gz").write_bytes(gzip.compress(body, mtime=0))
    (app / "close_pass_history_index.json.br").write_bytes(b"br index")
    m = json.loads((app / "manifest.json").read_text(encoding="utf-8"))
    m["files"] += [{"file": n, "rows": len(rows), "sha256": state.sha256_file(app / n),
                    "dataset": "close_pass_history_index", "schema": 1}
                   for n in ("close_pass_history_index.json.br", "close_pass_history_index.json.gz")]
    (app / "manifest.json").write_text(json.dumps(m), encoding="utf-8")


def test_day_files_go_up_before_the_export_and_the_pointer(env):
    pull()
    run_pipeline(env)
    add_close_pass_history(env)
    push()
    w = env.s3.writes
    days = [k for k in w if k.startswith(state.CLOSE_PASS_HISTORY_PREFIX)]
    assert sorted(days) == [f"app/close_passes/history/2026-11-1{d}.json.{e}" for d in (8, 9) for e in ("br", "gz")]
    assert max(w.index(k) for k in days) < w.index("app/close_pass_history_index.json.gz") < w.index(state.APP_POINTER_KEY)
    assert env.s3.body("app/close_passes/history/2026-11-18.json.br") == b"br 2026-11-18"
    assert env.s3.json(state.APP_POINTER_KEY)["files"]["close_pass_history_index.json.gz"]["dataset"] == \
        "close_pass_history_index"


HISTORY_INDEX_FILES = ["app/close_pass_history_index.json.br", "app/close_pass_history_index.json.gz"]


def next_run(env, run_id):
    """A later run in the same data dir: pull again (raw history from the run before is already in S3)."""
    import shutil
    pull(force=True)
    shutil.rmtree(env.data / "raw_history", ignore_errors=True)
    return run_pipeline(env, run_id=run_id)


def _day_keys(s3):
    return sorted(k for k in s3.writes if k.startswith(state.CLOSE_PASS_HISTORY_PREFIX))


def test_a_day_file_that_does_not_match_holds_back_only_the_history(env, capsys):
    """Owner, 23 Dec 2026: "Hold back history files". Run 1 publishes days 18 and 19; run 2's file for day 19 does
    not match its index: the rest of run 2 goes live, the pointer still names run 1's index, no day file moves, and
    the published record is unchanged."""
    pull()
    run_pipeline(env)
    add_close_pass_history(env)
    push()
    first = env.s3.json(state.APP_POINTER_KEY)["files"]
    record = env.s3.json(state.CLOSE_PASS_HISTORY_STATE_KEY)
    assert sorted(record["days"]) == ["2026-11-18", "2026-11-19"]
    assert record["index_files"]["close_pass_history_index.json.gz"] == first["close_pass_history_index.json.gz"]
    env.s3.writes.clear()

    next_run(env, "run_2026-11-19T091752Z")
    add_close_pass_history(env, days=("2026-11-19", "2026-11-20"), tamper="2026-11-19.json.gz")
    assert push() == 0
    w = env.s3.writes
    assert w[-1] == state.APP_POINTER_KEY and "app/objects.json.br" in w and "app/satcat_tle.csv" in w
    assert not _day_keys(env.s3) and not set(HISTORY_INDEX_FILES) & set(w)
    assert state.CLOSE_PASS_HISTORY_STATE_KEY not in w
    p = env.s3.json(state.APP_POINTER_KEY)
    assert p["run_id"] == "run_2026-11-19T091752Z"
    for n in ("close_pass_history_index.json.br", "close_pass_history_index.json.gz"):
        assert p["files"][n] == first[n]            # the previous index (and its exact versions) stays served
    assert env.s3.body("app/close_passes/history/2026-11-19.json.gz") == b"gz 2026-11-19"
    assert "close-pass history held back (HistoryMismatch" in capsys.readouterr().out


def test_the_next_good_run_catches_up(env):
    """After a held run, the day step writes out again what the record lacks; the next run then publishes its index
    and every day file, and the record follows."""
    pull()
    run_pipeline(env)
    add_close_pass_history(env, days=("2026-11-18",))
    push()
    next_run(env, "run_2026-11-19T091752Z")
    add_close_pass_history(env, days=("2026-11-18", "2026-11-19"), tamper="2026-11-19.json.br")
    push()
    assert env.s3.json(state.CLOSE_PASS_HISTORY_STATE_KEY)["days"].keys() == {"2026-11-18"}
    # the record pull copies for the day step still lacks 19 Nov, so the day step writes it again
    pull(force=True)
    local = json.loads((env.data / state.CLOSE_PASS_HISTORY_STATE_LOCAL).read_text(encoding="utf-8"))
    assert set(local["days"]) == {"2026-11-18"}
    env.s3.writes.clear()
    import shutil
    shutil.rmtree(env.data / "raw_history", ignore_errors=True)
    run_pipeline(env, run_id="run_2026-11-19T151752Z")
    folder = env.data / state.CLOSE_PASS_HISTORY_DIR
    for f in folder.glob("*"):
        f.unlink()
    add_close_pass_history(env, days=("2026-11-18", "2026-11-19"))
    (folder / "2026-11-18.json.br").unlink()            # 18 Nov unchanged: not written out, already in S3
    (folder / "2026-11-18.json.gz").unlink()
    push()
    w = env.s3.writes
    assert _day_keys(env.s3) == ["app/close_passes/history/2026-11-19.json.br", "app/close_passes/history/2026-11-19.json.gz"]
    p = env.s3.json(state.APP_POINTER_KEY)
    assert p["files"]["close_pass_history_index.json.gz"]["version_id"] == env.s3.versions(HISTORY_INDEX_FILES[1])[-1]
    assert env.s3.json(state.CLOSE_PASS_HISTORY_STATE_KEY)["days"].keys() == {"2026-11-18", "2026-11-19"}
    assert w.index(state.APP_POINTER_KEY) < w.index(state.CLOSE_PASS_HISTORY_STATE_KEY)


def test_an_index_day_whose_files_are_nowhere_holds_back_the_history(env):
    pull()
    run_pipeline(env)
    add_close_pass_history(env, days=("2026-11-18", "2026-11-19"))
    (env.data / state.CLOSE_PASS_HISTORY_DIR / "2026-11-19.json.gz").unlink()
    push()
    assert env.s3.writes[-1] == state.APP_POINTER_KEY
    assert not _day_keys(env.s3)
    assert "close_pass_history_index.json.gz" not in env.s3.json(state.APP_POINTER_KEY)["files"]   # none before


def test_day_files_without_an_index_publish_the_rest(env):
    pull()
    run_pipeline(env)
    folder = env.data / state.CLOSE_PASS_HISTORY_DIR
    folder.mkdir(parents=True)
    (folder / "2026-11-18.json.br").write_bytes(b"x")
    push()
    assert env.s3.writes[-1] == state.APP_POINTER_KEY and not _day_keys(env.s3)


def test_an_export_without_the_index_keeps_naming_the_previous_one(env):
    """The app refuses a run that drops a dataset it serves (D-069): a run whose export lost the index (its contract
    check failed) still names the last published one, so the rest of the run goes live."""
    pull()
    run_pipeline(env)
    add_close_pass_history(env)
    push()
    first = env.s3.json(state.APP_POINTER_KEY)["files"]
    next_run(env, "run_2026-11-19T091752Z")
    for f in (env.data / state.CLOSE_PASS_HISTORY_DIR).glob("*"):
        f.unlink()
    push()
    p = env.s3.json(state.APP_POINTER_KEY)
    assert p["run_id"] == "run_2026-11-19T091752Z"
    assert p["files"]["close_pass_history_index.json.gz"] == first["close_pass_history_index.json.gz"]


def test_no_day_files_change_nothing_about_the_app_publish(env):
    pull()
    run_pipeline(env)
    push()
    assert env.s3.writes[-1] == state.APP_POINTER_KEY
    assert not [k for k in env.s3.writes if k.startswith(state.CLOSE_PASS_HISTORY_PREFIX)]


# ---- D-122: dated data copies ----------------------------------------------------------------------------------
import gzip as _gzip

API = "https://www.sattrackapp.com/data/v1"
SMALL = ("objects", "groupings", "satellite_lifecycle")   # a run copy, a second run copy and a day-only dataset


def _envelope(ds, run_id, address=None, count=2):
    stamp = state.copy_stamp(run_id)
    url = address or (f"{API}/{ds}/daily/{stamp[:10]}.json" if ds in state.DAY_ONLY else f"{API}/{ds}/runs/{stamp}.json")
    return {"dataset": ds, "schema": 3, "count": count, "generated_at": NOW.isoformat(), "run_id": run_id, "key": "id",
            "attribution": ["Orbital data: USSPACECOM via Space-Track.org"], "caution": None,
            "citation_url": url, "citation": f"SatTrack (2026). {ds} [data set]. {url}.",
            "records": [{"id": i} for i in range(count)]}


def add_copies_export(env, run_id, datasets=SMALL, address=None, manoeuvres=False):
    """The export as D-122 leaves it: real gzip + Brotli envelopes with their citation, and copy_run_id."""
    import brotli
    app = env.data / "app"
    m = json.loads((app / "manifest.json").read_text(encoding="utf-8"))
    m["copy_run_id"] = run_id
    for ds in datasets:
        body = json.dumps(_envelope(ds, run_id, address=address if ds == "objects" else None)).encode()
        (app / f"{ds}.json.gz").write_bytes(_gzip.compress(body, mtime=0))
        (app / f"{ds}.json.br").write_bytes(brotli.compress(body))
        m["files"] = [f for f in m["files"] if f.get("dataset") != ds]
        m["files"] += [{"file": f"{ds}.json.{e}", "rows": 2, "sha256": state.sha256_file(app / f"{ds}.json.{e}"),
                        "dataset": ds, "schema": 3} for e in ("br", "gz")]
    (app / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    if manoeuvres:
        hist = env.data / "app_history"
        hist.mkdir(parents=True, exist_ok=True)
        body = json.dumps(_envelope("recent_manoeuvres", run_id)).encode()
        (hist / "recent_manoeuvres.json.gz").write_bytes(_gzip.compress(body, mtime=0))
        (hist / "recent_manoeuvres.json.br").write_bytes(brotli.compress(body))


def _index(env):
    p = env.s3.json(state.APP_POINTER_KEY)["files"]
    entry = p["data_copies_index.json.gz"]
    body = next(d for v, d, _ in env.s3.objects["app/data_copies_index.json.gz"] if v == entry["version_id"])
    return json.loads(_gzip.decompress(body))


def _copy_keys(s3):
    return sorted(k for k in s3.writes if k.startswith(state.COPIES_PREFIX))


def test_copied_datasets_match_the_citation_module():
    spec_c = importlib.util.spec_from_file_location(
        "citation", SCRIPT.parents[2] / "pipeline" / "ingestion" / "sattrack_ingest" / "citation.py")
    citation = importlib.util.module_from_spec(spec_c)
    spec_c.loader.exec_module(citation)
    assert citation.COPIED == state.COPIED and citation.DAY_ONLY == state.DAY_ONLY
    assert state.copy_stamp("run_2026-12-22T151829Z") == citation.copy_stamp("run_2026-12-22T151829Z") == \
        "2026-12-22T1518Z"
    assert state.copy_stamp("manual") is None


def test_the_days_first_run_writes_kept_copies_before_the_pointer_and_the_index(env):
    pull()
    run_id = run_pipeline(env)
    add_copies_export(env, run_id, manoeuvres=True)
    push()
    w = env.s3.writes
    want = sorted(f"app/copies/v1/kept/{ds}/2026-11-19T0317Z.json.{e}"
                  for ds in (*SMALL, "recent_manoeuvres") for e in ("br", "gz"))
    assert _copy_keys(env.s3) == want
    assert max(w.index(k) for k in want) < w.index("app/data_copies_index.json.gz") < w.index(state.APP_POINTER_KEY)
    assert w.index(state.APP_POINTER_KEY) < w.index(state.COPIES_STATE_KEY)   # the record after the pointer
    assert env.s3.body("app/copies/v1/kept/objects/2026-11-19T0317Z.json.gz") == \
        (env.data / "app" / "objects.json.gz").read_bytes()                   # byte-identical to latest
    index = _index(env)
    assert index["dataset"] == "data_copies_index" and index["count"] == 4
    by = {r["dataset"]: r for r in index["records"]}
    assert by["objects"]["address"] == f"{API}/objects/runs/2026-11-19T0317Z.json"
    assert by["satellite_lifecycle"]["address"] == f"{API}/satellite_lifecycle/daily/2026-11-19.json"
    assert by["objects"]["kind"] == "day" and by["objects"]["store"] == "kept" and not by["objects"]["before_v1"]
    gz = env.s3.body("app/copies/v1/kept/objects/2026-11-19T0317Z.json.gz")
    assert by["objects"]["gz_sha256"] == hashlib.sha256(gz).hexdigest() and by["objects"]["gz_bytes"] == len(gz)
    assert by["objects"]["gz_etag"] == env.s3.objects["app/copies/v1/kept/objects/2026-11-19T0317Z.json.gz"][-1][2]
    assert by["objects"]["count"] == 2 and by["objects"]["schema"] == 3
    entry = env.s3.json(state.APP_POINTER_KEY)["files"]["data_copies_index.json.br"]
    assert entry["dataset"] == "data_copies_index" and entry["rows"] == 4
    assert env.s3.json(state.COPIES_STATE_KEY)["index_files"]["data_copies_index.json.br"] == entry


def test_a_later_run_that_day_writes_run_copies_and_no_full_history(env):
    pull()
    run_id = run_pipeline(env)
    add_copies_export(env, run_id)
    push()
    later = next_run(env, "run_2026-11-19T091702Z")
    add_copies_export(env, later)
    env.s3.writes.clear()
    push()
    assert _copy_keys(env.s3) == sorted(f"app/copies/v1/runs/{ds}/2026-11-19T0917Z.json.{e}"
                                        for ds in ("groupings", "objects") for e in ("br", "gz"))
    index = _index(env)
    assert [(r["dataset"], r["stamp"], r["kind"]) for r in index["records"]] == [
        ("groupings", "2026-11-19T0317Z", "day"), ("groupings", "2026-11-19T0917Z", "run"),
        ("objects", "2026-11-19T0317Z", "day"), ("objects", "2026-11-19T0917Z", "run"),
        ("satellite_lifecycle", "2026-11-19T0317Z", "day")]


def test_a_copy_that_cannot_be_written_holds_back_only_the_copies(env, capsys):
    """D-122 2A: a taken key (or any upload failure) leaves the previous index; the run's latest data goes live."""
    pull()
    run_id = run_pipeline(env)
    add_copies_export(env, run_id)
    push()
    first_index = env.s3.json(state.APP_POINTER_KEY)["files"]["data_copies_index.json.gz"]
    later = next_run(env, "run_2026-11-19T091702Z")
    add_copies_export(env, later)
    env.s3.put_object(Bucket=BUCKET, Key="app/copies/v1/runs/objects/2026-11-19T0917Z.json.gz", Body=b"squatter")
    push()
    p = env.s3.json(state.APP_POINTER_KEY)
    assert p["run_id"] == later                                            # the run went live
    assert p["files"]["data_copies_index.json.gz"] == first_index          # with the previous index
    assert env.s3.body("app/copies/v1/runs/objects/2026-11-19T0917Z.json.gz") == b"squatter"   # never overwritten
    assert "data copies held back" in capsys.readouterr().out


def test_a_citation_that_names_another_address_holds_back_the_copies(env, capsys):
    pull()
    run_id = run_pipeline(env)
    add_copies_export(env, run_id, address=f"{API}/objects/runs/2026-11-18T2319Z.json")
    push()
    assert _copy_keys(env.s3) == []
    assert "data_copies_index.json.gz" not in env.s3.json(state.APP_POINTER_KEY)["files"]
    assert "citation_url is not this run's copy address" in capsys.readouterr().out


def test_an_export_without_a_copy_run_publishes_no_copies(env, capsys):
    pull()
    run_pipeline(env)
    push()
    assert _copy_keys(env.s3) == [] and env.s3.json(state.APP_POINTER_KEY)["files"]["objects.json.gz"]
    assert "copy_run_id" in capsys.readouterr().out


def test_every_copy_is_kept_and_older_ones_move_to_month_files(env, monkeypatch):
    """Owner, 24 Dec 2026: "Yes - drop the 7 day rule". Every copy stays listed for good: the index the app holds keeps
    the last 31 days, and a month file (named by version and checksum) lists the older ones."""
    import jsonschema
    contracts = SCRIPT.parents[2] / "app" / "contracts"
    index_contract = json.loads((contracts / "data_copies_index.schema.json").read_text(encoding="utf-8"))
    month_contract = json.loads((contracts / "data_copies_month.schema.json").read_text(encoding="utf-8"))
    pull()
    run_id = run_pipeline(env)
    add_copies_export(env, run_id)
    push()
    later = next_run(env, "run_2026-11-19T091702Z")
    add_copies_export(env, later)
    push()
    first = _index(env)
    jsonschema.Draft202012Validator(index_contract).validate(first)
    assert first["recent_days"] == 31 and first["months"] == [] and first["count"] == 5
    weeks_later = NOW + timedelta(days=40)
    monkeypatch.setattr(state, "utcnow", lambda: weeks_later)
    newest = next_run(env, "run_2026-12-29T031702Z")
    add_copies_export(env, newest, datasets=("objects",))
    push()
    index = _index(env)
    jsonschema.Draft202012Validator(index_contract).validate(index)
    assert [(r["dataset"], r["stamp"]) for r in index["records"]] == [("objects", "2026-12-29T0317Z")]
    [month] = index["months"]
    assert month["month"] == "2026-11" and month["count"] == 5
    body = next(b for v, b, _ in env.s3.objects["app/copies/v1/index/2026-11.json.gz"] if v == month["gz_version_id"])
    assert hashlib.sha256(body).hexdigest() == month["gz_sha256"] and len(body) == month["gz_bytes"]
    doc = json.loads(_gzip.decompress(body))
    jsonschema.Draft202012Validator(month_contract).validate(doc)
    assert [(r["dataset"], r["stamp"], r["kind"]) for r in doc["records"]] == [
        r for r in [(r["dataset"], r["stamp"], r["kind"]) for r in first["records"]]]   # nothing dropped, run copies too
    # an unchanged month is not written again
    env.s3.writes.clear()
    again = next_run(env, "run_2026-12-29T091702Z")
    add_copies_export(env, again, datasets=("objects",))
    push()
    assert not [k for k in env.s3.writes if k.startswith(state.MONTHS_PREFIX)]
    assert _index(env)["months"] == [month]
    assert env.s3.json(state.COPIES_STATE_KEY)["months"]["2026-11"] == month


def test_a_month_file_that_cannot_be_written_holds_back_only_the_copies(env, monkeypatch, capsys):
    pull()
    run_id = run_pipeline(env)
    add_copies_export(env, run_id)
    push()
    first_index = env.s3.json(state.APP_POINTER_KEY)["files"]["data_copies_index.json.gz"]
    monkeypatch.setattr(state, "utcnow", lambda: NOW + timedelta(days=40))
    newest = next_run(env, "run_2026-12-29T031702Z")
    add_copies_export(env, newest, datasets=("objects",))
    real = env.s3.put_object

    def refuse(**kw):
        if kw["Key"].startswith(state.MONTHS_PREFIX):
            raise RuntimeError("no")
        return real(**kw)
    monkeypatch.setattr(env.s3, "put_object", refuse)
    push()
    p = env.s3.json(state.APP_POINTER_KEY)
    assert p["run_id"] == newest and p["files"]["data_copies_index.json.gz"] == first_index
    assert "a month file could not be written" in capsys.readouterr().out


def _stage_backfill(env, days):
    """The owner's staging (pipeline/scripts/data_copies_backfill.py) for `days`: {day: run_id}."""
    manifest = {"schema": 1, "before_v1": True, "days": {}}
    for day, run_id in days.items():
        files = {}
        for ds in ("objects", "groupings"):
            for e in ("br", "gz"):
                body = f"{ds} {day} {e}".encode()
                key = f"{state.BACKFILL_PREFIX}{ds}/{day}.json.{e}"
                env.s3.put_object(Bucket=BUCKET, Key=key, Body=body)
                files[f"{ds}.json.{e}"] = {"dataset": ds, "schema": 2, "rows": 9, "sha256": hashlib.sha256(body).hexdigest(),
                                           "staged_key": key, "before_v1": True}
        manifest["days"][day] = {"run_id": run_id, "before_v1": True, "files": files}
    env.s3.put_object(Bucket=BUCKET, Key=state.BACKFILL_MANIFEST_KEY, Body=json.dumps(manifest).encode())


def test_staged_before_v1_days_become_kept_day_copies(env, monkeypatch):
    _stage_backfill(env, {"2026-11-16": "run_2026-11-16T031700Z", "2026-11-17": "run_2026-11-17T091700Z",
                          "2026-11-18": "run_2026-11-18T031700Z", "2026-11-19": "run_2026-11-19T000100Z"})
    monkeypatch.setattr(state, "BACKFILL_DAYS_PER_RUN", 2)
    env.s3.put_object(Bucket=BUCKET, Key="app/copies/v1/kept/objects/2026-11-16T0317Z.json.gz",
                      Body=b"objects 2026-11-16 gz")                       # an earlier attempt stopped part-way
    pull()
    run_id = run_pipeline(env)
    add_copies_export(env, run_id)
    push()
    before = [r for r in _index(env)["records"] if r["before_v1"]]
    assert sorted({r["date"] for r in before}) == ["2026-11-16", "2026-11-17"]   # 2 a run, oldest first
    r = next(r for r in before if r["dataset"] == "objects" and r["date"] == "2026-11-16")
    assert r["address"] == f"{API}/objects/daily/2026-11-16.json" and r["kind"] == "day" and r["store"] == "kept"
    assert r["stamp"] == "2026-11-16T0317Z" and r["count"] == 9 and r["schema"] == 2
    assert r["gz_etag"] is None and r["br_etag"]                            # taken key: only the SHA-256 is known
    assert env.s3.body("app/copies/v1/kept/groupings/2026-11-17T0917Z.json.br") == b"groupings 2026-11-17 br"
    next_run(env, "run_2026-11-19T091702Z")
    add_copies_export(env, "run_2026-11-19T091702Z")
    push()
    dates = sorted({r["date"] for r in _index(env)["records"] if r["before_v1"]})
    assert dates == ["2026-11-16", "2026-11-17", "2026-11-18"]          # never the first v1 day (19 Nov) or after


def test_a_staged_file_that_fails_its_checksum_promotes_nothing_and_publishes_the_run(env, capsys):
    _stage_backfill(env, {"2026-11-16": "run_2026-11-16T031700Z"})
    env.s3.put_object(Bucket=BUCKET, Key=f"{state.BACKFILL_PREFIX}objects/2026-11-16.json.br", Body=b"changed")
    pull()
    run_id = run_pipeline(env)
    add_copies_export(env, run_id)
    push()
    assert not [r for r in _index(env)["records"] if r["before_v1"]]
    assert {r["dataset"] for r in _index(env)["records"]} == set(SMALL)
    assert "not promoted this run" in capsys.readouterr().out


def test_envelope_head_reads_only_the_header_of_a_large_file(tmp_path):
    doc = _envelope("satellite_lifecycle", "run_2026-11-19T031752Z", count=200_000)
    path = tmp_path / "big.json.gz"
    path.write_bytes(_gzip.compress(json.dumps(doc).encode(), mtime=0))
    head = state.envelope_head(path)
    assert head == {"dataset": "satellite_lifecycle", "schema": 3, "count": 200_000,
                    "citation_url": f"{API}/satellite_lifecycle/daily/2026-11-19.json"}

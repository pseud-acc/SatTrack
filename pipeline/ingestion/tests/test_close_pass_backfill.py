"""Close-pass history backfill (D-111 "Backfill (owner, 23 Dec 2026)", scripts/close_pass_backfill.py).

Checked: reading the published versions (a fake S3: paging, key and date filter, access denied, the admin-staged copy),
loading them as predictions (idempotent by run id; repeats, runs before 18 Dec and after the plan skipped; cut at the
plan's end; element pull time from the file or the ops DB), the re-screen of past days (plan written once, bounded by
where the scheduled re-screen began; a day without captured sets is a gap; days from 18 Dec wait for the predictions;
E1 from the store as it stood 18 hours after each day; resumable; budget; frozen days never touched; D-119's backward
error buckets; deterministic), the day files (labels, contract, plan days held open until done, then frozen), the
scheduled stage not reading backfill rows, and the workflow sharing pipeline.yml's concurrency group.

The sample is tests/app_data's 384 objects (newest set 25 Nov 2026 07:26), so the test moves the plan's dates there.
Expected values come from independent code: literal datetimes, plain min/max over the store rows written here.
"""
from __future__ import annotations

import gzip
import hashlib
import importlib.util
import io
import json
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb
import pytest
import yaml
from jsonschema import Draft202012Validator

PIPELINE = Path(__file__).resolve().parents[2]
REPO = PIPELINE.parent
SAMPLE = REPO / "tests" / "app_data" / "objects.json.gz"
sys.path.insert(0, str(PIPELINE / "ingestion"))
sys.path.insert(0, str(PIPELINE / "scripts"))


def _load(name):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, PIPELINE / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


scp = _load("screen_close_passes")
cph = _load("close_pass_history")
bf = _load("close_pass_backfill")

UTC = timezone.utc
THRESHOLD = 60.0
QUIET = lambda *_: None  # noqa: E731
DAY_CONTRACT = Draft202012Validator(json.loads((REPO / "app" / "contracts" / "close_pass_history_day.schema.json")
                                               .read_text(encoding="utf-8")))


def utc(*a):
    return datetime(*a, tzinfo=UTC)


# The test's calendar (the sample's sets are from the days before 25 Nov 2026):
PLAN_FROM = utc(2026, 11, 22)          # stands for 16 Nov
PRED_FROM = utc(2026, 11, 24)          # stands for 18 Dec
HISTORY_START = utc(2026, 11, 25, 6)   # the scheduled re-screen's first covered_until
# capture run time: how many days its sets are moved (the +2 one gives sets dated after the 23 Nov passes, as a real
# re-screen has)
CAPTURES = {utc(2026, 11, 23, 20): -2.0, utc(2026, 11, 24, 3): -1.0, utc(2026, 11, 24, 12): 2.0,
            utc(2026, 11, 25, 3): 0.0}


@pytest.fixture(scope="module", autouse=True)
def calendar():
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(bf, "BACKFILL_FROM", PLAN_FROM)
        mp.setattr(bf, "PREDICTIONS_FROM", PRED_FROM)
        yield


def _short_screen(records, start, hours, **k):
    """The stage's screen with the wide test threshold over the first 3 hours of the window only (speed)."""
    return scp.screen(records, start, min(hours, 3.0), threshold_km=THRESHOLD, scope="all", log=QUIET,
                      age_at=k.get("age_at"))


@pytest.fixture(scope="module")
def sample():
    return json.loads(gzip.decompress(SAMPLE.read_bytes()))["records"]


def _shifted(recs, days):
    """The records with every set moved `days` in time (same elements: a valid set at another epoch)."""
    out = []
    for r in recs:
        e = datetime.fromisoformat(r["epoch"]) + timedelta(days=days)
        out.append({**r, "epoch": e.strftime("%Y-%m-%dT%H:%M:%S.%f")})
    return out


def _store(folder, recs):
    """One capture file per CAPTURES run time, named as the store names them, each with every object's set shifted."""
    rows_by_file = {}
    for k, (t, days) in enumerate(sorted(CAPTURES.items())):
        rows = []
        for i, r in enumerate(_shifted(recs, days)):
            rows.append([int(r["satcat_id"]), 10_000_000 * (k + 1) + i, datetime.fromisoformat(r["epoch"])] +
                        [float(r[v]) for v in cph.ELEMENT_FIELDS.values()])
        path = (folder / "spacetrack_gp" / f"year={t:%Y}" / f"month={t:%m}" /
                f"seed-raw_history-run_{t:%Y-%m-%dT%H%M%S}Z.parquet")
        path.parent.mkdir(parents=True, exist_ok=True)
        con = duckdb.connect()
        con.execute("create table s (NORAD_CAT_ID integer, GP_ID bigint, EPOCH timestamp, " +
                    ", ".join(f"{k2} double" for k2 in cph.ELEMENT_FIELDS) + ")")
        con.executemany(f"insert into s values ({', '.join('?' * (3 + len(cph.ELEMENT_FIELDS)))})", rows)
        con.execute(f"copy s to '{path.as_posix()}' (format parquet)")
        con.close()
        rows_by_file[t] = rows
    return rows_by_file


def _envelope(run_id, start, hours, passes, pull=None, generated=None):
    doc = scp.document(passes, 140, start, hours, run_id, generated or (start + timedelta(minutes=5)).isoformat(),
                       "all")
    if pull is not None:
        doc["element_pull_utc"] = pull.strftime("%Y-%m-%dT%H:%M:%SZ")
    for p in doc["records"]:
        p["record_kind"] = "prediction"
    return doc


@pytest.fixture(scope="module")
def versions(sample):
    """The published versions of app/close_passes.json.gz, oldest first: (last_modified, gzip bytes)."""
    pred1_recs = _shifted(sample, -1.0)
    s1 = utc(2026, 11, 24, 0, 17)
    p1, _ = scp.screen(pred1_recs, s1, 2.0, threshold_km=THRESHOLD, scope="all", log=QUIET)
    s4 = utc(2026, 11, 25, 5)
    p4, _ = scp.screen(sample, s4, 2.0, threshold_km=THRESHOLD, scope="all", log=QUIET)
    assert p1 and any(scp.parse_utc(p["closest_utc"]) >= HISTORY_START for p in p4), "the sample needs passes"
    docs = [
        (utc(2026, 11, 24, 0, 5), _envelope("run_2026-11-23T120000Z", utc(2026, 11, 23, 12), 2.0, p1)),  # before
        (utc(2026, 11, 24, 0, 25), _envelope("run_2026-11-24T001700Z", s1, 2.0, p1)),        # no pull time: ops DB
        (utc(2026, 11, 24, 6, 25), _envelope("run_2026-11-24T001700Z", s1, 2.0, p1,          # its screen failed:
                                             generated="2026-11-24T06:25:00+00:00")),        # the same run again
        (utc(2026, 11, 25, 5, 8), _envelope("run_2026-11-25T050000Z", s4, 2.0, p4, pull=utc(2026, 11, 25, 4, 58))),
        (utc(2026, 11, 25, 7, 8), _envelope("run_2026-11-25T070000Z", utc(2026, 11, 25, 7), 2.0, [])),   # after
    ]
    return [(lm, gzip.compress(json.dumps(d).encode(), mtime=0)) for lm, d in docs], {"p1": p1, "p4": p4, "s4": s4}


class FakeS3:
    """list_object_versions (paged by 2) and get_object over in-memory versions, optionally refusing."""

    def __init__(self, versions, deny=(), staged=None):
        self.v = [{"Key": bf.PREDICTIONS_KEY, "VersionId": f"v{i:03d}+/x", "LastModified": lm, "body": b}
                  for i, (lm, b) in enumerate(versions)]
        self.v.append({"Key": bf.PREDICTIONS_KEY + ".tmp", "VersionId": "other", "LastModified": utc(2026, 12, 1),
                       "body": b"x"})
        self.deny, self.staged, self.calls = set(deny), dict(staged or {}), []

    def _refuse(self, op):
        if op in self.deny:
            err = Exception("denied")
            err.response = {"Error": {"Code": "AccessDenied"}}
            raise err

    def list_object_versions(self, Bucket, Prefix, KeyMarker=None, VersionIdMarker=None):
        self._refuse("list")
        self.calls.append(("list", KeyMarker, VersionIdMarker))
        items = [v for v in self.v if v["Key"].startswith(Prefix)]
        i = 0 if VersionIdMarker is None else next(k for k, v in enumerate(items) if v["VersionId"] == VersionIdMarker) + 1
        page = items[i:i + 2]
        more = i + 2 < len(items)
        out = {"Versions": [{**{k: v[k] for k in ("Key", "VersionId", "LastModified")}, "Size": len(v["body"])}
                            for v in page], "IsTruncated": more}
        if more:
            out.update(NextKeyMarker=page[-1]["Key"], NextVersionIdMarker=page[-1]["VersionId"])
        return out

    def put_object(self, Bucket, Key, Body, IfNoneMatch=None, ContentType=None):
        self.calls.append(("put", Key))
        if not Key.startswith(bf.STAGED_PREFIX):
            raise AssertionError(f"wrote outside the staging prefix: {Key}")
        if IfNoneMatch == "*" and Key in self.staged:
            err = Exception("exists")
            err.response = {"Error": {"Code": "PreconditionFailed"}}
            raise err
        self.staged[Key] = Body

    def get_object(self, Bucket, Key, VersionId=None):
        if VersionId is not None:
            self._refuse("get")
            return {"Body": io.BytesIO(next(v["body"] for v in self.v if v["VersionId"] == VersionId))}
        if Key not in self.staged:
            err = Exception("missing")
            err.response = {"Error": {"Code": "NoSuchKey"}}
            raise err
        return {"Body": io.BytesIO(self.staged[Key])}


# ---- (a) reading the versions ----------------------------------------------------------------------------------------

def test_versions_are_listed_across_pages_filtered_by_key_and_date_and_downloaded(versions, tmp_path):
    s3 = FakeS3(versions[0])
    got = bf.fetch_predictions(s3, "b", tmp_path / "p", since=utc(2026, 11, 24), log=QUIET)
    assert got["status"] == "ok" and got["source"] == "s3_versions"
    assert [v["last_modified"][:16] for v in got["versions"]] == ["2026-11-24T00:05", "2026-11-24T00:25",
                                                                  "2026-11-24T06:25", "2026-11-25T05:08",
                                                                  "2026-11-25T07:08"]
    assert len([c for c in s3.calls if c[0] == "list"]) == 3          # 6 versions (one another key), 2 a page
    for v in got["versions"]:
        body = (tmp_path / "p" / v["file"]).read_bytes()
        assert hashlib.sha256(body).hexdigest() == v["sha256"] and "/" not in v["file"] and "+" not in v["file"]
    assert json.loads((tmp_path / "p" / bf.PREDICTIONS_MANIFEST).read_text())["status"] == "ok"


@pytest.mark.parametrize("deny", ["list", "get"])
def test_a_role_without_version_access_is_recorded_as_access_denied(versions, tmp_path, deny):
    got = bf.fetch_predictions(FakeS3(versions[0], deny={deny}), "b", tmp_path / "p", log=QUIET)
    assert got["status"] == "access_denied" and got["versions"] == []
    assert [p.name for p in (tmp_path / "p").iterdir()] == [bf.PREDICTIONS_MANIFEST]   # no partial download left


def test_an_admin_staged_copy_is_read_when_the_versions_are_denied(versions, tmp_path):
    staged_dir = tmp_path / "staged"
    got = bf.fetch_predictions(FakeS3(versions[0]), "b", staged_dir, log=QUIET)
    files = {bf.STAGED_PREFIX + v["file"]: (staged_dir / v["file"]).read_bytes() for v in got["versions"]}
    files[bf.STAGED_PREFIX + "manifest.json"] = json.dumps({"versions": got["versions"]}).encode()
    again = bf.fetch_predictions(FakeS3(versions[0], deny={"list"}, staged=files), "b", tmp_path / "p", log=QUIET)
    assert again["status"] == "ok" and again["source"] == "staged_copy" and "AccessDenied" in again["detail"]
    assert [v["sha256"] for v in again["versions"]] == [v["sha256"] for v in got["versions"]]


def test_the_owners_one_off_stages_the_versions_idempotently_and_the_workflow_reads_them(versions, tmp_path):
    s3 = FakeS3(versions[0])
    dry = bf.stage_predictions(s3, "b", dry_run=True, since=PRED_FROM, log=QUIET)
    assert dry["listed"] == 5 and dry["new"] == 5 and s3.staged == {}             # a dry run copies nothing
    assert not [c for c in s3.calls if c[0] == "put"]
    first = bf.stage_predictions(s3, "b", since=PRED_FROM, log=QUIET)
    assert first["new"] == 5 and len(s3.staged) == 6                               # 5 files and the manifest
    puts = len([c for c in s3.calls if c[0] == "put"])
    again = bf.stage_predictions(s3, "b", since=PRED_FROM, log=QUIET)
    assert again == {**again, "new": 0, "already": 5}
    assert len([c for c in s3.calls if c[0] == "put"]) == puts                    # nothing written the second time
    # the pipeline role cannot list versions: the workflow's fetch reads the staged copy instead
    role = FakeS3(versions[0], deny={"list", "get"}, staged=s3.staged)
    got = bf.fetch_predictions(role, "b", tmp_path / "p", since=PRED_FROM, log=QUIET)
    assert got["status"] == "ok" and got["source"] == "staged_copy" and len(got["versions"]) == 5


def test_no_versions_since_the_date_is_none_found(versions, tmp_path):
    got = bf.fetch_predictions(FakeS3(versions[0]), "b", tmp_path / "p", since=utc(2027, 1, 1), log=QUIET)
    assert got["status"] == "none_found"


# ---- the warehouse ---------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def world(tmp_path_factory, sample, versions):
    """A warehouse whose scheduled re-screen began at HISTORY_START, the store's three captures, the fetched versions
    and an ops DB with the GP requests."""
    folder = tmp_path_factory.mktemp("backfill")
    store_rows = _store(folder / "store", sample)
    db = folder / "live.duckdb"
    first = cph.run_rescreen(db, "run_2026-11-26T000000Z", HISTORY_START + timedelta(hours=18), data_dir=folder,
                             environ={}, records_fn=lambda: sample, screen_fn=_short_screen, log=QUIET)
    assert first["covered_until"] == "2026-11-25T06:00:00Z", first
    ops = folder / "ops.duckdb"
    with duckdb.connect(str(ops)) as con:
        con.execute("create schema audit")
        con.execute("create table audit.ingestion_call (run_id varchar, source varchar, target_table varchar, url varchar, "
                    "started_at timestamp, duration_s double, http_status integer, bytes bigint, rows bigint, "
                    "retries integer, flag_skipped_fresh integer, error varchar)")
        for t, status, skipped in [(utc(2026, 11, 23, 23, 50), 200, 0), (utc(2026, 11, 24, 0, 10), 200, 1),
                                   (utc(2026, 11, 24, 0, 12), 500, 0), (utc(2026, 11, 24, 0, 20), 200, 0)]:
            con.execute("insert into audit.ingestion_call values ('r', 'spacetrack', 'raw_spacetrack.gp', 'u', ?, 1, ?, "
                        "1, 1, 0, ?, null)", [t.replace(tzinfo=None), status, skipped])
    preds = folder / "predictions"
    got = bf.fetch_predictions(FakeS3(versions[0]), "b", preds, since=PRED_FROM, log=QUIET)
    assert got["status"] == "ok"
    return {"folder": folder, "db": db, "ops": ops, "preds": preds, "records": sample, "store": [folder / "store"],
            "store_rows": store_rows}


def _copy(world, tmp_path, name="w.duckdb"):
    db = tmp_path / name
    shutil.copyfile(world["db"], db)
    return db


def _run(world, db, run_id="backfill_2026-12-24T040000Z", **kw):
    args = dict(predictions_dir=world["preds"], ops_db=world["ops"], workers=1, budget_s=None,
                records_fn=lambda: world["records"], screen_fn=_short_screen, log=QUIET)
    args.update(kw)
    return bf.run_backfill(db, run_id, utc(2026, 12, 24, 4), world["store"], **args)


def _table(db, name, order="1"):
    with duckdb.connect(str(db), read_only=True) as con:
        cur = con.execute(f"select * from screen.{name} order by {order}")
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


@pytest.fixture(scope="module")
def done(world, tmp_path_factory):
    db = tmp_path_factory.mktemp("done") / "w.duckdb"
    shutil.copyfile(world["db"], db)
    stage = _run(world, db)
    return db, stage


def test_the_plan_runs_from_the_first_day_to_where_the_scheduled_rescreen_began(done):
    db, stage = done
    assert stage["status"] == "ok", stage
    assert _table(db, "close_pass_backfill_plan")[0]["plan_until"] == HISTORY_START.replace(tzinfo=None)
    runs = [r for r in _table(db, "close_pass_rescreen_run", "window_start") if r["rescreen_run_id"].startswith("backfill_")]
    assert [(r["window_start"], r["window_end"]) for r in runs] == [
        (datetime(2026, 11, 23), datetime(2026, 11, 24)), (datetime(2026, 11, 24), datetime(2026, 11, 25)),
        (datetime(2026, 11, 25), datetime(2026, 11, 25, 6))]
    assert {r["reason"] for r in runs} == {"backfill"} and {r["status"] for r in runs} == {"ok"}
    assert stage["days_left"] == 0 and stage["next_day"] is None


def test_a_day_with_no_captured_sets_in_it_or_the_18_hours_after_is_a_gap(done):
    db, stage = done
    gaps = [g for g in _table(db, "close_pass_rescreen_gap") if g["recorded_by_run_id"].startswith("backfill_")]
    assert [(g["gap_start"], g["gap_end"], g["reason"]) for g in gaps] == [
        (datetime(2026, 11, 22), datetime(2026, 11, 23), "no_store_data")]   # first capture 23 Nov 20:00, after 18:00


def test_predictions_since_the_date_are_loaded_with_their_own_run_ids_cut_at_the_plan_end(done, versions):
    db, stage = done
    p = stage["predictions"]
    assert p["status"] == "ok" and p["runs_loaded"] == 2
    assert p["skipped"] == {"before_18_dec": 1, "after_plan": 1, "already_present": 0, "repeat": 1}
    runs = {r["run_id"]: r for r in _table(db, "close_pass_prediction_run")}
    assert set(runs) == {"run_2026-11-24T001700Z", "run_2026-11-25T050000Z"}
    assert runs["run_2026-11-25T050000Z"]["window_hours"] == 1.0      # 05:00 to the plan's end at 06:00
    assert runs["run_2026-11-24T001700Z"]["window_hours"] == 2.0
    # the pull time: from the file when it says, else the newest good, not-skipped GP request before the window
    assert runs["run_2026-11-25T050000Z"]["element_pull_utc"] == datetime(2026, 11, 25, 4, 58)
    assert runs["run_2026-11-24T001700Z"]["element_pull_utc"] == datetime(2026, 11, 23, 23, 50)
    rows = _table(db, "close_pass_prediction", "closest_utc")
    p4_kept = [q for q in versions[1]["p4"] if scp.parse_utc(q["closest_utc"]) < HISTORY_START]
    assert len([r for r in rows if r["run_id"] == "run_2026-11-25T050000Z"]) == len(p4_kept)
    assert len([r for r in rows if r["run_id"] == "run_2026-11-24T001700Z"]) == len(versions[1]["p1"])
    assert all(r["pass_key"] == scp.pass_key(r) for r in rows)
    src = {r["run_id"]: r for r in _table(db, "close_pass_backfill_prediction_source")}
    assert src["run_2026-11-24T001700Z"]["element_pull_from"] == "ops_ingestion_call"
    assert src["run_2026-11-24T001700Z"]["generated_at"].startswith("2026-11-24T00:22")   # the first version's


def test_loading_again_adds_nothing(done, world, tmp_path):
    db = tmp_path / "again.duckdb"
    shutil.copyfile(done[0], db)
    with duckdb.connect(str(db)) as con:
        got = bf.load_predictions(con, world["preds"], HISTORY_START, "backfill_x", world["ops"])
    assert got["runs_loaded"] == 0 and got["skipped"]["already_present"] == 2
    assert len(_table(db, "close_pass_prediction_run")) == 2


def test_rescreen_rows_are_labelled_backfill_and_use_the_store_as_it_stood_18_hours_after_the_day(done, world):
    db, _ = done
    rows = [r for r in _table(db, "close_pass_rescreen", "moment_utc") if r["rescreen_run_id"].startswith("backfill_")]
    assert rows and all(r["element_pull_utc"] is not None for r in rows)
    epochs = {}   # gp_id -> epoch, from the rows written to the store here
    for t, file_rows in world["store_rows"].items():
        for r in file_rows:
            epochs[r[1]] = (r[2].replace(tzinfo=UTC), t)
    for r in rows:
        if r["a"] is None:
            continue
        limit = r["window_end"].replace(tzinfo=UTC) + timedelta(hours=18)
        for o in (r["a"], r["b"]):
            if o["gp_id"] is not None:
                ep, _ = epochs[o["gp_id"]]
                assert ep <= limit                                        # never a set the stage could not have had
            assert cph.scp.parse_epoch(o["epoch"]) <= limit               # nor the record's own newer set


def test_e1_takes_the_earliest_set_after_the_day_from_the_rows_written(done, world):
    """Independently: for the 23 Nov day (end 24 Nov 00:00, store up to 24 Nov 18:00), per object, min over the rows
    written with epoch >= the end, else the max."""
    db, _ = done
    we, hi = utc(2026, 11, 24), utc(2026, 11, 24, 18)
    cands = {}
    for _, file_rows in world["store_rows"].items():
        for r in file_rows:
            if r[2].replace(tzinfo=UTC) <= hi:
                cands.setdefault(r[0], []).append((r[2].replace(tzinfo=UTC), r[1]))
    for r in world["records"]:
        own = datetime.fromisoformat(r["epoch"]).replace(tzinfo=UTC)
        if own <= hi and all(c[0] != own for c in cands.get(int(r["satcat_id"]), [])):
            cands.setdefault(int(r["satcat_id"]), []).append((own, None))
    rows = [r for r in _table(db, "close_pass_rescreen") if r["window_end"] == datetime(2026, 11, 24) and r["a"]]
    assert rows
    for r in rows:
        for o in (r["a"], r["b"]):
            c = cands[int(o["satcat_id"])]
            after = [x for x in c if x[0] >= we]
            want = min(after, key=lambda x: (x[0], -(x[1] or -1))) if after else max(c, key=lambda x: (x[0], x[1] or -1))
            assert o["gp_id"] == want[1]


def test_predictions_are_paired_and_unmatched_ones_rechecked(done):
    db, _ = done
    preds = {r["pass_key"] for r in _table(db, "close_pass_prediction")}
    rows = [r for r in _table(db, "close_pass_rescreen") if r["rescreen_run_id"].startswith("backfill_")]
    paired = {r["prediction_pass_key"] for r in rows if r["prediction_pass_key"]}
    assert paired == preds                       # every kept prediction is either matched or re-checked
    assert all(r["prediction_run_id"] in ("run_2026-11-24T001700Z", "run_2026-11-25T050000Z")
               for r in rows if r["prediction_pass_key"])


def test_d119_backward_error_buckets_are_used_when_the_set_is_dated_after_the_pass(done):
    db, _ = done
    objs = [o for r in _table(db, "close_pass_rescreen") if r["a"] for o in (r["a"], r["b"])]
    after = [o for o in objs if o["flag_set_after_pass"] == 1 and o["error_age_bucket"] is not None]
    before = [o for o in objs if o["flag_set_after_pass"] == 0 and o["error_age_bucket"] is not None]
    assert after and all(o["error_age_bucket"].startswith("after_") for o in after)
    assert all(not o["error_age_bucket"].startswith("after_") for o in before)


def test_days_from_the_predictions_date_wait_for_them_unless_told_otherwise(world, tmp_path):
    db = _copy(world, tmp_path)
    stage = _run(world, db, predictions_dir=tmp_path / "none")
    assert stage["status"] == "warn" and "waiting for the predictions" in stage["stopped"]
    assert [d["day"] for d in stage["days_done"]] == ["2026-11-22", "2026-11-23"] and stage["next_day"] == "2026-11-24"
    stage = _run(world, db, "backfill_2026-12-24T090000Z", predictions_dir=tmp_path / "none", without_predictions=True)
    assert [d["day"] for d in stage["days_done"]] == ["2026-11-24", "2026-11-25"] and stage["days_left"] == 0


def test_a_rerun_carries_on_where_the_last_stopped_and_repeats_nothing(world, tmp_path, done):
    db = _copy(world, tmp_path)
    first = _run(world, db, hi=utc(2026, 11, 24))
    assert [d["day"] for d in first["days_done"]] == ["2026-11-22", "2026-11-23"] and first["next_day"] == "2026-11-24"
    second = _run(world, db, "backfill_2026-12-24T090000Z")
    assert [d["day"] for d in second["days_done"]] == ["2026-11-24", "2026-11-25"]
    assert [d["why"] for d in second["days_skipped"]] == ["already done", "already done"]
    third = _run(world, db, "backfill_2026-12-24T120000Z")
    assert third["days_done"] == [] and third["days_left"] == 0
    # the same rows as one invocation over everything (the run ids aside)
    strip = lambda rows: sorted(json.dumps({k: v for k, v in r.items() if k not in ("rescreen_run_id", "sub_window")},  # noqa: E731
                                           default=str, sort_keys=True) for r in rows)
    assert strip(_table(db, "close_pass_rescreen")) == strip(_table(done[0], "close_pass_rescreen"))


def test_the_budget_stops_before_a_day_and_keeps_the_ones_done(world, tmp_path):
    db = _copy(world, tmp_path)
    stage = _run(world, db, budget_s=0)
    assert stage["days_done"] == [{"day": "2026-11-22", "gap": "no_store_data"}] or stage["days_done"] == []
    assert "budget" in stage["stopped"] and stage["days_left"] >= 3


def test_an_error_in_a_day_keeps_the_days_before_it(world, tmp_path):
    db = _copy(world, tmp_path)
    calls = []

    def flaky(records, start, hours, **k):
        calls.append(start)
        if len(calls) == 2:
            raise RuntimeError("boom")
        return _short_screen(records, start, hours, **k)
    stage = _run(world, db, screen_fn=flaky)
    assert stage["status"] == "warn" and "boom" in stage["stopped"]
    assert [d["day"] for d in stage["days_done"]] == ["2026-11-22", "2026-11-23"] and stage["next_day"] == "2026-11-24"


def test_the_same_inputs_give_the_same_rows(world, tmp_path, done):
    db = _copy(world, tmp_path)
    _run(world, db)
    for t in ("close_pass_rescreen", "close_pass_rescreen_run", "close_pass_rescreen_gap", "close_pass_prediction",
              "close_pass_prediction_run"):
        clean = lambda rows: [json.dumps({k: v for k, v in r.items() if k != "duration_s"}, default=str,  # noqa: E731
                                         sort_keys=True) for r in rows]
        a, b = clean(_table(db, t)), clean(_table(done[0], t))
        assert sorted(a) == sorted(b), t


def test_a_frozen_day_is_never_touched(world, tmp_path):
    db = _copy(world, tmp_path)
    with duckdb.connect(str(db)) as con:
        cph.ensure_tables(con)
        cph._insert(con, "screen.close_pass_history_day", cph.DAY_COLUMNS, [{"day": "2026-11-23", "status": "frozen",
                                                                             "events": 0, "content_sha256": "x"}])
    stage = _run(world, db)
    assert {"day": "2026-11-23", "why": "frozen"} in stage["days_skipped"]
    assert not [r for r in _table(db, "close_pass_rescreen_run") if r["window_start"] == datetime(2026, 11, 23)
                and r["rescreen_run_id"].startswith("backfill_")]


def test_when_the_history_start_day_is_already_frozen_the_plan_stops_at_its_start(world, tmp_path):
    db = _copy(world, tmp_path)
    with duckdb.connect(str(db)) as con:
        cph.ensure_tables(con)
        cph._insert(con, "screen.close_pass_history_day", cph.DAY_COLUMNS, [{"day": "2026-11-25", "status": "frozen",
                                                                             "events": 0, "content_sha256": "x"}])
    stage = _run(world, db)
    assert stage["plan"]["until"] == "2026-11-25T00:00:00Z" and "already frozen" in stage["plan"]["note"]
    assert _table(db, "close_pass_prediction_run", "run_id")[0]["run_id"] == "run_2026-11-24T001700Z"
    assert len(_table(db, "close_pass_prediction_run")) == 1           # 25 Nov 05:00 starts at the plan's end


def test_no_backfill_before_the_scheduled_rescreen_has_started(world, tmp_path):
    db = tmp_path / "empty.duckdb"
    with pytest.raises(LookupError, match="has not started"):
        _run(world, db)


def test_the_scheduled_stage_never_reads_backfill_runs(done):
    db, _ = done
    with duckdb.connect(str(db), read_only=True) as con:
        assert [r["rescreen_run_id"] for r in cph.recent_runs(con)] == ["run_2026-11-26T000000Z"]
        assert cph.covered_until(con) == HISTORY_START                    # the backfill never moves the coverage


def test_objects_that_came_down_since_are_rescreened_until_their_descent(world, done, tmp_path):
    """An object missing from today's records (it came down) is still screened from the store's sets, with its
    catalogue facts from the satellite mart, and its passes are kept only before its descent date."""
    rows = [r for r in _table(done[0], "close_pass_rescreen") if r["found_by"] == "screen"
            and r["window_end"] == datetime(2026, 11, 24)]
    gone = rows[len(rows) // 2]["satcat_id_low"]
    with_gone = sorted(scp.parse_utc(r["moment_utc"]) for r in rows if gone in (r["satcat_id_low"], r["satcat_id_high"]))
    descent = with_gone[0] + timedelta(seconds=30) if len(with_gone) > 1 else with_gone[0] + timedelta(seconds=1)
    db = _copy(world, tmp_path)
    by = {r["satcat_id"]: r for r in world["records"]}
    with duckdb.connect(str(db)) as con:
        con.execute("create schema marts")
        con.execute("create table marts.fct__satellite_master as select * from (values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)) "
                    "as t(" + ", ".join(cph.CATALOGUE_FIELDS) + ")", [by[gone].get(k) for k in cph.CATALOGUE_FIELDS])
        con.execute("create table marts.fct__satellite_reentry (satcat_id integer, descent_date timestamp, "
                    "descent_date_end timestamp)")
        con.execute("insert into marts.fct__satellite_reentry values (?, ?, null)", [gone, descent.replace(tzinfo=None)])
    stage = _run(world, db, records_fn=lambda: [r for r in world["records"] if r["satcat_id"] != gone],
                 hi=utc(2026, 11, 24))
    assert stage["status"] == "ok" and stage["objects_not_in_todays_records"] == 1
    got = [r for r in _table(db, "close_pass_rescreen") if r["found_by"] == "screen"
           and gone in (r["satcat_id_low"], r["satcat_id_high"])]
    assert sorted(scp.parse_utc(r["moment_utc"]) for r in got) == [t for t in with_gone if t < descent]
    assert got and all(o["object_type"] == by[gone]["object_type"] for r in got for o in (r["a"], r["b"])
                       if o["satcat_id"] == gone)


def test_without_a_descent_date_passes_stop_a_day_after_the_newest_set():
    cutoff = {7: utc(2026, 11, 23, 12)}
    passes = [{"closest_utc": f"2026-11-23T{h:02d}:00:00.000Z", "a": {"satcat_id": 7}, "b": {"satcat_id": 8}}
              for h in (11, 12, 13)]
    kept, _ = bf.until_descent(lambda *a, **k: (passes, 2), cutoff)([], utc(2026, 11, 23), 24)
    assert [p["closest_utc"][11:13] for p in kept] == ["11"]


# ---- day files -------------------------------------------------------------------------------------------------------

def _read(p):
    import brotli
    raw = p.read_bytes()
    return json.loads(brotli.decompress(raw) if p.name.endswith(".br") else gzip.decompress(raw))


def test_day_files_label_the_backfill_and_meet_the_contract(done, tmp_path):
    db = tmp_path / "d.duckdb"
    shutil.copyfile(done[0], db)
    stage = cph.run_days(db, "backfill_2026-12-24T040000Z", tmp_path / "out", log=QUIET)
    assert stage["status"] == "ok", stage
    docs = {p.name.split(".")[0]: _read(p) for p in sorted((tmp_path / "out").glob("*.json.gz"))}
    assert set(docs) == {"2026-11-22", "2026-11-23", "2026-11-24", "2026-11-25"}
    for day, doc in docs.items():
        assert not list(DAY_CONTRACT.iter_errors(doc)), day
        assert "backfill" in doc["wording"]["rescreened_backfill"] and "18 December" in doc["wording"]["no_predictions"]
    assert docs["2026-11-22"]["coverage"]["gaps"][0]["reason"] == "no_store_data"
    # before the predictions date: re-screens only, labelled backfill
    early = docs["2026-11-23"]["records"]
    assert early and all(e["predicted"] is None and e["rescreened"]["method"] == "backfill" for e in early)
    later = [e for e in docs["2026-11-24"]["records"] if e["predicted"]]
    assert later and all(e["predicted"]["prediction_source"] == "recovered_from_published_file" for e in later)
    assert all(e["predicted"]["generated_at"] and e["rescreened"]["method"] == "backfill" for e in later)
    # every day the backfill finished is frozen; 25 Nov waits for the scheduled re-screen to pass its end
    assert {d: doc["status"] for d, doc in docs.items()} == {"2026-11-22": "frozen", "2026-11-23": "frozen",
                                                             "2026-11-24": "frozen", "2026-11-25": "open"}
    assert docs["2026-11-25"]["coverage"]["latest_rescreen"]["run_id"] == "run_2026-11-26T000000Z"


def test_plan_days_stay_open_until_the_backfill_has_done_them(world, tmp_path):
    db = _copy(world, tmp_path)
    _run(world, db, hi=utc(2026, 11, 24))                       # 22 and 23 Nov done; predictions for 24 Nov loaded
    stage = cph.run_days(db, "backfill_a", tmp_path / "out", log=QUIET)
    assert stage["status"] == "ok"
    docs = {p.name.split(".")[0]: _read(p) for p in sorted((tmp_path / "out").glob("*.json.gz"))}
    assert docs["2026-11-23"]["status"] == "frozen" and docs["2026-11-24"]["status"] == "open"
    waiting = [e for e in docs["2026-11-24"]["records"] if e["predicted"]]
    assert waiting and {e["rescreen_state"] for e in waiting} == {"due"}
    assert {e["rescreen_due_after_utc"] for e in waiting} == {None}
    _run(world, db, "backfill_b")
    stage = cph.run_days(db, "backfill_b", tmp_path / "out2", log=QUIET)
    assert "2026-11-24" in stage["frozen"] and "2026-11-23" not in stage["changed"]   # a frozen day is not rewritten


# ---- the workflow ----------------------------------------------------------------------------------------------------

def _workflow(name):
    return yaml.safe_load((REPO / ".github" / "workflows" / name).read_text(encoding="utf-8"))


def test_the_backfill_workflow_shares_the_pipelines_concurrency_group_and_role():
    pipe, back = _workflow("pipeline.yml"), _workflow("close-pass-backfill.yml")
    assert back["concurrency"] == pipe["concurrency"]                 # never beside a pipeline run, never cancelled
    on = back.get("on", back.get(True))                               # YAML 1.1 reads a bare `on` as True
    assert list(on) == ["workflow_dispatch"] and set(on["workflow_dispatch"]["inputs"]) >= {"from", "to"}
    (job,) = back["jobs"].values()
    pjob = pipe["jobs"]["pipeline"]
    assert job["environment"] == pjob["environment"] == "production"
    assert job["permissions"] == pjob["permissions"] and back["permissions"] == pipe["permissions"]
    assert job["timeout-minutes"] <= 340
    roles = {s["with"]["role-to-assume"] for s in job["steps"] if "configure-aws-credentials" in s.get("uses", "")}
    assert roles == {s["with"]["role-to-assume"] for s in pjob["steps"] if "configure-aws-credentials" in s.get("uses", "")}
    uses = {s["uses"] for s in job["steps"] if "uses" in s}
    assert uses <= {s["uses"] for s in pjob["steps"] if "uses" in s}  # the same pinned actions
    scripts = "\n".join(s.get("run", "") for s in job["steps"])
    envs = json.dumps([job.get("env", {})] + [s.get("env", {}) for s in job["steps"]])
    assert "run_pipeline.py" not in scripts and "push --pipeline-exit" in scripts and "--keep-run-gate" in scripts
    assert "SPACETRACK" not in envs                                   # never a Space-Track secret

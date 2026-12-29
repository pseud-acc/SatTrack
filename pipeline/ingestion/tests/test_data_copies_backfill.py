"""D-122 backfill staging (q6 A, owner 24 Dec 2026; scripts/data_copies_backfill.py).

Checked with a fake S3 (paged version listings, versioned reads, create-only puts): each UTC day's first run (by run
id, not by upload order) is chosen and every dataset file it pins is copied byte for byte to the staging prefix; files
a pointer does not pin and datasets outside D-122 are left alone; an expired version or a SHA-256 mismatch is skipped
and listed, never filled from another run; a dry run writes nothing; a re-run copies nothing new; an object left by an
interrupted run is kept when its bytes match and refused otherwise; nothing is written outside the staging prefix; the
bucket name never reaches the log. Expected values are literals and plain hashlib.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

PIPELINE = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("data_copies_backfill", PIPELINE / "scripts" / "data_copies_backfill.py")
bf = importlib.util.module_from_spec(spec)
sys.modules["data_copies_backfill"] = bf
spec.loader.exec_module(bf)

UTC = timezone.utc
BUCKET = "secret-bucket-name"


def _err(code):
    e = Exception(code)
    e.response = {"Error": {"Code": code}}
    return e


class FakeS3:
    def __init__(self):
        self.versions = []          # {Key, VersionId, LastModified, body}
        self.objects = {}           # unversioned staging writes
        self.puts = []

    def add(self, key, body, when):
        vid = f"{key.split('/')[-1]}#{len(self.versions)}"
        self.versions.append({"Key": key, "VersionId": vid, "LastModified": when, "body": body})
        return vid

    def list_object_versions(self, Bucket, Prefix, KeyMarker=None, VersionIdMarker=None):
        assert Bucket == BUCKET
        items = [v for v in self.versions if v["Key"].startswith(Prefix)]
        i = 0 if VersionIdMarker is None else next(k for k, v in enumerate(items) if v["VersionId"] == VersionIdMarker) + 1
        page, more = items[i:i + 2], i + 2 < len(items)
        out = {"Versions": [{"Key": v["Key"], "VersionId": v["VersionId"], "LastModified": v["LastModified"],
                             "Size": len(v["body"])} for v in page], "IsTruncated": more}
        if more:
            out.update(NextKeyMarker=page[-1]["Key"], NextVersionIdMarker=page[-1]["VersionId"])
        return out

    def get_object(self, Bucket, Key, VersionId=None):
        if VersionId is not None:
            for v in self.versions:
                if v["Key"] == Key and v["VersionId"] == VersionId:
                    return {"Body": io.BytesIO(v["body"])}
            raise _err("NoSuchVersion")
        if Key not in self.objects:
            raise _err("NoSuchKey")
        return {"Body": io.BytesIO(self.objects[Key])}

    def put_object(self, Bucket, Key, Body, IfNoneMatch=None, ContentType=None):
        assert Key.startswith(bf.STAGED_PREFIX), f"wrote outside the staging prefix: {Key}"
        self.puts.append(Key)
        if IfNoneMatch == "*" and Key in self.objects:
            raise _err("PreconditionFailed")
        self.objects[Key] = Body

    def expire(self, vid):
        self.versions = [v for v in self.versions if v["VersionId"] != vid]


def publish(s3, run_id, when, names, tamper=()):
    """One run as publish_app does it: each file a new version, then the pointer naming version + SHA-256."""
    files = {}
    for n in names:
        body = f"{run_id}:{n}".encode()
        vid = s3.add("app/" + n, body, when)
        sha = hashlib.sha256(b"other" if n in tamper else body).hexdigest()
        files[n] = {"key": "app/" + n, "version_id": vid, "sha256": sha, "rows": 3, "dataset": n.split(".")[0],
                    "schema": 1}
    s3.add("app/current.json", json.dumps({"schema": 1, "run_id": run_id, "files": files}).encode(), when)
    return files


BASE = ["objects.json.br", "objects.json.gz", "close_passes.json.br", "close_passes.json.gz", "places.json.br"]


@pytest.fixture
def s3():
    s = FakeS3()
    # 20 Dec: the 03:17 run, then 09:17. Uploaded out of order on purpose: the run id decides, not the upload.
    s.p0917 = publish(s, "run_2026-12-20T091700Z", datetime(2026, 12, 20, 9, 30, tzinfo=UTC), BASE)
    s.p0317 = publish(s, "run_2026-12-20T031700Z", datetime(2026, 12, 20, 9, 31, tzinfo=UTC), BASE)
    # 21 Dec: the history dataset exists from here (both encodings)
    s.p21 = publish(s, "run_2026-12-21T031700Z", datetime(2026, 12, 21, 3, 40, tzinfo=UTC),
                    BASE + ["satellite_lifecycle.json.br", "satellite_lifecycle.json.gz"])
    publish(s, "run_2026-12-21T151700Z", datetime(2026, 12, 21, 15, 40, tzinfo=UTC), BASE)
    return s


def run(s3, **kw):
    lines = []
    out = bf.stage(s3, BUCKET, log=lines.append, **kw)
    assert not any(BUCKET in line for line in lines)
    return out, lines


def test_a_dry_run_lists_and_writes_nothing(s3):
    out, lines = run(s3, dry_run=True)
    assert s3.puts == [] and out["days"] == 2 and out["planned"] == 4 + 6
    assert any("run_2026-12-20T031700Z" in line for line in lines)


def test_each_days_first_run_is_staged_byte_for_byte_with_a_manifest(s3):
    out, _ = run(s3)
    assert out["new"] == 10 and out["skipped"] == 0
    assert s3.objects[bf.STAGED_PREFIX + "objects/2026-12-20.json.br"] == b"run_2026-12-20T031700Z:objects.json.br"
    assert s3.objects[bf.STAGED_PREFIX + "satellite_lifecycle/2026-12-21.json.gz"] == \
        b"run_2026-12-21T031700Z:satellite_lifecycle.json.gz"
    assert not any("places" in k for k in s3.objects)                      # not a D-122 dataset
    m = json.loads(s3.objects[bf.MANIFEST_KEY])
    day = m["days"]["2026-12-20"]
    assert m["before_v1"] is True and day["run_id"] == "run_2026-12-20T031700Z" and day["before_v1"] is True
    assert "note" in day and "note" not in m["days"]["2026-12-21"]          # the oldest day held is flagged
    f = day["files"]["close_passes.json.gz"]
    assert f["source_version_id"] == s3.p0317["close_passes.json.gz"]["version_id"]
    assert f["sha256"] == hashlib.sha256(b"run_2026-12-20T031700Z:close_passes.json.gz").hexdigest()
    assert f["size"] == len(b"run_2026-12-20T031700Z:close_passes.json.gz") and f["before_v1"] is True
    assert json.loads(s3.objects[day["pointer_staged_key"]])["run_id"] == "run_2026-12-20T031700Z"


def test_a_rerun_copies_nothing_new(s3):
    run(s3)
    before = dict(s3.objects)
    s3.puts.clear()
    out, _ = run(s3)
    assert out["new"] == 0 and out["already"] == 10 and s3.puts == [] and s3.objects == before


def test_expired_or_mismatched_files_are_skipped_and_listed_never_filled_from_another_run(s3):
    s3.expire(s3.p0317["objects.json.gz"]["version_id"])
    publish(s3, "run_2026-12-22T031700Z", datetime(2026, 12, 22, 3, 40, tzinfo=UTC), BASE,
            tamper={"close_passes.json.br"})
    out, lines = run(s3)
    assert sorted(out["skipped_files"]) == [("2026-12-20", "objects.json.gz", "version expired"),
                                            ("2026-12-22", "close_passes.json.br",
                                             "SHA-256 does not match the pointer")]
    assert bf.STAGED_PREFIX + "objects/2026-12-20.json.gz" not in s3.objects
    assert bf.STAGED_PREFIX + "close_passes/2026-12-22.json.br" not in s3.objects
    m = json.loads(s3.objects[bf.MANIFEST_KEY])
    assert m["days"]["2026-12-20"]["skipped"] == {"objects.json.gz": "version expired"}
    # once the day's first run is gone entirely, a later sitting never re-stages the day from another run
    for n, e in s3.p0317.items():
        s3.expire(e["version_id"])
    s3.versions = [v for v in s3.versions if not (v["Key"] == "app/current.json" and b"T031700Z" in v["body"]
                                                  and b"2026-12-20" in v["body"])]
    out, lines = run(s3)
    assert m["days"]["2026-12-20"]["run_id"] == json.loads(s3.objects[bf.MANIFEST_KEY])["days"]["2026-12-20"]["run_id"]
    assert any("kept as staged" in line for line in lines)


def test_an_interrupted_runs_object_is_kept_if_identical_and_refused_otherwise(s3):
    key = bf.STAGED_PREFIX + "objects/2026-12-20.json.br"
    s3.objects[key] = b"run_2026-12-20T031700Z:objects.json.br"
    out, _ = run(s3)
    assert out["new"] == 10
    fresh = FakeS3()
    publish(fresh, "run_2026-12-20T031700Z", datetime(2026, 12, 20, 3, 40, tzinfo=UTC), BASE)
    fresh.objects[key] = b"different"
    with pytest.raises(RuntimeError, match="other bytes"):
        bf.stage(fresh, BUCKET, log=lambda *_: None)


def test_the_cli_needs_a_bucket(monkeypatch, capsys):
    monkeypatch.delenv("SATTRACK_S3_BUCKET", raising=False)
    assert bf.main(["stage", "--dry-run"]) == 2
    assert "SATTRACK_S3_BUCKET" in capsys.readouterr().out

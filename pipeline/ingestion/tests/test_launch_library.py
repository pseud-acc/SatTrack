"""Upcoming launches from Launch Library 2 (D-118): download rules, keeping the last copy, and the dbt models and the
export query run on the result.

No network: a fake opener answers from the committed sample (tests/fixtures/ll2/: six real launches from LL2's upcoming
list of 23 Dec 2026, trimmed to the fields around those SatTrack reads: one already launched, a confirmed launch, an
unannounced payload, two to be confirmed, a month-only date). The dbt models and the export analysis are rendered by
substituting source(), ref() and the audit macro, then run in DuckDB on the landed table, so the launched-status rule,
the flags, the casts and the record contract are tested in CI without a dbt build. Expected values are read from the
fixture's JSON directly.
"""
from __future__ import annotations

import io
import json
import re
import sys
import time
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pytest
from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sattrack_ingest import audit, launch_library, raw_writer  # noqa: E402
from sattrack_ingest.config import RunContext  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ll2" / "upcoming_2026-12-23.json"
PIPELINE = Path(__file__).resolve().parents[2]
TRANSFORM = PIPELINE / "transform"
CONTRACT = PIPELINE.parent / "app" / "contracts" / "launches_upcoming.schema.json"
HOUR = 3600.0
LAUNCHED = {"Success", "Failure", "Partial Failure", "In Flight"}


def body() -> str:
    return FIXTURE.read_text(encoding="utf-8")


def launches() -> list[dict]:
    return json.loads(body())["results"]


class Fake:
    """Answers every request with one answer: a body, an HTTP error status (int) or an exception. Records requests."""

    def __init__(self, answer):
        self.answer, self.requests = answer, []

    def __call__(self, request, timeout):
        self.requests.append((request, timeout))
        if isinstance(self.answer, int):
            raise urllib.error.HTTPError(request.full_url, self.answer, "refused", {}, None)
        if isinstance(self.answer, BaseException):
            raise self.answer
        return io.BytesIO(self.answer.encode())


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(raw_writer, "RAW_HISTORY_DIR", tmp_path / "raw_history")
    con = duckdb.connect(str(tmp_path / "wh.duckdb"))
    ops = duckdb.connect(str(tmp_path / "ops.duckdb"))
    ops.execute(audit.DDL)
    yield con, ops
    con.close()
    ops.close()


def ingest(env, fake, now=None, run="run_2026-12-23T180000Z"):
    con, ops = env
    now = now if now is not None else time.time()
    ctx = RunContext(run_id=run, loaded_at=datetime.fromtimestamp(now, timezone.utc).isoformat())
    return launch_library.ingest_launch_library(con, ops, ctx, opener=fake, clock=lambda: now)


def landed(con) -> list[dict]:
    cur = con.execute(f"select * from {launch_library.SCHEMA}.{launch_library.TABLE} order by cast(_source_row_number as int)")
    names = [d[0] for d in cur.description]
    return [dict(zip(names, row)) for row in cur.fetchall()]


# --- download rules ---------------------------------------------------------------------------------------------------

def test_lands_every_launch_with_the_fields_read(env):
    out = ingest(env, Fake(body()))
    assert out["stage_status"] == "ok" and out[launch_library.TABLE] == len(launches())
    rows = landed(env[0])
    for row, src in zip(rows, launches()):
        assert row["id"] == src["id"] and row["net"] == src["net"] and row["name"] == src["name"]
        assert row["status__abbrev"] == src["status"]["abbrev"]
        assert row["net_precision__abbrev"] == src["net_precision"]["abbrev"]
        assert row["rocket__configuration__full_name"] == src["rocket"]["configuration"]["full_name"]
        assert row["mission__name"] == src["mission"]["name"]
        assert row["pad__location__name"] == src["pad"]["location"]["name"]
        assert row["pad__country__alpha_2_code"] == src["pad"]["country"]["alpha_2_code"]
        assert row["pad__latitude"] == str(src["pad"]["latitude"])
        assert row["launch_designator"] is None   # null in LL2: an empty value, not "None"
    assert set(rows[0]) == set(launch_library.COLUMNS) | set(launch_library.METADATA)


def test_one_identifiable_request_with_a_timeout(env):
    fake = Fake(body())
    ingest(env, fake)
    assert len(fake.requests) == 1
    request, timeout = fake.requests[0]
    assert request.full_url == launch_library.URL and timeout == launch_library.TIMEOUT_S
    agent = request.get_header("User-agent")
    assert "SatTrack" in agent and "sattrackapp.com" in agent and "@" not in agent   # identifiable, no personal details


@pytest.mark.parametrize("answer", [429, 503, 404, urllib.error.URLError("timed out"), TimeoutError()])
def test_a_refusal_or_no_answer_keeps_the_last_copy_and_is_never_retried(env, answer):
    t0 = time.time()
    ingest(env, Fake(body()), now=t0 - 7 * HOUR)
    before = landed(env[0])
    fake = Fake(answer)
    out = ingest(env, fake, now=t0, run="run_2026-12-24T000000Z")
    assert out["stage_status"] == "skipped" and "kept last copy" in out["reason"]
    assert len(fake.requests) == 1                     # never retried within the run
    assert landed(env[0]) == before


@pytest.mark.parametrize("answer, why", [
    ("<html>busy</html>", "not JSON"),
    ('{"count": 0, "results": []}', "no results"),
    (json.dumps({"results": [{"id": "x", "net": None, "status": {"abbrev": "Go"}}]}), "no net"),
    (json.dumps({"results": [{"id": "x", "net": "2026-12-24T00:00:00Z"}]}), "no status__abbrev"),
    (json.dumps({"results": [{"id": "x", "net": "2026-12-24T00:00:00Z", "status": {"abbrev": "Go"}}] * 2}), "twice"),
])
def test_an_unusable_answer_replaces_nothing(env, answer, why):
    t0 = time.time()
    ingest(env, Fake(body()), now=t0 - 7 * HOUR)
    before = landed(env[0])
    out = ingest(env, Fake(answer), now=t0)
    assert out["stage_status"] == "skipped" and why in out["reason"]
    assert landed(env[0]) == before


def test_a_first_run_that_gets_nothing_lands_an_empty_table(env):
    out = ingest(env, Fake(429))
    assert out["created_empty"] == [launch_library.TABLE] and out["stage_status"] == "skipped"
    assert landed(env[0]) == []


def test_no_request_within_the_hour(env):
    t0 = time.time()
    ingest(env, Fake(body()), now=t0)
    fake = Fake(body())
    out = ingest(env, fake, now=t0 + 0.5 * HOUR)
    assert out["stage_status"] == "skipped" and fake.requests == []
    fake = Fake(body())
    assert ingest(env, fake, now=t0 + 1.5 * HOUR)["stage_status"] == "ok" and len(fake.requests) == 1


def test_every_call_is_recorded(env):
    ingest(env, Fake(429))
    rows = env[1].execute("select source, http_status, retries, error from audit.ingestion_call").fetchall()
    assert rows == [("ll2", 429, 0, "HTTP 429")]


def test_the_pipeline_runs_it_without_holding_a_unit():
    text = (PIPELINE / "run_pipeline.py").read_text(encoding="utf-8")
    assert '("launch_library", launch_library.ingest_launch_library, [])' in text


# --- dbt models and the export query on the landed table ---------------------------------------------------------------

def render(sql: str) -> str:
    sql = re.sub(r"\{\{\s*config\([^)]*\)\s*\}\}", "", sql)
    sql = re.sub(r"\{\{\s*source\('ll2',\s*'(\w+)'\)\s*\}\}", r"raw_ll2.\1", sql)
    sql = re.sub(r"\{\{\s*ref\('(\w+)'\)\s*\}\}", r"\1", sql)
    return sql.replace("{{ helper__audit_fields() }}",
                       "cast(current_timestamp as timestamp) as inserted_date_time, 'test' as inserted_by")


MODELS = [("stg__ll2__launch_upcoming", TRANSFORM / "models" / "staging" / "ll2"),
          ("int__ll2__launch_upcoming", TRANSFORM / "models" / "intermediate" / "launch"),
          ("fct__launch_upcoming", TRANSFORM / "models" / "marts" / "launch")]


@pytest.fixture
def built(env):
    ingest(env, Fake(body()))
    con = env[0]
    for name, folder in MODELS:
        con.execute(f"create or replace table {name} as " + render((folder / f"{name}.sql").read_text(encoding="utf-8")))
    return con


def test_launched_launches_are_dropped_and_the_rest_kept(built):
    ids = {r[0] for r in built.execute("select ll2_launch_id from fct__launch_upcoming").fetchall()}
    assert ids == {r["id"] for r in launches() if r["status"]["abbrev"] not in LAUNCHED}
    assert len(ids) == len(launches()) - 1   # the fixture's Electron of 23 Dec had flown


def test_flags_and_casts(built):
    rows = {r[0]: r[1:] for r in built.execute(
        "select ll2_launch_id, flag_payload_announced, flag_date_confirmed, ll2_net, ll2_pad_latitude "
        "from fct__launch_upcoming").fetchall()}
    for src in launches():
        if src["id"] not in rows:
            continue
        announced, confirmed, net, lat = rows[src["id"]]
        assert announced == (0 if src["mission"]["name"] == "Unknown Payload" else 1)
        assert confirmed == (1 if src["status"]["abbrev"] == "Go" else 0)
        assert net == datetime.strptime(src["net"], "%Y-%m-%dT%H:%M:%SZ")
        assert lat == pytest.approx(float(src["pad"]["latitude"]))


def test_the_export_query_meets_the_contract(built):
    sql = render((TRANSFORM / "analyses" / "app_export" / "app__launches_upcoming.sql").read_text(encoding="utf-8"))
    cur = built.execute(sql)
    names = [d[0] for d in cur.description]
    records = [dict(zip(names, row)) for row in cur.fetchall()]
    schema = json.loads(CONTRACT.read_text(encoding="utf-8"))
    envelope = {"dataset": "launches_upcoming", "schema": 1, "count": len(records),
                "generated_at": "2026-12-23T18:00:00+00:00", "run_id": "run_2026-12-23T180000Z", "key": "ll2_launch_id",
                "attribution": ["Upcoming launches: Launch Library 2 (The Space Devs)"], "caution": None,
                "records": records}
    errors = list(Draft202012Validator(schema).iter_errors(envelope))
    assert not errors, errors[:3]
    keys = [r["ll2_launch_id"] for r in records]
    assert keys == sorted(set(keys))
    starlink = next(r for r in records if r["ll2_mission_name"] == "Starlink Group 15-21")
    assert starlink["ll2_net"] == "2026-12-23T22:49:25" and starlink["ll2_net_precision"] == "SEC"
    where = {r["id"]: r["pad"] for r in launches()}
    for r in records:
        pad = where[r["ll2_launch_id"]]
        assert (r["ll2_pad_latitude"], r["ll2_pad_longitude"]) == pytest.approx((float(pad["latitude"]), float(pad["longitude"])))
    assert len({r["fetched_at"] for r in records}) == 1

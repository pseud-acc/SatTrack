"""Amateur radio (D-126): download rules for SatNOGS DB and AMSAT, and keeping the last copy.

No network: a fake opener answers from committed samples (tests/fixtures/amateur_radio/: real rows of 26 Dec 2026 for
seven amateur satellites, one other satellite and two AMSAT listings with no catalogue number; SatNOGS DB, CC BY-SA 4.0;
Satellite status data: AMSAT, https://status.amsat.org). Expected values are read from the samples directly.
"""
from __future__ import annotations

import io
import json
import sys
import time
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sattrack_ingest import amateur_radio as ar, audit, raw_writer  # noqa: E402
from sattrack_ingest.config import RunContext  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "amateur_radio"
PIPELINE = Path(__file__).resolve().parents[2]
HOUR = 3600.0
BODY = {feed.url: (FIXTURES / f"{name}_2026-12-26.json").read_text(encoding="utf-8")
        for feed, name in ((ar.TRANSMITTERS, "satnogs_transmitters"), (ar.SUMMARY, "amsat_summary"), (ar.CATALOG, "amsat_catalog"))}
SOURCES = [(ar.ingest_satnogs, (ar.TRANSMITTERS,)), (ar.ingest_amsat, (ar.SUMMARY, ar.CATALOG))]


class Fake:
    """Answers each address from the samples, or with an override: a body, an HTTP status (int) or an exception."""

    def __init__(self, **override):
        self.override, self.requests, self.pauses = override, [], []

    def __call__(self, request, timeout):
        self.requests.append((request, timeout))
        table = next(f.table for _, feeds in SOURCES for f in feeds if f.url == request.full_url)
        answer = self.override.get(table, BODY[request.full_url])
        if isinstance(answer, int):
            raise urllib.error.HTTPError(request.full_url, answer, "refused", {}, None)
        if isinstance(answer, BaseException):
            raise answer
        return io.BytesIO(answer.encode())


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(raw_writer, "RAW_HISTORY_DIR", tmp_path / "raw_history")
    con, ops = duckdb.connect(str(tmp_path / "wh.duckdb")), duckdb.connect(str(tmp_path / "ops.duckdb"))
    ops.execute(audit.DDL)
    yield con, ops
    con.close()
    ops.close()


def run(env, ingest, fake, now, run_id="run_2026-12-26T180000Z"):
    ctx = RunContext(run_id=run_id, loaded_at=datetime.fromtimestamp(now, timezone.utc).isoformat())
    return ingest(*env, ctx, opener=fake, clock=lambda: now, sleep=fake.pauses.append)


def landed(con, feed):
    cur = con.execute(f"select * from {feed.schema}.{feed.table} order by cast(_source_row_number as int)")
    names = [d[0] for d in cur.description]
    return [dict(zip(names, row)) for row in cur.fetchall()]


def sample(feed):
    doc = json.loads(BODY[feed.url])
    return doc["data"] if isinstance(doc, dict) else doc


@pytest.mark.parametrize("ingest, feeds", SOURCES)
def test_lands_every_row_with_only_the_named_columns(env, ingest, feeds):
    out = run(env, ingest, Fake(), time.time())
    assert out["stage_status"] == "ok"
    for feed in feeds:
        rows, want = landed(env[0], feed), sample(feed)
        assert len(rows) == out[feed.table] == len(want)
        assert set(rows[0]) == set(feed.columns) | set(ar.METADATA)
        for row, src in zip(rows, want):
            assert {c: row[c] for c in feed.columns} == {c: None if src[c] in (None, "") else str(src[c]) for c in feed.columns}


def test_text_with_quotes_tabs_and_line_breaks_stays_in_its_own_column(env):
    rows = sample(ar.TRANSMITTERS)
    assert any('"' in (r["description"] or "") for r in rows)   # the ISS: Control Module "Zarya"
    rows[0] = {**rows[0], "description": 'a "b"\tc\r\nd'}
    run(env, ar.ingest_satnogs, Fake(transmitter=json.dumps(rows)), time.time())
    first = landed(env[0], ar.TRANSMITTERS)[0]
    assert first["description"] == 'a "b" c  d' and first["uuid"] == rows[0]["uuid"] and first["status"] == rows[0]["status"]


def test_nothing_about_an_operator_is_landed(env):
    """AMSAT's terms and D-126: counts and times only, even if AMSAT one day adds a reporter to the summary."""
    doc = json.loads(BODY[ar.SUMMARY.url])
    for row in doc["data"]:
        row.update(callsign="N0CALL", grid_square="AA00")
    run(env, ar.ingest_amsat, Fake(report_summary=json.dumps(doc)), time.time())
    assert "N0CALL" not in str(landed(env[0], ar.SUMMARY)) and "AA00" not in str(landed(env[0], ar.SUMMARY))


@pytest.mark.parametrize("ingest, feeds", SOURCES)
def test_one_identifiable_request_per_address_with_a_pause_between(env, ingest, feeds):
    fake = Fake()
    run(env, ingest, fake, time.time())
    assert [r.full_url for r, _ in fake.requests] == [f.url for f in feeds]
    assert fake.pauses == [ar.AMSAT_PAUSE_S] * (len(feeds) - 1)
    for request, timeout in fake.requests:
        agent = request.get_header("User-agent")
        assert timeout == ar.TIMEOUT_S and "SatTrack" in agent and "sattrackapp.com" in agent and "@" not in agent


ANSWERS = [(429, "HTTP 429"), (503, "HTTP 503"), (urllib.error.URLError("timed out"), "no answer"), ("<html>", "not JSON"),
           ('{"data": []}', "no rows"), ('{"data": [{"x": 1}]}', "has no")]


@pytest.mark.parametrize("answer, why", ANSWERS)
@pytest.mark.parametrize("ingest, feeds, bad", [(i, f, b) for i, f in SOURCES for b in f])
def test_a_refusal_or_a_bad_answer_keeps_the_whole_last_copy_and_is_never_retried(env, ingest, feeds, bad, answer, why):
    t0 = time.time()
    run(env, ingest, Fake(), t0 - 30 * HOUR)
    before = [landed(env[0], f) for f in feeds]
    fake = Fake(**{bad.table: answer})
    out = run(env, ingest, fake, t0, "run_2026-12-28T000000Z")
    assert out["stage_status"] == "skipped" and why in out["reason"] and "kept last copy" in out["reason"]
    assert [r.full_url for r, _ in fake.requests].count(bad.url) == 1
    assert [landed(env[0], f) for f in feeds] == before   # both AMSAT tables stay, never one new and one old


def test_a_sharply_smaller_download_or_a_repeated_key_is_not_used(env):
    t0, rows = time.time(), sample(ar.TRANSMITTERS)
    run(env, ar.ingest_satnogs, Fake(), t0 - 60 * HOUR)
    out = run(env, ar.ingest_satnogs, Fake(transmitter=json.dumps(rows[:len(rows) // 2 - 1])), t0 - 30 * HOUR)
    assert out["stage_status"] == "skipped" and "last time" in out["reason"]
    out = run(env, ar.ingest_satnogs, Fake(transmitter=json.dumps(rows + rows[:1])), t0)
    assert out["stage_status"] == "skipped" and "twice" in out["reason"]
    assert len(landed(env[0], ar.TRANSMITTERS)) == len(rows)


@pytest.mark.parametrize("ingest, feeds", SOURCES)
def test_a_first_run_that_gets_nothing_lands_empty_tables(env, ingest, feeds):
    out = run(env, ingest, Fake(**{feeds[0].table: 429}), time.time())
    assert out["created_empty"] == [f.table for f in feeds] and out["stage_status"] == "skipped"
    assert all(landed(env[0], f) == [] for f in feeds)
    assert env[1].execute("select source, http_status, retries from audit.ingestion_call").fetchall() == [(feeds[0].source, 429, 0)]


@pytest.mark.parametrize("ingest, hours", [(ar.ingest_satnogs, ar.SATNOGS_MIN_HOURS), (ar.ingest_amsat, ar.AMSAT_MIN_HOURS)])
def test_no_request_before_the_minimum_age(env, ingest, hours):
    t0 = time.time()
    run(env, ingest, Fake(), t0)
    early, due = Fake(), Fake()
    assert run(env, ingest, early, t0 + 0.9 * hours * HOUR)["stage_status"] == "skipped" and early.requests == []
    assert run(env, ingest, due, t0 + 1.1 * hours * HOUR)["stage_status"] == "ok" and due.requests


def test_the_pipeline_runs_both_without_holding_a_unit():
    text = (PIPELINE / "run_pipeline.py").read_text(encoding="utf-8")
    assert '("satnogs", amateur_radio.ingest_satnogs, [])' in text and '("amsat", amateur_radio.ingest_amsat, [])' in text

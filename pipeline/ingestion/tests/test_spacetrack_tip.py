"""Space-Track TIP re-entry forecasts (roadmap 7.5, D-064, D-076): how the ingest asks for them and lands them.

No network and no account: a fake session stands in for requests.Session, and the messages are Space-Track's own
published example (fixtures/spacetrack/README.md). What is checked:
  * messages are appended by their ID: a second download adds only the new ones and never changes a landed row;
  * the raw table exists from the first run, even when the query fails, because the tracking models read it;
  * a TIP problem is a warning on the stage and never costs the GP data fetched in the same session;
  * at most one TIP query in TIP_MIN_MINUTES, whatever the session's time zone, and none when the log can't be read.
"""
from __future__ import annotations

import json
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:   # the test environment (the `bouncer` group) has no requests; the tests replace its Session anyway
    import requests  # noqa: F401
except ImportError:
    sys.modules["requests"] = types.SimpleNamespace(Session=None, RequestException=OSError)
from sattrack_ingest import audit, extractors, raw_writer  # noqa: E402
from sattrack_ingest.config import RunContext  # noqa: E402

EXAMPLE = json.loads((Path(__file__).resolve().parent / "fixtures" / "spacetrack" / "tip_example.json")
                     .read_text(encoding="utf-8"))
GP = [{"NORAD_CAT_ID": "25544", "OBJECT_NAME": "ISS (ZARYA)"}]
BOXSCORE = [{"SPADOC_CD": "US", "COUNTRY": "UNITED STATES"}]


class Response:
    def __init__(self, status=200, body=None, text=""):
        self.status_code, self._body, self.text = status, body, text
        self.content = json.dumps(body).encode() if body is not None else text.encode()

    def json(self):
        if self._body is None:
            raise ValueError("not JSON")
        return self._body


class FakeSession:
    """Answers by Space-Track class; `tip` may be a Response, a list of messages or an exception to raise."""
    made = []

    def __init__(self, tip):
        self.tip, self.calls = tip, []
        FakeSession.made.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def post(self, url, **kw):
        self.calls.append("login")
        return Response(200, text="")

    def get(self, url, **kw):
        if "/class/tip/" in url:
            self.calls.append("tip")
            if isinstance(self.tip, Exception):
                raise self.tip
            return self.tip if isinstance(self.tip, Response) else Response(200, self.tip)
        if "/class/gp/" in url:
            self.calls.append("gp")
            return Response(200, GP)
        if "/class/boxscore/" in url:
            self.calls.append("boxscore")
            return Response(200, BOXSCORE)
        self.calls.append("logout")
        return Response(200, text="")


@pytest.fixture
def run(tmp_path, monkeypatch):
    """run(tip, run_id) -> (stage result, the session's calls) on one warehouse and one ops database."""
    monkeypatch.setattr(raw_writer, "RAW_HISTORY_DIR", tmp_path / "raw_history")
    monkeypatch.setattr(extractors, "resolve_spacetrack_credentials", lambda: ("user", "not-a-real-password"))
    monkeypatch.setattr(extractors.time, "sleep", lambda s: None)
    con, ops = duckdb.connect(), duckdb.connect()
    ops.execute(audit.DDL)
    FakeSession.made = []

    def go(tip, run_id="run_2026-12-06T031700Z", forget_calls=True):
        if forget_calls:   # as if the earlier run was hours ago: nothing is "fresh"
            ops.execute("delete from audit.ingestion_call")
            for t in ("gp", "boxscore"):
                if con.execute("select count(*) from duckdb_tables() where table_name = ?", [t]).fetchone()[0]:
                    con.execute(f"update raw_spacetrack.{t} set _loaded_at = '2020-01-01T00:00:00+00:00'")
        # the whole module, not one attribute: another test file may have left its own stand-in for requests
        monkeypatch.setattr(extractors, "requests",
                            types.SimpleNamespace(Session=lambda: FakeSession(tip), RequestException=OSError))
        before = len(FakeSession.made)
        out = extractors.ingest_spacetrack(con, ops, RunContext(run_id=run_id, loaded_at=datetime.now(timezone.utc).isoformat()))
        calls = FakeSession.made[-1].calls if len(FakeSession.made) > before else []
        return out, calls

    go.con, go.ops = con, ops
    return go


def tip_rows(con):
    return con.execute('select "ID", "NORAD_CAT_ID", "DECAY_EPOCH", "WINDOW", _run_id from raw_spacetrack.tip '
                       'order by cast("ID" as integer)').fetchall()


def test_messages_land_unchanged_with_metadata(run):
    out, calls = run(EXAMPLE)
    assert out["tip_new"] == 8 and "stage_status" not in out
    assert calls == ["login", "gp", "boxscore", "tip", "logout"]
    rows = tip_rows(run.con)
    assert [r[0] for r in rows] == [str(i) for i in range(5137, 5145)]
    assert rows[-1] == ("5144", "40589", "2015-04-22 19:00:00", "1", "run_2026-12-06T031700Z")
    cols = [c[0] for c in run.con.execute("describe raw_spacetrack.tip").fetchall()]
    assert cols == extractors.TIP_COLUMNS + raw_writer.METADATA_COLUMNS
    assert set(c[1] for c in run.con.execute("describe raw_spacetrack.tip").fetchall()) == {"VARCHAR"}


def test_a_second_download_adds_only_new_messages_and_changes_no_landed_row(run):
    run(EXAMPLE[2:], run_id="run_2026-12-06T031700Z")                 # the six oldest messages
    changed = [dict(m, WINDOW="9999") for m in EXAMPLE]              # the source now says something else for all
    out, _ = run(changed, run_id="run_2026-12-07T031700Z")
    assert out["tip_new"] == 2
    rows = tip_rows(run.con)
    assert len(rows) == 8
    assert [(r[3], r[4]) for r in rows[:6]] == [(m["WINDOW"], "run_2026-12-06T031700Z") for m in reversed(EXAMPLE[2:])]
    assert [(r[0], r[3], r[4]) for r in rows[6:]] == [("5143", "9999", "run_2026-12-07T031700Z"),
                                                     ("5144", "9999", "run_2026-12-07T031700Z")]


def test_messages_older_than_the_lookback_stay(run):
    run(EXAMPLE)
    out, _ = run([], run_id="run_2026-12-20T031700Z")                 # nothing in the last days: the table is kept
    assert out["tip_new"] == 0 and len(tip_rows(run.con)) == 8


def test_a_message_without_an_id_or_repeated_in_one_download_is_left_out(run):
    out, _ = run([EXAMPLE[0], dict(EXAMPLE[0], WINDOW="5"), dict(EXAMPLE[1], ID=None), dict(EXAMPLE[2], ID="")])
    assert out["tip_new"] == 1 and tip_rows(run.con)[0][3] == "1"


def test_a_field_space_track_adds_gets_its_own_column(run):
    run(EXAMPLE[:1])
    run([dict(EXAMPLE[1], NEW_FIELD="x")], run_id="run_2026-12-07T031700Z")
    assert run.con.execute('select "ID", "NEW_FIELD" from raw_spacetrack.tip order by "ID"').fetchall() == [
        ("5143", "x"), ("5144", None)]


@pytest.mark.parametrize("tip, said", [
    (Response(500, text="Internal Server Error"), "HTTP 500"),
    (Response(200, text="<html>maintenance</html>"), "ValueError"),
    (Response(200, {"error": "You've violated your query rate limit"}), "not a list of messages"),
    (ConnectionError("connection reset"), "ConnectionError"),
])
def test_a_tip_problem_is_a_warning_and_keeps_gp_and_the_landed_messages(run, tip, said):
    run(EXAMPLE)
    out, calls = run(tip, run_id="run_2026-12-07T031700Z")
    assert calls == ["login", "gp", "boxscore", "tip", "logout"]      # asked once, no retry
    assert out["gp"] == 1 and out["boxscore"] == 1
    assert out["stage_status"] == "warn" and said in out["reason"] and "kept the messages already landed" in out["reason"]
    assert len(tip_rows(run.con)) == 8
    logged = run.ops.execute("select http_status, rows, error from audit.ingestion_call "
                             "where target_table = 'raw_spacetrack.tip' and run_id = 'run_2026-12-07T031700Z'").fetchall()
    assert len(logged) == 1 and logged[0][1] == 0 and logged[0][2]


def test_the_table_exists_from_the_first_run_even_when_the_query_fails(run):
    out, _ = run(Response(503, text=""))
    assert out["stage_status"] == "warn"
    assert run.con.execute("select count(*) from raw_spacetrack.tip").fetchone()[0] == 0
    assert [c[0] for c in run.con.execute("describe raw_spacetrack.tip").fetchall()][:14] == extractors.TIP_COLUMNS


def test_the_table_exists_even_when_the_login_is_blocked(run):
    run.ops.execute("insert into audit.login_state values ('spacetrack', 3, now(), null, 'x')")
    with pytest.raises(extractors.LoginBlocked):
        run(EXAMPLE)
    assert run.con.execute("select count(*) from raw_spacetrack.tip").fetchone()[0] == 0


@pytest.mark.parametrize("zone", ["UTC", "Asia/Tokyo", "America/Los_Angeles"])
def test_at_most_one_tip_query_in_the_minimum_interval(run, zone):
    run.ops.execute(f"set timezone = '{zone}'")
    run(EXAMPLE[4:])
    out, calls = run(EXAMPLE, run_id="run_2026-12-06T034000Z", forget_calls=False)    # 23 minutes later
    assert out == {"skipped_fresh": ["gp", "boxscore", "tip"]} and calls == []
    assert len(tip_rows(run.con)) == 4
    skipped = run.ops.execute("select count(*) from audit.ingestion_call where target_table = 'raw_spacetrack.tip' "
                              "and flag_skipped_fresh = 1").fetchone()[0]
    assert skipped == 1
    # an hour on, the same log lets the query through (the GP tables are still fresh, so only TIP is asked)
    run.ops.execute("update audit.ingestion_call set started_at = started_at - interval 56 minute")
    out, calls = run(EXAMPLE, run_id="run_2026-12-06T041700Z", forget_calls=False)
    assert calls == ["login", "tip", "logout"] and out["tip_new"] == 4


def test_a_failed_query_also_counts_towards_the_interval(run):
    run(Response(500, text=""))
    out, calls = run(EXAMPLE, run_id="run_2026-12-06T034000Z", forget_calls=False)
    assert calls == [] and "tip_new" not in out


def test_an_unreadable_call_log_means_no_query(run):
    run(EXAMPLE[4:])
    run.ops.execute("alter table audit.ingestion_call rename to ingestion_call_gone")
    assert extractors._tip_asked_recently(run.ops) is True


def test_the_query_is_one_bounded_request():
    assert extractors.TIP_QUERY == "/basicspacedata/query/class/tip/INSERT_EPOCH/%3Enow-10/format/json"
    assert extractors.TIP_MIN_MINUTES >= 55          # Space-Track: the tip class at most once an hour


def test_history_is_written_only_when_messages_arrive(run, tmp_path):
    run(EXAMPLE)
    run([], run_id="run_2026-12-07T031700Z")
    files = sorted(p.name for p in (tmp_path / "raw_history" / "raw_spacetrack" / "tip").glob("*.parquet"))
    assert files == ["run_2026-12-06T031700Z.parquet"]

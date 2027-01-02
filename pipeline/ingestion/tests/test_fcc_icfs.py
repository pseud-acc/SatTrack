"""The FCC's filing system, ICFS (D-146): the loader's politeness and paging rules, and the dbt models and export over ten
real filings.

The fixture (fixtures/fcc_icfs/filings.json) is ten filings as the FCC's address gave them on 31 December 2026 (US
government work), each cut to two documents and two frequency rows. Expected values were read off them by eye. Longer
lists are made here by numbering copies of one of them. Nothing in this file reaches the network."""
from __future__ import annotations

import copy
import io
import json
import re
import sys
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pytest
from jsonschema import Draft202012Validator

PIPELINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PIPELINE / "ingestion"))
from sattrack_ingest import audit, fcc_icfs, fcc_notices, raw_writer  # noqa: E402
from sattrack_ingest.config import RunContext  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
TRANSFORM = PIPELINE / "transform"
CONTRACT = PIPELINE.parent / "app" / "contracts" / "fcc_filings.schema.json"
REAL = json.loads((FIXTURES / "fcc_icfs" / "filings.json").read_text(encoding="utf-8"))["result"]["records"]
START = datetime(2026, 12, 31, 10, 0, tzinfo=timezone.utc).timestamp()
HOUR = 3600.0
SIZE = fcc_icfs.PAGE_SIZE


def numbered(count: int, first: int = 1) -> list[dict]:
    """`count` filings, newest first, as copies of a real one with file numbers and filing times of their own."""
    out = []
    for n in range(first + count - 1, first - 1, -1):
        r = copy.deepcopy(REAL[1])
        r["file_number"] = f"SAT-STA-20250101-{n:05d}"
        r["date_filed"] = f"2025-01-01 {n // 3600:02d}:{n // 60 % 60:02d}:{n % 60:02d}"
        out.append(r)
    return out


class Icfs:
    """A stand-in for the FCC's address: `filings` newest first, served a page at a time. `fail_at` gives the n-th request
    of this stand-in's life an exception or a body of its own; `remaining` the allowance header of the n-th."""

    def __init__(self, filings: list[dict], fail_at: dict | None = None, remaining: dict | None = None, reset="600"):
        self.filings, self.fail_at, self.remaining, self.reset = filings, fail_at or {}, remaining or {}, reset
        self.requests, self.pages = [], []

    def __call__(self, request, timeout):
        self.requests.append((request, timeout))
        asked = json.loads(request.data)
        self.pages.append(asked["page"])
        n = len(self.requests)
        answer = self.fail_at.get(n)
        if isinstance(answer, Exception):
            raise answer
        size = asked["page_size"]
        if answer is None:
            start = (asked["page"] - 1) * size
            answer = self.body(self.filings[start:start + size], asked["page"], size)
        body = io.BytesIO(answer if isinstance(answer, bytes) else json.dumps(answer).encode("utf-8"))
        body.status = 200
        body.headers = {"X-RateLimit-Limit": "25", "X-RateLimit-Remaining": str(self.remaining.get(n, 24)),
                        "X-RateLimit-Reset": self.reset}
        return body

    def body(self, records, page, size) -> dict:
        total = len(self.filings)
        return {"result": {"metadata": {"current_page": float(page), "total_pages": float(max(1, -(-total // size))),
                                        "total_records": total, "comments": []}, "records": records}}


def refusal(code: int, headers: dict | None = None) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(fcc_icfs.URL, code, "refused", headers or {}, io.BytesIO(b""))


class Clock:
    def __init__(self, now=START):
        self.now, self.pauses = now, []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.pauses.append(seconds)
        self.now += seconds


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(raw_writer, "RAW_HISTORY_DIR", tmp_path / "raw_history")
    con, ops = duckdb.connect(str(tmp_path / "wh.duckdb")), duckdb.connect(str(tmp_path / "ops.duckdb"))
    ops.execute(audit.DDL)
    yield con, ops
    con.close()
    ops.close()


def ingest(env, site, clock, run="run_1"):
    ctx = RunContext(run_id=run, loaded_at=datetime.fromtimestamp(clock.now, timezone.utc).isoformat())
    return fcc_icfs.ingest_icfs(*env, ctx, opener=site, clock=clock, sleep=clock.sleep)


def held(env) -> dict:
    return dict(env[0].execute('select file_number, state from raw_fcc.icfs_filing').fetchall())


def snapshot(env) -> list:
    return env[0].execute("select * from raw_fcc.icfs_filing order by file_number").fetchall() + \
        env[0].execute("select * from raw_fcc.icfs_read_progress").fetchall()


def run_until_walked(env, site, clock, limit=40) -> int:
    """Runs six hours apart until the first walk has reached the oldest filing; returns how many it took."""
    for n in range(1, limit + 1):
        before = len(site.requests)
        ingest(env, site, clock, run=f"run_{n}")
        assert len(site.requests) - before <= fcc_icfs.MAX_REQUESTS
        if fcc_icfs.read_progress(env[0])["passes_completed"] >= 1:
            return n
        clock.now += 6 * HOUR
    raise AssertionError("never finished the walk")


# --- politeness --------------------------------------------------------------------------------------------------------

def test_the_request_says_who_is_asking_and_gives_no_personal_detail(env):
    site = Icfs(REAL)
    ingest(env, site, Clock())
    request, timeout = site.requests[0]
    agent = request.get_header("User-agent")
    assert agent == fcc_icfs.USER_AGENT and "SatTrack" in agent and "https://www.sattrackapp.com" in agent
    assert "@" not in agent and "Mozilla" not in agent           # no address of a person, and no browser's name
    assert request.get_method() == "POST" and request.full_url == "https://api.fcc.gov/icfs-public/exp/api/v1/filing"
    assert json.loads(request.data) == {"page": 1, "page_size": 100, "subsystem": "SAT"}
    assert timeout == fcc_icfs.TIMEOUT_S and len(site.requests) == 1


def test_the_budget_is_small_and_well_under_the_fccs_allowance():
    assert fcc_icfs.MAX_REQUESTS == 6 and fcc_icfs.MAX_REQUESTS * 2 < 25      # the FCC states 25 (X-RateLimit-Limit)
    assert fcc_icfs.PAUSE_S >= 10 and fcc_icfs.RESERVE >= 5


def test_a_run_never_sends_more_than_its_budget_and_pauses_between_requests(env):
    site, clock = Icfs(numbered(2000)), Clock()
    out = ingest(env, site, clock)
    assert site.pages == [1, 2, 3, 4, 5, 6] and clock.pauses == [fcc_icfs.PAUSE_S] * 5
    assert out["stage_status"] == "ok" and (out["requests"], out["filings_read"], out["new"], out["filings_held"]) == (6, 600, 600, 600)
    assert out["filings_listed"] == 2000 and "catching up on the history: 600 of 2000" in out["reason"]


@pytest.mark.parametrize("code", [403, 429])
def test_a_refusal_stops_at_once_keeps_the_data_and_waits_most_of_a_day(env, code):
    site, clock = Icfs(numbered(250)), Clock()
    run_until_walked(env, site, clock)
    before = snapshot(env)
    clock.now += 24 * HOUR
    refusing = Icfs(numbered(260), fail_at={1: refusal(code)})
    out = ingest(env, refusing, clock, run="run_refused")
    assert out["stage_status"] == "skipped" and f"HTTP {code}" in out["reason"] and "kept everything" in out["reason"]
    assert len(refusing.requests) == 1 and snapshot(env) == before           # asked once, never again; nothing touched
    clock.now += (fcc_icfs.REFUSED_WAIT_HOURS - 1) * HOUR
    out = ingest(env, refusing, clock, run="run_waiting")
    assert out["stage_status"] == "skipped" and "refused" in out["reason"] and len(refusing.requests) == 1
    clock.now += 2 * HOUR
    assert ingest(env, refusing, clock, run="run_after")["stage_status"] == "ok" and len(refusing.requests) > 1
    statuses = env[1].execute("select http_status, flag_skipped_fresh from audit.ingestion_call where source = 'fcc_icfs' "
                              "order by started_at").fetchall()
    assert statuses[-3:] == [(code, 0), (None, 1), (200, 0)]


def test_a_retry_after_longer_than_the_usual_wait_is_obeyed(env):
    site, clock = Icfs(numbered(50), fail_at={1: refusal(429, {"Retry-After": "100000"})}), Clock()    # 27.8 hours
    assert ingest(env, site, clock)["stage_status"] == "skipped"
    clock.now += 25 * HOUR
    assert "refused" in ingest(env, site, clock, run="run_2")["reason"] and len(site.requests) == 1
    clock.now += 3 * HOUR
    assert ingest(env, site, clock, run="run_3")["stage_status"] == "ok"


def test_a_refusal_part_way_keeps_the_pages_already_read(env):
    site, clock = Icfs(numbered(1000), fail_at={3: refusal(429)}), Clock()
    out = ingest(env, site, clock)
    assert out["stage_status"] == "skipped" and (out["requests"], out["filings_held"]) == (3, 200)
    assert fcc_icfs.read_progress(env[0])["walk_offset"] == 200


def test_the_fccs_own_allowance_is_read_and_obeyed(env):
    """X-RateLimit-Remaining below the reserve stops the run after that answer, and the next request waits for the reset."""
    site, clock = Icfs(numbered(1000), remaining={1: 20, 2: 4}, reset="900"), Clock()
    out = ingest(env, site, clock)
    assert site.pages == [1, 2] and out["stage_status"] == "ok" and out["filings_held"] == 200
    assert "the FCC said 4 requests were left" in out["reason"]
    clock.now += 600
    waiting = ingest(env, site, clock, run="run_2")
    assert waiting["stage_status"] == "skipped" and "allowance" in waiting["reason"] and len(site.requests) == 2
    clock.now += 400
    assert ingest(env, site, clock, run="run_3")["stage_status"] == "ok" and site.pages[2:5] == [1, 3, 4]


def test_headers_are_read_whatever_their_unit_and_never_ask_for_more_than_a_week():
    now = START
    assert fcc_icfs._seconds("900", now) == 900 and fcc_icfs._seconds(None, now) is None and fcc_icfs._seconds("soon", now) is None
    assert fcc_icfs._seconds(str(int(now) + 300), now) == pytest.approx(300, abs=1)          # a clock time, not a count
    assert fcc_icfs._seconds("Thu, 31 Dec 2026 11:00:00 GMT", now) == pytest.approx(3600)   # Retry-After may be a date
    assert fcc_icfs._seconds("99999999", now) == fcc_icfs.MAX_WAIT_HOURS * 3600 and fcc_icfs._seconds("-5", now) == 0
    assert fcc_icfs._header({"x-ratelimit-remaining": "7"}, "X-RateLimit-Remaining") == "7"


def test_a_redirect_is_never_followed_to_another_address():
    request = fcc_icfs.urllib.request.Request(fcc_icfs.URL, data=b"{}", method="POST")
    assert fcc_icfs._NoRedirect().redirect_request(request, None, 302, "Found", {}, "https://elsewhere.example/filing") is None


@pytest.mark.parametrize("answer", [urllib.error.HTTPError(fcc_icfs.URL, 500, "error", {}, io.BytesIO(b"")), TimeoutError(),
                                    urllib.error.URLError("no route")])
def test_any_other_failure_is_not_retried_in_the_run_and_the_next_run_asks_again(env, answer):
    site, clock = Icfs(numbered(150), fail_at={2: answer}), Clock()
    out = ingest(env, site, clock)
    assert out["stage_status"] == "skipped" and len(site.requests) == 2 and out["filings_held"] == 100
    clock.now += 6 * HOUR
    assert ingest(env, site, clock, run="run_2")["stage_status"] == "ok" and held(env).keys() == {r["file_number"] for r in site.filings}


# --- fail closed: a changed shape never publishes holes ------------------------------------------------------------------

def _without(field):
    def change(doc):
        for r in doc["result"]["records"]:
            del r[field]
    return change


def _renamed(old, new):
    def change(doc):
        for r in doc["result"]["records"]:
            r[new] = r.pop(old)
    return change


def _set(path, value):
    def change(doc):
        target = doc
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
    return change


DRIFTS = {
    "not JSON": b"<html><body>Service unavailable</body></html>",
    "cut short": b'{"result": {"metadata": {"current_page": 1.0',
    "no result": {"error": "changed"},
    "a field is missing": _without("state"),
    "a field is renamed": _renamed("date_filed", "filed_date"),
    "the status field is renamed": _renamed("state", "status"),
    "the attachments are missing": _without("attachments"),
    "another page came back": _set(("result", "metadata", "current_page"), 2.0),
    "the page size changed": _set(("result", "metadata", "total_pages"), 99.0),
    "the count is not a number": _set(("result", "metadata", "total_records"), "many"),
    "another subsystem": _set(("result", "records", 0, "subsystem"), "SES"),
    "no file number": _set(("result", "records", 0, "file_number"), None),
    "a list became a word": _set(("result", "records", 0, "312_nature_of_service_list"), "Fixed-Satellite Service"),
    "a plain field became a list": _set(("result", "records", 0, "applicant_name"), ["A", "B"]),
    "schedule s lost its orbit type": _set(("result", "records", 0, "s1"), [{"s1_satellite_network_name": "X"}]),
    "a filing twice": lambda doc: doc["result"]["records"].__setitem__(1, doc["result"]["records"][0]),
    "a filing short": lambda doc: doc["result"]["records"].pop(),
}


def test_the_reason_names_the_page_it_stopped_on(env):
    """A walk that stops at the same old page every run must say which (2 Jan 2027: nine pages read, then nothing new)."""
    site, clock = Icfs(numbered(2000), fail_at={8: {"result": {}}, 10: {"result": {}}}), Clock()      # the 8th and 10th requests: page 7
    ingest(env, site, clock, run="run_1")
    for run in ("run_2", "run_3"):
        out = ingest(env, site, clock, run=run)
        assert out["stage_status"] == "skipped" and site.pages[-1] == 7
        assert out["reason"].startswith("stopped on page 7: the shape changed"), out


@pytest.mark.parametrize("drift", sorted(DRIFTS))
def test_a_changed_shape_stores_nothing_and_keeps_the_last_good_data(env, drift):
    good, clock = Icfs(numbered(150)), Clock()
    run_until_walked(env, good, clock)
    before = snapshot(env)
    clock.now += 24 * HOUR
    change = DRIFTS[drift]
    bad_body = change
    if callable(change):
        bad_body = good.body(copy.deepcopy(numbered(160)[:SIZE]), 1, SIZE)
        bad_body["result"]["metadata"].update(total_records=160, total_pages=2.0)
        change(bad_body)
    site = Icfs(numbered(160), fail_at={1: bad_body})
    out = ingest(env, site, clock, run="run_drift")
    assert out["stage_status"] == "skipped" and "kept everything read so far" in out["reason"], out
    assert len(site.requests) == 1 and snapshot(env) == before
    assert env[1].execute("select count(*) from audit.source_refusal").fetchone()[0] == 0     # a bad answer is not a refusal
    clock.now += 6 * HOUR                                                                      # so the next run asks again
    assert ingest(env, Icfs(numbered(160)), clock, run="run_next")["filings_held"] == 160


def test_a_bad_page_in_the_middle_keeps_the_good_pages_and_none_of_its_own(env):
    bad = Icfs(numbered(300)).body(numbered(300)[SIZE:2 * SIZE], 2, SIZE)
    del bad["result"]["records"][40]["grant_date"]
    site, clock = Icfs(numbered(300), fail_at={2: bad}), Clock()
    out = ingest(env, site, clock)
    assert out["stage_status"] == "skipped" and out["filings_held"] == 100 and "has no grant_date" in out["reason"]
    assert held(env).keys() == {r["file_number"] for r in site.filings[:SIZE]}
    assert fcc_icfs.read_progress(env[0])["walk_offset"] == 100       # the next run starts at the page that failed
    clock.now += 6 * HOUR
    ingest(env, Icfs(numbered(300)), clock, run="run_2")
    assert len(held(env)) == 300


def test_a_field_the_fcc_adds_is_ignored_and_reported(env):
    filings = numbered(20)
    for r in filings:
        r["schedule_o"] = []
    out = ingest(env, Icfs(filings), Clock())
    assert out["stage_status"] == "ok" and out["filings_held"] == 20 and "added fields SatTrack does not read: schedule_o" in out["reason"]


# --- paging: the newest page every run, then the walk --------------------------------------------------------------------

def test_the_whole_history_arrives_over_runs_and_none_is_missed(env):
    site, clock = Icfs(numbered(1450)), Clock()
    assert run_until_walked(env, site, clock) == 3
    # run 1 reads on while every page is new; later runs read the newest page, then walk on from where they stopped
    assert site.pages == [1, 2, 3, 4, 5, 6] + [1, 7, 8, 9, 10, 11] + [1, 12, 13, 14, 15]
    assert held(env).keys() == {r["file_number"] for r in site.filings}
    assert fcc_icfs.read_progress(env[0]) | {"walked_at": None, "not_before": None, "read_at": None} == {
        "total_records": 1450, "total_pages": 15, "page_size": 100, "walk_offset": 0, "passes_completed": 1,
        "walked_at": None, "not_before": None, "read_at": None}


def test_the_documented_catch_up_time_holds_for_the_real_size(env):
    """7,253 satellite filings on 73 pages (31 Dec 2026): 15 runs, under four days at four runs a day. The READMEs, the
    decision record and the data hygiene table quote this figure."""
    site, clock = Icfs(numbered(7253)), Clock()
    assert run_until_walked(env, site, clock) == 15
    assert len(site.requests) == 6 + 13 * 6 + 3 and len(held(env)) == 7253


def test_filings_that_arrive_during_the_catch_up_shift_the_list_and_none_is_skipped(env):
    filings, clock = numbered(1000), Clock()
    ingest(env, Icfs(filings), clock)                                     # pages 1 to 6
    for n in range(2, 12):
        clock.now += 6 * HOUR
        filings = numbered(70, first=len(filings) + 1) + filings          # 70 new filings at the top before every run
        site = Icfs(filings)
        ingest(env, site, clock, run=f"run_{n}")
        assert len(site.requests) <= fcc_icfs.MAX_REQUESTS
        if fcc_icfs.read_progress(env[0])["passes_completed"]:
            break
    assert fcc_icfs.read_progress(env[0])["passes_completed"] == 1
    assert held(env).keys() == {r["file_number"] for r in filings}


def test_the_place_in_the_walk_moves_only_by_what_the_newest_page_showed():
    before = {"total_records": 1000, "walk_offset": 600}
    assert fcc_icfs.walk_start(None, 1000, 100) == 0
    assert fcc_icfs.walk_start(before, 1000, 0) == 600
    assert fcc_icfs.walk_start(before, 1030, 30) == 630        # 30 new at the top: everything moved down by 30
    assert fcc_icfs.walk_start(before, 1030, 0) == 600         # 30 added somewhere else: never jump past unread filings
    assert fcc_icfs.walk_start(before, 990, 0) == 590          # the list shrank: step back and read again
    assert fcc_icfs.walk_start({"total_records": 1000, "walk_offset": 5}, 3, 0) == 0


def test_once_caught_up_the_newest_page_is_read_every_run_and_the_rest_once_a_day(env):
    filings, clock = numbered(450), Clock()
    run_until_walked(env, Icfs(filings), clock)
    clock.now += 6 * HOUR
    site = Icfs(filings)
    out = ingest(env, site, clock, run="run_quiet")
    assert site.pages == [1] and (out["new"], out["changed"]) == (0, 0) and "reason" not in out
    clock.now += fcc_icfs.WALK_EVERY_HOURS * HOUR
    site = Icfs(filings)
    ingest(env, site, clock, run="run_daily")
    assert site.pages == [1, 2, 3, 4, 5] and fcc_icfs.read_progress(env[0])["passes_completed"] == 2


def test_a_change_to_a_recent_filing_is_seen_by_the_next_run(env):
    filings, clock = numbered(450), Clock()
    run_until_walked(env, Icfs(filings), clock)
    newest = filings[0]["file_number"]
    assert held(env)[newest] == "Closed"
    filings[0].update(state="Current", last_action="DSG", last_action_date="2026-12-31")
    clock.now += 6 * HOUR
    out = ingest(env, Icfs(filings), clock, run="run_change")
    assert (out["requests"], out["changed"]) == (1, 1) and held(env)[newest] == "Current"
    read_at, run_id = env[0].execute("select _loaded_at, _run_id from raw_fcc.icfs_filing where file_number = ?", [newest]).fetchone()
    assert run_id == "run_change" and read_at == datetime.fromtimestamp(clock.now - 0, timezone.utc).isoformat()


def test_a_change_to_an_old_filing_is_seen_by_the_rolling_walk_within_its_documented_limit(env):
    """An old filing is read again only when the daily walk reaches its page: with 73 pages at 5 a day, about 15 days. This
    is the stated limit, not a bug: the notices' lists of decisions cover the gap for outcomes."""
    filings, clock = numbered(450), Clock()
    run_until_walked(env, Icfs(filings), clock)
    oldest = filings[-1]["file_number"]
    filings[-1].update(state="Current")
    clock.now += 6 * HOUR
    ingest(env, Icfs(filings), clock, run="run_soon")
    assert held(env)[oldest] == "Closed"                       # not yet: only the newest page was read
    clock.now += 24 * HOUR
    out = ingest(env, Icfs(filings), clock, run="run_walk")
    assert held(env)[oldest] == "Current" and out["changed"] == 1


def test_the_raw_history_keeps_only_what_was_new_or_changed(env, tmp_path):
    filings, clock = numbered(120), Clock()
    run_until_walked(env, Icfs(filings), clock)
    history = tmp_path / "raw_history" / "raw_fcc" / "icfs_filing"
    assert [p.name for p in history.glob("*.parquet")] == ["run_1.parquet"]
    assert env[0].execute(f"select count(*) from '{(history / 'run_1.parquet').as_posix()}'").fetchone()[0] == 120
    filings[3].update(state="Current")
    clock.now += 6 * HOUR
    ingest(env, Icfs(filings), clock, run="run_change")
    assert env[0].execute(f"select file_number, state from '{(history / 'run_change.parquet').as_posix()}'").fetchall() == [
        (filings[3]["file_number"], "Current")]
    clock.now += 6 * HOUR
    ingest(env, Icfs(filings), clock, run="run_same")
    assert not (history / "run_same.parquet").exists()


def test_a_filing_is_landed_under_the_fccs_own_field_names(env):
    ingest(env, Icfs(REAL), Clock())
    con = env[0]
    cols = [r[0] for r in con.execute("select column_name from information_schema.columns where table_schema = 'raw_fcc' "
                                      "and table_name = 'icfs_filing' order by ordinal_position").fetchall()]
    assert cols == fcc_icfs.FILING_COLUMNS + raw_writer.METADATA_COLUMNS
    row = dict(zip(cols, con.execute("select * from raw_fcc.icfs_filing where file_number = 'SAT-LOA-20261228-00510'").fetchone()))
    assert (row["applicant_name"], row["applicant_frn"], row["state"], row["last_action"]) == (
        "Space Exploration Holdings, LLC", "0025985060", "Pending Review", None)
    assert (row["312_s_band"], row["312_c_band"], row["date_filed"]) == ("true", "false", "2026-12-29 03:35:21")
    assert row["312_nature_of_service_list"].split("|")[:2] == ["Mobile-Satellite Service", "Space Operation Service"]
    assert row["s1__s1_orbit_type"] == "Non-Geostationary (NGSO)" and row["_source_url"] == fcc_icfs.URL
    s1 = json.loads(row["s1"])
    assert s1[0]["s1_satellite_network_name"] == "Lunarlink" and "s2" in s1[0] and not set(s1[0]) & set(fcc_icfs.S1_NOT_KEPT)
    assert json.loads(row["attachments"])[0]["file_name"]["fileName"] == "Lunarlink Narrative.pdf"
    old = dict(zip(cols, con.execute("select * from raw_fcc.icfs_filing where file_number = 'SAT-A/O-19700730-00003'").fetchone()))
    assert (old["312_nature_of_service_list"], old["s1__s1_orbit_type"], old["applicant_frn"]) == (None, None, None)


def test_it_is_wired_in_before_the_notices_and_holds_no_unit():
    text = (PIPELINE / "run_pipeline.py").read_text(encoding="utf-8")
    assert '("fcc_icfs", fcc_icfs.ingest_icfs, []),' in text
    assert text.index('("fcc_icfs", fcc_icfs.ingest_icfs, [])') < text.index('("fcc", fcc_notices.ingest_fcc, [])')


def test_no_personal_detail_and_no_other_host_in_the_loader():
    code = (PIPELINE / "ingestion" / "sattrack_ingest" / "fcc_icfs.py").read_text(encoding="utf-8")
    assert "@" not in code
    assert set(re.findall(r"https?://([A-Za-z0-9.-]+[A-Za-z0-9])", code)) == {"api.fcc.gov", "www.sattrackapp.com"}


# --- the dbt models and the export query over the ten real filings ---------------------------------------------------------

def render(sql: str) -> str:
    sql = re.sub(r"\{\{\s*config\([^)]*\)\s*\}\}", "", sql)
    sql = re.sub(r"\{\{\s*source\('fcc',\s*'(\w+)'\)\s*\}\}", r"raw_fcc.\1", sql)
    sql = re.sub(r"\{\{\s*ref\('(\w+)'\)\s*\}\}", r"\1", sql)
    return sql.replace("{{ helper__audit_fields() }}", "cast(current_timestamp as timestamp) as inserted_date_time, 'test' as inserted_by")


MODELS = ["staging/fcc/stg__fcc__notice", "staging/fcc/stg__fcc__read_progress", "staging/fcc/stg__fcc__icfs_filing",
          "staging/fcc/stg__fcc__icfs_read_progress", "intermediate/licensing/int__fcc__notice_entry",
          "intermediate/licensing/int__fcc__icfs_filing", "intermediate/licensing/int__fcc__application_request",
          "intermediate/licensing/int__fcc__fleet_or_single_satellite",
          "marts/licensing/fct__fcc_notice_entry", "marts/licensing/fct__fcc_application"]
SUNRISE = "SAT-LOA-20260310-00118"      # Blue Origin's Project Sunrise, accepted for filing by DOC-420864


class Notices:
    """A stand-in for the FCC's document site holding one notice, DOC-420864 (fixtures/fcc), as number DOC-100."""

    def __call__(self, request, timeout):
        found = request.full_url.endswith("/DOC-100A1.txt")
        body = io.BytesIO((FIXTURES / "fcc" / "DOC-420864.txt").read_bytes() if found else
                          b"<html><head><title>404 - The page not found</title></head></html>")
        body.status = 200
        return body


def build(env, monkeypatch, filings, notices=True):
    """The models over filings landed by the loader itself, and over one real notice when `notices`."""
    con, ops = env
    clock = Clock()
    if filings is not None:
        ingest(env, Icfs(filings), clock)
    else:
        raw_writer.ensure_table(con, fcc_icfs.SCHEMA, fcc_icfs.FILING, fcc_icfs.FILING_COLUMNS)
        raw_writer.ensure_table(con, fcc_icfs.SCHEMA, fcc_icfs.PROGRESS, fcc_icfs.PROGRESS_COLUMNS)
    s = fcc_notices.Series
    monkeypatch.setattr(fcc_notices, "SERIES", (s("FCC", True, 1, 2), s("DA", True, 1, 2), s("DOC", False, 100, 2)))
    ctx = RunContext(run_id="run_1", loaded_at=datetime.fromtimestamp(START, timezone.utc).isoformat())
    if notices:
        fcc_notices.ingest_fcc(con, ops, ctx, opener=Notices(), clock=clock, sleep=clock.sleep)
        con.execute("update raw_fcc.notice set notice_id = 'DOC-420864', _source_url = replace(_source_url, 'DOC-100', 'DOC-420864') "
                    "where notice_id = 'DOC-100'")
    else:
        raw_writer.ensure_table(con, fcc_notices.SCHEMA, fcc_notices.NOTICE, fcc_notices.NOTICE_COLUMNS)
        raw_writer.ensure_table(con, fcc_notices.SCHEMA, fcc_notices.PROGRESS, fcc_notices.PROGRESS_COLUMNS)
    for path in MODELS:
        con.execute(f"create or replace table {path.split('/')[-1]} as " + render((TRANSFORM / "models" / f"{path}.sql").read_text(encoding="utf-8")))
    return con


def with_sunrise() -> list[dict]:
    """The ten real filings, and an eleventh that stands in for Project Sunrise's own ICFS record (not among the pages
    saved): Lunarlink's record under Project Sunrise's file number, so the join to its real notice can be tested."""
    stand_in = copy.deepcopy(REAL[0])
    stand_in.update(file_number=SUNRISE, date_filed="2026-03-19 21:04:50")
    return sorted(REAL + [stand_in], key=lambda r: r["date_filed"], reverse=True)


@pytest.fixture
def built(env, monkeypatch):
    return build(env, monkeypatch, with_sunrise())


def application(con, number, *cols):
    return con.execute(f"select {', '.join(cols)} from fct__fcc_application where fcc_file_number = ?", [number]).fetchone()


def test_the_fccs_fields_keep_their_names_and_values(built):
    assert application(built, "SAT-LOA-20261228-00510", "icfs_filing_type", "icfs_applicant_name", "icfs_applicant_frn", "icfs_call_sign",
                       "icfs_sat_satellite_name", "icfs_state", "icfs_last_action", "icfs_date_filed", "icfs_312_class_of_station") == (
        "Launch and Operating Authority", "Space Exploration Holdings, LLC", "0025985060", "S03253", "Lunarlink", "Pending Review",
        None, datetime(2026, 12, 29, 3, 35, 21), "Non-Geostationary Space Station")
    assert application(built, "SAT-STA-20261218-00503", "icfs_state", "icfs_last_action", "icfs_last_action_date") == (
        "Closed", "GRA", datetime(2026, 12, 30).date())
    # the licence's dates are shown as given, even where they are older than the filing (see the column definitions)
    assert [str(d) for d in application(built, "SAT-MOD-20260227-00101", "icfs_grant_date", "icfs_term_begin", "icfs_term_end",
                                        "icfs_accepted_pn_date", "icfs_action_pn_date", "icfs_last_action_date")] == [
        "2024-06-26", "2024-04-30", "2026-02-28", "2026-03-27", "2026-05-01", "2026-04-29"]


@pytest.mark.parametrize("number, code, kind, new_system", [
    ("SAT-LOA-20261228-00510", "LOA", "new_licence", 1), ("SAT-LOI-20080618-00130", "LOI", "us_market_access", 1),
    ("SAT-AMD-20261202-00473", "AMD", "amendment", 0), ("SAT-APL-20261208-00486", "APL", "amendment", 0),
    ("SAT-MOD-20261215-00495", "MOD", "modification", 0), ("SAT-STA-20261218-00503", "STA", "temporary_authority", 0),
    ("SAT-ASG-20261116-00449", "ASG", "transfer", 0), ("SAT-A/O-19700730-00003", "A/O", "other", 0)])
def test_the_kind_of_request_comes_from_the_file_number_by_fixed_rule(built, number, code, kind, new_system):
    assert application(built, number, "fcc_filing_kind_code", "fcc_request_kind", "flag_new_system_request") == (code, kind, new_system)


def test_orbit_type_services_and_bands_are_read_and_never_guessed(built):
    assert application(built, "SAT-LOA-20261228-00510", "fcc_orbit_type", "fcc_frequency_bands") == ("NGSO", ["S", "Ku", "Ka"])
    assert application(built, "SAT-MOD-20261215-00495", "fcc_orbit_type") == ("GSO",)                  # from its Schedule S
    # no Schedule S entry: from the Form 312 class of station
    assert application(built, "SAT-MOD-20260227-00101", "fcc_orbit_type", "fcc_frequency_bands", "icfs_312_nature_of_service_list") == (
        "GSO", ["C", "Ku"], ["Fixed-Satellite Service"])
    # neither given: no orbit type, and empty lists, not nulls
    assert application(built, "SAT-A/O-19700730-00003", "fcc_orbit_type", "fcc_frequency_bands", "icfs_312_nature_of_service_list") == (None, [], [])
    assert application(built, "SAT-STA-20261218-00503", "fcc_orbit_type") == (None,)


def test_a_count_comes_only_from_a_notices_sentence_and_says_so(built):
    """ICFS holds no satellite count. Project Sunrise's 51,600 is the notice's; every filing without a notice has none."""
    count, source, sentence, in_icfs, notices = application(built, SUNRISE, "fcc_satellite_count", "fcc_satellite_count_source",
                                                            "fcc_request_sentence", "flag_icfs_record", "fcc_notice_count")
    assert (count, source, in_icfs, notices) == (51600, "fcc_notice_sentence", 1, 1) and "51,600" in sentence
    rest = built.execute("select count(*), count(fcc_satellite_count), count(fcc_satellite_count_source), sum(fcc_notice_count) "
                         "from fct__fcc_application where fcc_file_number in (select file_number from raw_fcc.icfs_filing) "
                         "and fcc_file_number <> ?", [SUNRISE]).fetchone()
    assert rest == (10, 0, 0, 0)


def test_the_two_sources_join_by_file_number_and_neither_overwrites_the_other(built):
    # the notice's own fields stay the notice's (Blue Origin), the filing system's stay its own (the stand-in record)
    assert application(built, SUNRISE, "fcc_applicant_name", "icfs_applicant_name", "fcc_filing_type", "icfs_filing_type",
                       "fcc_accepted_date") == ("Blue Origin, LLC", "Space Exploration Holdings, LLC", "Launch and Operating Authority",
                                                "Launch and Operating Authority", datetime(2026, 4, 17).date())
    # a filing only a notice names is kept, with the filing system's fields empty
    only_notice = built.execute("select count(*), count(icfs_state), count(fcc_request_kind), max(flag_icfs_record) "
                                "from fct__fcc_application where fcc_file_number not in (select file_number from raw_fcc.icfs_filing)").fetchone()
    assert only_notice[0] > 0 and only_notice[1:] == (0, 0, 0)
    total, distinct = built.execute("select count(*), count(distinct fcc_file_number) from fct__fcc_application").fetchone()
    assert total == distinct == 11 + only_notice[0]


def test_every_record_says_when_it_was_read_and_whether_the_history_is_in(built):
    assert built.execute("select distinct flag_icfs_caught_up, icfs_fetched_at from fct__fcc_application").fetchall() == [
        (1, datetime(2026, 12, 31, 10, 0))]
    assert application(built, "SAT-LOA-20261228-00510", "icfs_read_at") == (datetime(2026, 12, 31, 10, 0),)


def test_while_the_history_is_still_arriving_the_flag_says_so(env, monkeypatch):
    con = build(env, monkeypatch, numbered(700))
    assert con.execute("select distinct flag_icfs_caught_up from fct__fcc_application").fetchall() == [(0,)]


def test_with_nothing_from_the_filing_system_the_notices_still_build(env, monkeypatch):
    """Before the first answer, or after a refusal on day one: the dataset is what it was before D-146."""
    con = build(env, monkeypatch, None)
    rows = con.execute("select count(*), max(flag_icfs_record), max(flag_icfs_caught_up), count(icfs_fetched_at) from fct__fcc_application").fetchone()
    assert rows[0] > 0 and rows[1:] == (0, 0, 0)


def test_with_nothing_at_all_the_tables_build_empty(env, monkeypatch):
    con = build(env, monkeypatch, None, notices=False)
    assert con.execute("select count(*) from fct__fcc_application").fetchone() == (0,)


def export(con) -> list[dict]:
    cur = con.execute(render((TRANSFORM / "analyses" / "app_export" / "app__fcc_filings.sql").read_text(encoding="utf-8")))
    names = [d[0] for d in cur.description]
    return [dict(zip(names, row)) for row in cur.fetchall()]


@pytest.mark.parametrize("filings, notices", [("sunrise", True), ("sunrise", False), (None, True)])
def test_the_export_query_meets_the_contract(env, monkeypatch, filings, notices):
    records = export(build(env, monkeypatch, with_sunrise() if filings else None, notices=notices))
    envelope = {"dataset": "fcc_filings", "schema": 1, "count": len(records), "generated_at": "2026-12-31T10:00:00+00:00",
                "run_id": "run_1", "key": "fcc_file_number", "caution": None, "records": records,
                "attribution": ["Satellite filings: US Federal Communications Commission (FCC)",
                                "Source: FCC, International Communications Filing System (ICFS)"]}
    errors = list(Draft202012Validator(json.loads(CONTRACT.read_text(encoding="utf-8"))).iter_errors(envelope))
    assert not errors, errors[:3]
    keys = [r["fcc_file_number"] for r in records]
    assert records and keys == sorted(set(keys))
    by = {r["fcc_file_number"]: r for r in records}
    if filings:
        lunarlink = by["SAT-LOA-20261228-00510"]
        assert lunarlink["notices"] == [] and lunarlink["icfs_date_filed"] == "2026-12-29T03:35:21"
        assert lunarlink["icfs_312_nature_of_service_list"][0] == "Mobile-Satellite Service" and lunarlink["fcc_frequency_bands"] == ["S", "Ku", "Ka"]
        assert by["SAT-MOD-20260227-00101"]["icfs_grant_date"] == "2024-06-26"
    if filings and notices:
        assert by[SUNRISE]["fcc_satellite_count"] == 51600 and len(by[SUNRISE]["notices"]) == 1
    for r in records:      # a count always has its sentence and its source, and only a request for a new system has one
        assert (r["fcc_satellite_count"] is None) == (r["fcc_satellite_count_source"] is None)
        if r["fcc_satellite_count"] is not None:
            assert f"{r['fcc_satellite_count']:,}" in r["fcc_request_sentence"] and r["flag_new_system_request"] == 1


def test_the_contract_adds_fields_and_takes_none_away():
    """The fields fcc_filings had before D-146 are all still there, required, under the same names: 25 came with it and five with D-151."""
    record = json.loads(CONTRACT.read_text(encoding="utf-8"))["$defs"]["record"]
    before = ["fcc_file_number", "fcc_filing_kind_code", "fcc_filing_type", "flag_new_system_request", "fcc_applicant_name",
              "fcc_call_sign", "fcc_filed_date", "fcc_accepted_date", "fcc_request_notice_id", "fcc_request_notice_url",
              "fcc_request_sentence", "fcc_satellite_count", "flag_satellite_count_is_maximum", "fcc_latest_decided_date",
              "fcc_latest_outcome", "fcc_latest_outcome_group", "fcc_latest_outcome_notice_id", "notices", "flag_fcc_caught_up",
              "fetched_at"]
    assert record["required"][:len(before)] == before and list(record["properties"])[:len(before)] == before
    added = record["required"][len(before):]
    assert len(added) == 30 and all(a.startswith(("icfs_", "fcc_", "flag_icfs_")) for a in added)
    assert set(record["required"]) == set(record["properties"])


# --- a fleet or a single satellite (D-151) ----------------------------------------------------------------------------

CASES = [
    # a count the notice states for a new system wins
    (dict(count=51600), "fleet", "satellite_count"),
    (dict(count=1), "single_satellite", "satellite_count"),
    # the filing system's own orbit type; one licence, or a transfer of one
    (dict(orbit="GSO", kind="modification"), "single_satellite", "geostationary_orbit"),
    (dict(orbit="GSO", kind="transfer", call_sign="S2847"), "single_satellite", "geostationary_orbit"),
    (dict(orbit="GSO", kind="transfer", call_sign="S2847, S2931"), None, None),
    (dict(orbit="GSO and NGSO", kind="modification"), None, None),
    # NGSO alone never decides: one application may be for one satellite or for a constellation (47 CFR 25.114)
    (dict(orbit="NGSO", kind="new_licence", new=1), None, None),
    # counts in words, in figures, and as "a 248-satellite system"
    (dict(orbit="NGSO", description="It consists of 2 small satellites of approx 80kg each."), "fleet", "count_in_words"),
    (dict(description="STA for the launch of two Acadia satellites."), "fleet", "count_in_words"),
    (dict(sentence="Seeks modification for its 248-satellite system."), "fleet", "count_in_words"),
    (dict(sentence="Granted up to one million satellites."), "fleet", "count_in_words"),
    # a satellite's own number, a length of time and a frequency are not counts
    (dict(description="Requests an STA to relocate the EchoStar 2 satellite."), None, None),
    (dict(description="Requests 60 days of authority for satellites in the 8,025 MHz band."), None, None),
    # words that name a constellation or a non-geostationary system
    (dict(description="Lunar and cislunar communications constellation"), "fleet", "named_as_constellation"),
    (dict(sentence="Seeks a license to deploy and operate an NGSO FSS satellite system in LEO."), "fleet", "named_as_constellation"),
    (dict(orbit="NGSO", name="Hubble-8 and Hubble-9"), "fleet", "named_as_constellation"),
    (dict(orbit="NGSO", name="Theia Satellite System"), "fleet", "named_as_constellation"),
    (dict(description="Approves its geostationary satellite system."), "single_satellite", "geostationary_words"),
    # a place in geostationary orbit, written the ways the filings write it
    (dict(sentence="Requests to relocate EchoStar 11 to the 109.8° W.L. orbital location."), "single_satellite", "geostationary_words"),
    (dict(description="Request to continue operating Galaxy 34 at 129.0 W.L."), "single_satellite", "geostationary_words"),
    (dict(orbit="NGSO", description="Will relay to a craft at 129.0 W.L."), None, None),
    # one craft named by a request for something new; not when it also names more, nor for a change
    (dict(new=1, sentence="Seeks authority to deploy and operate one NGSO satellite, Chimera-1."), "single_satellite", "one_craft_named"),
    (dict(new=1, orbit="NGSO", description="ICEYE seeks authority for its X83 (Tranche 4) synthetic aperture radar satellite."), "single_satellite", "one_craft_named"),
    (dict(new=1, orbit="NGSO", description="Seeks authority for its X83 and X84 satellites."), None, None),
    (dict(new=0, orbit="NGSO", description="Seeks 60-day authority for its X83 satellite."), None, None),
    (dict(new=1, sentence="Seeks authority to operate a satellite, the first of its satellites."), None, None),
    (dict(new=0, sentence="Seeks to operate a satellite at a lower power."), None, None),
    (dict(), None, None),
]


def sort_filings(filings):
    """The model over filings made here: {file number: (answer, which rule decided)}."""
    con = duckdb.connect()
    con.execute("create table int__fcc__application_request (fcc_file_number varchar, flag_new_system_request integer, fcc_request_kind varchar, "
                "fcc_satellite_count integer, fcc_request_sentence varchar, icfs_application_description varchar, icfs_sat_satellite_name varchar, "
                "fcc_orbit_type varchar, icfs_call_sign varchar, fcc_call_sign varchar, "
                "fcc_notice_sentences varchar)")
    model = (TRANSFORM / "models/intermediate/licensing/int__fcc__fleet_or_single_satellite.sql").read_text(encoding="utf-8")
    made = {c[0] for c in con.execute("describe int__fcc__application_request").fetchall()}
    for column in re.findall(r"^        , a\.(\w+)$", model, re.M):       # carried through unchanged
        if column not in made:
            con.execute(f"alter table int__fcc__application_request add column {column} varchar")
    for i, f in enumerate(filings):
        con.execute("insert into int__fcc__application_request (fcc_file_number, flag_new_system_request, fcc_request_kind, fcc_satellite_count, "
                    "fcc_request_sentence, icfs_application_description, icfs_sat_satellite_name, fcc_orbit_type, icfs_call_sign, fcc_notice_sentences) "
                    "values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [str(i), f.get("new", 0), f.get("kind"), f.get("count"), f.get("sentence"), f.get("description"), f.get("name"),
                     f.get("orbit"), f.get("call_sign"), f.get("sentence")])
    sql = render(model)
    return {int(k): (a, b) for k, a, b in con.execute(
        f"select fcc_file_number, fcc_fleet_or_single_satellite, fcc_fleet_or_single_satellite_basis from ({sql})").fetchall()}


def test_a_filing_is_for_a_fleet_or_a_single_satellite_only_when_something_says_so():
    got = sort_filings([c[0] for c in CASES])
    wrong = {str(c[0]): (got[i], c[1:]) for i, c in enumerate(CASES) if got[i] != c[1:]}
    assert not wrong, wrong


def test_an_undecided_filing_takes_the_answer_its_call_sign_agrees_on():
    fleet, single = dict(count=10), dict(count=1)
    got = sort_filings([dict(fleet, call_sign="S1"), dict(call_sign="S1"), dict(fleet, call_sign="S2"), dict(single, call_sign="S2"),
                        dict(call_sign="S2"), dict(call_sign="S3")])
    assert got[1] == ("fleet", "same_call_sign")
    assert got[4] == (None, None) and got[5] == (None, None)      # the others disagree; there are no others


def test_a_request_for_one_satellite_stays_so_when_a_later_filing_adds_more():
    """ICEYE's, filed on 26 Jun 2026: its own words decide before its call sign does, and the filings that say nothing are then unknown."""
    got = sort_filings([dict(new=1, orbit="NGSO", call_sign="S00894", description="ICEYE seeks authority for its X83 (Tranche 4) synthetic aperture radar satellite."),
                        dict(orbit="NGSO", call_sign="S00894", name="ICEYE System (X89, X104)", description="Adds the X89 and X104 satellites."),
                        dict(call_sign="S00894", description="See narrative.")])
    assert got[0] == ("single_satellite", "one_craft_named") and got[1][0] == "fleet" and got[2] == (None, None)


def test_the_dataset_carries_the_answer_and_no_contact_details(env, monkeypatch):
    filings = with_sunrise()
    filings[0] = {**filings[0], "application_description": "Call Jo on (202) 555-0142 or 202-555-0143, jo.b@example.com. 8,025-8,400 MHz, S2912."}
    by = {r["fcc_file_number"]: r for r in export(build(env, monkeypatch, filings))}
    assert by[SUNRISE]["fcc_fleet_or_single_satellite"] == "fleet" and by[SUNRISE]["fcc_fleet_or_single_satellite_basis"] == "satellite_count"
    assert by["SAT-MOD-20261215-00495"]["fcc_fleet_or_single_satellite"] == "single_satellite"
    assert by[filings[0]["file_number"]]["icfs_application_description"] == (
        "Call Jo on [phone removed] or [phone removed], [email removed]. 8,025-8,400 MHz, S2912.")

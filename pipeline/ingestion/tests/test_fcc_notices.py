"""The FCC satellite notices (D-140): the loader's rules, and the dbt models and export over four real notices.

The fixtures (fixtures/fcc/) are notices as the FCC published them (US government work): two lists of decisions in the two
layouts, one list of requests and one notice accepting a single large request. Expected values were read off them by eye."""
from __future__ import annotations

import io
import json
import re
import sys
import urllib.error
from datetime import date, datetime, timezone
from pathlib import Path

import duckdb
import pytest
from jsonschema import Draft202012Validator

PIPELINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PIPELINE / "ingestion"))
from sattrack_ingest import audit, fcc_icfs, fcc_notices, raw_writer  # noqa: E402
from sattrack_ingest.config import RunContext  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures" / "fcc"
TRANSFORM = PIPELINE / "transform"
CONTRACT = PIPELINE.parent / "app" / "contracts" / "fcc_filings.schema.json"
NOTICES = {p.stem: p.read_bytes() for p in FIXTURES.glob("*.txt")}
MISSING = b"<!DOCTYPE html><html><head><title>404 - The page not found</title></head><body></body></html>"
OTHER = b"The Commission announces a workshop on broadband."
START = datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc).timestamp()


class Site:
    """A stand-in for docs.fcc.gov: `documents` by notice id; anything else gets the 404 page under status 200."""

    def __init__(self, documents: dict, fail_at: dict | None = None):
        self.documents, self.fail_at, self.asked, self.agents = documents, fail_at or {}, [], set()

    def __call__(self, request, timeout):
        nid = re.search(r"attachments/(.+)A1\.txt$", request.full_url)[1]
        self.asked.append(nid)
        self.agents.add(request.get_header("User-agent"))
        assert request.get_header("Accept") is None     # the site answers 406 to "Accept: text/plain" (30 Dec 2026)
        answer = self.fail_at.get(nid, self.documents.get(nid, MISSING))
        if isinstance(answer, Exception):
            raise answer
        body = io.BytesIO(answer)
        body.status = 200
        return body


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


@pytest.fixture
def short(monkeypatch):
    """Three short series, so a whole reading takes a few dozen requests."""
    s = fcc_notices.Series
    monkeypatch.setattr(fcc_notices, "SERIES", (s("FCC", True, 1, 3), s("DA", True, 1, 3), s("DOC", False, 100, 5)))


def ingest(env, site, clock, run="run_1"):
    ctx = RunContext(run_id=run, loaded_at=datetime.fromtimestamp(clock.now, timezone.utc).isoformat())
    return fcc_notices.ingest_fcc(*env, ctx, opener=site, clock=clock, sleep=clock.sleep)


def progress(env):
    return {k: (v["last_number"], v["next_number"], v["caught_up"]) for k, v in fcc_notices.read_progress(env[0]).items()}


def held(env):
    return dict(env[0].execute("select notice_id, notice_text from raw_fcc.notice").fetchall())


# --- the loader -------------------------------------------------------------------------------------------------------

def test_reads_on_past_gaps_keeps_satellite_text_only_and_stops_when_caught_up(env, short):
    site, clock = Site({"DA-26-1": OTHER, "DA-26-4": NOTICES["DA-26-295"], "DOC-102": NOTICES["DOC-420864"]}), Clock()
    out = ingest(env, site, clock)
    assert (out["stage_status"], out["satellite_notices"], out["other_documents"]) == ("ok", 2, 1) and "reason" not in out
    assert held(env) == {"DA-26-1": None, "DA-26-4": NOTICES["DA-26-295"].decode(), "DOC-102": NOTICES["DOC-420864"].decode()}
    assert progress(env) == {("FCC", 2026): (None, 1, True), ("DA", 2026): (4, 5, True), ("DOC", None): (102, 103, True)}
    assert site.asked == [f"FCC-26-{n}" for n in range(1, 4)] + [f"DA-26-{n}" for n in range(1, 8)] + [f"DOC-{n}" for n in range(100, 108)]
    # one at a time with a pause, under a generic name
    assert clock.pauses == [fcc_notices.PAUSE_S] * (len(site.asked) - 1)
    assert site.agents == {fcc_notices.USER_AGENT} and "@" not in fcc_notices.USER_AGENT and "sattrack" not in fcc_notices.USER_AGENT.lower()


def test_the_cap_spreads_the_catch_up_over_runs_without_asking_twice(env, short, monkeypatch):
    monkeypatch.setattr(fcc_notices, "MAX_REQUESTS", 6)
    documents = {f"DOC-{n}": OTHER for n in range(100, 112)}
    site, clock, runs = Site(documents), Clock(), 0
    while True:
        out = ingest(env, site, clock, f"run_{runs}")
        runs += 1
        assert out["numbers_asked"] <= 6
        if "reason" not in out:
            break
        assert out["reason"].startswith("catching up")
        clock.now += 6 * 3600
        assert runs < 10
    doc = [n for n in site.asked if n.startswith("DOC")]
    assert runs == 4 and len(doc) == len(set(doc)) and set(held(env)) == set(documents)


def test_the_time_budget_stops_a_slow_run(env, short, monkeypatch):
    monkeypatch.setattr(fcc_notices, "BUDGET_S", 3 * fcc_notices.PAUSE_S)
    assert ingest(env, Site({}), Clock())["numbers_asked"] <= 4


def test_once_caught_up_it_reads_once_a_day_and_finds_late_numbers(env, short):
    site, clock = Site({"DOC-104": OTHER}), Clock()
    ingest(env, site, clock)
    clock.now += 6 * 3600
    asked = len(site.asked)
    assert ingest(env, site, clock, "run_2")["stage_status"] == "skipped" and len(site.asked) == asked
    clock.now += 18 * 3600
    site.documents |= {"DOC-103": NOTICES["DOC-420864"], "DOC-106": OTHER}   # 103 came out after 104
    assert ingest(env, site, clock, "run_3")["satellite_notices"] == 1
    assert "DOC-103" in held(env) and progress(env)[("DOC", None)] == (106, 107, True)


def test_the_window_widens_after_quiet_days_so_a_long_gap_cannot_stop_it(env, short):
    site, clock = Site({"DOC-100": OTHER, "DOC-112": OTHER}), Clock()
    ingest(env, site, clock)
    assert progress(env)[("DOC", None)][0] == 100
    for day in range(1, 9):
        clock.now += 24 * 3600
        ingest(env, site, clock, f"day_{day}")
    assert progress(env)[("DOC", None)][0] == 112


@pytest.mark.parametrize("answer", [
    b"<html><head><title>Service unavailable</title></head></html>", b"   ", urllib.error.URLError("down"), TimeoutError(),
    urllib.error.HTTPError("u", 503, "x", {}, None)])
def test_a_failure_keeps_what_was_read_and_the_next_run_reads_on(env, short, answer):
    site, clock = Site({"DOC-100": NOTICES["DOC-420864"], "DOC-101": OTHER}, {"DOC-101": answer}), Clock()
    out = ingest(env, site, clock)
    assert out["stage_status"] == "skipped" and out["reason"].startswith("stopped:")
    assert site.asked[-1] == "DOC-101" and set(held(env)) == {"DOC-100"}     # not retried, nothing lost
    assert progress(env)[("DOC", None)] == (100, 101, False)
    site.fail_at, before = {}, len(site.asked)
    clock.now += 6 * 3600
    assert ingest(env, site, clock, "run_2")["stage_status"] == "ok"
    assert site.asked[before] == "DOC-101" and set(held(env)) == {"DOC-100", "DOC-101"}


@pytest.mark.parametrize("code", fcc_notices.REFUSALS)
def test_a_refusal_waits_most_of_a_day(env, short, code):
    site, clock = Site({}, {"FCC-26-1": urllib.error.HTTPError("u", code, "x", {}, None)}), Clock()
    assert ingest(env, site, clock)["stage_status"] == "skipped"
    # both tables exist from the first run, so the models build, and a failure is not taken for a reading
    assert env[0].execute("select (select count(*) from raw_fcc.notice), (select count(*) from raw_fcc.read_progress)").fetchone() == (0, 0)
    clock.now += 19 * 3600
    assert "refused" in ingest(env, site, clock, "run_2")["reason"] and len(site.asked) == 1
    clock.now += 2 * 3600
    ingest(env, site, clock, "run_3")
    assert len(site.asked) == 2


def test_a_new_year_starts_its_own_series_and_the_old_one_closes_after_january(env, short):
    clock = Clock(datetime(2027, 1, 10, tzinfo=timezone.utc).timestamp())
    site = Site({"DA-26-1": OTHER, "DA-27-2": OTHER})
    ingest(env, site, clock)
    assert progress(env)[("DA", 2026)][0] == 1 and progress(env)[("DA", 2027)][0] == 2
    clock.now = datetime(2027, 2, 2, tzinfo=timezone.utc).timestamp()
    site.asked.clear()
    ingest(env, site, clock, "run_2")
    assert any(n.startswith("DA-27") for n in site.asked) and not any(n.startswith(("DA-26", "FCC-26")) for n in site.asked)


def test_what_counts_as_a_satellite_notice():
    assert all(fcc_notices.is_satellite_notice(b.decode()) for b in NOTICES.values())
    assert not fcc_notices.is_satellite_notice(OTHER.decode())
    assert not fcc_notices.is_satellite_notice("NOTICE OF PROPOSED RULEMAKING " + "x" * 3000 + " SAT-LOA-20200526-00055")


def test_it_is_wired_in_last_and_holds_no_unit():
    text = (PIPELINE / "run_pipeline.py").read_text(encoding="utf-8")
    assert '("fcc", fcc_notices.ingest_fcc, [])]:' in text


# --- the dbt models and the export query over the four notices ---------------------------------------------------------

def render(sql: str) -> str:
    sql = re.sub(r"\{\{\s*config\([^)]*\)\s*\}\}", "", sql)
    sql = re.sub(r"\{\{\s*source\('fcc',\s*'(\w+)'\)\s*\}\}", r"raw_fcc.\1", sql)
    sql = re.sub(r"\{\{\s*ref\('(\w+)'\)\s*\}\}", r"\1", sql)
    return sql.replace("{{ helper__audit_fields() }}", "cast(current_timestamp as timestamp) as inserted_date_time, 'test' as inserted_by")


MODELS = ["staging/fcc/stg__fcc__notice", "staging/fcc/stg__fcc__read_progress", "intermediate/licensing/int__fcc__notice_entry",
          # the filing system's models (D-146), empty here: the request model reads them beside the notices
          "staging/fcc/stg__fcc__icfs_filing", "staging/fcc/stg__fcc__icfs_read_progress", "intermediate/licensing/int__fcc__icfs_filing",
          "intermediate/licensing/int__fcc__application_request", "intermediate/licensing/int__fcc__fleet_or_single_satellite", "marts/licensing/fct__fcc_notice_entry",
          "marts/licensing/fct__fcc_application"]


def build(env, short, documents: dict):
    """The models over documents landed by the loader itself, numbered from the start of the short series."""
    site = Site({f"DOC-{100 + i}": body for i, body in enumerate(documents.values())})
    ingest(env, site, Clock())
    con = env[0]
    raw_writer.ensure_table(con, fcc_icfs.SCHEMA, fcc_icfs.FILING, fcc_icfs.FILING_COLUMNS)
    raw_writer.ensure_table(con, fcc_icfs.SCHEMA, fcc_icfs.PROGRESS, fcc_icfs.PROGRESS_COLUMNS)
    for i, nid in enumerate(documents):
        con.execute("update raw_fcc.notice set notice_id = ?, _source_url = replace(_source_url, ?, ?) where notice_id = ?",
                    [nid, f"DOC-{100 + i}", nid, f"DOC-{100 + i}"])
    for path in MODELS:
        con.execute(f"create or replace table {path.split('/')[-1]} as " + render((TRANSFORM / "models" / f"{path}.sql").read_text(encoding="utf-8")))
    return con


@pytest.fixture
def built(env, short):
    return build(env, short, NOTICES)


def entries(con, nid, *cols):
    return con.execute(f"select {', '.join(cols)} from fct__fcc_notice_entry where fcc_notice_id = ? order by fcc_entry_order", [nid]).fetchall()


def test_every_entry_of_a_list_with_the_company_above_the_file_number(built):
    got = entries(built, "DA-26-447", "fcc_file_number", "fcc_applicant_name", "fcc_call_sign", "fcc_filing_type",
                  "fcc_decided_date", "fcc_outcome", "flag_fcc_note")
    sta, loa, grant = "Special Temporary Authority", "Launch and Operating Authority", "Grant of Authority"
    assert got == [
        ("SAT-LOA-20260112-00024", "Astranis Projects USA LLC", "S00784", loa, date(2026, 5, 6), grant, 0),
        # no form line and no date of action: the outcome is its sentence, effective on the notice's release date
        ("SAT-LOA-20251119-00332", "Muon Space Inc.", "S00763", loa, date(2026, 5, 8), "Granted, with conditions", 0),
        ("SAT-PDR-20240319-00059", "Eutelsat S.A.", "S3191", "Petition for Declaratory Ruling", date(2026, 5, 7), grant, 0),
        ("SAT-STA-20260401-00148", "Intelsat License LLC", "S2237", sta, date(2026, 5, 7), grant, 0),
        ("SAT-STA-20260430-00179", "Intelsat License LLC", "S2237", sta, date(2026, 5, 7), grant, 0),
        ("SAT-STA-20260505-00186", "DISH Operating L.L.C.", "S00728", sta, date(2026, 5, 7), grant, 0),
        ("SAT-STA-20260128-00051", "Sirius XM Radio LLC", "S3233", sta, date(2026, 5, 4), grant, 0),
        # under INFORMATIVE: a note about an older grant, with no outcome of its own
        ("SAT-LOA-20230824-00211", "Loft Orbital Solutions Inc.", "S3181", loa, date(2025, 5, 5), None, 1)]
    assert entries(built, "DA-26-447", "fcc_sentence")[-1][0] == (
        "The Satellite Programs and Policy Division has determined that Loft Orbital Solutions, Inc. has satisfied the milestone "
        "requirement associated with this grant and accordingly may release its surety bond.")


def test_a_list_with_the_company_beside_the_file_number(built):
    got = entries(built, "DA-26-295", "fcc_file_number", "fcc_applicant_name", "fcc_outcome_group", "fcc_decided_date", "flag_fcc_note")
    assert got == [("SAT-LOA-20211104-00140", "Astra Space Platform Services, LLC.", "dismissed", date(2026, 3, 26), 0),
                   ("SAT-STA-20260128-00057", "Intelsat License LLC", "granted", date(2026, 3, 26), 0),
                   ("SAT-STA-20260303-00112", "Intelsat License LLC", "granted", date(2026, 3, 26), 0),
                   ("SAT-STA-20260310-00117", "BlackSky Global LLC", "granted", date(2026, 3, 24), 0),
                   ("SAT-LOA-20211104-00147", "SN Space Systems Limited", None, None, 1),
                   ("SAT-AMD-20230808-00193", "SN Space Systems LLC", None, None, 1)]
    assert set(entries(built, "DA-26-295", "fcc_report_number", "fcc_released_date")) == {("SAT-01987", date(2026, 3, 27))}


def test_a_request_keeps_the_fccs_sentence_and_only_a_stated_count(built):
    rows = {r[0]: r[1:] for r in built.execute(
        "select fcc_file_number, fcc_satellite_count, flag_satellite_count_is_maximum, fcc_accepted_date, fcc_request_sentence "
        "from fct__fcc_application where fcc_request_notice_id is not null").fetchall()}
    assert rows["SAT-LOA-20260310-00118"] == (51600, 1, date(2026, 4, 17), (
        "Blue Origin requests authority to deploy and operate a constellation of up to 51,600 satellites (“Project Sunrise”) "
        "to operate as a data center in space."))
    assert rows["SAT-LOA-20260601-00224"][:3] == (5105, 0, date(2026, 8, 18))      # a notice accepting one request
    assert {k: v[0] for k, v in rows.items() if v[0]} == {"SAT-LOA-20260310-00118": 51600, "SAT-LOA-20260601-00224": 5105}
    assert all(v[3] for v in rows.values())


HEAD = """                   PUBLIC NOTICE

Report No. SAT-0{number}                                          Friday December 11, 2026
                          RE: {title}
The applications listed below have been found, upon initial review, to be acceptable for filing.

"""


def one_list(*bodies, title="Applications Accepted for Filing", number=2090) -> bytes:
    return (HEAD.format(number=number, title=title) + "\n".join(bodies)).encode()


def request(number: str, sentence: str) -> str:
    return f"SAT-{number} S09999           Example Space LLC\nDate filed: 2026-11-23\nLaunch and Operating Authority\n\n{sentence}\n"


@pytest.mark.parametrize("number, sentence, count", [
    ("LOA-20261101-00001", "Example requests authority to operate a constellation of 1,200 satellites in low\nEarth orbit.", 1200),
    ("PDR-20261101-00002", "Example will comprise 528 satellites, with 22 satellites in each of 24 orbital planes.", 528),
    ("LOA-20261101-00003", "Example seeks approval for a new system of up to one million satellites.", 1_000_000),
    ("LOA-20261101-00009", "Example seeks approval for a system of 2 million satellites.", 2_000_000),
    ("LOA-20261101-00010", "Example seeks approval for a system of one million satellites, in addition to 40 satellites already licensed.", None),
    ("LOA-20261101-00011", "Example would invest one million dollars in a system of 12 satellites.", 12),
    ("LOA-20261101-00004", "Example requests a constellation of 300 satellites, in addition to 40 satellites already licensed.", None),
    ("LOA-20261101-00005", "Example requests authority to operate one satellite at 550 km.", None),
    ("MOD-20261101-00006", "Example seeks modification of its constellation of 4,000 satellites.", None),           # a change
    ("AMD-20261101-00007", "Example amends its request for a constellation of 9,000 satellites.", None),
    ("STA-20261101-00008", "Example requests 30 days to test a constellation of 60 satellites.", None)])
def test_a_count_is_never_guessed_and_never_taken_from_a_change(env, short, number, sentence, count):
    con = build(env, short, {"DOC-428286": one_list(request(number, sentence))})
    row = con.execute("select fcc_satellite_count, fcc_request_sentence, flag_new_system_request from fct__fcc_application").fetchone()
    assert row == (count, sentence.replace("\n", " "), int(number[:3] in ("LOA", "PDR")))
    at_most = con.execute("select flag_satellite_count_is_maximum from fct__fcc_application").fetchone()[0]
    assert at_most == (None if count is None else int("up to" in sentence))      # a ceiling is never passed on as a plain number


def test_a_name_over_two_lines_a_period_of_authority_and_a_part_grant(env, short):
    body = """                                        Ligado Networks Subsidiary LLC,
                                              Debtor-in-Possession
SAT-MOD-20251126-00344     S2358
                                                                      Date of Action:
Date filed: 2025-11-26

Modification
                                                                                               2026-04-22
Granted in Part/ Deferred in Part

Granted in part.

                                              Intelsat License LLC    2024-04-30 - 2026-02-28

SAT-STA-20260227-00101     S2406
Date filed: 2026-02-28                                                Date of Action:
Special Temporary Authority          2026-04-30 - 2026-06-29
Grant of Authority                                                                             2026-04-29

Granted, with conditions.
"""
    con = build(env, short, {"DA-26-402": one_list(body, title="Actions Taken")})
    assert entries(con, "DA-26-402", "fcc_applicant_name", "fcc_filing_type", "fcc_decided_date", "fcc_outcome_group", "fcc_sentence") == [
        ("Ligado Networks Subsidiary LLC, Debtor-in-Possession", "Modification", date(2026, 4, 22), "granted_in_part", "Granted in part."),
        ("Intelsat License LLC", "Special Temporary Authority", date(2026, 4, 29), "granted", "Granted, with conditions.")]


def test_a_decision_joins_its_request_by_file_number_and_the_latest_outcome_wins(env, short):
    asked = "Example requests authority to operate a constellation of 1,200 satellites."
    decided = ("SAT-LOA-20261101-00001 S09999           Example Space LLC\nDate filed: 2026-11-23\nLaunch and Operating Authority\n"
               "{outcome}                    Date of Action:     {day}\n\n{outcome}.\n")
    con = build(env, short, {
        "DOC-428286": one_list(request("LOA-20261101-00001", asked)),
        "DA-26-1400": one_list(decided.format(outcome="Grant of Authority", day="2026-12-01"), title="Actions Taken", number=2091),
        "DA-26-1401": one_list("INFORMATIVE:\n\n" + decided.format(outcome="Withdrawn", day="2026-12-20"), title="Actions Taken", number=2092)})
    assert con.execute("select fcc_request_sentence, fcc_satellite_count, fcc_latest_outcome_group, fcc_latest_decided_date, fcc_notice_count, "
                       "fcc_latest_outcome_notice_id from fct__fcc_application").fetchall() == [
        (asked, 1200, "withdrawn", date(2026, 12, 20), 3, "DA-26-1401")]
    assert [r[0] for r in con.execute("select fcc_outcome_group from fct__fcc_notice_entry order by fcc_notice_id").fetchall()] == ["granted", "withdrawn", None]


def test_a_ruling_without_a_grant_stamp_gives_its_sentence_and_no_outcome(env, short):
    text = ("DA 26-900\nIn the Matter of\nExample Space LLC\n)\n)\nICFS File No. SAT-LOA-20261101-00001\n\nORDER\n\nAdopted:  November 2, 2026\t"
            "Released: November 3, 2026\n\nI. INTRODUCTION\n1. In this Order, we grant the request of Example Space LLC to deploy "
            "a constellation of 1,200 satellites. The rest follows.\n")
    con = build(env, short, {"DA-26-900": text.encode()})
    assert con.execute("select fcc_notice_kind, fcc_released_date, fcc_adopted_date, fcc_outcome, fcc_satellite_count, fcc_sentence from fct__fcc_notice_entry").fetchall() == [
        ("ruling", date(2026, 11, 3), date(2026, 11, 2), None, None, "In this Order, we grant the request of Example Space LLC to deploy a constellation of 1,200 satellites.")]


def stamped(top: str, rest: str, *, number="SAT-LOA-20260108-00016", adopted="November 25, 2026") -> bytes:
    """The opening of a ruling with a grant stamp, laid out as the FCC's plain-text copies are."""
    return (f"In the Matter of\nSpace Exploration Holdings LLC\n)\n)\nICFS File No. {number}\nMEMORANDUM OPINION AND ORDER\n\n"
            f"Adopted:  {adopted}\tReleased:  {adopted}\n\nBy the Chief, Space Bureau:\n\n{top}\n\nSpace Bureau \n{rest}\n"
            "4. The request for waiver of the disposal rule is DEFERRED.\n").encode()


HOLDINGS = "Licensee/Grantee:Space Exploration Holdings, LLC (SpaceX)Call Sign:S00798Satellite Name: Starmind"
STARMIND = "ICFS File No(s):SAT-LOA-20260108-00016 Space Exploration Holdings, LLC, Application (filed Jan. 30, 2026).\nGRANTED-IN-PART/DEFERRED-IN-PART \u2013\nWith Conditions"


@pytest.mark.parametrize("number, top, rest, expected", [
    # DA 26-1273
    ("LOA-20260108-00016", STARMIND, HOLDINGS + "\nAction Date:November 25, 2026Term DatesFrom: see conditions",
     ("GRANTED-IN-PART/DEFERRED-IN-PART", "granted_in_part", date(2026, 11, 25), "Space Exploration Holdings, LLC", None)),
    # DA 26-1078: a comma between the two outcomes, and "Action Date:" left blank, so the day it was adopted
    ("LOA-20250916-00282", "ICFS File No(s):SAT-LOA-20250916-00282 and SAT-AMD-20251125-00339 filed.\nGRANTED-IN-PART, DEFERRED-IN-PART",
     "Licensee/Grantee:Space Exploration Technologies Corp. (SpaceX)Call Sign:S00735\nAction Date:Term DatesFrom:  See conditions",
     ("GRANTED-IN-PART/DEFERRED-IN-PART", "granted_in_part", date(2026, 11, 25), "Space Exploration Technologies Corp.", None)),
    # DA 26-1101: letters spaced out, and a reissue said on the stamp itself
    ("LOA-20250701-00129", "GRANT (REISSUED)\nReflect Orbital Inc.\nICFS File No(s):SAT-LOA-20250701-00129\nG R A N T E D \u2013\nWith Conditions",
     "Licensee/Grantee:Reflect Orbital Inc  (Reflect Orbital)Call Sign:S00711\nAction Date:July 9, 2026 (as reissued on October 9, 2026)",
     ("GRANTED", "granted", date(2026, 7, 9), "Reflect Orbital Inc", date(2026, 10, 9))),
    # DA 26-36: a scanned page, its numbers broken by spaces and the outcome in a column beside them
    ("AMD-20210818-00105", "  GRANT\n   Space Exploration Holdings, LLC\n ICFS File Nos. SAT-LOA-20200526-00055,    SAT-AMD-202   10818-00105\n\n"
     "  ICFS  File No(s):       SAT-LOA-20200526-00055,    SAT-AMD-202    10818-       GRANTED-IN-PART       /\n"
     "                          00105                                               DEFERRED-IN-PART        -",
     "  Licensee/Grantee:       Space Exploration Holdings, LLC (SpaceX)\n  Call Sign:              S2992/3069\n Action Date:   January 9, 2026",
     ("GRANTED-IN-PART/DEFERRED-IN-PART", "granted_in_part", date(2026, 1, 9), "Space Exploration Holdings, LLC", None)),
    # a file number the stamp doesn't list gets nothing from it
    ("MOD-20260105-00005", STARMIND, HOLDINGS + "\nAction Date:November 25, 2026", (None, None, None, None, None)),
    # a stamp without the outcome in capitals: the company, and no guess at the rest
    ("LOA-20260108-00016", "ICFS File No(s):SAT-LOA-20260108-00016 is granted in part.", HOLDINGS + "\nAction Date:November 25, 2026",
     (None, None, None, "Space Exploration Holdings, LLC", None))])
def test_a_grant_stamps_labels_give_the_outcome_the_date_and_the_company(env, short, number, top, rest, expected):
    con = build(env, short, {"DA-26-1273": stamped(top, rest, number="SAT-" + number)})
    assert con.execute("select fcc_outcome, fcc_outcome_group, fcc_decided_date, fcc_grantee_name, fcc_reissued_date from fct__fcc_notice_entry "
                       "where fcc_file_number = ?", ["SAT-" + number]).fetchall() == [expected]


@pytest.mark.parametrize("reissued_as, new_order_for, in_force, reissued", [
    ("DA-1384", "SAT-LOA-20260108-00016", "DA-26-1384", True),        # the number as DOC-428637 prints it, without its year
    ("DA 26-1384", "SAT-LOA-20260108-00016", "DA-26-1384", True),
    ("DA 26-1384", "SAT-LOA-20260108-00099", "DA-26-1273", False),    # the new document is for another filing: nothing is replaced
    ("DA 26-1385", "SAT-LOA-20260108-00016", "DA-26-1384", False)])   # not held, so nothing is replaced: only the newest document
def test_an_erratum_puts_the_reissued_order_in_force(env, short, reissued_as, new_order_for, in_force, reissued):
    rest = HOLDINGS + "\nAction Date:November 25, 2026Term DatesFrom: See conditions"
    erratum = ("In the Matter of \nSpace Exploration Holdings, LLC \n\nICFS File No. SAT-LOA-20260108-00016 \nERRATUM \nReleased: December 28, 2026\n"
               "2. The Chief of the Space Bureau hereby rescinds DA 26-1273, and reissues the Memorandum Opinion and Order and Authorization, "
               f"attached to this Erratum as {reissued_as}, to reflect typographical corrections.\n")
    con = build(env, short, {"DA-26-1273": stamped(STARMIND, rest), "DOC-428637": erratum.encode(),
                             "DA-26-1384": stamped(STARMIND.replace("SAT-LOA-20260108-00016", new_order_for), rest, number=new_order_for, adopted="December 28, 2026")})
    assert con.execute("select fcc_latest_outcome_group, fcc_latest_decided_date, fcc_latest_outcome_notice_id, fcc_latest_reissued_date, "
                       "fcc_latest_reissued_notice_id from fct__fcc_application where fcc_file_number = 'SAT-LOA-20260108-00016'").fetchall() == [
        ("granted_in_part", date(2026, 11, 25), in_force, date(2026, 12, 28) if reissued else None, "DA-26-1384" if reissued else None)]
    assert con.execute("select fcc_replaced_by_notice_id from fct__fcc_notice_entry where fcc_notice_id = 'DA-26-1273'").fetchall() == [
        ("DA-26-1384" if reissued else None,)]


def singular(con, name):
    return con.execute(render((TRANSFORM / "tests" / "singular" / f"{name}.sql").read_text(encoding="utf-8"))).fetchall()


def test_the_checks_notice_an_unread_entry_and_a_missed_list(env, short, built):
    assert singular(built, "assert__int__fcc__notice_entry__every_list_entry_read") == []
    missing = singular(built, "assert__int__fcc__notice_entry__no_report_number_missing")
    assert [m[1:] for m in missing] == [(1987, 1992), (1992, 1999)]            # the four fixtures are not consecutive lists
    built.execute("update stg__fcc__read_progress set flag_fcc_caught_up = 0")
    assert singular(built, "assert__int__fcc__notice_entry__no_report_number_missing") == []
    odd = one_list(request("LOA-20261101-00001", "Example."), "File: SAT/LOA/1  Other LLC\nDate filed: 2026-11-24\nModification\n")
    con = built
    con.execute("create or replace table raw_fcc.notice as select * replace (? as notice_text) from raw_fcc.notice limit 1", [odd.decode()])
    for path in MODELS[:1] + MODELS[2:3]:
        con.execute(f"create or replace table {path.split('/')[-1]} as " + render((TRANSFORM / "models" / f"{path}.sql").read_text(encoding="utf-8")))
    assert [r[2:4] for r in singular(con, "assert__int__fcc__notice_entry__every_list_entry_read")] == [(2, 1)]


def test_nothing_read_yet_builds_empty_tables(env, short):
    con = build(env, short, {})
    assert con.execute("select (select count(*) from fct__fcc_application), (select count(*) from fct__fcc_notice_entry)").fetchone() == (0, 0)


def test_the_export_query_meets_the_contract(built):
    cur = built.execute(render((TRANSFORM / "analyses" / "app_export" / "app__fcc_filings.sql").read_text(encoding="utf-8")))
    names = [d[0] for d in cur.description]
    records = [dict(zip(names, row)) for row in cur.fetchall()]
    envelope = {"dataset": "fcc_filings", "schema": 1, "count": len(records), "generated_at": "2026-12-30T10:00:00+00:00",
                "run_id": "run_1", "key": "fcc_file_number", "caution": None, "records": records,
                "attribution": ["Satellite filings: US Federal Communications Commission (FCC)"]}
    errors = list(Draft202012Validator(json.loads(CONTRACT.read_text(encoding="utf-8"))).iter_errors(envelope))
    assert not errors, errors[:3]
    keys = [r["fcc_file_number"] for r in records]
    assert keys == sorted(set(keys)) and len({r["fetched_at"] for r in records}) == 1
    # every figure has the FCC's sentence beside it, and only a request for a new system has one
    for r in records:
        if r["fcc_satellite_count"] is not None:
            assert f"{r['fcc_satellite_count']:,}" in r["fcc_request_sentence"] and r["flag_new_system_request"] == 1
        assert r["notices"] and all(n["fcc_notice_url"].endswith(f"{n['fcc_notice_id']}A1.txt") for n in r["notices"])

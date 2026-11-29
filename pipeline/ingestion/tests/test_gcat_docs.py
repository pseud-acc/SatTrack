"""GCAT's phase status table (phases.html), parsed for the re-entry models (roadmap 7.5b, D-064), and how the
ingest lands it: replaced when the page parses, the last landed copy kept when the download or the parse fails.

No network: the fixture is the status table cut from the live page on 29 Nov 2026, markup unchanged, and a fake
download function stands in for the extractor's retrying GET.
"""
from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sattrack_ingest import audit, gcat_docs, raw_writer  # noqa: E402
from sattrack_ingest.config import RunContext  # noqa: E402
from sattrack_ingest.gcat_docs import PHASE_STATUS_URL, GcatDocsError, parse_phase_statuses  # noqa: E402

PAGE = (Path(__file__).resolve().parent / "fixtures" / "gcat" / "phases_status_table.html").read_text(encoding="utf-8")


def test_every_status_code_is_parsed_once():
    records = parse_phase_statuses(PAGE)
    codes = [r["status_code"] for r in records]
    assert len(codes) == len(set(codes)) == 47
    assert {"O", "R", "D", "L", "LF", "S", "AR", "AR IN", "AL", "AL IN", "DK", "ERR"} <= set(codes)


def test_wording_is_gcats_own():
    by_code = {r["status_code"]: r for r in parse_phase_statuses(PAGE)}
    assert by_code["R"] == {
        "status_code": "R",
        "status_description": "Reentered",
        "status_interpretation": "Sep from P at t1, destroyed in C's atmosphere at t2 after natural decay",
        "status_externality": "Free",
        "status_group": "Dest is a location on C, or C itself, or blank (see also 'Dest is a body name' below)",
    }
    assert by_code["D"]["status_interpretation"].endswith("via active deorbit maneuver")
    assert by_code["AL IN"]["status_externality"] == "Internal"
    assert by_code["O"]["status_group"] == "Cases with t2 and Dest both empty"


def test_a_renamed_code_keeps_its_current_name_and_a_short_row_is_padded():
    by_code = {r["status_code"]: r for r in parse_phase_statuses(PAGE)}
    assert "TOA" in by_code and "TOA (was ALO)" not in by_code
    assert by_code["EN"]["status_externality"] == ""       # GCAT leaves the last cell off this row


@pytest.mark.parametrize("page", [
    PAGE.replace("<TH>Description", "<TH>Meaning"),                     # header renamed
    PAGE.replace("<TR><TD>R<TD>", "<TR><TD>D<TD>", 1),                  # a code listed twice
    PAGE.replace("<TD>Reentered<TD WIDTH=600>", " ", 1),                # a row that lost two cells
])
def test_a_layout_change_fails_closed(page):
    with pytest.raises(GcatDocsError):
        parse_phase_statuses(page)


# ---- the ingest: raw_jsr.gcat_phase_status

class FakeResponse:
    def __init__(self, status_code, text=""):
        self.status_code, self.content = status_code, text.encode("latin-1")


class FakeGet:
    """Stands in for extractors._get: returns (response, retries), or raises as it does when it gives up."""

    def __init__(self, answer):
        self.answer, self.urls = answer, []

    def __call__(self, url):
        self.urls.append(url)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer, 0


GAVE_UP = RuntimeError("GET failed after 3 attempts: HTTP 503")


@pytest.fixture
def warehouse(tmp_path, monkeypatch):
    monkeypatch.setattr(raw_writer, "RAW_HISTORY_DIR", tmp_path / "raw_history")
    con, ops = duckdb.connect(), duckdb.connect()
    ops.execute(audit.DDL)
    return con, ops


def ingest(warehouse, answer, run_id="run_1", keep_last=True, fresh=False):
    con, ops = warehouse
    get = FakeGet(answer)
    result = gcat_docs.ingest_doc_table(
        con, ops, RunContext(run_id=run_id, loaded_at="2026-11-29T16:00:00+00:00"), "gcat_phase_status",
        PHASE_STATUS_URL, parse_phase_statuses, get=get, is_fresh=lambda table: fresh, keep_last=keep_last)
    return result, get.urls


def landed(warehouse):
    return warehouse[0].execute("select count(*), max(_run_id), max(_source_file) from raw_jsr.gcat_phase_status").fetchone()


def errors(warehouse):
    return [r[0] for r in warehouse[1].execute(
        "select error from audit.ingestion_call where target_table = 'raw_jsr.gcat_phase_status' order by started_at"
    ).fetchall()]


def test_the_page_is_landed_as_one_row_per_status_code(warehouse):
    assert ingest(warehouse, FakeResponse(200, PAGE)) == (47, [PHASE_STATUS_URL])
    assert landed(warehouse) == (47, "run_1", "phases.html")
    assert warehouse[0].execute(
        "select status_description, status_externality from raw_jsr.gcat_phase_status where status_code = 'AR IN'"
    ).fetchone() == ("Reentered inside", "Internal")
    assert errors(warehouse) == [None]


@pytest.mark.parametrize("answer, error", [
    (FakeResponse(200, PAGE.replace("<TH>Description", "<TH>Meaning")), "parse: "),      # layout changed
    (FakeResponse(404), "HTTP 404"),
    (GAVE_UP, "download: "),
])
def test_a_failure_keeps_the_last_landed_copy_and_records_it(warehouse, answer, error):
    ingest(warehouse, FakeResponse(200, PAGE))
    result, _ = ingest(warehouse, answer, run_id="run_2")
    assert result.startswith("kept_last_copy (" + error)
    assert landed(warehouse) == (47, "run_1", "phases.html")           # untouched
    assert errors(warehouse)[0] is None and errors(warehouse)[1].startswith(error)


def test_a_failure_with_nothing_to_keep_stops_the_gcat_ingest(warehouse):
    with pytest.raises(RuntimeError, match="GCAT gcat_phase_status: HTTP 404"):
        ingest(warehouse, FakeResponse(404))
    assert errors(warehouse) == ["HTTP 404"]


def test_without_keep_last_a_failure_always_raises(warehouse):
    """The code labels of pcols.html keep their behaviour: a failure holds the enrichment unit."""
    ingest(warehouse, FakeResponse(200, PAGE))
    with pytest.raises(RuntimeError, match="parse: "):
        ingest(warehouse, FakeResponse(200, "<html>no table</html>"), run_id="run_2", keep_last=False)


def test_a_fresh_copy_is_not_downloaded_again(warehouse):
    ingest(warehouse, FakeResponse(200, PAGE))
    assert ingest(warehouse, FakeResponse(200, PAGE), run_id="run_2", fresh=True) == ("skipped_fresh", [])
    assert landed(warehouse) == (47, "run_1", "phases.html")

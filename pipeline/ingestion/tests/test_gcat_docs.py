"""GCAT's phase status table (phases.html), parsed for the re-entry models (spike, roadmap 7.5b; proposal D-064).

No network: the fixture is the status table cut from the live page on 29 Nov 2026, markup unchanged.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sattrack_ingest.gcat_docs import GcatDocsError, parse_phase_statuses  # noqa: E402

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

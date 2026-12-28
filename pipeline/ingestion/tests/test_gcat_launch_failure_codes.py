"""GCAT's launch failure codes (success.html), parsed for fct__launch (D-133).

No network: the fixture is the code table cut from GCAT's page on 28 Dec 2026, markup unchanged.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sattrack_ingest.gcat_docs import GcatDocsError, parse_launch_failure_codes  # noqa: E402

PAGE = (Path(__file__).resolve().parent / "fixtures" / "gcat" / "success_failure_codes.html").read_text(encoding="utf-8")


def test_every_code_is_parsed_once_in_gcats_words():
    records = parse_launch_failure_codes(PAGE)
    by_code = {r["failure_code"]: r["failure_meaning"] for r in records}
    assert len(records) == len(by_code) == 23
    assert by_code["SnP"] == "Propulsion failure in stage n, early shutdown including lack of propellant"
    assert by_code["SnG"] == "Guidance or attitude control failure during stage n, including software error"   # two spaces on the page
    assert {"FF", "PE", "SnR", "SnPm", "U", "WX"} <= set(by_code)


@pytest.mark.parametrize("page", [
    PAGE.replace("Failure codes", "Fail codes"),                        # heading renamed
    PAGE.replace("- AL<TD>", "- AD<TD>"),                               # a code listed twice
    PAGE.replace("- PE<TD>", "- PE: ", 1),                              # a row that lost a cell
    PAGE.replace("- Sn<TD>", "- Stage<TD>"),                            # the plain stage code gone
    "",
])
def test_a_layout_change_fails_closed(page):
    with pytest.raises(GcatDocsError):
        parse_launch_failure_codes(page)

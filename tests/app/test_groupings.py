"""The groupings dataset reader (roadmap 3.14b): app/core/groupings.py.

The records below follow app/contracts/groupings.schema.json (checked here with jsonschema, independently of the
reader): a CelesTrak constellation with no definition (CelesTrak publishes the title only) and a manual system with its
publisher's details, written out from the seed manual_satellite_grouping. The reader must find each by kind and name,
and must return None, never raise, for a dataset that is absent, unreadable, of an unknown schema or inconsistent, so a
page can simply leave the definition out (the dataset is optional). Nothing renders it yet.
"""
import copy
import gzip
import hashlib
import json

import pytest
from jsonschema import Draft202012Validator

from app.core import groupings
from tests.app.conftest import REPO_ROOT

STARLINK = {
    "grouping_kind": "constellation", "grouping_name": "Starlink", "grouping_origin": "celestrak",
    "definition_operator": None, "definition_purpose": None, "definition_description": None,
    "definition_source_name": None, "definition_source_url": None, "definition_source_quote": None,
    "grouping_source_name": "CelesTrak (Dr T.S. Kelso)", "grouping_source_url": "https://celestrak.org/NORAD/elements/",
    "satellite_count": 9000, "active_satellite_count": 8800, "flag_hosted_system": 0,
}
GOES = {
    "grouping_kind": "system", "grouping_name": "GOES", "grouping_origin": "manual",
    "definition_operator": "NOAA", "definition_purpose": "Weather",
    "definition_description": "NOAA's Geostationary Operational Environmental Satellites, which NASA builds and launches "
                              "and NOAA operates.",
    "definition_source_name": "NOAA NESDIS; NASA",
    "definition_source_url": "https://www.nesdis.noaa.gov/our-satellites/currently-flying/geostationary-satellites",
    "definition_source_quote": "NASA builds and launches the satellites for NOAA, which operates them and distributes "
                               "their data to users worldwide.",
    "grouping_source_name": "NOAA NESDIS; NASA",
    "grouping_source_url": "https://www.nesdis.noaa.gov/our-satellites/currently-flying/geostationary-satellites",
    "satellite_count": 20, "active_satellite_count": 4, "flag_hosted_system": 0,
}


def envelope(records=(STARLINK, GOES), **kw):
    doc = {"dataset": "groupings", "schema": 1, "count": len(records), "generated_at": "2026-12-13T06:00:00+00:00",
           "run_id": "run_2026-12-13T060000Z", "key": ["grouping_kind", "grouping_name"],
           "attribution": ["Constellation groups: CelesTrak (Dr T.S. Kelso)",
                           "Working status: GCAT (J. McDowell, planet4589.org), CC BY 4.0",
                           "Definitions: the publisher named in each record (definition_source_name, definition_source_url)"],
           "caution": None, "records": [copy.deepcopy(r) for r in records]}
    doc.update(kw)
    return doc


def app_copy(doc):
    """The app's copy of a dataset, as app/core/state.py keeps it: {encoding: {"body", "sha256"}}."""
    body = gzip.compress(json.dumps(doc).encode("utf-8"), mtime=0)
    return {"gzip": {"body": body, "sha256": hashlib.sha256(body).hexdigest()}}


def test_the_test_records_meet_the_contract():
    schema = json.loads((REPO_ROOT / "app" / "contracts" / "groupings.schema.json").read_text(encoding="utf-8"))
    assert list(Draft202012Validator(schema).iter_errors(envelope())) == []
    bad = envelope([{**STARLINK, "grouping_source_url": "http://celestrak.org/NORAD/elements/"}])
    assert list(Draft202012Validator(schema).iter_errors(bad))          # https only


def test_a_grouping_is_found_by_kind_and_name():
    g = groupings.load(app_copy(envelope()))
    assert len(g) == 2
    assert g.get("system", "GOES")["definition_source_url"] == GOES["definition_source_url"]
    assert g.get("constellation", "Starlink")["grouping_source_name"] == "CelesTrak (Dr T.S. Kelso)"
    assert g.get("system", "Starlink") is None and g.get("constellation", "Kuiper") is None
    assert [r["grouping_name"] for r in g.of_kind("constellation")] == ["Starlink"]
    assert g.attribution[0] == "Constellation groups: CelesTrak (Dr T.S. Kelso)"


def test_a_celestrak_grouping_has_a_source_but_no_definition():
    starlink = groupings.load(app_copy(envelope())).get("constellation", "Starlink")
    assert starlink["definition_description"] is None and starlink["definition_source_url"] is None
    assert starlink["grouping_source_url"] == "https://celestrak.org/NORAD/elements/"


@pytest.mark.parametrize("dataset", [
    None,                                                          # not published
    {},                                                            # no gzip copy
    {"gzip": {"body": b"not gzip", "sha256": ""}},                 # unreadable
    app_copy(envelope(dataset="objects")),                         # another dataset
    app_copy(envelope(schema=2)),                                  # a schema this reader doesn't know
    app_copy(envelope(count=3)),                                   # count and records disagree
    app_copy(envelope([STARLINK, STARLINK])),                      # the same key twice
    app_copy(envelope([{**STARLINK, "grouping_kind": "fleet"}])),  # an unknown kind
    app_copy(envelope([{"grouping_name": "Starlink"}])),           # no kind at all
])
def test_a_missing_or_bad_dataset_gives_none(dataset):
    assert groupings.load(dataset) is None

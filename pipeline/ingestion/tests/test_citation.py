"""Tests: sattrack_ingest.citation, the "cite as" line and dated address every dataset carries (D-122 section 6)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sattrack_ingest import citation  # noqa: E402

API = "https://www.sattrackapp.com/data/v1"


def test_the_run_address_is_the_run_ids_minute():
    assert citation.copy_stamp("run_2026-12-22T151829Z") == "2026-12-22T1518Z"
    assert citation.copy_stamp("run_ref") is None and citation.copy_stamp(None) is None


def test_addresses_by_kind_of_dataset():
    run = "run_2026-12-22T151829Z"
    assert citation.citation_url("objects", run) == f"{API}/objects/runs/2026-12-22T1518Z.json"
    assert citation.citation_url("satellite_lifecycle", run) == f"{API}/satellite_lifecycle/daily/2026-12-22.json"
    assert citation.citation_url("fleet_yearly", run) == f"{API}/fleet_yearly/latest.json"
    assert citation.citation_url("objects", "manual") == f"{API}/objects/latest.json"


def test_the_line_from_the_examples_in_d122():
    """D-122 section 6's example, word for word."""
    line = citation.citation_line(
        "objects", "run_2026-12-22T151829Z", "2026-12-22T15:40:00+00:00",
        ["Orbital data: USSPACECOM via Space-Track.org",
         "Launch, owner and mission details: GCAT (J. McDowell, planet4589.org), CC BY 4.0",
         "Constellation groups: CelesTrak (Dr T.S. Kelso)"],
        "Public element sets must not be used for conjunction (collision) assessment.")
    assert line == ("SatTrack (2026). objects, run 2026-12-22T1518Z [data set]. "
                    "https://www.sattrackapp.com/data/v1/objects/runs/2026-12-22T1518Z.json. "
                    "Orbital data: USSPACECOM via Space-Track.org. Launch, owner and mission details: GCAT (J. McDowell, "
                    "planet4589.org), CC BY 4.0. Constellation groups: CelesTrak (Dr T.S. Kelso). Public element sets "
                    "must not be used for conjunction (collision) assessment.")


def test_a_dataset_without_copies_says_latest_and_when():
    line = citation.citation_line("fleet_yearly", "run_2026-12-22T151829Z", "2026-12-22T15:40:00+00:00",
                                  ["Catalogue history: GCAT"], None)
    assert line.startswith("SatTrack (2026). fleet_yearly, latest, generated 2026-12-22T15:40Z [data set]. ")


def test_with_citation_puts_the_fields_before_records_and_replaces_old_ones():
    env = {"dataset": "groupings", "generated_at": "2026-12-22T15:40:00+00:00", "attribution": ["A"], "caution": None,
           "citation": "old", "records": [1]}
    out = citation.with_citation(env, "run_2026-12-22T151829Z")
    assert list(out) == ["dataset", "generated_at", "attribution", "caution", "citation_url", "citation", "records"]
    assert out["citation"].endswith("runs/2026-12-22T1518Z.json. A.")

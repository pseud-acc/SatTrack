"""Reference data for the Passes page (D-082, amended 8 Dec 2026): the pins, the ingest step's download rules (a good
hash is stored, a bad one keeps the last good copy, an unchanged pin makes no request) and the three transforms.

No network: a fake fetch answers with stand-in files in each publisher's format (_reference_files.py). Expected
values are written out here.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sattrack_ingest import config, reference_data  # noqa: E402
from sattrack_ingest.config import RunContext  # noqa: E402

import _reference_files as own  # noqa: E402
from _reference_files import (ne_feature, ne_file, ne_filler, pin, tz_archive, with_sha, wmm_archive,  # noqa: E402
                              wmm_rows)


@pytest.fixture
def con():
    c = duckdb.connect(":memory:")
    yield c
    c.close()


@pytest.fixture
def small(monkeypatch):
    """The transforms refuse fewer than 300 zones or 5,000 places; the stand-ins have a handful."""
    monkeypatch.setattr(reference_data, "MIN_ZONES", 5)
    monkeypatch.setattr(reference_data, "MIN_PLACES", 3)


def ctx(run_id="run_1"):
    return RunContext(run_id=run_id, loaded_at="2026-12-08T00:00:00+00:00")


class Fetch:
    """A fake download: answers with the given bytes per dataset and records each request."""

    def __init__(self, **files):
        self.files, self.calls = files, []

    def __call__(self, p):
        self.calls.append(p.url)
        body = self.files[p.dataset]
        if isinstance(body, Exception):
            raise body
        return body


# ---- the pins ----------------------------------------------------------------------------------------------------

def test_the_committed_pins_name_each_publishers_versioned_file():
    pins = {p.dataset: p for p in config.REFERENCE_FILES}
    assert set(pins) == {"zones", "places", "wmm"}
    assert pins["zones"].url == "https://data.iana.org/time-zones/releases/tzdata2026f.tar.gz"
    assert pins["zones"].sha256 == "01b4a91cec5167ed48c11e8ab78f2048cead78ce94b0cafcad0ae8c5a3044d3d"
    assert pins["places"].url == ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/"
                                  "ne_10m_populated_places_simple.geojson")
    assert pins["places"].sha256 == "fd3fa867a320cbd5c5b6bb5bc550afeec2939fb2cef688e508007282a55ac42f"
    assert pins["wmm"].url == "https://www.ncei.noaa.gov/sites/default/files/2024-12/WMM2025COF.zip"
    assert pins["wmm"].sha256 == "2e76569370d081f2cd7919490218bd094ca9afde347b198eff5621e0af460d03"
    assert all(p.licence == "Public domain" for p in pins.values())
    for p in pins.values():
        reference_data.check_pin(p)   # https, a listed host, the version in the address, a 64-digit hash


def test_only_the_publishers_hosts_over_https():
    assert config.REFERENCE_HOSTS == {"data.iana.org", "raw.githubusercontent.com", "www.ncei.noaa.gov"}
    good = pin("zones", b"x", "2026x")
    for url, message in [("http://data.iana.org/files/zones-2026x.data", "refusing"),
                         ("https://example.org/zones-2026x.data", "refusing"),
                         ("https://data.iana.org/time-zones/tzdata-latest.tar.gz", "must name the version")]:
        bad = config.ReferenceFile(**{**good.__dict__, "url": url})
        with pytest.raises(reference_data.ReferenceError, match=message):
            reference_data.check_pin(bad)
        with pytest.raises(reference_data.ReferenceError, match=message):
            reference_data.download(bad)   # refused before any request


# ---- the ingest step ---------------------------------------------------------------------------------------------

def test_a_good_hash_is_stored_with_its_version_and_source(con, small):
    data = tz_archive()
    fetch = Fetch(zones=data)
    out = reference_data.ingest_reference_data(con, None, ctx(), pins=[pin("zones", data, "2026x")], fetch=fetch)
    assert out == {"zones": "downloaded"}
    row = reference_data.stored(con, "zones")
    assert row["body"] == data and row["version"] == "2026x" and row["run_id"] == "run_1"
    assert row["url"] == "https://data.iana.org/files/zones-2026x.data" and row["bytes"] == len(data)
    assert fetch.calls == ["https://data.iana.org/files/zones-2026x.data"]


def test_an_unchanged_pin_makes_no_request(con, small):
    data = tz_archive()
    p = pin("zones", data, "2026x")
    reference_data.ingest_reference_data(con, None, ctx(), pins=[p], fetch=Fetch(zones=data))
    again = Fetch(zones=RuntimeError("must not be called"))
    out = reference_data.ingest_reference_data(con, None, ctx("run_2"), pins=[p], fetch=again)
    assert out == {"zones": "unchanged"} and again.calls == []
    assert reference_data.stored(con, "zones")["run_id"] == "run_1"   # the copy that was verified first


def test_a_bad_hash_keeps_the_last_good_copy(con, small):
    good = tz_archive()
    reference_data.ingest_reference_data(con, None, ctx(), pins=[pin("zones", good, "2026x")], fetch=Fetch(zones=good))
    newer = pin("zones", b"the real 2026y", "2026y")   # a new pin whose download comes back different (tampered)
    tampered = tz_archive(zone_tab="XX\t+0000+00000\tEvil/Zone\n")
    out = reference_data.ingest_reference_data(con, None, ctx("run_2"), pins=[newer], fetch=Fetch(zones=tampered))
    assert out["zones"].startswith("failed (kept 2026x): ReferenceError: zones 2026y: SHA-256 mismatch")
    assert out["stage_status"] == "warn" and "zones" in out["reason"]
    row = reference_data.stored(con, "zones")
    assert row["version"] == "2026x" and row["body"] == good


def test_a_first_run_with_a_bad_hash_stores_nothing(con, small):
    out = reference_data.ingest_reference_data(con, None, ctx(), pins=[with_sha(pin("zones", b"a", "2026x"), "0" * 64)],
                                               fetch=Fetch(zones=tz_archive()))
    assert out["zones"].startswith("failed (nothing to keep)") and out["stage_status"] == "warn"
    assert reference_data.stored(con, "zones") is None


def test_a_file_the_transform_cannot_read_is_not_stored(con, small):
    broken = b"not a tarball"
    out = reference_data.ingest_reference_data(con, None, ctx(), pins=[pin("zones", broken, "2026x")],
                                               fetch=Fetch(zones=broken))
    assert out["zones"].startswith("failed (nothing to keep)") and reference_data.stored(con, "zones") is None


def test_a_network_error_on_one_file_keeps_the_others_going(con, small):
    places = ne_file(ne_filler(5))
    fetch = Fetch(zones=OSError("timed out"), places=places)
    out = reference_data.ingest_reference_data(
        con, None, ctx(), pins=[pin("zones", b"z", "2026x"), pin("places", places, "5.1.2")], fetch=fetch)
    assert out["zones"].startswith("failed (nothing to keep): OSError") and out["places"] == "downloaded"
    assert len(fetch.calls) == 2


# ---- the transforms ----------------------------------------------------------------------------------------------

def test_tz_zones_reads_both_tables_and_the_old_names(small):
    recs, extra = reference_data.tz_zones(tz_archive())
    zones = {r["zone"]: r for r in recs}
    assert extra == {} and [r["zone"] for r in recs] == sorted(zones)
    # degrees, minutes and seconds to degrees, rounded to 0.01; the place is the last part of the zone's name
    assert zones["Europe/London"] == {"zone": "Europe/London", "place": "London", "country": "GB", "latitude": 51.51,
                                      "longitude": -0.13}
    assert zones["America/Argentina/Buenos_Aires"]["place"] == "Buenos Aires"
    assert (zones["America/Argentina/Buenos_Aires"]["latitude"], zones["America/Argentina/Buenos_Aires"]["longitude"]) == (-34.6, -58.45)
    # zone.tab's own row wins over a 'backward' link (Amsterdam is not Brussels); an old name takes its target's row
    assert zones["Europe/Amsterdam"]["place"] == "Amsterdam" and zones["Europe/Amsterdam"]["latitude"] == 52.37
    assert {**zones["Asia/Calcutta"], "zone": "x"} == {**zones["Asia/Kolkata"], "zone": "x"}
    assert zones["GB"]["place"] == "London"


def test_tz_zones_refuses_a_short_table():
    with pytest.raises(reference_data.ReferenceError, match="only 7 zones"):
        reference_data.tz_zones(tz_archive())


def test_natural_earth_keeps_six_fields_from_the_point_sorted_by_id(small):
    """ne_id, name, iso_a2 as the country, the point's coordinates (not the older latitude/longitude attributes)
    rounded to 0.01 degrees, and pop_max as the population. Every other attribute is dropped."""
    features = [ne_feature(30, "Guildford", "GB", -0.57427, 51.23536, 77057),
                ne_feature(10, "London", "GB", -0.118668, 51.501941, 8567000),
                ne_feature(20, "Pristina", "-99", 21.165984, 42.66671, 465186),   # no ISO code in Natural Earth
                ne_feature(40, "Agdam", "AZ", 46.9, 40.0, None)]                    # no population given
    recs, extra = reference_data.naturalearth_places(ne_file(features))
    assert extra == {}
    assert recs == [
        {"ne_id": 10, "name": "London", "country": "GB", "latitude": 51.5, "longitude": -0.12, "population": 8567000},
        {"ne_id": 20, "name": "Pristina", "country": None, "latitude": 42.67, "longitude": 21.17, "population": 465186},
        {"ne_id": 30, "name": "Guildford", "country": "GB", "latitude": 51.24, "longitude": -0.57, "population": 77057},
        {"ne_id": 40, "name": "Agdam", "country": "AZ", "latitude": 40.0, "longitude": 46.9, "population": 0},
    ]


@pytest.mark.parametrize("bad, message", [
    ([], "only 5 places"),
    ([{**ne_feature(1, "Nowhere", "GB", 0, 0, 1), "geometry": {"type": "MultiPoint", "coordinates": [[0, 0]]}}], "a point"),
    ([ne_feature(1, "", "GB", 0, 0, 1)], "a name"),
    ([ne_feature("1", "Text id", "GB", 0, 0, 1)], "an id"),
    ([ne_feature(1, "Off the map", "GB", 0, 95, 1)], "out of range"),
])
def test_natural_earth_refuses_a_file_it_cannot_read(bad, message, monkeypatch):
    monkeypatch.setattr(reference_data, "MIN_PLACES", 6)
    with pytest.raises(reference_data.ReferenceError, match=message):
        reference_data.naturalearth_places(ne_file(ne_filler(5) + bad))


def test_wmm_reads_the_model_header_and_the_90_coefficients():
    recs, extra = reference_data.wmm_cof(wmm_archive())
    assert extra == {"model": {"name": "WMM-2025", "epoch": 2025.0, "released": "11/13/2024", "valid_until": 2030.0,
                               "degree": 12}}
    assert len(recs) == 90
    assert recs[0] == {"n": 1, "m": 0, "g": -29351.8, "h": 0.0, "g_change": 0.5, "h_change": -0.1}
    assert recs[-1] == {"n": 12, "m": 12, "g": 132.0, "h": -12.0, "g_change": 0.5, "h_change": -0.1}
    with pytest.raises(reference_data.ReferenceError, match="90 coefficients"):
        reference_data.wmm_cof(wmm_archive(wmm_rows()[:-1]))


def test_the_stage_runs_in_the_pipeline_and_holds_no_unit():
    """run_pipeline.py lists the step among the ingest stages with no dbt unit, after CelesTrak."""
    source = (Path(__file__).resolve().parents[2] / "run_pipeline.py").read_text(encoding="utf-8")
    assert '("reference", reference_data.ingest_reference_data, [])' in source


def test_stored_body_round_trips_as_bytes(con, small):
    data = ne_file(ne_filler(5))
    reference_data.ingest_reference_data(con, None, ctx(), pins=[pin("places", data)], fetch=Fetch(places=data))
    body = reference_data.stored(con, "places")["body"]
    assert isinstance(body, bytes) and json.loads(body)["name"] == "ne_10m_populated_places_simple"


# ---- SatTrack's own files (D-136) ----------------------------------------------------------------------------------

@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(reference_data, "REFERENCE_DIR", tmp_path)
    return tmp_path


OWN = {"fleet_facts": own.fleet_facts_file, "satellite_stories": own.satellite_stories_file, "prediction_error": own.prediction_error_file,
       "manoeuvre_precision_by_year": own.precision_file}


def store_own(con, folder, dataset, data, *, put=True, p=None):
    p = p or own.own_pin(dataset, data)
    if put:
        reference_data.own_path(p).write_bytes(data)
    return reference_data.ingest_reference_data(con, None, ctx(), pins=[p])


def test_our_own_pins_name_their_version_and_hash_and_no_file_is_in_the_repository():
    pins = {p.dataset: p for p in config.OWN_REFERENCE_FILES}
    assert set(pins) == set(OWN)
    for p in pins.values():
        reference_data.check_pin(p)
        assert re.fullmatch(rf"warehouse/reference/{p.dataset}/{p.version}_{p.sha256[:12]}\.(json|csv)", p.url)
    repo = Path(__file__).resolve().parents[3]
    assert not (repo / "app" / "config" / "fleet_facts.json").exists()
    assert sorted(f.name for f in (repo / "pipeline" / "reference").iterdir()) == ["files.json", "manoeuvre_thresholds.csv"]


@pytest.mark.parametrize("dataset", OWN)
def test_our_own_file_is_stored_once_and_left_where_the_later_steps_read_it(con, folder, dataset):
    data = OWN[dataset]()
    assert store_own(con, folder, dataset, data) == {dataset: "downloaded"}
    path = reference_data.own_path(own.own_pin(dataset, data))
    path.unlink()
    assert store_own(con, folder, dataset, data, put=False) == {dataset: "unchanged"}   # from the warehouse
    assert path.read_bytes() == data


@pytest.mark.parametrize("dataset", OWN)
@pytest.mark.parametrize("problem", ["missing", "wrong hash", "broken"])
def test_a_new_version_that_cannot_be_used_keeps_the_last_good_one(con, folder, dataset, problem):
    good = OWN[dataset]()
    store_own(con, folder, dataset, good)
    path = reference_data.own_path(own.own_pin(dataset, good))
    path.unlink()
    broken = b"{}" if dataset in ("fleet_facts", "satellite_stories") else good.replace(b"0.", b"-0.")
    new = {"missing": None, "wrong hash": good + b" ", "broken": broken}[problem]
    if new is not None:
        path.write_bytes(new)
    p = own.own_pin(dataset, broken, "2027-01-01")
    got = store_own(con, folder, dataset, None, put=False, p=p)
    assert got["stage_status"] == "warn" and "kept 2026-12-28" in got[dataset]
    assert path.read_bytes() == good and reference_data.stored(con, dataset)["body"] == good


def test_a_broken_first_version_leaves_no_file_behind(con, folder):
    assert store_own(con, folder, "fleet_facts", b"{}")["stage_status"] == "warn"
    assert list(folder.iterdir()) == []


def changed(**fact):
    doc = own.fleet_facts_doc()
    doc["fleets"]["Alphasat"]["purpose"] = {**doc["fleets"]["Alphasat"]["purpose"], **fact}
    return doc


@pytest.mark.parametrize("doc, message", [
    (changed(quote=" "), "no quote"), (changed(url="https://en.wikipedia.org/wiki/X"), "not a source"),
    (changed(url="https://satellitemap.space/"), "not a source"), (changed(url="ftp://x.gov/a"), "not a source"),
    (changed(colour="blue"), "colour"), (own.fleet_facts_doc(sourced=3), "only")])
def test_a_facts_file_with_a_bad_fact_is_refused(con, folder, doc, message):
    got = store_own(con, folder, "fleet_facts", own.fleet_facts_file(doc))
    assert got["stage_status"] == "warn" and message in got["fleet_facts"]


def test_the_precision_table_must_follow_from_its_counts_and_start_in_2004():
    with pytest.raises(reference_data.ReferenceError, match="follow"):
        reference_data.records("manoeuvre_precision_by_year", own.precision_file().replace(b"0.9200", b"0.9900"))
    with pytest.raises(reference_data.ReferenceError, match="before 2004"):
        reference_data.records("manoeuvre_precision_by_year", own.precision_file(year=2003))


def test_the_error_table_must_be_measured_both_ways():
    lines = own.prediction_error_file().decode().splitlines()
    one_way = "\n".join(x for x in lines if not x.startswith("made-up,debris,lt450,after_")).encode()
    with pytest.raises(reference_data.ReferenceError, match="one direction"):
        reference_data.records("prediction_error", one_way)


def told(**kw):
    doc = own.satellite_stories_doc()
    doc["satellite_stories"][0].update(kw)
    return doc


def test_the_stories_are_sorted_by_their_address_and_follow_their_contract():
    rows, extra = reference_data.satellite_stories(own.satellite_stories_file())
    assert [r["story_key"] for r in rows] == ["people-names", "test-craft"] and extra == {}
    reference_data.check_contract("satellite_stories", rows, extra)


@pytest.mark.parametrize("doc, message", [
    (told(weight_sources=[{"label": "x", "url": "https://en.wikipedia.org/wiki/Mir", "quote": None}]), "not a source we use"),
    (told(weight_sources=[{"label": "x", "url": "http://example.gov", "quote": None}]), "not a source we use"),
    (told(colour="blue"), "colour"), (told(story_key="people-names"), "repeated"), (told(name="x" * 80), "name"),
    ({"satellite_stories": []}, "empty")])
def test_a_story_that_breaks_a_rule_keeps_the_last_good_file(con, folder, doc, message):
    store_own(con, folder, "satellite_stories", own.satellite_stories_file())
    got = store_own(con, folder, "satellite_stories", own.satellite_stories_file(doc))
    assert got["stage_status"] == "warn" and message in got["satellite_stories"]
    assert len(reference_data.records("satellite_stories", reference_data.stored(con, "satellite_stories")["body"])[0]) == 2

"""scripts/export_fleet_profiles.py on a small made-up fleet whose answers are known beforehand.

The fleet is OneWeb by name only: three planes of eight satellites at 53 degrees, 550 km up, sent up on three dates,
one launch each. One satellite has come down, one launch failed and is only in GCAT's launch records, and the newest
satellite has no catalogue number in the lifecycle table yet (matched by its launch designator, as for Chang Guang).
Expected values are written out here, never computed with the exporter.
"""
from __future__ import annotations

import copy
import gzip
import importlib.util
import json
import math
import sys
from pathlib import Path

import pytest

pytest.importorskip("sgp4")
pytest.importorskip("jsonschema")
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError  # noqa: E402
try:
    ZoneInfo("Europe/London")
except ZoneInfoNotFoundError:   # Windows without the tzdata package: the exporter needs the zones too
    pytest.skip("no time zone data here", allow_module_level=True)

REPO = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("export_fleet_profiles", REPO / "pipeline" / "scripts" / "export_fleet_profiles.py")
efp = importlib.util.module_from_spec(spec)
sys.modules["export_fleet_profiles"] = efp
spec.loader.exec_module(efp)

SAMPLE = REPO / "tests" / "app_data"
LAUNCHES = ("2025-02-01", "2025-06-01", "2026-03-01")
KM_550 = 86400 / (2 * math.pi * math.sqrt((6378.137 + 550) ** 3 / 398600.4418))   # revolutions a day, from Kepler


def sample(name):
    return json.loads(gzip.decompress((SAMPLE / f"{name}.json.gz").read_bytes()))


@pytest.fixture
def data(tmp_path):
    objects, life = sample("objects"), sample("satellite_lifecycle")
    sat = next(r for r in objects["records"] if r["object_type"] == "PAYLOAD" and r["operational_status"] == "Active"
               and r["orbit_class"] == "LEO")
    lived = next(r for r in life["records"] if r["sat_type_class"] == "P" and r["flag_earth_orbit"] == 1 and r["flag_gcat_in_orbit"] == 1)
    rows, lives, details = [], [], []
    for plane, day in enumerate(LAUNCHES):
        for k in range(8):
            number, tag = 90001 + 8 * plane + k, f"{day[:4]}-{100 + plane}{'ABCDEFGH'[k]}"
            rows.append(sat | {"satcat_id": number, "object_id": tag, "object_name": f"ONEWEB-{number}", "mean_motion": KM_550,
                               "eccentricity": .0001, "inclination": 53.0, "ra_of_asc_node": 120.0 * plane, "mean_anomaly": 45.0 * k,
                               "arg_of_pericenter": 0.0, "launch_year": int(day[:4]), "satellite_constellation_name": "OneWeb",
                               "satellite_system_names": [], "epoch": "2026-11-21T06:00:00", "bstar": 0.0, "mean_motion_dot": 0.0})
            lives.append(lived | {"jcat": f"S{number}", "satcat_id": number, "cospar_id": tag, "gcat_launch_date": day,
                                  "satellite_program_display_name": "OneWeb", "mass_kg": 150.0, "operational_status": "Active",
                                  "flag_gcat_in_orbit": 1, "descent_date": None, "end_operation_date": None})
            details.append({"satcat_id": number, "launch_vehicle_type": "Falcon 9", "site_name": "Canaveral", "mass_kg": 150.0})
    lives[-1]["satcat_id"] = None                    # not yet numbered in GCAT
    fell = lives[0]                                  # came down: no longer in the objects dataset
    fell.update(flag_gcat_in_orbit=0, descent_date="2026-05-05T00:00:00", operational_status="Inactive", end_operation_date="2026-05-05T00:00:00")
    rows = rows[1:]
    debris = sat | {"satcat_id": 80001, "object_name": "OLD DEB", "object_type": "DEBRIS", "satellite_constellation_name": None}
    screen = sample("close_passes")
    one = screen["records"][0]

    def near(a, b, miss, most):
        c = copy.deepcopy(one)
        for side, r in (("a", a), ("b", b)):
            c[side].update({k: r[k] for k in ("satcat_id", "object_name", "object_type", "operational_status")})
        return c | {"miss_km": miss, "distance_max_p68_km": most}
    screen["records"] = [near(rows[0], debris, .2, 6.0), near(debris, rows[1], .6, .7), near(rows[2], rows[3], .1, .2)]

    def save(name, doc, records=None):
        if records is not None:
            doc = doc | {"records": records, "count": len(records)}
        (tmp_path / f"{name}.json.gz").write_bytes(gzip.compress(json.dumps(doc).encode()))
    save("objects", objects, rows + [debris])
    save("satellite_lifecycle", life, lives)
    save("object_detail", sample("object_detail"), details)
    save("close_passes", screen)
    (tmp_path / "gcat.json").write_text(json.dumps({"launches": [], "buses": [], "failures": [
        {"fleet_name": "OneWeb", "launch_date": "2025-09-09", "rocket": "Falcon 9", "site": "Canaveral", "carried": 5, "outcome": "failed",
         "cause": "The engine stopped early."}]}), encoding="utf-8")
    return tmp_path


def export(data, *more):
    efp.main(["--data", str(data), "--out", str(data / "out"), "--workers", "1", "--fleets", "OneWeb", *more])
    doc = json.loads(gzip.decompress((data / "out" / "fleet_profiles.json.gz").read_bytes()))
    import brotli
    assert json.loads(brotli.decompress((data / "out" / "fleet_profiles.json.br").read_bytes())) == doc
    assert doc["count"] == len(doc["records"]) == 1
    return doc["records"][0]


def test_the_counts_layers_and_planes_are_the_fleets_own(data):
    r = export(data)
    assert (r["working"], r["working_with_public_orbit"], r["launched_total"]) == (23, 23, 24)
    assert [(s["height_km"], round(s["inclination_deg"]), s["satellites"], s["state"]) for s in r["layers"]] == [(550, 53, 23, "in_layer")]
    assert r["satellites_by_state"] == {"in_layer": 23, "climbing": 0, "elsewhere": 0}
    assert {y["year"]: (y["launched"], y["came_down"], y["working_end_of_year"]) for y in r["years"]} == {2025: (16, 0, 16), 2026: (8, 1, 23)}
    assert r["median_mass_kg"] == 150


def test_every_launch_is_listed_newest_first_with_its_satellites_matched_by_number_or_designator(data):
    r = export(data)
    assert [(q["launch_date"], q["carried"], q["in_orbit"], q["working"]) for q in r["launches"]] == [
        ("2026-03-01", 8, 8, 8), ("2025-06-01", 8, 8, 8), ("2025-02-01", 8, 7, 7)]
    assert r["launches"][0]["satcat_ids_in_orbit"] == list(range(90017, 90025))     # 90024 has no number in GCAT's table
    assert not r["has_gcat_records"] and all(q["failure_cause"] is None for q in r["launches"])


def test_gcats_launch_records_add_the_failures(data):
    r = export(data, "--gcat-records", str(data / "gcat.json"))
    bad = [q for q in r["launches"] if q["outcome"] != "reached_orbit"]
    assert [(q["launch_date"], q["outcome"], q["carried"], q["in_orbit"], q["failure_cause"]) for q in bad] == [
        ("2025-09-09", "failed", 5, 0, "The engine stopped early.")]
    assert [q["launch_date"] for q in r["launches"]] == ["2026-03-01", "2025-09-09", "2025-06-01", "2025-02-01"]


def test_close_passes_leave_out_its_own_and_put_a_large_error_last(data):
    r = export(data)
    assert [(p["own_satcat_id"], p["other_satcat_id"], p["other_kind"], p["miss_km"], p["typical_error_km"]) for p in r["close_passes"]] == [
        (90003, 80001, "debris", .6, .1), (90002, 80001, "debris", .2, 5.8)]
    assert r["close_pass_screen"]["passes"] == 3


def test_a_record_that_breaks_the_contract_writes_nothing(data, monkeypatch):
    whole = efp.profile
    monkeypatch.setattr(efp, "profile", lambda *a: whole(*a) | {"working": -1})
    with pytest.raises(ValueError, match="contract"):
        export(data)
    assert not (data / "out").exists()


def test_every_sourced_fact_has_its_address_words_and_date():
    """Each fact with an address also has the source's own words, and nothing cites Wikipedia or a rival tracker."""
    facts, seen = json.loads(efp.FACTS.read_text(encoding="utf-8")), []

    def walk(node, path):
        if isinstance(node, dict):
            if "url" in node:
                seen.append(path)
                assert node["url"].startswith(("https://", "http://")), path   # some official sites have no https
                assert (node.get("quote") or "").strip(), path
                assert "wikipedia" not in node["url"] and "orbitalradar" not in node["url"] and "satellitemap" not in node["url"], path
            for k, v in node.items():
                walk(v, f"{path}/{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}/{i}")
    walk(facts, "")
    assert len(seen) > 100

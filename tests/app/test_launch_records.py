"""Past launches on Events > Upcoming launches (app/core/launch_records.py, D-135): every rocket's record, every failure, and
/data/launch_records.json. Expected totals are worked out here from the sample (tests/app_data/launches_past.json.gz: every
failure since 1957 and every launch from 2022) with plain Python; the rules are checked on made-up launches."""
import gzip
import json
from collections import Counter
from datetime import datetime

import jsonschema
import pytest

from _support import APP_DATA_DIR, REPO_ROOT
from app.core import launch_records as past


@pytest.fixture(scope="module")
def rows():
    return json.loads(gzip.decompress((APP_DATA_DIR / "launches_past.json.gz").read_bytes()))["records"]


@pytest.fixture(scope="module")
def held():
    from app.core.state import get_app_data
    return get_app_data()["data"]["launch_records"]


@pytest.fixture(scope="module")
def doc(client):
    from app.core.viewer import launch_records_url
    got = client.get(launch_records_url(), headers={"Accept-Encoding": "gzip"})
    assert got.status_code == 200 and "immutable" in got.headers["Cache-Control"]
    return json.loads(gzip.decompress(got.data))


def launch(tag, when, outcome="Success", **kw):
    base = {"launch_tag": tag, "launch_datetime": when, "launch_vehicle_type": "Rocket 1", "launch_vehicle_generic_name": None,
            "launch_vehicle_family": "R", "launch_vehicle_length_m": 40.0, "launch_vehicle_diameter_m": 3.0, "launch_vehicle_min_stage": 1,
            "launch_vehicle_max_stage": 2, "launch_flight_name": None, "launch_mission_name": None, "launch_site_name": "Pad", "launch_site_country": "Kenya",
            "launch_site_latitude": 1.0, "launch_site_longitude": 2.0, "launch_agency_name": "Maker", "launch_outcome": outcome,
            "launch_success_fraction": 0.0 if outcome == "Failure" else 1.0, "launch_failure_type": None, "launch_failure_meaning": None,
            "launch_failure_stage": None, "launch_failure_burn": None, "flag_failure_cause_uncertain": 0, "insertion_apogee_km": None,
            "insertion_apogee_flag": None, "launch_notes": None, "payload_count": 1, "payload_constellation_name": None, "payload_owner_name": None,
            "payloads": [] if outcome in ("Failure", "Pad explosion") else None}
    return {**base, **kw}


def made(*launches):
    return past.load({"records": list(launches), "generated_at": None, "run_id": None, "attribution": ["GCAT"]})


# ---- the file the browser reads ------------------------------------------------------------------------------------

def test_the_file_matches_its_contract_and_is_never_listed_as_a_dataset(client, doc):
    jsonschema.validate(doc, json.loads((REPO_ROOT / "app" / "contracts" / "launch_records.schema.json").read_text(encoding="utf-8")))
    assert client.get("/data/v1/launch_records/latest.json").status_code == 404
    assert client.get("/data/launch_records.json?v=0000000000000000").status_code != 200 or "immutable" not in client.get(
        "/data/launch_records.json?v=0000000000000000").headers["Cache-Control"]


def test_every_flight_and_failure_of_the_sample_is_counted(rows, doc, held):
    flown = [r for r in rows if not r["launch_outcome"].startswith("Pad")]
    failed = [r for r in flown if r["launch_outcome"] == "Failure"]
    assert sum(y["launches"] for y in doc["years"]) == len(flown) and sum(y["failures"] for y in doc["years"]) == len(failed)
    listed = [r["launch_tag"] for r in rows if r["launch_outcome"] in ("Failure", "Pad explosion")]
    assert sorted(f["launch_tag"] for f in doc["failures"]) == sorted(listed)
    assert [f["launch_date"] for f in doc["failures"]] == sorted(f["launch_date"] for f in doc["failures"])
    c = held.failure_counts()
    assert (c["failed"], c["launches"], c["all"]) == (len(failed), len(flown), len(listed))
    assert c["wrong"] == sum(r["launch_success_fraction"] > 0 for r in failed)
    assert c["space"] == sum(r["launch_success_fraction"] == 0 and (r["insertion_apogee_km"] or 0) >= 100 for r in failed)
    this = max(r["launch_datetime"] for r in flown)[:4]
    assert held.years[int(this)][0] == sum(r["launch_datetime"][:4] == this for r in flown)
    assert held.busiest()[1] == Counter(r["launch_agency_name"] for r in flown if r["launch_datetime"][:4] == this).most_common(1)[0][1]


def test_every_flight_of_a_rocket_is_in_the_file_and_not_kept_in_memory(rows, doc, held):
    by_tag = {r["launch_tag"]: r for r in rows}
    for v in doc["rockets"]:
        assert [f["flight_number"] for f in v["launches"]] == list(range(1, v["flights"] + 1))
        assert [f["launch_tag"] for f in v["launches"] if f["outcome"] == "Failure"] == [f["launch_tag"] for f in v["failed_flights"]]
        for f in v["launches"]:
            r = by_tag[f["launch_tag"]]
            assert (f["outcome"], f["payload_count"], f["site"]) == (r["launch_outcome"], r["payload_count"] or 0, r["launch_site_name"])
            assert (f["success_fraction"] is not None) == (f["outcome"] == "Partial success")
    assert not any("launches" in v for v in held.rockets)


def test_what_a_flight_says():
    got = json.loads(gzip.decompress(made(
        launch("2026-1", "2026-01-01T10:20:30", launch_datetime_precision="second", launch_flight_name="Starlink-1", launch_mission_name="Starlink Group 1-1",
               payload_count=20, payload_constellation_name="Starlink", payload_owner_name="SpaceX/Seattle"),
        launch("2026-2", "2026-01-02T00:00:00", launch_datetime_precision="day", launch_flight_name="Rideshare", launch_mission_name="Rideshare",
               payload_count=50, payload_owner_name="First Listed"),
        launch("2026-3", "2026-01-03T00:00:00", "Partial success", launch_success_fraction=.75, launch_failure_stage=2,
               launch_failure_meaning="Failure of stage n to restart for burn 2 or later")).body["gzip"]))["rockets"][0]["launches"]
    a, b, c = got
    assert (a["launch_time"], a["name"], a["other_name"], a["fleet"], a["owner"]) == ("10:20", "Starlink-1", "Starlink Group 1-1", "Starlink", "SpaceX")
    assert (b["launch_time"], b["name"], b["other_name"], b["owner"]) == (None, "Rideshare", None, None)   # a shared launch has many owners
    assert (c["cause"], c["success_fraction"]) == ("Failure of stage 2 to restart for burn 2 or later.", .75)


def test_falcon_9s_record_is_the_samples(rows, doc):
    mine = sorted((r for r in rows if r["launch_vehicle_type"] == "Falcon 9"), key=lambda r: r["launch_datetime"])
    v = next(v for v in doc["rockets"] if v["rocket"] == "Falcon 9")
    bad = [i for i, r in enumerate((r for r in mine if not r["launch_outcome"].startswith("Pad")), 1) if r["launch_outcome"] == "Failure"]
    assert [f["flight_number"] for f in v["failed_flights"]] == bad and v["failures"] == len(bad)
    assert v["flights"] == sum(not r["launch_outcome"].startswith("Pad") for r in mine) and v["last_flight"] == mine[-1]["launch_datetime"][:10]


def test_no_words_are_missing(doc):
    for f in doc["failures"]:
        assert f["cause"].endswith(".") and f["lost"] and f["afterwards"].endswith(".") and "None" not in f["cause"] + f["lost"] + f["afterwards"], f
        assert not {"stage n", "burn m"} & {" ".join(w) for w in zip(f["cause"].split(), f["cause"].rstrip(".").split()[1:])}
        assert 0 <= f["group"] < len(doc["groups"])
    challenger = next(f for f in doc["failures"] if f["launch_tag"] == "1986-F01")
    assert challenger["lost"] == "Space Shuttle Challenger" and challenger["said"] == "All seven people aboard died."


# ---- the rules -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("meaning,stage,burn,said", [
    ("Failure of stage n to restart for burn m (m=2 or more)", 2, 2, "Failure of stage 2 to restart for burn 2."),
    ("Separation failure or bad separation between stage n and stage n+1", 1, None, "Separation failure or bad separation between stage 1 and stage 2."),
    ("Failure in stage n", 0, None, "Failure in a strap-on booster."),
    ("Failure in stage n", None, None, "Failure in a stage."),
    ("Failure, details unknown", None, None, None), (None, None, None, None)])
def test_causes_are_gcats_words_with_the_stage_put_in(meaning, stage, burn, said):
    assert past.cause(meaning, stage, burn) == said


@pytest.mark.parametrize("kind,name", [("SnP", "Engines"), ("SnPm", "Engines"), ("SnG", "Steering"), ("SnS", "Parts that didn’t separate"), ("FF", "Parts that didn’t separate"),
                                       ("PE", "On the pad"), ("AD", "Something else"), ("Sn", "Not known"), (None, "Not known"), ("ZZ", "Not known")])
def test_each_failure_type_has_a_group_and_a_new_one_is_not_known(kind, name):
    assert past.GROUPS[past.group(kind)] == name


@pytest.mark.parametrize("names,flight,said", [
    ([f"Kuiper LV01-{i:02d}" for i in range(1, 41)], None, "40 Kuiper satellites"), (["Explorer 2"], None, "Explorer 2"),
    (["Tatara-1R", "Ten-Koh"], None, "Tatara-1R and 1 other"), (["Lilac", "Ray", "Box"], None, "Lilac and 2 others"),
    ([], "Demo-1?", "Demo-1"), ([], "Unknown", "No satellite listed"), ([], None, "No satellite listed")])
def test_what_was_lost_is_named(names, flight, said):
    assert past.lost_words("2099-F01", names, flight) == said


def test_a_pad_explosion_is_listed_but_is_not_a_flight_and_a_partial_success_is_not_a_failure():
    r = made(launch("a", "2026-01-01T00:00:00"), launch("b", "2026-02-01T00:00:00", "Pad explosion", launch_failure_type="PE"),
             launch("c", "2026-03-01T00:00:00", "Partial success", launch_success_fraction=0.75), launch("d", "2026-04-01T00:00:00", "Pad abort"),
             launch("e", "2026-05-01T00:00:00", "Failure"))
    assert [(v["flights"], v["failures"]) for v in r.rockets] == [(3, 1)] and [f["ended"] for f in r.failures] == ["pad", "never reached orbit"]
    assert r.failures[0]["afterwards"] == "This kind of rocket flew again 28 days later."
    assert r.failures[1]["afterwards"] == "This kind of rocket hasn’t flown since." and r.failures[1]["flight_number"] == 3


def test_a_long_good_record_ranks_above_a_short_one_and_new_rockets_come_apart():
    def many(name, n, bad=0):
        return [launch(f"{name}{i}", datetime(2026, 1 + i % 12, 1 + i % 28).isoformat(), "Failure" if i < bad else "Success", launch_vehicle_type=name,
                       launch_vehicle_family=name) for i in range(n)]
    r = made(*many("Short", 20), *many("Long", 200), *many("Poor", 40, 10), *many("New", 19), *many("Newer", 3),
             *[launch("old", "2020-01-01T00:00:00", launch_vehicle_type="Retired", launch_vehicle_family="Old")])
    assert [v["rocket"] for v in r.rockets] == ["Long", "Short", "Poor", "New", "Newer"] and [v["rank"] for v in r.rockets] == [1, 2, 3, 4, 5]


@pytest.mark.parametrize("ll2,gcat", [("Falcon 9 Block 5", "Falcon 9"), ("Long March 12", "Chang Zheng 12"), ("H3-30", "H3-30S"), ("Vikram-I", "Vikram-1"),
                                      ("Launch Vehicle Mark-3 (GSLV Mk III)", "LVM3"), ("Kii-based Advanced & Instant ROcket System", "Kairos"),
                                      ("Soyuz 2.1b Fregat", "Soyuz-2-1B"), ("Ariane 6", "Ariane 62"), ("Vulcan", "Vulcan Centaur VC6L"), ("Nova", None),
                                      ("Long March 1", "Chang Zheng 1"), ("Smart Dragon 3", None)])
def test_a_planned_rocket_finds_its_record_by_rule(ll2, gcat):
    names = ["Falcon 9", "Falcon Heavy", "Chang Zheng 12", "Chang Zheng 12A", "Chang Zheng 1", "H3-30S", "Vikram-1", "LVM3", "Kairos", "Soyuz-2-1B", "Soyuz-2-1A",
             "Ariane 62", "Vulcan Centaur VC6L"]
    r = made(*[launch(str(i), f"2026-01-{i + 1:02d}T00:00:00", launch_vehicle_type=n, launch_vehicle_family=n) for i, n in enumerate(names)])
    found = r.rocket_of(ll2)
    assert (found["types"][0] if found else None) == gcat


def test_satellites_aboard_are_estimated_only_for_a_fleets_regular_batches():
    def flight(i, n, **kw):
        return launch(str(i), f"2026-{i:02d}-01T00:00:00", payload_count=n, **{"payload_constellation_name": "Hulianwang", "payload_owner_name": "China SatNet", **kw})
    planned = {"rocket": "Rocket 1", "mission": "SatNet LEO Group 5", "lat": 1.1, "lon": 2.1, "purpose": "Communications"}
    r = made(*[flight(i, n) for i, n in enumerate((9, 10, 9, 9), 1)])
    assert r.batch(planned) == {"fleet": "Hulianwang", "usual": 9, "low": 9, "high": 10, "flights": 4, "working": None}
    for change in ({"purpose": "Government/Top Secret"}, {"lat": 40.0}, {"lat": None}, {"mission": "Other"}, {"mission": None}, {"rocket": "Nova"}):
        assert r.batch({**planned, **change}) is None, change
    assert made(*[flight(i, 9) for i in (1, 2)]).batch(planned) is None                         # too few to say
    assert made(*[flight(i, 1) for i in (1, 2, 3, 4)]).batch(planned) is None                   # one at a time: not a batch
    assert made(*[flight(i, 9, launch_vehicle_type="Other", launch_vehicle_family="O") for i in (1, 2, 3, 4)], launch("x", "2026-05-01T00:00:00")).batch(planned) is None


def test_without_the_dataset_there_are_no_records():
    assert past.load(None) is None and past.load({"records": []}) is None

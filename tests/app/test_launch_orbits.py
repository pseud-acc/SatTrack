"""Where a launch is likely heading (D-130): app/core/launch_orbits.py's rules, on made-up launches."""
from datetime import datetime

import pytest

from app.core import launch_orbits as O
from app.core.launches import path_words

AT = datetime(2027, 3, 1)
CAPE, VAFB = (28.5, -80.6), (34.6, -120.6)


def flown(day="2027-01-10", at=CAPE, rocket="Falcon", fleet=None, height=500, tilt=53.0, kind="LEO"):
    return {"day": day, "lat": at[0], "lon": at[1], "rocket": rocket, "fleet": fleet, "class": kind, "height": height, "tilt": tilt}


def planned(mission="Demo", rocket="Falcon 9 Block 5", at=CAPE, orbit="LEO", purpose="Communications", country="US"):
    return {"ll2_pad_latitude": at[0], "ll2_pad_longitude": at[1], "ll2_mission_type": purpose, "ll2_orbit_code": orbit,
            "ll2_mission_name": mission, "ll2_rocket_full_name": rocket, "ll2_country_code": country}


def guess(rec, past, homes=None):
    return O.estimate(rec, past, homes or {}, AT)


def test_a_fleets_own_flights_come_first_and_only_the_last_ten():
    past = [flown(day=f"2026-05-{i:02d}", fleet="Starlink", height=900) for i in range(1, 11)]
    past += [flown(day=f"2027-01-{i:02d}", fleet="Starlink", height=480) for i in range(1, 11)] + [flown(height=700)] * 5
    e = guess(planned("Starlink Group 15-19"), past)
    assert (e["kind"], e["height"], e["n"], e["fleet"]) == ("one", 480, 10, "Starlink") and e["orbits"] == [[53.0, 480]]


def test_then_the_same_rocket_then_any_rocket_from_the_site():
    past = [flown(height=500)] * 3 + [flown(rocket="Atlas", height=900)] * 5 + [flown(fleet="Starlink", height=300)] * 9
    assert guess(planned(), past)["height"] == 500
    assert guess(planned(rocket="Vulcan"), past)["height"] == 900   # none of its own: every rocket, fleets left out


def test_flights_that_disagree_are_all_shown():
    e = guess(planned(), [flown(height=h) for h in (400, 500, 900, 1200)])
    assert e["kind"] == "many" and len(e["orbits"]) == 4 and (e["low"], e["high"]) == (400, 1200)


@pytest.mark.parametrize("past", [
    [flown()] * 2,                             # too few
    [flown(day="2026-02-20")] * 9,             # more than a year ago
    [flown(at=VAFB)] * 9,                      # another site
    [flown(fleet="Starlink")] * 9])            # only another fleet's
def test_too_little_to_go_on_gives_no_path(past):
    assert guess(planned(), past) is None


@pytest.mark.parametrize("purpose", ["Human Exploration", "Tourism", "Test Flight", "Lunar Exploration", "Robotic Exploration",
                                     "Planetary Science", "Mission Extension"])
def test_crewed_test_and_moon_flights_are_never_estimated(purpose):
    assert guess(planned(purpose=purpose), [flown()] * 9) is None
    assert guess(planned(purpose=purpose, orbit="SSO"), [flown()] * 9) is None
    first, why = path_words({"estimate": None, "orbit_code": "LEO", "orbit": "Low Earth Orbit", "purpose": purpose, "lat": 1.0, "lon": 1.0})
    assert first == "No path drawn." and "too few similar rockets" not in why   # the reason is what it is, not too few flights


def test_a_polar_launch_uses_only_polar_flights_else_a_typical_orbit():
    polar = [flown(tilt=97.5, height=520)] * 3
    assert guess(planned(orbit="SSO"), polar + [flown()] * 9)["orbits"] == [[97.5, 520]]
    assert guess(planned(orbit="SSO"), [flown()] * 9) == {"kind": "typical", "orbits": [[97.8, 600]]}


def test_the_typical_polar_orbit_keeps_pace_with_the_sun():
    """An orbit is Sun-synchronous when the Earth's bulge turns it 360 degrees a year: worked out here from J2."""
    from math import cos, pi, radians, sqrt
    tilt, high = O.TYPICAL["SSO"]
    a = 6378.137 + high
    turn = -1.5 * sqrt(398600.4418 / a ** 3) * 1.08263e-3 * (6378.137 / a) ** 2 * cos(radians(tilt))
    assert turn * 86400 * 180 / pi == pytest.approx(360 / 365.2422, rel=0.02)


def test_supply_flights_take_the_stations_own_orbit():
    homes = {O.ISS: (51.63, 419.6), 48274: (41.47, 385.2)}
    us, cn = guess(planned(purpose="Resupply"), [], homes), guess(planned(purpose="Resupply", country="CN"), [], homes)
    assert us["orbits"] == [[51.6, 420]] and us["station"] == "the International Space Station"
    assert cn["orbits"] == [[41.5, 385]] and cn["station"] == "Tiangong"
    assert guess(planned(purpose="Resupply"), [], {}) is None


def test_high_launches_show_the_ring_and_other_high_orbits_nothing():
    assert guess(planned(orbit="GTO"), [])["kind"] == guess(planned(orbit="Direct-GEO"), [])["kind"] == "ring" and guess(planned(orbit="GEO"), [])["kind"] == "ring"
    assert guess(planned(orbit="MEO"), [flown()] * 9) is None


def test_no_pad_position_no_estimate():
    assert guess({**planned(orbit="GTO"), "ll2_pad_latitude": None}, []) is None


def test_past_launches_are_one_a_launch_payloads_only():
    objects = [{"satcat_id": i, "object_id": f"2027-001{c}", "object_type": kind, "orbital_period": 94.6, "inclination": 53.0,
                "launch_vehicle_brand": "Falcon", "satellite_constellation_name": "Starlink", "orbit_class": "LEO"}
               for i, c, kind in ((1, "A", "PAYLOAD"), (2, "B", "PAYLOAD"), (3, "C", "DEBRIS"))]
    details = [{"satcat_id": i, "launch_datetime": "2027-01-02T03:04:05", "site_latitude": 28.5, "site_longitude": -80.6} for i in (1, 2, 3)]
    out = O.past_launches(objects, details)
    assert len(out) == 1 and out[0]["day"] == "2027-01-02" and out[0]["height"] == pytest.approx(500, abs=10)
    assert O.past_launches(objects, None) == []


def test_which_way_a_launch_sets_off():
    assert O.south(*VAFB) and not O.south(*CAPE) and O.south(33.5, 135.9)
    assert O.south(*CAPE, 97.8) and not O.south(5.2, -52.8, 97.8) and not O.south(69.1, 15.6, 97.8)

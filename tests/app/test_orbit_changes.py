"""Events > Orbit changes (design rounds 23-24): the two pages, their routes, the menu entry and the cross-links.

The pages exist only while SATTRACK_ORBIT_CHANGES is "1" (held back until they ship, like their data routes). The
session's app starts without the flag, so the tests here put the pages into its drawn views by hand (monkeypatch)
and check what the server does with them; app/core/orbit_changes.py is also called directly with and without the flag.
"""
import re

import pytest

from app.core import orbit_changes
from app.core.state import get_app_data


@pytest.fixture
def pages_on(monkeypatch):
    """The flag on and both pages in the running app's drawn views, for one test."""
    monkeypatch.setenv("SATTRACK_ORBIT_CHANGES", "1")
    drawn = get_app_data()["data"]["explore_html"]
    for view, text in orbit_changes.pages().items():
        monkeypatch.setitem(drawn, view, text)
    return drawn


def test_held_back_without_the_flag(monkeypatch, client):
    monkeypatch.delenv("SATTRACK_ORBIT_CHANGES", raising=False)
    assert orbit_changes.pages() == {}
    assert orbit_changes.page_recent() is None and orbit_changes.page_history() is None
    from app.layouts.layout_navbar import orbit_change_links
    assert orbit_change_links() == []
    assert client.get("/explore/fragment/orbit-changes").status_code == 404
    assert client.get("/explore/fragment/orbit-history").status_code == 404
    # the close-pass card has no orbit-history links while the page doesn't exist
    cp = client.get("/explore/fragment/close-passes")
    if cp.status_code == 200:
        assert 'data-oh="1"' not in cp.get_data(as_text=True)


def test_with_the_flag_both_pages_exist(monkeypatch):
    monkeypatch.setenv("SATTRACK_ORBIT_CHANGES", "1")
    assert set(orbit_changes.pages()) == {"orbit-changes", "orbit-history"}


def test_the_recent_page_gets_cesium_and_satellite_js(client, pages_on):
    r = client.get("/explore/fragment/orbit-changes")
    assert r.status_code == 200
    text = r.get_data(as_text=True)
    assert 'data-cesium=""' not in text and re.search(r'data-cesium="/static/vendor/cesium-[^"]+/"', text)
    assert 'data-satjs=""' not in text and re.search(r'data-satjs="/static/vendor/satellite\.js-[^"]+/"', text)
    assert 'data-oc-view="recent"' in text
    assert '<a href="/events">Events</a> <span>/</span> Orbit changes' in text


def test_the_history_page_and_its_address_per_satellite(client, pages_on):
    text = client.get("/explore/fragment/orbit-history").get_data(as_text=True)
    assert 'data-oc-view="history"' in text
    from app.layouts.layout_pages import create_events_layout, create_explore_layout
    for key in ("orbit-history", "orbit-history/25544"):
        page = create_events_layout(key)
        assert getattr(page, "data-st-fragment") == "/explore/fragment/orbit-history"
    # a number that isn't one doesn't open the history page
    assert getattr(create_events_layout("orbit-history/abc"), "data-st-fragment", None) != "/explore/fragment/orbit-history"
    # Events pages live under /events/ (owner, 19 Dec 2026): the pages have no /explore/ address at all
    for key in ("orbit-changes", "orbit-history", "orbit-history/25544"):
        assert getattr(create_explore_layout(key), "data-st-fragment", None) == "/explore/fragment/summary"


def test_both_tabs_link_to_each_other(client, pages_on):
    for view, on in (("orbit-changes", "Recent manoeuvres"), ("orbit-history", "Orbit history")):
        text = client.get(f"/explore/fragment/{view}").get_data(as_text=True)
        tabs = dict(re.findall(r'<a class="x-oc-tab" href="([^"]+)"[^>]*>([^<]+)</a>', text))
        assert tabs == {"/events/orbit-changes": "Recent manoeuvres", "/events/orbit-history": "Orbit history"}
        assert re.search(rf'aria-selected="true" aria-current="page">{on}<', text)


def test_the_about_section_cites_its_sources_and_states_the_gaps(client, pages_on):
    text = client.get("/explore/fragment/orbit-changes").get_data(as_text=True)
    assert "How satellites manoeuvre" in text
    for url in ("https://www.nasa.gov/smallsat-institute/sst-soa/in-space_propulsion/",
                "https://www.esa.int/Enabling_Support/Space_Engineering_Technology/What_is_Electric_propulsion",
                "https://starlink.com/technology",
                "https://starlink.com/public-files/space_station_conjunction_avoidance.pdf",
                "https://www.nasa.gov/blogs/spacestation/2025/04/30/station-maneuvers-to-avoid-orbital-debris/"):
        assert f'href="{url}"' in text
    assert "not of the burn itself" in text                       # the trail pictures the change (owner, 17 Dec)
    assert "Slow, continuous raising" in text and "mostly not detected" in text
    assert "Geostationary and medium-orbit satellites are not shown yet" in text
    assert "90% precision" in text
    assert "USSPACECOM via Space-Track.org" in text
    assert "must not be used for conjunction (collision) assessment" in text
    assert 'class="x-srcline x-oc-extra" hidden' in text           # the 2026 SatChecker credit, filled from the data


def test_the_about_section_states_the_gradual_change_rule_the_page_uses(client, pages_on):
    """Gradual climbs and descents (owner's pick, 19 Dec 2026; D-107): About states the rule in words, and the words
    match the named constants in static/viewer/orbit_changes.js, so the two can't drift apart."""
    from _support import REPO_ROOT
    js = (REPO_ROOT / "static" / "viewer" / "orbit_changes.js").read_text(encoding="utf-8")
    const = {k: float(v) for k, v in re.findall(r"const (GRADUAL_[A-Z_]+) = ([\d.]+);", js)}
    assert const == {"GRADUAL_WINDOW_DAYS": 3, "GRADUAL_RATE_KM_DAY": 0.5, "GRADUAL_JOIN_GAP_DAYS": 3,
                     "GRADUAL_MIN_DAYS": 5, "GRADUAL_MIN_KM": 10, "GRADUAL_MERGE_GAP_DAYS": 8}
    text = " ".join(client.get("/explore/fragment/orbit-changes").get_data(as_text=True).split())
    words = {3: "three", 5: "five", 8: "eight"}
    assert f"over {words[const['GRADUAL_WINDOW_DAYS']]} days the height moves at least {const['GRADUAL_RATE_KM_DAY']:g} km a day" in text
    assert f"at most {words[const['GRADUAL_JOIN_GAP_DAYS']]} days apart join up" in text
    assert (f"lasts at least {words[const['GRADUAL_MIN_DAYS']]} days and moves at least {const['GRADUAL_MIN_KM']:g} km"
            in text)
    assert f"less than {words[const['GRADUAL_MERGE_GAP_DAYS']]} days apart become one" in text
    assert "They are not counted as manoeuvres, and the chart does not say why a satellite moved." in text


def test_the_menu_and_the_section(client, pages_on):
    from app.callbacks.callback_navbar import section_for
    from app.layouts.layout_navbar import orbit_change_links
    from app.callbacks.callback_navbar import page_for
    assert orbit_change_links() == [("events-orbit-changes", "Orbit changes", "/events/orbit-changes")]
    for path in ("/events/orbit-changes", "/events/orbit-history", "/events/orbit-history/25544"):
        assert page_for(path) == "events" and section_for(path) == "events"
    assert section_for("/explore/orbit-changes") == "history"     # no /explore/ address: it is just the summary there


def test_the_close_pass_page_links_to_orbit_history_only_when_it_exists(client, pages_on):
    cp = client.get("/explore/fragment/close-passes")
    if cp.status_code != 200:
        pytest.skip("the sample has no close passes")
    assert 'id="cp-ev" data-oh="1"' in cp.get_data(as_text=True)


def test_the_sample_history_files_meet_their_contracts(monkeypatch):
    """tests/app_data/history (the browser tests' data): the joined document and the recent-manoeuvres file."""
    import gzip
    import json

    import jsonschema

    from _support import APP_DATA_DIR
    from app.core import orbit_history as oh
    contracts = APP_DATA_DIR.parents[1] / "app" / "contracts"
    recent = json.loads(gzip.decompress((APP_DATA_DIR / "history" / "recent_manoeuvres.json.gz").read_bytes()))
    jsonschema.validate(recent, json.loads((contracts / "recent_manoeuvres.schema.json").read_text("utf-8")))
    assert recent["count"] == len(recent["records"]) > 0
    monkeypatch.setenv("SATTRACK_APP_DATA_DIR", str(APP_DATA_DIR))
    monkeypatch.delenv("SATTRACK_S3_BUCKET", raising=False)
    oh.reset()
    try:
        doc = oh.history_document(recent["records"][0]["satcat_id"])
        jsonschema.validate(doc, json.loads((contracts / "orbit_history.schema.json").read_text("utf-8")))
        assert len(doc["days"]["day"]) > 100 and doc["manoeuvres"]
    finally:
        oh.reset()

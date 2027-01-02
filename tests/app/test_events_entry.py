"""The figure the In orbit page's Orbit changes tile shows (app/core/events_entry.py, D-153), on the sample data, and the
helper's edge cases.

Every expected figure is worked out here from the sample's files with plain pandas and json (recent_manoeuvres),
never with the app's helpers. The tiles themselves, their order and when each is drawn: tests/app/test_in_orbit_entry.py.
"""
import gzip
import json
import re

import pandas as pd
import pytest

from _support import APP_DATA_DIR
from app.core import events_entry, home_now


def recent_doc():
    return json.loads(gzip.decompress((APP_DATA_DIR / "history" / "recent_manoeuvres.json.gz").read_bytes()))


def tile(client, key):
    """A tile's line on the In orbit page, tags stripped."""
    text = client.get("/in-orbit").get_data(as_text=True)
    return re.sub(r"<[^>]+>", "", re.search(rf'id="io-{key}".*?<span>(.*?)</span></a>', text)[1])


@pytest.fixture
def orbit_on(monkeypatch):
    """The Orbit changes pages drawn (SATTRACK_ORBIT_CHANGES=1) with the sample's recent-manoeuvres file held."""
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "orbit_change_summary", home_now.orbit_change_summary(recent_doc()))
    monkeypatch.setitem(data, "explore_html", {**data["explore_html"], "orbit-changes": "<div></div>", "orbit-history": "<div></div>"})
    return data


def test_the_orbit_changes_tile_counts_the_last_7_days(client, orbit_on):
    doc = recent_doc()
    df = pd.DataFrame(doc["records"])
    made = pd.Timestamp(doc["generated_at"][:19])
    ends = pd.to_datetime(df["window_end"].str[:19])
    week = df[(ends >= made - pd.Timedelta(days=7)) & (ends <= made)]
    assert len(week), "the sample needs a manoeuvre in its last 7 days"
    assert tile(client, "orbit-changes") == f"{len(week):,} this week"
    assert tile(client, "orbit-history") == "Any satellite"


def test_a_tile_without_its_figure_keeps_its_words(client, orbit_on, monkeypatch):
    """Orbit changes is drawn from files the app may not hold a summary of: the tile stays, in words."""
    monkeypatch.setitem(orbit_on, "orbit_change_summary", None)
    assert tile(client, "orbit-changes") == "Who moved, and how far"


def test_the_week_is_the_seven_days_before_the_file_was_made():
    s = home_now.orbit_change_summary({"generated_at": "2026-12-05T00:00:00Z", "records": [
        {"window_end": "2026-12-04T00:00:00Z", "satcat_id": 1}, {"window_end": "2026-12-03T00:00:00Z", "satcat_id": 1},
        {"window_end": "2026-11-01T00:00:00Z", "satcat_id": 2}]})
    data = {"explore_html": {"orbit-changes": "x"}, "orbit_change_summary": s}
    assert events_entry.orbit_changes_this_week(data) == 2
    assert events_entry.orbit_changes_this_week({**data, "orbit_change_summary": {**s, "events": []}}) == 0
    assert events_entry.orbit_changes_this_week({**data, "explore_html": {}}) is None

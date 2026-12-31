"""The figures the In orbit page's rows for Close passes and Orbit changes show (app/core/events_entry.py; they were the
Events page's, retired with the menu by topic, D-147), on the sample data, and the helpers' edge cases.

Every expected figure is worked out here from the sample's files with plain pandas and json (close_passes,
recent_manoeuvres), never with the app's helpers. The rows themselves, their order and when each is drawn:
tests/app/test_menu_by_topic.py.
"""
import gzip
import json
import re
from datetime import datetime, timedelta

import pandas as pd
import pytest

from _support import APP_DATA_DIR, forecast_time
from app.core import events_entry, home_now


def sample_doc(name):
    return json.loads(gzip.decompress((APP_DATA_DIR / f"{name}.json.gz").read_bytes()))


def recent_doc():
    return json.loads(gzip.decompress((APP_DATA_DIR / "history" / "recent_manoeuvres.json.gz").read_bytes()))


def fact(text, key):
    """A row's line on the In orbit page, tags stripped."""
    return re.sub(r"<[^>]+>", "", re.search(rf'id="explore-view-{key}".*?<span class="x-lfact">(.*?)</span></a>', text)[1])


@pytest.fixture
def orbit_on(monkeypatch):
    """The Orbit changes pages drawn (SATTRACK_ORBIT_CHANGES=1) with the sample's recent-manoeuvres file held."""
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "orbit_change_summary", home_now.orbit_change_summary(recent_doc()))
    monkeypatch.setitem(data, "explore_html", {**data["explore_html"], "orbit-changes": "<div></div>", "orbit-history": "<div></div>"})
    return data


def test_the_close_passes_row_counts_the_next_24_hours(client):
    doc = sample_doc("close_passes")
    at = forecast_time()
    df = pd.DataFrame(doc["records"])
    df["t"] = pd.to_datetime(df["closest_utc"].str[:19])
    n = len(df[(df["t"] >= at) & (df["t"] < at + timedelta(hours=24))])   # the next 24 hours (owner, 24 Dec 2026)
    km = doc["threshold_km"]
    cut = f"{round(km * 1000):,} m" if km < 1 else f"{km:g} km"
    text = client.get("/explore/fragment/summary").get_data(as_text=True)
    assert fact(text, "close") == f"{n:,} {'pair' if n == 1 else 'pairs'} passing within {cut} in the next 24 hours"


def test_the_orbit_changes_row_counts_the_last_7_days(client, orbit_on):
    doc = recent_doc()
    df = pd.DataFrame(doc["records"])
    made = pd.Timestamp(doc["generated_at"][:19])
    ends = pd.to_datetime(df["window_end"].str[:19])
    week = df[(ends >= made - pd.Timedelta(days=7)) & (ends <= made)]
    assert len(week), "the sample needs a manoeuvre in its last 7 days"
    text = client.get("/explore/fragment/summary").get_data(as_text=True)
    assert fact(text, "changes") == f"{len(week):,} orbit change{'' if len(week) == 1 else 's'} this week"
    assert events_entry.orbit_changes_card(orbit_on)["small"][0]["figure"] == f"{week['satcat_id'].nunique():,}"
    assert fact(text, "history") == "One satellite’s height and orbit over time, and when it moved"


# ---- the helpers' edge cases (hand-made inputs) ------------------------------------------------------------------

AT = datetime(2026, 12, 5, 12, 0)


def passes_doc(minutes_and_miss, hours=24, km=1.0):
    return {"window_start": (AT - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ"), "window_hours": hours,
            "threshold_km": km,
            "records": [{"closest_utc": (AT + timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%SZ"), "miss_km": miss}
                        for m, miss in minutes_and_miss]}


def test_close_passes_in_the_singular_with_a_cut_off_under_a_kilometre():
    data = {"explore_html": {"close-passes": "x"},
            "close_pass_summary": home_now.close_pass_summary(passes_doc([(-30, 0.1), (10, 0.42)], km=0.5))}
    c = events_entry.close_passes_card(data, AT)
    assert c["figure"] == "1" and c["label"] == "pair passing within 500 m in the next 24 hours"
    assert c["say"] == ["The closest still to come misses by ", ("420 m", True), "."]
    assert [f["figure"] for f in c["small"]] == ["24 h", "500 m"]


def test_close_passes_with_none_ahead_and_the_window_over():
    data = {"explore_html": {"close-passes": "x"},
            "close_pass_summary": home_now.close_pass_summary(passes_doc([(-30, 0.1)], hours=1))}
    c = events_entry.close_passes_card(data, AT)
    assert c["figure"] == "0" and c["label"] == "pairs passing within 1 km in the next 24 hours" and c["say"] is None


def test_orbit_changes_without_the_history_tab_has_one_tile():
    s = home_now.orbit_change_summary({"generated_at": "2026-12-05T00:00:00Z", "records": [
        {"window_end": "2026-12-04T00:00:00Z", "satcat_id": 1}, {"window_end": "2026-12-03T00:00:00Z", "satcat_id": 1},
        {"window_end": "2026-11-01T00:00:00Z", "satcat_id": 2}]})
    c = events_entry.orbit_changes_card({"explore_html": {"orbit-changes": "x"}, "orbit_change_summary": s})
    assert c["figure"] == "2" and c["label"] == "orbit changes this week"
    assert c["small"] == [{"icon": "sat", "figure": "1", "words": "satellite moved", "href": "/in-orbit/orbit-changes"}]

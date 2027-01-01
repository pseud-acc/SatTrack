"""Re-entries' own page, /re-entries (UX rule N8, D-148; owner, 31 Dec 2026: "This should be the structure for any area
that's multi-tabbed. Entry page for easier user navigation and SEO").

The page as the server writes it, on the sample data with the forecasts' clock frozen at the sample's export time
(tests/app/conftest.py). Expected figures are worked out here from the sample files with plain gzip, json and pandas, never
with the app's own counting: which forecasts are open and which is next, its time and margin, every fall since 1957 and
the last 12 months'. That the page fits each screen: tests/e2e/test_reentries_entry.py. What the page shares with
Launches' (app/core/entry_page.py) is tested there too: tests/app/test_launches_entry.py.
"""
import gzip
import html
import json
import re
from datetime import timedelta

import pandas as pd
import pytest

from _support import APP_DATA_DIR, REPO_ROOT, forecast_time, frozen_datetime

ROWS = [("soon", "Coming down soon", "/re-entries/soon"), ("history", "Re-entered objects", "/re-entries/past"), ("numbers", "In numbers", "/re-entries/numbers")]


def records(name):
    return json.loads(gzip.decompress((APP_DATA_DIR / f"{name}.json.gz").read_bytes()))["records"]


def open_forecasts(at=None):
    """Each object's latest message whose margin hasn't run out and that isn't a final message, soonest first."""
    at = at or forecast_time()
    df = pd.DataFrame(records("reentry_predictions"))
    for c in ("message_epoch", "predicted_decay_epoch"):
        df[c] = pd.to_datetime(df[c])
    last = df.sort_values(["message_epoch", "tip_message_id"]).groupby("satcat_id").tail(1)
    final = last["message_epoch"] > last["predicted_decay_epoch"]
    passed = at > last["predicted_decay_epoch"] + pd.to_timedelta(last["decay_window_minutes"], unit="m")
    return last[~final & ~passed].sort_values(["predicted_decay_epoch", "satcat_id"])


@pytest.fixture
def page(client):   # per test: the forecasts' clock is frozen per test
    answer = client.get("/re-entries")
    assert answer.status_code == 200 and answer.mimetype == "text/html"
    return answer.get_data(as_text=True)


def main(page):
    return page.split("<main ", 1)[1].split("</main>", 1)[0]


def said(fragment):
    """The words of a piece of the page; a row's name and its sentence are two boxes, read here with a space between."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", fragment.replace("</strong><span", "</strong> <span")))).strip()


def part(page, ident, tag):
    return re.search(rf'<{tag}\b[^>]*\bid="{ident}"[^>]*>(.*?)</{tag}>', page, re.S)


def row_ids(page):
    return re.findall(r'<a class="x-lrow" id="le-row-(\w+)" href="([^"]+)"', page)


# ---- what a search engine and a reader without scripts get ---------------------------------------------------------

def test_the_page_says_what_is_here_in_its_title_description_and_one_heading(page):
    title = html.unescape(re.search(r"<title>(.*?)</title>", page).group(1))
    description = html.unescape(re.search(r'<meta name="description" content="([^"]*)"', page).group(1))
    assert title.endswith("· SatTrack") and title.startswith("Re-entries: what is falling to Earth") and "1957" in title
    assert all(w in description for w in ("about to fall back to Earth", "how sure each forecast is", "every re-entry since 1957", "page of its own", "the numbers"))
    assert 20 <= len(title) <= 72 and 60 <= len(description) <= 190   # the lengths every page's first HTML keeps
    assert '<link rel="canonical" href="https://www.sattrackapp.com/re-entries">' in page
    assert html.unescape(re.search(r'property="og:title" content="([^"]*)"', page).group(1)) == title
    assert re.findall(r"<h1[^>]*>(.*?)</h1>", page) == ["Re-entries from orbit"]
    assert 'name="robots"' not in page and "application/ld+json" not in page


def test_the_whole_page_is_written_by_the_server_and_marks_its_label(page):
    assert "_dash-" not in page and "st-x-wait" not in main(page) and "Loading" not in main(page)
    lit = re.findall(r'<a\b[^>]*aria-current="?page"?[^>]*>', page.split("<main ", 1)[0])
    assert len(lit) == 1 and 'id="nav-reentries"' in lit[0]
    # the shared script is there, and has nothing to do: this page has no countdown
    assert len(re.findall(r"<script\b[^>]*/static/pages/entry\.js", page)) == 1 and "data-net" not in main(page)


def test_trailing_slash_and_a_browser_that_holds_the_page(client):
    assert client.get("/re-entries/").status_code == 200
    first = client.get("/re-entries")
    assert client.get("/re-entries", headers={"If-None-Match": first.headers["ETag"]}).status_code == 304


# ---- the one focal thing: the next to fall, and how sure that is ---------------------------------------------------------

def test_the_next_to_fall_is_the_first_open_forecast_still_ahead_with_its_margin(page):
    at, soon = forecast_time(), open_forecasts()
    ahead = soon[soon["predicted_decay_epoch"] >= at]
    assert len(ahead), "the sample has a forecast still ahead"
    r = ahead.iloc[0]
    name = re.sub(r"^STARLINK-", "Starlink-", r["object_name"])
    assert said(part(page, "le-next-title", "h2").group(1)) == f"{name} is due to fall back to Earth"
    text = said(part(page, "le-next-said", "p").group(1))
    due, w = r["predicted_decay_epoch"], int(r["decay_window_minutes"])
    day = "today" if due.date() == at.date() else f"on {due.day} {due:%B}"
    give = f"{round(w / 60)} hours" if w >= 90 else f"{round(w)} minutes"
    assert text.startswith(f"Expected at about {due:%H:%M} UTC {day}, ±{give}.")   # the time never without its margin
    go = re.search(r'<a class="x-cta" id="le-next-go" href="([^"]+)">(.*?)</a>', page)
    assert go.groups() == ("/re-entries/soon", f"See all {len(soon)} re-entry forecasts")


def test_nothing_counts_down_and_the_words_are_the_front_pages(page):
    """A margin of hours either way: a ticking clock would look far surer than the forecast is. One piece of code says the
    sentence, here and on the front page."""
    from app.core import home_stories
    from app.core.state import get_app_data
    s = home_stories.down_story(get_app_data()["data"], forecast_time())
    assert "data-net" not in main(page) and "st-gs-before" not in main(page)
    assert said(part(page, "le-next-title", "h2").group(1)) == s["heading"]
    assert said(part(page, "le-next-said", "p").group(1)).startswith(s["text"].replace("**", ""))
    assert s["href"] == "/re-entries/soon"


def forecast(sid, name, due, at, window=60):
    return {"satcat_id": sid, "tip_message_id": sid, "message_epoch": (at - timedelta(days=1)).isoformat(), "predicted_decay_epoch": due.isoformat(),
            "decay_window_minutes": window, "object_name": name, "object_type": "PAYLOAD", "flag_latest_message": 1}


@pytest.mark.parametrize("made, heading, words, button", [
    # its time has passed but not its margin: said as it is, never as "next"
    (lambda at: [forecast(1, "COSMOS 1", at - timedelta(minutes=30), at, 600)], "COSMOS 1 is due to fall back to Earth",
     "±10 hours. That margin hasn’t run out, so it may be down already or still in orbit.", "See the re-entry forecast"),
    # no margin given: the page says so
    (lambda at: [forecast(2, "COSMOS 2", at + timedelta(hours=5), at, None)], "COSMOS 2 is due to fall back to Earth",
     "The forecast gives no margin of error.", "See the re-entry forecast"),
    # nothing open
    (lambda at: [], "No object has an open re-entry forecast right now", "SatTrack collects them every six hours.", "See the re-entry forecasts")])
def test_the_focal_thing_says_only_what_the_forecast_supports(client, monkeypatch, made, heading, words, button):
    from app.core.explore_forecasts import Forecasts
    from app.core.state import get_app_data
    at = forecast_time()
    monkeypatch.setitem(get_app_data()["data"], "forecasts", Forecasts({"records": made(at)}))
    page = client.get("/re-entries").get_data(as_text=True)
    assert said(part(page, "le-next-title", "h2").group(1)) == heading
    assert said(part(page, "le-next-said", "p").group(1)).endswith(words)
    assert re.search(r'id="le-next-go" href="/re-entries/soon">(.*?)</a>', page).group(1) == button


def test_without_forecasts_the_page_says_so_and_lists_only_the_page_that_is_there(client, monkeypatch):
    from app.core.state import get_app_data
    monkeypatch.setitem(get_app_data()["data"], "forecasts", None)
    page = client.get("/re-entries").get_data(as_text=True)
    assert said(part(page, "le-next-title", "h2").group(1)) == "Re-entry forecasts aren’t available right now"
    assert 'id="le-next-go"' not in page and row_ids(page) == [("numbers", "/re-entries/numbers")]
    assert said(part(page, "le-pages", "h2").group(1)) == "One way into re-entries"


def test_without_any_re_entry_data_the_page_still_answers_with_no_row_that_leads_nowhere(client, monkeypatch):
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "explore_html", {k: v for k, v in data["explore_html"].items() if k != "reentries"})
    answer = client.get("/re-entries")
    page = answer.get_data(as_text=True)
    assert answer.status_code == 200 and row_ids(page) == [] and 'id="le-pages"' not in page
    assert "Re-entry forecasts aren’t available right now" in page


# ---- a row for each page, one figure each --------------------------------------------------------------------------------

def test_a_row_for_each_page_of_the_subject_in_the_tabs_order(page):
    from app.core.topic_tabs import SUBJECTS
    assert [tuple(tab) for tab in SUBJECTS["reentries"][1]] == ROWS
    found = re.findall(r'<a class="x-lrow" id="le-row-(\w+)" href="([^"]+)">.*?<strong class="x-lname">(.*?)</strong>', page, re.S)
    assert found == [(k, href, name) for k, name, href in ROWS]
    assert said(part(page, "le-pages", "h2").group(1)) == "Three ways into re-entries"


def test_each_row_has_one_figure_and_it_is_the_samples(client, page):
    from app.core.state import get_app_data
    past = records("reentries_past")
    held = get_app_data()["data"]["reentry_records"]
    assert held.complete and held.total >= len(past)   # every fall since 1957, with those awaiting the catalogue's entry (tests/app/test_reentry_pages.py)
    expected = {"soon": len(open_forecasts()), "history": held.total, "numbers": get_app_data()["data"]["reentry_recent_count"]}
    first = min(r["descent_date"] for r in past if r.get("descent_date"))[:4]
    for key, _, _ in ROWS:
        row = part(page, f"le-row-{key}", "a").group(1)
        assert re.findall(r"<b>(.*?)</b>", row) == [f"{expected[key]:,}"], key
    assert f"have come back since {first}, each with a page" in said(part(page, "le-row-history", "a").group(1))
    # the two totals are the ones their own pages lead with, so no page contradicts another
    assert f"{held.total:,}" in client.get("/explore/fragment/reentries/history").get_data(as_text=True)


@pytest.mark.parametrize("key,gone,plain", [("reentry_records", "history", "What each object that came back was"),
                                            ("reentry_recent_count", "numbers", "How many fall each year")])
def test_a_figure_the_data_cannot_give_leaves_plain_words_not_a_gap(client, monkeypatch, key, gone, plain):
    from app.core.state import get_app_data
    monkeypatch.setitem(get_app_data()["data"], key, None)
    row = part(client.get("/re-entries").get_data(as_text=True), f"le-row-{gone}", "a").group(1)
    assert "<b>" not in row and plain in said(row)


def test_nothing_on_the_page_is_a_control_that_does_nothing_or_a_drawing_of_data(page):
    body = main(page)
    assert not re.search(r"<(button|input|select|canvas|details)\b", body)
    assert all(a.startswith(("/re-entries/", "/sources")) for a in re.findall(r'<a\b[^>]*href="([^"]+)"', body))
    assert len(re.findall(r"<svg\b", body)) == len(ROWS)
    assert not re.search(r"D-\d{3}|\bdbt\b|fct__|Decided", said(body))
    assert "USSPACECOM via Space-Track.org" in said(part(page, "le-sources", "p").group(1))


# ---- found from everywhere -------------------------------------------------------------------------------------------------

def test_the_old_addresses_reach_coming_down_soon_in_one_hop_and_objects_keep_theirs(client):
    for old, new in (("/events/reentries/soon", "/re-entries/soon"), ("/explore/reentries/soon?x=1", "/re-entries/soon?x=1"),
                     ("/events/reentries/soon/25544", "/re-entries/25544"), ("/events/reentries/history", "/re-entries/past")):
        r = client.get(old)
        assert (r.status_code, r.headers["Location"]) == (301, new), old
    assert client.get("/re-entries/soon").status_code == 200 and "Location" not in client.get("/re-entries").headers


def test_the_site_map_and_the_plain_text_list_name_the_page_and_coming_down_soon(client):
    site = client.get("/sitemap.xml").get_data(as_text=True)
    assert "<loc>https://www.sattrackapp.com/re-entries</loc>" in site and "<loc>https://www.sattrackapp.com/re-entries/soon</loc>" in site
    told = client.get("/llms.txt").get_data(as_text=True)
    assert re.search(r"- \[Re-entries\]\(https://www\.sattrackapp\.com/re-entries\): What is about to fall back to Earth", told)
    assert "(https://www.sattrackapp.com/re-entries/soon)" in told


def test_the_label_opens_the_page_and_its_list_ends_with_all_re_entries(monkeypatch):
    from app.core.state import get_app_data
    from app.layouts import layout_navbar as nav
    label = next(s for s in nav.bar_model() if s["id"] == "nav-reentries")
    assert label["href"] == "/re-entries"
    assert [(i["label"], i["href"]) for i in label["items"]] == [(name, href) for _, name, href in ROWS] + [("All re-entries", "/re-entries")]
    assert len(label["items"]) <= nav.PREVIEW_MAX
    monkeypatch.setitem(get_app_data()["data"], "forecasts", None)   # one page left: the label alone, never a list that only repeats it
    assert "items" not in next(s for s in nav.bar_model() if s["id"] == "nav-reentries")


def test_from_a_dash_page_the_label_and_all_re_entries_load_the_page_in_full(callbacks):
    from app.layouts.layout_navbar import create_navbar
    from tests.app.test_pages import walk
    bar = json.loads(json.dumps(create_navbar(), default=lambda c: c.to_plotly_json()))
    to_entry = [n for n in walk(bar) if n.get("props", {}).get("href") == "/re-entries"]
    assert {n["props"]["id"] for n in to_entry} >= {"nav-reentries", "nav-reentries-pv-all"}
    assert all(n["type"] == "A" or n["props"].get("external_link") for n in to_entry)


def test_every_re_entry_page_leads_back_to_it(client):
    for fragment, here in (("soon", "Coming down soon"), ("history", "Re-entered objects"), ("overview", "In numbers")):
        text = client.get(f"/explore/fragment/reentries/{fragment}").get_data(as_text=True)
        assert f'<a href="/re-entries">Re-entries</a> <span>/</span> {here}</div>' in text, fragment
    one = int(open_forecasts().iloc[0]["satcat_id"])
    assert '<div class="x-crumbs"><a href="/re-entries">Re-entries</a></div>' in client.get(f"/explore/fragment/reentries/{one}").get_data(as_text=True)


def test_search_offers_the_page_and_coming_down_soon():
    from app.layouts.layout_navbar import _page_entries
    found = {(e["name"], e["href"]) for e in _page_entries()}
    assert {("Re-entries", "/re-entries"), ("Coming down soon", "/re-entries/soon")} <= found


def test_the_visit_count_keeps_each_series_and_counts_the_new_page_on_its_own():
    from app.core.visit_count import page_group
    assert [page_group(p) for p in ("/re-entries/soon", "/re-entries/25544", "/re-entries/past", "/re-entries/numbers", "/re-entries", "/re-entries/")] == [
        "/events/reentries/soon", "/events/reentries", "/events/reentries/history", "/explore/reentries", "/re-entries", "/re-entries"]


# ---- one builder for every subject's own page -------------------------------------------------------------------------------

def test_both_subjects_pages_are_built_by_the_one_helper(client):
    """UX rule N8: the same parts in the same order on each, from app/core/entry_page.py; neither module writes the markup itself."""
    shape = []
    for path in ("/launches", "/re-entries"):
        body = main(client.get(path).get_data(as_text=True))
        shape.append(re.findall(r'<(h1|h2|section|p|div|a)\b[^>]*\b(?:id|class)="(x-ptitle|le-lede|le-next|le-name|le-next-title|le-next-go|le-pages|le-rows|le-sources)"', body))
    assert shape[0] == shape[1] and len(shape[0]) == 9
    for name in ("launches_entry.py", "reentries_entry.py"):
        source = (REPO_ROOT / "app" / "core" / name).read_text(encoding="utf-8")
        assert "<main" not in source and "x-lrow" not in source and "entry_page.page(" in source and "entry_page.register(" in source


def test_a_forecast_dated_wrongly_never_breaks_the_page(client, monkeypatch):
    """The clock moved far past every forecast: nothing is open, and the page says so."""
    from app.core import explore_forecasts
    monkeypatch.setattr(explore_forecasts, "datetime", frozen_datetime(forecast_time() + timedelta(days=60)))
    page = client.get("/re-entries").get_data(as_text=True)
    assert said(part(page, "le-next-title", "h2").group(1)) == "No object has an open re-entry forecast right now"

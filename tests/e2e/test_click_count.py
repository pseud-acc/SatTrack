"""The few actions the site counts (assets/12_click_count.js, D-142), in a browser: each sends its name once and nothing
else. What the server does with a name: tests/app/test_visit_count.py."""
import pytest
from playwright.sync_api import expect

from tests.e2e.test_satellite_page import with_details
from tests.e2e.test_selection import click_a_shown_object
from tests.e2e.test_viewer import open_viewer, sample_records, wait_until
from alone import until

TIMEOUT = 60_000


@pytest.fixture
def sent(page):
    got = []
    page.on("request", lambda r: got.append(r.post_data) if r.url.endswith("/_did") else None)
    return got


def test_what_is_done_in_the_tracker(page, viewer_url, sent):
    open_viewer(page, viewer_url)
    satcat_id = click_a_shown_object(page)
    page.locator("#sattrack-select-follow").click()
    page.locator("#sattrack-select-orbit").click()
    page.locator("#sattrack-select-follow").click()   # switched off: not an action
    page.wait_for_timeout(300)
    until(page, lambda: sent == ["satellite_opened_globe", "satellite_follow", "satellite_orbit"])
    assert sent == ["satellite_opened_globe", "satellite_follow", "satellite_orbit"]
    # the same object from a shared link is not an action: nobody pressed anything
    sent.clear()
    page.goto("about:blank")
    page.goto(f"{viewer_url}/sat_visualisation#v=1&sat={satcat_id}", wait_until="domcontentloaded")
    wait_until(page, "() => window.sattrackViewer && window.sattrackViewer.selection")
    page.wait_for_timeout(300)
    assert sent == []


def test_a_satellite_from_the_top_search_is_counted_before_the_page_changes(page, base_url, sent):
    page.goto(base_url + "/about")
    name = sample_records()["records"][0]["satcat_id"]
    page.locator("#top-search-input").fill(str(name))
    row = page.locator("#top-search-list .st-search-row[data-id]").first
    expect(row).to_be_visible(timeout=TIMEOUT)
    page.locator("#top-search-input").press("Enter")
    page.wait_for_url("**/sat_visualisation#v=1&sat=*")
    assert sent == ["satellite_opened_search"]


def test_a_search_that_finds_nothing_counts_once_typing_stops_without_the_words(page, base_url, sent):
    page.goto(base_url + "/about")
    page.locator("#top-search-input").press_sequentially("zzqqx", delay=60)
    page.wait_for_timeout(2500)
    until(page, lambda: sent == ["search_empty"])
    assert sent == ["search_empty"]


def test_copying_a_link_and_taking_data_on_a_satellite_page(page, base_url, sent):
    page.goto(f"{base_url}/satellite/{with_details('PAYLOAD')[0]['satcat_id']}")
    page.click("#sat-copy-link")
    page.click("#sat-copy-cite")
    page.click("#sat-copy-cite")   # a double press is one action
    page.wait_for_timeout(300)
    until(page, lambda: sent == ["link_copied", "data_taken"])
    assert sent == ["link_copied", "data_taken"]


def test_opening_a_re_entry_counts_but_a_link_to_one_does_not(page, base_url, sent):
    page.goto(base_url + "/re-entries/soon")
    page.wait_for_function("() => window.sattrackReentries && document.querySelector('.x-re button[data-id]')", timeout=TIMEOUT)
    page.wait_for_timeout(300)
    assert sent == []   # the one shown at first is the page's choice
    page.locator(".x-re button[data-id]").last.click()
    page.wait_for_timeout(300)
    until(page, lambda: sent == ["reentry_opened"])
    assert sent == ["reentry_opened"]
    sent.clear()
    page.goto(base_url + "/re-entries/past")
    page.wait_for_function("() => window.sattrackReentries && window.sattrackReentries.ready", timeout=TIMEOUT)
    row = page.locator("#rx-list button[data-key]").first
    row.click()
    page.wait_for_timeout(300)
    until(page, lambda: sent == ["reentry_opened"])
    assert sent == ["reentry_opened"]
    key = page.locator("#rx-card a[href^='/re-entries/']").first.get_attribute("href").rsplit("/", 1)[1]
    sent.clear()
    page.goto("about:blank")
    page.goto(f"{base_url}/re-entries/past#object={key}")
    page.wait_for_function("() => window.sattrackReentries && window.sattrackReentries.ready && window.sattrackReentries.selected", timeout=TIMEOUT)
    page.wait_for_timeout(300)
    assert sent == []

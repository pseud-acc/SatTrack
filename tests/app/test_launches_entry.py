"""Launches' own page, /launches (D-147; owner, 31 Dec 2026: "launches should have a relatively lean entry page rather than
requiring a user to force select a tab. This entry page can be used for SEO").

The page as the server writes it, on the sample data with the launches' clock frozen (tests/app/conftest.py). Expected
figures are worked out here from the sample files with plain gzip, json and datetime, never with the app's own counting:
the launches dated in the next 30 days, the launches that left the pad, those that failed, the objects in orbit. That the
page fits each screen and that the heading keeps counting: tests/e2e/test_launches_entry.py.
"""
import gzip
import html
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from _support import APP_DATA_DIR, REPO_ROOT, frozen_datetime, launches_time

ROWS = [("up", "Coming up", "/launches/upcoming"), ("every", "Every launch", "/launches/every"),
        ("rockets", "Rockets and failures", "/launches/rockets"), ("left", "Left in orbit", "/launches/left-in-orbit")]


def records(name):
    return json.loads(gzip.decompress((APP_DATA_DIR / f"{name}.json.gz").read_bytes()))["records"]


def t(value):
    return datetime.strptime(value[:19], "%Y-%m-%dT%H:%M:%S")


def soon():
    """The launches with a day or a time in the next 30 days, soonest first, worked out here."""
    at = launches_time()
    rows = [r for r in records("launches_upcoming") if r["ll2_net_precision"] in ("SEC", "MIN", "HR", "DAY") and t(r["ll2_net"]) < at + timedelta(days=30)]
    def ends(r):
        net = t(r["ll2_net"])
        return net + timedelta(hours=1) if r["ll2_net_precision"] != "DAY" else datetime(net.year, net.month, net.day) + timedelta(days=1)
    return sorted((r for r in rows if ends(r) > at), key=lambda r: (r["ll2_net"], r["ll2_rocket_full_name"] or "", r["ll2_launch_id"]))


@pytest.fixture
def page(client):   # per test: the launches' clock is frozen per test (tests/app/conftest.py)
    answer = client.get("/launches")
    assert answer.status_code == 200 and answer.mimetype == "text/html"
    return answer.get_data(as_text=True)


def main(page):
    return page.split("<main ", 1)[1].split("</main>", 1)[0]


def said(fragment):
    """The words of a piece of the page; a row's name and its sentence are two boxes, read here with a space between."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", fragment.replace("</strong><span", "</strong> <span")))).strip()


def part(page, ident, tag):
    return re.search(rf'<{tag}\b[^>]*\bid="{ident}"[^>]*>(.*?)</{tag}>', page, re.S)


# ---- what a search engine and a reader without scripts get ---------------------------------------------------------

def test_the_page_says_what_is_here_in_its_title_description_and_one_heading(page):
    title = html.unescape(re.search(r"<title>(.*?)</title>", page).group(1))
    description = html.unescape(re.search(r'<meta name="description" content="([^"]*)"', page).group(1))
    assert title.endswith("· SatTrack") and all(w in title.lower() for w in ("rocket launches", "countdown", "every launch since 1957"))
    assert all(w in description for w in ("next rocket launch", "countdown", "every orbital launch since 1957", "failures", "left in orbit"))
    assert 20 <= len(title) <= 72 and 60 <= len(description) <= 190   # the lengths every page's first HTML keeps (tests/app/test_page_intro.py)
    assert html.unescape(re.search(r'property="og:title" content="([^"]*)"', page).group(1)) == title
    assert '<link rel="canonical" href="https://www.sattrackapp.com/launches">' in page
    assert re.findall(r"<h1[^>]*>(.*?)</h1>", page) == ["Rocket launches"]
    assert 'name="robots"' not in page and "application/ld+json" not in page   # indexed; no page but the front one has structured data


def test_the_whole_page_is_written_by_the_server_and_marks_its_label(page):
    assert "_dash-" not in page and "st-x-wait" not in main(page) and "Loading" not in main(page)
    lit = re.findall(r'<a\b[^>]*aria-current="?page"?[^>]*>', page.split("<main ", 1)[0])
    assert len(lit) == 1 and 'id="nav-launches"' in lit[0]
    assert len(re.findall(r"<script\b[^>]*/static/pages/launches\.js", page)) == 1


def test_trailing_slash_and_a_browser_that_holds_the_page(client, page):
    assert client.get("/launches/").status_code == 200
    first = client.get("/launches")
    assert client.get("/launches", headers={"If-None-Match": first.headers["ETag"]}).status_code == 304


# ---- the one focal thing: the next launch ---------------------------------------------------------------------------------

def test_the_next_launch_is_the_soonest_of_the_sample_and_counts_down_to_its_time(page):
    r, at = soon()[0], launches_time()
    assert r["ll2_net_precision"] in ("SEC", "MIN", "HR")   # the sample's next launch has a time, so the heading counts
    heading = re.search(r'<h2 id="le-next-title" data-net="([^"]+)" data-lead="([^"]+)" data-about="([01])">(.*?)</h2>', page)
    net, lead, about, words = heading.groups()
    assert net == r["ll2_net"][:19] + "Z" and lead.startswith("The next rocket ") and lead.endswith(" in " + ("about " if about == "1" else ""))
    s = int((t(r["ll2_net"]) - at).total_seconds())
    d, h, m = s // 86400, s % 86400 // 3600, s % 3600 // 60
    left = f"{d} day{'s' if d > 1 else ''} {h} h" if d else f"{h} h {m} min" if h else f"{m} min {s % 60} s" if about == "0" else f"{max(m, 1)} min"
    assert words == lead + left
    text = said(part(page, "le-next-said", "p").group(1))
    day = "today" if t(r["ll2_net"]).date() == at.date() else f"on {t(r['ll2_net']).day} {t(r['ll2_net']):%B}"
    assert text.startswith(r["ll2_rocket_full_name"]) and f"{t(r['ll2_net']):%H:%M} UTC {day}" in text
    assert re.search(r'<p class="st-gs-after" id="le-next-after" hidden>', page)   # what it says once the time has passed


def test_the_next_launch_is_the_front_pages_own_story(client, page):
    """One piece of code says it: the same heading, sentence and time as the front page's story."""
    from app.core import home_stories
    from app.core.state import get_app_data
    s = home_stories.launch_story(get_app_data()["data"], launches_time())
    assert f'data-net="{s["count"]["net"]}"' in page and f">{html.escape(s['heading'])}</h2>" in page
    assert said(part(page, "le-next-said", "p").group(1)) == s["text"].replace("**", "")
    go = re.search(r'<a class="x-cta" id="le-next-go" href="([^"]+)">(.*?)</a>', page)
    assert go.groups() == ("/launches/upcoming", f"See all {len(soon())} launches in the next 30 days") and s["href"] == "/launches/upcoming"


def test_the_countdown_is_one_script_for_both_pages():
    """The front page's script and this page's both take the countdown from static/viewer/countdown.js; neither has its own."""
    viewer = REPO_ROOT / "static" / "viewer"
    home, own = (viewer / "home_stories.js").read_text(encoding="utf-8"), (REPO_ROOT / "static" / "pages" / "launches.js").read_text(encoding="utf-8")
    assert 'import { keepCounting } from "./countdown.js"' in home and 'import("/static/viewer/countdown.js")' in own
    for text in (home, own):
        assert "setInterval(" not in text.split("keepCounting", 1)[0] and "86400" not in text
    shared = (viewer / "countdown.js").read_text(encoding="utf-8")
    assert "export function untilLiftOff" in shared and "export function keepCounting" in shared


@pytest.mark.parametrize("ms,seconds,words", [(0, True, ""), (-5, True, ""), (59_000, True, "0 min 59 s"), (59_000, False, "1 min"),
                                              (3_600_000, True, "1 h 0 min"), (86_400_000, True, "1 day 0 h"), (4 * 86_400_000 + 2 * 3_600_000 + 5, True, "4 days 2 h")])
def test_the_servers_words_for_the_time_left_are_the_scripts(ms, seconds, words):
    """left_words (the first HTML) against the script's rule, read from its one line: days and hours, hours and minutes, then
    minutes and seconds, nothing once it has passed."""
    from app.core.launches import left_words
    assert left_words(timedelta(milliseconds=ms), seconds=seconds) == words
    rule = (REPO_ROOT / "static" / "viewer" / "countdown.js").read_text(encoding="utf-8")
    assert '`${d} day${d > 1 ? "s" : ""} ${h} h`' in rule and "`${h} h ${m} min`" in rule and "`${m} min ${s % 60} s`" in rule and "`${Math.max(m, 1)} min`" in rule


def test_without_a_schedule_the_page_says_so_and_keeps_its_rows(client, monkeypatch):
    from app.core.state import get_app_data
    monkeypatch.setitem(get_app_data()["data"], "launches", None)
    page = client.get("/launches").get_data(as_text=True)
    assert said(part(page, "le-next-title", "h2").group(1)) == "The launch schedule isn’t available right now"
    assert "data-net" not in main(page) and 'id="le-next-go"' not in page
    assert [m for m in re.findall(r'<a class="x-lrow" id="le-row-(\w+)" href="([^"]+)"', page)] == [(k, href) for k, _, href in ROWS]
    assert said(part(page, "le-row-up", "a").group(1)) == "Coming up Each planned launch’s site, purpose and likely orbit, on a globe"


def test_an_old_schedule_is_not_counted_down_to(client, monkeypatch):
    from app.core import launches as launch_list
    monkeypatch.setattr(launch_list, "datetime", frozen_datetime(launches_time() + timedelta(days=3)))
    page = client.get("/launches").get_data(as_text=True)
    assert "data-net" not in main(page) and "The launch schedule isn’t available right now" in page


# ---- a row for each page, one figure each --------------------------------------------------------------------------------

def test_a_row_for_each_page_of_the_subject_in_the_tabs_order(page):
    from app.core.topic_tabs import SUBJECTS
    assert [tuple(tab) for tab in SUBJECTS["launches"][1]] == ROWS
    found = re.findall(r'<a class="x-lrow" id="le-row-(\w+)" href="([^"]+)">.*?<strong class="x-lname">(.*?)</strong>', page, re.S)
    assert found == [(k, href, name) for k, name, href in ROWS]


def test_each_row_has_one_figure_and_it_is_the_samples(page):
    past = records("launches_past")
    flown = [r for r in past if r["launch_outcome"] not in ("Pad explosion", "Pad abort")]
    failed = [r for r in flown if r["launch_outcome"] == "Failure"]
    first = min(r["launch_datetime"] for r in past)[:4]
    expected = {"up": len(soon()), "every": len(flown), "rockets": len(failed), "left": len(records("objects"))}
    for key, _, _ in ROWS:
        row = part(page, f"le-row-{key}", "a").group(1)
        assert re.findall(r"<b>(.*?)</b>", row) == [f"{expected[key]:,}"], key
    assert f"launches since {first}" in said(part(page, "le-row-every", "a").group(1))
    assert f"have failed since {first}" in said(part(page, "le-row-rockets", "a").group(1))


@pytest.mark.parametrize("key,gone,plain", [("launch_history", "every", "Every launch since 1957"), ("launch_records", "rockets", "Why each failed launch went wrong"),
                                            ("home_figures", "left", "The rockets and launch sites that put today’s objects in orbit")])
def test_a_figure_the_data_cannot_give_leaves_plain_words_not_a_gap(client, monkeypatch, key, gone, plain):
    from app.core.state import get_app_data
    monkeypatch.setitem(get_app_data()["data"], key, None)
    row = part(client.get("/launches").get_data(as_text=True), f"le-row-{gone}", "a").group(1)
    assert "<b>" not in row and plain in said(row)


def test_nothing_on_the_page_is_a_control_that_does_nothing_or_a_drawing_of_data(page):
    body = main(page)
    assert not re.search(r"<(button|input|select|canvas|details)\b", body)
    assert all(a.startswith(("/launches/", "/sources")) for a in re.findall(r'<a\b[^>]*href="([^"]+)"', body))
    assert len(re.findall(r"<svg\b", body)) == len(ROWS) and "<rect" not in re.sub(r'<svg class="x-lico".*?</svg>', "", body, flags=re.S)
    assert not re.search(r"D-\d{3}|\bdbt\b|fct__|Decided", said(body))


# ---- found from everywhere -------------------------------------------------------------------------------------------------

def test_the_site_map_and_the_plain_text_list_name_the_page_and_coming_up(client):
    site = client.get("/sitemap.xml").get_data(as_text=True)
    assert "<loc>https://www.sattrackapp.com/launches</loc>" in site and "<loc>https://www.sattrackapp.com/launches/upcoming</loc>" in site
    told = client.get("/llms.txt").get_data(as_text=True)
    assert re.search(r"- \[Launches\]\(https://www\.sattrackapp\.com/launches\): The next rocket launch with a countdown", told)
    assert "(https://www.sattrackapp.com/launches/upcoming)" in told


def test_the_label_opens_the_page_and_its_list_ends_with_all_launches():
    from app.layouts import layout_navbar as nav
    label = next(s for s in nav.bar_model() if s["id"] == "nav-launches")
    assert label["href"] == "/launches"
    assert [(i["label"], i["href"]) for i in label["items"]] == [(name, href) for _, name, href in ROWS] + [("All launches", "/launches")]
    assert len(label["items"]) <= nav.PREVIEW_MAX


def test_from_a_dash_page_the_label_and_all_launches_load_the_page_in_full(callbacks):
    """/launches is not Dash's: a link to it inside a Dash page must be a plain link, or the router would draw the wrong page."""
    from app.layouts.layout_navbar import create_navbar
    from tests.app.test_pages import walk
    bar = json.loads(json.dumps(create_navbar(), default=lambda c: c.to_plotly_json()))
    to_entry = [n for n in walk(bar) if n.get("props", {}).get("href") == "/launches"]
    assert {n["props"]["id"] for n in to_entry} >= {"nav-launches", "nav-launches-pv-all"}
    assert all(n["type"] == "A" or n["props"].get("external_link") for n in to_entry)


def test_every_launches_page_leads_back_to_it(client, callbacks):
    from tests.app.test_pages import by_id, links, page, prose
    for path, here in (("/launches/upcoming", "Coming up"), ("/launches/rockets", "Rockets and failures")):
        crumbs = by_id(page(callbacks, path), "launches-crumbs")
        assert prose(crumbs) == f"Launches / {here}" and links(crumbs) == ["/launches"]
    every = client.get("/explore/fragment/launches/every").get_data(as_text=True)
    assert '<a href="/launches" id="lv-crumb-launches">Launches</a> / Every launch</nav>' in every
    left = client.get("/explore/fragment/launches").get_data(as_text=True)
    assert '<a href="/launches">Launches</a> <span>/</span> Left in orbit' in left


def test_no_shipped_link_opens_the_schedule_at_the_pages_own_address():
    """A link with a query (a launch, a filter) is for Coming up: at /launches it would show this page, and lose what it asked for."""
    for folder in ("app", "static/viewer", "static/pages", "assets"):
        for file in (REPO_ROOT / folder).rglob("*"):
            if file.suffix in (".py", ".js") and "vendor" not in file.parts:
                assert not re.search(r"""/launches\?""", file.read_text(encoding="utf-8")), file


def test_search_offers_the_page_and_coming_up():
    from app.layouts.layout_navbar import _page_entries
    found = {(e["name"], e["href"]) for e in _page_entries()}
    assert {("Launches", "/launches"), ("Upcoming launches", "/launches/upcoming")} <= found

"""Each Dash page's first HTML (app/core/page_intro.py, D-132): what a visitor, a search engine or an assistant gets
before any script has run. Figures are checked against the exported files, read here with json, not the app's helpers."""
import gzip
import html
import json
import re

import pytest

from _support import APP_DATA_DIR

SITE = "https://www.sattrackapp.com"
PAGES = ["/", "/sat_visualisation", "/passes", "/launches/upcoming", "/re-entries/soon", "/re-entries/past",
         "/in-orbit/close-passes", "/in-orbit/orbit-changes", "/in-orbit/orbit-history", "/in-orbit/growth", "/re-entries/numbers",
         "/in-orbit/constellations", "/in-orbit/systems", "/in-orbit/countries", "/in-orbit/missions", "/in-orbit/orbits",
         "/launches/left-in-orbit", "/in-orbit/junk", "/sources", "/faq", "/about", "/privacy"]


def get(client, path):
    response = client.get(path)
    return response, response.get_data(as_text=True)


def words(page):
    body = re.sub(r"<(script|style|head|noscript)\b.*?</\1>", " ", page, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", " ", body)).split()


def tag(page, pattern):
    found = re.findall(pattern, page, flags=re.S)
    assert len(found) == 1, (pattern, found)
    return html.unescape(found[0])


@pytest.mark.parametrize("path", PAGES)
def test_the_first_html_says_what_the_page_is(client, path):
    response, page = get(client, path)
    assert response.status_code == 200
    title, description = tag(page, r"<title>(.*?)</title>"), tag(page, r'<meta name="description" content="([^"]*)"')
    assert "SatTrack" in title and 20 <= len(title) <= 72
    assert 60 <= len(description) <= 190
    assert tag(page, r'<link rel="canonical" href="([^"]*)"') == SITE + path
    assert tag(page, r'property="og:title" content="([^"]*)"') == title
    assert tag(page, r'property="og:description" content="([^"]*)"') == description
    assert tag(page, r'property="og:url" content="([^"]*)"') == SITE + path
    assert tag(page, r"<h1[^>]*>(.*?)</h1>").strip()
    assert len(words(page)) >= 50
    links = set(re.findall(r'<li><a href="([^"]+)"', page))
    assert {"/sat_visualisation", "/passes", "/launches", "/fleets", "/in-orbit", "/re-entries", "/what-satellites-do", "/data"} - {path} <= links
    assert 'id="react-entry-point"' in page and page.index('id="st-intro"') < page.index('id="react-entry-point"')


def test_no_two_pages_share_a_title_or_description(client):
    pages = [get(client, p)[1] for p in PAGES]
    assert len({tag(p, r"<title>(.*?)</title>") for p in pages}) == len(PAGES)
    assert len({tag(p, r'<meta name="description" content="([^"]*)"') for p in pages}) == len(PAGES)


def test_every_link_leads_to_a_page(client):
    links = {html.unescape(h) for h in re.findall(r'<li><a href="([^"]+)"', get(client, "/")[1])}
    for href in {h for h in links if h.startswith("/")}:   # the rest are the footer's links to GitHub and the documentation
        assert client.get(href, follow_redirects=True).status_code == 200, href


def test_the_figures_are_the_datas_own(client):
    objects = json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))["records"]
    assert f"{len(objects):,} tracked objects" in " ".join(words(get(client, "/")[1]))


def test_a_page_still_speaks_when_the_data_is_missing():
    from app.core import page_intro
    for path in PAGES:
        page = page_intro.intro(path, {})
        said = " ".join([page["title"], page["description"], *page["text"]])
        assert page["text"] and "None" not in said and "{" not in said and "  " not in said, path


def test_the_words_keep_the_rules(client):
    said = " ".join(" ".join(words(get(client, p)[1])) for p in PAGES)
    assert not re.search(r"\bD-\d{3}\b|roadmap|decision record", said)
    close = " ".join(words(get(client, "/in-orbit/close-passes")[1]))
    assert "not a collision warning" in close and "must not be used to assess collision risk" in close


@pytest.mark.parametrize("path", ["/nope", "/trackers", "/events/countries", "/in-orbit/nope", "/re-entries/abc", "/wp-login.php"])
def test_an_unknown_address_is_a_404_with_a_way_back(client, path):
    response, page = get(client, path)
    assert response.status_code == 404
    assert '<meta name="robots" content="noindex">' in page and "There’s no page at this address" in page
    assert 'href="/sat_visualisation"' in page and 'rel="canonical"' not in page


def test_a_trailing_slash_and_one_objects_page(client):
    for path in ("/in-orbit", "/in-orbit/growth"):
        _, page = get(client, path + "/")
        assert tag(page, r'<link rel="canonical" href="([^"]*)"') == SITE + path
    response, page = get(client, "/in-orbit/orbit-history/25544")
    assert response.status_code == 200 and "25544" in tag(page, r"<title>(.*?)</title>")
    assert tag(page, r'<link rel="canonical" href="([^"]*)"') == SITE + "/in-orbit/orbit-history/25544"


def test_an_objects_name_cannot_break_the_page():
    from app.core import page_intro

    from app.core.explore_forecasts import Forecasts
    message = {"tip_message_id": 1, "satcat_id": 5, "object_name": '</title><script>alert("x")</script>', "object_type": "DEBRIS",
               "message_epoch": "2026-12-05T10:00:00", "predicted_decay_epoch": "2026-12-05T12:00:00", "decay_window_minutes": 30,
               "flag_latest_message": 1}
    page = page_intro.intro("/re-entries/5", {"forecasts": Forecasts({"records": [message]})})
    assert "alert" in page_intro.head_html(page) and "<script>" not in page_intro.head_html(page) + page_intro.intro_html(page)


def test_the_front_page_describes_the_site_as_data(client):
    block = re.findall(r'<script type="application/ld\+json">(.*?)</script>', get(client, "/")[1], flags=re.S)
    assert len(block) == 1
    data = json.loads(block[0])
    assert (data["@type"], data["name"], data["url"]) == ("WebSite", "SatTrack", SITE + "/")
    assert "ld+json" not in get(client, "/faq")[1]


def test_llms_txt_lists_real_pages(client):
    response, text = get(client, "/llms.txt")
    assert response.status_code == 200 and response.mimetype == "text/plain" and text.startswith("# SatTrack\n")
    listed = re.findall(rf"\({SITE}(/[^)]*)\)", text)
    assert {"/tracker", "/sat_visualisation", "/fleets", "/data"} <= set(listed)
    for path in listed:
        assert client.get(path, follow_redirects=True).status_code == 200, path

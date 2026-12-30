"""The Events pages moved from /explore/ to /events/ (D-108; owner, 19 Dec 2026: "Move to /events/, redirect old").

Scope: each old address answers with a permanent redirect (301 for GET and HEAD, 308 otherwise) to its new address
before Dash renders, keeping the sub-path, a trailing slash and the query string as sent; other Explore addresses and
the fragment endpoints are not redirected; plain HTTP goes to HTTPS first; each new address renders its page and
lights the right menu; and nothing the app draws (the bar, every page, every Explore fragment, the sitemap) or ships
(app/, assets/, static/ outside the vendored files, run_app.py) still links to an old address. The browser keeping the
#hash across the redirect: tests/e2e/test_explore_forecasts.py and tests/e2e/test_close_passes.py.
Expected addresses are written out by hand, not built with the app's helper.
"""
import json
import re

import plotly
import pytest

from _support import REPO_ROOT
from tests.app.test_pages import by_id, links, page

# old addresses: the Events pages' /explore/ ones (D-108), and /events/reentries itself, now Re-entries in numbers at
# /explore/reentries under History (owner, 24 Dec 2026; D-123)
OLD = re.compile(r"/explore/(?:reentries/[\w-]|close-passes(?![\w-]))|/events/reentries(?![\w/-])")

MOVES = [
    ("/events/reentries", "/explore/reentries"),    # Re-entries in numbers, under History (D-123)
    ("/events/reentries/", "/explore/reentries"),
    ("/explore/reentries/soon", "/events/reentries/soon"),
    ("/explore/reentries/soon/", "/events/reentries/soon/"),
    ("/explore/reentries/soon/58000", "/events/reentries/58000"),   # an object's page: one address, forecast or fallen (D-138)
    ("/events/reentries/soon/58000", "/events/reentries/58000"),
    ("/events/reentries/soon/58000?from=map", "/events/reentries/58000?from=map"),
    ("/explore/reentries/history", "/events/reentries/history"),
    ("/explore/close-passes", "/events/close-passes"),
    ("/explore/close-passes/", "/events/close-passes/"),
    # query strings go through as sent (not re-quoted)
    ("/explore/reentries/soon?sort=window&q=ISS%20%28ZARYA%29", "/events/reentries/soon?sort=window&q=ISS%20%28ZARYA%29"),
    ("/explore/close-passes?pair=25544-48274&km=5", "/events/close-passes?pair=25544-48274&km=5"),
    ("/events/reentries?sort=year", "/explore/reentries?sort=year"),
]


@pytest.mark.parametrize("old, new", MOVES)
def test_old_address_redirects_permanently(client, old, new):
    resp = client.get(old)
    assert resp.status_code == 301
    assert resp.headers["Location"] == new


@pytest.mark.parametrize("old, new", [MOVES[2], ("/explore/close-passes", "/events/close-passes")])
def test_head_is_redirected_with_301_and_post_with_308(client, old, new):
    assert (client.head(old).status_code, client.head(old).headers["Location"]) == (301, new)
    resp = client.post(old, data="{}", content_type="application/json")
    assert (resp.status_code, resp.headers["Location"]) == (308, new)


@pytest.mark.parametrize("path", [
    "/explore", "/explore/", "/explore/countries", "/explore/junk",
    "/explore/fragment/summary", "/explore/fragment/reentries/overview", "/explore/fragment/reentries/soon",
    "/explore/fragment/close-passes", "/explore/reentries", "/explore/reentries/", "/events/reentries/soon",
    "/events/close-passes"])
def test_other_addresses_are_not_redirected(client, path):
    resp = client.get(path)
    assert resp.status_code == 200 and "Location" not in resp.headers


@pytest.mark.parametrize("path", ["/explore/reentriesx", "/explore/close-passes-x"])
def test_an_address_that_only_starts_like_a_moved_one_is_not_found(client, path):
    resp = client.get(path)
    assert resp.status_code == 404 and "Location" not in resp.headers   # D-132: was the History summary with a 200


def test_plain_http_goes_to_https_first(client):
    """Heroku's router reports the scheme in X-Forwarded-Proto (D-074): one hop to HTTPS, then one to /events/."""
    resp = client.get("/explore/reentries/soon?x=1", base_url="http://www.sattrackapp.com",
                      headers={"X-Forwarded-Proto": "http"})
    assert (resp.status_code, resp.headers["Location"]) == (301, "https://www.sattrackapp.com/explore/reentries/soon?x=1")
    resp = client.get("/explore/reentries/soon?x=1", base_url="https://www.sattrackapp.com",
                      headers={"X-Forwarded-Proto": "https"})
    assert (resp.status_code, resp.headers["Location"]) == (301, "/events/reentries/soon?x=1")


@pytest.mark.parametrize("path, cid", [
    ("/explore/reentries", "page-explore-reentries"),   # Re-entries in numbers (D-123)
    ("/events/reentries/soon", "page-explore-reentries-soon"),
    ("/events/reentries/history", "page-explore-reentries-history"),
    ("/events/close-passes", "page-explore-close-passes"),
])
def test_new_address_renders_its_page(client, callbacks, path, cid):
    assert client.get(path).status_code == 200
    assert by_id(page(callbacks, path), cid)["props"]["data-st-fragment"].startswith("/explore/fragment/")


def test_an_events_address_that_is_no_events_page_shows_the_explore_summary(app_module):
    """As an unknown /explore/<view> does; an Explore view is not served under /events/."""
    def as_json(component):
        return json.dumps(component, cls=plotly.utils.PlotlyJSONEncoder, sort_keys=True)
    summary = as_json(app_module.create_explore_layout(None))
    for path in ("/events/no-such-page", "/events/countries", "/events/junk/"):
        assert as_json(app_module.display_page(path)) == summary


# /events/reentries and /events/reentries/history: tests/app/test_callback_navbar.py test_active_link checks every
# label's state for them, these two included (23 Dec 2026: no longer checked twice)
@pytest.mark.parametrize("path, events, history", [
    ("/events/reentries/", True, False),          # Re-entries in numbers: an /events/ page lights Events (D-115)
    ("/events/reentries/soon", True, False),
    ("/events/reentries/soon/58000", True, False),
    ("/events/close-passes", True, False),
    ("/events/countries", False, True),           # no Events page: the Explore summary is shown, History is lit
    ("/explore/junk", False, True),
])
def test_the_right_label_is_lit(callbacks, path, events, history):
    status, out = callbacks.call("nav-home", "url.pathname", **{"url.pathname": path})
    assert status == 200
    assert out["nav-events.active"] is events and out["nav-history.active"] is history


def test_the_links_to_events_pages_use_the_new_addresses():
    """The Events pages' links (now the Events page's cards and the search's pages, D-121) use /events/ addresses."""
    from app.layouts.layout_navbar import close_pass_links, events_links
    assert [href for _, _, href in events_links() + close_pass_links()] == [
        "/explore/reentries", "/events/reentries/soon", "/events/reentries/history", "/events/close-passes"]


# ---- no link to an old address anywhere --------------------------------------------------------------------------

PAGES = ["/", "/sat_visualisation", "/passes", "/events", "/explore", "/explore/countries", "/explore/launches", "/explore/junk",
         "/explore/reentries", "/events/reentries/soon", "/events/reentries/history", "/events/close-passes",
         "/sources", "/faq", "/about"]


def test_no_rendered_page_links_to_an_old_address(client, callbacks):
    shell = client.get("/_dash-layout").get_data(as_text=True)
    assert not OLD.findall(shell), "the page shell (top bar, footer)"
    for path in PAGES:
        tree = page(callbacks, path)
        assert not [h for h in links(tree) if OLD.search(h)], path
        assert not OLD.findall(json.dumps(tree, cls=plotly.utils.PlotlyJSONEncoder)), path


def test_no_fragment_links_to_an_old_address(client, app_module, soon_ids):
    views = sorted(app_module.app_data["data"]["explore_html"])
    assert {"summary", "reentries", "close-passes"} <= set(views)
    paths = [f"/explore/fragment/{v}" for v in views]
    paths += [f"/explore/fragment/reentries/{p}" for p in ("overview", "soon", "history")]
    paths += [f"/explore/fragment/reentries/{sid}" for sid in soon_ids[:3]]
    for path in paths:
        resp = client.get(path)
        assert resp.status_code == 200, path
        assert not OLD.findall(resp.get_data(as_text=True)), path
    sitemap = client.get("/sitemap.xml").get_data(as_text=True)
    assert "/explore/reentries</loc>" in sitemap and not OLD.findall(sitemap)


def test_no_source_file_names_an_old_address():
    """What the app ships: Python, scripts, styles (vendored third-party files aside). moved_to builds the old
    addresses from their parts, so it never names one."""
    files = [REPO_ROOT / "run_app.py", REPO_ROOT / "run_app_dev.py"]
    files += [p for d in ("app", "assets", "static") for p in (REPO_ROOT / d).rglob("*")
              if p.is_file() and p.suffix in (".py", ".js", ".css", ".html", ".json", ".txt", ".xml")
              and "vendor" not in p.relative_to(REPO_ROOT).parts]
    named = [str(p.relative_to(REPO_ROOT)) for p in files if OLD.search(p.read_text(encoding="utf-8", errors="ignore"))]
    assert not named


@pytest.fixture()   # not module-wide: the page is read with its clock frozen
def soon_ids(client):
    """SATCAT numbers on the Coming down soon page (its per-object links)."""
    html = client.get("/explore/fragment/reentries/soon").get_data(as_text=True)
    ids = [str(o["id"]) for o in json.loads(re.search(r'id="fx-data">(.*?)</script>', html, re.S).group(1).replace("<\\/", "</"))["soon"]]
    assert ids
    return list(dict.fromkeys(ids))


# ---- crumbs: the Events pages say Events, the Explore pages Explore (D-115) -------------------------------------

CRUMBS = re.compile(r'<div class="x-crumbs">(.*?)</div>', re.S)


def crumbs_of(client, path):
    """The crumbs line of a fragment as (its text with tags stripped, the links in it)."""
    resp = client.get(path)
    assert resp.status_code == 200, path
    line = CRUMBS.search(resp.get_data(as_text=True))
    assert line, path
    return re.sub(r"<[^>]+>", "", line.group(1)).strip(), re.findall(r'href="([^"]+)"', line.group(1))


@pytest.mark.parametrize("fragment, words", [
    ("reentries", "Events / Re-entries"),             # the D-075 view: /events/reentries with no forecasts published
    ("reentries/soon", "Events / Re-entries"),
    ("reentries/history", "Events / Re-entries"),
    ("close-passes", "Events / Close passes"),
])
def test_every_events_page_says_events_and_links_to_the_events_page(client, fragment, words):
    assert crumbs_of(client, f"/explore/fragment/{fragment}") == (words, ["/events"])


def test_a_forecast_page_says_events(client, soon_ids):
    for sid in soon_ids[:2]:
        assert crumbs_of(client, f"/explore/fragment/reentries/{sid}") == ("Events / Re-entries", ["/events"])


def test_re_entries_without_forecasts_says_events():
    """The D-075 view, drawn at /events/reentries when no forecasts are published, carries the same Events crumbs."""
    from app.core.explore_reentries import CRUMBS as RX
    assert RX == '<div class="crumbs"><a href="/events">Events</a> <span>/</span> Re-entries</div>'


@pytest.mark.parametrize("view, name", [("countries", "Countries"), ("launches", "Launches"), ("junk", "Space junk")])
def test_explore_pages_still_say_explore(client, view, name):
    assert crumbs_of(client, f"/explore/fragment/{view}") == (f"Explore / {name}", ["/explore"])


def test_re_entries_in_numbers_is_served_under_history(client, callbacks):
    """An aggregate, so a History page (owner, 24 Dec 2026: "Yes - move it asap"; D-123): /explore/reentries, Explore
    crumbs as the other History views, History lit; its old address /events/reentries redirects there."""
    assert crumbs_of(client, "/explore/fragment/reentries/overview") == ("Explore / Re-entries in numbers", ["/explore"])
    status, out = callbacks.call("nav-home", "url.pathname", **{"url.pathname": "/explore/reentries"})
    assert (out["nav-events.active"], out["nav-history.active"]) == (False, True)
    resp = client.get("/events/reentries")
    assert (resp.status_code, resp.headers["Location"]) == (301, "/explore/reentries")


@pytest.mark.parametrize("path", ["/events/reentries/soon", "/events/reentries/soon/58000",
                                  "/events/reentries/history", "/events/close-passes", "/events/orbit-changes",
                                  "/events/orbit-history"])
def test_every_events_page_lights_events_not_history(callbacks, path):
    status, out = callbacks.call("nav-home", "url.pathname", **{"url.pathname": path})
    assert status == 200
    assert (out["nav-events.active"], out["nav-history.active"]) == (True, False)


@pytest.mark.parametrize("path", ["/explore", "/explore/countries", "/explore/junk/", "/explore/orbit-changes"])
def test_explore_pages_light_history_not_events(callbacks, path):
    status, out = callbacks.call("nav-home", "url.pathname", **{"url.pathname": path})
    assert status == 200
    assert (out["nav-events.active"], out["nav-history.active"]) == (False, True)

"""Every address that moved with the menu by topic (D-147) answers with one permanent redirect to its new address, and
the new address has a page. The list is app/core/addresses.py's own, which the server redirects from."""
import json
import re

import plotly
import pytest

from _support import REPO_ROOT
from app.core import addresses

MOVES = addresses.examples()


def test_the_list_holds_every_page_that_moved():
    assert len(addresses.MOVED) == 18 and len(MOVES) == len(addresses.MOVED) + len(addresses.LEGACY) + len(addresses.UNDER) + 1
    assert all(old.startswith(("/events", "/explore")) for old, _ in MOVES)
    assert not any(new.startswith(("/events", "/explore")) for _, new in MOVES)


@pytest.mark.parametrize("old, new", MOVES)
def test_an_old_address_redirects_once_to_its_new_one(client, old, new):
    for asked, want in ((old, new), (old + "/", new), (old + "?year=2026&x=a%20b", new + "?year=2026&x=a%20b")):
        if asked.endswith(".ics/"):
            continue
        r = client.get(asked)
        assert r.status_code == 301 and r.headers["Location"].split("://", 1)[-1].endswith(want), (asked, r.status_code, r.headers.get("Location"))
        assert addresses.moved_to(want.split("?")[0]) is None, f"{want} would redirect again"
    assert client.post(old).status_code == 308   # also permanent, and keeps the method


@pytest.mark.parametrize("old, new", list(addresses.MOVED.items()) + list(addresses.LEGACY.items()))
def test_a_moved_page_is_there_at_its_new_address(client, old, new):
    r = client.get(new)
    assert r.status_code == 200, new
    assert f'<link rel="canonical" href="https://www.sattrackapp.com{new if new != "/" else "/"}">' in r.get_data(as_text=True)


def test_the_old_over_time_tab_of_launches_leads_to_who_launched_the_most(client):
    r = client.get("/explore/launches?view=over-time")
    assert r.status_code == 301 and r.headers["Location"].endswith("/launches/every?view=countries")


@pytest.mark.parametrize("path", ["/explore/fragment/growth", "/satellite/25544", "/passes", "/fleets", "/data", "/radio", "/in-orbit", "/launches", "/re-entries"])
def test_nothing_else_is_redirected(path):
    assert addresses.moved_to(path) is None


@pytest.mark.parametrize("path", ["/events/nothing", "/explore/nothing", "/explore/launches/x", "/events/launches/a/b"])
def test_an_old_address_that_never_was_is_still_not_found(client, path):
    assert client.get(path).status_code == 404


def test_plain_http_goes_to_https_first(client):
    """Heroku's router reports the scheme in X-Forwarded-Proto (D-074): one hop to HTTPS, then one to the new address."""
    resp = client.get("/explore/reentries/soon?x=1", base_url="http://www.sattrackapp.com", headers={"X-Forwarded-Proto": "http"})
    assert (resp.status_code, resp.headers["Location"]) == (301, "https://www.sattrackapp.com/explore/reentries/soon?x=1")
    resp = client.get("/explore/reentries/soon?x=1", base_url="https://www.sattrackapp.com", headers={"X-Forwarded-Proto": "https"})
    assert (resp.status_code, resp.headers["Location"]) == (301, "/re-entries/soon?x=1")


def test_head_is_redirected_too(client):
    resp = client.head("/events/close-passes")
    assert (resp.status_code, resp.headers["Location"]) == (301, "/in-orbit/close-passes")


@pytest.mark.parametrize("path, cid", [
    ("/re-entries/numbers", "page-explore-reentries"), ("/re-entries/soon", "page-explore-reentries-soon"), ("/re-entries/past", "page-explore-reentries-history"),
    ("/in-orbit/close-passes", "page-explore-close-passes"), ("/in-orbit/growth", "page-explore-growth"), ("/in-orbit/junk", "page-explore-junk"),
    ("/launches/left-in-orbit", "page-explore-launches"), ("/launches/every", "page-events-launches-every"), ("/launches/upcoming", "page-events-launches"),
    ("/launches/rockets", "page-events-launches-rockets")])
def test_a_new_address_draws_its_own_page(client, callbacks, path, cid):
    from tests.app.test_pages import by_id, page
    assert client.get(path).status_code == 200
    assert by_id(page(callbacks, path), cid) is not None


# ---- nothing still links to an old address ----------------------------------------------------------------------------

# an old address as a link would name it; the fragment endpoints (/explore/fragment/...) are the pages' own files, not pages
OLD = re.compile(r"""(?<![\w.])/(?:events|explore)(?![\w.]|/fragment)""")
PAGES = ["/", "/sat_visualisation", "/passes", "/in-orbit/growth", "/in-orbit/countries", "/launches/left-in-orbit", "/in-orbit/junk", "/re-entries/numbers",
         "/re-entries/soon", "/re-entries/past", "/in-orbit/close-passes", "/launches/upcoming", "/launches/rockets", "/sources", "/faq", "/about"]
SERVER = ["/launches", "/re-entries", "/in-orbit", "/fleets", "/fleets/starlink", "/what-satellites-do", "/data", "/data/api", "/data/cite", "/radio", "/for", "/sitemap.xml", "/llms.txt", "/robots.txt"]


def test_no_page_links_to_an_old_address(client, callbacks):
    from tests.app.test_pages import page
    assert not OLD.findall(client.get("/_dash-layout").get_data(as_text=True)), "the page shell (top bar, footer)"
    for path in PAGES:
        assert not OLD.findall(json.dumps(page(callbacks, path), cls=plotly.utils.PlotlyJSONEncoder)), path
    for path in SERVER + PAGES:
        resp = client.get(path)
        assert resp.status_code == 200 and not OLD.findall(resp.get_data(as_text=True)), path


def test_no_fragment_links_to_an_old_address(client, app_module):
    views = sorted(app_module.app_data["data"]["explore_html"])
    assert {"growth", "reentries", "close-passes"} <= set(views)
    paths = [f"/explore/fragment/{v}" for v in views] + [f"/explore/fragment/reentries/{p}" for p in ("overview", "soon", "history")]
    paths += ["/explore/fragment/launches/every", "/explore/fragment/launches/1958-bet"]
    for path in paths:
        resp = client.get(path)
        assert resp.status_code == 200, path
        assert not OLD.findall(resp.get_data(as_text=True).replace("/explore/fragment", "")), path


def test_no_shipped_file_names_an_old_address():
    """What the app ships: Python, scripts, styles (vendored third-party files aside). Only the list of moved addresses
    names them."""
    files = [REPO_ROOT / "run_app.py", REPO_ROOT / "run_app_dev.py"]
    files += [p for d in ("app", "assets", "static") for p in (REPO_ROOT / d).rglob("*")
              if p.is_file() and p.suffix in (".py", ".js", ".css", ".html", ".json", ".txt", ".xml")
              and not {"vendor", "Archive"} & set(p.relative_to(REPO_ROOT).parts)]
    named = [str(p.relative_to(REPO_ROOT)) for p in files if p.name != "addresses.py" and OLD.search(p.read_text(encoding="utf-8", errors="ignore"))]
    assert not named

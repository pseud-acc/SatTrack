"""Page tests: the home page and the Explore, Sources and FAQ pages (D-059), through the router callback
(/_dash-update-component), on the sample data.

Scope: the hero's figures are the sample's own, worked out here with plain pandas (never with the app's summary
code), in the agreed wording; the home page is the hero, the quick links and one way into Explore; every link on the
pages leads to a page the router knows, the tracker, or an external publisher; each Explore page and the FAQ fetches
its server-drawn view (the views themselves: tests/app/test_explore.py); the credits and the conjunction caution; no
claim the app can't back ("open source" waits for the licence task, 3.7).
"""
import gzip
import json
import re

import pandas as pd
import pytest
from plotly.utils import PlotlyJSONEncoder

from _support import APP_DATA_DIR, objects_sample
from app.callbacks.callback_navbar import page_for
from app.core.catalogue_summary import VIEWS


def text(children):
    if children is None:
        return ""
    if isinstance(children, (str, int, float)):
        return str(children)
    if isinstance(children, list):
        return " ".join(text(c) for c in children)
    return text(children.get("props", {}).get("children"))


def prose(children):
    """text() as a reader sees it: single spaces, no space before a full stop."""
    return re.sub(r"\s+", " ", text(children)).replace(" .", ".").strip()


def walk(node):
    if isinstance(node, list):
        for c in node:
            yield from walk(c)
    elif isinstance(node, dict):
        yield node
        yield from walk(node.get("props", {}).get("children"))


def page(callbacks, path):
    status, out = callbacks.call("page-content", "url.pathname", **{"url.pathname": path})
    assert status == 200
    return out["page-content.children"]


def by_id(tree, cid):
    return next(n for n in walk(tree) if n.get("props", {}).get("id") == cid)


def links(tree):
    return [n["props"]["href"] for n in walk(tree) if isinstance(n.get("props", {}).get("href"), str)]


@pytest.fixture(scope="module")
def objects():
    return objects_sample()


@pytest.fixture(scope="module")
def details():
    doc = json.loads(gzip.decompress((APP_DATA_DIR / "object_detail.json.gz").read_bytes()))
    return pd.DataFrame.from_records(doc["records"])


@pytest.fixture(scope="module")
def working(objects):
    return objects[(objects["object_type"] == "PAYLOAD") & (objects["operational_status"] == "Active")]


def test_hero_states_the_samples_own_numbers_in_the_agreed_words(callbacks, objects, working):
    home = page(callbacks, "/")
    assert text(by_id(home, "home-title")) == f"{len(objects):,} tracked objects in Earth orbit."
    assert text(by_id(home, "home-lede")) == (
        f"{len(working):,} working satellites, alongside inactive satellites, rocket bodies and debris. "
        "Explore them live on one globe, by owner, mission, constellation and orbit.")
    assert by_id(home, "get-started-button")["props"]["href"] == "/sat_visualisation"


@pytest.mark.parametrize("path", ["/", "/explore", "/sources", "/faq", "/about"] + [f"/explore/{k}" for k in VIEWS])
def test_every_link_leads_somewhere(callbacks, path):
    """No dead links: internal links go to a page the router knows (not the home page by default), the tracker (with
    or without a selection hash), or a publisher's site."""
    for href in links(page(callbacks, path)):
        if href.startswith("https://"):
            continue
        target = href.split("#")[0]
        assert target == "/" or page_for(target) != "home", href
        if target.startswith("/explore/"):
            from app.core.state import get_app_data
            drawn = get_app_data()["data"].get("explore_html", {})
            assert target.split("/explore/")[1] in set(VIEWS) | set(drawn) - {"quick", "faq"}, href
        if "#" in href:
            assert re.fullmatch(r"/sat_visualisation#v=1&sat=[1-9][0-9]*", href), href


def test_home_is_the_hero_the_quick_links_and_one_way_into_explore(callbacks):
    """Owner, 29 Nov: a minimal home page. No tiles, records strip or second button; the quick links are drawn by
    the server (tests/app/test_explore.py) and fetched into #home-quick. While the Re-entries view is new it is
    flagged on its own row above the way into Explore (owner, 5 Dec 2026; D-075), with the last 12 months' count."""
    home = page(callbacks, "/")
    assert by_id(home, "home-quick")["props"]["data-st-fragment"] == "/explore/fragment/quick"
    assert by_id(home, "home-explore")["props"]["href"] == "/explore"
    ids = {n.get("props", {}).get("id") for n in walk(home)}
    assert not {i for i in ids if isinstance(i, str) and (i.startswith("tile-") or i == "home-records")}
    assert [h for h in links(home) if h.startswith("/")] == ["/sat_visualisation", "/explore/reentries", "/explore", "/sources"]
    from tests.app.test_explore_reentries import records
    assert f"{len(records('reentries_recent')):,} objects came down in the last 12 months" in text(by_id(home, "home-reentries"))


def test_quick_links_offer_only_what_the_data_holds(client, objects):
    """A quick link is shown only if its object or group is in the data, so none can lead nowhere."""
    import html as html_lib
    text = html_lib.unescape(client.get("/explore/fragment/quick").get_data(as_text=True))
    ids = set(objects["satcat_id"])
    for satcat_id in (25544, 48274, 20580, 25867):
        assert (f"#v=1&sat={satcat_id}" in text) == (satcat_id in ids), satcat_id
    constellations = set(objects["satellite_constellation_name"].dropna())
    for name in ("Starlink", "OneWeb"):
        assert (f"?constellation={name}" in text) == (name in constellations), name
    systems = {s for v in objects["satellite_system_names"] for s in (v or [])}
    for name in ("GPS", "Galileo"):
        assert (f"?system={name}" in text) == (name in systems), name


DRAWN = ["countries", "launches", "orbits", "missions", "constellations", "systems", "operators", "junk"]


@pytest.mark.parametrize("path,view", [("/explore", "summary"), ("/faq", "faq")] + [(f"/explore/{k}", k) for k in DRAWN])
def test_a_page_fetches_its_view(callbacks, path, view):
    """Each Explore page and the FAQ is a host element that assets/09_explore.js fills from the server-drawn view."""
    hosts = [n["props"]["data-st-fragment"] for n in walk({"props": {"children": page(callbacks, path)}})
             if "data-st-fragment" in n.get("props", {})]
    assert hosts == [f"/explore/fragment/{view}"]


def test_explore_menu_lists_every_view():
    from app.layouts.layout_pages import explore_links
    assert [(key, href) for key, _, href, _ in explore_links()] == [("summary", "/explore")] + [
        (k, f"/explore/{k}") for k in ("constellations", "systems", "operators", "countries", "missions", "orbits",
                                       "launches", "junk", "reentries")]


def test_sources_credits_the_publishers_and_keeps_the_caution(callbacks):
    tree = page(callbacks, "/sources")
    whole = text(tree)
    for credit in ("USSPACECOM via Space-Track.org", "GCAT (J. McDowell, planet4589.org)", "CelesTrak (Dr T.S. Kelso)",
                   "CC BY 4.0"):
        assert credit in whole
    assert text(by_id(tree, "sources-caution")) == (
        "Public element sets must not be used for conjunction (collision) assessment.")


def test_about_names_the_creator_links_the_repo_and_leaves_the_credits_to_sources(callbacks):
    """D-071 (owner, 1 Dec 2026): the creator's name and role only (no picture, no LinkedIn or email); the repo and
    its issues. Look refresh (owner, 12 Dec 2026): a short credits line, the publishers' own attribution lines, that
    links to Sources for the full credits, licences and the caution (the caution itself stays on Sources)."""
    tree = page(callbacks, "/about")
    assert text(by_id(tree, "about-creator")) == "Francis Nwobu Creator and maintainer"
    assert by_id(tree, "about-repo")["props"]["href"] == "https://github.com/pseud-acc/SatTrack"
    assert by_id(tree, "about-issues")["props"]["href"] == "https://github.com/pseud-acc/SatTrack/issues"
    assert by_id(tree, "about-sources")["props"]["href"] == "/sources"
    assert sorted(links(tree)) == sorted(["https://github.com/pseud-acc/SatTrack",
                                          "https://github.com/pseud-acc/SatTrack/issues", "/sources",
                                          "https://github.com/pseud-acc/SatTrack/blob/main/LICENSE",
                                          "https://github.com/pseud-acc/SatTrack"])
    whole = text(tree)
    for repeated in ("conjunction", "linkedin", "@"):
        assert repeated.lower() not in whole.lower(), repeated
    credits = text(by_id(tree, "about-credits"))
    for credit in ("USSPACECOM via Space-Track.org", "GCAT (J. McDowell, planet4589.org), CC BY 4.0",
                   "CelesTrak (Dr T.S. Kelso)", "NASA/Goddard Space Flight Center Scientific Visualization Studio",
                   "NASA Earth Observatory, Black Marble 2016"):
        assert credit in credits, credit
    assert not [n for n in walk(tree) if n.get("type") == "Img"]


def test_about_states_the_licence_and_offers_the_source_of_the_running_build(callbacks):
    """AGPL-3.0-only, section 13 (D-036, roadmap 3.7): the About page names the licence and links to the source. In a
    working copy the build is unknown (build_info.txt keeps git's placeholders), so the link is the repo itself."""
    tree = page(callbacks, "/about")
    assert by_id(tree, "about-licence")["props"]["href"] == "https://github.com/pseud-acc/SatTrack/blob/main/LICENSE"
    assert prose(by_id(tree, "about-licence-text")) == (
        "SatTrack is free software under the GNU Affero General Public License, version 3 only. "
        "The source code is on the main branch.")
    assert by_id(tree, "about-source")["props"]["href"] == "https://github.com/pseud-acc/SatTrack"


def test_about_source_link_names_the_deployed_commit():
    """A deployed build (git archive fills build_info.txt, D-066) links to the tree of that exact commit."""
    from app.layouts.layout_pages import _licence_paragraph
    commit = "0123456789abcdef0123456789abcdef01234567"
    tree = _licence_paragraph({"commit": commit, "short": commit[:7], "date": "13 Dec 2026"}).to_plotly_json()
    tree = json.loads(json.dumps(tree, cls=PlotlyJSONEncoder))
    assert by_id(tree, "about-source")["props"]["href"] == f"https://github.com/pseud-acc/SatTrack/tree/{commit}"
    assert prose(by_id(tree, "about-licence-text")).endswith("The source code of the version you are using is "
                                                            "build 0123456.")


@pytest.mark.parametrize("path", ["/", "/sources", "/about"])
def test_no_claim_the_app_cannot_back(callbacks, path):
    whole = text(page(callbacks, path)).lower()
    for claim in ("open source", "open-source", "pass overhead", "15,000+"):
        assert claim not in whole

"""Page tests: the home page and the Explore, Sources and FAQ pages (D-059), through the router callback
(/_dash-update-component), on the sample data.

Scope (the home page itself: tests/app/test_home.py): every link on the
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

from _support import APP_DATA_DIR, REPO_ROOT, objects_sample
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
    return re.sub(r"\s+", " ", text(children)).replace(" .", ".").replace(" ,", ",").strip()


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


@pytest.mark.parametrize("path", ["/", "/in-orbit/growth", "/sources", "/faq", "/about"] + [f"/in-orbit/{k}" for k in VIEWS])
def test_every_link_leads_somewhere(client, callbacks, path):
    """No dead links: internal links go to a page the router knows (not the home page by default), the tracker (with
    or without a selection hash), or a publisher's site."""
    for href in links(page(callbacks, path)):
        if href.startswith("https://"):
            continue
        target = href.split("#")[0].split("?")[0]
        if target in ("/fleets", "/radio", "/data/api") or target.startswith("/what-satellites-do"):   # server-written pages, not the router's
            assert client.get(target).status_code == 200, href
            continue
        assert target == "/" or page_for(target) != "home", href
        if target.startswith("/in-orbit/"):
            from app.core.state import get_app_data
            drawn = get_app_data()["data"].get("explore_html", {})
            view = target.split("/in-orbit/")[1]
            if view.startswith("reentries/"):   # the Events pages under Re-entries (D-077): only with the forecasts
                assert get_app_data()["data"].get("forecasts") is not None and view in ("reentries/soon", "reentries/history"), href
                view = "reentries"
            assert view in set(VIEWS) | set(drawn) - {"faq"}, href
        if "#" in href:
            assert re.fullmatch(r"/sat_visualisation#v=1&sat=[1-9][0-9]*", href), href


DRAWN = ["countries", "launches", "orbits", "missions", "constellations", "systems", "junk"]


@pytest.mark.parametrize("path,view", [("/in-orbit/growth", "growth"), ("/faq", "faq")] + [(f"/in-orbit/{k}", k) for k in DRAWN])
def test_a_page_fetches_its_view(callbacks, path, view):
    """Each Explore page and the FAQ is a host element that assets/09_explore.js fills from the server-drawn view."""
    hosts = [n["props"]["data-st-fragment"] for n in walk({"props": {"children": page(callbacks, path)}})
             if "data-st-fragment" in n.get("props", {})]
    assert hosts == [f"/explore/fragment/{view}"]


def test_the_old_operators_page_shows_missions_and_operators_inside_the_app(callbacks):
    """D-114: the server redirects the old Operators address; a link to it inside the app draws the Missions page."""
    hosts = [n["props"]["data-st-fragment"] for n in walk({"props": {"children": page(callbacks, "/in-orbit/operators")}})
             if "data-st-fragment" in n.get("props", {})]
    assert hosts == ["/explore/fragment/missions"]


def test_explore_menu_lists_every_view():
    from app.layouts.layout_pages import explore_links
    assert [(key, href) for key, _, href, _ in explore_links()] == [("growth", "/in-orbit/growth")] + [
        (k, f"/in-orbit/{k}") for k in ("constellations", "systems", "countries", "missions", "orbits")] + [
        ("launches", "/launches/left-in-orbit"), ("junk", "/in-orbit/junk"), ("reentries", "/re-entries/numbers")]   # with their subjects (D-147)
    # Operators share the Missions page (D-114): one item, named for both
    assert [title for key, title, _, _ in explore_links() if key == "missions"] == ["Missions and operators"]


def test_sources_credits_the_publishers_and_keeps_the_caution(callbacks):
    tree = page(callbacks, "/sources")
    whole = text(tree)
    for credit in ("USSPACECOM via Space-Track.org", "GCAT (J. McDowell, planet4589.org)", "CelesTrak (Dr T.S. Kelso)",
                   "CC BY 4.0"):
        assert credit in whole
    assert text(by_id(tree, "sources-caution")) == (
        "Public element sets must not be used for conjunction (collision) assessment.")


def test_sources_names_every_publisher_the_pipeline_downloads_from(callbacks):
    """A source added to the pipeline without its card on Sources fails here. The register (app/core/sources.py REGISTER) says
    which addresses each source is downloaded from; every address the ingestion code names must be in one entry, or in
    NOT_SOURCES with the reason no visitor sees its data."""
    import re
    from pathlib import Path
    from app.core.sources import NOT_SOURCES, REGISTER
    by_host = {h: entry for entry in REGISTER for h in entry["hosts"]}
    assert not set(by_host) & set(NOT_SOURCES)
    code = Path(__file__).resolve().parents[2] / "pipeline" / "ingestion" / "sattrack_ingest"
    hosts = {h for p in code.rglob("*.py") for h in re.findall(r"https?://([A-Za-z0-9.-]+[A-Za-z0-9])", p.read_text(encoding="utf-8"))}
    assert {"www.space-track.org", "planet4589.org", "celestrak.org", "docs.fcc.gov"} <= hosts          # the reading works
    assert hosts <= set(by_host) | set(NOT_SOURCES), f"no entry in the register for {sorted(hosts - set(by_host) - set(NOT_SOURCES))}"
    tree = page(callbacks, "/sources")
    for host in hosts - set(NOT_SOURCES):
        entry = by_host[host]
        assert entry["who"] in text(by_id(tree, entry["id"])), host
    for package in ("pycountry", "GeoNames"):   # packaged lists, with no host in the code
        assert package in text(tree)


def test_the_sources_page_is_the_register_card_for_card(callbacks):
    """The page draws the register and nothing else, so the two can't drift: one card per entry, in its order, with its
    title, its publisher linked, and its words."""
    from app.core.sources import REGISTER
    tree = page(callbacks, "/sources")
    cards = [n for n in walk(tree) if n.get("type") == "Article"]
    assert [c["props"]["id"] for c in cards] == [e["id"] for e in REGISTER] and len({e["id"] for e in REGISTER}) == len(REGISTER)
    for card, entry in zip(cards, REGISTER):
        title, who = card["props"]["children"][:2]
        assert text(title) == entry["title"] and text(who) == entry["who"], entry["id"]
        hrefs = [n["props"]["href"] for n in walk(card) if n.get("type") == "A"]
        assert hrefs[0] == entry["href"] and entry["text"].strip() in text(card), entry["id"]
        assert entry["group"] in ("data", "pictures") and entry["href"].startswith("https://"), entry["id"]
    assert not any("wikipedia" in e["href"].lower() + e["text"].lower() for e in REGISTER)


def test_every_credit_a_dataset_carries_names_a_publisher_on_sources(callbacks):
    """Each dataset's header credits its publishers (pipeline/scripts/export_app_csvs.py, the *_ATTRIBUTION lists). A new
    dataset whose credit names nobody on the Sources page fails here. The publishers' names are read from the lines
    themselves: the words after the colon, up to the licence."""
    import ast
    from pathlib import Path
    tree = ast.parse((Path(__file__).resolve().parents[2] / "pipeline" / "scripts" / "export_app_csvs.py").read_text(encoding="utf-8"))
    lines = set()
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "").endswith("ATTRIBUTION"):
            lines |= {c.value for c in ast.walk(node.value) if isinstance(c, ast.Constant) and isinstance(c.value, str)}
    assert len(lines) >= 12 and "Satellite filings: US Federal Communications Commission (FCC)" in lines
    whole = text(page(callbacks, "/sources"))
    for line in sorted(lines):
        if line.startswith("Definitions:"):       # the groupings' definitions name their own publisher in each record
            continue
        publisher = line.split(": ", 1)[1].split(", CC BY")[0].replace(" (db.satnogs.org)", "").replace(" (TIP messages)", "")
        assert publisher in whole, line


def test_sources_names_the_fcc_and_says_what_it_covers(callbacks):
    """The US regulator in full, linked to the FCC, with the dataset's own credit, what a visitor gets and from when."""
    from app.core.sources import FCC_CREDIT
    card = by_id(page(callbacks, "/sources"), "sources-fcc")
    said = text(card)
    assert "US Federal Communications Commission (FCC)" in said and FCC_CREDIT in said
    assert "decisions on a fleet’s licences" in said and "since 1960" in said and "since January 2026" in said and "US satellite filings in Data" in said
    assert [n["props"]["href"] for n in walk(card) if n.get("type") == "A"] == ["https://www.fcc.gov"]


def test_every_source_is_a_card_and_none_is_in_the_text_above(callbacks):
    """Owner, 27 Dec 2026: a source named in a paragraph is hard to find, so each has a card that starts with its publisher."""
    tree = page(callbacks, "/sources")
    cards = [n for n in walk(tree) if n.get("type") == "Article"]
    assert len(cards) >= 19
    for card in cards:
        title, who = card["props"]["children"][:2]
        assert title["type"] == "H3" and who["props"]["className"] == "st-src-who", text(card)
    in_cards = {n["props"]["href"] for c in cards for n in walk(c) if n.get("type") == "A"}
    outside = [n["props"]["href"] for n in walk(tree) if n.get("type") == "A" and n["props"]["href"] not in in_cards]
    assert all("pseud-acc.github.io" in h for h in outside), outside   # only our own column definitions


def test_sources_carries_satcheckers_two_lines_word_for_word(callbacks):
    """D-096: the credit and the acknowledgement, the same words the pipeline writes into the data."""
    import ast
    from pathlib import Path
    from app.core import sources
    tree = ast.parse((Path(__file__).resolve().parents[2] / "pipeline" / "ingestion" / "sattrack_ingest" /
                      "orbit_history_products.py").read_text(encoding="utf-8"))
    theirs = {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
              and getattr(n.targets[0], "id", "").startswith("SATCHECKER_")}
    shown = text(by_id(page(callbacks, "/sources"), "sources-orbit-history"))
    for name in ("SATCHECKER_CREDIT", "SATCHECKER_ACKNOWLEDGEMENT"):
        assert getattr(sources, name) == theirs[name] and theirs[name] in shown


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
                   "NASA Earth Observatory, Black Marble 2016", "Sea ice: NASA AMSR2, a typical March"):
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
    for claim in ("open-source", "pass overhead", "15,000+"):
        assert claim not in whole
    # "open source" is backed since the licence task (3.7, D-036: AGPL-3.0, LICENSE): only ever said with the licence
    if "open source" in whole:
        assert "agpl-3.0" in whole and (REPO_ROOT / "LICENSE").read_text(encoding="utf-8").lstrip().startswith(
            "GNU AFFERO GENERAL PUBLIC LICENSE")

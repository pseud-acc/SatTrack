"""The Explore views and the questions and answers (D-059, 29 Nov redesign), on the
sample data.

Scope: the figures the views draw (app/core/explore_data.py) against plain pandas over the sample's datasets; the
fragments the server draws at start-up (/explore/fragment/<view>): every view is served, every link in one leads
somewhere and every tracker link sets a filter the panel really offers (no dead links); names are escaped; the
questions and answers quote the sample's own numbers and cite only published sources; a tracker link's query string
sets the panel; a catalogue too thin to draw falls back instead of stopping the app.
"""
import gzip
import html
import json
import re
from urllib.parse import parse_qs, urlsplit

import pandas as pd
import pytest

from _support import APP_DATA_DIR, objects_sample
from app.callbacks.callback_navbar import page_for

VIEWS = ["summary", "countries", "launches", "orbits", "missions", "constellations", "systems", "junk"]   # Operators: part of Missions (D-114)
# The five orbit classes (D-067), written out: the data's orbit_class codes and the full names the pages show
ORBIT_CLASSES = ["LEO", "MEO", "GSO", "GEO", "VHEO"]
ORBIT_NAMES = {"LEO": "Low Earth orbit", "MEO": "Medium Earth orbit", "GSO": "Geosynchronous orbit",
               "GEO": "Geostationary orbit", "VHEO": "Very high Earth orbit"}
# the publishers the answers may cite: space agencies, the UN, and the app's own data sources
SOURCE_HOSTS = {"www.esa.int", "sdup.esoc.esa.int", "orbitaldebris.jsc.nasa.gov", "science.nasa.gov", "spaceplace.nasa.gov",
                "www.nasa.gov", "www.gps.gov", "www.unoosa.org", "www.space-track.org", "planet4589.org", "celestrak.org",
                "www.iana.org",   # the time zone database behind the Passes page's rough guess (D-082)
                "www.ncei.noaa.gov",   # NOAA's World Magnetic Model, for Look now's true north (D-083)
                "www.naturalearthdata.com",   # the Passes page's place names (D-082, amended)
                "ntrs.nasa.gov"}   # NASA's technical reports: ODPO's size-brightness method behind the estimate (D-084)


def read(name):
    return json.loads(gzip.decompress((APP_DATA_DIR / name).read_bytes()))["records"]


@pytest.fixture(scope="module")
def objects():
    return objects_sample()


@pytest.fixture(scope="module")
def details():
    return pd.DataFrame.from_records(read("object_detail.json.gz"))


@pytest.fixture(scope="module")
def kinds(objects):
    """working / inactive / rocket body / debris for every object, stated here independently of the app."""
    payload = objects["object_type"] == "PAYLOAD"
    active = objects["operational_status"] == "Active"
    return pd.Series("d", index=objects.index).mask(objects["object_type"] == "ROCKET BODY", "r").mask(
        payload & ~active, "i").mask(payload & active, "w")


@pytest.fixture(scope="module")
def agg():
    from app.core.explore_data import build_explore
    return build_explore(read("objects.json.gz"), read("object_detail.json.gz"))


def fragment(client, view):
    response = client.get(f"/explore/fragment/{view}")
    assert response.status_code == 200, view
    return response.get_data(as_text=True)


def hrefs(text):
    """Every link's address. An SVG <use href="#..."> is a drawing reusing an outline in the page, not a link; it must
    name an element the fragment holds."""
    for ref in re.findall(r'<use href="#([^"]+)"', text):
        assert f'id="{ref}"' in text, ref
    return [html.unescape(h) for h in re.findall(r'<(?!use\b)[a-z]+\b[^>]*?\shref="([^"]*)"', text)]


def visible(text):
    """The fragment's text as a reader sees it: tags and soft hyphens out, entities decoded, spaces collapsed. A caveat
    behind an ⓘ (explore_panels.info) is hidden until asked for, so it is left out with its button."""
    text = re.sub(r'<button type="button" class="x-pn-info".*?</button><span class="x-pn-pop"[^>]*>.*?</span>', "", text)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).replace("­", "").split())


# ---- the figures ------------------------------------------------------------------------------------------------

def test_totals_count_every_object_once_by_kind(agg, objects, kinds):
    assert agg["tracked"] == len(objects)
    assert agg["totals"] == {k: int((kinds == k).sum()) for k in "wird"}


def test_groups_match_plain_counts(agg, objects, kinds):
    working = objects[kinds == "w"]
    for key, column in (("constellations", "satellite_constellation_name"), ("countries", "owner_country")):
        want = working[column].dropna().value_counts().to_dict()
        assert {r["name"]: r["w"] for r in agg[key] if r["w"]} == want, key
    for key, column in (("systems", "satellite_system_names"), ("missions", "mission_category_labels")):
        want = working[column].explode().dropna().value_counts().to_dict()
        assert {r["name"]: r["w"] for r in agg[key] if r["w"]} == want, key
    totals = objects["owner_country"].dropna().value_counts().to_dict()
    assert {r["name"]: r["t"] for r in agg["countries"]} == totals


def test_every_orbit_class_is_always_present(agg, objects, kinds):
    got = {r["name"]: r for r in agg["orbits"]}
    assert set(got) >= set(ORBIT_CLASSES)
    for code in ORBIT_CLASSES:
        rows = objects[objects["orbit_class"] == code]
        assert got[code]["w"] == int((kinds[rows.index] == "w").sum()), code
        assert got[code]["t"] == len(rows), code


def test_figures_for_the_answers(agg, objects, details, kinds):
    assert agg["still_transmitting"] == int(((details["flag_still_operating"] == 0) & (details["flag_still_transmitting"] == 1)).sum())
    assert agg["two_countries"] == int(details["owner_country_codes"].map(lambda v: len(v or []) > 1).sum())
    assert agg["several_orgs"] == int(details["owner_org_codes"].map(lambda v: len(v or []) > 1).sum())
    payloads = objects[objects["object_type"] == "PAYLOAD"].merge(details[["satcat_id", "launch_datetime"]], on="satcat_id")
    first = payloads.dropna(subset=["launch_datetime"]).sort_values(["launch_datetime", "satcat_id"]).iloc[0]
    assert (agg["oldest"]["satcat_id"], agg["oldest"]["launched"]) == (int(first["satcat_id"]), first["launch_datetime"])
    debris = objects[(kinds == "d") & objects["object_name"].fillna("").str.endswith(" DEB")]
    parents = debris["object_name"].str[:-4].value_counts()
    assert agg["debris_named"] == len(debris)
    assert [(r["name"], r["d"]) for r in agg["debris_sources"]] == sorted(parents.items(), key=lambda kv: (-kv[1], kv[0]))[:8]


def test_system_details_come_from_its_working_satellites(agg, objects, kinds):
    working = objects[kinds == "w"].explode("satellite_system_names").dropna(subset=["satellite_system_names"])
    for name, rows in working.groupby("satellite_system_names"):
        info = agg["system_info"][name]
        assert info["orbits"] == rows["orbit_class"].value_counts().to_dict(), name
        members = objects[objects["satellite_system_names"].map(lambda v: name in (v or []))]
        assert (info["first"], info["latest"]) == (int(members["launch_year"].min()), int(members["launch_year"].max())), name


def test_highly_elliptical_orbits_are_counted_across_the_classes(agg, objects, kinds):
    """D-067: highly elliptical is a shape line, not a class; eccentricity 0.50 or more (GCAT), counted here from the
    sample's own eccentricity."""
    he = objects["eccentricity"] >= 0.50
    assert he.sum() > 0 and objects.loc[he, "orbit_class"].nunique() > 1      # the sample's cross more than one class
    assert agg["highly_elliptical"] == {k: int((he & (kinds == k)).sum()) for k in "wird"}


def test_orbits_view_explains_the_shared_ring_and_the_highly_elliptical_line(client, objects, kinds):
    page = visible(fragment(client, "orbits"))
    oc = objects["orbit_class"]
    assert (f"{int((oc == 'GEO').sum()):,} geostationary and "
            f"{int((oc == 'GSO').sum()):,} geosynchronous objects") in page
    he = objects["eccentricity"] >= 0.50
    assert (f"{int(he.sum()):,} objects, {int((he & (kinds == 'w')).sum()):,} of them working satellites, fly highly "
            "elliptical orbits") in page
    assert not re.search(r"HEO", page)   # never the bare acronym (owner, 30 Nov 2026)


def test_constellation_orbit_is_its_working_satellites_most_common(agg, objects, kinds):
    working = objects[kinds == "w"]
    for name, rows in working.groupby("satellite_constellation_name"):
        counts = rows["orbit_class"].value_counts()
        assert counts[agg["constellation_info"][name]["orbit"]] == counts.max(), name


def test_operators_are_counted_by_the_pipelines_grouped_name():
    """D-061: the operator of an object is the pipeline's operator_group_name (one name for every GCAT phase or site
    of an organisation); a data set published before that field falls back to operator_name. Hand-made records."""
    from app.core.explore_data import build_explore, operator_of
    objects = [dict(r, satcat_id=i + 1) for i, r in enumerate(read("objects.json.gz")[:4])]
    for r in objects:
        r.update(object_type="PAYLOAD", operational_status="Active", ownership_class_labels=["Business (commercial)"])
    blank = dict.fromkeys(read("object_detail.json.gz")[0])
    names = [("SpaceX/Seattle", "SpaceX"), ("SpaceX", "SpaceX"), ("One Web (NAA)", "OneWeb"), ("Kuiper Systems", "Kuiper Systems")]
    details = [dict(blank, satcat_id=i + 1, operator_name=own, operator_group_name=grouped)
               for i, (own, grouped) in enumerate(names)]
    got = {o["name"]: o["w"] for o in build_explore(objects, details)["operators_all"]}
    assert got == {"SpaceX": 2, "OneWeb": 1, "Kuiper Systems": 1}
    older = [{k: v for k, v in d.items() if k != "operator_group_name"} for d in details]
    got = {o["name"]: o["w"] for o in build_explore(objects, older)["operators_all"]}
    assert got == {"SpaceX/Seattle": 1, "SpaceX": 1, "One Web (NAA)": 1, "Kuiper Systems": 1}
    assert operator_of({"operator_name": None}) is None and operator_of({"operator_name": "A", "operator_group_name": None}) == "A"


def test_the_missions_grid_shows_the_datas_operator_names_unchanged(client, details, objects, kinds):
    """The app applies no joining rule of its own: every operator named in the Missions and operators grid is a name in
    the data (D-114)."""
    column = "operator_group_name" if "operator_group_name" in details else "operator_name"
    working = (objects[kinds == "w"].drop(columns=[column], errors="ignore")   # objects carries it too since D-073
               .merge(details[["satcat_id", column]], on="satcat_id", how="left"))
    in_data = set(working[column].dropna())
    rows = re.findall(r'<tr><th scope="row" class="x-mg-nm">([^<]*) <em>', fragment(client, "missions"))
    assert rows and {html.unescape(name) for name in rows} <= in_data


def test_no_details_means_no_views(agg):
    from app.core.explore_data import build_explore
    assert build_explore(read("objects.json.gz"), None) is None
    assert build_explore(read("objects.json.gz"), []) is None


# ---- the fragments ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("view", VIEWS + ["faq"])
def test_every_view_is_served(client, view):
    text = fragment(client, view)
    assert 'class="x-frame"' in text
    assert "<script" not in text.lower()


def test_unknown_view_is_not_found(client):
    assert client.get("/explore/fragment/nothing").status_code == 404
    assert client.get("/explore/fragment/quick").status_code == 404   # the old home quick links (gone, D-103)
    assert client.get("/explore/fragment/junk-mockup").status_code == 404


@pytest.mark.parametrize("view", VIEWS + ["faq"])
def test_every_link_in_a_view_leads_somewhere(client, app_module, view):
    """Internal links go to a page the router knows or a view that is drawn; a tracker link sets only filters the
    panel offers (a value the panel does not offer would open the tracker unfiltered: a dead link); outside links are
    https."""
    from app.core.state import get_app_data
    options = get_app_data()["filter"]["options"]
    offered = {k: {(o["value"] if isinstance(o, dict) else o) for o in options[k]}
               for k in ("constellation", "system", "owner", "launchvehicle", "purpose")}
    drawn = set(get_app_data()["data"]["explore_html"])
    for href in hrefs(fragment(client, view)):
        assert href and href != "#", (view, href)
        if href.startswith("https://"):
            continue
        parts = urlsplit(href)
        if parts.path.startswith("/data/"):   # the "Get this data" button: test_every_data_button_opens_a_data_page
            continue
        assert parts.path == "/" or page_for(parts.path) != "home", href
        if parts.path.startswith("/explore/"):
            assert parts.path.split("/explore/")[1] in drawn, href
        if parts.fragment:
            assert parts.path == "/sat_visualisation" and re.fullmatch(r"(v=1&sat=[1-9][0-9]*|[a-z0-9-]+)", parts.fragment), href
        for key, values in parse_qs(parts.query).items():
            assert parts.path == "/sat_visualisation", href
            if key in offered:
                assert set(values) <= offered[key], href
            elif key == "orbit":
                assert set(values) <= set(ORBIT_CLASSES), href
            else:
                assert (key, values) in (("status", ["All"]), ("status", ["Active"]), ("status", ["Inactive"]),
                                         ("types", ["all"])), href


def test_summary_is_the_landing_with_a_row_for_every_view(client):
    """D-109: the summary page is the lifecycle landing; each view is a row grouped by stage (the figures are tested
    in tests/app/test_explore_landing.py)."""
    text = fragment(client, "summary")
    rows = re.findall(r'<a class="x-lrow" id="explore-view-[a-z]+" href="([^"]+)"', text)
    assert rows == ["/explore/launches", "/explore/countries", "/explore/missions",
                    "/explore/orbits", "/explore/constellations", "/explore/systems", "/explore/junk", "/explore/reentries"]   # Operators: in Missions (D-114)
    assert "x-mrow" not in text and "x-card" not in text


def test_summary_and_junk_state_the_samples_numbers(client, objects, kinds):
    junk = int((kinds != "w").sum())
    page = visible(fragment(client, "junk"))
    assert f"{junk:,} of {len(objects):,} objects" in page
    for kind, label in (("i", "Inactive satellites"), ("r", "Rocket bodies"), ("d", "Debris")):
        assert f"{int((kinds == kind).sum()):,} {label}" in page


def test_systems_view_has_a_card_for_every_system(client, objects, kinds):
    text = fragment(client, "systems")
    systems = objects["satellite_system_names"].explode().dropna()
    assert text.count('class="x-ccard x-scard"') == systems.nunique() > 0
    working = objects[kinds == "w"]["satellite_system_names"].explode().dropna().value_counts()
    page = visible(text)
    for name, count in working.items():
        assert f"{name} {count:,} working" in page, name
    assert "different satellites working together on one service" in page   # the agreed definition (D-047)


def test_constellation_cards_name_the_orbit_type(client, objects, kinds):
    page = visible(fragment(client, "constellations"))
    working = objects[kinds == "w"]
    for name, rows in working.groupby("satellite_constellation_name"):
        top = rows["orbit_class"].value_counts()
        assert any(f"{ORBIT_NAMES[code]}, " in page for code in top[top == top.max()].index), name
        assert f"{name} {len(rows):,} working" in page, name


def test_each_constellation_card_links_to_the_tracker_filtered_to_it(client, objects, kinds):
    """A constellation card opens the tracker with that constellation set, never the whole catalogue: its link is
    /sat_visualisation?constellation=<the name on the card>, one card for each constellation with a working satellite
    (moved from tests/e2e/test_journeys.py test_a_summary_link_opens_the_tracker_filtered, 31 Dec 2026; the tracker
    opening on that address with its chip is tests/e2e/test_fleet_pages.py's)."""
    text = fragment(client, "constellations")
    cards = re.findall(r'<a class="x-ccard[^"]*" href="([^"]*)"><div class="x-cc-art">.*?<div class="x-cc-name">([^<]*)</div>', text, re.S)
    assert cards
    for href, name in cards:
        link = urlsplit(html.unescape(href))
        assert link.path == "/sat_visualisation" and parse_qs(link.query)["constellation"] == [html.unescape(name)], (name, href)
    assert {html.unescape(name) for _, name in cards} == set(objects[kinds == "w"]["satellite_constellation_name"].dropna())


def test_names_are_escaped(agg):
    """A name from the data can never become markup."""
    import copy
    from app.core.explore_faq import with_questions
    from app.core.explore_render import render
    from _support import REPO_ROOT
    bad = copy.deepcopy(agg)
    for key in ("countries", "constellations", "systems", "missions", "vehicles", "sites", "operators_all", "operators", "debris_sources"):
        if bad[key]:
            old = bad[key][0]["name"]
            bad[key][0]["name"] = old + '<img src=x onerror=1>"'
            for info in ("constellation_info", "system_info"):
                if old in bad[info]:
                    bad[info][bad[key][0]["name"]] = bad[info][old]
    world = json.loads((REPO_ROOT / "app/core/data/world_110m.json").read_text(encoding="utf-8"))
    for view, text in with_questions(bad, render(bad, world)).items():
        assert "<img" not in text and 'onerror=1>"' not in text, view


def test_system_cards_never_break_a_word_at_its_hyphen(agg):
    """A narrow card wrapped "Sentinel-3" as "Sentinel-" / "3" (owner, 22 Dec: no word split mid-word): every hyphenated
    word in a system card's name, owners and constellations is kept whole, and still escaped."""
    import copy
    from app.core.explore_render import render
    from _support import REPO_ROOT
    bad = copy.deepcopy(agg)
    old = bad["systems"][0]["name"]
    bad["systems"][0]["name"] = "Test-Sat <b>"
    info = dict(bad["system_info"].get(old, {}), countries=["Indo-Pacific & Co", "France"], constellations=["Sentinel-1", "Sentinel-2"])
    bad["system_info"]["Test-Sat <b>"] = info
    world = json.loads((REPO_ROOT / "app/core/data/world_110m.json").read_text(encoding="utf-8"))
    text = render(bad, world)["systems"]
    for whole in ("Test-Sat", "Indo-Pacific", "Sentinel-1,", "Sentinel-2"):
        assert f'<span class="x-nobr">{whole}</span>' in text, whole
    assert "&lt;b&gt;" in text and "<b>" not in text and "Indo-Pacific</span> &amp; Co and France" in text


def test_a_thin_catalogue_never_breaks_explore(capsys):
    """A one-object catalogue: every view still draws (each says "No ..." where it has nothing), or, if a view can't,
    Explore falls back to the plain tables; it never raises. Without the detail file it falls back."""
    from app.core.state import draw_explore
    objects, details = read("objects.json.gz"), read("object_detail.json.gz")
    thin = draw_explore(objects[:1], details)
    assert thin == {} or set(thin) == set(VIEWS + ["faq"])
    if thin == {}:
        assert "showing the plain tables instead" in capsys.readouterr().out
    assert draw_explore(objects, None) == {}
    assert set(draw_explore(objects, details)) == set(VIEWS + ["faq"])


# ---- questions and answers ------------------------------------------------------------------------------------------

def test_faq_lists_eight_topics_each_opening_its_questions(client):
    text = fragment(client, "faq")
    topics = re.findall(r'<button type="button" class="x-thead" aria-expanded="false"><span>([^<]+)<small>(\d+) questions</small>', text)
    assert [t for t, _ in topics] == ["About SatTrack", "Orbits", "What satellites do", "Launches", "Space junk",
                                      "Ownership", "Seeing satellites pass", "A short history"]
    assert text.count('<details class="x-qa"') == sum(int(n) for _, n in topics) >= 25
    assert 'class="x-openall"' in text and "<details class=\"x-qa\" open" not in text   # everything starts closed


def test_answers_quote_the_samples_numbers_and_the_agreed_words(client, objects, kinds):
    page = visible(fragment(client, "faq"))
    by_orbit = objects[kinds == "w"]["orbit_class"].value_counts()
    leo, meo, gso, geo, vheo = (int(by_orbit.get(k, 0)) for k in ORBIT_CLASSES)
    assert (f"{leo:,} working satellites in low Earth orbit, {meo:,} in medium Earth orbit, {geo:,} geostationary, "
            f"{gso:,} geosynchronous and {vheo:,} in very high Earth orbit.") in page
    counts = {k: int((kinds == k).sum()) for k in "wird"}
    assert (f"{counts['w']:,} working satellites, {counts['i']:,} inactive satellites, {counts['r']:,} rocket bodies and "
            f"{counts['d']:,} pieces of debris.") in page
    assert "near-identical satellites working together" in page          # D-047
    assert "believed to be still operating" in page and "believed to be still transmitting" in page   # GCAT's words
    assert page.count("must not be used for conjunction (collision) assessment") >= 2
    for claim in ("open source", "open-source", "pass overhead", "15,000+"):   # nothing the app can't back
        assert claim not in page.lower()


def test_answers_cite_only_published_sources(client):
    text = fragment(client, "faq")
    cited = [h for h in hrefs(text) if h.startswith("http")]
    assert len(cited) >= 30
    for href in cited:
        assert href.startswith("https://") and urlsplit(href).hostname in SOURCE_HOSTS, href
    assert text.count('target="_blank" rel="noopener noreferrer"') == len(cited)   # outside links open safely


@pytest.mark.parametrize("view", VIEWS)
def test_a_view_shows_at_most_four_questions_and_the_way_to_the_rest(client, view):
    text = fragment(client, view)
    shown = text.count('<details class="x-qa"')
    assert shown <= 4
    if shown:
        assert '<a href="/faq">More questions and answers</a>' in text
        full = fragment(client, "faq")
        for question in re.findall(r'<details class="x-qa" id="[^"]+"><summary>(.*?)</summary>', text):
            assert f"<summary>{question}</summary>" in full   # the same question, written once


# ---- tracker links ----------------------------------------------------------------------------------------------------

def options():
    from app.core.state import get_app_data
    return get_app_data()["filter"]["options"]


def test_a_tracker_link_sets_only_what_the_panel_offers(app_module):
    from app.layouts.layout_sat_visualisations import preset_from
    offered = options()
    name = offered["constellation"][0]
    name = name["value"] if isinstance(name, dict) else name
    assert preset_from(f"?constellation={name}", offered) == {"constellation": [name]}
    assert preset_from("?constellation=No+Such+Thing&owner=Nobody", offered) == {}
    assert preset_from("?orbit=GEO&orbit=XYZ&status=All&types=all", offered) == {
        "orbit": ["GEO"], "status": "All", "types": ["PAYLOAD", "ROCKET BODY", "DEBRIS"]}
    # links made before D-067 may say HEO: it opens VHEO, which replaced it; the panel's order either way
    assert preset_from("?orbit=HEO&orbit=GEO&orbit=LEO", offered) == {
        "orbit": ["LEO", "GEO", "VHEO"]}
    assert preset_from("?orbit=GSO&orbit=MEO", offered) == {"orbit": ["MEO", "GSO"]}
    assert preset_from("?status=Deleted&types=some&unknown=1", offered) == {}
    assert preset_from(None, offered) == preset_from("", offered) == {}


def test_the_tracker_opens_with_a_links_filter(callbacks, app_module):
    def walk(node):
        if isinstance(node, list):
            for c in node:
                yield from walk(c)
        elif isinstance(node, dict):
            yield node
            yield from walk(node.get("props", {}).get("children"))

    name = options()["constellation"][0]
    name = name["value"] if isinstance(name, dict) else name
    for search, want in ((f"?constellation={name}", [name]), ("", None), ("?constellation=No+Such+Thing", None)):
        status, out = callbacks.call("page-content", "url.pathname",
                                     **{"url.pathname": "/sat_visualisation", "url.search": search})
        assert status == 200
        from app.helper.helper__filter_display import CONTROLS
        control = next(n for n in walk(out["page-content.children"]) if n.get("props", {}).get("id") == CONTROLS["constellation"])
        assert (control["props"].get("value") or None) == want, search


# ---- the page head, tab row and Data button (D-109) ----------------------------------------------------------------

# The pages with an Over time tab so far (D-109: one page per PR; app/core/explore_over_time.py)
OVER_TIME_VIEWS = {"countries", "missions", "orbits", "junk", "reentries", "constellations", "systems"}

# Each view page's address for its fragment (written out here, not read from the app)
SHELL = {
    "countries": "/explore/fragment/countries",
    "launches": "/explore/fragment/launches",
    "orbits": "/explore/fragment/orbits",
    "missions": "/explore/fragment/missions",
    "constellations": "/explore/fragment/constellations",
    "systems": "/explore/fragment/systems",
    "junk": "/explore/fragment/junk",
    "reentries": "/explore/fragment/reentries/overview",
}


def shell_page(client, view):
    response = client.get(SHELL[view])
    assert response.status_code == 200, view
    return response.get_data(as_text=True)


@pytest.mark.parametrize("view", list(SHELL))
def test_every_view_page_has_the_head_and_tab_row(client, view):
    text = shell_page(client, view)
    head = text.split('class="x-tabrow"')[0]
    assert 'class="x-crumbs"' in head and 'class="x-ptitle"' in head
    assert len(re.findall(r'<p class="x-finding" id="finding-[a-z]+">', head)) == 1   # one finding sentence
    row = re.search(r'<div class="x-tabrow">(.*?)</div>\s*<div class="x-tabpane"', text, re.S).group(1)
    # one link in the row: "Get this data" (test_every_data_button_opens_a_data_page), unless its dataset is missing
    links = hrefs(row)
    assert len(links) <= 1 and all(h.startswith("/data/") for h in links), links
    assert text.count("x-databtn") == len(links)
    assert text.count('class="x-tabrow"') == 1
    if view in OVER_TIME_VIEWS:   # Now and Over time, both buttons, Now selected and the Over time pane hidden
        assert re.findall(r'<button type="button" role="tab" class="[^"]*" id="tab-[a-z]+-(now|over)"[^>]*aria-selected="(true|false)">([^<]+)</button>', row) \
            == [("now", "true", "Now"), ("over", "false", "Over time")]
        assert f'id="pane-{view}-over" role="tabpanel" aria-labelledby="tab-{view}-over" hidden>' in text
        assert text.count('class="x-tabpane"') == 2
        return
    # Now only, as a label: Over time is not drawn until its view exists (no control that does nothing)
    if view == "launches":   # one of the Launches tabs instead (D-143)
        assert 'id="st-topic-launches-left" aria-current="page"' in head and "x-xtab" not in row
    else:
        assert re.search(r'<span class="x-xtab x-on" id="tab-[a-z]+-now" aria-current="page">Now</span>', row)
    assert "<button" not in row and "Over time" not in text
    assert text.count('class="x-tabpane"') == 1


def test_the_old_globe_button_is_gone(client):
    page = shell_page(client, "junk").split('aria-label="Questions about this page"')[0]   # an answer may still link it
    assert "Show space junk on the globe" not in visible(page)


def test_findings_state_the_samples_figures(client, objects, kinds, details):
    """Each finding's figures, counted here with plain pandas; the share words themselves are tested on hand values."""
    working, tracked = int((kinds == "w").sum()), len(objects)
    junk = tracked - working

    def finding(view):
        return visible(re.search(r'<p class="x-finding"[^>]*>(.*?)</p>', shell_page(client, view)).group(1))

    leo = int(((kinds == "w") & (objects["orbit_class"] == "LEO")).sum())
    assert f"{leo:,} of {working:,} working satellites" in finding("orbits")
    owners = objects.groupby("owner_country").size()
    top = owners[owners == owners.max()].index
    assert any(f"{int(owners.max()):,} of {tracked:,} objects" in finding("countries") and name in finding("countries")
               for name in top)
    assert f"{junk:,} of {tracked:,} objects, sharing orbit with {working:,} working satellites" in finding("junk")
    by_vehicle = objects[kinds == "w"].groupby("launch_vehicle_brand").size()
    best = by_vehicle[by_vehicle == by_vehicle.max()].index
    f = finding("launches")
    assert f.startswith(f"{round(100 * by_vehicle.max() / working)}% of working satellites flew on a ")
    assert any(f"on a {name} rocket" in f for name in best)
    missions = objects[kinds == "w"]["mission_category_labels"].explode().dropna().value_counts()
    f = finding("missions")
    assert f"working satellites are built for {missions.index[0].lower()}, and " in f   # share words: test_share_words
    assert f"{int(missions.max()):,} of {working:,}. What the working satellites do, and who runs them." in f
    cons = objects[kinds == "w"].groupby("satellite_constellation_name").size()
    assert any(f"belong to {name}" in finding("constellations") for name in cons[cons == cons.max()].index)
    systems = objects[kinds == "w"]["satellite_system_names"].explode().dropna().value_counts()
    assert any(finding("systems").startswith(f"{name} is the largest satellite system, with {int(systems.max()):,} working")
               for name in systems[systems == systems.max()].index)


def test_share_words():
    from app.core.explore_ui import share_of
    assert share_of(2, 3, "working satellites") == "2 in 3 working satellites"
    assert share_of(500, 1000, "tracked objects", half="everything tracked") == "half of everything tracked"
    assert share_of(95, 100, "working satellites") == "95% of working satellites"
    assert share_of(41, 100, "x") == "2 in 5 x" and share_of(37, 100, "x") == "37% of x"
    assert share_of(1, 0, "x") == "none of the x"
    # just over half: above 50% and up to 55% (owner, 22 Dec 2026); the usual rules either side
    assert share_of(499, 1000, "objects in orbit", half="everything in orbit") == "half of everything in orbit"
    assert share_of(500, 1000, "objects in orbit") == "half of objects in orbit"
    assert share_of(524, 1000, "objects in orbit", half="everything in orbit") == "just over half of everything in orbit"
    assert share_of(550, 1000, "working satellites") == "just over half of working satellites"
    assert share_of(551, 1000, "working satellites") == "55% of working satellites"


def test_names_in_normal_case():
    from app.core.explore_ui import normal_case
    cases = {"FENGYUN 1C": "Fengyun 1C", "CZ-6A": "CZ-6A", "SL-16": "SL-16", "NOAA 16": "NOAA 16", "ISS": "ISS",
             "COSMOS 2251": "Cosmos 2251", "THOR ABLESTAR": "Thor Ablestar", "DMSP 5D-2 F13": "DMSP 5D-2 F13",
             "PSLV": "PSLV", "AGENA D": "Agena D", "Starlink": "Starlink", "THOR-AGENA": "Thor-Agena", "": ""}
    assert {k: normal_case(k) for k in cases} == cases


def test_every_square_row_with_objects_shows_a_square_and_hover_figures():
    from app.core.explore_ui import square_rows
    rows = [{"name": "A", "i": 1, "r": 0, "d": 0}, {"name": "B", "i": 0, "r": 0, "d": 0}, {"name": "C", "i": 249, "r": 51, "d": 0}]
    text = square_rows(rows, "ird", 100)
    a, b, c = re.findall(r'<div class="sqrow" data-tip="([^"]*)">.*?<span class="sq-sq">(.*?)</span>', text)
    assert a[1].count('class="sq') == 1 and b[1] == "" and c[1].count('class="sq i"') == 2 and c[1].count('class="sq r"') == 1
    assert html.unescape(c[0]) == "C|249 inactive satellites|51 rocket bodies|0 debris|300 in all"


def test_a_dot_field_shows_every_group_with_objects():
    from app.core.explore_ui import dot_field
    text = dot_field([("Big", 1234, "com", "Big|1,234"), ("Small", 3, "civ", "Small|3"), ("None", 0, "oth", "None|0")])
    blocks = re.findall(r'<div class="blk" data-tip="[^"]*"><div class="blk-g"[^>]*>(.*?)</div>', text)
    assert [b.count("<i ") for b in blocks] == [123, 1, 0]


def test_a_registered_over_time_view_brings_the_second_tab(monkeypatch):
    """The tab row a later PR turns on by registering a view's Over time drawing (D-109)."""
    from app.core import explore_ui
    monkeypatch.setitem(explore_ui.OVER_TIME, "junk", lambda agg: "<p>years</p>")
    text = explore_ui.page("junk", {}, "Space junk", "Space junk", "Finding", "/sat_visualisation?view=list", "<p>now</p>")
    tabs = re.findall(r'<button type="button" role="tab" class="([^"]*)" id="tab-junk-(now|over)" aria-controls="pane-junk-\2" '
                      r'aria-selected="(true|false)">', text)
    assert tabs == [("xtab on", "now", "true"), ("xtab", "over", "false")]
    assert '<div class="tabpane" id="pane-junk-now" role="tabpanel" aria-labelledby="tab-junk-now"><p>now</p></div>' in text
    assert '<div class="tabpane" id="pane-junk-over" role="tabpanel" aria-labelledby="tab-junk-over" hidden><p>years</p></div>' in text
    monkeypatch.delitem(explore_ui.OVER_TIME, "junk")
    plain = explore_ui.page("junk", {}, "Space junk", "Space junk", "Finding", "/x", "<p>now</p>")
    assert "<button" not in plain and "pane-junk-over" not in plain


def test_the_data_button_is_the_shared_button_with_one_line_label():
    """"Get this data" at the tab row's right end, in the site's one button style (.st-btn, kept unprefixed); with an
    Over time tab it carries both views' addresses for the tab switch; no address, no button (no dead control)."""
    from app.core import explore_render, explore_ui
    href = explore_ui.data_link(None, "objects", operational_status="Inactive")
    assert href == "/data/objects?operational_status=Inactive"
    assert explore_ui.data_link({"objects"}, "groupings", grouping_kind="system") == ""   # not held: no link
    text = explore_render._prefix(explore_ui.page("junk", {}, "Space junk", "Space junk", "Finding", href, "<p>now</p>"))
    row = re.search(r'<div class="x-tabrow">(.*?)</a></div>', text).group(1)
    assert hrefs(row) == ["/data/objects?operational_status=Inactive"]
    assert 'class="st-btn x-databtn" id="data-junk"' in row and visible(row).endswith("Get this data")
    assert "data-over-href" not in row   # one view only: nothing to swap
    assert "databtn" not in explore_ui.page("junk", {}, "J", "J", "F", "", "<p>now</p>")   # no target, no button


def test_the_data_button_follows_the_over_time_tab(monkeypatch):
    from app.core import explore_ui
    monkeypatch.setitem(explore_ui.OVER_TIME, "junk", lambda agg: "<p>years</p>")
    now, over = explore_ui.data_link(None, "objects"), explore_ui.data_link(None, "history_yearly", breakdown="owner_state")
    text = explore_ui.page("junk", {}, "J", "J", "F", now, "<p>now</p>", data_over_href=over)
    assert f'href="{now}" data-now-href="{now}" data-over-href="{over}"' in text


# What each page's button opens (the dataset behind the page, with its filter); the Over time tab's where it has one
DATA_BUTTONS = {
    "countries": ("/data/objects", "/data/history_yearly?breakdown=owner_state"),
    "launches": ("/data/objects", None),
    "orbits": ("/data/objects", "/data/history_yearly?breakdown=orbit_class"),
    "missions": ("/data/objects?object_type=PAYLOAD&operational_status=Active",
                 "/data/history_yearly?breakdown=purpose_group"),
    "junk": ("/data/objects?operational_status=Inactive", None),
    "reentries_numbers": ("/data/history_yearly?measure=came_down", None),
    # the sample data has no groupings dataset, so these two pages draw no button there (no link to a missing page)
    "constellations": ("/data/groupings?grouping_kind=constellation", None),
    "systems": ("/data/groupings?grouping_kind=system", None),
}


def test_every_data_button_names_a_data_page_and_its_filters():
    """Whatever the data held: each address is a Data section dataset page, and every filter is one of its count
    fields with a value the pipeline writes (the sample has no groupings, so this covers those two pages too)."""
    from app.core import data_pages
    values = {"object_type": {"PAYLOAD", "ROCKET BODY", "DEBRIS", "UNKNOWN"}, "operational_status": {"Active", "Inactive"},
              "grouping_kind": {"constellation", "system"}, "breakdown": {"owner_state", "purpose_group", "orbit_class"},
              "measure": {"orbital_launches", "came_down"}}
    for view, pair in DATA_BUTTONS.items():
        for href in filter(None, pair):
            parts = urlsplit(href)
            assert parts.path.split("/")[1:2] == ["data"] and parts.path.split("/")[2] in data_pages.TITLES, href
            for field, (value,) in parse_qs(parts.query).items():
                assert field in data_pages.FACETS[parts.path.split("/")[2]] and value in values[field], href


def data_button(text, view):
    found = re.search(rf'<a class="st-btn x-databtn" id="data-{view.split("_")[0]}"[^>]*>', text)
    return found and found.group(0)


@pytest.mark.parametrize("view", sorted(DATA_BUTTONS))
def test_every_data_button_opens_a_data_page(client, view):
    """Each Explore page's "Get this data" opens a Data section page that is there (200) with the filter it names, every
    filter one that page accepts (a count field of the dataset, data_pages.FACETS) and a value that page offers."""
    from app.core import data_pages
    from app.core.state import get_app_data
    drawn = get_app_data()["data"]["explore_html"]
    if view not in drawn:
        pytest.skip(f"{view} is not drawn from the sample data")
    held = set(data_pages.sources())
    button = data_button(drawn[view], view)
    now, over = DATA_BUTTONS[view]
    dataset = urlsplit(now).path.split("/")[2]
    if dataset not in held:
        assert button is None, view   # the dataset is missing: no button rather than a dead link
        return
    assert button, view
    found = [html.unescape(h) for h in re.findall(r'(?:href|data-over-href)="([^"]*)"', button)]
    assert found[0] == now and (found[-1] == over if over else "data-over-href" not in button), (view, found)
    for href in {now, over} - {None}:
        parts = urlsplit(href)
        name = parts.path.split("/")[2]
        query = parse_qs(parts.query)
        assert set(query) <= set(data_pages.FACETS.get(name, ())), href
        resp = client.get(href)
        assert resp.status_code == 200, href
        body = resp.get_data(as_text=True)
        for field in query:   # the page shows the filter as chosen ...
            assert f'class="dt-count dt-on" id="data-f-{field}-' in body, href
        if query:             # ... and counts the rows it gives
            assert re.search(r"[0-9,]+ rows match your filter", body), href


# ---- D-109 PR 3: Launches, Missions, Constellations, Satellite systems, Re-entries in numbers cleaned up -----------

def panel_of(text, pid):
    """One panel's HTML, by its id."""
    return re.search(rf'<section class="x-panel" id="{pid}">(.*?)</section>', text, re.S).group(1)


def panel_title(text, pid):
    return visible(re.search(r"<h2>(.*?)</h2>", panel_of(text, pid), re.S).group(1))


def strip_figures(text):
    """The figures strip's (number, label) pairs."""
    strip = text.split('<div class="x-figs">')[1].split("</div></div>")[0]
    return [(visible(b), visible(s)) for b, s in re.findall(r"<p><b>(.*?)</b><span>(.*?)</span>", strip)]


@pytest.fixture(scope="module")
def sites(objects, details):
    """Each launch site's objects still in orbit and working satellites, counted with plain pandas."""
    d = details[["satcat_id", "site_name", "site_latitude", "site_longitude"]].dropna()
    rows = objects.merge(d, on="satcat_id")
    return rows.groupby("site_name").size().sort_values(ascending=False)


def test_launches_has_one_figures_strip_with_the_samples_counts(client, objects, kinds, sites):
    text = shell_page(client, "launches")
    assert text.count('class="x-figs"') == 1 and 'class="x-stats"' not in text
    launches = objects["object_id"].dropna().str[:8].nunique()
    working = objects[(kinds == "w") & objects["launch_year"].notna()]
    share = round(100 * (working["launch_year"] >= 2020).sum() / len(working))
    assert strip_figures(text) == [(f"{launches:,}", "launches"), (str(len(sites)), "launch sites"),
                                   (f"{share}%", "of working satellites")]
    # the strip's figures are shown nowhere else on the page (owner, 22 Dec 2026)
    rest = visible(text.split('<div class="x-figs">')[1].split("</div></div>", 1)[1].split('aria-label="Questions about this page"')[0])
    assert f"{share}%" not in rest and f"{launches:,} " not in rest


def test_launch_site_map_has_a_hover_card_per_site_and_a_computed_title(client, objects, sites):
    text = shell_page(client, "launches")
    body = panel_of(text, "launch-sites")
    wide = re.search(r'<div class="x-sitemap x-wide">.*?</svg>', body, re.S).group(0)
    tips = re.findall(r'<circle class="x-lsite"[^>]*data-tip="([^"]+)"', wide)
    assert len(tips) == len(sites)
    for name, count in sites.items():
        assert any(html.unescape(t).split("|")[1].startswith(f"{count:,} objects still in orbit") for t in tips), name
    a, b = sites.index[:2]
    from app.core.explore_ui import normal_case   # the names as the page writes them; the share is counted here
    share = round(100 * (sites.iloc[0] + sites.iloc[1]) / len(objects))
    assert panel_title(text, "launch-sites") == f"{normal_case(a)} and {normal_case(b)} launched {share}% of what's still up"
    assert "on the globe" not in visible(body)   # no globe button: the Data button replaces it


@pytest.mark.parametrize("cls", ["x-wide", "x-narrow"])
def test_launch_site_labels_never_overlap(client, cls):
    """Each label's box, estimated from its font size (0.55 em a character), clears every other label."""
    svg = re.search(rf'<div class="x-sitemap {cls}">.*?</svg>', shell_page(client, "launches"), re.S).group(0)
    labels = re.findall(r'<text class="x-sitelabel" x="([\d.]+)" y="([\d.]+)" text-anchor="(\w+)"(?: style="font-size:(\d+)px[^"]*")?>([^<]+)</text>', svg)
    assert labels
    boxes = []
    for x, y, anchor, size, name in labels:
        fs = int(size) if size else 14
        x, y, w = float(x), float(y), len(html.unescape(name)) * fs * 0.55
        x0 = x - w / 2 if anchor == "middle" else (x if anchor == "start" else x - w)
        boxes.append((x0, y - fs * 0.8, x0 + w, y + fs * 0.2))
    for i, p in enumerate(boxes):
        for q in boxes[i + 1:]:
            assert p[2] <= q[0] or q[2] <= p[0] or p[3] <= q[1] or q[3] <= p[1], (p, q)


def test_launch_year_chart_hovers_every_year_with_each_kind_and_the_total(client, objects, kinds):
    text = shell_page(client, "launches")
    wide = re.search(r'<svg class="x-chart x-wide"[^>]*aria-label="Objects in orbit today by the year they were launched".*?</svg>',
                     panel_of(text, "launch-years"), re.S).group(0)
    tips = {html.unescape(t).split("|")[0]: html.unescape(t).split("|")[1:]
            for t in re.findall(r'<rect class="x-hit"[^>]*data-tip="([^"]+)"', wide)}
    frame = objects.assign(kind=kinds).dropna(subset=["launch_year"])
    assert len(tips) == frame["launch_year"].nunique()
    for year, rows in frame.groupby("launch_year"):
        c = rows["kind"].value_counts()
        assert tips[f"Launched in {int(year)}"] == [f"{int(c.get('w', 0)):,} working satellites", f"{int(c.get('i', 0)):,} inactive satellites",
                                                     f"{int(c.get('r', 0)):,} rocket bodies", f"{int(c.get('d', 0)):,} debris",
                                                     f"{len(rows):,} still in orbit in all"], year
    ticks = [int(v.replace(",", "")) for v in re.findall(r'<text class="x-tick" x="\d+" y="[\d.]+" text-anchor="end">([\d,]+)</text>', wide)]
    assert ticks[0] == 0 and len({b - a for a, b in zip(ticks, ticks[1:])}) == 1   # even ticks
    share = round(100 * (frame["launch_year"] >= 2020).sum() / len(frame))
    assert panel_title(text, "launch-years") == f"{share}% of what's in orbit today went up since 2020"


def test_launch_year_notes_follow_the_data(client, objects, kinds):
    """The Fengyun 1C note only while 1999 is the tallest year before 2015 and has debris; the Starlink note at the
    first year a Starlink satellite in the sample was launched."""
    wide = re.search(r'<svg class="x-chart x-wide"[^>]*aria-label="Objects in orbit today by the year.*?</svg>',
                     shell_page(client, "launches"), re.S).group(0)
    frame = objects.assign(kind=kinds).dropna(subset=["launch_year"])
    per_year = frame.groupby("launch_year").size()
    early = per_year[per_year.index < 2015]
    fengyun = (1999 in per_year.index and ((frame["launch_year"] == 1999) & (frame["kind"] == "d")).any()
               and int(early.idxmax()) == 1999)
    assert ("Fengyun 1C, broken up in 2007" in wide) == bool(fengyun)
    star = objects.loc[objects["satellite_constellation_name"] == "Starlink", "launch_year"].dropna()
    if len(star):
        assert f"First Starlink launches, {int(star.min())}" in wide
    else:
        assert "First Starlink" not in wide


def test_launch_rocket_drawings_are_kept_and_the_panel_titled_by_its_finding(client, objects, kinds):
    text = shell_page(client, "launches")
    body = panel_of(text, "launch-rockets")
    assert body.count('class="x-rocket"') == min(10, objects["launch_vehicle_brand"].nunique())
    totals = objects.groupby("launch_vehicle_brand").size().sort_values(ascending=False)
    assert panel_title(text, "launch-rockets").startswith(f"{totals.index[0]} left the most in orbit, ")
    assert body.index('class="x-cap"') < body.index('class="x-astable"')   # the table fold comes last


def test_constellations_strip_and_title(client, objects, kinds):
    text = shell_page(client, "constellations")
    assert 'class="x-stats"' not in text and text.count('class="x-figs"') == 1
    working = objects[kinds == "w"].groupby("satellite_constellation_name").size().sort_values(ascending=False)
    assert strip_figures(text) == [(str(objects["satellite_constellation_name"].nunique()), "constellations"),
                                   (f"{int(working.sum()):,}", "working satellites belong to one")]
    title = visible(re.search(r'<section class="x-cgroup" id="cons-cards"><div class="x-phead"><h2>(.*?)</h2>', text).group(1))
    a, b = working.index[0], working.index[1]
    if working.iloc[0] >= 2 * working.iloc[1]:
        assert title == f"{a} has {working.iloc[0] / working.iloc[1]:.0f} times as many working satellites as {b}, the next largest"
    else:
        assert title == f"{a} and {b} are the two largest constellations"
    assert re.search(r'<rect [^>]*data-tip="\d{4}\|[\d,]+ launched"/>', text)   # launches per year: a figure on hover


def test_systems_title_names_the_purpose_with_the_most_systems(client, objects, kinds, agg):
    text = shell_page(client, "systems")
    assert 'class="x-stats"' not in text
    names = objects["satellite_system_names"].explode().dropna().unique()
    missions = {}
    for name in names:   # the purpose: the most common mission of the system's working satellites (all if none work)
        members = objects[objects["satellite_system_names"].apply(lambda v: name in v)]
        basis = members[kinds[members.index] == "w"] if (kinds[members.index] == "w").any() else members
        top = basis["mission_category_labels"].explode().dropna().value_counts()
        missions.setdefault(top.index[0] if len(top) else "Other", []).append(name)
    most = max(len(v) for v in missions.values())
    title = visible(re.search(r'<section class="x-cgroup" id="sys-cards"><div class="x-phead"><h2>(.*?)</h2>', text).group(1))
    m = re.fullmatch(rf"{most} of the {len(names)} systems are for (.+)", title)
    assert m, title
    assert text.count('<h3 class="x-syshead"') == len(missions)


def test_reentries_numbers_page_repeats_no_figure(client):
    text = shell_page(client, "reentries")
    assert 'class="x-stats"' not in text                      # the head carries the total; the decade chart its share
    assert "have come down since" in visible(re.search(r'<p class="x-finding"[^>]*>(.*?)</p>', text).group(1))
    assert 'id="rx-where-globe"' in text                      # kept: the Data button is hidden until the workbench (22 Dec)
    assert 'class="x-hint"' not in text   # one-line captions (x-cap), the method folded
    assert text.count("How this is counted") >= 4


# ---- Countries, the Now tab (D-109: four maps, owners not on the map, what each owner has) ---------------------------

KIND_LABELS = {"w": "working satellites", "i": "inactive satellites", "r": "rocket bodies", "d": "debris"}
# the shorter names the page shows for some owners, written out here (presentation only)
SHOWN_AS = {"Russian Federation": "Russia", "European Space Agency": "ESA",
            "International Telecommunications Satellite Organization (Intelsat)": "Intelsat",
            "European Telecommunications Satellite Organization (Eutelsat)": "Eutelsat",
            "International Maritime Satellite Organization (Inmarsat)": "Inmarsat",
            "Orbital Telecommunications Satellite (Globalstar)": "Globalstar",
            "Société Européenne Des Satellites": "SES"}


def shown(owner):
    return SHOWN_AS.get(owner, owner)


def owner_counts(objects, kinds):
    """Objects per owner and kind, plain pandas."""
    table = pd.crosstab(objects["owner_country"], kinds).reindex(columns=list("wird"), fill_value=0)
    table["t"] = table.sum(axis=1)
    return table


def test_countries_draws_four_maps_one_per_kind(client, objects, kinds):
    text = fragment(client, "countries")
    table = owner_counts(objects, kinds)
    by_shown = {shown(o): row for o, row in table.iterrows()}
    for k in "wird":
        card = re.search(rf'<div class="x-mm" id="kmap-{k}">(.*?)</p></div>', text).group(1)
        head = visible(re.search(r'<div class="x-mmh">(.*?)</div>', card).group(1))
        assert head == f"{KIND_LABELS[k].capitalize()} {int((kinds == k).sum()):,}", k
        # every shaded country carries its own figure, and shading grows with it (log scale, largest = 1)
        shaded = [(html.unescape(t), float(o)) for o, t in
                  re.findall(rf'<use href="#cm-\d+" class="x-cm x-{k}" fill-opacity="([0-9.]+)" data-tip="([^"]*)"/>', card)]
        assert shaded, k
        figures = []
        for tip, opacity in shaded:
            name, figure = tip.split("|")
            assert figure == f"{int(by_shown[name][k]):,} {KIND_LABELS[k]}", (k, tip)
            figures.append((int(by_shown[name][k]), opacity))
        figures.sort()
        assert figures[-1][1] == 1.0 and all(a[1] <= b[1] for a, b in zip(figures, figures[1:])), k
        assert all(0.16 <= o <= 1 for _, o in figures)
        # the top three owners of this kind, whether on the map or not
        top = table[table[k] > 0].sort_values([k, "t"], ascending=False).head(3)
        under = visible(re.search(r'<p class="x-mmc">(.*)$', card, re.S).group(1))
        assert under == " · ".join(f"{shown(o)} {int(v):,}" for o, v in top[k].items()), k
    assert text.count('class="x-map x-kmap"') == 4
    # the outlines are drawn once and reused: one land path for the four maps
    assert text.count('id="cm-land"') == 1 and text.count('<use href="#cm-land"') == 4


def test_owners_without_a_country_are_listed_once_under_the_maps(client, objects, kinds):
    text = fragment(client, "countries")
    off = visible(re.search(r'<p class="x-offlist">(.*?)</p>', text).group(1))
    table = owner_counts(objects, kinds)
    assert off.startswith("Not on the map USSR ")
    assert f"USSR {int(table.loc['USSR', 't']):,}" in off and f"ESA {int(table.loc['European Space Agency', 't']):,}" in off
    assert "United States" not in off and "China" not in off   # on the map
    assert text.count("Not on the map") == 1
    assert 'class="x-chip"' not in text   # plain text, not boxed tiles


def test_what_each_owner_has_shows_the_top_ten_then_all(client, objects, kinds):
    text = fragment(client, "countries")
    panel = text.split('id="countries-owners"')[1]
    table = owner_counts(objects, kinds).sort_values("t", ascending=False)
    top, rest = panel.split('<details class="x-showall" id="owners-all">')
    rows = re.findall(r'<a class="x-sqrow" href="([^"]*)" data-tip="([^"]*)"><span class="x-sq-name">([^<]*)</span>'
                      r'<span class="x-sq-sq">(.*?)</span><span class="x-sq-num">([^<]*)</span>', top)
    assert len(rows) == 10
    totals = [int(r[4].replace(",", "")) for r in rows]
    assert totals == [int(v) for v in table["t"].head(10)]
    for href, tip, name, squares, _ in rows:
        owner = parse_qs(urlsplit(html.unescape(href)).query)["owner"][0]
        row = table.loc[owner]
        assert name == html.escape(shown(owner))
        for k in "wird":   # one square per 100 objects; a kind the owner has shows at least one
            assert squares.count(f'class="x-sq x-{k}"') == (max(1, round(row[k] / 100)) if row[k] else 0), (owner, k)
        assert html.unescape(tip).split("|")[1:] == [f"{int(row[k]):,} {KIND_LABELS[k]}" for k in "wird"] + [f"{int(row['t']):,} in all"]
    assert f"Show all {len(table)} owners" in rest
    assert rest.split("</summary>")[1].count('class="x-sqrow"') == len(table) - 10
    assert 'class="x-legend"' in panel.split("</h2>")[1].split("x-sqrows")[0]   # the legend sits in the panel head


def test_countries_drops_the_shaded_map_owner_tiles_and_treemap(client):
    text = fragment(client, "countries")
    assert "x-tree" not in text and 'class="x-land x-b' not in text and "x-stats" not in text
    assert "x-astable" not in text   # "Show all" replaces "View as a table"


def test_map_finding_on_hand_values():
    from app.core.explore_countries import map_finding
    rows = [{"name": "United States", "w": 750, "d": 300, "t": 1500}, {"name": "China", "w": 100, "d": 400, "t": 600},
            {"name": "Russian Federation", "w": 50, "d": 200, "t": 300}, {"name": "USSR", "w": 0, "d": 100, "t": 200}]
    assert (map_finding(rows, {"w": 1000, "d": 1000}) ==
            "The United States owns 3 in 4 working satellites; China, the United States and Russia own 9 in 10 pieces of debris")
    alone = [{"name": "United States", "w": 40, "d": 20, "t": 100}, {"name": "Japan", "w": 60, "d": 0, "t": 60}]
    assert map_finding(alone, {"w": 100, "d": 25}) == "Japan owns 3 in 5 working satellites; the United States owns 4 in 5 pieces of debris"
    assert map_finding(alone[:1], {"w": 40, "d": 30}) == "The United States owns 100% of working satellites; it also owns 2 in 3 pieces of debris"


def test_countries_titles_state_the_samples_figures(client, objects, kinds):
    text = fragment(client, "countries")
    table = owner_counts(objects, kinds)
    title = visible(re.search(r'id="countries-maps"><div class="x-phead"><h2>(.*?)</h2>', text).group(1))
    lead = table["w"].idxmax()
    assert title.startswith(f"The {shown(lead)} owns " if lead == "United States" else f"{shown(lead)} owns ")
    sub = visible(re.search(r'<p class="x-finding"[^>]*>.*?<em>(.*?)</em>', text).group(1))
    top = table["t"].idxmax()
    assert f"{round(100 * table.loc[top, 'w'] / (kinds == 'w').sum())}% of working satellites" in sub
    debris = table["d"].idxmax()
    assert f"the most debris: {int(table.loc[debris, 'd']):,} pieces." in sub


# ---- Orbits, the Now tab (D-109: today's drawing with coloured numbers, the altitude chart, grouped bars) -------------

def test_orbits_grouped_bars_count_each_kind_in_each_band(client, objects, kinds):
    text = fragment(client, "orbits")
    table = pd.crosstab(objects["orbit_class"], kinds).reindex(index=ORBIT_CLASSES, columns=list("wird"), fill_value=0)
    rows = re.findall(r'<a class="x-grow" id="band-([A-Z]+)" href="([^"]*)" data-tip="([^"]*)">(.*?)</a>', text)
    assert [r[0] for r in rows] == ORBIT_CLASSES
    peak = int(table.values.max())
    for code, href, tip, body in rows:
        assert parse_qs(urlsplit(html.unescape(href)).query) == {"orbit": [code], "status": ["All"], "types": ["all"]}
        counts = table.loc[code]
        assert visible(body).startswith(f"{ORBIT_NAMES[code]} {int(counts.sum()):,} objects")
        bars = re.findall(r'<i class="x-gb x-([wird])" style="width:([0-9.]+)%"></i><span class="x-gv">([0-9,]+)</span>', body)
        assert [b[0] for b in bars] == list("wird")
        for k, width, label in bars:   # one linear scale for every bar
            assert label == f"{int(counts[k]):,}"
            assert abs(float(width) - max(100 * counts[k] / peak, 0.3)) < 0.01, (code, k)
        assert html.unescape(tip).split("|") == [ORBIT_NAMES[code]] + [f"{int(counts[k]):,} {KIND_LABELS[k]}" for k in "wird"] + [f"{int(counts.sum()):,} in all"]


def test_orbits_bands_finding_matches_the_sample(client, objects, kinds):
    junk = (kinds != "w").groupby(objects["orbit_class"]).sum()
    working = (kinds == "w").groupby(objects["orbit_class"]).sum()
    phrase = {"LEO": "low orbit", "MEO": "medium Earth orbit", "GSO": "the geosynchronous orbits",
              "GEO": "the geostationary ring", "VHEO": "very high orbits"}
    held = [phrase[c] for c in ORBIT_CLASSES if c in working and working[c] >= junk.get(c, 0)]
    assert 0 < len(held) < 5   # the sample has both kinds of band
    want = "Outside " + (held[0] if len(held) == 1 else ", ".join(held[:-1]) + " and " + held[-1]) + ", junk outnumbers working satellites"
    text = fragment(client, "orbits")
    assert f'id="orbits-bands"><div class="x-phead"><h2>{want}</h2>' in text


def test_orbits_findings_on_hand_values():
    from app.core.explore_orbits import altitude_finding, bands_finding, drawing_finding, nice_step
    band = lambda w, junk: {"w": w, "i": junk, "r": 0, "d": 0, "t": w + junk}
    oc = {"LEO": band(900, 800), "MEO": band(10, 50), "GSO": band(5, 50), "GEO": band(400, 10), "VHEO": band(1, 9)}
    assert bands_finding(oc) == "Outside low orbit and the geostationary ring, junk outnumbers working satellites"
    assert bands_finding({k: band(0, 5) for k in oc}) == "Junk outnumbers working satellites in every orbit band"
    assert bands_finding({k: band(5, 1) for k in oc}) == "Working satellites outnumber junk in every orbit band"
    assert drawing_finding(oc, 1000) == "Low Earth orbit is a thin shell, but it holds almost every working satellite"
    assert drawing_finding(oc, 1500) == "Low Earth orbit is a thin shell, but it holds most working satellites"
    alt = {"lo": 150.0, "hi": 60000.0, "bins": [0] * 12 + [100] + [0] * 51}
    assert altitude_finding(dict(alt, peak_constellation={"name": "Starlink", "n": 90})) == "Starlink's shells are the busiest place in space"
    assert altitude_finding(dict(alt, peak_constellation={"name": "Starlink", "n": 40})).startswith("The busiest altitude is ")
    assert altitude_finding(dict(alt, peak_constellation={"name": "OneWeb", "n": 60})).startswith("OneWeb, at ")
    assert [nice_step(v) for v in (9789, 80, 1, 0, 450)] == [2000, 20, 1, 1, 100]


def test_the_busiest_altitude_names_its_largest_constellation(agg, objects, kinds, details):
    """The peak altitude bin and its most common constellation, counted with plain pandas and the bin rule written out
    (64 bins, log-spaced from 150 to 60,000 km, mean of apoapsis and periapsis)."""
    import math
    w = objects[kinds == "w"][["satcat_id", "satellite_constellation_name"]].merge(details[["satcat_id", "apoapsis", "periapsis"]], on="satcat_id")
    w = w.dropna(subset=["apoapsis", "periapsis"])
    mean = (w["apoapsis"] + w["periapsis"]) / 2
    w = w[(mean >= 150) & (mean < 60000)]
    b = ((mean[w.index] / 150).map(math.log) / math.log(400) * 64).astype(int)
    peak = b.value_counts()
    peak = peak[peak == peak.max()].index.min()
    names = w.loc[b == peak, "satellite_constellation_name"].dropna().value_counts()
    got = agg["alt"]["peak_constellation"]
    if names.empty:
        assert got is None
    else:
        assert got["n"] == int(names.max()) and got["name"] == sorted(names[names == names.max()].index)[0]


def test_orbits_altitude_chart_has_even_ticks_above_every_bar(client, agg):
    text = fragment(client, "orbits")
    for svg in re.findall(r'<svg class="x-chart x-altc x-(?:wide|narrow)".*?</svg>', text, re.S):
        ticks = [int(v.replace(",", "")) for v in re.findall(r'<text class="x-tick" x="[0-9.]+" y="[0-9.]+" text-anchor="end">([0-9,]+)</text>', svg)]
        steps = {b - a for a, b in zip(ticks, ticks[1:])}
        assert ticks[0] == 0 and len(steps) == 1 and ticks[-1] >= max(agg["alt"]["bins"])
        assert str(next(iter(steps)))[0] in "125"
        for note in ("Starlink shells", "OneWeb", "Navigation", "Geostationary"):
            assert f">{note}</text>" in svg
        assert svg.count('class="x-hit"') == 64   # hover on every bin
        assert 'class="x-fgrid"' in svg


def test_orbits_drawing_keeps_its_colours_and_clears_the_arc(client, objects, kinds):
    import math
    from _support import REPO_ROOT
    text = fragment(client, "orbits")
    working = (kinds == "w").groupby(objects["orbit_class"]).sum()
    css = (REPO_ROOT / "assets/08_explore_countries_orbits.css").read_text(encoding="utf-8")
    for band in ("leo", "meo", "geo"):   # each number in its band's colour, as the band's label
        assert f".x-frame .x-onum.x-{band} {{ fill: var(--{band}); }}" in css
    for svg in re.findall(r'<svg class="x-chart x-orbit x-(?:wide|narrow)".*?</svg>', text, re.S):
        nums = dict((b, int(v.replace(",", ""))) for b, v in re.findall(r'<text class="x-onum x-(leo|meo|geo)"[^>]*>([0-9,]+)</text>', svg))
        assert nums == {"leo": working.get("LEO", 0), "meo": working.get("MEO", 0), "geo": working.get("GEO", 0) + working.get("GSO", 0)}
        ring = re.search(r'<circle class="x-ring" cx="0" cy="([0-9.]+)" r="([0-9.]+)"/>', svg)
        cy, r = float(ring.group(1)), float(ring.group(2))
        right = re.findall(r'<text class="x-o(?:lab|sub|num)[^"]*" x="([0-9.]+)" y="([0-9.]+)" text-anchor="end">', svg)
        assert len(right) == 4
        for x, y in right:   # at least 10 units short of the arc, from the line's cap height to below its baseline
            for edge in (float(y) - 12, float(y) + 4):
                assert float(x) <= math.sqrt(r * r - (edge - cy) ** 2) - 10, (x, y)
        for cls in ("x-band x-meo", "x-band x-leo", "x-earth", "x-ring", "x-pin"):   # today's drawing, its classes and colours
            assert f'class="{cls}"' in svg


def test_orbits_altitudes_read_as_whole_kilometres(client):
    text = fragment(client, "orbits")
    tips = re.findall(r'class="x-hit"[^>]*data-tip="([^"]*)"', text)
    assert tips and all(re.fullmatch(r"[0-9,]+ to [0-9,]+ km\|[0-9,]+ working satellites", t) for t in tips)
    assert not re.search(r"\d\.0 km", visible(text))


# ---- Space junk and Operators, Now (D-109) --------------------------------------------------------------------------

def rows_of(text, pid):
    """(name, hover text, squares, number) for each counted-square row in one panel."""
    section = re.search(rf'<section class="x-panel" id="{pid}">(.*?)</section>', text).group(1)
    return [(html.unescape(name), html.unescape(tip), sq, int(num.replace(",", "")))
            for tip, name, sq, num in re.findall(
                r'class="x-sqrow"(?: href="[^"]*")? data-tip="([^"]*)"><span class="x-sq-name">(?:<svg.*?</svg>)?([^<]*)</span>'
                r'<span class="x-sq-sq">(.*?)</span><span class="x-sq-num">([^<]*)</span>', section)]


def test_junk_page_has_one_strip_and_its_figures(client, objects, kinds):
    text = shell_page(client, "junk")
    junk = int((kinds != "w").sum())
    assert text.count('class="x-figs"') == 1 and 'class="x-stats"' not in text and 'class="x-ktiles"' not in text
    strip = visible(text.split('<div class="x-figs">')[1].split("<section")[0])
    for k, label in (("i", "Inactive satellites"), ("r", "Rocket bodies"), ("d", "Debris")):
        count = int((kinds == k).sum())
        assert f"{count:,} {label} {round(100 * count / junk)}% of junk" in strip


def test_junk_by_orbit_band(client, objects, kinds):
    text = shell_page(client, "junk")
    rows = rows_of(text, "junk-bands")
    junk = objects[kinds != "w"]
    assert [r[0] for r in rows] == [ORBIT_NAMES[c] for c in ORBIT_CLASSES]
    for (name, tip, sq, num), code in zip(rows, ORBIT_CLASSES):
        part = kinds[(kinds != "w") & (objects["orbit_class"] == code)]
        assert num == len(part)
        assert tip == "|".join([name] + [f"{int((part == k).sum()):,} {lab}" for k, lab in
                                         (("i", "inactive satellites"), ("r", "rocket bodies"), ("d", "debris"))] + [f"{len(part):,} in all"])
        for k in "ird":   # every kind present shows at least one square
            assert (f'class="x-sq x-{k}"' in sq) == bool((part == k).sum())
    counts = junk["orbit_class"].value_counts()
    top = counts.idxmax()
    title = re.search(r'id="junk-bands"><div class="x-phead"><h2>([^<]*)</h2>', text).group(1)
    assert title.startswith(f"{round(100 * counts.max() / len(junk))}% of junk is in {ORBIT_NAMES[top][0].lower()}{ORBIT_NAMES[top][1:]}")


def test_debris_sources_in_normal_case(client, objects, kinds):
    text = shell_page(client, "junk")
    names = objects.loc[(kinds == "d") & objects["object_name"].fillna("").str.endswith(" DEB"), "object_name"].str[:-4]
    counts = names.value_counts()
    top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
    rows = rows_of(text, "junk-sources")
    assert [r[3] for r in rows] == [v for _, v in top]
    for (name, tip, sq, num), (raw, count) in zip(rows, top):
        assert name.upper() == raw.upper() and (name != raw or not raw.isupper() or not any(c in "AEIOU" for c in raw))
        assert tip == f"{name}|{count:,} pieces of debris" and sq.count('class="x-sq x-d"') == max(1, round(count / 25))
    title = re.search(r'id="junk-sources"><div class="x-phead"><h2>([^<]*)</h2>', text).group(1)
    if top[0][0] == "FENGYUN 1C":
        assert title == "One weather satellite, destroyed in a 2007 test, left the most debris still up"
    else:
        assert "Fengyun" not in title and title.endswith(f"left the most debris still up: {top[0][1]:,} pieces")


def test_junk_by_owner_top_eight_and_the_rest(client, objects, kinds):
    text = shell_page(client, "junk")
    per = objects[kinds != "w"].groupby("owner_country").size()
    ranked = sorted(per.items(), key=lambda kv: (-kv[1], kv[0]))
    rows = rows_of(text, "junk-owners")
    assert [r[3] for r in rows[:8]] == [v for _, v in ranked[:8]]
    if len(ranked) > 8:
        assert rows[8][0] == f"{len(ranked) - 8} other owners" and rows[8][3] == sum(v for _, v in ranked[8:])
    assert all(r[2] for r in rows if r[3])   # a row with junk shows a square
    for name, tip, _, num in rows:   # what a row shows on hover: its name first, then lines that give its number
        lines = tip.split("|")       # (moved from tests/e2e/test_journeys.py's hover test, 31 Dec 2026)
        assert lines[0] == name and any(f"{num:,}" in line for line in lines[1:]), (name, tip)
    title = re.search(r'id="junk-owners"><div class="x-phead"><h2>([^<]*)</h2>', text).group(1)
    assert title.endswith(f"own {round(100 * sum(v for _, v in ranked[:3]) / int((kinds != 'w').sum()))}% of space junk")


def test_the_phone_site_map_is_cropped_with_labels_of_12_px_and_the_rest_listed(client, details, objects):
    """The phone copy shows lon -130..150, lat -12..68 (written out here): the labels are at least 12 px at the map's
    334 px width on a 390 px phone; every site outside the band is listed under the map with its count."""
    text = shell_page(client, "launches")
    phone = re.search(r'<div class="x-sitemap x-narrow">(.*?)</div>', text, re.S).group(1)
    vb = [float(v) for v in re.search(r'viewBox="([^"]+)"', phone).group(1).split()]
    sizes = [int(v) for v in re.findall(r'class="x-sitelabel"[^>]*style="font-size:(\d+)px', phone)]
    assert sizes and min(sizes) * 334 / vb[2] >= 12
    d = details[["satcat_id", "site_name", "site_latitude", "site_longitude"]].dropna()
    rows = objects.merge(d, on="satcat_id").groupby("site_name").agg(n=("satcat_id", "size"), lat=("site_latitude", "mean"),
                                                                     lon=("site_longitude", "mean"))
    out = rows[~rows["lon"].between(-130, 150) | ~rows["lat"].between(-12, 68)]
    listed = re.findall(r'<span class="x-offsite"[^>]*>([^<]+) <b>([\d,]+)</b></span>', phone)
    from app.core.explore_ui import normal_case
    assert sorted(listed) == sorted((normal_case(nm), f"{int(r.n):,}") for nm, r in out.iterrows())
    assert phone.count('class="x-lsite"') == len(rows) - len(out)


# ---- D-114: Missions and operators on one page (the owner's pick "B2", 22 Dec 2026) ---------------------------------
# Everything expected here is counted with plain pandas over the sample, written out independently of
# app/core/explore_data.mission_grid: the rules are those of the page's "How this is counted" note.
MG_KIND = {"Business (commercial)": "com", "Civil": "civ", "Defense": "def", "Amateur/academic/non-profit": "aca"}
MG_ORDER = ["com", "civ", "def", "aca"]
MG_NAME = {"com": "Commercial", "civ": "Civil", "def": "Defence", "aca": "Academic and non-profit"}
MG_TOP = {"com": 6, "civ": 3, "def": 4, "aca": 2}
MG_SHORT = {"Imaging (optical)": "Optical imaging", "Imaging (radar)": "Radar imaging", "Technology and training": "Technology",
            "Scientific studies": "Science", "Earth observing science": "Earth science", "Missile early warning": "Missile warning"}


@pytest.fixture(scope="module")
def grid(objects, kinds, details):
    """The grid as the note describes it: each operator under the ownership class most of its working satellites carry
    (ties to the first of commercial, civil, defence, academic); Weather = both meteorology categories; the 11 largest
    missions named, the rest in Other missions; a satellite with two jobs in both columns, once each."""
    column = "operator_group_name" if "operator_group_name" in details else "operator_name"
    w = (objects[kinds == "w"].drop(columns=[column], errors="ignore")
         .merge(details[["satcat_id", column]], on="satcat_id", how="left").rename(columns={column: "op"}))
    unassigned = int(w["op"].isna().sum())
    w = w[w["op"].notna()]
    cls = w[["op", "ownership_class_labels"]].explode("ownership_class_labels")
    cls["k"] = cls["ownership_class_labels"].map(MG_KIND)
    per = cls.dropna(subset=["k"]).groupby(["op", "k"]).size().unstack(fill_value=0)
    per = per.reindex(index=sorted(w["op"].unique()), columns=MG_ORDER, fill_value=0)
    main = {op: MG_ORDER[sorted(range(4), key=lambda i: (-row.iloc[i], i))[0]] for op, row in per.iterrows()}
    jobs = w[["satcat_id", "op", "mission_category_labels"]].explode("mission_category_labels").dropna(subset=["mission_category_labels"])
    jobs["col"] = jobs["mission_category_labels"].where(~jobs["mission_category_labels"].str.startswith("Meteorology"), "Weather")
    jobs = jobs.drop_duplicates(["satcat_id", "col"])
    size = jobs.groupby("col").size()
    ranked = sorted(size.index, key=lambda c: (-size[c], c))
    named = ranked[:11]
    jobs["col"] = jobs["col"].where(jobs["col"].isin(named), "Other missions")
    jobs = jobs.drop_duplicates(["satcat_id", "col"])
    cols = named + (["Other missions"] if len(ranked) > 11 else [])
    # the summary (D-127): the seven largest missions, then every other column together, a satellite counted once
    mix = []
    for keys in [[c] for c in cols[:7]] + ([cols[7:]] if cols[7:] else []):
        part = jobs[jobs["col"].isin(keys)]
        mix.append((keys, part["satcat_id"].nunique(), part["op"].nunique()))
    cells = jobs.groupby(["op", "col"]).size()
    n_op = w.groupby("op").size()
    groups = []
    for k in MG_ORDER:
        ops = sorted([op for op in n_op.index if main[op] == k], key=lambda op: (-n_op[op], op))
        if ops:
            groups.append({"k": k, "ops": ops, "top": ops[:MG_TOP[k]], "rest": ops[MG_TOP[k]:], "sats": int(n_op[ops].sum())})
    return {"cols": cols, "cells": cells, "n_op": n_op, "groups": groups, "total": len(w), "unassigned": unassigned,
            "mix": mix, "totals": jobs.groupby("col").size(), "other": sorted(set(jobs.loc[jobs["col"] == "Other missions", "mission_category_labels"]))}


def mg_cell(grid, ops, col):
    return int(sum(grid["cells"].get((op, col), 0) for op in ops))


def test_mission_grid_counts_match_plain_pandas(agg, grid):
    mg = agg["mission_grid"]
    assert [c["key"] for c in mg["columns"]] == grid["cols"]
    assert [c["total"] for c in mg["columns"]] == [int(grid["totals"][c]) for c in grid["cols"]]
    assert (mg["total"], mg["nops"], mg["unassigned"]) == (grid["total"], len(grid["n_op"]), grid["unassigned"])
    assert [(g["k"], g["nops"], g["sats"]) for g in mg["groups"]] == [(g["k"], len(g["ops"]), g["sats"]) for g in grid["groups"]]
    assert sum(g["sats"] for g in mg["groups"]) == mg["total"]   # the summary adds up to the group rows
    for got, want in zip(mg["groups"], grid["groups"]):
        assert [(r["name"], r["n"]) for r in got["rows"]] == [(op, int(grid["n_op"][op])) for op in want["top"]]
        for r in got["rows"]:
            assert r["cells"] == {c: mg_cell(grid, [r["name"]], c) for c in grid["cols"] if mg_cell(grid, [r["name"]], c)}
        if want["rest"]:
            assert (got["rest"]["nops"], got["rest"]["n"]) == (len(want["rest"]), int(grid["n_op"][want["rest"]].sum()))
            assert got["rest"]["cells"] == {c: mg_cell(grid, want["rest"], c) for c in grid["cols"] if mg_cell(grid, want["rest"], c)}
        else:
            assert got["rest"] is None
    assert mg["other"] == grid["other"]
    assert [(m["keys"], m["sats"], m["nops"]) for m in mg["mix"]] == grid["mix"]


def test_mission_grid_rules_on_hand_made_records():
    """Hand-made records for each rule: main kind by most satellites, a tie to the first kind (commercial before
    defence), an operator with no class is commercial; both meteorology categories are one Weather column and count a
    satellite once; a satellite with two jobs counts in both; the twelfth mission onwards share Other missions; a
    satellite with no operator is left out and counted as unassigned; only working satellites count."""
    from app.core.explore_data import build_explore
    blank_o = dict.fromkeys(read("objects.json.gz")[0])
    blank_d = dict.fromkeys(read("object_detail.json.gz")[0])
    spec = [  # (operator, ownership classes, missions, status)
        ("A", ["Civil"], ["Meteorology (imaging)", "Meteorology (radio occultation)"], "Active"),
        ("A", ["Civil"], ["Meteorology (imaging)"], "Active"),
        ("A", ["Civil"], ["Communications", "Navigation"], "Active"),
        ("A", ["Defense"], ["Communications"], "Active"),
        ("B", ["Business (commercial)"], ["Communications"], "Active"),
        ("B", ["Defense"], ["Communications"], "Active"),
        ("C", [], ["Astronomy"], "Active"),
        ("D", ["Civil"], ["Communications"], "Inactive"),
        (None, ["Civil"], ["Communications"], "Active"),
    ] + [("E", ["Defense"], [m], "Active") for m in ("M01", "M02", "M03", "M04", "M05", "M06", "M07", "M08", "M09", "M10")]
    objects, details = [], []
    for i, (op, cls, miss, status) in enumerate(spec, start=1):
        objects.append(dict(blank_o, satcat_id=i, object_type="PAYLOAD", operational_status=status, ownership_class_labels=cls,
                            mission_category_labels=miss, satellite_system_names=[], object_name=f"SAT {i}"))
        details.append(dict(blank_d, satcat_id=i, operator_group_name=op, operator_name=op))
    mg = build_explore(objects, details)["mission_grid"]
    kinds = {r["name"]: g["k"] for g in mg["groups"] for r in g["rows"]}
    assert kinds == {"A": "civ", "B": "com", "C": "com", "E": "def"}
    assert (mg["total"], mg["nops"], mg["unassigned"]) == (17, 4, 1)
    cells = {r["name"]: r["cells"] for g in mg["groups"] for r in g["rows"]}
    assert cells["A"] == {"Weather": 2, "Communications": 2, "Other missions": 1}
    keys = [c["key"] for c in mg["columns"]]
    # ranked: Communications 4, Weather 2 (the satellite with both meteorology categories once), then one each by name
    assert keys == ["Communications", "Weather", "Astronomy", "M01", "M02", "M03", "M04", "M05", "M06", "M07", "M08",
                    "Other missions"]
    assert [c["total"] for c in mg["columns"]] == [4, 2] + [1] * 9 + [3]
    assert mg["other"] == ["M09", "M10", "Navigation"]
    assert mg["max"] == 2
    # the summary: seven missions named, the rest together; A's satellite with Navigation counts once in the rest
    assert [m["keys"] for m in mg["mix"]] == [[k] for k in keys[:7]] + [keys[7:]]
    assert [(m["sats"], m["nops"]) for m in mg["mix"]] == [(4, 2), (2, 1), (1, 1), (1, 1), (1, 1), (1, 1), (1, 1), (7, 2)]


def mg_share(v, total):
    share = 100 * v / total
    return f"{share:.1f}%" if round(share, 1) < 10 else f"{round(share)}%"


def test_missions_page_summary_says_what_for_and_the_grid_headings_say_who(client, grid):
    """D-127: the summary is the missions (a strip and a card each); the operator kinds and their shares are in the
    grid's headings only, so neither split is on the page twice."""
    text = shell_page(client, "missions")
    assert visible(re.search(r"<h1[^>]*>(.*?)</h1>", text).group(1)) == "Missions and operators"
    s_ = lambda v: "" if v == 1 else "s"
    summary = text.split('<div class="x-mgsum">')[1].split('<section')[0]
    assert visible(re.search(r'<p class="x-mgsum-tot">(.*?)</p>', summary).group(1)) == (
        f"{grid['total']:,} working satellites, run by {len(grid['n_op']):,} operator{s_(len(grid['n_op']))}")
    segs = re.findall(r'<span class="x-mgseg x-mm-([0-9]+)" style="flex-grow:([0-9.]+)" tabindex="0" role="img" '
                      r'aria-label="([^"]*)" data-tip="([^"]*)"></span>', summary)
    cards = re.findall(r'<div class="x-mgcard x-mm-([0-9]+)">(.*?)</div>', summary)
    numbers = [str(i) for i in range(1, len(grid["mix"]) + 1)]
    assert [i for i, *_ in segs] == [i for i, _ in cards] == numbers   # one colour each, the strip's and the card's the same
    for (_, grow, label, tip), (_, card), (keys, sats, nops) in zip(segs, cards, grid["mix"]):
        name = MG_SHORT.get(keys[0], keys[0]) if len(keys) == 1 else (
            "Science and other" if "Scientific studies" in keys else "Other missions")
        share, count = mg_share(sats, grid["total"]), f"{sats:,} satellite{s_(sats)}, {nops:,} operator{s_(nops)}"
        assert float(grow) == pytest.approx(max(sats, 0.012 * grid["total"]), abs=0.051)   # at least a 1.2% sliver
        assert html.unescape(tip).split("|") == [name, f"{share} of working satellites", count]
        assert html.unescape(label) == html.unescape(tip).replace("|", ", ")
        assert visible(card).startswith(name)
        assert re.findall(r"<p[^>]*>(.*?)</p>", card)[1:] == [share, count]
    assert not any(name in visible(summary) for name in MG_NAME.values())   # who runs them is not repeated here
    heads = re.findall(r'<tr class="x-mg-gh x-gh-([a-z]+)">(.*?)</tr>', text)
    assert [(k, " ".join(visible(h).split())) for k, h in heads] == [
        (g["k"], f"{MG_NAME[g['k']]} {round(100 * g['sats'] / grid['total'])}% {len(g['ops']):,} operator{s_(len(g['ops']))} "
                 f"run{'s' if len(g['ops']) == 1 else ''} {g['sats']:,} satellite{s_(g['sats'])}") for g in grid["groups"]]


def test_missions_grid_columns_rows_and_dots(client, grid):
    text = panel_of(shell_page(client, "missions"), "missions-grid")
    heads = [visible(h) for h in re.findall(r'<span class="x-mg-ph">(.*?)</span></span></th>', text)]
    assert heads == [MG_SHORT.get(c, c) for c in grid["cols"]]
    body = text.split("<tbody>")[1].split("</tbody>")[0]
    rows = re.findall(r"<tr(?: class=\"([^\"]*)\")?>(.*?)</tr>", body)
    biggest = max([mg_cell(grid, [op], c) for g in grid["groups"] for op in g["top"] for c in grid["cols"]]
                  + [mg_cell(grid, g["rest"], c) for g in grid["groups"] for c in grid["cols"]])
    want = []
    for g in grid["groups"]:
        want.append((f"x-mg-gh x-gh-{g['k']}", None, None))
        want += [("", op, [mg_cell(grid, [op], c) for c in grid["cols"]]) for op in g["top"]]
        if g["rest"]:
            want.append(("x-mg-others", f"{len(g['rest']):,} other{'' if len(g['rest']) == 1 else 's'}",
                         [mg_cell(grid, g["rest"], c) for c in grid["cols"]]))
    assert [r[0] for r in rows] == [w[0] for w in want]
    for (cls, cells_html), (_, name, counts) in zip(rows, want):
        if cls.startswith("x-mg-gh"):
            continue
        label = html.unescape(re.search(r'<th scope="row" class="x-mg-nm">([^<]*) <em>', cells_html).group(1))
        assert label == name
        tds = re.findall(r"<td( [^>]*)?>(.*?)</td>", cells_html)
        assert len(tds) == len(grid["cols"])
        for (attrs, inner), v, col in zip(tds, counts, grid["cols"]):
            td = attrs + inner
            if not v:
                assert td == ""
                continue
            # the laptop dot, 3 + 12 (v / largest)^0.35 px; the phone dot, 2 + 6 (v / largest)^0.35 px in a 16 px box
            circles = re.findall(r'<circle r="([0-9.]+)" class="([^"]*)"', inner)
            dash = " x-mg-dash" if cls == "x-mg-others" else ""
            kind = re.fullmatch(r"x-mg-(com|civ|def|aca) x-mg-wide" + dash, circles[0][1]).group(1)
            assert len(circles) == 2 and circles[1][1] == f"x-mg-{kind} x-mg-narrow{dash}"
            assert float(circles[0][0]) == pytest.approx(3 + 12 * (v / biggest) ** 0.35, abs=0.051)
            assert float(circles[1][0]) == pytest.approx((2 + 6 * (v / biggest) ** 0.35) * 42 / 16, abs=0.051)
            assert 'class="x-mg-cell"' in attrs   # the whole cell is the target
            tip = html.unescape(re.search(r'data-tip="([^"]*)"', td).group(1)).split("|")
            assert tip[1:] == [f"{v:,} working satellite{'' if v == 1 else 's'}", f"Mission: {MG_SHORT.get(col, col)}"]
            assert 'tabindex="0"' in attrs   # reachable by keyboard, figures on focus (assets/09_explore.js)


def test_missions_page_says_how_it_is_counted(client, grid):
    text = panel_of(shell_page(client, "missions"), "missions-grid")
    note = visible(re.search(r'<details class="x-how">(.*?)</details>', text, re.S).group(1))
    assert "the ownership class most of its working satellites carry" in note
    assert "A satellite with two jobs counts in both missions" in note
    assert "the four kinds add up to the working satellites" in note
    if grid["other"]:
        assert f"({', '.join(grid['other'][:-1])} and {grid['other'][-1]})" in note or f"({grid['other'][0]})" in note
    if grid["unassigned"]:
        assert f"{grid['unassigned']:,} working satellite" in note and "left out" in note
    assert 'class="x-dotf"' not in text and 'class="x-oplist"' not in text
    assert 'class="x-mtiles"' not in text and 'class="x-leadcard"' not in shell_page(client, "missions")


def test_operators_address_redirects_permanently_to_missions(client):
    for path, query in (("/explore/operators", ""), ("/explore/operators/", ""), ("/explore/operators", "a=1")):
        got = client.get(path + (f"?{query}" if query else ""))
        assert got.status_code == 301, path
        assert urlsplit(got.headers["Location"]).path == "/explore/missions"
        assert urlsplit(got.headers["Location"]).query == query
    assert client.post("/explore/operators").status_code == 308
    assert client.get("/explore/missions").status_code == 200
    assert client.get("/explore/fragment/operators").status_code == 404   # no separate view any more


def test_no_page_links_the_operators_address(client):
    for view in VIEWS + ["faq"]:
        assert "/explore/operators" not in fragment(client, view), view


def test_orbits_head_gives_the_figures_without_repeating_the_finding(client, objects, kinds):
    """Owner, 22 Dec 2026: the sub-line is the figures only."""
    sub = visible(re.search(r'<p class="x-finding"[^>]*>.*?<em>(.*?)</em>', fragment(client, "orbits")).group(1))
    leo = int(((kinds == "w") & (objects["orbit_class"] == "LEO")).sum())
    assert sub == f"{leo:,} of {int((kinds == 'w').sum()):,} working satellites."


def test_owner_is_credited_to_space_track_with_gcat_only_for_cis_and_tbd(client):
    """The owner country is Space-Track's country code (GP COUNTRY_CODE); GCAT's owner State is used only where
    Space-Track gives CIS or TBD (int__xsrc__satellite_gcat_matched, owner_country_source). The pages say both, and
    none credits the owner to GCAT alone."""
    countries = visible(fragment(client, "countries"))
    assert "Owner and object type from USSPACECOM via Space-Track.org" in countries
    assert "owner for Space-Track's CIS (USSR or Russia) and TBD objects from GCAT" in countries
    assert "Owner is the country or organisation Space-Track (USSPACECOM) records for the object" in countries
    systems = visible(fragment(client, "systems"))
    assert "owner and orbit class from the latest orbit data (USSPACECOM via Space-Track.org)" in systems
    faq = visible(fragment(client, "faq"))
    assert "Each object's owning country comes from Space-Track (USSPACECOM)" in faq
    for text in (countries, systems, faq):
        assert "Owner from GCAT" not in text and "owner comes from GCAT" not in text
        assert "purpose, owner and launch years from GCAT" not in text

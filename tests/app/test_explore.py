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

VIEWS = ["summary", "countries", "launches", "orbits", "missions", "constellations", "systems", "operators", "junk"]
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
    return [html.unescape(h) for h in re.findall(r'href="([^"]*)"', text)]


def visible(text):
    """The fragment's text as a reader sees it: tags and soft hyphens out, entities decoded, spaces collapsed."""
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


def test_the_operators_view_shows_the_datas_names_unchanged(client, details, objects, kinds):
    """The app applies no joining rule of its own: every operator named on the view is a name in the data."""
    column = "operator_group_name" if "operator_group_name" in details else "operator_name"
    working = (objects[kinds == "w"].drop(columns=[column], errors="ignore")   # objects carries it too since D-073
               .merge(details[["satcat_id", column]], on="satcat_id", how="left"))
    in_data = set(working[column].dropna())
    shown = re.findall(r'class="x-ol-name">([^<]*)<', fragment(client, "operators"))
    assert shown and {html.unescape(name) for name in shown} <= in_data
    top = working[column].dropna().value_counts()
    assert html.unescape(shown[0]) in set(top[top == top.max()].index)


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
                assert (key, values) in (("status", ["All"]), ("status", ["Active"]), ("types", ["all"])), href


def test_summary_has_a_card_for_every_view(client):
    text = fragment(client, "summary")
    cards = re.findall(r'<a class="x-card" href="([^"]+)"', text)
    assert cards == ["/explore/countries", "/explore/launches", "/explore/orbits", "/explore/constellations",
                     "/explore/systems", "/explore/operators", "/explore/missions", "/explore/junk", "/events/reentries"]
    assert "x-mrow" not in text   # no bar previews (owner, 29 Nov): each card previews its view with pictures


def test_summary_and_junk_state_the_samples_numbers(client, objects, kinds):
    junk = int((kinds != "w").sum())
    leo = int(((kinds == "w") & (objects["orbit_class"] == "LEO")).sum())
    summary = visible(fragment(client, "summary"))
    assert f"{leo:,} working satellites are in low Earth orbit" in summary
    assert f"{junk:,} inactive satellites, rocket bodies and pieces of debris" in summary
    page = visible(fragment(client, "junk"))
    assert f"{junk:,} pieces of space junk are tracked" in page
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


def test_a_thin_catalogue_falls_back_instead_of_failing(capsys):
    from app.core.state import draw_explore
    objects, details = read("objects.json.gz"), read("object_detail.json.gz")
    assert draw_explore(objects[:1], details) == {}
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

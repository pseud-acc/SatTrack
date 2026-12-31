"""A fleet's full page (D-134): every section written by the server from the fleet_profiles dataset, at the fleet's own
address, with the shorter page kept for a fleet without a profile.

The profiles are the sample in tests/app_data/fleet_profiles (GPS, OneWeb and SDCM whole, Starlink cut to every 37th
satellite). Expected figures come from that file with plain Python, never from the app's helpers.
"""
import gzip
import html
import json
import re

import pytest

from _support import APP_DATA_DIR, REPO_ROOT

# in this order; no Satellites tab here (the store is built without the list), and Compare needs another fleet of the kind
TABS = {"starlink": ("grow", "above", "orbits", "coverage", "launches", "risks", "compare", "story", "use"),
        "gps": ("grow", "above", "orbits", "coverage", "launches", "risks", "story", "use")}
TABS |= {"oneweb": TABS["starlink"], "sdcm": TABS["gps"]}
SLUGS = {"starlink": "Starlink", "oneweb": "OneWeb", "gps": "GPS", "sdcm": "SDCM"}


def read(name):
    return json.loads(gzip.decompress((APP_DATA_DIR / name).read_bytes()))


@pytest.fixture(scope="module")
def sample():
    return read("fleet_profiles/fleet_profiles.json.gz")


@pytest.fixture(scope="module")
def records(sample):
    return {r["fleet_name"]: r for r in sample["records"]}


@pytest.fixture(scope="module")
def stores(app_module, sample):
    from app.core.fleet_pages import build_store
    objects = read("objects.json.gz")

    def build(doc):
        return build_store(objects["records"], read("history_yearly.json.gz"), None, objects["generated_at"], None,
                           yearly_doc=read("fleet_yearly.json.gz"), daily_doc=read("fleet_daily.json.gz"), profiles_doc=doc)
    return build


@pytest.fixture(scope="module")
def full(stores, sample):
    return stores(sample)


@pytest.fixture
def get(client, full, monkeypatch):
    """GET as a visitor, with the profiles loaded."""
    from app.core import state
    monkeypatch.setitem(state.get_app_data()["data"], "fleet_pages", full)
    return client.get


def text_of(page):
    body = page.split("<main", 1)[1].split("</main>", 1)[0]
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body)))


def test_the_sample_follows_the_contract(sample):
    from jsonschema import Draft202012Validator
    schema = json.loads((REPO_ROOT / "app" / "contracts" / "fleet_profiles.schema.json").read_text(encoding="utf-8"))
    assert list(Draft202012Validator(schema).iter_errors(sample)) == []
    assert {r["fleet_name"] for r in sample["records"]} == set(SLUGS.values())


@pytest.mark.parametrize("slug, name", SLUGS.items())
def test_each_fleet_has_every_section_and_its_own_figures(get, records, slug, name):
    r = get(f"/fleets/{slug}")
    page, me = r.get_data(as_text=True), records[name]
    assert r.status_code == 200
    assert tuple(re.findall(r'id="tab-fleet-([a-z]+)"', page)) == TABS[slug]
    assert set(re.findall(r'id="pane-fleet-([a-z]+)"', page)) == set(TABS[slug])
    assert len(re.findall(r"<h1", page)) == 1
    text = text_of(page)
    assert f"{me['working']:,} working satellites" in text
    rows = re.findall(r"<tr>(?!<th)(.*?)</tr>", page.split('id="fp-launches"', 1)[1].split("</table>", 1)[0], re.S)   # the newest; the script adds the rest
    assert len(rows) == min(8, len(me["launches"]))
    for row, q in zip(rows, me["launches"]):
        year, _, d = q["launch_date"].split("-")
        assert f"{int(d)} " in row and year in row and f">{q['carried']:,}<" in row, q["launch_date"]
    if me["close_passes"]:
        shown = [int(i) for i in dict.fromkeys(re.findall(r'data-pass="(\d+)"', page))]
        assert shown == list(range(len(shown))) and len(shown) >= min(6, len(me["close_passes"]))
    ids = re.findall(r'\sid="([^"]+)"', page)
    assert len(ids) == len(set(ids)), [i for i in ids if ids.count(i) > 1][:5]


@pytest.mark.parametrize("slug", SLUGS)
def test_visitors_never_read_internal_words_or_unfinished_features(get, slug):
    text = text_of(get(f"/fleets/{slug}").get_data(as_text=True))
    for bad in (r"\bD-\d{3}\b", r"\bNone(,|\)|\.|$)", r"\bnan\b", r"undefined", r"[Pp]laceholder", r"coming soon", r"[Oo]wner \(", r"isn.t in our records",
                r"Would this method", r"\.ics\b", r"news\.xml", r"<iframe"):
        assert not re.search(bad, text), (slug, bad, re.search(f".{{0,60}}{bad}.{{0,40}}", text))


@pytest.mark.parametrize("slug, query", [("starlink", "fleet=Starlink"), ("gps", "fleet=GPS"), ("oneweb", "fleet=OneWeb"), ("sdcm", "")])
def test_above_you_always_links_to_the_passes_page(get, slug, query):
    page = get(f"/fleets/{slug}").get_data(as_text=True)
    pane = page.split('id="pane-fleet-above"', 1)[1].split('id="pane-fleet-orbits"', 1)[0]
    link = re.search(r'<a [^>]*id="fleet-passes"[^>]*>', pane)
    assert link, slug
    address = html.unescape(re.search(r'href="([^"]+)"', link[0])[1])
    assert address.startswith("/tools/passes") or address.startswith("/passes"), address
    assert get(address.split("#")[0]).status_code == 200, address


def test_a_failure_shows_its_cause_only_when_the_data_has_one(client, stores, sample, monkeypatch):
    from app.core import state
    data, doc = state.get_app_data()["data"], json.loads(json.dumps(sample))
    star = next(r for r in doc["records"] if r["fleet_name"] == "Starlink")
    bad = next(q for q in star["launches"] if q["outcome"] == "wrong_orbit")
    cause = bad["failure_cause"]
    assert cause
    monkeypatch.setitem(data, "fleet_pages", stores(doc))
    assert html.escape(cause) in client.get("/fleets/starlink").get_data(as_text=True) or cause in text_of(client.get("/fleets/starlink").get_data(as_text=True))
    bad["failure_cause"] = None
    monkeypatch.setitem(data, "fleet_pages", stores(doc))
    text = text_of(client.get("/fleets/starlink").get_data(as_text=True))
    assert cause not in text and "What went wrong" in text and not re.search(r"cause (is|isn)|no cause|unknown cause", text, re.I)


def test_gps_cites_each_figure_to_the_page_that_gives_it(get):
    page = get("/fleets/gps").get_data(as_text=True)
    part = page.split('id="fleet-planned"', 1)[1].split("</section>", 1)[0]
    figures = re.split(r"<b>24</b> satellites|about 20,200 km up|tilted 55°", part)    # what follows each figure is its own source
    assert len(figures) == 4
    (count, height, tilt) = [[(a, html.unescape(q)) for a, q in re.findall(r'<a href="([^"]+)"[^>]*>.*?</a>.*?<q>(.*?)</q>', f, re.S)]
                             for f in figures[1:]]
    assert len(count) == len(height) == len(tilt) == 1
    assert count[0][0] == height[0][0] == "https://www.gps.gov/space-segment" and "briefing" in part and tilt[0][0].endswith(".pdf")
    assert "six" in count[0][1] and "four" in count[0][1] and "20,200 km" in height[0][1] and "55°" in tilt[0][1]


def test_two_catalogues_that_disagree_are_explained_beside_the_count(get, records):
    me = records["GPS"]
    assert me["working_with_public_orbit"] > me["working"]
    text = text_of(get("/fleets/gps").get_data(as_text=True))
    assert f"This counts the {me['working_with_public_orbit']}" in text and f"The {me['working']} at the top is from GCAT" in text


def test_the_scripts_data_is_the_fleets_record(get, records):
    r = get("/fleets/gps/profile.json")
    assert r.status_code == 200 and r.mimetype == "application/json" and r.get_json() == records["GPS"]
    assert get("/fleets/gps/profile.json", headers={"If-None-Match": r.headers["ETag"]}).status_code == 304
    members = get("/fleets/members/internet.json").get_json()
    assert {m["name"] for m in members} >= {"Starlink", "OneWeb"}
    land = get("/fleets/land.json")
    assert land.status_code == 200 and len(land.get_json()) > 50
    for missing in ("/fleets/none/profile.json", "/fleets/galileo/profile.json", "/fleets/members/none.json"):
        assert get(missing).status_code == 404, missing


def test_a_fleet_without_a_profile_keeps_the_shorter_page(get):
    page = get("/fleets/galileo").get_data(as_text=True)
    assert 'id="tab-fleet-now"' in page and "fp-hero" not in page and "fleet_profile.js" not in page


def with_operator(stores, sample, **more):
    """A store whose SpaceX entry is changed, built afresh so no page is remembered from another test."""
    return stores(sample | {"operators": [sample["operators"][0] | more]})


def test_an_operator_with_one_main_fleet_leads_to_that_fleets_page(stores, sample):
    s = with_operator(stores, sample)
    page = s.render(s.get("operator/spacex"))
    assert "Nearly all of its working satellites are Starlink" in page
    assert 'href="/fleets/starlink"' in page and 'id="fp-globe"' in page
    assert re.search(r'<option value="/fleets/operator/spacex"[^>]* selected', page)
    assert '<option value="/fleets/operator/spacex"' in s.render(s.get("starlink"))


def test_an_operator_with_no_public_orbits_says_so_and_draws_no_globe(stores, sample):
    s = with_operator(stores, sample, working_with_public_orbit=0, main_fleet_kind=None, main_fleet_name=None, main_fleet_working=0,
                      organisation_name="A Secret Office")
    page = s.render(s.get("operator/spacex"))
    assert "none with a public orbit" in page and "A Secret Office" in page
    assert 'id="fp-globe"' not in page and "data-config" not in page


def test_a_fleet_with_secret_orbits_counts_them_in_its_share(stores, sample):
    """A fifth of its orbits public: the share is of every working satellite, not only of those with an orbit to draw."""
    half = json.loads(json.dumps(sample))
    r = next(r for r in half["records"] if r["fleet_name"] == "GPS")
    r["working_with_public_orbit"], r["percent_of_all_working"], r["years"][-1]["percent_of_all_working"] = r["working"] // 5, .04, 7.0
    s = stores(half)
    page = s.render(s.get("gps"))
    assert '<dd id="fleet-share">7%' in page and "have public orbits, so the maps and passes here show those" in page


def test_satellites_alone_on_their_tracks_are_not_called_planes(stores, sample):
    """Three or more tracks with one satellite each: no plane count, and the page still opens."""
    lone = json.loads(json.dumps(sample))
    r = next(r for r in lone["records"] if r["fleet_name"] == "OneWeb")
    for g in r["plane_groups"]:
        for p in g["planes"] or []:
            p["satellites"] = 1
    s = stores(lone)
    assert "planes: one tilt" not in s.render(s.get("oneweb"))


@pytest.mark.parametrize("doc", [None, {"dataset": "fleet_profiles", "records": "?"}, {"dataset": "other", "records": []}])
def test_without_usable_profiles_every_fleet_has_the_shorter_page(client, stores, doc, monkeypatch):
    from app.core import state
    monkeypatch.setitem(state.get_app_data()["data"], "fleet_pages", stores(doc))
    r = client.get("/fleets/starlink")
    assert r.status_code == 200 and 'id="tab-fleet-now"' in r.get_data(as_text=True)


def test_the_scripts_places_are_the_exporters():
    """The list of places is in two languages; the coverage table and the sky must mean the same city by a name."""
    exporter = (REPO_ROOT / "pipeline" / "scripts" / "export_fleet_profiles.py").read_text(encoding="utf-8")
    script = (REPO_ROOT / "static" / "viewer" / "fleet_profile.js").read_text(encoding="utf-8")
    block = exporter[exporter.index("CITIES ="):]
    block = block[:block.index("\n\n")]
    there = {(n, float(a), float(b), z) for n, a, b, z in re.findall(r'"([^"]+)",\s*(-?[\d.]+),\s*(-?[\d.]+),\s*"([A-Z]\w+/\w+)"', block)}
    block = script[script.index("const PLACES = {"):]
    block = block[:block.index("};")]
    here = {(n.strip('"'), float(a), float(b), z) for n, a, b, z in re.findall(r'("[^"]+"|\w+): \[(-?[\d.]+), (-?[\d.]+), "([^"]+)"\]', block)}
    assert len(there) == 12 and here == there


# ---- /fleets, the way in (app/core/fleet_entry.py) ---------------------------------------------------------------------

def index_rows(text):
    """{address: (use, count)} of the list's rows, in order."""
    return {a: (u, int(n.replace(",", ""))) for a, u, n in re.findall(
        r'<li><a id="fleet-row-[^"]*" href="/fleets/([^"]*)"[^>]*data-use="([^"]*)".*?<span class="fe-n">([\d,]+)</span>', text)}


def test_every_row_of_the_index_opens_a_page_with_the_same_count(get, records):
    text = get("/fleets").get_data(as_text=True)
    rows = index_rows(text)
    assert len(rows) == text.count('id="fleet-row-') > 50
    for slug, name in SLUGS.items():   # a full page's figure and its row's are one figure
        use, count = rows[slug]
        assert count == records[name]["working"] and use == records[name]["service"]
        assert f'>{count:,}</dd>' in get(f"/fleets/{slug}").get_data(as_text=True)
    assert all(get(f"/fleets/{slug}").status_code == 200 for slug in list(rows)[:6] + list(rows)[-6:])
    table = re.search(r'id="fleet-table-constellation">(.*?)</table>', text, re.S).group(1)
    assert dict(re.findall(r'<tr data-name="([^"]*)" data-working="(\d+)"', table))["starlink"] == str(records["Starlink"]["working"])


def test_the_globes_file_lights_the_working_satellites_with_a_public_orbit(get):
    rows = index_rows(get("/fleets").get_data(as_text=True))
    got = json.loads(get("/fleets/index.json").get_data())
    assert set(got) == set(rows)
    want = {"starlink": set(), "gps": set()}
    for r in read("objects.json.gz")["records"]:
        if r["object_type"] == "PAYLOAD" and r["operational_status"] == "Active":
            if r["satellite_constellation_name"] == "Starlink":
                want["starlink"].add(r["satcat_id"])
            if "GPS" in (r["satellite_system_names"] or []):
                want["gps"].add(r["satcat_id"])
    for slug, ids in want.items():
        total, out = 0, []
        for step in got[slug]:
            total += step
            out.append(total)
        assert set(out) == ids and len(out) == len(ids) > 0
    assert json.loads(get("/fleets/land.json").get_data())


def test_the_index_is_whole_without_the_profiles(client):
    """Before fleet_profiles is published: every row, link and count, only no filters."""
    text = client.get("/fleets").get_data(as_text=True)
    assert len(index_rows(text)) == text.count('id="fleet-row-') > 50
    assert 'id="fleet-use-' not in text and 'id="fleet-why-navigation"' not in text and 'id="fleet-find"' in text
    assert set(json.loads(client.get("/fleets/index.json").get_data())) == set(index_rows(text))


def test_operators_are_filtered_by_gcats_class_once_the_data_has_it(stores, sample, monkeypatch, client):
    from app.core import state
    from app.core.fleet_pages import build_store  # noqa: F401  (the store under test is built by it)
    names = ("SpaceX", "ESA", "NRO", "Spire")
    entry = sample["operators"][0]
    listed = [entry | {"operator_name": n, "main_fleet_kind": None, "main_fleet_name": None, "organisation_class": c}
              for n, c in zip(names, ("B", "C", "D", None))]
    monkeypatch.setitem(state.get_app_data()["data"], "fleet_pages", stores(sample | {"operators": listed}))
    text = client.get("/fleets").get_data(as_text=True)
    rows = index_rows(text)
    assert [rows[f"operator/{n.lower()}"][0] for n in names] == ["B", "C", "D", ""]
    for key, label in (("all", "All"), ("B", "Companies"), ("C", "Space agencies and governments"), ("D", "Militaries")):
        assert re.search(rf'id="fleet-use-operator-{key}"[^>]*>{label}</button>', text)


def test_the_globe_is_asked_for_with_the_page(get, client):
    """Its script, data and worker come as preload links, not one after another once the page has loaded (29 Dec 2026)."""
    from app.core.viewer import viewer_state
    if not viewer_state()["available"]:
        pytest.skip("no viewer files here")
    for path, script in (("/fleets", "fleets_entry.js"), ("/fleets/starlink", "fleet_profile.js")):
        link = get(path).headers["Link"]
        for part in (f"/static/viewer/{script}?v=", "/static/viewer/story_globe.js>; rel=modulepreload", "/data/home_globe.json", "home_worker.js", "earth.jpg"):
            assert part in link, (path, part)
        assert f'{link.split("<")[1].split(">")[0]}' in get(path).get_data(as_text=True)   # the very file the page runs
    assert "Link" not in get("/fleets/operator").headers


def test_the_pages_read_the_published_facts_and_stand_without_them(client, get, stores, sample, monkeypatch):
    """The facts are a published dataset (D-136). Until it is published each page keeps its own figures."""
    from app.core import fleet_profile_pages as fpp, state
    facts = read("fleet_facts.json.gz")
    star = next(r for r in facts["records"] if r["fleet_name"] == "Starlink")
    page = get("/fleets/starlink").get_data(as_text=True)
    assert star["decisions"][0]["url"] in html.unescape(page)
    assert client.get("/data/fleet_facts.json").get_json(force=True)["records"] == facts["records"]
    monkeypatch.setattr(fpp, "_facts", fpp.facts())       # put back afterwards
    fpp.use_facts(None)
    monkeypatch.setitem(state.get_app_data()["data"], "fleet_pages", stores(sample))
    for slug, name in SLUGS.items():
        r = client.get(f"/fleets/{slug}")
        text = text_of(r.get_data(as_text=True))
        assert r.status_code == 200 and "working satellites" in text and not re.search(r"\bNone(,|\)|\.|$)", text), slug
    assert client.get("/fleets").status_code == 200


def test_the_facts_sample_follows_the_contract():
    from jsonschema import Draft202012Validator
    schema = json.loads((REPO_ROOT / "app" / "contracts" / "fleet_facts.schema.json").read_text(encoding="utf-8"))
    assert list(Draft202012Validator(schema).iter_errors(read("fleet_facts.json.gz"))) == []


# ---- the regulator, named ----------------------------------------------------------------------------------------

def title_and_about(page):
    return (html.unescape(re.search(r"<title>(.*?)</title>", page).group(1)),
            html.unescape(re.search(r'<meta name="description" content="([^"]*)"', page).group(1)))


def test_a_fleet_with_regulator_decisions_names_the_fcc_in_its_words_title_and_description(get):
    """A search for a fleet's licences must find its page: the regulator is named in full in the page's own words (not only
    behind an ⓘ), and the title and description say the page has licences and decisions. Counted here from fleet_facts."""
    facts = {r["fleet_name"]: r.get("decisions", []) for r in read("fleet_facts.json.gz")["records"]}
    assert len(facts["Starlink"]) > 5 and facts["OneWeb"] and not facts.get("GPS")
    for slug, name in SLUGS.items():
        page = get(f"/fleets/{slug}").get_data(as_text=True)
        title, about = title_and_about(page)
        rows = facts.get(name, [])
        fcc = [d for d in rows if d["regulator"] == "FCC (US)" and "fcc.gov/" in d["url"]]
        assert len(title) <= 72 and 60 <= len(about) <= 190, (slug, len(title), len(about))
        if not rows:                                     # no decisions: today's words, and no promise of any
            assert title == f"{name}: {'constellation' if slug in ('starlink', 'oneweb') else 'satellite system'}, working satellites and history · SatTrack"
            assert "licence" not in about and "regulator" not in about and "fp-decisions-by" not in page
            continue
        assert title == f"{name}: constellation, satellites, licences and history · SatTrack"
        assert f"Also: its licences and {len(rows)} regulator decisions" in about
        assert ("with links to the FCC’s documents" in about) == bool(fcc)
        lead = html.unescape(re.search(r'id="fp-decisions-by">(.*?)</p>', page).group(1))
        assert "the FCC (Federal Communications Commission), the US regulator" in lead
        assert ("Ofcom, the UK regulator" in lead) == any(d["regulator"] == "Ofcom (UK)" for d in rows)
        assert ("links to the FCC’s own document" in lead) == (len(fcc) == sum(d["regulator"] == "FCC (US)" for d in rows))
        seen = text_of(page)
        assert seen.index("Federal Communications Commission") < seen.index(rows[-1]["text"])   # named before the first decision


def test_the_fleets_index_says_pages_hold_fcc_decisions_only_while_one_does(client, get, stores, sample, monkeypatch):
    from app.core import fleet_profile_pages as fpp, state
    page = get("/fleets").get_data(as_text=True)
    title, about = title_and_about(page)
    assert "FCC licence decisions" in about and 60 <= len(about) <= 190 and len(title) <= 72
    assert "each decision by the FCC (Federal Communications Commission), the US regulator, links to the FCC’s own document" in text_of(page)
    monkeypatch.setattr(fpp, "_facts", fpp.facts())       # put back afterwards
    fpp.use_facts(None)                                   # no facts published: no decisions on any page, so none promised
    monkeypatch.setitem(state.get_app_data()["data"], "fleet_pages", stores(sample))
    page = client.get("/fleets").get_data(as_text=True)
    assert "FCC" not in title_and_about(page)[1] and "Federal Communications Commission" not in text_of(page)
    assert "Plans and rulings appear where a regulator or the operator has published them." in text_of(page)

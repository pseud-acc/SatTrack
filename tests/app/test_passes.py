"""The Passes page, server side (roadmap 7.1; D-081, D-082): tests/e2e/test_passes.py covers the page itself.

Scope: the router returns the host element with same-origin addresses and nothing else; no Dash callback reads or
writes anything on the page, so the visitor's place has no way to reach the server; the page's files exist and are
served; without verified vendor files the page says so; the FAQ states the rules the script applies (read from the
script itself); the page's script never sends the place anywhere (no request is built from it) and never writes it
to the address.
"""
import gzip
import json
import re

import brotli
import pytest

from _support import REPO_ROOT, layout_by_id
from test_pages import page, text, walk

PASSES = REPO_ROOT / "static" / "passes"


@pytest.fixture(scope="module")
def host(callbacks):
    tree = page(callbacks, "/passes")
    assert tree["props"]["id"] == "page-passes"
    return tree


@pytest.fixture(scope="module")
def config(host):
    return json.loads(host["props"]["data-config"])


def test_the_page_is_a_host_element_with_same_origin_addresses_only(host, config):
    assert set(config) == {"module", "core", "worker", "css", "satellite", "data", "search", "earth", "ice", "zones", "places",
                           "look", "wmmModule", "wmm", "filters", "filterSpec", "specRules", "cloud", "weather"}
    assert config["weather"] == "https://api.open-meteo.com"   # the one other site, asked only once the visitor presses (D-150)
    # the reference datasets the pipeline publishes (D-082, amended 8 Dec 2026), served like objects.json
    assert config["wmm"] == "/data/wmm.json"         # NOAA's magnetic model, for Look now (D-083)
    for key, value in ((k, v) for k, v in config.items() if k not in ("filters", "specRules", "weather")):
        assert value is None or (value.startswith("/") and not value.startswith("//")), (key, value)
    assert config["data"] == "/data/objects.json"      # the same orbit data the tracker loads
    assert config["search"] == "/data/search.json"     # the tracker's browsable list (D-052)
    assert config["zones"] == "/data/zones.json"     # IANA time zones
    assert config["places"] == "/data/places.json"   # Natural Earth's populated places
    assert [n for n in walk(host) if n.get("type") in ("Input", "Store", "Location", "Dropdown")] == []


@pytest.mark.parametrize("name", ["passes.js", "passes_core.js", "passes_worker.js", "passes.css", "look.js", "wmm.js", "cloud_worker.js"])
def test_the_pages_files_are_served_with_a_content_hash_in_their_address(client, config, name):
    key = {"passes.js": "module", "passes_core.js": "core", "passes_worker.js": "worker", "passes.css": "css",
           "look.js": "look", "wmm.js": "wmmModule", "cloud_worker.js": "cloud"}[name]
    assert re.fullmatch(rf"/static/passes/{re.escape(name)}\?v=[0-9a-f]{{12}}", config[key])
    resp = client.get(config[key])
    assert resp.status_code == 200 and resp.data.replace(b"\r\n", b"\n") == (PASSES / name).read_bytes().replace(b"\r\n", b"\n")


@pytest.mark.parametrize("name, key", [("zones", "zone"), ("places", "ne_id"), ("wmm", ["n", "m"])])
def test_the_reference_datasets_are_served_like_the_other_app_data(client, config, name, key):
    """From the app's own route, as the pipeline compressed them, revalidated with their ETag (D-010, D-012)."""
    resp = client.get(config[name], headers={"Accept-Encoding": "br, gzip"})
    assert resp.status_code == 200 and resp.headers["Content-Encoding"] == "br"
    assert resp.headers["Cache-Control"] == "no-cache" and resp.headers["ETag"]
    doc = json.loads(brotli.decompress(resp.data))
    assert doc["dataset"] == name and doc["key"] == key and doc["count"] == len(doc["records"]) > 0
    assert doc["source"]["licence"] == "Public domain" and len(doc["source"]["sha256"]) == 64
    again = client.get(config[name], headers={"Accept-Encoding": "br, gzip", "If-None-Match": resp.headers["ETag"]})
    assert again.status_code == 304


def test_the_sample_reference_datasets_meet_their_contracts():
    """tests/app_data's three files against app/contracts/<name>.schema.json (the pipeline checks the same)."""
    from jsonschema import Draft202012Validator
    for name in ("zones", "places", "wmm"):
        schema = json.loads((REPO_ROOT / "app" / "contracts" / f"{name}.schema.json").read_text(encoding="utf-8"))
        doc = json.loads(gzip.decompress((REPO_ROOT / "tests" / "app_data" / f"{name}.json.gz").read_bytes()))
        assert list(Draft202012Validator(schema).iter_errors(doc)) == [], name
        assert brotli.decompress((REPO_ROOT / "tests" / "app_data" / f"{name}.json.br").read_bytes()) ==             gzip.decompress((REPO_ROOT / "tests" / "app_data" / f"{name}.json.gz").read_bytes())


def test_no_callback_reads_or_writes_the_passes_page(app_module, dependencies):
    """The place can't reach the server through Dash: nothing on the page is a callback's input, state or output."""
    ids = set(layout_by_id(app_module.create_passes_layout()))
    assert ids == {"page-passes"}
    used = {x["id"] for d in dependencies for x in d["inputs"] + d["state"]}
    used |= {o.split(".")[0] for d in dependencies for o in d["output"].strip(".").split("...")}
    assert not ids & used


def test_the_router_ignores_the_query_string_for_passes(app_module):
    """/passes?sat=25544: the script reads the satellite from the address; the server renders the same element."""
    as_json = lambda c: json.dumps(c.to_plotly_json(), default=lambda o: o.to_plotly_json(), sort_keys=True)
    assert as_json(app_module.display_page("/passes", "?sat=25544")) == as_json(app_module.display_page("/passes"))


def test_without_verified_vendor_files_the_page_says_so(monkeypatch):
    import app.layouts.layout_passes as layout
    monkeypatch.setattr(layout, "viewer_state", lambda: {"available": False, "manifest": None, "reason": "missing"})
    tree = layout.create_passes_layout().to_plotly_json()
    assert "data-config" not in tree["props"]
    assert tree["props"]["children"].children == layout.UNAVAILABLE_TEXT


def test_config_leaves_out_reference_data_the_app_has_not_loaded():
    from app.core.viewer import passes_config
    manifest = {"packages": [{"name": "cesium", "dest": "cesium-1"}, {"name": "satellite.js", "dest": "sat-1"}],
                "files": {}}
    config = passes_config(manifest, datasets={"objects", "places"})
    assert config["zones"] is None and config["places"] == "/data/places.json"
    assert config["wmm"] is None and config["look"].startswith("/static/passes/look.js?v=")   # the view loads without it
    assert passes_config(manifest)["places"] is None   # not published: no names, no chips


def test_without_the_reference_datasets_the_page_still_renders(monkeypatch):
    """A pipeline that has not published them yet (or a sample without them): the page loads and leaves out the
    time-zone guess, the place names and the true-north correction."""
    import app.layouts.layout_passes as layout
    monkeypatch.setattr(layout, "loaded_datasets", lambda: {"objects", "object_detail", "search"})
    config = json.loads(layout.create_passes_layout().to_plotly_json()["props"]["data-config"])
    assert (config["zones"], config["places"], config["wmm"]) == (None, None, None)
    assert config["data"] == "/data/objects.json"


# ---- the script: what it may do with the place ---------------------------------------------------------------------

def source(name):
    return re.sub(r"//[^\n]*", "", (PASSES / name).read_text(encoding="utf-8"))   # code only, comments dropped


def test_the_scripts_only_requests_are_the_apps_own_files():
    """Every fetch() takes an address from the page's config (or the worker's init message, which carries the same
    addresses): none is built from the place. No XMLHttpRequest, beacon, WebSocket or form."""
    for name in ("passes.js", "passes_worker.js", "passes_core.js"):
        code = source(name)
        assert not re.search(r"XMLHttpRequest|sendBeacon|WebSocket|EventSource|\.submit\(|gtag|dataLayer", code), name
        for call in re.findall(r"fetch\(([^)]*)\)", code):
            assert re.fullmatch(r"(url(, \{ credentials: \"same-origin\" \})?|data)", call.strip()), (name, call)
    assert "fetch(" not in source("passes_core.js") and "fetch(" not in source("wmm.js")
    # Look now's one request is the magnetic model's file; nothing is built from the heading or the place
    assert re.findall(r"fetch\(([^)]*)\)", source("look.js")) == ['config.wmm, { credentials: "same-origin" }']
    assert not re.search(r"XMLHttpRequest|sendBeacon|WebSocket|EventSource|localStorage|sessionStorage|replaceState", source("look.js"))
    # the two fetches in passes.js go through get(url), called only with the config's addresses
    assert re.findall(r"(?<![.\w])get\(([^)]*)\)", source("passes.js")) == ["S.cfg.zones", "S.cfg.places"]


def test_the_cloud_forecast_is_asked_for_in_one_place_and_only_when_it_is_on():
    """D-150: the only thing that carries the place anywhere. One worker makes the request, for an address built from the
    place to 0.1 degrees, and one function starts it, which does nothing until the visitor has turned it on."""
    code = source("passes.js")
    assert re.findall(r"fetch\(([^)]*)\)", source("cloud_worker.js")) == ['url, { credentials: "omit", signal: AbortSignal.timeout(12000']
    assert code.count("S.cfg.cloud, {") == 1 and code.count("S.cfg.weather") == 1 and code.count("forecastUrl(") == 1
    asks = code[code.index("function askCloud("):code.index("function setCloud(")]
    assert "S.cfg.weather" in asks and re.search(r"if \(!c\.on \|\| ", asks) and asks.index("!c.on ||") < asks.index("forecastUrl(")
    # turned on by the button, or by the choice kept with a remembered place; nowhere else
    assert re.findall(r"cloud\.on = ([^;]+);|\bc\.on = ([^;]+);", code) == [("true", ""), ("", "on")]
    assert "if (doc.cloud === true) S.cloud.on = true;" in code and code.count("setCloud(true)") == 1
    core = source("passes_core.js")
    url = core[core.index("export const forecastUrl"):core.index(";", core.index("export const forecastUrl"))]
    assert re.findall(r"place\.\w+[^}]*", url) == ["place.lat.toFixed(1)", "place.lon.toFixed(1)"]


def test_only_the_cloud_forecasts_file_may_reach_the_weather_service(client, config):
    policy = lambda path: client.get(path).headers["Content-Security-Policy"]   # noqa: E731
    page = policy("/passes")
    assert "open-meteo" not in page and policy(config["module"]) == policy(config["worker"]) == page
    assert policy(config["cloud"]) == page.replace("connect-src 'self'", "connect-src 'self' https://api.open-meteo.com")


def test_the_address_carries_the_satellite_and_never_the_place():
    """The address is written in three ways only: addressFor() (the choice by mode, D-085: the satellites, a filter as
    the tracker's link parameters, or the mode), and the Back-button entries (D-081 amendment, 7 Dec 2026), which keep
    the same address and hold only the name of the screen. Neither is built from anything about the place."""
    code = source("passes.js")
    assert re.findall(r"const url = (addressFor[^;]*|S\.sat[^;]*);", code) == ["addressFor()"]
    built = code[code.index("function addressFor()"):code.index("function address()")]
    built += code[code.index("function filterQuery(c)"):code.index("function filterFromQuery(q)")]
    assert not re.search(r"place|lat\b|lon\b|geo", built, flags=re.I), built
    assert built.count("return") == 5   # one or more satellites, a filter, the mode; and the filter's parameters
    assert sorted(re.findall(r"(replaceState|pushState)\(([^;]*?)\);", code)) == sorted([
        ("replaceState", 'null, "", url'), ("replaceState", 'null, "", S.pendingUrl'), ("replaceState", 'null, "", addressFor()'),
        ("replaceState", '{ passesScreen: shown }, ""'), ("pushState", '{ passesScreen: shown }, ""')])
    assert re.findall(r"S\.pendingUrl = ([^;]*);", code) == ["url", "null", "null"]
    assert "location.href" not in code and "location.assign" not in code
    assert "console." not in code   # never logged


def test_the_place_is_stored_only_while_remember_is_ticked():
    code = source("passes.js")
    assert code.count("localStorage.setItem") == 1 and "sessionStorage" not in code and "document.cookie" not in code
    assert "if (S.remember && S.place) window.localStorage.setItem(STORE_KEY" in code
    assert "else window.localStorage.removeItem(STORE_KEY)" in code


# ---- the FAQ states the rules the script applies -------------------------------------------------------------------

@pytest.fixture(scope="module")
def faq(client):
    import html
    body = html.unescape(client.get("/explore/fragment/faq").get_data(as_text=True))
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))


def test_faq_answers_the_pass_questions(faq):
    for question in ("How does SatTrack predict passes?", "Why can I only see some passes?",
                     "How does \"Worth looking up\" choose satellites?", "What does \"All satellites\" show?",
                     "How accurate are the pass times?", "Does SatTrack know where I am?",
                     "What do the stars on a pass mean?", "Where does the \"rough guess from your time zone\" come from?",
                     "How does Look now know which way I'm facing?", "How bright will a pass be?", "Where does the cloud forecast come from?"):
        assert question in faq, question
    # Worth looking up (D-084, D-085): stations always, first; brightness estimated from GCAT's size
    assert "always included and listed first" in faq and "estimated from its size in GCAT" in faq
    assert "Hostetler and Cowardin, 2019" in faq and "Open a pass to see the number" in faq
    assert "Experimentally-Derived Phase Function Approximations in Support of the Orbital Debris Program Office" in faq
    assert "General Catalog of Artificial Space Objects (GCAT)" in faq   # the cited sources' titles
    # All satellites (D-085): every object, visible passes only, tonight or 3 days
    assert "Every object SatTrack tracks" in faq and "tonight or the next 3 days" in faq
    assert "USSPACECOM via Space-Track.org" in faq and "SGP4" in faq
    assert "never sent to SatTrack's server" in faq and "about 1 km" in faq and "Remember on this device" in faq
    assert "must not be used for conjunction (collision) assessment" in faq


def test_faq_gives_the_scripts_own_thresholds(faq):
    """The numbers in the answers are the ones in static/passes/passes_core.js, read from the file."""
    core = (PASSES / "passes_core.js").read_text(encoding="utf-8")
    assert re.search(r"export const DARK_SUN_ANGLE = -6;", core) and "at least 6 degrees below your horizon" in faq
    assert re.search(r"export const MIN_VISIBLE_SECONDS = 30;", core) and "at least half a minute" in faq
    assert re.search(r"export const MIN_ANGLES = \[10, 20, 40\];", core) and "10, 20 or 40 degrees" in faq
    rule = re.search(r"return 1 \+ \(highestAngle >= (\d+)\) \+ \(highestAngle >= (\d+)\) \+ \(highestAngle >= (\d+)\) "
                     r"\+ \(visibleSeconds >= (\d+)\);", core)
    assert rule.groups() == ("20", "40", "60", "180")
    assert ("its highest point is at least 20 degrees above the horizon; at least 40 degrees; at least 60 degrees; "
            "it is visible for at least 3 minutes") in faq


def test_the_page_never_says_height_or_altitude_for_the_angle():
    """Owner, 7 Dec 2026: "Lowest height" read like altitude; the filter describes the angle above the horizon."""
    code = (PASSES / "passes.js").read_text(encoding="utf-8")
    visible = " ".join(a or b for a, b in re.findall(r'"([^"\n]*)"|`([^`]*)`', re.sub(r"//[^\n]*", "", code)))
    assert not re.search(r"\b(height|altitude)\b", visible, flags=re.I)
    assert "Only passes that rise higher than" in visible
    assert "The angle above the horizon: 0° is the horizon, 90° is straight up." in visible
    for chip in ("10° clear horizon", "20° above rooftops", "40° high only"):
        assert chip in visible


def test_sources_credits_the_time_zone_database_the_magnetic_model_and_natural_earth(callbacks):
    whole = text(page(callbacks, "/sources"))
    assert "IANA Time Zone Database" in whole and "World Magnetic Model" in whole and "NOAA" in whole
    assert "Natural Earth" in whole and "populated places" in whole


def test_look_now_says_fists_and_never_height_or_altitude():
    code = re.sub(r"//[^\n]*", "", (PASSES / "look.js").read_text(encoding="utf-8"))
    shown = " ".join(a or b for a, b in re.findall(r'"([^"\n]*)"|`([^`]*)`', code))
    shown = re.sub(r"<[^>]*>", " ", shown)   # the drawing's SVG markup (width="..." height="...") is not wording
    assert not re.search(r"\b(height|altitude)\b", shown, flags=re.I)
    for words in ("Turn ", "Look up ", "Gone into Earth's shadow", "Pass over", "Get ready: face ",
                  "A steady bright star, moving smoothly. Blinking lights are a plane.",
                  "Wave your phone in a figure of 8"):
        assert words in shown, words
    assert "export const POOR_ACCURACY = 20;" in (PASSES / "look.js").read_text(encoding="utf-8")


def test_satellite_pages_and_the_sitemap_link_to_passes(client):
    # Tools > Passes over me (D-121, owner 24 Dec 2026): in the satellite page's bar, and search offers it
    text = client.get("/satellite/12").get_data(as_text=True)
    assert '<a href="/passes" class="st-nav-pop-item" id="nav-passes-pv-passes">Passes over me</a>' in text
    assert "&quot;Passes over me&quot;,&quot;href&quot;:&quot;/passes&quot;" in text
    assert "<loc>https://www.sattrackapp.com/passes</loc>" in client.get("/sitemap.xml").get_data(as_text=True)


# ---- many satellites at once (D-085) ----------------------------------------------------------------------------------

def test_the_owners_thresholds_are_one_named_constant_each():
    """Owner, 7 Dec 2026: Worth looking up = passes of magnitude 4.0 or brighter (plus the stations); all satellites
    capped at tonight and 3 days. Each number is written once, where the code uses it."""
    core = (PASSES / "passes_core.js").read_text(encoding="utf-8")
    page = (PASSES / "passes.js").read_text(encoding="utf-8")
    assert re.findall(r"export const WORTH_LOOKING_UP_MAGNITUDE = ([\d.]+);", core) == ["4.0"]
    assert "WORTH_LOOKING_UP_MAGNITUDE" in (PASSES / "passes_worker.js").read_text(encoding="utf-8")
    assert re.search(r'const CAPPED_SPANS = \["tonight", "3"\];', page)
    assert re.search(r"const BIG_SELECTION = 5000, PAGE = 50, CHUNK = 48, POOL_MAX = 6, HELD = 3, MAX_LINK_IDS = 20;", page)


def test_the_brightness_estimate_is_never_shown():
    """Owner, 7 Dec 2026: "Rank only, for now". The page's wording never offers a magnitude."""
    code = source("passes.js")
    shown = " ".join(a or b for a, b in re.findall(r'"([^"\n]*)"|`([^`]*)`', code))
    assert not re.search(r"\bmagnitude|\bmag\b", shown, flags=re.I)
    assert "p.mag" in code   # used, for the order


def test_the_filter_screen_offers_the_trackers_own_filters(config):
    """Owner, 7 Dec 2026: every filter the tracker has, with its labels, options and rules (D-085). The config carries
    the tracker panel's own definitions and the filter spec's browser implementation and rules (as the tracker's)."""
    from app.core import filter_spec
    from app.core.state import get_app_data
    from app.helper.helper__app_data import ORBIT_CLASSES, ORBIT_NAMES, STATUS_CHOICES, launch_year_bounds
    from app.helper.helper__filter_display import ROWS, TYPE_LABELS, default_controls
    f = config["filters"]
    assert f["types"] == [[t, TYPE_LABELS[t]] for t in ("PAYLOAD", "ROCKET BODY", "DEBRIS")] and f["junk"] == ["ROCKET BODY", "DEBRIS"]
    assert f["status"] == [[k, v] for k, v in STATUS_CHOICES.items()] and f["orbits"] == [[c, ORBIT_NAMES[c]] for c in ORBIT_CLASSES]
    assert f["years"] == launch_year_bounds() and f["unknown"] == "Unknown"
    assert f["rows"] == {name: filter_spec.label(field) for name, field in ROWS.items()}
    options = get_app_data()["filter"]["options"]
    for name in ("constellation", "system", "owner", "launchvehicle", "purpose"):
        assert f["options"][name] == [str(v) for v in options[name]] and f["options"][name], name
    # Space stations only (look refresh) is the tracker's link from the Fleets menu; Passes always lists the stations
    # in Worth looking up (D-084), so its filter screen does not offer that switch
    assert f["defaults"] == {k: v for k, v in default_controls().items() if k not in ("satname", "satcatid", "stations")}
    from app.helper.helper__filter_display import widened_controls
    assert f["wide"] == {**{k: v for k, v in widened_controls().items() if k not in ("satname", "satcatid", "stations")},
                         "types": ["PAYLOAD", "ROCKET BODY", "DEBRIS"], "systemprimary": False}
    assert config["specRules"] == filter_spec.browser_rules()
    assert re.fullmatch(r"/static/viewer/filter_spec\.js\?v=[0-9a-f]{12}", config["filterSpec"])

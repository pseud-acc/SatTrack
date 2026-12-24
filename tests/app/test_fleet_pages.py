"""The Fleets section (D-120): /fleets, /fleets/<slug> and /fleets/<slug>.csv, written by the server.

Expected figures come from plain Python over the sample's own files (objects, history_yearly), never from
app/core/fleet_pages.py: which fleets exist (a constellation or system with a working payload today), each page's
headline count (history_yearly's latest payload_working where the fleet has history: the owner's "GCAT's count
everywhere", 23 Dec 2026; else the tracker's working payloads), the change since the year before, the CSV rows, the
league table, the credits, 404s, caching (one render per page, a 304 for a page the browser has), the sitemap, the
shared page shell (D-062's Shell, moved to app/core/page_shell.py) and escaping of hostile names.
"""
import gzip
import html
import json
import re
from collections import defaultdict

import pytest

from _support import APP_DATA_DIR
from test_satellite_page import CREDITS, SITE, Page


def read(name):
    return json.loads(gzip.decompress((APP_DATA_DIR / name).read_bytes()))


def slug_of(name):
    return "-".join(re.findall(r"[a-z0-9]+", name.lower()))


@pytest.fixture(scope="module")
def expected():
    """{slug: {...}} worked out here from the sample: membership, tracker counts, and history_yearly's series."""
    objects = read("objects.json.gz")["records"]
    history = read("history_yearly.json.gz")
    members = defaultdict(list)
    for r in objects:
        if r["object_type"] != "PAYLOAD":
            continue
        if r["satellite_constellation_name"]:
            members[("constellation", r["satellite_constellation_name"])].append(r)
        for s in r["satellite_system_names"] or []:
            members[("system", s)].append(r)
    cells = defaultdict(dict)
    for h in history["records"]:
        cells[(h["measure"], h["breakdown"], h["group_name"], h["object_kind"])][h["year"]] = h["object_count"]
    last = max(h["year"] for h in history["records"])
    out = {}
    for (kind, name), rows in members.items():
        working = sum(r["operational_status"] == "Active" for r in rows)
        if not working:
            continue
        b = "constellation" if kind == "constellation" else "satellite_system"
        w = cells.get(("in_orbit_end_of_year", b, name, "payload_working"), {})
        i = cells.get(("in_orbit_end_of_year", b, name, "payload_inactive"), {})
        add = cells.get(("entered_orbit", b, name, "payload"), {})
        down = cells.get(("came_down", b, name, "payload"), {})
        years = sorted({y for d in (w, i, add, down) for y, v in d.items() if v})
        hist = bool(years)
        out[slug_of(name)] = {
            "name": name, "kind": kind, "history": hist,
            "working": w.get(last, 0) if hist else working,
            "inactive": i.get(last, 0) if hist else len(rows) - working,
            "change": (w.get(last, 0) - w.get(last - 1, 0)) if hist else None,
            "rows": [(y, w.get(y, 0), i.get(y, 0), add.get(y, 0), down.get(y, 0)) for y in range(years[0], last + 1)] if hist else [],
        }
    assert any(e["history"] for e in out.values()) and any(not e["history"] for e in out.values())
    return out


_PAGES = {}


def page(client, path):
    if path not in _PAGES:
        response = client.get(path)
        assert response.status_code == 200, path
        _PAGES[path] = (response, Page(response.get_data(as_text=True)))
    return _PAGES[path]


# ---- the pages ---------------------------------------------------------------------------------------------------------

def test_every_fleet_has_a_page_with_its_headline_count(client, expected):
    for slug, e in expected.items():
        response, p = page(client, f"/fleets/{slug}")
        assert response.mimetype == "text/html"
        assert p.h1 == e["name"]
        assert p.canonical == f"{SITE}/fleets/{slug}"
        assert p.by_id["fleet-working"] == f"{e['working']:,}", slug
        finding = p.by_id["fleet-finding"]
        assert f"{e['working']:,} working satellites" in finding
        if e["history"]:
            assert "by GCAT's catalogue" in finding and "GCAT's catalogue" in p.by_id["page-fleet"]
            change = p.by_id.get("fleet-change")
            if e["change"] > 0:
                assert change.startswith(f"+{e['change']:,} since the end of")
            elif e["change"] < 0:
                assert change.startswith(f"−{-e['change']:,} since the end of")
            else:
                assert change.startswith("no change since the end of")
        else:
            assert "with public orbits" in finding and "does not cover it yet" in finding
            assert "fleet-change" not in p.by_id
        if e["inactive"]:
            assert p.by_id["fleet-inactive"].startswith(f"{e['inactive']:,} more in orbit no longer work")


def test_each_page_has_its_tabs_and_panes_and_no_dead_control(client, expected):
    for slug, e in expected.items():
        _, p = page(client, f"/fleets/{slug}")
        tabs = [a for a in p.links if a.get("role") == "tab"]
        keys = ["now", "over", "data"] if e["history"] else ["now", "data"]
        assert [a["id"] for a in tabs] == [f"tab-fleet-{k}" for k in keys], slug
        for a in tabs:   # each tab is a link to its own pane, so it works without the script
            assert a["href"] == "#" + a["aria-controls"] and a["aria-controls"] in p.by_id
        assert ("fleet-chart" in p.by_id) == e["history"] and ("fleet-csv" in p.by_id) == e["history"]
        # buttons that need the script are hidden until it loads (static/pages/fleets.js shows them)
        for b in p.buttons:
            assert b["id"] == "navbar-toggler" or "hidden" in b, (slug, b)
        globe = next(a for a in p.links if a.get("id") == "fleet-open-globe")
        field = "constellation" if e["kind"] == "constellation" else "system"
        assert globe["href"].startswith(f"/sat_visualisation?{field}=")


def test_the_chart_series_and_the_csv_are_the_history_rows(client, expected):
    for slug, e in expected.items():
        if not e["history"]:
            assert client.get(f"/fleets/{slug}.csv").status_code == 404
            continue
        response, p = page(client, f"/fleets/{slug}")
        text = response.get_data(as_text=True)
        series = json.loads(html.unescape(re.search(r'data-series="([^"]+)"', text).group(1)))
        assert list(zip(series["years"], series["w"], series["i"], series["add"], series["down"])) == e["rows"]
        csv = client.get(f"/fleets/{slug}.csv")
        assert csv.status_code == 200 and csv.mimetype == "text/csv"
        assert csv.headers["Content-Disposition"] == f'attachment; filename="sattrack-{slug}-yearly.csv"'
        lines = csv.get_data(as_text=True).splitlines()
        comments = [ln for ln in lines if ln.startswith("#")]
        assert any("GCAT (J. McDowell, planet4589.org), CC BY 4.0" in ln for ln in comments)
        rows = [ln for ln in lines if not ln.startswith("#")]
        assert rows[0] == "year,working_end_of_year,not_working_end_of_year,entered_orbit,came_down"
        assert [tuple(int(v) for v in r.split(",")) for r in rows[1:]] == e["rows"]


def test_every_page_carries_the_credits_and_a_citation(client, expected):
    for slug, e in expected.items():
        _, p = page(client, f"/fleets/{slug}")
        sources = p.by_id["fleet-sources"]
        for credit in CREDITS:
            assert credit in sources, (slug, credit)
        cite = p.by_id["fleet-citation"]
        assert cite.startswith(f'SatTrack, "{e["name"]}"') and cite.endswith(f"{SITE}/fleets/{slug}")
        assert "GCAT (J. McDowell, planet4589.org), CC BY 4.0" in cite and "USSPACECOM via Space-Track.org" in cite


def test_the_index_lists_every_fleet_with_its_count(client, expected):
    response, p = page(client, "/fleets")
    assert p.h1 == "Fleets" and p.canonical == f"{SITE}/fleets"
    links = {a["href"]: a for a in p.links}
    for slug, e in expected.items():
        assert f"/fleets/{slug}" in links, slug
    text = response.get_data(as_text=True)
    for kind in ("constellation", "system"):
        table = re.search(rf'<table class="fl-table fl-league" id="fleet-table-{kind}">(.*?)</table>', text, re.S).group(1)
        rows = re.findall(r'<tr data-name="([^"]*)" data-working="(\d+)"', table)
        want = sorted(((e["name"].lower(), e["working"]) for e in expected.values() if e["kind"] == kind),
                      key=lambda r: (-r[1], r[0]))
        assert [(html.unescape(nm), int(w)) for nm, w in rows] == want, kind
    # operators: history_yearly's operator groups, by the operator at launch, said so
    ops = {h["group_name"] for h in read("history_yearly.json.gz")["records"] if h["breakdown"] == "operator_group"}
    table = re.search(r'id="fleet-table-operator">(.*?)</table>', text, re.S).group(1)
    shown = {html.unescape(nm) for nm in re.findall(r'<tr data-name="([^"]*)"', table)}
    assert shown and shown <= {o.lower() for o in ops}
    for name in ops:   # every operator row opens its page (owner, 23 Dec 2026)
        if name.lower() in shown:
            assert f"/fleets/operator/{slug_of(name)}" in links, name
    assert "operator at launch" in p.visible
    for credit in CREDITS:
        assert credit in p.by_id["fleet-sources"]


def test_the_index_tabs_are_links_to_their_panes(client):
    _, p = page(client, "/fleets")
    tabs = [a for a in p.links if a.get("role") == "tab"]
    assert [a["id"] for a in tabs] == ["tab-fleet-constellations", "tab-fleet-systems", "tab-fleet-operators"]
    assert all(a["href"] == "#" + a["aria-controls"] and a["aria-controls"] in p.by_id for a in tabs)


# ---- what is not a page, caching, the sitemap ------------------------------------------------------------------------

@pytest.mark.parametrize("path", ["/fleets/nope", "/fleets/Starlink", "/fleets/starlink/", "/fleets/star_link",
                                  "/fleets/<script>alert(1)</script>", "/fleets/starlink/extra", "/fleets/nope.csv",
                                  "/fleets/..%2Fetc", "/fleets/-starlink"])
def test_anything_else_under_fleets_is_a_404(client, path):
    response = client.get(path)
    assert response.status_code == 404, path
    text = response.get_data(as_text=True)
    p = Page(text)
    assert p.meta["robots"] == "noindex" and p.canonical is None
    assert "<script>alert" not in text
    assert p.h1 == "No fleet at this address"
    assert [a["href"] for a in p.links if a.get("id") == "fleet-open-index"] == ["/fleets"]


def test_fleets_with_and_without_a_slash_is_the_index(client):
    assert client.get("/fleets").data == client.get("/fleets/").data


def test_pages_are_rendered_once_and_a_known_page_is_not_sent_again(client, app_module, expected):
    from app.core.state import get_app_data
    store = get_app_data()["data"]["fleet_pages"]
    slug = next(iter(expected))
    first = client.get(f"/fleets/{slug}")
    assert first.headers["Cache-Control"] == "no-cache" and first.headers["ETag"]
    kept = store._pages[slug]
    assert client.get(f"/fleets/{slug}").data == first.data and store._pages[slug] is kept   # served from the cache
    again = client.get(f"/fleets/{slug}", headers={"If-None-Match": first.headers["ETag"]})
    assert again.status_code == 304 and again.data == b""
    assert client.get(f"/fleets/{slug}", headers={"If-None-Match": '"other"'}).status_code == 200


def test_the_sitemap_lists_the_fleets_section(client, expected):
    locs = re.findall(r"<loc>([^<]+)</loc>", client.get("/sitemap.xml").get_data(as_text=True))
    assert f"{SITE}/fleets" in locs
    for slug in expected:
        assert locs.count(f"{SITE}/fleets/{slug}") == 1
    for slug in operators_expected():
        assert locs.count(f"{SITE}/fleets/operator/{slug}") == 1


def test_the_page_shell_is_shared_and_names_the_fleets_section(client, expected):
    """D-062's Shell moved to app/core/page_shell.py (D-120): both kinds of page have the same head and bar; each
    loads its own script; the bar links to /fleets and marks it on the Fleets pages."""
    slug = next(iter(expected))
    response, p = page(client, f"/fleets/{slug}")
    assert [s.get("src", "inline").split("?")[0] for s in p.scripts][-1] == "/static/pages/fleets.js"
    sat = client.get("/satellite/" + str(read("objects.json.gz")["records"][0]["satcat_id"]))
    sp = Page(sat.get_data(as_text=True))
    assert [s.get("src", "inline").split("?")[0] for s in sp.scripts][-1] == "/static/pages/satellite.js"
    assert p.sheets == sp.sheets
    assert any(s.split("?")[0].endswith("/08_fleets.css") for s in p.sheets)
    assert 'id="nav-fleets"' in response.get_data(as_text=True)
    fleets_toggle = re.search(r'id="nav-fleets"><details class="st-srv-dd"><summary class="([^"]+)"', response.get_data(as_text=True))
    assert fleets_toggle and "active" in fleets_toggle.group(1).split()   # the Fleets section marked, as Dash marks its own
    assert 'aria-current' not in sat.get_data(as_text=True)
    assert client.get("/static/pages/fleets.js").status_code == 200


def test_the_fleets_menu_links_to_the_section(client):
    text = client.get("/sat_visualisation").get_data(as_text=True)
    layout = json.loads(client.get("/_dash-layout").data)
    found = []

    def walk(node):
        if isinstance(node, dict):
            props = node.get("props") or {}
            if props.get("id") == "nav-fleets-all":
                found.append(props)
            for v in props.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(layout)
    assert text and found and found[0]["href"] == "/fleets" and found[0].get("external_link") is True


# ---- the store's rules, on small made-up data (independent of the sample) ------------------------------------------------

def made_up(records, history_rows, year=2026):
    from app.core.fleet_pages import FleetStore
    from app.core import explore_over_time
    doc = {"dataset": "history_yearly", "generated_at": f"{year}-12-23T15:00:00", "attribution": [], "records": history_rows}
    return FleetStore(records, explore_over_time.index(doc), None, f"{year}-12-23T15:00:00", f"{year}-12-23 15:00")


def payload(sid, status="Active", constellation=None, systems=(), **more):
    return {"satcat_id": sid, "object_type": "PAYLOAD", "operational_status": status,
            "satellite_constellation_name": constellation, "satellite_system_names": list(systems),
            "primary_satellite_system_name": systems[0] if systems else None, "mean_motion": 15.0,
            "orbit_class": "LEO", "operator_group_name": "Op A", "owner_country": "United States",
            "mission_category_labels": ["Communications"], "launch_year": 2020, **more}


def h(measure, breakdown, group, kind, year, count):
    return {"measure": measure, "breakdown": breakdown, "group_name": group, "object_kind": kind, "year": year,
            "object_count": count}


def test_slugs_are_letters_and_digits_joined_by_hyphens():
    from app.core.fleet_pages import slugify
    assert slugify("Search & Rescue (SARSAT)") == "search-rescue-sarsat"
    assert slugify("Tracking and Data Relay Satellite System (TDRSS)") == "tracking-and-data-relay-satellite-system-tdrss"
    assert slugify("Sentinel-1") == "sentinel-1" and slugify("Iridium NEXT") == "iridium-next"
    assert slugify("Hulianwang Digui") == "hulianwang-digui" and slugify("!!!") == "fleet"


def test_altitude_from_mean_motion():
    from app.core.fleet_pages import altitude_km
    assert round(altitude_km(15.5)) == 417          # Kepler's third law: a = (mu / n^2)^(1/3), less the equator radius
    assert round(altitude_km(1.0027)) == 35787      # geostationary
    assert altitude_km(None) is None and altitude_km(0) is None


def test_the_headline_follows_the_count_rule():
    records = [payload(1, constellation="Alpha"), payload(2, constellation="Alpha"), payload(3, "Inactive", constellation="Alpha"),
               payload(4, systems=("Beta",)), payload(5, "Inactive", systems=("Beta",)),
               payload(6, "Inactive", constellation="Gone")]   # no working satellite: no page
    rows = [h("in_orbit_end_of_year", "constellation", "Alpha", "payload_working", 2025, 5),
            h("in_orbit_end_of_year", "constellation", "Alpha", "payload_working", 2026, 9),
            h("in_orbit_end_of_year", "constellation", "Alpha", "payload_inactive", 2026, 4),
            h("entered_orbit", "constellation", "Alpha", "payload", 2025, 5),
            h("entered_orbit", "constellation", "Alpha", "payload", 2026, 4),
            h("in_orbit_end_of_year", "all", "all", "payload_working", 2026, 100)]
    store = made_up(records, rows)
    assert [f.slug for f in store.fleets] == ["alpha", "beta"]
    alpha, beta = store.get("alpha"), store.get("beta")
    assert (alpha.working, alpha.inactive, alpha.change, alpha.working_now) == (9, 4, 4, 2)   # GCAT's, not the tracker's
    assert alpha.years == [2025, 2026] and alpha.series["w"] == [5, 9] and alpha.series["add"] == [5, 4]
    assert (beta.has_history, beta.working, beta.inactive, beta.change) == (False, 1, 1, None)   # the tracker's
    assert store.total_working == 100 and store.paths() == ["/fleets", "/fleets/alpha", "/fleets/beta"]
    assert store.get("gone") is None


def test_a_slug_clash_is_settled_by_kind():
    store = made_up([payload(1, constellation="Same Name"), payload(2, systems=("Same name",))], [])
    assert sorted(f.slug for f in store.fleets) == ["same-name", "same-name-system"]


def test_without_history_every_page_is_now_only(app_module):
    from app.core.fleet_pages import FleetStore, Shell, fleet_response
    store = FleetStore([payload(1, constellation="Alpha")], None)
    assert store.get("alpha").has_history is False and store.operators == []
    with app_module.server.test_request_context("/fleets/alpha"):
        text = fleet_response(store, Shell(app_module.app, script="fleets.js"), "alpha").get_data(as_text=True)
    assert "tab-fleet-over" not in text and "with public orbits" in text


HOSTILE = '<script>alert("x")</script><img src=x onerror=alert(1)>\' & "'


def test_names_from_the_data_are_escaped(app_module):
    from app.core.fleet_pages import Shell, fleet_response
    rec = payload(1, constellation=HOSTILE, operator_group_name=HOSTILE, owner_country=HOSTILE,
                  mission_category_labels=[HOSTILE], orbit_class=HOSTILE)
    rows = [h("in_orbit_end_of_year", "constellation", HOSTILE, "payload_working", 2026, 3),
            h("in_orbit_end_of_year", "operator_group", HOSTILE, "payload_working", 2026, 3)]
    store = made_up([rec], rows)
    slug = store.fleets[0].slug
    shell = Shell(app_module.app, script="fleets.js")
    with app_module.server.test_request_context(f"/fleets/{slug}"):
        texts = [fleet_response(store, shell, slug).get_data(as_text=True), fleet_response(store, shell, "").get_data(as_text=True)]
    for text in texts:
        assert "<script>alert" not in text and "<img" not in text and "onerror=alert(1)>" not in text
    p = Page(texts[0])
    assert p.h1 == HOSTILE and p.title.startswith(HOSTILE)
    assert {b["id"] for b in p.buttons} == {"navbar-toggler", "fleet-cite-working", "fleet-copy-cite", "fleet-copy-link",
                                            "fleet-what-src-info"}


# ---- operators (owner, 23 Dec 2026: rows that open a page with Now and Over time, by the operator at launch) -------------

def operators_expected():
    """{slug: (name, rows)} for each operator group history_yearly breaks down, worked out here."""
    history = read("history_yearly.json.gz")
    cells = defaultdict(dict)
    for h in history["records"]:
        if h["breakdown"] == "operator_group":
            cells[(h["measure"], h["group_name"], h["object_kind"])][h["year"]] = h["object_count"]
    last = max(h["year"] for h in history["records"])
    out = {}
    for name in {g for (_, g, _) in cells}:
        w = cells.get(("in_orbit_end_of_year", name, "payload_working"), {})
        i = cells.get(("in_orbit_end_of_year", name, "payload_inactive"), {})
        add = cells.get(("entered_orbit", name, "payload"), {})
        down = cells.get(("came_down", name, "payload"), {})
        years = sorted({y for d in (w, i, add, down) for y, v in d.items() if v})
        if not years or not (w.get(last, 0) + i.get(last, 0)):
            continue
        out[slug_of(name)] = (name, [(y, w.get(y, 0), i.get(y, 0), add.get(y, 0), down.get(y, 0)) for y in range(years[0], last + 1)])
    assert out
    return out


def test_every_operator_has_a_page_by_the_operator_at_launch(client):
    for slug, (name, rows) in operators_expected().items():
        response, p = page(client, f"/fleets/operator/{slug}")
        assert p.h1 == name and p.canonical == f"{SITE}/fleets/operator/{slug}"
        assert p.by_id["fleet-working"] == f"{rows[-1][1]:,}"
        assert "counted by the operator at launch" in p.by_id["fleet-finding"]
        assert p.by_id["fleet-operator-note"].startswith("Counted by the operator at launch")
        assert "fleet-open-globe" not in p.by_id   # the tracker has no operator filter: no button that cannot work
        tabs = [a["id"] for a in p.links if a.get("role") == "tab"]
        assert tabs == ["tab-fleet-now", "tab-fleet-over", "tab-fleet-data"]
        assert "by operator at launch" in p.by_id["fleet-citation"]
        csv = client.get(f"/fleets/operator/{slug}.csv")
        assert csv.headers["Content-Disposition"] == f'attachment; filename="sattrack-operator-{slug}-yearly.csv"'
        body = [ln for ln in csv.get_data(as_text=True).splitlines() if not ln.startswith("#")]
        assert [tuple(int(v) for v in r.split(",")) for r in body[1:]] == rows
        for a in p.links:   # its fleets link to their pages, which exist
            if (a.get("id") or "").startswith("fleet-op-fleet-"):
                assert client.get(a["href"]).status_code == 200, a["href"]


# ---- what the words mean ----------------------------------------------------------------------------------------------

def test_the_words_are_defined_with_their_sources(client, expected):
    from app.core.fleet_pages import DEFINITIONS
    _, p = page(client, "/fleets")
    for kind in ("constellation", "system", "operator"):
        text = p.by_id[f"fleet-what-{kind}"]
        assert DEFINITIONS[kind]["source"] in text
        assert 20 <= len(DEFINITIONS[kind]["text"].split()) <= 40   # the owner's style: about 30 words
        link = next(a for a in p.links if a.get("id") == f"fleet-what-{kind}-src")
        assert link["href"] == DEFINITIONS[kind]["url"] and link["href"].startswith("https://")
    for slug, e in list(expected.items())[:3]:
        _, fp = page(client, f"/fleets/{slug}")
        assert fp.by_id["fleet-what"].startswith({"constellation": "Constellation:", "system": "Satellite system:"}[e["kind"]])


# ---- the Fleets menu opens the pages ------------------------------------------------------------------------------------

def test_the_fleets_menu_entries_open_their_pages(client):
    from app.core.state import get_app_data
    groups = get_app_data()["data"]["fleets"]
    entries = [f for g in groups for f in g["fleets"]]
    assert entries
    for f in entries:
        assert re.fullmatch(r"/fleets/[a-z0-9]+(-[a-z0-9]+)*", f["href"]), f
        response, p = page(client, f["href"])
        assert p.h1 == f["name"]
        globe = next(a for a in p.links if a.get("id") == "fleet-open-globe")
        assert globe["href"] == f["globe"]   # "See these on the globe" at the top of the page


# ---- renamed fleets: the old address redirects (owner, 23 Dec 2026; D-120 decision 11, as built) ------------------------
# The fleet_names dataset (every name each fleet has had, by its publisher's code) drives the redirects. Expected
# addresses are written out by hand.

def fleet_name(kind, code, name, current, last="2026-12-24T07:00:00", first="2026-12-24T01:00:00"):
    return {"fleet_group_kind": kind, "fleet_group_code": code, "fleet_group_name": name,
            "current_fleet_group_name": current, "flag_current_name": int(name == current),
            "first_seen_at": first, "last_seen_at": last}


def renamed_store(names, extra_records=(), extra_rows=()):
    """Nova Net (constellation, with history), Other (constellation), Orbiter (system, no history) and the operator
    New Op (with history), plus whatever a test adds; the fleet_names records given."""
    from app.core import explore_over_time
    from app.core.fleet_pages import FleetStore
    records = [payload(1, constellation="Nova Net", operator_group_name="New Op"), payload(2, constellation="Other"),
               payload(3, systems=("Orbiter",)), *extra_records]
    rows = [h("in_orbit_end_of_year", "constellation", "Nova Net", "payload_working", 2026, 1),
            h("in_orbit_end_of_year", "operator_group", "New Op", "payload_working", 2026, 1), *extra_rows]
    doc = {"dataset": "history_yearly", "generated_at": "2026-12-23T15:00:00", "attribution": [], "records": rows}
    return FleetStore(records, explore_over_time.index(doc), None, fleet_names=names)


NAMES = [
    fleet_name("constellation", "celestrak:nova", "NovaNet Phase 1", "Nova Net"),   # renamed once
    fleet_name("constellation", "celestrak:nova", "Nova Net", "Nova Net"),
    fleet_name("constellation", "celestrak:other", "Other", "Other"),
    fleet_name("system", "celestrak:orb", "Orbiter Ops", "Orbiter"),                # no history: no CSV
    fleet_name("system", "celestrak:orb", "Orbiter", "Orbiter"),
    fleet_name("operator", "gcat:NEWOP", "Old Op", "New Op"),                       # GCAT named a new phase
    fleet_name("operator", "gcat:NEWOP", "New Op", "New Op"),
]


def responses(app_module, store, *slugs):
    from app.core.fleet_pages import Shell, fleet_response
    shell = Shell(app_module.app, script="fleets.js")
    with app_module.server.test_request_context("/fleets"):
        return [fleet_response(store, shell, s) for s in slugs]


def test_a_former_name_redirects_to_the_current_page_and_unknown_slugs_are_404(app_module):
    store = renamed_store(NAMES)
    assert {k: f.slug for k, f in store.aliases.items()} == {
        "novanet-phase-1": "nova-net", "orbiter-ops": "orbiter", "operator/old-op": "operator/new-op"}
    page_, csv, sys_, sys_csv, op, op_csv, live, gone, gone_op = responses(
        app_module, store, "novanet-phase-1", "novanet-phase-1.csv", "orbiter-ops", "orbiter-ops.csv",
        "operator/old-op", "operator/old-op.csv", "other", "never-was", "operator/never-was")
    assert page_.status_code == 301 and page_.headers["Location"].endswith("/fleets/nova-net")
    assert csv.status_code == 301 and csv.headers["Location"].endswith("/fleets/nova-net.csv")
    assert sys_.status_code == 301 and sys_.headers["Location"].endswith("/fleets/orbiter")
    assert sys_csv.status_code == 404   # the current page has no CSV either: never a redirect to a 404
    assert op.status_code == 301 and op.headers["Location"].endswith("/fleets/operator/new-op")
    assert op_csv.status_code == 301 and op_csv.headers["Location"].endswith("/fleets/operator/new-op.csv")
    assert live.status_code == 200 and gone.status_code == 404 and gone_op.status_code == 404


def test_a_reused_name_belongs_to_the_fleet_that_has_it_now(app_module):
    """Collision: Other's group was once called Nova Net, a name another group carries today. The current holder wins:
    /fleets/nova-net stays Nova Net's page and is never redirected to Other."""
    names = [*NAMES, fleet_name("constellation", "celestrak:other", "Nova Net", "Other", last="2026-12-20T01:00:00")]
    store = renamed_store(names)
    assert "nova-net" not in store.aliases
    (live,) = responses(app_module, store, "nova-net")
    assert live.status_code == 200 and "Nova Net" in live.get_data(as_text=True)


def test_an_old_slug_two_fleets_once_had_goes_to_the_most_recent_holder():
    names = [*NAMES,
             fleet_name("constellation", "celestrak:nova", "Shared", "Nova Net", last="2026-12-01T01:00:00"),
             fleet_name("constellation", "celestrak:other", "Shared", "Other", last="2026-12-10T01:00:00")]
    assert renamed_store(names).aliases["shared"].slug == "other"
    tied = [*NAMES,
            fleet_name("constellation", "celestrak:other", "Shared", "Other", last="2026-12-10T01:00:00"),
            fleet_name("constellation", "celestrak:nova", "Shared", "Nova Net", last="2026-12-10T01:00:00")]
    assert renamed_store(tied).aliases["shared"].slug == "nova-net"   # a tie: the smaller code (deterministic)


def test_redirects_are_one_hop_never_to_themselves_and_never_from_a_live_page():
    names = [*NAMES,
             fleet_name("constellation", "celestrak:nova", "NOVA NET", "Nova Net"),        # same slug as the current
             fleet_name("constellation", "celestrak:gone", "Gone Net", None),              # latest run did not see it
             fleet_name("constellation", "celestrak:quiet", "Quiet Old", "Quiet")]         # no live page (no work)
    store = renamed_store(names, extra_records=[payload(9, status="Inactive", constellation="Quiet")])
    live = {f.slug for f in store.fleets + store.operators}
    assert set(store.aliases) == {"novanet-phase-1", "orbiter-ops", "operator/old-op"}
    assert not set(store.aliases) & live                                  # a live page is never redirected
    assert all(f.slug in live for f in store.aliases.values())            # every target is a live page: one hop


def test_no_fleet_names_or_a_broken_dataset_means_no_redirects(app_module):
    import gzip as gz
    from app.core import fleet_redirects
    assert renamed_store(None).aliases == {}
    body = {"dataset": "fleet_names", "schema": 1, "count": 2, "records": NAMES[:1]}   # count does not match
    assert fleet_redirects.load({"gzip": {"body": gz.compress(json.dumps(body).encode())}}) is None
    good = {**body, "count": 1}
    assert fleet_redirects.load({"gzip": {"body": gz.compress(json.dumps(good).encode())}}) == NAMES[:1]
    assert fleet_redirects.load({"gzip": {"body": gz.compress(json.dumps({**good, "schema": 2}).encode())}}) is None
    assert fleet_redirects.load(None) is None


def test_the_redirect_over_http(client, monkeypatch):
    """The live route: the app's own store with a fleet_names dataset whose GPS once had another title."""
    import gzip as gz
    from app.core import fleet_pages, state
    data = state.get_app_data()["data"]
    current = data["fleet_pages"]
    gps = next(f for f in current.fleets if f.kind == "system" and f.name == "GPS")
    names = [fleet_name("system", "celestrak:gps-ops", "NAVSTAR GPS", "GPS"),
             fleet_name("system", "celestrak:gps-ops", "GPS", "GPS")]
    doc = {"dataset": "fleet_names", "schema": 1, "count": 2, "records": names}
    objects = read("objects.json.gz")
    store = fleet_pages.build_store(objects["records"], read("history_yearly.json.gz"), None,
                                    objects.get("generated_at"), None,
                                    fleet_names_dataset={"gzip": {"body": gz.compress(json.dumps(doc).encode())}})
    monkeypatch.setitem(data, "fleet_pages", store)
    old = client.get("/fleets/navstar-gps")
    assert old.status_code == 301 and old.headers["Location"].endswith(f"/fleets/{gps.slug}")
    assert client.get(old.headers["Location"]).status_code == 200
    assert client.get("/fleets/navstar-gps-2").status_code == 404


# ---- the top bar is the Dash bar's twin (owner, 23 Dec 2026: "drop down no longer visible at top") ------------------------

def dash_bar(client):
    """(id, label or title, href) in order for everything with a nav-* id inside the Dash bar's collapse."""
    layout = json.loads(client.get("/_dash-layout").data)
    out = []

    def text(node):
        if isinstance(node, str):
            return node
        if isinstance(node, list):
            return "".join(text(x) for x in node)
        if isinstance(node, dict):
            return text((node.get("props") or {}).get("children"))
        return ""

    def walk(node, inside):
        if isinstance(node, list):
            for x in node:
                walk(x, inside)
            return
        if not isinstance(node, dict):
            return
        props = node.get("props") or {}
        ident = props.get("id")
        if ident == "navbar-collapse":
            inside = True
        if inside and isinstance(ident, str) and ident.startswith("nav-"):
            label = props.get("label") or text(props.get("children"))
            out.append((ident, " ".join(label.split()) if node.get("type") != "Details" else "", props.get("href")))
        for v in props.values():
            walk(v, inside)
    walk(layout, False)
    return out


def server_bar(text):
    from html.parser import HTMLParser

    class Bar(HTMLParser):
        """In order: each element with a nav-* id; a link's label is its text, a menu's its <summary>'s."""
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.out, self.inside, self.capture, self.menu = [], False, None, None

        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            if a.get("id") == "navbar-collapse":
                self.inside = True
            if not self.inside:
                return
            if (a.get("id") or "").startswith("nav-"):
                self.out.append([a["id"], "", a.get("href")])
                if tag == "a":
                    self.capture = len(self.out) - 1
                elif tag == "div":
                    self.menu = len(self.out) - 1
            elif tag == "summary" and self.menu is not None:
                self.capture, self.menu = self.menu, None

        def handle_endtag(self, tag):
            if tag in ("a", "summary"):
                self.capture = None

        def handle_data(self, data):
            if self.capture is not None:
                self.out[self.capture][1] += data
    b = Bar()
    b.feed(text[:text.index("</nav>")])
    return [(i, " ".join(label.split()), href) for i, label, href in b.out if i != "nav-freshness"]   # after the menus


def test_the_server_bar_is_the_dash_bars_twin(client, expected):
    """Same sections, labels, order, menu entries, ids and addresses as the Dash bar, on both kinds of server page;
    the search box and "Data updated" too."""
    want = dash_bar(client)
    assert [w[0] for w in want][:3] == ["nav-viz", "nav-fleets", "nav-fleet-group-0"]
    sid = read("objects.json.gz")["records"][0]["satcat_id"]
    for path in ("/fleets", f"/fleets/{next(iter(expected))}", f"/satellite/{sid}"):
        text = client.get(path).get_data(as_text=True)
        assert server_bar(text) == want, path
        assert 'id="top-search"' in text and 'id="nav-freshness"' in text and 'id="navbar-toggler"' in text


def test_no_page_or_record_of_the_section_cites_wikipedia(client):
    """Owner, 23 Dec 2026: "Only verified space sources - never wikipedia". No Fleets page or CSV names it at all; the
    section's decision record (when this checkout has it) may state the rule but never links to it."""
    import re
    from pathlib import Path
    from app.core.fleet_pages import DEFINITIONS
    from app.core.state import get_app_data
    store = get_app_data()["data"]["fleet_pages"]
    texts = [client.get(path).get_data(as_text=True) for path in store.paths()]
    texts += [client.get(f"/fleets/{f.slug}.csv").get_data(as_text=True) for f in store.fleets + store.operators if f.has_history]
    for text in texts:
        assert "wikipedia" not in text.lower()
    for record in (Path(__file__).resolve().parents[2] / "docs" / "decisions").glob("D-120-*.md"):
        assert not re.search(r"https?://[^\s)\]>\"']*wikipedia\.org", record.read_text(encoding="utf-8"), re.I)
    hosts = {d["url"].split("/")[2] for d in DEFINITIONS.values()}
    assert hosts == {"celestrak.org", "www.euspa.europa.eu", "planet4589.org"}

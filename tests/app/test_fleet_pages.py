"""The Fleets section (D-120): /fleets, /fleets/<slug> and /fleets/<slug>.csv, written by the server.

Expected figures come from plain Python over the sample's own files (objects, fleet_yearly), never from
app/core/fleet_pages.py: which fleets exist (a constellation or system with a working payload today), each page's
headline count (fleet_yearly's latest working_end_of_year where the fleet has history: the owner's "GCAT's count
everywhere", 23 Dec 2026; else the tracker's working payloads), every operator by today's operator (D-120 as built,
current operator) with the count by operator at launch beside it, the change since the year before, the CSV rows, the
league table, the credits, 404s, caching (one render per page, a 304 for a page the browser has), the sitemap, the
shared page shell (D-062's Shell, moved to app/core/page_shell.py) and escaping of hostile names.
"""
import functools
import gzip
import html
import json
import re
from collections import defaultdict
from datetime import date, timedelta

from urllib.parse import quote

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
    yearly = read("fleet_yearly.json.gz")["records"]
    members = defaultdict(list)
    for r in objects:
        if r["object_type"] != "PAYLOAD":
            continue
        if r["satellite_constellation_name"]:
            members[("constellation", r["satellite_constellation_name"])].append(r)
        for s in r["satellite_system_names"] or []:
            members[("system", s)].append(r)
    cells = defaultdict(dict)
    for y in yearly:
        cells[(y["fleet_kind"], y["fleet_name"])][y["year"]] = y
    last = max(y["year"] for y in yearly)
    out = {}
    for (kind, name), rows in members.items():
        working = sum(r["operational_status"] == "Active" for r in rows)
        if not working:
            continue
        got = cells.get(("constellation" if kind == "constellation" else "satellite_system", name), {})
        w = {y: r["working_end_of_year"] for y, r in got.items()}
        i = {y: r["in_orbit_end_of_year"] - r["working_end_of_year"] for y, r in got.items()}
        add = {y: r["entered_orbit"] for y, r in got.items()}
        down = {y: r["came_down"] for y, r in got.items()}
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


def fleet_daily():
    """{(fleet_kind, fleet_name): its fleet_daily records}, from the sample's file."""
    if not _DAILY:
        for r in read("fleet_daily.json.gz")["records"]:
            _DAILY.setdefault((r["fleet_kind"], r["fleet_name"]), []).append(r)
    return _DAILY


_DAILY = {}


def check_daily(text, records):
    """The page's chart holds exactly the dataset's records: each day, in orbit split into working and not."""
    series = json.loads(html.unescape(re.search(r'data-daily="([^"]+)"', text).group(1)))
    day = [(date(1970, 1, 1) + timedelta(days=d)).isoformat() for d in series["days"]]
    assert list(zip(day, series["w"], series["i"], series["launched"], series["down"])) == [
        (r["date"], r["working"], r["in_orbit"] - r["working"], r["launched_total"], r["came_down_total"]) for r in records]
    assert series["to"] >= series["days"][-1]


def table_rows(text):
    """The year-end table's figures, oldest first."""
    table = re.search(r'id="fleet-yearly">(.*?)</table>', text, re.S).group(1)
    return [tuple([int(re.match(r"<tr><td>(\d{4})", r).group(1))] + [int(v.replace(",", "")) for v in re.findall(r"<td class=fl-n>([\d,]+)</td>", r)])
            for r in re.findall(r"<tr><td>\d{4}.*?</tr>", table)][::-1]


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
        response, p = page(client, f"/fleets/{slug}")
        tabs = [a for a in p.links if a.get("role") == "tab"]
        keys = ["now", "over", "sats"] if e["history"] else ["now", "sats"]   # no Data tab (owner, 24 Dec 2026: A)
        assert [a["id"] for a in tabs] == [f"tab-fleet-{k}" for k in keys], slug
        for a in tabs:   # each tab is a link to its own pane, so it works without the script
            assert a["href"] == "#" + a["aria-controls"] and a["aria-controls"] in p.by_id
        assert ("fleet-chart" in p.by_id) == e["history"] and ("fleet-csv" in p.by_id) == e["history"]
        # the Data tab's content sits by what it describes: the table and the CSV under the chart, the citation under
        # the chart (or under Now with no chart), and one quiet link to the site's Data entry
        assert ("fleet-show-table" in p.by_id) == e["history"] and "pane-fleet-data" not in p.by_id
        assert p.by_id.get("fleet-daily-csv", "Download this chart's data (CSV)") == "Download this chart's data (CSV)"
        assert p.by_id.get("fleet-csv", "Download these yearly figures (CSV)") == "Download these yearly figures (CSV)"
        cite_in = "pane-fleet-over" if e["history"] else "pane-fleet-now"
        panes = dict(re.findall(r'<div class="x-tabpane fl-pane" id="(pane-fleet-\w+)"(.*?)(?=<div class="x-tabpane|<p class="fl-what")',
                                response.get_data(as_text=True), re.S))
        assert [k for k, v in panes.items() if 'id="fleet-cite-line"' in v] == [cite_in], slug
        data = next(a for a in p.links if a.get("id") == "fleet-all-data")
        assert data["href"] == "/sources" and p.by_id["fleet-all-data"] == "All SatTrack data \u203a"
        # buttons that need the script are hidden until it loads (static/pages/fleets.js shows them)
        row = re.search(r'<div [^>]*id="fleet-sats-show"[^>]*>', response.get_data(as_text=True))
        assert row is None or row.group(0).endswith(" hidden>")   # the choice above the list: its whole row is hidden
        for b in p.buttons:   # the top bar's Tools and preview buttons work from the bar's own script (13_topsearch.js)
            if row and b.get("id", "").startswith("fleet-sats-show-"):
                continue
            assert "hidden" in b or b.get("id") in ("nav-tools", "nav-etc") or b.get("id", "").endswith("-more"), (slug, b)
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
        assert table_rows(text) == e["rows"]
        check_daily(text, fleet_daily()[("constellation" if e["kind"] == "constellation" else "satellite_system", e["name"])])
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
    assert "satellites" in p.h1 and p.canonical == f"{SITE}/fleets"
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
    # operators: the 50 with the most working satellites by today's operator, and a link to every operator
    ops = operators_expected()
    table = re.search(r'id="fleet-table-operator">(.*?)</table>', text, re.S).group(1)
    rows = [(html.unescape(nm), int(w)) for nm, w in re.findall(r'<tr data-name="([^"]*)" data-working="(\d+)"', table)]
    want = sorted(((name.lower(), r[-1][1]) for name, r, _ in ops.values()), key=lambda r: (-r[1], r[0]))[:50]
    assert [w for _, w in rows] == [w for _, w in want] and len(rows) == 50
    for slug, (name, _, _) in ops.items():   # every operator row opens its page (owner, 23 Dec 2026)
        if name.lower() in {nm for nm, _ in rows}:
            assert f"/fleets/operator/{slug}" in links, name
    assert links["/fleets/operator"]["id"] == "fleet-all-operators"
    assert p.by_id["fleet-all-operators"] == f"All {len(ops) + len(launch_only_expected()):,} operators"
    assert "Counted by today's operator" in p.visible and "operator at launch" in p.visible
    for credit in CREDITS:
        assert credit in p.by_id["fleet-sources"]


def test_the_index_says_one_company_runs_most_only_while_it_does():
    """The headline is worked out from the data: a company's share in words, or a neutral one when no single company
    has it."""
    from app.core.fleet_entry import Entry
    from app.core.fleet_pages import info
    business = {"ownership_class_labels": ["Business (commercial)"], "constellation": "Alpha", "operator_group_name": "SpaceX"}
    mine, others = [payload(i, **business) for i in range(1, 21)], [payload(i, operator_group_name="Op B") for i in range(21, 31)]
    h1, say = Entry(made_up(mine + others, []), info).top()
    assert h1 == "One company runs two in three working satellites" and "SpaceX’s Alpha has <b>20</b>" in say
    for rows in ([r | {"ownership_class_labels": ["Civil"]} for r in mine], mine[:10] + [r | {"operator_group_name": "Op C"} for r in mine[10:]]):
        assert Entry(made_up(rows + others, []), info).top()[0] == "Who runs the satellites"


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
    kept, renders = store._cache[("page", slug)], store.renders
    assert client.get(f"/fleets/{slug}").data == first.data and store._cache[("page", slug)] is kept   # from the cache
    assert store.renders == renders
    again = client.get(f"/fleets/{slug}", headers={"If-None-Match": first.headers["ETag"]})
    assert again.status_code == 304 and again.data == b""
    assert client.get(f"/fleets/{slug}", headers={"If-None-Match": '"other"'}).status_code == 200


def test_the_sitemap_lists_the_fleets_section(client, expected):
    locs = re.findall(r"<loc>([^<]+)</loc>", client.get("/sitemap.xml").get_data(as_text=True))
    assert f"{SITE}/fleets" in locs
    for slug in expected:
        assert locs.count(f"{SITE}/fleets/{slug}") == 1
    assert locs.count(f"{SITE}/fleets/operator") == 1
    for slug in operators_expected():
        assert locs.count(f"{SITE}/fleets/operator/{slug}") == 1


def test_the_page_shell_is_shared_and_names_the_fleets_section(client, expected):
    """D-062's Shell moved to app/core/page_shell.py (D-120): both kinds of page have the same head and bar; each
    loads its own script; the bar marks In orbit, the label that holds Fleets (D-147), on the Fleets pages."""
    slug = next(iter(expected))
    response, p = page(client, f"/fleets/{slug}")
    assert [s.get("src", "inline").split("?")[0] for s in p.scripts][-1] == "/static/pages/fleets.js"
    sat = client.get("/satellite/" + str(read("objects.json.gz")["records"][0]["satcat_id"]))
    sp = Page(sat.get_data(as_text=True))
    assert [s.get("src", "inline").split("?")[0] for s in sp.scripts][-1] == "/static/pages/satellite.js"
    assert p.sheets == sp.sheets
    assert any(s.split("?")[0].endswith("/08_fleets.css") for s in p.sheets)
    fleets_link = re.search(r'<a href="/in-orbit" class="([^"]+)" id="nav-orbit" aria-current=page>', response.get_data(as_text=True))
    assert fleets_link and "active" in fleets_link.group(1).split()   # the label that holds Fleets marked, as Dash marks its own
    assert 'aria-current' not in sat.get_data(as_text=True)
    assert client.get("/static/pages/fleets.js").status_code == 200


def test_the_bars_fleets_entry_links_to_the_section(client):
    """Fleets is the first entry under In orbit in the Dash bar (D-147): a plain link, so /fleets is a full page load (the server writes it)."""
    layout = json.loads(client.get("/_dash-layout").data)
    found = []

    def walk(node):
        if isinstance(node, dict):
            props = node.get("props") or {}
            if props.get("id") == "nav-orbit-pv-fleets":
                found.append({**props, "type": node.get("type")})
            for v in props.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(layout)
    assert found and found[0]["href"] == "/fleets" and found[0]["type"] == "A"   # html.A, not dcc.Link


def test_the_index_links_what_the_old_fleets_menu_had(client, monkeypatch):
    """D-121: the Fleets menu's All constellations and All satellite systems are on /fleets, and Space stations is a
    card pinned above the fleets, always (owner, 24 Dec 2026: "far too hidden"; the ISS is always up)."""
    from app.core.state import get_app_data
    _, p = page(client, "/fleets")
    hrefs = {a.get("id"): a.get("href") for a in p.links}
    assert hrefs["fleet-more-constellations"] == "/in-orbit/constellations"
    assert hrefs["fleet-more-systems"] == "/in-orbit/systems"
    assert hrefs["fleet-stations"] == "/sat_visualisation?stations=1"
    text = client.get("/fleets").get_data(as_text=True)
    assert text.index('id="fleet-stations"') < text.index('role="tab"')   # above the tabs
    # the History comparisons in their own tab's heading row, none on Operators, no control row between the stations card
    # and the tabs (owner, 24 Dec 2026: "move the compare links into the tab headings")
    for kind, ident in (("constellations", "fleet-more-constellations"), ("systems", "fleet-more-systems")):
        pane = re.search(rf'id="pane-fleet-{kind}"(.*?)</table>', text, re.S).group(1)
        row = re.search(r'<div class="fl-hrow">(.*?)</div>', pane, re.S).group(1)
        assert f'id="{ident}"' in row and p.by_id[ident] == "Compare them all ›", kind
        heading = re.search(r'<h2 class="fl-h2">([^<]*)</h2>', row).group(1)
        count = len(re.findall(r'<tr data-name=', re.search(r'<table.*?</table>', pane + "</table>", re.S).group(0)))
        assert re.fullmatch(r".+ \((\d+)\)", heading) and heading.endswith(f"({count})"), (heading, count)
    operators = re.search(r'id="pane-fleet-operators"(.*?)</table>', text, re.S).group(1)
    assert "fl-hrow" not in operators and "Also:" not in p.visible
    # the page's own answers are all that comes between the stations card and the tabs
    between = text[text.index("</a>", text.index('id="fleet-stations"')):text.index('role="tablist"')]
    assert all(re.search(r'id="fleet-(about|why|words|how)-', tag) for tag in re.findall(r"<(?:a|button) [^>]*>", between))
    # the credits behind a ⓘ, the caution visible (UX rule D1)
    assert 'id="fleet-src-info"' in text and text.index('id="fleet-src-pop"') < text.index('id="fleet-src-all"')
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "fleet_stations", {"working": 3, "inactive": 0, "href": "/sat_visualisation?stations=1"})
    assert "3 working" in Page(data["fleet_pages"].render_index()).by_id["fleet-stations"]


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
    assert store.total_working == 100 and store.paths() == ["/fleets", "/fleets/planned", "/fleets/alpha", "/fleets/beta"]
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
    assert {b["id"] for b in p.buttons if not b["id"].endswith("-more")} - {"nav-tools", "nav-etc"} == {"fleet-cite-working", "fleet-copy-cite", "fleet-copy-link",
                                                            "fleet-cite-info", "fleet-what-src-info", "fleet-src-info"}


# ---- operators (owner, 23 Dec 2026: rows that open a page with Now and Over time; "Current operator - but leave a note
# re. operator at launch"; "Every operator once the dataset lands") ---------------------------------------------------------

def operator_slug_rule(names):
    """The address rule, written out here: the name as a slug, "-uncertain" for GCAT's "?", a clash left takes six hex
    digits of the name's SHA-1."""
    import hashlib
    base = {nm: slug_of(nm) + ("-uncertain" if "?" in nm else "") for nm in names}
    seen = defaultdict(int)
    for v in base.values():
        seen[v] += 1
    return {nm: v if seen[v] == 1 else f"{v}-{hashlib.sha1(nm.encode()).hexdigest()[:6]}" for nm, v in base.items()}


_OPS = {}
_LAUNCHED = {}
_RUNS = {}


def run_by():
    """{operator group: [payload records]} from the objects sample by today's operator (schema 6,
    current_operator_group_name; owner, 24 Dec 2026: "yes add today's operator"), worked out here."""
    if not _RUNS:
        for r in read("objects.json.gz")["records"]:
            if r["object_type"] == "PAYLOAD" and r.get("current_operator_group_name"):
                _RUNS.setdefault(r["current_operator_group_name"], []).append(r)
    return _RUNS


def launched_by():
    """{operator group: [payload records]} from the objects sample (the operator at launch, D-061), worked out here."""
    if not _LAUNCHED:
        for r in read("objects.json.gz")["records"]:
            if r["object_type"] == "PAYLOAD" and r.get("operator_group_name"):
                _LAUNCHED.setdefault(r["operator_group_name"], []).append(r)
    return _LAUNCHED


def operators_expected():
    """{slug: (name, rows by today's operator, rows by operator at launch)} for every operator group fleet_yearly counts
    by today's operator, worked out here; rows (year, working, not working, entered, came down) from the first year
    with a figure (either way) to the latest."""
    if _OPS:
        return _OPS
    yearly = read("fleet_yearly.json.gz")["records"]
    cells = defaultdict(dict)
    for y in yearly:
        cells[(y["fleet_kind"], y["fleet_name"])][y["year"]] = y
    last = max(y["year"] for y in yearly)
    names = {nm for (k, nm) in cells if k == "current_operator"}
    slugs = operator_slug_rule(names)

    def rows(got, first):
        z = {"working_end_of_year": 0, "in_orbit_end_of_year": 0, "entered_orbit": 0, "came_down": 0}
        out = []
        for yr in range(first, last + 1):
            r = got.get(yr, z)
            out.append((yr, r["working_end_of_year"], r["in_orbit_end_of_year"] - r["working_end_of_year"],
                        r["entered_orbit"], r["came_down"]))
        return out
    for nm in names:
        cur, launch = cells[("current_operator", nm)], cells.get(("launch_operator", nm), {})
        first = min(list(cur) + list(launch))
        _OPS[slugs[nm]] = (nm, rows(cur, first), rows(launch, first))
    assert len(_OPS) == len(names) > 1000 and len(set(_OPS)) == len(names)
    return _OPS


def test_every_operator_has_a_page_by_todays_operator(client):
    by_year = []
    for slug, (name, rows, launch) in operators_expected().items():
        response, p = page(client, f"/fleets/operator/{slug}")
        assert p.h1 == name and p.canonical == f"{SITE}/fleets/operator/{slug}"
        working = rows[-1][1]
        assert p.by_id["fleet-working"] == f"{working:,}"
        assert "counted by today's operator" in p.by_id["fleet-finding"]
        assert p.by_id["fleet-operator-note"].startswith("Counted by today's operator")
        # the note on the operator at launch: one quiet line, only when that count differs
        if launch[-1][1] != working:
            assert p.by_id["fleet-launch-basis"].startswith(f"By operator at launch: {launch[-1][1]:,} working.")
        else:
            assert "fleet-launch-basis" not in p.by_id
        # the globe (owner, 24 Dec 2026: "no click through to tracker"): the tracker's Operator filter, which is
        # today's operator, so only where the tracker has satellites it runs today
        launched = run_by().get(name, [])
        globe = [a["href"] for a in p.links if a.get("id") == "fleet-open-globe"]
        assert "fleet-globe-basis" not in p.by_id   # one basis: no "the satellites it launched" beside the button
        if launched:
            want = f"/sat_visualisation?operator={quote(name)}" + ("" if any(r["operational_status"] == "Active" for r in launched) else "&status=All")
            assert globe == [want], slug
        else:
            assert globe == [], slug
        tabs = [a["id"] for a in p.links if a.get("role") == "tab"]
        assert tabs == ["tab-fleet-now", "tab-fleet-over"] + (["tab-fleet-sats"] if listed(launched) or past_of("operator", name) else [])
        assert "by current operator" in p.by_id["fleet-citation"]
        assert [a["href"] for a in p.links if a.get("id") == "fleet-crumb-kind"] == ["/fleets/operator"]
        text = response.get_data(as_text=True)
        assert [r[:5] for r in table_rows(text)] == rows
        if ("current_operator", name) in fleet_daily():
            check_daily(text, fleet_daily()[("current_operator", name)])
        else:   # the samples are four weeks apart: a fleet with no daily record keeps the chart by year
            by_year.append(name)
            series = json.loads(html.unescape(re.search(r'data-series="([^"]+)"', text).group(1)))
            assert list(zip(series["years"], series["w"], series["i"], series["add"], series["down"])) == rows
        launch_col = re.findall(r"<td class=fl-n>([\d,]+)</td></tr>", re.search(r'id="fleet-yearly">(.*?)</table>', text, re.S).group(1))
        assert [int(v.replace(",", "")) for v in launch_col] == [r[1] for r in reversed(launch)]
    assert sorted(by_year) == ["Huoyan", "SECM"]


def test_every_operator_csv_has_both_counts(client):
    for slug, (name, rows, launch) in operators_expected().items():
        csv = client.get(f"/fleets/operator/{slug}.csv")
        assert csv.status_code == 200 and csv.mimetype == "text/csv", slug
        assert csv.headers["Content-Disposition"] == f'attachment; filename="sattrack-operator-{slug}-yearly.csv"'
        lines = csv.get_data(as_text=True).splitlines()
        assert "by current operator" in lines[0]
        body = [ln for ln in lines if not ln.startswith("#")]
        assert body[0] == ("year,working_end_of_year,not_working_end_of_year,entered_orbit,came_down,"
                           "launch_operator_working_end_of_year,launch_operator_not_working_end_of_year,"
                           "launch_operator_entered_orbit,launch_operator_came_down")
        assert [tuple(int(v) for v in r.split(",")) for r in body[1:]] == [a + b[1:] for a, b in zip(rows, launch)]


def test_every_operator_is_listed_with_both_counts(client):
    ops = operators_expected()
    response, p = page(client, "/fleets/operator")
    assert client.get("/fleets/operator/").data == response.data
    assert p.h1 == "Every operator" and p.canonical == f"{SITE}/fleets/operator"
    text = response.get_data(as_text=True)
    table = re.search(r'id="fleet-table-operator-all">(.*?)</table>', text, re.S).group(1)
    got = re.findall(r'<tr data-name="([^"]*)" data-working="(\d+)" data-change="(-?\d*)" data-inactive="(\d+)" '
                     r'data-launch="(\d+)"><td class="fl-name"><a id="[^"]+" href="/fleets/operator/([^"]+)"', table)
    # change: against the year before; none for an operator whose first figure is this year
    want = {slug: (r[-1][1], r[-1][1] - r[-2][1] if len(r) > 1 else None, r[-1][2], lr[-1][1]) for slug, (_, r, lr) in ops.items()}
    want.update({slug: (0, None, 0, lr[-1][1]) for slug, (_, lr) in launch_only_expected().items()})
    assert {g[5]: (int(g[1]), int(g[2]) if g[2] else None, int(g[3]), int(g[4])) for g in got} == want
    assert [int(g[1]) for g in got] == sorted((int(g[1]) for g in got), reverse=True)
    differ = sum(1 for (_, r, lr) in ops.values() if r[-1][1] != lr[-1][1])
    # launch-only operators (no satellite under their name today) differ too: from the dataset, worked out here
    yearly = read("fleet_yearly.json.gz")["records"]
    last = max(y["year"] for y in yearly)
    latest = defaultdict(lambda: [0, 0])
    for y in yearly:
        if y["year"] == last and y["fleet_kind"] in ("current_operator", "launch_operator"):
            latest[y["fleet_name"]][y["fleet_kind"] == "launch_operator"] = y["working_end_of_year"]
    names = {y["fleet_name"] for y in yearly if y["fleet_kind"] in ("current_operator", "launch_operator")}
    n_differ = sum(1 for nm in names if latest[nm][0] != latest[nm][1])
    assert n_differ >= differ > 0
    assert f"Counted by the operator at launch instead, {n_differ:,} operators' figures differ" in p.by_id["fleet-operator-note"]


@pytest.mark.parametrize("path", ["/fleets/operator/nope", "/fleets/operator/spacex/extra", "/fleets/operator/SpaceX",
                                  "/fleets/operator.csv", "/fleets/operator//spacex", "/fleets/operators"])
def test_anything_else_under_operators_is_a_404(client, path):
    response = client.get(path)
    assert response.status_code == 404, path
    assert Page(response.get_data(as_text=True)).meta["robots"] == "noindex"


def test_operator_addresses_never_clash_and_never_depend_on_order():
    from app.core.fleet_pages import operator_slugs
    names = ["CAS", "CAS?", "A.B", "A B", "SpaceX"]
    got = operator_slugs(names)
    assert got["CAS"] == "cas" and got["CAS?"] == "cas-uncertain" and got["SpaceX"] == "spacex"
    assert got["A.B"] != got["A B"] and got["A.B"].startswith("a-b-") and len(set(got.values())) == len(names)
    assert operator_slugs(list(reversed(names))) == got


def yearly_doc(rows, year=2026):
    return {"dataset": "fleet_yearly", "generated_at": f"{year}-12-23T15:00:00", "records": [
        {"fleet_kind": k, "fleet_name": nm, "year": y, "entered_orbit": a, "came_down": d, "in_orbit_end_of_year": o,
         "working_end_of_year": w} for k, nm, y, a, d, o, w in rows]}


def made_up_yearly(records, rows):
    from app.core.fleet_pages import FleetStore, yearly_index
    return FleetStore(records, None, None, "2026-12-23T15:00:00", "2026-12-23 15:00", yearly_index(yearly_doc(rows)))


def test_operators_count_by_todays_operator_with_the_launch_count_beside_it():
    rows = [("current_operator", "New Owner", 2025, 3, 0, 3, 3), ("current_operator", "New Owner", 2026, 1, 0, 4, 4),
            ("launch_operator", "Old Owner", 2025, 3, 0, 3, 3), ("launch_operator", "Old Owner", 2026, 0, 0, 3, 3),
            ("launch_operator", "New Owner", 2026, 1, 0, 1, 1),
            ("current_operator", "Gone Co", 1990, 2, 0, 2, 2), ("current_operator", "Gone Co", 2000, 0, 2, 0, 0),
            ("constellation", "Alpha", 2026, 2, 0, 5, 4)]
    store = made_up_yearly([payload(1, constellation="Alpha", operator_group_name="Old Owner")], rows)
    assert [o.name for o in store.operators] == ["Gone Co", "New Owner", "Old Owner"]
    old = store.get("operator/old-owner")   # by today's operator Old Owner has none: a page that says so
    assert old.launch_only and (old.working, old.change, old.launch_working) == (0, None, 3)
    new = store.get("operator/new-owner")
    assert (new.working, new.change, new.launch_working) == (4, 1, 1)
    assert list(new.years) == [2025, 2026] and list(new.launch["w"]) == [0, 1]
    gone = store.get("operator/gone-co")
    assert (gone.working, gone.inactive, gone.years[0], len(gone.years)) == (0, 0, 1990, 37)
    assert list(gone.series["down"])[10] == 2
    alpha = store.get("alpha")
    assert (alpha.working, alpha.inactive) == (4, 1)   # in orbit less working
    assert store.basis_differ == 2                     # New Owner (4 against 1) and Old Owner (0 against 3)
    assert store.paths()[:2] == ["/fleets", "/fleets/operator"]
    assert "no working satellites" in store.finding(gone)


def test_without_fleet_yearly_operators_fall_back_to_the_operator_at_launch(app_module):
    from app.core.fleet_pages import Shell, fleet_response
    rows = [h("in_orbit_end_of_year", "operator_group", "Op A", "payload_working", 2026, 3)]
    store = made_up([payload(1, constellation="Alpha")], rows)
    assert store.current is False and [o.slug for o in store.operators] == ["operator/op-a"]
    shell = Shell(app_module.app, script="fleets.js")
    with app_module.server.test_request_context("/fleets/operator/op-a"):
        text = fleet_response(store, shell, "operator/op-a").get_data(as_text=True)
        listing = fleet_response(store, shell, "operator")
    assert "Counted by the operator at launch" in text and "by operator at launch" in text
    assert listing.status_code == 404 and "/fleets/operator" not in store.paths()


# ---- by day (owner, 27 Dec 2026: "per day growth (cumulative) rather than by year"; D-131) ----------------------------

def test_the_daily_csv_has_every_day_a_figure_changed(client):
    """A row per changed day; an operator's both ways side by side, each carried forward from its last change."""
    got = client.get("/fleets/starlink/daily.csv")
    assert got.status_code == 200 and got.mimetype == "text/csv"
    assert got.headers["Content-Disposition"] == 'attachment; filename="sattrack-starlink-daily.csv"'
    fields = ("working", "in_orbit", "launched_total", "came_down_total")
    body = [ln for ln in got.get_data(as_text=True).splitlines() if not ln.startswith("#")]
    assert body[0] == "date," + ",".join(fields)
    assert body[1:] == [",".join([r["date"], *(str(r[k]) for k in fields)]) for r in fleet_daily()[("constellation", "Starlink")]]

    sides = [{r["date"]: [str(r[k]) for k in fields] for r in fleet_daily()[(k_, "NRO")]}
             for k_ in ("current_operator", "launch_operator")]
    want, now = [], [["0"] * 4, ["0"] * 4]
    for d in sorted(set(sides[0]) | set(sides[1])):
        now = [s.get(d, was) for s, was in zip(sides, now)]
        want.append(",".join([d, *now[0], *now[1]]))
    body = [ln for ln in client.get("/fleets/operator/nro/daily.csv").get_data(as_text=True).splitlines() if ln[0] != "#"]
    assert body[0].endswith("launch_operator_came_down_total") and body[1:] == want
    for path in ("/fleets/no-such-fleet/daily.csv", "/fleets/search-rescue-sarsat/daily.csv", "/fleets/../daily.csv"):
        assert client.get(path).status_code == 404, path


def test_the_daily_page_says_what_it_counts_and_how_vague_dates_fall(client):
    _, p = page(client, "/fleets/starlink")
    assert p.by_id["fleet-chart-panel"].startswith("Satellites launched, in orbit and working, day by day since February 2018")
    assert "it counts on the first day of that month or year" in p.by_id["fleet-chart-panel"]
    last = fleet_daily()[("constellation", "Starlink")][-1]
    assert p.by_id["fleet-chart-finding"].startswith(f"{last['launched_total']:,} launched so far, {last['came_down_total']:,} of them came down")
    assert p.by_id["fleet-daily-csv"] == "Download this chart's data (CSV)"
    assert p.by_id["fleet-csv"] == "Download these yearly figures (CSV)"


@pytest.mark.parametrize("doc", [None, {}, {"dataset": "fleet_daily", "records": []}, {"dataset": "fleet_yearly", "records": [{}]}])
def test_without_fleet_daily_the_chart_is_by_year(app_module, doc):
    from app.core.fleet_pages import FleetStore, Shell, daily_index, fleet_response, yearly_index
    assert daily_index(doc) is None
    rows = [("constellation", "Alpha", 2025, 2, 0, 2, 2), ("constellation", "Alpha", 2026, 1, 1, 2, 1)]
    store = FleetStore([payload(1, constellation="Alpha")], None, None, "2026-12-23T15:00:00", "2026-12-23 15:00",
                       yearly_index(yearly_doc(rows)), daily=daily_index(doc))
    shell = Shell(app_module.app, script="fleets.js")
    with app_module.server.test_request_context("/fleets/alpha"):
        text = fleet_response(store, shell, "alpha").get_data(as_text=True)
        assert fleet_response(store, shell, "alpha/daily.csv").status_code == 404
    series = json.loads(html.unescape(re.search(r'data-series="([^"]+)"', text).group(1)))
    assert (series["years"], series["w"], series["add"], series["down"]) == ([2025, 2026], [2, 1], [2, 1], [0, 1])
    assert "data-daily" not in text and "Show as table" in text and "fleet-daily-csv" not in text


def test_the_page_cache_is_bounded_and_a_page_rendered_again_is_the_same(app_module, monkeypatch):
    from app.core import fleet_pages
    from app.core.fleet_pages import Shell, fleet_response
    rows = [("current_operator", f"Operator {i}", 2026, 1, 0, 1, 1) for i in range(40)]
    store = made_up_yearly([payload(1, constellation="Alpha")], rows)
    shell = Shell(app_module.app, script="fleets.js")
    with app_module.server.test_request_context("/fleets"):
        first = fleet_response(store, shell, "operator/operator-0")
        monkeypatch.setattr(fleet_pages, "PAGE_CACHE_BYTES", len(first.data) * 5)
        for i in range(1, 40):
            fleet_response(store, shell, f"operator/operator-{i}")
        assert store.size() <= len(first.data) * 6 and ("page", "operator/operator-0") not in store._cache
        again = fleet_response(store, shell, "operator/operator-0")
    assert again.data == first.data and again.headers["ETag"] == first.headers["ETag"]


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


# ---- each fleet the data has opens its page (they were the Fleets menu's entries; now rows and search results) -----------

def test_the_fleets_entries_open_their_pages(client):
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


# ---- the top bar is the Dash bar's twin (owner, 23 Dec 2026: "drop down no longer visible at top"; D-121) ---------------

def dash_bar(client):
    """(id, label, href) in order for every link with a nav-* id in the Dash bar, and the footer's links."""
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

    def walk(node):
        if isinstance(node, list):
            for x in node:
                walk(x)
            return
        if not isinstance(node, dict):
            return
        props = node.get("props") or {}
        ident = props.get("id")
        if isinstance(ident, str) and ident.startswith(("nav-", "foot-")) and ident != "nav-freshness" and props.get("href"):
            out.append((ident, " ".join(text(props.get("children")).split()), props.get("href")))
        for v in props.values():
            walk(v)
    walk(layout)
    return out


def server_bar(text):
    from html.parser import HTMLParser

    class Bar(HTMLParser):
        """In order: each link with a nav-* or foot-* id, its text and address."""
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.out, self.capture = [], None

        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            if tag == "a" and (a.get("id") or "").startswith(("nav-", "foot-")):
                self.out.append([a["id"], "", a.get("href")])
                self.capture = len(self.out) - 1

        def handle_endtag(self, tag):
            if tag == "a":
                self.capture = None

        def handle_data(self, data):
            if self.capture is not None:
                self.out[self.capture][1] += data
    b = Bar()
    b.feed(text)
    return [(i, " ".join(label.split()), href) for i, label, href in b.out]


def test_the_server_bar_is_the_dash_bars_twin(client, expected):
    """Same labels, order, ids and addresses as the Dash bar, and the same footer links, on both kinds of server page;
    the search box (with the same fleets and pages) and "Data updated" too."""
    want = dash_bar(client)
    assert [w[0] for w in want if "-pv-" not in w[0]] == ["nav-home", "nav-viz", "nav-passes", "nav-launches", "nav-orbit", "nav-reentries", "nav-why", "nav-data",
                                    "nav-etc-why", "nav-etc-radio", "nav-etc-data",
                                    "foot-sources", "foot-faq", "foot-for", "foot-about", "foot-privacy", "foot-data-docs", "foot-changelog",
                                    "foot-issues"]
    sid = read("objects.json.gz")["records"][0]["satcat_id"]
    for path in ("/fleets", f"/fleets/{next(iter(expected))}", f"/satellite/{sid}"):
        text = client.get(path).get_data(as_text=True)
        assert server_bar(text) == want, path
        assert 'id="top-search"' in text and 'id="nav-freshness"' in text and "navbar-toggler" not in text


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


# ---- the Satellites tab (owner, 24 Dec 2026: "would it make sense to have a list of the satellites in a fleet somewhere?")

def members_of(kind, name):
    out = []
    for r in read("objects.json.gz")["records"]:
        if r["object_type"] != "PAYLOAD":
            continue
        if (kind == "constellation" and r["satellite_constellation_name"] == name) or \
           (kind == "system" and name in (r["satellite_system_names"] or [])) or \
           (kind == "operator" and r.get("current_operator_group_name") == name):
            out.append(r)
    return out


@functools.cache
def unheld():
    """Full history's payloads that the tracker doesn't hold as a payload."""
    held = {r["satcat_id"] for r in read("objects.json.gz")["records"] if r["object_type"] == "PAYLOAD"}
    return [x for x in read("satellite_lifecycle.json.gz")["records"] if x["sat_type_class"] == "P" and x["satcat_id"] not in held
            and not (x["satcat_id"] is None and int(x["jcat"][1:]) in held)]


@functools.cache
def not_payloads():
    """What Space-Track types as a payload and GCAT as a stage, a part or debris, but for what is left of a satellite that broke up."""
    return {x["satcat_id"] for x in read("satellite_lifecycle.json.gz")["records"] if x["sat_type_class"] != "P"
            and not (x["sat_type_class"] == "D" and x["gcat_name"].endswith(" debris"))}


def listed(records):
    return sorted(r["satcat_id"] for r in records if r["satcat_id"] not in not_payloads())


def past_of(kind, name):
    """Those of one fleet (D-157), by the fields fleet_yearly counts with."""
    field = {"constellation": "satellite_program_display_name", "system": "lifecycle_satellite_system_name",
             "operator": "current_operator_group_name", "launch": "operator_group_name"}[kind]
    return [x for x in unheld() if x[field] == name
            and (kind != "constellation" or (x["satellite_program_display_name_source"] or "").startswith("celestrak"))]


def tracked(rows):
    return [r for r in rows if r[9] == 1]


def check_past(rows, kind, name):
    """The rows the tracker doesn't hold are Full history's, with what became of each."""
    want = past_of(kind, name)
    got = [r for r in rows if r[9] != 1]
    assert sorted((r[1], r[3]) for r in got) == sorted((x["gcat_name"], (x["gcat_launch_date"] or "")[:10]) for x in want), name
    down = [r for r in got if r[2] == "Came down"]
    assert len(down) == sum(x["orbit_end_kind"] == "came_down_to_earth" for x in want) and all(r[8] for r in down)
    return want


def test_every_fleet_lists_its_satellites(client, expected):
    detail = {r["satcat_id"]: r for r in read("object_detail.json.gz")["records"]}
    for slug, e in expected.items():
        members = members_of(e["kind"], e["name"])
        _, p = page(client, f"/fleets/{slug}")
        past = past_of(e["kind"], e["name"])
        assert re.match(rf"{len(members) + len(past):,} payloads?\b", p.by_id["fleet-sats-count"]), slug
        doc = client.get(f"/fleets/{slug}/satellites.json")
        assert doc.status_code == 200 and doc.mimetype == "application/json"
        rows = doc.get_json()["rows"]
        check_past(rows, e["kind"], e["name"])
        assert sorted(r[0] for r in tracked(rows)) == listed(members)
        by_id = {m["satcat_id"]: m for m in members}
        for sid, name, status, launch, orbit, alt, operator, launch_operator, ended, _, _ in tracked(rows):
            assert ended == ""
            m = by_id[sid]
            assert name == m["object_name"] and orbit == (m["orbit_class"] or "")
            assert status == ("Working" if m["operational_status"] == "Active" else "Not working")
            # today's operator group, and the one at launch beside it (schema 6)
            assert (operator, launch_operator) == (m["current_operator_group_name"] or "", m["operator_group_name"] or "")
            # GCAT's launch day, or blank where GCAT gives no day (app/core/list_view.py's rule, D-105)
            assert launch in ("", (detail.get(sid, {}).get("launch_datetime") or "")[:10])
        # newest launch first, then the highest catalogue number; the server writes the first 100 rows
        assert [(r[3], r[0] or 0) for r in rows] == sorted(((r[3], r[0] or 0) for r in rows), reverse=True)
        shown = [int(a["href"].rsplit("/", 1)[1]) for a in p.links if (a.get("id") or "").startswith("fleet-sat-")]
        assert shown == [r[0] for r in rows[:100] if r[9]]
        csv = client.get(f"/fleets/{slug}/satellites.csv")
        assert csv.headers["Content-Disposition"] == f'attachment; filename="sattrack-{slug}-satellites.csv"'
        lines = csv.get_data(as_text=True).splitlines()
        comments = [ln for ln in lines if ln.startswith("#")]
        for col in ("satcat_id", "object_name", "status", "launch_date", "orbit_class", "mean_altitude_km", "operator",
                    "launch_operator"):
            assert any(ln.startswith(f"# {col}: ") for ln in comments), col
        assert any("USSPACECOM via Space-Track.org" in ln for ln in comments) and any("GCAT" in ln for ln in comments)
        import csv as csv_mod
        body = list(csv_mod.reader([ln for ln in lines if not ln.startswith("#")]))
        assert body[0][0] == "satcat_id" and [int(r[0]) if r[0] else None for r in body[1:]] == [r[0] for r in rows]
        assert body[0][-3:] == ["operator", "launch_operator", "ended_date"] and [r[-3:] for r in body[1:]] == [r[6:9] for r in rows]


def test_operator_satellites_are_those_it_runs_today(client):
    """An operator's Satellites tab lists the payloads it runs today; where one was launched by another operator, that
    name shows under today's (sold or handed on)."""
    ops = operators_expected()
    moved = 0
    for name, runs in run_by().items():
        slug = next((s for s, (nm, _, _) in ops.items() if nm == name), None)
        if slug is None or not (listed(runs) or past_of("operator", name)):   # the tracker has only a stage of it: no list
            continue
        rows = client.get(f"/fleets/operator/{slug}/satellites.json").get_json()["rows"]
        assert sorted(r[0] for r in tracked(rows)) == listed(runs), name
        past = check_past(rows, "operator", name)
        _, p = page(client, f"/fleets/operator/{slug}")
        assert ("payloads it runs today in the tracker" in p.by_id["fleet-sats-count"]) == (not past)
        text = page(client, f"/fleets/operator/{slug}")[0].get_data(as_text=True)
        for r in rows[:100]:
            if r[7] and r[7] != r[6]:
                moved += 1
                assert f'<small class="fl-from fl-launchop">launched by {html.escape(r[7])}</small>' in text, (name, r)
        assert text.count('class="fl-from fl-launchop"') == sum(1 for r in rows[:100] if r[7] and r[7] != r[6])
        if any(r[7] and r[7] != r[6] for r in rows):
            assert "Where another operator launched one, its name is under today's operator." in p.by_id["fleet-sats-count"]
    assert moved > 10   # the sample has satellites sold or handed on (INTELSAT to Intelsat SA (US), ...)


@pytest.mark.parametrize("path", ["/fleets/nope/satellites.json", "/fleets/starlink/satellites", "/fleets/starlink/satellites.xml",
                                  "/fleets/starlink/satellites.json/x", "/fleets/operator/satellites.json"])
def test_satellite_lists_that_do_not_exist_are_404s(client, path):
    assert client.get(path).status_code == 404, path


def test_the_tracker_opens_on_an_operator(app_module):
    """?operator= from an operator page picks the panel's Operator filter (preset_from), which filters on the operator
    group (sidebar_filter_spec); a name the panel doesn't offer is ignored."""
    from app.helper.helper__app_data import sidebar_filter_spec, DEFAULT_ORBITS
    from app.layouts.layout_sat_visualisations import preset_from
    from app.core.state import get_app_data
    options = get_app_data()["filter"]["options"]
    name = sorted(run_by(), key=lambda k: -len(run_by()[k]))[0]
    assert name in options["operator"]
    assert preset_from(f"?operator={quote(name)}", options) == {"operator": [name]}
    assert preset_from("?operator=Nobody%20at%20all", options) == {}
    spec = sidebar_filter_spec("All", list(DEFAULT_ORBITS), None, None, [], [], [], [1957, 2100], operator=[name])
    assert {"field": "current_operator_group_name", "op": "in", "value": [name]} in spec["clauses"]


# ---- operators found only at launch (owner, 24 Dec 2026: "give launch-only operators pages") ---------------------------

def launch_only_expected():
    """{slug: (name, rows by operator at launch)} for operator groups fleet_yearly has at launch but not today, their
    addresses by the same rule (a clash with an operator of today takes the SHA-1 digits), worked out here."""
    import hashlib
    yearly = read("fleet_yearly.json.gz")["records"]
    cells = defaultdict(dict)
    for y in yearly:
        cells[(y["fleet_kind"], y["fleet_name"])][y["year"]] = y
    last = max(y["year"] for y in yearly)
    current = {nm for (k, nm) in cells if k == "current_operator"}
    only = {nm for (k, nm) in cells if k == "launch_operator"} - current
    taken = set(operator_slug_rule(current).values())
    out = {}
    for nm, slug in operator_slug_rule(only).items():
        if slug in taken:
            slug = f"{slug_of(nm)}-{hashlib.sha1(nm.encode()).hexdigest()[:6]}"
        got = cells[("launch_operator", nm)]
        z = {"working_end_of_year": 0, "in_orbit_end_of_year": 0, "entered_orbit": 0, "came_down": 0}
        out[slug] = (nm, [(yr, got.get(yr, z)["working_end_of_year"],
                           got.get(yr, z)["in_orbit_end_of_year"] - got.get(yr, z)["working_end_of_year"],
                           got.get(yr, z)["entered_orbit"], got.get(yr, z)["came_down"]) for yr in range(min(got), last + 1)])
    assert len(out) == len(only) > 10
    return out


def test_launch_only_operators_have_pages_that_say_so(client):
    locs = re.findall(r"<loc>([^<]+)</loc>", client.get("/sitemap.xml").get_data(as_text=True))
    for slug, (name, rows) in launch_only_expected().items():
        response, p = page(client, f"/fleets/operator/{slug}")
        assert p.h1 == name and p.by_id["fleet-working"] == "0"
        assert p.by_id["fleet-finding"].startswith(f"{name} no longer runs any satellite in GCAT's catalogue")
        if rows[-1][1]:
            assert f"{rows[-1][1]:,} of them still work, run by others" in p.by_id["fleet-finding"]
            assert p.by_id["fleet-launch-basis"].startswith(f"By operator at launch: {rows[-1][1]:,} working.")
        assert "fleet-change" not in p.by_id
        text = response.get_data(as_text=True)
        check_daily(text, fleet_daily()[("launch_operator", name)])
        assert p.by_id["fleet-chart-panel"].startswith("Satellites it launched")
        # the tracker's Operator filter is today's operator: nothing to open; its Satellites tab, where the tracker
        # has any, lists the satellites it launched
        assert "fleet-open-globe" not in p.by_id
        launched = launched_by().get(name, [])
        if launched:
            got = client.get(f"/fleets/operator/{slug}/satellites.json").get_json()["rows"]
            assert sorted(r[0] for r in tracked(got)) == listed(launched)
            check_past(got, "launch", name)
            assert "it launched, all now run by others or no longer working" in p.by_id["fleet-sats-count"]
        table = re.search(r'id="fleet-yearly">(.*?)</table>', text, re.S).group(1)
        cells = [[int(v.replace(",", "")) for v in re.findall(r"<td class=fl-n>([\d,]+)</td>", r)]
                 for r in re.findall(r"<tr><td>\d{4}.*?</tr>", table)]
        assert cells == [list(r[1:]) for r in reversed(rows)] and "fleet-launch-col" not in table
        assert not re.search(r"D-\d{3}", p.visible)
        assert locs.count(f"{SITE}/fleets/operator/{slug}") == 1
    assert client.get("/fleets/operator/contel").status_code == 200


def test_operator_renames_redirect_under_todays_operator_addresses(app_module):
    """With fleet_yearly (#248): every operator by today's operator has a page, and launch-only operators too. A former
    GCAT name of each redirects to the current page by the same address rule (D-120 as built, rename redirects): a
    current operator, a launch-only one, and an uncertain-owner name (GCAT's "?", "-uncertain"). A hash-suffixed clash
    address is a live page's, never an alias."""
    rows = [("current_operator", "New Owner", 2026, 1, 0, 4, 4), ("launch_operator", "New Owner", 2026, 1, 0, 1, 1),
            ("launch_operator", "Old Launcher", 2025, 3, 0, 3, 3),            # launch-only today
            ("current_operator", "CAS?", 2026, 1, 0, 1, 1)]
    names = [fleet_name("operator", "gcat:NEW", "Owner Ltd", "New Owner"),
             fleet_name("operator", "gcat:NEW", "New Owner", "New Owner"),
             fleet_name("operator", "gcat:OLDL", "Launcher Co", "Old Launcher"),
             fleet_name("operator", "gcat:OLDL", "Old Launcher", "Old Launcher"),
             fleet_name("operator", "gcat:CASQ", "CAS Old?", "CAS?"),
             fleet_name("operator", "gcat:CASQ", "CAS?", "CAS?")]
    from app.core.fleet_pages import FleetStore, yearly_index
    store = FleetStore([payload(1, operator_group_name="Old Launcher")], None, None, "2026-12-23T15:00:00",
                       "2026-12-23 15:00", yearly_index(yearly_doc(rows)), fleet_names=names)
    assert store.current and store.get("operator/old-launcher").launch_only
    assert {k: f.slug for k, f in store.aliases.items()} == {
        "operator/owner-ltd": "operator/new-owner", "operator/launcher-co": "operator/old-launcher",
        "operator/cas-old-uncertain": "operator/cas-uncertain"}
    a, b, c, lst, gone = responses(app_module, store, "operator/owner-ltd", "operator/launcher-co",
                                   "operator/cas-old-uncertain", "operator/owner-ltd/satellites.csv", "operator/cas-old")
    assert a.status_code == 301 and a.headers["Location"].endswith("/fleets/operator/new-owner")
    assert b.status_code == 301 and b.headers["Location"].endswith("/fleets/operator/old-launcher")
    assert c.status_code == 301 and c.headers["Location"].endswith("/fleets/operator/cas-uncertain")
    assert gone.status_code == 404   # the certain name's address was never this operator's
    assert lst.status_code == 404   # no list rows here, so the current page has no list: never a redirect to a 404


def test_former_names_still_resolve_with_satellites_keyed_on_todays_operator(app_module):
    """Schema 6 (today's operator in the objects file): a satellite launched by Old Launcher and run today by New Owner
    is New Owner's. A former name of New Owner still redirects to its page, whose members and globe go by today's
    operator; Old Launcher (launch-only) keeps its page and its former name's redirect, with no globe button."""
    rows = [("current_operator", "New Owner", 2026, 1, 0, 4, 4), ("launch_operator", "New Owner", 2026, 0, 0, 0, 0),
            ("launch_operator", "Old Launcher", 2025, 3, 0, 3, 3)]
    names = [fleet_name("operator", "gcat:NEW", "Owner Ltd", "New Owner"),
             fleet_name("operator", "gcat:NEW", "New Owner", "New Owner"),
             fleet_name("operator", "gcat:OLDL", "Launcher Co", "Old Launcher"),
             fleet_name("operator", "gcat:OLDL", "Old Launcher", "Old Launcher")]
    from app.core.fleet_pages import FleetStore, yearly_index
    rec = payload(1, operator_group_name="Old Launcher", current_operator_group_name="New Owner")
    store = FleetStore([rec], None, None, "2026-12-23T15:00:00", "2026-12-23 15:00", yearly_index(yearly_doc(rows)),
                       fleet_names=names)
    assert store.today
    new, old = store.get("operator/new-owner"), store.get("operator/old-launcher")
    assert list(new.members) == [1] and new.working_now == 1 and old.launch_only
    assert {k: f.slug for k, f in store.aliases.items()} == {
        "operator/owner-ltd": "operator/new-owner", "operator/launcher-co": "operator/old-launcher"}
    a, b, page_new, page_old = responses(app_module, store, "operator/owner-ltd", "operator/launcher-co",
                                         "operator/new-owner", "operator/old-launcher")
    assert a.status_code == 301 and a.headers["Location"].endswith("/fleets/operator/new-owner")
    assert b.status_code == 301 and b.headers["Location"].endswith("/fleets/operator/old-launcher")
    assert "/sat_visualisation?operator=New%20Owner" in page_new.get_data(as_text=True)
    assert 'id="fleet-open-globe"' not in page_old.get_data(as_text=True)


def test_a_former_names_satellites_list_redirects_over_http(client, monkeypatch):
    """The app's own store (with the list view's rows): an alias of GPS's page also sends its Satellites list on."""
    from app.core import fleet_redirects, state
    current = state.get_app_data()["data"]["fleet_pages"]
    gps = next(f for f in current.fleets if f.kind == "system" and f.name == "GPS")
    names = [fleet_name("system", "celestrak:gps-ops", "NAVSTAR GPS", "GPS"),
             fleet_name("system", "celestrak:gps-ops", "GPS", "GPS")]
    aliases = fleet_redirects.aliases(names, {(f.kind, f.name): f for f in current.fleets}, lambda k, n: slug_of(n))
    monkeypatch.setattr(current, "aliases", aliases)
    for ext in ("json", "csv"):
        r = client.get(f"/fleets/navstar-gps/satellites.{ext}")
        assert r.status_code == 301 and r.headers["Location"].endswith(f"/fleets/{gps.slug}/satellites.{ext}")
        assert client.get(r.headers["Location"]).status_code == 200


# ---- the satellites no longer in orbit (owner, 2 Jan 2027; D-157) ---------------------------------------------------------

def life(number, name="Copia", **more):
    return {"jcat": f"S{number}", "satcat_id": number, "gcat_name": name, "sat_type_class": "P", "gcat_launch_date": "2022-05-02",
            "operational_status": "Inactive", "flag_still_operating": 0, "current_status": "Reentered", "operational_orbit_class": "LEO", "flag_earth_orbit": 0, "orbit_end_kind": "came_down_to_earth", "descent_date": "2025-01-22T00:00:00",
            "descent_date_precision": "day", "operator_group_name": "Gone Co", "current_operator_group_name": "Gone Co", "owner_state_name": "New Zealand",
            "current_owner_state_name": "New Zealand", "purpose_group": "Technology", "satellite_program_display_name": None,
            "satellite_program_display_name_source": None, "lifecycle_satellite_system_name": None, **more}


def store_with_past(objects, lives, rows, fallen=()):
    import pandas as pd
    from app.core.fleet_pages import FleetStore, yearly_index
    from app.core.fleet_past import Past
    objects = [{"current_operator_group_name": r["operator_group_name"], "object_name": f"SAT {r['satcat_id']}", "launch_date": "2020-01-01", **r} for r in objects]
    store = FleetStore(objects, None, None, "2026-12-23T15:00:00", "2026-12-23 15:00", yearly_index(yearly_doc(rows)), pd.DataFrame(objects), True)
    past = Past(objects)
    for x in lives:
        past.add(x)
    store.take_past(past.done(), fallen)
    return store


GONE_ROWS = [("current_operator", "Gone Co", 2022, 1, 0, 1, 0), ("current_operator", "Gone Co", 2025, 0, 1, 0, 0),
             ("current_operator", "Op A", 2026, 2, 0, 1, 1)]


def test_an_operator_with_nothing_working_shows_what_it_flew_first():
    store = store_with_past([payload(1)], [life(52426)], GONE_ROWS, {52426})
    gone = store.get("operator/gone-co")
    text = store.render(gone)
    now = text[text.index('id="pane-fleet-now"'):text.index('id="pane-fleet-over"')]
    assert "The satellite it flew" in now and '<a id="fleet-flown-52426" href="/re-entries/52426">Copia</a>' in now and "Came down 2025-01-22" in now
    assert "New Zealand" in now and "Technology" in now and 'id="tab-fleet-sats"' in text
    assert 'id="fleet-sats-show"' not in text   # one kind: nothing to choose between
    assert "/satellite/52426" not in text        # the tracker has no page for it


def test_a_name_is_a_link_only_where_there_is_a_page():
    store = store_with_past([payload(1)], [life(52426), life(7, name="No number", satcat_id=None)], GONE_ROWS)
    text = store.render(store.get("operator/gone-co"))
    assert "Copia" in text and "No number" in text and "/re-entries/" not in text and "/satellite/" not in text


def test_a_working_fleet_says_how_many_are_gone_and_lists_them_all():
    lives = [life(2, operator_group_name="Op A", current_operator_group_name="Op A"),
             life(3, name="Secret", operator_group_name="Op A", current_operator_group_name="Op A", orbit_end_kind="in_orbit", flag_earth_orbit=1,
                  operational_status="Active", flag_still_operating=1, descent_date=None, descent_date_precision=None),
             life(4, name="Probe", operator_group_name="Op A", current_operator_group_name="Op A", orbit_end_kind="other_end",
                  descent_date="1966-03-01T06:56:00", descent_date_precision="month?")]
    store = store_with_past([payload(1)], lives, GONE_ROWS)
    op = store.get("operator/op-a")
    text = store.render(op)
    assert "2 more are no longer in orbit." in text and 'id="fleet-flown"' not in text
    assert [(r[1], r[2], r[4], r[8]) for r in sorted(store.sats(op), key=lambda r: r[0])] == [
        ("SAT 1", "Working", "LEO", ""), ("Copia", "Came down", "", "2025-01-22"), ("Secret", "Working", "No public orbit", ""), ("Probe", "Left Earth orbit", "", "1966-03")]
    assert re.findall(r'data-show="(\w+)"[^>]*>([^<]+)', text) == [("all", "All 4"), ("working", "Working 2"), ("gone", "No longer in orbit 2")]


def test_a_satellite_is_never_listed_twice():
    """GCAT hasn't matched some new satellites to their number, but its own number is the tracker's."""
    store = store_with_past([payload(1)], [life(1), life(1, satcat_id=None)], GONE_ROWS)
    assert not store.past.rows


def test_past_satellites_are_escaped_and_stages_and_debris_left_out():
    store = store_with_past([payload(1)], [life(5, name="<b>x</b>"), life(6, sat_type_class="R"), life(8, sat_type_class="D")], GONE_ROWS)
    text = store.render(store.get("operator/gone-co"))
    assert "&lt;b&gt;x" in text and "<b>x</b>" not in text and len(store.past.rows) == 1


def test_without_the_full_history_the_lists_are_the_trackers():
    store = store_with_past([payload(1)], [], GONE_ROWS)
    store.take_past(None)
    assert not store.has_list(store.get("operator/gone-co")) and "in the tracker's catalogue" in store.render(store.get("operator/op-a"))


def up(number, name, **more):
    """A payload in Earth orbit, working, of Op A."""
    return life(number, name=name, **{"operator_group_name": "Op A", "current_operator_group_name": "Op A", "orbit_end_kind": "in_orbit", "flag_earth_orbit": 1,
                                      "operational_status": "Active", "flag_still_operating": 1, "current_status": "In Earth orbit", "descent_date": None,
                                      "descent_date_precision": None, **more})


def test_gcat_says_what_is_a_payload_in_a_fleets_list():
    """One total on a page (D-157): the figures over time count GCAT's payloads, so the list does too. A stage Space-Track types
    as a payload is left out; a payload it types as the stage it is bolted to is in; a satellite that broke up is listed by
    its largest piece, outside the count; one docked with another craft is in, but not as in orbit on its own."""
    objects = [payload(1), payload(2), payload(3), {**payload(4), "object_type": "ROCKET BODY"}, payload(5)]
    store = store_with_past(objects, [up(1, "Good"), up(2, "Stage 2", sat_type_class="R"), up(3, "Kosmos-1 main debris", sat_type_class="D"),
                                      up(4, "Bolted"), up(5, "Docked ship", flag_earth_orbit=0, current_status="Docked with S36086 Poisk")], GONE_ROWS)
    op = store.get("operator/op-a")
    assert {(r[0], r[2], r[4], r[9], r[10]) for r in store.sats(op)} == {
        (1, "Working", "LEO", 1, "working"), (3, "Broke up", "LEO", 1, "broke"), (4, "Working", "LEO", 0, "working"),
        (5, "Working", "Joined to another craft", 1, "joined")}
    text = store.render(op)
    assert "3 payloads it runs today: 2 working and 1 joined to another craft. 1 more broke up and is listed by the largest piece still in orbit." in text


def test_a_satellite_that_only_still_transmits_is_explained():
    store = store_with_past([payload(1), payload(2)], [up(1, "On"), up(2, "Old", flag_still_operating=0)], GONE_ROWS)
    assert "1 of the working has finished its mission but still transmits, so the figures on the other tabs leave it out." in store.render(store.get("operator/op-a"))


def test_every_list_has_the_total_of_the_figures_over_time(app_module):
    """Each fleet's list against fleet_yearly's own rule, worked out from Full history's records in the sample."""
    from app.core.state import get_app_data
    store = get_app_data()["data"]["fleet_pages"]
    life_rows = [x for x in read("satellite_lifecycle.json.gz")["records"]]
    checked = 0
    for op in store.operators:
        key = "operator_group_name" if op.launch_only else "current_operator_group_name"
        mine = [x for x in life_rows if x["sat_type_class"] == "P" and x[key] == op.name]
        rows = [r for r in (store.sats(op) if store.has_list(op) else []) if not (r[2] == "Broke up" and r[9] == 1)]
        fresh = {r[0] for r in rows if r[0] in store.past.unseen}
        assert len(rows) - len(fresh) == len(mine), op.name
        checked += bool(mine)
    assert checked > 10

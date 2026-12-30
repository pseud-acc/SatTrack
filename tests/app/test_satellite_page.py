"""The page per object, /satellite/<SATCAT number> (roadmap 5.4, D-062), on the sample data.

Scope: every object in the sample has a page whose facts are in the server's response itself (no JavaScript): name,
kind and status, owner and operator, launch, orbit, physical details, sources and dates, a citation, a title, a
description and a canonical address. Expected values are worked out here from the sample's two datasets with plain
pandas and the standard library, never with the app's helpers. Also: names are escaped (a hostile record), every link
and button leads somewhere, the required credits and the conjunction caution are on every page, anything that is not
a tracked object's number is a 404, and the sitemap lists every page once.
"""
import gzip
import html
import json
import re
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urlsplit

import pandas as pd
import pytest

from _support import APP_DATA_DIR, REPO_ROOT
from app.callbacks.callback_navbar import page_for

SITE = "https://www.sattrackapp.com"
# The five orbit classes' codes (D-067; owner, 30 Nov 2026) and their full names (NASA Earth Observatory), written out
ORBIT_NAMES = {"LEO": "Low Earth orbit", "MEO": "Medium Earth orbit", "GSO": "Geosynchronous orbit",
               "GEO": "Geostationary orbit", "VHEO": "Very high Earth orbit"}
TYPES = {"PAYLOAD": "Payload", "ROCKET BODY": "Rocket body", "DEBRIS": "Debris", "UNKNOWN": "Unknown type"}
CREDITS = ("USSPACECOM via Space-Track.org", "GCAT (J. McDowell, planet4589.org), CC BY 4.0",
           "Constellation groups: CelesTrak (Dr T.S. Kelso)",
           "Public element sets must not be used for conjunction (collision) assessment.")


def read(name):
    return json.loads(gzip.decompress((APP_DATA_DIR / name).read_bytes()))


@pytest.fixture(scope="module")
def objects():
    return pd.DataFrame.from_records(read("objects.json.gz")["records"]).set_index("satcat_id", drop=False)


@pytest.fixture(scope="module")
def details():
    return pd.DataFrame.from_records(read("object_detail.json.gz")["records"]).set_index("satcat_id", drop=False)


class Page(HTMLParser):
    """The response as a browser without JavaScript reads it: the text of each element with an id, every link,
    button and script, the head's title and metas, and each section's term -> value pairs."""

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.by_id, self.links, self.buttons, self.scripts, self.meta, self.sheets = {}, [], [], [], {}, []
        self.title, self.canonical, self.h1 = "", None, ""
        self.terms = {}            # {section id: {term: value text}}
        self._open, self._section, self._term, self._in = [], None, None, None
        self.text = []
        self.feed(text)
        self.visible = " ".join(" ".join(self.text).split())

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            self.meta[a.get("name") or a.get("property") or a.get("charset") and "charset"] = a.get("content")
        elif tag == "link" and a.get("rel") == "canonical":
            self.canonical = a["href"]
        elif tag == "link" and a.get("rel") == "stylesheet":
            self.sheets.append(a["href"])
        elif tag == "a":
            self.links.append(a)
        elif tag == "button":
            self.buttons.append(a)
        elif tag == "script":
            self.scripts.append(a)
        if tag == "section":
            self._section = a.get("id")
        if tag == "dt":
            self._term = ""
        if tag == "dd" and self._section:
            self.terms.setdefault(self._section, {})[self._term.strip()] = ""
        if tag not in ("meta", "link", "br"):
            self._open.append((tag, a.get("id")))
            if a.get("id"):
                self.by_id[a["id"]] = ""
        self._in = tag

    def handle_endtag(self, tag):
        while self._open and self._open.pop()[0] != tag:
            pass
        if tag == "section":
            self._section = None

    def handle_data(self, data):
        tags = [t for t, _ in self._open]
        if "title" in tags:
            self.title += data
            return
        if "script" in tags or "head" in tags:
            return
        self.text.append(data)
        if "h1" in tags:
            self.h1 += data
        for _, ident in self._open:
            if ident:
                self.by_id[ident] += data
        if tags and tags[-1] == "dt" or "dt" in tags:
            self._term += data
        elif "dd" in tags and self._section:
            self.terms[self._section][self._term.strip()] += data


_PAGES = {}


def get(client, satcat_id):
    """The object's page as served, parsed; each is fetched once for the whole module."""
    if satcat_id not in _PAGES:
        response = client.get(f"/satellite/{satcat_id}")
        assert response.status_code == 200, satcat_id
        assert response.mimetype == "text/html"
        _PAGES[satcat_id] = Page(response.get_data(as_text=True))
    return _PAGES[satcat_id]


def shown_name(row):
    if row["object_name"] == "TBA - TO BE ASSIGNED":
        return f"Not yet named ({row['object_id']})"
    return row["object_name"]


def date_words(iso, precision):
    """A GCAT date in words at its precision, written here with datetime (the sample has these precisions only)."""
    when = datetime.fromisoformat(iso)
    day = f"{when.day} {when.strftime('%b')} {when.year}"
    text = {"second": f"{day}, {when:%H:%M} UTC", "minute": f"{day}, {when:%H:%M} UTC", "day": day,
            "month": f"{when.strftime('%b')} {when.year}", "year": str(when.year),
            "quarter": f"Q{(when.month + 2) // 3} {when.year}"}[precision.rstrip("?")]
    return f"about {text}" if precision.endswith("?") else text


# ---- every object has a page, readable without JavaScript ----------------------------------------------------------

def test_every_object_has_a_page_with_its_name_number_title_and_address(client, objects):
    for sid, row in objects.iterrows():
        page = get(client, sid)
        name = shown_name(row)
        assert page.h1 == name, sid
        assert page.title == f"{name} (SATCAT {sid}) · SatTrack", sid
        assert page.canonical == f"{SITE}/satellite/{sid}", sid
        assert page.meta["description"].startswith(f"{name} (SATCAT {sid}"), sid
        assert "USSPACECOM via Space-Track.org" in page.meta["description"], sid
        assert page.meta["og:url"] == page.canonical and page.meta["og:title"] == page.title, sid
        assert "robots" not in page.meta, sid
        assert page.terms["sat-sec-identity"]["SATCAT number"] == str(sid), sid
        assert page.terms["sat-sec-identity"]["Type"].startswith(TYPES[row["object_type"]]), sid


def test_kind_and_status_under_the_name(client, objects, details):
    for sid, row in objects.iterrows():
        desc = get(client, sid).by_id["sat-desc"]
        if row["object_type"] == "PAYLOAD":
            assert desc.startswith(f"{row['operational_status']} satellite"), sid
            for label in row["mission_category_labels"][:1]:
                assert f" · {label}" in desc, sid
        else:
            assert desc.startswith(TYPES[row["object_type"]]), sid
            if pd.notna(row["launch_year"]):
                assert desc.endswith(f"launched {int(row['launch_year'])}"), sid


def test_status_section_gives_operating_and_transmitting_with_gcat_dates(client, objects, details):
    checked = 0
    for sid, det in details.iterrows():
        status = get(client, sid).terms["sat-sec-status"]
        assert status["Status"].startswith(objects.loc[sid, "operational_status"]), sid
        for term, flag, date, precision in (
                ("Operating", "flag_still_operating", "end_operation_date", "end_operation_date_precision"),
                ("Transmitting", "flag_still_transmitting", "end_transmission_date", "end_transmission_date_precision")):
            if pd.isna(det[flag]):
                assert term not in status, sid
            elif det[flag] == 1:
                assert status[term] == "Yes", sid
            elif det[date] and det[precision] not in (None, "current", "unknown"):
                assert status[term] == f"No, since {date_words(det[date], det[precision])}", sid
                checked += 1
            else:
                assert status[term] == "No", sid
    assert checked > 50   # the sample has many ended missions with dates, some uncertain ("about ...")


def test_owner_operator_and_manufacturer(client, objects, details):
    for sid, det in details.iterrows():
        page = get(client, sid)
        orgs = page.terms.get("sat-sec-organisations", {})
        assert orgs.get("Owners") == (", ".join(det["owner_org_names"][:10]) or None) or len(det["owner_org_names"]) > 10, sid
        operator = expected_operator(objects.loc[sid] if sid in objects.index else {}, det)
        assert orgs.get("Operator") == operator, sid
        assert page.terms["sat-headline"].get("Operator") == operator, sid
        assert orgs.get("Manufacturers") == (", ".join(det["manufacturer_org_names"][:10]) or None), sid
        if det["owner_country_codes"]:
            assert orgs["Owner country"] == ", ".join(det["owner_country_codes"]), sid


def expected_operator(rec, det):
    """The Operator line's text, worked out here: today's operator (object_detail's, else the objects record's, else
    the operator at launch), then "Launched by <operator at launch>" when that differs (owner, 24 Dec 2026)."""
    at_launch = det["operator_group_name"] or det["operator_name"] or None
    today = det.get("current_operator_group_name") or rec.get("current_operator_group_name") or at_launch
    return f"{today} Launched by {at_launch}" if today and at_launch and at_launch != today else today


def test_a_satellite_that_changed_hands_shows_todays_operator_then_who_launched_it(client, objects, details):
    """Owner, 24 Dec 2026: the details card shows today's operator, with "Launched by X" underneath only when it
    differs; on the headline and in Organisations, and in the line under the name."""
    moved = details[details["current_operator_group_name"].notna() & details["operator_group_name"].notna()
                    & (details["current_operator_group_name"] != details["operator_group_name"])]
    same = details[details["current_operator_group_name"].notna()
                   & (details["current_operator_group_name"] == details["operator_group_name"])]
    assert len(moved) > 10 and len(same) > 10
    for sid, det in moved.iterrows():
        page = get(client, sid)
        want = f"{det['current_operator_group_name']} Launched by {det['operator_group_name']}"
        assert page.terms["sat-sec-organisations"]["Operator"] == want, sid
        assert page.terms["sat-headline"]["Operator"] == want, sid
    for sid, det in same.head(20).iterrows():
        page = get(client, sid)
        assert page.terms["sat-sec-organisations"]["Operator"] == det["operator_group_name"], sid
        assert "Launched by" not in " ".join(page.text), sid


def test_details_before_todays_operator_fall_back_to_the_objects_file_then_the_one_at_launch():
    """Until the next pipeline run publishes the field, a details record without it takes the objects record's today's
    operator, and with neither, the operator at launch (no "Launched by" line then)."""
    from app.core import satellite_page as sp
    det = {"operator_group_name": "INTELSAT", "operator_name": "Intelsat"}
    assert sp.operator_today({"current_operator_group_name": "Intelsat SA (US)"}, det) == "Intelsat SA (US)"
    assert sp.launched_by({"current_operator_group_name": "Intelsat SA (US)"}, det) == "INTELSAT"
    assert sp.operator_today({}, det) == "INTELSAT" and sp.launched_by({}, det) is None
    assert sp.operator_today({}, {"operator_name": "Old Co"}) == "Old Co"
    assert sp.operator_today({}, None) is None and sp.launched_by({}, None) is None
    assert sp.operator_row({}, det) == ("Operator", "INTELSAT", None, "below")


def test_operator_is_the_grouped_name_and_owners_keep_gcats_names(client, details):
    """D-061: "OneWeb" for GCAT's "One Web (NAA)" on the Operator lines; the Owners line keeps GCAT's own name."""
    grouped = details[details["operator_group_name"].notna() & (details["operator_group_name"] != details["operator_name"])
                      & (details["current_operator_group_name"].isna()
                         | (details["current_operator_group_name"] == details["operator_group_name"]))]
    assert len(grouped) > 0
    for sid, det in grouped.iterrows():
        page = get(client, sid)
        assert page.terms["sat-sec-organisations"]["Operator"] == det["operator_group_name"], sid
        assert page.terms["sat-sec-organisations"]["Owners"].split(", ")[0] == det["owner_org_names"][0], sid
        if det["operator_name"] not in det["owner_org_names"] + det["manufacturer_org_names"] + det["launch_agency_org_names"]:
            assert det["operator_name"] not in page.visible, sid


def test_launch_date_vehicle_site_and_flight(client, details):
    for sid, det in details.iterrows():
        launch = get(client, sid).terms.get("sat-sec-launch", {})
        if det["launch_datetime"] and det["launch_datetime_precision"]:
            assert launch["Date"] == date_words(det["launch_datetime"], det["launch_datetime_precision"]), sid
        else:
            assert "Date" not in launch, sid
        if det["launch_vehicle_type"]:
            assert launch["Vehicle"].startswith(det["launch_vehicle_type"]), sid
        if det["site_name"]:
            assert launch["Site"].startswith(det["site_name"]), sid
            if pd.notna(det["site_latitude"]):
                lat, lon = det["site_latitude"], det["site_longitude"]
                assert launch["Site"].endswith(f"({abs(lat):.2f}°{'N' if lat >= 0 else 'S'}, "
                                               f"{abs(lon):.2f}°{'E' if lon >= 0 else 'W'})"), sid
        if det["flight_id"]:
            assert launch["Flight"] == det["flight_id"], sid


def test_orbit_and_physical_values_with_their_sources(client, objects, details):
    for sid, row in objects.iterrows():
        page = get(client, sid)
        orbit = page.terms["sat-sec-orbit"]
        assert orbit["Orbit class"].startswith(f"{ORBIT_NAMES[row['orbit_class']]} ({row['orbit_class']})"), sid
        # the shape line only when it applies (D-067): eccentricity 0.50 or more, GCAT's MEO/HEO boundary
        elliptical = row["eccentricity"] >= 0.50
        assert orbit.get("Shape", "").startswith("Highly elliptical") == elliptical, sid
        assert page.terms["sat-headline"]["Orbit"].endswith(", highly elliptical") == elliptical, sid
        assert orbit["Period"] == f"{row['orbital_period']:,.1f} min ({1440 / row['orbital_period']:,.1f} orbits a day)", sid
        assert orbit["Inclination"] == f"{row['inclination']:,.2f}°", sid
        epoch = datetime.fromisoformat(row["epoch"])
        assert (f"Source: USSPACECOM via Space-Track.org, elements of {epoch.day} {epoch:%b} {epoch.year}. Public element "
                "sets must not be used for conjunction assessment.") in page.by_id["sat-sec-orbit"], sid
        if sid not in details.index:
            assert "sat-sec-physical" not in page.terms and "sat-sec-organisations" not in page.terms, sid
            assert page.by_id["sat-no-detail"] == "More details aren't available for this object.", sid
            continue
        det = details.loc[sid]
        assert "sat-no-detail" not in page.by_id, sid
        if pd.notna(det["apoapsis"]) and pd.notna(det["periapsis"]):
            assert orbit["Apogee / perigee"] == f"{det['apoapsis']:,.0f} / {det['periapsis']:,.0f} km", sid
        physical = page.terms.get("sat-sec-physical", {})
        if pd.notna(det["mass_kg"]):
            want = f"{det['mass_kg']:,.0f} kg" + (" (estimate, good to about 20%)" if det["flag_mass_estimated"] == 1 else "")
            assert physical["Launch mass"] == want, sid
        else:
            assert "Launch mass" not in physical, sid
        if pd.notna(det["span_m"]):
            assert physical["Span"] == f"{det['span_m']:,.1f} m", sid
        if det["gcat_updated_at"]:
            when = datetime.fromisoformat(det["gcat_updated_at"])
            assert (f"Source: GCAT (J. McDowell, planet4589.org), catalogue of {when.day} {when:%b} {when.year}"
                    in page.by_id["sat-sec-identity"]), sid
        else:
            assert "Source: GCAT" not in page.by_id["sat-sec-identity"], sid


def test_constellation_or_system_with_its_counts(client, objects):
    seen = 0
    for field, label in (("satellite_constellation_name", "Constellation"), ("primary_satellite_system_name", "System")):
        counts = objects.groupby(field).agg(total=("satcat_id", "size"),
                                            active=("operational_status", lambda s: int((s == "Active").sum())))
        for sid, row in objects[objects[field].notna()].iterrows():
            if field == "primary_satellite_system_name" and row["satellite_constellation_name"]:
                continue   # the constellation leads, as on the card; the system is a second line
            total, active = counts.loc[row[field]]
            want = f"One of {total:,} {row[field]} ({active:,} active)" if total > 1 else row[field]
            page = get(client, sid)
            assert page.terms["sat-sec-group"][label] == want, sid
            assert page.terms["sat-headline"][label] == want, sid
            assert "CelesTrak groups (Dr T.S. Kelso)" in page.by_id["sat-sec-group"], sid
            seen += 1
    assert seen > 20
    for sid in objects[objects["satellite_constellation_name"].isna() & objects["primary_satellite_system_name"].isna()].index[:20]:
        assert "sat-sec-group" not in get(client, sid).terms, sid


def test_citation_names_the_sources_their_dates_and_this_page(client, objects, details):
    generated = datetime.fromisoformat(read("objects.json.gz")["generated_at"])
    for sid, row in objects.iterrows():
        cite = get(client, sid).by_id["sat-citation"]
        epoch = datetime.fromisoformat(row["epoch"])
        assert cite.startswith(f"{shown_name(row)} (SATCAT {sid}"), sid
        assert f"Orbital data: USSPACECOM via Space-Track.org, elements of {epoch.day} {epoch:%b} {epoch.year}" in cite, sid
        dated = sid in details.index and bool(details.loc[sid, "gcat_updated_at"])   # GCAT has no record of some
        assert ("details: GCAT (J. McDowell)" in cite) == dated, sid
        assert cite.endswith(f"Via SatTrack, data of {generated.day} {generated:%b} {generated.year}: {SITE}/satellite/{sid}"), sid


def test_every_page_carries_the_credits_and_the_conjunction_caution(client, objects):
    for sid in objects.index:
        credits = get(client, sid).by_id["sat-credits"]
        for line in CREDITS:
            assert line in credits, (sid, line)


def test_wording_avoids_the_words_the_owner_ruled_out(client, objects):
    for sid in objects.index:
        text = get(client, sid).visible.lower()
        for word in ("dead", "defunct", "right now"):
            assert not re.search(rf"\b{word}\b", text), (sid, word)


# ---- links and controls (no dead ones) --------------------------------------------------------------------------------

def test_every_link_leads_somewhere(client, objects):
    for sid in list(objects.index[:40]) + [int(objects.index[-1])]:
        page = get(client, sid)
        # the page's own links; the top bar's (ids nav-*) and the footer's (foot-*, app-version) and "Skip to content" are every page's,
        # checked in tests/app/test_fleet_pages.py, test_top_bar.py and test_accessibility.py
        hrefs = [a.get("href") for a in page.links
                 if not (a.get("id") or "").startswith(("nav-", "foot-")) and a.get("id") != "app-version"
                 and a.get("class") != "st-skip"]
        assert f"/sat_visualisation#v=1&sat={sid}" in hrefs, sid   # into the tracker with this object selected
        for href in hrefs:
            assert href and not href.startswith("#"), (sid, href)
            parts = urlsplit(href)
            assert not parts.netloc, href   # the page's links are all to the app itself
            # /fleets is the Fleets section, written by the server (D-120; tests/app/test_fleet_pages.py)
            # /data/v1/... are the open data addresses ("Get this satellite's data"), answered by the server
            assert parts.path == "/" or (parts.path == "/fleets" and client.get("/fleets").status_code == 200) \
                or (parts.path.startswith("/data") and client.get(parts.path).status_code == 200) \
                or parts.path == f"/satellite/{sid}" \
                or page_for(parts.path) != "home", href
            if parts.fragment:   # into the tracker, or this page's own "Get this satellite's data" box
                assert (parts.path == "/sat_visualisation" and parts.fragment == f"v=1&sat={sid}") or \
                    (parts.path == f"/satellite/{sid}" and parts.fragment == "sat-getdata"), href
    for src in page.sheets + [s["src"] for s in page.scripts if s.get("src", "").startswith("/")]:
        assert client.get(src).status_code == 200, src


def test_every_button_is_wired_by_the_pages_script(client, objects):
    """The page's buttons: the two copy buttons (and the bar's Tools button, D-121, wired by the bar's own script). Each names what it acts on, that element is in
    the page, and the copy buttons stay hidden until the script (which un-hides and wires them) has loaded. Their
    effect in a browser is checked in tests/e2e/test_satellite_page.py."""
    page = get(client, int(objects.index[0]))
    script = (REPO_ROOT / "static" / "pages" / "satellite.js").read_text(encoding="utf-8")
    assert {b["id"] for b in page.buttons if not b["id"].endswith("-more")} - {"nav-tools"} == {
        "sat-copy-link", "sat-copy-cite", "sat-fmt-csv", "sat-fmt-json", "sat-link-copy", "sat-data-cite", "sat-code-copy"}
    own = [b for b in page.buttons if b["id"] != "nav-tools" and not b["id"].endswith("-more")]
    for b in own:
        if b.get("role") == "radio":   # the CSV | JSON switch: its group starts hidden; the script shows and wires it
            assert b["data-fmt"] in ("csv", "json") and '"[data-seg]"' in script
        else:
            assert "hidden" in b and ("data-copy" in b or b["data-copy-from"] in page.by_id)
    assert next(b for b in own if b["id"] == "sat-copy-link")["data-copy"] == f"{SITE}/satellite/{int(objects.index[0])}"
    assert "button[data-copy], button[data-copy-from]" in script and "button.hidden = false" in script


def test_the_analytics_snippet_is_the_app_shells_own(client, app_module, objects):
    """Byte for byte the inline script of run_app.py's page template, so the Content-Security-Policy hash that
    covers the app's pages covers this one, and no other inline script or third party is added."""
    text = client.get(f"/satellite/{int(objects.index[0])}").get_data(as_text=True)
    inline = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", text, flags=re.S)
    shell = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", app_module.app.index_string, flags=re.S)
    assert inline == shell and len(inline) == 1
    from app.core.version import CHANGELOG_URL
    from app.layouts.layout_navbar import FOOTER_LINKS
    bar = {href for _, _, href, new_tab in FOOTER_LINKS if new_tab} | {CHANGELOG_URL}
    outside = [s for s in re.findall(r'(?:src|href)="(https?://[^"]+)"', text) if not s.startswith(SITE) and s not in bar]
    assert outside == re.findall(r'src="(https?://[^"]+)"', app_module.app.index_string)   # the footer's own links aside


# ---- escaping ---------------------------------------------------------------------------------------------------------

HOSTILE = '<script>alert("x")</script><img src=x onerror=alert(1)>\' & "'


def hostile_store():
    """One object whose every text field is hostile, and whose lists hold hostile names."""
    from app.core.satellite_page import DETAIL_FIELDS, OBJECT_FIELDS, PageStore
    doc = read("objects.json.gz")
    rec = dict(next(r for r in doc["records"] if r["satellite_constellation_name"]))
    det = dict(next(r for r in read("object_detail.json.gz")["records"] if r["satcat_id"] == rec["satcat_id"]))
    keep_obj = {"satcat_id", "epoch", "object_type", "orbit_class"}
    keep_det = {"launch_datetime", "launch_datetime_precision", "end_operation_date", "end_operation_date_precision",
                "end_transmission_date", "end_transmission_date_precision", "gcat_updated_at", "end_of_life_code"}
    for record, fields, keep in ((rec, OBJECT_FIELDS, keep_obj), (det, DETAIL_FIELDS, keep_det)):
        for key in fields:
            if key in keep:
                continue
            if isinstance(record[key], str):
                record[key] = HOSTILE
            elif isinstance(record[key], list):
                record[key] = [HOSTILE, HOSTILE]
    assert rec["object_name"] == HOSTILE and det["operator_group_name"] == HOSTILE and det["rcs_size"] == HOSTILE
    doc = dict(doc, records=[rec], attribution=[HOSTILE], caution=HOSTILE)
    return PageStore(doc, [det]), rec["satcat_id"]


def test_names_from_the_data_are_escaped(app_module):
    from app.core.satellite_page import Shell, satellite_response
    store, sid = hostile_store()
    with app_module.server.test_request_context(f"/satellite/{sid}"):
        text = satellite_response(store, Shell(app_module.app), str(sid)).get_data(as_text=True)
    assert "<script>alert" not in text and "<img" not in text and "onerror=alert(1)>" not in text
    assert text.count(html.escape(HOSTILE)) >= 15   # the name, title, description, owners, operator, site, citation ...
    page = Page(text)
    assert page.h1 == HOSTILE and page.title.startswith(HOSTILE)   # shown as text, exactly as written
    assert page.meta["description"].startswith(HOSTILE)
    assert page.terms["sat-sec-organisations"]["Operator"] == HOSTILE
    assert page.terms["sat-sec-launch"]["Site"].startswith(HOSTILE)
    # no element or attribute the page does not write itself: the same tags as an ordinary page
    assert [s.get("src", "inline").split("?")[0] for s in page.scripts] == [
        "inline", "/assets/13_topsearch.js", "/static/pages/satellite.js"]
    assert {b["id"] for b in page.buttons if not b["id"].endswith("-more")} - {"nav-tools"} == {
        "sat-copy-link", "sat-copy-cite", "sat-fmt-csv", "sat-fmt-json", "sat-link-copy", "sat-data-cite", "sat-code-copy"}
    assert all(set(a) <= {"href", "class", "id", "target", "rel", "aria-current", "title", "role", "aria-controls",
                          "aria-expanded", "download", "data-csv", "data-json"} for a in page.links)


# ---- what is not a page ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("ident", ["4", "999999999", "0", "007", "abc", "25544x", "-5", "1234567890", "1.5",
                                   "<script>alert(1)</script>", "%3Cb%3E", "", "12/34"])
def test_anything_but_a_tracked_objects_number_is_a_404(client, objects, ident):
    assert not ident.isdigit() or int(ident) not in objects.index
    response = client.get(f"/satellite/{ident}")
    assert response.status_code == 404
    text = response.get_data(as_text=True)
    page = Page(text)
    assert page.meta["robots"] == "noindex" and page.canonical is None
    assert "<script>alert" not in text and "<b>" not in text
    assert page.h1 == "No tracked object has this SATCAT number"
    assert [a["href"] for a in page.links if a.get("id") == "sat-open-tracker"] == ["/sat_visualisation"]
    assert ident != "" or client.get("/satellite", follow_redirects=True).status_code == 404


def test_a_page_the_browser_already_has_is_not_sent_again(client, objects):
    sid = int(objects.index[0])
    first = client.get(f"/satellite/{sid}")
    assert first.headers["Cache-Control"] == "no-cache"
    again = client.get(f"/satellite/{sid}", headers={"If-None-Match": first.headers["ETag"]})
    assert again.status_code == 304 and again.data == b""
    assert client.get(f"/satellite/{sid}", headers={"If-None-Match": '"other"'}).status_code == 200


# ---- the records -------------------------------------------------------------------------------------------------------

def test_the_store_returns_each_objects_own_record_and_nothing_else(objects, details):
    from app.core.satellite_page import BLOCK, PageStore
    store = PageStore(read("objects.json.gz"), read("object_detail.json.gz")["records"])
    assert len(store) == len(objects) > 2 * BLOCK   # several blocks, so block edges are exercised
    for sid, row in objects.iterrows():
        rec, det = store.get(int(sid))
        assert rec["satcat_id"] == sid and rec["object_name"] == row["object_name"]
        assert (det is not None) == (sid in details.index)
        if det:
            assert det["jcat"] == details.loc[sid, "jcat"]
    ids = set(objects.index)
    for sid in (1, min(ids) - 1, max(ids) + 1, 999999999, *[i + 1 for i in sorted(ids) if i + 1 not in ids][:50]):
        assert store.get(sid) is None, sid


def test_without_the_detail_dataset_the_pages_show_the_objects_fields(app_module, objects):
    from app.core.satellite_page import PageStore, Shell, satellite_response
    store = PageStore(read("objects.json.gz"), None)
    sid = int(objects[objects["object_type"] == "PAYLOAD"].index[0])
    with app_module.server.test_request_context(f"/satellite/{sid}"):
        response = satellite_response(store, Shell(app_module.app), str(sid))
    page = Page(response.get_data(as_text=True))
    assert response.status_code == 200 and page.h1 == shown_name(objects.loc[sid])
    assert set(page.terms) == {"sat-headline", "sat-sec-identity", "sat-sec-orbit"} | (
        {"sat-sec-group"} if objects.loc[sid, "satellite_constellation_name"] or objects.loc[sid, "primary_satellite_system_name"] else set())
    assert page.terms["sat-headline"]["Owner"] == objects.loc[sid, "owner_country"]


@pytest.mark.parametrize("iso, precision, want", [
    ("1998-11-20T06:40:00", "second", "20 Nov 1998, 06:40 UTC"), ("1998-11-20T06:40:00", "minute", "20 Nov 1998, 06:40 UTC"),
    ("1998-11-20T06:40:00", "hour", "20 Nov 1998, 06:40 UTC"), ("1998-11-20", "day", "20 Nov 1998"),
    ("1998-11-20", "centiday", "20 Nov 1998"), ("1998-11-01", "month", "Nov 1998"), ("1998-11-01", "month?", "about Nov 1998"),
    ("1998-10-01", "quarter", "Q4 1998"), ("1998-01-01", "year", "1998"), ("1998-01-01", "year?", "about 1998"),
    ("1998-01-01", "decade", "1990s"), ("1998-01-01", "century", "1900s"), ("1998-01-01", "millennium", "1000s"),
    ("1998-01-01", "current", None), ("1998-01-01", "unknown", None), (None, "day", None), ("1998-01-01", None, None)])
def test_dates_are_never_more_exact_than_gcat_gives(iso, precision, want):
    from app.core.satellite_page import vague_date
    assert vague_date(iso, precision) == want


# ---- sitemap and robots ---------------------------------------------------------------------------------------------

def test_the_sitemap_lists_every_page_once_and_robots_names_it(client, objects):
    response = client.get("/sitemap.xml")
    assert response.status_code == 200 and response.mimetype == "application/xml"
    locs = re.findall(r"<loc>([^<]+)</loc>", response.get_data(as_text=True))
    assert len(locs) == len(set(locs))
    pages = [u for u in locs if "/satellite/" in u]
    assert sorted(pages) == sorted(f"{SITE}/satellite/{sid}" for sid in objects.index)
    others = [u for u in locs if "/satellite/" not in u]
    assert f"{SITE}/" in others and f"{SITE}/sat_visualisation" in others
    for url in others:
        assert url.startswith(SITE)
        path = url[len(SITE):]
        assert path == "/" or path.startswith(("/fleets", "/data")) or path == "/radio" or page_for(path) != "home", url   # server pages (D-120, D-122, D-128)
    robots = client.get("/robots.txt")
    assert robots.status_code == 200 and robots.mimetype == "text/plain"
    assert robots.get_data(as_text=True).splitlines() == [
        "User-agent: *", "Allow: /", "Disallow: /data/v1/*/runs/", "Disallow: /data/v1/*/daily/",
        "Disallow: /data/v1/*/monthly/", f"Sitemap: {SITE}/sitemap.xml"]


def test_the_sitemap_lists_every_page_a_visitor_can_reach_from_the_menus(client):
    """Close passes, both re-entry pages, Orbit changes, Orbit history and the Data section were missing until 2.48.1:
    the list was kept by hand. Every internal address the bar and the search box offer must be listed, and every listed
    page must answer itself: a search engine drops an address that redirects."""
    locs = [u[len(SITE):] for u in re.findall(r"<loc>([^<]+)</loc>", client.get("/sitemap.xml").get_data(as_text=True))]
    pages = [p for p in locs if not p.startswith(("/satellite/", "/fleets/"))]
    for path in ("/events/close-passes", "/events/reentries/soon", "/events/reentries/history", "/events/launches",
                 "/data", "/data/objects", "/data/dictionary/objects", "/data/api", "/data/cite"):
        assert path in pages, path
    from app.layouts.layout_navbar import _page_entries, data_links
    offered = {e["href"] for e in _page_entries()} | {i["href"] for i in data_links()}
    offered = {h.split("#")[0].split("?")[0] for h in offered if h.startswith("/")} - {"/data/dictionary"}   # redirects to a listed page
    assert len(offered) > 15 and offered <= set(pages), sorted(offered - set(pages))
    for path in pages:
        assert client.get(path).status_code == 200, path


def test_the_sitemap_follows_the_pages_the_data_has(client, monkeypatch):
    """Orbit changes (two addresses) and Close passes come and go with their data, without a restart."""
    from app.core.satellite_page import site_paths
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    pages = {k: v for k, v in data["explore_html"].items() if k not in ("orbit-changes", "orbit-history", "close-passes")}
    monkeypatch.setitem(data, "explore_html", pages)
    without = site_paths()
    assert not {"/events/orbit-changes", "/events/orbit-history", "/events/close-passes"} & set(without)
    monkeypatch.setitem(data, "explore_html", {**pages, "orbit-changes": "x", "orbit-history": "x", "close-passes": "x"})
    assert set(site_paths()) - set(without) == {"/events/orbit-changes", "/events/orbit-history", "/events/close-passes"}


def test_get_this_satellites_data_opens_its_addresses_in_place(client, objects):
    """Data section round 5, B: a button under the title (a details element: it opens with no script) holding the
    same sections as the Data pages' panel for one record: Download (CSV | JSON switch, one Download button), Your
    link (one field, one copy button), Cite (one button) and Use in code. Each address answers."""
    sid = int(objects.index[0])
    text = client.get(f"/satellite/{sid}").get_data(as_text=True)
    box = re.search(r'<div class="x-panel x-getbox dt-get" id="sat-getdata".*?(?=<section class="x-panel" id="sat-headline")', text,
                    flags=re.S).group(0)
    row = re.search(r'<div class="x-sat-actions">.*?</div>', text, flags=re.S).group(0)
    # one row of buttons of one kind under the title: the globe filled, the others outline; the box opens under it
    assert re.findall(r'class="(st-btn[^"]*)" id="([a-z-]+)"', row) == [
        ("st-btn st-btn-primary", "sat-open-globe"), ("st-btn", "sat-getdata-open"), ("st-btn", "sat-copy-link")]
    assert re.search(r'id="sat-copy-link" data-copy="[^"]+/satellite/\d+" hidden>Copy page link</button>', row)   # the page's address
    assert (f'id="sat-getdata-open" href="/satellite/{sid}#sat-getdata" role="button" aria-controls="sat-getdata" '
            'aria-expanded="false">Get this satellite&#x27;s data</a>') in row
    assert text.index('id="sat-name"') < text.index('class="x-sat-actions"') < text.index('id="sat-getdata"') \
        < text.index('id="sat-headline"')
    assert re.findall(r'<h3 id="sat-g-[a-z]+">([^<]+)</h3>', box) == ["Download", "Your link", "Cite"]
    csv_url, json_url = f"{SITE}/data/v1/objects/{sid}.csv", f"{SITE}/data/v1/objects/{sid}.json"
    assert (f'id="sat-data-dl" href="/data/v1/objects/{sid}.csv" data-csv="/data/v1/objects/{sid}.csv" '
            f'data-json="/data/v1/objects/{sid}.json" download>Download</a>') in box
    assert f'id="sat-link" type="text" readonly value="{csv_url}"' in box and f'data-json="{json_url}"' in box
    assert box.count('class="dt-btn dt-main"') == 1 and 'id="sat-code-box"' in box
    assert 'id="sat-data-cite" data-copy="' in box and 'href="/data/api"' in box
    for url in (csv_url, json_url):
        resp = client.get(url[len(SITE):])
        assert resp.status_code == 200, url
        resp.close()
    assert "sat-data-day" not in box     # the sample has no dated copies: no link that leads nowhere

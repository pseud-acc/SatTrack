"""Past launches (D-143): app/core/launch_history.py, launch_pages.py, and the addresses, titles and sitemap entries of their pages.

Data: tests/app_data/launches_past.json.gz (every launch that didn't fully succeed since 1957, every launch from 2022, and a few older ones)
and satellite_lifecycle.json.gz (434 objects). Expected figures are worked out here with plain Python from those files, never with the
pages' own helpers:

- every launch in the file has a page, a list entry and a sitemap entry, once; an address that names no launch is a 404;
- the totals count launches that set off for orbit or beyond, and leave out those lost or stopped before lift-off;
- a launch's objects are the catalogue's, with what became of each; debris is counted, not listed;
- without the catalogue, without the new columns, or without past launches at all, the pages say less and never break;
- old addresses still lead somewhere, and the words a visitor reads name no internal tables, decisions or empty values.
"""
import gzip
import json
import re
from datetime import datetime

import pytest

from _support import APP_DATA_DIR

AT = datetime(2026, 12, 23, 18, 0)
NEW = ("launch_pad", "launch_agency_full_name", "launch_agency_state_code", "launch_agency_state_name", "launch_orbit_inclination_deg", "launch_orbit_apogee_km",
       "objects_catalogued_elsewhere")


def doc(name):
    return json.loads(gzip.decompress((APP_DATA_DIR / f"{name}.json.gz").read_bytes()))


PAST, OBJECTS = doc("launches_past"), doc("satellite_lifecycle")


def packed(d, records=None):
    return gzip.compress(json.dumps({**d, "records": d["records"] if records is None else records}, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def load(past=None, objects=OBJECTS):
    from app.core.launch_history import load as read
    return read(packed(PAST, past), packed(objects) if objects else None, "2026-12-23T17:40:00+00:00", quality=1)


@pytest.fixture(scope="module")
def held():
    return load()


@pytest.fixture(autouse=True)
def no_config(monkeypatch):
    import app.core.viewer as viewer
    monkeypatch.setattr(viewer, "launch_history_config", lambda every: {"globe": None, "list": "/data/launch_list.json", "names": "/data/launch_names.json"} if every else {"globe": None})


def page(h, slug, records=None, fallen=None):
    from app.core.launch_pages import fragment
    return fragment(slug, h, "", records, fallen, AT)


def words(markup):
    markup = re.sub(r"<(script|svg)\b.*?</\1>", " ", markup, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", markup)).replace("\u00a0", " ")


def slug(tag):
    return tag.lower().replace(" ", "-")


# ---- every launch, once --------------------------------------------------------------------------------------------------

def test_every_launch_has_a_page_and_the_totals_leave_out_those_that_never_left(held):
    tags = [r["launch_tag"] for r in PAST["records"]]
    left = [r for r in PAST["records"] if r["launch_outcome"] not in ("Pad explosion", "Pad abort")]
    assert sorted(held.slugs()) == sorted(slug(t) for t in tags) and len(set(held.slugs())) == held.count == len(tags)
    assert held.flights == len(left) < held.count
    assert sum(held.rocket_flights.values()) == held.flights
    for bad in ("1958-zzz", "nope", "", "2024-f999", "1958 BET"):
        assert held.get(bad) is None, bad


def test_every_page_can_be_drawn_and_says_nothing_empty(held):
    from app.core import launch_pages
    for s in held.slugs():
        said = words(page(held, s))
        assert not re.search(r"\b(nan|NaN|undefined|null|inf)\b|\bNone\b(?! (of|still|is|has|works|was)\b)", said), (s, said[:300])
        assert not re.search(r"D-\d{3}|dbt|fct__|launches_past|satellite_lifecycle|GCAT category", said), s
        title, description, heading, text = launch_pages.words(held, s, AT)
        assert title.endswith(" · SatTrack") and heading and "<" not in title + description + heading + "".join(text), s


def test_the_list_file_holds_every_launch_in_date_order(client):
    d = client.get("/data/launch_list.json").get_json()
    at = {f: i for i, f in enumerate(d["fields"])}
    assert sorted(r[at["tag"]] for r in d["records"]) == sorted(r["launch_tag"] for r in PAST["records"])
    dates = [r[at["date"]] for r in d["records"]]
    assert dates == sorted(dates)
    for name, many in d["lists"].items():
        held_ = [r[at[name]] for r in d["records"] if r[at[name]] is not None]
        assert held_ and all(0 <= i < len(many) for i in held_), name
    names = client.get("/data/launch_names.json").get_json()["names"]
    assert set(names) <= {r["launch_tag"] for r in PAST["records"]} and any("|" in v for v in names.values())


# ---- one launch -----------------------------------------------------------------------------------------------------------

def test_a_page_lists_the_catalogues_objects_and_what_became_of_each(held):
    of = [r for r in OBJECTS["records"] if (r["cospar_id"] or "").startswith("1958 BET ")]
    said = words(page(held, "1958-bet"))
    for r in of:
        assert r["gcat_name"] in said and f"No. {r['satcat_id']}" in said
    assert "went up on 17 March 1958" in said and "Cape Canaveral" in said and "still in orbit" in said
    assert "The oldest satellite still in orbit" in said


def test_debris_is_counted_and_not_listed(held):
    of = [r for r in OBJECTS["records"] if (r["cospar_id"] or "").startswith("1961 OMI ")]
    debris = [r for r in of if r["sat_type_class"] == "D"]
    assert debris, "the sample has the break-up of Ablestar"
    markup = page(held, "1961-omi")
    said = words(markup)
    up = sum(r["flag_earth_orbit"] for r in debris)
    assert re.search(rf"Another {len(debris)} pieces? of debris", said) and (f"{up} of them" in said or up in (0, 1))
    assert all(r["gcat_name"] not in said or r["gcat_name"] in {x["gcat_name"] for x in of if x["sat_type_class"] != "D"} for r in debris)


def test_a_failure_says_why_how_high_and_what_was_lost(held):
    r = next(r for r in PAST["records"] if r["launch_tag"] == "2024-F01")
    said = words(page(held, "2024-f01"))
    assert "lost on 13 March 2024" in said and "Why it failed" in said and "What was lost" in said and "How far it got" in said
    assert (r["launch_failure_meaning"] or "Accidental destruct")[:20].lower() in said.lower()
    assert "tracker" not in said.split("Copy a link")[0].lower()   # nothing of it is up there to see


def test_objects_link_to_a_page_that_exists_or_to_none(held):
    from app.core.launch_history import launch_of
    ids = [r["satcat_id"] for r in OBJECTS["records"] if launch_of(r["cospar_id"]) == "1958 BET"]

    class Store:
        def several(self, wanted):
            return {i: {"mean_motion": 10.8, "eccentricity": .18, "inclination": 34.2, "ra_of_asc_node": 1.0, "arg_of_pericenter": 2.0, "mean_anomaly": 3.0,
                        "epoch": "2026-12-20T00:00:00"} for i in wanted if i == ids[0]}
    markup = page(held, "1958-bet", records=Store(), fallen={ids[1]})
    assert f'href="/satellite/{ids[0]}"' in markup and f'href="/re-entries/{ids[1]}"' in markup
    assert f"sat={ids[0]}" in markup and 'id="lv-tracker"' in markup
    alone = page(held, "1958-bet")
    assert "/satellite/" not in alone and "/re-entries/" not in alone.split('id="lv-objects"')[1] and 'id="lv-tracker"' not in alone


def test_a_name_from_the_data_cannot_write_markup():
    bad = "<img src=x onerror=alert(1)>"
    h = load([dict(r, launch_mission_name=bad, launch_flight_name=bad, launch_notes=bad, launch_pad=bad) if r["launch_tag"] == "2024-F01" else r for r in PAST["records"]])
    markup = page(h, "2024-f01")
    assert "<img" not in markup and "&lt;img" in markup


# ---- less data --------------------------------------------------------------------------------------------------------------

def test_without_the_catalogue_the_pages_say_what_flew_and_not_what_became_of_it():
    h = load(objects=None)
    assert h.count == len(PAST["records"]) and not h.has_objects
    said = words(page(h, "1958-bet"))
    assert "catalogue isn’t available right now" in said and "17 March 1958" in said


def test_before_the_pipeline_publishes_the_new_columns_there_are_no_paths_and_no_dead_button():
    h = load([{k: v for k, v in r.items() if k not in NEW} for r in PAST["records"]])
    assert h.count == len(PAST["records"]) and not h.has_paths
    assert 'id="lv-lift"' not in page(h, "1958-bet") and 'id="lv-lift"' in page(load(), "1958-bet")
    every = page(h, "every")
    assert re.search(r'for="lv-pick-by" hidden', every) and not re.search(r'for="lv-pick-by" hidden', page(load(), "every"))


def test_without_past_launches_every_launch_says_so_and_nothing_breaks():
    from app.core.launch_pages import fragment, words as said_of
    from app.core.launch_history import load as read
    assert read(None, None, None) is None
    every = fragment("every", None, "<p>chart</p>", None, None, AT)
    assert "isn’t available right now" in words(every) and "lv-view-countries" in every
    assert fragment("1958-bet", None, "", None, None, AT) is None and said_of(None, "1958-bet", AT) is None
    assert fragment("countries", None, "", None, None, AT) is None and "<p>chart</p>" in fragment("countries", None, "<p>chart</p>", None, None, AT)


# ---- addresses, titles and the sitemap ---------------------------------------------------------------------------------------

def test_each_page_answers_with_its_own_title_and_an_unknown_launch_is_not_found(client):
    titles = {}
    for path in ("/launches", "/launches/upcoming", "/launches/every", "/launches/rockets", "/launches/1958-bet", "/launches/2024-f01"):
        r = client.get(path)
        body = r.get_data(as_text=True)
        assert r.status_code == 200, path
        titles[path] = re.search(r"<title>(.*?)</title>", body)[1]
        assert f'<link rel="canonical" href="https://www.sattrackapp.com{path}">' in body and body.count("<h1") == 1, path
    assert len(set(titles.values())) == len(titles) and "Vanguard I" in titles["/launches/1958-bet"] and "failure" in titles["/launches/2024-f01"]
    for path in ("/launches/1958-zzz", "/launches/nope", "/launches/1958-bet/more", "/explore/fragment/launches/1958-zzz"):
        assert client.get(path).status_code == 404, path
    for part in ("every", "countries", "1958-bet"):
        assert client.get(f"/explore/fragment/launches/{part}").status_code == 200, part


def test_the_sitemap_lists_every_launch_once_within_its_limit(client):
    urls = re.findall(r"<loc>(.*?)</loc>", client.get("/sitemap.xml").get_data(as_text=True))
    mine = [u.rsplit("/", 1)[1] for u in urls if re.search(r"/launches/\d{4}-", u)]
    assert sorted(mine) == sorted(slug(r["launch_tag"]) for r in PAST["records"])
    assert len(urls) == len(set(urls)) < 50_000
    for path in ("/launches", "/launches/upcoming", "/launches/every", "/launches/rockets", "/launches/left-in-orbit"):
        assert f"https://www.sattrackapp.com{path}" in urls, path


def test_the_old_addresses_still_lead_somewhere(client):
    r = client.get("/explore/launches?view=over-time")   # Launches' Over time tab, once under History (D-143)
    assert r.status_code == 301 and r.headers["Location"].endswith("/launches/every?view=countries")
    assert client.get("/launches/left-in-orbit?view=over-time").status_code == 200   # the new address is never redirected
    assert client.get("/launches/left-in-orbit").status_code == 200
    from app.callbacks.callback_navbar import page_for, section_for
    for path in ("/launches/upcoming", "/launches/every", "/launches/rockets", "/launches/1958-bet"):
        assert page_for(path) == "events" and section_for(path) == "launches", path


def test_the_router_draws_each_address(client, callbacks):
    from app.layouts.layout_pages import create_events_layout
    drawn = {key: json.dumps(create_events_layout(key, q).to_plotly_json(), default=lambda c: c.to_plotly_json()) for key, q in
             (("launches/upcoming", None), ("launches/rockets", None), ("launches/every", ""), ("launches/every#c", ""), ("launches/1958-bet", None))}
    assert "launches-next" in drawn["launches/upcoming"] and "launches-reliability" not in drawn["launches/upcoming"]
    assert "launches-reliability" in drawn["launches/rockets"] and "launches-next" not in drawn["launches/rockets"]
    assert "/explore/fragment/launches/every" in drawn["launches/every"] and "/explore/fragment/launches/1958-bet" in drawn["launches/1958-bet"]
    countries = json.dumps(create_events_layout("launches/every", "?view=countries").to_plotly_json(), default=lambda c: c.to_plotly_json())
    assert "/explore/fragment/launches/countries" in countries

"""Events > Close passes (design round 19): the page, its route, its menu entry and the dataset behind it.

The sample's close_passes dataset (tests/app_data/close_passes.json.*) is read directly (gzip + json), never through the
app, for the expected figures.
"""
import gzip
import json
import re

from _support import APP_DATA_DIR

SCHEMA = json.loads((APP_DATA_DIR.parents[1] / "app" / "contracts" / "close_passes.schema.json").read_text("utf-8"))


def doc():
    return json.loads(gzip.decompress((APP_DATA_DIR / "close_passes.json.gz").read_bytes()))


def test_the_sample_dataset_meets_its_contract():
    import jsonschema
    jsonschema.validate(doc(), SCHEMA)


def test_the_sample_has_every_pair_group():
    """The page's three sections (satellite x satellite, satellite x debris, debris x debris) all have rows to show, so
    the browser tests of each section never pass on an empty one (moved from tests/e2e/test_close_passes.py, 31 Dec 2026)."""
    groups = set()
    for r in doc()["records"]:
        kinds = ["sat" if (o["object_type"] or "").upper() == "PAYLOAD" else "deb" for o in (r["a"], r["b"])]
        groups.add("-".join(sorted(kinds, key=lambda k: k != "sat")))
    assert groups == {"sat-sat", "sat-deb", "deb-deb"}


def test_every_stored_relative_speed_agrees_with_the_state_vectors():
    """relative_speed_km_s is |v_a - v_b| at the closest moment, worked out here with numpy from each record's own
    velocity vectors, for every record (the browser test checks the six rows it opens, and what the card shows)."""
    import numpy as np
    for r in doc()["records"]:
        want = float(np.linalg.norm(np.array(r["a"]["velocity_ecef_km_s"]) - np.array(r["b"]["velocity_ecef_km_s"])))
        assert abs(r["relative_speed_km_s"] - want) <= 0.002, (r["closest_utc"], r["relative_speed_km_s"], want)


def test_the_page_is_served_with_the_cesium_address_and_the_land(client):
    r = client.get("/explore/fragment/close-passes")
    assert r.status_code == 200
    text = r.get_data(as_text=True)
    assert 'data-cesium=""' not in text and re.search(r'data-cesium="/static/vendor/[^"]+/"', text)
    land = json.loads(re.search(r'<script type="application/json" id="cp-land">(.*?)</script>', text, re.S).group(1))
    assert len(land) > 100 and all(len(ring) >= 4 for poly in land for ring in poly)
    assert '<a href="/events">Events</a> <span>/</span> Close passes' in text


def test_the_page_says_it_is_screening_and_cites_its_sources(client):
    text = client.get("/explore/fragment/close-passes").get_data(as_text=True)
    assert "Screening only, not collision predictions." in text
    assert "must not be used for conjunction (collision) assessment" in text
    assert "USSPACECOM via Space-Track.org" in text and "GCAT (J. McDowell, planet4589.org), CC BY 4.0" in text
    assert "A screen, not a collision forecast." in text and "never gives a chance of a collision" in text
    # visitor text only (owner, 24 Dec 2026): no decision-log lines, decision numbers or internal table versions
    assert "Decided (owner" not in text and "Error table:" not in text and not re.search(r"\bD-\d{3}\b", text)
    # the sources sit behind an ⓘ (shown by the page script), not as a visible line
    assert 'class="x-cp-info" id="cp-src-info"' in text and 'class="x-srcline"' not in text
    # the range's method, level and NASA's published figure (D-099), and the table it came from
    assert "68% level" in text and "not a chance of a collision" in text
    assert "NASA's Conjunction Assessment Handbook gives 600 m to 3 km" in text
    d = doc()
    assert d["error_table"] not in text
    assert f"{len(d['records']):,} close passes in one hour" in text   # the sample's window is an hour


def test_the_notes_above_the_picture_give_figures_worked_out_from_the_dataset(client):
    """Why it matters, how we find them, how sure we are (owner's pick, 28 Dec 2026): each figure against the dataset."""
    text = client.get("/explore/fragment/close-passes").get_data(as_text=True)
    d = doc()
    assert text.index('id="cp-fr"') < text.index('id="cp-ev"')          # they frame the picture, so they come first
    for title in ("Why it matters", "How we find them", "How sure we are"):
        assert f">{title}</button>" in text
    assert f"<b>{d['objects_screened']:,}</b> objects in low orbit" in text
    working = lambda o: o["object_type"] == "PAYLOAD" and o["operational_status"] == "Active"
    known = lambda o: o["object_type"] in ("PAYLOAD", "ROCKET BODY", "DEBRIS")
    nobody = sum(1 for r in d["records"] if not working(r["a"]) and not working(r["b"]) and known(r["a"]) and known(r["b"]))
    assert f"In <b>{nobody:,}</b> of them" in text
    wreck = [r for r in d["records"] if any(o["object_name"] in ("FENGYUN 1C DEB", "COSMOS 2251 DEB", "IRIDIUM 33 DEB") for o in (r["a"], r["b"]))]
    assert (f"Show those {len(wreck):,} passes" in text) == bool(wreck)


def test_the_pieces_still_in_orbit_are_counted_from_the_catalogue():
    from app.core.close_passes import page, wreck_counts
    up = wreck_counts([{"object_name": "FENGYUN 1C DEB"}] * 3 + [{"object_name": "IRIDIUM 33 DEB"}, {"object_name": "ISS (ZARYA)"}])
    assert up == {"FENGYUN 1C DEB": 3, "COSMOS 2251 DEB": 0, "IRIDIUM 33 DEB": 1}
    text = page(doc(), wrecks=up)
    assert "<b>1</b> pieces are still up there" in text and "left <b>3</b> more" in text
    assert "still up there" not in page(doc())                          # no count given when it is not known


def test_the_dataset_is_served(client):
    r = client.get("/data/close_passes.json", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and r.headers["Content-Encoding"] == "gzip"
    assert json.loads(gzip.decompress(r.data))["count"] == len(doc()["records"])


def test_the_page_route_and_the_events_menu(client):
    from app.callbacks.callback_navbar import section_for
    from app.layouts.layout_navbar import close_pass_links
    assert section_for("/events/close-passes") == "events"
    assert close_pass_links() == [("events-close-passes", "Close passes", "/events/close-passes")]
    from app.layouts.layout_pages import create_explore_layout
    page = create_explore_layout("close-passes")
    assert page.id == "page-explore-close-passes" and getattr(page, "data-st-fragment") == "/explore/fragment/close-passes"


def test_without_passes_there_is_no_page():
    from app.core.close_passes import page
    assert page(None) is None
    assert page({"dataset": "close_passes", "records": []}) is None
    assert page({"dataset": "objects", "records": [{}]}) is None


def test_the_land_outline_comes_from_the_world_file():
    from app.core.close_passes import land_rings
    topo = {"transform": {"scale": [1, 1], "translate": [0, 0]}, "arcs": [[[0, 0], [10, 0], [0, 10], [-10, 0], [0, -10]]],
            "objects": {"countries": {"geometries": [{"type": "Polygon", "arcs": [[0]]}]}}}
    assert land_rings(topo) == [[[[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]]]


def test_the_page_names_the_orbit_classes_and_explains_the_speeds(client):
    text = client.get("/explore/fragment/close-passes").get_data(as_text=True)
    orbits = json.loads(re.search(r'<script type="application/json" id="cp-orbits">(.*?)</script>', text, re.S).group(1))
    assert orbits["names"] == {"LEO": "Low Earth orbit", "MEO": "Medium Earth orbit", "GSO": "Geosynchronous orbit",
                               "GEO": "Geostationary orbit", "VHEO": "Very high Earth orbit"}
    assert orbits["old"] == {"HEO": "VHEO"}
    assert "Speeds and orbits." in text and "“Passing at”" in text


def test_every_object_in_the_sample_has_an_orbit_class_key():
    for r in doc()["records"]:
        for o in (r["a"], r["b"]):
            assert "orbit_class" in o and o["orbit_class"] in (None, "LEO", "MEO", "GSO", "GEO", "VHEO", "HEO")


def test_every_pass_in_the_sample_carries_its_68_percent_range_or_none():
    d = doc()
    assert d["error_table"]
    for r in d["records"]:
        lo, hi = r["distance_min_p68_km"], r["distance_max_p68_km"]
        assert (lo is None) == (hi is None)
        if lo is not None:
            assert 0 <= lo <= r["miss_km"] <= hi        # the predicted distance sits inside its own range
        for o in (r["a"], r["b"]):
            assert ("error_p50_km" in o) and ("error_p95_km" in o)
            if o["error_p50_km"] is not None:
                assert 0 <= o["error_p50_km"] <= o["error_p95_km"]

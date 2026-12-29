"""Re-entries in numbers, over land or sea (look refresh, owner's pick B3, 13 Dec 2026): the figures on the page are
counted from the data.

Expected values are worked out here with independent code: the sample's reentries_recent dataset read with pandas,
and a land test of its own (the world atlas's merged "land" object, decoded here from the TopoJSON and tested with
an even-odd ray cast), not the app's Land class, which reads the "countries" object. The sea's share of the Earth's
surface is checked against the published figure (about 71%).
"""
import json
import math
import re

import pandas as pd
import pytest

from _support import REPO_ROOT
from tests.app.test_explore_reentries import records

TOPO = REPO_ROOT / "app" / "core" / "data" / "world_110m.json"


def land_rings():
    topo = json.loads(TOPO.read_text(encoding="utf-8"))
    (sx, sy), (tx, ty) = topo["transform"]["scale"], topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in arc:
            x, y = x + dx, y + dy
            pts.append((x * sx + tx, y * sy + ty))
        arcs.append(pts)
    rings = []
    for g in topo["objects"]["land"]["geometries"]:
        for poly in ([g["arcs"]] if g["type"] == "Polygon" else g["arcs"]):
            for ring in poly:
                pts = []
                for i in ring:
                    pts += arcs[i] if i >= 0 else arcs[~i][::-1]
                if min(p[1] for p in pts) > -80:   # not Antarctica, whose ring runs round the pole
                    # a ring across the antimeridian is made continuous: no step between points of more than 180 degrees
                    out, shift = [pts[0]], 0.0
                    for (x0, _), (x1, y1) in zip(pts, pts[1:]):
                        shift += -360 if x1 - x0 > 180 else 360 if x0 - x1 > 180 else 0
                        out.append((x1 + shift, y1))
                    pts = out
                rings.append(pts)
    return rings


RINGS = [(ring, min(x for x, _ in ring), max(x for x, _ in ring), min(y for _, y in ring), max(y for _, y in ring))
         for ring in land_rings()]


def inside(x, y, ring):
    hit = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def on_land(lon, lat):
    """Even-odd over every ring (holes included), with the longitude as given and moved a turn either way (rings made
    continuous across the antimeridian reach past 180 or -180)."""
    return any(sum(inside(x, lat, r) for r, x0, x1, y0, y1 in RINGS if x0 <= x <= x1 and y0 <= lat <= y1) % 2
               for x in (lon, lon + 360, lon - 360))


@pytest.fixture(scope="module")
def placed():
    recent = pd.DataFrame(records("reentries_recent"))
    p = recent.dropna(subset=["descent_longitude", "descent_latitude"]).copy()
    p["land"] = [on_land(lon, lat) for lon, lat in zip(p["descent_longitude"], p["descent_latitude"])]
    return recent, p


@pytest.fixture(scope="module")
def page(client):
    r = client.get("/explore/fragment/reentries/overview")
    assert r.status_code == 200
    return r.get_data(as_text=True)


def words(markup):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", markup))


def variant(page, key):
    start = page.index(f'class="x-rx-lsv x-rx-lsv-{key}"')
    return words(page[start:page.index('class="x-legend x-rx-lkey"', start)])


def test_the_share_over_the_sea_is_counted_from_the_places(page, placed):
    recent, p = placed
    sea, n = int((~p["land"]).sum()), len(p)
    text = variant(page, "all")
    assert f"{100 * sea / n:.0f}% of recorded places were over the sea" in text
    assert f"over the sea as recorded ({sea} of {n})" in text
    assert f"GCAT records a place for {n} of the {len(recent):,} objects that came down in the last 12 months" in text


def test_without_the_largest_programme_the_figures_are_recounted(page, placed):
    _, p = placed
    top, k = p["satellite_program_family"].value_counts().idxmax(), p["satellite_program_family"].value_counts().max()
    rest = p[p["satellite_program_family"] != top]
    sea = int((~rest["land"]).sum())
    text = variant(page, "without")
    assert f"of the {len(rest)} places that are not {top} satellites were over the sea" in text
    assert f"over the sea as recorded ({sea} of {len(rest)})" in text
    assert f"Leaving out {top} ({k} of the {len(p)} places)" in text
    # the switch is in both versions and says which one shows
    assert page.count('data-rx-key="ls" data-rx-val="without"') == 2 and 'data-rx-ls="all"' in page


def test_chance_at_their_latitudes_and_the_earths_surface(page, placed):
    """'By chance': the sea's share along each place's circle of latitude, averaged (here every half degree, as the
    page says); 'the Earth's surface': each latitude weighted by its area. The published figure is about 71%."""
    _, p = placed
    along = {}
    for lat in {max(-89.5, min(89.5, round(v))) for v in p["descent_latitude"]}:
        along[lat] = sum(not on_land(-180 + (i + 0.5) / 2, lat) for i in range(720)) / 720
    fair = sum(along[max(-89.5, min(89.5, round(v)))] for v in p["descent_latitude"]) / len(p)
    text = variant(page, "all")
    shown = int(re.search(r"(\d+)% would be sea by chance at the latitudes they came down at", text).group(1))
    assert abs(shown - 100 * fair) <= 1
    earth = int(re.search(r"(\d+)% of the Earth's surface is sea", text).group(1))
    assert 69 <= earth <= 73


def test_the_glow_is_a_picture_not_bars_and_the_method_is_stated(page):
    """No bar chart (owner, 5 Dec 2026): the density is one picture under the coastline, with three level lines; the
    folded panel says how it was measured."""
    assert 'class="x-rx-glow"' in page and "data:image/png;base64," in page
    assert "<rect" not in page.split('class="x-rx-glow"', 1)[1].split("</svg>", 1)[0]
    assert re.search(r'<details class="x-rx-lsure"', page)
    assert "smoothed over about 450 km" in words(page) and "never covers more than 60% of the map" in words(page)

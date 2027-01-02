"""The sea ice on every globe and map (D-155): one picture, where the ice is and isn't, and nobody left out.

The picture is read here with zlib alone, not with the script that made it (vendor/sea_ice.py)."""
import re
import struct
import zlib

import numpy as np
import pytest
from _support import REPO_ROOT

from app.core import viewer

PICTURE = REPO_ROOT / viewer.SEA_ICE.lstrip("/")
VIEWER, NATURAL_EARTH = REPO_ROOT / "static" / "viewer", "Textures/NaturalEarthII"


@pytest.fixture(scope="module")
def clear():
    """How opaque each pixel is (0 to 255), 1024 rows from the North Pole, 2048 columns from 180 W."""
    data, at, parts = PICTURE.read_bytes(), 8, {}
    while at < len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        parts[kind] = parts.get(kind, b"") + data[at + 8:at + 8 + size]
        at += 12 + size
    width, height, depth, colour = struct.unpack(">IIBB", parts[b"IHDR"][:10])
    assert (width, height, depth, colour) == (2048, 1024, 8, 3)        # one byte a pixel, a palette
    assert len(set(re.findall(rb"(?s)...", parts[b"PLTE"]))) == 1       # one white: only how clear it is changes
    raw, rows, last = zlib.decompress(parts[b"IDAT"]), [], [0] * width
    for y in range(height):
        kind, line = raw[y * (width + 1)], list(raw[y * (width + 1) + 1:(y + 1) * (width + 1)])
        for x in range(width if kind else 0):
            a, b, c = line[x - 1] if x else 0, last[x], last[x - 1] if x else 0
            near = min((a, b, c), key=lambda v: abs(a + b - c - v))     # Paeth: the first of a, b, c that is nearest
            line[x] = (line[x] + (0, a, b, (a + b) // 2, near)[kind]) & 255
        rows.append(line)
        last = line
    alpha = np.frombuffer(parts[b"tRNS"].ljust(256, b"\xff"), np.uint8)
    return alpha[np.array(rows)]


def at(clear, lat, lon):
    return int(clear[min(1023, int((90 - lat) / 180 * 1024)), int((lon + 180) / 360 * 2048)])


@pytest.mark.parametrize("where, lat, lon", [
    ("the North Pole", 89.99, 0), ("the Beaufort Sea", 75, -140), ("Hudson Bay", 60, -85), ("the Sea of Okhotsk", 56, 143),
    ("the western Weddell Sea", -72, -50)])
def test_there_is_ice_where_march_has_it(clear, where, lat, lon):
    assert at(clear, lat, lon) > 180, where


@pytest.mark.parametrize("where, lat, lon", [
    ("the Norwegian Sea, open all year", 68, 5), ("the North Atlantic", 45, -40), ("the open Southern Ocean", -60, 90), ("the Equator", 0, 0)])
def test_open_water_stays_open(clear, where, lat, lon):
    assert at(clear, lat, lon) == 0, where


@pytest.mark.parametrize("where, lat, lon", [
    ("Greenland", 72, -40), ("Antarctica", -80, 90), ("Siberia", 65, 110), ("Lake Baikal", 53.5, 108), ("London", 51.5, -0.1)])
def test_land_and_lakes_keep_their_own_picture(clear, where, lat, lon):
    assert at(clear, lat, lon) == 0, where


def test_the_ice_has_a_soft_uneven_edge_and_lets_the_sea_through(clear):
    assert clear.max() == 199                                            # never solid white
    partly = ((clear > 0) & (clear < 199)).sum() / (clear > 0).sum()
    assert partly > 0.15                                                 # a gradual edge, not a cut line
    north = [int((clear[:512, x] > 100).sum()) for x in range(0, 2048, 16)]
    assert max(north) - min(north) > 100                                 # no circle: how much of it each line of longitude crosses differs by over 17 degrees


def test_the_picture_is_small_and_served(client):
    assert PICTURE.stat().st_size < 60_000
    answer = client.get(viewer.SEA_ICE)
    assert answer.status_code == 200 and answer.mimetype == "image/png"


def test_every_globe_and_map_draws_the_one_picture():
    """A globe added without the ice fails here."""
    texts = {p.name: p.read_text(encoding="utf-8") for p in [*VIEWER.glob("*.js"), *(REPO_ROOT / "static" / "passes").glob("*.js")]}
    assert [n for n, t in texts.items() if "sea-ice" in t] == ["globe_look.js"]                     # its address is written once
    cesium = {n for n, t in texts.items() if "CesiumWidget(" in t and NATURAL_EARTH in t}
    assert cesium == {"viewer.js", "close_passes.js", "orbit_changes.js", "reentry_globe.js"}
    for name in cesium:
        assert re.search(r"\baddSeaIce\((C|Cesium), scene", texts[name]), name
    own = {n: re.findall(r"new StoryGlobe\((.*)", t) for n, t in texts.items() if "new StoryGlobe(" in t}
    assert set(own) == {"home_stories.js", "satellite_uses.js", "fleets_entry.js", "fleet_profile.js", "launches_page.js", "in_orbit.js", "tracker_entry.js"}
    for name, calls in own.items():
        assert all(re.search(r"\bice: [\w.]+\.ice\b", c) for c in calls), name
    assert "...config.globe" in texts["launch_history.js"]                                          # takes every picture it is handed
    assert "S.cfg.ice" in texts["passes.js"]


def test_the_pages_are_handed_it(monkeypatch):
    manifest = {"packages": [{"name": "cesium", "dest": "c"}, {"name": "satellite.js", "dest": "s"}]}
    monkeypatch.setattr(viewer, "viewer_state", lambda: {"available": True, "manifest": manifest})
    assert viewer.home_globe_config(manifest)["ice"] == viewer.launches_globe_config(manifest)["ice"] == viewer.SEA_ICE
    assert viewer.profile_globe_config()["ice"] == viewer.launch_history_config(False)["globe"]["ice"] == viewer.SEA_ICE
    assert viewer.passes_config(manifest)["ice"] == viewer.SEA_ICE and viewer.SEA_ICE in viewer.home_picture_preload_urls(manifest)


def test_the_credit_says_which_ice_it_is():
    from app.core.sources import GIBS_ACKNOWLEDGEMENT, REGISTER, SEA_ICE_CITATION
    [card] = [e for e in REGISTER if e["id"] == "sources-sea-ice"]
    assert "typical March, not today's ice" in card["text"]
    notices = (REPO_ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    for words in (SEA_ICE_CITATION, GIBS_ACKNOWLEDGEMENT):
        assert words in card["more"][1] and words in notices

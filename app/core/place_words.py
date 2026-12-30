"""A place on the Earth in plain words from its coordinates, and whether it is sea (D-138, the re-entry pages).

"Brazil", "the Indian Ocean": the country whose outline the point is inside, else the ocean by its longitude and latitude. The
outline is the one the maps draw (app/core/data/world_110m.json: Natural Earth 1:110m, public domain), so small islands and
bays are missing and a point near a coast may be named for the wrong side of it. The pages always show the coordinates too.
"""
import json
from functools import lru_cache
from pathlib import Path

import numpy as np

TOPO = Path(__file__).parent / "data" / "world_110m.json"
# the outline's shortened names written out, and the ones English gives an article
FULL = {"United States of America": "the United States", "Dem. Rep. Congo": "DR Congo", "Central African Rep.": "the Central African Republic",
        "Dominican Rep.": "the Dominican Republic", "Eq. Guinea": "Equatorial Guinea", "Bosnia and Herz.": "Bosnia and Herzegovina",
        "Fr. S. Antarctic Lands": "the French Southern Lands", "Falkland Is.": "the Falkland Islands", "Solomon Is.": "the Solomon Islands",
        "S. Sudan": "South Sudan", "W. Sahara": "Western Sahara", "United Kingdom": "the UK", "Netherlands": "the Netherlands",
        "Philippines": "the Philippines", "Bahamas": "the Bahamas", "Gambia": "the Gambia", "United Arab Emirates": "the United Arab Emirates"}


@lru_cache(maxsize=1)
def _countries():
    """[(name, rings, bounding box)], each ring a list of (lon, lat), the first ring the outside."""
    topo = json.loads(TOPO.read_text(encoding="utf-8"))
    (sx, sy), (tx, ty) = topo["transform"]["scale"], topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0
        points = []
        for dx, dy in arc:
            x, y = x + dx, y + dy
            points.append((x * sx + tx, y * sy + ty))
        arcs.append(points)
    out = []
    for g in topo["objects"]["countries"]["geometries"]:
        for poly in ([g["arcs"]] if g["type"] == "Polygon" else g.get("arcs", [])):
            rings = []
            for ring in poly:
                points = []
                for i in ring:
                    piece = arcs[i] if i >= 0 else arcs[~i][::-1]
                    points.extend(piece[1:] if points else piece)
                rings.append(points)
            xs, ys = [p[0] for p in rings[0]], [p[1] for p in rings[0]]
            out.append((g["properties"]["name"], rings, (min(xs), min(ys), max(xs), max(ys))))
    return out


def _inside(x, y, ring):
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


@lru_cache(maxsize=8192)
def place(lat, lon):
    """The country or the ocean at a point, as it reads after "over": "Brazil", "the Indian Ocean"."""
    for name, rings, (west, south, east, north) in _countries():
        if (west <= lon <= east and south <= lat <= north and _inside(lon, lat, rings[0])
                and not any(_inside(lon, lat, hole) for hole in rings[1:])):
            return FULL.get(name, name)
    return "the " + _sea(lat, lon)


def _sea(lat, lon):
    if lat < -60:
        return "Southern Ocean"
    if lat > 66:
        return "Arctic Ocean"
    if 30 < lat < 46 and -6 < lon < 36:
        return "Mediterranean"
    if 9 < lat < 31 and -98 < lon < -60 and not (lat < 18 and lon < -84) and lat - 9 > (-84 - lon) * 0.9:
        return "Caribbean" if lat < 21 else "Gulf of Mexico" if lon < -82 else "North Atlantic"
    if 0 <= lat < 23 and 100 <= lon < 121:
        return "South China Sea"
    if -11 < lat < 6 and 95 < lon < 141:
        return "seas around Indonesia"
    half = "South" if lat < 0 else "North"
    if 20 <= lon < (147 if lat < -10 else 100 if lat < 25 else 0):
        return "Indian Ocean" if lat < 30 else f"{half} Pacific"
    # the Atlantic's west edge: Cape Horn in the south, Central America in the north
    west = -68 if lat < 0 else -84 - max(0, lat - 9) * 0.9 if lat < 18 else -100
    return f"{half} Atlantic" if west <= lon < (20 if lat < 0 else 40) else f"{half} Pacific"


@lru_cache(maxsize=1)
def _sea_grid():
    """180 rows of 360 whole degrees, south to north and west to east: True where the middle of the square is sea."""
    edges = []
    for _, rings, _ in _countries():
        for ring in rings:
            p = np.array(ring + ring[:1])
            edges.append(np.column_stack((p[:-1], p[1:])))
    x1, y1, x2, y2 = np.concatenate(edges).T
    grid = np.ones((180, 360), dtype=bool)
    lon = np.arange(-179.5, 180)
    for row in range(180):
        lat = row - 89.5
        cuts = (y1 > lat) != (y2 > lat)
        at = np.sort((x2[cuts] - x1[cuts]) * (lat - y1[cuts]) / (y2[cuts] - y1[cuts]) + x1[cuts])
        grid[row] = np.searchsorted(at, lon) % 2 == 0
    return grid


def sea_share(lat, lon):
    """The share of points (arrays of degrees) that are over sea, to the nearest whole degree; None without points."""
    lat, lon = np.asarray(lat, dtype=float), np.asarray(lon, dtype=float)
    if not lat.size:
        return None
    return float(_sea_grid()[np.clip(np.floor(lat + 90).astype(int), 0, 179), np.floor(lon + 180).astype(int) % 360].mean())

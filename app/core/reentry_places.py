"""PREVIEW ONLY (look refresh round 5, owner, 12 Dec 2026): land or sea under each re-entry place, for the aggregate
on Explore's "Re-entries in numbers" ("do objects come down over land or sea?").

Everything is measured from what the app already holds: GCAT's descent places in the reentries_recent dataset
(descent_longitude, descent_latitude: GCAT satcat `Dest`, whole degrees) and the land outline the Explore maps draw
(app/core/data/world_110m.json: world-atlas 2.0.2 countries-110m, from Natural Earth, public domain; Antarctica
included here, since this is about the surface and not about countries). Nothing is downloaded.

measure(located, topo) -> the figures. A place counts as "near a coast" when land and sea are both found within
COAST_KM of it (the place itself and eight points round it), which is how far an object travels in the minute either
way that Space-Track's final re-entry messages usually give (SPEED_KM_S, a round figure for a low orbit).
"""
import math
from collections import Counter

SPEED_KM_S = 7.5          # about how fast an object in a low orbit moves over the ground (a general figure)
COAST_KM = SPEED_KM_S * 60   # one minute of travel: 450 km
KM_PER_DEGREE = 111.2


class Land:
    """The outline as rings of (lon, lat), with a point test and the share of a latitude that is sea."""

    def __init__(self, topo):
        sx, sy = topo["transform"]["scale"]
        tx, ty = topo["transform"]["translate"]
        arcs = []
        for arc in topo["arcs"]:
            x = y = 0
            pts = []
            for dx, dy in arc:
                x += dx
                y += dy
                pts.append((x * sx + tx, y * sy + ty))
            arcs.append(pts)
        self.polys = []   # (outer ring and holes, bounding box)
        for g in topo["objects"]["countries"]["geometries"]:
            for poly in ([g["arcs"]] if g["type"] == "Polygon" else g["arcs"]):
                rings = []
                for r in poly:
                    pts = []
                    for i in r:
                        a = arcs[i] if i >= 0 else arcs[~i][::-1]
                        pts.extend(a if not pts else a[1:])
                    rings.append(pts)
                xs, ys = [p[0] for p in rings[0]], [p[1] for p in rings[0]]
                self.polys.append((rings, (min(xs), min(ys), max(xs), max(ys))))
        self._sea_at = {}

    @staticmethod
    def _inside(x, y, ring):
        inside = False
        for i in range(len(ring)):
            x1, y1 = ring[i]
            x2, y2 = ring[(i + 1) % len(ring)]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                inside = not inside
        return inside

    def is_land(self, lon, lat):
        for rings, (west, south, east, north) in self.polys:
            if (west <= lon <= east and south <= lat <= north and self._inside(lon, lat, rings[0])
                    and not any(self._inside(lon, lat, hole) for hole in rings[1:])):
                return True
        return False

    def sea_share_at(self, lat):
        """The share of the circle of latitude `lat` (whole degrees) that is sea, sampled every half degree."""
        lat = max(-89.5, min(89.5, round(lat)))
        if lat not in self._sea_at:
            self._sea_at[lat] = sum(0 if self.is_land(-180 + (i + 0.5) / 2, lat) else 1 for i in range(720)) / 720
        return self._sea_at[lat]

    def sea_share(self):
        """The share of the Earth's surface that is sea by this outline: each degree of latitude weighted by its area."""
        total = sea = 0.0
        for lat in range(-89, 90):
            w = math.cos(math.radians(lat))
            total += w
            sea += w * self.sea_share_at(lat)
        return sea / total

    def near_coast(self, lon, lat, km=COAST_KM):
        """True when the place and the eight points `km` away from it (N, NE, E, ...) are not all land or all sea."""
        d_lat = km / KM_PER_DEGREE
        d_lon = d_lat / max(math.cos(math.radians(lat)), 0.05)
        here = self.is_land(lon, lat)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if (dx or dy) and self.is_land((lon + dx * d_lon + 180) % 360 - 180, max(-89.9, min(89.9, lat + dy * d_lat))) != here:
                    return True
        return False


def measure(located, total, topo):
    """located: the records with a place (sat_type_class already folded to P, R, D); total: every record of the period."""
    land = Land(topo)
    rows = []
    for r in located:
        lon, lat = r["descent_longitude"], r["descent_latitude"]
        rows.append((r, land.is_land(lon, lat), land.near_coast(lon, lat)))
    n = len(rows)
    over_land = sum(1 for _, on_land, _ in rows if on_land)
    by_type = {}
    for k in ("P", "R", "D"):
        mine = [(on_land, near) for r, on_land, near in rows if r["sat_type_class"] == k]
        if mine:
            by_type[k] = {"n": len(mine), "land": sum(1 for a, _ in mine if a), "sea": sum(1 for a, _ in mine if not a),
                          "near": sum(1 for _, b in mine if b)}
    family = Counter(r.get("satellite_program_family") for r, _, _ in rows if r.get("satellite_program_family"))
    return {
        "n": n, "total": total, "land": over_land, "sea": n - over_land,
        "near": sum(1 for _, _, near in rows if near),
        "clear_sea": sum(1 for _, on_land, near in rows if not on_land and not near),
        "clear_land": sum(1 for _, on_land, near in rows if on_land and not near),
        "by_type": by_type, "top_family": family.most_common(1)[0] if family else None,
        "whole_degrees": sum(1 for r, _, _ in rows if float(r["descent_longitude"]).is_integer() and float(r["descent_latitude"]).is_integer()),
        "uncertain": sum(1 for r, _, _ in rows if r.get("flag_descent_location_uncertain") == 1),
        "earth_sea": land.sea_share(),
        "sea_at_their_latitudes": sum(land.sea_share_at(r["descent_latitude"]) for r, _, _ in rows) / n if n else None,
        "coast_km": COAST_KM, "speed": SPEED_KM_S,
    }


# ---------------------------------------------------------------- land or sea, the owner's pick B3 (13 Dec 2026)
def classify(located, land):
    """Each place with its land test and its near-a-coast test: [(record, on_land, near_coast)]."""
    return [(r, land.is_land(r["descent_longitude"], r["descent_latitude"]), land.near_coast(r["descent_longitude"], r["descent_latitude"]))
            for r in located]


def figures(rows, land):
    """The land or sea figures for a set of classified places. share: over the sea as recorded; fair: the sea's share
    along each place's own circle of latitude, averaged (what chance would give at those latitudes); earth: the sea's
    share of the whole surface; lo and hi: the share if every place near a coast had gone to land, or to sea."""
    n = len(rows)
    sea = sum(1 for _, on_land, _ in rows if not on_land)
    clear_sea = sum(1 for _, on_land, near in rows if not on_land and not near)
    clear_land = sum(1 for _, on_land, near in rows if on_land and not near)
    return {"n": n, "sea": sea, "land": n - sea, "near": sum(1 for _, _, near in rows if near),
            "clear_sea": clear_sea, "clear_land": clear_land,
            "share": sea / n if n else 0.0, "lo": clear_sea / n if n else 0.0, "hi": (n - clear_land) / n if n else 0.0,
            "fair": sum(land.sea_share_at(r["descent_latitude"]) for r, _, _ in rows) / n if n else 0.0,
            "earth": land.sea_share(),
            "unsure": sum(1 for r, _, _ in rows if r.get("flag_descent_location_uncertain") == 1)}


def verdict(F):
    """The plain-words reading of the figures (round 10 mock-up's rule): beyond chance only if it holds even when every
    place near a coast had gone the other way; within 2 points counts as the same."""
    f, lo, hi = (f"{100 * F[k]:.0f}%" for k in ("fair", "lo", "hi"))
    if F["lo"] >= F["fair"] + 0.02:
        return f"More often over the sea than chance would give ({f} at these latitudes), even if every place near a coast had gone the other way ({lo})."
    if F["hi"] <= F["fair"] - 0.02:
        return f"Less often over the sea than chance would give ({f}), even if every place near a coast had gone the other way ({hi})."
    if F["share"] > F["fair"]:
        return (f"As recorded, more than chance would give ({f} at these latitudes), but not certainly: the places near a coast "
                f"could put it anywhere from {lo} to {hi}.")
    return f"About what chance would give ({f} at these latitudes); the places near a coast could put it anywhere from {lo} to {hi}."


def density(points, width, height, bandwidth_px):
    """A Gaussian kernel density on a grid of width x height cells; points are (x, y) in cells; cut at 3 bandwidths."""
    grid = [0.0] * (width * height)
    rr = int(math.ceil(bandwidth_px * 3))
    b2 = bandwidth_px * bandwidth_px
    for cx, cy in points:
        for y in range(max(0, int(cy - rr)), min(height - 1, int(cy + rr) + 1) + 1):
            dy2 = (y - cy) ** 2
            row = y * width
            for x in range(max(0, int(cx - rr)), min(width - 1, int(cx + rr) + 1) + 1):
                d2 = ((x - cx) ** 2 + dy2) / b2
                if d2 < 9:
                    grid[row + x] += math.exp(-d2 / 2)
    return grid


def png_rgba(width, height, rgba_rows):
    """A minimal PNG (8-bit RGBA, no filter) from rows of bytes; no image library needed."""
    import struct
    import zlib

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes(r) for r in rgba_rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def contour_segments(grid, width, height, level):
    """Marching squares: the line segments where the grid crosses `level`, in cell coordinates."""
    segs = []
    for y in range(height - 1):
        for x in range(width - 1):
            a, b = grid[y * width + x], grid[y * width + x + 1]
            c, d = grid[(y + 1) * width + x + 1], grid[(y + 1) * width + x]
            idx = (a >= level) * 8 + (b >= level) * 4 + (c >= level) * 2 + (d >= level)
            if idx in (0, 15):
                continue
            t = lambda p, q: 0.5 if p == q else (level - p) / (q - p)
            top, right = (x + t(a, b), y), (x + 1, y + t(b, c))
            bottom, left = (x + t(d, c), y + 1), (x, y + t(a, d))
            pairs = {1: [(left, bottom)], 2: [(bottom, right)], 3: [(left, right)], 4: [(top, right)], 5: [(left, top), (bottom, right)],
                     6: [(top, bottom)], 7: [(left, top)], 8: [(left, top)], 9: [(top, bottom)], 10: [(left, bottom), (top, right)],
                     11: [(top, right)], 12: [(left, right)], 13: [(bottom, right)], 14: [(left, bottom)]}[idx]
            segs.extend(pairs)
    return segs

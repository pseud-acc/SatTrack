"""Builds the sky pictures behind the globe (look refresh, 12 Dec 2026; committed under static/sky/).

Source: NASA/Goddard Space Flight Center Scientific Visualization Studio, "Deep Star Maps 2020"
(https://svs.gsfc.nasa.gov/4851), star positions, brightness and colour from Hipparcos-2, Tycho-2 and Gaia DR2
(ESA/Gaia/DPAC). The maps are plate carree in celestial coordinates (ICRF/J2000), centred on 0h right ascension,
with right ascension increasing to the left, in linear light (OpenEXR half-float). Two of its layers are used:
  hiptyc_2020_<n>k.exr    the Hipparcos and Tycho stars (to about magnitude 11.5): the stars an eye could pick out
  milkyway_2020_<n>k.exr  the fainter Gaia stars, which add up to the Milky Way's glow

Each set is six square JPEGs, the faces of the cube Cesium's SkyBox wraps round the scene (its axes are the
equator and equinox, which for a backdrop is the same as the maps' frame: the difference is under half a degree).
The output is committed (static/sky/nasa-2k and static/sky/nasa-1k, 3.4 MB with the Moon): a fixed picture, not
data that changes, so it is an asset like the fonts. This script is how it was made, kept so it can be made again.

Run (Python 3.12, needs OpenEXR, numpy and opencv):
  uv run --no-project --python 3.12 --with OpenEXR --with numpy --with opencv-python-headless \
      python vendor/sky_faces.py --src <folder with the .exr files> --out static/sky-preview --k 4 --face 1024

The default sky and its phone-size set (round 4, 12 Dec 2026; 2.1 MB and 0.6 MB):
  ... --k 8 --face 2048 --suffix=-2k --only nasa-crisp --quality 88
  ... --k 8 --face 1024 --shrink 2 --suffix=-1k --only nasa-crisp --quality 85
(Add --grain for the set as it was in rounds 1 to 3, kept in the preview as nasa-crisp-2k-grain, 6.8 MB.)

Round 5 (owner, 12 Dec 2026: "A bit more grain/sharpness to milkyway but not critical"): the default sky is now the
round 4 recipe with --milky-way sharper, which leaves more of the Milky Way's own grain in and sharpens its fine
detail further, and changes nothing in the dark sky away from it or in the stars:
  ... --k 8 --face 2048 --suffix=-2k-r5 --only nasa-crisp --quality 88 --milky-way sharper
  ... --k 8 --face 1024 --shrink 2 --suffix=-1k-r5 --only nasa-crisp --quality 85 --milky-way sharper
The app's sky is this round 5 set: nasa-crisp-2k-r5 committed as static/sky/nasa-2k, nasa-crisp-1k-r5 as
static/sky/nasa-1k (static/viewer/viewer.js uses the 1k set on screens under 768 px wide).
static/sky/moon.jpg is not built here: it is moonSmall.jpg from CesiumJS 1.147's source (Assets/Textures, Apache-2.0).
"""
import argparse
from pathlib import Path

import cv2
import numpy as np
import OpenEXR

# name -> (how bright the stars are, how bright the Milky Way is, the display gamma, the brightest value written).
# A lower gamma hides more of the faint stars; the first two sets are kept dimmer than a satellite's dot.
SETS = {
    "nasa-stars": (0.45, 0.0, 1.7, 0.8),     # the catalogue stars alone
    "nasa-calm": (0.45, 0.07, 1.7, 0.8),     # the stars with the Milky Way as a faint band
    "nasa-full": (0.8, 0.28, 2.2, 0.95),     # the Milky Way about as it looks in a long-exposure photograph
    "nasa-crisp": (0.5, 0.28, 2.2, 0.95),    # small dim stars, the Milky Way as bright as in "full" (SHARP)
}
# name -> (power that shrinks each star and drops the faintest, how far each star is tightened to a point, the
# brightest a star may be drawn (0 to 1 on screen: kept under the grey of an inactive object's dot, #7d8aa0, so a
# star is never taken for one), how far the Milky Way's dust lanes are deepened, how far its fine detail is
# sharpened, and its red, green, blue tint). Done on the map before it is cut into faces, so no face edge shows.
# Sets not listed here are left as the source has them.
# The last value is the share of the sky, darkest first, whose glow is taken down to black, so the sky away from the
# Milky Way stays dark and free of grain.
SHARP = {"nasa-crisp": (1.6, 2.0, 0.42, 0.5, 1.0, (1.15, 0.93, 0.8), 45)}
# Round 4 (owner, 12 Dec 2026: less fine grain across the dark sky, the Milky Way still crisp). name -> (the share of
# the sky, darkest first, where the glow is smoothed and gets no sharpening; the share above which it is left fully
# crisp, with a smooth change between the two; and the smallest light a star must have to be drawn at all, as a share
# of the star cap, so the specks too faint to read as stars go). The cap on a star's brightness is unchanged.
CALM = {"nasa-crisp": (60, 82, 0.02)}
# Round 5, --milky-way sharper. name -> (the width of the blur that takes the speckle off before sharpening, as a
# share of round 4's: narrower leaves more of the Milky Way's grain; how much further its fine detail is sharpened;
# and the two shares above, moved down a little so the crisp part reaches the band's fainter edges). Round 4 is
# (1.0, 1.0, 60, 82).
MILKY_WAY = {"calm": (1.0, 1.0, 60, 82), "sharper": (0.65, 1.5, 58, 78)}


def wrapped_blur(img, sigma):
    """A Gaussian blur that carries on round the map's left and right edges."""
    pad = int(sigma * 3) + 1
    wide = np.concatenate([img[:, -pad:], img, img[:, :pad]], axis=1)
    return cv2.GaussianBlur(wide, (0, 0), sigma)[:, pad:-pad]


def sky_blur(img, sigma, band=32):
    """A Gaussian blur that is the same width on the sky at every declination: the map's rows shrink towards the
    poles, so each band of rows is blurred sideways by sigma / cos(declination) (at most an eighth of the map), and
    the whole map up and down by sigma. A plain blur of the map leaves streaks pointing at the poles."""
    height, width = img.shape[:2]
    out = cv2.GaussianBlur(img, (0, 0), sigmaX=1e-6, sigmaY=sigma).copy()
    for top in range(0, height, band):
        dec = (0.5 - (top + band / 2) / height) * np.pi
        across = min(sigma / max(np.cos(dec), 1e-3), width / 8)
        pad = min(int(across * 3) + 1, width)
        rows = out[top:top + band]
        wide = np.concatenate([rows[:, -pad:], rows, rows[:, :pad]], axis=1)
        out[top:top + band] = cv2.GaussianBlur(wide, (0, 0), sigmaX=across, sigmaY=1e-6)[:, pad:-pad]
    return out


# The direction (x, y, z) seen at a face's column s and row t, both -1 to 1, s to the right and t upwards (the
# OpenGL cube map rule with the rows the other way up, which is how Cesium's SkyBox reads its pictures). Checked
# against the six Tycho pictures Cesium ships: each face built here matches the same-named one, the same way up.
FACES = {
    "px": lambda s, t, one: (one, -t, -s), "mx": lambda s, t, one: (-one, -t, s),
    "py": lambda s, t, one: (s, one, t), "my": lambda s, t, one: (s, -one, -t),
    "pz": lambda s, t, one: (s, -t, one), "mz": lambda s, t, one: (-s, -t, -one),
}


def read_exr(path):
    channels = OpenEXR.File(str(path)).channels()
    pixels = channels["RGB"].pixels if "RGB" in channels else np.dstack([channels[c].pixels for c in "RGB"])
    return np.ascontiguousarray(pixels, dtype=np.float32)


def face_lookup(name, size, width, height):
    """Where in the map (column, row) each pixel of one face looks."""
    centre = (np.arange(size, dtype=np.float32) + 0.5) / size * 2 - 1
    s, t = np.meshgrid(centre, -centre)
    x, y, z = FACES[name](s, t, np.ones_like(s))
    ra = np.arctan2(y, x)                                  # right ascension, -pi to pi
    dec = np.arctan2(z, np.hypot(x, y))                    # declination
    col = (0.5 - ra / (2 * np.pi)) % 1.0 * width - 0.5     # 0h in the middle, increasing to the left
    row = (0.5 - dec / np.pi) * height - 0.5
    return col.astype(np.float32), row.astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--k", type=int, default=4, help="which source size to read (4 or 8)")
    ap.add_argument("--face", type=int, default=1024, help="face size in pixels")
    ap.add_argument("--suffix", default="", help="added to each set's folder name, e.g. -2k")
    ap.add_argument("--quality", type=int, default=82)
    ap.add_argument("--only", default="", help="build just this set")
    ap.add_argument("--shrink", type=int, default=1, help="draw each face this many times larger, then average it down "
                    "(a small set that matches the large one: --face 1024 --shrink 2)")
    ap.add_argument("--milky-way", default="calm", choices=sorted(MILKY_WAY), help="calm: round 4's; sharper: round 5's default")
    ap.add_argument("--grain", action="store_true", help="leave the dark sky's fine grain in (the set as built before round 4)")
    args = ap.parse_args()
    src, out = Path(args.src), Path(args.out)
    stars = read_exr(src / f"hiptyc_2020_{args.k}k.exr")
    glow = read_exr(src / f"milkyway_2020_{args.k}k.exr")
    height, width = stars.shape[:2]
    for name, (star_gain, glow_gain, gamma, peak) in SETS.items():
        if args.only and name != args.only:
            continue
        star_layer, glow_layer = stars, glow
        if name in SHARP:
            power, tighten, star_cap, deepen, fine, tint, black = SHARP[name]
            star_layer = np.clip(stars, 0, None) ** power
            star_layer = np.clip(star_layer + tighten * (star_layer - wrapped_blur(star_layer, width / 8192 * 1.2)), 0, None)
            star_layer = np.minimum(star_layer * star_gain, (star_cap / peak) ** gamma) / star_gain
            glow_layer = glow + deepen * (glow - wrapped_blur(glow, width / 8192 * 40))
            if name in CALM and not args.grain:
                # the glow's pixel-to-pixel speckle is taken off before the sharpening, which would otherwise make
                # grain of it; the dust lanes, several pixels wide, keep their edges
                glow_layer = sky_blur(glow_layer, width / 8192 * 1.1 * MILKY_WAY[args.milky_way][0])
            more = MILKY_WAY[args.milky_way][1] if name in CALM and not args.grain else 1.0
            crisp = glow_layer + fine * more * (glow_layer - wrapped_blur(glow_layer, width / 8192 * 3))
            if name in CALM and not args.grain:
                lo_share, hi_share, star_floor = CALM[name]
                lo_share, hi_share = MILKY_WAY[args.milky_way][2:]
                local = wrapped_blur(glow.mean(axis=2), width / 8192 * 16)
                lo, hi = np.percentile(local[::8, ::8], (lo_share, hi_share))
                keep = np.clip((local - lo) / (hi - lo), 0, 1)
                keep = (keep * keep * (3 - 2 * keep))[..., None]
                smooth = sky_blur(glow_layer, width / 8192 * 8)
                glow_layer = smooth + keep * (crisp - smooth)
                cap = (star_cap / peak) ** gamma / star_gain
                star_layer = np.clip(star_layer - star_floor * cap, 0, None) / (1 - star_floor)
            else:
                glow_layer = crisp
            floor = np.percentile(glow.mean(axis=2)[::8, ::8], black)
            glow_layer = np.clip(glow_layer - floor, 0, None) * np.array(tint, dtype=np.float32)
        light = star_layer * star_gain + glow_layer * glow_gain
        light = np.concatenate([light[:, -2:], light, light[:, :2]], axis=1)   # so sampling wraps at 12h
        folder = out / (name + args.suffix)
        folder.mkdir(parents=True, exist_ok=True)
        total = 0
        for face in FACES:
            col, row = face_lookup(face, args.face * args.shrink, width, height)
            picked = cv2.remap(light, col + 2, row, cv2.INTER_CUBIC if name in SHARP else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            if args.shrink > 1:   # averaged in linear light, so a star dims as it shrinks and is never brightened
                picked = cv2.resize(picked, (args.face, args.face), interpolation=cv2.INTER_AREA)
            srgb = np.clip(picked, 0, 1) ** (1 / gamma) * peak
            target = folder / f"{face}.jpg"
            cv2.imwrite(str(target), cv2.cvtColor((srgb * 255 + 0.5).astype(np.uint8), cv2.COLOR_RGB2BGR),
                        [cv2.IMWRITE_JPEG_QUALITY, args.quality])
            total += target.stat().st_size
        print(f"{folder.name}: 6 x {args.face}px, {total / 1024:.0f} KB")


if __name__ == "__main__":
    main()

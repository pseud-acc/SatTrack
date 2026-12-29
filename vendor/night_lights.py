"""Builds the city-lights picture on the globe's night side (look refresh, 12 Dec 2026; owner, 13 Dec 2026: on, with no
switch; committed under static/lights/).

Source: NASA Earth Observatory, "Earth at Night: Black Marble 2016 colour maps" (image record 144898), the 3 km map
BlackMarble_2016_3km.jpg (13,500 x 6,750, plate carree, 180 W at the left edge), made from Suomi NPP VIIRS day/night
band data. Fetched from NASA's own asset host:
  https://assets.science.nasa.gov/content/dam/science/esd/eo/images/imagerecords/144000/144898/BlackMarble_2016_3km.jpg
  (sha256 230aac448ae68c358be433dd518888cccb3a85ccf66f7b44326441c324ad6725 on 12 Dec 2026)

NASA's map shows the land and ice in dark blue under the lights. Only the lights are wanted here (the globe already
has its own land, shaded for night), so each pixel becomes a warm colour with an opacity taken from how far the
pixel is from blue towards yellow-white: land, ice and sea come out clear, a city's centre opaque and near-white, its
edges fainter and more amber. Written as two PNGs with transparency, one for laptops and a quarter-size one for phones.

The output is committed (static/lights/, 0.8 MB): a fixed picture, kept with the script that made it.
The download is untrusted: keep it in a folder of its own and run this with -I.

Run (Python 3.12, needs Pillow and numpy):
  uv run --no-project --python 3.12 --with pillow --with numpy \
      python -I vendor/night_lights.py --src <folder>/BlackMarble_2016_3km.jpg --out static/lights

The home page's globe (D-103 note, 20 Dec 2026) uses a third copy, black-marble-2016-home.png: the phone picture
resampled to 2048 x 1024 (a power of two, so Cesium mipmaps it and the lights don't sparkle as the globe turns). The page
used to make it in the browser on every visit; it is made here once, from the committed phone picture:
  uv run --no-project --python 3.12 --with pillow --with numpy \
      python -I vendor/night_lights.py --home static/lights
"""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image

DIM, BRIGHT = (255, 190, 112), (255, 240, 208)   # the colour of the faintest light drawn, and of the brightest
BLUE_SHARE = 0.72           # green minus this share of blue is 0 or less for NASA's land, ice and sea
FLOOR, FULL = 3.0, 78.0     # that difference at which a light starts to show, and at which it is fully opaque
SIZES = {"wide": (5400, 2700), "phone": (2700, 1350)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src")
    ap.add_argument("--out")
    ap.add_argument("--home", metavar="LIGHTS_DIR", help="make black-marble-2016-home.png from the phone picture there")
    args = ap.parse_args()
    if args.home:
        home(Path(args.home))
        return
    if not (args.src and args.out):
        ap.error("--src and --out are required (or --home)")
    Image.MAX_IMAGE_PIXELS = 100_000_000   # the source is 91 million pixels, by design
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, size in SIZES.items():
        im = Image.open(args.src)
        im.draft("RGB", (size[0], size[1]))   # decoded at a half, quarter or eighth: far less memory than the full map
        rgb = np.asarray(im.convert("RGB").resize(size, Image.LANCZOS), dtype=np.float32)
        glow = rgb[..., 1] - BLUE_SHARE * rgb[..., 2]
        alpha = np.clip((glow - FLOOR) / (FULL - FLOOR), 0, 1)
        a8 = (alpha * 255 + 0.5).astype(np.uint8)
        a8 = (a8 >> 3) << 3     # 32 levels of opacity: no visible steps, a much smaller file
        rgba = np.empty(a8.shape + (4,), dtype=np.uint8)
        level = (a8 / 255.0)[..., None]
        rgba[..., :3] = (np.array(DIM) + (np.array(BRIGHT) - np.array(DIM)) * level + 0.5).astype(np.uint8)
        rgba[..., 3] = a8
        target = out / f"black-marble-2016-{name}.png"
        Image.fromarray(rgba, "RGBA").save(target, optimize=True)
        print(f"{target.name}: {size[0]} x {size[1]}, {target.stat().st_size / 1024:.0f} KB, "
              f"{(a8 > 0).mean():.1%} of pixels lit")


HOME_SIZE = (2048, 1024)


def home(folder):
    """The home globe's copy: the phone picture resampled (Lanczos, on premultiplied alpha, as a browser resizes)."""
    im = Image.open(folder / "black-marble-2016-phone.png").convert("RGBA")
    out = im.convert("RGBa").resize(HOME_SIZE, Image.LANCZOS).convert("RGBA")
    target = folder / "black-marble-2016-home.png"
    out.save(target, optimize=True)
    print(f"{target.name}: {HOME_SIZE[0]} x {HOME_SIZE[1]}, {target.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()

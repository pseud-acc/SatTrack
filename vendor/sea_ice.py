"""Builds the sea-ice picture every globe and map draws over the Earth (D-154), static/ice/sea-ice-march.png.

Natural Earth II, the Earth's picture on every globe, draws land and open water only, so the Arctic Ocean is blue all
year. This adds measured sea ice: a typical March, clear wherever there is none.

Source: NASA's AMSR-E/AMSR2 Unified L3 daily sea ice concentration, 12.5 km (AU_SI12, doi:10.5067/RA1MIJOYPK3P; cited in
full in app/core/sources.py), "freely, openly, and fully available to use without restrictions, provided that you cite
the data" (NASA's catalogue, 2 Jan 2027). Measured by the AMSR2 instrument on Japan's GCOM-W satellite; read from NASA's Global Imagery Browse Services (GIBS), layer
AMSRU2_Sea_Ice_Concentration_12km. GIBS asks for this acknowledgement (Sources page, THIRD_PARTY_NOTICES.md): "We
acknowledge the use of imagery provided by services from NASA's Global Imagery Browse Services (GIBS), part of NASA's
Earth Science Data and Information System (ESDIS)." (https://nasa-gibs.github.io/gibs-api-docs/, read 2 Jan 2027)
NSIDC's own Sea Ice Index was not used: its file server's robots.txt turns every program away.

What is done to it:
- 36 days are averaged, the 5th, 15th and 25th of March in each year from 2013 to 2024. The layer's colours stand for
  whole per cents of ice, one colour each, so reading them back loses nothing.
- The satellite never sees the last degree or so round the Pole: it takes the mean of the ring next to it. Cells touching a
  coast are left out of the record: water within about 3 pixels (60 km at most) of both a coast and ice takes that ice's value.
- 15% ice, the usual edge of the ice, is clear; the white grows from there to full at 80%. That is the soft edge.
- Only the sea is painted: water joined to the oceans in static/home/earth.jpg, so no lakes, and the coast stays sharp.
- Full ice is the brightness of Greenland in the same picture, so dots read on it as they do there.

Fixed, not daily data: it says what March is like, never what the ice is today. The layer's record ends on 1 September
2025. Rebuild only to change the month or the look. The downloads are untrusted: keep them in a folder of their own, use -I.

Run (Python 3.12, needs Pillow, numpy and scipy; 37 requests, one a second):
  uv run --no-project --python 3.12 --with pillow --with numpy --with scipy \\
      python -I vendor/sea_ice.py --src <folder> --fetch        (once)
  ... python -I vendor/sea_ice.py --src <folder> --out static/ice
"""
import argparse
import re
import time
import urllib.request
from pathlib import Path

YEARS, DAYS = range(2013, 2025), (5, 15, 25)
GIBS = "https://gibs.earthdata.nasa.gov/"
LAYER = "AMSRU2_Sea_Ice_Concentration_12km"
COLOURS = f"{GIBS}colormaps/v1.3/AMSR_Sea_Ice_Concentration.xml"
SIZE = (2048, 1024)              # the Earth's picture's own size, a power of two
EDGE, FULL = 15, 80              # per cent of ice: clear up to the first, whitest from the second
WHITE, PEAK, STEPS = (233, 240, 246), 0.78, 32
COAST = 3.5                      # pixels


def dates():
    return [f"{y}-03-{d:02d}" for y in YEARS for d in DAYS]


def fetch(src):
    src.mkdir(parents=True, exist_ok=True)
    urls = {"colours.xml": COLOURS}
    for day in dates():
        urls[f"{day}.png"] = (f"{GIBS}wms/epsg4326/best/wms.cgi?SERVICE=WMS&REQUEST=GetMap&VERSION=1.1.1&LAYERS={LAYER}&STYLES="
                              "&FORMAT=image/png&TRANSPARENT=true&SRS=EPSG:4326&BBOX=-180,-90,180,90&WIDTH=2880&HEIGHT=1440"
                              f"&TIME={day}")
    for name, url in urls.items():
        if not (src / name).exists():
            with urllib.request.urlopen(url, timeout=60) as answer:
                (src / name).write_bytes(answer.read())
            time.sleep(1)


def mean_ice(src):
    """Per cent of ice, averaged over the days: 1440 x 2880, north at the top, 180 W at the left."""
    import numpy as np
    from PIL import Image
    code = np.full(1 << 24, 255, np.uint8)
    entry = r'<ColorMapEntry rgb="(\d+),(\d+),(\d+)"[^>]*?value="(\d+)"'
    for r, g, b, v in re.findall(entry, (src / "colours.xml").read_text(encoding="utf-8")):
        code[int(r) << 16 | int(g) << 8 | int(b)] = int(v)
    total = np.zeros((1440, 2880), np.float32)
    for day in dates():
        im = np.asarray(Image.open(src / f"{day}.png").convert("RGBA")).astype(np.uint32)
        value = code[im[..., 0] << 16 | im[..., 1] << 8 | im[..., 2]]
        seen = im[..., 3] > 0                       # clear: open water, land or not measured
        if (value[seen] > 100).any():
            raise SystemExit(f"{day}: a colour that is not in the layer's own table")
        if not 0.02 < seen.mean() < 0.3:
            raise SystemExit(f"{day}: {seen.mean():.1%} of the picture has ice, so the download is not whole")
        total += np.where(seen, value, 0)
    return total / len(dates())


def draw(mean, earth):
    import numpy as np
    from PIL import Image
    from scipy import ndimage
    mean = mean.copy()
    mean[:10] = mean[10:13].mean()                  # the Pole
    ice = np.asarray(Image.fromarray(mean).resize(SIZE, Image.BOX))
    wrap = lambda a: np.pad(a, ((0, 0), (8, 8)), mode="wrap")   # the picture's two sides meet
    rgb = np.asarray(Image.open(earth).convert("RGB")).astype(int)
    water = (rgb[..., 2] - rgb[..., 0] > 38) & (rgb[..., 2] >= rgb[..., 1])
    water = ndimage.binary_closing(np.pad(wrap(water), ((8, 8), (0, 0)), mode="edge"))[8:-8, 8:-8]
    parts, _ = ndimage.label(ndimage.binary_dilation(water, iterations=2))
    sea = water & (parts == np.bincount(parts.ravel())[1:].argmax() + 1)
    away, (y, x) = ndimage.distance_transform_edt(wrap(ice < EDGE), return_indices=True)
    coast = ndimage.distance_transform_edt(wrap(sea))[:, 8:-8] <= COAST
    ice = np.where((ice < EDGE) & coast & (away[:, 8:-8] <= COAST), wrap(ice)[y, x][:, 8:-8], ice)
    share = np.clip((ice - EDGE) / (FULL - EDGE), 0, 1)
    share = ndimage.gaussian_filter(share * share * (3 - 2 * share), 0.5)
    share = share * np.clip(ndimage.gaussian_filter(wrap(sea.astype(float)), 0.6)[:, 8:-8] * 1.6 - 0.3, 0, 1)
    return np.round(share * (STEPS - 1)).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--src", required=True)
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--earth", default=str(Path(__file__).resolve().parent.parent / "static" / "home" / "earth.jpg"))
    args = ap.parse_args()
    src = Path(args.src)
    if args.fetch:
        fetch(src)
    if args.out:
        from PIL import Image
        im = Image.fromarray(draw(mean_ice(src), args.earth))
        im.putpalette(list(WHITE) * STEPS)          # one white; only how clear it is changes
        Path(args.out).mkdir(parents=True, exist_ok=True)
        target = Path(args.out) / "sea-ice-march.png"
        im.save(target, optimize=True, transparency=bytes(round(i / (STEPS - 1) * PEAK * 255) for i in range(STEPS)))
        print(f"{target.name}: {im.size[0]} x {im.size[1]}, {target.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()

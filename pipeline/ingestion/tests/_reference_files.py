"""Small stand-ins for the three reference files (D-082, amended), built in each publisher's own format: an IANA
tzdata tarball (zone.tab, zone1970.tab, backward), a Natural Earth populated-places GeoJSON and a NOAA WMM.COF zip.
Shared by test_reference_data.py and test_export_app_csvs.py. The values are written out here, never taken from the
code under test."""
from __future__ import annotations

import dataclasses
import hashlib
import io
import json
import tarfile
import zipfile

from sattrack_ingest.config import ReferenceFile

ZONE_TAB = "# comment\nGB\t+513030-0000731\tEurope/London\nNL\t+5222+00454\tEurope/Amsterdam\nAR\t-3436-05827\tAmerica/Argentina/Buenos_Aires\n"
ZONE1970_TAB = "# comment\nBE,LU,NL\t+5050+00420\tEurope/Brussels\tcomment\nGB,GG,IM,JE\t+513030-0000731\tEurope/London\nIN\t+2232+08822\tAsia/Kolkata\n"
BACKWARD = "# links\nLink\tAsia/Kolkata\tAsia/Calcutta\nLink\tEurope/Brussels\tEurope/Amsterdam\nLink\tEurope/London\tGB\t#= x\n"


def tz_archive(zone_tab=ZONE_TAB) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, body in {"zone.tab": zone_tab, "zone1970.tab": ZONE1970_TAB, "backward": BACKWARD}.items():
            info = tarfile.TarInfo(name)
            info.size = len(body.encode())
            tar.addfile(info, io.BytesIO(body.encode()))
    return buf.getvalue()


def ne_feature(ne_id, name, iso_a2, lon, lat, pop_max, **extra) -> dict:
    """One feature as ne_10m_populated_places_simple.geojson has it (a few of its 31 attributes). The older
    latitude/longitude attributes are deliberately off, as they are for some real places."""
    props = {"ne_id": ne_id, "name": name, "nameascii": name, "iso_a2": iso_a2, "adm0name": "Somewhere",
             "latitude": lat + 0.5, "longitude": lon - 0.5, "pop_max": pop_max, "pop_min": 1, "scalerank": 3, **extra}
    return {"type": "Feature", "properties": props, "geometry": {"type": "Point", "coordinates": [lon, lat]}}


def ne_file(features) -> bytes:
    return json.dumps({"type": "FeatureCollection", "name": "ne_10m_populated_places_simple",
                       "features": features}).encode("utf-8")


def ne_filler(n=20, start=2000) -> list[dict]:
    return [ne_feature(start + i, f"Town {i}", "XX", 20.0, 10.0, 15000) for i in range(n)]


def wmm_rows() -> list[tuple]:
    """90 rows of a degree-12 model: g(1,0) as in WMM2025, the rest made up."""
    return [(n, m, -29351.8 if (n, m) == (1, 0) else float(n * 10 + m), 0.0 if m == 0 else -float(m), 0.5, -0.1)
            for n in range(1, 13) for m in range(n + 1)]


def wmm_archive(rows=None) -> bytes:
    rows = wmm_rows() if rows is None else rows
    body = "    2025.0            WMM-2025     11/13/2024\n" + "".join(
        f"{n:3d}{m:3d}{g:10.1f}{h:10.1f}{gd:11.1f}{hd:11.1f}\n" for n, m, g, h, gd, hd in rows)
    body += "999999999999999999999999999999999999999999999999\n" * 2
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("WMM2025COF/WMM.COF", body)
        z.writestr("WMM2025COF/README.txt", "notes")
    return buf.getvalue()


def pin(dataset: str, data: bytes, version: str = "1.0") -> ReferenceFile:
    """A pin for `data` on the dataset's real publisher host, with the version in its address."""
    host = {"zones": "data.iana.org", "places": "raw.githubusercontent.com", "wmm": "www.ncei.noaa.gov"}[dataset]
    return ReferenceFile(dataset, f"Publisher of {dataset}", f"Title of {dataset}", version,
                         f"https://{host}/files/{dataset}-{version}.data", hashlib.sha256(data).hexdigest(),
                         "Public domain", f"https://{host}/")


def with_sha(p: ReferenceFile, sha256: str) -> ReferenceFile:
    return dataclasses.replace(p, sha256=sha256)

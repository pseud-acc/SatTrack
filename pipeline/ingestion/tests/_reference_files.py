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


# ---- SatTrack's own files (D-136): made up, small, in each file's own format ----------------------------------------

ERROR_CLASSES = ("starlink", "payload_active", "payload_inactive", "rocket_body", "debris", "unknown")
ERROR_BANDS = ("lt450", "450_650", "650_1000", "1000_2000", "eccentric")
ERROR_AGES = ("0_6", "6_12", "12_24", "24_48", "48_72", "72_120", "120_264", "after_0_6", "after_6_12", "after_12_24",
              "after_24_48", "after_48_72")


def prediction_error_file(version="made-up") -> bytes:
    """Every class, band and age, the error growing with age and largest along the path."""
    axes = {"total": 1.1, "radial": .1, "intrack": 1.0, "crosstrack": .05}
    levels = {"p50": 1, "p68": 2, "p95": 6}
    lines = [",".join(["table_version", "object_class", "height_band", "age_bucket", "n_pairs", "n_objects"]
                      + [f"{a}_{p}_km" for a in axes for p in levels])]
    for c in ERROR_CLASSES:
        for b in ERROR_BANDS:
            for i, age in enumerate(ERROR_AGES):
                lines.append(",".join([version, c, b, age, "500", "50"]
                                      + [f"{.02 * (i % 7 + 1) * a * p:.4f}" for a in axes.values() for p in levels.values()]))
    return ("\n".join(lines) + "\n").encode()


def precision_file(year=2025) -> bytes:
    return ("orbit_class,year,payload_objects,payload_events,heldout_objects,heldout_events,false_per_object_year,"
            f"payload_per_object_year,precision\nHEO,{year},100,50,200,8,0.0400,0.5000,0.9200\n"
            "LEO < 650 km,2026,100,200,100,12,0.1200,2.0000,0.9400\n").encode()


def fleet_facts_doc(sourced=100) -> dict:
    fact = {"text": "It is for tests.", "url": "https://example.gov/plan", "quote": "for tests", "date": "2026-12-01"}
    return {"about": "Made up.", "checked_on": "2026-12-28", "night_sky": fact,
            "services": {"internet": {"text": "By radio.", "date": "2026", "sources": [{"url": fact["url"], "quote": "radio"}]}},
            "fleets": {"Testlink": {"fleet_kind": None, "display_name": "Testlink", "service": "internet", "purpose": fact, "targets": [],
                                    "key_dates": [fact] * sourced},
                       "Alphasat": {"fleet_kind": "operator", "display_name": "Alpha", "service": "earth", "purpose": fact,
                                    "targets": [{**{k: v for k, v in fact.items() if k != "text"}, "label": "Plan", "satellites": 10}], "key_dates": []}}}


def fleet_facts_file(doc=None) -> bytes:
    return json.dumps(doc or fleet_facts_doc()).encode()


def satellite_stories_doc() -> dict:
    """Two made-up records in the form of the real file, every field there: a spacecraft that never circled the Earth, and the
    spellings of names."""
    page = {"label": "Testers, the plan", "url": "https://example.gov/plan", "quote": None}
    photo = {"file": "test", "caption": "A test.", "focus": None, "credit": "Testers", "work": None, "original_url": "https://example.gov/photo",
             "licence": "CC BY 4.0", "licence_url": "https://creativecommons.org/licenses/by/4.0/", "changes": "Resized.", "note": None,
             "caption_while_aboard": None}
    empty = dict.fromkeys(("satcat_id", "flag_circles_earth", "name", "short_name", "name_in_link", "kind_words", "flag_now", "launched_date",
                           "status_words", "first_resident_launch_date", "weight_t", "card", "summary", "photo", "why", "doing", "people", "stays",
                           "height", "built", "ending", "comparison", "person_names"))
    lists = {"weight_sources": [], "facts": [], "moments": []}
    return {"satellite_stories": [
        {"story_key": "test-craft", "kind": "craft", "display_order": 1, **empty, **lists, "flag_circles_earth": 0, "name": "Test craft",
         "short_name": "Test", "name_in_link": "the test craft", "kind_words": "Made up", "flag_now": 1, "launched_date": "2020-01-01",
         "status_words": "Far away", "card": {"text": "It tests.", "sources": [page], "photo": photo, "photo_label": None},
         "summary": {"title": "A test", "text": "It is for tests.", "sources": [page]}, "photo": photo, "checked_on": "2027-01-02"},
        {"story_key": "people-names", "kind": "person_names", "display_order": 1, **empty, **lists,
         "person_names": [{"person_id": "AS-00001", "name": "Yuri Gagarin"}], "checked_on": "2027-01-02"}]}


def satellite_stories_file(doc=None) -> bytes:
    return json.dumps(doc or satellite_stories_doc()).encode()


def own_pin(dataset: str, data: bytes, version: str = "2026-12-28") -> ReferenceFile:
    digest, ext = hashlib.sha256(data).hexdigest(), ".json" if dataset in ("fleet_facts", "satellite_stories") else ".csv"
    return ReferenceFile(dataset, "SatTrack", f"Title of {dataset}", version,
                         f"warehouse/reference/{dataset}/{version}_{digest[:12]}{ext}", digest, "sources named in each record",
                         "https://www.sattrackapp.com")

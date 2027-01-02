"""The home globe's own small dataset (front-page refresh, D-103 note, 20 Dec 2026): GET /data/home_globe.json?v=<version>.

The home page's live globe drew from the tracker's objects dataset: 1.7 MB compressed but 32.9 MB of JSON (32,721
objects with ~40 fields each), which a phone has to parse in full before a single dot can be placed. The globe needs
only what it draws (every payload, rocket body and piece of debris, D-129) and, for each, its catalogue number, the
element set SGP4 propagates and which stories pick it out. The app derives this dataset from the objects
dataset it already holds (same run, no pipeline change), at start-up and on each data reload, and serves it like a
published dataset (app/core/data_files.py), on a URL that carries the version of its content, so a browser can keep
it until the next pipeline run changes the version (Cache-Control immutable).

Shape (contract: app/contracts/home_globe.schema.json): the objects dataset's envelope (run, generated time,
attribution, the conjunction caution) with its own name and count, and one array per field under `columns`, keyed by
the objects dataset's own field names (self-describing: no lookup tables, no positional field list to keep in step).
Row i of every column is one satellite, in the objects dataset's record order. Values are copied as they are (no
rounding), so the home globe places every satellite exactly where the tracker does.
"""
import gzip
import hashlib
import json

import brotli

# the catalogue number, then what static/viewer/home_worker.js hands to satellite.js's json2satrec (the CCSDS OMM
# keywords in lower case, D-009, D-010); SGP4 does not use the mean motion's derivatives, so they are left out
FIELDS = ["satcat_id", "epoch", "mean_motion", "eccentricity", "inclination", "ra_of_asc_node", "arg_of_pericenter",
          "mean_anomaly", "bstar"]
SHOWN_TYPES = ("PAYLOAD", "ROCKET BODY", "DEBRIS")   # UNKNOWN is never drawn (D-011), as in the tracker's worker


def story_columns(records, amateur):
    """What the front page's stories pick out (app/core/home_stories.py), one array per field: 1/0 flags and the year."""
    from app.core.home_stories import FLEETS, in_fleet
    from app.core.satellite_uses import FLAGS, in_use
    out = {"flag_working": [int(r.get("operational_status") == "Active") for r in records],
           "flag_amateur_radio": [int(r.get("satcat_id") in amateur) for r in records],
           "launch_year": [r.get("launch_year") for r in records],
           # with flag_working these tell the four kinds apart, as the In orbit page colours them (D-153)
           "flag_rocket_stage": [int(r.get("object_type") == "ROCKET BODY") for r in records],
           "flag_debris": [int(r.get("object_type") == "DEBRIS") for r in records]}
    for name in FLEETS:
        out[f"flag_{name.lower()}"] = [int(in_fleet(r, name) and r.get("operational_status") == "Active") for r in records]
    for key, name in FLAGS.items():   # what each working satellite is for: the What satellites do pages (D-144)
        out[name] = [int(in_use(r, key)) for r in records]
    return out


def home_globe_document(objects_doc, amateur=()):
    """Every object the tracker can draw, in record order (front page round 7: the page's first story is all of them)."""
    records = [r for r in objects_doc["records"] if r.get("object_type") in SHOWN_TYPES]
    envelope = {k: objects_doc.get(k) for k in ("generated_at", "run_id", "attribution", "caution")}
    columns = {**{f: [r.get(f) for r in records] for f in FIELDS}, **story_columns(records, set(amateur))}
    return {"dataset": "home_globe", "derived_from": "objects", **envelope, "key": "satcat_id",
            "count": len(records), "fields": list(columns), "columns": columns}


def home_globe_dataset(objects_doc, amateur=()):
    """(the dataset as the app serves it: {encoding: bytes}, its version). The version is the start of the SHA-256 of
    the uncompressed document, the same for every encoding: it changes whenever the content does (each pipeline run
    publishes new element sets)."""
    body = json.dumps(home_globe_document(objects_doc, amateur), separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")
    version = hashlib.sha256(body).hexdigest()[:16]
    return {"br": brotli.compress(body, quality=9), "gzip": gzip.compress(body, 6)}, version

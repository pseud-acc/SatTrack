"""The home globe's own small dataset (front-page refresh, D-103 note, 20 Dec 2026): GET /data/home_globe.json?v=<version>.

The home page's live globe drew from the tracker's objects dataset: 1.7 MB compressed but 32.9 MB of JSON (32,721
objects with ~40 fields each), which a phone has to parse in full before a single dot can be placed. The globe needs
only the satellites it shows (the tracker's opening objects in low Earth orbit and the geosynchronous belt, ~16,400)
and, for each, its catalogue number and the element set SGP4 propagates. The app derives this dataset from the objects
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


def home_globe_spec():
    """The filter spec of what the home globe shows: the tracker's opening objects (D-049), in low Earth orbit and the
    geosynchronous belt only (D-103)."""
    from app.core import filter_spec
    from app.core.home_now import HOME_ORBITS
    from app.helper.helper__app_data import sidebar_filter_spec
    from app.helper.helper__filter_display import default_controls
    return filter_spec.validate(sidebar_filter_spec(**{**default_controls(), "orbit": list(HOME_ORBITS)}))


def home_globe_records(objects_records, spec):
    """The objects the spec selects (by the server's filter spec, held to the same conformance cases as the
    browser's, D-034), of the types the globe draws, in record order."""
    from app.core import filter_spec
    keep = set(filter_spec.select_ids(spec, objects_records))
    return [r for r in objects_records
            if r.get("satcat_id") in keep and r.get("object_type") in SHOWN_TYPES]


def home_globe_document(objects_doc, spec):
    records = home_globe_records(objects_doc["records"], spec)
    envelope = {k: objects_doc.get(k) for k in ("generated_at", "run_id", "attribution", "caution")}
    return {"dataset": "home_globe", "derived_from": "objects", **envelope, "key": "satcat_id",
            "count": len(records), "fields": FIELDS, "columns": {f: [r.get(f) for r in records] for f in FIELDS}}


def home_globe_dataset(objects_doc, spec):
    """(the dataset as the app serves it: {encoding: bytes}, its version). The version is the start of the SHA-256 of
    the uncompressed document, the same for every encoding: it changes whenever the content does (each pipeline run
    publishes new element sets)."""
    body = json.dumps(home_globe_document(objects_doc, spec), separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")
    version = hashlib.sha256(body).hexdigest()[:16]
    return {"br": brotli.compress(body, quality=9), "gzip": gzip.compress(body, 6)}, version

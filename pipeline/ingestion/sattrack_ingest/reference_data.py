"""Reference data for the Passes page (D-082, amended 8 Dec 2026): IANA time zones, Natural Earth's populated places
and NOAA's World Magnetic Model, each a fixed version from its publisher, pinned in config.REFERENCE_FILES.

Ingest (run_pipeline.py step 2, `ingest:reference`; holds no dbt unit):
  * for each pin, the warehouse's copy (schema reference_data, table source_file: one row per dataset, the
    publisher's file as downloaded, with its version, address and SHA-256) is reused when its version, address and
    SHA-256 are the pin's: no request. Otherwise the file is downloaded from the pin's address (HTTPS, config.REFERENCE_HOSTS only), checked
    against the pin's SHA-256 and read by its transform once; only then does it replace the row;
  * a failure (network, wrong hash, a file the transform can't read) keeps the row that is there, so the last good
    version stays published. Never raises: the stage reports "warn" naming the dataset, and the next run tries again.
    The warehouse travels from run to run (infra/state/sattrack_state.py), so a pin is downloaded once.

Export (scripts/export_app_csvs.py): `records(dataset, body)` turns the stored file into the dataset's records and
envelope fields; the export validates them against app/contracts/<dataset>.schema.json and publishes them like the
other browser datasets, with the source's version and SHA-256 in the manifest.

Transforms (the publisher's file in, records out; field names are the app's, documented in the contracts):
  zones   tz_zones: zone1970.tab and zone.tab (zone.tab's one-country rows win), then 'backward' links
  places  naturalearth_places: name, iso_a2, the point's coordinates, pop_max
  wmm     wmm_cof: WMM.COF's epoch and model name, then the 90 coefficients of a degree-12 model
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import tarfile
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone

from . import audit
from .config import REFERENCE_FILES, REFERENCE_HOSTS, REFERENCE_MAX_BYTES, RunContext, ReferenceFile

SCHEMA = "reference_data"
TABLE = f"{SCHEMA}.source_file"
USER_AGENT = "SatTrack-pipeline/0.1 (+https://github.com/pseud-acc/SatTrack)"
MIN_ZONES = 300      # a time zone table with fewer names than this was not read properly
MIN_PLACES = 5000    # a place list with fewer than this was not read properly (Natural Earth 5.1.2: 7,342)


class ReferenceError(Exception):
    """A reference file that must not be published: keep the last good copy."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_pin(pin: ReferenceFile) -> None:
    """A pin must name its version in an HTTPS address on a listed host, with a 64-digit SHA-256."""
    parts = urllib.parse.urlparse(pin.url)
    if parts.scheme != "https" or parts.hostname not in REFERENCE_HOSTS:
        raise ReferenceError(f"{pin.dataset}: refusing {pin.url}: only https://{'|'.join(sorted(REFERENCE_HOSTS))}")
    if pin.version not in pin.url:
        raise ReferenceError(f"{pin.dataset}: the address must name the version, so it never serves different bytes")
    if not re.fullmatch(r"[0-9a-f]{64}", pin.sha256):
        raise ReferenceError(f"{pin.dataset}: sha256 must be 64 hex digits")
    if pin.dataset not in TRANSFORMS:
        raise ReferenceError(f"{pin.dataset}: no transform")


def download(pin: ReferenceFile) -> bytes:
    """The pinned file's bytes (not yet verified). One request, no retries: the next run tries again."""
    check_pin(pin)
    req = urllib.request.Request(pin.url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read(REFERENCE_MAX_BYTES + 1)
    if len(data) > REFERENCE_MAX_BYTES:
        raise ReferenceError(f"{pin.dataset}: {pin.url} is larger than {REFERENCE_MAX_BYTES} bytes")
    return data


# ---- transforms: the publisher's file in, (records, extra envelope fields) out ----------------------------------

def _tar_text(data: bytes, name: str) -> str:
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        member = tar.getmember(name)
        if not member.isfile():
            raise ReferenceError(f"{name} is not a regular file")
        return tar.extractfile(member).read().decode("utf-8")


def _iso6709(text: str) -> tuple[float, float]:
    """'+513030-0000731' or '+4230+00131' (zone.tab's latitude and longitude) as degrees, rounded to 0.01."""
    m = re.fullmatch(r"([+-])(\d{2})(\d{2})(\d{2})?([+-])(\d{3})(\d{2})(\d{2})?", text)
    if not m:
        raise ReferenceError(f"unreadable coordinates {text!r}")
    lat = (int(m[2]) + int(m[3]) / 60 + int(m[4] or 0) / 3600) * (-1 if m[1] == "-" else 1)
    lon = (int(m[6]) + int(m[7]) / 60 + int(m[8] or 0) / 3600) * (-1 if m[5] == "-" else 1)
    return round(lat, 2), round(lon, 2)


def tz_zones(data: bytes) -> tuple[list[dict], dict]:
    """IANA Time Zone Database (public domain): for each time zone name a browser can report, the zone's principal
    place and its coordinates, from zone.tab and zone1970.tab (the tables the database publishes for choosing a zone).
    Older names ('backward' links, e.g. Asia/Calcutta) get the entry of the zone they point to. The place's name is
    the last part of the zone's name, as the database's theory file defines it."""
    zones = {}
    for table in ("zone1970.tab", "zone.tab"):   # zone.tab last: its one-country rows win where both list a zone
        for line in _tar_text(data, table).splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            cols = line.split("\t")
            lat, lon = _iso6709(cols[1])
            zones[cols[2]] = {"place": cols[2].split("/")[-1].replace("_", " "), "country": cols[0].split(",")[0],
                              "latitude": lat, "longitude": lon}
    for line in _tar_text(data, "backward").splitlines():
        cols = line.split()
        if len(cols) >= 3 and cols[0] == "Link" and cols[2] not in zones and cols[1] in zones:
            zones[cols[2]] = zones[cols[1]]
    if len(zones) < MIN_ZONES:
        raise ReferenceError(f"zones: only {len(zones)} zones read")
    return [{"zone": z, **zones[z]} for z in sorted(zones)], {}


def _country(code) -> str | None:
    """Natural Earth's two-letter ISO code, or None where it has none ('-99': e.g. Kosovo, Somaliland)."""
    return code if isinstance(code, str) and re.fullmatch(r"[A-Z]{2}", code) else None


def naturalearth_places(data: bytes) -> tuple[list[dict], dict]:
    """Natural Earth 1:10m Populated Places, simple (public domain): each place's Natural Earth id, name, country
    code, coordinates (rounded to 0.01 degrees) and population, sorted by id. The fields are Natural Earth's own:
    `ne_id`, `name`, `iso_a2` (None where Natural Earth gives '-99'), the point's coordinates (the geometry: the
    `latitude` and `longitude` attributes are older and some are tens of km off, e.g. Lisburn) and `pop_max` (its
    population estimate, the larger of the city and its urban area; 0 where it has none)."""
    doc = json.loads(data.decode("utf-8"))
    places = []
    for feature in doc.get("features", []):
        props, geom = feature.get("properties") or {}, feature.get("geometry") or {}
        if geom.get("type") != "Point" or not props.get("name") or not isinstance(props.get("ne_id"), int):
            raise ReferenceError(f"places: a place without an id, a name or a point: {props.get('ne_id')!r}")
        lon, lat = geom["coordinates"][:2]
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ReferenceError(f"places: {props['name']!r} has coordinates out of range")
        places.append({"ne_id": props["ne_id"], "name": props["name"], "country": _country(props.get("iso_a2")),
                       "latitude": round(lat, 2), "longitude": round(lon, 2),
                       "population": max(int(props.get("pop_max") or 0), 0)})
    if len(places) < MIN_PLACES:
        raise ReferenceError(f"places: only {len(places)} places read")
    places.sort(key=lambda p: p["ne_id"])
    return places, {}


def wmm_cof(data: bytes) -> tuple[list[dict], dict]:
    """NOAA's World Magnetic Model coefficient archive (public domain): the model's name and epoch from WMM.COF's
    first line, then one record per coefficient: degree n, order m, g and h (nT) and their yearly change (nT/year),
    as the file gives them. The rows end at the file's line of nines."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = [n for n in z.namelist() if n.rsplit("/", 1)[-1] == "WMM.COF"]
        if len(names) != 1:
            raise ReferenceError(f"wmm: expected one WMM.COF in the archive, found {len(names)}")
        lines = z.read(names[0]).decode("ascii").splitlines()
    head = lines[0].split()
    epoch, model, released = float(head[0]), head[1], head[2]
    rows = []
    for line in lines[1:]:
        cols = line.split()
        if not cols or cols[0].startswith("9999"):
            break
        if len(cols) != 6:
            raise ReferenceError(f"wmm: a coefficient row with {len(cols)} columns")
        rows.append({"n": int(cols[0]), "m": int(cols[1]), "g": float(cols[2]), "h": float(cols[3]),
                     "g_change": float(cols[4]), "h_change": float(cols[5])})
    degree = max((r["n"] for r in rows), default=0)
    if degree != 12 or len(rows) != degree * (degree + 3) // 2:
        raise ReferenceError(f"wmm: expected the 90 coefficients of a degree-12 model, read {len(rows)}")
    rows.sort(key=lambda r: (r["n"], r["m"]))
    return rows, {"model": {"name": model, "epoch": epoch, "released": released, "valid_until": epoch + 5,
                            "degree": degree}}


TRANSFORMS = {"zones": tz_zones, "places": naturalearth_places, "wmm": wmm_cof}
# Each dataset's key (unique and sorted in the published file) and credit line
KEYS = {"zones": "zone", "places": "ne_id", "wmm": ["n", "m"]}


def records(dataset: str, body: bytes) -> tuple[list[dict], dict]:
    """(records, extra envelope fields) of a stored reference file."""
    return TRANSFORMS[dataset](body)


def pin_for(dataset: str) -> ReferenceFile:
    (pin,) = [p for p in REFERENCE_FILES if p.dataset == dataset]
    return pin


# ---- the warehouse's copy ----------------------------------------------------------------------------------------

def ensure_table(con) -> None:
    con.execute(f"create schema if not exists {SCHEMA}")
    con.execute(f"""create table if not exists {TABLE} (
        dataset varchar primary key, publisher varchar, title varchar, version varchar, url varchar,
        sha256 varchar, licence varchar, homepage varchar, bytes bigint, body blob,
        fetched_at varchar, run_id varchar)""")


def stored(con, dataset: str) -> dict | None:
    """The warehouse's copy of a dataset's file ({version, url, sha256, ..., body}), or None."""
    exists = con.execute("select count(*) from duckdb_tables() where database_name = current_database() "
                         "and schema_name = ? and table_name = 'source_file'", [SCHEMA]).fetchone()[0]
    if not exists:
        return None
    cur = con.execute(f"select * from {TABLE} where dataset = ?", [dataset])
    row = cur.fetchone()
    return dict(zip([d[0] for d in cur.description], row)) if row else None


def ingest_reference_data(con, ops, ctx: RunContext, pins=None, fetch=download) -> dict:
    """Bring each pinned file into the warehouse (see the module docstring). Returns the stage's rows:
    {dataset: "unchanged" | "downloaded" | "failed: ..."}, with stage_status "warn" and a reason when any failed."""
    ensure_table(con)
    out, failed = {}, []
    for pin in (REFERENCE_FILES if pins is None else pins):
        have = stored(con, pin.dataset)
        if have and (have["version"], have["sha256"], have["url"]) == (pin.version, pin.sha256, pin.url):
            out[pin.dataset] = "unchanged"
            continue
        t0, data, error = time.time(), b"", None
        try:
            check_pin(pin)
            data = fetch(pin)
            if sha256(data) != pin.sha256:
                raise ReferenceError(f"{pin.dataset} {pin.version}: SHA-256 mismatch: expected {pin.sha256}, "
                                     f"got {sha256(data)}")
            n = len(records(pin.dataset, data)[0])   # the file must also read: never store one that can't publish
            con.execute(f"delete from {TABLE} where dataset = ?", [pin.dataset])
            con.execute(f"insert into {TABLE} values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        [pin.dataset, pin.publisher, pin.title, pin.version, pin.url, pin.sha256, pin.licence,
                         pin.homepage, len(data), data, datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         ctx.run_id])
            out[pin.dataset] = "downloaded"
        except Exception as exc:  # noqa: BLE001 - recorded; the last good copy stays
            error = audit.scrub(f"{type(exc).__name__}: {exc}")[:300]
            n = 0
            kept = f"kept {have['version']}" if have else "nothing to keep"
            out[pin.dataset] = f"failed ({kept}): {error}"
            failed.append(pin.dataset)
        if ops is not None:
            audit.record_call(ops, ctx.run_id, source="reference", target_table=f"{TABLE}:{pin.dataset}",
                              url=pin.url, started_at=datetime.fromtimestamp(t0, timezone.utc),
                              duration_s=time.time() - t0, http_status=None, bytes=len(data), rows=n, retries=0,
                              flag_skipped_fresh=0, error=error)
    if failed:
        out["stage_status"] = "warn"
        out["reason"] = f"reference data not updated: {', '.join(failed)} (the last good copy stays)"
    return out

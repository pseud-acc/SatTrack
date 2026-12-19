"""Orbit history and recent manoeuvres for the browser (decisions D-102 and D-106).

GET /data/history/<satcat_id>.json joins an object's frozen file (`app/history/frozen/<id>.json.br`: its daily
history to the end of the last closed month, with its manoeuvres) and its recent block
(`app/history/recent/<id % 128>.json.br`: every object's days since then), plus any manoeuvre of the last 30 days
from the recent-manoeuvres file, into one document (contract: app/contracts/orbit_history.schema.json).

GET /data/recent_manoeuvres.json serves the pipeline's recent-manoeuvres file as published (Brotli or gzip, like the
other datasets; contract: app/contracts/recent_manoeuvres.schema.json).

Both are held back until the pages ship: unless SATTRACK_ORBIT_CHANGES is "1" they answer 404, as if they did not
exist, so nothing is public early (as close passes were held, D-098).

Files are read on demand from the private bucket (SATTRACK_S3_BUCKET, the app's read-only key reads `app/*`) or from
SATTRACK_APP_DATA_DIR/history locally, and kept in a per-worker cache capped at 8 MB of compressed bytes (D-102
decision 4). `app/history/index.json` names the current build; it is re-read at most every 5 minutes, and every
cached file is keyed by the build stamp it belongs to, so a new build is picked up without a restart. A missing file
means "no history for this object" (404 with a short JSON message), never a server error; a bucket that cannot be
read gives 503.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import threading
import time
from collections import OrderedDict

import brotli

FLAG = "SATTRACK_ORBIT_CHANGES"
PREFIX = "app/history/"
CACHE_BYTES = 8 * 1024 * 1024   # D-102 decision 4: 8 MB per worker
INDEX_TTL_S = 300
RECENT_BLOCKS = 128
DAY_FIELDS = ("day", "mean_height_km", "min_perigee_km", "max_apogee_km", "mean_inclination_deg", "sets")


class Unavailable(Exception):
    """The history files could not be read (not the same as an object having no history)."""


def enabled() -> bool:
    return os.environ.get(FLAG) == "1"


class _Source:
    """Reads `history/<rel>` from S3 or a local folder. Returns bytes, or None when the file does not exist."""

    def __init__(self):
        self.bucket = os.environ.get("SATTRACK_S3_BUCKET")
        self.data_dir = os.environ.get("SATTRACK_APP_DATA_DIR")
        self._client = None

    def read(self, rel: str) -> bytes | None:
        if self.bucket:
            from botocore.exceptions import ClientError
            try:
                if self._client is None:
                    import boto3
                    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "eu-west-1"
                    self._client = boto3.client("s3", region_name=region)
                return self._client.get_object(Bucket=self.bucket, Key=PREFIX + rel)["Body"].read()
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404", "NotFound"):
                    return None
                raise Unavailable(type(exc).__name__) from None
            except Exception as exc:  # noqa: BLE001 - reported by type only, never the bucket or keys
                raise Unavailable(type(exc).__name__) from None
        if self.data_dir:
            path = os.path.join(self.data_dir, "history", *rel.split("/"))
            if not os.path.exists(path):
                return None
            with open(path, "rb") as fh:
                return fh.read()
        return None


class _Cache:
    """A byte-capped LRU of compressed files, keyed by (build stamp, relative path). Thread-safe (gunicorn threads)."""

    def __init__(self, cap: int = CACHE_BYTES):
        self.cap, self.size = cap, 0
        self.items: OrderedDict[tuple[str, str], bytes | None] = OrderedDict()
        self.lock = threading.Lock()

    def get(self, key):
        with self.lock:
            if key in self.items:
                self.items.move_to_end(key)
                return True, self.items[key]
        return False, None

    def put(self, key, body: bytes | None) -> None:
        n = len(body) if body else 0
        if n > self.cap:
            return
        with self.lock:
            if key in self.items:
                return
            self.items[key] = body
            self.size += n
            while self.size > self.cap and self.items:
                _, old = self.items.popitem(last=False)
                self.size -= len(old) if old else 0


_state = {"source": None, "cache": _Cache(), "index": None, "index_at": 0.0}
_index_lock = threading.Lock()


def reset() -> None:
    """Forget the cache and the source (tests; a data reload)."""
    _state.update(source=None, cache=_Cache(), index=None, index_at=0.0)


def _source() -> _Source:
    if _state["source"] is None:
        _state["source"] = _Source()
    return _state["source"]


def _index() -> dict | None:
    with _index_lock:
        if _state["index"] is None or time.monotonic() - _state["index_at"] >= INDEX_TTL_S:
            body = _source().read("index.json")
            _state["index"] = json.loads(body) if body else None
            _state["index_at"] = time.monotonic()
        return _state["index"]


def _file(stamp: str, rel: str) -> bytes | None:
    hit, body = _state["cache"].get((stamp, rel))
    if hit:
        return body
    body = _source().read(rel)
    _state["cache"].put((stamp, rel), body)
    return body


def _doc(body: bytes | None) -> dict | None:
    return json.loads(brotli.decompress(body)) if body else None


def history_document(satcat_id: int) -> dict | None:
    """The joined history of one object, or None when there is none. Raises Unavailable if files can't be read."""
    index = _index()
    if not index:
        return None
    frozen_stamp = f"frozen:{index.get('frozen_through')}"
    run_stamp = f"run:{index.get('generated_at')}"
    frozen = _doc(_file(frozen_stamp, f"frozen/{satcat_id}.json.br"))
    block = _doc(_file(run_stamp, f"recent/{satcat_id % RECENT_BLOCKS}.json.br"))
    recent_days = (block or {}).get("objects", {}).get(str(satcat_id))
    if frozen is None and recent_days is None:
        return None
    days = {f: list((frozen or {}).get("days", {}).get(f, [])) for f in DAY_FIELDS}
    last = days["day"][-1] if days["day"] else ""
    if recent_days:
        keep = [i for i, d in enumerate(recent_days["day"]) if d > last]
        for f in DAY_FIELDS:
            days[f] += [recent_days[f][i] for i in keep]
    manoeuvres = list((frozen or {}).get("manoeuvres", []))
    through = index.get("frozen_through")
    rm = _doc(_file(run_stamp, "recent_manoeuvres.json.br"))
    seen = {m["window_end"] for m in manoeuvres}
    for r in (rm or {}).get("records", []):
        if r["satcat_id"] == satcat_id and (through is None or r["window_end"][:10] > through) \
                and r["window_end"] not in seen:
            manoeuvres.append({k: r[k] for k in ("window_start", "window_end", "orbit_class", "height_change_km",
                                                  "size_uncertainty_km", "inclination_change_deg", "height_before_km",
                                                  "height_after_km", "trigger")})
    manoeuvres.sort(key=lambda m: m["window_end"])
    attribution: list[str] = []
    for part in (frozen, block, rm if manoeuvres else None):
        for line in (part or {}).get("attribution", []):
            if line not in attribution:
                attribution.append(line)
    return {"dataset": "orbit_history", "schema": 1, "satcat_id": satcat_id, "frozen_through": through,
            "generated_at": index.get("generated_at"), "thresholds_version": index.get("thresholds_version"),
            "attribution": attribution or ["Orbital data: USSPACECOM via Space-Track.org"],
            "caution": "Public element sets must not be used for conjunction (collision) assessment.",
            "days": days, "manoeuvres": manoeuvres}


def recent_manoeuvres_bytes(encoding: str) -> bytes | None:
    """The published recent-manoeuvres file in `encoding` ('br' or 'gzip'), or None when there is none."""
    index = _index()
    if not index:
        return None
    stamp = f"run:{index.get('generated_at')}"
    return _file(stamp, "recent_manoeuvres.json.br" if encoding == "br" else "recent_manoeuvres.json.gz")


# --------------------------------------------------------------------------------------------- routes
def register_history_routes(server):
    """Add GET /data/history/<satcat_id>.json and GET /data/recent_manoeuvres.json (404 unless the flag is on)."""
    from flask import Response, abort, request
    from werkzeug.http import parse_etags

    from app.core.data_files import choose_encoding

    def _json_response(body: bytes, status: int = 200):
        etag = hashlib.sha256(body).hexdigest()
        headers = {"ETag": f'"{etag}"', "Cache-Control": "no-cache"}
        inm = request.headers.get("If-None-Match")
        if status == 200 and inm and parse_etags(inm).contains_weak(etag):
            return Response(status=304, headers=headers)
        return Response(body, status=status, mimetype="application/json", headers=headers)

    @server.route("/data/history/<int:satcat_id>.json")
    def serve_history(satcat_id):
        if not enabled():
            abort(404)
        try:
            doc = history_document(satcat_id)
        except Unavailable:
            return Response(b'{"error":"orbit history is unavailable just now"}', status=503,
                            mimetype="application/json", headers={"Retry-After": "60"})
        if doc is None:
            return Response(b'{"error":"no history for this object"}', status=404, mimetype="application/json")
        return _json_response(json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))

    @server.route("/data/recent_manoeuvres.json")
    def serve_recent_manoeuvres():
        if not enabled():
            abort(404)
        enc = choose_encoding(request.headers.get("Accept-Encoding"), {"br": 1, "gzip": 1})
        if enc is None:
            return Response("Not Acceptable\n", status=406, mimetype="text/plain", headers={"Vary": "Accept-Encoding"})
        try:
            body = recent_manoeuvres_bytes("br" if enc == "br" else "gzip")
        except Unavailable:
            return Response(b'{"error":"recent manoeuvres are unavailable just now"}', status=503,
                            mimetype="application/json", headers={"Retry-After": "60"})
        if body is None:
            abort(404)
        etag = hashlib.sha256(body).hexdigest() + ("-identity" if enc == "identity" else "")
        headers = {"ETag": f'"{etag}"', "Cache-Control": "no-cache", "Vary": "Accept-Encoding"}
        inm = request.headers.get("If-None-Match")
        if inm and parse_etags(inm).contains_weak(etag):
            return Response(status=304, headers=headers)
        if enc == "identity":
            body = gzip.decompress(body)
        else:
            headers["Content-Encoding"] = enc
        return Response(body, status=200, mimetype="application/json", headers=headers)

"""Close-pass history day files for the browser (decision D-111).

GET /data/close_passes/history/<YYYY-MM-DD>.json serves one UTC day of close-pass events (each pass's prediction and
its re-screen about a day later; contract app/contracts/close_pass_history_day.schema.json), exactly as the pipeline
compressed it: Brotli when the browser accepts it, else gzip, else (rare) decompressed.

Which days exist comes from the `close_pass_history_index` dataset, held in memory with the other datasets and pinned
by the same pointer (app/core/state.py): a day not in the index answers 404, as does every day while no index is
published. The index also gives each file's SHA-256: a file read from the private bucket (SATTRACK_S3_BUCKET, the
app's read-only key reads `app/*`) or from SATTRACK_APP_DATA_DIR/close_passes/history locally must match it, or the
request gets 503 (the files and the index are being published; never a mix of two runs). Files are kept in a
per-worker cache capped at 4 MB of compressed bytes (D-111 section 6, about five days in both encodings), keyed by
their SHA-256, so a new version of an open day is fetched once the pointer names it. No history is held in memory
beyond the cache and the index.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import threading

from app.core.orbit_history import Unavailable, _Cache

INDEX = "close_pass_history_index"
PREFIX = "app/close_passes/history/"
CACHE_BYTES = 4 * 1024 * 1024   # D-111 section 6: 4 MB per worker
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class _Source:
    """Reads `close_passes/history/<name>` from S3 or a local folder: bytes, or None when it does not exist."""

    def __init__(self):
        self.bucket = os.environ.get("SATTRACK_S3_BUCKET")
        self.data_dir = os.environ.get("SATTRACK_APP_DATA_DIR")
        self._client = None

    def read(self, name: str) -> bytes | None:
        if self.bucket:
            from botocore.exceptions import ClientError
            try:
                if self._client is None:
                    import boto3
                    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "eu-west-1"
                    self._client = boto3.client("s3", region_name=region)
                return self._client.get_object(Bucket=self.bucket, Key=PREFIX + name)["Body"].read()
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404", "NotFound"):
                    return None
                raise Unavailable(type(exc).__name__) from None
            except Exception as exc:  # noqa: BLE001 - reported by type only, never the bucket or keys
                raise Unavailable(type(exc).__name__) from None
        if self.data_dir:
            path = os.path.join(self.data_dir, "close_passes", "history", name)
            if not os.path.exists(path):
                return None
            with open(path, "rb") as fh:
                return fh.read()
        return None


_state = {"source": None, "cache": _Cache(CACHE_BYTES), "index": (None, None)}
_lock = threading.Lock()


def reset() -> None:
    """Forget the cache, the parsed index and the source (tests)."""
    _state.update(source=None, cache=_Cache(CACHE_BYTES), index=(None, None))


def _source() -> _Source:
    if _state["source"] is None:
        _state["source"] = _Source()
    return _state["source"]


def index_days(datasets: dict) -> dict | None:
    """{day: index record} from the loaded index dataset ({name: {encoding: {"body", "sha256"}}}), or None when no
    index is published. Parsed once per version (its SHA-256)."""
    entry = (datasets or {}).get(INDEX, {}).get("gzip")
    if not entry:
        return None
    with _lock:
        sha, days = _state["index"]
        if sha != entry["sha256"]:
            doc = json.loads(gzip.decompress(entry["body"]))
            days = {r["day"]: r for r in doc.get("records", [])}
            _state["index"] = (entry["sha256"], days)
        return days


def day_bytes(row: dict, day: str, enc: str) -> bytes | None:
    """The day's file in `enc` ('br' or 'gz'), checked against the index's SHA-256. None if missing; raises
    Unavailable when it can't be read or does not match the index."""
    sha = row[f"{enc}_sha256"]
    hit, body = _state["cache"].get((sha, enc))
    if hit:
        return body
    body = _source().read(f"{day}.json.{enc}")
    if body is None:
        return None
    if hashlib.sha256(body).hexdigest() != sha:
        raise Unavailable("the day file does not match the published index")
    _state["cache"].put((sha, enc), body)
    return body


def register_close_pass_history_routes(server):
    """Add GET /data/close_passes/history/<YYYY-MM-DD>.json (404 for a day not in the index)."""
    from flask import Response, abort, request
    from werkzeug.http import parse_etags

    from app.core.data_files import choose_encoding
    from app.core.state import get_app_data

    @server.route("/data/close_passes/history/<day>.json")
    def serve_close_pass_history_day(day):
        if not DAY.match(day):
            abort(404)
        days = index_days(get_app_data()["data"].get("datasets", {}))
        row = (days or {}).get(day)
        if row is None:
            abort(404)
        enc = choose_encoding(request.headers.get("Accept-Encoding"), {"br": 1, "gzip": 1})
        if enc is None:
            return Response("Not Acceptable\n", status=406, mimetype="text/plain", headers={"Vary": "Accept-Encoding"})
        file_enc = "br" if enc == "br" else "gz"
        etag = row[f"{file_enc}_sha256"] + ("-identity" if enc == "identity" else "")
        headers = {"ETag": f'"{etag}"', "Cache-Control": "no-cache", "Vary": "Accept-Encoding"}
        inm = request.headers.get("If-None-Match")
        if inm and parse_etags(inm).contains_weak(etag):
            return Response(status=304, headers=headers)
        try:
            body = day_bytes(row, day, file_enc)
        except Unavailable:
            return Response(b'{"error":"close-pass history is unavailable just now"}', status=503,
                            mimetype="application/json", headers={"Retry-After": "60"})
        if body is None:
            return Response(b'{"error":"close-pass history is unavailable just now"}', status=503,
                            mimetype="application/json", headers={"Retry-After": "60"})
        if enc == "identity":
            body = gzip.decompress(body)
        else:
            headers["Content-Encoding"] = enc   # also tells flask-compress to leave the body alone
        return Response(body, status=200, mimetype="application/json", headers=headers)

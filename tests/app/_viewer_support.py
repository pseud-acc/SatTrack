"""Helpers for the Cesium viewer's server-side tests (roadmap 3.2).

- make_fake_vendor(): a small stand-in for static/vendor with a manifest for the committed vendor/cesium.lock, so
  the server side can be tested without downloading Cesium (the browser tests use the real files).
- viewer_app(): the app built in a separate Python process with a given vendor folder (the folder is read when
  run_app is imported, once per process), e.g. one that is missing.
"""
import gzip
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROBE = Path(__file__).with_name("_viewer_probe.py")


def make_fake_vendor(directory):
    import brotli

    directory = Path(directory)
    lock = (REPO_ROOT / "vendor" / "cesium.lock").read_bytes()
    files = {"cesium-1.147.0/index.js": b"export const CesiumWidget = 1;\n" * 50,
             "cesium-1.147.0/Assets/Textures/NaturalEarthII/0/0/0.jpg": b"\xff\xd8\xff fake jpeg",
             "satellite.js-7.1.0/dist/io.js": b"export function json2satrec() {}\n",
             # reference data (D-082): what vendor/fetch.py's tz_zones transform writes, cut to one zone
             "tzdata-2026f/zones.json": json.dumps({"zones": {"Europe/London": {
                 "place": "London", "country": "GB", "latitude": 51.51, "longitude": -0.13}}}).encode(),
             "wmm-2025/wmm.json": json.dumps({"model": "WMM-2025", "epoch": 2025.0, "degree": 12,
                                              "coefficients": [[1, 0, -29351.8, 0.0, 12.0, 0.0]]}).encode()}
    manifest = {"schema": 1, "lock_sha256": hashlib.sha256(lock).hexdigest(), "files": {},
                "packages": [{"name": "cesium", "version": "1.147.0", "dest": "cesium-1.147.0"},
                             {"name": "satellite.js", "version": "7.1.0", "dest": "satellite.js-7.1.0"}],
                "data": [{"name": "tzdata", "version": "2026f", "dest": "tzdata-2026f",
                          "files": ["tzdata-2026f/zones.json"]},
                         {"name": "wmm", "version": "2025", "dest": "wmm-2025", "files": ["wmm-2025/wmm.json"]}]}
    for rel, body in files.items():
        path = directory / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        entry = {"sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body), "encodings": {}}
        if rel.endswith(".js") and len(body) > 200:
            for enc, suffix, comp in (("br", ".br", brotli.compress(body)), ("gzip", ".gz", gzip.compress(body))):
                (directory / (rel + suffix)).write_bytes(comp)
                entry["encodings"][enc] = {"sha256": hashlib.sha256(comp).hexdigest(), "bytes": len(comp)}
        manifest["files"][rel] = entry
    (directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return directory


def viewer_app(vendor_dir):
    """What the app serves with `vendor_dir` as its vendor folder: see _viewer_probe.py for the keys."""
    env = dict(os.environ, SATTRACK_VENDOR_DIR=str(vendor_dir),
               SATTRACK_APP_DATA_DIR=str(REPO_ROOT / "tests" / "app_data"), PYTHONIOENCODING="utf-8")
    env.pop("SATTRACK_S3_BUCKET", None)
    out = subprocess.run([sys.executable, str(PROBE)], cwd=REPO_ROOT, env=env, capture_output=True, text=True,
                         encoding="utf-8", timeout=300)
    assert out.returncode == 0, out.stderr[-3000:]
    return json.loads(out.stdout.strip().splitlines()[-1])

"""Fetch, verify and extract the self-hosted viewer packages pinned in vendor/cesium.lock (decision D-014).

    python vendor/fetch.py [--cache DIR] [--out DIR]     download (or reuse the cache), verify, extract, write manifest
    python vendor/fetch.py --check [--out DIR]           verify the extracted files against the manifest; no network

Run by the Heroku build (bin/post_compile), CI's Heroku-identical build and the browser tests. For each package in the
lock it gets the npm tarball (from --cache when a copy there still matches its hash), checks the tarball's sha512
against the lock's `integrity`, extracts only the files the lock lists into <out>/<dest>/, writes pre-compressed
Brotli and gzip copies of text files (the app serves those, like the data files: D-012) and records every file's
SHA-256 in <out>/manifest.json. Any mismatch or error exits non-zero, which fails the build: the live release stays.

The output is rebuilt in a temporary folder and swapped in at the end, so a failed run never leaves half a vendor
folder. When the manifest already matches the lock and every file verifies, nothing is downloaded.

Reference data (decision D-082, the pass predictor): a `[[data]]` entry in the lock is one file from its publisher at
a versioned address, pinned by its SHA-256. The download itself is never served: a named transform in this file
(TRANSFORMS) turns it into the small JSON file the browser reads, written to <out>/<dest>/ and listed in the manifest
like any other file. The publishers' hosts are in DATA_HOSTS.

Standard library plus `brotli` (an app dependency). No credentials; the only hosts contacted are the npm registry and
the data publishers in DATA_HOSTS.
"""
import argparse
import base64
import gzip
import hashlib
import io
import json
import re
import shutil
import sys
import tarfile
import tomllib
import zipfile
import urllib.parse
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
LOCK = REPO_ROOT / "vendor" / "cesium.lock"
OUT = REPO_ROOT / "static" / "vendor"
MANIFEST = "manifest.json"
ALLOWED_HOSTS = {"registry.npmjs.org"}
COMPRESS = {".js", ".css", ".json", ".md"}   # text files served pre-compressed (images are already compressed)
MAX_TARBALL = 100_000_000                    # bytes: refuse anything absurdly large (Cesium 1.147.0 is 23.4 MB)
# Reference data (D-082): the publishers' own hosts, one versioned file each, pinned by SHA-256 in the lock
DATA_HOSTS = {"data.iana.org",               # IANA Time Zone Database releases
              "www.ncei.noaa.gov"}           # NOAA NCEI: the World Magnetic Model's coefficient file (D-083)
MAX_DATA = 20_000_000                        # bytes (tzdata2026f.tar.gz is 0.5 MB)
MIN_ZONES = 300                              # a time zone table with fewer names than this was not read properly


class VendorError(Exception):
    """Anything that must fail the build."""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_lock(path=LOCK):
    raw = Path(path).read_bytes()
    lock = tomllib.loads(raw.decode("utf-8"))
    if lock.get("schema") != 1:
        raise VendorError(f"{path}: unknown schema {lock.get('schema')!r}")
    for pkg in lock.get("package", []):
        for key in ("name", "version", "tarball", "integrity", "dest", "files"):
            if not pkg.get(key) and key != "strip":
                raise VendorError(f"{path}: package {pkg.get('name')!r} has no {key}")
        if not re.fullmatch(r"[A-Za-z0-9._-]+", pkg["dest"]) or pkg["version"] not in pkg["dest"]:
            raise VendorError(f"{path}: dest {pkg['dest']!r} must be one folder name that includes the version")
        for patch in pkg.get("patch", []):
            if set(patch) != {"file", "find", "replace"} or not patch["file"] or not patch["find"]:
                raise VendorError(f"{path}: package {pkg['name']!r}: a patch needs exactly file, find and replace")
    for entry in lock.get("data", []):
        for key in ("name", "version", "url", "sha256", "licence", "dest", "transform"):
            if not entry.get(key):
                raise VendorError(f"{path}: data {entry.get('name')!r} has no {key}")
        if not re.fullmatch(r"[A-Za-z0-9._-]+", entry["dest"]) or entry["version"] not in entry["dest"]:
            raise VendorError(f"{path}: dest {entry['dest']!r} must be one folder name that includes the version")
        if entry["version"] not in entry["url"]:
            raise VendorError(f"{path}: data {entry['name']!r}: the address must name the version, so it never "
                              f"serves different bytes")
        if not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]):
            raise VendorError(f"{path}: data {entry['name']!r}: sha256 must be 64 hex digits")
        if entry["transform"] not in TRANSFORMS:
            raise VendorError(f"{path}: data {entry['name']!r}: unknown transform {entry['transform']!r}")
    return lock, sha256(raw)


def check_integrity(data, integrity):
    """npm's Subresource-Integrity style 'sha512-<base64>'."""
    algo, _, expected = integrity.partition("-")
    if algo != "sha512":
        raise VendorError(f"unsupported integrity algorithm {algo!r} (expected sha512)")
    got = base64.b64encode(hashlib.sha512(data).digest()).decode()
    if got != expected:
        raise VendorError(f"integrity mismatch: expected sha512-{expected}, got sha512-{got}")


def download(url, hosts=ALLOWED_HOSTS, limit=MAX_TARBALL):
    host = urllib.parse.urlparse(url).hostname
    if urllib.parse.urlparse(url).scheme != "https" or host not in hosts:
        raise VendorError(f"refusing to download from {url}: only https://{'|'.join(sorted(hosts))}")
    req = urllib.request.Request(url, headers={"User-Agent": "sattrack-vendor-fetch"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read(limit + 1)
    if len(data) > limit:
        raise VendorError(f"{url} is larger than {limit} bytes")
    return data


def download_data(url):
    """A reference data file from its publisher (D-082): only the hosts in DATA_HOSTS, over HTTPS."""
    return download(url, DATA_HOSTS, MAX_DATA)


def get_tarball(pkg, cache_dir, fetch=download):
    """The package's tarball bytes, verified. A cached copy is used only if it still matches the lock."""
    cached = Path(cache_dir) / f"{pkg['name']}-{pkg['version']}.tgz" if cache_dir else None
    if cached and cached.is_file():
        data = cached.read_bytes()
        try:
            check_integrity(data, pkg["integrity"])
            print(f"  {pkg['name']} {pkg['version']}: cached tarball verified")
            return data
        except VendorError:
            print(f"  {pkg['name']} {pkg['version']}: cached tarball does not match the lock; downloading again")
            cached.unlink()
    data = fetch(pkg["tarball"])
    check_integrity(data, pkg["integrity"])
    print(f"  {pkg['name']} {pkg['version']}: downloaded {len(data):,} bytes, sha512 verified")
    if cached:
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(data)
    return data


def get_data(entry, cache_dir, fetch=download_data):
    """One reference data file's bytes, verified against the lock's SHA-256. A cached copy is used only if it still
    matches."""
    cached = Path(cache_dir) / f"{entry['name']}-{entry['version']}.data" if cache_dir else None
    if cached and cached.is_file():
        data = cached.read_bytes()
        if sha256(data) == entry["sha256"]:
            print(f"  {entry['name']} {entry['version']}: cached file verified")
            return data
        print(f"  {entry['name']} {entry['version']}: cached file does not match the lock; downloading again")
        cached.unlink()
    data = fetch(entry["url"])
    if sha256(data) != entry["sha256"]:
        raise VendorError(f"{entry['name']} {entry['version']}: SHA-256 mismatch: expected {entry['sha256']}, "
                          f"got {sha256(data)}")
    print(f"  {entry['name']} {entry['version']}: downloaded {len(data):,} bytes, sha256 verified")
    if cached:
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(data)
    return data


# ---- reference data transforms (D-082): the publisher's file in, the browser's small JSON file out ---------------

def _json(doc):
    return json.dumps(doc, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8") + b"\n"


def _tar_text(data, name):
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        member = tar.getmember(name)
        if not member.isfile():
            raise VendorError(f"{name} is not a regular file")
        return tar.extractfile(member).read().decode("utf-8")


def _iso6709(text):
    """'+513030-0000731' or '+4230+00131' (zone.tab's latitude and longitude) as degrees, rounded to 0.01."""
    m = re.fullmatch(r"([+-])(\d{2})(\d{2})(\d{2})?([+-])(\d{3})(\d{2})(\d{2})?", text)
    if not m:
        raise VendorError(f"unreadable coordinates {text!r}")
    lat = (int(m[2]) + int(m[3]) / 60 + int(m[4] or 0) / 3600) * (-1 if m[1] == "-" else 1)
    lon = (int(m[6]) + int(m[7]) / 60 + int(m[8] or 0) / 3600) * (-1 if m[5] == "-" else 1)
    return round(lat, 2), round(lon, 2)


def tz_zones(entry, data):
    """IANA Time Zone Database (public domain) -> zones.json: for each time zone name a browser can report, the
    zone's principal place and its coordinates, from zone.tab and zone1970.tab (the tables the database publishes for
    choosing a zone). Older names ('backward' links, e.g. Asia/Calcutta) get the entry of the zone they point to.
    The place's name is the last part of the zone's name, as the database's theory file defines it."""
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
        raise VendorError(f"{entry['name']}: only {len(zones)} zones read")
    return {"zones.json": _json({"source": "IANA Time Zone Database", "version": entry["version"],
                                 "licence": entry["licence"], "count": len(zones), "zones": zones})}


def geonames_cities(entry, data):
    """GeoNames cities15000.zip (CC BY 4.0) -> places.json: each place's name, country code, coordinates (rounded to
    0.01 degrees) and population, the most populous first. Columns are GeoNames' own (its readme.txt): 1 name,
    4 latitude, 5 longitude, 8 country code, 14 population. No lock entry uses this yet (D-082, open point)."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        text = z.read("cities15000.txt").decode("utf-8")
    places = []
    for line in text.splitlines():
        cols = line.split("\t")
        if len(cols) < 15:
            raise VendorError(f"{entry['name']}: a row with {len(cols)} columns")
        places.append({"name": cols[1], "country": cols[8], "latitude": round(float(cols[4]), 2),
                       "longitude": round(float(cols[5]), 2), "population": int(cols[14])})
    if len(places) < 1000:
        raise VendorError(f"{entry['name']}: only {len(places)} places read")
    places.sort(key=lambda p: (-p["population"], p["name"], p["country"]))
    return {"places.json": _json({"source": "GeoNames", "version": entry["version"], "licence": entry["licence"],
                                  "count": len(places), "places": places})}


def wmm_cof(entry, data):
    """NOAA's World Magnetic Model coefficient archive (public domain) -> wmm.json: the model's epoch and name from
    WMM.COF's first line, then one row per coefficient: degree n, order m, g and h (nT) and their yearly change
    (nT/year), as the file gives them. The rows end at the file's line of nines."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        (name,) = [n for n in z.namelist() if n.rsplit("/", 1)[-1] == "WMM.COF"]
        lines = z.read(name).decode("ascii").splitlines()
    head = lines[0].split()
    epoch, model, released = float(head[0]), head[1], head[2]
    rows = []
    for line in lines[1:]:
        cols = line.split()
        if not cols or cols[0].startswith("9999"):
            break
        if len(cols) != 6:
            raise VendorError(f"{entry['name']}: a coefficient row with {len(cols)} columns")
        rows.append([int(cols[0]), int(cols[1])] + [float(c) for c in cols[2:]])
    degree = max(r[0] for r in rows)
    if degree != 12 or len(rows) != degree * (degree + 3) // 2:
        raise VendorError(f"{entry['name']}: expected the 90 coefficients of a degree-12 model, read {len(rows)}")
    return {"wmm.json": _json({"source": "NOAA NCEI World Magnetic Model", "model": model, "version": entry["version"],
                               "licence": entry["licence"], "epoch": epoch, "released": released,
                               "valid_until": epoch + 5, "degree": degree, "coefficients": rows})}


TRANSFORMS = {"tz_zones": tz_zones, "geonames_cities": geonames_cities, "wmm_cof": wmm_cof}


def glob_regex(pattern):
    """'*' within one folder, '**' across folders, everything else literal."""
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r"\Z")


def safe_relative(name):
    parts = name.split("/")
    if name.startswith("/") or "\\" in name or any(p in ("", ".", "..") for p in parts):
        raise VendorError(f"unsafe path in tarball: {name!r}")
    return name


def extract(pkg, data):
    """{relative output path: bytes} for the files the lock lists. Every pattern must match at least one file."""
    patterns = [(p, glob_regex(p)) for p in pkg["files"]]
    used = {p: 0 for p, _ in patterns}
    strip = pkg.get("strip", "")
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for member in tar:
            if not member.name.startswith("package/"):
                continue
            rel = member.name[len("package/"):]
            hits = [p for p, rx in patterns if rx.match(rel)]
            if not hits:
                continue
            if not member.isfile():   # symlinks, devices, folders: never written
                raise VendorError(f"{pkg['name']}: {rel} is not a regular file")
            safe_relative(rel)
            for p in hits:
                used[p] += 1
            out = rel[len(strip):] if strip and rel.startswith(strip) else rel
            files[f"{pkg['dest']}/{safe_relative(out)}"] = tar.extractfile(member).read()
    unused = [p for p, n in used.items() if n == 0]
    if unused:
        raise VendorError(f"{pkg['name']} {pkg['version']}: no files match {unused}")
    return files


def apply_patches(pkg, files):
    """Apply the lock's patches for this package (D-041) to the extracted {path: bytes}; each `find` must occur
    exactly once in its file. Returns what the manifest records about them."""
    applied = []
    for patch in pkg.get("patch", []):
        rel = f"{pkg['dest']}/{safe_relative(patch['file'])}"
        if rel not in files:
            raise VendorError(f"{pkg['name']}: patch target {patch['file']} is not among the extracted files")
        body, find = files[rel], patch["find"].encode("utf-8")
        found = body.count(find)
        if found != 1:
            raise VendorError(f"{pkg['name']} {pkg['version']}: patch for {patch['file']} expects {patch['find']!r} "
                              f"exactly once, found it {found} times: review the patch for this version")
        files[rel] = body.replace(find, patch["replace"].encode("utf-8"))
        applied.append({"file": rel, "find": patch["find"], "replace": patch["replace"],
                        "sha256_before": sha256(body), "sha256_after": sha256(files[rel])})
    return applied


def variants(rel, body):
    """Pre-compressed copies worth keeping: {'br': bytes, 'gzip': bytes} for text files that shrink."""
    if Path(rel).suffix not in COMPRESS:
        return {}
    import brotli   # an app dependency (pyproject.toml); imported here so --check needs only the standard library
    out = {"br": brotli.compress(body, quality=11), "gzip": gzip.compress(body, compresslevel=9, mtime=0)}
    return {enc: b for enc, b in out.items() if len(b) < 0.9 * len(body)}


SUFFIX = {"br": ".br", "gzip": ".gz"}


def verify(out_dir, lock_sha):
    """None if <out_dir> matches its manifest and the manifest matches the lock, else the reason."""
    out_dir = Path(out_dir)
    try:
        manifest = json.loads((out_dir / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return f"no readable manifest ({type(e).__name__})"
    if manifest.get("lock_sha256") != lock_sha:
        return "the manifest was written for a different vendor/cesium.lock"
    for rel, entry in manifest["files"].items():
        for enc, info in [("identity", entry)] + list(entry.get("encodings", {}).items()):
            path = out_dir / (rel + SUFFIX.get(enc, ""))
            try:
                if sha256(path.read_bytes()) != info["sha256"]:
                    return f"{path.relative_to(out_dir)}: SHA-256 differs from the manifest"
            except OSError:
                return f"{path.relative_to(out_dir)}: missing"
    return None


def _rename(src, dst, attempts=20):
    """Rename a folder, retrying briefly: on a developer's Windows machine a sync client or virus scanner can hold
    freshly written files for a moment (PermissionError). On Linux builds the first attempt succeeds."""
    import time
    for i in range(attempts):
        try:
            return src.rename(dst)
        except PermissionError:
            if i == attempts - 1:
                raise
            time.sleep(0.5)


def build(lock_path=LOCK, out_dir=OUT, cache_dir=None, fetch=download, fetch_data=download_data):
    lock, lock_sha = read_lock(lock_path)
    out_dir = Path(out_dir)
    if verify(out_dir, lock_sha) is None:
        print(f"vendor: {out_dir} already matches {Path(lock_path).name}; nothing to do")
        return json.loads((out_dir / MANIFEST).read_text(encoding="utf-8"))
    print(f"vendor: building {out_dir} from {Path(lock_path).name}")
    tmp = out_dir.with_name(out_dir.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    manifest = {"schema": 1, "lock_sha256": lock_sha, "packages": [], "data": [], "files": {}}

    def write(rel, body):
        path = tmp / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        item = {"sha256": sha256(body), "bytes": len(body), "encodings": {}}
        for enc, comp in variants(rel, body).items():
            (tmp / (rel + SUFFIX[enc])).write_bytes(comp)
            item["encodings"][enc] = {"sha256": sha256(comp), "bytes": len(comp)}
        manifest["files"][rel] = item

    try:
        for pkg in lock.get("package", []):
            files = extract(pkg, get_tarball(pkg, cache_dir, fetch))
            patches = apply_patches(pkg, files)
            manifest["packages"].append({**{k: pkg[k] for k in ("name", "version", "integrity", "licence", "dest")
                                            if k in pkg}, **({"patches": patches} if patches else {})})
            for rel, body in sorted(files.items()):
                write(rel, body)
            print(f"  {pkg['name']} {pkg['version']}: {len(files)} files, "
                  f"{sum(len(b) for b in files.values()) / 1e6:.2f} MB -> {pkg['dest']}/"
                  + (f", {len(patches)} patch(es) applied" if patches else ""))
        for entry in lock.get("data", []):
            made = TRANSFORMS[entry["transform"]](entry, get_data(entry, cache_dir, fetch_data))
            manifest["data"].append({**{k: entry[k] for k in ("name", "version", "url", "sha256", "licence", "dest",
                                                             "transform")},
                                     "files": sorted(f"{entry['dest']}/{safe_relative(name)}" for name in made)})
            for name, body in sorted(made.items()):
                write(f"{entry['dest']}/{name}", body)
            print(f"  {entry['name']} {entry['version']}: {len(made)} file(s), "
                  f"{sum(len(b) for b in made.values()) / 1e3:.1f} kB -> {entry['dest']}/")
        manifest["total_bytes"] = sum(e["bytes"] + sum(v["bytes"] for v in e["encodings"].values())
                                      for e in manifest["files"].values())
        (tmp / MANIFEST).write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        problem = verify(tmp, lock_sha)
        if problem:
            raise VendorError(f"fresh build does not verify: {problem}")
        old = out_dir.with_name(out_dir.name + ".old")
        shutil.rmtree(old, ignore_errors=True)
        if out_dir.exists():
            _rename(out_dir, old)
        try:
            _rename(tmp, out_dir)
        except OSError:
            if old.exists() and not out_dir.exists():
                _rename(old, out_dir)   # put the previous files back
            raise
        shutil.rmtree(old, ignore_errors=True)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    print(f"vendor: {len(manifest['files'])} files, {manifest['total_bytes'] / 1e6:.2f} MB on disk "
          f"(with pre-compressed copies)")
    return manifest


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache", help="folder to keep verified tarballs between builds")
    ap.add_argument("--out", default=str(OUT), help="output folder (default static/vendor)")
    ap.add_argument("--lock", default=str(LOCK))
    ap.add_argument("--check", action="store_true", help="verify the output against the manifest and exit")
    args = ap.parse_args(argv)
    try:
        if args.check:
            problem = verify(args.out, read_lock(args.lock)[1])
            if problem:
                raise VendorError(problem)
            print(f"vendor: {args.out} verified")
        else:
            build(args.lock, args.out, args.cache)
    except (VendorError, OSError, tarfile.TarError, zipfile.BadZipFile, KeyError, ValueError) as e:
        print(f"vendor: FAILED: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

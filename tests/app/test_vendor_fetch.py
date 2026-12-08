"""vendor/fetch.py (D-014): download, verify, extract, manifest. Offline: a synthetic npm tarball and a fake
downloader stand in for the registry. Also checks the committed vendor/cesium.lock itself."""
import base64
import hashlib
import importlib.util
import io
import json
import tarfile

import pytest

from _support import REPO_ROOT

spec = importlib.util.spec_from_file_location("vendor_fetch", REPO_ROOT / "vendor" / "fetch.py")
fetch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fetch)


def tarball(files, extra=()):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, body in files.items():
            info = tarfile.TarInfo(f"package/{name}")
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
        for info in extra:
            tar.addfile(info)
    return buf.getvalue()


def integrity(data):
    return "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()


FILES = {"LICENSE.md": b"licence " * 100, "Build/Cesium/index.js": b"export const a = 1;\n" * 400,
         "Build/Cesium/Workers/w.js": b"self.onmessage = null;\n" * 100, "Build/Cesium/Unused.js": b"unused",
         "Build/Cesium/Assets/Textures/NaturalEarthII/0/0/0.jpg": b"\xff\xd8 jpeg"}


def write_lock(tmp_path, data, url="https://registry.npmjs.org/cesium/-/cesium-1.0.0.tgz", files=None, patch=""):
    files = files or ['"LICENSE.md"', '"Build/Cesium/index.js"', '"Build/Cesium/Workers/*"',
                      '"Build/Cesium/Assets/Textures/NaturalEarthII/**"']
    lock = tmp_path / "cesium.lock"
    lock.write_text(f'''schema = 1
[[package]]
name = "cesium"
version = "1.0.0"
tarball = "{url}"
integrity = "{integrity(data)}"
dest = "cesium-1.0.0"
strip = "Build/Cesium/"
files = [{", ".join(files)}]
{patch}''', encoding="utf-8")
    return lock


PATCH = '''
[[package.patch]]
file = "index.js"
find = '(0,eval)("this")'
replace = "globalThis"
'''


def test_builds_the_listed_files_with_a_verified_manifest(tmp_path):
    data = tarball(FILES)
    lock, out = write_lock(tmp_path, data), tmp_path / "out"
    calls = []
    manifest = fetch.build(lock, out, tmp_path / "cache", fetch=lambda url: calls.append(url) or data)
    assert sorted(manifest["files"]) == ["cesium-1.0.0/Assets/Textures/NaturalEarthII/0/0/0.jpg",
                                         "cesium-1.0.0/LICENSE.md", "cesium-1.0.0/Workers/w.js",
                                         "cesium-1.0.0/index.js"]
    assert not (out / "cesium-1.0.0" / "Unused.js").exists()
    body = (out / "cesium-1.0.0" / "index.js").read_bytes()
    assert body == FILES["Build/Cesium/index.js"]
    entry = manifest["files"]["cesium-1.0.0/index.js"]
    assert entry["sha256"] == hashlib.sha256(body).hexdigest()
    assert set(entry["encodings"]) == {"br", "gzip"}
    assert "encodings" in manifest["files"]["cesium-1.0.0/Assets/Textures/NaturalEarthII/0/0/0.jpg"]
    assert fetch.verify(out, fetch.read_lock(lock)[1]) is None
    # a second run reuses the verified output: no download
    fetch.build(lock, out, tmp_path / "cache", fetch=lambda url: pytest.fail("downloaded again"))
    assert calls == ["https://registry.npmjs.org/cesium/-/cesium-1.0.0.tgz"]


def test_hash_mismatch_fails_and_keeps_the_previous_files(tmp_path):
    good = tarball(FILES)
    lock, out = write_lock(tmp_path, good), tmp_path / "out"
    fetch.build(lock, out, None, fetch=lambda url: good)
    tampered = tarball({**FILES, "Build/Cesium/index.js": b"evil()"})
    write_lock(tmp_path, good, files=['"LICENSE.md"', '"Build/Cesium/index.js"'])   # lock changes: must rebuild
    with pytest.raises(fetch.VendorError, match="integrity mismatch"):
        fetch.build(lock, out, None, fetch=lambda url: tampered)
    assert (out / "cesium-1.0.0" / "index.js").read_bytes() == FILES["Build/Cesium/index.js"]
    assert not (tmp_path / "out.tmp").exists()


def test_a_bad_cached_tarball_is_replaced(tmp_path):
    data = tarball(FILES)
    lock, cache = write_lock(tmp_path, data), tmp_path / "cache"
    cache.mkdir()
    (cache / "cesium-1.0.0.tgz").write_bytes(b"corrupt")
    fetch.build(lock, tmp_path / "out", cache, fetch=lambda url: data)
    assert (cache / "cesium-1.0.0.tgz").read_bytes() == data


def test_check_detects_a_changed_file(tmp_path):
    data = tarball(FILES)
    lock, out = write_lock(tmp_path, data), tmp_path / "out"
    fetch.build(lock, out, None, fetch=lambda url: data)
    (out / "cesium-1.0.0" / "Workers" / "w.js").write_bytes(b"changed")
    assert "differs" in fetch.verify(out, fetch.read_lock(lock)[1])
    assert fetch.main(["--check", "--out", str(out), "--lock", str(lock)]) == 1


def test_a_pattern_matching_nothing_fails(tmp_path):
    data = tarball(FILES)
    lock = write_lock(tmp_path, data, files=['"Build/Cesium/Cesium.js"'])
    with pytest.raises(fetch.VendorError, match="no files match"):
        fetch.build(lock, tmp_path / "out", None, fetch=lambda url: data)


@pytest.mark.parametrize("name", ["../evil.js", "Build/Cesium/../../evil.js"])
def test_unsafe_paths_are_refused(tmp_path, name):
    data = tarball({name: b"x"})
    lock = write_lock(tmp_path, data, files=['"**"'])
    with pytest.raises(fetch.VendorError, match="unsafe path"):
        fetch.build(lock, tmp_path / "out", None, fetch=lambda url: data)


def test_symlinks_are_refused(tmp_path):
    link = tarfile.TarInfo("package/Build/Cesium/index.js")
    link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
    data = tarball({}, extra=[link])
    lock = write_lock(tmp_path, data, files=['"Build/Cesium/index.js"'])
    with pytest.raises(fetch.VendorError, match="not a regular file"):
        fetch.build(lock, tmp_path / "out", None, fetch=lambda url: data)


def test_only_the_npm_registry_over_https(tmp_path):
    for url in ("http://registry.npmjs.org/x.tgz", "https://cdn.jsdelivr.net/npm/cesium.tgz"):
        with pytest.raises(fetch.VendorError, match="refusing"):
            fetch.download(url)


def test_glob_semantics():
    assert fetch.glob_regex("Workers/*").match("Workers/a.js")
    assert not fetch.glob_regex("Workers/*").match("Workers/sub/a.js")
    assert fetch.glob_regex("A/**").match("A/b/c/d.jpg")


def test_committed_lock_pins_exact_versions_from_the_registry():
    lock, _ = fetch.read_lock()
    pkgs = {p["name"]: p for p in lock["package"]}
    assert pkgs["cesium"]["version"] == "1.147.0" and pkgs["satellite.js"]["version"] == "7.1.0"
    for p in pkgs.values():
        assert p["tarball"] == f"https://registry.npmjs.org/{p['name']}/-/{p['name']}-{p['version']}.tgz"
        assert p["integrity"].startswith("sha512-") and len(base64.b64decode(p["integrity"][7:])) == 64
        assert p["version"] in p["dest"]
    # D-029: the JavaScript engine only; no WebAssembly from satellite.js until roadmap 3.11
    assert not [f for f in pkgs["satellite.js"]["files"] if "wasm" in f]


def test_manifest_json_is_sorted_and_stable(tmp_path):
    data = tarball(FILES)
    lock, out = write_lock(tmp_path, data), tmp_path / "out"
    fetch.build(lock, out, None, fetch=lambda url: data)
    doc = json.loads((out / "manifest.json").read_text())
    assert doc["schema"] == 1 and doc["packages"][0]["integrity"] == integrity(data)


# ---- patches (D-041 option B) -------------------------------------------------------------------------------------

def test_a_patch_is_applied_once_and_recorded(tmp_path):
    files = {**FILES, "Build/Cesium/index.js": b'var g=(0,eval)("this");export const a = 1;\n' * 1}
    data = tarball(files)
    lock, out = write_lock(tmp_path, data, patch=PATCH), tmp_path / "out"
    manifest = fetch.build(lock, out, None, fetch=lambda url: data)
    body = (out / "cesium-1.0.0" / "index.js").read_bytes()
    assert body == b"var g=globalThis;export const a = 1;\n"
    (patch,) = manifest["packages"][0]["patches"]
    assert patch["file"] == "cesium-1.0.0/index.js" and patch["replace"] == "globalThis"
    assert patch["sha256_after"] == hashlib.sha256(body).hexdigest() == manifest["files"]["cesium-1.0.0/index.js"]["sha256"]
    assert patch["sha256_before"] == hashlib.sha256(files["Build/Cesium/index.js"]).hexdigest()
    assert fetch.verify(out, fetch.read_lock(lock)[1]) is None


@pytest.mark.parametrize("index_js", [b"export const a = 1;", b'(0,eval)("this");(0,eval)("this");'])
def test_a_patch_that_does_not_match_exactly_once_fails_the_build(tmp_path, index_js):
    data = tarball({**FILES, "Build/Cesium/index.js": index_js})
    lock, out = write_lock(tmp_path, data, patch=PATCH), tmp_path / "out"
    with pytest.raises(fetch.VendorError, match="exactly once"):
        fetch.build(lock, out, None, fetch=lambda url: data)
    assert not out.exists() and not (tmp_path / "out.tmp").exists()


def test_a_patch_needs_file_find_and_replace(tmp_path):
    data = tarball(FILES)
    lock = write_lock(tmp_path, data, patch='\n[[package.patch]]\nfile = "index.js"\nfind = "x"\n')
    with pytest.raises(fetch.VendorError, match="file, find and replace"):
        fetch.read_lock(lock)


def test_committed_lock_patches_cesiums_one_eval():
    lock, _ = fetch.read_lock()
    pkgs = {p["name"]: p for p in lock["package"]}
    assert pkgs["cesium"]["patch"] == [{"file": "index.js", "find": '(0,eval)("this")', "replace": "globalThis"}]
    assert "patch" not in pkgs["satellite.js"]


# ---- reference data (D-082): one pinned file from its publisher, turned into the browser's JSON -------------------

ZONE_TAB = "# comment\nGB\t+513030-0000731\tEurope/London\nNL\t+5222+00454\tEurope/Amsterdam\nAR\t-3436-05827\tAmerica/Argentina/Buenos_Aires\n"
ZONE1970_TAB = "# comment\nBE,LU,NL\t+5050+00420\tEurope/Brussels\tcomment\nGB,GG,IM,JE\t+513030-0000731\tEurope/London\nIN\t+2232+08822\tAsia/Kolkata\n"
BACKWARD = "# links\nLink\tAsia/Kolkata\tAsia/Calcutta\nLink\tEurope/Brussels\tEurope/Amsterdam\nLink\tEurope/London\tGB\t#= x\n"


def tz_archive(zone_tab=ZONE_TAB):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, body in {"zone.tab": zone_tab, "zone1970.tab": ZONE1970_TAB, "backward": BACKWARD}.items():
            info = tarfile.TarInfo(name)
            info.size = len(body.encode())
            tar.addfile(info, io.BytesIO(body.encode()))
    return buf.getvalue()


def write_data_lock(tmp_path, data, url="https://data.iana.org/time-zones/releases/tzdata2026x.tar.gz",
                    transform="tz_zones", version="2026x"):
    lock = tmp_path / "cesium.lock"
    lock.write_text(f"""schema = 1
[[data]]
name = "tzdata"
version = "{version}"
url = "{url}"
sha256 = "{hashlib.sha256(data).hexdigest()}"
licence = "Public domain"
dest = "tzdata-{version}"
transform = "{transform}"
""", encoding="utf-8")
    return lock


@pytest.fixture
def few_zones(monkeypatch):
    """The transform refuses a table with fewer than MIN_ZONES (300) zones; the synthetic archive has a handful."""
    monkeypatch.setattr(fetch, "MIN_ZONES", 5)


def test_a_data_file_is_verified_transformed_and_listed(tmp_path, few_zones):
    data = tz_archive()
    lock, out, calls = write_data_lock(tmp_path, data), tmp_path / "out", []
    manifest = fetch.build(lock, out, tmp_path / "cache", fetch_data=lambda url: calls.append(url) or data)
    assert sorted(manifest["files"]) == ["tzdata-2026x/zones.json"]   # the download itself is never served
    (entry,) = manifest["data"]
    assert entry["sha256"] == hashlib.sha256(data).hexdigest() and entry["files"] == ["tzdata-2026x/zones.json"]
    zones = json.loads((out / "tzdata-2026x" / "zones.json").read_text(encoding="utf-8"))["zones"]
    # degrees, minutes and seconds to degrees, rounded to 0.01; the place is the last part of the zone's name
    assert zones["Europe/London"] == {"place": "London", "country": "GB", "latitude": 51.51, "longitude": -0.13}
    assert zones["America/Argentina/Buenos_Aires"] == {"place": "Buenos Aires", "country": "AR", "latitude": -34.6, "longitude": -58.45}
    # zone.tab's own row wins over a 'backward' link (Amsterdam is not Brussels); an old name takes its target's row
    assert zones["Europe/Amsterdam"]["place"] == "Amsterdam" and zones["Europe/Amsterdam"]["latitude"] == 52.37
    assert zones["Asia/Calcutta"] == zones["Asia/Kolkata"] and zones["GB"]["place"] == "London"
    assert fetch.verify(out, fetch.read_lock(lock)[1]) is None
    fetch.build(lock, out, tmp_path / "cache", fetch_data=lambda url: pytest.fail("downloaded again"))
    assert calls == ["https://data.iana.org/time-zones/releases/tzdata2026x.tar.gz"]
    assert (tmp_path / "cache" / "tzdata-2026x.data").read_bytes() == data


def test_a_data_file_with_the_wrong_hash_fails_the_build(tmp_path, few_zones):
    good = tz_archive()
    lock, out = write_data_lock(tmp_path, good), tmp_path / "out"
    with pytest.raises(fetch.VendorError, match="SHA-256 mismatch"):
        fetch.build(lock, out, None, fetch_data=lambda url: tz_archive(ZONE_TAB + "XX\t+0000+00000\tEvil/Zone\n"))
    assert not out.exists() and not (tmp_path / "out.tmp").exists()


def test_the_real_transform_refuses_a_short_zone_table(tmp_path):
    data = tz_archive()
    with pytest.raises(fetch.VendorError, match="only 7 zones"):
        fetch.build(write_data_lock(tmp_path, data), tmp_path / "out", None, fetch_data=lambda url: data)


@pytest.mark.parametrize("change, message", [
    ({"url": "https://data.iana.org/time-zones/tzdata-latest.tar.gz"}, "must name the version"),
    ({"transform": "run_me"}, "unknown transform"),
])
def test_a_data_entry_must_be_versioned_and_use_a_known_transform(tmp_path, change, message):
    with pytest.raises(fetch.VendorError, match=message):
        fetch.read_lock(write_data_lock(tmp_path, b"x", **change))


def test_data_comes_only_from_the_publishers_hosts_over_https():
    assert fetch.DATA_HOSTS == {"data.iana.org", "www.ncei.noaa.gov"}
    for url in ("http://data.iana.org/time-zones/releases/tzdata2026f.tar.gz",
                "https://registry.npmjs.org/tzdata/-/tzdata-1.0.0.tgz", "https://example.org/tzdata2026f.tar.gz"):
        with pytest.raises(fetch.VendorError, match="refusing"):
            fetch.download_data(url)


def test_committed_lock_pins_the_time_zone_database_from_iana():
    lock, _ = fetch.read_lock()
    tz, wmm = lock["data"]   # GeoNames is not here: its file can't be pinned at its publisher (D-082, open point)
    assert wmm["name"] == "wmm" and wmm["transform"] == "wmm_cof" and wmm["licence"] == "Public domain"
    assert wmm["url"] == "https://www.ncei.noaa.gov/sites/default/files/2024-12/WMM2025COF.zip"
    assert len(wmm["sha256"]) == 64 and wmm["dest"] == "wmm-2025"
    assert tz["name"] == "tzdata" and tz["transform"] == "tz_zones" and tz["licence"] == "Public domain"
    assert tz["url"] == f"https://data.iana.org/time-zones/releases/tzdata{tz['version']}.tar.gz"
    assert len(tz["sha256"]) == 64 and tz["dest"] == f"tzdata-{tz['version']}"


def test_geonames_transform_keeps_five_fields_rounded_and_sorted():
    """The transform for GeoNames cities15000 (written and tested, not yet in the lock): GeoNames' columns 1, 4, 5, 8
    and 14, coordinates rounded to 0.01 degrees, the most populous first."""
    import zipfile
    def row(gid, name, lat, lon, cc, pop):
        cols = [""] * 19
        cols[0], cols[1], cols[2], cols[4], cols[5], cols[8], cols[14] = str(gid), name, name, str(lat), str(lon), cc, str(pop)
        return "\t".join(cols)
    rows = [row(1, "Guildford", 51.23536, -0.57427, "GB", 77057), row(2, "London", 51.50853, -0.12574, "GB", 8961989)]
    rows += [row(10 + i, f"Town {i}", 10.0, 20.0, "XX", 15000) for i in range(1000)]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("cities15000.txt", "\n".join(rows) + "\n")
    out = fetch.geonames_cities({"name": "geonames", "version": "2026-11-22", "licence": "CC BY 4.0"}, buf.getvalue())
    doc = json.loads(out["places.json"])
    assert doc["source"] == "GeoNames" and doc["licence"] == "CC BY 4.0" and doc["count"] == 1002
    assert doc["places"][0] == {"name": "London", "country": "GB", "latitude": 51.51, "longitude": -0.13, "population": 8961989}
    assert doc["places"][1] == {"name": "Guildford", "country": "GB", "latitude": 51.24, "longitude": -0.57, "population": 77057}


def wmm_archive(rows):
    import zipfile
    body = "    2025.0            WMM-2025     11/13/2024\n" + "".join(
        f"{n:3d}{m:3d}{g:10.1f}{h:10.1f}{gd:11.1f}{hd:11.1f}\n" for n, m, g, h, gd, hd in rows)
    body += "999999999999999999999999999999999999999999999999\n" * 2
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("WMM2025COF/WMM.COF", body)
        z.writestr("WMM2025COF/README.txt", "notes")
    return buf.getvalue()


def test_wmm_transform_reads_the_coefficient_file():
    """D-083: epoch and model name from the first line, then the 90 rows of a degree-12 model up to the nines."""
    rows = [(n, m, -29351.8 if (n, m) == (1, 0) else float(n * 10 + m), 0.0 if m == 0 else -float(m), 0.5, -0.1)
            for n in range(1, 13) for m in range(n + 1)]
    out = fetch.wmm_cof({"name": "wmm", "version": "2025", "licence": "Public domain"}, wmm_archive(rows))
    doc = json.loads(out["wmm.json"])
    assert (doc["model"], doc["epoch"], doc["valid_until"], doc["degree"]) == ("WMM-2025", 2025.0, 2030.0, 12)
    assert len(doc["coefficients"]) == 90 and doc["coefficients"][0] == [1, 0, -29351.8, 0.0, 0.5, -0.1]
    assert doc["coefficients"][-1] == [12, 12, 132.0, -12.0, 0.5, -0.1]
    with pytest.raises(fetch.VendorError, match="90 coefficients"):
        fetch.wmm_cof({"name": "wmm", "version": "2025", "licence": "Public domain"}, wmm_archive(rows[:-1]))

"""The Cesium viewer's server side (roadmap 3.2): the tracker layout, the vendor route and the security headers. The
browser side (positions, budget, CSP violations, off-site requests, no WebGL) is in tests/e2e.

The viewer is always on since roadmap 3.6 (D-080): there is no switch and no Plotly fallback.
- This session's app (tests/app/conftest.py) runs with a stand-in vendor folder, as production runs with the real one.
- The app in its own process (_viewer_support.viewer_app): with the stand-in, and with no vendor files at all.
"""
import hashlib
import json

import pytest
from flask import Flask

from _support import REPO_ROOT, layout_by_id
from _viewer_support import make_fake_vendor, viewer_app

from app.core import viewer as viewer_mod
from app.layouts.components.visualizations.viz_globe import UNAVAILABLE_TEXT

VIEWER_IDS = {"globe", "viewer-config", "viewer-selection", "viewer-bridge"}   # filter-spec is page-level (3.3a)
TABS = ["globe", "flat", "tbl-viz"]   # Globe | Flat map | List (D-079)


# ---- this session's app ---------------------------------------------------------------------------------------

def test_tracker_has_the_viewer_and_no_plotly_view(app_module, dependencies):
    """Roadmap 3.6 (D-080): Globe | Flat map | List, opening on the globe; no 2D tab, map, timer or callback, and no
    switch hides the type switches, the Colour tab or the colour button."""
    tracker = layout_by_id(app_module.display_page("/sat_visualisation"))
    assert VIEWER_IDS <= set(tracker)
    assert [t.tab_id for t in tracker["sat-viz-tabs"].children] == TABS
    assert tracker["sat-viz-tabs"].active_tab == "globe"
    assert not {"tab-2d-body", "2d-earth-satellite-plot", "2d-viz-interval-component"} & set(tracker)
    assert not [d for d in dependencies if "2d" in d["output"]]
    for cid in ("type-filter", "panel-tab-colour", "bar-colour-btn"):
        assert not getattr(tracker[cid], "hidden", False), cid
    assert "SATTRACK_CESIUM_VIEWER" not in (REPO_ROOT / "app" / "core" / "viewer.py").read_text(encoding="utf-8")


def test_the_count_is_of_every_object_type(app_module):
    """No payloads-only count any more (it was for the Plotly views, #83): "N of M objects" over every type."""
    tracker = layout_by_id(app_module.display_page("/sat_visualisation"))
    text = json.dumps(tracker["filter-count"].to_plotly_json(), default=lambda o: o.to_plotly_json())
    assert "objects" in text and "payloads" not in text


# ---- the app in its own process -------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def served(tmp_path_factory):
    return viewer_app(make_fake_vendor(tmp_path_factory.mktemp("vendor")))


def test_tracker_mounts_the_globe_tab(served):
    assert VIEWER_IDS <= set(served["tracker_ids"])
    assert "filter-spec" in served["tracker_ids"]   # the spec the bridge hands the viewer
    assert served["active_tab"] == "globe"
    assert not served["type_filter_hidden"]   # the type switches and junk mode, which the globe can draw
    assert served["tab_ids"] == TABS
    # The div Cesium mounts into (D-013) holds only the loading bar, rendered with the page (D-052)
    loading = served["globe_children"]
    assert loading["props"]["className"] == "sattrack-loading" and loading["props"]["role"] == "status"
    assert len(loading["props"]["children"][0]["props"]["children"]) == 4
    config = served["viewer_config"]
    assert config["cesium"] == "/static/vendor/cesium-1.147.0/"
    assert config["satellite"] == "/static/vendor/satellite.js-7.1.0/"
    assert config["data"] == "/data/objects.json"
    for key in ("module", "worker", "css", "filterSpec"):
        assert config[key].startswith("/static/viewer/") and "?v=" in config[key]
    # every URL the viewer is given is same-origin (D-014: no third party at runtime)
    assert all(v.startswith("/") and not v.startswith("//") for v in config.values() if isinstance(v, str))
    # the browser's filter rules are the schema's (roadmap 3.3a; tests/e2e/test_filter_spec_browser.py checks them)
    from app.core.filter_spec import browser_rules
    assert config["specRules"] == browser_rules()


def test_no_callback_ever_outputs_to_the_globe(served):
    """D-013: div#globe belongs to Cesium; a Dash update to it would wipe the viewer."""
    for d in served["dependencies"]:
        outputs = d["output"].strip(".").split("...")
        assert not any(o.split(".")[0] == "globe" for o in outputs), d["output"]


def test_viewer_code_loads_only_through_the_bridge(served):
    """The page shell (every page) carries only the bridge's inline function, never the viewer module itself: the
    module is added by the bridge when the tracker's stores render, and nothing comes from assets/."""
    for page in served["pages"].values():
        assert page["status"] == 200
        assert "static/vendor" not in page["html"]
        assert '<script src="/static/viewer' not in page["html"]
    assert not list((REPO_ROOT / "assets").rglob("*viewer*"))


# The enforced policy, directive by directive (D-041, roadmap 3.6). script-src also carries the inline scripts' hashes,
# checked in test_csp_hashes_every_inline_script. A change here is a change to the policy: update D-041 with it.
EXPECTED_CSP = {
    "default-src": "'self'",
    "style-src": "'self' 'unsafe-inline'",   # Dash writes style attributes and <style> elements
    "img-src": "'self' data: blob:",
    "font-src": "'self' data:",
    "connect-src": "'self'",
    "worker-src": "'self'",
    "object-src": "'none'",
    "base-uri": "'self'",
    "form-action": "'self'",
    "frame-ancestors": "'self'",
}


def parse_policy(header):
    return dict(part.strip().split(" ", 1) for part in header.split(";"))


def test_sends_enforced_csp_and_hsts(served):
    """Roadmap 3.6: the policy is enforced (Content-Security-Policy), never only reported, on every page."""
    for path, page in served["pages"].items():
        headers = page["headers"]
        assert "Content-Security-Policy-Report-Only" not in headers, path
        assert "Content-Security-Policy" in headers, path
    headers = served["pages"]["/sat_visualisation"]["headers"]
    policy = parse_policy(headers["Content-Security-Policy"])
    script_src = policy.pop("script-src").split()
    google = viewer_mod.ANALYTICS_HOSTS   # for visitors who allow it (D-139); no other site, and nowhere but these three
    assert {k: v for k, v in policy.items() if "http" in v}.keys() == google.keys() - {"script-src"}
    for name in ("img-src", "connect-src"):
        policy[name] = " ".join(s for s in policy[name].split() if s not in google[name])
    assert policy == EXPECTED_CSP
    script_src = [s for s in script_src if s not in google["script-src"]]
    # D-041 option B: WebAssembly allowed (Cesium's meshoptimizer now, satellite.js's engine in 3.11), string eval never
    assert script_src[:3] == ["'self'", "'wasm-unsafe-eval'", "'report-sample'"]
    others = script_src[3:]
    assert others and all(s.startswith("'sha256-") for s in others)   # inline scripts by hash only
    for banned in ("'unsafe-eval'", "'unsafe-inline'", "'unsafe-hashes'", "'strict-dynamic'", "blob:", "data:", "*"):
        assert banned not in script_src
    # the Plotly 2D map's tile host and blob: workers went with that map (D-080)
    assert "nationalmap" not in headers["Content-Security-Policy"]
    assert headers["Strict-Transport-Security"] == viewer_mod.HSTS
    assert "includeSubDomains" not in headers["Strict-Transport-Security"]


def test_csp_hashes_every_inline_script(served):
    """Each inline script on the page (Dash's renderer and clientside callbacks) is allowed by
    its hash, so the policy reports nothing for the page's own scripts."""
    import base64
    import re
    page = served["pages"]["/sat_visualisation"]
    allowed = set(parse_policy(page["headers"]["Content-Security-Policy"])["script-src"].split())
    inline = re.findall(r"<script(?![^>]*\bsrc=)(?![^>]*application/json)[^>]*>(.*?)</script>", page["html"], re.S)
    assert inline
    for body in inline:
        digest = base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode()
        assert f"'sha256-{digest}'" in allowed, body[:80]


def test_serves_vendor_files(served):
    v = served["vendor"]
    assert v["status"] == 200
    assert v["headers"]["Content-Encoding"] == "br"
    assert v["headers"]["Cache-Control"] == viewer_mod.IMMUTABLE


def test_without_vendor_files_the_globe_pane_says_the_map_is_unavailable(tmp_path):
    """D-080: no verified vendor files (a broken build, a checkout without them) means no map, but the same tabs, a
    message in the viewer's area instead of a loading bar that never fills, no viewer code loaded, and the site's
    headers as usual."""
    probe = viewer_app(tmp_path / "missing")
    assert probe["tab_ids"] == TABS and probe["active_tab"] == "globe"
    assert probe["viewer_config"] is None   # the bridge loads nothing (callback_viewer: "no-config")
    box = probe["globe_children"]
    assert box["props"]["className"] == "sattrack-loading is-error" and box["props"]["role"] == "alert"
    assert box["props"]["children"]["props"]["children"] == UNAVAILABLE_TEXT
    page = probe["pages"]["/sat_visualisation"]
    assert page["status"] == 200 and "Content-Security-Policy" in page["headers"]
    assert probe["vendor"]["status"] == 404


# ---- the vendor folder and route (stand-in files) ---------------------------------------------------------------

@pytest.fixture
def vendor(tmp_path):
    make_fake_vendor(tmp_path)
    manifest, reason = viewer_mod.load_vendor(tmp_path)
    assert reason is None
    return manifest


@pytest.fixture
def vendor_client(vendor, monkeypatch):
    monkeypatch.setattr(viewer_mod, "viewer_state", lambda: {"available": True, "manifest": vendor, "reason": None})
    server = Flask(__name__, static_folder=str(REPO_ROOT / "static"))
    viewer_mod.register_vendor_routes(server)
    return server.test_client()


def test_load_vendor_rejects_a_changed_file(tmp_path):
    make_fake_vendor(tmp_path)
    (tmp_path / "satellite.js-7.1.0/dist/io.js").write_bytes(b"export function json2satrec() { evil(); }\n")
    manifest, reason = viewer_mod.load_vendor(tmp_path)
    assert manifest is None and "does not match" in reason


def test_load_vendor_rejects_a_manifest_for_another_lock(tmp_path):
    make_fake_vendor(tmp_path)
    doc = json.loads((tmp_path / "manifest.json").read_text())
    doc["lock_sha256"] = "0" * 64
    (tmp_path / "manifest.json").write_text(json.dumps(doc))
    manifest, reason = viewer_mod.load_vendor(tmp_path)
    assert manifest is None and "different vendor/cesium.lock" in reason


@pytest.mark.parametrize("accept, encoding", [("br, gzip", "br"), ("gzip", "gzip"), ("", None)])
def test_vendor_route_serves_precompressed_with_immutable_caching(vendor_client, vendor, accept, encoding):
    rel = "cesium-1.147.0/index.js"
    resp = vendor_client.get(f"/static/vendor/{rel}", headers={"Accept-Encoding": accept})
    assert resp.status_code == 200
    assert resp.headers.get("Content-Encoding") == encoding
    assert resp.mimetype == "text/javascript"
    assert resp.headers["Cache-Control"] == "public, max-age=31536000, immutable"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    info = vendor["files"][rel] if encoding is None else vendor["files"][rel]["encodings"][encoding]
    assert hashlib.sha256(resp.data).hexdigest() == info["sha256"]
    assert resp.headers["ETag"] == f'"{info["sha256"]}"'
    again = vendor_client.get(f"/static/vendor/{rel}", headers={"Accept-Encoding": accept,
                                                                 "If-None-Match": resp.headers["ETag"]})
    assert again.status_code == 304


def test_vendor_route_serves_only_manifest_files(vendor_client):
    assert vendor_client.get("/static/vendor/manifest.json").status_code == 404
    assert vendor_client.get("/static/vendor/cesium-1.147.0/index.js.br").status_code == 404
    assert vendor_client.get("/static/vendor/../vendor/cesium.lock").status_code == 404
    jpg = vendor_client.get("/static/vendor/cesium-1.147.0/Assets/Textures/NaturalEarthII/0/0/0.jpg")
    assert jpg.status_code == 200 and jpg.mimetype == "image/jpeg" and "Content-Encoding" not in jpg.headers


def test_viewer_static_files_exist():
    for name in ("viewer.js", "worker.js", "viewer.css", "globe_look.js"):
        assert (REPO_ROOT / "static" / "viewer" / name).is_file()


def test_viewer_writes_data_strings_with_text_content_only():
    """Every data string reaches the page through textContent (roadmap 3.2): no HTML parsing sinks, no eval, and no
    URL outside the app's own origin in the viewer's code (D-014)."""
    import re
    for name in ("viewer.js", "worker.js", "globe_look.js"):   # globe_look.js: the Earth's look, shared with close passes
        src = (REPO_ROOT / "static" / "viewer" / name).read_text(encoding="utf-8")
        for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
            assert sink not in src, f"{name} uses {sink}"
        code = "\n".join(line for line in src.splitlines() if not line.lstrip().startswith("//"))
        hosts = set(re.findall(r"https?://([^/\"'`\s]+)", code))
        # the only absolute URLs are the credit links' targets (opened by the user, never fetched) and the SVG
        # namespace the map tools' icons are drawn in (a name, never fetched; D-079)
        assert hosts <= {"www.space-track.org", "planet4589.org", "cesium.com", "github.com",
                         "www.naturalearthdata.com", "www.w3.org",
                         # the look refresh's sky and city lights credits (NASA SVS, NASA Earth Observatory)
                         "svs.gsfc.nasa.gov", "science.nasa.gov"}, hosts

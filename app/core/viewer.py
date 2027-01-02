"""The Cesium viewer's server side (roadmap 3.2; decisions D-013, D-014; proposed D-038).

- Always on (D-080, roadmap 3.6): the viewer is the tracker's only map. There is no switch to turn it off and no
  Plotly fallback.
- Self-hosted packages: vendor/fetch.py (run by the Heroku build's bin/post_compile hook) extracts the files pinned in
  vendor/cesium.lock into static/vendor/ with a manifest. At start-up the app checks the manifest against the lock and
  every file against its SHA-256; GET /static/vendor/<path> serves only files in the manifest, pre-compressed
  (Brotli or gzip, as for the data files), with year-long immutable caching (the folders are versioned). If the files
  are missing or don't verify, the log says why and the globe's pane says the map is unavailable (viz_globe.py); the
  rest of the site, the filters and the list work as usual (D-080).
- Security headers (proposed D-038): an enforced Content-Security-Policy (D-041, roadmap 3.6) and HSTS on every
  response.
- HTTPS redirect (every request; proposed D-074): plain HTTP, as Heroku's router reports it in X-Forwarded-Proto, is
  redirected to the same URL over HTTPS.
"""
import base64
import hashlib
import json
import os
import posixpath
import re
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from flask import Response, abort, redirect, request, send_file
from werkzeug.http import parse_etags

from app.core import filter_spec
from app.core.data_files import choose_encoding

REPO_ROOT = Path(__file__).resolve().parents[2]
VENDOR_DIR_ENV = "SATTRACK_VENDOR_DIR"   # tests and local experiments only; production uses static/vendor
LOCK_PATH = REPO_ROOT / "vendor" / "cesium.lock"
VIEWER_DIR = REPO_ROOT / "static" / "viewer"
PASSES_URL = "/static/passes/"
# The cloud forecast (D-150). One worker's file may reach Open-Meteo; the pages themselves may not (register_security_headers)
WEATHER_HOST, WEATHER_FILE = "https://api.open-meteo.com", "cloud_worker.js"
PASSES_DIR = REPO_ROOT / "static" / "passes"   # the pass predictor's page (roadmap 7.1, D-081)
VENDOR_URL = "/static/vendor/"
SUFFIX = {"br": ".br", "gzip": ".gz"}
MIMETYPES = {".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".md": "text/markdown",
             ".jpg": "image/jpeg", ".png": "image/png", ".svg": "image/svg+xml"}
IMMUTABLE = "public, max-age=31536000, immutable"

# HSTS (proposed D-038): a short max-age first, raised once HTTPS on every host name is confirmed; no
# includeSubDomains or preload, which are hard to undo.
HSTS = "max-age=86400"

# Google Analytics, which loads only for visitors who allow it (assets/12_analytics_choice.js, D-139). A policy can't follow
# a choice kept in the browser, so its hosts are allowed on every page; the script is what decides. Nothing else is.
ANALYTICS_HOSTS = {
    "script-src": ["https://www.googletagmanager.com"],
    "img-src": ["https://www.googletagmanager.com", "https://*.google-analytics.com"],
    "connect-src": ["https://www.googletagmanager.com", "https://*.google-analytics.com", "https://*.analytics.google.com"],
}


def vendor_dir(environ=os.environ):
    return Path(environ.get(VENDOR_DIR_ENV) or REPO_ROOT / "static" / "vendor")


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_vendor(directory=None, lock_path=LOCK_PATH):
    """The verified vendor manifest, or (None, reason). Checks the manifest was written for the committed lock and
    that every file (and pre-compressed copy) matches its SHA-256."""
    directory = Path(directory or vendor_dir())
    try:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return None, f"no readable {directory / 'manifest.json'} ({type(e).__name__}): run python vendor/fetch.py"
    if manifest.get("lock_sha256") != hashlib.sha256(Path(lock_path).read_bytes()).hexdigest():
        return None, "static/vendor was built from a different vendor/cesium.lock: run python vendor/fetch.py"
    for rel, entry in manifest.get("files", {}).items():
        for enc, info in [("identity", entry)] + list(entry.get("encodings", {}).items()):
            path = directory / (rel + SUFFIX.get(enc, ""))
            try:
                if _sha256(path) != info["sha256"]:
                    return None, f"{rel} ({enc}) does not match the manifest"
            except OSError:
                return None, f"{rel} ({enc}) is missing"
    manifest["dir"] = str(directory)
    return manifest, None


def viewer_config(manifest):
    """What the browser needs (the viewer-config store): same-origin URLs only. Viewer files carry a content hash so
    a deploy is picked up at once; vendor folders are versioned."""
    dest = {p["name"]: p["dest"] for p in manifest["packages"]}

    def own(name):
        return f"/static/viewer/{name}?v={_sha256(VIEWER_DIR / name)[:12]}"

    return {"module": own("viewer.js"), "worker": own("worker.js"), "css": own("viewer.css"),
            "filterSpec": own("filter_spec.js"), "selection": own("selection.js"),
            # the time bar (roadmap 3.15 and 3.5's time controls, D-065): loaded alongside Cesium
            "timebar": own("timebar.js"),
            "cesium": f"{VENDOR_URL}{dest['cesium']}/", "satellite": f"{VENDOR_URL}{dest['satellite.js']}/",
            "data": "/data/objects.json",
            # the selection panel's details (roadmap 3.4, D-054): fetched by the worker on the first selection
            "detail": "/data/object_detail.json",
            # the filter spec's rules for the browser's implementation (static/viewer/filter_spec.js; roadmap 3.3a)
            "specRules": filter_spec.browser_rules()}


HOME_LIGHTS = "/static/lights/black-marble-2016-home.png"   # 2048 x 1024, made by vendor/night_lights.py


# Measured sea ice for a typical March, clear elsewhere (vendor/sea_ice.py, D-155). Every globe and map draws this one
# picture over Natural Earth, which has none. Its address is written once, in static/viewer/globe_look.js, and read from there
SEA_ICE = re.search(r'ICE_URL = "([^"]+)"', (VIEWER_DIR / "globe_look.js").read_text(encoding="utf-8")).group(1)


def home_globe_data_url():
    """The home globe's dataset on its versioned URL (app/core/home_globe_data.py): the version moves with each run's
    data, so the URL can be cached for good. None when the app holds no version (no objects dataset)."""
    from app.core.state import get_app_data
    version = get_app_data()["data"].get("dataset_versions", {}).get("home_globe")
    return f"/data/home_globe.json?v={version}" if version else None


def home_globe_config(manifest):
    """What the front page's globe needs (static/viewer/story_globe.js): same-origin URLs only. It draws with WebGL
    directly, without Cesium, from its own worker and dataset (app/core/home_globe_data.py)."""
    dest = {p["name"]: p["dest"] for p in manifest["packages"]}

    def own(name):
        return f"/static/viewer/{name}?v={_sha256(VIEWER_DIR / name)[:12]}"

    return {"module": own("home_stories.js"), "worker": own("home_worker.js"),
            "satellite": f"{VENDOR_URL}{dest['satellite.js']}/", "data": home_globe_data_url(),
            "earth": "/static/home/earth.jpg", "ice": SEA_ICE, "lights": HOME_LIGHTS, "sky": "/static/sky/"}


def launches_module_url():
    """The Upcoming launches page's script (static/viewer/launches_page.js, D-135)."""
    name = "launches_page.js"
    return f"/static/viewer/{name}?v={_sha256(VIEWER_DIR / name)[:12]}"


def launches_globe_config(manifest):
    """What the Upcoming launches page's globe loads: the front page's files, drawn by its own script."""
    return {k: v for k, v in home_globe_config(manifest).items() if k != "module"}


def launch_records_url():
    """Past launches worked out for that page (app/core/launch_records.py), on a URL that moves with its content."""
    from app.core.state import get_app_data
    version = get_app_data()["data"].get("dataset_versions", {}).get("launch_records")
    return f"/data/launch_records.json?v={version}" if version else None


def launch_history_config(every):
    """What the pages of past launches load (static/viewer/launch_history.js, D-143): the globe's pictures, when the site has them, and for
    the Every launch page the list and the names, each on a URL that moves with its content."""
    from app.core.state import get_app_data
    versions, state = get_app_data()["data"].get("dataset_versions", {}), viewer_state()
    globe = {k: v for k, v in home_globe_config(state["manifest"]).items() if k in ("earth", "ice", "lights")} if state["available"] else None
    files = {k: f"/data/{name}.json?v={versions[name]}" for k, name in (("list", "launch_list"), ("names", "launch_names")) if name in versions} if every else {}
    return {"globe": globe, **files}


def reentry_urls():
    """The re-entry pages' two files of everything since 1957 (app/core/reentry_records.py), each on a URL that moves with its
    content; {} until the pipeline publishes reentries_past."""
    from app.core.state import get_app_data
    versions = get_app_data()["data"].get("dataset_versions", {})
    return {short: f"/data/{name}.json?v={versions[name]}" for short, name in (("list", "reentry_list"), ("big", "reentry_big")) if name in versions}


def profile_script_url():
    """The full fleet pages' script (static/viewer/fleet_profile.js, D-134)."""
    name = "fleet_profile.js"
    return f"/static/viewer/{name}?v={_sha256(VIEWER_DIR / name)[:12]}"


def entry_script_url():
    """/fleets' script (static/viewer/fleets_entry.js)."""
    name = "fleets_entry.js"
    return f"/static/viewer/{name}?v={_sha256(VIEWER_DIR / name)[:12]}"


def uses_script_url():
    """The script of the What satellites do pages (static/viewer/satellite_uses.js, D-144)."""
    name = "satellite_uses.js"
    return f"/static/viewer/{name}?v={_sha256(VIEWER_DIR / name)[:12]}"


def fleet_preload_header(script):
    """{"Link": ...} for a fleet page with a globe: its script and the globe's module, dataset, worker and first pictures,
    asked for with the page instead of one after another once the page has loaded. {} when the globe can't run here."""
    state = viewer_state()
    if not state["available"]:
        return {}
    page = f"/static/viewer/{script}?v={_sha256(VIEWER_DIR / script)[:12]}"
    links = [f"<{url}>; rel=modulepreload" for url in (page, *(f"/static/viewer/{name}" for name in HOME_GLOBE_IMPORTS))]
    return {"Link": ", ".join(links + _globe_preloads(state["manifest"]))}


def profile_globe_config():
    """What the full fleet pages' globes load, the front page's; None when the globe can't run here."""
    state = viewer_state()
    if not state["available"]:
        return None
    return {k: v for k, v in home_globe_config(state["manifest"]).items() if k != "module"}


HOME_PATH = "/"
# home_stories.js's static imports. Imported by the relative name, so their URLs carry no ?v= (tests/app/test_home.py
# checks this list against the file's imports)
HOME_GLOBE_IMPORTS = ("story_globe.js", "countdown.js")


def home_preload_urls(manifest):
    """What the home page's globe loads first, for the browser to fetch while Dash draws the page (D-103 note,
    19 Dec 2026): home_stories.js (the URL assets/14_home.js imports) and its static imports. Not /data/objects.json, which
    this page never needs."""
    return ([f"/static/viewer/home_stories.js?v={_sha256(VIEWER_DIR / 'home_stories.js')[:12]}"]
            + [f"/static/viewer/{name}" for name in HOME_GLOBE_IMPORTS])


# what home_worker.js imports from satellite.js (static/viewer/home_worker.js: init)
HOME_WORKER_SATELLITE = ("dist/io.js", "dist/propagation.js")
_IMPORT = re.compile(r"""^\s*(?:import|export)\b[^;'"]*?from\s+['"](\.\.?/[^'"]+\.js)['"]""", re.M)


def module_graph(folder, entries):
    """Every module the entries import statically, and theirs, as paths under `folder`, in the order met (read from
    the files themselves, so the list follows the vendored version)."""
    seen = []

    def visit(rel):
        if rel in seen:
            return
        seen.append(rel)
        path = folder / rel
        if not path.is_file():
            return
        base = Path(rel).parent
        for found in _IMPORT.findall(path.read_text(encoding="utf-8")):
            visit(posixpath.normpath((base / found).as_posix()))

    for entry in entries:
        visit(entry)
    return seen


def home_worker_preload_urls(manifest):
    """The home globe's worker and the satellite.js modules it imports. A module worker's own imports can't be
    modulepreloaded into the page, so they are hinted as fetches: the browser downloads them while Dash draws the page
    and the worker then finds them in its HTTP cache (the vendor files are cached immutable; the worker's own file is
    revalidated) instead of loading them one level of imports at a time (measured on a 4x-slowed phone, 20 Dec 2026:
    the worker and its imports took ~3 s after the globe started)."""
    dest = {p["name"]: p["dest"] for p in manifest["packages"]}
    folder = vendor_dir() / dest["satellite.js"]
    return ([f"/static/viewer/home_worker.js?v={_sha256(VIEWER_DIR / 'home_worker.js')[:12]}"]
            + [f"{VENDOR_URL}{dest['satellite.js']}/{rel}" for rel in module_graph(folder, HOME_WORKER_SATELLITE)])


def home_preload_header(manifest):
    """The `Link` header value: one rel=modulepreload per page module URL (the modules' default CORS mode, which
    same-origin import() uses too, so the preloaded copy is the one used); the home globe's dataset as rel=preload
    as=fetch with crossorigin (the mode and credentials of assets/14_home.js's fetch(), so that fetch takes the
    preloaded response: one download); and the worker's files as fetches for the HTTP cache. Not /data/objects.json
    (the tracker's, not fetched here); the first frame's pictures (home_picture_preload_urls). All the fetch hints
    are fetchpriority=low, so the page's own code and headline go first (measured 20 Dec 2026 on a slowed phone: at
    default priority the headline came ~0.8 s later and the globe ~0.9 s later)."""
    return ", ".join([f"<{url}>; rel=modulepreload" for url in home_preload_urls(manifest)] + _globe_preloads(manifest))


def _globe_preloads(manifest):
    links, data = [], home_globe_data_url()
    if data:
        links.append(f"<{data}>; rel=preload; as=fetch; crossorigin=anonymous; fetchpriority=low")
    links += [f"<{url}>; rel=preload; as=fetch; crossorigin=anonymous; fetchpriority=low" for url in home_worker_preload_urls(manifest)]
    links += [f"<{url}>; rel=preload; as=image; fetchpriority=low" for url in home_picture_preload_urls(manifest)]
    return links


def home_picture_preload_urls(manifest):
    """The pictures the globe's first frame needs: the Earth, the sea ice and the city lights."""
    return ["/static/home/earth.jpg", SEA_ICE, HOME_LIGHTS]


def register_home_preload(server):
    """Send the home globe's preload hints with the home page only. Dash serves one index page for every route, so the
    hints go on by path: another page never fetches the globe's files it won't use. Nothing is sent when the viewer
    files aren't there (the home page then shows a plain link, D-080)."""

    @server.after_request
    def add_home_preload(response):
        if (request.path == HOME_PATH and request.method in ("GET", "HEAD") and response.status_code == 200
                and response.mimetype == "text/html"):
            manifest = viewer_state()["manifest"]
            if manifest:
                response.headers.add("Link", home_preload_header(manifest))
        return response


def passes_filters(options):
    """The Passes page's Filter screen (D-085; owner, 7 Dec 2026: every filter the tracker has, with the same labels,
    options and matching rules): the tracker panel's choices and defaults, its "More filters" rows' labels (from the
    filter spec's schema) and the dropdowns' options (the same lists the tracker's panel shows). The page builds the
    same filter spec as helper__app_data.sidebar_filter_spec and the worker applies it with the browser's filter-spec
    implementation (static/viewer/filter_spec.js), which the tracker uses too."""
    from app.helper.helper__app_data import (JUNK_TYPES, OBJECT_TYPES, ORBIT_CLASSES, ORBIT_NAMES, STATUS_CHOICES, UNKNOWN,
                                             launch_year_bounds)
    from app.helper.helper__filter_display import ROWS, TYPE_LABELS, default_controls, widened_controls
    options = options or {}
    pick = lambda name: [str(v) for v in options.get(name, [])]
    defaults = {k: v for k, v in default_controls().items() if k not in ("satname", "satcatid", "stations")}
    # the tracker's "filters nothing out" values, every object type included: the Passes filter's Space stations
    # quick pick starts from these (owner, 7 Dec 2026: the Filter starts from "Space stations")
    wide = {**{k: v for k, v in widened_controls().items() if k not in ("satname", "satcatid", "stations")},
            "types": list(OBJECT_TYPES), "systemprimary": False}
    return {"types": [[t, TYPE_LABELS[t]] for t in OBJECT_TYPES], "junk": list(JUNK_TYPES),
            # status as a list: the page's config is written with sorted keys, which would reorder a dict
            "status": [[k, list(v)] for k, v in STATUS_CHOICES.items()], "orbits": [[c, ORBIT_NAMES[c]] for c in ORBIT_CLASSES],
            "years": [int(y) for y in launch_year_bounds()], "unknown": UNKNOWN,
            "rows": {name: filter_spec.label(field) for name, field in ROWS.items()},
            "options": {name: pick(name) for name in ("constellation", "system", "owner", "launchvehicle", "purpose")},
            "defaults": {k: ([int(y) for y in v] if k == "year" else v) for k, v in defaults.items()},
            "wide": {k: ([int(y) for y in v] if k == "year" else v) for k, v in wide.items()}}


def passes_config(manifest, options=None, datasets=()):
    """What the Passes page's script needs (roadmap 7.1, D-081): same-origin URLs only, never anything about the
    visitor. Its own files carry a content hash; the vendor folders are versioned. The reference datasets (D-082,
    amended: zones, places, wmm) are published by the pipeline like objects.json and served at /data/<name>.json;
    `datasets` names the ones the app has loaded, and without one the page leaves out what it feeds."""
    dest = {p["name"]: p["dest"] for p in manifest["packages"]}

    def own(name):
        return f"{PASSES_URL}{name}?v={_sha256(PASSES_DIR / name)[:12]}"

    def reference(name):
        return f"/data/{name}.json" if name in datasets else None

    return {"module": own("passes.js"), "core": own("passes_core.js"), "worker": own("passes_worker.js"),
            "css": own("passes.css"),
            "cloud": own(WEATHER_FILE), "weather": WEATHER_HOST,   # the cloud forecast (D-150), asked for once a visitor presses
            "satellite": f"{VENDOR_URL}{dest['satellite.js']}/",
            "data": "/data/objects.json",      # the same orbit data the tracker loads
            "search": "/data/search.json",     # the tracker's browsable satellite list (D-052)
            # the world map for "On the map": Cesium's Natural Earth II tiles (D-022), already self-hosted
            "earth": f"{VENDOR_URL}{dest['cesium']}/Assets/Textures/NaturalEarthII/", "ice": SEA_ICE,
            # Look now (D-083): the compass view, and NOAA's World Magnetic Model for true north. Without the model
            # the view still loads and treats the compass's north as true north.
            "look": own("look.js"), "wmmModule": own("wmm.js"), "wmm": reference("wmm"),
            "zones": reference("zones"),     # IANA time zones: the "rough guess" (D-082)
            "places": reference("places"),   # Natural Earth's places: "near <town>" and the big-city chips
            # the Filter screen (D-085): the tracker's filters, and the filter spec's browser implementation and rules
            "filters": passes_filters(options),
            "filterSpec": f"/static/viewer/filter_spec.js?v={_sha256(VIEWER_DIR / 'filter_spec.js')[:12]}",
            "specRules": filter_spec.browser_rules()}


def radio_config():
    """What the Radio satellites page's script needs (D-128): the pass predictor's calculations, satellite.js and the
    place datasets, same-origin only. {} when the vendor files don't verify: the page then keeps its list and leaves
    out passes and what is overhead."""
    state = viewer_state()
    if not state["available"]:
        return {}
    from app.layouts.layout_passes import loaded_datasets
    full = passes_config(state["manifest"], None, loaded_datasets())
    return {**{k: full[k] for k in ("core", "satellite", "zones", "places")}, "signals": "/radio/signals.json"}


_STATE = {"checked": False, "manifest": None, "reason": None}


def viewer_state():
    """{'available': bool, 'manifest': ..., 'reason': ...}, worked out once per process and logged. Not available
    means the vendor files are missing or don't verify (a broken build or a local checkout without them): the globe's
    pane then says so instead of loading (D-080)."""
    if not _STATE["checked"]:
        _STATE["checked"] = True
        manifest, reason = load_vendor()
        _STATE["manifest"], _STATE["reason"] = manifest, reason
        if manifest:
            print(f" - Cesium viewer: {len(manifest['files'])} vendor files verified")
        else:
            print(f" - Cesium viewer: WARNING unavailable, the tracker shows no map: {reason}")
    return {"available": _STATE["manifest"] is not None, "manifest": _STATE["manifest"], "reason": _STATE["reason"]}


def reset_viewer_state():
    _STATE.update(checked=False, manifest=None, reason=None)


# ---- GET /static/vendor/<path> ----------------------------------------------------------------------------------

def vendor_response(manifest, rel, accept_encoding, if_none_match):
    entry = manifest["files"].get(rel) if manifest else None
    if entry is None:
        return None
    enc = choose_encoding(accept_encoding, entry.get("encodings", {})) or "identity"
    info = entry if enc == "identity" else entry["encodings"][enc]
    headers = {"Cache-Control": IMMUTABLE, "ETag": f'"{info["sha256"]}"', "X-Content-Type-Options": "nosniff"}
    if entry.get("encodings"):
        headers["Vary"] = "Accept-Encoding"
    if if_none_match and parse_etags(if_none_match).contains_weak(info["sha256"]):
        return Response(status=304, headers=headers)
    path = Path(manifest["dir"]) / (rel + SUFFIX.get(enc, ""))
    resp = send_file(path, mimetype=MIMETYPES.get(Path(rel).suffix, "application/octet-stream"),
                     conditional=False, etag=False, max_age=None)
    resp.headers.update(headers)
    if enc != "identity":
        resp.headers["Content-Encoding"] = enc   # also tells flask-compress to leave it alone
    return resp


def register_vendor_routes(server):
    """GET /static/vendor/<path>: more specific than Flask's /static/<path>, so it takes these URLs."""

    @server.route(VENDOR_URL + "<path:rel>")
    def serve_vendor(rel):
        response = vendor_response(viewer_state()["manifest"], rel, request.headers.get("Accept-Encoding"),
                                   request.headers.get("If-None-Match"))
        if response is None:
            abort(404)
        return response


# ---- Security headers --------------------------------------------------------------------------------------------

def inline_script_hashes(app):
    """CSP hashes of every inline script the page carries: Dash's own (renderer, clientside callbacks) and any in
    app.index_string (none now)."""
    hashes = set(app.csp_hashes())
    for body in re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", app.index_string, flags=re.S):
        if body.strip():
            hashes.add("'sha256-" + base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode() + "'")
    return sorted(hashes)


def content_security_policy(app, reach=()):
    """The enforced policy (D-041, roadmap 3.6): same origin for everything the viewer uses ('self', worker-src 'self'), plus
    'wasm-unsafe-eval' for the small WebAssembly modules Cesium compiles at load (and satellite.js's WASM engine in
    roadmap 3.11), and no 'unsafe-eval' (vendor/cesium.lock patches Cesium's one eval). The only
    other site allowed is Google Analytics (ANALYTICS_HOSTS), for visitors who say yes. Enforced since roadmap 3.6, once the Plotly 2D map and its blob: workers
    went (D-080). Styles allow 'unsafe-inline' because Dash components write style attributes and <style> elements
    (React's style prop and dcc components' own CSS); scripts never do: inline scripts are allowed by hash only.
    There is no report endpoint (D-041): a blocked resource shows in the browser console, and the browser tests fail
    on any violation. reach: further hosts scripts may ask, for the one file that needs it (D-150)."""
    directives = {
        "default-src": ["'self'"],
        "script-src": ["'self'", "'wasm-unsafe-eval'", "'report-sample'"] + inline_script_hashes(app)
        + ANALYTICS_HOSTS["script-src"],
        "style-src": ["'self'", "'unsafe-inline'"],
        "img-src": ["'self'", "data:", "blob:"] + ANALYTICS_HOSTS["img-src"],
        "font-src": ["'self'", "data:"],
        "connect-src": ["'self'", *reach] + ANALYTICS_HOSTS["connect-src"],
        "worker-src": ["'self'"],
        "object-src": ["'none'"],
        "base-uri": ["'self'"],
        "form-action": ["'self'"],
        "frame-ancestors": ["'self'"],
    }
    return "; ".join(f"{k} {' '.join(v)}" for k, v in directives.items())


def register_security_headers(app):
    """Content-Security-Policy (enforced, D-041) and HSTS on every response (proposed D-038). A worker follows the policy
    sent with its own file, so the cloud forecast's host is allowed there and on no page (D-150)."""
    policy, weather = content_security_policy(app), content_security_policy(app, [WEATHER_HOST])

    @app.server.after_request
    def add_security_headers(response):
        response.headers.setdefault("Content-Security-Policy", weather if request.path == PASSES_URL + WEATHER_FILE else policy)
        response.headers.setdefault("Strict-Transport-Security", HSTS)
        return response

    return policy


def https_redirect_response():
    """Plain HTTP goes to HTTPS (proposed D-074). Heroku's router ends TLS and says how the visitor connected in
    X-Forwarded-Proto; only "http" is redirected. With no header (local runs, tests) or "https", the request goes on.
    GET and HEAD get 301 (permanent; browsers and search engines remember it). Any other method gets 308, which is
    also permanent but keeps the method and body, so a POST (a Dash callback) is not turned into a GET."""
    if request.headers.get("X-Forwarded-Proto", "").strip().lower() != "http":
        return None
    # The query string goes through as sent (request.url would re-quote it, e.g. %28 to "(")
    parts = urlsplit(request.base_url)
    url = urlunsplit(("https", parts.netloc, parts.path, request.query_string.decode("latin-1"), ""))
    return redirect(url, code=301 if request.method in ("GET", "HEAD") else 308)


def register_https_redirect(server):
    """On every request: HTTPS is not part of the viewer (proposed D-074)."""
    server.before_request(https_redirect_response)


def register_viewer(app):
    """Call after every callback is registered (the CSP hashes include clientside callbacks). The headers are sent
    whether or not the vendor files verified: they are the site's, as production has sent them since D-052."""
    register_vendor_routes(app.server)
    register_https_redirect(app.server)
    register_security_headers(app)
    register_home_preload(app.server)

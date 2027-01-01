"""Browser (E2E) test set-up: start the app on the sample, open it in headless Chromium, fail on browser errors.

Run: uv run --group e2e playwright install chromium   (once)
     uv run --group e2e pytest tests/e2e -q
"""
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from urllib.parse import urlsplit
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))   # the repo root: app.core.viewer's host list
from _support import load_sample, reference_time  # noqa: E402
from alone import turn_for  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
LOCAL = "http://127.0.0.1"
# Software WebGL: the Cesium viewer needs WebGL, and CI runners have no GPU.
CHROMIUM_ARGS = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
# Console messages caused by the blocked third-party requests (below). Requests to the app itself are checked
# separately (requestfailed / HTTP status), so ignoring these can't hide a failure of the app.
BLOCKED_REQUEST_MESSAGES = ("Failed to load resource", "Failed to fetch")


def pytest_configure(config):
    config.addinivalue_line("markers", "alone: measures speed, so no other test runs beside it (tests/e2e/alone.py)")


@pytest.hookimpl(hookwrapper=True, tryfirst=True)   # outermost: the wait for a turn is not part of the test's own time limit
def pytest_runtest_protocol(item):
    turn = turn_for(item)
    if turn is None:
        yield
    else:
        with turn:
            yield


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def base_url(tmp_path_factory, vendor_dir):
    """The app as production runs it: the Cesium viewer (always on since D-080) with the real vendor files."""
    env = dict(os.environ, SATTRACK_VENDOR_DIR=str(vendor_dir))
    yield from _serve(tmp_path_factory, env)


@pytest.fixture(scope="session")
def orbit_url(tmp_path_factory, vendor_dir):
    """The app with Events > Orbit changes switched on (SATTRACK_ORBIT_CHANGES=1, as it will be once it ships), serving
    the sample's orbit-history files (tests/app_data/history)."""
    env = dict(os.environ, SATTRACK_VENDOR_DIR=str(vendor_dir), SATTRACK_ORBIT_CHANGES="1")
    yield from _serve(tmp_path_factory, env)


@pytest.fixture(scope="session")
def no_close_passes_url(tmp_path_factory, vendor_dir):
    """The app on a copy of the sample without the close_passes dataset: the home page's Next card then has one row
    (the countdown to the next object down) instead of three, for the row layout checks (tests/e2e/test_home.py)."""
    import shutil
    from _support import APP_DATA_DIR
    data_dir = tmp_path_factory.mktemp("no-close-passes")
    shutil.copytree(APP_DATA_DIR, data_dir, dirs_exist_ok=True, ignore=shutil.ignore_patterns("close_passes.json.*"))
    env = dict(os.environ, SATTRACK_VENDOR_DIR=str(vendor_dir), SATTRACK_E2E_DATA_DIR=str(data_dir))
    yield from _serve(tmp_path_factory, env)


# The worst case the front page's stories must hold (owner, 22 Dec 2026: text overflowing a tile is "an unacceptable design bug"):
# the longest object name Space-Track gives (24 characters, no space to break on), a countdown at its longest
# ("in 59 min"), six-digit figures and a two-digit distance. tests/e2e/test_home.py checks it at every width.
WORST_NAME = "DB-PRECISIONFLIGHTWORKSP"


def write_worst_case_data(data_dir):
    """Rewrite a copy of the sample (in `data_dir`) to the worst case: History 150,000 objects of which 100,000
    payloads (all Starlinks) and 100,000 back down ("More than half"); the first forecast still to come named
    WORST_NAME and due 59 min 10 s after the forecast clock; 10,000 close passes still to come, the closest 12.3 km,
    within 12.5 km in the 23 hours left of a 24-hour window. The first story's figures come from the objects dataset, which
    can't reach 100,000 here: tests/e2e/serve.py sets them (SATTRACK_E2E_WORST_CASE)."""
    import gzip
    import json
    from datetime import timedelta
    from _support import forecast_time

    def rewrite(name, change):
        path = Path(data_dir) / f"{name}.json.gz"
        doc = json.loads(gzip.decompress(path.read_bytes()))
        change(doc)
        path.write_bytes(gzip.compress(json.dumps(doc).encode()))
        (Path(data_dir) / f"{name}.json.br").unlink(missing_ok=True)   # the app reads .br first: keep one copy

    def history(doc):
        star = lambda n: [{"celestrak_constellation_name": "Starlink", "object_count": n}]
        row = lambda kind, end, n, cons: {"sat_type_class": kind, "orbit_end_kind": end, "flag_earth_orbit": 1,
                                          "flag_attached": 0, "object_count": n, "first_launch_date": "1957-10-04",
                                          "last_launch_date": "2026-12-01", "constellation_object_counts": cons}
        doc["records"] = [row("P", "in_orbit", 50_000, star(50_000)), row("P", "came_down_to_earth", 50_000, star(50_000)),
                          row("R", "came_down_to_earth", 50_000, [])]
        doc["count"] = len(doc["records"])

    at = forecast_time()

    def forecasts(doc):
        latest = [r for r in doc["records"] if r["flag_latest_message"] == 1]
        ahead = sorted((r for r in latest if r["predicted_decay_epoch"] >= at.isoformat()), key=lambda r: r["predicted_decay_epoch"])
        first = ahead[0]
        first["object_name"], first["predicted_decay_epoch"] = WORST_NAME, (at + timedelta(minutes=59, seconds=10)).isoformat()

    def passes(doc):
        start = at - timedelta(hours=1)
        template = doc["records"][0]
        doc.update(window_start=start.strftime("%Y-%m-%dT%H:%M:%SZ"), window_hours=24, threshold_km=12.5)
        doc["records"] = [{**template, "closest_utc": (at + timedelta(seconds=5 * (i + 1))).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                           "miss_km": 12.3 + (i % 3) * 0.05} for i in range(10_000)]
        doc["count"] = len(doc["records"])

    rewrite("history_summary", history)
    rewrite("reentry_predictions", forecasts)
    rewrite("close_passes", passes)


@pytest.fixture(scope="session")
def worst_case_url(tmp_path_factory, vendor_dir):
    """The app on the worst case (write_worst_case_data and SATTRACK_E2E_WORST_CASE), with Events > Orbit changes on."""
    import shutil
    from _support import APP_DATA_DIR
    data_dir = tmp_path_factory.mktemp("worst-case")
    shutil.copytree(APP_DATA_DIR, data_dir, dirs_exist_ok=True)
    write_worst_case_data(data_dir)
    env = dict(os.environ, SATTRACK_VENDOR_DIR=str(vendor_dir), SATTRACK_E2E_DATA_DIR=str(data_dir),
               SATTRACK_ORBIT_CHANGES="1", SATTRACK_E2E_WORST_CASE="1")
    yield from _serve(tmp_path_factory, env)


@pytest.fixture(scope="session")
def fleets_url(tmp_path_factory, vendor_dir):
    """The app with the fleet_profiles sample (tests/app_data/fleet_profiles): the fleets' full pages (D-134)."""
    import shutil
    data_dir = tmp_path_factory.mktemp("fleets-data")
    shutil.copytree(REPO_ROOT / "tests" / "app_data", data_dir, dirs_exist_ok=True)
    for f in (data_dir / "fleet_profiles").iterdir():
        shutil.copy(f, data_dir / f.name)
    env = dict(os.environ, SATTRACK_VENDOR_DIR=str(vendor_dir), SATTRACK_E2E_DATA_DIR=str(data_dir))
    yield from _serve(tmp_path_factory, env)


@pytest.fixture(scope="session")
def vendor_dir():
    """The real self-hosted Cesium and satellite.js, fetched and verified by vendor/fetch.py (D-014) into
    SATTRACK_VENDOR_DIR if set (e.g. outside a synced folder), else static/vendor. Downloads only when the folder
    doesn't match vendor/cesium.lock; SATTRACK_VENDOR_CACHE keeps the tarballs between runs."""
    out = Path(os.environ.get("SATTRACK_VENDOR_DIR") or REPO_ROOT / "static" / "vendor")
    cmd = [sys.executable, str(REPO_ROOT / "vendor" / "fetch.py"), "--out", str(out)]
    if os.environ.get("SATTRACK_VENDOR_CACHE"):
        cmd += ["--cache", os.environ["SATTRACK_VENDOR_CACHE"]]
    subprocess.run(cmd, check=True, cwd=REPO_ROOT, timeout=600)
    return out


@pytest.fixture(scope="session")
def viewer_url(base_url):
    """The globe's tests run against production's set-up (the viewer is always on, D-080), on the same server."""
    return base_url


@pytest.fixture(scope="session")
def budget_data(tmp_path_factory):
    """A copy of the sample's files with objects.json.br/.gz replaced by a full-size synthetic catalogue
    (tests/e2e/test_viewer.py synthetic_catalogue). The same folder serves this branch and the baseline, so the
    start-up comparison measures the code, not the data."""
    import brotli
    import gzip
    import shutil

    from test_viewer import synthetic_catalogue
    data_dir = tmp_path_factory.mktemp("budget-data")
    for f in (REPO_ROOT / "tests" / "app_data").iterdir():
        if f.is_file():
            shutil.copy(f, data_dir / f.name)
    body = synthetic_catalogue()
    (data_dir / "objects.json.br").write_bytes(brotli.compress(body, quality=5))
    (data_dir / "objects.json.gz").write_bytes(gzip.compress(body, 6))
    return data_dir


@pytest.fixture(scope="session")
def budget_url(tmp_path_factory, vendor_dir, budget_data):
    """The viewer app serving the full-size catalogue, for the D-027 budget and the D-042 start-up checks."""
    env = dict(os.environ, SATTRACK_VENDOR_DIR=str(vendor_dir), SATTRACK_E2E_DATA_DIR=str(budget_data))
    yield from _serve(tmp_path_factory, env)


@pytest.fixture(scope="session")
def baseline_url(tmp_path_factory, budget_data):
    """The baseline for the start-up comparison (D-042): the target branch, checked out by CI into
    SATTRACK_BASELINE_DIR, serving the same full-size catalogue with its own pinned vendor files. None when the
    variable isn't set or the baseline has no viewer yet (e.g. main before roadmap 3.2)."""
    root = os.environ.get("SATTRACK_BASELINE_DIR")
    if not root:
        yield None
        return
    root = Path(root).resolve()
    if not ((root / "vendor" / "fetch.py").is_file() and (root / "tests" / "e2e" / "serve.py").is_file()):
        yield None
        return
    out = tmp_path_factory.mktemp("baseline-vendor")
    cmd = [sys.executable, str(root / "vendor" / "fetch.py"), "--out", str(out)]
    if os.environ.get("SATTRACK_VENDOR_CACHE"):
        cmd += ["--cache", os.environ["SATTRACK_VENDOR_CACHE"]]
    subprocess.run(cmd, check=True, cwd=root, timeout=600)
    env = dict(os.environ, SATTRACK_VENDOR_DIR=str(out), SATTRACK_E2E_DATA_DIR=str(budget_data))
    yield from _serve(tmp_path_factory, env, root=root)


def _serve(tmp_path_factory, env, root=REPO_ROOT):
    """The app on a free local port (tests/e2e/serve.py of `root`: this checkout, or the baseline's). Its log goes
    to a file, not a pipe: an unread pipe fills up and blocks the server."""
    port = _free_port()
    log_path = tmp_path_factory.mktemp("e2e") / "app.log"
    with open(log_path, "w", encoding="utf-8") as log:
        proc = subprocess.Popen([sys.executable, str(root / "tests" / "e2e" / "serve.py"), str(port)],
                                cwd=root, stdout=log, stderr=subprocess.STDOUT, env=env)
        url = f"{LOCAL}:{port}"
        deadline = time.time() + 120
        while True:
            if proc.poll() is not None:
                raise RuntimeError("app exited:\n" + log_path.read_text(errors="replace")[-3000:])
            try:
                urllib.request.urlopen(url + "/_dash-layout", timeout=2)
                break
            except OSError:
                if time.time() > deadline:
                    proc.kill()
                    raise RuntimeError("app did not start within 120 s")
                time.sleep(0.5)
        yield url
        proc.terminate()
        proc.wait(timeout=10)


OFFSITE = re.compile(r"^(?!http://127\.0\.0\.1[:/]).*")
# Every request that isn't to loopback goes to a proxy nothing listens on, so it fails at the network layer,
# whichever page, worker or service worker makes the request and however a test opened its page. Chromium never proxies loopback, so the app is unaffected.
OFFLINE_PROXY = {"server": "http://127.0.0.1:9", "bypass": "127.0.0.1,localhost"}


def launch_offline(browser_type, args):
    """A browser that can only reach the local test server: the dead proxy above, plus new_context/new_page wrapped
    so every context also aborts off-site requests at once (the route below). Use this for any browser a test launches."""
    b = browser_type.launch(args=args, proxy=OFFLINE_PROXY)
    new_context = b.new_context

    def offline_context(**kwargs):
        ask = kwargs.pop("ask_analytics", False)
        context = new_context(**kwargs)
        context.route(OFFSITE, _offline)
        if not ask:   # the visitor has said no to analytics, so its card is never over what a test presses (D-139)
            context.add_init_script("try { localStorage.getItem('sattrack-analytics') || localStorage.setItem('sattrack-analytics', 'no'); } catch (e) {}")
        return context

    def offline_page(**kwargs):
        # A page from Browser.new_page owns its context: closing the page closes it, as Playwright's own does.
        context = offline_context(**kwargs)
        pg = context.new_page()
        pg.on("close", lambda _: context.close())
        return pg

    b.new_context = offline_context
    b.new_page = offline_page
    return b


@pytest.fixture(scope="session")
def browser():
    """Headless Chromium for every E2E test. Offline whatever the test does with it (launch_offline): tests that call
    browser.new_page() or browser.new_context() themselves get the same blocking as the page fixture."""
    with sync_playwright() as p:
        b = launch_offline(p.chromium, CHROMIUM_ARGS)
        yield b
        b.close()


CSP_RECORDER = """
window.__cspViolations = [];
document.addEventListener("securitypolicyviolation", (e) => window.__cspViolations.push(
    {directive: e.violatedDirective, blocked: e.blockedURI, source: e.sourceFile, sample: e.sample}));
"""
def _offline(route):
    """Third-party requests (analytics) are refused. (The Plotly 2D map's tiles, once answered with a blank PNG, went
    with that map in roadmap 3.6, D-080.)"""
    route.abort()


def _console_error(pg, msg):
    if msg.type == "error" and not any(m in msg.text for m in BLOCKED_REQUEST_MESSAGES):
        pg.errors.append(f"console: {msg.text}")


# What each browser reports when the page itself cancels a request: Chromium, Firefox, WebKit (only Chromium runs here).
ABORTED = {"net::ERR_ABORTED", "NS_BINDING_ABORTED", "cancelled"}
# Files served as they are (images, Cesium's code, tiles and workers, the app's own CSS and JS): nothing on the page
# depends on one finishing once the view that asked for it is gone.
STATIC_PATHS = ("/static/", "/assets/", "/_dash-component-suites/")
# How long after a cancelled data request a main-frame navigation still counts as its cause (see watch_requests).
ABORT_GRACE_S = 1.0


def watch_requests(pg):
    """Record every failed request to the app on pg.errors: an HTTP status of 400 or more ("HTTP <status>: <url>") or a
    request that never got an answer ("request failed: <url> (<reason>)").

    One kind of failure is not the app's: a request the browser cancelled because the page moved on. When a test
    navigates (or the page swaps view) while an image, tile or worker is still loading, Chromium drops it with
    net::ERR_ABORTED although nothing is broken (seen in CI on PRs that changed no app code, Dec 2026). Such a failure
    is skipped only when BOTH hold:
      - the reason is a cancellation (ABORTED), and
      - the page's main frame navigated (a new document or a same-document view change) after the request started,
        or the request is for a static file (STATIC_PATHS) rather than the page itself or the app's data and callbacks.
    Everything else still fails the test: 404s and 500s (they arrive as responses), refused connections, DNS and CORS
    failures, timeouts, net::ERR_FAILED, and a cancelled data or callback request while the page stayed put
    (tests/e2e/test_request_recorder.py checks both sides).

    The order of the two events is not fixed: on a slow runner Chromium can report the cancelled request a moment
    BEFORE it reports the navigation that caused it (seen in CI on the merges of #255 and #256, 24 Dec 2026). So a
    cancelled data request recorded while no navigation had happened yet is withdrawn again if the main frame
    navigates within ABORT_GRACE_S of the cancellation. A cancellation with no navigation after it stays an error."""
    pg.navigations = 0
    started = {}   # request -> pg.navigations when it was sent
    pending = []   # (time of the cancellation, its error line) for cancelled data requests not yet explained

    def navigated():
        pg.navigations += 1
        now = time.monotonic()
        for at, line in list(pending):
            if now - at <= ABORT_GRACE_S and line in pg.errors:
                pg.errors.remove(line)
        pending.clear()

    def on_request(req):
        try:
            if req.is_navigation_request() and req.frame == pg.main_frame:
                navigated()
        except Exception:   # a service-worker request has no frame
            pass
        started[req] = pg.navigations

    def on_framenavigated(frame):
        if frame == pg.main_frame:
            navigated()

    def on_failed(req):
        since = started.pop(req, pg.navigations)
        if not req.url.startswith(LOCAL):
            return
        reason = req.failure or ""
        line = f"request failed: {req.url} ({reason})"
        if reason in ABORTED:
            if pg.navigations > since or urlsplit(req.url).path.startswith(STATIC_PATHS):
                return
            pending.append((time.monotonic(), line))
        pg.errors.append(line)

    def on_response(resp):
        if resp.url.startswith(LOCAL) and resp.status >= 400:
            pg.errors.append(f"HTTP {resp.status}: {resp.url}")

    pg.on("request", on_request)
    pg.on("requestfinished", lambda req: started.pop(req, None))
    pg.on("framenavigated", on_framenavigated)
    pg.on("requestfailed", on_failed)
    pg.on("response", on_response)
    return pg


@pytest.fixture
def page(browser):
    """A desktop-size page that records uncaught JS errors, console errors and failed or 4xx/5xx requests to
    the app. Requests to anything but the local app (analytics, icon fonts, map styles and tiles) are blocked,
    so the tests never depend on the internet and never send analytics hits."""
    context = browser.new_context(viewport={"width": 1366, "height": 900})   # offline: see launch_offline
    # Also kept for the viewer tests: every off-site request (from the page or its workers) and every CSP violation
    # the page reports (window.__cspViolations; the policy is enforced since roadmap 3.6, so each one was blocked).
    context.add_init_script(CSP_RECORDER)
    pg = context.new_page()
    pg.offsite = []
    context.on("request", lambda req: req.url.startswith(("http:", "https:")) and not req.url.startswith(LOCAL)
               and pg.offsite.append(req.url))
    pg.errors = []
    pg.on("pageerror", lambda exc: pg.errors.append(f"JS error: {exc}"))
    pg.on("console", lambda msg: _console_error(pg, msg))
    watch_requests(pg)
    yield pg
    context.close()


def _record(pg):
    """The page fixture's recorders on a page: uncaught JS errors, console errors and failed or 4xx/5xx requests to the
    app (pg.errors), and an empty pg.offsite for the context's off-site listener to fill."""
    pg.offsite = []
    pg.errors = []
    pg.on("pageerror", lambda exc: pg.errors.append(f"JS error: {exc}"))
    pg.on("console", lambda msg: _console_error(pg, msg))
    watch_requests(pg)
    return pg


# What a page can leave behind for the next one in a shared context. The HTTP cache is not in the list: keeping it is
# the point. localStorage holds the tracker's remembered choices (selection, time bar, home place).
ORIGIN_STORAGE = "cookies,local_storage,indexeddb,service_workers,cache_storage,websql,file_systems"


@pytest.fixture(scope="module")
def warm_context(browser):
    """One desktop-size context per test module, so its HTTP cache is kept between tests: Cesium (~4 MB, served
    immutable) and the data are fetched and compiled once per module, not once per test (14 Dec 2026). Offline and
    recording like the page fixture's context (launch_offline). Not for tests that measure a cold start or change the
    context itself (permissions, routes, init scripts, the clock, localStorage they rely on keeping, as Passes'
    Remember does): those keep a fresh context."""
    context = browser.new_context(viewport={"width": 1366, "height": 900})   # offline: see launch_offline
    context.add_init_script(CSP_RECORDER)
    context.current = None
    context.on("request", lambda req: context.current is not None and req.url.startswith(("http:", "https:"))
               and not req.url.startswith(LOCAL) and context.current.offsite.append(req.url))
    yield context
    context.close()


@pytest.fixture
def warm_page(warm_context, base_url):
    """The page fixture on warm_context: a new page per test with its own recorders (errors and off-site requests
    start empty), after the app origin's storage and the cookies are cleared, so no test sees another's state."""
    warm_context.clear_cookies()
    pg = warm_context.new_page()
    cdp = warm_context.new_cdp_session(pg)
    cdp.send("Storage.clearDataForOrigin", {"origin": base_url, "storageTypes": ORIGIN_STORAGE})
    cdp.detach()
    warm_context.current = _record(pg)
    yield pg
    warm_context.current = None
    pg.close()


@pytest.fixture(scope="session")
def sample_df():
    return load_sample()


@pytest.fixture(scope="session")
def t_ref():
    return reference_time()

"""Shared set-up for the Passes page's browser tests (tests/e2e/test_passes.py, test_passes_layout.py).

The browser's clock is set to NOW (the evening the sample's element sets were published) and its time zone to
Europe/London. Expected results come from tests/e2e/_passes_reference.py (Python's sgp4 and its own geometry), never
from the page. The sample has no space station (tests/app_data/README.md), so the "tonight" tests flag two of its
low-orbit satellites in the dataset on its way to the browser.
"""
import functools
import gzip
import json
import re
from datetime import datetime, timezone

from playwright.sync_api import expect

import _passes_reference as reference
from _support import APP_DATA_DIR

TIMEOUT = 30_000
NOW = "2026-11-21T16:00:00Z"
NOW_MS = reference.ms_of(NOW)
LONDON = (51.51, -0.13)           # the IANA table's place for Europe/London, rounded to 0.01
DAY = 86400000
DAWN_MS = NOW_MS + 15.5 * 3600000   # 07:30 the next morning: after first light in London in late November
GA_HOSTS = ("https://www.googletagmanager.com/", "https://www.google-analytics.com/")
LOCAL_ONLY = re.compile(r"^(?!http://127\.0\.0\.1[:/]).*")

# window.__advance(ms) moves the clock on (Look now's tests jump past the end of a pass)
CLOCK = """(() => { const RealDate = Date; let shift = %d - RealDate.now(); window.__advance = (ms) => { shift += ms; };
  window.Date = class extends RealDate { constructor(...a) { super(...(a.length ? a : [RealDate.now() + shift])); } };
  window.Date.now = () => RealDate.now() + shift; window.Date.parse = RealDate.parse; window.Date.UTC = RealDate.UTC; })();"""
CSP_RECORDER = """window.__csp = []; document.addEventListener("securitypolicyviolation",
  (e) => window.__csp.push(e.violatedDirective + " " + e.blockedURI));"""


@functools.lru_cache(maxsize=None)
def records():
    doc = json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))
    return {r["satcat_id"]: r for r in doc["records"]}


@functools.lru_cache(maxsize=None)
def expected(satcat_id, days=5, min_angle=10, place=LONDON):
    return reference.passes(records()[satcat_id], place[0], place[1], NOW_MS, NOW_MS + days * DAY, min_angle)


@functools.lru_cache(maxsize=None)
def low_orbit_ids():
    return tuple(i for i, r in records().items() if r["orbit_class"] == "LEO" and r["object_type"] == "PAYLOAD"
                 and r["inclination"] > 50)


def firm(passes):
    """Passes neither model could count differently: not within 10 s of the half-minute limit for a visible one."""
    return all(not 20 <= p["run_seconds"] <= 40 and p["peak"]["angle"] > 10.1 for p in passes)


@functools.lru_cache(maxsize=None)
def star():
    """The sample satellite the journeys use: the one with the most visible passes from London in the 5 days after
    NOW that also has passes that are not visible, and none at a limit. Chosen with the reference, never the page."""
    def score(i):
        p = expected(i)
        ok = firm(p) and firm(expected(i, days=10)) and firm(expected(i, days=1)) and any(not x["visible"] for x in p)
        return (sum(x["visible"] for x in p) if ok and p and p[0]["visible"] and p[0]["start"] < DAWN_MS else 0, -i)
    best = max(low_orbit_ids(), key=score)
    assert score(best)[0] >= 3, score(best)
    return best


@functools.lru_cache(maxsize=None)
def stations():
    """Two sample satellites with a visible pass tonight (before the next dawn), to flag as space stations."""
    tonight = [i for i in low_orbit_ids() if firm(expected(i, days=1))
               and any(p["visible"] and p["start"] < DAWN_MS for p in expected(i, days=1))]
    assert len(tonight) >= 2
    return tuple(tonight[:2])


def which(page, name, tap=False):
    """Choose under "Which satellites": the Satellites row opens its four options in place (layout B, owner,
    7 Dec 2026); `name` is best, all, one (Choose) or filter."""
    if not page.locator("#p-which-sheet").count():
        (page.locator("#p-which-row").tap if tap else page.locator("#p-which-row").click)()
    (page.locator(f"#p-which-{name}").tap if tap else page.locator(f"#p-which-{name}").click)()


def clock(ms):
    """A time as the page shows it in London in November (GMT), to the minute."""
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%H:%M")


class Visit:
    """A browser context with the clock at NOW, off-site requests refused, and a record of what the page did."""

    def __init__(self, browser, base_url, width=1366, height=900, tz="Europe/London", geolocation=None, flag=(),
                 places=None, now_ms=NOW_MS, scripts=(), edit=None):
        phone = width < 600
        self.context = browser.new_context(viewport={"width": width, "height": height}, timezone_id=tz,
                                           has_touch=phone, is_mobile=phone, geolocation=geolocation,
                                           permissions=["geolocation"] if geolocation else [], accept_downloads=True)
        self.context.route(LOCAL_ONLY, lambda route: route.abort())
        self.context.add_init_script(CLOCK % now_ms)
        for script in scripts:   # e.g. stand-ins for a phone's sensors
            self.context.add_init_script(script)
        self.context.add_init_script(CSP_RECORDER)
        if flag or edit:   # mark sample satellites as space stations on the way to the browser, or change the file
            def flagged(route):
                doc = route.fetch().json()
                for r in doc["records"]:
                    if r["satcat_id"] in flag:
                        r["flag_space_station"] = 1
                if edit:
                    edit(doc)
                route.fulfill(json=doc)
            self.context.route("**/data/objects.json", flagged)
        if places is not None:   # the GeoNames file isn't pinned yet (D-082): hand the page one, as the build would
            self.context.route("**/test-places.json", lambda route: route.fulfill(json={"places": places}))

            def configured(route):
                response = route.fetch()
                body = response.text().replace('\\"places\\": null', '\\"places\\": \\"/test-places.json\\"')
                route.fulfill(response=response, body=body)
            self.context.route("**/_dash-update-component**", configured)
        self.base, self.phone = base_url, phone
        self.page = self.context.new_page()
        self.requests, self.errors = [], []
        self.context.on("request", lambda r: self.requests.append((r.method, r.url, r.post_data or "")))
        self.page.on("pageerror", lambda e: self.errors.append(f"JS error: {e}"))
        self.page.on("console", lambda m: m.type == "error" and "Failed to load resource" not in m.text
                     and self.errors.append(f"console: {m.text}"))
        self.page.on("response", lambda r: r.url.startswith(base_url) and r.status >= 400
                     and self.errors.append(f"HTTP {r.status}: {r.url}"))

    def open(self, path="/passes"):
        self.page.goto(self.base + path, wait_until="domcontentloaded")
        expect(self.page.locator("#p-title")).to_be_visible(timeout=TIMEOUT)
        return self.page

    def use_time_zone(self):
        self.page.locator("#p-tz-use").click()
        self.listed()

    def listed(self):
        expect(self.page.locator(".p-pass, #p-empty, #p-table").first).to_be_visible(timeout=TIMEOUT)

    def open_star(self, remember=False):
        self.open(f"/passes?sat={star()}")
        if remember:
            self.page.locator("#p-remember").check()
        self.use_time_zone()
        return self.page

    def wait(self, expression, timeout_s=120):
        """Poll an expression from Python. (page.wait_for_function evaluates a string in the page, which the
        report-only CSP reports as an eval: tests/e2e/test_viewer.py does the same.)"""
        import time
        deadline = time.time() + timeout_s
        while not self.page.evaluate(f"() => !!({expression})"):
            assert time.time() < deadline, f"timed out waiting for {expression}"
            self.page.wait_for_timeout(100)

    def state(self, expression):
        return self.page.evaluate(f"(() => {{ const S = window.sattrackPasses; return {expression}; }})()")

    def close(self):
        self.context.close()

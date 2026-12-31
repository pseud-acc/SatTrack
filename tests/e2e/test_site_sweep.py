"""The site sweep (D-145, rule 4): every page of the site, at each window size where its layout differs, checked once.

One load of a page at a size answers all of these, each with a message that names the page, the size and the part:

- it fits: the page is no wider than the window, nothing sticks out of the side of it (a part made to scroll inside its
  own box doesn't count; one hidden by a box that clips does), and no words are cut by their box or run out of it;
- it loads clean: status 200 under an enforced Content-Security-Policy with no violation, no console error, no uncaught
  script error, no failed request to the app, no request to another site, no cookie and nothing kept in the browser
  beyond the privacy page's own list;
- it has its structure: one main part (never two, at any frame while it loads), one heading, the page's first words gone
  and its footer shown, and "Skip to content" before everything else. At the page's widest size the skip link is also
  worked by keyboard, and the page is given longer to go quiet, so what it asks for late is caught too. From 768 px
  the bar's arrows and name are press areas of 24 px or more that cover nothing.

The pages come from the running app's own lists and the sizes from each page's stylesheets: tests/e2e/sweep_pages.py
holds the table and says how to add a page. tests/app/test_site_sweep_pages.py fails when a page of the menus has no
line there.

What stays in a page's own file is what one plain load cannot show: a drawer or menu open, a chart drawn after a
press, a long name put in, the worst-case data. The front page's stories at every height stay in test_home.py.

This file replaces (31 Dec 2026): test_csp_enforced.test_every_page_loads_with_no_csp_violation, the two page walks and
the bar's press areas of test_accessibility.py, test_privacy's visit walk and page fit,
test_who_its_for.test_nothing_runs_off_the_side, the page loop of test_page_intro and the phone-width loop of
test_journeys.test_home_and_explore_fit_a_phone.
"""
import json
import os
import urllib.request
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from app.layouts.layout_pages import KEPT_IN_BROWSER
from conftest import CSP_RECORDER, LOCAL, _record
from sweep_pages import KNOWN, SECTIONS, SHOWS, family_for, pages, servers

TIMEOUT = 30_000
QUIET_MS = 150        # no request in flight and nothing added to the page for this long: the layout has settled
QUIET_WALK_MS = 1000  # at the page's widest size: long enough for what a page asks for once it is idle
KEYS = tuple(k for keys, _, _ in KEPT_IN_BROWSER for k in keys)

# Before the page's own scripts: what the page reports against its policy (conftest), when it last asked for
# something or changed, and the most main parts it has had at any frame.
WATCH = CSP_RECORDER + """
(() => { const s = window.__sweep = {busy: 0, net: performance.now(), dom: performance.now(), mains: 0};
  const net = () => { s.net = performance.now(); };
  const f = window.fetch;
  if (f) window.fetch = function () { s.busy++; net(); return f.apply(this, arguments).finally(() => { s.busy--; net(); }); };
  const send = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.send = function () { s.busy++; net(); this.addEventListener('loadend', () => { s.busy--; net(); }); return send.apply(this, arguments); };
  try { new PerformanceObserver(net).observe({type: 'resource', buffered: true}); } catch (e) {}
  new MutationObserver(() => { s.dom = performance.now(); }).observe(document, {subtree: true, childList: true});
  (function look() { s.mains = Math.max(s.mains, [...document.querySelectorAll('main')].filter(m => m.getAttribute('role') !== 'none').length);
    requestAnimationFrame(look); })();
})();
"""
# The page has been drawn and gone quiet: loaded, its first words (#st-intro) gone, its font in, nothing in flight.
SETTLED = """(quiet) => { const s = window.__sweep, now = performance.now();
  return !!s && document.readyState === 'complete' && !document.getElementById('st-intro') && document.fonts.status === 'loaded'
    && s.busy === 0 && now - s.net >= quiet && now - s.dom >= Math.min(quiet, %d) && (%s); }"""
# One main part, in place, with its one heading shown
STRUCTURE = """() => { const m = document.querySelectorAll('main, [role=main]'), h = m.length === 1 && m[0].querySelector('h1');
  return !!h && h.checkVisibility() && h.textContent.trim().length > 0; }"""

# Everything one load can say about the page, as a list of faults in plain words.
CHECK = """(own) => {
  const W = document.documentElement.clientWidth, faults = [];
  const say = (e) => { const words = (e.innerText || e.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 40);
    const cls = typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\\s+/).slice(0, 2).join('.') : '';
    return e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + cls + (words ? ' "' + words + '"' : ''); };
  const shown = (e) => e.checkVisibility({visibilityProperty: true});
  // The parts of a drawing (inside an <svg>) are left to the drawing's own tests: a drawing clips what it draws, and
  // its text has no box to overflow. The <svg> itself is a part like any other.
  const drawn = (e) => !!e.ownerSVGElement;
  // ---- it fits ----
  const wider = document.documentElement.scrollWidth - W;
  if (wider > 1) faults.push('the page is ' + wider + ' px wider than the window');
  // a part made to scroll sideways inside its own box, which is itself inside the window. A box that only hides what
  // runs out of it (overflow hidden or clip, as the page's frame has) is no excuse: what it hides is cut off.
  const boxed = (e) => { for (let a = e.parentElement; a && a !== document.body; a = a.parentElement) { const o = getComputedStyle(a).overflowX;
      if (o === 'auto' || o === 'scroll') { const r = a.getBoundingClientRect(); if (r.left >= -1 && r.right <= W + 1) return true; } }
    return false; };
  const out = new Set();
  for (const e of document.body.querySelectorAll('*')) {
    const r = e.getBoundingClientRect();
    if (drawn(e) || r.width < 2 || r.height < 2 || (r.right <= W + 1 && r.left >= -1) || !shown(e)) continue;
    if (r.right <= 0 || boxed(e)) continue;   // wholly off to the left is put away, not sticking out (a closed drawer)
    out.add(e);
    if (!out.has(e.parentElement)) faults.push('sticks out of the window by ' + Math.round(Math.max(r.right - W, -r.left)) + ' px: ' + say(e));
  }
  for (const e of document.body.querySelectorAll('*')) {
    if (drawn(e) || ![...e.childNodes].some(n => n.nodeType === 3 && n.nodeValue.trim())) continue;
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    if (r.width < 2 || r.height < 2 || !e.clientWidth || s.display === 'inline' || !shown(e)) continue;
    const over = e.scrollWidth - e.clientWidth, under = e.scrollHeight - e.clientHeight;
    if (over > 1 && s.overflowX !== 'auto' && s.overflowX !== 'scroll')
      faults.push((s.overflowX === 'visible' ? 'words run ' + over + ' px out of their box: ' : 'words cut by ' + over + ' px: ') + say(e));
    else if (under > 1 && (s.overflowY === 'hidden' || s.overflowY === 'clip')) faults.push('words cut below by ' + under + ' px: ' + say(e));
  }
  // ---- its structure ----
  const mains = document.querySelectorAll('main, [role=main]').length, h1 = document.querySelectorAll('h1').length;
  if (mains !== 1) faults.push(mains + ' main parts, not one');
  if (window.__sweep.mains > 1) faults.push(window.__sweep.mains + ' main parts at once while the page loaded');
  if (h1 !== 1) faults.push(h1 + ' h1 headings, not one');
  else if (!document.querySelector('main h1, [role=main] h1')) faults.push('the h1 is outside the main part');
  const first = document.querySelector('a[href], button, input, select, textarea, [tabindex]');
  if (!first || !first.matches('.st-skip')) faults.push('"Skip to content" is not the first thing Tab reaches: ' + (first ? say(first) : 'nothing'));
  const content = document.getElementById('page-content'), foot = document.getElementById('app-footer');
  if (content && !content.firstElementChild) faults.push('#page-content is empty');
  if (!foot || getComputedStyle(foot).visibility === 'hidden') faults.push('the footer is not shown');
  if (own && !(document.querySelector(own) && shown(document.querySelector(own)))) faults.push('a part of its own is not shown: ' + own);
  // the bar's arrows and the name: press areas of 24 px or more that cover nothing (from 768 px wide, where the bar has them)
  if (innerWidth >= 768) {
    const parts = [...document.querySelectorAll('.st-nav-more, #nav-home')];
    if (parts.length !== 6) faults.push('the bar has ' + parts.length + ' arrows and name, not 6');
    for (const e of parts) { const r = e.getBoundingClientRect(), next = e.closest('.nav-item') && e.closest('.nav-item').nextElementSibling;
      const gap = next && next.getClientRects().length ? next.getBoundingClientRect().left - r.right : 99;
      if (r.width < 24 || r.height < 24 || gap < 0)
        faults.push('a press area in the bar is under 24 px or covers the next label: ' + say(e) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height) + ', gap ' + Math.round(gap)); }
  }
  // ---- what it left behind and what it was refused ----
  const kept = {local: Object.keys(localStorage), session: Object.keys(sessionStorage), cookie: document.cookie};
  return {faults, kept, csp: window.__cspViolations};
}"""
FIT = ("the page is", "sticks out", "words ")   # how a fault of fit starts: the only kind a KNOWN entry excuses


def fetch(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read().decode("utf-8")


class Visitor:
    """A phone and a computer that share nothing with any other test: one context each (so the files are fetched once),
    one page each, recording as conftest's page fixture does."""

    def __init__(self, browser):
        self.browser, self.pages = browser, {}

    def page(self, phone):
        if phone not in self.pages:
            context = self.browser.new_context(viewport={"width": 320 if phone else 1366, "height": 740}, has_touch=phone, is_mobile=phone)
            context.add_init_script(WATCH)
            pg = _record(context.new_page())
            pg.set_cookie, pg.answered_empty = [], set()
            context.on("request", lambda req: req.url.startswith(("http:", "https:")) and not req.url.startswith(LOCAL) and pg.offsite.append(req.url))
            context.on("response", lambda r: "set-cookie" in r.headers and pg.set_cookie.append(r.url))
            self.pages[phone] = pg
        return self.pages[phone]

    def close(self):
        for pg in self.pages.values():
            pg.context.close()


def visit(pg, url, path, size, family, walk):
    """Load `path` at `size` and return (what doesn't fit, what else is wrong), each a list of plain sentences."""
    width, height = size
    if family.sample_lacks and family.sample_lacks not in pg.answered_empty:
        # A file the sample doesn't hold is answered empty, as the page's own tests do. Set once and left on, so
        # that there is no moment between two visits when it is off (taking it off after each visit let a 404 through
        # about one visit in ten); it answers only while a page of such a family is open.
        pg.answered_empty.add(family.sample_lacks)
        pg.route(family.sample_lacks, lambda route: route.fulfill(json=None) if lacks(pg) else route.continue_())
    # the size first, then a clean slate: the page still open from the last visit may ask for things as it is resized
    pg.set_viewport_size({"width": width, "height": height})
    pg.errors.clear()
    pg.offsite.clear()
    pg.set_cookie.clear()
    response = pg.goto(url + path, wait_until="domcontentloaded")
    return check(pg, response, path, family, walk)


def lacks(pg):
    """Is the page now open one whose family has a file the sample lacks?"""
    family = family_for(urlsplit(pg.url).path)
    return bool(family and family.sample_lacks)


def check(pg, response, path, family, walk):
    """What the page just loaded says: (what doesn't fit, what else is wrong)."""
    wrong = []
    headers = response.all_headers()
    if response.status != 200:
        wrong.append(f"status {response.status}")
    if "content-security-policy" not in headers or "content-security-policy-report-only" in headers:
        wrong.append("the page is not sent with an enforced Content-Security-Policy")
    quiet = QUIET_WALK_MS if walk else QUIET_MS
    try:
        pg.wait_for_function(SETTLED % (QUIET_MS, family.ready or "true"), arg=quiet, timeout=TIMEOUT)
        pg.wait_for_function(STRUCTURE, timeout=3000)   # there already on a page that is right; a moment's grace before saying it is wrong
    except PlaywrightTimeout:
        state = pg.evaluate("""() => ({intro: !!document.getElementById('st-intro'), fonts: document.fonts.status, state: document.readyState,
            inFlight: window.__sweep && window.__sweep.busy, mains: document.querySelectorAll('main, [role=main]').length, h1: document.querySelectorAll('h1').length})""")
        wrong.append(f"the page did not settle with one main part and its heading: {json.dumps(state)}")
    found = pg.evaluate(CHECK, SHOWS.get(path))
    fits = [f for f in found["faults"] if f.startswith(FIT)]
    wrong += [f for f in found["faults"] if not f.startswith(FIT)]
    if found["csp"]:
        wrong.append(f"Content-Security-Policy violations: {found['csp']}")
    kept = found["kept"]
    extra = [k for k in kept["local"] if not k.startswith(KEYS)]
    if extra or kept["session"] or kept["cookie"]:
        wrong.append(f"kept in the browser beyond the privacy page's list: localStorage {extra}, sessionStorage {kept['session']}, cookie {kept['cookie']!r}")
    if pg.context.cookies() or pg.set_cookie:
        wrong.append(f"a cookie was set: {[c['name'] for c in pg.context.cookies()]} {pg.set_cookie}")
    if walk:
        wrong += skip_link(pg)
    if pg.offsite:
        wrong.append(f"requests to another site: {pg.offsite}")
    if pg.errors:
        wrong.append(f"errors: {pg.errors}")
    return fits, wrong


def skip_link(pg):
    """Tab's first stop is "Skip to content", shown only then; Enter moves to the main part and leaves the address
    alone; the next Tab is in the page, not back in the bar."""
    wrong = []
    link = pg.locator(".st-skip")
    box = link.bounding_box()
    if box is None or box["y"] + box["height"] > 0:
        wrong.append(f"the skip link is on the screen before it has the focus: {box}")
    pg.keyboard.press("Tab")
    if not pg.evaluate("!!document.activeElement && document.activeElement.matches('.st-skip')"):
        return wrong + ["Tab's first stop is not the skip link: " + pg.evaluate("document.activeElement.outerHTML.slice(0, 80)")]
    box = link.bounding_box()
    if not (box["x"] >= 0 and box["y"] >= 0 and box["height"] >= 24):
        wrong.append(f"the skip link with the focus is off the screen or under 24 px high: {box}")
    before = pg.url
    pg.keyboard.press("Enter")
    if not pg.evaluate("document.activeElement.matches('main')"):
        wrong.append("Enter on the skip link does not move the focus to the main part")
    if pg.url != before:
        wrong.append(f"the skip link changed the address: {before} -> {pg.url}")
    pg.keyboard.press("Tab")
    if not pg.evaluate("!document.activeElement.closest('.st-topbar') && document.activeElement !== document.body"):
        wrong.append("Tab after the skip link goes back to the bar or nowhere")
    return wrong


@pytest.mark.parametrize("section", SECTIONS)
def test_every_page_fits_and_loads_clean(browser, request, subtests, section):
    visitor = Visitor(browser)
    try:
        for server in servers(section):
            url = request.getfixturevalue(server)
            paths, unknown = pages(section, server, fetch(url + "/sitemap.xml"), fetch(url + "/llms.txt"))
            assert not unknown, f"pages with no line in tests/e2e/sweep_pages.py FAMILIES: {unknown}"
            assert paths, f"no page of the {section} section on {server}"
            for path in paths:
                family = family_for(path)
                sizes = family.sizes(path)
                for size in sizes:
                    name = f"{size[0]}x{size[1]}"
                    with subtests.test(page=path, size=name):
                        fits, wrong = visit(visitor.page(size[0] < 768), url, path, size, family, walk=size == sizes[-1])
                        assert not wrong, f"{path} at {name}: " + "; ".join(wrong)
                        if (path, name) in KNOWN:   # an expected failure: strict in the PR checks, whose fonts the table is
                            # calibrated on; a few px of text can differ on another system's fonts, so not strict elsewhere
                            assert fits or not os.environ.get("CI"), f"{path} at {name} fits now: remove its entry from KNOWN in tests/e2e/sweep_pages.py"
                            pytest.xfail(f"{path} at {name}: {KNOWN[(path, name)]}")
                        assert not fits, f"{path} at {name}: " + "; ".join(fits)
    finally:
        visitor.close()

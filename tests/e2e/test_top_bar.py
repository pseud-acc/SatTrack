"""E2E: the minimalist top bar (D-121), on a Dash page and a server-written page, at the owner's widths.

- Fits at every width (1440, 1366, 1280, 1024, 900, 768, 390, 360): nothing runs off the side, the labels are on
  screen, none covers another or the brand, the search or the update time, and a tap or click at a label's middle lands
  on it; the search is a box from 1024 px and an icon below; on phones the labels are tabs along the bottom.
- Each label opens its page and is lit there, with aria-current for screen readers.
- Tools, the bar's one menu (owner, 24 Dec 2026: "It should go back to tools > passes"), opens by mouse, touch and
  keyboard, and its Passes over me opens /passes with Tools lit.
- The search finds a fleet (and opens its page), a page, and a satellite, by mouse and by keyboard, on a laptop and a
  phone.
- "Data updated" shows at every width and goes in the tracker's full screen (the owner accepted that, min2-stamp=B).
- The footer's links lead somewhere.
"""
import re

import pytest
from playwright.sync_api import expect

from test_journeys import wait_for_globe

TIMEOUT = 20_000
WIDTHS = [1440, 1366, 1280, 1024, 900, 768, 390, 360]
LANDSCAPE = (740, 360)   # a phone on its side: the labels stay in the bar, no tabs (too short a screen for them)
LABELS = [("nav-viz", "Tracker", "/sat_visualisation"), ("nav-why", "What satellites do", "/what-satellites-do"), ("nav-fleets", "Fleets", "/fleets"),
          ("nav-events", "Events", "/events"), ("nav-history", "History", "/explore"), ("nav-data", "Data", "/data")]
BAR = ["Tracker", "What satellites do", "Fleets", "Events", "History", "Tools", "Data"]   # the labels in the bar, Tools (a menu) before Data
PHONE_BAR = BAR[:5] + ["More"]   # below 768 px More holds Tools and Data (D-144)

# Boxes of the bar's parts, and whether a point in each label's middle lands on that label
LAYOUT_JS = """() => {
  const box = e => { if (!e) return null; const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return {l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height,
            shown: r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'}; };
  const q = s => document.querySelector(s);
  const labels = [...document.querySelectorAll('.st-topbar .st-nav .nav-link')].filter(e => e.getBoundingClientRect().width > 0).map(e => {
    const b = box(e), x = (b.l + b.r) / 2, y = (b.t + b.b) / 2, hit = document.elementFromPoint(x, y);
    const name = e.querySelector('.st-nav-label');
    return {id: e.id, text: e.textContent.trim(), box: b, hits: !!hit && e.contains(hit),
            clipped: name.scrollWidth > name.clientWidth + 1};
  });
  const fresh = q('#nav-freshness');
  const freshShown = fresh && [...fresh.querySelectorAll('.st-fresh-full, .st-fresh-short')].find(s => s.getBoundingClientRect().width > 0);
  return {vw: document.documentElement.clientWidth, vh: innerHeight, sw: document.documentElement.scrollWidth,
          brand: box(q('#nav-home')), input: box(q('#top-search-input')), opener: box(q('#top-search-open')),
          fresh: box(fresh), freshText: freshShown ? freshShown.textContent : '', labels};
}"""


def overlaps(a, b):
    return a["shown"] and b["shown"] and a["l"] < b["r"] - 0.5 and b["l"] < a["r"] - 0.5 and a["t"] < b["b"] - 0.5 \
        and b["t"] < a["b"] - 0.5


def context_for(browser, width, height=None):
    phone = width < 768
    return browser.new_context(viewport={"width": width, "height": height or (844 if phone else 800)}, has_touch=phone,
                               is_mobile=phone)


@pytest.mark.parametrize("width,height", [(w, None) for w in WIDTHS] + [LANDSCAPE])
def test_the_bar_fits_at_every_width(browser, base_url, width, height):
    context = context_for(browser, width, height)
    tabs = width < 768 and height is None   # the phone's tabs along the bottom
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        for path in ("/events", "/fleets"):   # a Dash page and a server-written one
            pg.goto(base_url + path, wait_until="load")
            expect(pg.locator("#nav-viz")).to_be_visible(timeout=TIMEOUT)
            expect(pg.locator("#top-search-open")).to_be_attached(timeout=TIMEOUT)   # the search script has run
            m = pg.evaluate(LAYOUT_JS)
            assert m["sw"] <= m["vw"], (path, width, "runs off the side")
            assert [x["text"] for x in m["labels"]] == (BAR if width >= 768 else PHONE_BAR), (path, width)
            parts = [m["brand"], m["fresh"], m["input"] if m["input"]["shown"] else m["opener"]]
            for i, x in enumerate(m["labels"]):
                b = x["box"]
                assert b["shown"] and b["l"] >= 0 and b["r"] <= m["vw"] + 0.5 and b["t"] >= 0 and b["b"] <= m["vh"] + 0.5, \
                    (path, width, x["id"], b)
                assert x["hits"], (path, width, x["id"], "covered")
                assert not x["clipped"], (path, width, x["id"], "name cut off")
                assert b["h"] >= (44 if tabs else 24), (path, width, x["id"], b["h"])   # a thumb's target on phones
                for y in m["labels"][i + 1:]:
                    assert not overlaps(b, y["box"]), (path, width, x["id"], y["id"])
                for p in parts:
                    assert not overlaps(b, p), (path, width, x["id"], p)
            assert not overlaps(m["brand"], m["fresh"]) and not overlaps(m["fresh"], parts[2]), (path, width)
            # the search: a box from 1024 px, an icon below (seven labels since D-144)
            assert m["input"]["shown"] == (width >= 1024) and m["opener"]["shown"] == (width < 1024), (path, width)
            # the update time, on screen: full from 1100 px, short below
            f = m["fresh"]
            assert f["shown"] and f["l"] >= 0 and f["r"] <= m["vw"] + 0.5, (path, width, f)
            assert m["freshText"].startswith("Data updated " if width >= 1100 else "Updated "), (path, width, m["freshText"])
            if tabs:   # phones: the labels are tabs along the bottom, the bar keeps brand, time and search
                assert all(abs(x["box"]["b"] - m["vh"]) < 1 for x in m["labels"]), (path, width)
            else:      # in the bar, on its one line
                assert all(x["box"]["b"] <= m["brand"]["b"] + 16 for x in m["labels"]), (path, width, height)
        assert errors == []
    finally:
        context.close()


def test_each_label_opens_its_page_lit_with_aria_current(page, base_url):
    page.goto(base_url + "/sources", wait_until="domcontentloaded")
    expect(page.locator("#page-sources")).to_be_visible(timeout=TIMEOUT)
    page.wait_for_load_state("networkidle")
    for ident, _, href in LABELS:
        page.locator(f"#{ident}").click()
        expect(page).to_have_url(re.compile(re.escape(href) + "$"), timeout=TIMEOUT)
        link = page.locator(f"#{ident}")
        expect(link).to_have_class(re.compile(r"\bactive\b"), timeout=TIMEOUT)
        expect(link).to_have_attribute("aria-current", "page")
        expect(page.locator(".st-topbar .nav-link[aria-current=page]")).to_have_count(1)
        if ident == "nav-viz":   # the globe's data in before leaving (its objects request would be cut short)
            wait_for_globe(page)
        page.wait_for_load_state("networkidle")   # each page's own data in before the next label is clicked
    page.locator("#nav-home").click()
    expect(page.locator("#home-title")).to_be_visible(timeout=TIMEOUT)
    expect(page.locator(".st-topbar .st-nav .nav-link[aria-current=page]")).to_have_count(0)
    assert page.errors == []


@pytest.mark.parametrize("width", [1366, 390])
def test_the_tools_menu_opens_by_click_tap_and_keyboard_and_leads_to_passes(browser, base_url, width):
    """Laptop: Tools opens its list by click and keyboard (Enter on its first entry, Escape back on the button, a click
    elsewhere closes it), and Passes over me opens /passes with Tools lit. Phone: the Tools tab opens the same list from
    More, which stands in for Tools and Data (D-144), whole on the screen, since Radio satellites joined it (D-128); it went straight to Passes while that was the
    only tool (owner, 24 Dec 2026: "go straight to Passes for now")."""
    context = context_for(browser, width)
    phone = width < 768
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        for path in ("/events", "/fleets"):   # a Dash page and a server-written one
            pg.goto(base_url + path, wait_until="load")
            name = "nav-etc" if phone else "nav-tools"   # on a phone the tools are in More, with Data (D-144)
            button, menu, item = pg.locator(f"#{name}"), pg.locator(f"#{name}-menu"), pg.locator(f"#{name}-passes")
            expect(button).to_be_visible(timeout=TIMEOUT)
            expect(pg.locator("#top-search-open")).to_be_attached(timeout=TIMEOUT)   # the bar's script has run
            expect(menu).to_be_hidden()
            if phone:
                for ident, address in (("nav-etc-data", "/data"), ("nav-etc-radio", "/radio"), ("nav-etc-passes", "/passes")):
                    pg.goto(base_url + path, wait_until="load")
                    expect(pg.locator("#top-search-open")).to_be_attached(timeout=TIMEOUT)
                    button.tap()
                    expect(menu).to_be_visible(timeout=TIMEOUT)
                    box, vw = pg.locator(f"#{ident}").bounding_box(), pg.viewport_size["width"]
                    assert box["x"] >= 0 and box["x"] + box["width"] <= vw and box["height"] >= 44
                    assert box["y"] >= 0 and box["y"] + box["height"] <= button.bounding_box()["y"]   # above the tabs
                    pg.locator(f"#{ident}").tap()
                    expect(pg).to_have_url(re.compile(address + "$"), timeout=TIMEOUT)
                    expect(pg.locator("#nav-etc-menu")).to_be_hidden(timeout=TIMEOUT)
                    expect(button).to_have_class(re.compile(r"\bactive\b"), timeout=TIMEOUT)
                expect(button).to_have_class(re.compile(r"\bactive\b"), timeout=TIMEOUT)
                continue
            button.click()
            expect(menu).to_be_visible(timeout=TIMEOUT)
            expect(button).to_have_attribute("aria-expanded", "true")
            box, vw, vh = item.bounding_box(), pg.viewport_size["width"], pg.viewport_size["height"]
            assert box["x"] >= 0 and box["x"] + box["width"] <= vw and box["y"] >= 0 and box["y"] + box["height"] <= vh
            assert box["height"] >= 44   # a thumb's target
            pg.mouse.click(5, vh // 2)   # a click elsewhere closes it
            expect(menu).to_be_hidden(timeout=TIMEOUT)
            button.focus()               # the keyboard: Enter opens it on its first entry, Escape closes it on the button
            pg.keyboard.press("Enter")
            expect(item).to_be_focused(timeout=TIMEOUT)
            pg.keyboard.press("Escape")
            expect(menu).to_be_hidden(timeout=TIMEOUT)
            expect(button).to_be_focused()
        if not phone:
            pg.locator("#nav-tools").click()
            pg.locator("#nav-tools-passes").click()
            expect(pg).to_have_url(re.compile(r"/passes$"), timeout=TIMEOUT)
            expect(pg.locator("#nav-tools")).to_have_class(re.compile(r"\bactive\b"), timeout=TIMEOUT)
        expect(pg.locator("#nav-events")).not_to_have_class(re.compile(r"\bactive\b"))
        assert errors == []
    finally:
        context.close()


PREVIEWS = ("nav-why", "nav-fleets", "nav-events", "nav-history", "nav-data")


def on_screen(pg, loc):
    box, vw, vh = loc.bounding_box(), pg.viewport_size["width"], pg.viewport_size["height"]
    return box["x"] >= 0 and box["x"] + box["width"] <= vw + 0.5 and box["y"] >= 0 and box["y"] + box["height"] <= vh


@pytest.mark.parametrize("width", [1440, 1024, 768])
def test_the_preview_menus_open_by_mouse_and_keyboard(browser, base_url, width):
    """Owner, 24 Dec 2026: "Should be similar for other tabs - events should also show preview options". With a mouse,
    hovering a label opens its short list and leaving closes it; one list at a time; the chevron opens it by keyboard
    (Enter on its first entry, Escape back on the chevron); the label itself still opens its page; each list is on the
    screen, its entries never wider than it, the last one its page. A choice opens its page."""
    context = context_for(browser, width)
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        for path in ("/events", "/fleets"):   # a Dash page and a server-written one
            pg.goto(base_url + path, wait_until="load")
            expect(pg.locator("#top-search-open")).to_be_attached(timeout=TIMEOUT)   # the bar's script has run
            for i in PREVIEWS:
                label, more, menu = pg.locator(f"#{i}"), pg.locator(f"#{i}-more"), pg.locator(f"#{i}-menu")
                expect(menu).to_be_hidden()
                label.hover()
                expect(menu).to_be_visible(timeout=TIMEOUT)
                expect(more).to_have_attribute("aria-expanded", "true")
                assert pg.locator(".st-nav-pop:visible").count() == 1, i   # one at a time
                items = menu.locator("a")
                assert 2 <= items.count() <= 6, i
                if i == "nav-data":   # Datasets (the label's page) first, then Data dictionary and Sources (owner, 24 Dec)
                    expect(items.first).to_have_attribute("href", label.get_attribute("href"))
                elif i == "nav-why":   # its uses, each a page of its own; the label is the page of them all (D-144)
                    assert all("/what-satellites-do/" in a.get_attribute("href") for a in items.all())
                else:
                    expect(items.last).to_have_attribute("href", label.get_attribute("href"))
                for k in range(items.count()):
                    it = items.nth(k)
                    assert on_screen(pg, it), (i, k)
                    assert it.evaluate("e => e.scrollWidth <= e.clientWidth + 1"), (i, k)   # text never overflows
                pg.mouse.move(5, pg.viewport_size["height"] - 5)   # leaving closes it
                expect(menu).to_be_hidden(timeout=TIMEOUT)
            more = pg.locator("#nav-events-more")
            more.focus()
            pg.keyboard.press("Enter")
            expect(pg.locator("#nav-events-menu a").first).to_be_focused(timeout=TIMEOUT)
            pg.keyboard.press("ArrowDown")
            expect(pg.locator("#nav-events-menu a").nth(1)).to_be_focused()
            pg.keyboard.press("Escape")
            expect(pg.locator("#nav-events-menu")).to_be_hidden(timeout=TIMEOUT)
            expect(more).to_be_focused()
        # a click on the label opens its page (not the list); a choice in a list opens its page
        pg.locator("#nav-history").click()
        expect(pg).to_have_url(re.compile(r"/explore$"), timeout=TIMEOUT)
        pg.locator("#nav-events").hover()
        pg.locator("#nav-events-pv-close-passes").click()
        expect(pg).to_have_url(re.compile(r"/events/close-passes$"), timeout=TIMEOUT)
        expect(pg.locator("#nav-events")).to_have_class(re.compile(r"\bactive\b"), timeout=TIMEOUT)
        # the Data menu's entries (data_links): each opens its page, with the Data label lit
        for key, url, mark in (("datasets", r"/data$", "#page-data"), ("dictionary", r"/data/dictionary(/[a-z_]+)?$", "#page-data-dictionary"),
                               ("sources", r"/sources$", "#page-sources")):
            pg.locator("#nav-data").hover()
            pg.locator(f"#nav-data-pv-{key}").click()
            expect(pg).to_have_url(re.compile(url), timeout=TIMEOUT)
            expect(pg.locator(mark)).to_be_visible(timeout=TIMEOUT)
            expect(pg.locator("#nav-data")).to_have_class(re.compile(r"\bactive\b"), timeout=TIMEOUT)
        assert errors == []
    finally:
        context.close()


def test_the_preview_menus_open_by_touch_on_a_tablet_and_never_on_a_phone(browser, base_url):
    """Touch, no mouse: the chevron opens the list and a second tap closes it, a tap elsewhere closes it too, and the
    label opens its page. On a phone the labels are tabs along the bottom with no chevrons: the tab opens the page."""
    context = browser.new_context(viewport={"width": 820, "height": 1180}, has_touch=True, is_mobile=True)
    try:
        pg = context.new_page()
        pg.goto(base_url + "/fleets", wait_until="load")
        expect(pg.locator("#top-search-open")).to_be_attached(timeout=TIMEOUT)
        more, menu = pg.locator("#nav-fleets-more"), pg.locator("#nav-fleets-menu")
        more.tap()
        expect(menu).to_be_visible(timeout=TIMEOUT)
        assert more.bounding_box()["height"] >= 32
        pg.locator("#nav-events-more").tap()   # another opens and this one closes
        expect(pg.locator("#nav-events-menu")).to_be_visible(timeout=TIMEOUT)
        expect(menu).to_be_hidden()
        pg.locator("#nav-events-more").tap()
        expect(pg.locator("#nav-events-menu")).to_be_hidden(timeout=TIMEOUT)
        more.tap()
        expect(menu).to_be_visible(timeout=TIMEOUT)
        pg.touchscreen.tap(400, 900)
        expect(menu).to_be_hidden(timeout=TIMEOUT)
        pg.locator("#nav-events").tap()
        expect(pg).to_have_url(re.compile(r"/events$"), timeout=TIMEOUT)
    finally:
        context.close()
    context = context_for(browser, 390)
    try:
        pg = context.new_page()
        pg.goto(base_url + "/events", wait_until="load")
        expect(pg.locator("#top-search-open")).to_be_attached(timeout=TIMEOUT)
        for i in PREVIEWS:
            expect(pg.locator(f"#{i}-more")).to_be_hidden()
        pg.locator("#nav-fleets").click()
        expect(pg).to_have_url(re.compile(r"/fleets$"), timeout=TIMEOUT)
        expect(pg.locator(".st-nav-pop:visible")).to_have_count(0)
    finally:
        context.close()


def rows(pg):
    return pg.locator("#top-search-list .st-search-row")


@pytest.mark.parametrize("width", [1366, 390])
def test_search_finds_a_fleet_a_page_and_a_satellite(browser, base_url, width):
    phone = width < 768
    context = context_for(browser, width)
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))

        def type_(text, path="/events"):
            pg.goto(base_url + path, wait_until="load")
            expect(pg.locator("#top-search-open")).to_be_attached(timeout=TIMEOUT)
            if phone:
                pg.locator("#top-search-open").tap()
            box = pg.locator("#top-search-input")
            expect(box).to_be_visible()
            box.fill(text)
            return box

        # a fleet: offered first, under "Fleets", and it opens the fleet's page (round 2 knock-on change)
        box = type_("starl")
        expect(pg.locator("#top-search-list .st-topsearch-head").first).to_have_text("Fleets", timeout=TIMEOUT)
        first = rows(pg).first
        expect(first.locator(".st-search-name")).to_have_text("Starlink")
        expect(first).to_have_attribute("aria-selected", "true")
        box.press("Enter")
        pg.wait_for_url("**/fleets/starlink", timeout=TIMEOUT)
        expect(pg.locator("h1")).to_have_text("Starlink")
        # a page, from a server-written page, by its old menu name ("passes over me")
        box = type_("passes over", "/fleets")
        row = rows(pg).filter(has_text="Passes over me")
        expect(row).to_have_count(1, timeout=TIMEOUT)
        (row.tap if phone else row.click)()
        pg.wait_for_url("**/passes", timeout=TIMEOUT)
        expect(pg.locator("#p-title")).to_be_visible(timeout=TIMEOUT)
        # Close passes, chosen with the arrow keys under "Pages"
        box = type_("close pass")
        heads = pg.locator("#top-search-list .st-topsearch-head")
        expect(heads.last).to_have_text("Pages", timeout=TIMEOUT)
        names = rows(pg).locator(".st-search-name").all_inner_texts()
        target = names.index("Close passes")
        for _ in range(target):
            box.press("ArrowDown")
        expect(rows(pg).nth(target)).to_have_attribute("aria-selected", "true")
        box.press("Enter")
        pg.wait_for_url("**/events/close-passes", timeout=TIMEOUT)
        # a satellite, as before: its catalogue number opens the tracker with it selected
        box = type_("25544")
        sat = rows(pg).filter(has_text="SATCAT 25544")
        if sat.count() == 0:   # not in the sample: any satellite row will do
            box.fill("starlink")
            sat = rows(pg).filter(has_text="SATCAT ")
        expect(sat.first).to_be_visible(timeout=TIMEOUT)
        sid = re.search(r"SATCAT (\d+)", sat.first.inner_text()).group(1)
        (sat.first.tap if phone else sat.first.click)()
        pg.wait_for_url(f"**/sat_visualisation#v=1&sat={sid}", timeout=TIMEOUT)
        # nothing found says so
        box = type_("zzzzqqq")
        expect(pg.locator("#top-search-list .st-topsearch-note")).to_contain_text("Nothing matches", timeout=TIMEOUT)
        box.press("Escape")
        expect(pg.locator("#top-search-list")).to_be_hidden()
        assert errors == []
    finally:
        context.close()


def test_the_update_time_goes_in_full_screen_and_comes_back(page, base_url):
    """min2-stamp=B: the time is in the top bar, which the tracker's full screen covers (accepted)."""
    page.goto(base_url + "/sat_visualisation", wait_until="domcontentloaded")
    fresh = page.locator("#nav-freshness")
    expect(fresh).to_be_visible(timeout=TIMEOUT)
    on_top = """() => { const r = document.getElementById('nav-freshness').getBoundingClientRect();
      const hit = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2);
      return !!hit && document.getElementById('nav-freshness').contains(hit); }"""
    assert page.evaluate(on_top)
    button = page.locator("#sattrack-fullscreen")
    expect(button).to_be_visible(timeout=TIMEOUT)
    button.click()
    expect(page.locator("body.st-fullwindow")).to_have_count(1)
    page.wait_for_function(f"() => !({on_top})()")
    page.locator("#sattrack-fullscreen").click()
    expect(page.locator("body.st-fullwindow")).to_have_count(0)
    page.wait_for_function(on_top)
    assert page.errors == []


def test_the_footers_links_lead_somewhere(page, base_url):
    """Site info moved to the footer (D-121): each internal link opens its page, each outside one a new tab."""
    page.goto(base_url + "/events", wait_until="domcontentloaded")
    links = page.locator("#app-footer .st-footer-links a")
    expect(links).to_have_count(8, timeout=TIMEOUT)
    for a in links.all():
        href = a.get_attribute("href")
        if href.startswith("/"):
            assert page.request.get(base_url + href).status == 200, href
        else:
            assert href.startswith("https://") and a.get_attribute("target") == "_blank", href
    page.locator("#foot-about").click()
    expect(page.locator("#about-creator")).to_be_visible(timeout=TIMEOUT)
    page.locator("#foot-privacy").click()
    expect(page.locator("#privacy-date")).to_be_visible(timeout=TIMEOUT)
    page.goto(base_url + "/fleets", wait_until="load")   # the same footer on a server-written page
    page.locator("#foot-faq").click()
    page.wait_for_url("**/faq")
    expect(page.locator(".x-thead").first).to_be_visible(timeout=TIMEOUT)
    assert page.errors == []

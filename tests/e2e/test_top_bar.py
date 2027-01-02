"""E2E: the top bar (D-121; by topic since D-147), on a Dash page and a server-written page. What only a browser can
answer: whether it fits, what a press does, and what is on screen. The labels, their lists and addresses are checked
without a browser in tests/app/test_menu_by_topic.py and tests/app/test_top_bar.py.

- Fits one px each side of every width the bar's styles change at (assets/04_shell.css: 340, 360, 768, 900, 1024, 1100,
  1200 px, and a phone on its side below and above 660 px), at 320 px and on a laptop: nothing runs off the side, no
  name is cut, the names keep their size, none covers another or the brand, the search or the update time, and a tap
  or click at a label's middle lands on it. All seven labels from 1024 px; six and More from 768 px (What satellites
  do is in More); five tabs and More along the bottom on a phone (Data is in More too).
- Each label opens its page and is lit there, with aria-current for screen readers.
- More opens by mouse, touch and keyboard, whole on the screen, and each entry opens its page.
- The labels' lists open by mouse, keyboard and touch; on a phone the tab itself opens its list (D-153).
- The search finds a fleet (and opens its page), a page, and a satellite, by mouse and by keyboard, on a laptop and a
  phone.
- "Data updated" goes in the tracker's full screen (the owner accepted that, min2-stamp=B).
- The footer's links lead somewhere.
"""
import re

import pytest
from playwright.sync_api import expect

from test_journeys import wait_for_globe

TIMEOUT = 20_000
# one px each side of every width the bar's styles change at, 320 px (the narrowest phone) and a laptop
WIDTHS = [1366, 1200, 1199, 1100, 1099, 1024, 1023, 900, 899, 768, 767, 360, 359, 340, 339, 320]
LANDSCAPE = [(740, 360), (660, 360), (659, 360)]   # a phone on its side: the labels stay in the bar, no tabs (too short a screen for them)
LABELS = [("nav-viz", "Tracker", "/sat_visualisation"), ("nav-passes", "Passes", "/passes"), ("nav-launches", "Launches", "/launches"),
          ("nav-orbit", "In orbit", "/in-orbit"), ("nav-reentries", "Re-entries", "/re-entries"),
          ("nav-why", "What satellites do", "/what-satellites-do"), ("nav-data", "Data", "/data")]
BAR = [name for _, name, _ in LABELS]                    # from 1024 px: all seven
TABLET_BAR = BAR[:5] + ["Data", "More"]                  # 768 to 1023 px: More holds What satellites do
PHONE_BAR = BAR[:5] + ["More"]                           # below 768 px: More holds Data too


def bar_at(width):
    return BAR if width >= 1024 else TABLET_BAR if width >= 768 else PHONE_BAR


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
            clipped: name.scrollWidth > name.clientWidth + 1, lines: Math.round(name.getBoundingClientRect().height / parseFloat(getComputedStyle(name).lineHeight)),
            font: parseFloat(getComputedStyle(name).fontSize)};
  });
  const fresh = q('#nav-freshness');
  const freshShown = fresh && [...fresh.querySelectorAll('.st-fresh-full, .st-fresh-short')].find(s => s.getBoundingClientRect().width > 0);
  return {vw: document.documentElement.clientWidth, vh: innerHeight, sw: document.documentElement.scrollWidth,
          brand: box(q('#nav-home')), input: box(q('#top-search-input')), opener: box(q('#top-search-open')),
          fresh: box(fresh), freshText: freshShown ? freshShown.innerText.trim() : '', freshRead: fresh.querySelector('.visually-hidden').textContent, labels};
}"""


def overlaps(a, b):
    return a["shown"] and b["shown"] and a["l"] < b["r"] - 0.5 and b["l"] < a["r"] - 0.5 and a["t"] < b["b"] - 0.5 \
        and b["t"] < a["b"] - 0.5


def context_for(browser, width, height=None):
    phone = width < 768
    return browser.new_context(viewport={"width": width, "height": height or (844 if phone else 800)}, has_touch=phone,
                               is_mobile=phone)


@pytest.mark.parametrize("width,height", [(w, None) for w in WIDTHS] + LANDSCAPE)
def test_the_bar_fits_at_every_width(browser, base_url, width, height):
    context = context_for(browser, width, height)
    tabs = width < 768 and height is None   # the phone's tabs along the bottom
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        for path in ("/in-orbit/growth", "/fleets"):   # a Dash page and a server-written one
            pg.goto(base_url + path, wait_until="load")
            expect(pg.locator("#nav-viz")).to_be_visible(timeout=TIMEOUT)
            expect(pg.locator("#top-search-open")).to_be_attached(timeout=TIMEOUT)   # the search script has run
            m = pg.evaluate(LAYOUT_JS)
            assert m["sw"] <= m["vw"], (path, width, "runs off the side")
            assert [x["text"] for x in m["labels"]] == bar_at(width), (path, width)
            parts = [m["brand"], m["fresh"], m["input"] if m["input"]["shown"] else m["opener"]]
            for i, x in enumerate(m["labels"]):
                b = x["box"]
                assert b["shown"] and b["l"] >= 0 and b["r"] <= m["vw"] + 0.5 and b["t"] >= 0 and b["b"] <= m["vh"] + 0.5, \
                    (path, width, x["id"], b)
                assert x["hits"], (path, width, x["id"], "covered")
                assert not x["clipped"] and x["lines"] == 1, (path, width, x["id"], "name cut off or wrapped")
                # the names are never shrunk to fit: 14 px in the bar, the tabs' 12 px (11 px below 360 px, as before D-147)
                assert x["font"] == (14 if not tabs else 12 if width >= 360 else 11), (path, width, x["id"], x["font"])
                assert b["h"] >= (44 if tabs else 24), (path, width, x["id"], b["h"])   # a thumb's target on phones
                for y in m["labels"][i + 1:]:
                    assert not overlaps(b, y["box"]), (path, width, x["id"], y["id"])
                for p in parts:
                    assert not overlaps(b, p), (path, width, x["id"], p)
            assert not overlaps(m["brand"], m["fresh"]) and not overlaps(m["fresh"], parts[2]), (path, width)
            # the search: a box from 1024 px, an icon below
            assert m["input"]["shown"] == (width >= 1024) and m["opener"]["shown"] == (width < 1024), (path, width)
            # the update time: in full from 1200 px, shorter below, always read out; a short phone on its side below
            # 660 px has no room for it beside six names, so there it is read out only
            f = m["fresh"]
            assert m["freshRead"].startswith("Data updated "), (path, width)
            if height is not None and width < 660:
                assert m["freshText"] == "", (path, width, m["freshText"])
            else:
                assert f["shown"] and f["l"] >= 0 and f["r"] <= m["vw"] + 0.5, (path, width, f)
                assert re.match(r"Data updated \d" if width >= 1200 else r"(Updated )?\d", m["freshText"]), (path, width, m["freshText"])
            if tabs:   # phones: the labels are tabs along the bottom, the bar keeps brand, time and search
                assert all(abs(x["box"]["b"] - m["vh"]) < 1 for x in m["labels"]), (path, width)
                assert max(x["box"]["w"] for x in m["labels"]) - min(x["box"]["w"] for x in m["labels"]) < 1, (path, width)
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


MORE = {"nav-etc-why": "/what-satellites-do", "nav-etc-radio": "/radio", "nav-etc-data": "/data"}


@pytest.mark.parametrize("width", [1023, 768, 390, 320])
def test_more_opens_by_click_tap_and_keyboard_and_each_entry_opens_its_page(browser, base_url, width):
    """More holds the labels the bar has no room for (D-147): What satellites do and Radio satellites on a tablet, and
    Data too on a phone, where it is the last tab along the bottom and its list opens above the tabs, whole on the
    screen. It opens by click or tap, a press elsewhere closes it, and by keyboard Enter opens it on its first entry
    and Escape closes it back on the button. On a page it stands in for, More is lit."""
    context = context_for(browser, width)
    phone = width < 768
    want = [i for i in MORE if phone or i != "nav-etc-data"]
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        for path in ("/in-orbit/growth", "/fleets"):   # a Dash page and a server-written one
            button, menu = pg.locator("#nav-etc"), pg.locator("#nav-etc-menu")
            for ident in want:
                pg.goto(base_url + path, wait_until="load")
                expect(pg.locator("#top-search-open")).to_be_attached(timeout=TIMEOUT)   # the bar's script has run
                expect(menu).to_be_hidden()
                (button.tap if phone else button.click)()
                expect(menu).to_be_visible(timeout=TIMEOUT)
                expect(button).to_have_attribute("aria-expanded", "true")
                assert [a.get_attribute("id") for a in menu.locator("a:visible").all()] == want, (path, width)
                box, vw, vh = pg.locator(f"#{ident}").bounding_box(), pg.viewport_size["width"], pg.viewport_size["height"]
                assert box["x"] >= 0 and box["x"] + box["width"] <= vw and box["height"] >= 44, (ident, box)   # a thumb's target
                assert pg.locator(f"#{ident}").evaluate("e => e.scrollWidth <= e.clientWidth + 1"), ident   # its name whole
                if phone:
                    assert box["y"] >= 0 and box["y"] + box["height"] <= button.bounding_box()["y"] + 0.5, ident   # above the tabs
                else:
                    assert box["y"] >= 0 and box["y"] + box["height"] <= vh, ident
                (pg.locator(f"#{ident}").tap if phone else pg.locator(f"#{ident}").click)()
                expect(pg).to_have_url(re.compile(MORE[ident] + "$"), timeout=TIMEOUT)
                expect(pg.locator("#nav-etc-menu")).to_be_hidden(timeout=TIMEOUT)
                if ident != "nav-etc-radio":   # Radio satellites is one of Passes' pages: Passes is lit there
                    expect(pg.locator("#nav-etc")).to_have_class(re.compile(r"\b(active|st-on-phone)\b"), timeout=TIMEOUT)
            pg.goto(base_url + path, wait_until="load")
            expect(pg.locator("#top-search-open")).to_be_attached(timeout=TIMEOUT)
            expect(button).not_to_have_class(re.compile(r"\b(active|st-on-phone)\b"))
            (button.tap if phone else button.click)()
            expect(menu).to_be_visible(timeout=TIMEOUT)
            if phone:
                pg.touchscreen.tap(width // 2, 200)   # a tap elsewhere closes it
            else:
                pg.mouse.click(5, pg.viewport_size["height"] // 2)
            expect(menu).to_be_hidden(timeout=TIMEOUT)
            button.focus()               # the keyboard: Enter opens it on its first entry, Escape closes it on the button
            pg.keyboard.press("Enter")
            expect(pg.locator(f"#{want[0]}")).to_be_focused(timeout=TIMEOUT)
            pg.keyboard.press("Escape")
            expect(menu).to_be_hidden(timeout=TIMEOUT)
            expect(button).to_be_focused()
        assert errors == []
    finally:
        context.close()


def test_more_is_lit_for_data_on_a_phone_only(browser, base_url):
    """Sources is one of Data's pages: the Data label is lit in the bar, and on a phone, where Data is in More, More is."""
    for width, lit in ((390, "#nav-etc"), (1023, "#nav-data")):
        context = context_for(browser, width)
        try:
            pg = context.new_page()
            pg.goto(base_url + "/sources", wait_until="load")
            expect(pg.locator("#page-sources")).to_be_visible(timeout=TIMEOUT)
            colour = "e => getComputedStyle(e).color"
            quiet = pg.locator("#nav-viz").evaluate(colour)
            expect(pg.locator(lit)).to_be_visible()
            pg.wait_for_function("([sel, quiet]) => getComputedStyle(document.querySelector(sel)).color !== quiet", arg=[lit, quiet], timeout=TIMEOUT)
            other = "#nav-etc" if lit == "#nav-data" else None
            if other:
                assert pg.locator(other).evaluate(colour) == quiet
        finally:
            context.close()


PREVIEWS = ("nav-passes", "nav-launches", "nav-orbit", "nav-reentries", "nav-why", "nav-data")


def on_screen(pg, loc):
    box, vw, vh = loc.bounding_box(), pg.viewport_size["width"], pg.viewport_size["height"]
    return box["x"] >= 0 and box["x"] + box["width"] <= vw + 0.5 and box["y"] >= 0 and box["y"] + box["height"] <= vh


@pytest.mark.parametrize("width", [1366, 1024, 768])
def test_the_preview_menus_open_by_mouse_and_keyboard(browser, base_url, width):
    """Owner, 24 Dec 2026: "Should be similar for other tabs - events should also show preview options". With a mouse,
    hovering a label opens its short list and leaving closes it; one list at a time; the chevron opens it by keyboard
    (Enter on its first entry, Escape back on the chevron); the label itself still opens its page; each list is on the
    screen, its entries never wider than it, never more than six (owner, 31 Dec 2026) but In orbit's, which has two groups side by
    side (D-153). A choice opens its page."""
    context = context_for(browser, width)
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        for path in ("/in-orbit/growth", "/fleets"):   # a Dash page and a server-written one
            pg.goto(base_url + path, wait_until="load")
            expect(pg.locator("#top-search-open")).to_be_attached(timeout=TIMEOUT)   # the bar's script has run
            for i in PREVIEWS:
                if i == "nav-why" and width < 1024:   # in More there
                    continue
                label, more, menu = pg.locator(f"#{i}"), pg.locator(f"#{i}-more"), pg.locator(f"#{i}-menu")
                expect(menu).to_be_hidden()
                label.hover()
                expect(menu).to_be_visible(timeout=TIMEOUT)
                expect(more).to_have_attribute("aria-expanded", "true")
                assert pg.locator(".st-nav-pop:visible").count() == 1, i   # one at a time
                items = menu.locator("a")
                assert 2 <= items.count() <= (13 if i == "nav-orbit" else 6), i
                if i == "nav-why":   # its uses, each a page of its own; the label is the page of them all (D-144)
                    assert all("/what-satellites-do/" in a.get_attribute("href") for a in items.all())
                elif i in ("nav-orbit", "nav-launches", "nav-reentries"):   # its pages, then the label's own page: the page of them all
                    expect(items.last).to_have_attribute("href", label.get_attribute("href"))
                else:   # the label's own page first: the list is the label's pages
                    expect(items.first).to_have_attribute("href", label.get_attribute("href"))
                for k in range(items.count()):
                    it = items.nth(k)
                    assert on_screen(pg, it), (i, k)
                    assert it.evaluate("e => e.scrollWidth <= e.clientWidth + 1"), (i, k)   # text never overflows
                if i == "nav-orbit":   # two columns, named, and nothing to scroll for
                    heads = [h.bounding_box() for h in menu.locator("[role=group]").all()]
                    assert len(heads) == 2 and heads[0]["y"] == heads[1]["y"] and heads[0]["x"] + heads[0]["width"] <= heads[1]["x"]
                    assert menu.evaluate("e => e.scrollHeight <= e.clientHeight + 1")
                pg.mouse.move(5, pg.viewport_size["height"] - 5)   # leaving closes it
                expect(menu).to_be_hidden(timeout=TIMEOUT)
            more = pg.locator("#nav-orbit-more")
            more.focus()
            pg.keyboard.press("Enter")
            expect(pg.locator("#nav-orbit-menu a").first).to_be_focused(timeout=TIMEOUT)
            pg.keyboard.press("ArrowDown")
            expect(pg.locator("#nav-orbit-menu a").nth(1)).to_be_focused()
            pg.keyboard.press("Escape")
            expect(pg.locator("#nav-orbit-menu")).to_be_hidden(timeout=TIMEOUT)
            expect(more).to_be_focused()
        # a click on the label opens its page (not the list); a choice in a list opens its page
        pg.locator("#nav-orbit").click()
        expect(pg).to_have_url(re.compile(r"/in-orbit$"), timeout=TIMEOUT)
        expect(pg.locator("#top-search-open")).to_be_attached(timeout=TIMEOUT)   # a page of its own (D-153): the bar's script has run
        pg.mouse.move(5, pg.viewport_size["height"] - 5)
        pg.locator("#nav-orbit").hover()
        pg.locator("#nav-orbit-pv-close-passes").click()
        expect(pg).to_have_url(re.compile(r"/in-orbit/close-passes$"), timeout=TIMEOUT)
        expect(pg.locator("#nav-orbit")).to_have_class(re.compile(r"\bactive\b"), timeout=TIMEOUT)
        # the Data menu's entries (data_links): each opens its page, with the Data label lit
        for key, url, mark in (("datasets", r"/data$", "#page-data"), ("dictionary", r"/data/dictionary(/[a-z_]+)?$", "#page-data-dictionary"),
                               ("sources", r"/sources$", "#page-sources")):
            expect(pg.locator("#top-search-open")).to_be_attached(timeout=TIMEOUT)   # the bar's script has run on the page before
            pg.mouse.move(5, pg.viewport_size["height"] - 5)
            pg.locator("#nav-data").hover()
            pg.locator(f"#nav-data-pv-{key}").click()
            expect(pg).to_have_url(re.compile(url), timeout=TIMEOUT)
            expect(pg.locator(mark)).to_be_visible(timeout=TIMEOUT)
            expect(pg.locator("#nav-data")).to_have_class(re.compile(r"\bactive\b"), timeout=TIMEOUT)
        assert errors == []
    finally:
        context.close()


@pytest.mark.parametrize("width", [1366, 768])
def test_a_list_opens_over_the_analytics_question_not_behind_it(browser, base_url, width):
    """A first visit shows the question about analytics as a strip under the bar (D-139), just where the lists open:
    every entry of an open list is the thing under its own middle, and so is the search's first suggestion."""
    context = browser.new_context(ask_analytics=True, viewport={"width": width, "height": 800})
    try:
        pg = context.new_page()
        for path in ("/in-orbit/growth", "/fleets"):   # a Dash page and a server-written one
            pg.goto(base_url + path, wait_until="load")
            expect(pg.locator("#top-search-open")).to_be_attached(timeout=TIMEOUT)
            expect(pg.locator("#analytics-ask")).to_be_visible(timeout=TIMEOUT)
            for button, menu in (("#nav-orbit-more", "#nav-orbit-menu"), ("#nav-data-more", "#nav-data-menu")) + ((("#nav-etc", "#nav-etc-menu"),) if width < 1024 else ()):
                pg.locator(button).click()
                expect(pg.locator(menu)).to_be_visible(timeout=TIMEOUT)
                covered = pg.locator(f"{menu} a:visible").evaluate_all("""els => els.filter(e => { const r = e.getBoundingClientRect();
                    const hit = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2); return !(hit && e.contains(hit)); }).map(e => e.id)""")
                assert covered == [], (path, width, menu)
                pg.keyboard.press("Escape")
                expect(pg.locator(menu)).to_be_hidden(timeout=TIMEOUT)
            if width < 1024:
                pg.locator("#top-search-open").click()
            pg.locator("#top-search-input").fill("starl")
            first = rows(pg).first
            expect(first).to_contain_text("Starlink", timeout=TIMEOUT)
            # the list is drawn twice: at once with the fleets and pages, then again when the satellite list arrives. Measure
            # the finished one, in one step in the page, so no row is swapped out between finding it and measuring it
            expect(pg.locator("#top-search-list")).not_to_contain_text("Loading the satellite list", timeout=TIMEOUT)
            expect(rows(pg).filter(has_text="SATCAT").first).to_be_visible(timeout=TIMEOUT)
            under = pg.evaluate("""() => { const e = document.querySelector('#top-search-list .st-search-row'), r = e.getBoundingClientRect();
                const hit = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2);
                return hit && e.contains(hit) ? '' : (hit ? hit.tagName + '#' + hit.id + '.' + hit.className : 'nothing') + ' at ' + JSON.stringify(r); }""")
            assert under == "", (path, width, under)
    finally:
        context.close()


def test_the_preview_menus_open_by_touch_on_a_tablet(browser, base_url):
    """Touch, no mouse: the chevron opens the list and a second tap closes it, a tap elsewhere closes it too, and the
    label opens its page."""
    context = browser.new_context(viewport={"width": 820, "height": 1180}, has_touch=True, is_mobile=True)
    try:
        pg = context.new_page()
        pg.goto(base_url + "/fleets", wait_until="load")
        expect(pg.locator("#top-search-open")).to_be_attached(timeout=TIMEOUT)
        more, menu = pg.locator("#nav-orbit-more"), pg.locator("#nav-orbit-menu")
        more.tap()
        expect(menu).to_be_visible(timeout=TIMEOUT)
        assert more.bounding_box()["height"] >= 32
        pg.locator("#nav-launches-more").tap()   # another opens and this one closes
        expect(pg.locator("#nav-launches-menu")).to_be_visible(timeout=TIMEOUT)
        expect(menu).to_be_hidden()
        pg.locator("#nav-launches-more").tap()
        expect(pg.locator("#nav-launches-menu")).to_be_hidden(timeout=TIMEOUT)
        more.tap()
        expect(menu).to_be_visible(timeout=TIMEOUT)
        pg.touchscreen.tap(400, 900)
        expect(menu).to_be_hidden(timeout=TIMEOUT)
        pg.locator("#nav-launches").tap()
        expect(pg).to_have_url(re.compile(r"/launches$"), timeout=TIMEOUT)
    finally:
        context.close()


TABS = ("nav-passes", "nav-launches", "nav-orbit", "nav-reentries")   # a phone's tabs with a list


@pytest.mark.parametrize("width,height", [(390, 844), (320, 568), (667, 375)])
def test_on_a_phone_a_tab_opens_its_list_and_the_list_opens_the_page(browser, base_url, width, height):
    """Owner, 2 Jan 2027 (D-153): a tap on a tab with several pages opens its list, on the screen and big enough to tap,
    with the tab's own page in it; the same tap, a tap elsewhere or Escape closes it. One list at a time. A phone on its side
    has the same lists under the bar. On a Dash page and a server-written one."""
    context = browser.new_context(viewport={"width": width, "height": height}, has_touch=True, is_mobile=True)
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        for path in ("/in-orbit/growth", "/fleets"):   # a Dash page and a server-written one
            pg.goto(base_url + path, wait_until="load")
            expect(pg.locator("#nav-orbit")).to_have_attribute("aria-expanded", "false", timeout=TIMEOUT)   # the bar's script has run
            for i in TABS:
                tab, menu = pg.locator(f"#{i}"), pg.locator(f"#{i}-menu")
                expect(pg.locator(f"#{i}-more")).to_be_hidden()
                tab.tap()
                expect(menu).to_be_visible(timeout=TIMEOUT)
                expect(tab).to_have_attribute("aria-expanded", "true")
                assert tab.get_attribute("aria-controls") == f"{i}-menu" and pg.locator(".st-nav-pop:visible").count() == 1, i
                assert pg.url == base_url + path, i   # it opened a list, not the page
                assert tab.get_attribute("href") in [a.get_attribute("href") for a in menu.locator("a").all()], i
                assert on_screen(pg, menu), (i, width)
                for a in menu.locator("a").all():
                    a.scroll_into_view_if_needed()   # a short screen scrolls the list, never the page behind it
                    assert a.bounding_box()["height"] >= 40 and on_screen(pg, a) and a.evaluate("e => e.scrollWidth <= e.clientWidth + 1"), i
                assert pg.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0
            tab.tap()   # the same tab closes it
            expect(menu).to_be_hidden()
            expect(tab).to_have_attribute("aria-expanded", "false")
            pg.locator("#nav-orbit").tap()
            expect(pg.locator("#nav-orbit-menu")).to_be_visible()
            pg.locator("#nav-home").evaluate("e => e.parentElement.click()")   # a press elsewhere
            expect(pg.locator("#nav-orbit-menu")).to_be_hidden()
            pg.locator("#nav-orbit").focus()   # a keyboard on a phone or a narrow window
            pg.keyboard.press("Enter")
            expect(pg.locator("#nav-orbit-menu a").first).to_be_focused(timeout=TIMEOUT)
            pg.keyboard.press("Escape")
            expect(pg.locator("#nav-orbit-menu")).to_be_hidden()
            expect(pg.locator("#nav-orbit")).to_be_focused()
            pg.locator("#nav-orbit").tap()
            pg.locator("#nav-orbit-pv-junk").tap()
            expect(pg).to_have_url(base_url + "/in-orbit/junk", timeout=TIMEOUT)
            expect(pg.locator("#nav-orbit-menu")).to_be_hidden()
        pg.locator("#nav-orbit").tap()
        pg.locator("#nav-orbit-pv-all").tap()
        expect(pg.locator("#page-in-orbit h1")).to_have_text("In orbit", timeout=TIMEOUT)
        pg.locator("#nav-viz").tap()   # a tab with no list is still a link
        expect(pg).to_have_url(re.compile("/sat_visualisation"), timeout=TIMEOUT)
        assert errors == []
    finally:
        context.close()


def test_without_scripts_a_tab_opens_its_page(browser, base_url):
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, java_script_enabled=False)
    try:
        pg = context.new_page()
        pg.goto(base_url + "/fleets", wait_until="load")
        pg.locator("#nav-orbit").tap()
        expect(pg).to_have_url(base_url + "/in-orbit", timeout=TIMEOUT)
        expect(pg.locator("#io-nums a")).to_have_count(7)
        expect(pg.locator(".x-io-sky")).to_be_hidden()   # no empty box where the globe would be
        expect(pg.locator("#io-key")).to_be_visible()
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

        def type_(text, path="/in-orbit/growth"):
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
        pg.wait_for_url("**/in-orbit/close-passes", timeout=TIMEOUT)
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
    page.goto(base_url + "/in-orbit/growth", wait_until="domcontentloaded")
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

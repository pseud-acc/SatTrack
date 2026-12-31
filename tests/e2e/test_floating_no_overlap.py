"""E2E: the tracker's floating controls never overlap one another, in headless Chromium on the sample.

History: the owner has found overlaps by eye three times. The third (13 Dec 2026, a real Android phone about 369 px
wide) was the tool rail (Filter / Colour / Find) and the Sources pill sitting on the bottom edge of the view strip
(Globe | Flat map | List | home | full screen) after the strip's tools grew to 40 px. Since then the rail is placed
from the strip's measured bottom edge (--st-strip-b, assets/11_rail.js), 12 px below it on phones, and Sources is an
(i) tool inside the strip (round 12, option B). On phones the strip runs the view's width.

This check covers every floating control at once, so the next overlap fails here and not on a phone: the view strip,
the tool rail, each panel in the bottom-left corner (the colour key / Active chip, the folded selection pill), the
time bar and the phone's peek card. Any two that are visible keep at least 4 px apart. It runs on the Globe and the
Flat map, at phone widths (412, 360, 360 with 115% text, and 320, the narrowest supported), a landscape phone, a
tablet and laptops, and for every colouring with the key open and folded. The strip's own contents (tabs and tools)
fit inside it.

Sizes (31 Dec 2026, D-145: one size each side of every point where the tracker's layout changes, never two in one
class). The tracker's styles change at 340, 360, 576, 600, 768, 900, 1024 and 1100 px wide (static/viewer/viewer.css,
assets/04_shell.css, 05_panel.css), at 1270 px (assets/11_rail.js) and at 420 and 500 px high. 412, 390, 375 and 360
are one class (361 to 576, with 360 on the edge of the next): its two ends stay, 412 (the owner's phone) and 360, and
390 and 375 went. 320 x 568 is new: nothing checked the tracker's layout under 360 px before.
(The phone sheet's walk does not ride the 320 load: at 320 x 568 the Filter sheet cuts its first group, a known limit
kept as a strict xfail in test_phone_sheet_fits.py.)

Speed (14 Dec 2026, owner: cheaper, never by losing coverage): each size is one load that walks through every state
(Globe, its Filter drawer, the List, the List in full screen, the Flat map, a selection on each, the folded pill), each
state reported on its own (pytest subtests). The colour key is loaded fresh with one ?colour= per size and switched
in the page to the other six, as a visitor does. The card's More list is checked in test_selection.py's footer test.
Since 23 Dec 2026 the same load also runs, at the sizes they share and with the same page options, the phone sheet's
walk (test_phone_sheet_fits.py, on the Globe right after the first check, the page then given back as it was) and the
on-screen checks of test_bottom_controls_on_screen.py (1366x768: the Globe and the Flat map, in the page and in full
screen, each right after that view's first check), so those sizes load the tracker once, not two or three times.
"""
import pytest
from playwright.sync_api import expect

from tests.e2e.test_viewer import settle, wait_until
from tests.e2e.test_zoom_clear_of_key import COLOURS, assert_tools_clear, rotated, switch_colour
from test_journeys import open_pane

GAP = 4

SIZES = [((412, 915), 1), ((360, 800), 1), ((360, 800), 1.15), ((320, 568), 1),
         ((740, 360), 1), ((768, 1024), 1), ((1024, 768), 1), ((1366, 768), 1)]

# Every floating control drawn over the viewer, by name; the corner's panels are found one by one, whatever they are
BOXES = """() => {
  const out = [], vis = (e) => { if (!e || !e.offsetParent) return false; const s = getComputedStyle(e);
    if (s.visibility === 'hidden' || +s.opacity === 0) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const add = (name, e) => { if (vis(e)) { const r = e.getBoundingClientRect(); out.push([name, r.left, r.top, r.right, r.bottom]); } };
  add('view strip', document.getElementById('sat-viz-tabs'));
  add('tool rail', document.getElementById('tool-rail'));
  add('time bar', document.getElementById('sattrack-timebar'));
  const card = document.getElementById('sattrack-select');
  if (card && !card.hidden) add('selection card', card);
  const corner = document.querySelector('.sattrack-viewer-corner');
  if (corner) [...corner.children].forEach((c, i) => add('corner: ' + (c.id || c.className.split(' ')[0] || i), c));
  const pill = document.getElementById('sattrack-select-pill');   // the folded card (14 Dec 2026; hidden until then)
  if (pill && !pill.hidden) add('selection pill', pill);
  return out; }"""


def overlaps(boxes, gap=GAP):
    """The pairs of boxes closer than `gap` px on both axes (so overlapping, or touching within the gap)."""
    bad = []
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            apart_x = max(b[1] - a[3], a[1] - b[3])
            apart_y = max(b[2] - a[4], a[2] - b[4])
            if apart_x < gap and apart_y < gap:
                bad.append((a[0], b[0], round(apart_x, 1), round(apart_y, 1)))
    return bad


def open_tracker(browser, url, size, zoom):
    w, h = size
    touch = min(w, h) < 600
    pg = browser.new_page(viewport={"width": w, "height": h}, is_mobile=touch, has_touch=touch)
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    if zoom != 1:
        pg.add_init_script(f"document.addEventListener('DOMContentLoaded', () => document.documentElement.style.zoom = '{zoom}')")
    pg.goto(url + "/sat_visualisation", wait_until="domcontentloaded")
    wait_until(pg, "() => !!(window.sattrackViewer && (window.sattrackViewer.ready || window.sattrackViewer.error))")
    assert pg.evaluate("window.sattrackViewer.error") is None
    return pg   # check() waits for the layout to settle (was a fixed 300 ms here)


# The one overlap by design: on a phone the selected object's card is a bottom sheet that sits over the time bar
# (above it in the same stacking order), so that pair alone is allowed, and only while the card covers the whole bar
SHEET_OVER_BAR = """() => { const c = document.getElementById('sattrack-select'), t = document.getElementById('sattrack-timebar');
  if (!c || c.hidden || !t || window.innerWidth > 576) return false;
  const r = t.getBoundingClientRect(), k = c.getBoundingClientRect();
  const covers = k.left <= r.left + 1 && k.right >= r.right - 1 && k.top <= r.top + 1 && k.bottom >= r.bottom - 1;
  return covers && +getComputedStyle(c).zIndex > +getComputedStyle(t).zIndex && c.parentElement === t.parentElement; }"""


# The view strip holds its tabs and tools inside itself (labelled where they fit, icons only where they don't), each
# tab keeps its name for screen readers and as a tooltip, and on phones it runs the view's width
STRIP_FITS = """() => { const s = document.getElementById('sat-viz-tabs'), r = s.getBoundingClientRect(), bad = [];
  const g = document.getElementById('globe').getBoundingClientRect();
  if (s.scrollWidth > s.clientWidth + 1) bad.push(['strip overflows', s.scrollWidth, s.clientWidth]);
  for (const e of s.querySelectorAll('.nav-link, .sattrack-tabtool')) { if (!e.offsetParent) continue; const q = e.getBoundingClientRect();
    if (q.left < r.left - 0.5 || q.right > r.right + 0.5) bad.push(['outside the strip', e.id || e.textContent.trim()]);
    if (e.classList.contains('nav-link') && (!e.textContent.trim() || e.title !== e.textContent.trim())) bad.push(['tab name', e.textContent, e.title]); }
  return { bad, icons: s.classList.contains('is-icons'), left: r.left - g.left, right: g.right - r.right, vw: innerWidth }; }"""


def settled(pg):
    """The boxes once no transition is running and they have not changed for 200 ms, read every 50 ms (panels slide
    when a card opens or the view changes, and the corner's panels jump into place up to ~100 ms after a card opens,
    measured 14 Dec 2026, so two readings 50 ms apart are not enough). Was: a fixed 300 ms, then two readings 200 ms
    apart; the upper bound (3 s) is the same."""
    return settle(pg, BOXES, timeout_ms=3000, stable_ms=200)


def check(pg, where):
    boxes = settled(pg)
    sheet = pg.evaluate(SHEET_OVER_BAR)
    names = [b[0] for b in boxes]
    opener = "tool rail" in names
    assert "view strip" in names and opener and "time bar" in names, (where, names)
    bad = [o for o in overlaps(boxes) if not (sheet and {o[0], o[1]} == {"time bar", "selection card"})]
    assert bad == [], (where, bad, boxes)
    strip = next(b for b in boxes if b[0] == "view strip")
    rail = next((b for b in boxes if b[0] == "tool rail"), None)
    if rail and rail[2] > strip[2] + 1:   # on phones the rail is under the strip: 12 px clear (owner: 8 was "too small")
        assert rail[2] - strip[4] >= 11.5, (where, rail[2] - strip[4])
    fit = pg.evaluate(STRIP_FITS)
    assert fit["bad"] == [], (where, fit)
    column = strip[4] - strip[2] > strip[3] - strip[1]   # pick B: a slim column at the top right
    if column:
        assert fit["right"] <= 12, (where, fit)
    elif fit["vw"] < 768:     # phones: edge to edge, the page's own margins at both ends
        assert abs(fit["left"] - fit["right"]) <= 1 and fit["left"] <= 12, (where, fit)


def open_list(pg):
    pg.get_by_role("tab", name="List").click()
    pg.locator(".st-lg-tb").wait_for(state="visible")
    pg.locator(".st-list-pane .ag-root-wrapper").first.wait_for(state="visible")


def to_scene(pg, tab, mode):
    pg.get_by_role("tab", name=tab, exact=True).click()
    pg.wait_for_function(f"() => window.sattrackViewer.sceneMode === '{mode}' && window.sattrackViewer.morphing === false",
                         timeout=30_000)


def toggle_full_screen(pg, on, touch):
    button = pg.locator("#sattrack-fullscreen")
    button.tap() if touch else button.click()
    wait_until(pg, f"() => window.sattrackViewer.fullWindow === {'true' if on else 'false'}")


@pytest.mark.parametrize("size,zoom", SIZES, ids=[f"{w}x{h}" + ("-text115" if z != 1 else "") for (w, h), z in SIZES])
def test_floating_controls_never_overlap(browser, viewer_url, size, zoom, subtests):
    """One load per size, every state reported on its own. Until 14 Dec 2026 these were three loads per size: the
    Globe and the Flat map (at rest, then a satellite selected) and the List. "Globe, selected" is now reached by
    switching back from the Flat map with the satellite still selected. New then: the Filter drawer open, the List in
    full screen and the folded selection pill on both views."""
    from tests.e2e.test_bottom_controls_on_screen import ON_FLOATING_LOAD as ON_SCREEN, on_screen_in_page_and_full_screen
    from tests.e2e.test_phone_sheet_fits import ON_FLOATING_LOAD as SHEET, sheet_walk
    on_screen = (size, {}) in ON_SCREEN and zoom == 1
    pg = open_tracker(browser, viewer_url, size, zoom)
    touch = min(size) < 600
    with subtests.test(view="Globe", state="at rest"):
        check(pg, (size, zoom, "Globe", "at rest"))
    if (size, zoom) in SHEET:          # the phone sheet opens inside the visible screen (test_phone_sheet_fits.py)
        sheet_walk(pg, size, zoom, subtests, restore=True)
    if on_screen:                      # every control on the screen (test_bottom_controls_on_screen.py)
        on_screen_in_page_and_full_screen(pg, touch, "Globe", (size, {}), subtests)
    # the floating controls keep apart with the Filter drawer (on phones, the sheet) open too (new, 14 Dec 2026); the
    # drawer itself may cover the rail and the strip by design (a landscape phone's sheet: owner, 13 Dec 2026). Esc
    # closes it, whatever it covers.
    with subtests.test(view="Globe", state="Filter drawer open"):
        open_pane(pg, "filter")
        expect(pg.locator("#panel-pane-filter")).to_be_visible()
        check(pg, (size, zoom, "Globe", "Filter drawer open"))
        pg.keyboard.press("Escape")
        expect(pg.locator("#panel-pane-filter")).to_be_hidden()
    # In the List view the rail and the strip float over the list's pane
    with subtests.test(view="List", state="at rest"):
        open_list(pg)
        assert settle(pg, UNDER_FLOATERS) == [], size
    # ... and in full screen, entered on the Globe (the List has no full-screen tool of its own; new, 14 Dec 2026)
    with subtests.test(view="List", state="full screen"):
        pg.get_by_role("tab", name="Globe", exact=True).click()
        toggle_full_screen(pg, True, touch)
        open_list(pg)
        if not pg.evaluate("window.sattrackViewer.fullWindow"):
            pytest.skip("the List leaves full screen: nothing floats over it there")
        assert settle(pg, UNDER_FLOATERS) == [], size
        pg.get_by_role("tab", name="Globe", exact=True).click()
        if pg.evaluate("window.sattrackViewer.fullWindow"):
            toggle_full_screen(pg, False, touch)
    with subtests.test(view="Flat map", state="at rest"):
        to_scene(pg, "Flat map", "2d")
        check(pg, (size, zoom, "Flat map", "at rest"))
    if on_screen:
        on_screen_in_page_and_full_screen(pg, touch, "Flat map", (size, {}), subtests)
    # a satellite selected: on a phone its card peeks at the bottom; on a laptop it is a card at the side
    with subtests.test(view="Flat map", state="selected"):
        sid = pg.evaluate("window.sattrackViewer.shownIds()")[0]
        pg.evaluate(f"window.sattrackViewer.selectSatcat({sid}, {{fly: false}})")
        pg.locator("#sattrack-select").wait_for(state="visible")
        check(pg, (size, zoom, "Flat map", "selected"))
    with subtests.test(view="Globe", state="selected"):
        to_scene(pg, "Globe", "3d")
        pg.locator("#sattrack-select").wait_for(state="visible")    # the selection is kept across the switch
        check(pg, (size, zoom, "Globe", "selected"))
    # the card folded to its pill (the satellite stays selected): the pill joins the boxes (new, 14 Dec 2026)
    for view, tab, mode in (("Globe", "Globe", "3d"), ("Flat map", "Flat map", "2d")):
        with subtests.test(view=view, state="folded to the pill"):
            if view == "Flat map":
                to_scene(pg, tab, mode)
            if pg.locator("#sattrack-select").is_visible():
                pg.locator("#sattrack-select-minimise").click()
            expect(pg.locator("#sattrack-select-pill")).to_be_visible()
            check(pg, (size, zoom, view, "folded to the pill"))
            assert "selection pill" in [b[0] for b in settled(pg)], (size, view)
    assert pg.errors == [], pg.errors
    pg.close()


# In the List view the rail and the strip float over the list's pane: nothing in the list (Download CSV, its note,
# the table) may sit under either (found 13 Dec 2026: on phones the rail covered Download CSV and the table's edge)
UNDER_FLOATERS = """() => { const bad = [], f = ['sat-viz-tabs', 'tool-rail'].map((id) => document.getElementById(id)).filter((e) => e && e.offsetParent);
  const pane = document.querySelector('.st-list-pane'); if (!pane) return ['no list pane'];
  // what is drawn: each box cut to its scrolling/clipping ancestors (the table scrolls sideways under its own edge;
  // its off-screen columns are not under the column at the right, D-121)
  const shown = (e) => { const b = e.getBoundingClientRect(); let l = b.left, t = b.top, r = b.right, w = b.bottom;
    for (let a = e.parentElement; a && a !== pane.parentElement; a = a.parentElement) { if (getComputedStyle(a).overflow === 'visible') continue;
      const q = a.getBoundingClientRect(); l = Math.max(l, q.left); t = Math.max(t, q.top); r = Math.min(r, q.right); w = Math.min(w, q.bottom); }
    return { left: l, top: t, right: r, bottom: w, width: r - l, height: w - t }; };
  for (const e of pane.querySelectorAll('*')) {
    if (!e.offsetParent || e.closest('[hidden]')) continue; const r = shown(e); if (r.width < 1 || r.height < 1) continue;
    for (const g of f) { const q = g.getBoundingClientRect();
      if (r.left < q.right && q.left < r.right && r.top < q.bottom && q.top < r.bottom) bad.push([g.id, e.tagName + '.' + String(e.className).slice(0, 30), (e.textContent || '').trim().slice(0, 20)]); } }
  return bad.slice(0, 5); }"""


# The colour key against the rail, the time bar and the rest, for every colouring, open and folded (owner, 13 Dec
# 2026: the rail must never overlap the key, whatever it is coloured by). One fresh ?colour= load per size, each size
# starting from a different colouring (so every colouring is loaded fresh at some size), then the other six chosen in
# the page's Colour pane, as a visitor does (14 Dec 2026; the switch was not checked before). At 360 x 800 the same load
# also checks the map tools against the key for every colouring, in the page and in full screen (the phone test of
# test_zoom_clear_of_key.py, which loaded the tracker a second time for the same walk until 31 Dec 2026).
# Sizes (31 Dec 2026, D-145): the key against the rail depends on the key's height, so the narrowest and shortest
# portrait phone stands for its class (412, 390 and 360 lay out alike), with 115% text and the landscape phone.
# Every colouring is still loaded fresh from a ?colour= link somewhere: owner, constellation and system here (KEY_FIRST),
# type on the laptop (test_zoom_clear_of_key.py), status and operator on the phone tests there, orbit in
# test_panel_tabs.py's type-and-orbit test.
KEY_SIZES = [((360, 800), 1), ((360, 800), 1.15), ((740, 360), 1)]
KEY_FIRST = ["owner", "constellation", "system"]     # the colouring each size loads fresh, in KEY_SIZES' order
TOOLS_SIZE = ((360, 800), 1)


@pytest.mark.parametrize("size,zoom", KEY_SIZES, ids=[f"{w}x{h}" + ("-text115" if z != 1 else "") for (w, h), z in KEY_SIZES])
def test_the_colour_key_never_meets_the_rail_open_or_folded(browser, viewer_url, size, zoom, subtests):
    w, h = size
    touch = min(w, h) < 600
    pg = browser.new_page(viewport={"width": w, "height": h}, is_mobile=touch, has_touch=touch)
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    if zoom != 1:
        pg.add_init_script(f"document.addEventListener('DOMContentLoaded', () => document.documentElement.style.zoom = '{zoom}')")
    colours = rotated(COLOURS.index(KEY_FIRST[KEY_SIZES.index((size, zoom))]))
    for i, colour in enumerate(colours):
        with subtests.test(colour=colour, loaded="fresh" if i == 0 else "switched in the page"):
            if i == 0:
                pg.goto(viewer_url + f"/sat_visualisation?colour={colour}", wait_until="domcontentloaded")
                wait_until(pg, f"() => window.sattrackViewer && window.sattrackViewer.ready && window.sattrackViewer.legend && window.sattrackViewer.legend.mode === '{colour}'")
            else:
                switch_colour(pg, colour)
            pg.locator("#sattrack-key").wait_for(state="visible")
            title = pg.locator("#sattrack-key .st-key-title")
            states = []
            for _ in range(2):   # as it opens, then the other way (open <-> folded), when the key has a title to fold it
                folded = pg.evaluate("document.getElementById('sattrack-key').classList.contains('is-folded')")
                states.append("folded" if folded else "open")
                check(pg, (size, zoom, colour, states[-1]))
                if (size, zoom) == TOOLS_SIZE and len(states) == 1:
                    assert_tools_clear(pg, touch=True)        # the map tools, as the key opens
                if not title.count() or not title.is_visible():
                    break
                title.click()
                settle(pg, "document.getElementById('sattrack-key').getBoundingClientRect().height", timeout_ms=1000)
            if (size, zoom) == TOOLS_SIZE:   # back as it opened (the loop clicks twice), then in full screen
                pg.locator("#sattrack-fullscreen").tap()
                wait_until(pg, "() => window.sattrackViewer.fullWindow === true")
                settle(pg, "JSON.stringify(document.querySelector('.sattrack-tabtools').getBoundingClientRect())", timeout_ms=1000)
                assert_tools_clear(pg, touch=True)
                pg.locator("#sattrack-fullscreen").tap()
                wait_until(pg, "() => window.sattrackViewer.fullWindow === false")
    assert pg.errors == [], pg.errors
    pg.close()

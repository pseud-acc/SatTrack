"""E2E: the tracker's floating controls never overlap one another, in headless Chromium on the sample.

History: the owner has found overlaps by eye three times. The third (13 Dec 2026, a real Android phone about 369 px
wide) was the tool rail (Filter / Colour / Find) and the Sources pill sitting on the bottom edge of the view strip
(Globe | Flat map | List | home | full screen) after the strip's tools grew to 40 px. Since then the rail is placed
from the strip's measured bottom edge (--st-strip-b, assets/11_rail.js), 12 px below it on phones, and Sources is an
(i) tool inside the strip (round 12, option B). On phones the strip runs the view's width.

This check covers every floating control at once, so the next overlap fails here and not on a phone: the view strip,
the tool rail, each panel in the bottom-left corner (the colour key / Active chip, the folded selection pill), the
time bar and the phone's peek card. Any two that are visible keep at least 4 px apart. It runs on the Globe and the
Flat map, at phone widths (412, 390, 375, 360, and 360 with 115% text), a landscape phone, a tablet and laptops, and
for every colouring with the key open and folded. The strip's own contents (tabs and tools) fit inside it.
"""
import pytest

from tests.e2e.test_viewer import wait_until

GAP = 4

SIZES = [((412, 915), 1), ((390, 844), 1), ((375, 812), 1), ((360, 800), 1), ((360, 800), 1.15),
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
    pg.wait_for_timeout(300)
    return pg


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
    """The boxes once two readings 200 ms apart agree (panels slide when a card opens or the view changes)."""
    last = None
    for _ in range(15):
        now = pg.evaluate(BOXES)
        if now == last:
            return now
        last = now
        pg.wait_for_timeout(200)
    return last


def check(pg, where):
    boxes = settled(pg)
    sheet = pg.evaluate(SHEET_OVER_BAR)
    names = [b[0] for b in boxes]
    assert "view strip" in names and "tool rail" in names and "time bar" in names, (where, names)
    bad = [o for o in overlaps(boxes) if not (sheet and {o[0], o[1]} == {"time bar", "selection card"})]
    assert bad == [], (where, bad, boxes)
    strip, rail = next(b for b in boxes if b[0] == "view strip"), next(b for b in boxes if b[0] == "tool rail")
    if rail[2] > strip[2] + 1:   # on phones the rail is under the strip (on wider screens it is beside it): 12 px clear (owner: 8 was "too small")
        assert rail[2] - strip[4] >= 11.5, (where, rail[2] - strip[4])
    fit = pg.evaluate(STRIP_FITS)
    assert fit["bad"] == [], (where, fit)
    if fit["vw"] < 768:       # phones: edge to edge, the page's own margins at both ends
        assert abs(fit["left"] - fit["right"]) <= 1 and fit["left"] <= 12, (where, fit)


@pytest.mark.parametrize("view", ["Globe", "Flat map"])
@pytest.mark.parametrize("size,zoom", SIZES, ids=[f"{w}x{h}" + ("-text115" if z != 1 else "") for (w, h), z in SIZES])
def test_floating_controls_never_overlap(browser, viewer_url, size, zoom, view):
    pg = open_tracker(browser, viewer_url, size, zoom)
    if view == "Flat map":
        pg.get_by_role("tab", name="Flat map").click()
        pg.wait_for_function("() => window.sattrackViewer.sceneMode === '2d' && window.sattrackViewer.morphing === false",
                             timeout=30_000)
        pg.wait_for_timeout(300)
    check(pg, (size, zoom, view, "at rest"))
    # a satellite selected: on a phone its card peeks at the bottom; on a laptop it is a card at the side
    sid = pg.evaluate("window.sattrackViewer.shownIds()")[0]
    pg.evaluate(f"window.sattrackViewer.selectSatcat({sid}, {{fly: false}})")
    pg.locator("#sattrack-select").wait_for(state="visible")
    pg.wait_for_timeout(300)
    check(pg, (size, zoom, view, "selected"))
    assert pg.errors == [], pg.errors
    pg.close()


# In the List view the rail and the strip float over the list's pane: nothing in the list (Download CSV, its note,
# the table) may sit under either (found 13 Dec 2026: on phones the rail covered Download CSV and the table's edge)
UNDER_FLOATERS = """() => { const bad = [], f = ['sat-viz-tabs', 'tool-rail'].map((id) => document.getElementById(id)).filter((e) => e && e.offsetParent);
  const pane = document.querySelector('.st-list-pane'); if (!pane) return ['no list pane'];
  for (const e of pane.querySelectorAll('*')) {
    if (!e.offsetParent || e.closest('[hidden]')) continue; const r = e.getBoundingClientRect(); if (r.width < 1 || r.height < 1) continue;
    for (const g of f) { const q = g.getBoundingClientRect();
      if (r.left < q.right && q.left < r.right && r.top < q.bottom && q.top < r.bottom) bad.push([g.id, e.tagName + '.' + String(e.className).slice(0, 30), (e.textContent || '').trim().slice(0, 20)]); } }
  return bad.slice(0, 5); }"""


@pytest.mark.parametrize("size,zoom", SIZES, ids=[f"{w}x{h}" + ("-text115" if z != 1 else "") for (w, h), z in SIZES])
def test_the_list_never_sits_under_the_rail_or_the_strip(browser, viewer_url, size, zoom):
    pg = open_tracker(browser, viewer_url, size, zoom)
    pg.get_by_role("tab", name="List").click()
    pg.locator(".st-list-tools").wait_for(state="visible")
    pg.locator(".st-list-pane .dash-spreadsheet-container, .st-list-pane table").first.wait_for(state="visible")
    pg.wait_for_timeout(300)
    assert pg.evaluate(UNDER_FLOATERS) == [], size
    assert pg.errors == [], pg.errors
    pg.close()


# The colour key against the rail, the time bar and the rest, for every colouring, open and folded (owner, 13 Dec
# 2026: the rail must never overlap the key, whatever it is coloured by)
COLOURS = ["status", "type", "orbit", "owner", "operator", "constellation", "system"]
KEY_SIZES = [((412, 915), 1), ((390, 844), 1), ((360, 800), 1), ((360, 800), 1.15), ((740, 360), 1)]


@pytest.mark.parametrize("size,zoom", KEY_SIZES, ids=[f"{w}x{h}" + ("-text115" if z != 1 else "") for (w, h), z in KEY_SIZES])
def test_the_colour_key_never_meets_the_rail_open_or_folded(browser, viewer_url, size, zoom):
    w, h = size
    touch = min(w, h) < 600
    pg = browser.new_page(viewport={"width": w, "height": h}, is_mobile=touch, has_touch=touch)
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    if zoom != 1:
        pg.add_init_script(f"document.addEventListener('DOMContentLoaded', () => document.documentElement.style.zoom = '{zoom}')")
    for colour in COLOURS:
        pg.goto(viewer_url + f"/sat_visualisation?colour={colour}", wait_until="domcontentloaded")
        wait_until(pg, f"() => window.sattrackViewer && window.sattrackViewer.ready && window.sattrackViewer.legend && window.sattrackViewer.legend.mode === '{colour}'")
        pg.locator("#sattrack-key").wait_for(state="visible")
        title = pg.locator("#sattrack-key .st-key-title")
        states = []
        for _ in range(2):   # as it opens, then the other way (open <-> folded), when the key has a title to fold it
            folded = pg.evaluate("document.getElementById('sattrack-key').classList.contains('is-folded')")
            states.append("folded" if folded else "open")
            check(pg, (size, zoom, colour, states[-1]))
            if not title.count() or not title.is_visible():
                break
            title.click()
            pg.wait_for_timeout(250)
    assert pg.errors == [], pg.errors
    pg.close()


# The card's More list opens upwards inside the card, never over its header, scrolling if it needs more room (owner,
# 13 Dec 2026). On phones it is checked on the open card (the peek has no footer, so no More).
MORE_SIZES = [((412, 915), 1), ((390, 844), 1), ((360, 800), 1), ((360, 800), 1.15), ((740, 360), 1)]
MORE_BOX = """() => { const c = document.getElementById('sattrack-select').getBoundingClientRect(),
  t = document.querySelector('#sattrack-select .sattrack-select-top').getBoundingClientRect(),
  m = document.getElementById('sattrack-select-later'), r = m.getBoundingClientRect();
  return { card: [c.left, c.top, c.right, c.bottom], head: t.bottom, menu: [r.left, r.top, r.right, r.bottom],
           scrolls: m.scrollHeight > m.clientHeight, overflowY: getComputedStyle(m).overflowY }; }"""


@pytest.mark.parametrize("size,zoom", MORE_SIZES, ids=[f"{w}x{h}" + ("-text115" if z != 1 else "") for (w, h), z in MORE_SIZES])
def test_the_cards_more_list_stays_inside_the_card_under_its_header(browser, viewer_url, size, zoom):
    pg = open_tracker(browser, viewer_url, size, zoom)
    sid = pg.evaluate("window.sattrackViewer.shownIds()")[0]
    pg.evaluate(f"window.sattrackViewer.selectSatcat({sid}, {{fly: false}})")
    pg.locator("#sattrack-select").wait_for(state="visible")
    if pg.locator("#sattrack-select-expand").is_visible():
        pg.locator("#sattrack-select-expand").click()
        pg.wait_for_timeout(400)
    pg.locator("#sattrack-select-more").click()
    pg.locator("#sattrack-select-later").wait_for(state="visible")
    box = pg.evaluate(MORE_BOX)
    c, m = box["card"], box["menu"]
    assert m[0] >= c[0] - 0.5 and m[2] <= c[2] + 0.5 and m[3] <= c[3] + 0.5, box   # inside the card
    assert m[1] >= box["head"] - 0.5, box                                          # never over the header
    assert box["overflowY"] in ("auto", "scroll"), box                              # scrolls when it is short
    last = pg.locator("#sattrack-select-later .sattrack-select-mi").last
    last.scroll_into_view_if_needed()
    expect_visible = pg.evaluate("""() => { const m = document.getElementById('sattrack-select-later').getBoundingClientRect(),
        l = [...document.querySelectorAll('#sattrack-select-later .sattrack-select-mi')].pop().getBoundingClientRect();
        return l.top >= m.top - 0.5 && l.bottom <= m.bottom + 0.5; }""")
    assert expect_visible, box                                                      # every item reachable
    assert pg.errors == [], pg.errors
    pg.close()

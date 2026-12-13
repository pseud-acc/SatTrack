"""E2E: the tracker's floating controls never overlap one another, in headless Chromium on the sample.

History: the owner has found overlaps by eye three times. The third (13 Dec 2026, a real Android phone about 369 px
wide) was the tool rail (Filter / Colour / Find) and Sources sitting on the bottom edge of the view strip (Globe |
Flat map | List | home | full screen) after the strip's tools grew to 40 px. Since then the rail and Sources are
placed from the strip's measured bottom edge (--st-strip-b, assets/11_rail.js), 8 px below it.

This check covers every floating control at once, so the next overlap fails here and not on a phone: the view strip,
the tool rail, Sources, each panel in the bottom-left corner (the colour key / Active chip, the folded selection
pill), the time bar and the phone's peek card. Any two that are visible keep at least 4 px apart. It runs on the
Globe and the Flat map, at phone widths (412, 390, 375, 360, and 360 with 115% text), a landscape phone, a tablet and
laptops. Sources also keeps at least 8 px under the strip, as the rail does on phones.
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
  add('Sources', document.querySelector('.sattrack-viewer-credits'));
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
    strip, src = next(b for b in boxes if b[0] == "view strip"), next((b for b in boxes if b[0] == "Sources"), None)
    rail = next(b for b in boxes if b[0] == "tool rail")
    for other in (rail, src):   # under the strip (where it is below it at all): 8 px clear
        if other and other[2] >= strip[2] and other[1] < strip[3] and other[3] > strip[1]:
            assert other[2] - strip[4] >= 7.5, (where, other[0], other[2] - strip[4])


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

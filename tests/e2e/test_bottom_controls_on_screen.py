"""E2E: the tracker's floating controls stay on the screen, inside its safe area, in the page and in full screen.

History: on an Android phone in full screen the time bar ran off the bottom of the screen, only its top edge showing
under the colour key (owner, 18 Dec 2026). In the browser's own full screen Android reports the camera cut-out as a
top safe area (about 34 px); the tracker is padded by the safe areas, but since the look refresh (#164, 15 Dec 2026)
the view inside it was a full 100dvh tall, so it ran past the bottom of the screen by the top inset, taking the time
bar and the key with it. test_floating_no_overlap.py checked the controls against each other, never against the
screen, and no test emulated a safe area, so nothing failed.

Here every floating control (the view strip, the tool rail, each panel in the bottom-left corner such as the colour
key, the time bar) must lie inside the visible viewport less its safe areas, and the time bar must keep clear of the
key. Safe areas are emulated (DevTools' Emulation.setSafeAreaInsetsOverride): none, an Android cut-out and gesture
bar (top 34, bottom 24) on portrait phones, and a side cut-out on a landscape phone. A browser toolbar is emulated by
a shorter viewport: that is what the page sees while the toolbar shows (headless Chromium has no toolbar of its own).
Each size is one load that walks the Globe and the Flat map, in the page and in full screen (pytest subtests). The
case with no safe area whose page options match test_floating_no_overlap.py's (1366x768; this file opens phones at
device scale 3, that one at 1) runs on that test's load at the same size since 23 Dec 2026 (ON_FLOATING_LOAD,
on_screen_in_page_and_full_screen).
"""
import pytest

from tests.e2e.test_floating_no_overlap import BOXES, overlaps, to_scene, toggle_full_screen
from tests.e2e.test_viewer import settle, wait_until

CUTOUT = {"top": 34, "bottom": 24}           # an Android phone in full screen: camera cut-out and gesture bar
SIDE_CUTOUT = {"left": 34, "bottom": 21}     # the same phone turned landscape
# Sizes (31 Dec 2026, D-145): one case for each class. The three portrait phones with a cut-out (360x800, 390x844,
# 412x915) laid out alike (no tracker style changes between 361 and 576 px wide, or above 500 px high): 412x915, the
# owner's phone and the size the fault was reported at, stands for them. 390x844 with no safe area went too: 390x700
# is the same phone with less height, the harder case.
CASES = [
    ((412, 915), CUTOUT),
    ((390, 700), {}),          # the browser's toolbar showing (844 px screen, about 144 px of bars)
    ((360, 640), CUTOUT),      # a short phone with its toolbar showing
    ((740, 360), SIDE_CUTOUT),
]
# Walked on test_floating_no_overlap.py's load at the same size (the same page options: no safe area, device scale 1)
ON_FLOATING_LOAD = [((1366, 768), {})]   # a laptop

# The visible viewport and the safe areas, as the page's CSS sees them
SCREEN = """() => { const p = document.createElement('div');
  p.style.cssText = 'position:fixed;visibility:hidden;padding:env(safe-area-inset-top,0px) env(safe-area-inset-right,0px) env(safe-area-inset-bottom,0px) env(safe-area-inset-left,0px)';
  document.body.append(p); const s = getComputedStyle(p), px = (v) => parseFloat(v) || 0;
  const out = { top: px(s.paddingTop), right: px(s.paddingRight), bottom: px(s.paddingBottom), left: px(s.paddingLeft) };
  p.remove(); const vv = window.visualViewport;
  out.width = Math.min(innerWidth, vv ? vv.width : innerWidth); out.height = Math.min(innerHeight, vv ? vv.height : innerHeight);
  return out; }"""


def off_screen(boxes, screen, tol=0.5):
    """The boxes not wholly inside the visible viewport less its safe areas, with how far each edge is out."""
    left, top = screen["left"], screen["top"]
    right, bottom = screen["width"] - screen["right"], screen["height"] - screen["bottom"]
    bad = []
    for name, l, t, r, b in boxes:
        out = {k: round(v, 1) for k, v in (("left", left - l), ("top", top - t), ("right", r - right),
                                           ("bottom", b - bottom)) if v > tol}
        if out:
            bad.append((name, out))
    return bad


def check_on_screen(pg, where):
    boxes = settle(pg, BOXES, timeout_ms=3000, stable_ms=200)
    screen = pg.evaluate(SCREEN)
    names = [b[0] for b in boxes]
    keyed = ("corner: sattrack-key",)
    assert "time bar" in names and "view strip" in names, (where, names)
    assert "tool rail" in names, (where, names)
    assert any(n.startswith(keyed) for n in names), (where, names)
    assert off_screen(boxes, screen) == [], (where, screen, boxes)
    bar = [b for b in boxes if b[0] == "time bar"]
    key = [b for b in boxes if b[0].startswith(keyed)]
    assert overlaps(bar + key) == [], (where, bar, key)


def open_with_insets(browser, url, size, insets):
    w, h = size
    touch = min(w, h) < 600
    pg = browser.new_page(viewport={"width": w, "height": h}, is_mobile=touch, has_touch=touch,
                          device_scale_factor=3 if touch else 1)
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    if insets:
        pg.context.new_cdp_session(pg).send("Emulation.setSafeAreaInsetsOverride", {"insets": insets})
    pg.goto(url + "/sat_visualisation", wait_until="domcontentloaded")
    wait_until(pg, "() => !!(window.sattrackViewer && (window.sattrackViewer.ready || window.sattrackViewer.error))")
    assert pg.evaluate("window.sattrackViewer.error") is None
    return pg, touch


def on_screen_in_page_and_full_screen(pg, touch, view, where, subtests):
    """check_on_screen on the view shown, in the page and then in full screen, each reported on its own; back in the
    page afterwards."""
    with subtests.test(view=view, state="on screen, in the page"):
        check_on_screen(pg, (*where, view, "in the page"))
    with subtests.test(view=view, state="on screen, full screen"):
        toggle_full_screen(pg, True, touch)
        try:
            check_on_screen(pg, (*where, view, "full screen"))
        finally:   # back to the page whatever the check found, so the next state starts from it
            toggle_full_screen(pg, False, touch)


def case_id(case):
    (w, h), insets = case
    return f"{w}x{h}" + ("-" + "-".join(f"{k}{v}" for k, v in insets.items()) if insets else "")


@pytest.mark.parametrize("size,insets", CASES, ids=[case_id(c) for c in CASES])
def test_bottom_controls_stay_on_screen(browser, viewer_url, size, insets, subtests):
    pg, touch = open_with_insets(browser, viewer_url, size, insets)
    if insets:   # the emulation took: the page's CSS sees the safe areas
        screen = pg.evaluate(SCREEN)
        assert all(screen[k] == v for k, v in insets.items()), (insets, screen)
    for view, mode in (("Globe", "3d"), ("Flat map", "2d")):
        if view == "Flat map":
            to_scene(pg, view, mode)
        on_screen_in_page_and_full_screen(pg, touch, view, (size, insets), subtests)
    assert pg.errors == [], pg.errors
    pg.close()

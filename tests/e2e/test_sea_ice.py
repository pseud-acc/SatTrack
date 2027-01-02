"""The sea ice is on the globes as they are drawn, and a globe still works without it (D-155)."""
import pytest

from app.core.viewer import SEA_ICE

TIMEOUT = 90_000
NAME = SEA_ICE.rsplit("/", 1)[-1]


@pytest.mark.parametrize("path, state", [
    ("/sat_visualisation", "sattrackViewer"), ("/re-entries/past", "sattrackReentryGlobe")])
def test_the_cesium_globes_load_the_ice_once(page, base_url, path, state):
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    page.goto(base_url + path, wait_until="domcontentloaded")
    page.wait_for_function(f"() => window.{state} && (window.{state}.iceReady || window.{state}.iceError)", timeout=TIMEOUT)
    assert page.evaluate(f"() => [window.{state}.iceReady, window.{state}.iceError || null]") == [True, None]
    assert len([u for u in asked if NAME in u]) == 1
    assert page.errors == []


WHITE_NEAR_THE_POLE = """() => { const g = window.sattrackHomeGlobe.globe, gl = g.gl; g.path = null; g.spin = false; g.show({ mode: 0, view: { lat: 80, lon: 0 } });
    Object.assign(g.cam, { lat: 80, lon: 0, zoom: 1 }); g.data = null; g.draw(performance.now(), 0.016);
    const px = new Uint8Array(4), dp = g.canvas.width / g.canvas.clientWidth; gl.readPixels(Math.round(g.ctr[0] * dp), Math.round(g.canvas.height - g.ctr[1] * dp), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
    return { ice: !!g.tex.ice, colour: Array.from(px).slice(0, 3) }; }"""


@pytest.mark.parametrize("there", [True, False])
def test_the_front_pages_globe_draws_it_and_does_without_it(page, base_url, there):
    """The sea at 80 N on the Greenwich line: grey-white with the ice, blue when its picture can't be had."""
    if not there:
        page.route(f"**/{NAME}", lambda r: r.fulfill(status=200, content_type="image/png", body=b"not a picture"))
    page.goto(base_url + "/", wait_until="domcontentloaded")
    page.wait_for_function("() => window.sattrackHomeGlobe && window.sattrackHomeGlobe.drawn", timeout=TIMEOUT)
    seen = page.evaluate(WHITE_NEAR_THE_POLE)
    red, _, blue = seen["colour"]
    assert seen["ice"] is there
    assert (red / blue > 0.75) is there, seen      # 0.85 over ice, 0.37 over open sea, by day or night
    assert page.errors == []

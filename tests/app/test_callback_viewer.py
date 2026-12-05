"""The viewer's clientside bridge callback (app/callbacks/callback_viewer.py), registered only with the viewer flag
on. It runs in the browser, so its behaviour is tested in tests/e2e/test_viewer.py; here: its wiring in the
flag-on app ('viewer-bridge' is its output), and that it never touches div#globe (D-013)."""
import pytest

from _viewer_support import flag_on_app, make_fake_vendor


@pytest.fixture(scope="module")
def deps(tmp_path_factory):
    return flag_on_app(make_fake_vendor(tmp_path_factory.mktemp("vendor")))["dependencies"]


def test_bridge_is_the_only_new_callback_and_is_clientside(deps):
    bridge = [d for d in deps if d["output"] == "viewer-bridge.data"]
    assert len(bridge) == 1
    d = bridge[0]
    assert d["clientside_function"] is not None   # runs in the browser, no server round trip
    assert [(x["id"], x["property"]) for x in d["inputs"]] == [("viewer-config", "data"), ("filter-spec", "data")]   # the page's spec (3.3a)
    assert not [x for x in d["inputs"] + d["state"] if x["id"] == "globe"]


def test_bridge_source_loads_the_module_and_writes_no_html():
    from app.callbacks.callback_viewer import BRIDGE
    assert 'type = "module"' in BRIDGE and "config.module" in BRIDGE
    assert "innerHTML" not in BRIDGE and "eval(" not in BRIDGE

def test_colour_by_goes_to_the_globe_in_the_browser(deps):
    """Roadmap 3.13 (D-072): with the globe on, the Colour tab's choice is handed to the viewer by a clientside
    callback (no server round trip), which also labels the phones' colour button ('bar-colour-label') and marks the
    chosen button; the buttons write the choice to the 'colour-by' store, in the browser too."""
    colour = [d for d in deps if d["output"].startswith("..bar-colour-label.children")]
    assert len(colour) == 1 and colour[0]["clientside_function"] is not None
    assert [(x["id"], x["property"]) for x in colour[0]["inputs"]] == [("colour-by", "data")]
    store = [d for d in deps if d["output"] == "colour-by.data"]
    assert len(store) == 1 and store[0]["clientside_function"] is not None
    assert [x["id"] for x in store[0]["inputs"]] == [f"colour-by-{v}" for v in
                                                     ("status", "type", "orbit", "owner", "constellation")]


@pytest.mark.parametrize("search,expected", [
    ("", "status"), ("?colour=orbit", "orbit"), ("?constellation=Starlink&colour=constellation", "constellation"),
    ("?colour=sparkly", "status"), ("?colour=", "status")])
def test_a_tracker_link_can_open_with_a_colour(search, expected):
    """?colour=<choice> opens the Colour tab's choice; anything else falls back to status (D-050's default)."""
    from app.layouts.components.filters.colour_by import colour_from
    assert colour_from(search) == expected

"""
The Cesium viewer's tabs, Globe and Flat map (roadmap 3.2, D-079): the tracker's only map since roadmap 3.6 removed
the Plotly 2D view and the viewer's on/off switch (D-080).

No callback ever writes to div#globe (D-013): static/viewer/viewer.js mounts Cesium inside it. It holds only the
loading bar (D-052; owner, 27 Nov 2026), rendered with the page so it shows before any script has run; the viewer
fills one bar per start-up step and hides it once the satellites are placed. When the map can't be shown, the same
box says so instead (D-080): rendered here when the vendor files are missing or don't verify (no viewer-config), and
written by the viewer when the browser has no WebGL or the map fails to load.
The stores carry state across the Dash/viewer boundary:
- viewer-config: same-origin URLs of the viewer module, worker, Cesium and satellite.js (set at page render); None
  when the map is unavailable, and the bridge then loads nothing.
- viewer-selection: the selected object, written by the viewer with dash_clientside.set_props in roadmap 3.4.
- viewer-bridge: the clientside bridge's status ("loading", "mounting", "mounted", "no-config"), for tests.
- viewer-mode: "3d" or "2d", set from the view tabs by the clientside bridge (callback_viewer, D-079).

Globe and Flat map are two tabs over one viewer (owner, 6 Dec 2026, D-079): the Flat map tab's pane is empty, and while
it is open the globe's pane stays shown (assets/04_shell.css) and the viewer morphs to its flat map.
"""

from dash import dcc, html
import dash_bootstrap_components as dbc

GLOBE_ID = "globe"
VIEWER_STORES = ("viewer-config", "viewer-selection", "viewer-bridge", "viewer-mode")   # the filter spec is the page's filter-spec store


def loading_bar():
    return html.Div([
        html.Div([html.Span(className="sattrack-loading-bar") for _ in range(4)], className="sattrack-loading-bars"),
        html.Div("Loading the globe…", className="sattrack-loading-text"),
    ], className="sattrack-loading", role="status", **{"aria-live": "polite"})


# Shown in the viewer's area when the server has no verified viewer files (D-080). The visitor can't fix it; the list
# and the filters still work. The browser-side messages (no WebGL, a failed load) are in static/viewer/viewer.js.
UNAVAILABLE_TEXT = ("The map isn't available right now. The List tab shows the same objects, and the filters work "
                    "as usual.")


def unavailable():
    return html.Div(html.Div(UNAVAILABLE_TEXT, className="sattrack-loading-text"),
                    className="sattrack-loading is-error", role="alert")


def create_globe_tab(config):
    """@param config: viewer_config() for the verified vendor files, or None when they are missing (D-080)"""
    return dbc.Tab([
        html.Div(loading_bar() if config else unavailable(), id=GLOBE_ID),
        dcc.Store(id="viewer-config", data=config),
        dcc.Store(id="viewer-selection", data=None),
        dcc.Store(id="viewer-bridge", data=None),
        dcc.Store(id="viewer-mode", data="3d"),
    ], label="Globe", tab_id="globe", label_class_name="st-tab-ico st-tab-globe", class_name="st-viewer-pane")


def create_flat_tab():
    """The Flat map tab: no contents of its own; the globe's pane stays shown and the viewer lays it flat."""
    return dbc.Tab([], label="Flat map", tab_id="flat", label_class_name="st-tab-ico st-tab-flat",
                   class_name="st-flat-pane")

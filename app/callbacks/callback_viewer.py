"""
The clientside bridge between Dash and the Cesium viewer (roadmap 3.2, D-013). Always registered: the viewer is the
tracker's only map since roadmap 3.6 (D-080). With no viewer-config (the vendor files missing or not verified) it
loads nothing and the globe's pane shows the "unavailable" message (viz_globe.py).

When the tracker page renders its viewer stores, the bridge records the config and the filter spec (the page's
filter-spec store, roadmap 3.3a) on
window.sattrackViewerBridge and, the first time, adds static/viewer/viewer.js as a module script (the only way the
viewer code is loaded: never from assets/, which Dash serves on every page). Once loaded, the viewer mounts into
div#globe; later store changes go straight to window.sattrackViewer.mount(), which hands a changed spec to the running
viewer (its worker re-masks; nothing is reloaded). The output, viewer-bridge, holds the
status for tests. No callback ever outputs to div#globe.
"""
from dash import Input, Output

BRIDGE = """
function(config, filters) {
    var bridge = window.sattrackViewerBridge = window.sattrackViewerBridge || {};
    bridge.config = config;
    bridge.filters = filters;
    if (!config) { return "no-config"; }
    if (window.sattrackViewer && window.sattrackViewer.mount) {
        return window.sattrackViewer.mount(config, filters);
    }
    if (!document.getElementById("sattrack-viewer-module")) {
        // Start fetching and compiling Cesium (the largest file) alongside the viewer module, not after it.
        var p = document.createElement("link");
        p.rel = "modulepreload";
        p.href = config.cesium + "index.js";
        document.head.appendChild(p);
        var s = document.createElement("script");
        s.type = "module";
        s.id = "sattrack-viewer-module";
        s.src = config.module;
        document.head.appendChild(s);
    }
    return "loading";
}
"""


# Globe | Flat map are view tabs (owner, 6 Dec 2026, D-079): the tab tells the viewer which map to show. Remembered on
# the bridge for a viewer that isn't loaded yet (it reads it once ready); the List tab leaves the map as it was.
MODE = """
function(tab) {
    var mode = tab === "flat" ? "2d" : (tab === "globe" ? "3d" : null);
    if (!mode) { return window.dash_clientside.no_update; }
    var bridge = window.sattrackViewerBridge = window.sattrackViewerBridge || {};
    bridge.mode = mode;
    if (window.sattrackViewer && window.sattrackViewer.setMode) { window.sattrackViewer.setMode(mode); }
    return mode;
}
"""


def register(app):
    app.clientside_callback(
        BRIDGE,
        Output("viewer-bridge", "data"),
        Input("viewer-config", "data"),
        Input("filter-spec", "data"),
    )
    app.clientside_callback(
        MODE,
        Output("viewer-mode", "data"),
        Input("sat-viz-tabs", "active_tab"),
    )

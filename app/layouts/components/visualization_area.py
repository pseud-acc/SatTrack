"""
Visualization area orchestrator component.
Combines all visualization tabs into a cohesive display area.
"""

import dash_bootstrap_components as dbc
from app.layouts.components.visualizations.viz_table import create_table_tab
from app.layouts.components.visualizations.viz_globe import create_flat_tab, create_globe_tab
from app.core.radio import current as radio_store
from app.core.viewer import viewer_config, viewer_state


def create_visualization_area():
    """
    Create the complete visualization area with all visualization tabs.

    Returns:
        dbc.Col: Visualization area column component

    The tabs are Globe | Flat map | List (owner, 6 Dec 2026, D-079), and the tracker opens on the globe (D-052): both
    maps are the one Cesium viewer, and the map tools sit at the end of the same row (static/viewer/viewer.js). There
    is no other map since roadmap 3.6 (D-080): without verified vendor files the globe's pane says the map is
    unavailable, and the list works as usual. The list builds its contents only when opened (callback_table).
    """
    viewer = viewer_state()
    config = viewer_config(viewer["manifest"]) if viewer["available"] else None
    radio = radio_store()
    if config and radio is not None:   # the info card says which satellites carry amateur radio (D-128)
        config["radio"] = sorted(s.id for s in radio.amateur)
    return dbc.Col([
        dbc.Card([
            dbc.CardBody([
                dbc.Tabs([create_globe_tab(config), create_flat_tab(), create_table_tab()],
                         id="sat-viz-tabs", active_tab="globe", className="st-viz-tabs")
            ], className="p-0")
        ], className="st-viz-card")   # no box round the views: the globe runs edge to edge (look refresh)
    ], width=12, className="st-viz-col")

"""
Visualization area orchestrator component.
Combines all visualization tabs into a cohesive display area.
"""

import dash_bootstrap_components as dbc
from app.layouts.components.visualizations.viz_2d import create_2d_tab
from app.layouts.components.visualizations.viz_table import create_table_tab
from app.layouts.components.visualizations.viz_globe import create_flat_tab, create_globe_tab
from app.core.viewer import viewer_config, viewer_state


def create_visualization_area():
    """
    Create the complete visualization area with all visualization tabs.

    Returns:
        dbc.Col: Visualization area column component

    The globe opens by default (D-052; the Plotly 3D view was removed). With the viewer on, the tabs are Globe | Flat
    map | List (owner, 6 Dec 2026, D-079): both maps are the one Cesium viewer, and the map tools sit at the end of the
    same row (static/viewer/viewer.js). The Plotly 2D tab is only the fallback with the viewer switched off
    (SATTRACK_CESIUM_VIEWER=0, or no vendor files), when the tracker opens on the list; roadmap 3.6 removes it.
    The 2D and list tabs build their contents only when opened (callback_tabs).
    """
    viewer = viewer_state()
    if viewer["enabled"]:
        tabs = [create_globe_tab(viewer_config(viewer["manifest"])), create_flat_tab(), create_table_tab()]
    else:
        tabs = [create_2d_tab(), create_table_tab()]
    return dbc.Col([
        dbc.Card([
            dbc.CardBody([
                dbc.Tabs(tabs,
                         id="sat-viz-tabs", active_tab="globe" if viewer["enabled"] else "tbl-viz", className="st-viz-tabs")
            ], className="p-2 p-md-3")
        ], className="shadow-sm")
    ], xs=12, md=8, lg=9, className="st-viz-col")

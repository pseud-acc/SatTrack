#!/usr/bin/env python

"""
This module defines the dash app layout for satellite visualizations.

Example:
        $ python app_layout.py

Function:
    create_dash_layout: function to define dash app layout.

Todo:
    *
"""

## Packages
import sys
from dash import dcc
import dash_bootstrap_components as dbc

## Internal Modules
sys.path.append("../../")

# app data
from app.core.state import get_app_data

# Layout components
from app.layouts.components.header import create_credits
from app.layouts.components.filter_sidebar import create_filter_sidebar
from app.layouts.components.visualization_area import create_visualization_area
from app.helper.helper__app_data import sidebar_filter_spec
from app.helper.helper__filter_display import default_controls, panel_summary
from app.core import filter_spec
from app.layouts.components.filters.colour_by import colour_from


## --- Define Dash layout ----
def preset_from(search, options):
    """Filter values from a tracker link's query string (?constellation=Starlink&status=All&types=all): only known
    controls, only values the panel offers. Anything else is ignored, so a mistyped link opens the usual view."""
    from urllib.parse import parse_qs
    from app.helper.helper__app_data import DEFAULT_ORBITS, OLD_ORBIT_CODES
    query = parse_qs((search or "").lstrip("?")[:2000])
    preset = {}
    for key in ("constellation", "system", "owner", "launchvehicle", "purpose"):
        offered = {(o["value"] if isinstance(o, dict) else o) for o in options.get(key, [])}
        values = [v for v in query.get(key, []) if v in offered]
        if values:
            preset[key] = values
    asked = [OLD_ORBIT_CODES.get(v, v) for v in query.get("orbit", [])]   # links from before D-067 may say HEO
    orbits = [v for v in DEFAULT_ORBITS if v in asked]
    if orbits:
        preset["orbit"] = orbits
    if query.get("status", [""])[0] in ("All", "Active", "Inactive"):
        preset["status"] = query["status"][0]
    if query.get("types", [""])[0] == "all":
        preset["types"] = ["PAYLOAD", "ROCKET BODY", "DEBRIS"]
    return preset


def create_dash_layout(app, search=None):
    """
    Create the main Dash layout for satellite visualization page.

    Args:
        app: Dash application instance

    Returns:
        layout: Complete Dash layout
    """
    app.title = "SatTrack"

    # Get app data
    app_data = get_app_data()
    options = app_data['filter']['options']
    filter_table = app_data['filter']['table']
    # The spec the page opens with (roadmap 3.3a): rendered into the store, so the globe masks before its first
    # positions with no round trip (D-042) and every view starts from the same spec. The panel's count, type counts,
    # chips and row summaries for the same values are rendered too (3.3b), so nothing runs at load.
    start = default_controls()
    preset = preset_from(search, options)
    start.update(preset)
    start_spec = filter_spec.validate(sidebar_filter_spec(**start))
    summary = panel_summary(filter_table, start)

    layout = dbc.Container([
        # Hidden store for viewport tracking
        dcc.Store(id='viewport-width', storage_type='session'),

        # Interval components
        dcc.Interval(id='2d-viz-interval-component', interval=3000, n_intervals=0, disabled=True),  # on only while the 2D tab is open

        # The filter spec (D-031) every view reads: the globe, the 2D map and the list (roadmap 3.3a, Q7)
        dcc.Store(id='filter-spec', data=start_spec),
        dcc.Store(id='list-shown-spec', data=None),   # the spec the list was last built for (callback_tabs)

        # Main Content Area: the filter panel and the views fill the window under the top bar (D-044)
        dbc.Row([
            # Filters Sidebar - Collapsible on mobile
            create_filter_sidebar(options, summary, start, colour=colour_from(search, app_data['filter']['colour_by']),
                                  choices=app_data['filter']['colour_by']),

            # Visualization Area
            create_visualization_area()
        ], id="tracker-row", className="g-2 g-md-3 st-tracker-row"),

        # Data credits and the conjunction caution, under the views
        create_credits(),

    ], fluid=True, className="st-tracker px-2 px-md-3 pt-2 pt-md-3")

    if preset:   # the controls open showing the link's values
        from app.helper.helper__filter_display import CONTROLS
        wanted = {CONTROLS[k]: v for k, v in preset.items()}
        for component in layout._traverse():
            if getattr(component, "id", None) in wanted:
                component.value = wanted[component.id]
    return layout


def lazy_tab_contents():
    """What the 2D and list tabs hold once opened (callback_tabs builds them on demand), for app.validation_layout:
    Dash checks callbacks against it, and these components are not in the page until their tab opens."""
    from dash import html
    from app.layouts.components.visualizations.viz_2d import create_2d_body
    from app.layouts.components.visualizations.viz_table import create_table_body
    app_data = get_app_data()
    return html.Div(create_2d_body(app_data['viz_2d']['base_figure'])
                    + create_table_body(app_data['data']['tbl_col_map'], []))

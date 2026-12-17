#!/usr/bin/env python

"""

This module defines dash app callbacks used in the SatTrack visualisation.

Example:

        $ python callback_sat_visualisations.py

Functions:
    get_callbacks: wrapper function for callbacks
    update_3dviz: callback function for interactive 3d satellite visualisation
    update_2dviz: callback function for interactive 2d satellite visualisation
    update_tbl: callback function for table of satellites
    update_dropdown: callback function for satellite name and satcat number dynamic filter dropdown options

Todo:
    * 

"""

## Packages

import json
import sys
from dash.dependencies import Input, Output, State
from dash.exceptions import PreventUpdate


## Internal Modules

# paths
sys.path.append("../../")

from app.core.state import get_app_data
from app.core import list_view
from app.layouts.components.visualizations.viz_table import list_footer
from app.core.list_download import select as select_for_download


# Callback wrapper function
def register(app):
    '''
    Wrapper function that defines callbacks using app instantiation.

    @param app: (dash app object) instantiated app object
    '''

    # Get app data
    app_data = get_app_data()
    objects_df = app_data['data']['objects_df']   # every object type (owner, 27 Nov 2026)
    filter_table = app_data['filter']['table']
    download_table = app_data['data']['download']

    # >>> Define Callbacks <<<
    '''
    ------------------------
    The List tab (roadmap 2.4, D-105)
    -------------------------
    The grid's rows are sent only while the tab is open (D-052): the first time it opens, and again when the filters
    change while it's open or have changed since it was last shown (`list-shown-spec`). Opening the tab with
    unchanged filters sends nothing. The grid, its search, column filters, sort and columns stay in the page, so a
    change in the Filter panel keeps them.
    Inputs: the open tab, the filter-spec store (roadmap 3.3a)
    Outputs: the grid's rows; the spec they were built for; for the export sheet, the spec, the time the objects were
    placed at (D-105: the file places them at the same time, so "As filtered" is exactly the rows shown) and the
    panel's count ("Whole list", D-063: it includes the few objects SGP4 can't place); the credits line
    '''

    @app.callback(
        Output("satellite-list", "rowData"),
        Output("list-shown-spec", "data"),
        Output("list-download-spec", "value"),
        Output("list-download-time", "value"),
        Output("list-whole", "value"),
        Output("list-foot", "children"),
        Input("sat-viz-tabs", "active_tab"),
        Input("filter-spec", "data"),   # the panel's filter spec (roadmap 3.3a, Q7)
        State("list-shown-spec", "data"),
    )
    def update_tbl(tab, spec, shown):
        if tab != "tbl-viz" or shown == {"spec": spec}:
            raise PreventUpdate
        frame, time_now = list_view.list_frame(objects_df, filter_table, spec)
        whole = len(select_for_download(download_table, filter_table, spec))
        return (list_view.row_data(frame), {"spec": spec}, "" if spec is None else json.dumps(spec),
                time_now.strftime("%Y-%m-%dT%H:%M:%SZ"), str(whole),
                list_footer(download_table["as_of"]["elements"], time_now))

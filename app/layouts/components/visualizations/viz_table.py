"""
Satellite list table tab component.
"""

import json

from dash import dash_table, dcc, html
import dash_bootstrap_components as dbc

from app.core.list_download import ROUTE as DOWNLOAD_ROUTE


def create_table_tab():
    """The list tab with an empty body: the table is built the first time the tab is opened (callback_table, D-052)
    and kept; it is rebuilt only when the filters changed since it was last shown."""
    return dbc.Tab(html.Div(id="tab-list-body"), label="List", tab_id="tbl-viz",
                   label_class_name="st-tab-ico st-tab-list", class_name="st-list-pane")


def create_download(spec, count):
    """The list's download control (roadmap 5.5, D-063): a plain form that posts the filter spec the list was built
    for to the download route, so the file holds what these filters select. It replaces the table's own "Export"
    button, which wrote the display labels and none of the sources.

    Args:
        spec: the filter spec (None selects nothing: no control is shown, as there is nothing to download)
        count: how many objects the spec selects (the panel's count)
    """
    if spec is None:
        return []
    return [html.Form([
        dcc.Input(type="hidden", name="spec", value=json.dumps(spec), id="list-download-spec"),
        html.Button("Download CSV", type="submit", id="list-download", className="btn btn-outline-secondary btn-sm"),
        html.Span(f"{count:,} {'object' if count == 1 else 'objects'} matching the filters, with every data field, "
                  "the sources and their dates", id="list-download-note", className="st-list-note"),
    ], method="post", action=DOWNLOAD_ROUTE, id="list-download-form", className="st-list-tools")]


def create_table_body(tbl_col_map, data, spec=None, count=0):
    """
    The list tab's contents, built when the tab is first opened: the download control, then the table.

    Args:
        tbl_col_map: Column mapping for the satellite data table
        data: the rows for the current filters
        spec: the filter spec the rows were built for (for the download)
        count: how many objects the spec selects

    Returns:
        list: the download control (when there is a spec) and the table
    """
    return create_download(spec, count) + [
        dash_table.DataTable(
            id="satellite-list",
            data=data,
            columns=[
                {"name": col, "id": col, "hideable": True}
                for col in tbl_col_map.values()
            ],
            style_cell={
                'textAlign': 'center',
                'backgroundColor': 'var(--st-panel)',    # design tokens (assets/03_tokens.css)
                'color': 'var(--st-fg)',
                'borderColor': 'var(--st-line)',
                'fontFamily': 'var(--st-font)',
                'fontSize': 'var(--st-fs-xs)',
                'padding': '8px',
                'whiteSpace': 'normal',
                'height': 'auto',
            },
            style_header={
                'backgroundColor': 'var(--st-bar)',
                'color': 'var(--st-muted)',
                'fontWeight': '600',
                'fontSize': 'var(--st-fs-xs)'
            },
            style_table={
                'overflowX': 'auto',
                'height': 'var(--st-viz-h)',   # fills the window under the top bar (assets/04_shell.css)
                'minHeight': '400px'
            },
            style_data_conditional=[
                {
                    'if': {'row_index': 'odd'},
                    'backgroundColor': 'var(--st-raised)'
                }
            ],
            page_size=20,
            sort_action="native",
            hidden_columns=['Datetime (UTC)', 'Altitude (km)'] if True else []
        )
    ]

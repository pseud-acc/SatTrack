"""
The List tab (roadmap 2.4, D-105): AG Grid Community in place of Dash's deprecated DataTable.

The tab's frame is in the page from the start, with an empty grid: its rows are sent the first time the tab is opened
and again when the filters change (callback_table, D-052), so the list's own search, column filters, sort and
columns survive a change in the Filter panel. Everything the grid doesn't do itself in the Community edition is
SatTrack's own (assets/14_list.js, assets/14_list.css): the header (count, search, Export, the ⋯ menu), the
"Show (any of)" / "Contains" / From-To column filters, the Columns panel, the filter chips, the export sheet with
its preview, and the card per object on phones. The owner's design: round 13 of the options page, export B and
phone cards (13 Dec 2026).
"""

import dash_ag_grid as dag
import dash_bootstrap_components as dbc
from dash import dcc, html

from app.core import list_view
from app.core.list_download import PREVIEW_ROUTE, ROUTE as DOWNLOAD_ROUTE
from app.core.sources import CAUTION

SEARCH_PLACEHOLDER = "Name, NORAD id, owner, operator"
SEARCH_TITLE = "Searches the name, NORAD id, owner, operator and constellation"
GRID_ID = "satellite-list"

# The citation "Copy the citation" puts on the clipboard (the Sources page's credits, shortened, and the caution)
CITATION = ("Orbital data: USSPACECOM via Space-Track.org. Launch, owner and mission details: GCAT (J. McDowell, "
            "planet4589.org), CC-BY. Constellation groups: CelesTrak (Dr T.S. Kelso). Positions computed by SatTrack "
            f"(SGP4). {CAUTION} SatTrack, https://www.sattrackapp.com")

_ICONS = {
    "search": '<circle cx="11" cy="11" r="6"/><path d="M20 20l-4.5-4.5"/>',
    "x": '<path d="M6 6l12 12M18 6L6 18"/>',
    "down": '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
    "more": '<circle cx="5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="19" cy="12" r="1.3"/>',
}


def _icon(name):
    """A line icon, drawn by assets/14_list.js from its data-ico (Dash can't write SVG children)."""
    return html.Span(className="st-lg-ico", **{"data-ico": name, "aria-hidden": "true"})


def column_defs():
    """The grid's columns, from list_view.COLUMNS, plus the phone card (hidden until the screen is narrow).
    Functions are named strings that dash-ag-grid evaluates with its own parser (no eval: the CSP holds, D-041)."""
    defs = []
    for key, label, field, kind, shown in list_view.COLUMNS:
        d = {"colId": key, "field": key, "headerName": label, "hide": not shown, "headerTooltip": label}
        if kind == "text":
            d.update(filter="StListContains")
        elif kind == "cat":
            d.update(filter="StListAnyOf")
        elif kind in ("num", "date"):
            d.update(filter="StListRange", filterParams={"year": kind == "date"})
        if kind == "num":
            d.update(type="rightAligned",
                     valueFormatter={"function": f"stListNum(params, {2 if key in ('lat', 'lon') else 0})"})
            if key == "id":
                d["valueFormatter"] = {"function": "stListId(params)"}
        elif kind == "date":
            d.update(valueFormatter={"function": "stListDate(params)"})
        elif kind == "time":
            d.update(valueGetter={"function": "stListTime()"}, sortable=False)
        else:
            d.update(valueFormatter={"function": "stListCell(params)"})
        if key == "name":
            d.update(pinned="left", lockPinned=True, lockVisible=True, cellRenderer="StListName", initialSort="asc",
                     minWidth=200, flex=2, tooltipField="name")
        elif key in ("owner", "cons", "op"):
            d.update(tooltipField=key, flex=1.4, minWidth=130, cellClass="st-lg-trunc")
        elif key == "id":
            d.update(headerTooltip="NORAD id: the SATCAT number Space-Track gives each object", minWidth=100)
        defs.append(d)
    defs.append({"colId": "card", "headerName": "Objects", "hide": True, "cellRenderer": "StListCard",
                 "valueGetter": {"function": "params.data.name"}, "sortable": False, "flex": 1, "minWidth": 200})
    return defs


def create_grid():
    return dag.AgGrid(
        id=GRID_ID,
        rowData=[],
        columnDefs=column_defs(),
        defaultColDef={"sortable": True, "resizable": True, "suppressHeaderMenuButton": True,
                       "suppressMovable": True, "flex": 1, "minWidth": 96},
        dashGridOptions={
            # the list's own search (D-105): an external filter, so the server can apply the same rule to the file
            "isExternalFilterPresent": {"function": "stListSearchOn()"},
            "doesExternalFilterPass": {"function": "stListSearchPass(params)"},
            "theme": {"function": "stListTheme(agGrid)"},   # the app's tokens (assets/03_tokens.css)
            "rowHeight": 36, "headerHeight": 38,
            "animateRows": False,
            "tooltipShowDelay": 500,
            "suppressDragLeaveHidesColumns": True,
            # plain text (an HTML template would be evaluated; dash-ag-grid blocks those)
            "localeText": {"noRowsToShow": "No objects match. Clear the search or a filter, or change the Filter panel.",
                           "loadingOoo": "Loading the list…"},
        },
        className="st-lg-grid",
        style={"height": "100%", "width": "100%"},
    )


def _seg(name, options):
    """A segmented choice (the export sheet's Rows and Columns): buttons with aria-pressed, read by 14_list.js."""
    return html.Div([
        html.Button([html.Span(label), html.Small(id=f"list-{name}-{value}-n")], type="button",
                    className="st-lg-segb", **{"data-seg": name, "data-v": value,
                                                "aria-pressed": "true" if first else "false"})
        for first, (value, label) in zip((True, False), options)
    ], className="st-lg-seg", role="group", **{"aria-label": name.capitalize()})


def create_export_sheet():
    """The export sheet (owner's export B): rows and columns, a preview of the file's first lines, and the download.
    A plain form that posts to the download route (D-063): the panel's spec, the list's state and its position time."""
    return html.Div([
        html.Div([
            html.Span(className="st-lg-grab", **{"aria-hidden": "true"}),
            html.B("Export the list", id="list-sheet-title", tabIndex="-1"),
            html.Button(_icon("x"), type="button", id="list-sheet-close", className="st-lg-x",
                        **{"aria-label": "Close export"}),
        ], className="st-lg-ph"),
        html.Form([
            dcc.Input(type="hidden", name="spec", id="list-download-spec", value=""),
            dcc.Input(type="hidden", name="list", id="list-download-list", value=""),
            dcc.Input(type="hidden", name="position_time", id="list-download-time", value=""),
            html.Div([
                html.Div([html.P("Rows", className="st-lg-lab"),
                          _seg("rows", [("filtered", "As filtered"), ("all", "Whole list")]),
                          # owner, 18 Dec 2026: keep them, and say so (the count comes from the data)
                          html.P(id="list-unplaced-note", className="st-lg-fname", hidden=True)]),
                html.Div([html.P("Columns", className="st-lg-lab"),
                          _seg("cols", [("shown", "As shown"), ("all", "Every field")])]),
                html.P("“Whole list” is everything the Filter panel selects; “As filtered” also applies the list's "
                       "search and column filters.", className="st-lg-fname"),
                html.Div([html.P("The start of the file", className="st-lg-lab"),
                          html.Pre(id="list-preview", className="st-lg-file", **{"aria-label": "The start of the file"})]),
                html.P("CSV (UTF-8 with BOM, so Excel shows names such as “Société Européenne” correctly). Text "
                       "starting with = + - @ gets a ' in front so a spreadsheet never runs it.", className="st-lg-fname"),
            ], className="st-lg-sb"),
            html.Div([
                html.Button([_icon("down"), html.Span("Download CSV", id="list-download-label")], type="submit",
                            id="list-download", className="st-lg-btn pri"),
                html.Div(html.B(id="list-file-name"), className="st-lg-fname"),
            ], className="st-lg-sf"),
        ], method="post", action=DOWNLOAD_ROUTE, id="list-download-form", className="st-lg-form",
            **{"data-preview": PREVIEW_ROUTE}),
    ], id="list-sheet", className="st-lg-sheet", hidden=True, role="dialog",
        **{"aria-modal": "true", "aria-labelledby": "list-sheet-title"})


def list_loading():
    """The list's place while the grid's script loads (the first opening of the tab): the globe's loading bars and
    wording (assets/05_panel.css, `.sattrack-loading`), centred in the list's area."""
    return html.Div([
        html.Div([html.Span(className="sattrack-loading-bar") for _ in range(3)], className="sattrack-loading-bars"),
        html.Div("Loading the list…", className="sattrack-loading-text"),
    ], className="sattrack-loading st-lg-loading", role="status", **{"aria-live": "polite"})


def list_unavailable():
    """The list's place when the grid's script couldn't load: the globe's error box (opening the tab again retries)."""
    return html.Div(html.Div("The list could not load. Check the connection, then open the List tab again.",
                             className="sattrack-loading-text"),
                    className="sattrack-loading is-error st-lg-loading", role="alert")


def create_list_body():
    """The List tab's frame: header, filter chips, the grid, the credits line, the menu and the export sheet."""
    return html.Div([
        html.Div([
            html.Span(id="list-count", className="st-lg-count", **{"aria-live": "polite"}),
            html.Span(className="st-lg-sp"),
            html.Label([
                _icon("search"),
                html.Span("Search this list by name, NORAD id, owner, operator or constellation",
                          className="visually-hidden"),
                # short enough to show whole at 360 px (owner, 18 Dec 2026: no cut-off words); the label and the
                # label's title name every field searched
                dcc.Input(type="search", id="list-search", placeholder=SEARCH_PLACEHOLDER,
                          autoComplete="off", maxLength=100, debounce=False),
                html.Button(_icon("x"), type="button", id="list-search-clear", className="clr", hidden=True,
                            **{"aria-label": "Clear search"}),
            ], className="st-lg-search", title=SEARCH_TITLE),
            html.Button([_icon("down"), "Export"], type="button", id="list-export-open", className="st-lg-btn",
                        **{"aria-haspopup": "dialog"}),
            html.Button(_icon("more"), type="button", id="list-more", className="st-lg-btn icon",
                        title="More: columns, row height, citation",
                        **{"aria-label": "More list options", "aria-expanded": "false", "data-cite": CITATION}),
        ], className="st-lg-tb", role="toolbar", **{"aria-label": "List tools"}),
        html.Div(id="list-chips", className="st-lg-chips", hidden=True, **{"aria-live": "polite"}),
        # the grid arrives once its script is loaded, the first time the tab opens (app/core/lazy_grid.py)
        html.Div(html.Div(id="list-grid-slot", className="st-lg-slot", children=list_loading()),
                 className="st-lg-gw"),
        dcc.Store(id="list-grid-ready"),
        dcc.Store(id="list-rows"),           # the grid's rows (assets/14_list.js puts them in the grid)
        dcc.Store(id="list-rows-applied"),   # the browser's acknowledgement (a callback needs an output)
        html.Div(id="list-foot", className="st-lg-foot"),
        dcc.Input(type="hidden", id="list-whole", value=""),
        dcc.Input(type="hidden", id="list-unplaced", value=""),
        html.Div(id="list-pop", className="st-lg-pop", hidden=True, role="dialog"),
        html.Div(id="list-scrim", className="st-lg-scrim", hidden=True),
        create_export_sheet(),
        html.Div(id="list-toast", className="st-lg-toast", role="status", hidden=True),
    ], className="st-lg", id="list-card")


def create_table_tab():
    """The List tab. Its frame is in the page; its rows are sent when the tab opens (callback_table, D-052)."""
    return dbc.Tab(html.Div(create_list_body(), id="tab-list-body"), label="List", tab_id="tbl-viz",
                   label_class_name="st-tab-ico st-tab-list", class_name="st-list-pane")


def list_footer(as_of_elements, position_time):
    """The credits line under the grid: sources, as-of times and the caution (D-063's credits, shortened)."""
    elements = f" (elements as of {as_of_elements})" if as_of_elements else ""
    return [
        html.Span(f"Orbital data: USSPACECOM via Space-Track.org{elements}"), " · ",
        html.Span("Details: GCAT (J. McDowell, planet4589.org), CC-BY"), " · ",
        html.Span("Constellation groups: CelesTrak (Dr T.S. Kelso)"), " · ",
        html.Span(f"Positions at {position_time.strftime('%H:%M:%S')} UTC" if position_time else "Positions: none"),
        " · ", html.Span("Not for conjunction assessment"),
    ]

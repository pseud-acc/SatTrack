"""
Filter panel (D-044; tabs D-072, roadmap 3.17).

The count and the active-filter chips sit at the top, then three tabs, one shown at a time:
- Filter: object type, status, orbit and More filters (the Filter tab's badge counts the filters changed from the
  opening values),
- Colour: "Colour by" and the colour key (roadmap 3.13; only with the globe on, the one view it colours),
- Find: the satellite search.
Every control stays in the page whichever tab shows (hidden panes are only hidden), so the callbacks, chips and links
work as before. On phones the head is a bar over the globe (the count, a colour button and Filters) and the panel
opens as a sheet from the bottom of the screen, leaving the top of the globe in view (D-072).
"""

from dash import dcc, html
import dash_bootstrap_components as dbc
from app.layouts.components.filters.type_filter import create_type_filter
from app.layouts.components.filters.status_filter import create_status_filter
from app.layouts.components.filters.orbit_filter import create_orbit_filter
from app.layouts.components.filters.search_filter import create_search_filter
from app.layouts.components.filters.advanced_filters import create_advanced_filters
from app.layouts.components.filters.active_filters import create_active_filters
from app.layouts.components.filters.match_count import create_match_count, bar_count_children
from app.layouts.components.filters.colour_by import COLOUR_BY, DEFAULT_COLOUR, create_colour_by
from app.core.viewer import viewer_state

TABS = (("filter", "Filter"), ("colour", "Colour"), ("find", "Find"))


def _tab(key, label, selected, shown=True, badge=None):
    parts = [label] + ([badge] if badge is not None else [])
    return html.Button(parts, id=f"panel-tab-{key}", n_clicks=0, role="tab", className="st-tab", hidden=not shown,
                       **{"aria-selected": "true" if selected else "false", "aria-controls": f"panel-pane-{key}"})


def _pane(key, children, selected):
    return html.Div(children, id=f"panel-pane-{key}", role="tabpanel", className="st-pane", hidden=not selected,
                    **{"aria-labelledby": f"panel-tab-{key}"})


def create_filter_sidebar(options, summary, controls, colour=DEFAULT_COLOUR, choices=None):
    """
    Create the filter panel.

    Args:
        options (dict): Dictionary containing all filter options
        summary (dict): helper__filter_display.panel_summary() for the starting values (count, type counts, chips, rows)
        controls (dict): the starting control values (helper__filter_display.default_controls())
        colour (str): the "Colour by" choice the page opens with (colour_by.colour_from)
        choices (list): the "Colour by" choices the data offers (colour_by.offered)

    Returns:
        dbc.Col: Filter sidebar column component
    """
    globe = viewer_state()["enabled"]
    changes = summary.get("changes", 0)
    return dbc.Col([
        dcc.Store(id="panel-tab", data="filter"),
        dbc.Card([
            dbc.CardHeader([
                html.H2("Filters", className="st-panel-title"),
                # Phones: the bar over the globe. The count, the colour choice (opens the Colour tab) and Filters.
                html.Div(bar_count_children(summary, globe), id="filter-count-bar", className="st-bar-count",
                         **{"aria-hidden": "true"}),
                html.Button([html.Span(className="st-bar-dot"),
                             html.Span(COLOUR_BY[colour][0], id="bar-colour-label")],
                            id="bar-colour-btn", n_clicks=0, className="st-bar-btn st-bar-colour", hidden=not globe,
                            title="Colour by", **{"aria-label": "Colour by"}),
                html.Button("Filters", id="toggle-filters", n_clicks=0, className="st-bar-btn st-bar-filters",
                            **{"aria-expanded": "false", "aria-controls": "filter-collapse"}),
                # Desktop: fold the panel to a thin strip so the views get the width (3.12 step 3)
                dbc.Button(
                    html.I(className="st-icon st-icon-chevron-left", id="panel-strip-icon"),
                    id="panel-strip-toggle",
                    color="link",
                    className="st-panel-btn d-none d-md-inline-flex",
                    title="Fold the filter panel"
                ),
            ], className="st-panel-head"),
            dbc.Collapse([
                # Phones: the sheet's own head, with Done
                html.Div([
                    html.Span(className="st-sheet-grip"),
                    html.Strong("Filters", className="st-sheet-title"),
                    html.Button("Done", id="sheet-done", n_clicks=0, className="st-sheet-done"),
                ], className="st-sheet-head"),
                dbc.CardBody([
                    html.Div([
                        # Live match count (roadmap 3.3b) and the chips with Clear all (3.3b), above the tabs
                        create_match_count(summary, globe=globe),
                        create_active_filters(summary),
                    ], className="st-panel-top"),
                    html.Div([
                        _tab("filter", "Filter", True,
                             badge=html.Span(str(changes), id="panel-tab-badge", className="st-tab-badge",
                                             hidden=not changes, title="Filters changed")),
                        _tab("colour", "Colour", False, shown=globe),
                        _tab("find", "Find", False),
                    ], className="st-tabs", role="tablist", **{"aria-label": "Panel"}),
                    _pane("filter", [
                        # Object types (3.3a; only with the globe on, the one view that draws rocket bodies and
                        # debris, #83), status, orbit, then More filters
                        create_type_filter(summary, controls["types"], shown=globe),
                        create_status_filter(),
                        create_orbit_filter(options),
                        create_advanced_filters(options, summary),
                    ], True),
                    _pane("colour", create_colour_by(colour, choices), False),
                    _pane("find", create_search_filter(), False),
                ])
            ], id="filter-collapse", is_open=False, className="st-sheet")
        ], className="st-panel mb-3")
    ], xs=12, md=4, lg=3, className="st-panel-col")

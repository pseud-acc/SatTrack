"""
The live match count at the top of the panel (roadmap 3.3b, D-044, Q4): "16,576 of 32,652 objects", worked out on
the server from the same control values as the filter spec, so it is right on every tab.
"""

from dash import html


def count_children(summary):
    """"N of M objects": every object type, as the globe, the flat map and the list all show (the payloads-only
    count went with the Plotly views, D-080)."""
    return [html.Span(f"{summary['count']:,}", className="st-count-n"),
            html.Span(f"of {summary['total']:,} objects", className="st-count-of")]


def bar_count_children(summary):
    """The phones' bar (D-072): "16,576 of 32,652", short enough to sit beside the two buttons."""
    return [html.Span(f"{summary['count']:,}", className="st-bar-n"),
            html.Span(f" of {summary['total']:,}", className="st-bar-of")]


def create_match_count(summary):
    """@param summary: (dict) panel_summary() for the starting values"""
    return html.Div(count_children(summary), id="filter-count", className="st-count", role="status",
                    **{"aria-live": "polite"})

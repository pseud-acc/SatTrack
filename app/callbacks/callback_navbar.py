#!/usr/bin/env python

"""
This module defines dash app callbacks for the navbar.

Example:
        $ python callback_navbar.py

Functions:
    get_navbar_callbacks: wrapper function for navbar callbacks

Todo:
    *
"""

## Packages
import json
import re

from dash import html
from dash.dependencies import Input, Output, State


from app.core.addresses import IN_ORBIT, LAUNCHES, LEFT_IN_ORBIT, REENTRIES, moved_to   # noqa: F401 (run_app.py reads moved_to here)

# Where each page lives (the menu by topic, D-147; the old addresses redirect, app/core/addresses.py). Two layouts
# draw them, under the view keys they have always had: the Explore layout (the views of what is in orbit, Close
# passes, the re-entry pages, What launches left in orbit) and the Events layout (the other Launches pages, Orbit
# changes and Orbit history).
ORBIT_VIEWS = ("orbit-changes", "orbit-history")   # drawn by create_events_layout (D-107)
# /re-entries itself is written by the server (app/core/reentries_entry.py) and every link to it is a full page load;
# were the router ever asked for it, it draws Coming down soon
REENTRY_KEYS = {"": "reentries/soon", "soon": "reentries/soon", "past": "reentries/history", "numbers": "reentries"}


def _first(rest):
    return rest.split("/", 1)[0]


def _under(path, base):
    """What follows `base` in a path ("" for the base itself), or None when the path is not under it."""
    if path == base:
        return ""
    return path[len(base) + 1:] if path.startswith(base + "/") else None


def _clean(pathname):
    return (pathname or "/").rstrip("/") or "/"


def view_key(pathname):
    """The Explore layout's view key for a path: "countries" for /in-orbit/countries, "reentries/soon" for /re-entries,
    "reentries/history" for /re-entries/past, "reentries" for /re-entries/numbers, "reentries/<number>" for one
    object's page, "launches" for /launches/left-in-orbit; None for /in-orbit itself (the server writes it, app/core/in_orbit_entry.py) and
    any other path."""
    path = _clean(pathname)
    rest = _under(path, REENTRIES)
    if rest is not None:
        return REENTRY_KEYS.get(rest, f"reentries/{rest}")
    if path == LEFT_IN_ORBIT:
        return "launches"
    return _under(path, IN_ORBIT) or None


def events_key(pathname):
    """The Events layout's key for a path: "launches/upcoming", "launches/every", "launches/<launch number>", "orbit-changes",
    "orbit-history/<number>"; None for any other path."""
    path = _clean(pathname)
    rest = _under(path, LAUNCHES)
    if rest is not None and path != LEFT_IN_ORBIT:
        # /launches itself is written by the server (app/core/launches_entry.py) and every link to it is a full page load;
        # were the router ever asked for it, it draws Coming up, never the front page
        return "launches/" + (rest.rstrip("/") or "upcoming")
    rest = _under(path, IN_ORBIT)
    return rest if rest and _first(rest) in ORBIT_VIEWS else None


# Callback wrapper function
def page_for(pathname):
    """Which page a path shows (the router in run_app.py uses the same rule): tracker, passes, events (the Events
    layout: Launches' pages, Orbit changes and Orbit history), explore (the Explore layout: In orbit and its views,
    the re-entry pages, What launches left in orbit), sources, faq, about, privacy; anything else is the home page."""
    path = _clean(pathname)
    if path == "/sat_visualisation":
        return "tracker"
    if path == "/passes":
        return "passes"
    if events_key(path) is not None:
        return "events"
    if _under(path, IN_ORBIT) is not None or _under(path, REENTRIES) is not None or path == LEFT_IN_ORBIT:
        return "explore"
    if path in ("/sources", "/faq", "/about", "/privacy"):
        return path[1:]
    return "home"


def section_for(pathname):
    """Which of the top bar's labels a path belongs to (D-147): "tracker", "passes", "launches", "orbit" (In orbit),
    "reentries", "data" for Sources, "home" for the home page; None for FAQ, About and Privacy (their links are in the
    footer). What satellites do, Fleets, Radio and Data are pages the server writes, which light their label themselves."""
    path = _clean(pathname)
    page = page_for(path)
    if page in ("explore", "events"):
        return "launches" if _under(path, LAUNCHES) is not None else "reentries" if _under(path, REENTRIES) is not None else "orbit"
    if page == "sources":
        return "data"
    return None if page in ("faq", "about", "privacy") else page


def page_title():
    """The page's title for screen readers, which don't notice a page change made without a reload, and where the titles
    of every page travel to the browser (D-132)."""
    from app.core.page_intro import titles
    from app.core.state import get_app_data
    return html.Div(id="page-title", className="visually-hidden", role="status",
                    **{"data-titles": json.dumps(titles(get_app_data()["data"]), ensure_ascii=False)})


# The server names the tab on a full load. Moving on inside the app, this does; the page opened first keeps the server's
# title, which for one object holds its name. Nothing is said for the first page: a screen reader has just read it.
SET_TITLE = """
function (path, titles) {
    const at = (path || "/").replace(/\\/+$/, "") || "/";
    const nc = window.dash_clientside.no_update;
    if (window.stTitleAt === undefined || window.stTitleAt === at) { window.stTitleAt = at; return nc; }
    window.stTitleAt = at;
    const all = JSON.parse(titles || "{}");
    const title = all[at] || all[at.replace(/\\/[^/]*$/, "")];
    if (!title) { return nc; }
    document.title = title;
    return title;
}
"""


LIT = (("nav-home", "home"), ("nav-viz", "tracker"), ("nav-passes", "passes"), ("nav-launches", "launches"), ("nav-orbit", "orbit"),
       ("nav-reentries", "reentries"), ("nav-data", "data"))   # (label, the section that lights it), the Dash pages' labels


def register(app):
    """The navbar's callback: the label of the page shown is lit (its page's section, section_for)."""

    @app.callback(
        [Output(label, "active") for label, _ in LIT] + [Output("nav-etc", "className")],
        [Input("url", "pathname")],
    )
    def toggle_active_links(pathname):
        """Light the label of the current page (the pages of What satellites do, Fleets, Radio and Data are the
        server's, which light their label themselves)."""
        from app.layouts.layout_navbar import _more_state
        section = section_for(pathname)
        return (*[section == lit for _, lit in LIT],
                "nav-link st-nav-etc" + _more_state(section))   # where More stands in for a label

    app.clientside_callback(SET_TITLE, Output("page-title", "children"), Input("url", "pathname"),
                            State("page-title", "data-titles"))

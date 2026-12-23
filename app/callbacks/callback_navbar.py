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
from dash import ctx
from dash.dependencies import Input, Output, State


# The Events pages (D-108, owner 19 Dec 2026: "Move to /events/, redirect old"). They began as Explore views, so they
# lived under /explore/; now under /events/. The old addresses answer with a permanent redirect (moved_to, registered
# on the server in run_app.py before Dash renders), keeping the rest of the path and the query string; the browser
# keeps the #hash itself. The pages are still drawn by the Explore layout, under the same view keys.
EVENT_VIEWS = ("reentries", "close-passes")
ORBIT_VIEWS = ("orbit-changes", "orbit-history")   # Events > Orbit changes (D-107): born at /events/, nothing to redirect
LAUNCH_VIEWS = ("launches",)   # Events > Upcoming launches (D-118): born at /events/, drawn by app/layouts/layout_events.py
# Explore pages merged into another (D-114, owner 22 Dec 2026): the Operators page is part of Missions and operators.
# The old address answers with the same permanent redirect, the query string kept.
MERGED_VIEWS = {"operators": "missions"}


def _first(rest):
    return rest.split("/", 1)[0]


def moved_to(path, query=""):
    """The new address for an old /explore/<Events page> address (any sub-path and trailing slash kept, the query
    string appended); for an Explore page merged into another (MERGED_VIEWS), that page's address; None for any
    other path."""
    merged = MERGED_VIEWS.get((path or "").rstrip("/")[len("/explore/"):]) if (path or "").startswith("/explore/") else None
    if merged:
        return f"/explore/{merged}" + (f"?{query}" if query else "")
    if not (path or "").startswith("/explore/") or _first(path[len("/explore/"):]) not in EVENT_VIEWS:
        return None
    return "/events/" + path[len("/explore/"):] + (f"?{query}" if query else "")


def view_key(pathname):
    """The Explore layout's view key for a path: "reentries/soon" for /events/reentries/soon, "countries" for
    /explore/countries, None for /explore itself (the summary) or an /events/ address that is no Events page."""
    path = (pathname or "").rstrip("/")
    for prefix in ("/events/", "/explore/"):
        if path.startswith(prefix):
            rest = path[len(prefix):]
            return rest if prefix == "/explore/" or _first(rest) in EVENT_VIEWS else None
    return None


# Callback wrapper function
def page_for(pathname):
    """Which page a path shows (the router in run_app.py uses the same rule): tracker, passes, events (the Events page
    at /events, Orbit changes and Upcoming launches), explore (the summary, its views and the other Events pages under /events/),
    sources, faq, about; anything else is the home page."""
    path = (pathname or "/").rstrip("/") or "/"
    if path == "/sat_visualisation":
        return "tracker"
    if path == "/passes":
        return "passes"
    if path == "/events":
        return "events"   # the Events page (owner's pick A, 22 Dec 2026; D-112): one card per kind of event
    if path.startswith("/events/") and _first(path[len("/events/"):]) in ORBIT_VIEWS:
        return "events"   # Events > Orbit changes (D-107): drawn by create_events_layout, no /explore/ address
    if path == "/events/launches":
        return "events"   # Events > Upcoming launches (D-118): drawn by create_events_layout
    if path == "/explore" or path.startswith("/explore/") or path.startswith("/events/"):
        return "explore"
    if path in ("/sources", "/faq", "/about"):
        return path[1:]
    return "home"


def section_for(pathname):
    """Which of the top bar's sections a path belongs to (look refresh): every Events page under /events/ is Events,
    the other Explore pages Explore, Sources is Data, and FAQ and About are Site info ("site"). Otherwise as page_for."""
    page = page_for(pathname)
    if page == "explore":
        path = (pathname or "").rstrip("/")
        # every page under /events/ lights Events, Re-entries in numbers (/events/reentries) included: it is still listed
        # in the Explore menu, but its address and crumbs say Events (owner, 22 Dec 2026; D-115 supersedes D-108's
        # "lights Explore"). An /events/ address that is no Events page shows the Explore summary, so lights Explore.
        return "events" if path.startswith("/events/") and view_key(path) else "explore"
    if page == "events":
        return "events"
    return "data" if page == "sources" else "site" if page in ("faq", "about") else page


def register(app):
    '''
    Wrapper function that defines navbar callbacks using app instantiation.

    @param app: (dash app object) instantiated app object

    @return:
    '''

    # >>> Define Callbacks <

    '''
    ------------------------
    Navbar collapse toggle 
    -------------------------
    Interactive Inputs: navbar-toggler button clicks
    Outputs: navbar-collapse state (open/closed)
    '''

    @app.callback(
        Output("navbar-collapse", "is_open"),
        [Input("navbar-toggler", "n_clicks"), Input("url", "pathname")],
        [State("navbar-collapse", "is_open")],
    )
    def toggle_navbar_collapse(n_clicks, pathname, is_open):
        """
        Toggle the navbar collapse state when toggler is clicked, and close it when a link in it goes to another page
        (owner, 7 Dec 2026: on a phone the menu stayed open after choosing a page, so it took a third tap).

        @param n_clicks: (int) number of times toggler has been clicked
        @param pathname: (str) the page's path; a change means a page was chosen
        @param is_open: (bool) current state of navbar collapse

        @return: (bool) new state of navbar collapse
        """
        if ctx.triggered_id == "url":
            return False
        if n_clicks:
            return not is_open
        return is_open

    '''
    ------------------------
    Active page highlighting 
    -------------------------
    Interactive Inputs: URL pathname changes
    Outputs: active state for each nav link
    '''

    @app.callback(
        [
            Output("nav-home", "active"),
            Output("nav-viz", "active"),
            Output("nav-explore", "toggleClassName"),
            Output("nav-sources", "active"),
            Output("nav-faq", "active"),
            Output("nav-about", "active"),
            Output("nav-passes", "active"),
            Output("nav-events", "toggleClassName"),
            Output("nav-data", "toggleClassName"),
            Output("nav-tools", "toggleClassName"),
            Output("nav-site", "toggleClassName"),
        ],
        [Input("url", "pathname")],
    )
    def toggle_active_links(pathname):
        """
        Highlight the active navigation link based on current pathname.

        @param pathname: (str) current URL pathname

        @return: (tuple) active state for each nav link (home, viz)
        """
        page, section = page_for(pathname), section_for(pathname)
        return (page == "home", page == "tracker", "active" if section == "explore" else "", page == "sources",
                page == "faq", page == "about", page == "passes",
                "active" if section == "events" else "",
                "active" if section == "data" else "",
                "active" if page == "passes" else "",   # Passes over me is under Tools
                "active" if section == "site" else "")
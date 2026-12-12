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


# Callback wrapper function
def page_for(pathname):
    """Which page a path shows (the router in run_app.py uses the same rule): tracker, passes, explore (the summary
    and its views), sources, faq, about; anything else is the home page."""
    path = (pathname or "/").rstrip("/") or "/"
    if path == "/sat_visualisation":
        return "tracker"
    if path == "/passes":
        return "passes"
    if path == "/explore" or path.startswith("/explore/"):
        return "explore"
    if path in ("/sources", "/faq", "/about"):
        return path[1:]
    return "home"


def section_for(pathname):
    """Which of the top bar's sections a path belongs to (look refresh): the re-entry pages are Events, the other
    Explore pages Explore, and Sources, FAQ and About are Data. Otherwise as page_for."""
    page = page_for(pathname)
    if page == "explore":
        path = (pathname or "").rstrip("/")
        # the dated records are Events; the aggregate page, /explore/reentries, is Explore (owner, 12 Dec 2026)
        return "events" if path.startswith("/explore/reentries/") else "explore"
    return "data" if page in ("sources", "faq", "about") else page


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
            Output("nav-tools", "toggleClassName"),   # PREVIEW ONLY (menu trial)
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
                # FAQ and About are under Data in the "now" and "fleets" menus and under Site info in "tools": the
                # extra class lets the stylesheet light the right one (assets/03_tokens_preview.css)
                ("active" if page == "sources" else "active st-on-site" if section == "data" else ""),
                "active" if page == "passes" else "",
                "active" if page in ("faq", "about") else "")
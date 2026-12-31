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


# The Events pages (D-108, owner 19 Dec 2026: "Move to /events/, redirect old"). They began as Explore views, so they
# lived under /explore/; now under /events/. The old addresses answer with a permanent redirect (moved_to, registered
# on the server in run_app.py before Dash renders), keeping the rest of the path and the query string; the browser
# keeps the #hash itself. The pages are still drawn by the Explore layout, under the same view keys.
EVENT_VIEWS = ("reentries", "close-passes")
ORBIT_VIEWS = ("orbit-changes", "orbit-history")   # Events > Orbit changes (D-107): born at /events/, nothing to redirect
LAUNCH_VIEWS = ("launches",)   # Events > Launches (D-118): born at /events/, drawn by app/layouts/layout_launches.py
# Who launched the most, once Launches' Over time tab under History, is a view of Every launch (D-143)
OLD_OVER_TIME, BY_COUNTRY = "/explore/launches", "/events/launches/every?view=countries"
# Explore pages merged into another (D-114, owner 22 Dec 2026): the Operators page is part of Missions and operators.
# The old address answers with the same permanent redirect, the query string kept.
MERGED_VIEWS = {"operators": "missions"}


def _first(rest):
    return rest.split("/", 1)[0]


# Re-entries in numbers moved back under History (owner, 24 Dec 2026: "Yes - move it asap"; D-123): its old Events
# address (that exact page; the /soon and /history pages under it stay under Events) answers with a permanent redirect
NUMBERS = "/explore/reentries"
OLD_NUMBERS = "/events" + NUMBERS[len("/explore"):]   # built from its parts, so no source names the old address


def moved_to(path, query=""):
    """The new address for an old /explore/<Events page> address (any sub-path and trailing slash kept, the query
    string appended); for an Explore page merged into another (MERGED_VIEWS), that page's address; Re-entries in numbers'
    old Events address to its History one; None for any other path."""
    tail = f"?{query}" if query else ""
    one = re.fullmatch(r"/(?:events|explore)/reentries/soon/([1-9][0-9]{0,8})/?", path or "")   # an object's re-entry, until D-138
    if one:
        return f"/events/reentries/{one[1]}{tail}"
    if (path or "").rstrip("/") == OLD_NUMBERS:
        return NUMBERS + tail
    if (path or "").rstrip("/") == NUMBERS:
        return None   # its home now; only the pages under it moved to /events/reentries/
    if (path or "").rstrip("/") == OLD_OVER_TIME:
        return BY_COUNTRY if re.search(r"(^|&)view=over-time(&|$)", query or "") else None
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
    sources, faq, about, privacy; anything else is the home page."""
    path = (pathname or "/").rstrip("/") or "/"
    if path == "/sat_visualisation":
        return "tracker"
    if path == "/passes":
        return "passes"
    if path == "/events":
        return "events"   # the Events page (owner's pick A, 22 Dec 2026; D-112): one card per kind of event
    if path.startswith("/events/") and _first(path[len("/events/"):]) in ORBIT_VIEWS:
        return "events"   # Events > Orbit changes (D-107): drawn by create_events_layout, no /explore/ address
    if path == "/events/launches" or path.startswith("/events/launches/"):
        return "events"   # the Launches pages (D-118, D-143): drawn by create_events_layout
    if path == "/explore" or path.startswith("/explore/") or path.startswith("/events/"):
        return "explore"
    if path in ("/sources", "/faq", "/about", "/privacy"):
        return path[1:]
    return "home"


def section_for(pathname):
    """Which of the top bar's labels a path belongs to (D-121): "tracker"; "events" for the Events page, every Events
    page under /events/ (D-115); "tools" for Passes (Tools > Passes over me); "history" for the Explore summary and its views;
    "data" for Sources; "home" for the home page; None for FAQ, About and Privacy (their links are in the footer)."""
    page = page_for(pathname)
    if page == "explore":
        path = (pathname or "").rstrip("/")
        # every page under /events/ lights Events (D-115); Re-entries in numbers is under History (/explore/reentries,
        # D-122). An /events/ address that is no Events page shows the Explore summary, so lights History.
        return "events" if path.startswith("/events/") and view_key(path) else "history"
    if page == "passes":
        return "tools"    # Tools > Passes over me (owner, 24 Dec 2026)
    if page == "events":
        return "events"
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


def register(app):
    """The navbar's callback: the label of the page shown is lit (its page's section, section_for). The bar has no
    menu button any more (D-121: five labels and the Tools menu, tabs on phones)."""

    @app.callback(
        [
            Output("nav-home", "active"),
            Output("nav-viz", "active"),
            Output("nav-events", "active"),
            Output("nav-history", "active"),
            Output("nav-data", "active"),
            Output("nav-tools", "className"),
            Output("nav-etc", "className"),
        ],
        [Input("url", "pathname")],
    )
    def toggle_active_links(pathname):
        """Light the label of the current page (the Fleets label's pages are the server's, which light it
        themselves)."""
        section = section_for(pathname)
        return (section == "home", section == "tracker", section == "events", section == "history", section == "data",
                "nav-link st-nav-tools" + (" active" if section == "tools" else ""),
                "nav-link st-nav-etc" + (" active" if section in ("tools", "data") else ""))   # on phones: both are in More

    app.clientside_callback(SET_TITLE, Output("page-title", "children"), Input("url", "pathname"),
                            State("page-title", "data-titles"))

#!/usr/bin/env python

"""
The SatTrack top bar (D-044, roadmap 3.12): a compact 48 px bar with the brand, the page links and when the
satellite data was last updated. Collapses to a menu button on phones.

Function:
    create_navbar: the top bar component.

The links (owner's N2 choice, 28 Nov 2026, D-059): Overview, Tracker, an Explore menu (the summary and one page per
view, each with a line saying what it is), Sources and FAQ; About added after FAQ (owner, 1 Dec 2026, D-071).

The ids navbar-toggler, navbar-collapse, nav-home, nav-viz, nav-explore, nav-sources, nav-faq and nav-about are used by app/callbacks/callback_navbar.py and the
tests; keep them. Passes (roadmap 7.1, D-081; owner, 7 Dec 2026: "a new top-bar tab beside Home and Tracker") sits
after Tracker, with the id nav-passes.

Look refresh (owner, 11 Dec 2026: "drop down for explore is getting a bit too long"): five fixed sections, so the bar
never grows as tools are added. Tracker, Passes, Events (the re-entry pages), Explore (the index and its views, names
only) and Data (Sources, FAQ, About). The brand is the way home and keeps the id nav-home. Only pages that exist are
linked. New ids: nav-events, nav-data.
"""
import os

## Packages
from dash import html
import dash_bootstrap_components as dbc

from app.core.state import get_app_data
from app.layouts.layout_pages import explore_links

PREVIEW_ENV = "SATTRACK_DESIGN_PREVIEW"   # "1": show the Preview control (theme and font), local design previews only


def _item(key, title, href, **extra):
    return dbc.DropdownMenuItem(title, href=href, id=f"nav-{key}", className="st-menu-item", **extra)


def events_links():
    """(key, title, href) for the Events menu: the re-entry pages the data in use has (D-075, D-077)."""
    data = get_app_data()["data"]
    if "reentries" not in data.get("explore_html", {}):
        return []
    out = [("explore-reentries", "Re-entries", "/explore/reentries")]
    if data.get("forecasts") is not None:
        out += [("events-soon", "Coming down soon", "/explore/reentries/soon"),
                ("events-history", "Re-entry history", "/explore/reentries/history")]
    return out


def preview_control():
    """PREVIEW ONLY: the theme and font switcher (assets/12_preview.js, assets/03_tokens_preview.css)."""
    if os.environ.get(PREVIEW_ENV) != "1":
        return None
    def pick(name, label, options):
        return html.Label([label, html.Select([html.Option(text, value=value) for value, text in options],
                                              id=f"st-preview-{name}", **{"data-preview": name})])
    return html.Details([
        html.Summary("Preview"),
        html.Div([
            pick("theme", "Colour theme", [("ink", "C · Near-black with teal"), ("slate", "B · Black, slate and blue"),
                                           ("navy", "Today's navy and teal")]),
            pick("font", "Font", [("source", "Source Sans 3"), ("inter", "Inter"), ("plex", "IBM Plex Sans")]),
            pick("daynight", "Day and night on the globe", [("on", "On"), ("off", "Off")]),
            pick("sky", "Sky behind the globe", [
                ("off", "Off (plain black)"), ("drawn", "Made-up stars (11 Dec preview)"),
                ("tycho", "Real stars · Cesium's Tycho set"), ("nasa-stars", "Real stars · NASA, no Milky Way"),
                ("nasa-calm", "Real stars · NASA, faint Milky Way"), ("nasa-full", "Real stars · NASA, full Milky Way"),
                ("nasa-calm-2k", "NASA, faint Milky Way · sharper"), ("nasa-full-2k", "NASA, full Milky Way · sharper"),
                ("nasa-crisp-2k", "NASA, full Milky Way · crisp, small stars")]),
            pick("inactive", "Inactive objects (space junk)", [("blue", "Sky blue (trial)"), ("grey", "Grey (today)")]),
            pick("moon", "The Moon", [("off", "Off"), ("label", "True size, with a label"), ("big2", "Twice its size"), ("big", "Three times its size")]),
            pick("rim", "Blue rim of air round the Earth", [("off", "Off"), ("on", "On")]),
            html.P("Design preview only. The choice is kept in this browser.", className="st-preview-note"),
        ], className="st-preview-box"),
    ], className="st-preview", id="st-preview")



def data_freshness():
    """'Data updated <time>' from the element sets' download time (the same value the tracker showed in its header),
    or None when the app data has no such value."""
    try:
        updated = get_app_data()["data"]["tle_metadata"]
    except Exception:   # the bar must render even if the data didn't load
        return None
    return f"Data updated {updated}" if updated else None


## --- Define Navbar layout ----
def create_navbar():
    """
    Creates the top bar.

    @return: dbc.Navbar component
    """
    freshness = data_freshness()
    status = html.Span(
        [html.Span(className="st-dot", **{"aria-hidden": "true"}), freshness],
        className="st-fresh d-none d-md-inline-flex",
        id="nav-freshness",
    ) if freshness else None
    events = events_links()
    explore = [(key, "All views" if key == "summary" else title, href)
               for key, title, href, _ in explore_links() if key != "reentries"]

    navbar = dbc.Navbar(
        dbc.Container(
            [
                # Brand: a small orbit mark and the name; the way to the home page
                dbc.NavLink(
                    [html.Span(className="st-mark", **{"aria-hidden": "true"}), "SatTrack"],
                    href="/", id="nav-home",
                    className="st-brand navbar-brand",
                ),

                preview_control(),

                # Menu button on phones
                dbc.NavbarToggler(id="navbar-toggler", n_clicks=0, className="st-toggler"),

                # The five sections (collapsed into the menu on phones)
                dbc.Collapse(
                    dbc.Nav(
                        [
                            dbc.NavItem(dbc.NavLink("Tracker", href="/sat_visualisation", id="nav-viz")),
                            dbc.NavItem(dbc.NavLink("Passes", href="/passes", id="nav-passes")),
                            # Hidden, not removed, when the data has no re-entry pages (the callback sets its class)
                            dbc.DropdownMenu(
                                [_item(key, title, href) for key, title, href in events],
                                label="Events", nav=True, in_navbar=True, id="nav-events",
                                className="st-nav-menu" + ("" if events else " d-none")),
                            dbc.DropdownMenu(
                                [_item(f"explore-{key}", title, href) for key, title, href in explore],
                                label="Explore", nav=True, in_navbar=True, id="nav-explore",
                                className="st-nav-menu"),
                            dbc.DropdownMenu(
                                [_item("sources", "Sources", "/sources"), _item("faq", "FAQ", "/faq"),
                                 _item("about", "About", "/about")],
                                label="Data", nav=True, in_navbar=True, id="nav-data",
                                className="st-nav-menu"),
                        ],
                        className="st-nav",
                        navbar=True,
                    ),
                    id="navbar-collapse",
                    is_open=False,
                    navbar=True,
                ),

                status,
            ],
            fluid=True,
            className="st-topbar-inner",
        ),
        dark=True,
        className="st-topbar",
        sticky="top",
    )

    return navbar

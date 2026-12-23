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

The menu (owner's choice of the menu trial, 12 Dec 2026, look refresh): six entries, so the bar never grows as tools
are added. Tracker; Fleets (purpose, then named fleets, each a tracker link filtered to it); Events (dated records, one
event each: Coming down soon, Re-entered objects); Tools (pages that take the visitor's input and work out an answer:
Passes over me, id nav-passes); Explore (aggregates, the Re-entries numbers among them); Data (Sources, the data
definitions); and Site info (About, FAQ, the changelog, report a problem; ids nav-about and nav-faq).
"""

## Packages
from dash import html
import dash_bootstrap_components as dbc

from app.core.state import get_app_data
from app.layouts.layout_pages import explore_links, REPO
from app.core.sources import DOCS
from app.core.version import CHANGELOG_URL

def _item(key, title, href, className="st-menu-item", **extra):
    return dbc.DropdownMenuItem(title, href=href, id=f"nav-{key}", className=className, **extra)


def events_links():
    """(key, title, href) for the Events menu: the re-entry pages the data in use has (D-075, D-077)."""
    data = get_app_data()["data"]
    if "reentries" not in data.get("explore_html", {}):
        return []
    out = [("explore-reentries", "Re-entries", "/events/reentries")]
    if data.get("forecasts") is not None:
        out += [("events-soon", "Coming down soon", "/events/reentries/soon"),
                ("events-history", "Re-entered objects", "/events/reentries/history")]
    return out


def close_pass_links():
    """(key, title, href) for Events > Close passes, when the data in use has close passes (design round 19)."""
    if "close-passes" not in get_app_data()["data"].get("explore_html", {}):
        return []
    return [("events-close-passes", "Close passes", "/events/close-passes")]


def all_events_link(items):
    """Events > All events, first in the menu (as Explore's "All views"): the Events page at /events (D-112); only
    when the menu has any Events page to list."""
    return [("events-all", "All events", "/events")] if items else []


def orbit_change_links():
    """(key, title, href) for Events > Orbit changes, when its pages exist (held back until SATTRACK_ORBIT_CHANGES=1)."""
    if "orbit-changes" not in get_app_data()["data"].get("explore_html", {}):
        return []
    return [("events-orbit-changes", "Orbit changes", "/events/orbit-changes")]


def launch_links():
    """(key, title, href) for Events > Upcoming launches (D-118), when the launches dataset is held. The page itself says
    when the list is out of date, so the link stays while the dataset is held."""
    if get_app_data()["data"].get("launches") is None:
        return []
    return [("events-launches", "Upcoming launches", "/events/launches")]


def _counts(f):
    """A fleet's working satellites and, quietly before it, how many more are inactive (owner, 12 Dec: true to
    source); nothing extra when none are."""
    off = [html.Span(f"+{f['inactive']:,} inactive", className="st-fleet-off")] if f.get("inactive") else []
    return html.Span(off + [html.Span(f"{f['working']:,}")], className="st-fleet-n")


def _n_of(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def fleets_menu():
    """The Fleets menu's contents (look refresh, 12 Dec 2026). Purpose first, each a fold that opens on a
    tap or the keyboard (a <details>, no hover); under it the named fleets with their working satellites, each a link
    to the tracker filtered to that fleet. All from the data (app/core/fleet_menu.py)."""
    groups = get_app_data()["data"].get("fleets") or []
    out = []
    for i, group in enumerate(groups):
        out.append(html.Details(
            [html.Summary([html.Span(group["purpose"]),
                           html.Span(_n_of(len(group["fleets"]), "system" if group.get("hosted") else "fleet"),
                                     className="st-fleet-n")],
                          className="st-fleet-purpose")]
            # round 4: what "hosted" means, said once inside the group
            + ([html.P("Payloads carried on other operators' satellites. The count is the satellites carrying one; "
                       "they also appear in their own fleets.", className="st-fleet-note st-fleet-hosted-note")]
               if group.get("hosted") else [])
            + [html.A([html.Span(f["name"]), _counts(f)],
                      href=f["href"], className="dropdown-item st-menu-item st-fleet", id=f"nav-fleet-{i}-{j}")
               for j, f in enumerate(group["fleets"])],
            className="st-fleet-group" + (" st-fleet-hosted" if group.get("hosted") else ""), open=(i == 0),
            id="nav-fleet-group-hosted" if group.get("hosted") else f"nav-fleet-group-{i}"))
    # Space stations (owner, 12 Dec): CelesTrak's station list; one link, the tracker's "Space stations only" filter
    stations = get_app_data()["data"].get("fleet_stations")
    if stations and stations["working"]:
        out.append(html.A([html.Span("Space stations"), _counts(stations)], href=stations["href"],
                          className="dropdown-item st-menu-item st-fleet st-fleet-direct", id="nav-fleet-stations"))
    if out:
        out.append(html.P("Working satellites in each; inactive ones in grey. Groups: CelesTrak. "
                          "Purpose: GCAT mission category.", className="st-fleet-note"))
        out.append(dbc.DropdownMenuItem(divider=True))
    out += [_item("fleets-constellations", "All constellations", "/explore/constellations"),
            _item("fleets-systems", "All satellite systems", "/explore/systems")]
    return out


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
    event_items = events[1:] + close_pass_links() + orbit_change_links() + launch_links()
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

                # Where site-wide search will live (owner, 12 Dec 2026). Today it finds satellites by name or
                # catalogue number and opens the one chosen (assets/13_topsearch.js fills it in)
                html.Div(id="top-search", className="st-topsearch", **{"data-src": "/data/search.json"}),

                # Menu button on phones
                dbc.NavbarToggler(id="navbar-toggler", n_clicks=0, className="st-toggler"),

                # The sections (collapsed into the menu on phones)
                dbc.Collapse(
                    dbc.Nav(
                        [
                            dbc.NavItem(dbc.NavLink("Tracker", href="/sat_visualisation", id="nav-viz")),
                            dbc.DropdownMenu(fleets_menu(), label="Fleets", nav=True, in_navbar=True, id="nav-fleets",
                                             className="st-nav-menu st-fleets-menu"),
                            # the dated records; hidden, not removed, when the data has no re-entry forecasts
                            dbc.DropdownMenu(
                                [_item(key, title, href) for key, title, href in all_events_link(event_items) + event_items],
                                label="Events", nav=True, in_navbar=True, id="nav-events",
                                className="st-nav-menu" + ("" if event_items else " d-none")),
                            dbc.DropdownMenu(
                                # things that take the visitor's input and work out an answer (owner, 12 Dec)
                                [_item("passes", "Passes over me", "/passes")],
                                label="Tools", nav=True, in_navbar=True, id="nav-tools", className="st-nav-menu"),
                            dbc.DropdownMenu(
                                [_item(f"explore-{key}", title, href) for key, title, href in explore]
                                # the Re-entries overview is an aggregate: an Explore view
                                + [_item("explore-reentries", "Re-entries in numbers" if len(events) > 1 else title, href)
                                   for key, title, href in events[:1]],
                                label="Explore", nav=True, in_navbar=True, id="nav-explore",
                                className="st-nav-menu"),
                            dbc.DropdownMenu(
                                # downloads, definitions, API and feeds, plus Sources: only what exists today
                                [_item("sources", "Sources", "/sources"),
                                 _item("data-docs", "Data definitions", DOCS, target="_blank", external_link=True)],
                                label="Data", nav=True, in_navbar=True, id="nav-data",
                                className="st-nav-menu"),
                            # About, FAQ and the two GitHub links the app already has (the footer's changelog, the
                            # About page's issues)
                            dbc.DropdownMenu(
                                [_item("about", "About", "/about"), _item("faq", "FAQ", "/faq"),
                                 _item("site-changelog", "Changelog", CHANGELOG_URL, target="_blank", external_link=True),
                                 _item("site-issues", "Report a problem", f"{REPO}/issues", target="_blank",
                                       external_link=True)],
                                label="Site info", nav=True, in_navbar=True, id="nav-site",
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

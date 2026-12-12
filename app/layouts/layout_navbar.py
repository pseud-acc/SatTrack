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

PREVIEW ONLY (menu trial, owner, 12 Dec 2026): three menu structures to compare, picked by <html data-menu> (the Preview
control or ?menu=now|fleets|tools; assets/12_preview.js). "now" is the five sections above; "fleets" adds a Fleets
menu (purpose, then named fleets, each a tracker link filtered to it); "tools" also gathers Passes and the re-entry
forecast and history pages under Tools, leaving Tracker, Fleets, Tools, Explore, Data. New ids: nav-fleets, nav-tools.
Round 2 (owner, 12 Dec): "tools" is the default and has six entries, Tracker, Fleets, Events, Tools, Explore, Data.
Tools = pages that take the visitor's input and work out an answer (Passes over me); Events = dated records, one
event each (Coming down soon, Re-entry history); Explore = aggregates (the Re-entries overview among them).
"""
import os

## Packages
from dash import html
import dash_bootstrap_components as dbc

from app.core.state import get_app_data
from app.layouts.layout_pages import explore_links, REPO
from app.core.sources import DOCS
from app.core.version import CHANGELOG_URL

PREVIEW_ENV = "SATTRACK_DESIGN_PREVIEW"   # "1": show the Preview control (theme and font), local design previews only


def _item(key, title, href, className="st-menu-item", **extra):
    return dbc.DropdownMenuItem(title, href=href, id=f"nav-{key}", className=className, **extra)


def events_links():
    """(key, title, href) for the Events menu: the re-entry pages the data in use has (D-075, D-077)."""
    data = get_app_data()["data"]
    if "reentries" not in data.get("explore_html", {}):
        return []
    out = [("explore-reentries", "Re-entries", "/explore/reentries")]
    if data.get("forecasts") is not None:
        out += [("events-soon", "Coming down soon", "/explore/reentries/soon"),
                ("events-history", "Re-entered objects", "/explore/reentries/history")]
    return out


def _counts(f):
    """A fleet's working satellites and, quietly before it, how many more are inactive (owner, 12 Dec: true to
    source); nothing extra when none are."""
    off = [html.Span(f"+{f['inactive']:,} inactive", className="st-fleet-off")] if f.get("inactive") else []
    return html.Span(off + [html.Span(f"{f['working']:,}")], className="st-fleet-n")


def _n_of(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def fleets_menu():
    """PREVIEW ONLY (menu trial, 12 Dec 2026): the Fleets menu's contents. Purpose first, each a fold that opens on a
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
            pick("menu", "Top menu", [("tools", "B · Fleets, Events, Tools"), ("fleets", "A · adds Fleets"),
                                      ("now", "Today's preview menu")]),
            pick("theme", "Colour theme", [("ink", "C · Near-black with teal"), ("slate", "B · Black, slate and blue"),
                                           ("navy", "Today's navy and teal")]),
            pick("font", "Font", [("source", "Source Sans 3"), ("inter", "Inter"), ("plex", "IBM Plex Sans")]),
            pick("daynight", "Day and night on the globe", [("on", "On"), ("off", "Off")]),
            pick("sky", "Sky behind the globe", [
                ("off", "Off (plain black)"), ("drawn", "Made-up stars (11 Dec preview)"),
                ("tycho", "Real stars · Cesium's Tycho set"), ("nasa-stars", "Real stars · NASA, no Milky Way"),
                ("nasa-calm", "Real stars · NASA, faint Milky Way"), ("nasa-full", "Real stars · NASA, full Milky Way"),
                ("nasa-calm-2k", "NASA, faint Milky Way · sharper"), ("nasa-full-2k", "NASA, full Milky Way · sharper"),
                ("nasa-crisp-2k", "NASA, full Milky Way · crisp, small stars (round 5: sharper Milky Way)"),
                ("nasa-crisp-2k-r4", "The same, as in round 4 (smoother Milky Way)"),
                ("nasa-crisp-2k-grain", "The same, as in round 3 (grainier dark sky)")]),
            pick("lights", "City lights on the night side (trial)", [("off", "Off"), ("on", "On · NASA Black Marble 2016")]),
            pick("inactive", "Inactive objects (space junk)", [("blue", "Sky blue (trial)"), ("grey", "Grey (today)")]),
            pick("moon", "The Moon", [("big", "Three times its size"), ("big2", "Twice its size"), ("label", "True size, with a label"), ("off", "Off")]),
            pick("rim", "Blue rim of air round the Earth", [("on", "On · soft glow (round 6 default)"), ("off", "Off")]),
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

                # PREVIEW (owner, 12 Dec): where site-wide search will live. Today it finds satellites by name or
                # catalogue number and opens the one chosen (assets/13_topsearch.js fills it in)
                html.Div(id="top-search", className="st-topsearch", **{"data-src": "/data/search.json"}),

                # Menu button on phones
                dbc.NavbarToggler(id="navbar-toggler", n_clicks=0, className="st-toggler"),

                # The five sections (collapsed into the menu on phones)
                dbc.Collapse(
                    dbc.Nav(
                        [
                            dbc.NavItem(dbc.NavLink("Tracker", href="/sat_visualisation", id="nav-viz")),
                            # PREVIEW ONLY (menu trial): Fleets and Tools are always in the page; which entries show
                            # is <html data-menu> (assets/03_tokens_preview.css, st-m-* and st-only-tools)
                            dbc.DropdownMenu(fleets_menu(), label="Fleets", nav=True, in_navbar=True, id="nav-fleets",
                                             className="st-nav-menu st-fleets-menu st-m-fleets"),
                            dbc.NavItem(dbc.NavLink("Passes", href="/passes", id="nav-passes"), className="st-m-passes"),
                            # Hidden, not removed, when the data has no re-entry pages (the callback sets its class)
                            dbc.DropdownMenu(
                                # version B keeps the dated records here; the overview is an aggregate (Explore)
                                [_item(key, title, href, className="st-menu-item" + (" st-not-tools" if n == 0 else ""))
                                 for n, (key, title, href) in enumerate(events)],
                                label="Events", nav=True, in_navbar=True, id="nav-events",
                                className="st-nav-menu st-m-events" + ("" if events else " d-none")),
                            dbc.DropdownMenu(
                                # things that take the visitor's input and work out an answer (owner, 12 Dec)
                                [_item("tools-passes", "Passes over me", "/passes")],
                                label="Tools", nav=True, in_navbar=True, id="nav-tools",
                                className="st-nav-menu st-m-tools"),
                            dbc.DropdownMenu(
                                [_item(f"explore-{key}", title, href) for key, title, href in explore]
                                # version B has no Events menu: the Re-entries overview is an Explore view again
                                + [_item("explore-reentries-b", "Re-entries in numbers" if len(events) > 1 else title,
                                         href, className="st-menu-item st-only-tools")
                                   for key, title, href in events[:1]],
                                label="Explore", nav=True, in_navbar=True, id="nav-explore",
                                className="st-nav-menu"),
                            dbc.DropdownMenu(
                                # "tools" menu (owner, 12 Dec): Data is downloads, definitions, API and feeds, plus
                                # Sources. Only what exists: Sources and the data documentation site it links to
                                [_item("sources", "Sources", "/sources"),
                                 _item("data-docs", "Data definitions", DOCS, className="st-menu-item st-only-tools",
                                       target="_blank", external_link=True),
                                 _item("faq", "FAQ", "/faq", className="st-menu-item st-not-tools"),
                                 _item("about", "About", "/about", className="st-menu-item st-not-tools")],
                                label="Data", nav=True, in_navbar=True, id="nav-data",
                                className="st-nav-menu"),
                            # Site info ("tools" menu only): About, FAQ and the two GitHub links the app already has
                            # (the footer's changelog, the About page's issues)
                            dbc.DropdownMenu(
                                [_item("site-about", "About", "/about"), _item("site-faq", "FAQ", "/faq"),
                                 _item("site-changelog", "Changelog", CHANGELOG_URL, target="_blank", external_link=True),
                                 _item("site-issues", "Report a problem", f"{REPO}/issues", target="_blank",
                                       external_link=True)],
                                label="Site info", nav=True, in_navbar=True, id="nav-site",
                                className="st-nav-menu st-m-tools"),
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

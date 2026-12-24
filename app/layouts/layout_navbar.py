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
from html import escape as html_escape

from dash import html
import dash_bootstrap_components as dbc

from app.core.state import get_app_data
from app.layouts.layout_pages import explore_links, REPO
from app.core.version import CHANGELOG_URL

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


def data_links():
    """The Data menu's links before Sources: the current catalogue and the full history (each only when the app holds
    the dataset, so no link opens a missing page), the data dictionary and the API."""
    held = get_app_data()["data"].get("datasets") or {}
    out = [_item_model(f"data-{name}", title, f"/data/{name}", external=True)
           for name, title in (("objects", "Current catalogue"), ("satellite_lifecycle", "Full history since 1957"))
           if name in held]
    return out + [_item_model("data-dictionary", "Data dictionary", "/data/dictionary", external=True),
                  _item_model("data-api", "API: data in code", "/data/api", external=True)]


def _n_of(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


# ---- the one definition of the bar's sections ------------------------------------------------------------------------
# Both bars draw from bar_model(): the Dash bar (create_navbar, below) and the bar of the pages the server writes in
# full (bar_html, used by app/core/page_shell.py for /satellite/<id> and /fleets; owner, 23 Dec 2026: the menus must not
# change between the two). A section is {"kind": "link"} or {"kind": "menu", "items": [...]}; a menu item is one of
#   {"type": "item", "key", "title", "href", "target"?, "external"?}         a link (id nav-<key>)
#   {"type": "group", "id", "purpose", "count", "open", "hosted", "note"?, "fleets": [fleet]}   the Fleets folds
#   {"type": "fleet", "id", "name", "href", "working", "inactive", "direct"?}  a fleet and its counts
#   {"type": "note", "text", "className"}, {"type": "divider"}

def _item_model(key, title, href, **extra):
    return {"type": "item", "key": key, "title": title, "href": href, **extra}


def fleets_model():
    """The Fleets menu's contents (look refresh, 12 Dec 2026). Purpose first, each a fold that opens on a
    tap or the keyboard (a <details>, no hover); under it the named fleets with their working satellites, each a link
    to its page in the Fleets section (D-120), which opens the globe from its top. All from the data
    (app/core/fleet_menu.py)."""
    groups = get_app_data()["data"].get("fleets") or []
    out = []
    for i, group in enumerate(groups):
        out.append({"type": "group", "id": "nav-fleet-group-hosted" if group.get("hosted") else f"nav-fleet-group-{i}",
                    "purpose": group["purpose"], "open": i == 0, "hosted": bool(group.get("hosted")),
                    "count": _n_of(len(group["fleets"]), "system" if group.get("hosted") else "fleet"),
                    # round 4: what "hosted" means, said once inside the group
                    "note": ("Payloads carried on other operators' satellites. The count is the satellites carrying one; "
                             "they also appear in their own fleets.") if group.get("hosted") else None,
                    "fleets": [{"type": "fleet", "id": f"nav-fleet-{i}-{j}", "name": f["name"], "href": f["href"],
                                "working": f["working"], "inactive": f.get("inactive")}
                               for j, f in enumerate(group["fleets"])]})
    # Space stations (owner, 12 Dec): CelesTrak's station list; one link, the tracker's "Space stations only" filter
    stations = get_app_data()["data"].get("fleet_stations")
    if stations and stations["working"]:
        out.append({"type": "fleet", "id": "nav-fleet-stations", "name": "Space stations", "href": stations["href"],
                    "working": stations["working"], "inactive": stations.get("inactive"), "direct": True})
    if out:
        out.append({"type": "note", "text": "Working satellites in each; inactive ones in grey. Groups: CelesTrak. "
                                            "Purpose: GCAT mission category.", "className": "st-fleet-note"})
        out.append({"type": "divider"})
    # the Fleets section (D-120): a server-written page, so a full page load, not the Dash router
    out += [_item_model("fleets-all", "All fleets: figures and history", "/fleets", external=True),
            _item_model("fleets-constellations", "All constellations", "/explore/constellations"),
            _item_model("fleets-systems", "All satellite systems", "/explore/systems")]
    return out


def bar_model():
    """The bar's sections in order, with their menus' entries, from the data in use."""
    events = events_links()
    event_items = events[1:] + close_pass_links() + orbit_change_links() + launch_links()
    explore = [(key, "All views" if key == "summary" else title, href)
               for key, title, href, _ in explore_links() if key != "reentries"]
    return [
        {"kind": "link", "id": "nav-viz", "label": "Tracker", "href": "/sat_visualisation"},
        {"kind": "menu", "id": "nav-fleets", "label": "Fleets", "className": "st-nav-menu st-fleets-menu",
         "items": fleets_model()},
        # the dated records; hidden, not removed, when the data has no re-entry forecasts
        {"kind": "menu", "id": "nav-events", "label": "Events", "className": "st-nav-menu" + ("" if event_items else " d-none"),
         "items": [_item_model(key, title, href) for key, title, href in all_events_link(event_items) + event_items]},
        # things that take the visitor's input and work out an answer (owner, 12 Dec)
        {"kind": "menu", "id": "nav-tools", "label": "Tools", "className": "st-nav-menu",
         "items": [_item_model("passes", "Passes over me", "/passes")]},
        {"kind": "menu", "id": "nav-explore", "label": "Explore", "className": "st-nav-menu",
         "items": [_item_model(f"explore-{key}", title, href) for key, title, href in explore]
         # the Re-entries overview is an aggregate: an Explore view
         + [_item_model("explore-reentries", "Re-entries in numbers" if len(events) > 1 else title, href)
            for key, title, href in events[:1]]},
        # the Data section (server-written pages, so full page loads): the two main datasets the app holds, the
        # dictionary, the API, Sources, and "All data" last (docs/UX_RULES.md N3, N4: at most 6 items)
        {"kind": "menu", "id": "nav-data", "label": "Data", "className": "st-nav-menu",
         "items": data_links() + [_item_model("sources", "Sources", "/sources"),
                                  _item_model("data-all", "All data \u2192", "/data", external=True)]},
        # About, FAQ and the two GitHub links the app already has (the footer's changelog, the About page's issues)
        {"kind": "menu", "id": "nav-site", "label": "Site info", "className": "st-nav-menu",
         "items": [_item_model("about", "About", "/about"), _item_model("faq", "FAQ", "/faq"),
                   _item_model("site-changelog", "Changelog", CHANGELOG_URL, target="_blank", external=True),
                   _item_model("site-issues", "Report a problem", f"{REPO}/issues", target="_blank", external=True)]},
    ]


# ---- the Dash bar's drawing of the model --------------------------------------------------------------------------------
def _counts(f):
    """A fleet's working satellites and, quietly before it, how many more are inactive (owner, 12 Dec: true to
    source); nothing extra when none are."""
    off = [html.Span(f"+{f['inactive']:,} inactive", className="st-fleet-off")] if f.get("inactive") else []
    return html.Span(off + [html.Span(f"{f['working']:,}")], className="st-fleet-n")


def _fleet_dash(f):
    return html.A([html.Span(f["name"]), _counts(f)], href=f["href"], id=f["id"],
                  className="dropdown-item st-menu-item st-fleet" + (" st-fleet-direct" if f.get("direct") else ""))


def _dash_entry(entry):
    kind_ = entry["type"]
    if kind_ == "item":
        extra = {k: entry[k] for k in ("target",) if entry.get(k)}
        if entry.get("external"):
            extra["external_link"] = True
        return dbc.DropdownMenuItem(entry["title"], href=entry["href"], id=f"nav-{entry['key']}",
                                    className="st-menu-item", **extra)
    if kind_ == "fleet":
        return _fleet_dash(entry)
    if kind_ == "group":
        return html.Details(
            [html.Summary([html.Span(entry["purpose"]), html.Span(entry["count"], className="st-fleet-n")],
                          className="st-fleet-purpose")]
            + ([html.P(entry["note"], className="st-fleet-note st-fleet-hosted-note")] if entry.get("note") else [])
            + [_fleet_dash(f) for f in entry["fleets"]],
            className="st-fleet-group" + (" st-fleet-hosted" if entry["hosted"] else ""), open=entry["open"],
            id=entry["id"])
    if kind_ == "note":
        return html.P(entry["text"], className=entry["className"])
    return dbc.DropdownMenuItem(divider=True)


def fleets_menu():
    """The Fleets menu's entries as Dash components (fleets_model, drawn)."""
    return [_dash_entry(e) for e in fleets_model()]


# ---- the server pages' drawing of the model (app/core/page_shell.py) ------------------------------------------------------
def _fleet_html(f):
    esc = html_escape
    off = f'<span class="st-fleet-off">+{f["inactive"]:,} inactive</span>' if f.get("inactive") else ""
    return (f'<a id="{esc(f["id"])}" class="dropdown-item st-menu-item st-fleet{" st-fleet-direct" if f.get("direct") else ""}" '
            f'href="{esc(f["href"])}"><span>{esc(f["name"])}</span><span class="st-fleet-n">{off}<span>{f["working"]:,}</span></span></a>')


def _html_entry(entry):
    esc = html_escape
    kind_ = entry["type"]
    if kind_ == "item":
        target = f' target="{esc(entry["target"])}" rel="noopener"' if entry.get("target") else ""
        return (f'<a href="{esc(entry["href"])}" id="nav-{esc(entry["key"])}" class="st-menu-item dropdown-item"{target}>'
                f'{esc(entry["title"])}</a>')
    if kind_ == "fleet":
        return _fleet_html(entry)
    if kind_ == "group":
        note = f'<p class="st-fleet-note st-fleet-hosted-note">{esc(entry["note"])}</p>' if entry.get("note") else ""
        return (f'<details id="{esc(entry["id"])}" class="st-fleet-group{" st-fleet-hosted" if entry["hosted"] else ""}"'
                f'{" open" if entry["open"] else ""}><summary class="st-fleet-purpose"><span>{esc(entry["purpose"])}</span>'
                f'<span class="st-fleet-n">{esc(entry["count"])}</span></summary>{note}'
                + "".join(_fleet_html(f) for f in entry["fleets"]) + "</details>")
    if kind_ == "note":
        return f'<p class="{esc(entry["className"])}">{esc(entry["text"])}</p>'
    return '<hr class="dropdown-divider" role="separator">'


def bar_html(current=None):
    """The sections as HTML for a page the server writes (the same model, labels, order, menus and ids as the Dash
    bar). Each menu is a <details>, so it opens on a click, a tap or Enter with no script; static/pages/bar.js closes
    the others and closes on Escape or a click outside. current: the id of the section to mark (e.g. "nav-fleets")."""
    esc = html_escape
    out = []
    for s in bar_model():
        on = s["id"] == current
        if s["kind"] == "link":
            out.append(f'<div class="nav-item"><a href="{esc(s["href"])}" class="nav-link{" active" if on else ""}" '
                       f'id="{esc(s["id"])}"{" aria-current=page" if on else ""}>{esc(s["label"])}</a></div>')
            continue
        out.append(f'<div class="{esc(s["className"])} dropdown nav-item st-srv-menu" id="{esc(s["id"])}">'
                   f'<details class="st-srv-dd"><summary class="dropdown-toggle nav-link{" active" if on else ""}"'
                   f'{" aria-current=page" if on else ""}>{esc(s["label"])}</summary>'
                   '<div class="dropdown-menu">' + "".join(_html_entry(e) for e in s["items"]) + "</div></details></div>")
    return "".join(out)


def data_freshness():
    """'Data updated <time>' from the element sets' download time (the same value the tracker showed in its header),
    or None when the app data has no such value."""
    try:
        updated = get_app_data()["data"]["tle_metadata"]
    except Exception:   # the bar must render even if the data didn't load
        return None
    return f"Data updated {updated}" if updated else None


def _dash_section(s):
    if s["kind"] == "link":
        return dbc.NavItem(dbc.NavLink(s["label"], href=s["href"], id=s["id"]))
    return dbc.DropdownMenu([_dash_entry(e) for e in s["items"]], label=s["label"], nav=True, in_navbar=True,
                            id=s["id"], className=s["className"])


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
                        [_dash_section(s) for s in bar_model()],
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

#!/usr/bin/env python

"""
The SatTrack top bar (D-044, roadmap 3.12; the minimalist redesign, D-121): one definition, drawn by the Dash pages
(create_navbar) and by the pages the server writes in full (bar_html, used by app/core/page_shell.py).

The owner's picks (minimalist mocks, 23 Dec 2026, round 1 direction B and round 2):
- Five plain labels, each opening a page, no drop-down menus: Tracker, Fleets (second, right after Tracker:
  min2-fleets=A), Events, History (the Explore pages, renamed 20 Dec 2026) and Data. On phones they are five tabs
  along the bottom of the screen.
- One search box that finds satellites (as before), fleets and pages (assets/13_topsearch.js). Between 768 and 900 px
  it shrinks to an icon so the five labels fit; on phones it is an icon too.
- "Data updated <time>" as a thin line at the right of the bar (min2-stamp=B), shortened below 1100 px and on phones.
  In full screen the tracker covers the bar, so the time goes with it (accepted).
- Site info (Sources, FAQ, About, the changelog, report a problem) moves to the footer (FOOTER_LINKS,
  app/layouts/components/footer.py).

Where each old menu entry went (every page stays reachable; tests/app/test_top_bar.py checks each one):
- Fleets menu: each fleet and Space stations are rows or links on /fleets and search results; All constellations
  and All satellite systems are linked from /fleets and stay in History's own page list.
- Events menu: every entry is a card on /events (Upcoming launches: the Coming up strip, or a plain link when the
  strip is not drawn). Tools > Passes over me: a link on /events (Passes joins Events).
- Explore menu: the History label opens /explore, whose page list names every view.
- Data menu: the Data label opens Sources and credits (which links the data definitions); both are in the footer too.

Ids kept from before: nav-home (the brand), nav-viz (Tracker), nav-fleets, nav-events, nav-data, nav-freshness,
top-search. New: nav-history. Gone with their menus: navbar-toggler, navbar-collapse, nav-tools, nav-explore, nav-site
and every menu entry's id (nav-passes, nav-sources, nav-faq, nav-about, nav-events-*, nav-explore-*, nav-fleet-*).
"""

## Packages
from datetime import datetime
from html import escape as html_escape
import json

from dash import dcc, html
import dash_bootstrap_components as dbc

from app.core.state import get_app_data
from app.core.sources import DOCS
from app.core.version import CHANGELOG_URL
from app.layouts.layout_pages import explore_links, REPO


def events_links():
    """(key, title, href) for the re-entry pages the data in use has (D-075, D-077)."""
    data = get_app_data()["data"]
    if "reentries" not in data.get("explore_html", {}):
        return []
    out = [("explore-reentries", "Re-entries", "/events/reentries")]
    if data.get("forecasts") is not None:
        out += [("events-soon", "Coming down soon", "/events/reentries/soon"),
                ("events-history", "Re-entered objects", "/events/reentries/history")]
    return out


def close_pass_links():
    """(key, title, href) for Close passes, when the data in use has close passes (design round 19)."""
    if "close-passes" not in get_app_data()["data"].get("explore_html", {}):
        return []
    return [("events-close-passes", "Close passes", "/events/close-passes")]


def orbit_change_links():
    """(key, title, href) for Orbit changes, when its pages exist (held back until SATTRACK_ORBIT_CHANGES=1)."""
    if "orbit-changes" not in get_app_data()["data"].get("explore_html", {}):
        return []
    return [("events-orbit-changes", "Orbit changes", "/events/orbit-changes")]


def launch_links():
    """(key, title, href) for Upcoming launches (D-118), when the launches dataset is held. The page itself says when
    the list is out of date, so the link stays while the dataset is held."""
    if get_app_data()["data"].get("launches") is None:
        return []
    return [("events-launches", "Upcoming launches", "/events/launches")]


# ---- the one definition of the bar ------------------------------------------------------------------------------------
# (id, label, href, section): section is what app/callbacks/callback_navbar.py section_for returns for the pages under
# the label. /fleets is written by the server, not Dash, so the Dash bar's link to it is a full page load.
SECTIONS = (
    ("nav-viz", "Tracker", "/sat_visualisation", "tracker"),
    ("nav-fleets", "Fleets", "/fleets", "fleets"),
    ("nav-events", "Events", "/events", "events"),
    ("nav-history", "History", "/explore", "history"),
    ("nav-data", "Data", "/sources", "data"),
)
SERVER_PAGES = ("/fleets",)   # labels whose page the server writes in full (a full page load from a Dash page)

# The one menu in the bar (owner, 24 Dec 2026: "It should go back to tools > passes (as other tools may pop up)").
# Its rule, so it is no vague container (docs/ROADMAP.md, Tools): a tool takes the visitor's input (a place, a
# satellite, a date) and works out an answer. Passes now; later height history (7.3), compare and the embed builder
# (7.17). (id, label, href); it sits before Data.
TOOLS = (("nav-tools-passes", "Passes over me", "/passes"),)
TOOLS_MENU = {"id": "nav-tools", "label": "Tools", "section": "tools", "menu": "nav-tools-menu"}

# The footer's links on every page (site info, moved out of the bar): (id, label, href, opens in a new tab)
FOOTER_LINKS = (
    ("foot-sources", "Sources", "/sources", False),
    ("foot-faq", "FAQ", "/faq", False),
    ("foot-about", "About", "/about", False),
    ("foot-data-docs", "Data definitions", DOCS, True),
    ("foot-changelog", "Changelog", CHANGELOG_URL, True),
    ("foot-issues", "Report a problem", f"{REPO}/issues", True),
)


def bar_model():
    """The bar's labels in order: [{"id", "label", "href", "section"}], and the Tools menu before Data as
    {"id", "label", "section", "menu", "items": [{"id", "label", "href"}]}."""
    out = [{"id": i, "label": label, "href": href, "section": section} for i, label, href, section in SECTIONS]
    tools = dict(TOOLS_MENU, items=[{"id": i, "label": label, "href": href} for i, label, href in TOOLS])
    return out[:-1] + [tools] + out[-1:]


# ---- what the search box finds besides satellites ----------------------------------------------------------------------
def _fleet_entries():
    """The fleets search offers, largest first: each constellation, system and operator with a page on /fleets, then
    Space stations (the tracker's filter). From the Fleets section's store (app/core/fleet_pages.py) when it was built,
    else from the fleets the data has (app/core/fleet_menu.py)."""
    data = get_app_data()["data"]
    store = data.get("fleet_pages")
    out = []
    if store is not None:
        label = {"constellation": "Constellation", "system": "Satellite system", "operator": "Operator"}
        for f in sorted(store.fleets + store.operators, key=lambda f: (-f.working_now, f.name.lower())):
            out.append({"name": f.name, "href": f"/fleets/{f.slug}",
                        "meta": f"{label[f.kind]} · {f.working_now:,} working"})
    else:
        for group in data.get("fleets") or []:
            for f in group["fleets"]:
                out.append({"name": f["name"], "href": f["href"], "meta": f"{f['working']:,} working"})
    # Space stations first, always (owner, 24 Dec 2026: "far too hidden"): the ISS and Tiangong are always up
    stations = data.get("fleet_stations") or {"href": "/sat_visualisation?stations=1"}
    working = stations.get("working")
    out.insert(0, {"name": "Space stations", "href": stations["href"], "words": "iss tiangong station stations crewed",
                   "meta": "On the globe" + (f" · {working:,} working" if working else "")})
    return out


# The box's first suggestions before anything is typed (home pick B: the hero's "Jump to" links move here)
SUGGEST_SATS = ((25544, "ISS"), (20580, "Hubble"), (48274, "Tiangong"))


def _suggestions():
    data = get_app_data()["data"]
    df = data.get("objects_df")
    held = set(df["satcat_id"].tolist()) if df is not None else set()
    out = [{"name": name, "id": str(sid), "meta": "On the globe"} for sid, name in SUGGEST_SATS if sid in held]
    store = data.get("fleet_pages")
    star = next((f for f in (store.fleets if store is not None else []) if f.slug == "starlink"), None)
    if star is not None:
        out.append({"name": "Starlink", "href": "/fleets/starlink", "meta": f"Constellation · {star.working_now:,} working"})
    out.append({"name": "Space stations", "href": (data.get("fleet_stations") or {}).get("href", "/sat_visualisation?stations=1"),
                "meta": "On the globe"})
    return out


def _page_entries():
    """The pages search offers: every page the bar, the footer and the pages under them lead to, only those the data
    in use has. words: more words that find the page (its old menu name among them)."""
    pages = [("Tracker", "/sat_visualisation", "globe map live satellites"),
             ("Fleets", "/fleets", "constellations satellite systems operators"),
             ("Events", "/events", "all events")]
    events = events_links()
    pages += [("Re-entries in numbers" if len(events) > 1 else title, href, "re-entries reentries")
              for _, title, href in events[:1]]
    pages += [(title, href, "re-entries reentries events") for _, title, href in events[1:]]
    pages += [(title, href, "events conjunctions") for _, title, href in close_pass_links() + orbit_change_links()]
    pages += [(title, href, "launches rockets coming up schedule") for _, title, href in launch_links()]
    pages.append(("Passes over me", "/passes", "tools passes over you when can i see the iss tonight sky"))
    pages += [("History" if key == "summary" else f"{title} in History", href, "explore history summary catalogue")
              for key, title, href, _ in explore_links() if key != "reentries"]
    pages += [("Data: sources and credits", "/sources", "data sources credits citation"),
              ("Data definitions", DOCS, "columns documentation dictionary"),
              ("FAQ", "/faq", "questions help"), ("About", "/about", "who made sattrack contact"),
              ("Changelog", CHANGELOG_URL, "versions what changed"),
              ("Report a problem", f"{REPO}/issues", "bug issue feedback")]
    return [{"name": name, "href": href, "words": words} for name, href, words in pages]


def search_extras():
    """{"fleets": [...], "pages": [...]} as the search box's data-extra attribute (JSON). Small (about 100 entries),
    so it travels with the page and the box finds fleets and pages before the satellite list has loaded."""
    try:
        return json.dumps({"fleets": _fleet_entries(), "pages": _page_entries(), "suggest": _suggestions()},
                          separators=(",", ":"), ensure_ascii=False)
    except Exception:   # the bar must render even if the data didn't load
        return json.dumps({"fleets": [], "pages": [], "suggest": []})


SEARCH_PLACEHOLDER = "Search satellites, fleets and pages"


# ---- when the data was updated ------------------------------------------------------------------------------------------
def _updated():
    try:
        return get_app_data()["data"]["tle_metadata"] or None
    except Exception:   # the bar must render even if the data didn't load
        return None


def freshness_parts(value):
    """(full, short) for the bar from the element sets' download time, as the pipeline writes it ("22/12/2026,
    15:18:29", UTC: app__last_data_update.sql): ("Data updated 22 Dec 2026, 15:18 UTC", "Updated 22 Dec, 15:18 UTC").
    A value in any other shape is shown as it is."""
    try:
        t = datetime.strptime(str(value).strip(), "%d/%m/%Y, %H:%M:%S")
    except ValueError:
        return f"Data updated {value}", f"Updated {value}"
    return (f"Data updated {t.day} {t:%b %Y, %H:%M} UTC", f"Updated {t.day} {t:%b, %H:%M} UTC")


def data_freshness():
    """'Data updated <time>' (the bar's full line), or None when the app data has no such value."""
    value = _updated()
    return freshness_parts(value)[0] if value else None


# ---- the server pages' drawing (app/core/page_shell.py) ----------------------------------------------------------------
def bar_html(current=None):
    """The labels as HTML for a page the server writes (the same labels, order, links and ids as the Dash bar).
    current: the id of the label to mark (e.g. "nav-fleets")."""
    esc = html_escape
    out = []
    for s in bar_model():
        if "menu" in s:
            out.append(menu_html(s, current))
            continue
        on = s["id"] == current
        out.append(f'<div class="nav-item"><a href="{esc(s["href"])}" class="nav-link st-nav-{esc(s["section"])}'
                   f'{" active" if on else ""}" id="{esc(s["id"])}"{" aria-current=page" if on else ""}>'
                   f'<span class="st-nav-ic" aria-hidden="true"></span><span class="st-nav-label">{esc(s["label"])}'
                   '</span></a></div>')
    return "".join(out)


def menu_html(s, current=None):
    """The Tools menu for a server page: a button that opens a short list (assets/13_topsearch.js opens and closes it)."""
    esc = html_escape
    on = current == s["id"]
    items = "".join(f'<a href="{esc(i["href"])}" class="st-nav-pop-item" id="{esc(i["id"])}">{esc(i["label"])}</a>'
                    for i in s["items"])
    return (f'<div class="nav-item st-nav-menu"><button type="button" class="nav-link st-nav-{esc(s["section"])}'
            f'{" active" if on else ""}" id="{esc(s["id"])}" aria-expanded="false" aria-controls="{esc(s["menu"])}" '
            f'data-st-menu="{esc(s["menu"])}"><span class="st-nav-ic" aria-hidden="true"></span>'
            f'<span class="st-nav-label">{esc(s["label"])}</span><span class="st-nav-caret" aria-hidden="true"></span>'
            f'</button><div class="st-nav-pop" id="{esc(s["menu"])}" hidden>{items}</div></div>')


def freshness_html():
    value = _updated()
    if not value:
        return ""
    full, short = freshness_parts(value)
    word, rest = short.split(" ", 1)
    full, word, rest = html_escape(full), html_escape(word), html_escape(rest)
    return (f'<span class="st-fresh" id="nav-freshness" title="{full}"><span class="st-dot" aria-hidden="true"></span>'
            f'<span class="visually-hidden">{full}</span><span class="st-fresh-full" aria-hidden="true">{full}</span>'
            '<span class="st-fresh-short" aria-hidden="true">'
            f'<span class="st-fresh-word">{word} </span>{rest}</span></span>')


def search_html():
    return (f'<div id="top-search" class="st-topsearch" role="search" data-src="/data/search.json" '
            f'data-placeholder="{html_escape(SEARCH_PLACEHOLDER)}" data-extra="{html_escape(search_extras())}"></div>')


def topbar_html(current=None):
    """The whole bar for a server-written page."""
    return ('<nav class="st-topbar navbar navbar-expand navbar-dark sticky-top">'
            '<div class="st-topbar-inner container-fluid">'
            '<a href="/" class="st-brand navbar-brand nav-link" id="nav-home"><span class="st-mark" aria-hidden="true">'
            '</span>SatTrack</a>' + search_html()
            + '<div class="st-nav navbar-nav">' + bar_html(current) + "</div>" + freshness_html() + "</div></nav>")


# ---- the Dash bar ------------------------------------------------------------------------------------------------------
def _dash_menu(s):
    return html.Div([
        html.Button([html.Span(className="st-nav-ic", **{"aria-hidden": "true"}),
                     html.Span(s["label"], className="st-nav-label"),
                     html.Span(className="st-nav-caret", **{"aria-hidden": "true"})],
                    type="button", id=s["id"], className=f"nav-link st-nav-{s['section']}", n_clicks=0,
                    **{"aria-expanded": "false", "aria-controls": s["menu"], "data-st-menu": s["menu"]}),
        html.Div([dcc.Link(i["label"], href=i["href"], id=i["id"], className="st-nav-pop-item") for i in s["items"]],
                 id=s["menu"], className="st-nav-pop", hidden=True),
    ], className="nav-item st-nav-menu")


def _dash_link(s):
    if "menu" in s:
        return _dash_menu(s)
    extra = {"external_link": True} if s["href"] in SERVER_PAGES else {}
    return dbc.NavItem(dbc.NavLink([html.Span(className="st-nav-ic", **{"aria-hidden": "true"}),
                                    html.Span(s["label"], className="st-nav-label")],
                                   href=s["href"], id=s["id"], className=f"st-nav-{s['section']}", **extra))


def create_navbar():
    """The top bar (dbc.Navbar): brand, search, the five labels and the data's update time."""
    value = _updated()
    status = None
    if value:
        full, short = freshness_parts(value)
        word, rest = short.split(" ", 1)
        status = html.Span([html.Span(className="st-dot", **{"aria-hidden": "true"}),
                            html.Span(full, className="visually-hidden"),   # read once, at every width
                            html.Span(full, className="st-fresh-full", **{"aria-hidden": "true"}),
                            html.Span([html.Span(word + " ", className="st-fresh-word"), rest],
                                      className="st-fresh-short", **{"aria-hidden": "true"})],
                           className="st-fresh", id="nav-freshness", title=full)
    return dbc.Navbar(
        dbc.Container(
            [
                # Brand: a small orbit mark and the name; the way to the home page
                dbc.NavLink([html.Span(className="st-mark", **{"aria-hidden": "true"}), "SatTrack"],
                            href="/", id="nav-home", className="st-brand navbar-brand"),
                # The search box (assets/13_topsearch.js fills it in): satellites, fleets and pages
                html.Div(id="top-search", className="st-topsearch", role="search",
                         **{"data-src": "/data/search.json", "data-placeholder": SEARCH_PLACEHOLDER,
                            "data-extra": search_extras()}),
                # The five labels; on phones a row of tabs along the bottom of the screen (assets/04_shell.css)
                dbc.Nav([_dash_link(s) for s in bar_model()], className="st-nav", navbar=True),
                status,
            ],
            fluid=True,
            className="st-topbar-inner",
        ),
        dark=True,
        expand=True,
        className="st-topbar",
        sticky="top",
    )

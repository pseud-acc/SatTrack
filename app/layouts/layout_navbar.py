#!/usr/bin/env python

"""
The SatTrack top bar (D-044, roadmap 3.12; the minimalist redesign, D-121): one definition, drawn by the Dash pages
(create_navbar) and by the pages the server writes in full (bar_html, used by app/core/page_shell.py).

The owner's picks (minimalist mocks, 23 Dec 2026, round 1 direction B and round 2; first preview, 24 Dec 2026):
- The labels, each opening a page: Tracker, What satellites do (D-144), Fleets (second: min2-fleets=A), Events, History (the Explore pages) and
  Data; and before Data the bar's one menu, Tools ("It should go back to tools > passes (as other tools may pop up)"),
  whose rule is ROADMAP's: a tool takes the visitor's input and works out an answer (Passes over me now). On phones they
  are six tabs along the bottom of the screen, the last of them More, which holds Tools and Data (D-144).
- One search box that finds satellites, fleets and pages (assets/13_topsearch.js), with first suggestions before
  anything is typed (search_extras "suggest"). Below 1024 px it is an icon.
- "Data updated <time>" as a thin line at the right of the bar (min2-stamp=B); the tracker's full screen covers it.
- Site info (Sources, FAQ, About, Privacy, the changelog, report a problem) is in the footer (FOOTER_LINKS).

Where each old menu entry went: docs/decisions/D-121-minimal-top-bar.md (tests/app/test_top_bar.py checks each one).
Ids kept from before: nav-home, nav-viz, nav-fleets, nav-events, nav-tools, nav-data, nav-freshness, top-search. New:
nav-history, nav-tools-menu, nav-tools-passes. Gone with their menus: navbar-toggler, navbar-collapse, nav-explore,
nav-site and every other menu entry's id.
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
    out = [("explore-reentries", "Re-entries", "/explore/reentries")]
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
    """(key, title, href) for Upcoming launches (D-118), always: the page says plainly when the schedule is missing or
    out of date (owner, 24 Dec 2026: Events must never lose its launches)."""
    return [("events-launches", "Upcoming launches", "/events/launches")]


# ---- the one definition of the bar ------------------------------------------------------------------------------------
# (id, label, href, section): section is what app/callbacks/callback_navbar.py section_for returns for the pages under
# the label. /fleets is written by the server, not Dash, so the Dash bar's link to it is a full page load.
SECTIONS = (
    ("nav-viz", "Tracker", "/sat_visualisation", "tracker"),
    ("nav-why", "What satellites do", "/what-satellites-do", "why"),   # D-144: the casual visitor's way in
    ("nav-fleets", "Fleets", "/fleets", "fleets"),
    ("nav-events", "Events", "/events", "events"),
    ("nav-history", "History", "/explore", "history"),
    ("nav-data", "Data", "/data", "data"),
)
SERVER_PAGES = ("/what-satellites-do", "/fleets", "/data", "/radio", "/for")   # labels whose page the server writes in full (a full page load from a Dash page)

# The one menu in the bar (owner, 24 Dec 2026: "It should go back to tools > passes (as other tools may pop up)").
# Its rule, so it is no vague container (docs/ROADMAP.md, Tools): a tool takes the visitor's input (a place, a
# satellite, a date) and works out an answer. Passes now; later height history (7.3), compare and the embed builder
# (7.17). (id, label, href); it sits before Data.
TOOLS = (("nav-tools-passes", "Passes over me", "/passes"),)


def tools():
    """The Tools menu's entries: Passes, then Radio satellites while the data has signals (D-128)."""
    from app.core.radio import links
    try:
        return TOOLS + tuple(links())
    except Exception:   # the bar must render even if the data didn't load
        return TOOLS


TOOLS_MENU = {"id": "nav-tools", "label": "Tools", "section": "tools", "menu": "nav-tools-menu"}

# On a phone Tools and Data share the last of six tabs (owner, 30 Dec 2026; D-144): what they hold is one press away in
# More. From 768 px they are labels of their own and More isn't drawn (assets/04_shell.css).
MORE_MENU = {"id": "nav-etc", "label": "More", "section": "etc", "menu": "nav-etc-menu", "phone": True}


def more_items():
    return [{"id": i.replace("nav-tools", "nav-etc"), "label": label, "href": href} for i, label, href in tools()] + [
        {"id": "nav-etc-data", "label": "Data", "href": "/data"}]


# The footer's links on every page (site info, moved out of the bar): (id, label, href, opens in a new tab)
FOOTER_LINKS = (
    ("foot-sources", "Sources", "/sources", False),
    ("foot-faq", "FAQ", "/faq", False),
    ("foot-for", "Who it’s for", "/for", False),
    ("foot-about", "About", "/about", False),
    ("foot-privacy", "Privacy", "/privacy", False),
    ("foot-data-docs", "Data definitions", DOCS, True),
    ("foot-changelog", "Changelog", CHANGELOG_URL, True),
    ("foot-issues", "Report a problem", f"{REPO}/issues", True),
)


# ---- the labels' short preview menus (owner, 24 Dec 2026) ---------------------------------------------------------------
# "yes, add the short fleets menu to the preview ... Should be similar for other tabs - events should also show preview
# options". The label still opens its page; a small chevron beside it (and hovering, with a mouse) opens a short list of
# its most used pages, ending with "All ... ->" (the label's page). At most PREVIEW_MAX entries, the "All" one included;
# every entry is picked by a rule from the data, never a hand list. Phones: none (the tab opens the page).
PREVIEW_MAX = 6
PREVIEW_FLEETS = 4   # the largest fleets by working satellites, after Space stations


def _item(owner, key, label, href, external=False):
    out = {"id": f"{owner}-pv-{key}", "label": label, "href": href}
    if external:
        out["external"] = True
    return out


def _fleets_preview():
    """Space stations, then the PREVIEW_FLEETS largest constellations and systems by satellites working now (ties by
    name), from the Fleets section's store, else from the fleets the data has."""
    data = get_app_data()["data"]
    stations = (data.get("fleet_stations") or {}).get("href", "/sat_visualisation?stations=1")
    out = [_item("nav-fleets", "stations", "Space stations", stations)]
    store = data.get("fleet_pages")
    if store is not None:
        top = sorted(store.fleets, key=lambda f: (-f.working_now, f.name.lower()))[:PREVIEW_FLEETS]
        out += [_item("nav-fleets", f.slug, f.name, f"/fleets/{f.slug}") for f in top]
    else:
        flat = [f for g in data.get("fleets") or [] for f in g["fleets"]]
        top = sorted(flat, key=lambda f: (-f["working"], f["name"].lower()))[:PREVIEW_FLEETS]
        out += [_item("nav-fleets", f["href"].rstrip("/").rsplit("/", 1)[-1], f["name"], f["href"]) for f in top]
    return out


def _events_preview():
    """The Events page's rows in its order: Upcoming launches, Coming down soon (else Re-entries), Re-entered objects,
    Close passes and Orbit changes, those the data has."""
    events = events_links()
    down = [e for e in events if e[0] == "events-soon"] or events[:1]
    history = [e for e in events if e[1] == "Re-entered objects" and e not in down
               and get_app_data()["data"].get("reentry_totals")]   # as the page's row: only with GCAT's totals
    picks = launch_links() + down + history + close_pass_links() + orbit_change_links()
    # Re-entries in numbers has a row on the page too but not here: the menu holds PREVIEW_MAX entries with "All
    # events", and the page (one click on that) lists every row
    return [_item("nav-events", key.replace("events-", "").replace("explore-", ""), title, href)
            for key, title, href in picks]


def _history_preview():
    """Re-entries in numbers first (moved to History, owner 24 Dec 2026), then History's views in their own order,
    leaving out the summary (the label's page), the views of fleets (constellations and systems: under Fleets) and
    Countries, so Space junk fits in PREVIEW_MAX (owner, 24 Dec 2026: "would prefer that space junk takes the place of
    countries - it's a key aspect of the app"). The History page lists them all."""
    skip = {"summary", "constellations", "systems", "countries"}
    views = [(k, "Re-entries in numbers" if k == "reentries" else t, h) for k, t, h, _ in explore_links() if k not in skip]
    views.sort(key=lambda v: v[0] != "reentries")   # stable: the rest keep their order
    return [_item("nav-history", key, title, href) for key, title, href in views]


def data_links():
    """The Data menu, its one definition (owner, 24 Dec 2026: "limit to sources, dictionary and datasets - everything
    else can be options once clicked through"): Datasets (the label's page, /data), Data dictionary and Sources. The
    datasets, the API and how to cite are reached from the Data pages' side list. No "All ..." entry is added."""
    return [_item("nav-data", "datasets", "Datasets", "/data"),
            _item("nav-data", "dictionary", "Data dictionary", "/data/dictionary"),
            _item("nav-data", "sources", "Sources", "/sources")]


def _uses_preview():
    """The six uses, those the data has satellites for (app/core/satellite_uses.py): the whole of the label's page, so no
    "All ..." entry follows them."""
    from app.core.satellite_uses import items
    return [_item("nav-why", href.rsplit("/", 1)[-1], title, href) for _, title, href in items()]


PREVIEWS = {"nav-why": (_uses_preview, None), "nav-fleets": (_fleets_preview, "All fleets"), "nav-events": (_events_preview, "All events"),
            "nav-history": (_history_preview, "All of History"), "nav-data": (data_links, None)}   # Data: data_links() alone


def preview_items(label_id, href):
    """The label's preview entries, at most PREVIEW_MAX with its "All ... ->" last; [] when it has none."""
    make, all_label = PREVIEWS.get(label_id, (None, None))
    if make is None:
        return []
    try:
        items = make()[:PREVIEW_MAX - (1 if all_label else 0)]
    except Exception:   # the bar must render even if the data didn't load
        items = []
    return items + ([_item(label_id, "all", all_label, href)] if all_label else [])


def bar_model():
    """The bar's labels in order: [{"id", "label", "href", "section"}] (with "preview": the menu's id and "items" for
    the labels that have a preview menu), and the Tools menu before Data as {"id", "label", "section", "menu",
    "items": [{"id", "label", "href"}]}."""
    out = []
    for i, label, href, section in SECTIONS:
        s = {"id": i, "label": label, "href": href, "section": section}
        items = preview_items(i, href)
        if items:
            s.update(preview=f"{i}-menu", more=f"{i}-more", items=items)
        out.append(s)
    menu = dict(TOOLS_MENU, items=[{"id": i, "label": label, "href": href} for i, label, href in tools()])
    return out[:-1] + [menu] + out[-1:] + [dict(MORE_MENU, items=more_items())]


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
    from app.core.satellite_uses import KEYS, NAME, ROUTE, items
    from app.core.who_its_for import search_entries
    words = dict(zip(KEYS, ("gps galileo glonass beidou navigation satnav phone", "weather forecast meteosat goes storms", "calls internet television tv starlink phone",
                            "earth observation pictures landsat sentinel imaging land", "telescopes science hubble chandra astronomy", "space stations astronauts crew people")))
    uses = items()
    pages = [("Tracker", "/sat_visualisation", "globe map live satellites"),
             *([(NAME, ROUTE, "what are satellites for uses purpose")] if uses else []),
             *[(f"{title}: what satellites do", href, words[key]) for key, title, href in uses],
             ("Fleets", "/fleets", "constellations satellite systems operators"),
             ("Events", "/events", "all events")]
    events = events_links()
    pages += [("Re-entries in numbers" if len(events) > 1 else title, href, "re-entries reentries")
              for _, title, href in events[:1]]
    pages += [(title, href, "re-entries reentries events") for _, title, href in events[1:]]
    pages += [(title, href, "events conjunctions") for _, title, href in close_pass_links() + orbit_change_links()]
    pages += [(title, href, "launches rockets coming up schedule") for _, title, href in launch_links()]
    held = get_app_data()["data"]   # the other Launches pages (D-143), when past launches are published
    pages += [(title, href, words) for title, href, words, key in (
        ("Every launch since 1957", "/events/launches/every", "launches rockets history past find a launch who launched the most", "launch_history"),
        ("Rockets and failures", "/events/launches/rockets", "launches most reliable rocket failed exploded", "launch_records")) if held.get(key) is not None]
    pages.append(("Passes over me", "/passes", "tools passes over you when can i see the iss tonight sky"))
    pages += [(title, href, "tools amateur ham radio frequencies doppler transponder repeater scanner")
              for _, title, href in tools()[len(TOOLS):]]
    pages += [("History" if key == "summary" else f"{title} in History", href, "explore history summary catalogue")
              for key, title, href, _ in explore_links() if key != "reentries"]
    pages += [("Data: sources and credits", "/sources", "data sources credits citation"),
              ("Data definitions", DOCS, "columns documentation dictionary"),
              ("FAQ", "/faq", "questions help"), ("About", "/about", "who made sattrack contact"),
              *search_entries(),
              ("Privacy", "/privacy", "cookies tracking analytics personal data location"),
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
def _where(s):
    """The class of a label drawn at some widths only: Tools and Data give way to More on a phone."""
    return " st-nav-narrow" if s.get("phone") else " st-nav-wide" if s["id"] in ("nav-tools", "nav-data") else ""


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
        link = (f'<a href="{esc(s["href"])}" class="nav-link st-nav-{esc(s["section"])}'
                f'{" active" if on else ""}" id="{esc(s["id"])}"{" aria-current=page" if on else ""}>'
                f'<span class="st-nav-ic" aria-hidden="true"></span><span class="st-nav-label">{esc(s["label"])}'
                '</span></a>')
        if "preview" in s:
            out.append(f'<div class="nav-item st-nav-menu st-nav-pv{_where(s)}">{link}{_more_html(s)}{_pop_html(s)}</div>')
        else:
            out.append(f'<div class="nav-item">{link}</div>')
    return "".join(out)


def _is_all(item):
    """Whether an entry is set apart under a line with an arrow: a menu's "All ...", and Sources at the end of Data's."""
    return item["id"].endswith("-pv-all") or item["id"] == "nav-data-pv-sources"


def _item_html(i, all_=False):
    esc = html_escape
    ext = ' target="_blank" rel="noopener"' if i.get("external") else ""
    text = esc(i["label"]) + (' <span aria-hidden="true">&rarr;</span>' if all_ else "")
    return (f'<a href="{esc(i["href"])}" class="st-nav-pop-item{" st-nav-pop-all" if all_ else ""}" '
            f'id="{esc(i["id"])}"{ext}>{text}</a>')


def _pop_html(s):
    items = s["items"]
    return (f'<div class="st-nav-pop st-nav-pop-pv" id="{html_escape(s["preview"])}" hidden>'
            + "".join(_item_html(i, _is_all(i)) for i in items) + "</div>")


def _more_html(s):
    esc = html_escape
    return (f'<button type="button" class="st-nav-more" id="{esc(s["more"])}" aria-expanded="false" '
            f'aria-controls="{esc(s["preview"])}" data-st-menu="{esc(s["preview"])}" '
            f'aria-label="More in {esc(s["label"])}"><span class="st-nav-caret" aria-hidden="true"></span></button>')


def menu_html(s, current=None):
    """The Tools menu for a server page: a button that opens a short list (assets/13_topsearch.js opens and closes it)."""
    esc = html_escape
    on = current == s["id"] or (s["id"] == MORE_MENU["id"] and current in ("nav-tools", "nav-data"))
    items = "".join(f'<a href="{esc(i["href"])}" class="st-nav-pop-item" id="{esc(i["id"])}">{esc(i["label"])}</a>'
                    for i in s["items"])
    return (f'<div class="nav-item st-nav-menu{_where(s)}"><button type="button" class="nav-link st-nav-{esc(s["section"])}'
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
    day, comma, clock = rest.partition(", ")
    full, word, day, clock = html_escape(full), html_escape(word), html_escape(day), html_escape(comma + clock)
    return (f'<span class="st-fresh" id="nav-freshness" title="{full}"><span class="st-dot" aria-hidden="true"></span>'
            f'<span class="visually-hidden">{full}</span><span class="st-fresh-full" aria-hidden="true">{full}</span>'
            '<span class="st-fresh-short" aria-hidden="true">'
            f'<span class="st-fresh-word">{word} </span>{day}<span class="st-fresh-clock">{clock}</span></span></span>')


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
        html.Div([_dash_item(i) for i in s["items"]],
                 id=s["menu"], className="st-nav-pop", hidden=True),
    ], className="nav-item st-nav-menu" + _where(s))


def _dash_item(i, all_=False):
    """A preview entry: a Dash link for a Dash page, a full page load for a server page or a link with a query (the
    tracker reads its query on load), a new tab for the data definitions."""
    text = [i["label"], html.Span(" \u2192", **{"aria-hidden": "true"})] if all_ else i["label"]
    cls = "st-nav-pop-item" + (" st-nav-pop-all" if all_ else "")
    if i.get("external"):
        return html.A(text, href=i["href"], id=i["id"], className=cls, target="_blank", rel="noopener")
    if "?" in i["href"] or any(i["href"].startswith(p) for p in SERVER_PAGES):
        return html.A(text, href=i["href"], id=i["id"], className=cls)
    return dcc.Link(text, href=i["href"], id=i["id"], className=cls)


def _dash_link(s):
    if "menu" in s:
        return _dash_menu(s)
    extra = {"external_link": True} if s["href"] in SERVER_PAGES else {}
    link = dbc.NavLink([html.Span(className="st-nav-ic", **{"aria-hidden": "true"}),
                        html.Span(s["label"], className="st-nav-label")],
                       href=s["href"], id=s["id"], className=f"st-nav-{s['section']}", **extra)
    if "preview" not in s:
        return dbc.NavItem(link)
    items = s["items"]
    return html.Div([
        link,
        html.Button(html.Span(className="st-nav-caret", **{"aria-hidden": "true"}), type="button", id=s["more"],
                    className="st-nav-more", n_clicks=0,
                    **{"aria-expanded": "false", "aria-controls": s["preview"], "data-st-menu": s["preview"],
                       "aria-label": f"More in {s['label']}"}),
        html.Div([_dash_item(i, _is_all(i)) for i in items], id=s["preview"],
                 className="st-nav-pop st-nav-pop-pv", hidden=True),
    ], className="nav-item st-nav-menu st-nav-pv" + _where(s))


def create_navbar():
    """The top bar (dbc.Navbar): brand, search, the five labels and the data's update time."""
    value = _updated()
    status = None
    if value:
        full, short = freshness_parts(value)
        word, rest = short.split(" ", 1)
        day, comma, clock = rest.partition(", ")
        status = html.Span([html.Span(className="st-dot", **{"aria-hidden": "true"}),
                            html.Span(full, className="visually-hidden"),   # read once, at every width
                            html.Span(full, className="st-fresh-full", **{"aria-hidden": "true"}),
                            html.Span([html.Span(word + " ", className="st-fresh-word"), day,
                                       html.Span(comma + clock, className="st-fresh-clock")],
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

#!/usr/bin/env python

"""
The SatTrack top bar (D-044, roadmap 3.12; the minimalist redesign, D-121; the menu by topic, D-147): one definition,
drawn by the Dash pages (create_navbar) and by the pages the server writes in full (bar_html, used by
app/core/page_shell.py). app/core/page_intro.py reads the same definition for the list of pages shown before any script
runs, /llms.txt and the sitemap.

The owner's picks (menu mock-ups, 31 Dec 2026: "menu A, by topic"):
- Seven labels, each opening a page, in this order: Tracker, Passes, Launches, In orbit, Re-entries, What satellites do
  and Data. Passes is a label of its own; Fleets sits under In orbit; the Events page is retired.
- Tracker opens what to watch (D-154), and its list has two steps: what satellites are for, then the fleets and satellites the tracker can show.
- Each label has a short list of its pages (a small arrow beside it, or hovering with a mouse). No list
  holds more than PREVIEW_MAX entries: Launches and Re-entries list their subject's tabs (app/core/topic_tabs.py), In
  orbit lists what joined it and ends with "All in orbit", whose page has a row for every page under the label.
- Below 1024 px What satellites do folds into More, the last entry, so no name is cut, wrapped or shrunk: from 768 px
  six labels and More in the bar. On phones Data folds into it too: five tabs and More along the bottom of the screen
  (no tab for What satellites do: owner, 31 Dec 2026).
- One search box that finds satellites, fleets and pages (assets/13_topsearch.js). Below 1024 px it is an icon.
- "Data updated <time>" as a thin line at the right of the bar; the tracker's full screen covers it.
- Site info (Sources, FAQ, About, Privacy, the changelog, report a problem) is in the footer (FOOTER_LINKS).

Ids: nav-home, nav-viz, nav-passes, nav-launches, nav-orbit, nav-reentries, nav-why, nav-data, nav-etc (More),
nav-freshness, top-search. Gone with the menu by section: nav-fleets, nav-events, nav-history, nav-tools.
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
    out = [("explore-reentries", "Re-entries", "/re-entries/numbers")]
    if data.get("forecasts") is not None:
        out += [("events-soon", "Coming down soon", "/re-entries/soon"),
                ("events-history", "Re-entered objects", "/re-entries/past")]
    return out


def close_pass_links():
    """(key, title, href) for Close passes, when the data in use has close passes (design round 19)."""
    if "close-passes" not in get_app_data()["data"].get("explore_html", {}):
        return []
    return [("events-close-passes", "Close passes", "/in-orbit/close-passes")]


def orbit_change_links():
    """(key, title, href) for Orbit changes, when its pages exist (held back until SATTRACK_ORBIT_CHANGES=1)."""
    if "orbit-changes" not in get_app_data()["data"].get("explore_html", {}):
        return []
    return [("events-orbit-changes", "Orbit changes", "/in-orbit/orbit-changes")]


def launch_links():
    """(key, title, href) for Upcoming launches (D-118), always: the page says plainly when the schedule is missing or
    out of date (owner, 24 Dec 2026: Events must never lose its launches)."""
    return [("events-launches", "Upcoming launches", "/launches/upcoming")]


# ---- the one definition of the bar ------------------------------------------------------------------------------------
# (id, label, href, section): section is what app/callbacks/callback_navbar.py section_for returns for the pages under
# the label. A page the server writes (SERVER_PAGES) is a full page load from a Dash page.
SECTIONS = (
    ("nav-viz", "Tracker", "/tracker", "tracker"),   # D-154: what to watch; the tracker itself is /sat_visualisation, first in the list
    ("nav-passes", "Passes", "/passes", "passes"),
    ("nav-launches", "Launches", "/launches", "launches"),
    ("nav-orbit", "In orbit", "/in-orbit", "orbit"),
    ("nav-reentries", "Re-entries", "/re-entries", "reentries"),
    ("nav-why", "What satellites do", "/what-satellites-do", "why"),   # D-144: the casual visitor's way in
    ("nav-data", "Data", "/data", "data"),
)
SERVER_PAGES = ("/what-satellites-do", "/fleets", "/data", "/radio", "/for")   # pages the server writes in full (a full page load from a Dash page)
SERVER_PAGE = ("/launches", "/re-entries", "/in-orbit", "/tracker")   # ... and one whose own pages (/launches/...) are Dash's: this address alone

# Below 1024 px the longest label gives way to More, which lists it (D-147): the seven names don't fit beside the brand,
# the search icon and the update time, and a name is never cut, wrapped or made smaller. On a phone, where a sixth tab
# is all there is room for, Data folds into More as well. More also has Radio satellites, as it did while phones had no lists.
FOLDED = {"why": "tablet", "data": "phone"}   # section: the widest kind of screen on which More stands in for its label
MORE_MENU = {"id": "nav-etc", "label": "More", "section": "etc", "menu": "nav-etc-menu", "phone": True}

PASSES = (("passes", "Passes over me", "/passes"),)


def pass_links():
    """(key, label, href) under Passes: Passes over me, then Radio satellites while the data has signals (D-128)."""
    from app.core.radio import links
    try:
        return PASSES + tuple(links())
    except Exception:   # the bar must render even if the data didn't load
        return PASSES


def more_items():
    folded = [{"id": f"nav-etc-{section}", "label": label, "href": href, **({"phone": True} if FOLDED[section] == "phone" else {})}
              for _, label, href, section in SECTIONS if section in FOLDED]
    radio = [{"id": f"nav-etc-{key}", "label": label, "href": href} for key, label, href in pass_links()[len(PASSES):]]
    return folded[:1] + radio + folded[1:]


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


# ---- the labels' short lists (owner, 24 Dec 2026; by topic since D-147) -------------------------------------------------
# The label still opens its page; a small chevron beside it (and hovering, with a mouse) opens a short list of its
# pages. At most PREVIEW_MAX entries, an "All ..." entry included (owner, 31 Dec 2026: no list longer than six), except
# In orbit's, which holds every place under it in two groups (D-153). On a phone the tab itself opens the list, and its
# last entry (Passes' first) is the label's own page (D-153; assets/13_topsearch.js). Without scripts a label opens its page.
PREVIEW_MAX = 6


def _item(owner, key, label, href, external=False):
    out = {"id": f"{owner}-pv-{key}", "label": label, "href": href}
    if external:
        out["external"] = True
    return out


def _passes_preview():
    return [_item("nav-passes", key, label, href) for key, label, href in pass_links()]


def _tabs(owner, subject):
    """A subject's own row of tabs (app/core/topic_tabs.py), so the list and the row can't differ."""
    from app.core.topic_tabs import SUBJECTS
    return [_item(owner, key, label, href) for key, label, href in SUBJECTS[subject][1]]


def _launches_preview():
    return _tabs("nav-launches", "launches")


def _reentries_preview():
    """The three re-entry pages, while the data has re-entries and their forecasts (D-077); else the label alone."""
    return _tabs("nav-reentries", "reentries") if len(events_links()) > 1 else []


def stations_href():
    return (get_app_data()["data"].get("fleet_stations") or {}).get("href", "/sat_visualisation?stations=1")


def _orbit_groups():
    """[(heading, entries)]: Explore and The numbers, as the In orbit page has them (app/core/in_orbit_entry.py groups,
    the one definition); "All in orbit", the page itself, follows."""
    from app.core.in_orbit_entry import groups
    return [(name, [_item("nav-orbit", key, label, href) for key, label, href in places]) for _, name, places in groups()]


def _orbit_preview():
    return [item for _, items in _orbit_groups() for item in items]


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


def _tracker_steps():
    """Tracker's list, in two steps (D-154; app/core/tracker_entry.py): {"first": entry, "groups": [(key, name, entries)], "last": entries}."""
    from app.core.tracker_entry import menu
    def item(x, group=""):
        return {**_item("nav-viz", f"{group}{x['key']}", x["label"], x["href"]), "count": x["count"]}
    m = menu()
    return {"first": item(m["first"]), "groups": [(key, name, [item(x, f"{key}-") for x in found]) for key, name, found in m["groups"]],
            "last": [item(x) for x in m["last"]]}


PREVIEWS = {"nav-passes": (_passes_preview, None), "nav-launches": (_launches_preview, "All launches"), "nav-orbit": (_orbit_preview, "All in orbit"),
            "nav-reentries": (_reentries_preview, "All re-entries"), "nav-why": (_uses_preview, None), "nav-data": (data_links, None)}


def preview_items(label_id, href):
    """The label's entries, at most PREVIEW_MAX (In orbit: all of them) with its "All ... ->" last; [] when it has none."""
    make, all_label = PREVIEWS.get(label_id, (None, None))
    if make is None:
        return []
    try:
        items = make() if label_id == "nav-orbit" else make()[:PREVIEW_MAX - (1 if all_label else 0)]
    except Exception:   # the bar must render even if the data didn't load
        items = []
    if len(items) < 2 and not all_label or not items and label_id != "nav-orbit":
        return []   # one entry would only repeat the label (In orbit's page is always there, with rows of its own)
    return items + ([_item(label_id, "all", all_label, href)] if all_label else [])


def bar_model():
    """The bar's labels in order: [{"id", "label", "href", "section"}] (with "preview": the list's id, and "items", for
    the labels that have a list; "groups", the same entries under two headings, for In orbit; "steps", in two steps, for Tracker), then More as {"id", "label", "section", "menu", "phone", "items": [{"id", "label",
    "href"}]}, drawn below 1024 px only."""
    out = []
    for i, label, href, section in SECTIONS:
        s = {"id": i, "label": label, "href": href, "section": section}
        if i == "nav-viz":
            steps = _tracker_steps()
            s.update(preview=f"{i}-menu", more=f"{i}-more", steps=steps,
                     items=[steps["first"]] + [x for _, _, found in steps["groups"] for x in found] + steps["last"])
            out.append(s)
            continue
        items = preview_items(i, href)
        if items:
            s.update(preview=f"{i}-menu", more=f"{i}-more", items=items)
            if i == "nav-orbit" and len(items) > 1:
                s["groups"] = [(name, entries) for name, entries in _orbit_groups() if entries]
        out.append(s)
    return out + [dict(MORE_MENU, items=more_items())]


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
    pages = [("Full tracker", "/sat_visualisation", "globe map live satellites filter"),
             ("Tracker: what to watch", "/tracker", "follow a satellite live space station hubble starlink gps start"),
             *([(NAME, ROUTE, "what are satellites for uses purpose")] if uses else []),
             *[(f"{title}: what satellites do", href, words[key]) for key, title, href in uses],
             ("Fleets", "/fleets", "constellations satellite systems operators")]
    events = events_links()
    pages += [("Re-entries in numbers" if len(events) > 1 else title, href, "re-entries reentries")
              for _, title, href in events[:1]]
    pages += [(title, href, "re-entries reentries events") for _, title, href in events[1:]]
    pages += [(title, href, "events conjunctions") for _, title, href in close_pass_links() + orbit_change_links()]
    pages += [("Re-entries", "/re-entries", "reentries falling back to earth decay what is coming down")]
    pages += [("Launches", "/launches", "rockets launch schedule history")]
    pages += [(title, href, "launches rockets coming up schedule") for _, title, href in launch_links()]
    held = get_app_data()["data"]   # the other Launches pages (D-143), when past launches are published
    pages += [(title, href, words) for title, href, words, key in (
        ("Every launch since 1957", "/launches/every", "launches rockets history past find a launch who launched the most", "launch_history"),
        ("Rockets and failures", "/launches/rockets", "launches most reliable rocket failed exploded", "launch_records")) if held.get(key) is not None]
    pages.append(("Passes over me", "/passes", "tools passes over you when can i see the iss tonight sky"))
    pages += [(title, href, "tools amateur ham radio frequencies doppler transponder repeater scanner")
              for _, title, href in pass_links()[len(PASSES):]]
    pages.append(("In orbit", "/in-orbit", "explore summary catalogue live globe everything circling earth"))
    pages += [("What launches left in orbit" if key == "launches" else f"In orbit: {title}", href, "history chart since 1957 how orbit filled up year by year totals" if key == "growth" else "explore history summary catalogue in orbit")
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
    """The class of a label drawn at some widths only (assets/04_shell.css): More below 1024 px, a FOLDED label from
    1024 px (st-nav-wide) or from 768 px (st-nav-mid)."""
    return " st-nav-narrow" if s.get("phone") else {"tablet": " st-nav-wide", "phone": " st-nav-mid", None: ""}[FOLDED.get(s["section"])]


def _more_state(current_section):
    """More's classes for the page shown: lit where it stands in for the page's label."""
    return {"tablet": " active", "phone": " st-on-phone", None: ""}[FOLDED.get(current_section)]


def bar_html(current=None):
    """The labels as HTML for a page the server writes (the same labels, order, links and ids as the Dash bar).
    current: the id of the label to mark (e.g. "nav-orbit")."""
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
            out.append(f'<div class="nav-item{_where(s)}">{link}</div>')
    return "".join(out)


def _is_all(item):
    """Whether an entry is set apart under a line with an arrow: a menu's "All ...", and Sources at the end of Data's."""
    return item["id"].endswith("-pv-all") or item["id"] == "nav-data-pv-sources"


def _item_html(i, all_=False):
    esc = html_escape
    ext = ' target="_blank" rel="noopener"' if i.get("external") else ""
    text = esc(i["label"]) + (' <span aria-hidden="true">&rarr;</span>' if all_ else "") + (f'<span class="st-nav-n">{i["count"]:,}</span>' if i.get("count") else "")
    return (f'<a href="{esc(i["href"])}" class="st-nav-pop-item{" st-nav-pop-all" if all_ else ""}" '
            f'id="{esc(i["id"])}"{ext}>{text}</a>')


def _steps_html(s):
    """The two steps (D-154): the groups as buttons, and each group's entries, which assets/13_topsearch.js shows one at a
    time beside them, or in their place on a phone."""
    esc, m, own = html_escape, s["steps"], s["id"]
    steps = "".join(f'<button type="button" class="st-nav-pop-item st-nav-step" id="{own}-step-{key}" aria-expanded="false" aria-controls="{own}-sub-{key}">{esc(name)}</button>'
                    for key, name, _ in m["groups"])
    subs = "".join(f'<div class="st-nav-sub" id="{own}-sub-{key}" role="group" aria-label="{esc(name)}" hidden><button type="button" class="st-nav-pop-item st-nav-back" id="{own}-back-{key}">'
                   f'<span aria-hidden="true">&larr;&nbsp;</span>All groups</button><p aria-hidden="true">{esc(name)}</p>{"".join(map(_item_html, found))}</div>' for key, name, found in m["groups"])
    return (f'<div class="st-nav-pop st-nav-pop-pv st-nav-pop-two" id="{esc(s["preview"])}" hidden>{_item_html(m["first"])}'
            + (f'<div class="st-nav-two"><div class="st-nav-steps">{steps}</div><div class="st-nav-subs">{subs}</div></div>' if steps else "")
            + "".join(_item_html(i, _is_all(i)) for i in m["last"]) + "</div>")


def _pop_html(s):
    if "steps" in s:
        return _steps_html(s)
    esc, cols, items = html_escape, "", s["items"]
    if "groups" in s:
        cols = '<div class="st-nav-pop-cols">' + "".join(
            f'<div role="group" aria-label="{esc(name)}"><p aria-hidden="true">{esc(name)}</p>{"".join(map(_item_html, entries))}</div>' for name, entries in s["groups"]) + "</div>"
        items = items[-1:]
    return (f'<div class="st-nav-pop st-nav-pop-pv" id="{esc(s["preview"])}" hidden>{cols}'
            + "".join(_item_html(i, _is_all(i)) for i in items) + "</div>")


def _more_html(s):
    esc = html_escape
    return (f'<button type="button" class="st-nav-more" id="{esc(s["more"])}" aria-expanded="false" '
            f'aria-controls="{esc(s["preview"])}" data-st-menu="{esc(s["preview"])}" '
            f'aria-label="More in {esc(s["label"])}"><span class="st-nav-caret" aria-hidden="true"></span></button>')


def menu_html(s, current=None):
    """More for a server page: a button that opens a short list (assets/13_topsearch.js opens and closes it)."""
    esc = html_escape
    state = _more_state(next((section for i, _, _, section in SECTIONS if i == current), None))
    items = "".join(f'<a href="{esc(i["href"])}" class="st-nav-pop-item{" st-nav-pop-phone" if i.get("phone") else ""}" id="{esc(i["id"])}">{esc(i["label"])}</a>'
                    for i in s["items"])
    return (f'<div class="nav-item st-nav-menu{_where(s)}"><button type="button" class="nav-link st-nav-{esc(s["section"])}'
            f'{state}" id="{esc(s["id"])}" aria-expanded="false" aria-controls="{esc(s["menu"])}" '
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
    if i.get("count"):
        text = [i["label"], html.Span(f"{i['count']:,}", className="st-nav-n")]
    cls = "st-nav-pop-item" + (" st-nav-pop-all" if all_ else "") + (" st-nav-pop-phone" if i.get("phone") else "")
    if i.get("external"):
        return html.A(text, href=i["href"], id=i["id"], className=cls, target="_blank", rel="noopener")
    if "#" in i["href"] or "?" in i["href"] or i["href"] in SERVER_PAGE or any(i["href"].startswith(p) for p in SERVER_PAGES):
        return html.A(text, href=i["href"], id=i["id"], className=cls)
    return dcc.Link(text, href=i["href"], id=i["id"], className=cls)


def _dash_link(s):
    if "menu" in s:
        return _dash_menu(s)
    extra = {"external_link": True} if s["href"] in SERVER_PAGES + SERVER_PAGE else {}
    link = dbc.NavLink([html.Span(className="st-nav-ic", **{"aria-hidden": "true"}),
                        html.Span(s["label"], className="st-nav-label")],
                       href=s["href"], id=s["id"], className=f"st-nav-{s['section']}", **extra)
    if "preview" not in s:
        return dbc.NavItem(link, className=_where(s).strip() or None)
    items, cols, kind = s["items"], [], ""
    if "steps" in s:
        kind, m = " st-nav-pop-two", s["steps"]
        steps = [html.Button(name, type="button", id=f"{s['id']}-step-{key}", className="st-nav-pop-item st-nav-step",
                             **{"aria-expanded": "false", "aria-controls": f"{s['id']}-sub-{key}"}) for key, name, _ in m["groups"]]
        subs = [html.Div([html.Button([html.Span("\u2190\u00a0", **{"aria-hidden": "true"}), "All groups"], type="button", id=f"{s['id']}-back-{key}", className="st-nav-pop-item st-nav-back"),
                          html.P(name, **{"aria-hidden": "true"}), *map(_dash_item, found)],
                         id=f"{s['id']}-sub-{key}", className="st-nav-sub", role="group", hidden=True, **{"aria-label": name}) for key, name, found in m["groups"]]
        cols = [_dash_item(m["first"])] + ([html.Div([html.Div(steps, className="st-nav-steps"), html.Div(subs, className="st-nav-subs")], className="st-nav-two")] if steps else [])
        items = m["last"]
    if "groups" in s:
        cols = [html.Div([html.Div([html.P(name, **{"aria-hidden": "true"}), *map(_dash_item, entries)], role="group", **{"aria-label": name})
                          for name, entries in s["groups"]], className="st-nav-pop-cols")]
        items = items[-1:]
    return html.Div([
        link,
        html.Button(html.Span(className="st-nav-caret", **{"aria-hidden": "true"}), type="button", id=s["more"],
                    className="st-nav-more", n_clicks=0,
                    **{"aria-expanded": "false", "aria-controls": s["preview"], "data-st-menu": s["preview"],
                       "aria-label": f"More in {s['label']}"}),
        html.Div(cols + [_dash_item(i, _is_all(i)) for i in items], id=s["preview"],
                 className="st-nav-pop st-nav-pop-pv" + kind, hidden=True),
    ], className="nav-item st-nav-menu st-nav-pv" + _where(s))


def create_navbar():
    """The top bar (dbc.Navbar): brand, search, the labels and the data's update time."""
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
                # The labels; on phones a row of tabs along the bottom of the screen (assets/04_shell.css)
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

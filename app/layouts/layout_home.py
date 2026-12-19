# layout_home.py
"""
The home page: the front-page refresh, the owner's pick B · Balanced with the split hero L1 (17 Dec 2026, design
options page rounds 1 and 2; D-103). Replaces the minimal page of D-059 (29 Nov 2026).

- Split hero: the headline, one line on what SatTrack is (its figures read from the data), a satellite search, the
  tracker button, a way into today's events and quick links; on the right the live globe: the tracker's Earth and the
  objects the tracker opens with, where they are now (static/viewer/home_globe.js, loaded by assets/14_home.js). On a
  phone the globe sits on top, smaller.
- "Right now": one card per Events feature whose data and page the app has (app/core/home_now.py): a date, one big
  figure, a plain headline, a link, and the source and method one tap away. No card is drawn for a feature the app
  can't show, so no figure is made up and no link leads nowhere.
- "Four ways in": the menu's own doors (Tracker, Events, Explore, Tools); then one band for curious visitors and one
  for analysts; then the sources and credits line (CLAUDE.md "Security and data").
No figure on this page is typed in.
"""
import json

from dash import html, dcc

from app.core.state import get_app_data

TRACKER = "/sat_visualisation"
QUICK_SATS = ((25544, "ISS", "stations"), (20580, "Hubble", "science"), (48274, "Tiangong", "module"))
QUICK_GROUPS = (("constellation", "Starlink", "constellation"),)   # (filter, name, icon)
TAGLINE = "See what’s up there, and what it’s doing."


def n(value):
    return f"{int(value):,}"


def quick_links(summary):
    """The hero's "Jump to" row: well-known objects and groups, each an icon and its name, each only if the data holds
    it, so none can lead nowhere. Objects open the tracker with the object selected (D-024); a group opens it filtered.
    A labelled row with icons, not loose pills (owner's pick Q3, 18 Dec 2026)."""
    def chip(label, href, icon):
        return html.A([html.Span(className=f"st-fp-qic st-fp-pic-{icon}", **{"aria-hidden": "true"}), label],
                      href=href, className="st-fp-chip")
    present = {o["satcat_id"] for o in summary.get("well_known", [])}
    chips = [chip(label, f"{TRACKER}#v=1&sat={sid}", icon) for sid, label, icon in QUICK_SATS if sid in present]
    views = summary.get("views", {})
    for key, name, icon in QUICK_GROUPS:
        names = {e["name"] for e in views.get(key + "s", {}).get("entries", [])}
        if name in names:
            chips.append(chip(name, f"{TRACKER}?{key}={name}", icon))
    return chips


def lede(totals):
    """One sentence on what SatTrack is, from the data's own counts, each figure bold with its noun (owner, 18 Dec
    2026, hero text option 4)."""
    return [html.Strong(f"{n(totals['tracked'])} objects"), " in Earth orbit, ", html.Strong(n(totals['working'])),
            " of them ", html.Strong("working satellites"), ", followed live on one globe."]


def globe(totals):
    """The hero's live globe (no visible caption: owner, 17 Dec 2026), or a plain link when the viewer files aren't
    there (D-080). The whole globe opens the
    tracker: it takes no wheel, drag or pinch, so it never traps the page's scrolling, and it carries no controls."""
    from app.core.viewer import home_globe_config, viewer_state
    state = viewer_state()
    if not state["available"]:
        return html.Div([html.A("Open the tracker to see every object on the globe.", href=TRACKER,
                                className="st-fp-globe st-fp-globe-off", id="home-globe")], className="st-fp-visual")
    from app.core import filter_spec
    from app.helper.helper__app_data import sidebar_filter_spec
    from app.helper.helper__filter_display import default_controls
    from app.core.home_now import HOME_ORBITS
    # the tracker's opening objects (D-049), in low Earth orbit and the geosynchronous belt only (D-103)
    spec = filter_spec.validate(sidebar_filter_spec(**{**default_controls(), "orbit": list(HOME_ORBITS)}))
    config = home_globe_config(state["manifest"], spec)
    return html.Div([
        html.A([html.Div(className="st-fp-canvas"),
                html.P("Your browser can't draw the 3D globe. The tracker's list works without it.",
                       className="st-fp-globe-msg", hidden=True)],
               href=TRACKER, className="st-fp-globe", id="home-globe",
               **{"aria-label": "Live globe of the working satellites in low Earth orbit and the geosynchronous belt, "
                                "where they are now. Opens the tracker.", "data-config": json.dumps(config, sort_keys=True)}),
    ], className="st-fp-visual")


def hero(data, events_href):
    summary = data["summary"]
    t = summary["totals"]
    chips = quick_links(summary)
    return html.Section([
        html.Div([
            html.H1(TAGLINE, id="home-title"),
            html.P(lede(t), className="st-fp-lede", id="home-lede"),
            html.Div(id="home-search", className="st-topsearch st-homesearch",
                     **{"data-src": "/data/search.json", "data-placeholder": "Search satellites by name or number"}),
            html.Div([
                html.A("Open the tracker", href=TRACKER, className="btn btn-primary btn-lg st-fp-cta",
                       id="get-started-button"),
                # a plain link (a full page load), as the tracker button: it opens Events whatever the page is doing
                html.A("See today’s events", href=events_href, className="btn btn-outline-light btn-lg st-fp-ghost",
                       id="home-events") if events_href else None,
            ], className="st-fp-actions"),
            # the promises, quietly (owner, 18 Dec 2026, option 4); "Open source" opens the licence on the About page
            html.P(["Free · ", html.A("Open source", href="/about", className="st-fp-promise-link"), " · Every figure sourced"],
                   className="st-fp-promise", id="home-promise"),
            html.Nav([html.P("Jump to", className="st-fp-qlab", id="home-quick-label"),
                      html.Div(chips, className="st-fp-qrow")], className="st-fp-quick", id="home-quick",
                     **{"aria-labelledby": "home-quick-label"}) if chips else None,
        ], className="st-fp-copy"),
        globe(t),
    ], className="st-fp-hero")


def _pic(kind):
    """A small drawn picture for a card (CSS shapes in the design tokens; no chart): the re-entry arc, crossing paths,
    and the orbit-change trail (round 24's M2: a dot with a short fading trail behind it)."""
    parts = {"reentry": ["st-fp-p-earth", "st-fp-p-arc", "st-fp-p-dot"],
             "pass": ["st-fp-p-earth", "st-fp-p-a", "st-fp-p-b"],
             "trail": ["st-fp-p-earth", "st-fp-p-trail", "st-fp-p-head"]}[kind]
    return html.Div([html.Span(className=p) for p in parts], className=f"st-fp-pic st-fp-pic-{kind}",
                    **{"aria-hidden": "true"})


def now_card(c):
    return html.Article([
        html.Div([_pic(c["pic"]),
                  html.Div([html.Div(c["kicker"], className="st-fp-kicker"), html.Div(n(c["figure"]), className="st-fp-big"),
                            html.Div(c["headline"], className="st-fp-headline")])], className="st-fp-ctop"),
        html.P(c["sub"], className="st-fp-sub"),
        dcc.Link(f"{c['go']} →", href=c["href"], className="st-fp-go"),
        html.Details([html.Summary("Source and method"), html.P(c["src"])], className="st-fp-depth"),
    ], className="st-fp-card", id=f"home-now-{c['key']}")


def right_now(cards):
    if not cards:
        return None
    legend = None
    if any(c["key"] == "close-passes" for c in cards):
        legend = html.Span([html.Span("Colours:"), html.Span("satellite", className="st-fp-key st-fp-key-sat"),
                            html.Span("rocket body", className="st-fp-key st-fp-key-rocket"),
                            html.Span("debris", className="st-fp-key st-fp-key-debris")], className="st-fp-legend")
    return html.Section([
        html.H2("Right now", className="st-fp-h2"),
        html.P(["Updated every 6 hours from Space-Track’s latest element sets. ", legend], className="st-fp-secsub"),
        html.Div([now_card(c) for c in cards], className="st-fp-now"),
    ], className="st-fp-section", id="home-now")


def _door(icon, title, text, href, key, link=dcc.Link):
    return link([html.Span(className=f"st-fp-ic st-fp-ic-{icon}", **{"aria-hidden": "true"}), html.Strong(title),
                 html.Span(text)], href=href, className="st-fp-door", id=f"home-door-{key}")


def kinds(tiles):
    """The "Explore by kind" row (owner, 17 Dec 2026): a picture tile per group the data holds, each opening the
    tracker filtered to it (app/core/home_now.py tiles). Drawn icons, no charts."""
    if not tiles:
        return None
    return html.Section([
        html.H2("Explore by kind", className="st-fp-h2"),
        html.P("Open the tracker showing just one kind of satellite.", className="st-fp-secsub"),
        html.Div([html.A([html.Span(className=f"st-fp-tile-pic st-fp-pic-{t['key']}", **{"aria-hidden": "true"}),
                          html.Strong(t["title"]),
                          html.Span(f"{t['working']:,} working", className="st-fp-tile-n")],
                         href=t["href"], className="st-fp-tile", id=f"home-tile-{t['key']}")
                  for t in tiles], className="st-fp-tiles"),
    ], className="st-fp-section st-fp-kinds", id="home-kinds")


def events_text(has_close, has_orbit):
    """The "Follow events" door's line: what Events holds (owner, 18 Dec 2026: name orbit changes when present)."""
    if has_close and has_orbit:
        return "Re-entries, close passes and orbit changes, each on the globe."
    if has_orbit:
        return "Re-entries and orbit changes: what has come down, and which satellites moved."
    if has_close:
        return "Re-entries and close passes, each on the globe."
    return "What has come down from orbit, and what is forecast to come down next."


def ways_in(events_href, has_close, has_orbit=False):
    doors = [_door("track", "Track anything", "Search or browse, follow an object, see its orbit, owner and launch.",
                   TRACKER, "tracker", html.A)]
    if events_href:
        doors.append(_door("events", "Follow events", events_text(has_close, has_orbit), events_href, "events"))
    doors += [_door("explore", "Explore the catalogue", "Who owns what, what it is for, how orbits are filling up.",
                    "/explore", "explore"),
              _door("tools", "Plan a sighting", "When the ISS or a satellite passes over you, and how bright.",
                    "/passes", "tools", html.A)]
    return html.Section([
        html.H2("Four ways in" if len(doors) == 4 else "Ways in", className="st-fp-h2"),
        html.P("The same doors as the menu.", className="st-fp-secsub"),
        html.Div(doors, className="st-fp-doors"),
    ], className="st-fp-section", id="home-ways")


def audiences():
    return html.Section([
        html.Div([html.Strong("Curious? Start with the globe."),
                  html.P("Open the tracker and tap any dot to see what it is, who owns it and when it passes over you.")],
                 className="st-fp-aud"),
        html.Div([html.Strong("Need the detail? It’s all sourced."),
                  html.P(["Every figure comes from a named publisher, with the method beside it and the list to "
                          "download. ", dcc.Link("Sources and method", href="/sources", className="st-home-link")])],
                 className="st-fp-aud"),
    ], className="st-fp-section st-fp-auds", id="home-audiences")


def credits():
    return html.Footer([
        html.P("Orbits: USSPACECOM via Space-Track.org. Public element sets must not be used for conjunction assessment.",
               id="home-caution"),
        html.P(["Satellite details and re-entry history: GCAT (J. McDowell, planet4589.org), CC BY 4.0 · Constellation "
                "groups: CelesTrak (Dr T.S. Kelso) · Free and open source (AGPL-3.0) · ",
                dcc.Link("Sources", href="/sources", className="st-home-link")]),
    ], className="st-fp-credits", id="home-sources")


def create_dash_layout(app):
    """The home page (front-page refresh, D-103)."""
    from app.core.explore_forecasts import now, soon_count
    from app.core.home_now import cards
    from app.layouts.layout_navbar import events_links
    data = get_app_data()["data"]
    events = events_links()
    events_href = events[0][2] if events else None
    if "close-passes" in data.get("explore_html", {}):
        events_href = "/explore/close-passes"
    at = now()
    now_cards = cards(data, at, soon_count(data.get("forecasts"), at))
    has_close = any(c["key"] == "close-passes" for c in now_cards)
    has_orbit = "orbit-changes" in data.get("explore_html", {})
    return html.Div([
        hero(data, events_href),
        right_now(now_cards),
        kinds(data.get("home_tiles")),
        ways_in(events_href, has_close, has_orbit),
        audiences(),
        credits(),
    ], className="st-home st-fp")

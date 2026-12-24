# layout_home.py
"""
The home page: home pick B of the minimalist redesign (owner, 23 Dec 2026; D-121), on the front-page refresh (D-103).

- The hero: the headline, one line on what SatTrack is (its figures read from the data), the bigger search box
  (assets/13_topsearch.js; its first suggestions are ISS, Hubble, Tiangong, Starlink and Space stations), Open the
  tracker and See today's events, and the Jump to row; on the right the live globe (static/viewer/home_globe.js). On a
  phone the globe sits on top, smaller.
- One row of four figures, each a link to its page (app/core/home_now.py figures_row): Now, objects in orbit; Next,
  coming down soon; Next, close passes; History, objects catalogued since 1957; dated by the run they come from.
- Then the sources and credits line.
No figure on this page is typed in. The story cards that were here (W1) are gone with pick B.
"""
import json

from dash import html, dcc

from app.core.state import get_app_data

TRACKER = "/sat_visualisation"
QUICK_SATS = ((25544, "ISS", "stations"), (20580, "Hubble", "science"), (48274, "Tiangong", "module"))
QUICK_GROUPS = (("constellation", "Starlink", "constellation"),)   # (filter, name, icon)
EVENTS = "/events"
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
    # the tracker's opening objects (D-049), in low Earth orbit and the geosynchronous belt only (D-103), from the
    # home globe's own dataset (app/core/home_globe_data.py)
    config = home_globe_config(state["manifest"])
    return html.Div([
        html.A([html.Div(className="st-fp-canvas"),
                html.P("Your browser can't draw the 3D globe. The tracker's list works without it.",
                       className="st-fp-globe-msg", hidden=True)],
               href=TRACKER, className="st-fp-globe", id="home-globe",
               **{"aria-label": "Live globe of the working satellites in low Earth orbit and the geosynchronous belt, "
                                "where they are now. Opens the tracker.", "data-config": json.dumps(config, sort_keys=True)}),
    ], className="st-fp-visual")


def hero(data):
    """Home pick B (minimalist mocks, round 1, 23 Dec 2026; D-121): the headline, the line, the bigger search (its
    first suggestions are the old Jump to links: ISS, Hubble, Tiangong, Starlink, Space stations), Open the tracker and
    See today's events, and the Jump to row (both back as on the live site: owner, 24 Dec 2026)."""
    from app.layouts.layout_navbar import SEARCH_PLACEHOLDER
    t = data["summary"]["totals"]
    chips = quick_links(data["summary"])
    return html.Section([
        html.Div([
            html.H1(TAGLINE, id="home-title"),
            html.P(lede(t), className="st-fp-lede", id="home-lede"),
            html.Div(id="home-search", className="st-topsearch st-homesearch",
                     **{"data-src": "/data/search.json", "data-placeholder": SEARCH_PLACEHOLDER}),
            html.Div([
                html.A("Open the tracker", href=TRACKER, className="btn btn-primary btn-lg st-fp-cta",
                       id="get-started-button"),
                # a plain link (a full page load), as the tracker button; the Events page always has its launches
                html.A("See today’s events", href=EVENTS, className="btn btn-outline-light btn-lg st-fp-ghost",
                       id="home-events"),
            ], className="st-fp-actions"),
            html.P(["Free · ", html.A("Open source", href="/about", className="st-fp-promise-link"), " · Every figure sourced"],
                   className="st-fp-promise", id="home-promise"),
            html.Nav([html.P("Jump to", className="st-fp-qlab", id="home-quick-label"),
                      html.Div(chips, className="st-fp-qrow")], className="st-fp-quick", id="home-quick",
                     **{"aria-labelledby": "home-quick-label"}) if chips else None,
        ], className="st-fp-copy"),
        globe(t),
    ], className="st-fp-hero", id="home-hero")


# each figure's small line icon, the set the Events rows use (owner, 24 Dec 2026: "small and minimalist")
ICON = {"now": "now", "down": "reentries", "close": "close", "history": "history"}
# where each figure leads, said at its foot (owner, 24 Dec 2026: "inferred atm but not really intuitive")
GO = {"now": "Open the tracker", "down": "See what's coming down", "close": "See close passes",
      "history": "Explore the history"}


def figures_strip(figs):
    """One row of four figures under the hero, each a link to its page (home pick B)."""
    if not figs:
        return None
    def cell(f):
        line = f.get("line")
        if line and f.get("name"):   # an object's name is one unbreakable piece (owner, 22 Dec 2026)
            head, _, tail = line.partition(f["name"])
            line = [head, html.Span(f["name"], className="st-fp-name"), tail]
        icon = html.Span(className=f"st-fp-tic st-fp-tic-{ICON.get(f['key'], f['key'])}", **{"aria-hidden": "true"})
        return html.A([html.Span([icon, f["tense"]], className=f"st-fp-tense st-fp-tense-{f['key']}"),
                       html.B(f["figure"], className="st-fh-big"),
                       html.Span([html.Span(f["label"], className="st-fh-full"), html.Span(f["short"], className="st-fh-short")]
                                 if f.get("short") else f["label"], className="st-fh-label"),
                       html.Span(line, className="st-fh-line") if line else None,
                       html.Span([GO.get(f["key"], "Open"), html.Span(" →", **{"aria-hidden": "true"})],
                                 className="st-fh-go")],
                      href=f["href"], className=f"st-fh-cell st-fp-tense-{f['key']}", id=f"home-fig-{f['key']}")
    # no "Updated ... · sources" line under the row (owner, 24 Dec 2026): the top bar shows when the data was updated
    # and the credits below name every publisher the figures draw on
    return html.Section([html.Div([cell(f) for f in figs], className=f"st-fh-row st-fh-n{len(figs)}", id="home-figures")],
                        className="st-fp-section st-fh", id="home-story")


def credits():
    return html.Footer([
        html.P("Orbits: USSPACECOM via Space-Track.org. Public element sets must not be used for conjunction assessment.",
               id="home-caution"),
        html.P(["Satellite details and re-entry history: GCAT (J. McDowell, planet4589.org), CC BY 4.0 · Constellation "
                "groups: CelesTrak (Dr T.S. Kelso) · Free and open source (AGPL-3.0) · ",
                dcc.Link("Sources", href="/sources", className="st-home-link")]),
    ], className="st-fp-credits", id="home-sources")


def create_dash_layout(app):
    """The home page (front-page refresh D-103; the story in numbers, owner's pick W1, 20 Dec 2026)."""
    from app.core.explore_forecasts import now
    from app.core.home_now import figures_row
    data = get_app_data()["data"]
    return html.Div([
        hero(data),
        figures_strip(figures_row(data, now())),
        credits(),
    ], className="st-home st-fp")

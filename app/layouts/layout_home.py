# layout_home.py
"""
The home page: home pick B of the minimalist redesign (owner, 23 Dec 2026; D-121), on the front-page refresh (D-103).

- The hero: the headline, one line on what SatTrack is (its figures read from the data), the bigger search box
  (assets/13_topsearch.js; its first suggestions are ISS, Hubble, Tiangong, Starlink and Space stations), Open the
  tracker and See today's events, and the Jump to row; on the right the live globe (static/viewer/home_globe.js). On a
  phone the globe sits on top, smaller.
- The story in numbers: three cards in time order, History, Now and Next (app/core/home_now.py home_story; owner's
  pick home1 A, 24 Dec 2026), each its picture, one figure, one line and one link.
- Then the Space-Track caution, with the credits behind a ⓘ.
No figure on this page is typed in.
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
            # the page's one search box: the top bar hides its own on this page (assets/04_shell.css)
            html.Div(id="home-search", className="st-topsearch st-homesearch",
                     **{"data-src": "/data/search.json", "data-placeholder": SEARCH_PLACEHOLDER,
                        "data-placeholder-short": "Search satellites and fleets"}),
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


def story_card(c):
    """One story card (owner's pick home1 A, 24 Dec 2026): the picture with its tense, the big figure and its words (a
    link to the card's page), one line, and one link at the foot. No small figures and no big button."""
    return html.Article([
        html.Div([html.Span(className="st-fp-art-globe"), html.Span(className="st-fp-art-rings")] if c["art"] == "orbit"
                 else None, className=f"st-fp-art st-fp-art-{c['art']}", **{"aria-hidden": "true"}),
        html.P([html.Span(className=f"st-fp-tic st-fp-tic-{c['key']}", **{"aria-hidden": "true"}), c["tense"],
                html.Span(c["when"], className="st-fp-when") if c.get("when") else None], className="st-fp-tense"),
        html.Div([
            html.A([html.Span(c["figure"], className="st-fp-sbig"), html.Span(c["label"], className="st-fp-slabel")],
                   href=c["href"], className="st-fp-shead", id=f"home-story-{c['key']}-figure"),
            html.P([html.Strong(p[0]) if isinstance(p, tuple) else p for p in c["say"]], className="st-fp-say")
            if c.get("say") else None,
        ], className="st-hs-body"),
        html.Div(html.A([c["go"], html.Span(" →", **{"aria-hidden": "true"})], href=c["go_href"], className="st-hs-go",
                        id=f"home-story-{c['key']}-go"), className="st-hs-foot"),
    ], className=f"st-hs-card st-fp-tense-{c['key']}", id=f"home-story-{c['key']}")


def story_section(cards):
    """The story in numbers: History, Now, Next, side by side from 1000 px, stacked below."""
    if not cards:
        return None
    return html.Section([html.H2("The story in numbers", className="st-fp-h2"),
                         html.Div([story_card(c) for c in cards], className=f"st-hs-cards st-hs-n{len(cards)}")],
                        className="st-fp-section st-hs", id="home-story")


CREDITS = ("Orbits: USSPACECOM via Space-Track.org. Satellite details and re-entry history: GCAT (J. McDowell, "
           "planet4589.org), CC BY 4.0. Constellation groups: CelesTrak (Dr T.S. Kelso). Free and open source (AGPL-3.0). ")


def credits():
    """The Space-Track caution in view, the credits behind a ⓘ (owner, 24 Dec 2026: "visible citation blocks are clunky
    and should be avoided"; assets/14_home.js opens it by click, hover and keyboard)."""
    return html.Footer([
        html.P(["Public element sets must not be used for conjunction (collision) assessment. ",
                html.Button("\u24d8", type="button", className="st-info", id="home-src-info",
                            **{"aria-label": "Sources and credits", "aria-expanded": "false",
                               "aria-controls": "home-src-pop"}),
                html.Span([CREDITS, dcc.Link("Sources", href="/sources", className="st-home-link", id="home-src-all")],
                          className="st-info-pop", id="home-src-pop", hidden=True)], id="home-caution"),
    ], className="st-fp-credits", id="home-sources")


def create_dash_layout(app):
    """The home page (front-page refresh D-103; the story in numbers, owner's pick W1, 20 Dec 2026)."""
    from app.core.explore_forecasts import now
    from app.core.home_now import home_story
    data = get_app_data()["data"]
    return html.Div([
        hero(data),
        story_section(home_story(data, now())),
        credits(),
    ], className="st-home st-fp")

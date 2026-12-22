# layout_home.py
"""
The home page: the front-page refresh (owner's pick B · Balanced with the split hero L1, 17 Dec 2026; D-103) and
"The story in numbers" under it (owner's pick W1, 20 to 21 Dec 2026). Replaces the minimal page of D-059.

- Split hero: the headline, one line on what SatTrack is (its figures read from the data), a satellite search, the
  tracker button, a way into today's events and quick links; on the right the live globe: the tracker's Earth and the
  objects the tracker opens with, where they are now (static/viewer/home_globe.js, loaded by assets/14_home.js). On a
  phone the globe sits on top, smaller.
- "The story in numbers": three picture cards, History, Now and Next (app/core/home_now.py story), each a drawn
  picture, its tense, one big figure, one sentence, up to three small linked figures (full-width rows) and one
  button, every block a set height. A card, sentence or small figure the data can't give is left out.
- Then the sources and credits line.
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
    ], className="st-fp-hero", id="home-hero")


def _icon(name):
    return html.Span(className=f"st-fp-sic st-fp-sic-{name}", **{"aria-hidden": "true"})


def _say(parts):
    """The card's one sentence: plain text, with the comparison in the card's colour (parts: str or (str, True))."""
    return html.P([html.Strong(p[0]) if isinstance(p, tuple) else p for p in parts], className="st-fp-say")


def figure_row(c, i, f, prefix="home-story"):
    """One small figure as a full-width row (owner's pick B, 22 Dec 2026): icon, figure, words, every row the same
    height. A stacked row (the Next card's countdown) has its time beside the figure and its words under them, across
    the whole row. An object's name is never broken or cut (owner, 22 Dec 2026: not "STARLINK-" / "4548"): it is one
    unbreakable piece, and when it can't fit beside "next down:" the words wrap at the space before it."""
    words = [f["words"], " ", html.Span(f["name"], className="st-fp-name")] if f.get("name") else f["words"]
    at = [html.Span(f["at"], className="st-fp-at")] if f.get("at") else []
    return html.A([_icon(f["icon"]), html.B(f["figure"]), *at, html.Span(words, className="st-fp-rwords")],
                  href=f["href"], className="st-fp-row st-fp-row-stack" if f.get("stack") else "st-fp-row",
                  id=f"{prefix}-{c['key']}-{i}")


def story_card(c, prefix="home-story"):
    """One W1 picture card: the drawn picture with the tense on it, the big figure and its label (a link to the card's
    page), one sentence, up to three small figures as rows (each a link) and the button (to c["go_href"] when the card
    has one, else the card's page). Every block has a set height, the same in every card at every width, so the cards
    are one height and their parts line up (owner, 22 Dec 2026: "set heights for types of content"). No card carries a
    data icon until the data workbench exists (owner, 20 Dec 2026). The Events page (app/layouts/layout_events.py)
    draws its cards with this too, under its own id prefix."""
    return html.Article([
        # the picture (static/home/: drawn in the token colours; Now's is the home page's own globe); no data in it
        html.Div([html.Span(className="st-fp-art-globe"), html.Span(className="st-fp-art-rings")] if c["art"] == "orbit"
                 else None, className=f"st-fp-art st-fp-art-{c['art']}", **{"aria-hidden": "true"}),
        html.P([html.Span(className=f"st-fp-tic st-fp-tic-{c['key']}", **{"aria-hidden": "true"}), c["tense"],
                html.Span(c["when"], className="st-fp-when") if c.get("when") else None], className="st-fp-tense"),
        html.Div([
            html.A([html.Span(c["figure"], className="st-fp-sbig"), html.Span(c["label"], className="st-fp-slabel")],
                   href=c["href"], className="st-fp-shead", id=f"{prefix}-{c['key']}-figure"),
            _say(c["say"]) if c.get("say") else None,
        ], className="st-fp-sbody"),
        # always three row slots tall, however many rows the data gives, so the buttons line up (owner, 22 Dec 2026)
        html.Div([figure_row(c, i, f, prefix) for i, f in enumerate(c["small"])], className="st-fp-rows"),
        # the button spans the card, its label then an arrow (owner's final mock, 22 Dec 2026)
        html.A([c["go"], html.Span(className="st-fp-arrow", **{"aria-hidden": "true"})], href=c.get("go_href", c["href"]),
               className="btn btn-primary st-fp-sgo", id=f"{prefix}-{c['key']}-go"),
    ], className=f"st-fp-story st-fp-tense-{c['key']}", id=f"{prefix}-{c['key']}")


def _stamp(value):
    """'26 Nov 2026, 03:17' from the app's 'dd/mm/yyyy, HH:MM:SS' element-set stamp; None when it can't be read."""
    from app.core.home_now import day
    text = str(value or "")
    d = day(text)
    hm = text.split(",")[1].strip()[:5] if "," in text else ""
    return f"{d}, {hm}" if d and hm else d


def story_section(cards, updated):
    """The section: its heading, a stamp ("Updated <when> · <the publishers the shown cards draw on>") and the cards."""
    from app.core.home_now import sources
    if not cards:
        return None
    stamp = " · ".join(([f"Updated {updated}"] if updated else []) + [", ".join(sources(cards))] * bool(sources(cards)))
    return html.Section([
        html.Div([html.H2("The story in numbers", className="st-fp-h2"),
                  html.Span(stamp or None, className="st-fp-stamp", id="home-story-stamp")], className="st-fp-shd"),
        html.Div([story_card(c) for c in cards], className=f"st-fp-stories st-fp-n{len(cards)}"),
    ], className="st-fp-section st-fp-storysec", id="home-story")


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
    from app.core.home_now import story
    from app.layouts.layout_navbar import events_links
    data = get_app_data()["data"]
    events = events_links()
    events_href = events[0][2] if events else None
    if "close-passes" in data.get("explore_html", {}):
        events_href = "/events/close-passes"
    return html.Div([
        hero(data, events_href),
        story_section(story(data, now()), _stamp(data.get("tle_metadata"))),
        credits(),
    ], className="st-home st-fp")

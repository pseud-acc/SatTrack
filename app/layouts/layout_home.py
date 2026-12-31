# layout_home.py
"""
The front page (owner's pick, rounds 3 to 7, 27 Dec 2026; docs/DESIGN_METHOD.md): the live globe tells the stories.

- The headline, the search box and four well-known things to try.
- The globe (static/viewer/story_globe.js, no Cesium) turns to one story at a time: a heading, a sentence or two and one
  link (app/core/home_stories.py). The visitor scrolls through them or picks one: on a wide screen from the row under
  the globe, in four sections; on a phone, where the globe is pinned and the stories run under it, by section tabs.
- What satellites do, six links (D-144): under the button, or in a row under the globe on a phone.
- Then what SatTrack is, the Space-Track caution, and the credits behind an ⓘ.
No figure on this page is typed in.
"""
import json

from dash import html, dcc

from app.core.state import get_app_data

TRACKER = "/sat_visualisation"
QUICK_SATS = ((25544, "ISS"), (20580, "Hubble"), (48274, "Tiangong"))
QUICK_GROUPS = (("constellation", "Starlink"),)   # (filter, name)
TAGLINE = "See what’s up there, and what it’s doing."


def quick_links(summary):
    """Well-known objects and groups under the search box, each only if the data holds it, so none leads nowhere.
    Objects open the tracker with the object selected (D-024); a group opens it filtered."""
    def chip(label, href):
        return html.A(label, href=href, className="st-gs-chip")
    present = {o["satcat_id"] for o in summary.get("well_known", [])}
    chips = [chip(label, f"{TRACKER}#v=1&sat={sid}") for sid, label in QUICK_SATS if sid in present]
    views = summary.get("views", {})
    for key, name in QUICK_GROUPS:
        names = {e["name"] for e in views.get(key + "s", {}).get("entries", [])}
        if name in names:
            chips.append(chip(name, f"{TRACKER}?{key}={name}"))
    return chips


def globe_parts():
    """The two canvases (the globe; its lines and labels), or a plain link when the viewer files aren't there (D-080)."""
    from app.core.viewer import home_globe_config, viewer_state
    state = viewer_state()
    if not state["available"]:
        return [html.A("Open the tracker to see every object on the globe.", href=TRACKER, className="st-gs-none")], None
    label = "Live globe of every object in orbit. It turns to show the story beside it."
    return [html.Canvas(className="st-gs-globe", role="img", **{"aria-label": label}),
            html.Canvas(className="st-gs-over", **{"aria-hidden": "true"}),
            html.P("Your browser can't draw the 3D globe. Everything else on this page works without it.",
                   className="st-gs-msg", hidden=True)], home_globe_config(state["manifest"])


def said(words):
    """A story's sentence with its **figures** in bold."""
    return [html.Strong(part) if i % 2 else part for i, part in enumerate(words.split("**")) if part]


def story(s, first):
    """One story's words. A story with choices (the fleets) has a sentence for each and a row to choose from."""
    choices, count = s.get("choices") or [], s.get("count")   # count: the next launch's countdown
    return html.Article([
        html.P(s["title"], className="st-gs-name"),
        html.H2(s["heading"], **({"data-net": count["net"], "data-lead": count["lead"], "data-about": "1" if count["about"] else "0"} if count else {})),
        *([html.P(said(c["text"]), className="st-gs-said", hidden=i > 0, **{"data-name": c["name"]}) for i, c in enumerate(choices)]
          or ([html.P(said(s["text"]), className="st-gs-before", hidden=count["passed"]), html.P(said(s["after"]), className="st-gs-after", hidden=not count["passed"])]
              if count else [html.P(said(s["text"]))])),
        html.Div([html.Button(c["name"], type="button", className="st-gs-choice", id=f"home-fleet-{c['name'].lower()}",
                              **{"data-name": c["name"], "aria-pressed": "true" if i == 0 else "false"})
                  for i, c in enumerate(choices)], className="st-gs-choices", role="group", **{"aria-label": "Fleet"})
        if len(choices) > 1 else None,
        html.A(s["go"], href=s["href"], className="st-gs-go", id=f"home-story-{s['key']}-go"),
    ], className="st-gs-story" + (" is-on" if first else ""), id=f"home-story-{s['key']}",
        **{"data-story": s["key"], "data-section": s["section"]})


def uses_nav(ident, heading, className, short=None):
    """The six things satellites do for you, each a link to its page (D-144): beside the globe on a computer, a row to swipe
    under it on a phone. None while the data has no satellites for them. short: the one link a very low window shows."""
    from app.core.satellite_uses import ROUTE, items
    links = [html.A([html.Span(className=f"wd-i wd-i-{key}", **{"aria-hidden": "true"}), html.Span(title)], href=href, id=f"{ident}-{key}")
             for key, title, href in items()]
    if not links:
        return None
    return html.Nav([html.H2(heading, id=f"{ident}-title"), html.Div(links),
                     *([html.A(heading, href=ROUTE, id=f"{ident}-all", className="st-gs-uses-all")] if short else [])],
                    className=className, id=ident, **{"aria-labelledby": f"{ident}-title"})


def hero(data, found):
    from app.core.home_stories import sections
    from app.layouts.layout_navbar import SEARCH_PLACEHOLDER
    groups = sections(found)
    parts, config = globe_parts()
    chips = quick_links(data["summary"])
    attrs = {"data-config": json.dumps({**config, "stories": {s["key"]: s["globe"] for s in found}}, sort_keys=True)} if config else {}
    return html.Section(html.Div([
        html.Div([
            html.H1(TAGLINE, id="home-title"),
            # the page's one search box: the top bar hides its own on this page (assets/04_shell.css)
            html.Div(id="home-search", className="st-topsearch st-homesearch",
                     **{"data-src": "/data/search.json", "data-placeholder": SEARCH_PLACEHOLDER,
                        "data-placeholder-short": "Search satellites and fleets"}),
            html.Nav([html.Span("Try", id="home-quick-label"), *chips], className="st-gs-try", id="home-quick",
                     **{"aria-labelledby": "home-quick-label"}) if chips else None,
        ], className="st-gs-copy"),
        html.Div([
            html.Div(parts, className="st-gs-sky"),
            uses_nav("home-uses-row", "What they’re for", "st-gs-uses-row"),
            html.Div([html.Button(name, type="button", className=f"st-gs-tab st-gs-{key}", id=f"home-tab-{key}",
                                  **{"data-section": key}) for key, name, _ in groups],
                     className="st-gs-tabs", role="group", **{"aria-label": "Sections"}),
        ], className="st-gs-pin"),
        html.Div([story(s, i == 0) for i, s in enumerate(found)], className="st-gs-stories"),
        uses_nav("home-uses", "What are they all for?", "st-gs-uses", short=True),
        html.Div([html.Div([
            html.H3(name),
            html.Div([html.Button([html.Span(className=f"st-gs-ic st-gs-ic-{s['key']}", **{"aria-hidden": "true"}),
                                   html.Span(s["title"], className="st-gs-t"), html.Span(s["fact"], className="st-gs-f", **({"data-net": s["count"]["net"]} if s.get("count") else {}))],
                                  type="button", className="st-gs-pick", id=f"home-pick-{s['key']}",
                                  **{"data-story": s["key"], "aria-pressed": "true" if s is found[0] else "false"}) for s in rows],
                     className="st-gs-picks", **{"data-n": str(len(rows))}),
        ], className=f"st-gs-sec st-gs-{key}") for key, name, rows in groups],
            className="st-gs-row", role="group", **{"aria-label": "Show on the globe"}),
    ], className="st-gs-stage"), className="st-gs", id="home-globe", **attrs)


CREDITS = ("Orbits: USSPACECOM via Space-Track.org. Satellite details and re-entry history: GCAT (J. McDowell, "
           "planet4589.org), CC BY 4.0. Constellation groups: CelesTrak (Dr T.S. Kelso). "
           "Upcoming launches: Launch Library 2 (The Space Devs). Radio signals: SatNOGS DB, CC BY-SA 4.0. Earth picture: "
           "Natural Earth; city lights: NASA Earth Observatory; stars: NASA/Goddard Scientific Visualization Studio, Deep Star Maps 2020. Free and open source (AGPL-3.0). ")


def credits():
    """The Space-Track caution in view, the credits behind a ⓘ (owner, 24 Dec 2026: "visible citation blocks are clunky
    and should be avoided"; assets/14_home.js opens it by click, hover and keyboard)."""
    return html.Footer([
        html.P(["Free, ", html.A("open source", href="/about", className="st-home-link"), ", and every figure sourced. ",
                "Download any of the data or use the ", html.A("free API", href="/data/api", className="st-home-link"), "."],
               id="home-promise"),
        html.P(["Public element sets must not be used for conjunction (collision) assessment. ",
                html.Button("\u24d8", type="button", className="st-info", id="home-src-info",
                            **{"aria-label": "Sources and credits", "aria-expanded": "false",
                               "aria-controls": "home-src-pop"}),
                html.Span([CREDITS, dcc.Link("Sources", href="/sources", className="st-home-link", id="home-src-all")],
                          className="st-info-pop", id="home-src-pop", hidden=True)], id="home-caution"),
    ], className="st-fp-credits", id="home-sources")


def create_dash_layout(app):
    from app.core.explore_forecasts import now
    from app.core.home_stories import stories
    data = get_app_data()["data"]
    found = stories(data, now())
    return html.Div([hero(data, found), credits()], className="st-home st-fp")

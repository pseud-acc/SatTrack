"""The Events page at /events (owner's pick A of the Events entry options, 22 Dec 2026; D-112), as rows (D-121).

The breadcrumb, the title and one line on what Events holds, then one row per kind of event (app/core/events_entry.py
cards; Events pick B of the minimalist redesign, 24 Dec 2026; D-121): its icon, name, one line and figure, the whole
row one link (Coming down soon, Close passes, Orbit changes). The old cards' other links (Re-entered objects, Re-entries
in numbers, one satellite's orbit) and a quiet "Passes over me (in Tools)" are on the Also line under the rows. With no
row to draw the page says so plainly. Then the sources line.

Every kind of event is one row at the same level (owner, 24 Dec 2026: "all events should get equal billing on the entry
point"): Upcoming launches first (D-118's Launch Library 2 list; the old Coming up strip above the rows is gone), then
Coming down soon, Close passes and Orbit changes. The launches row is always there: without the dataset, or with one
older than app/core/launches.py STALE_HOURS, it says so plainly and still opens /events/launches, which says the same.
"""
from dash import dcc, html

from app.core.sources import CAUTION, DATA_SOURCES
from app.core import launches as launch_list
from app.core.state import get_app_data

TITLE = "Events"
SUBTITLE_LAUNCHES = "What is going up, what is coming down, what is passing close, and which satellites changed orbit."


def credits(cards, launches=None):
    """The publishers of the cards shown: Space-Track with the conjunction caution, GCAT (CC BY 4.0) when the
    Re-entries card shows its history, and Launch Library 2 with its fetch time when the Coming up strip is shown
    (D-118: credited wherever shown; the site's credit wording, app/core/sources.py)."""
    used = {name for c in cards for name in c.get("sources", [])}
    lines = [html.P(f"Orbits and re-entry forecasts: {DATA_SOURCES[0][1]}. {CAUTION}", id="events-caution")]
    tail = [dcc.Link("Sources", href="/sources", className="st-home-link")]
    if launches is not None:
        tail = [f"{launch_list.CREDIT}, as of {launch_list.as_of_words(launches)} · "] + tail
    if "GCAT" in used:
        tail = [f"Re-entry history: {DATA_SOURCES[1][1]}, CC BY 4.0 · "] + tail
    lines.append(html.P(tail, id="events-credits"))
    return html.Footer(lines, className="st-fp-credits", id="events-sources")


def launch_card(held, at):
    """The Upcoming launches row (D-118, D-121), always drawn: how many launches in the next 30 days and the next one;
    a plain line instead when the schedule is missing, too old to show, or empty for the next 30 days."""
    out = {"key": "launch", "href": "/events/launches", "tense": "Next", "say": None, "figure": "\u2013"}
    launches = launch_list.shown(held, at)
    if launches is None:
        out["label"] = (f"Schedule not shown: last fetched {launch_list.as_of_words(held)}"
                        if held is not None and held.fetched_at else "Schedule not available right now")
        return out
    soon, months, _ = launches.split(at)
    ahead = soon + months
    out["figure"] = f"{len(ahead):,}"
    if not ahead:
        out["label"] = f"No launch announced for the next {launch_list.AHEAD_DAYS} days"
        return out
    r = ahead[0]
    out["label"] = f"Next: {launch_list.when_words(r, at)}, {r['rocket']}, {launch_list.mission_words(r)}"
    if launches.late(at):
        out["label"] += f" (schedule as of {launch_list.as_of_words(launches)})"
    return out


# Events pick B (minimalist mocks, round 1, 23 Dec 2026): one list of rows, each an icon, its name, one line and the
# figure; the whole row is the link to its page
ROW_TITLE = {"launch": "Upcoming launches", "reentries": "Coming down soon", "history": "Re-entered objects",
             "close": "Close passes", "orbit": "Orbit changes"}
# the rows in three groups, each under its heading with a divider between groups (owner, 24 Dec 2026: "feels v.
# listy. The events should be grouped in someway to enable a horizontal divider - e.g. both reentries events in one
# group"); within a group the rows sit side by side as equal cards on wide screens. The Events menu follows this order.
GROUPS = (("up", "Coming up", ("launch",)), ("down", "Coming down", ("reentries", "history")),
          ("orbit", "In orbit now", ("close", "orbit")))
ROW_UNIT = {"launch": "launches in 30 days", "reentries": "forecasts", "close": "pairs", "orbit": "changes"}
ROW_SEE = {"launch": "See launches", "reentries": "See forecasts", "history": "See re-entries",
           "close": "See close passes", "orbit": "See changes"}
HISTORY = "/events/reentries/history"
NUMBERS = "/explore/reentries"   # Re-entries in numbers: an aggregate, under History (D-122), linked from the re-entry pages


def history_card(cards):
    """Re-entered objects (GCAT's record since 1957) as a row of its own beside Coming down soon (owner, 24 Dec 2026:
    "why are reentries nestled below"): from the Re-entries card's first small figure, so only when the data has it."""
    for c in cards:
        for f in c.get("small", []):
            if c["key"] == "reentries" and f["href"] == HISTORY:
                since = f["words"].rsplit(" ", 1)[-1]
                return {"key": "history", "href": HISTORY, "tense": "History", "figure": f["figure"],
                        "unit": f"since {since}", "say": None,
                        "label": "Every object that has come back down, on a globe"}
    return None



def event_row(c):
    line = [p[0] if isinstance(p, tuple) else p for p in c["say"]] if c.get("say") else []
    label = c["label"][0].upper() + c["label"][1:]
    words = [html.Span(label, className="st-ev-rlabel")]
    if line:
        words += [". " if not label.endswith(".") else " ",
                  html.Span([html.Strong(p[0]) if isinstance(p, tuple) else p for p in c["say"]], className="st-ev-rsay")]
    return dcc.Link([
        html.Span(html.Span(className=f"st-fp-tic st-fp-tic-{c['key']}"), className="st-ev-ri", **{"aria-hidden": "true"}),
        html.Span([html.H3(ROW_TITLE.get(c["key"], c["tense"]), className="st-ev-rtitle"),
                   html.P(words, className="st-ev-rline")], className="st-ev-rtext"),
        html.Span([html.B(c["figure"]), html.Small(c.get("unit") or ROW_UNIT.get(c["key"], ""))], className="st-ev-rfig"),
        html.Span([ROW_SEE.get(c["key"], "See more"), html.Span(className="st-fp-arrow", **{"aria-hidden": "true"})],
                  className="st-ev-rsee"),
    ], href=c["href"], className=f"st-ev-row st-fp-tense-{c['key']}", id=f"events-card-{c['key']}-go")


def create_events_entry_layout():
    from app.core.events_entry import cards as event_cards
    from app.core.explore_forecasts import now
    data = get_app_data()["data"]
    at = now()
    cards = event_cards(data, at)
    when = launch_list.now()   # the launches' own clock (tests freeze it to the sample's fetch time)
    launches = launch_list.shown(data.get("launches"), when)
    # every kind of event, one card each at the same level, in GROUPS; Re-entered objects beside Coming down soon
    by_key = {c["key"]: c for c in [launch_card(data.get("launches"), when)] + cards + [history_card(cards)] if c}
    own = {c["href"] for c in by_key.values()} | {NUMBERS}   # the numbers page is History's, not an Events link
    head = html.Section([
        html.P([dcc.Link("SatTrack", href="/", className="st-home-link"), " / Events"], className="st-ev-crumbs",
               id="events-crumbs"),
        # x-ptitle: the class every Events and Explore page's heading has (the E2E checks find a page's heading by it)
        html.H1(TITLE, className="st-page-title x-ptitle", id="events-title"),
        html.P(SUBTITLE_LAUNCHES, className="st-home-lede", id="events-lede"),
    ], className="st-page-head")
    groups = []
    for gid, heading, keys in GROUPS:
        shown = [by_key[k] for k in keys if k in by_key]
        if shown:
            groups.append(html.Section([html.H2(heading, className="st-ev-gtitle", id=f"events-group-{gid}"),
                                        html.Div([event_row(c) for c in shown], className="st-ev-gcards")],
                                       className="st-ev-group", **{"aria-labelledby": f"events-group-{gid}"}))
    body = html.Div(groups, className="st-ev-rows", id="events-cards")
    # the cards' small figures linked these pages; they stay one click from here (no-dead-controls; D-121)
    also = [(f["href"], f["words"] if f["figure"] == "History" else ROW_ALSO.get(f["href"]))
            for c in cards for f in c.get("small", []) if f["href"] not in own]
    seen, links = set(), []
    for href, words in also:
        if words and href not in seen:
            seen.add(href)
            links.append(dcc.Link(words[0].upper() + words[1:], href=href, className="st-home-link",
                                  id="events-also-" + href.rstrip("/").split("/")[-1]))
    passes = html.P(["Also: "] + [x for k, link in enumerate(links) for x in ((" · ",) if k else ()) + (link,)]
                    + [" · " if links else "", dcc.Link("Passes over me", href="/passes", className="st-home-link",
                                                        id="events-passes"), " (in Tools)"],
                    className="st-ev-passes", id="events-passes-line")
    return html.Div([head, body, passes, credits(cards, launches)],
                    className="st-home st-page st-events", id="page-events")



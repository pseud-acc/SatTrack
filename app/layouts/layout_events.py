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
LAUNCHES_TITLE = "Upcoming launches"
LAUNCHES_LEDE = ("Every launch announced for the next 30 days, soonest first, then what is planned after that. A date "
                 "says how sure it is.")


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


def _launch_row(r, i, dated=False):
    """One launch on the list: its time (as exactly as LL2 knows it; with its date too under Later, dated=True, where
    the headings name only a month or a period; the next 30 days' day headings already carry the date), rocket and provider, mission, site and orbit, and
    LL2's status in plain words."""
    where = " · ".join(x for x in (r["site"] or "Site not given", r["orbit"]) if x)
    return html.Div([
        html.Div(launch_list.row_words(r) if dated else launch_list.time_words(r), className="st-ev-ltime"),
        html.Div([html.Div([html.Span(r["rocket"], className="st-ev-lrocket"),
                            html.Span(f" · {r['provider']}", className="st-ev-lprov") if r["provider"] else None]),
                  html.Div(launch_list.mission_words(r), className="st-ev-lmission"),
                  html.Div(where, className="st-ev-lwhere")], className="st-ev-lwhat-block"),
        html.Span(launch_list.status_words(r), className=f"st-ev-lstatus st-ev-lstatus-{r['status'].lower()}"),
    ], className="st-ev-lrow st-ev-lrow-dated" if dated else "st-ev-lrow", id=f"launch-row-{i}")


def _as_of(launches, at, cid):
    """The "Schedule as of ..." line: quiet, amber once the list is older than LATE_HOURS (two missed fetches)."""
    words, late = launch_list.as_of_line(launches, at)
    return html.P(words, className="st-ev-lasof st-ev-lasof-late" if late else "st-ev-lasof", id=cid)


def _launch_credits(launches):
    lines = [html.P([launch_list.CREDIT + (f", as of {launch_list.as_of_words(launches)}" if launches else "")
                     + ". Launch Library 2 gathers each launch from its provider and agencies, from established space "
                       "journalists and from community reports, and says how sure each date is: “Confirmed” is its "
                       "status Go (“Current T-0 confirmed by official or reliable sources.”), “Expected” is TBC "
                       "(“Awaiting official confirmation - current date is known with some certainty.”), “Not confirmed” "
                       "is TBD (“Current date is a placeholder or rough estimation based on unreliable or interpreted "
                       "sources.”). Times are UTC. ",
                     html.A("Launch Library 2", href=launch_list.LL2_URL, target="_blank", rel="noopener noreferrer",
                            className="st-home-link")], id="launches-credit"),
             html.P(["Once a launch has happened, its objects appear in the tracker from Space-Track and GCAT. ",
                     dcc.Link("Sources", href="/sources", className="st-home-link")])]
    return html.Footer(lines, className="st-fp-credits", id="launches-sources")


def create_launches_layout():
    """Events > Upcoming launches (/events/launches; D-118, owner's picks horizon=30+later, payload=show): the next 30
    days by day (a launch known only to its month after them), then Later grouped by month, quarter, half and year.
    Without the dataset, or with one too old to trust, the page says so plainly."""
    data = get_app_data()["data"]
    at = launch_list.now()
    held = data.get("launches")
    launches = launch_list.shown(held, at)
    head = html.Section([
        html.P([dcc.Link("Events", href="/events", className="st-home-link"), " / ", LAUNCHES_TITLE],
               className="st-ev-crumbs", id="launches-crumbs"),
        html.H1(LAUNCHES_TITLE, className="st-page-title x-ptitle", id="launches-title"),
        html.P(LAUNCHES_LEDE, className="st-home-lede", id="launches-lede"),
    ], className="st-page-head")
    if launches is None:
        why = ("The launch schedule is out of date: it was last fetched on "
               f"{launch_list.as_of_words(held)}, so it isn't shown." if held is not None and held.fetched_at
               else "The launch schedule isn't available right now.")
        return html.Div([head, html.P(why, className="st-home-lede", id="launches-none"), _launch_credits(None)],
                        className="st-home st-page st-events", id="page-events-launches")
    soon, months, later = launches.split(at)
    days, n = [], 0
    for r in soon:
        label = launch_list.day_words(r["net"], at)
        if not days or days[-1][0] != label:
            days.append((label, []))
        days[-1][1].append(r)
    blocks = []
    for label, rs in days:
        blocks.append(html.Div([html.H3(label, className="st-ev-lday")] + [_launch_row(r, n + i) for i, r in enumerate(rs)],
                               className="st-ev-lgroup"))
        n += len(rs)
    for m in sorted({(r["net"].year, r["net"].month) for r in months}):
        rs = [r for r in months if (r["net"].year, r["net"].month) == m]
        blocks.append(html.Div([html.H3(f"{launch_list.MON[m[1] - 1]}, day not set", className="st-ev-lday")]
                               + [_launch_row(r, n + i) for i, r in enumerate(rs)], className="st-ev-lgroup"))
        n += len(rs)
    if not blocks:
        blocks = [html.P(f"No launch is announced for the next {launch_list.AHEAD_DAYS} days.", className="st-tile-note")]
    after = []
    for heading, rs in launch_list.later_groups(later):
        after.append(html.Div([html.H3([heading, html.Span(launch_list.count_words(len(rs)), className="st-ev-lcount")],
                                       className="st-ev-lday")]
                              + [_launch_row(r, n + i, dated=True) for i, r in enumerate(rs)],
                              className="st-ev-lgroup"))
        n += len(rs)
    sections = [html.Section([html.H2(f"Next {launch_list.AHEAD_DAYS} days", className="st-home-h2"), *blocks],
                             className="st-ev-lsection", id="launches-next")]
    if after:
        sections.append(html.Section([html.H2("Later", className="st-home-h2"),
                                      html.P("Launches further ahead, grouped by how exactly their date is known.",
                                             className="st-tile-note"), *after],
                                     className="st-ev-lsection", id="launches-later"))
    return html.Div([head, _as_of(launches, at, "launches-asof"), *sections, _launch_credits(launches)],
                    className="st-home st-page st-events",
                    id="page-events-launches")

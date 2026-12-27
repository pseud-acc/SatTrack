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
import json

from dash import dcc, html

from app.core.sources import CAUTION, DATA_SOURCES
from app.core import launches as launch_list
from app.core.state import get_app_data

TITLE = "Events"
SUBTITLE_LAUNCHES = "What is going up, what is coming down, what is passing close, and which satellites changed orbit."
LAUNCHES_TITLE = "Upcoming launches"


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


SHOWN_FIRST = 5   # rows of an opened month before "Show all"


def _globe(cid, label):
    """One globe's two canvases (the globe; its lines and labels)."""
    return html.Div([html.Canvas(className="st-la-globe", role="img", **{"aria-label": label}),
                     html.Canvas(className="st-la-over", **{"aria-hidden": "true"}),
                     html.P("Your browser can't draw the 3D globe. Everything else on this page works without it.",
                            className="st-la-msg", hidden=True)], className="st-la-sky", id=cid)


def _said(words):
    """A sentence with its **figures** in bold."""
    return [html.Strong(part) if i % 2 else part for i, part in enumerate(words.split("**")) if part]


def _purpose(r):
    words = launch_list.purpose_words(r)
    return html.P(words, className="st-la-purpose") if words else None


def _stage_launch(r, i, at):
    """One launch of the next 30 days in full. All are in the page; the script shows one at a time."""
    timed = r["precision"] in launch_list.TIMED
    return html.Article([
        html.H2(launch_list.heading(r, at)),
        html.P(className="st-la-count", **{"data-net": f"{r['net']:%Y-%m-%dT%H:%M:%S}Z"}) if timed else None,
        html.P(_said(launch_list.says(r))), _purpose(r),
        html.A("Add to calendar", href=launch_list.calendar_url(r), className="st-la-go", id=f"launch-cal-{i}") if timed else None,
    ], className="st-la-one" + (" is-on" if i == 0 else ""), id=f"launch-one-{i}", **{"data-launch": r["id"]})


def _strip(soon, at):
    """The next 30 days as a line with a marker per launch, and Previous and Next."""
    span = launch_list.AHEAD_DAYS * 86400
    left = lambda r: min(100, max(0, (r["net"] - at).total_seconds() / span * 100))  # noqa: E731
    return html.Div([
        html.Div([html.Span(f"The next {launch_list.AHEAD_DAYS} days", className="st-la-span"),
                  html.Div([html.Button("Previous", type="button", id="launch-prev", className="st-la-step", disabled=True),
                            html.Button("Next launch", type="button", id="launch-next", className="st-la-step", disabled=len(soon) < 2)],
                           className="st-la-steps")], className="st-la-striphead"),
        html.Div([html.Button(html.Span([html.Strong(f"{r['net'].day} {r['net']:%b}"), html.Span(r["rocket"])], className="st-la-label"), type="button",
                              className="st-la-mark", id=f"launch-mark-{i}", style={"left": f"{left(r):.2f}%"},
                              **{"data-launch": r["id"], "aria-pressed": "true" if i == 0 else "false"})
                  for i, r in enumerate(soon)], className="st-la-axis", role="group", **{"aria-label": "Launches by date"}),
    ], className="st-la-strip")


def _month_row(r, n, i):
    """One launch under its month: date, what and where; pressing it opens its details and shows it on the globe."""
    more = f"launch-more-{n}"
    timed = r["precision"] in launch_list.TIMED
    return html.Div([
        html.Button([html.Span(launch_list.row_words(r), className="st-la-when"),
                     html.Span([html.Strong(r["rocket"]), f" with {r['mission']}" if r["mission"] else ", payload not announced",
                                html.Span(r["site"] or "Site not given", className="st-la-where")], className="st-la-what")],
                    type="button", className="st-la-row", id=f"launch-row-{n}",
                    **{"data-launch": r["id"], "aria-expanded": "false", "aria-controls": more}),
        html.Div([html.P(_said((f"Lift-off is at **{launch_list.time_words(r)}**. " if timed else "")
                               + launch_list.orbit_words(r) + launch_list.sure_words(r))), _purpose(r)],
                 className="st-la-more", id=more, hidden=True),
    ], className="st-la-item" + (" is-extra" if i >= SHOWN_FIRST else ""))


def _month(heading, rows, n, i):
    return html.Details([
        html.Summary([html.Span([html.Strong(heading), html.Span(launch_list.count_words(len(rows)), className="st-la-n")]),
                      html.Span(className="st-la-chev", **{"aria-hidden": "true"})], id=f"launch-month-{i}"),
        html.Div([_month_row(r, n + j, j) for j, r in enumerate(rows)]
                 + ([html.Button(f"Show all {len(rows)}", type="button", className="st-la-all", id=f"launch-all-{i}")]
                    if len(rows) > SHOWN_FIRST else []), className="st-la-rows"),
    ], className="st-la-month")


def _as_of(launches, at, cid):
    """The "Schedule as of ..." line: quiet, amber once the list is older than LATE_HOURS (two missed fetches)."""
    words, late = launch_list.as_of_line(launches, at)
    return html.P(words, className="st-ev-lasof st-ev-lasof-late" if late else "st-ev-lasof", id=cid)


def _launch_credits(launches):
    """How to read the page in view; where each date comes from behind a \u24d8 (assets/14_home.js opens it)."""
    said = [html.P(["Launches often slip. Low orbits are our estimate, from where satellites launched from the same site in "
                    "the past year fly now." if launches else "Launches often slip.", " ",
                    html.Button("\u24d8", type="button", className="st-info", id="launches-src-info",
                                **{"aria-label": "Sources and credits", "aria-expanded": "false", "aria-controls": "launches-src-pop"}),
                    html.Span(["Launch Library 2 gathers each launch from its provider and agencies, from established space journalists "
                               "and from community reports, and says how sure each date is. Times are UTC. Once a launch has happened, "
                               "its objects appear in the tracker from Space-Track and GCAT. Orbits: USSPACECOM via Space-Track.org; "
                               "launch sites and rockets: GCAT (J. McDowell, planet4589.org), CC BY 4.0. Earth picture: Natural Earth; "
                               "city lights: NASA Earth Observatory; stars: NASA/Goddard Scientific Visualization Studio. ",
                               html.A("Launch Library 2", href=launch_list.LL2_URL, target="_blank", rel="noopener noreferrer",
                                      className="st-home-link"), " ",
                               dcc.Link("Sources", href="/sources", className="st-home-link")],
                              className="st-info-pop", id="launches-src-pop", hidden=True)], id="launches-note"),
            html.P(launch_list.CREDIT + (f", as of {launch_list.as_of_words(launches)}" if launches else "") + ". " + CAUTION,
                   id="launches-credit")]
    return html.Footer(said, className="st-fp-credits", id="launches-sources")


def _on_globe(launches):
    """What the globes need of each launch: its site (sites under 60 km apart share one mark), its label and its orbits."""
    from app.core.launch_orbits import SAME_KM, km, south
    sites, out = [], {}
    for r in launches:
        if r["lat"] is None or r["lon"] is None:
            continue
        s = next((i for i, x in enumerate(sites) if km(r["lat"], r["lon"], x[0], x[1]) < SAME_KM), None)
        if s is None:
            sites.append([r["lat"], r["lon"]])
            s = len(sites) - 1
        e = r["estimate"]
        out[r["id"]] = {"at": [r["lat"], r["lon"]], "site": s, "name": launch_list.site_words(r), "south": south(r["lat"], r["lon"], e["orbits"][0][0] if e and e["orbits"] else 0),
                        "note": r["rocket"] + (f", {launch_list.time_words(r)}" if r["precision"] in launch_list.TIMED else ""),
                        "orbits": e["orbits"] if e else [], "one": bool(e) and e["kind"] in ("one", "station"), "ring": bool(e) and e["kind"] == "ring"}
    return out


def create_launches_layout():
    """Events > Upcoming launches (/events/launches; D-130, owner's picks 27 Dec 2026): the next 30 days' launches one at a
    time on a globe, with a strip to step through them; then After that, month by month beside a globe of its own. The globes
    turn only when something is pressed, never from scrolling. Without the dataset, or with one too old to trust, the page
    says so plainly."""
    from app.core.viewer import launches_globe_config, viewer_state
    held, at = get_app_data()["data"].get("launches"), launch_list.now()
    launches = launch_list.shown(held, at)
    crumbs = html.P([dcc.Link("Events", href="/events", className="st-home-link"), " /"],
                    className="st-ev-crumbs", id="launches-crumbs")
    if launches is None:
        why = ("The launch schedule is out of date: it was last fetched on "
               f"{launch_list.as_of_words(held)}, so it isn't shown." if held is not None and held.fetched_at
               else "The launch schedule isn't available right now.")
        return html.Div([html.Section([crumbs, html.H1(LAUNCHES_TITLE, className="st-page-title x-ptitle", id="launches-title")],
                                      className="st-page-head"),
                         html.P(why, className="st-home-lede", id="launches-none"), _launch_credits(None)],
                        className="st-home st-page st-events", id="page-events-launches")
    soon, months, later = launches.split(at)
    groups = launch_list.month_groups(months + later)
    state = viewer_state()
    config = {**launches_globe_config(state["manifest"]), "launches": _on_globe(soon + months + later)} if state["available"] else {}
    stage = html.Section([
        _globe("launches-globe-next", "Globe turned to the launch site, with the orbit the launch is likely to reach."),
        html.Div([crumbs, html.H1(LAUNCHES_TITLE, className="x-ptitle", id="launches-title"),
                  html.Div([_stage_launch(r, i, at) for i, r in enumerate(soon)], className="st-la-ones", id="launches-one")
                  if soon else html.P(f"No launch has a day set in the next {launch_list.AHEAD_DAYS} days.", className="st-la-empty")],
                 className="st-la-copy"),
        _strip(soon, at) if soon else None,
    ], className="st-la-stage", id="launches-next")
    rows, n = [], 0
    for i, (heading, rs) in enumerate(groups):
        rows.append(_month(heading, rs, n, i))
        n += len(rs)
    after = html.Section([
        html.Div([html.H2("After that"),
                  html.P([html.Strong(f"{n:,} more {'launch' if n == 1 else 'launches'}"), " planned. Choose a month to see what goes up, and from where."],
                         className="st-la-lede"),
                  html.Div(rows, className="st-la-months"), _as_of(launches, at, "launches-asof"), _launch_credits(launches)],
                 className="st-la-list"),
        _globe("launches-globe-later", "Globe of the launch sites of the launches listed beside it."),
    ], className="st-la-after", id="launches-later") if groups else html.Section(
        html.Div([_as_of(launches, at, "launches-asof"), _launch_credits(launches)], className="st-la-list"), className="st-la-after")
    return html.Div(html.Div([stage, after], className="st-la", id="launches-page",
                             **({"data-config": json.dumps(config, sort_keys=True)} if config else {})),
                    className="st-home st-fp st-events", id="page-events-launches")

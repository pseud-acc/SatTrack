"""Two of the four Launches pages (D-135, owner's yes to round 4, 29 Dec 2026; one subject with four tabs since D-143):

    /launches           Coming up: why launches matter, then every planned launch in one list beside a globe
    /launches/rockets   Rockets and failures: which rockets are most reliable, then every failed launch since 1957

The server writes the introduction and the whole list, each launch with its details, so the list reads without scripts;
static/viewer/launches_page.js narrows it, turns the globe and draws the rockets and failures from /data/launch_records.json
(app/core/launch_records.py). The globe turns only when something is pressed, never from scrolling. Without the launches_past
dataset Coming up is the list alone, and Rockets and failures says its records are missing. With a schedule that is missing or
too old, the list says so.
"""
import json
from urllib.parse import quote

from dash import dcc, html

from app.core import launches as L
from app.core.sources import CAUTION
from app.core.state import get_app_data
from app.core.topic_tabs import topic_nav

TITLE, ROCKETS = "Upcoming launches", "/launches/rockets"
FIRST = 10   # rows before "Show all" (static/viewer/launches_page.js)
QUICK = (("Human spaceflight", "purpose", "Human spaceflight"), ("Moon and planets", "purpose", "Moon and planets"),
         ("Starship", "rocket", "Starship"))   # shortcuts to the two filters; one with nothing planned isn't shown


def _said(words):
    """A sentence with its **figures** in bold."""
    return [html.Strong(part) if i % 2 else part for i, part in enumerate(words.split("**")) if part]


def _many(n, one, more):
    return f"{n:,} {one if n == 1 else more}"


def _press(text, ident, **data):
    return html.Button(text, type="button", className="st-ln-tl", id=ident, **{f"data-{k}": str(v) for k, v in data.items()})


def _to_rockets(text, ident, query="", part=""):
    """A link to Rockets and failures, opened at a rocket, a failure or a section (static/viewer/launches_page.js)."""
    return html.A(text, href=ROCKETS + (f"?{query}" if query else "") + (f"#{part}" if part else ""), className="st-ln-tl", id=ident)


def _crumbs(here):
    """"Launches / Coming up": the subject's way in (written by the server, so a plain link), then this page."""
    return html.P([html.A("Launches", href="/launches", className="st-home-link", id="launches-crumb-section"), f" / {here}"], className="st-ev-crumbs", id="launches-crumbs")


# --- the introduction -------------------------------------------------------------------------------------------------

def _last_failure(rec):
    return next((f for f in reversed(rec.failures) if f["ended"] != "pad" and f["payload_count"]), None)


def _tabs(rec, launches, coming, at):
    """[(key, title, paragraphs, buttons)]: each tab's own words, all from the data."""
    out = []
    if rec:
        year, (n, _) = rec.newest.year, rec.years[rec.newest.year]
        maker, flown, share = rec.busiest()
        before, when = rec.years.get(year - 5), "so far this year" if year == at.year else f"in {year}"   # early January: last year's
        why = ("Satellite navigation, weather forecasts and internet from space all start with a launch. There "
               + (f"were **{before[0]:,}** in {year - 5} and **{n:,}** {when}." if before else f"{'have been' if year == at.year else 'were'} **{n:,}** {when}.")
               + (f" {maker} flew **{flown:,}** of those, {'more than half' if share > .5 else 'close to half' if share > .4 else f'{share:.0%}'}, so a problem "
                  "with one company’s rocket would hold up satellites for many others." if share > .3 else ""))
        last, lines, go = _last_failure(rec), [why], []
        if last:
            month = L.MON[int(last["launch_date"][5:7]) - 1]
            when = f"In {month}" + ("" if last["launch_date"][:4] == str(year) else f" {last['launch_date'][:4]}")
            again = "hasn’t flown since" in last["afterwards"]
            lost = "**{}** satellites".format(last["payload_count"]) if last["payload_count"] > 1 else f"**{last['lost']}**"
            lines.append(f"When one fails, years of work go with it. {when}, {_a(last['rocket'])} rocket was lost with {lost} aboard"
                         + (", and that kind of rocket hasn’t flown since." if again else "."))
            go.append(_to_rockets("See what happened", "launch-go-last", f"failure={quote(last['launch_tag'])}"))
        out.append(("why", "Why it matters", lines, go + ([_press("See what’s going up next", "launch-go-next", to="launches-next")] if coming else [])))
        c = rec.failure_counts()
        out.append(("how", "What a launch has to do", [
            "**Climb, then go sideways very fast.** Space begins about 100 km up, but anything that only goes up falls straight back. To stay, a "
            "satellite has to travel at about **28,000 km an hour**, so that it keeps falling around the Earth instead of into it.",
            "Rockets get there in stages, dropping each empty one. Every stage has to light, steer and let go, and one fault can end the flight. "
            f"Engines are behind **{c['engines']:,} of {c['all']:,}** failures since 1957."],
            [_to_rockets("See how high each failure got", "launch-go-high", part="launches-failures")]))
    if launches is not None:
        day, month = sum(L.day_set(r) for r in coming), sum(r["precision"] == "M" for r in coming)
        out.append(("firm", "How firm the dates are", [
            f"Of the next **{len(coming):,}** launches, **{day:,}** {'has' if day == 1 else 'have'} a day, **{month:,}** only a month, and "
            f"**{len(coming) - day - month:,}** only a season or a year. Weather, a faulty part or a late satellite can move any of them.",
            "The dates come from Launch Library 2, which gathers them from launch companies, agencies and space reporters, and says how sure "
            "each one is. We don’t yet keep past schedules, so we can’t say how far dates usually slip."], []))
    lines = (["**Past launches and causes:** GCAT, Jonathan McDowell’s catalogue. A launch counts as failed if it never reached orbit, or left its "
              "satellites in one they couldn’t use. Causes are in GCAT’s own words, and many heights are its estimates."] if rec else [])
    lines.append("**Likely orbits:** where satellites launched from the same site in the past year fly now. Tested on 2026’s launches, that came "
                 "within 100 km of the real height 98% of the time for a known fleet, and 82% for the same kind of rocket.")
    out.append(("from", "Where this comes from", lines, []))
    return out


def _a(rocket):
    return f"{'an' if rocket[:1] in 'AEIO' else 'a'} {rocket}"


def _intro(rec, launches, coming, at):
    heading, said = TITLE, []
    if rec:
        n, failed = rec.years[rec.newest.year]
        heading = f"A rocket sets off for orbit about every {rec.hours_between()} hours"
        said.append(f"**{n:,}** have gone so far this year, and **{failed:,}** failed." if rec.newest.year == at.year
                    else f"**{n:,}** went in {rec.newest.year}, and **{failed:,}** failed.")
        top = rec.record_year()
        if top:
            said.append(f"The record is **{top[1]:,}**, set in {top[0]}." if n <= top[1] else f"That’s a record: the most before was **{top[1]:,}**, in {top[0]}.")
    if coming and L.day_set(coming[0]):
        said.append(f"Next up is {L.headline_words(coming[0], at)}.")
    tabs = _tabs(rec, launches, coming, at)
    card = html.Section([
        html.Div([html.Button(title, type="button", role="tab", id=f"launch-tab-{k}", tabIndex=-1 if i else 0,
                              **{"aria-controls": f"launch-pane-{k}", "aria-selected": "false" if i else "true"})
                  for i, (k, title, *_) in enumerate(tabs)], className="x-cp-tabs st-ln-tabs", role="tablist", **{"aria-label": "About launches"}),
        html.Div([html.Div([html.H2(title), *[html.P(_said(p)) for p in lines], html.Div(go, className="st-ln-go") if go else None],
                           className="x-cp-note" + ("" if i else " x-on"), role="tabpanel", id=f"launch-pane-{k}", **{"aria-labelledby": f"launch-tab-{k}"})
                  for i, (k, title, lines, go) in enumerate(tabs)], className="x-cp-notes"),
    ], className="x-cp-fr", id="launches-about")
    return html.Section([_crumbs("Coming up"), topic_nav("launches", "up"), html.H1(heading, className="x-ptitle", id="launches-title"),
                         html.P(_said(" ".join(said)), className="st-ln-lede", id="launches-lede") if said else None, card],
                        className="st-ln-in st-ln-w")


# --- the list ---------------------------------------------------------------------------------------------------------

def _row(r, i, open_, group, rocket, batch, launches, newest):
    timed, day = r["precision"] in L.TIMED, L.day_set(r)
    more = f"launch-more-{i}"
    first, rest = L.path_words(r)
    details = [
        html.P(L.period_words(r) + ", day not set" if not day else f"{r['net'].day} {r['net']:%B}, time not set", className="st-ln-cd") if not timed
        else html.P(f"{r['net'].day} {r['net']:%B}, {L.time_words(r)}", className="st-ln-cd", **{"data-net": f"{r['net']:%Y-%m-%dT%H:%M:%S}Z"}),
        html.P(_said(L.what_words(r, batch)), className="st-ln-p"),
        html.Dl([html.Dt("On board"), html.Dd(_said(L.aboard_words(r, batch)))]
                + ([html.Dt("Rocket"), html.Dd([L.record_words(r, rocket)] + ([" ", _to_rockets("See its record", f"launch-record-{i}", f"rocket={quote(rocket['rocket'])}")] if rocket else []))]
                   if newest else [])
                + [html.Dt("The date"), html.Dd(_said(L.firm_words(r)))], className="st-ln-ob"),
        html.Div([html.A("Add to calendar", href=L.calendar_url(r), className="st-la-go", id=f"launch-cal-{i}"),
                  _press("Copy this briefing", f"launch-copy-{i}", brief=L.briefing(r, launches, rocket, batch, newest))], className="st-ln-act") if timed else None,
    ]
    return html.Div([
        html.Button([
            html.Span([f"{r['net'].day} {r['net']:%b}" if day else "No day yet",
                       html.Small(L.time_words(r) if timed else "No time yet") if day else None, html.Small(L.firm_label(r), className="st-ln-fm")], className="st-ln-wh"),
            html.Span([html.B(r["rocket"]), L.mission_words(r), html.Small(r["site"] or "Site not given")]),
            html.I("›", **{"aria-hidden": "true"})],
            type="button", className="st-ln-ro", id=f"launch-row-{i}", **{"aria-expanded": "true" if open_ else "false", "aria-controls": more}),
        html.Div(details, className="st-ln-dt", id=more, hidden=not open_),
    ], className="st-ln-item" + (" is-more" if i >= FIRST else ""), **{
        "data-launch": r["id"], "data-purpose": L.purpose(r), "data-group": group, "data-day": int(day), "data-path": f"{first}|{rest}",
    })


def _choices(values, everything, n):
    """A filter's options with their counts, most first."""
    counts = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1
    return [html.Option(f"{everything} ({n})", value="")] + [
        html.Option(f"{v} ({k})", value=v) for v, k in sorted(counts.items(), key=lambda x: (-x[1], x[0]))]


def _select(ident, label, options):
    # Dash has no Select element with a plain change event of its own; the page's script listens to it
    return html.Label([label, html.Select(options, id=ident)], htmlFor=ident)


def _next(coming, rec, launches, at):
    groups = L.rocket_groups(coming, rec)
    purposes = [p[0] for p in L.PURPOSES]
    kinds = [L.purpose(r) for r in coming]
    order = sorted(set(kinds), key=lambda k: (purposes.index(k) if k in purposes else 99, k))
    n, days = len(coming), sum(L.day_set(r) for r in coming)
    quick = [(label, by, v) for label, by, v in QUICK if v in (kinds if by == "purpose" else groups.values())]
    items, last = [], None
    for i, r in enumerate(coming):
        heading = L.period_words(r)
        if heading != last:
            items.append(html.H3(heading, className="st-ln-mo" + (" is-more" if i >= FIRST else "")))
            last = heading
        rocket = rec.rocket_of(r["rocket"]) if rec else None
        items.append(_row(r, i, i == 0, groups[r["id"]], rocket, rec.batch(r) if rec else None, launches, rec.newest if rec else None))
    first = L.path_words(coming[0])
    return html.Section(html.Div([
        html.H2("What’s going up next, and from where"),
        html.Div([_select("launch-purpose", "What it’s for", [html.Option(f"Any purpose ({n})", value="")]
                          + [html.Option(f"{k} ({kinds.count(k)})", value=k) for k in order]),
                  _select("launch-rocket", "Rocket", _choices(groups.values(), "Any rocket", n)),
                  html.Button("Clear filters", type="button", className="st-ln-tl", id="launch-clear", hidden=True)], className="st-ln-fb"),
        html.Div([html.Span("Quick picks:")] + [html.Button(label, type="button", className="st-ln-tl", id=f"launch-quick-{i}", **{f"data-{by}": v, "aria-pressed": "false"})
                                                for i, (label, by, v) in enumerate(quick)], className="st-ln-qp") if quick else None,
        html.P([html.Strong(_many(n, "launch", "launches")), " are planned, soonest first." if n > 1 else " is planned.",
                f" Of these, {days} {'has' if days == 1 else 'have'} a day set." if days and n > 1 else ""], className="st-ln-p st-ln-ks", id="launch-count", **{"aria-live": "polite"}),
        html.P("Each marker on the globe is a launch site. Press one to see what’s going up from there.", className="st-ln-fine", id="launch-hint", hidden=True),
        html.Div([
            html.Div([html.P([html.Strong(first[0]), " ", *_said(first[1])], className="st-ln-gc", id="launch-path", **{"aria-live": "polite"}),
                      html.Div([html.Canvas(className="st-la-globe", role="img", **{"aria-label": "Globe turned to the launch site, with the path the launch is likely to take."}),
                                html.Canvas(className="st-la-over", **{"aria-hidden": "true"}),
                                html.P("Your browser can't draw the 3D globe. Everything else on this page works without it.", className="st-la-msg", hidden=True)],
                               className="st-la-sky", id="launches-globe"),
                      html.Div([html.Button("‹ Previous", type="button", className="st-ln-tl", id="launch-here-prev", hidden=True, **{"data-here": "-1"}),
                                html.Span(**{"aria-live": "polite"}),
                                html.Button("Next ›", type="button", className="st-ln-tl", id="launch-here-next", hidden=True, **{"data-here": "1"})],
                               className="st-ln-he", id="launch-here")], className="st-ln-lf"),
            html.Div(items + ([html.Button(f"Show all {n}", type="button", className="st-ln-tl", id="launch-all")] if n > FIRST else []),
                     id="launch-rows", className="st-ln-rows")], className="st-ln-up"),
        _as_of(launches, at)], className="st-ln-w"), className="st-ln-sc st-ln-first", id="launches-next")


def _as_of(launches, at):
    """The "Schedule as of ..." line: quiet, amber once the list is older than LATE_HOURS (two missed fetches)."""
    words, late = L.as_of_line(launches, at)
    return html.P(words, className="st-ev-lasof st-ev-lasof-late" if late else "st-ev-lasof", id="launches-asof")


def _no_schedule(held):
    why = (f"The launch schedule is out of date: it was last fetched on {L.as_of_words(held)}, so it isn't shown."
           if held is not None and held.fetched_at else "The launch schedule isn't available right now.")
    return html.Section(html.Div([html.H2("What’s going up next"), html.P(why, className="st-ln-p", id="launches-none")], className="st-ln-w"),
                        className="st-ln-sc st-ln-first", id="launches-next")


# --- past launches: the words are here, the pictures and cards are drawn by the page's script -----------------------------

def _reliability(rec):
    best, all_ = rec.rockets[0], rec.flying()
    enough = [v for v in rec.rockets if v["flights"] >= 20]
    f, n = best["failures"], best["flights"]
    heading = f"{best['rocket']} has the strongest record of any rocket flying" if enough else "How the rockets still flying have done"
    times = "never failed" if not f else f"failed **{ {1: 'once', 2: 'twice'}.get(f, f'{f:,} times')}**"
    said = (f"It has {times} in **{n:,} flights**. " if enough else "") + (
        f"Across all **{all_['rockets']:,}** rockets that flew in the past two years, **{all_['failures']:,} of {all_['flights']:,}** flights failed"
        + (f", or about **1 in {round(all_['flights'] / all_['failures']):,}**" if all_["failures"] else "")
        + f". They average {all_['average']:,} flights each, but half have flown {all_['half']:,} times or fewer.")
    return html.Section(html.Div([html.H2(heading), html.P(_said(said), className="st-ln-su"),
                                  html.Div(html.P("Loading each rocket’s record…", className="st-ln-fine"), id="launches-rockets")], className="st-ln-w"),
                        className="st-ln-sc", id="launches-reliability")


def _failures(rec):
    c = rec.failure_counts()
    return html.Section(html.Div([
        html.H2("Most failed launches do reach space. They just can’t stay." if c["space"] + c["wrong"] > c["failed"] / 2 else "Every failed launch since 1957"),
        html.P(_said(f"Since 1957, **{c['failed']:,} of {c['launches']:,}** launches to orbit have failed. **{c['space']:,}** climbed past 100 km and fell back, "
                     f"because staying up takes speed as well as height. Another **{c['wrong']:,}** reached orbit but were left in the wrong one."), className="st-ln-p"),
        html.Div(html.P("Loading every failed launch…", className="st-ln-fine"), id="launches-failed")], className="st-ln-w"),
        className="st-ln-sc", id="launches-failures")


def _credits(launches, rec, lead="Launches often slip. Low orbits are our estimate, from where satellites launched from the same site in the past year fly now. "):
    """Downloads, then where everything comes from: the short credit in view, the rest behind a ⓘ (assets/14_home.js opens it)."""
    credit = ([L.CREDIT + f", as of {L.as_of_words(launches)}."] if launches is not None else [L.CREDIT + "."]) + (
        [f"Past launches: GCAT (J. McDowell, planet4589.org), CC BY 4.0, to {rec.newest.day} {rec.newest:%b} {rec.newest.year}."] if rec else []) + [CAUTION]
    return html.Footer([
        html.P([dcc.Link("Download the data", href="/data", className="st-home-link", id="launches-data")], className="st-ln-dl"),
        html.P([lead,
                html.Button("ⓘ", type="button", className="st-info", id="launches-src-info",
                            **{"aria-label": "Sources and credits", "aria-expanded": "false", "aria-controls": "launches-src-pop"}),
                html.Span(["Launch Library 2 gathers each launch from its provider and agencies, from established space journalists "
                           "and from community reports, and says how sure each date is. Times are UTC. Once a launch has happened, "
                           "its objects appear in the tracker from Space-Track and GCAT. Orbits: USSPACECOM via Space-Track.org; "
                           "launch sites, rockets and past launches: GCAT (J. McDowell, planet4589.org), CC BY 4.0; the crew of Challenger: NASA. Earth "
                           "picture: Natural Earth; city lights: NASA Earth Observatory; stars: NASA/Goddard Scientific Visualization Studio. ",
                           html.A("Launch Library 2", href=L.LL2_URL, target="_blank", rel="noopener noreferrer", className="st-home-link"), " ",
                           dcc.Link("Sources", href="/sources", className="st-home-link")],
                          className="st-info-pop", id="launches-src-pop", hidden=True)], id="launches-note"),
        html.P(" ".join(credit), id="launches-credit")], className="st-fp-credits st-ln-w", id="launches-sources")


def _on_globe(launches):
    """What the globe needs of each launch: its site (sites under 60 km apart share one mark), its label and its orbits."""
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
        out[r["id"]] = {"at": [r["lat"], r["lon"]], "site": s, "name": L.site_words(r), "south": south(r["lat"], r["lon"], e["orbits"][0][0] if e and e["orbits"] else 0),
                        "note": r["rocket"] + (f", {L.time_words(r)}" if r["precision"] in L.TIMED else ""),
                        "orbits": e["orbits"] if e else [], "one": bool(e) and e["kind"] in ("one", "station", "typical"), "ring": bool(e) and e["kind"] == "ring"}
    return out


def create_launches_layout():
    from app.core.viewer import launches_globe_config, launches_module_url, viewer_state
    data, at = get_app_data()["data"], L.now()
    held, rec = data.get("launches"), data.get("launch_records")
    launches = L.shown(held, at)
    coming = L.in_order(launches.upcoming(at)) if launches is not None else []
    state = viewer_state()
    config = {"module": launches_module_url(), "records": None,
              "globe": {**launches_globe_config(state["manifest"]), "launches": _on_globe(coming)} if state["available"] and coming else None}
    body = [_intro(rec, launches, coming, at),
            _next(coming, rec, launches, at) if coming else _no_schedule(held) if launches is None else html.Section(
                html.Div([html.H2("What’s going up next"), html.P("No launch is planned in our schedule right now.", className="st-ln-p", id="launches-none"), _as_of(launches, at)],
                         className="st-ln-w"), className="st-ln-sc st-ln-first", id="launches-next")]
    return _shell(config, [*body, _credits(launches, rec)], "page-events-launches")


def _shell(config, body, ident):
    return html.Div(html.Div(body, className="st-la st-ln", id="launches-page", **{"data-config": json.dumps(config, sort_keys=True)}),
                    className="st-home st-fp st-events", id=ident)


def create_rockets_layout():
    """Rockets and failures: the two sections on past launches that stood under the list until D-143."""
    from app.core.viewer import launch_records_url, launches_module_url
    data, at = get_app_data()["data"], L.now()
    rec, launches = data.get("launch_records"), L.shown(data.get("launches"), at)
    coming = L.in_order(launches.upcoming(at)) if launches is not None else []
    head = [_crumbs("Rockets and failures"), topic_nav("launches", "rockets"), html.H1("Rockets and failures", className="x-ptitle", id="launches-title")]
    if rec is None:
        return _shell({"module": launches_module_url(), "records": None, "globe": None}, [html.Section([*head, html.P(
            "The records of past launches aren’t available right now. Reload the page in a few minutes to try again.", className="st-ln-lede", id="launches-none")],
            className="st-ln-in st-ln-w"), _credits(launches, None, "")], "page-events-launches-rockets")
    all_, c = rec.flying(), rec.failure_counts()
    lede = (f"The record of **{all_['rockets']:,}** rockets that flew in the past two years, flight by flight, and what went wrong on each of the **{c['failed']:,}** launches that "
            f"have failed since {min(rec.years)}, with how high it got and what was lost.")
    ranks = [(r, rec.rocket_of(r["rocket"])) for r in coming]
    config = {"module": launches_module_url(), "records": launch_records_url(), "globe": None, "pages": data.get("launch_history") is not None,
              "coming": [{"id": r["id"], "rank": v["rank"], "when": f"{r['net'].day} {r['net']:%B}" if L.day_set(r) else L.period_words(r)} for r, v in ranks if v]}
    jump = html.Div([_press("How reliable each rocket is", "launch-go-rockets", to="launches-reliability"),
                     _press("Every failure since 1957", "launch-go-failures", to="launches-failures")], className="st-ln-go")
    return _shell(config, [html.Section([*head, html.P(_said(lede), className="st-ln-lede", id="launches-lede"), jump], className="st-ln-in st-ln-w"),
                           _reliability(rec), _failures(rec), _credits(launches, rec, "Causes and heights are as GCAT records them. ")], "page-events-launches-rockets")

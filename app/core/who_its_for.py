"""Who it's for (D-144): /for, a short guide for each kind of visitor at /for/<slug>, and the journalists' full guide.

Reached from the foot of every page, never from the menu: it is for someone deciding whether SatTrack has what they
need, and for search engines. Each guide says what you get first (the subject, what is in it, who it comes from), then
where to start, then what is good to know.

- A row or link shows only while its page has data (there()), so no guide promises something the site can't show.
- The journalists' quotable sentences are counted from the datasets the app holds, each dated by its own dataset and
  given with that dataset's own citation (quotes()). One whose data is missing is left out.
- Every page is plain HTML; static/pages/guides.js turns the questions into a picker and adds the copy buttons.
"""
import html
from collections import Counter
from datetime import timedelta

from flask import request

from app.core.page_shell import SITE, Shell, html_response

ROUTE = "/for"
USES = "/what-satellites-do"
ISSUES = "https://github.com/pseud-acc/SatTrack/issues"
FULL = f"{ROUTE}/journalists"

esc = html.escape


def n(value):
    return f"{int(value):,}"


def _data():
    from app.core.state import get_app_data
    return get_app_data().get("data") or {}


# ---- what the site has now ---------------------------------------------------------------------------------------------
def there(path, d):
    """Whether the page at an address has its data today. Pages that are always there need no entry."""
    from app.core import satellite_uses
    drawn, sets = d.get("explore_html") or {}, d.get("datasets") or {}
    forecasts = d.get("forecasts") is not None
    need = {"/re-entries": forecasts, "/re-entries/soon": forecasts, "/in-orbit/close-passes": "close-passes" in drawn,
            "/in-orbit/orbit-changes": "orbit-changes" in drawn, "/radio": d.get("radio") is not None, "/fleets": d.get("fleet_pages") is not None,
            "/data/satellite_lifecycle": "satellite_lifecycle" in sets,
            USES: bool(satellite_uses.items(d.get("uses") or {}))}
    return need.get(path, True)


# subject: (title, what is in it, who it comes from, address)
SUBJECTS = {
    "orbits": ("Where every object is", "Official orbits for everything tracked, renewed every six hours", "US Space Force, via Space-Track", "/sat_visualisation"),
    "passes": ("When it goes over you", "Times, directions and heights for any satellite, from where you are", "Space-Track orbits, worked out in your browser", "/passes"),
    "record": ("What each object is", "Owner, purpose, launch, weight and fate, for everything since 1957", "GCAT, by Jonathan McDowell", "/data/satellite_lifecycle"),
    "launches": ("Launches", "What flies next, each rocket’s record, and why launches failed", "Launch Library 2 and GCAT", "/launches"),
    "fleets": ("How fleets grow", "Launched, working and lost, year by year, for each fleet and operator", "GCAT and CelesTrak", "/fleets"),
    "falls": ("What is falling to Earth", "Forecasts with their margins, and what has already come down", "Space-Track and GCAT", "/re-entries"),
    "close": ("Close passes", "Pairs predicted to pass close to each other in the next day", "SatTrack’s own screening of public orbits", "/in-orbit/close-passes"),
    "moves": ("Who has moved", "Satellites that raised, lowered or shifted their orbit", "Space-Track orbit history", "/in-orbit/orbit-changes"),
    "radio": ("Radio frequencies", "What each satellite sends on, and when it was last heard", "SatNOGS DB and AMSAT reports", "/radio"),
    "uses": ("What satellites do", "Finding your way, weather, internet and more, each with its satellites", "GCAT purposes", USES),
    "files": ("All of it as files", "CSV and JSON, with a fixed address for every dated copy", "Every source named in the file", "/data"),
}

# slug: the guides, in the order listed. title and description: the page's own; heading: what this reader gets; what: who
# it is for in a line; gets: its subjects; start: where to begin; good: good to know
GUIDES = {
    "journalists": {
        "name": "Journalists", "heading": "Figures you can quote, with their source",
        "what": "Checking a claim about satellites, launches or something falling to Earth.",
        "gets": ("launches", "fleets", "falls", "close", "record"),
        "start": ((FULL, "Copy a figure with its source"), ("/re-entries/soon", "Check what is falling, and how sure it is"), ("/data/cite", "Cite the exact file you used")),
        "good": "Every figure names its source, and dated files never change, so a reader can check yours. Forecasts of falling objects are times with a margin, never places."},
    "skywatchers": {
        "name": "Skywatchers", "title": "When does the space station pass over me?", "heading": "See the space station go over",
        "what": "Knowing when to look up, and where.", "gets": ("passes", "orbits", "falls", "launches"),
        "description": "Find when the space station or any satellite passes over you, where to look, and what is about to fall back. Free, with no account, and your place stays with you.",
        "start": (("/passes", "See what is worth going outside for tonight"), ("/sat_visualisation?stations=1", "See where the stations are now"), ("/re-entries/soon", "See what is about to fall back")),
        "good": "Your place stays in your browser, rounded to about 1 km. It is never sent to SatTrack; only the cloud forecast, if you ask for it, sends it anywhere. How bright a pass looks is estimated from the satellite’s size, so it can be a step out."},
    "teachers": {
        "name": "Teachers and students", "title": "Satellites for the classroom: live and free", "heading": "Real satellites, live, in a lesson",
        "what": "Showing a class what is up there, with nothing to install.", "gets": ("orbits", "uses", "launches", "fleets", "falls"),
        "description": "Show a class every satellite in orbit, live: what they are for, how many there are, and how orbit has filled up since 1957. Free, with no account and nothing to install.",
        "start": (("/in-orbit", "Watch orbit fill up, year by year"), (USES, "See what satellites do for us"), ("/in-orbit/junk", "Find out how much is junk")),
        "good": "It is free, needs no account, and every figure names its source. There are no lesson plans or worksheets. Some data pages use technical terms, which the dictionary explains."},
    "researchers": {
        "name": "Analysts and researchers", "title": "Satellite catalogue data, free to download and cite", "heading": "Every object since 1957, in one file",
        "what": "Counting, comparing and citing.", "gets": ("record", "orbits", "moves", "fleets", "files"),
        "description": "Download the catalogue of satellites, rockets and debris with owners, purposes, launches and fates. Every field is defined, and each dated copy keeps its address.",
        "start": (("/data/satellite_lifecycle", "Download every object since 1957"), ("/data/dictionary", "Check what each field means"), ("/data/cite", "Cite the exact copy you used")),
        "good": "Dated copies never change, so your result can be repeated. Public orbits must not be used to judge collisions. Some military satellites have no public orbit."},
    "radio-amateurs": {
        "name": "Radio amateurs", "title": "Amateur radio satellites: which are working, and when", "heading": "What to tune to, and when",
        "what": "Finding a satellite that is working and about to come over.", "gets": ("radio", "passes", "orbits", "record"),
        "description": "Which amateur satellites people have heard lately, what frequency to use, and when each one next comes over you. From SatNOGS DB and AMSAT reports.",
        "start": (("/radio", "See which have been heard lately"), ("/passes", "Find a pass over you"), ("/sat_visualisation", "Follow one on the live globe")),
        "good": "Frequencies come from SatNOGS DB, and “last heard” from radio operators. A satellite with no recent report may still be working: it depends on someone listening."},
    "developers": {
        "name": "Developers", "title": "Free satellite data API, no key needed", "heading": "Satellite data in one request",
        "what": "Putting satellite data in something of your own.", "gets": ("files", "orbits", "record", "falls", "close"),
        "description": "Orbits, owners, purposes, re-entry forecasts and close passes as JSON or CSV. No key and no sign-up, with fixed addresses and a published schema for every file.",
        "start": (("/data/api", "Copy a first request"), ("/data/dictionary", "Look up a field"), ("/data/objects", "See the main file’s rows")),
        "good": "No key and no sign-up. Addresses are fixed, and every file has a published schema. Files are remade every six hours, so they are not live positions. When busy, "
                "the server answers 503 and says when to try again."},
    "curious": {
        "name": "Curious visitors", "title": "Satellites explained: where to start", "heading": "Start with what they do for you",
        "what": "Wondering what all of them are for.", "gets": ("uses", "orbits", "passes", "launches", "falls"),
        "description": "New to satellites? See what they do for you every day, find them on a live globe, and see when one goes over your home. Nothing to install and no account.",
        "start": ((USES, "See what satellites do for you"), ("/sat_visualisation", "Look around the live globe"), ("/launches/upcoming", "See what flies next")),
        "good": "Nothing to install, no account and no adverts. Positions are worked out from public orbits, so a satellite can be a few kilometres from its dot."},
}
ENTRY = {"title": "Who SatTrack is for, and what each can do",
         "description": "Journalists, skywatchers, teachers, researchers, radio amateurs, developers and the curious: what SatTrack has for each, who it comes from, and where to start."}
JOURNALISTS = {"title": "Satellite figures for journalists, with sources",
               "description": "How many satellites are working, how much is junk, what is about to fall back: sentences you can quote, each with its date, its source and a file that never changes."}


# ---- the sentences journalists can quote -------------------------------------------------------------------------------
def _day(t):
    return f"{t.day} {t:%B %Y}"


def junk(objects):
    """What the app keeps for the first two quotes, counted once at start-up from the objects dataset's records."""
    working = [r for r in objects if r.get("operational_status") == "Active"]
    runs = Counter(r.get("current_operator_group_name") or r.get("operator_group_name") for r in working)
    runs.pop(None, None)
    top = min(runs.items(), key=lambda x: (-x[1], x[0]), default=None)
    kinds = Counter(r.get("object_type") for r in objects if r.get("operational_status") != "Active")
    return {"working": len(working), "top": top, "tracked": len(objects), "dead": kinds["PAYLOAD"], "rockets": kinds["ROCKET BODY"], "debris": kinds["DEBRIS"]}


def quotes(d):
    """[{key, question, says, note, cite, href, go}]: each sentence is complete by itself, with its date."""
    from app.core import data_api
    from app.core.data_pages import citation_text
    from app.core.home_now import utc
    heads = data_api.heads(d.get("datasets") or {})
    out = []

    def add(key, name, question, says, note, href, go):
        out.append({"key": key, "question": question, "says": says, "note": note, "cite": citation_text(name, heads[name]), "href": href, "go": go})

    held, at = d.get("counted") or {}, utc((heads.get("objects") or {}).get("generated_at"))
    if at and held.get("working"):
        top = f" {held['top'][0]} ran {n(held['top'][1])} of them." if held.get("top") else ""
        add("working", "objects", "How many satellites are working?", f"On {_day(at)}, {n(held['working'])} working satellites had public orbits.{top}",
            "These are the ones listed as working and in the public orbit list. Other counts are higher, because some satellites have no public orbit: "
            "some military ones, and some just launched. Say which count you mean.", "/in-orbit/missions", "See who runs them")
    waste = sum(held.get(k) or 0 for k in ("dead", "rockets", "debris"))
    if at and waste:
        unknown = held["tracked"] - held["working"] - waste
        add("junk", "objects", "How much of it is junk?", f"On {_day(at)}, {n(waste)} of the {n(held['tracked'])} tracked objects in orbit were junk: dead satellites, used "
            "rocket stages and debris.", "Tracked means large enough to be followed from the ground. Smaller pieces are not in any public count."
            + (f" Another {n(unknown)} had not been identified, and are not counted as junk." if unknown > 0 else ""), "/in-orbit/junk", "See what the junk is")
    F, made = d.get("forecasts"), utc((heads.get("reentry_predictions") or {}).get("generated_at"))
    if F is not None and made:
        soon = len(F.soon(made))
        if soon:
            add("falling", "reentry_predictions", "What is about to fall back?", f"On {_day(made)}, {n(soon)} object{'s' if soon != 1 else ''} had an open forecast of when "
                f"{'they' if soon != 1 else 'it'} would fall back to Earth.", "Each forecast is a time with a margin, often of hours. A low object goes round the Earth in about 90 "
                "minutes, so it cannot say where. Always give the margin.", "/re-entries/soon", "See the forecasts")
    c = d.get("close_pass_summary")
    if c and "close_passes" in heads and "close-passes" in (d.get("explore_html") or {}) and c.get("passes") and c.get("window_end") and c.get("window_hours") and c.get("threshold_km"):
        start = c["window_end"] - timedelta(hours=c["window_hours"])
        add("close", "close_passes", "How close do they pass?", f"In the {c['window_hours']:g} hours from {start:%H:%M} UTC on {_day(start)}, {n(len(c['passes']))} passes closer than "
            f"{c['threshold_km']:g} km were predicted between tracked objects.", "These are predictions from public orbits, and the real gap can differ by kilometres. A close pass is not "
            "a near miss.", "/in-orbit/close-passes", "See today’s passes")
    L = d.get("launch_records")
    if L is not None and "launches_past" in heads and L.years.get(L.newest.year):
        count, failed = L.years[L.newest.year]
        name, most = L.makers.most_common(1)[0]
        add("launches", "launches_past", "How many launches this year?", f"By {_day(L.newest)}, {n(count)} launch{'es' if count != 1 else ''} to orbit had been attempted that year. "
            f"{name} made {n(most)} of them, and {n(failed) if failed else 'none'} of the {n(count)} failed.", "Counted from GCAT, whose newest launch gives the date. Other lists differ by a "
            "few, depending on what counts as an attempt: this one leaves out rockets that blew up on the pad before launch.", "/launches", "See the launches")
    return out


# ---- the pages ---------------------------------------------------------------------------------------------------------
def gets(slug, d):
    rows = "".join(f'<li><div><a href="{SUBJECTS[k][3]}">{SUBJECTS[k][0]}</a><span>{SUBJECTS[k][1]}</span></div><small>{SUBJECTS[k][2]}</small></li>'
                   for k in GUIDES[slug]["gets"] if there(SUBJECTS[k][3], d))
    return f'<ul class="gd-gets">{rows}</ul>'


def guide(slug, d):
    g = GUIDES[slug]
    heading = g["heading"] if slug != "researchers" or there("/data/satellite_lifecycle", d) else "Every object in orbit, in files you can cite"
    start = "".join(f'<li><a href="{esc(h)}">{t}</a></li>' for h, t in g["start"] if there(h, d))
    full = f'<p class="gd-act"><a class="gd-go" id="guide-full" href="{FULL}">Open the full guide</a></p>' if slug == "journalists" else ""
    return (f'<section class="gd-guide" id="guide" aria-labelledby="guide-title"><h2 id="guide-title">{heading}</h2><h3>What you get</h3>{gets(slug, d)}'
            f'<h3>Start here</h3><ul class="gd-start">{start}</ul><h3>Good to know</h3><p>{g["good"]}</p>{full}</section>')


def render_for(slug, d):
    who = "".join(f'<li><a href="{ROUTE if s == "journalists" else f"{ROUTE}/{s}"}#guide" id="for-{s}"{" aria-current=page" if s == slug else ""}><b>{g["name"]}</b>'
                  f'<span>{g["what"]}</span></a></li>' for s, g in GUIDES.items())
    return (f'<main class="gd-page" id="page-for"><h1>Who SatTrack is for</h1><p class="gd-lead">Choose what describes you. Each has its own short guide.</p>'
            f'<div class="gd-two"><nav aria-label="Who you are"><ul class="gd-who">{who}</ul></nav>{guide(slug, d)}</div></main>')


def render_journalists(d):
    asked = quotes(d)
    first = asked[0]["key"] if asked else None
    questions = "".join(f'<li><a href="#quote-{q["key"]}" data-quote="{q["key"]}"{" class=is-on" if q["key"] == first else ""}>{q["question"]}</a></li>' for q in asked)
    answers = "".join(
        f'<article class="gd-quote" id="quote-{q["key"]}"><h2>{q["question"]}</h2><p class="gd-says">{esc(q["says"])}</p><p class="gd-note">{q["note"]}</p>'
        f'<p class="gd-cite">{esc(q["cite"])}</p><div class="gd-act"><button type="button" class="gd-go" data-copy="{esc(q["says"])}\n{esc(q["cite"])}" hidden>Copy with its source</button>'
        f'<a class="gd-link" href="{q["href"]}">{q["go"]}</a></div><p class="gd-done" role="status"></p></article>' for q in asked)
    picker = (f'<p class="gd-lead">Choose a question. You get a sentence, its date and where it came from.</p><div class="gd-ask"><nav aria-label="Questions"><ul class="gd-who">{questions}</ul></nav>'
              f'<div class="gd-answers">{answers}</div></div>') if asked else '<p class="gd-lead">Today’s figures aren’t available right now. Try again in a few hours.</p>'
    store = d.get("fleet_pages")
    star = store is not None and any(f.slug == "starlink" for f in store.fleets)
    checks = [("Something is falling to Earth", "Look at the margin on the time. If it is hours, nobody knows where it will come down.", "/re-entries/soon", "Check the forecast"),
              ("A company says how many it has", "Compare the claim with the number launched, still up and still working.", "/fleets", "Check Starlink" if star else "Check the fleets")]
    if d.get("launch_records") is not None:
        checks.append(("A launch has failed", "See what was aboard, and how that rocket has done before.", "/launches/rockets", "Check the rocket’s record"))
    checks = [c for c in checks if there(c[2], d)]
    count = {1: "One check", 2: "Two checks", 3: "Three checks"}.get(len(checks))
    listed = "".join(f'<li><h3>{t}</h3><p>{w}</p><a class="gd-link" href="{h + "/starlink" if h == "/fleets" and star else h}">{go}</a></li>' for t, w, h, go in checks)
    before = f'<section class="gd-part"><h2>{count} before you publish</h2><ol class="gd-checks">{listed}</ol></section>' if count else ""
    return (f'<main class="gd-page" id="page-journalists"><nav class="gd-crumbs" aria-label="Breadcrumb"><a href="{ROUTE}">Who SatTrack is for</a> / Journalists</nav>'
            f'<h1>Figures about satellites you can quote</h1>{picker}'
            f'<section class="gd-part"><h2>What you can look up</h2>{gets("journalists", d)}</section>{before}'
            '<section class="gd-part gd-trust"><div><h2>Why you can trust it</h2><p>Each figure is counted from named sources, chiefly the US military’s public orbit list and Jonathan McDowell’s catalogue, '
            'GCAT. Each file has a dated copy that never changes, so a reader can check the number you printed.</p><p>SatTrack is an independent project, not tied to any space agency or '
            'satellite company. Its code is open.</p><a class="gd-link" href="/sources">Read about every source</a></div>'
            '<div><h2>What it can’t tell you</h2><p>It has no satellites or tracking of its own. It cannot confirm that something has hit the ground, and the last point recorded is high in the '
            'air, not where pieces landed.</p><p>Some military satellites have no public orbit. The figures here do not say what they are doing. Public orbits must not be used to judge '
            f'collisions.</p><a class="gd-link" href="{ISSUES}" target="_blank" rel="noopener">Report a mistake</a></div></section></main>')


def paths():
    """The addresses for the sitemap. /for shows the journalists' short guide, so theirs is the full one."""
    return [ROUTE] + [f"{ROUTE}/{slug}" for slug in GUIDES]


def search_entries():
    """(name, address, more words) for the site's search box."""
    return [("Who it’s for", ROUTE, "who is it for guides audience help")] + [
        (f"Guide for {g['name'][0].lower() + g['name'][1:]}", f"{ROUTE}/{slug}", {"journalists": "press media quote figures statistics cite", "teachers": "school class lesson education",
         "developers": "api code json", "researchers": "analysis csv download", "radio-amateurs": "ham amateur radio", "skywatchers": "stargazing astronomy", "curious": "beginners"}[slug])
        for slug, g in GUIDES.items()]


def register_for_routes(app):
    server, shell = app.server, Shell(app, script="guides.js")

    def answer(page, body, path):
        text = shell.document(f"{page['title']} · SatTrack", body, description=page["description"], canonical=f"{SITE}{path}")
        return html_response(text, request.headers.get("If-None-Match"))

    @server.route(ROUTE, strict_slashes=False)
    def who_page():
        return answer(ENTRY, render_for("journalists", _data()), ROUTE)

    @server.route(ROUTE + "/<path:slug>", strict_slashes=False)
    def guide_page(slug):
        slug = slug.rstrip("/")
        if slug == "journalists":
            return answer(JOURNALISTS, render_journalists(_data()), FULL)
        if slug not in GUIDES:
            from app.core.page_intro import missing_html
            return html_response(shell.document("Page not found · SatTrack", missing_html(), index=False), status=404)
        return answer(GUIDES[slug], render_for(slug, _data()), f"{ROUTE}/{slug}")

    return shell

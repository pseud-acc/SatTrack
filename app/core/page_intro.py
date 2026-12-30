"""What each Dash page says before any script has run (D-132): its own title, description and address in the head, and a
heading with a few plain sentences where the page will appear.

Dash sends the same empty shell for every address, so until its scripts had run a visitor saw "Loading..." and a search
engine, link preview or AI assistant that runs no scripts saw nothing at all. install() fills that shell per address:

- head: title, description, canonical address, Open Graph; on the front page also schema.org WebSite data (a data block,
  which browsers never run, so the Content-Security-Policy is unchanged).
- body: #st-intro, a sibling of Dash's own element, never inside it (nothing here depends on how Dash mounts). Everyone
  gets it: it is what shows while the page loads, and assets/05_intro.js removes it the moment the page is drawn. With
  scripts off it stays, with links to every section.
- an address the site doesn't have answers 404 with a short page of its own, instead of the front page and a 200.
- /llms.txt: the same page list as plain text, for tools that look for it.

The words are the page's own subject: what it shows, why it matters, how it works. Figures come from the data in use,
never typed in; a sentence whose figure the data can't give is left out.
"""
import html
import json
import re

from flask import Response, has_request_context, request

from app.core.page_shell import SITE, Shell, html_response
from app.core.state import get_app_data

NAME = "SatTrack"
# (address, words): the links under every intro; the same sections as the top bar, plus the pages behind them
LINKS = (("/sat_visualisation", "Live tracker"), ("/passes", "Passes over me"), ("/events", "Events"),
         ("/events/launches", "Upcoming launches"), ("/events/launches/every", "Every launch since 1957"), ("/events/reentries/soon", "Coming down soon"),
         ("/events/close-passes", "Close passes"), ("/fleets", "Fleets"), ("/radio", "Satellite radio"),
         ("/explore", "History"), ("/data", "Data and API"), ("/sources", "Sources"), ("/faq", "Questions"), ("/about", "About"),
         ("/privacy", "Privacy"))
CAUTION = "This is a screening of public data, not a collision warning, and must not be used to assess collision risk."


def _n(value):
    return f"{int(value):,}"


def _working(d):
    return ((d.get("summary") or {}).get("totals") or {}).get("working")


def _groups(d, key):
    return (((d.get("summary") or {}).get("views") or {}).get(key) or {}).get("groups")


def _say(value, words):
    """`words` with {n} filled in, or nothing when the data has no figure."""
    return words.format(n=_n(value)) if value else ""


def _join(*parts):
    return " ".join(p for p in parts if p)


# ---- the pages: each gives (title, description, heading, paragraphs) --------------------------------------------------
def home(d):
    figures = d.get("home_figures") or {}
    tracked, working = figures.get("tracked"), figures.get("working")
    counts = (f"{_n(tracked)} tracked objects, {_n(working)} of them working satellites" if tracked and working
              else "every publicly tracked object")
    return ("SatTrack: live 3D satellite tracker, launches and re-entries",
            f"See {counts}, live on a 3D globe. Find passes over you, launches, re-entries and close passes. Free.",
            "See what’s up there, and what it’s doing.",
            [f"SatTrack shows {counts}, live on a 3D globe. The rest is mostly dead satellites, spent rockets and debris." if tracked and working
             else "SatTrack shows every publicly tracked object in orbit, live on a 3D globe.",
             "It answers everyday questions: when does the space station come over, what launches next, what is about to "
             "fall back to Earth. It also has the detail a reporter or researcher needs: who runs each satellite, how fleets have grown, and "
             "files to download.",
             "Orbits are updated every six hours from the US Space Force’s public catalogue, and your browser works out where everything is now. "
             "It’s free and open source, needs no account, and names the source of its figures."])


def tracker(d):
    figures = d.get("home_figures") or {}
    return ("Live satellite tracker: every object in orbit on a 3D globe · SatTrack",
            _join("Follow satellites live on a 3D globe or flat map.", _say(figures.get("tracked"), "{n} objects, junk included."),
                  "Filter by owner, purpose, fleet or orbit, move time, and download the list."),
            "Live satellite tracker",
            [_join("Watch satellites move in real time on a 3D globe or a flat map.",
                   _say(figures.get("tracked"), "All {n} tracked objects can be shown, dead satellites, rocket bodies and debris included.")),
             "Choose any of them to see what it is, who runs it, when it was launched and the path it follows. Filter by owner, purpose, "
             "constellation or orbit, move the clock to see where things were or will be, or open the list and download it.",
             "Positions are worked out in your browser from public orbits updated every six hours. Each object shows how old its orbit data is, "
             "so you can judge how far to trust it."])


def passes(d):
    return ("When will a satellite pass over me? Times and directions · SatTrack",
            "Find when the space station and other satellites pass over your place, where to look and for how long. On a phone, Look now guides you to it.",
            "Passes over me",
            ["Find out when the International Space Station, or any other satellite in the catalogue, next passes over you: when to go outside, "
             "which way to face, how high to look and how long you have.",
             "Most satellites are easiest to see just after dusk or before dawn, when you are in the dark and they are still in sunlight. "
             "SatTrack works out that lighting for each pass, so it can tell you which ones you should be able to see.",
             "On a phone, Look now uses the compass to show which way to turn and how far to look up. Times are worked out in your browser, "
             "and your location isn’t sent to SatTrack."])


def events(d):
    return ("Space events: launches, re-entries, close passes · SatTrack",
            "What is going up, coming down, passing close and changing orbit: the latest launches, re-entry forecasts and close passes, each with its source.",
            "Events",
            ["What is going up, what is coming down, what is passing close, and which satellites changed orbit.",
             "Orbit changes every day. Rockets add satellites, old ones fall back, and objects cross paths at several kilometres a second. "
             "These pages gather that in one place, so you can see what is happening now and what is expected next.",
             "Forecasts are shown with how sure they are, and each page explains where its figures come from."])


def launches(d):
    from app.core import launches as L
    at = L.now()
    held = L.shown(d.get("launches"), at)
    soon = held.split(at)[0] if held is not None else []
    rec = d.get("launch_records")   # app/core/launch_records.py; None before the pipeline has published past launches
    nxt = (f"Next is {soon[0]['rocket']}" + (f" from {soon[0]['site']}" if soon[0].get("site") else "")
           + f", on {soon[0]['net'].day} {soon[0]['net']:%B}." if soon else "")   # a date: this line is quoted days later
    return ("Upcoming rocket launches: dates, sites and likely orbits · SatTrack",
            _join(nxt, "See every planned launch on a globe: countdown, launch site, purpose and likely orbit."),
            "Upcoming launches",
            [_join(f"{_n(len(soon))} {'launch has' if len(soon) == 1 else 'launches have'} a date in the next {L.AHEAD_DAYS} days." if soon else "", nxt),
             "See each one on a globe: where it leaves from, what it’s for and, where past launches allow an estimate, the path it is likely "
             "to take. Choose what a launch is for, or its rocket, to narrow the list.",
             *([f"{rec.years[rec.newest.year][0]:,} rockets have set off for orbit in {rec.newest.year}, and {rec.years[rec.newest.year][1]:,} failed. "
                "Past launches, how reliable each rocket is and what went wrong on each failure have pages of their own."] if rec else []),
             "Launch dates often slip, so each one says how firm it is. Dates come from Launch Library 2. The likely orbits are SatTrack’s own "
             "estimates, from where earlier launches from the same site went."])


def every_launch(d):
    h = d.get("launch_history")   # app/core/launch_history.py; None before the pipeline has published past launches
    since = f"{_n(h.flights)} launches since {h.first_year}" if h is not None else "Every launch since 1957"
    return ("Every rocket launch since 1957: search, filter and map · SatTrack",
            f"Search {since[0].lower() + since[1:]} by rocket, satellite, launch site, country or date. See where each was going and what is still up there.",
            "Every launch since 1957",
            [f"{since}, from Sputnik to the latest: what flew, on which rocket, from where, and how it ended.",
             "Search every year at once, or choose a year, a country, a launch site or a rocket, and see those launches climb from the globe. Each launch has a page "
             "of its own, with what it carried and what became of it.",
             "A second view counts who launched the most, year by year. The records are from GCAT, Jonathan McDowell’s catalogue of everything launched into space."])


def rockets(d):
    rec = d.get("launch_records")
    return ("Which rockets are most reliable? Every launch failure since 1957 · SatTrack",
            "Compare the rockets flying today, flight by flight, and see what went wrong on every launch that has failed since 1957.",
            "Rockets and failures",
            [_say(len(rec.rockets), "Compare the {n} rockets that flew in the past two years, flight by flight.") if rec else "Compare the rockets flying today, flight by flight.",
             _say(rec.failure_counts()["failed"], "Read why each of the {n} failed launches since 1957 went wrong, how high it got and what was lost.") if rec else "",
             "The causes are in the words of GCAT, Jonathan McDowell’s catalogue of everything launched into space."])


def soon(d):
    from app.core import explore_forecasts
    count = explore_forecasts.soon_count(d.get("forecasts"))
    return ("What is falling back to Earth? Re-entry forecasts · SatTrack",
            _join(_say(count, "{n} objects are forecast to re-enter soon." if count != 1 else "{n} object is forecast to re-enter soon."),
                  "See when and where each satellite or rocket body is expected to come down, and how uncertain that is."),
            "Coming down soon",
            [_join(_say(count, "{n} objects are" if count != 1 else "{n} object is") + " forecast to fall back into the atmosphere soon." if count else "",
                   "See when each is expected, and the stretch of its path where it could come down."),
             "Most burn up completely, but large pieces sometimes reach the ground. Nobody can say exactly where in advance: an object circles the "
             "Earth in about an hour and a half, so being a few hours out can mean the other side of the world.",
             "The forecasts are Space-Track’s own. Each object has a page with its margin of error, how its forecast has changed and what it is."])


def reentered(d):
    records, count = d.get("reentry_records"), d.get("reentry_recent_count")
    since = (f"{records.total:,} objects have come back from orbit since {records.first_year}." if records is not None and records.complete else "")
    return ("Satellites that fell back to Earth: when, where and how · SatTrack",
            _join(since or _say(count, "{n} objects came down in the last 12 months."),
                  "See what each was, when it came down and where, on a globe."),
            "Re-entered objects",
            [_join(since, _say(count, "{n} came down in the last 12 months." if since else "{n} objects came back down from orbit in the last 12 months."),
                   "See what each one was, how it came down and, when the place is on record, where."),
             "Most fell on their own as the thin upper air slowed them. Some were steered into an empty stretch of ocean, which is the safest way "
             "down for something big enough for pieces to survive.",
             "The records are from GCAT, Jonathan McDowell’s catalogue of everything launched into space, with recent falls from Space-Track’s "
             "final messages."])


def numbers(d):
    figures = d.get("lifecycle_figures") or {}
    first = figures.get("first_year")
    down = figures.get("came_down")
    said = f"{_n(down)} objects have come back down from orbit since {first}." if down and first else ""
    return ("Re-entries in numbers: how much comes back from orbit · SatTrack",
            _join(said, "See how many fall each year, how long they lasted, and whether they came down over land or sea."),
            "Re-entries in numbers",
            [_join(said, "See how that has changed year by year, how long objects stay up, and how much comes down over land or sea."),
             "Re-entry is how low orbits clean themselves. As more satellites go up, more come down, which makes it worth counting.",
             "Figures are from GCAT’s records, and you can download them."])


def close(d):
    s = d.get("close_pass_summary") or {}
    count, km = s.get("passes"), s.get("threshold_km")
    count = count if isinstance(count, int) else len(count) if count else None
    said = f"{_n(count)} close passes, within {km:g} km, in the latest screening." if count and km else ""
    return ("Close passes: which satellites come near each other · SatTrack",
            _join(said, "See which objects meet, when, how close and how sure that is. Not a collision warning."),
            "Close passes",
            [_join(said, "See which two objects are involved, when they meet, how close they come and how fast they pass."),
             "Objects in low orbit can meet at 10 km a second or more, so even a small piece of debris can destroy a satellite. "
             "This shows where orbit is crowded, and who is sharing it.",
             f"SatTrack compares the public orbits itself and shows the likely error beside each distance. {CAUTION}"])


def orbit_changes(d):
    return ("Which satellites changed orbit this week? · SatTrack",
            "See which satellites have climbed, dropped or shifted their orbit lately, by how much and when, worked out from public orbit data.",
            "Orbit changes",
            ["See which satellites have climbed, dropped or shifted their orbit lately, by how much and when.",
             "A change of orbit can mean a satellite is reaching its working height, making room for another, or being brought down.",
             "SatTrack finds these by comparing each satellite’s public orbits over time. It can show that an orbit changed, not why."])


def orbit_history(d):
    return ("The orbit history of a satellite · SatTrack",
            "See how one satellite’s height and orbit have changed over time, and when it moved, from public orbit data.",
            "Orbit history",
            ["See how one satellite’s height and orbit have changed over time, and when it moved.",
             "SatTrack works this out from the satellite’s public orbits, updated every six hours."])


def summary(d):
    figures = d.get("lifecycle_figures") or {}
    made, down, first = figures.get("catalogued"), figures.get("came_down"), figures.get("first_year")
    said = f"{_n(made)} objects have been catalogued in orbit since {first}, and {_n(down)} of them have come back down." if made and down and first else ""
    return (f"The history of satellites and space junk since {first or 1957} · SatTrack",
            _join(said, "See who owns the rest and how much is junk."),
            f"Everything put in orbit since {first or 1957}, and what became of it",
            [said, "See how orbit filled up: who owns the satellites, what they are for, which rockets carried them, how high they fly and how much is "
             "now junk. Most pages show both today and the change over time.",
             "The history comes from GCAT, Jonathan McDowell’s catalogue of space objects, and today’s orbits from Space-Track. "
             "The figures can be downloaded."])


def _view(title, heading, what, why, figure=None):
    def page(d):
        said = figure(d) if figure else ""
        return (f"{title} · SatTrack", _join(what, said), heading,
                [_join(what, said), why, "Counts are of objects in orbit now, from Space-Track and GCAT, with the change over the years on a tab of its own."])
    return page


VIEWS = {
    "constellations": _view("Satellite constellations: Starlink, OneWeb and more", "Satellite constellations",
                            "See the groups of near-identical satellites that work together, such as Starlink, and how many of each are working.",
                            "A few constellations now make up a large share of all working satellites, so they shape how busy orbit is.",
                            lambda d: _say(_groups(d, "constellations"), "{n} have working satellites.")),
    "systems": _view("Satellite systems: GPS, Galileo, weather and more", "Satellite systems",
                     "See the satellites of different kinds that work together on one service, such as GPS, Galileo or weather forecasting.",
                     "Phones, aircraft, ships and forecasts all rely on them.",
                     lambda d: _say(_groups(d, "systems"), "{n} have working satellites.")),
    "countries": _view("Which countries own the most satellites?", "Ownership by country",
                       "See which countries own the satellites in orbit, and the debris.",
                       "Ownership shows who depends on space, and who is answerable for what is left there.",
                       lambda d: _say(_groups(d, "countries"), "{n} countries and organisations own working satellites.")),
    "missions": _view("What are satellites for, and who runs them?", "Missions and operators",
                      "See what working satellites do, from communications to science, and which companies, governments and universities run them.",
                      "Most people use satellites every day without noticing. This shows which jobs they do.",
                      lambda d: _say(_groups(d, "operators"), "{n} operators have working satellites.")),
    "orbits": _view("How high do satellites fly? Orbits explained", "Orbits and altitudes",
                    "See how high satellites fly, from a few hundred kilometres up to 36,000 km and beyond, and how many are in each kind of orbit.",
                    "Height decides what a satellite can do: low ones see detail and answer quickly, high ones can stay over one place.",
                    lambda d: _say(_working(d), "{n} working satellites are counted.")),
    "launches": _view("Which rockets and launch sites put satellites in orbit?", "What launches left in orbit",
                      "See which rockets and launch sites put today’s satellites in orbit.",
                      "A handful of rockets now carry most satellites, which shows who can reach space and how often."),
    "junk": _view("How much space junk is there?", "Space junk",
                  "See how much of what circles the Earth is junk: dead satellites, spent rockets and debris, who left it and how high it is.",
                  "Junk can’t steer, and high up it can stay for centuries, so working satellites have to dodge it.",
                  lambda d: _say(((d.get("home_figures") or {}).get("tracked") or 0) - ((d.get("home_figures") or {}).get("working") or 0),
                                 "{n} tracked objects are not working satellites.")),
}


def sources(d):
    return ("Where SatTrack’s satellite data comes from · SatTrack",
            "Every source behind SatTrack: who publishes it, what it is used for and its licence. Orbits from Space-Track, history from GCAT, launches from Launch Library 2.",
            "Sources and credits",
            ["SatTrack takes its data from the original publishers wherever it can. Orbits are updated every six hours; catalogue details, "
             "groupings and radio frequencies once a day.",
             "Today’s orbits and re-entry forecasts come from the US Space Force through Space-Track.org. Launches, owners and history come from GCAT, "
             "by Jonathan McDowell. Constellations are grouped by CelesTrak, and upcoming launches come from Launch Library 2.",
             "This page lists every source, what it is used for and its licence, so you can check a figure or cite it."])


def faq(d):
    return ("Questions about satellites and SatTrack · SatTrack",
            "Short, sourced answers: what SatTrack shows, how accurate the positions are, what the orbits mean, and how to cite the data.",
            "Frequently asked questions",
            ["Short answers, with their sources, about satellites and about SatTrack: what it shows, how accurate the positions are, "
             "what the kinds of orbit mean, and how to cite the data.",
             "Where SatTrack’s own data has the figure, the answer uses it."])


def about(d):
    return ("About SatTrack: a free, open-source satellite tracker",
            "SatTrack is a free, independent and open-source satellite tracker. Who made it, where the code is, and how to report a problem.",
            "About SatTrack",
            ["SatTrack shows every publicly tracked object in Earth orbit on one live globe: working satellites, dead ones, rocket bodies and debris.",
             "It is an independent, open-source project, not affiliated with any space agency or operator. Anyone can read the code, report a "
             "mistake or suggest an idea on GitHub."])


def privacy(d):
    return ("Privacy: your choice on analytics, no adverts, no account · SatTrack",
            "Google Analytics runs only if you allow it. No adverts, no account. See what stays in your browser and what the server has to handle.",
            "Privacy",
            ["SatTrack uses Google Analytics only if you allow it, shows no adverts and needs no account.",
             "Your place, if you give one, stays in your browser: passes are worked out there. The maps, globes and pictures come from "
             "SatTrack’s own server, not from another company.",
             "This page says what else stays in your browser, what the server has to handle to send you a page, and how to ask a question."])


PAGES = {"/": home, "/sat_visualisation": tracker, "/passes": passes, "/events": events, "/events/launches": launches, "/events/launches/every": every_launch,
         "/events/launches/rockets": rockets,
         "/events/reentries/soon": soon, "/events/reentries/history": reentered, "/events/close-passes": close,
         "/events/orbit-changes": orbit_changes, "/events/orbit-history": orbit_history, "/explore": summary,
         "/explore/reentries": numbers, **{f"/explore/{k}": v for k, v in VIEWS.items()},
         "/sources": sources, "/faq": faq, "/about": about, "/privacy": privacy}
# one object's page under these: the parent's words, with the object's name or number in the title
ONE = {"/events/orbit-history": "Orbit history"}
REENTRY = "/events/" + "reentries"   # .../<SATCAT number>: one object's re-entry, with words of its own (app/core/reentry_pages.py)
LAUNCH = "/events/" + "launches"   # .../<launch number, as 1958-bet>: one launch, with words of its own (app/core/launch_pages.py; D-143)


def clean(path):
    return (path or "/").rstrip("/") or "/"


def parent(path):
    """(the page whose words an address uses, the SATCAT number or the launch in it, or None); (None, None) for an address
    the site doesn't have."""
    path = clean(path)
    if path in PAGES:
        return path, None
    base, _, last = path.rpartition("/")
    if base == LAUNCH and re.fullmatch(r"(19|20)[0-9]{2}-[a-z0-9-]{1,12}", last):
        return base, last
    return (base, int(last)) if (base in ONE or base == REENTRY) and re.fullmatch(r"[1-9][0-9]{0,8}", last) else (None, None)


def intro(path, d):
    """{title, description, heading, text, address} of an address, or None when the site has no such page."""
    base, satcat_id = parent(path)
    if base is None:
        return None
    if base in OWN_WORDS and satcat_id is not None:
        said = OWN_WORDS[base](satcat_id, d)
        return dict(zip(("title", "description", "heading", "text"), said), address=SITE + clean(path)) if said else None
    title, description, heading, text = PAGES[base](d)
    if satcat_id is not None:
        name = _name(satcat_id, d) or f"satellite {satcat_id}"
        title, heading = f"{ONE[base]}: {name} · {NAME}", f"{ONE[base]}: {name}"
        description = f"{name[0].upper()}{name[1:]}. {description}"
    return {"title": title, "description": description, "heading": heading, "text": [t for t in text if t], "address": SITE + clean(path)}


def _reentry(satcat_id, d):
    """The words of one object's re-entry page, or None when it has no forecast and hasn't come down."""
    from app.core import explore_forecasts, reentry_pages
    if d.get("forecasts") is None:
        return None
    at = explore_forecasts.now()
    subject = reentry_pages.subject(d["forecasts"], d.get("reentry_records"), satcat_id, at)
    return reentry_pages.object_words(subject, at) if subject else None


def _launch(slug, d):
    """The words of one launch's page, or None when there was no such launch."""
    from app.core import launch_pages
    return launch_pages.words(d.get("launch_history"), slug, launch_pages.now())


OWN_WORDS = {REENTRY: _reentry, LAUNCH: _launch}


def _name(satcat_id, d):
    forecasts = d.get("forecasts")
    found = forecasts.get(satcat_id) if forecasts is not None else None
    return found.get("name") if isinstance(found, dict) else None


def titles(d):
    """{address: title} for the browser tab as the visitor moves between pages without a reload (callback_navbar)."""
    return {path: page(d)[0] for path, page in PAGES.items()}


# ---- HTML ------------------------------------------------------------------------------------------------------------
def head_html(p):
    esc = html.escape
    out = [f'<meta name="description" content="{esc(p["description"])}">', f'<link rel="canonical" href="{esc(p["address"])}">',
           '<meta property="og:type" content="website">', f'<meta property="og:site_name" content="{NAME}">',
           f'<meta property="og:title" content="{esc(p["title"])}">', f'<meta property="og:description" content="{esc(p["description"])}">',
           f'<meta property="og:url" content="{esc(p["address"])}">']
    if p["address"] == SITE + "/":
        about_site = {"@context": "https://schema.org", "@type": "WebSite", "name": NAME, "url": SITE + "/", "description": p["description"]}
        # a data block: "<" is written as an escape so nothing in it can close the element
        out.append('<script type="application/ld+json">' + json.dumps(about_site, ensure_ascii=False).replace("<", "\\u003c") + "</script>")
    return "\n        ".join(out)


def intro_html(p):
    esc = html.escape
    here = p["address"][len(SITE):]
    links = "".join(f'<li><a href="{href}">{esc(words)}</a></li>' for href, words in LINKS if href != here)
    front = here == "/"
    return (f'<div id="st-intro" class="st-intro{" st-intro-front" if front else ""}"><div class="st-home st-page"><main>'
            f'<h1 class="st-page-title">{esc(p["heading"])}</h1>'
            + "".join(f"<p>{esc(t)}</p>" for t in p["text"])
            + '<noscript><p>The live parts of this page need JavaScript, which is switched off in your browser.</p></noscript>'
            f'</main><nav aria-label="Pages"><ul>{links}</ul></nav></div></div>')


def missing_html():
    links = "".join(f'<a class="x-chip" href="{href}">{html.escape(words)}</a>' for href, words in LINKS[:3])
    return ('<div class="x-frame"><main class="x-page" id="page-missing"><h1 class="x-ptitle">There’s no page at this address</h1>'
            '<p class="x-plede">It may have moved, or the link may have a mistake in it. Try the search box above, or one of these.</p>'
            f'<div class="x-sat-actions"><a class="x-cta" href="/">Go to the front page</a>{links}</div></main></div>')


def llms_txt(d):
    lines = [f"# {NAME}", "", f"> {home(d)[1]}", "", *[t + "\n" for t in home(d)[3]], "## Pages", ""]
    lines += [f"- [{page(d)[2].rstrip('.')}]({SITE}{path}): {page(d)[1]}" for path, page in PAGES.items() if _published(path, d) and path != "/"]
    lines += [f"- [Fleets]({SITE}/fleets): Constellations, satellite systems and operators, each with its satellites and how it has grown.",
              f"- [Satellite radio]({SITE}/radio): Amateur radio satellites, their frequencies and when they pass over you." if d.get("radio") is not None else "",
              f"- [Data and API]({SITE}/data): Every dataset as CSV or JSON, with definitions and an open API."]
    return "\n".join(x for x in lines if x is not None).rstrip() + "\n"


def _published(path, d):
    """Whether the data for an optional page is there (its address still answers without it, but nothing points to it)."""
    drawn = d.get("explore_html") or {}
    need = {"/events/launches": d.get("launches") is not None, "/events/launches/every": d.get("launch_history") is not None,
            "/events/launches/rockets": d.get("launch_records") is not None, "/events/close-passes": "close-passes" in drawn,
            "/events/orbit-changes": "orbit-changes" in drawn, "/events/orbit-history": "orbit-history" in drawn,
            "/events/reentries/soon": d.get("forecasts") is not None, "/events/reentries/history": "reentries" in drawn,
            "/explore/reentries": "reentries" in drawn}
    return need.get(path, True)


FONT = "fonts/ibm-plex-sans-latin-wght-normal.woff2"   # the text's own font (assets/02_ibm-plex-sans.css)


def install(app):
    """Give every page of `app` its head and intro, unknown addresses a 404, and the server /llms.txt. After the routes
    are registered; the wrapper sits on whatever interpolate_index is already there (app/core/lazy_grid.py)."""
    original = app.interpolate_index
    shell = Shell(app)
    # asked for at once, so the words are set in it from the start and don't move when it arrives
    font = f'\n        <link rel="preload" href="/assets/{FONT}" as="font" type="font/woff2" crossorigin>'

    def interpolate_index(**kwargs):
        p = intro(request.path, get_app_data()["data"]) if has_request_context() else None
        if p:
            kwargs["title"] = html.escape(p["title"])
            kwargs["metas"] = kwargs.get("metas", "") + "\n        " + head_html(p) + font
            kwargs["app_entry"] = intro_html(p) + kwargs.get("app_entry", "")
        return original(**kwargs)

    app.interpolate_index = interpolate_index

    @app.server.before_request
    def unknown_address():
        """Only Dash's catch-all: every other route answers for its own addresses."""
        if request.endpoint != "/<path:path>" or request.method not in ("GET", "HEAD"):
            return None
        base, satcat_id = parent(request.path)
        if base is None or (satcat_id is not None and base in OWN_WORDS and OWN_WORDS[base](satcat_id, get_app_data()["data"]) is None):
            return html_response(shell.document(f"Page not found · {NAME}", missing_html(), index=False), status=404)
        return None

    @app.server.route("/llms.txt")
    def llms():
        return Response(llms_txt(get_app_data()["data"]), mimetype="text/plain", headers={"Cache-Control": "no-cache"})

"""Launches' own page, /launches: the subject's way in (D-147).

The bar's Launches label opens it in one press. It is written by the server in full, like /fleets and /what-satellites-do,
so it reads with scripts off and a search engine gets the whole page. It is short on purpose: the next launch, counting
down (the front page's own words, app/core/home_stories.launch_story, kept going by the same script,
static/viewer/countdown.js), then a row for each of the subject's pages (app/core/topic_tabs.py) with one figure the app
already holds and what is there. It has no row of tabs: the rows are the list.
"""
import html

from flask import request

from app.core.addresses import LAUNCHES
from app.core.page_shell import SITE, Shell, html_response
from app.core.state import get_app_data

ROUTE = LAUNCHES
TITLE = "Rocket launches: live countdown and every launch since 1957 · SatTrack"
DESCRIPTION = ("The next rocket launch with a live countdown, the launches planned this month, every orbital launch since 1957, "
               "each rocket’s record and failures, and what launches left in orbit.")
HEADING = "Rocket launches"
LEDE = "What flies next, every launch since 1957, how each rocket has done, and what they all left in orbit."
NO_SCHEDULE = "The launch schedule isn’t available right now"
# one drawing per row, in the In orbit page's line style (app/core/explore_landing.ICON)
ICON = {
    "up": '<rect x="3.500" y="5" width="17" height="15" rx="2"/><path d="M3.500 10h17M8 3v4M16 3v4"/>',
    "every": '<circle cx="12" cy="12" r="8.500"/><path d="M12 7v5l3.500 2"/>',
    "rockets": '<path d="M12 2c4 3 5 8 5 12H7c0-4 1-9 5-12z"/><circle cx="12" cy="9.500" r="1.800"/><path d="M7 14l-3 4h4M17 14l3 4h-4M10 18v3M14 18v3"/>',
}
esc = html.escape


def _icon(key):
    """"Left in orbit" takes the In orbit page's own satellite drawing."""
    from app.core.explore_landing import ICON as LANDING
    return ICON.get(key) or LANDING["working"]


def _n(v):
    return f"{v:,}"


def _said(words):
    """A sentence with its **figures** in bold, as HTML."""
    return "".join(f"<strong>{esc(part)}</strong>" if i % 2 else esc(part) for i, part in enumerate(words.split("**")) if part)


def facts(data, at):
    """{tab key: the row's words as HTML, one figure each}: only what the app already holds. A figure the data cannot
    give leaves plain words, so a row is never missing while its page is there."""
    from app.core import launches as L
    b = lambda v: f"<b>{_n(v)}</b>"
    held = L.shown(data.get("launches"), at)
    soon = held.split(at)[0] if held is not None else []
    hist, rec = data.get("launch_history"), data.get("launch_records")
    tracked = (data.get("home_figures") or {}).get("tracked")
    return {
        "up": (f"{b(len(soon))} {'launch has' if len(soon) == 1 else 'launches have'} a date in the next {L.AHEAD_DAYS} days: "
               "each one’s site, purpose and likely orbit, on a globe" if soon
               else "Each planned launch’s site, purpose and likely orbit, on a globe"),
        "every": (f"{b(hist.flights)} launches since {hist.first_year}, to search by rocket, satellite, site, country or date"
                  if hist is not None else "Every launch since 1957, to search by rocket, satellite, site, country or date"),
        "rockets": (f"{b(rec.failure_counts()['failed'])} launches have failed since {min(rec.years)}: why each went wrong, "
                    "and the record of every rocket flying today" if rec is not None
                    else "Why each failed launch went wrong, and the record of every rocket flying today"),
        "left": (f"{b(tracked)} objects are in orbit today: the rockets and launch sites that put them there" if tracked
                 else "The rockets and launch sites that put today’s objects in orbit"),
    }


def next_html(data, at):
    """The next launch, in the front page's words (home_stories.launch_story): a heading that counts down while the
    launch has a time, the sentence under it, and the way to the schedule."""
    from app.core.addresses import UPCOMING
    from app.core.home_stories import launch_story
    s = launch_story(data, at)
    if s is None:
        return (f'<section class="le-next" id="le-next"><p class="le-name">Next launch</p><h2 id="le-next-title">{NO_SCHEDULE}</h2>'
                '<p id="le-next-said">Reload the page in a few minutes to try again. Past launches are below.</p></section>')
    count = s.get("count")
    attrs = f' data-net="{esc(count["net"])}" data-lead="{esc(count["lead"])}" data-about="{"1" if count["about"] else "0"}"' if count else ""
    if count:
        said = (f'<p class="st-gs-before" id="le-next-said"{" hidden" if count["passed"] else ""}>{_said(s["text"])}</p>'
                f'<p class="st-gs-after" id="le-next-after"{"" if count["passed"] else " hidden"}>{_said(s["after"])}</p>')
    else:
        said = f'<p id="le-next-said">{_said(s["text"])}</p>'
    return (f'<section class="le-next" id="le-next"><p class="le-name">Next launch</p><h2 id="le-next-title"{attrs}>{esc(s["heading"])}</h2>'
            f'{said}<a class="x-cta" id="le-next-go" href="{UPCOMING}">{esc(s["go"])}</a></section>')


def rows_html(data, at):
    from app.core.topic_tabs import SUBJECTS
    said = facts(data, at)
    return '<div class="x-lrows le-rows" id="le-rows">' + "".join(
        f'<a class="x-lrow" id="le-row-{key}" href="{esc(href)}"><svg class="x-lico" viewBox="0 0 24 24" aria-hidden="true">{_icon(key)}</svg>'
        f'<strong class="x-lname">{esc(label)}</strong><span class="x-lfact">{said[key]}</span></a>'
        for key, label, href in SUBJECTS["launches"][1]) + "</div>"


def render(data, at):
    return ('<div class="x-frame"><main class="x-page le-page" id="page-launches">'
            f'<h1 class="x-ptitle">{HEADING}</h1><p class="x-finding" id="le-lede">{esc(LEDE)}</p>'
            f'{next_html(data, at)}<h2 class="le-h" id="le-pages">Four ways into launches</h2>{rows_html(data, at)}'
            '<p class="x-cap" id="le-sources">Schedule: Launch Library 2 (The Space Devs). Past launches: GCAT, Jonathan McDowell’s '
            'catalogue. Objects in orbit: Space-Track. <a href="/sources">All sources</a></p></main></div>')


def register_launches_entry(app):
    """GET /launches. More specific than Dash's catch-all route, so it takes the address; the pages under it stay Dash's."""
    server, shell = app.server, Shell(app, script="launches.js")

    @server.route(ROUTE, strict_slashes=False)
    def launches_entry():
        from app.core import launches as L
        text = shell.document(TITLE, render(get_app_data()["data"], L.now()), description=DESCRIPTION, canonical=f"{SITE}{ROUTE}", current="nav-launches")
        return html_response(text, request.headers.get("If-None-Match"))

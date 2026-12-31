"""Re-entries' own page, /re-entries: the subject's way in (UX rule N8, D-148).

The same page as Launches' (app/core/entry_page.py has what they share): the bar's Re-entries label opens it in one press
and the server writes it in full. Its focal thing is the next object to fall, in the front page's own words
(app/core/home_stories.down_story): when it is expected and how far out that could be. Nothing counts down: a forecast
that is hours wide either way would look far surer than it is as a clock. Then a row for each re-entry page the data in
use has, with one figure the app already holds.
"""
from app.core import entry_page
from app.core.addresses import COMING_DOWN, REENTRIES
from app.core.entry_page import b, esc, said
from app.core.explore_landing import ICON as LANDING

ROUTE = REENTRIES
TITLE = "Re-entries: what is falling to Earth, and all since 1957 · SatTrack"
DESCRIPTION = ("Which satellites and rocket stages are about to fall back to Earth, with how sure each forecast is; every "
               "re-entry since 1957 with a page of its own; and the numbers, year by year.")
HEADING = "Re-entries from orbit"
LEDE = "What is about to fall back to Earth, everything that has come down since 1957, and how the numbers have changed."
NONE_OPEN = "No object has an open re-entry forecast right now"
NO_FORECASTS = "Re-entry forecasts aren’t available right now"
# one drawing per row, in the In orbit page's line style; Coming down soon takes that page's own drawing of a re-entry
ICON = {
    "soon": LANDING["reentries"],
    "history": '<rect x="4" y="3.500" width="16" height="17" rx="2"/><path d="M8 8.500h8M8 12h8M8 15.500h5"/>',
    "numbers": '<path d="M3 20h18M3 20V4"/><path d="M5.500 9c3 0 3.500 3 6.500 3s3-5 5.500-5 2 2 3.500 2"/>',
}


def now():
    from app.core import explore_forecasts
    return explore_forecasts.now()


def pages():
    """(key, label, address) of the re-entry pages the data in use has, in the tabs' order."""
    from app.core.topic_tabs import SUBJECTS
    from app.layouts.layout_navbar import events_links
    there = {href for _, _, href in events_links()}
    return [tab for tab in SUBJECTS["reentries"][1] if tab[2] in there]


def facts(data, at):
    """{tab key: the row's words as HTML, one figure each}: only what the app already holds. A figure the data cannot
    give leaves plain words, so a row is never missing while its page is there."""
    F, records, recent = data.get("forecasts"), data.get("reentry_records"), data.get("reentry_recent_count")
    open_now = len(F.soon(at)) if F is not None else 0
    whole = records is not None and records.complete and records.total and records.first_year
    return {
        "soon": (f"{b(open_now)} {'object has' if open_now == 1 else 'objects have'} an open forecast: when each is expected, "
                 "its margin of error and where it could come down" if open_now
                 else "When each object is expected, its margin of error and where it could come down"),
        "history": (f"{b(records.total)} objects have come back since {records.first_year}, each with a page: what it was, when and where"
                    if whole else "What each object that came back was, when it fell and where, each with a page"),
        "numbers": (f"{b(recent)} came down in the last 12 months: how many fall each year, how long they lasted, land or sea"
                    if recent else "How many fall each year, how long they lasted, and whether over land or sea"),
    }


def next_html(data, at):
    """The next one to fall, in the front page's words: its name, when it is expected, the margin either side and what
    that margin means. No countdown."""
    from app.core.home_stories import down_story
    if data.get("forecasts") is None or "reentries" not in data.get("explore_html", {}):
        return entry_page.focal("Next to fall", NO_FORECASTS, '<p id="le-next-said">Reload the page in a few minutes to try again.</p>')
    s = down_story(data, at)
    late = data["forecasts"].next_down(data["forecasts"].soon(at), at) if s is None else None
    if late is not None:   # every open forecast's time has passed, but not its margin: it may be down already
        due, window = late["last"]["due"], late["last"]["window"] or 0
        give = f"{round(window / 60)} hours" if window >= 90 else f"{round(window)} minutes"
        day = "today" if due.date() == at.date() else f"on {due.day} {due:%B}"
        text = f"It was expected at about **{due:%H:%M} UTC {day}**, **±{give}**. That margin hasn’t run out, so it may be down already or still in orbit."
        count = len(data["forecasts"].soon(at))
        return entry_page.focal("Next to fall", f"{late['name']} is due to fall back to Earth", f'<p id="le-next-said">{said(text)}</p>',
                                (f"See all {count} re-entry forecasts" if count > 1 else "See the re-entry forecast", COMING_DOWN))
    if s is None:
        return entry_page.focal("Next to fall", NONE_OPEN, '<p id="le-next-said">Forecasts are issued in an object’s last days in orbit, and '
                                'SatTrack collects them every six hours.</p>', ("See the re-entry forecasts", COMING_DOWN))
    text = s["text"] if "±" in s["text"] else s["text"] + " The forecast gives no margin of error."
    return entry_page.focal("Next to fall", s["heading"], f'<p id="le-next-said">{said(text)}</p>', (s["go"], COMING_DOWN))


def render(data, at):
    listed = pages()
    credit = ". ".join((data["forecasts"].attribution if data.get("forecasts") is not None else None) or ["Re-entry forecasts: USSPACECOM via Space-Track.org"])
    return entry_page.page("page-reentries", HEADING, LEDE, next_html(data, at),
                           f"{entry_page.count_words(len(listed))} into re-entries" if listed else "",
                           entry_page.rows(listed, facts(data, at), ICON) if listed else "",
                           f"{esc(credit.replace('TIP messages', 're-entry messages'))}. Past re-entries: GCAT, Jonathan McDowell’s catalogue.")


def register_reentries_entry(app):
    entry_page.register(app, ROUTE, "reentries_entry", "nav-reentries", TITLE, DESCRIPTION, render, now)

"""The Events page at /events (owner's pick A of the Events entry options, 22 Dec 2026; D-112).

The breadcrumb, the title and one line on what Events holds, then one card per kind of event (app/core/events_entry.py
cards), drawn with the front page's story cards (app/layouts/layout_home.py story_card, assets/06_home.css): picture
with its pill, big figure, label, one sentence, two small figures as full-width rows and a full-width button, every
block the front page's set height (the sentence three lines here), so the cards are one height and line up, side by
side from 1000 px and stacked below (owner, 22 Dec 2026). With no card to draw the page says so plainly. Then the
sources line.
"""
from dash import dcc, html

from app.core.sources import CAUTION, DATA_SOURCES
from app.core.state import get_app_data

TITLE = "Events"
SUBTITLE = "What is coming down, what is passing close, and which satellites changed orbit."
NONE = ("There are no events to show right now: today's data has no re-entry forecasts, close passes or orbit "
        "changes.")


def credits(cards):
    """The publishers of the cards shown: Space-Track with the conjunction caution, and GCAT (CC BY 4.0) when the
    Re-entries card shows its history (the site's credit wording, app/core/sources.py)."""
    used = {name for c in cards for name in c.get("sources", [])}
    lines = [html.P(f"Orbits and re-entry forecasts: {DATA_SOURCES[0][1]}. {CAUTION}", id="events-caution")]
    tail = [dcc.Link("Sources", href="/sources", className="st-home-link")]
    if "GCAT" in used:
        tail = [f"Re-entry history: {DATA_SOURCES[1][1]}, CC BY 4.0 · "] + tail
    lines.append(html.P(tail))
    return html.Footer(lines, className="st-fp-credits", id="events-sources")


def create_events_entry_layout():
    from app.core.events_entry import cards as event_cards
    from app.core.explore_forecasts import now
    from app.layouts.layout_home import story_card
    cards = event_cards(get_app_data()["data"], now())
    head = html.Section([
        html.P([dcc.Link("SatTrack", href="/", className="st-home-link"), " / Events"], className="st-ev-crumbs",
               id="events-crumbs"),
        # x-ptitle: the class every Events and Explore page's heading has (the E2E checks find a page's heading by it)
        html.H1(TITLE, className="st-page-title x-ptitle", id="events-title"),
        html.P(SUBTITLE, className="st-home-lede", id="events-lede"),
    ], className="st-page-head")
    body = (html.Div([story_card(c, "events-card") for c in cards],
                     className=f"st-fp-stories st-ev-cards st-fp-n{len(cards)}", id="events-cards")
            if cards else html.P(NONE, className="st-home-lede", id="events-none"))
    # Passes joins Events (minimalist redesign, D-121): the Tools menu that held Passes over me is gone
    passes = html.P([dcc.Link("Passes over you", href="/passes", className="st-home-link", id="events-passes"),
                     ": when the ISS and other satellites cross your sky, worked out for your place."],
                    className="st-ev-passes", id="events-passes-line")
    return html.Div([head, body, passes, credits(cards)], className="st-home st-page st-events", id="page-events")

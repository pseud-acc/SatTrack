"""The Events page at /events (owner's pick A of the Events entry options, 22 Dec 2026; D-112): one card per kind of
event, in the front page's story-card style (app/layouts/layout_home.py story_card): Re-entries (amber), Close
passes (red) and Orbit changes (green). Each card has a big figure, its label, one sentence, two small figures and a
button to its section.

Every figure and sentence is worked out here from the app's data, as on the front page (app/core/home_now.py): a card
is drawn only while its page is (the Events menu's own conditions, app/layouts/layout_navbar.py) and its data is held;
a sentence or small figure the data can't give is left out, never typed in, and every link goes to a page the app
draws (the no-dead-controls rule).

- Re-entries: Space-Track's re-entry forecasts (D-077), counted as the Re-entries "Soon" list counts them, and GCAT's
  re-entry history (the reentry_summary dataset, D-064), counted as Re-entries in numbers counts it.
- Close passes: the passes still to come in SatTrack's latest close-pass screen (D-097/D-098), as the front page's Next
  card counts them, with the screen's own window and cut-off.
- Orbit changes: the likely manoeuvres of the last 7 days (D-092, D-102), as the front page's Now card counts them;
  only while the Orbit changes pages are drawn (SATTRACK_ORBIT_CHANGES, D-107).
"""
from collections import Counter
from datetime import timedelta

NEXT_HOURS = 24   # the close passes counted: those in the next 24 hours, as on the home page (owner, 24 Dec 2026)

from app.core.home_now import _dist, _km, _n, _when

# How often the close-pass screen runs: every pipeline run (D-098), and the pipeline runs every 6 hours (EventBridge,
# D-078; CLAUDE.md "Data flow"). Not in the close_passes dataset, so it is stated here, with its sources.
RUN_EVERY_HOURS = 6


def reentry_totals(records, fallen=None):
    """What the Re-entries card needs from the reentry_summary dataset (GCAT's re-entries by year, type and how they
    came down), worked out once at start-up: every object that has come back down, the first year and the count per
    year, as Re-entries in numbers adds them up (app/core/explore_reentries.build). None without usable rows."""
    if not records:
        return None
    by_year = Counter()
    try:
        for r in records:
            by_year[int(r["descent_year"])] += int(r["object_count"])
    except (KeyError, TypeError, ValueError):
        return None
    if not by_year:
        return None
    # ... with the falls Space-Track confirms that GCAT hasn't listed yet, as Re-entered objects counts them (D-138)
    for x in fallen.pending if fallen is not None else ():
        by_year[int(x["date"][:4])] += 1
    return {"total": sum(by_year.values()), "first_year": min(by_year), "by_year": dict(by_year)}


def _plural(n, one, many):
    return one if n == 1 else many


def reentries_card(data, at):
    """Re-entries: the objects forecast to come down soon and the next one down, with GCAT's history as the small
    figures. Drawn while the "Coming down soon" page is (the re-entry pages with forecasts published); None otherwise."""
    forecasts = data.get("forecasts")
    if "reentries" not in data.get("explore_html", {}) or forecasts is None:
        return None
    soon = forecasts.soon(at)
    # the first forecast still in the future: soon() is soonest first, and one whose time has passed is not "next"
    nxt = next((o for o in soon if o["last"]["due"] >= at), None)
    say = ["Next down: ", (nxt["name"], True), f", around {_when(nxt['last']['due'], at)}."] if nxt else None
    small = []
    totals = data.get("reentry_totals")
    if totals:
        small.append({"icon": "down", "figure": _n(totals["total"]),
                      "words": f"objects have come back down since {totals['first_year']}",
                      "href": "/events/reentries/history"})   # Re-entered objects (owner, 22 Dec 2026)
        year = at.year - 1   # the last full year
        if totals["by_year"].get(year):
            small.append({"icon": "calendar", "figure": _n(totals["by_year"][year]), "words": f"came down in {year}",
                          "href": "/explore/reentries"})   # Re-entries in numbers, under History (owner, 24 Dec 2026)
    return {"key": "reentries", "tense": "Re-entries", "art": "reentry", "figure": _n(len(soon)),
            "label": _plural(len(soon), "object", "objects") + " forecast to come down soon", "say": say,
            # the figure and the button open the dated records, Coming down soon, not the aggregate numbers page
            # (owner, 22 Dec 2026: "its odd that clicking on reentries take you to explore"; D-115)
            "small": small, "go": "See what's coming down", "href": "/events/reentries/soon",
            "sources": ["Space-Track"] + (["GCAT"] if totals else [])}


def close_passes_card(data, at):
    """Close passes: the pairs passing in the next 24 hours and the closest of them (owner, 24 Dec 2026: "in the next 24
    hours", no "screen" in visitor text), with the window and cut-off as the small figures. Drawn while the Close
    passes page is and its dataset is held."""
    cp = data.get("close_pass_summary")
    if "close-passes" not in data.get("explore_html", {}) or not cp:
        return None
    ahead = [miss for t, miss in cp.get("passes", []) if at <= t < at + timedelta(hours=NEXT_HOURS)]
    km, hours = cp.get("threshold_km"), cp.get("window_hours")
    span = f"in the next {NEXT_HOURS} hours"
    misses = [m for m in ahead if m is not None]
    small = []
    if hours:
        small.append({"icon": "clock", "figure": f"{hours:g} h", "words": f"ahead, screened every {RUN_EVERY_HOURS} hours",
                      "href": "/events/close-passes"})
    if km:
        small.append({"icon": "target", "figure": _km(km), "words": "cut-off for a close pass",
                      "href": "/events/close-passes"})
    return {"key": "close", "tense": "Close passes", "art": "passes", "figure": _n(len(ahead)),
            "label": f"{_plural(len(ahead), 'pair passing', 'pairs passing')} {f'within {_km(km)}' if km else 'close'} {span}",
            "say": ["The closest still to come misses by ", (_dist(min(misses)), True), "."] if misses else None,
            "small": small, "go": "See close passes", "href": "/events/close-passes", "sources": ["Space-Track"]}


def orbit_changes_card(data):
    """Orbit changes: the likely manoeuvres of the 7 days before the recent-manoeuvres file was made (as the Orbit
    changes page's "Last 7 days" and the front page's Now card count them), with links to its two tabs. Drawn only
    while its pages are (SATTRACK_ORBIT_CHANGES) and the file is held."""
    drawn = data.get("explore_html", {})
    s = data.get("orbit_change_summary")
    if "orbit-changes" not in drawn or not s:
        return None
    since = s["generated_at"] - timedelta(days=7)
    week = [sid for t, sid in s["events"] if since <= t <= s["generated_at"]]
    moved = len(set(week))
    small = [{"icon": "sat", "figure": _n(moved), "words": _plural(moved, "satellite moved", "satellites moved"),
              "href": "/events/orbit-changes"}]
    if "orbit-history" in drawn:
        small.append({"icon": "chart", "figure": "History", "words": "one satellite’s orbit over time",
                      "href": "/events/orbit-history"})
    return {"key": "orbit", "tense": "Orbit changes", "art": "moves", "figure": _n(len(week)),
            "label": _plural(len(week), "orbit change", "orbit changes") + " this week",
            "say": ["Satellites that ", ("raised, lowered or moved", True), " their orbit in the last 7 days."],
            "small": small, "go": "See orbit changes", "href": "/events/orbit-changes", "sources": ["Space-Track"]}


def cards(data, at):
    """The cards in the menu's order, Re-entries, Close passes, Orbit changes; each only when it can be drawn."""
    return [c for c in (reentries_card(data, at), close_passes_card(data, at), orbit_changes_card(data)) if c]

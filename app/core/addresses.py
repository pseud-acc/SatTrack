"""Where the pages that moved with the menu by topic live now, and where their old addresses lead (D-147).

Until 2.54 a page's address began with the menu label that held it: /events/... and /explore/.... The menu is now by
topic, so Launches, Re-entries and In orbit each hold their own pages: /launches/..., /re-entries/..., /in-orbit/....
The Events page is retired; its address leads to the front page, whose story cards cover the same ground.

MOVED and UNDER are the one list. moved_to() answers from them (run_app.py redirects before Dash renders: 301 for GET
and HEAD, 308 for anything else), and tests/app/test_addresses.py walks the same list, so an address added here is
tested. Every redirect is one hop: the addresses that already redirected before 2.55 (LEGACY) go straight to today's.
"""
import re

IN_ORBIT, LAUNCHES, REENTRIES = "/in-orbit", "/launches", "/re-entries"
UPCOMING = LAUNCHES + "/upcoming"   # Coming up; /launches itself is the subject's way in (app/core/launches_entry.py)
LEFT_IN_ORBIT = LAUNCHES + "/left-in-orbit"
COMING_DOWN = REENTRIES + "/soon"   # Coming down soon; /re-entries itself is the subject's way in (app/core/reentries_entry.py)
BY_COUNTRY = LAUNCHES + "/every?view=countries"   # who launched the most: a view of Every launch (D-143)
VIEWS = ("constellations", "systems", "countries", "missions", "orbits", "junk")   # the In orbit pages that kept their names

# old address: new address, for the pages of 2.54
MOVED = {
    "/events": "/",
    "/events/launches": UPCOMING,
    "/events/launches/every": LAUNCHES + "/every",
    "/events/launches/rockets": LAUNCHES + "/rockets",
    "/explore/launches": LEFT_IN_ORBIT,
    "/events/reentries/soon": COMING_DOWN,
    "/events/reentries/history": REENTRIES + "/past",
    "/explore/reentries": REENTRIES + "/numbers",
    "/events/close-passes": IN_ORBIT + "/close-passes",
    "/events/orbit-changes": IN_ORBIT + "/orbit-changes",
    "/events/orbit-history": IN_ORBIT + "/orbit-history",
    "/explore": IN_ORBIT,
    **{f"/explore/{view}": f"{IN_ORBIT}/{view}" for view in VIEWS},
}
# addresses that redirected before 2.55 (D-108, D-114, D-123): each straight to where its page is today
LEGACY = {
    "/events/reentries": REENTRIES + "/numbers",
    "/explore/reentries/soon": COMING_DOWN,
    "/explore/reentries/history": REENTRIES + "/past",
    "/explore/close-passes": IN_ORBIT + "/close-passes",
    "/explore/operators": IN_ORBIT + "/missions",
}
# one item's page: (old address up to the item, new address up to the item). The item is one part of the address (a launch
# number or its calendar file, a catalogue number), kept as it is. The first that fits is used.
UNDER = (
    ("/events/launches/", LAUNCHES + "/"),
    ("/events/reentries/soon/", REENTRIES + "/"),
    ("/explore/reentries/soon/", REENTRIES + "/"),
    ("/events/reentries/", REENTRIES + "/"),
    ("/explore/reentries/", REENTRIES + "/"),
    ("/events/orbit-history/", IN_ORBIT + "/orbit-history/"),
)
OLD_OVER_TIME = re.compile(r"(^|&)view=over-time(&|$)")   # Launches' Over time tab, once under History (D-143)


def moved_to(path, query=""):
    """The new address of an old one, the query string kept (the browser keeps the #hash itself); None for an address
    that has not moved. A trailing slash is ignored."""
    path = (path or "").rstrip("/")
    tail = f"?{query}" if query else ""
    if path == "/explore/launches" and OLD_OVER_TIME.search(query or ""):
        return BY_COUNTRY
    new = MOVED.get(path) or LEGACY.get(path)
    if new:
        return new + tail
    for old, to in UNDER:
        item = path[len(old):]
        if path.startswith(old) and item and "/" not in item:
            return to + item + tail
    return None


def before(page, one_item=False):
    """The address a page had before it moved, or its own address if it never did. What the visit count saves a page
    under (app/core/visit_count.py), so a page's count carries on in one series across the move. one_item: the page of
    one launch, object or satellite under `page`; one object's re-entry had a group of its own."""
    if page == IN_ORBIT + "/growth":   # new with D-153, never at an old address: saved beside its sister pages, so the report names it as it names them
        return "/explore/growth"
    if one_item and page == REENTRIES:
        return "/events/reentries"
    if one_item and page == LAUNCHES:   # one launch's page was counted with Coming up, and still is
        return "/events/launches"
    return next((old for old, new in MOVED.items() if new == page and new != "/"), page)


def examples():
    """[(old address, new address)]: every entry of the list, with one real-looking item for each kind of item page.
    What the redirect test asks for and what D-147's table lists."""
    items = {"/events/launches/": "1958-bet", "/events/orbit-history/": "25544"}
    return (list(MOVED.items()) + list(LEGACY.items())
            + [(old + items.get(old, "25544"), to + items.get(old, "25544")) for old, to in UNDER]
            + [("/events/launches/abc-123.ics", LAUNCHES + "/abc-123.ics")])

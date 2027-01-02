"""Whether a visitor can see something on the re-entry pages once the page has stopped moving."""
PLACES = """(s) => { const r = document.querySelector(s).getBoundingClientRect(), S = window.sattrackReentries;
    return { top: r.top, bottom: r.bottom, bar: document.querySelector('.st-topbar').getBoundingClientRect().bottom,
        low: innerHeight - (parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--st-tabs-h')) || 0),
        scrollY, page: document.documentElement.scrollHeight, moving: S && S.moving }; }"""


def arrived(page):
    """Wait until the page says its scroll has ended (static/viewer/reentries.js travel). Two equal readings of scrollY prove
    nothing: a busy runner can hold a smooth scroll still for a second."""
    page.wait_for_function("() => window.sattrackReentries && !window.sattrackReentries.moving", timeout=20_000)


def in_sight(page, selector):
    """The whole of it lies between the top bar and, on a phone, the bottom tabs. If not, the failure says where it was."""
    arrived(page)
    at = page.evaluate(PLACES, selector)
    assert at["top"] >= at["bar"] - 1 and at["bottom"] <= at["low"] + 1, f"{selector} is out of sight: {at}"
    return True

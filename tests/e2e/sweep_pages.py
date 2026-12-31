"""The site sweep's table (D-145): which pages tests/e2e/test_site_sweep.py visits, and at which window sizes.

Nothing here needs a browser, so tests/app/test_site_sweep_pages.py can check the table against the app's own list of
pages and against the stylesheets.

PAGES
    The sweep reads the pages from the running app: /sitemap.xml (app/core/satellite_page.py site_paths) and /llms.txt
    (app/core/page_intro.py menu: the bar's menus and the footer). A page of a kind listed in FAMILIES below joins by
    itself (a new dataset under /data, a new guide under /for). A page of a new kind needs one line in FAMILIES; until
    it has one, the fast test and the sweep both fail and name it. The thousands of pages for one satellite, launch,
    re-entry, fleet or operator are visited through one real example of each (EXAMPLES).

SIZES (rule 3 of D-145)
    One window width in every layout a page has: 320 px, then the first width of each wider layout, which is where that
    layout is tightest. A layout change point is a width where an @media or @container rule that touches the page starts
    or stops applying. Each stylesheet's change points are in STYLES, as window widths, with the rule they come from; a
    family names the stylesheets whose rules reach its pages (found by asking the browser which rules match an element
    of the page, Dec 2026). A layout less than 8 px wide (760 to 767 px, say) gets no size of its own.

    Every page has the shell's two (SHELL): 768 px, where the phone's tabs along the bottom become the bar's labels and
    the page's padding changes, and 1200 px, where Bootstrap's headings stop growing. The bar's own change points (340,
    360, 900, 1024, 1100 px and the short-screen rule) move only parts of the bar, which is the same on every page, so
    they are swept on one page of each kind (BAR_PAGES), not on all of them.

    Heights follow the width (HEIGHT_FOR): the narrowest supported phone is 320 x 568. A page whose own rules depend on
    the height names the extra sizes (`also`). From the bug history: the owner's reports name devices, not sizes, except
    the constellation cards at 340 px (a rule in STYLES), so the one size added is the owner's phone (OWNER_PHONE), on
    the tracker and the front page.

KNOWN
    A page and size that fails today, as a strict expected failure: it must fail (the sweep says so if it starts to
    pass), and the entry names what is wrong. Fixing the page removes the entry.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SHELL = (768, 1200)
# The bar's own layouts: assets/04_shell.css max-width 339.98, 359.98, 767.98, 899.98, 1023.98 and 1099.98 px, and the
# phone on its side (under 768 px wide and under 500 px high: the labels go back into the bar).
BAR = (340, 360, 768, 900, 1024, 1100)
LANDSCAPE = (740, 360)
BAR_PAGES = ("/events", "/fleets")   # a page Dash draws and one the server writes
# The owner's phone: 412 px wide with its text at 115%, which lays out as about 369 px (tests/e2e/test_floating_no_overlap.py).
# Most of the phone problems in the bug history were seen on it, on the tracker and the front page.
OWNER_PHONE = (369, 800)


def upto(n):
    """@media (max-width: n px), n whole or n.98: the wider layout starts at the next whole pixel."""
    return int(n) + 1


def frame(n):
    """@container (max-width: n px) on .x-frame or .st-la, which are as wide as the window (measured, 31 Dec 2026)."""
    return n + 1


def inner(n):
    """@container (max-width: n px) on a container inside the page's padding (cp, oc, fe, fp): the window less 32 px
    below 768 px and less 64 px from there (measured, 31 Dec 2026: 767 -> 703, 768 -> 704, 1366 -> 1302)."""
    return n + 33 if n + 32 < 768 else n + 65


# stylesheet -> {the number in its rule: the first window width of the wider layout}. Every width an @media or @container
# rule of these stylesheets names is here (tests/app/test_site_sweep_pages.py fails when a stylesheet gains one), so a
# new change point is a line to add, and then to give to the families whose pages it reaches.
STYLES = {
    "06_home.css": {599.98: upto(599.98), 760: upto(760)},
    "08_home_stories.css": {359.98: upto(359.98), 767.98: 768, 768: 768, 1000: upto(1000), 1200: 1200},   # and heights 520, 740: test_home.py
    "08_what_satellites_do.css": {359.98: upto(359.98), 767.98: 768, 768: 768, 1000: 1000, 1180: upto(1180)},   # and heights 599, 679, 839
    # static/viewer. Its time bar's container rules (400, 560, 720, 720.02, 790) follow the bar's own width, which
    # changes with what is playing: tests/e2e/test_timebar.py holds them.
    "viewer.css": {576: upto(576), 576.02: 577, 577: 577, 600: upto(600), 767.98: 768, 768: 768, 1100: 1100},
    "05_panel.css": {767.98: 768, 900: upto(900)},   # 900 only with (max-height: 420px): the phone on its side
    "14_list.css": {360: upto(360), 640: upto(640)},
    "passes.css": {768: 768, 1100: 1100},   # static/passes
    "08_launches.css": {350: frame(350), 359: upto(359), 420: frame(420), 700: frame(700), 900: frame(900), 1050: frame(1050)},
    "08_launch_history.css": {360: upto(360), 820: upto(820), 1000: upto(1000), 1100: 1100},
    "08_explore.css": {700: frame(700)},
    "08_explore_landing.css": {700: frame(700)},
    "08_explore_faq.css": {700: frame(700)},
    "08_explore_forecasts.css": {700: frame(700)},
    "08_explore_countries_orbits.css": {700: frame(700)},
    "08_explore_over_time.css": {560: frame(560), 700: frame(700)},
    "08_explore_panels.css": {559: upto(559)},
    "08_explore_more.css": {340: frame(340), 385: frame(385), 480: frame(480), 700: frame(700), 701: frame(700), 820: frame(820), 1007: frame(1007)},
    "08_explore_reentries.css": {480: frame(480), 520: frame(520), 700: frame(700)},
    "08_explore_reentry_pages.css": {330: frame(330), 700: frame(700), 900: frame(900)},
    # its named container cp is inside the padding; the unnamed rules (700, 701 and 1100) answer to .x-frame
    "08_explore_close_passes.css": {520: inner(520), 600: inner(600), 700: (frame(700), inner(700)), 701: (frame(700), inner(700)), 760: upto(760),
                                    860: inner(860), 900: inner(900), 980: inner(980), 1000: upto(1000), 1100: frame(1100), 1160: inner(1160)},
    "08_explore_orbit_changes.css": {420: upto(420), 600: inner(600), 900: 900},
    "08_fleets.css": {359.98: upto(359.98), 480: upto(480), 599.98: upto(599.98), 700: upto(700)},   # under 360: tighter table cells, swept at 320
    "08_fleets_entry.css": {760: inner(760), 900: inner(900), 1000: inner(1000)},
    "08_fleets_profile.css": {700: inner(700), 900: inner(900)},
    "08_satellite.css": {480: upto(480), 700: upto(700)},
    "08_data.css": {420: upto(420), 760: upto(760), 1100: upto(1100), 1280: upto(1280)},
    "08_radio.css": {350: upto(350), 640: upto(640), 1000: 1000},
    "08_who_for.css": {767.98: 768, 768: 768, 1180: upto(1180)},
    "08_topic_tabs.css": {767.98: 768},
    "05_intro.css": {768: 768},
    "12_analytics_choice.css": {767.98: 768},
    "04_shell.css": {339.98: 340, 359.98: 360, 767.98: 768, 768: 768, 899.98: 900, 1023.98: 1024, 1024: 1024, 1099.98: 1100},   # SHELL and BAR above
}


def at(stylesheet, *numbers):
    """The window widths for these rules of a stylesheet (the numbers as its rules give them)."""
    out = []
    for n in numbers:
        w = STYLES[stylesheet][n]
        out += list(w) if isinstance(w, tuple) else [w]
    return tuple(out)


NARROWEST = 320
THIN = 8   # a layout narrower than this many pixels gets no size of its own


def HEIGHT_FOR(width):
    """A usual height for the width: the narrowest supported phone (320 x 568), a phone, a tablet upright, a laptop."""
    return 568 if width <= 320 else 740 if width < 768 else 1024 if width < 1024 else 768


@dataclass(frozen=True)
class Family:
    """Pages that share a layout. `match` is a regular expression for the whole address (the query included). `leads`
    are visited at every size; the family's other pages hold other words in the same layout, so they are visited at the
    narrowest and the widest size only. With no `leads`, every page is one."""
    name: str
    section: str
    match: str
    points: tuple = ()        # the window widths where its layout changes: at(stylesheet, the numbers of the rules that reach it)
    also: tuple = ()          # extra (width, height) sizes, with a comment
    leads: tuple = ()
    server: str = "base_url"  # the conftest fixture that serves these pages
    ready: str = ""           # a JavaScript expression that is true once the page's own drawing is done
    sample_lacks: str = ""    # requests (a glob) for files the test sample doesn't hold, answered empty in the sweep

    def widths(self):
        points = sorted(set(self.points) | set(SHELL))
        kept = [p for i, p in enumerate(points) if i + 1 == len(points) or points[i + 1] - p >= THIN]
        return [NARROWEST] + [p for p in kept if p > NARROWEST]

    def sizes(self, path):
        widths = self.widths()
        if self.leads and path not in self.leads:
            return [(w, HEIGHT_FOR(w)) for w in (widths[0], widths[-1])]
        sizes = [(w, HEIGHT_FOR(w)) for w in widths]
        if path in BAR_PAGES:
            sizes += [(w, HEIGHT_FOR(w)) for w in BAR if w not in widths] + [LANDSCAPE]
        return sorted(set(sizes) | set(self.also))


VIEWER_READY = "!!(window.sattrackViewer && window.sattrackViewer.ready)"
FRAME = at("08_explore.css", 700)   # every page drawn inside .x-frame

# Which rules reach which page was found by asking the browser, on each page at 360 and 1366 px, which @media and
# @container rules have a selector that matches an element of the page (31 Dec 2026). A rule for a state one plain load
# doesn't show (a tab pressed, a drawer open) is left to that state's own test.
FAMILIES = (
    # ---- front: the front page and the site's own pages -----------------------------------------------------------
    # the front page's height rules (520 and 740 px high) are held by tests/e2e/test_home.py at ten sizes on three
    # servers; here one short window, the phone on its side
    Family("home", "front", r"/", at("06_home.css", 760) + at("08_home_stories.css", 359.98, 768, 1000, 1200)
           + at("08_what_satellites_do.css", 1000, 1180), also=(LANDSCAPE, OWNER_PHONE)),
    Family("text page", "front", r"/(sources|about|privacy)"),
    Family("questions", "front", r"/faq", FRAME + at("08_explore_faq.css", 700)),
    # ---- guides: Who it's for, What satellites do --------------------------------------------------------------------
    Family("who it's for", "guides", r"/for(/[a-z-]+)?", at("08_who_for.css", 768, 1180), leads=("/for", "/for/journalists", "/for/developers")),
    # its globe's height rules (599, 679 and 839 px high, from 768 px wide): a short laptop and the phone on its side
    Family("what satellites do", "guides", r"/what-satellites-do", at("08_what_satellites_do.css", 359.98, 768, 1180), also=((1366, 640), LANDSCAPE)),
    Family("one use", "guides", r"/what-satellites-do/[a-z-]+", at("08_what_satellites_do.css", 768, 1180), leads=("/what-satellites-do/navigation",)),
    # ---- tools: the tracker, Passes, Radio -------------------------------------------------------------------------
    # the tracker fills the window, so the short-screen rule of its panel (420 px high, to 900 px wide) is a layout too
    Family("tracker", "tools", r"/sat_visualisation(\?stations=1)?", at("viewer.css", 576, 600, 768, 1100) + at("05_panel.css", 767.98) + at("14_list.css", 640),
           also=(LANDSCAPE, OWNER_PHONE), leads=("/sat_visualisation",), ready=VIEWER_READY),
    Family("passes", "tools", r"/passes", at("passes.css", 768)),
    Family("radio", "tools", r"/radio", FRAME + at("08_radio.css", 350, 640, 1000)),
    # ---- events ----------------------------------------------------------------------------------------------------
    Family("events", "events", r"/events", at("06_home.css", 599.98)),
    Family("upcoming launches", "events", r"/events/launches", at("08_launches.css", 700, 900, 1050) + at("06_home.css", 760)),
    Family("rockets", "events", r"/events/launches/rockets", at("08_launches.css", 350, 359, 420, 700, 900, 1050) + at("06_home.css", 760)),
    Family("every launch", "events", r"/events/launches/every", at("08_launch_history.css", 360, 820, 1000, 1100)),
    Family("one launch", "events", r"/events/launches/(19|20)[0-9]{2}-[a-z0-9-]+", at("08_launch_history.css", 360, 820)),
    Family("coming down soon", "events", r"/events/reentries/soon", FRAME + at("08_explore_reentry_pages.css", 330, 700, 900)),
    Family("re-entered objects", "events", r"/events/reentries/history", FRAME + at("08_explore_reentry_pages.css", 330, 700)),
    # the sample has no height history for these objects (as tests/e2e/test_csp_enforced.py's re-entry page test notes)
    Family("one re-entry", "events", r"/events/reentries/[0-9]+", FRAME + at("08_explore_reentry_pages.css", 330, 700),
           sample_lacks="**/data/history/*.json"),
    # ---- close: close passes and orbit changes (a container of their own inside the page's padding) ---------------------
    Family("close passes", "close", r"/events/close-passes", FRAME + at("08_explore_close_passes.css", 520, 600, 700, 760, 860, 1000, 1100, 1160)),
    Family("orbit changes", "close", r"/events/orbit-changes", FRAME + at("08_explore_orbit_changes.css", 600), server="orbit_url"),
    Family("orbit history", "close", r"/events/orbit-history", FRAME, server="orbit_url"),
    # ---- history ---------------------------------------------------------------------------------------------------
    Family("history", "history", r"/explore", FRAME + at("08_explore_landing.css", 700)),
    Family("re-entries in numbers", "history", r"/explore/reentries", FRAME + at("08_explore_reentries.css", 480, 700)),
    Family("constellations", "history", r"/explore/constellations", FRAME + at("08_explore_more.css", 340, 700)),   # 340: the owner's report of 22 Dec
    Family("systems", "history", r"/explore/systems", FRAME + at("08_explore_more.css", 385, 700, 820)),
    Family("missions", "history", r"/explore/missions", FRAME + at("08_explore_more.css", 340, 480, 700, 1007) + at("08_explore_over_time.css", 700)),
    Family("history charts", "history", r"/explore/(countries|orbits)", FRAME + at("08_explore_countries_orbits.css", 700) + at("08_explore_over_time.css", 700)),
    Family("history lists", "history", r"/explore/(launches|junk)", FRAME + at("08_explore_more.css", 700)),
    # ---- fleets (the server with the fleets' full pages) -------------------------------------------------------------
    Family("fleets", "fleets", r"/fleets", FRAME + at("08_fleets.css", 599.98, 700) + at("08_fleets_entry.css", 760, 900, 1000) + at("08_satellite.css", 480),
           server="fleets_url"),
    Family("one fleet", "fleets", r"/fleets/(?!operator(/|$))[a-z0-9-]+", FRAME + at("08_fleets.css", 700) + at("08_fleets_profile.css", 700, 900)
           + at("08_satellite.css", 480, 700), leads=("/fleets/starlink",), server="fleets_url"),
    Family("operators", "fleets", r"/fleets/operator", FRAME + at("08_fleets.css", 700), server="fleets_url"),
    Family("one operator", "fleets", r"/fleets/operator/[a-z0-9-]+", FRAME + at("08_fleets.css", 480, 700) + at("08_satellite.css", 480, 700), server="fleets_url"),
    # ---- data ------------------------------------------------------------------------------------------------------
    Family("data", "data", r"/data", FRAME + at("08_data.css", 760, 1100, 1280)),
    Family("one dataset", "data", r"/data/(?!api$|cite$|dictionary$)[a-z_]+", FRAME + at("08_data.css", 420, 760, 1100, 1280) + at("08_fleets.css", 700),
           leads=("/data/objects",)),
    Family("data words", "data", r"/data/(api|cite|dictionary(/[a-z_]+)?)", FRAME + at("08_data.css", 760, 1100) + at("08_fleets.css", 700),
           leads=("/data/dictionary/objects", "/data/api", "/data/cite")),
    Family("one satellite", "data", r"/satellite/[0-9]+", FRAME + at("08_satellite.css", 480)),
)

# One real page of each kind that has thousands (each is in the sample: tests/app_data)
EXAMPLES = {
    # the two re-entry pages are the two kinds tests/e2e/test_explore_forecasts.py uses: one still forecast, one that has come down
    # the satellite is the first the sitemap lists (pages(), below): whichever the data holds
    "base_url": ("/events/launches/1958-bet", "/events/reentries/48572", "/events/reentries/6633"),
    "fleets_url": ("/fleets/starlink", "/fleets/gps", "/fleets/operator/21at"),
    "orbit_url": (),
}
# Addresses the sitemap holds in their thousands: only EXAMPLES and the menus' own links to them are visited
MANY = re.compile(r"/satellite/[0-9]+|/events/launches/(19|20)[0-9]{2}-[a-z0-9-]+|/events/reentries/[0-9]+|/fleets/(?!operator$)[a-z0-9-]+|/fleets/operator/[a-z0-9-]+")

SECTIONS = tuple(dict.fromkeys(f.section for f in FAMILIES))

# address -> a part of its own that must be drawn and shown at every size (the parts the tests this sweep replaced
# waited for before they measured: test_journeys' phone walk, test_privacy's page fit)
SHOWS = {"/": "#home-story-now", "/explore": "#explore-lifecycle", "/explore/missions": ".x-mgrid", "/explore/systems": ".x-scard",
         "/explore/junk": ".x-sqrow", "/explore/countries": ".x-ptitle", "/explore/launches": ".x-ptitle", "/faq": ".x-thead",
         "/sources": "#sources-caution", "/about": "#about-creator", "/privacy": "#privacy-date"}

# (address, "WIDTHxHEIGHT") -> what is wrong there today. Strict: the sweep fails if the page starts to fit.
# All of these were found by the sweep's first run (31 Dec 2026); none had a test at that size, or a check of that part.
_HIGH = "the key's label 'marked high interest' is a few px wider than its box (dt, assets/08_explore_reentry_pages.css)"
_HINT = "the globe's hint 'Each line is one launch at its real tilt...' is 10 px wider than its box (p.st-lv-hint, assets/08_launch_history.css)"
_NAME = "the rocket line-up cuts the name 'Chang Zheng' with an ellipsis (span.x-lu-name, assets/08_explore.css)"
KNOWN: dict[tuple[str, str], str] = {
    ("/events/reentries/soon", "320x568"): _HIGH,
    ("/events/reentries/soon", "331x740"): _HIGH,
    ("/events/reentries/history", "1200x768"): "the key's label 'fell on their own, not steered' is 8 px wider than its box (dt)",
    ("/events/launches/every", "821x1024"): _HINT,
    ("/events/launches/every", "1001x1024"): _HINT,
    ("/events/launches/every", "1100x768"): _HINT,
    ("/events/launches/every", "1200x768"): _HINT,
    # CI (Linux fonts) is the judge of a few px: 1958-bet at 821 fits there (it was 6 px over on Windows), and this one is over there only
    ("/events/reentries/48572", "1200x768"): "the lede 'Starlink internet satellite, SpaceX, Uni...' is 4 px wider than its box (p.x-plede)",
    ("/explore", "701x740"): "the four figures of the lifecycle (71,881 and the rest) are 4 px wider than their boxes (b)",
    ("/explore/launches", "320x568"): _NAME,
    ("/explore/launches", "701x740"): _NAME,
    ("/explore/launches", "768x1024"): _NAME,
}


def family_for(path):
    """The family of an address (its query included), or None for a page the table doesn't know."""
    for family in FAMILIES:
        if re.fullmatch(family.match, path):
            return family
    return None


def pages(section, server, sitemap_xml, llms_txt):
    """(the addresses of `section` that `server` serves, in order; the addresses no family knows). From the app's own
    two lists as that server gives them, and EXAMPLES."""
    site = "https://www.sattrackapp.com"
    found = [u[len(site):] or "/" for u in re.findall(r"<loc>([^<]+)</loc>", sitemap_xml) if u.startswith(site)]
    satellite = [p for p in found if re.fullmatch(r"/satellite/[0-9]+", p)][:1] if server == "base_url" else []
    found = [p for p in found if not MANY.fullmatch(p)] + satellite
    found += [u[len(site):] or "/" for u in re.findall(r"\]\((https://[^)\s]+)\)", llms_txt) if u.startswith(site)]
    found += EXAMPLES[server]
    found = list(dict.fromkeys(found))
    unknown = [p for p in found if family_for(p) is None]
    return [p for p in found if (f := family_for(p)) and f.section == section and f.server == server], unknown


def servers(section):
    return tuple(dict.fromkeys(f.server for f in FAMILIES if f.section == section))

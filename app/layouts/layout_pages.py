"""
The Explore, Sources and FAQ pages (D-059; owner's N2 choice of 28 Nov 2026: "less is more": Overview, Tracker, an
Explore menu, Sources and FAQ).

- Explore: a summary page and one page per view. Each is a host element that assets/09_explore.js fills with the view
  the server drew at start-up (app/core/explore_render.py, served at /explore/fragment/<view>). If the views could
  not be drawn, the pages fall back to the ranked tables built here from app/core/catalogue_summary.py.
- Sources: where each kind of data comes from, the required credits and the conjunction caution.
- FAQ: the questions and answers of app/core/explore_faq.py, fetched the same way; the six short answers built here
  are the fall-back.
- About (D-071): who made SatTrack, the GitHub repo and how to get in touch; one line points to Sources for the data.
- Privacy (D-137): what is counted, what stays in the browser, what the server and the hosting company handle. It
  follows the visitor count's setting, so it never says visits are counted when they aren't.
"""
from dash import html, dcc

from app.core.state import get_app_data
from app.core.catalogue_summary import VIEWS
from app.core.sources import CAUTION, DOCS, REGISTER
from app.core.version import build
from app.layouts.components.filters.orbit_filter import ORBIT_HELP

TRACKER = "/sat_visualisation"
MENU_TITLE = {"missions": "Missions and operators"}
MENU_TEXT = {"missions": "What the satellites are for, and who runs them."}
MERGED_VIEWS = {"operators": "missions"}   # the Operators page is part of Missions and operators (D-114); its old address redirects
ROWS = 25          # entries listed per Explore page; the rest are counted in a line under the table


def n(value):
    return f"{int(value):,}"


def explore_links():
    """(key, title, href, description) for the summary and each view: the Explore menu's items, in order."""
    out = [("summary", "Summary", "/in-orbit", "The catalogue at a glance.")]
    # Operators share the Missions page (D-114): one menu item, "Missions and operators"
    out += [(key, MENU_TITLE.get(key, title), f"/in-orbit/{key}", MENU_TEXT.get(key, text))
            for key, (title, text, _) in VIEWS.items() if key not in MERGED_VIEWS]
    out.append(("launches", "Launches", "/launches/left-in-orbit", "Launch sites and vehicles."))
    out.append(("junk", "Space junk", "/in-orbit/junk", "Inactive satellites, rocket bodies and debris."))
    if "reentries" in get_app_data()["data"].get("explore_html", {}):   # only when the re-entry data was published (D-075)
        out.append(("reentries", "Re-entries", "/re-entries/numbers", "Objects that have come back down to Earth."))
    return out


def _subnav(active):
    return html.Nav([dcc.Link(title, href=href, className="st-subnav-link" + (" is-active" if key == active else ""))
                     for key, title, href, _ in explore_links()],
                    className="st-subnav", **{"aria-label": "Explore"})


def _page(title, lede, *children, page_id):
    return html.Div([html.Section([html.H1(title, className="st-page-title"),
                                   html.P(lede, className="st-home-lede") if lede else None],
                                  className="st-page-head"), *children], className="st-home st-page", id=page_id)


def _table(view, noun, working):
    shown = view["entries"][:ROWS]
    rest = view["entries"][ROWS:]
    rows = [html.Tr([html.Td(str(i + 1), className="st-rank"), html.Td(e["name"]),
                     html.Td(n(e["count"]), className="st-num"),
                     html.Td(f"{100 * e['count'] / working:.1f}%" if working else "", className="st-num")])
            for i, e in enumerate(shown)]
    table = html.Table([
        html.Thead(html.Tr([html.Th("#", className="st-rank"), html.Th(noun.capitalize()),
                            html.Th("Working satellites", className="st-num"),
                            html.Th("Share", className="st-num")])),
        html.Tbody(rows)], className="st-rank-table")
    more = (html.P(f"And {n(len(rest))} more, with {n(sum(e['count'] for e in rest))} working satellites between them.",
                   className="st-tile-note") if rest else None)
    return html.Div([table, more], className="st-table-wrap")


EVENTS_VIEWS = ("orbit-changes", "orbit-history")   # app/core/orbit_changes.py VIEWS: drawn only with the flag on


def create_events_layout(view_key, search=None):
    """The pages callback_navbar.events_key names: Orbit changes' two tabs and one satellite's history at
    /in-orbit/orbit-history/<SATCAT number>, and the Launches pages under /launches (D-118, D-143). An address it
    doesn't draw shows the In orbit page, as an unknown /in-orbit/ view does."""
    if not view_key:
        return create_explore_layout(None)
    if view_key == "launches/upcoming":   # Launches > Coming up (D-118): drawn per request, from the launches' own clock
        from app.layouts.layout_launches import create_launches_layout
        return create_launches_layout()
    if view_key == "launches/rockets":
        from app.layouts.layout_launches import create_rockets_layout
        return create_rockets_layout()
    if view_key.startswith("launches/"):   # every launch, or one launch: written by the server (app/core/launch_pages.py)
        from urllib.parse import parse_qs
        part = view_key[len("launches/"):]
        if part == "every" and parse_qs((search or "").lstrip("?")[:2000]).get("view") == ["countries"] and get_app_data()["data"].get("launches_by_country"):
            part = "countries"
        return html.Div(html.Div("Loading…", className="st-x-wait"), className="st-x-host", id="page-events-launches-" + (part if part in ("every", "countries") else "one"),
                        **{"data-st-fragment": f"/explore/fragment/launches/{part}"})
    drawn = get_app_data()["data"].get("explore_html", {})
    if view_key.startswith("orbit-history/") and view_key[14:].isdigit():
        view_key = "orbit-history"   # one satellite's history: the page reads the number from the address
    if view_key in EVENTS_VIEWS and view_key in drawn:
        return html.Div(html.Div("Loading…", className="st-x-wait"), className="st-x-host", id=f"page-events-{view_key}",
                        **{"data-st-fragment": f"/explore/fragment/{view_key}"})
    return create_explore_layout(None)


def create_explore_layout(view_key=None):
    """The Explore summary (view_key None or unknown) or one view's page. A view drawn by app/core/explore_render.py
    is fetched into the page by assets/09_explore.js; any other falls back to the ranked table."""
    drawn = get_app_data()["data"].get("explore_html", {})
    view_key = MERGED_VIEWS.get(view_key, view_key)   # a page merged into another (D-114), if reached inside the app
    # Explore › Re-entries (D-077): with re-entry forecasts published it is an overview and three parts, each fetched
    # from /explore/fragment/reentries/<part>; without them every address under it shows the D-075 view, as before.
    if view_key and "reentries" in drawn and (view_key == "reentries" or view_key.startswith("reentries/")):
        part = view_key[len("reentries"):].strip("/")
        if get_app_data()["data"].get("forecasts") is None:
            view_key = "reentries"
        elif part in ("", "soon", "history") or part.removeprefix("soon/").isdigit():   # an object's page: /re-entries/<id>
            page_id = "page-explore-reentries" + {"": "", "soon": "-soon", "history": "-history"}.get(part, "-forecast")
            return html.Div(html.Div("Loading…", className="st-x-wait"), className="st-x-host", id=page_id,
                            **{"data-st-fragment": f"/explore/fragment/reentries/{part or 'overview'}"})
    if view_key in EVENTS_VIEWS or (view_key or "").startswith("orbit-history/"):
        view_key = None   # Orbit changes has no /in-orbit/ address (the Events layout draws it, D-107): the summary
    key = view_key if view_key in drawn and view_key != "faq" else ("summary" if view_key not in VIEWS else None)
    if key in drawn:
        return html.Div(html.Div("Loading…", className="st-x-wait"), className="st-x-host",
                        id="page-explore" if key == "summary" else f"page-explore-{key}",
                        **{"data-st-fragment": f"/explore/fragment/{key}"})
    summary = get_app_data()["data"]["summary"]
    totals, views = summary["totals"], summary["views"]
    if view_key not in VIEWS:
        cards = [html.Article([
            html.H2(title, className="st-home-card-title"),
            html.P(text, className="st-home-card-text"),
            html.Div(f"{n(views[key]['groups'])} with working satellites", className="st-tile-label"),
            html.Ul([html.Li([html.Span(e["name"], className="st-tile-name"),
                              html.Span(n(e["count"]), className="st-tile-n")]) for e in views[key]["entries"][:5]],
                    className="st-tile-top"),
            dcc.Link(f"All {title.lower()}", href=f"/in-orbit/{key}", className="st-tile-link"),
        ], className="st-tile", id=f"explore-card-{key}") for key, (title, text, _) in VIEWS.items()
            if views[key]["groups"]]
        return _page("Explore the catalogue",
                     f"{n(totals['working'])} working satellites, grouped six ways. Counts are of working "
                     "satellites: payloads with status Active.",
                     _subnav("summary"), html.Div(cards, className="st-tiles"), page_id="page-explore")
    title, text, noun = VIEWS[view_key]
    view = views[view_key]
    if not view["groups"]:
        body = html.P("This view needs the detail dataset, which isn't available right now.", className="st-tile-note")
    else:
        body = _table(view, noun, totals["working"])
    covered = (f"{n(view['satellites'])} of {n(totals['working'])} working satellites have "
               f"{'an' if noun[0] in 'aeiou' else 'a'} {noun} on record.")
    return _page(title, text, _subnav(view_key), html.P(covered, className="st-covered", id="explore-covered"), body,
                 html.P(["Filter the globe by these in the ", html.A("tracker", href=TRACKER, className="st-home-link"),
                         "."], className="st-tile-note"),
                 page_id=f"page-explore-{view_key}")


def create_sources_layout():
    def link(words, href):
        return html.A(words, href=href, target="_blank", rel="noopener noreferrer", className="st-home-link")

    def source(entry):
        """One source, one card (owner, 27 Dec 2026: none in the text above): what it's for, who publishes it, what we take."""
        text = [entry["text"]] + ([link(*entry["licence"]), "."] if entry["licence"] else [])
        more = [html.Details([html.Summary(entry["more"][0]), html.P(entry["more"][1], className="st-home-card-text")])] if entry["more"] else []
        return html.Article([html.H3(entry["title"], className="st-home-card-title"),
                             html.P(link(entry["who"], entry["href"]), className="st-src-who"),
                             html.P(text, className="st-home-card-text"), *more],
                            className="st-home-card", id=entry["id"])

    def cards(group):   # the register is the whole list: a source is added in app/core/sources.py, nowhere else
        return [source(entry) for entry in REGISTER if entry["group"] == group]
    return _page(
        "Sources and credits",
        "SatTrack takes its data from the original publishers wherever it can. Orbits update every six hours; catalogue "
        "details, groupings and radio frequencies once a day.",
        html.H2("The data", className="st-home-h2"),
        html.Div(cards("data"), className="st-points", id="sources-data"),
        html.P("Close passes, orbit changes and a new launch's likely path are SatTrack's own estimates from this data. "
               "Each page says how they are worked out.", className="st-home-card-text", id="sources-own"),
        html.P("A fleet's plans and dates come from its operator's own pages and filings, or from its regulator. Explanations of "
               "how satellites work come from space agencies such as ESA and NASA. Each is named beside the sentence it supports.",
               className="st-home-card-text", id="sources-beside"),
        html.H2("The globes, maps and pictures", className="st-home-h2"),
        html.Div(cards("pictures"), className="st-points", id="sources-pictures"),
        html.Section([
            html.H2("Using the data", className="st-home-h2"),
            html.P(CAUTION, id="sources-caution"),
            html.P(["Each selected object in the tracker has a Cite button that copies a citation with its sources and "
                    "dates. Column definitions and lineage are in the ",
                    html.A("data documentation", href=DOCS, target="_blank", rel="noopener noreferrer",
                           className="st-home-link"), "."]),
        ], className="st-home-section"),
        page_id="page-sources")


REPO = "https://github.com/pseud-acc/SatTrack"
# The About page's public wording, which its first words before any script (app/core/page_intro.py) repeat as it is
CREATOR, CREATOR_ROLE = "Francis Nwobu", "Creator and maintainer"
INDEPENDENT = "SatTrack is an independent project and isn't affiliated with any space agency or operator."
LICENCE = "GNU Affero General Public License, version 3 only"


def _licence_paragraph(stamp):
    """The code's licence and the AGPL's source offer (section 13; D-036, roadmap 3.7): a link to the source of the
    exact commit this build was made from (app/build_info.txt, D-066), or to the repo's main branch when the build is
    unknown (a working copy)."""
    if stamp:
        source = html.A(f"build {stamp['short']}", href=f"{REPO}/tree/{stamp['commit']}", target="_blank",
                        rel="noopener noreferrer", className="st-home-link", id="about-source")
        lead = "The source code of the version you are using is "
    else:
        source = html.A("the main branch", href=REPO, target="_blank", rel="noopener noreferrer",
                        className="st-home-link", id="about-source")
        lead = "The source code is on "
    return html.P(["SatTrack is free software under the ",
                   html.A(LICENCE, href=f"{REPO}/blob/main/LICENSE",
                          target="_blank", rel="noopener noreferrer", className="st-home-link", id="about-licence"),
                   ". ", lead, source, "."], id="about-licence-text")


def create_about_layout():
    """Who made SatTrack, the code and how to get in touch (D-071). The data's credits stay on the Sources page, which
    this page points to in one line, so the two never repeat each other."""
    return _page(
        "About SatTrack",
        "SatTrack shows every tracked object in Earth orbit on one live globe: working satellites, inactive ones, "
        "rocket bodies and debris. Explore them by owner, mission, constellation and orbit.",
        html.Section([
            html.H2("Who made it", className="st-home-h2"),
            html.Article([html.H3(CREATOR, className="st-home-card-title"),
                          html.P(CREATOR_ROLE, className="st-home-card-text")],
                         className="st-home-card", id="about-creator"),
            html.P(INDEPENDENT),
        ], className="st-home-section"),
        html.Section([
            html.H2("The code", className="st-home-h2"),
            html.P(["The app and its data pipeline are on ",
                    html.A("GitHub (pseud-acc/SatTrack)", href=REPO, target="_blank", rel="noopener noreferrer",
                           className="st-home-link", id="about-repo"),
                    ". You can read the code, see what changed in each release, and report a problem or suggest an "
                    "idea there."]),
            _licence_paragraph(build()),
        ], className="st-home-section"),
        # Look refresh (owner, 12 Dec 2026: Sources stays under Data; About, under Site info, carries a short credits
        # line that links to it). The credits are the datasets' own attribution lines.
        html.Section([
            html.H2("Credits", className="st-home-h2"),
            html.P(["Orbital data: USSPACECOM via Space-Track.org. Launch, owner and mission details: GCAT "
                    "(J. McDowell, planet4589.org), CC BY 4.0. Constellation groups: CelesTrak (Dr T.S. Kelso). "
                    "Sky: NASA/Goddard Space Flight Center Scientific Visualization Studio, Deep Star Maps 2020. "
                    "City lights: NASA Earth Observatory, Black Marble 2016. "
                    "Sea ice: NASA AMSR2, a typical March. "
                    "Full credits, licences and how to cite are on ",
                    dcc.Link("Sources", href="/sources", className="st-home-link", id="about-sources"), "."],
                   id="about-credits"),
        ], className="st-home-section"),
        html.Section([
            html.H2("Get in touch", className="st-home-h2"),
            html.P(["Found a mistake in the data, or have an idea? ",
                    html.A("Open an issue on GitHub", href=f"{REPO}/issues", target="_blank",
                           rel="noopener noreferrer", className="st-home-link", id="about-issues"), "."]),
        ], className="st-home-section"),
        page_id="page-about")


PRIVACY_CHECKED = "31 December 2026"   # the day the page's statements were last checked; change it with the words

# Everything the site's scripts keep in the browser: (localStorage keys, what, when). tests/app/test_privacy.py checks
# that every key the scripts use is here; tests/e2e/test_privacy.py that using the site leaves no other.
KEPT_IN_BROWSER = (
    (("sattrack-analytics",), "Google Analytics", "whether you said yes or no."),
    (("sattrack.passes.v1",), "Your place", "the one you chose and up to five recent ones, rounded to about 1 km. Kept only if you tick \"Remember on this "
     "device\", with a note that you turned the cloud forecast on, if you did. Untick it where you set your place and they are removed."),
    (("sattrack-time-zone",), "Clock", "whether the tracker shows your local time or UTC."),
    (("sattrack-open-sections",), "Satellite details", "which sections you left open in the tracker."),
    (("sattrack-fleet-filings",), "Fleets", "that you turned the US filings off. Turn them on again and it is removed."),
    (("st-oc-groupby", "st-oc-open-"), "Orbit changes", "how you grouped the list and which panels you left open."),
)

COUNT_OFF = ("SatTrack doesn't keep a count of its own at the moment.",)
COUNT_ON = (
    "Page loads, on SatTrack's own server. What is kept is a set of totals for each day: how often each kind of page was "
    "opened, which other sites people came from, which kinds of browser they used and about how many visitors there were.",
    "How often a few actions are used, such as following a satellite, finding passes or downloading a list. Only the action is "
    "counted: not what you typed or picked, or where you are.",
    "To avoid counting you twice, the server mixes your IP address and browser details with a random key, and uses the "
    "result to add one mark to a tally shared by everyone. The address is then dropped. The key is replaced every day and never "
    "saved, so you can't be recognised from one day to the next.")


def create_privacy_layout(counting=None):
    """/privacy (D-137), in plain words. counting: whether visits are being counted; None asks the running server.
    Every statement here was checked in the code or measured (the decision record says how)."""
    if counting is None:
        from flask import current_app, has_app_context
        from app.core.visit_count import is_on
        counting = has_app_context() and is_on(current_app)

    def section(title, *children, id=None):
        return html.Section([html.H2(title, className="st-home-h2"), *children], className="st-home-section",
                            **({"id": id} if id else {}))

    def link(words, href, id=None):
        return html.A(words, href=href, target="_blank", rel="noopener noreferrer", className="st-home-link",
                      **({"id": id} if id else {}))

    return _page(
        "Privacy",
        "Google Analytics runs only if you allow it. SatTrack shows no adverts and needs no account.",
        section("Google Analytics: your choice",
                html.P([html.Span("You haven't chosen, so it is off.", **{"data-when": "ask"}),
                        html.Span("It is on, because you allowed it.", **{"data-when": "yes"}),
                        html.Span("It is off.", **{"data-when": "no"})], className="st-ask-state", id="privacy-choice", role="status"),
                html.Div([html.Button("No thanks", type="button", className="st-btn", **{"data-analytics-set": "no"}),
                          html.Button("Allow", type="button", className="st-btn", **{"data-analytics-set": "yes"})], className="st-ask-set"),
                html.P("If you allow it, Google sets cookies (names starting _ga, kept for up to about 400 days) and receives which pages you open and for how "
                       "long, the site you came from, your browser, device and language, and your IP address, from which it works out a rough "
                       "location. It shows us which countries visitors come from, whether they return and what they use, so we can improve SatTrack."),
                html.P(["Page addresses are cut short before Google sees them, so a place in a Passes link isn't sent. Google's advertising features "
                        "are switched off. How Google handles the rest: ",
                        link("Google's privacy policy", "https://policies.google.com/privacy", "privacy-google-policy"), "."]),
                html.P("Say no at any time with the button above: it stops, and its cookies are deleted from this browser. If your browser sends "
                       "Global Privacy Control, it stays off without asking."), id="privacy-google"),
        section("What we count ourselves", *[html.P(text) for text in (COUNT_ON if counting else COUNT_OFF)],
                id="privacy-count"),
        section("What stays in your browser",
                html.P("Some choices are saved on your device so the site can remember them. They are not sent to SatTrack."),
                html.Ul([html.Li([html.Strong(f"{what}: "), when]) for _, what, when in KEPT_IN_BROWSER], className="mb-0", id="privacy-kept"),
                html.P("Clearing this site's data in your browser's settings removes them all."), id="privacy-browser"),
        section("Your location",
                html.P("Passes and radio times are worked out in your browser, so your place is never sent to SatTrack. \"My location\" "
                       "asks your browser for it, and your browser asks you first. How your browser finds it is up to its maker."),
                id="privacy-location"),
        section("The cloud forecast",
                html.P("The Passes pages can show tonight's cloud. Nothing is asked for until you press \"Show the cloud forecast\". "
                       "Your browser then asks Open-Meteo, a weather service in Switzerland, and sends it your place rounded to 0.1 degrees, about "
                       "10 km. As with any website, it also sees your IP address, your browser's details and that the request came from SatTrack. "
                       "SatTrack receives none of this."),
                html.P(["Open-Meteo says it keeps logs that may hold such places for up to 90 days, to fix faults, and shares them with nobody: ",
                        link("its terms and privacy notice", "https://open-meteo.com/en/terms", "privacy-weather-terms"), "."]),
                html.P("The forecast then stays on, and is asked for again when you come back to Passes, until you press \"Turn off\" beside it. If your place "
                       "isn't remembered on this device, it is off again the next time you open the site."), id="privacy-weather"),
        section("What the server handles",
                html.P("To send you a page, SatTrack's server receives your IP address, your browser's details and the address of the "
                       "page, as every website does. It also receives the filters you set in the tracker and any list you download, to work out the "
                       "answer. SatTrack's own log keeps the page's address, the time and the result, without your IP address or browser."),
                html.P(["SatTrack runs on Heroku, which belongs to Salesforce. Heroku's log notes each request's IP address, page address and "
                        "time. It holds the latest 1,500 lines, for about a week at most, and SatTrack doesn't copy it anywhere. Heroku also asks "
                        "some browsers, such as Chrome and Edge, to report a small share of their connections to it: which address, the "
                        "page that led there, how long it took and whether it worked. Heroku says it handles those reports under ",
                        link("Salesforce's privacy statement", "https://www.salesforce.com/company/legal/privacy/", "privacy-host"),
                        "."]), id="privacy-server"),
        section("Other companies",
                html.P("The maps, globes, pictures and fonts all come from SatTrack's own server. Apart from Heroku's reports, and Google "
                       "Analytics or the cloud forecast if you turn them on, opening a page contacts nobody else. Links to other sites follow those sites' own rules once you open them."),
                id="privacy-others"),
        section("Ask a question",
                html.P([link("Open an issue on GitHub", f"{REPO}/issues", "privacy-ask"),
                        ". Issues are public and need a GitHub account, so leave out anything private."]),
                html.P(["The code that does all this is ", link("public too", REPO), "."])),
        html.P(f"Last checked {PRIVACY_CHECKED}.", className="st-tile-note", id="privacy-date"),
        page_id="page-privacy")


def faq_items():
    """(question, answer children). Kept as data so tests can check each answer against its source."""
    orbit = [html.Li([html.Strong(f"{title}: "), rule]) for _, title, _, rule in ORBIT_HELP.values()]
    return [
        ("What do the orbit classes mean?",
         [html.P("SatTrack classes each orbit by how long one lap takes, not by height. The edges are GCAT's (J. "
                 "McDowell), the names NASA Earth Observatory's:"), html.Ul(orbit),
          html.P("Orbits that come close to the Earth at one end and swing far out at the other (eccentricity 0.50 or "
                 "more, GCAT's boundary for its highly elliptical class) are also marked \"highly elliptical\" on "
                 "the object's card and page, in any class.")]),
        ("What is the difference between a constellation and a satellite system?",
         [html.P("A constellation is near-identical satellites working together, such as Starlink. A satellite system "
                 "is different satellites working together on one service, such as GPS; a satellite can belong to "
                 "several, for example a weather satellite that also carries a search-and-rescue repeater.")]),
        ("Why are rocket bodies and debris always inactive?",
         [html.P("An object's type comes from Space-Track and its status from GCAT. SatTrack treats every object "
                 "Space-Track classes as a rocket body or debris as Inactive, whatever the status record says, so "
                 "junk never shows as a working satellite.")]),
        ("What does \"still transmitting\" mean?",
         [html.P("GCAT records two things separately: whether a satellite is believed to be still operating, and "
                 "whether it is believed to be still transmitting. A satellite can stop operating and keep "
                 "transmitting; SatTrack shows both, with the dates GCAT gives.")]),
        ("How do I cite SatTrack's data?",
         [html.P(["Select an object in the tracker and press Cite: it copies a one-line citation naming the sources "
                  "and their dates, with a link that opens the object. The publishers to credit are listed under ",
                  dcc.Link("Sources", href="/sources", className="st-home-link"), "."])]),
        ("How accurate are the positions?",
         [html.P("Positions are worked out with the SGP4 model from the latest public element set for each object, "
                 "updated every six hours; the tracker shows how old each element set is. They are good for seeing where "
                 "things are, and must not be used for conjunction (collision) assessment.")]),
    ]


def create_faq_layout():
    if "faq" in get_app_data()["data"].get("explore_html", {}):   # drawn by app/core/explore_faq.py
        return html.Div(html.Div("Loading…", className="st-x-wait"), className="st-x-host", id="page-faq",
                        **{"data-st-fragment": "/explore/fragment/faq"})
    return _page("Questions and answers", None,
                 html.Div([html.Details([html.Summary(q, className="st-faq-q"), html.Div(a, className="st-faq-a")],
                                        className="st-faq", id=f"faq-{i + 1}") for i, (q, a) in enumerate(faq_items())],
                          className="st-faqs"),
                 page_id="page-faq")

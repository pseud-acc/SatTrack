"""In orbit's own page, /in-orbit: the subject's way in, with the live globe first (D-153; UX rule N8).

The server writes it in full: a headline count and one sentence, the key to the four kinds, a tile for each live tool
("Explore") and a row with one figure for each page of totals ("The numbers"). The globe is the front page's
(static/viewer/story_globe.js, drawn by static/viewer/in_orbit.js), every object it can draw coloured by kind; the page
reads the same before it arrives and without it.

groups() is the one definition of what is under In orbit: this page and the bar's list (app/layouts/layout_navbar.py)
both read it, so the two can't differ. A page the data in use doesn't have is in neither. Figures come from
app/core/explore_landing.py entry_figures(), worked out once at start-up with Growth since 1957's own.
Styles: assets/08_in_orbit.css.
"""
import html
import json

from flask import request

from app.core.addresses import IN_ORBIT
from app.core.explore_landing import icon, n, share_words
from app.core.page_shell import SITE, Shell, html_response
from app.core.state import get_app_data

ROUTE = IN_ORBIT
SCRIPT = "in_orbit.js"   # static/viewer/
TITLE = "What is in orbit: satellites and space junk, live · SatTrack"
DESCRIPTION = ("Everything circling Earth on a live globe, coloured by kind. Then follow fleets, space stations, close passes "
               "and orbit changes, or see how it all adds up since 1957.")
EVERYTHING = "/sat_visualisation?status=All&types=all"   # the tracker showing every kind, as the globe does
NUMBERS = ("growth", "junk", "countries", "missions", "orbits", "constellations", "systems")
KINDS = (("w", "Working"), ("i", "Inactive"), ("r", "Rocket stages"), ("d", "Debris"))   # the site's four colours
esc = html.escape


def groups():
    """((key, name, ((key, label, address), ...)), ...): Explore, the live tools, then The numbers, the totals."""
    from app.layouts.layout_navbar import close_pass_links, orbit_change_links, stations_href
    from app.layouts.layout_pages import explore_links
    data = get_app_data()["data"]
    tools = [("fleets", "Fleets", "/fleets")] if data.get("fleet_pages") is not None else []
    tools.append(("stations", "Space stations", stations_href()))
    tools += [(key.replace("events-", ""), label, href) for key, label, href in close_pass_links() + orbit_change_links()]
    if "orbit-history" in data.get("explore_html", {}):
        tools.append(("orbit-history", "Orbit history", "/in-orbit/orbit-history"))
    there = {key: (key, label, href) for key, label, href, _ in explore_links()}
    return (("explore", "Explore", tuple(tools)), ("numbers", "The numbers", tuple(there[key] for key in NUMBERS if key in there)))


def _tile_words(data):
    from app.core.events_entry import orbit_changes_this_week
    moves = orbit_changes_this_week(data)
    return {"fleets": "Starlink, GPS and every operator", "stations": "Live on the globe", "close-passes": "Next 24 hours",
            "orbit-changes": f"<b>{n(moves)}</b> this week" if moves is not None else "Who moved, and how far", "orbit-history": "Any satellite"}


ICON = {"close-passes": "close", "orbit-changes": "changes", "orbit-history": "history"}   # the others are drawn under their own key


def _sentence(working, whole):
    """"About half are working satellites; the rest is junk.": the share in words, or as a percentage."""
    share = share_words(working / whole)
    share = share[0].upper() + share[1:] if share.startswith("just") else share if share.endswith("%") else f"About {share}"
    return f"{share} are working satellites; the rest is junk."


def figures(data):
    """What the page states; without the Explore views, the catalogue's own counts and no figure in the rows."""
    totals = (data.get("summary") or {}).get("totals") or {}
    return data.get("in_orbit") or {"in_orbit": totals.get("tracked") or 0, "working": totals.get("working") or 0, "history": False, "rows": {}}


def _globe(config):
    """The live globe, its key beside it and the way to the tracker. config: None when the globe can't run here."""
    key = "".join(f'<li><i class="sw {k}" data-kind="{k}"></i>{label}</li>' for k, label in KINDS)
    return (f'<div class="io-stage"><div class="io-sky"><canvas class="io-gl" role="img" aria-label="Live globe: a dot for every object with a public orbit, '
            'where it is now, coloured by kind"></canvas><canvas class="io-ov" aria-hidden="true"></canvas></div>'
            f'<ul class="io-key" id="io-key" aria-label="The four kinds of object in orbit">{key}</ul>'
            f'<a class="cta" id="io-track" href="{EVERYTHING}">See them on the globe</a></div>')


def render(data, config):
    f, (explore, numbers) = figures(data), groups()
    words = _tile_words(data)
    tiles = "".join(f'<a class="io-tile" id="io-{key}" href="{esc(href)}">{icon(ICON.get(key, key), "")}<strong>{esc(label)}</strong><span>{words[key]}</span></a>'
                    for key, label, href in explore[2])
    rows = "".join(f'<a id="io-{key}" href="{esc(href)}">{icon(key, "")}<strong>{esc(label)}</strong>'
                   + ("<span><b>{}</b> {}</span>".format(*map(esc, f["rows"][key])) if key in f["rows"] else "") + "</a>" for key, label, href in numbers[2])
    fell = ' and <a href="/re-entries/numbers">Re-entries in numbers</a>' if "reentries" in data.get("explore_html", {}) else ""
    also = ("What went up and what came down have tabs of their own: " if fell else "What went up has a tab of its own: ") + '<a href="/launches/left-in-orbit">What launches left in orbit</a>' + fell
    say = f" {_sentence(f['working'], f['in_orbit'])}" if f["in_orbit"] else ""
    on = bool(config and config.get("data"))
    attr = esc(json.dumps(config if on else {}, separators=(",", ":"), sort_keys=True))
    body = (f'<div class="frame"><main class="page io-page{"" if on else " is-off"}" id="page-in-orbit" data-config="{attr}">'
            f'<div class="io-top"><div class="io-words"><h1 class="ptitle">In orbit</h1><p id="io-say"><b>{n(f["in_orbit"])}</b> objects are circling Earth.{say}</p></div>'
            f'{_globe(config)}<div class="io-tools"><h2>{explore[1]}</h2><div class="io-tiles">{tiles}</div></div></div>'
            f'<h2>{numbers[1]}</h2><div class="io-nums" id="io-nums">{rows}</div><p class="io-also">{also}.</p>'
            '<p class="cap" id="io-sources">Counts: GCAT (J. McDowell, planet4589.org), CC BY 4.0. Constellation groups: CelesTrak (Dr T.S. Kelso). '
            'Orbits: USSPACECOM via Space-Track.org. <a href="/sources">All sources</a></p></main></div>')
    return body


def register_in_orbit_entry(app):
    """GET /in-orbit. More specific than Dash's catch-all route, so it takes the address; the pages under it stay Dash's."""
    from app.core.explore_render import _prefix
    from app.core.viewer import fleet_preload_header, page_script_url, profile_globe_config
    server, shell = app.server, Shell(app, script="entry.js")

    def view():
        config = profile_globe_config()
        body = _prefix(render(get_app_data()["data"], config)) + (f'<script type="module" src="{page_script_url(SCRIPT)}"></script>' if config else "")
        text = shell.document(TITLE, body, description=DESCRIPTION, canonical=f"{SITE}{ROUTE}", current="nav-orbit")
        return html_response(text, request.headers.get("If-None-Match"), extra_headers=fleet_preload_header(SCRIPT))
    server.add_url_rule(ROUTE, endpoint="in_orbit_entry", view_func=view, strict_slashes=False)

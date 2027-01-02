"""The Tracker's own page, /tracker, and the list under Tracker in the bar (D-154; the owner's picks of 2 Jan 2027).

The bar's Tracker label opens this page; /sat_visualisation is still the tracker, so every link, bookmark and shared view
opens it as before. The page asks what you want to watch: six well-known spacecraft, or a whole group, beside the front
page's live globe (static/viewer/story_globe.js, turned by static/viewer/tracker_entry.js). Its one main button opens the
full tracker. Everything reads, and every choice is a link into the tracker, without the script and without the globe.

build() runs once at start-up and on each data reload. It works out, from the objects dataset:
- **The list in the bar**, in two steps: eight things satellites are for, then what the tracker can show of each. Which fleets are
  there, and in what order, is a rule and not a list: the constellations, satellite systems and operators whose service the
  fleet_profiles dataset gives (internet, messages, navigation, weather, earth), largest first, then a few satellites picked by rule
  (app/core/satellite_uses.py examples), then everything with that purpose (GCAT's). An entry with nothing to show is left
  out, and a fleet the dataset gives no service is not guessed at.
- **Each count**: what the tracker shows when the entry is opened (working satellites, its opening filter). Space stations has no count: the
  filter also shows the craft that visit them, so a number there would be read as the number of stations.
"""
import html
import json
import re
from collections import Counter, defaultdict
from functools import lru_cache
from urllib.parse import urlencode

from flask import Response, request

from app.core.fleet_menu import hosted_systems, slugify
from app.core.page_shell import SITE, TRACKER, Shell, html_response
from app.core.satellite_uses import ISS, NAVIGATION, PURPOSES, TIANGONG, place_select, plain_name

ROUTE = "/tracker"
LANDS = ROUTE + "/lands.json"   # the country outlines the words "over Brazil" come from
SCRIPT = "tracker_entry.js"     # static/viewer/
TITLE = "Follow satellites live: the space station, Hubble, Starlink, GPS · SatTrack"
DESCRIPTION = ("Pick a spacecraft to follow on a live globe, see what it is over now and when it next passes above you, or light up a "
               "whole group such as Starlink or GPS. Then open the full tracker.")
EVERYTHING = f"{TRACKER}?status=All&types=all"
MOST = 8      # fleets in one group of the list
FEWEST = 2    # working satellites: one alone is a satellite, not a fleet
esc = html.escape

# The eight groups: key, name, the service (fleet_profiles') that puts a fleet in it, the start of GCAT's purposes that "all of them"
# covers, and the group of satellite_uses whose satellites it names
GROUPS = (("people", "People in space", None, None, "people"), ("internet", "Internet", "internet", None, None),
          ("messages", "Calls and messages", "messages", "Communications", None), ("way", "Finding your way", "navigation", "Navigation", None),
          ("weather", "Weather", "weather", "Meteorology", "weather"), ("land", "Watching the land", "earth", "Imaging", "earth"),
          ("space", "Looking into space", None, "Astronomy", "science"), ("dead", "No longer working", None, None, None))
ALL = {"messages": "All communications", "way": "All used for navigation", "weather": "All weather", "land": "All that take pictures", "space": "All astronomy"}

# The six spacecraft: what people call them, and one fact. A craft the data doesn't hold is left out, and so is one that
# no longer works though its words say it does.
#   NASA: nasa.gov/international-space-station/space-station-facts-and-figures; science.nasa.gov/mission/hubble/overview/about-hubble;
#   science.nasa.gov/mission/landsat-9; nssdc.gsfc.nasa.gov (1958-002B). CMSA: en.cmse.gov.cn (Tianhe, 29 Apr 2021).
#   ESA: esa.int "ESA declares end of mission for Envisat" (all read 2 Jan 2027)
CRAFT = (
    (ISS, "Space station", "International Space Station", "Lived in without a break since November 2000.", True),
    (TIANGONG, "Tiangong", "Tiangong, China’s space station", "Its first module, Tianhe, was launched in April 2021.", True),
    (20580, "Hubble", "Hubble Space Telescope", "In orbit since 1990. It has made more than 1.7 million observations.", True),
    (49260, "Landsat 9", "Landsat 9", "With Landsat 8, it photographs the same place every eight days.", True),
    (27386, "Envisat", "Envisat, no longer working", "Europe’s largest Earth observation satellite. It fell silent on 8 April 2012 and is still up there.", False),
    (5, "Vanguard 1", "Vanguard 1, the oldest in orbit", "Launched in March 1958, it is the oldest satellite still going round.", False),
)


def n(value):
    return f"{int(value):,}"


def one(satcat_id):
    """The tracker's own link to one satellite: it opens with that satellite chosen."""
    return f"{TRACKER}#v=1&sat={satcat_id}"


def shown(**query):
    return f"{TRACKER}?{urlencode(query, doseq=True)}"


def _short(name):
    """The name as written in words: BeiDou, and a long name by the short form it carries itself ("Tracking and Data Relay
    Satellite System (TDRSS)" is TDRSS)."""
    if name == "Beidou":   # CelesTrak's spelling; its operator writes BeiDou
        return "BeiDou"
    short = re.search(r"\(([A-Z]{3,})\)$", name)
    return short[1] if short and len(name) > 30 else name


def _labels(record):
    return [str(label) for label in record.get("mission_category_labels") or ()]


def _fleets(working, services):
    """{service: [(name, field, catalogue numbers)]}, largest first. services: {(kind, name): service}. A system that is only a
    payload on other operators' satellites is not a fleet; an operator is there only for satellites no fleet above it holds,
    and only when most of its satellites do what the group says."""
    hosted, members = hosted_systems(working), defaultdict(set)
    for r in working:
        kinds = [("constellation", r.get("satellite_constellation_name")), ("operator", r.get("current_operator_group_name"))]
        for key in kinds + [("system", name) for name in r.get("satellite_system_names") or () if name not in hosted]:
            if key in services:
                members[key].add(r["satcat_id"])
    out, taken = defaultdict(list), set()
    starts = {service: start for _, _, service, start, _ in GROUPS if service and start}
    purposes = {r["satcat_id"]: _labels(r) for r in working}
    for kind in ("system", "constellation", "operator"):
        for (field, name), ids in sorted(members.items(), key=lambda m: (-len(m[1]), m[0])):
            start = starts.get(services[field, name])
            fits = not start or 2 * sum(any(label.startswith(start) for label in purposes[i]) for i in ids) > len(ids)
            if field == kind and fits and len(ids) >= FEWEST and not ids & taken:   # Sentinel-2 is in the Copernicus Sentinels already
                taken |= ids
                out[services[field, name]].append((name, field, ids))
    for found in out.values():
        found.sort(key=lambda f: (-len(f[2]), f[0]))
    return out


def build(records, details, uses, services, fleet_names=None):
    """{"menu": [(key, name, entries)], "craft": [...], "groups": [...], "working": n}, plain values. services:
    {(kind, name): service} from fleet_profiles. fleet_names: what people call a fleet the data names otherwise (Kuiper is Amazon Leo)."""
    name_of = fleet_names or (lambda name: name)
    payloads = [r for r in records if r.get("object_type") == "PAYLOAD"]
    working = [r for r in payloads if r.get("operational_status") == "Active"]
    dead = [r for r in payloads if r.get("operational_status") == "Inactive"]
    held = {r["satcat_id"]: r for r in payloads}
    stations = [r["satcat_id"] for r in working if r.get("flag_space_station") == 1]
    fleets = _fleets(working, services)

    def entry(key, label, href, count=None):
        return {"key": key, "label": label, "href": href, "count": count}

    menu = []
    for key, heading, service, start, use in GROUPS:
        items, listed = [], set()
        if key == "people" and stations:
            items.append(entry("stations", "Space stations", shown(stations=1)))
        for name, field, ids in fleets.get(service, ())[:MOST]:
            listed |= ids
            items.append(entry(slugify(name), _short(name_of(name)), shown(**{field: name}), len(ids)))
        for s in ((uses or {}).get(use) or {}).get("sats") or () if use else ():
            if s["id"] not in listed and held.get(s["id"], {}).get("operational_status") == "Active":
                items.append(entry(str(s["id"]), s["name"], one(s["id"])))
        if start:
            purposes = sorted({label for r in working for label in _labels(r) if label.startswith(start)})
            count = sum(any(label in purposes for label in _labels(r)) for r in working)
            high = [r for r in working if r.get("orbit_class") == "GEO" and start in _labels(r)] if key == "messages" else []
            if high:
                items.append(entry("high", "High up, over one place", shown(orbit="GEO", purpose=start), len(high)))
            if count:
                items.append(entry("all", ALL[key], shown(purpose=purposes), count))
        if key == "dead" and dead:
            launched = {d["satcat_id"]: str(d.get("launch_datetime") or "") for d in details or ()}
            mass = {d["satcat_id"]: d.get("mass_kg") or 0 for d in details or ()}
            old = min((r for r in dead if launched.get(r["satcat_id"])), key=lambda r: (launched[r["satcat_id"]], r["satcat_id"]), default=None)
            heavy = max((r for r in dead if mass.get(r["satcat_id"])), key=lambda r: (mass[r["satcat_id"]], -r["satcat_id"]), default=None)
            items += [entry(str(r["satcat_id"]), f"{plain_name(r)}, the {what}", one(r["satcat_id"])) for r, what in ((old, "oldest"), (heavy, "heaviest")) if r]
            items.append(entry("all", "All that no longer work", shown(status="Inactive"), len(dead)))
        if items:
            menu.append((key, heading, items))

    craft = [{"id": i, "name": name, "full": full, "say": say} for i, name, full, say, alive in CRAFT
             if i in held and (not alive or held[i].get("operational_status") == "Active")]
    return {"menu": menu, "craft": craft, "groups": _groups(records, working, dead, stations), "working": len(working)}


def _groups(records, working, dead, stations):
    """The page's six groups: what the globe lights, its words, and the tracker's link that shows the same."""
    starlink = sum(r.get("satellite_constellation_name") == "Starlink" for r in working)
    systems = [s for s in NAVIGATION if any(s in (r.get("satellite_system_names") or ()) for r in working)]
    way = sum(any(s in systems for s in r.get("satellite_system_names") or ()) for r in working)
    purposes = sorted({label for r in working for label in _labels(r) if label.startswith(PURPOSES["weather"])})
    weather = sum(any(label in purposes for label in _labels(r)) for r in working)
    kinds = Counter(r.get("object_type") for r in records)
    every = kinds["PAYLOAD"] + kinds["ROCKET BODY"] + kinds["DEBRIS"]
    out = [
        ("starlink", "Starlink", starlink, f"SpaceX’s internet satellites: {100 * starlink / max(len(working), 1):.0f}% of all that work today.", shown(constellation="Starlink")),
        ("navigation", "GPS and its rivals", way, "GPS, Galileo, GLONASS and BeiDou: the signals your phone finds its way by.", shown(system=systems)),
        ("weather", "Weather", weather, "Most fly low. A few sit far out over one spot and never leave it.", shown(purpose=purposes)),
        ("stations", "Space stations", len(stations), "The International Space Station and Tiangong, and the craft that visit them.", shown(stations=1)),
        ("dead", "No longer working", len(dead), "Nothing has brought them down yet, so they are still going round.", shown(status="Inactive")),
        ("everything", "Satellites and junk", every, f"{n(len(working))} working satellites, {n(len(dead))} that no longer work, {n(kinds['ROCKET BODY'])} rocket stages and "
         f"{n(kinds['DEBRIS'])} pieces of debris.", EVERYTHING),
    ]
    return [{"key": key, "name": name, "count": count, "say": say, "href": href, **({"ids": stations} if key == "stations" else {})}
            for key, name, count, say, href in out if count]


# ---- the list in the bar -----------------------------------------------------------------------------------------------
def held():
    from app.core.state import get_app_data
    return (get_app_data().get("data") or {}).get("tracker_entry") or {"menu": [], "craft": [], "groups": [], "working": 0}


def menu():
    """{"first": entry, "groups": [(key, name, entries)], "last": [entries]}: the Full tracker, the two steps, then everything
    at once and this page. Read by app/layouts/layout_navbar.py for both kinds of page."""
    d = held()
    last = [{"key": "everything", "label": g["name"], "href": g["href"], "count": g["count"]} for g in d["groups"] if g["key"] == "everything"]
    return {"first": {"key": "full", "label": "Full tracker", "href": TRACKER, "count": d["working"] or None}, "groups": d["menu"],
            "last": last + [{"key": "all", "label": "What to watch", "href": ROUTE, "count": None}]}


# ---- the page ----------------------------------------------------------------------------------------------------------
@lru_cache(maxsize=1)
def lands():
    """[[name, [lon, lat, lon, lat, ...]], ...]: each country's outside ring, to a tenth of a degree (app/core/place_words.py)."""
    from app.core.place_words import FULL, _countries
    return json.dumps([[FULL.get(name, name), [round(v, 1) for point in rings[0] for v in point]] for name, rings, _ in _countries()],
                      separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _choice(kind, x, first):
    side = f'<span class="te-n">{n(x["count"])}</span>' if x.get("count") and x["key"] != "stations" else '<span class="te-over"></span>' if kind == "craft" else ""
    ident, href = (x["id"], one(x["id"])) if kind == "craft" else (x["key"], x["href"])
    return f'<a href="{esc(href)}" data-{kind}="{ident}"{" class=is-on" if first else ""}><span>{esc(x["name"])}</span>{side}</a>'


def render(d, config):
    from app.core.reentry_pages import CITIES   # noqa: F401 (place_select reads it)
    craft, groups = d["craft"], d["groups"]
    first = (craft or groups or [None])[0]   # chosen when the page opens: a group, on a day the data holds none of the six
    lists = "".join(f'<div role="group" aria-labelledby="te-{kind}"><h2 id="te-{kind}">{heading}</h2><div class="te-rows">'
                    + "".join(_choice(kind, x, x is first) for x in found) + "</div></div>"
                    for kind, heading, found in (("craft", "Follow one spacecraft", craft), ("group", "Light up a whole group", groups)) if found)
    go = (one(first["id"]), f"Follow {_called(first)} in the tracker") if craft else (first["href"], "Open these in the tracker") if first else None
    chosen = {"craft": [{**c, "href": one(c["id"])} for c in craft], "groups": groups, "lands": LANDS}
    attr = lambda value: esc(json.dumps(value, separators=(",", ":"), ensure_ascii=False, sort_keys=True))   # noqa: E731
    card = (f'<div class="te-words" id="te-words" aria-live="polite"><h2 id="te-name">{esc(first.get("full") or first["name"])}</h2><p id="te-say">{esc(first["say"])}</p></div>'
            '<dl class="te-facts" id="te-facts" hidden></dl>'
            f'<div class="te-act"><a class="wd-link" id="te-follow" href="{esc(go[0])}">{esc(go[1])}</a>{place_select("")}</div>') if first else ""
    return (f'<main class="te-page{"" if config else " is-off"}" id="page-tracker" data-config="{attr(config or {})}" data-chosen="{attr(chosen)}">'
            '<header class="te-top"><div><h1>Follow a satellite, live</h1><p>Every dot is a real satellite, where it is now. Pick one, or light up a whole group.</p></div>'
            f'<a class="wd-go te-go" id="te-open" href="{TRACKER}">Open the full tracker</a></header>'
            f'<div class="te-main"><div class="te-choose">{lists}</div><div class="te-right"><div class="te-sky">'
            '<canvas class="wd-gl" role="img" aria-label="Live globe: the chosen satellite and its path, or the chosen group, where they are now"></canvas>'
            '<canvas class="wd-ov" aria-hidden="true"></canvas></div>'
            f'<section class="te-card">{card}</section></div></div>'
            '<section class="te-more"><h2>Once you are in the tracker</h2><ul>'
            '<li><b>Show only what you care about.</b> Filter by what satellites are for, who runs them, their orbit, launch year, or whether they still work.</li>'
            '<li><b>Press any dot</b> for its name, its job, who runs it and how big it is.</li>'
            '<li><b>Move time</b> a day back or forward, and watch the whole sky go round.</li>'
            '<li><b>See when to look up.</b> Go from any satellite to <a href="/passes">when it passes over you</a>.</li></ul></section>'
            '<p class="te-src" id="te-sources">Orbits: USSPACECOM via Space-Track.org. Working or not, and what each is for: GCAT (J. McDowell, planet4589.org), CC BY 4.0. '
            'Constellation groups: CelesTrak (Dr T.S. Kelso). Facts about the spacecraft: '
            '<a href="https://www.nasa.gov/international-space-station/space-station-facts-and-figures/">NASA, space station</a>, '
            '<a href="https://science.nasa.gov/mission/hubble/overview/about-hubble/">Hubble</a>, <a href="https://science.nasa.gov/mission/landsat-9/">Landsat 9</a> and '
            '<a href="https://nssdc.gsfc.nasa.gov/nmc/spacecraft/display.action?id=1958-002B">Vanguard 1</a>; <a href="https://en.cmse.gov.cn/news/202105/t20210528_48002.html">CMSA, Tiangong</a>; '
            '<a href="https://www.esa.int/articles/about-us/directorates/earth-observation-programmes/envisat/esa-declares-end-of-mission-for-envisat">ESA, Envisat</a>. '
            'Public orbits must not be used to assess collisions. <a href="/sources">All sources</a></p></main>')


def _called(craft):
    return "the space station" if craft["id"] == ISS else craft["name"]


def register_tracker_entry(app):
    """GET /tracker and the outlines its words need. More specific than Dash's catch-all route, so they take these addresses."""
    from app.core.viewer import fleet_preload_header, page_script_url, profile_globe_config
    server, shell = app.server, Shell(app, script="entry.js")

    def view():
        config = profile_globe_config()
        body = render(held(), config) + (f'<script type="module" src="{page_script_url(SCRIPT)}"></script>' if config else "")
        text = shell.document(TITLE, body, description=DESCRIPTION, canonical=f"{SITE}{ROUTE}", current="nav-viz")
        return html_response(text, request.headers.get("If-None-Match"), extra_headers=fleet_preload_header(SCRIPT))

    def outlines():
        return Response(lands(), mimetype="application/json", headers={"Cache-Control": "public, max-age=86400"})
    server.add_url_rule(ROUTE, endpoint="tracker_entry", view_func=view, strict_slashes=False)
    server.add_url_rule(LANDS, endpoint="tracker_lands", view_func=outlines)

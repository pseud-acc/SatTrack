"""What satellites do (D-144): /what-satellites-do and a page for each of the six uses, /what-satellites-do/<slug>.

The question a casual visitor arrives with is "what are they all for?". The entry page puts six everyday uses beside a
live globe; each use has a page with why its satellites fly where they do, five of them to find, and what comes back.

- **Who is in each use** follows GCAT's own purposes (mission_category_labels), and for navigation the four systems that
  cover the whole Earth. The home globe's dataset carries the same groups as flag columns (app/core/home_globe_data.py),
  so the counts in the words and the dots on the globe come from one rule: in_use().
- **The satellites named on each page are chosen by rule** (examples()): the newest or oldest working one of a family, or
  the heaviest telescopes. Nothing is a hand-kept list. A family with nothing working is left out.
- build() runs once at start-up and on each data reload, and keeps only counts, about 25 names and the names of the
  navigation satellites (a few kilobytes).
- Every figure in the words is counted from the data in use, or worked out in the browser from the satellites' orbits at
  that moment (static/viewer/satellite_uses.js). A sentence whose data is missing is left out.
- The pages are plain HTML and links first: they read without the script and without the globe.
"""
import html
import json
import math
import re
from datetime import datetime, timezone

from flask import request

from app.core.page_shell import SITE, TRACKER, Shell, html_response

ROUTE = "/what-satellites-do"
NAME = "What satellites do"
ENTRY_TITLE = "What do satellites do for us?"
HIGH_KM = 35786          # the height at which one trip takes a day
LIGHT_KM_S = 299792.458
STRETCHED = 0.3          # an orbit this far from round is drawn whole and face on, not beside a large Earth
ISS, TIANGONG = 25544, 48274
NAVIGATION = ("GPS", "Galileo", "GLONASS", "Beidou")   # CelesTrak's names for the four systems that cover the whole Earth
PURPOSES = {   # GCAT's purposes, as the objects dataset names them (the start of the label)
    "weather": ("Meteorology",), "calls": ("Communications",), "earth": ("Imaging", "Earth observing science"),
    "science": ("Astronomy", "Scientific studies")}
FLAGS = {"navigation": "flag_navigation", "weather": "flag_weather", "calls": "flag_communications",
         "earth": "flag_earth_observation", "science": "flag_science"}

esc = html.escape


def n(value):
    return f"{int(value):,}"


# ---- who is in each use ------------------------------------------------------------------------------------------------
def in_use(record, key):
    """Whether an object of the objects dataset is one of the working satellites of a use."""
    if record.get("object_type") != "PAYLOAD" or record.get("operational_status") != "Active":
        return False
    if key == "people":
        return record.get("satcat_id") in (ISS, TIANGONG)
    if key == "navigation":
        return any(s in NAVIGATION for s in record.get("satellite_system_names") or ())
    return any(str(label).startswith(PURPOSES[key]) for label in record.get("mission_category_labels") or ())


# ---- plain names -------------------------------------------------------------------------------------------------------
# Names that never change: what NASA and ESA call the telescopes the catalogue lists by code, and the two stations
KNOWN = {20580: "Hubble", 25867: "Chandra", 33053: "Fermi", 25989: "XMM-Newton", ISS: "International Space Station", TIANGONG: "Tiangong"}
KNOWN_NOTES = {20580: "Taking pictures since 1990", 25867: "Sees X-rays", 33053: "Sees gamma rays", 25989: "Europe’s X-ray telescope",
               36395: "Watches the Sun", ISS: "Five agencies, lived in since 2000"}
SPELT = {"BEIDOU": "BeiDou", "ONEWEB": "OneWeb", "METOP": "MetOp", "GOES": "GOES", "OSCAR": "OSCAR", "DMSP": "DMSP", "NOAA": "NOAA", "TDRS": "TDRS"}


def plain_name(record):
    """A catalogue name as people write it: "NAVSTAR 43 (USA 132)" is GPS, USA 132; "COSMOS 2620 (GLONASS)", Cosmos 2620."""
    if record["satcat_id"] in KNOWN:
        return KNOWN[record["satcat_id"]]
    name = str(record.get("object_name") or "").strip()
    gps = re.fullmatch(r"NAVSTAR \d+ \((USA \d+)\)", name)
    if gps:
        return f"GPS, {gps[1]}"
    name = re.sub(r"\s*\([^)]*\)$", "", name)
    name = re.sub(r"^SENTINEL[ -]", "SENTINEL-", name)
    return re.sub(r"[A-Z]{4,}", lambda m: SPELT.get(m[0], m[0].capitalize()), name)


def _named(record):
    """Catalogue placeholders ("OBJECT A", "TBA - TO BE ASSIGNED") are not names."""
    return bool(record.get("object_name")) and not re.match(r"(OBJECT|TBA)\b", record["object_name"])


# ---- the satellites each page names ------------------------------------------------------------------------------------
def height_km(record):
    """The average height of an orbit, from how long a trip takes."""
    turn = float(record["mean_motion"]) * 2 * math.pi / 86400
    return (398600.4418 / turn ** 2) ** (1 / 3) - 6378.137


def over_longitude(record):
    """The longitude a satellite that keeps pace with the Earth stays over, in degrees east (-180 to 180)."""
    t = datetime.fromisoformat(record["epoch"]).replace(tzinfo=timezone.utc)
    days = (t - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / 86400
    turned = 280.46061837 + 360.98564736629 * days
    return (record["ra_of_asc_node"] + record["arg_of_pericenter"] + record["mean_anomaly"] - turned + 540) % 360 - 180


def _stays_put(record):
    return record.get("orbit_class") in ("GEO", "GSO")


def examples(records, details):
    """{use: [(record, note)]}: at most five a use, each by a rule."""
    detail = {d["satcat_id"]: d for d in details or []}
    launched = lambda r: str((detail.get(r["satcat_id"]) or {}).get("launch_datetime") or r.get("launch_year") or "")  # noqa: E731
    order = lambda r: (launched(r), r["satcat_id"])  # noqa: E731
    group = {k: sorted((r for r in records if in_use(r, k) and _named(r) and launched(r)), key=order) for k in (*FLAGS, "people")}
    newest = lambda rows: rows[-1] if rows else None   # noqa: E731
    oldest = lambda rows: rows[0] if rows else None    # noqa: E731
    out = {k: [] for k in group}

    def add(key, record, note):
        if record is not None and record["satcat_id"] not in {r["satcat_id"] for r, _ in out[key]}:
            out[key].append((record, note))

    way = group["navigation"]
    of = lambda name: [r for r in way if name in (r.get("satellite_system_names") or ())]  # noqa: E731
    add("navigation", oldest(way), "The oldest listed as working")
    for name, note in (("GPS", "The newest GPS"), ("Galileo", "Europe’s system"), ("GLONASS", "GLONASS, Russia’s system"),
                       ("Beidou", "China’s system")):
        add("navigation", newest(of(name)), note)

    pictures = [r for r in group["weather"] if "Meteorology (imaging)" in r["mission_category_labels"]]
    still = [(r, over_longitude(r)) for r in pictures if _stays_put(r)]
    for west, east, note in ((-30, 62, "Over Europe and Africa"), (-150, -30, "Over the Americas"), (62, 180, "Over Asia and Australia")):
        add("weather", newest([r for r, lon in still if west <= lon < east]), note)
    heavy = lambda r: ((detail.get(r["satcat_id"]) or {}).get("mass_kg") or 0) >= 1000  # noqa: E731
    add("weather", newest([r for r in pictures if r.get("orbit_class") == "LEO" and 96 <= r["inclination"] <= 101 and heavy(r)]),
        "Flies over both poles")
    add("weather", oldest([r for r, _ in still]), "The oldest listed as working")

    talk = group["calls"]
    for name, label in (("Starlink", "Starlink"), ("OneWeb", "OneWeb"), ("Iridium NEXT", "Iridium")):
        add("calls", newest([r for r in talk if r.get("satellite_constellation_name") == name]), f"The newest {label}")
    add("calls", newest([r for r in talk if r.get("orbit_class") == "GEO" and r["mission_category_labels"] == ["Communications"]
                         and "Business (commercial)" in (r.get("ownership_class_labels") or ())]), "The newest company one that stays put")
    add("calls", oldest(talk), "The oldest listed as working")

    for start, note in (("LANDSAT", "All the world’s land"), ("SENTINEL 2", "Crops and forests"), ("SENTINEL 1", "Radar, sees through cloud"),
                        ("SENTINEL 3", "The colour and warmth of the sea"), ("SENTINEL 6", "The height of the sea")):
        add("earth", newest([r for r in group["earth"] if r["object_name"].replace("-", " ").startswith(start)]), note)

    mass = lambda r: (detail.get(r["satcat_id"]) or {}).get("mass_kg") or 0  # noqa: E731
    telescopes = sorted((r for r in group["science"] if "Astronomy" in r["mission_category_labels"] and mass(r)), key=lambda r: (-mass(r), r["satcat_id"]))
    for r in telescopes[:5]:
        add("science", r, KNOWN_NOTES.get(r["satcat_id"]) or f"Launched in {launched(r)[:4]}")
    for r in sorted(group["people"], key=lambda r: r["satcat_id"]):
        add("people", r, KNOWN_NOTES.get(r["satcat_id"]) or f"China’s station, begun in {launched(r)[:4]}")
    return out


def build(records, details):
    """What the pages say, from the objects dataset's records and object_detail's: kept with the app's data."""
    chosen = examples(records, details)
    uses = {}
    for key, found in chosen.items():
        uses[key] = {"count": sum(in_use(r, key) for r in records),
                     "sats": [{"id": r["satcat_id"], "name": plain_name(r), "note": note, "height_km": round(height_km(r)),
                               "minutes": round(1440 / float(r["mean_motion"]), 1), "stretched": r["eccentricity"] > STRETCHED} for r, note in found]}
    talk = [r for r in records if in_use(r, "calls")]
    working = sum(r.get("object_type") == "PAYLOAD" and r.get("operational_status") == "Active" for r in records)
    uses["calls"].update(low=sum(r.get("orbit_class") == "LEO" for r in talk), high=sum(_stays_put(r) for r in talk),
                         most=bool(working) and len(talk) > working / 2)
    uses["earth"]["both_landsats"] = {"LANDSAT 8", "LANDSAT 9"} <= {r.get("object_name") for r in records if in_use(r, "earth")}
    uses["navigation"]["names"] = {str(r["satcat_id"]): plain_name(r) for r in records if in_use(r, "navigation")}
    return uses


# ---- the words ---------------------------------------------------------------------------------------------------------
def source(url, text):
    return f'<a href="{url}" target="_blank" rel="noopener">{text}</a>'


ESA_ORBITS = source("https://www.esa.int/Enabling_Support/Space_Transportation/Types_of_orbits", "ESA, types of orbits")
ESA_NAV = source("https://www.esa.int/articles/about-us/directorates/resilience-navigation-and-connectivity/navigation/about-satellite-navigation",
                 "ESA, about satellite navigation")
EUSPA = source("https://www.euspa.europa.eu/gnss-timing-and-synchronisation", "EUSPA, timing and synchronisation")
METEOSAT = source("https://www.esa.int/Applications/Observing_the_Earth/Meteorological_missions/meteosat_third_generation/Introducing_MTG", "ESA, Meteosat Third Generation")
METOP = source("https://www.esa.int/Applications/Observing_the_Earth/Meteorological_missions/MetOp_Second_Generation/Introducing_MetOp-SG", "ESA, MetOp Second Generation")
ESA_TELECOM = source("https://www.esa.int/Applications/Connectivity_and_Secure_Communications/About_Telecommunications", "ESA, about telecommunications")
LANDSAT = source("https://science.nasa.gov/mission/landsat-9/", "NASA, Landsat 9")
HUBBLE = source("https://science.nasa.gov/mission/hubble/overview/why-have-a-telescope-in-space/", "NASA, why have a telescope in space?")
XRAYS = source("https://science.nasa.gov/ems/11_xrays/", "NASA, X-rays")
XMM = source("https://www.esa.int/Enabling_Support/Operations/XMM-Newton_operations", "ESA, XMM-Newton operations")
CHANDRA = source("https://chandra.harvard.edu/about/axaf_mission.html", "Chandra X-ray Center")
DEEP = source("https://science.nasa.gov/asset/hubble/hubble-deep-field-image-unveils-myriad-galaxies-back-to-the-beginning-of-time/", "NASA, Hubble Deep Field")
STATION = source("https://www.nasa.gov/international-space-station/space-station-facts-and-figures/", "NASA, station facts and figures")
REBOOST = source("https://www.esa.int/ESA_Multimedia/Videos/2016/02/ISS_reboost", "ESA, station reboost")
GROUP = "“Working” and each satellite’s purpose are as GCAT (J. McDowell, planet4589.org) lists them. Orbits: USSPACECOM via Space-Track.org."
LIVE = '<span data-sky hidden>{}</span>'   # shown by the script once it knows where the satellites are
NAMED = '<b data-name>{}</b>'

# key: (slug, menu title, page heading, page title, description, heading over the words, heading over what comes back)
PAGES = {
    "navigation": ("navigation", "Find your way", "Satellites that help you find your way", "Which satellites does my phone use to find its way?",
                   "GPS, Galileo, GLONASS and BeiDou: which navigation satellites are above you now, how far away they are, and how their signals find you.",
                   "Your phone is listening to these", "What reaches you is a clock"),
    "weather": ("weather", "Check the weather", "Satellites that watch the weather", "Weather satellites: what they see and where they are",
                "The satellites behind the forecast: which ones stay over one place, which fly over the poles, and how much of the Earth each can see now.",
                "Tomorrow’s forecast starts here", "What comes back is the whole sky"),
    "calls": ("calls-and-internet", "Call, stream, get online", "Satellites that carry calls and internet", "How satellites carry calls, TV and internet",
              "Starlink, OneWeb, Iridium and the television satellites: which are above you now, how high they fly, and how long a signal takes to get there and back.",
              None, "What you notice is the wait"),
    "earth": ("watching-the-earth", "Watch over the land", "Satellites that watch over the land", "Satellites that photograph the Earth, and what for",
              "Landsat, Sentinel and the others that picture the Earth: where one has flown in the past day, and what the pictures are used for.",
              "Almost everywhere gets its picture taken", "What comes back is change"),
    "science": ("science", "Look into space", "Satellites that look into space", "Space telescopes: Hubble and others, and where they are now",
                "Hubble, Chandra and the other telescopes in orbit: where they are now, how far out they fly, and why they have to be up there.",
                "Some light never reaches the ground", "What comes back is the distant past"),
    "people": ("people-in-space", "Live up there", "Satellites that people live in", "Space stations: where they are now, and who can see them",
               "The International Space Station and Tiangong: where they are now, who has them overhead, and what the crews do there.",
               "Someone is always up there", "What they see is home"),
}
KEYS = tuple(PAGES)
SLUGS = {p[0]: key for key, p in PAGES.items()}
PLACED = ("navigation", "calls")   # the uses whose words depend on where you are
PICTURES = {   # NASA's own, in the public domain, resized (THIRD_PARTY_NOTICES.md)
    "weather": ("Hurricane Patricia, left, off Mexico in October 2015. One picture from the GOES 13 weather satellite.",
                "NOAA/NASA GOES Project", "GSFC_20171208_Archive_e000523"),
    "earth": ("Harvest time in eastern Kazakhstan, September 2013. Each patch is a field, seen by Landsat 8.",
              "NASA Earth Observatory/USGS", "GSFC_20171208_Archive_e001371"),
    "science": ("The Hubble Deep Field, 1995. Nearly every speck is a galaxy.", "NASA/JPL/STScI Hubble Deep Field Team", "PIA12110"),
    "people": ("Samantha Cristoforetti looks out of the station’s window, September 2022.", "NASA", "iss067e359828"),
}


def href(key):
    return f"{ROUTE}/{PAGES[key][0]}"


def uses():
    """The built figures, or None before the data has loaded."""
    from app.core.state import get_app_data
    return (get_app_data().get("data") or {}).get("uses")


def _sats(d, key):
    return ((d or {}).get(key) or {}).get("sats") or []


def _count(d, key):
    return ((d or {}).get(key) or {}).get("count") or 0


def _sat(d, key, satcat_id):
    return next((s for s in _sats(d, key) if s["id"] == satcat_id), None)


def items(d=None):
    """[(key, title, address)] of the uses the data has satellites for: the menu, the front page, search and the sitemap."""
    d = uses() if d is None else d
    return [(key, PAGES[key][1], href(key)) for key in KEYS if _sats(d, key)]


def heading(d, key):
    if key == "calls":
        return "Most satellites are up there to pass messages on" if d[key].get("most") else "Thousands of satellites pass messages on" \
            if _count(d, key) > 2000 else "These satellites pass messages on"
    return PAGES[key][5]


def said(d, key):
    """The one or two sentences for a use. <b data-...> parts are filled in by the script from the sky at that moment."""
    first, count = NAMED.format(esc(_sats(d, key)[0]["name"])), n(_count(d, key))
    place = '<span data-place></span>'
    if key == "navigation":
        return ("Outdoors, the dot on your phone’s map comes from their signals. It needs <b>four</b> of them"
                + LIVE.format(f", and right now <b data-above></b> are above {place}") + ".")
    if key == "weather":
        return (f"These <b>{count}</b> picture storms or measure the air for the forecast. Some hang over one spot day and night. "
                f"The shaded part of the Earth is all that {first} can see.")
    if key == "calls":
        return ("They link ships, planes and homes that no cable reaches."
                + LIVE.format(f" Right now <b data-above></b> low ones are well up in the sky over {place}."))
    if key == "earth":
        return ("Farmers check crops and rescuers map floods with their pictures. The line is where "
                f"{first} has flown in the past <b>24 hours</b>.")
    if key == "science":
        return ("X-rays and most ultraviolet stop in the air, so telescopes go above it. The line is the path of "
                f"{first}, one of <b>{count}</b> working for science.")
    two = "Two stations take crews. " if len(_sats(d, key)) == 2 else ""
    lived = "People have lived on the International Space Station without a break since <b>November 2000</b>. " if _sat(d, key, ISS) else ""
    return f"{two}{lived}The shading is everywhere the chosen station is above the horizon now."


def why(d, key):
    """Why they fly where they do."""
    if key == "science":
        near = "Hubble flies just above most of the air, where Shuttle crews could reach it. " if _sat(d, key, 20580) else ""
        far = [name for i, name in ((25867, "Chandra"), (25989, "XMM-Newton")) if _sat(d, key, i)]
        out = f"{' and '.join(far)} swing{'s' if len(far) == 1 else ''} far out, to spend most of each trip clear of the Earth’s radiation belts." if far else ""
        return near + out or "Above the air, a telescope sees light that never reaches the ground."
    return {
        "navigation": "Each one broadcasts the exact time. The further away it is, the later its signal arrives, so four signals are enough to work "
                      "out where you are and to correct your phone’s own clock.",
        "weather": "From 36,000 km up, a satellite takes a day to go round once. The Earth turns at the same speed, so it stays over one place and can "
                   "film the same clouds all day.",
        "calls": "A low satellite answers quickly but soon drops below the horizon, so it takes hundreds or thousands to keep one always above you. "
                 "A high one stays put, and a fixed dish can point at it for years.",
        "earth": "It keeps to one path while the Earth turns underneath, so every trip round covers a new strip. After enough trips the strips join up "
                 "and the whole land has been seen.",
        "people": "They fly low, so that crews and supplies can reach them. Thin air still drags on them there, so every so often an engine has to push "
                  "them back up."}[key]


def _trip(minutes):
    hours = minutes / 60
    return f"{minutes:.0f} minutes" if minutes < 180 else f"{hours:.0f} hours" if hours < 48 else f"{hours / 24:.1f} days"


def back(d, key):
    """What comes back: one or two short paragraphs. A sentence about a satellite needs that satellite to be working."""
    if key == "navigation":
        return ["Most fly about 20,000 km up, where a few dozen can cover the whole planet.",
                "Banks, power grids and phone networks set their clocks by them too."]
    if key == "weather":
        return ["The newest kind of Meteosat can picture the whole face of the Earth every 10 minutes.",
                "Others fly low over the poles and measure the air’s heat and moisture for the longer forecasts."]
    if key == "calls":
        u = d[key]
        out = []
        if u.get("low") and u.get("high"):
            out.append(f"{n(u['low'])} of them fly below 2,000 km. {n(u['high'])} sit far above those, at about 36,000 km.")
        fleets = [name for name in ("Starlink", "OneWeb") if any(s["note"] == f"The newest {name}" for s in u["sats"])]
        return out + ["Broadcast television uses the high ones." + (f" Internet fleets such as {' and '.join(fleets)} use the low ones." if fleets else "")]
    if key == "earth":
        return (["Landsat 8 and 9 between them picture all the world’s land every 8 days."] if d[key].get("both_landsats") else []) + [
                "Pictures of the same field, taken years apart, show what has changed."]
    if key == "science":
        chandra, hubble = _sat(d, key, 25867), _sat(d, key, 20580)
        trips = [f"{name}’s trip round the Earth takes {_trip(s['minutes'])}." for name, s in (("Chandra", chandra), ("Hubble", hubble)) if s]
        return ["The light in this picture left most of those galaxies billions of years ago. Hubble collected it over ten days."] + ([" ".join(trips)] if trips else [])
    iss = _sat(d, key, ISS)
    seen = round(1440 / iss["minutes"]) if iss else None
    return ([f"The International Space Station goes round about {seen} times a day, and its crew sees a sunrise on each trip."] if seen else []) \
        + ["Crews test how bodies, plants and materials behave without weight."]


SOURCES = {
    "navigation": f"Four signals, and the time in them: {ESA_NAV}. Banks, grids and phone networks: {EUSPA}. Heights: {ESA_ORBITS}. The count is of GPS, "
                  "Galileo, GLONASS and BeiDou satellites at least 5° above the horizon, worked out from their public orbits.",
    "weather": f"Staying over one place: {ESA_ORBITS}. The shading runs to the satellite’s own horizon, worked out from its height. Meteosat’s pictures: {METEOSAT}. Over the poles: {METOP}. This group is every satellite listed for "
               "weather pictures or for measuring the air by radio.",
    "calls": f"High and low orbits: {ESA_ORBITS}. Broadcasting: {ESA_TELECOM}. “Well up” means at least 25° above the horizon. The shading under a high one is everywhere it is above the horizon. Waits are the distance there "
             "and back at the speed of light, without the time spent in equipment.",
    "earth": f"A new strip each trip: {ESA_ORBITS}. Eight days, and how the pictures are used: {LANDSAT}. The line is worked out from its public orbit. This "
             "group is every satellite listed for pictures by camera or radar, or for Earth science.",
    "science": f"Why above the air: {HUBBLE} and {XRAYS}. Chandra’s and XMM-Newton’s orbits: {CHANDRA} and {XMM}. The picture: {DEEP}. Paths and times are worked out from public orbits. "
               "This group is every satellite listed for astronomy or scientific studies, and the five here are the heaviest telescopes.",
    "people": f"Lived in since 2000, and its sunrises: {STATION}. The pushes back up: {REBOOST}. “Above the horizon” is where it could be seen with nothing in "
              "the way.",
}


def more_link(d, key):
    """(address, words) of the page to go on to."""
    from app.core.state import get_app_data
    store = get_app_data()["data"].get("fleet_pages")
    if key == "navigation":
        return ("/fleets/gps", "Compare GPS with the other systems") if store is not None and any(f.slug == "gps" for f in store.fleets) \
            else ("/fleets", "Compare the systems")
    return {"weather": ("/in-orbit/missions", "See who runs weather satellites"), "calls": ("/fleets", "Compare the fleets"),
            "earth": ("/in-orbit/missions", "See who takes the pictures"), "science": ("/in-orbit/missions", "See the other science satellites"),
            "people": ("/passes", "See when a station passes over you")}[key]


def tracker_link(d, key):
    """(address, words) for the first satellite; the script changes both when another is chosen."""
    first = _sats(d, key)[0]
    if key == "people":
        return f"{TRACKER}?stations=1", "See the stations in the tracker"
    if key == "calls" and first["note"] == "The newest Starlink":
        return f"{TRACKER}?constellation=Starlink", "See Starlink in the tracker"
    return f"{TRACKER}#v=1&sat={first['id']}", f"Follow {first['name']} in the tracker"


# ---- the pages ---------------------------------------------------------------------------------------------------------
def icon(key):
    return f'<span class="wd-i wd-i-{key}" aria-hidden="true"></span>'


def info(ident, inner):
    """A source behind an ⓘ (static/pages/guides.js opens it); without the script it is plain text after the sentence."""
    return (f'<span class="gd-ib"><button type="button" class="gd-info" id="{ident}-info" aria-expanded="false" aria-controls="{ident}-pop" '
            f'aria-label="Where this comes from" hidden>ⓘ</button><span class="gd-pop" id="{ident}-pop">{inner}</span></span>')


def with_info(text, note):
    """Text (HTML with no tag in its last word) with its ⓘ kept on the line of the last word."""
    start, _, last = text.rpartition(" ")
    return f'{start} <span class="gd-end">{last} {note}</span>'


def place_select(key):
    from app.core.reentry_pages import CITIES
    options = "".join(f'<option value="{a},{b}"{" selected" if c == "London" else ""}>{c}</option>' for c, (a, b) in sorted(CITIES.items(), key=lambda x: x[0].replace("ã", "a")))
    return (f'<label class="wd-place" for="wd-place" data-part="place" data-for="{" ".join(PLACED)}" data-now="{key}" hidden><span>Seen from</span>'
            f'<select id="wd-place">{options}</select></label>')


def globe(label):
    return ('<canvas class="wd-gl" role="img" aria-label="' + esc(label) + '"></canvas><canvas class="wd-ov" aria-hidden="true"></canvas>'
            '<p class="wd-msg" hidden>Your browser can’t draw the 3D globe. Everything else on this page works without it.</p>')


def script_data(d, keys):
    """What the script draws for each use: its flag in the globe's dataset, its satellites and where its links go."""
    out = {}
    for key in keys:
        go, words = tracker_link(d, key)
        out[key] = {"flag": FLAGS.get(key, "").removeprefix("flag_") or "crewed", "sats": [{k: s[k] for k in ("id", "name", "minutes", "stretched")} for s in _sats(d, key)],
                    "page": href(key), "go": go, "words": words}
    return out


def _attr(value):
    return esc(json.dumps(value, separators=(",", ":"), ensure_ascii=False, sort_keys=True))


def render_entry(d, config):
    found = items(d)
    if not found:
        return None
    first = found[0][0]
    choices = "".join(f'<a href="{esc(h)}" data-use="{key}"{" class=is-on" if key == first else ""}>{icon(key)}<span>{esc(t)}</span></a>' for key, t, h in found)
    words = "".join(f'<p data-said="{key}"{"" if key == first else " hidden"}>{said(d, key)}</p>' for key, _, _ in found)
    go, text = tracker_link(d, first)
    return (f'<main class="wd-entry{"" if config else " is-off"}" id="page-uses" data-config="{_attr(config or {})}" data-uses="{_attr(script_data(d, [k for k, _, _ in found]))}">'
            f'<div class="wd-sky">{globe("Live globe showing the satellites that do what is chosen beside it")}</div>'
            f'<div class="wd-side"><div class="wd-top"><h1>What satellites do for you</h1>{place_select(first)}</div>'
            f'<div class="wd-six" role="group" aria-label="Choose what you use">{choices}</div>'
            f'<div class="wd-words" aria-live="polite">{words}<div class="wd-act"><a class="wd-go" id="uses-meet" href="{esc(href(first))}">Meet these satellites</a>'
            f'<a class="wd-link" id="uses-track" href="{esc(go)}">{esc(text)}</a></div></div></div></main>'
            + _module())


def _module():
    from app.core.viewer import uses_script_url
    return f'<script type="module" src="{uses_script_url()}"></script>'


def _delays(d):
    """There and back at the speed of light, to a satellite straight up at its average height."""
    sats = [s for s in _sats(d, "calls") if s["note"].startswith("The newest")]
    low, high = [s for s in sats if s["height_km"] < 2000], [s for s in sats if s["height_km"] > 30000]
    picked = low[:2] + high[:1]
    rows = "".join(f'<tr><td>{esc(s["name"])}</td><td>{n(s["height_km"])} km</td><td>{2 * s["height_km"] / LIGHT_KM_S * 1000:.0f} ms</td></tr>' for s in picked)
    foot = ('<p class="wd-fine">A thousand ms make a second. A question and its answer make the trip twice: by a high satellite, about half a second.</p>' if high else
            '<p class="wd-fine">A thousand ms make a second.</p>')
    return (f'<h3>There and back, at the speed of light</h3><table class="wd-table"><thead><tr><th scope="col">To a satellite overhead</th><th scope="col">Height</th>'
            f'<th scope="col">Wait</th></tr></thead><tbody>{rows}</tbody></table>{foot}') if picked else ""


SIGNALS = ('<div data-signals hidden><h3>The four highest over <span data-place></span> now</h3><table class="wd-table"><thead><tr><th scope="col">Satellite</th>'
           '<th scope="col">Distance</th><th scope="col">Signal takes</th></tr></thead><tbody></tbody></table>'
           '<p class="wd-fine">ms is a thousandth of a second. A signal timed 1 ms wrong would put its satellite 300 km out of place.</p></div>')


def _picture(key):
    caption, credit, ident = PICTURES[key]
    note = info("uses-pic", f"Picture: {esc(credit)}, free to use. " + source(f"https://images.nasa.gov/details/{ident}", "Original"))
    return (f'<figure><img src="/static/uses/{PAGES[key][0]}.jpg" alt="{esc(caption)}" loading="lazy" width="1000" height="620">'
            f'<figcaption>{with_info(esc(caption), note)}</figcaption></figure>')


def render_use(d, key, config):
    slug, title, h1, _, _, _, under = PAGES[key]
    sats, count = _sats(d, key), _count(d, key)
    tabs = "".join(f'<a href="{esc(h)}" data-tab="{k}"{" aria-current=page" if k == key else ""}>{icon(k)}<span>{esc(t)}</span></a>' for k, t, h in items(d))
    go, words = tracker_link(d, key)
    more, more_words = more_link(d, key)
    small = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five"}
    meet = ("The two that take crews" if len(sats) == 2 else "The one that takes a crew") if key == "people" \
        else f"Meet {small[len(sats)].lower()} of the {n(count)}" if count > len(sats) else "Meet them"
    rows = "".join(f'<li><a href="/satellite/{s["id"]}" data-i="{i}"><b>{esc(s["name"])}</b><span>{esc(s["note"])}</span><i data-up></i></a></li>' for i, s in enumerate(sats))
    shown = SIGNALS if key == "navigation" else _delays(d) if key == "calls" else _picture(key)
    data = {"key": key, "uses": script_data(d, [key])}
    if key == "navigation":
        data["names"] = d[key]["names"]
    return (f'<main class="wd-page{"" if config else " is-off"}" id="page-use" data-config="{_attr(config or {})}">'
            f'<header class="wd-head"><div data-part="head" data-page="{_attr(data)}"><h1>{esc(h1)}</h1><p>Some of what you did today went through space. Choose something to see '
            f'the satellites that do it.</p></div>{place_select(key)}</header>'
            f'<nav class="wd-tabs" aria-label="What satellites do" data-part="tabs">{tabs}</nav>'
            f'<div class="wd-stage"><section class="wd-left" data-part="left"><h2>{esc(heading(d, key))}</h2><p class="wd-lead">{said(d, key)}</p>'
            f'<h3>Why they fly there</h3><p>{with_info(esc(why(d, key)), info("uses-why", SOURCES[key] + " " + GROUP))}</p>'
            f'<div class="wd-act"><a class="wd-go" id="uses-track" href="{esc(go)}">{esc(words)}</a></div></section>'
            f'<div class="wd-sky">{globe("Live globe of the satellites described beside it")}</div>'
            f'<section class="wd-right" data-part="right"><h3>{esc(meet)}</h3><p class="wd-fine" data-choose hidden>Choose one to find it on the globe.</p>'
            f'<ul class="wd-list">{rows}</ul><a class="wd-link" id="uses-more" href="{esc(more)}">{esc(more_words)}</a></section></div>'
            f'<section class="wd-back" data-part="back"><div>{shown}</div><div><h2>{esc(under)}</h2>{"".join(f"<p>{esc(p)}</p>" for p in back(d, key))}</div></section></main>'
            + _module())


def render_missing():
    return ('<div class="x-frame"><main class="x-page" id="page-uses-missing"><h1 class="x-ptitle">There’s no page at this address</h1>'
            '<p class="x-plede">It may have moved, or the satellites it shows may not be in today’s data.</p>'
            f'<div class="x-sat-actions"><a class="x-cta" href="{ROUTE}">What satellites do</a><a class="x-chip" href="{TRACKER}">Live tracker</a></div></main></div>')


def paths(d=None):
    """The addresses for the sitemap."""
    found = items(d)
    return [ROUTE] + [h for _, _, h in found] if found else []


ENTRY_DESCRIPTION = ("Finding your way, the weather, calls and internet, pictures of the Earth, telescopes and space stations: what satellites are for, "
                     "and which are above you now, on a live globe.")


def register_use_routes(app):
    from app.core.viewer import fleet_preload_header, profile_globe_config
    server, shell = app.server, Shell(app, script="guides.js")

    def missing():
        return html_response(shell.document("Page not found · SatTrack", render_missing(), index=False, current="nav-why"), status=404)

    def answer(title, body, description, path):
        text = shell.document(f"{title} · SatTrack", body, description=description, canonical=f"{SITE}{path}", current="nav-why")
        return html_response(text, request.headers.get("If-None-Match"), extra_headers=fleet_preload_header("satellite_uses.js"))

    @server.route(ROUTE, strict_slashes=False)
    def uses_page():
        d = uses()
        body = render_entry(d, profile_globe_config())
        return answer(ENTRY_TITLE, body, ENTRY_DESCRIPTION, ROUTE) if body else missing()

    @server.route(ROUTE + "/<path:slug>", strict_slashes=False)
    def use_page(slug):
        d, key = uses(), SLUGS.get(slug.rstrip("/"))
        if key is None or not _sats(d, key):
            return missing()
        return answer(PAGES[key][3], render_use(d, key, profile_globe_config()), PAGES[key][4], href(key))

    return shell

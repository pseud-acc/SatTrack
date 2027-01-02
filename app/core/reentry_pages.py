"""The re-entry pages (owner's yes to round 6, 30 Dec 2026; decision D-138):

    /re-entries      Coming down soon: what is forecast to fall, where, and how sure each forecast is
    /re-entries/past   Re-entered objects: everything that has come down since 1957, and the biggest of it
    /re-entries/<id>      one object's re-entry, forecast or past, by its catalogue number

The server writes the words, the figures, the small maps, and an object's map, facts and messages; it hands the browser the
records as JSON in the page (static/viewer/reentries.js draws the lists, the big map and the charts, reentry_globe.js the globe).
Drawn per request, because what they say depends on the time. Data: explore_forecasts.Forecasts (Space-Track's messages) and
reentry_records.Records (GCAT). Class names are unprefixed here and prefixed "x-" on the way out, as every Explore view's.
"""
import html
import json
import re
from datetime import timedelta
from statistics import median

from app.core import explore_forecasts as fx
from app.core.place_words import place, sea_share
from app.core.reentry_records import (FELL, HOW, KINDS, LANDED, LOST, RECENT_DAYS, ROCKET, STARLINK, STEERED, UNKNOWN, kind_of, maker_name,
                                      plain_name, row, site_name)

esc = html.escape
BASE = fx.BASE
MONTHS = "January February March April May June July August September October November December".split()
KM_CITY = 300                 # "passes over" a city: within this of it
LAST_TRIP = 45                # a fallen object's map shows this many minutes of its last orbit
FAR_OFF_KM = 700              # ... unless that orbit never comes this near Space-Track's final point: then it isn't drawn
CITIES = {"London": (51.5, -0.1), "New York": (40.7, -74), "Los Angeles": (34, -118.2), "Toronto": (43.7, -79.4), "Mexico City": (19.4, -99.1),
          "São Paulo": (-23.5, -46.6), "Buenos Aires": (-34.6, -58.4), "Lagos": (6.5, 3.4), "Cairo": (30, 31.2), "Nairobi": (-1.3, 36.8),
          "Cape Town": (-33.9, 18.4), "Paris": (48.9, 2.4), "Berlin": (52.5, 13.4), "Stockholm": (59.3, 18.1), "Reykjavik": (64.1, -21.9),
          "Istanbul": (41, 29), "Dubai": (25.2, 55.3), "Delhi": (28.6, 77.2), "Singapore": (1.4, 103.8), "Beijing": (39.9, 116.4),
          "Tokyo": (35.7, 139.7), "Perth": (-31.9, 115.9), "Sydney": (-33.9, 151.2), "Auckland": (-36.8, 174.8)}


# ---------------------------------------------------------------- words
def link(url, text):
    return f'<a href="{url}" target="_blank" rel="noopener">{text}</a>'


GCAT = link("https://planet4589.org/space/gcat/", "GCAT")
SPACE_TRACK = link("https://www.space-track.org", "Space-Track.org")
ESA_REENTRY = link("https://www.esa.int/Space_Safety/Space_Debris/Reentry_and_collision_avoidance", "ESA, Reentry and collision avoidance")
ESA_ERS2 = link("https://blogs.esa.int/rocketscience/2024/02/05/ers-2-reentry-frequently-asked-questions/", "ESA, ERS-2 questions")
ESA_FOUND = link("https://reentry.esoc.esa.int/home/recovereddebris", "ESA, Recovered debris")
NASA_NAPLES = link("https://www.nasa.gov/blogs/spacestation/2024/04/15/nasa-completes-analysis-of-recovered-space-object/", "NASA, April 2024")


def info(note):
    """The ⓘ after a statement: its source and detail, opened by the browser code. The note is this module's own HTML."""
    return (f'<button type="button" class="re-in" data-note="{esc(note)}" aria-label="Source and detail" aria-expanded="false">'
            '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.4" aria-hidden="true"><circle cx="9" cy="9" r="7.6"/>'
            '<path d="M9 8.2v4.4M9 5.2v.2" stroke-width="1.8" stroke-linecap="round"/></svg></button>')


SAFE = info(f"<p>“The annual risk of an individual human being injured by space debris is under 1 in 100 billion.” ({ESA_ERS2})</p>"
            f"<p>“To date there have been no known injuries resulting from reentering space debris.” About 75% of the Earth is water. ({ESA_REENTRY})</p>"
            f"<p>244 pieces recovered in 64 years, about four tonnes, leaving out four events with dedicated searches: Cosmos 954, Skylab, "
            f"Salyut 7 and Columbia. ({ESA_FOUND})</p>"
            f"<p>In March 2024 a metal support from a pallet of old space station batteries hit a home in Naples, Florida. ({NASA_NAPLES})</p>")
GROUND = ("land", "What reaches the ground",
          "ESA knows of <b>no injuries</b> from falling space debris, and puts the yearly chance for any one person at under 1 in 100 billion. "
          f"Pieces do turn up: it counts <b>244</b> found in 64 years.{SAFE}")
STARLINK_WORDS = (f"SpaceX says it lowers Starlink satellites on purpose and aims for open ocean where it can. {GCAT} lists them all under "
                  "natural decay, so the record can’t say which were steered. We leave it as not recorded.")
STARLINK_NOTE = info(f"<p>{STARLINK_WORDS}</p>")


# Weight and size, as GCAT's own documentation defines its columns (quoted in pipeline/transform/docs/columns/gcat__satcat_psatcat.md).
# The re-entry files give GCAT's dry mass where it has one, else its mass at launch; the estimate mark is the launch mass's.
WEIGHT_NOTE = (f"<p>From {GCAT}. Where GCAT gives a dry mass, the weight without fuel, this is it: “a reasonable proxy for the mass of the object after "
               "its active lifetime”. Where it gives none, this is the mass “at launch (meaning, at initial orbital insertion)”.</p>")
WEIGHT_ESTIMATED = "<p>GCAT marks this object’s mass at launch as an estimate, “hopefully good to about 20 percent”.</p>"
NO_WEIGHT = f"<p>{GCAT} gives no weight for this object.</p>"
SIZE_NOTE = (f"<p>From {GCAT}: the longest and the second longest dimensions “of the main body of the object”, and the widest reach "
             "“of the entire object across all appendages (booms, solar arrays, antennae)” where its panels reach further.</p>")
NO_SIZE = f"<p>{GCAT} gives no size for this object.</p>"
PANELS = re.compile(r"pan|panel|dish|ant", re.I)   # a shape with panels, a dish or an antenna: the same rule as the drawing (reentries.js, sketch)


def metres(v):
    return f"{v:g} m"


def size_words(f):
    """An object's recorded size in words, or None when GCAT gives none. A body much shorter than it is wide is flat, so it is "wide" and "thick";
    the reach across its panels is added when GCAT's shape names panels and they reach past the body (the rule the drawing uses)."""
    length, wide, reach = f.get("length_m"), f.get("diameter_m"), f.get("span_m")
    if not length or not wide:
        return metres(length) + " long" if length else metres(wide) + " wide" if wide else None
    flat = length < wide * 0.5
    said = f"{metres(wide)} wide, {metres(length)} thick" if flat else f"{metres(length)} long, {metres(wide)} wide"
    if reach and PANELS.search(f.get("shape") or "") and reach > (wide if flat else max(wide, length)) * 1.05:
        said += f", {metres(reach)} across its panels"
    return said


def n(v):
    return f"{v:,}"


def many(count, one, more=None):
    return f"{count:,} {one if count == 1 else more or one + 's'}"


def cap(text):
    return text[:1].upper() + text[1:]


def an(noun):
    return ("an " if noun[:1] in "AEIO" else "a ") + noun


def window(minutes):
    """"±4 h", its number and unit never parted."""
    return "window not given" if minutes is None else f"±{round(minutes / 60)}\u00a0h" if minutes >= 120 else f"±{minutes}\u00a0min"


def day_time(t):
    return f"{t.day} {fx.MON[t.month - 1]}, {t:%H:%M}"


def day_long(t):
    return f"{t.day} {MONTHS[t.month - 1]} {t.year}"


def span(days):
    if days < 2:
        return "1 day or less"
    if days < 60:
        return f"{days} days"
    if days < 730:
        return f"{round(days / 30.44)} months"
    years = days / 365.25
    return f"{years:.0f} years" if days >= 3650 or abs(years - round(years)) < 0.05 else f"{years:.1f} years"


def hours(h):
    return f"{round(h * 60)} minutes" if h < 1.5 else f"{round(h)} hours" if h < 72 else f"{round(h / 24)} days"


def weight(kg):
    if not kg:
        return "Not recorded"
    if kg < 1:
        return "Under 1 kg"
    if kg < 1000:
        return f"{round(kg):,} kg"
    tonnes = f"{kg / 1000:.1f}".removesuffix(".0") if kg < 9950 else f"{kg / 1000:.0f}"
    return f"{tonnes} tonne{'' if tonnes == '1' else 's'}"


def point(lat, lon, digits=1):
    a, b = round(abs(lat), digits), round(abs(lon), digits)
    show = (lambda v: f"{v:.1f}".removesuffix(".0")) if digits else (lambda v: f"{v:.0f}")
    return f"{show(a)}°\u00a0{'S' if lat < 0 else 'N'}, {show(b)}°\u00a0{'W' if lon < 0 else 'E'}"


def who(name):
    """A name as it reads in a sentence: "an Electron kick stage" names a kind of object, so it takes an article."""
    return an(name) if name.endswith(("kick stage", "upper stage")) else name


# ---------------------------------------------------------------- the parts both pages share
def head(active, title, lede):
    return (fx.tabs(active) + f'<h1 class="ptitle">{title}</h1><p class="plede">{lede}</p>')


def context(notes):
    """The tabs that say what the page is about, the first one open."""
    return ('<section class="re-ctx"><div class="re-tabs" role="tablist" aria-label="About re-entries">'
            + "".join(f'<button type="button" role="tab" id="re-t-{k}" aria-controls="re-n-{k}" aria-selected="{"true" if i == 0 else "false"}"'
                      f'{"" if i == 0 else " tabindex=\"-1\""}>{title}</button>' for i, (k, title, _) in enumerate(notes))
            + "</div>" + "".join(f'<div class="re-note{" on" if i == 0 else ""}" role="tabpanel" id="re-n-{k}" aria-labelledby="re-t-{k}"><p>{text}</p></div>'
                                 for i, (k, _, text) in enumerate(notes)) + "</section>")


def numbers(title, items):
    return (f'<section class="re-nb" aria-label="{title}"><h2>{title}</h2><dl>'
            + "".join(f"<div><dd>{value}</dd><dt>{label}</dt></div>" for value, label in items) + "</dl></section>")


def in_data(html_text):
    """The browser code writes this HTML as it is, and _prefix can't see classes inside JSON, so they are prefixed here."""
    return re.sub(r'class="(?=[a-z])', 'class="x-', html_text)


def payload(name, data):
    text = data if isinstance(data, str) else json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    return f'<script type="application/json" id="{name}">{text.replace("</", "<\\/")}</script>'


# ---------------------------------------------------------------- how good the forecasts have been
LEADS = ((0, 6), (6, 24), (24, 48), (48, 96), (96, None))


def forecasts_before(o):
    """The messages of a fallen object that were forecasts: sent before it fell, about a time still to come. A message about a time
    already past reports a fall, and Space-Track sometimes corrects one later, so it is never scored as a forecast."""
    end = o["last"]["due"]
    return [m for m in o["msgs"] if m is not o["last"] and m["issued"] < m["due"] and m["issued"] < end - timedelta(minutes=5)]


def track_record(F):
    """How each forecast of an object that has since come down compares with Space-Track's final message, by how far ahead it was
    sent: a dict per LEADS, or None where there are none. error and worst: hours; held: it fell inside the window."""
    found, objects = [[] for _ in LEADS], set()
    for o in F.objects.values():
        end = o["last"]
        if end["issued"] <= end["due"]:
            continue
        objects.add(o["id"])
        for m in forecasts_before(o):
            ahead = (end["due"] - m["issued"]).total_seconds() / 3600
            k = next(i for i, (_, most) in enumerate(LEADS) if most is None or ahead <= most)
            found[k].append((o["id"], abs((m["due"] - end["due"]).total_seconds()) / 3600, (m["window"] or 0) / 60))
    bands = [{"forecasts": len(q), "objects": len({i for i, _, _ in q}), "error": median(e for _, e, _ in q), "worst": max(e for _, e, _ in q),
              "held": sum(e <= w for _, e, w in q)} if q else None for q in found]
    first = min((m["issued"] for i in objects for m in F.objects[i]["msgs"]), default=None)
    return {"bands": bands, "objects": len(objects), "since": first}


def _sure(record):
    """The context note on how sure the times are; the general half alone until there is enough to count."""
    bands, near = record["bands"], [b for b in record["bands"][:4] if b]
    total, held = sum(b["forecasts"] for b in near), sum(b["held"] for b in near)
    if total < 20 or not bands[0] or not bands[3]:
        return ("Forecasts sharpen as the fall gets closer, because there is less of the journey left to go wrong. The window isn’t a guarantee: "
                "some objects fall outside it.")
    names = ("last 6 hours", "6 to 24 hours", "1 to 2 days", "2 to 4 days", "Earlier than that")
    parts = ". ".join(f"{cap(name)}, {b['held']} of {b['forecasts']}" for name, b in zip(names, bands) if b)
    return (f"Forecasts sharpen as the fall gets closer: typically {hours(bands[3]['error'])} out at two to four days, and {hours(bands[0]['error'])} in "
            f"the last six hours. The window isn’t a guarantee: <b>{held} of {total}</b> forecasts held."
            + info(f"<p>Held means the object came down inside the window. Our own check of messages sent since {day_long(record['since'])} for "
                   f"{many(record['objects'], 'object')} that {'has' if record['objects'] == 1 else 'have'} come down, against Space-Track’s final message.</p>"
                   f"<p>By how far ahead the forecast was sent: {parts[0].lower() + parts[1:]}. {'It’s a small sample.' if total < 300 else ''}</p>"))


# ---------------------------------------------------------------- where a path goes
def overhead(F, o, at):
    """({city: how many times the object passes within KM_CITY of it before its window closes}, the share of that path over sea),
    worked out from its latest orbit and kept for ten minutes. ({}, None) without an orbit."""
    import numpy as np
    stamp = at.replace(minute=at.minute // 10 * 10, second=0, microsecond=0)
    if o.get("overhead", (None,))[0] == stamp:
        return o["overhead"][1]
    m, out = o["last"], ({}, None)
    half = m["window"] or 0
    if F.propagator(o):
        begin = max(-half, (at - m["due"]).total_seconds() / 60)
        points = F.track(o, m["due"], half, 1, start=begin)
        if points:
            when, lon, lat = (np.array(v) for v in zip(*points))
            la, lo = np.radians(lat), np.radians(lon)
            over = {}
            for city, (a, b) in CITIES.items():
                a, b = np.radians(a), np.radians(b)
                near = np.sin(la) * np.sin(a) + np.cos(la) * np.cos(a) * np.cos(lo - b) >= np.cos(KM_CITY / 6371)
                starts = near & ~np.concatenate(([False], near[:-1] & (np.diff(when) < 1.5)))
                if starts.any():
                    over[city] = int(starts.sum())
            out = (over, sea_share(lat, lon))
    o["overhead"] = (stamp, out)
    return out


def _points(points, step=1):
    """A path for the browser: [lon, lat] every minute, null where the calculation has a gap."""
    out, last = [], None
    for t, lon, lat in points:
        if t % step:
            continue
        if last is not None and t - last > step:
            out.append(None)
        out.append([round(lon, 1), round(lat, 1)])
        last = t
    return out


def last_trip(F, o):
    """A fallen object's last LAST_TRIP minutes as [(minutes, lon, lat)], ending at the point its last public orbit comes nearest to
    Space-Track's final one: a falling object runs ahead of its last orbit, so the clock alone would end the line too early. []
    without an orbit, or when it never comes within FAR_OFF_KM."""
    import numpy as np
    m = o["last"]
    if m["lat"] is None or m["lon"] is None or not F.propagator(o):
        return []
    points = F.track(o, m["due"], 30, 1, start=-90)
    if not points:
        return []
    lon, lat = np.radians([p[1] for p in points]), np.radians([p[2] for p in points])
    a, b = np.radians(m["lat"]), np.radians(m["lon"])
    km = 6371 * np.arccos(np.clip(np.sin(lat) * np.sin(a) + np.cos(lat) * np.cos(a) * np.cos(lon - b), -1, 1))
    late = [i for i, p in enumerate(points) if p[0] >= -30]
    if not late:
        return []
    end = min(late, key=lambda i: km[i])
    return points[max(0, end - LAST_TRIP):end + 1] if km[end] < FAR_OFF_KM else []


def fact_row(F, o):
    """What is known about a forecast object (its reentry_objects record), or {}."""
    return F.facts.get(o["id"]) or {}


def kind_words(kind, letter=None):
    return {STARLINK: "Starlink internet satellite", ROCKET: "Used rocket stage"}.get(kind, KINDS[kind])


def object_kind(F, o):
    f = fact_row(F, o)
    if not f.get("sat_type_class"):
        f = {"sat_type_class": {"p": "P", "r": "R"}.get(o["type"], "D"), "gcat_name": o["name"],
             "satellite_program_display_name": "Starlink" if o["name"].startswith("Starlink") else None}
    return kind_of(f)


def lands_at(m):
    """The place under Space-Track's 10 km point, in words, or None."""
    return None if m["lat"] is None or m["lon"] is None else place(m["lat"], fx.east_west(m["lon"]))


def _browser(F, o, at, late=False):
    """One forecast object for reentries.js. Times are ISO, UTC."""
    m, f = o["last"], fact_row(F, o)
    period = (o["elements"] or {}).get("orbital_period")
    out = {"id": o["id"], "name": o["name"], "type": o["type"], "kind": kind_words(object_kind(F, o)), "starlink": object_kind(F, o) == STARLINK,
           "due": m["due"].isoformat(), "window": m["window"] or 0, "sent": m["issued"].isoformat(), "next": m["next"], "high": o["hi"],
           "tilt": o["inc"], "band": o["band"], "period": period, "lat": m["lat"], "lon": None if m["lon"] is None else round(fx.east_west(m["lon"]), 1),
           "place": lands_at(m), "kg": f.get("mass_kg"), "weight": weight(f["mass_kg"]) if f.get("mass_kg") else "Weight not recorded",
           "up": f.get("gcat_launch_date"), "over": {}, "path": []}
    if late:
        seen = F.seen_after(o)
        out["seen"] = seen.isoformat() if seen else None
    else:
        out["over"] = overhead(F, o, at)[0]
        out["path"] = _points(F.path(o, at))
    return out


# ---------------------------------------------------------------- Coming down soon
def _source_note(F):
    stamp = f", data of {day_time(F.generated_at)} UTC" if F.generated_at else ""
    return (f"<p>Re-entry forecasts: USSPACECOM, through {SPACE_TRACK} (its Tracking and Impact Prediction messages){stamp}. SatTrack collects them "
            "every six hours.</p><p>The shaded band and the path are SatTrack’s own drawing from the latest public orbit. They aren’t part of "
            "Space-Track’s forecast.</p>")


def inside(xy, r):
    """A mark's place with the whole mark on the map: a point beyond its edge (75° S, 84° N) stands at the edge."""
    return xy[0], min(max(xy[1], r), fx.MH - r)


def mini(F, o):
    """The small map on a Just came down card: its last half trip and where the final message puts it."""
    xy = fx._dot_xy(o)
    if not xy:
        return ""
    xy = inside(xy, 28)
    line = fx.path_svg(last_trip(F, o), True)
    return ('<svg class="fx-map re-mini" viewBox="0 0 {:.0f} {:.0f}" aria-hidden="true"><path class="rx-ocean" d="{}"/><use class="rx-land" '
            'href="#fx-land"/>{}<circle class="re-ring" cx="{:.0f}" cy="{:.0f}" r="52"/><circle class="fx-dot fx-{}" cx="{:.0f}" cy="{:.0f}" r="26"/></svg>'
            ).format(fx.MW, fx.MH, fx.OUTLINE, line, *xy, o["type"], *xy)


def soon_page(F, at):
    soon, downs, late = F.soon(at), F.downs(at, at_least=4), F.late(at)
    lede = ("Satellites and rocket parts about to drop out of orbit, and where each one could come down." + info(_source_note(F)))
    nxt = F.next_down(soon, at)
    title = f"Next to fall: {esc(who(nxt['name']))}" if nxt else "Coming down soon"
    out = ['<div class="frame"><div class="page fx-page re" id="fx-soon">', fx.land_defs(), head("soon", title, lede), context([
        ("why", "Why it matters", "Thin air pulls low satellites down. Most burn up, but <b>20 to 40%</b> of a very large object can reach the ground, so "
         "falls are tracked." + info(f"<p>ESA gives 20 to 40% for large objects such as Skylab and Salyut 7. “In general, most objects burn up entirely.” ({ESA_REENTRY})</p>")),
        ("how", "How a forecast works", "Space-Track, the US military’s tracking service, says when each object should be <b>10 km up</b>, with a window "
         "either side. One trip round the Earth takes about 90 minutes at this height, so a window of hours is a long path, not a place."
         + info("<p>Space-Track: “LAT / LON values show the location above which an object is predicted to arrive at 10km altitude during its descent, not "
                "the predicted Earth impact location.”</p>")),
        ("sure", "How sure the times are", _sure(track_record(F))), GROUND])]
    marked = sum(o["hi"] for o in soon)
    payloads = sum(o["type"] == "p" for o in soon)
    if soon:
        figure, label = fx.f_next_stat(nxt["last"]["due"], at, nxt["last"]["window"])
        high = info("<p>Space-Track’s definition: “High-interest reentries are payloads, objects ≥ 1m2 or objects that historically survive reentry.”</p>"
                    "<p>In plain words: satellites, things a square metre or bigger, and kinds of object whose pieces have reached the ground before.</p>"
                    "<p>Space-Track decides which to mark." + ("" if marked else f" It has marked none of these, although {payloads} of the {len(soon)} are payloads.") + "</p>")
        first = numbers("Right now", [(n(len(soon)), f"object{'' if len(soon) == 1 else 's'} with an open forecast"), (n(marked), "marked high interest" + high),
                                      (figure.replace(" ", "\u00a0", 1), label.replace(fx.f_window(nxt["last"]["window"]), window(nxt["last"]["window"])))])
    else:
        first = numbers("Right now", [("0", "objects with an open forecast")])
    cards = "".join(f'<a href="{BASE}/{o["id"]}">{mini(F, o)}<b>{esc(o["name"])}</b>' + (f"<span>{cap(lands_at(o['last']))}</span>" if lands_at(o["last"]) else "")
                    + f'<span>{day_time(o["last"]["due"])} UTC</span></a>' for o in downs[:4])
    more = f'<p class="hint"><a href="{fx.PAST}">All {len(downs)} are in Re-entered objects</a></p>' if len(downs) > 4 else ""
    out.append(f'<div class="re-flow">{first}<section class="re-jc" id="fx-downs"><h2>Just came down</h2><div class="re-mm">'
               + (cards or '<p class="hint">No recent falls to show.</p>') + f"</div>{more}</section>")
    if soon:
        out.append('<section class="panel" id="fx-where"><div class="phead"><h2>Where they could come down</h2><div class="legend">'
                   + "".join(f'<span><i class="sw fx-{k}"></i>{fx.TYPE_NAME[k]}</span>' for k in "prdu" if any(o["type"] == k for o in soon))
                   + '</div><label class="re-sel">Paths over <select id="fx-city"><option value="">Choose a city</option>'
                   + "".join(f"<option>{c}</option>" for c in sorted(CITIES, key=lambda c: c.replace("ã", "a"))) + '</select></label></div>'
                   '<div id="fx-over" aria-live="polite"></div><div id="fx-map"></div><div id="fx-info"></div></section>')
    out.append("</div>")
    if not soon and not late:
        out.append(fx.empty(F))
    if soon or late or F.low:
        shares = [s for s in (overhead(F, o, at)[1] for o in soon) if s is not None]
        out.append('<section class="panel" id="fx-list"><p class="hint">Loading the list…</p></section>' + payload("fx-data", {
            "now": at.isoformat(timespec="minutes"), "cities": CITIES, "sea": round(100 * median(shares)) if shares else None,
            "soon": [_browser(F, o, at) for o in soon], "late": [_browser(F, o, at, late=True) for o in late],
            "low": [{**r, "seen": r["seen"].isoformat(timespec="minutes")} for r in F.low],
            "map": {"width": fx.MW, "height": fx.MH, "south": fx.SOUTH, "north": fx.NORTH, "outline": fx.OUTLINE}, "safe": SAFE}))
    return "".join(out + [fx.caveat(F), "</div></div>"])


# ---------------------------------------------------------------- one object's re-entry
def verdict(o):
    """How the forecasts of a fallen object compared with its end, in a sentence."""
    end = o["last"]["due"]
    before = forecasts_before(o)
    if not before:
        return "Space-Track sent no forecast before it fell."

    def out(m):
        h = (m["due"] - end).total_seconds() / 3600
        a = abs(h)
        size = f"{round(a * 60)} minutes" if a < 1.5 else many(round(a), "hour") if a < 48 else f"{a / 24:.1f} days"
        return "within minutes" if a < 0.1 else f"{size} too {'late' if h > 0 else 'early'}"

    ahead = lambda m: hours((end - m["issued"]).total_seconds() / 3600)
    if len(before) == 1:
        return f"The one forecast sent before it fell, {ahead(before[0])} ahead, was {out(before[0])}."
    return (f"{cap(ahead(before[0]))} before it fell, the forecast was {out(before[0])}. By {ahead(before[-1])} before, it was {out(before[-1])}.")


def fallen_when(x):
    """When a fall in GCAT's records happened, as exactly as GCAT knows it: (words, how well it is known)."""
    from datetime import datetime
    p, t = x["date_precision"], datetime.fromisoformat(x["date"])
    unsure, unit = p.endswith("?"), p.rstrip("?")
    if unit in ("minute", "second"):
        return f"{day_long(t)}, {'about ' if unsure else ''}{t:%H:%M} UTC", "Known to about a minute" if unsure else "Known to the minute"
    if unit == "day":
        return ("About " if unsure else "") + day_long(t), "Known roughly" if unsure else "Known to the day"
    if unit == "month":
        return f"{'About ' if unsure else ''}{MONTHS[t.month - 1]} {t.year}", "Known roughly"
    return f"About {t.year}", "Known roughly"


HOW_SENTENCE = {FELL: "It fell by itself, slowed by thin air.", STEERED: "It was steered down on purpose, with a last engine burn.",
                LANDED: "It landed.", LOST: "It was lost in an accident.", UNKNOWN: "How it came down isn’t recorded."}


def where_words(F, o, state):
    m = o["last"]
    spot = lands_at(m)
    if state == "down":
        return ("Space-Track’s final message put it 10 km above " + (spot or "a place it doesn’t give") + f" at {day_time(m['due'])} UTC, {window(m['window'])}.")
    if state in ("due", "gone"):
        seen = F.seen_after(o)
        return ("Its window has closed with no final message from Space-Track."
                + (f" It was still in orbit on {day_time(seen)} UTC, so it has outlasted its forecast." if seen else ""))
    band = o["band"]
    first = ("" if band is None else "Could come down almost anywhere: its orbit passes over nearly every latitude." if band >= 80
             else f"Could come down anywhere between {band:.1f}° S and {band:.1f}° N (shaded), the latitudes its orbit passes over.")
    if not o["elements"]:
        return first
    turns = (m["window"] or 0) / (o["elements"].get("orbital_period") or 90.0)
    trips = "less than one trip" if turns < 0.5 else many(round(turns), "trip")
    return (f"{first} The window is about {trips} round the Earth each way" + ("; the line shows the 3 closest, brightest at the forecast time." if turns > 3
            else "; the line is that path, brightest at the forecast time."))


def object_map(F, o, state, at):
    """The object's own map, for the page about it."""
    xy, down = fx._dot_xy(o), state == "down"
    line = last_trip(F, o) if down else [] if state in ("due", "gone") else F.path(o, at)
    dot = (f'<circle class="fx-ring" cx="{xy[0]:.1f}" cy="{xy[1]:.1f}" r="22"/><circle class="fx-dot fx-{o["type"]}" cx="{xy[0]:.1f}" cy="{xy[1]:.1f}" r="11"/>' if xy else "")
    return fx.map_svg(("" if down else fx.band_svg(o)) + fx.path_svg(line, down) + dot, f"Where {o['name']} {'came' if down else 'could come'} down"), bool(line)


def message_table(o):
    cell = lambda label, value: f'<td data-l="{label}"><span>{value}</span></td>'
    rows = "".join("<tr>" + cell("Sent (UTC)", day_time(m["issued"])) + cell("Forecast (UTC)", day_time(m["due"])) + cell("Window", window(m["window"]))
                   + cell("10 km up over", "Not given" if m["lat"] is None or m["lon"] is None else point(m["lat"], fx.east_west(m["lon"])))
                   + cell("Direction", esc(cap(m["dir"])) if m["dir"] else "Not given") + cell("Next report", f"in {m['next']} h" if m["next"] else "None given") + "</tr>"
                   for m in reversed(o["msgs"]))
    return ('<div class="tscroll"><table class="rx-table fx-table"><thead><tr><th>Sent (UTC)</th><th>Forecast (UTC)</th><th>Window</th><th>10 km up over</th>'
            f"<th>Direction</th><th>Next report</th></tr></thead><tbody>{rows}</tbody></table></div>")


def subject(F, R, satcat_id, at):
    """Everything the page about one object draws from, or None when it neither has a forecast nor has come down."""
    from datetime import datetime
    o = F.get(satcat_id) if F is not None else None
    record = R.get(satcat_id) if R is not None else None
    if o is None and record is None:
        return None
    state = F.state(o, at) if o else "down"
    if record is not None and state != "down":   # GCAT has it down though Space-Track sent no final message
        state = "listed"
    facts = record or fact_row(F, o)
    x = row(record) if record else None
    launched = facts.get("gcat_launch_date")
    up = datetime.fromisoformat(launched) if launched else None
    if o and state == "down":
        end = o["last"]["due"]
    elif x:
        end = datetime.fromisoformat(x["date"])
    else:
        end = None
    kind = kind_of(record) if record else object_kind(F, o)
    letter = {"P": "p", "R": "r", "D": "d"}[x["type"]] if x else o["type"]
    where = lands_at(o["last"]) if o and state == "down" else x["place"] if x else None
    return {"o": o, "x": x, "facts": facts, "state": state, "fallen": end is not None, "end": end, "up": up, "kind": kind, "type": letter,
            "name": x["name"] if x else o["name"], "place": where, "how": x["how"] if x else UNKNOWN,
            "days": max(1, ((end or at) - up).days) if up else None, "id": satcat_id}


def _ended(s):
    """When it came down: from Space-Track's final message, else as exactly as GCAT knows it."""
    return f"{day_long(s['end'])}, {s['end']:%H:%M} UTC" if s["o"] and s["state"] == "down" else fallen_when(s["x"])[0]


def object_words(s, at):
    """(title, description, heading, paragraphs) of an object's page, for its head and the words sent before the scripts."""
    name, kind = s["name"], kind_words(s["kind"])
    born = f"launched on {day_long(s['up'])}" if s["up"] else "launch date not recorded"
    body = [f"{'A ' + kind if kind.startswith('Starlink') else cap(an(kind[0].lower() + kind[1:]))}, {born}"
            + (f", weighing {weight(s['facts']['mass_kg'])}" if s["facts"].get("mass_kg") else "") + "."]
    size, weighed = size_words(s["facts"]), bool(s["facts"].get("mass_kg"))
    measured = (f"It {'was' if s['fallen'] else 'is'} {size}." if size else "") + ("" if size and weighed else
                f"{' ' if size else ''}Its {' and '.join(w for w, known in (('weight', weighed), ('size', size)) if not known)} "
                f"{'isn’t' if size or weighed else 'aren’t'} recorded.")
    if s["fallen"]:
        when = _ended(s)
        first = f"{name} came down {'' if when.startswith('About') else 'on ' if when[0].isdigit() else 'in '}{when[0].lower() + when[1:]}" + (f", over {s['place']}" if s["place"] else "") + "."
        up = f"It had been in orbit for {span(s['days'])}." if s["days"] else ""   # what is known first
        body.append(" ".join(q for q in ((up, HOW_SENTENCE[UNKNOWN]) if s["how"] == UNKNOWN else (HOW_SENTENCE[s["how"]], up)) if q))
        return f"{name}: when and where it came down · SatTrack", f"{first} {body[0]}", f"{name}: how it came down", [first, *body, measured]
    m = s["o"]["last"]
    if s["state"] in ("due", "gone"):
        first = f"{name} was forecast to come down around {day_time(m['due'])} UTC, {window(m['window'])}. Space-Track hasn’t confirmed a fall."
    else:
        first = f"{name} is forecast to come down around {day_time(m['due'])} UTC, {window(m['window'])}."
    body.append(f"Space-Track has sent {many(len(s['o']['msgs']), 'message')} about it. See its map, how the forecast has moved and every message.")
    return f"{name}: re-entry forecast · SatTrack", f"{first} {body[0]}", f"{name}: re-entry forecast", [first, body[0], measured, *body[1:]]


def _facts(s):
    f, x = s["facts"], s["x"]
    size = size_words(f)
    low, high = f.get("canonical_perigee_km"), f.get("canonical_apogee_km")
    tilt = f.get("canonical_inclination_deg") or (s["o"] or {}).get("inc")
    purpose = f.get("purpose_group")
    listed = [("Operator", (f.get("operator_name") or "").replace("SpaceX/Seattle", "SpaceX")), ("Country", f.get("owner_state_name")),
              ("Built by", maker_name(f.get("manufacturer_name"))), ("What for", purpose if s["type"] == "p" else None),
              ("Size", size or "Not recorded", info(SIZE_NOTE if size else NO_SIZE)),
              ("Weight", None if f.get("mass_kg") else "Not recorded", info(NO_WEIGHT)),   # a recorded weight is one of the figures at the top
              ("Launched on", plain_name(None, f.get("launch_vehicle_type")) if f.get("launch_vehicle_type") else None), ("From", site_name(f.get("launch_site_name"))),
              ("Listed height", None if not high else f"{round(high):,} km" if round(low or high) == round(high) else f"{round(low or 0):,} to {round(high):,} km"),
              ("Orbit’s tilt", f"{tilt:.1f}°".replace(".0°", "°") if tilt else None),
              ("Worked for", span(x["days_worked"]) if x and x["days_worked"] else None), ("Catalogue number", str(s["id"])),
              ("Launch designation", f.get("cospar_id"))]
    return "".join(f"<div><dt>{a}</dt><dd>{esc(b)}{''.join(note)}</dd></div>" for a, b, *note in listed if b)


def object_page(F, R, satcat_id, at):
    s = subject(F, R, satcat_id, at)
    if s is None:
        return unknown_page(F)
    o, x, state, fallen, name = s["o"], s["x"], s["state"], s["fallen"], esc(s["name"])
    f = s["facts"]
    rocket, site = f.get("launch_vehicle_type"), site_name(f.get("launch_site_name"))
    born = ""
    if s["up"]:
        mates = f.get("launch_payload_count") or 0
        born = f"Launched {day_long(s['up'])}" + (f" on {an(esc(rocket))}" if rocket else "") + (f" from {esc(site)}" if site else "")
        born += f", one of {mates + 1:,} satellites on board" if mates and s["kind"] in (0, STARLINK) else ""   # a station's modules are listed as payloads of their own
    who_words = ", ".join(esc(v) for v in ((f.get("operator_name") or "").replace("SpaceX/Seattle", "SpaceX"), f.get("owner_state_name")) if v)
    lede = kind_words(s["kind"]) + (f", {who_words}" if who_words else "") + (f". {born}." if born else ".")
    stamp = f", data of {day_time(F.generated_at)} UTC" if F is not None and F.generated_at else ""
    lede += info(f"<p>Forecasts: USSPACECOM, through {SPACE_TRACK}{stamp}. Launch, weight and size: {GCAT}, CC BY 4.0. Heights: public orbits from {SPACE_TRACK}.</p>")
    label = "Came down" if fallen else "Window passed" if state in ("due", "gone") else "Open forecast"
    badge = f'<span class="re-bdg{" dn" if fallen else ""}">{label}</span>'
    if o and o["hi"] and not fallen:
        badge += ' <span class="fx-hi">● High interest</span>'
    m = o["last"] if o else None
    figures = []
    if fallen:
        exact = o and state == "down"
        figures.append((f"{day_time(s['end'])} UTC" if exact else esc(fallen_when(x)[0]),
                        f"{'landed' if s['how'] == LANDED else 'came down'}{' over ' if s['how'] != LANDED else ' in '}{esc(s['place'])}" if s["place"] else "when it came down"))
        if s["days"]:
            figures.append((span(s["days"]), "in orbit"))
    else:
        figures.append((f"{day_time(m['due'])} UTC", f"{'was the forecast' if state in ('due', 'gone') else 'forecast'}, {window(m['window'])}"))
        if state in ("due", "gone"):
            figures += [(span(s["days"]), "in orbit so far")] if s["days"] else []
        elif o["elements"]:
            turns = (m["window"] or 0) / (o["elements"].get("orbital_period") or 90.0)
            figures.append(("Under 1" if turns < 1 else f"±{round(turns)}", "trips round the Earth in its window"))
    if f.get("mass_kg"):
        figures.append((weight(f["mass_kg"]), ("weight, estimated" + info(WEIGHT_NOTE + WEIGHT_ESTIMATED)) if f.get("flag_mass_estimated")
                        else "weight" + info(WEIGHT_NOTE)))
    out = ['<div class="frame"><div class="page fx-page re" id="fx-object">', fx.land_defs(),
           fx.tabs(), f'<a class="re-tl" id="fx-back" href="{fx.PAST if fallen else fx.SOON}">‹ {"Re-entered objects" if fallen else "All forecasts"}</a>',
           f'<h1 class="ptitle" id="fx-name"><i class="sw fx-{s["type"]}"></i>{name} {badge}</h1><p class="plede">{lede}</p>',
           numbers("How it ended" if fallen else "Where it stands", figures)]
    # where, and how the forecast moved
    if o:
        drawn, has_line = object_map(F, o, "down" if fallen and state == "down" else state if state != "listed" else "due", at)
        text = where_words(F, o, state if state != "listed" else "gone") if state != "listed" else ("Space-Track sent no final message about it. " + (
            f"GCAT records it over {esc(s['place'])}." if s["place"] else "GCAT has no place for it."))
        if fallen and state == "down":
            text += " The line is its last half trip round the Earth." if has_line else ""
            text += info("<p>Ringed: the point 10 km up in Space-Track’s final message. Pieces, if any survived, would land further along.</p>"
                         + ("<p>The line comes from its last public orbit, lined up with that point, because a falling object runs ahead of its last orbit.</p>" if has_line else ""))
        if x and s["how"] != UNKNOWN:
            text = f"{HOW_SENTENCE[s['how']]} {text}"
        elif x and s["kind"] == STARLINK:
            text += " How it came down isn’t recorded." + STARLINK_NOTE
        elif fallen and not x:
            text += " Its catalogue entry, which can say how it came down, is still to come."
        count, first = len(o["msgs"]), o["msgs"][0]
        if count == 1:
            said = f"Space-Track has sent one message about it, on {day_time(first['issued'])} UTC."
        elif fallen and state == "down":
            said = verdict(o)
        else:
            said = f"The window has gone from {window(first['window'])} to {window(m['window'])} over {count} messages."
        lead = (m["due"] - m["issued"]).total_seconds() / 3600
        band = None if fallen else track_record(F)["bands"][next(i for i, (_, most) in enumerate(LEADS) if most is None or lead <= most)]
        hint = "Dot: the forecast. Bar: its window."
        if band and band["forecasts"] >= 5:
            hint += (f" Forecasts sent this far ahead have typically been {hours(band['error'])} out." + info(
                f"<p>From {many(band['forecasts'], 'forecast')} of {many(band['objects'], 'object')} that have since come down, each compared with Space-Track’s final "
                f"message. The worst was {hours(band['worst'])} out.</p>"))
        out.append(f'<div class="re-duo"><section class="panel" id="fx-place"><div class="phead"><h2>{"Where it came down" if fallen else "Where it could come down"}</h2></div>'
                   f'{drawn}<p class="hint">{text}</p></section><section class="panel" id="fx-moved"><div class="phead"><h2>How the forecast '
                   f'{"closed in" if fallen else "has moved"}</h2></div><p class="re-ld">{said}</p><div class="re-ch" id="fx-funnel"></div><p class="hint">{hint}</p></section></div>')
    else:
        known = fallen_when(x)
        spot = ""
        if x["latitude"] is not None:
            px, py = inside(fx.proj(x["longitude"], x["latitude"]), 16)
            spot = fx.map_svg(f'<circle class="fx-ring" cx="{px:.1f}" cy="{py:.1f}" r="15"/><circle class="fx-dot fx-{s["type"]}" cx="{px:.1f}" cy="{py:.1f}" r="7"/>',
                              f"Where {s['name']} came down")
        placed = (point(x["latitude"], x["longitude"], 0) + (", which GCAT marks uncertain" if x["place_uncertain"] else ", to the nearest degree or so")) if spot else ""
        rows = [("When", known[0], known[1]), ("Where", cap(x["place"]) if x["place"] else "No place recorded", placed), ("How", HOW[s["how"]], "")]
        lead = HOW_SENTENCE[s["how"]]
        if s["how"] == UNKNOWN:   # lead with what is known; "Not recorded" is one of the facts below
            lead = "It came down" + (f" over {esc(x['place'])}" if x["place"] else "") + (f" after {span(s['days'])} in orbit" if s["days"] else "") + "."
        note = STARLINK_NOTE if s["how"] == UNKNOWN and s["kind"] == STARLINK else ""
        since = track_record(F)["since"] if F is not None else None
        out.append(f'<section class="panel" id="fx-place"><div class="phead"><h2>How it came down</h2></div><div class="re-wh{"" if spot else " one"}">{spot}<div><p class="re-ld">'
                   f'{lead}</p><dl class="re-facts">'
                   + "".join(f"<div><dt>{a}</dt><dd>{esc(b)}{note if a == 'How' else ''}{f'<small>{esc(c)}</small>' if c else ''}</dd></div>" for a, b, c in rows) + "</dl>"
                   + (f'<p class="hint">We hold no forecasts for it: ours start on {day_long(since)}.</p>' if since else "") + "</div></div></section>")
    out.append('<section class="panel" id="fx-life" hidden><div class="phead"><h2>Its life, by height</h2></div><ol class="re-stl"></ol><div class="re-ch" id="fx-height" tabindex="0" '
               'role="application" aria-label="Height by day. Use the arrow keys."></div></section>')
    if o:
        out.append(f'<section class="panel" id="fx-messages"><div class="phead"><h2>{"The message" if len(o["msgs"]) == 1 else "Every message"}</h2></div>{message_table(o)}'
                   '<p class="hint">Each row is a Space-Track message as it was sent. Next report is how long after it the next was due.</p></section>')
    out.append(f'<section class="panel" id="fx-what"><div class="phead"><h2>What it {"was" if fallen else "is"}</h2></div><div class="re-wh"><div id="fx-sketch" hidden></div>'
               f'<dl class="re-facts">{_facts(s)}</dl></div><div class="re-lk">')
    if fallen:
        out.append(f'<a class="chip" id="fx-among" href="{fx.PAST}#object={s["id"]}">See it among all re-entries</a>')
    elif o["tracked"]:
        out.append(f'<a class="chip" id="fx-open-globe" href="/sat_visualisation#v=1&amp;sat={s["id"]}">Show it on the globe</a>'
                   f'<a class="chip" id="fx-open-page" href="/satellite/{s["id"]}">Satellite page</a>')
    out.append("</div></section>" + payload("fx-one", {
        "id": s["id"], "name": s["name"], "type": s["type"], "now": at.isoformat(timespec="minutes"), "fallen": fallen, "end": s["end"].isoformat() if fallen else None,
        "exact": bool(o and state == "down"), "ended": _ended(s) if fallen else None, "open": state in ("wide", "narrow"), "place": s["place"], "up": f.get("gcat_launch_date"),
        "size": [f.get("length_m"), f.get("diameter_m"), f.get("span_m"), f.get("shape")],
        "messages": [[m["issued"].isoformat(), m["due"].isoformat(), m["window"] or 0] for m in o["msgs"]] if o else []}))
    return "".join(out + [fx.caveat(F) if o else "", "</div></div>"])


def unknown_page(F):
    return ('<div class="frame"><div class="page fx-page re" id="fx-object">' + fx.tabs("soon") + '<h1 class="ptitle">Nothing to show for this object</h1>'
            '<p class="plede">It has no re-entry forecast in SatTrack’s latest data, and it isn’t among the objects that have come down.</p>'
            f'<p><a href="{fx.SOON}">All forecasts</a> · <a href="{fx.PAST}">Re-entered objects</a></p></div></div>')


# ---------------------------------------------------------------- Re-entered objects
A_DAY = "zero one two three four five six seven eight nine ten".split()


def history_page(F, R, at, cesium="", list_url="", big_url=""):
    day = round(R.recent_count / RECENT_DAYS)
    rate = A_DAY[day] if day < len(A_DAY) else n(day)
    waiting = len(R.pending)
    title = f"About {rate} object{'' if day == 1 else 's'} come{'s' if day == 1 else ''} down every day" if day else "Re-entered objects"
    lede = ((f"Everything that has come back from orbit since {R.first_year}: <b>{n(R.total)}</b> objects, and where they came down when that’s known." if R.complete
             else f"What came back from orbit in the past 12 months: <b>{n(R.recent_count)}</b> objects, and where they came down when that’s known.")
            + info(f"<p>Dates, places, weights and owners: {GCAT}, Jonathan McDowell’s catalogue, CC BY 4.0. It counts objects that came down on their own, and leaves "
                   "out those attached to or inside another." + (f" The totals include {many(waiting, 'recent fall')} that Space-Track’s final messages confirm and GCAT "
                   "doesn’t list yet." if waiting else "") + f"</p><p>Forecast messages: USSPACECOM, through {SPACE_TRACK}. Globe: CesiumJS (Apache-2.0). Map imagery: Natural Earth "
                   "(public domain). Sky: NASA/Goddard Space Flight Center Scientific Visualization Studio, Deep Star Maps 2020.</p>"))
    unplaced = R.recent_count - R.recent_placed
    out = ['<div class="frame"><div class="page fx-page re" id="fx-history">', fx.land_defs(), head("history", title, lede), context([
        ("why", "Why it matters", "Once an old satellite leaves orbit, it can no longer hit working ones." + (
            f" <b>{n(R.recent_starlink)}</b> of the past year’s {n(R.recent_count)} re-entries were Starlink satellites." + info(
                f"<p>Starlink satellites are built to work for about five years. SpaceX gives the design life in its filings and on starlink.com. The count is from {GCAT}.</p>")
            if R.recent_starlink else "")),
        ("how", "How things come down", "Most <b>fall by themselves</b> as thin air drags on them. Some are <b>steered down</b>, with one last engine burn over empty sea. A few, "
         "such as crew capsules, are built to <b>land</b>." + info("<p>GCAT’s own classes: “Reentered… after natural decay”, “Deorbited… via active deorbit maneuver” and “Landed”.</p>")),
        ("sure", "How sure the places are", "A mark is where an object was on its way down, to the nearest degree or about 110 km. It isn’t where pieces landed."
         + (f" <b>{n(unplaced)}</b> of the past year’s have no recorded place at all." if unplaced else "")
         + info("<p>The final messages time a re-entry to within a minute or two. At that speed a minute is more than 400 km.</p>")), GROUND]),
        numbers("The past 12 months", [(n(R.recent_count), "objects came down"),
                                       (f"{100 * R.recent_fell / max(R.recent_other, 1):.0f}%", "fell on their own, not steered" + info(
                                           f"<p>Of the {n(R.recent_other)} that weren’t Starlink satellites. {STARLINK_WORDS}</p>")),
                                       (n(R.recent_placed), f"of all {n(R.recent_count)} have a recorded place")]),
        f'<div class="re-ev" id="rx-ev2" data-cesium="{esc(cesium)}" data-list="{esc(list_url)}" data-since="{R.first_year}"><p class="rx-gwait">Loading the globe and the list…</p></div>']
    # the forecasts held about recent falls, for their cards, and the ids that have a page with messages
    messages = {o["id"]: {"said": verdict(o), "messages": [[m["issued"].isoformat(), m["due"].isoformat(), m["window"] or 0] for m in o["msgs"]]}
                for o in (F.objects.values() if F is not None else ()) if o["last"]["issued"] > o["last"]["due"]}
    out.append(payload("rx-ev-data", R.recent_json) + payload("rx-messages", {"now": at.isoformat(timespec="minutes"), "held": messages,
               "since": day_long(track_record(F)["since"]) if F is not None and track_record(F)["since"] else None, "starlink": in_data(STARLINK_NOTE)}))
    if R.big_count:
        out.append(f'<section class="panel re-bs" id="fx-big" data-big="{esc(big_url)}"><div class="phead"><h2>The heavier it is, the more likely someone steered it down</h2></div>'
                   '<p class="hint" id="fx-big-wait">Loading the biggest objects…</p></section>'
                   + payload("fx-big-words", {"stories": {k: in_data(v) for k, v in STORIES.items()}, "pictures": PICTURES, "map": {"width": fx.MW, "height": fx.MH, "south": fx.SOUTH, "north": fx.NORTH, "outline": fx.OUTLINE}}))
    out.append(f'<p class="re-nx"><a href="{fx.NUMBERS}">How much comes down each year, and how it came down</a></p></div></div>')
    return "".join(out)


# The few hand-kept lines on the page: what a famous object was, each from the agency named in docs/decisions/D-138. All are past
# events, so they can't go out of date; any other object's card is GCAT's record alone.
def told(story, *sources):
    """A line with its sources behind an ⓘ: (address, whose page) each; without one, the line is GCAT's record in words."""
    said = " · ".join(link(url, who) for url, who in sources) or f"{GCAT}, Jonathan McDowell’s catalogue"
    return story + info(f"<p>{said}</p>")


ESA_BIG = ("https://www.esa.int/Space_Safety/Space_Debris/Reentry_and_collision_avoidance", "ESA")
STORIES = {
    6634: told("The stage that carried Skylab up. It came down in the Atlantic, west of North Africa. It tops this list because the catalogue weighs each part of "
               "Skylab separately. The whole station was heavier."),
    6633: told("America’s first space station fell with nobody aboard. Most of what survived went into the Indian Ocean, and some landed in Western Australia. Nobody was "
               "hurt. The weight here is for its main section alone. ESA gives 74 tonnes for the whole station.",
               ("https://www.nasa.gov/history/45-years-ago-skylab-reenters-earths-atmosphere/", "NASA"), ESA_BIG),
    53240: told("A rocket stage that went into orbit with its cargo, then fell within a week."),
    13138: told("A Soviet space station that fell over Argentina, almost nine years after launch. It was still joined to another craft, Kosmos 1686. ESA gives 40 tonnes for "
                "the pair.", ESA_BIG, ("https://www.nasa.gov/history/45-years-ago-skylab-reenters-earths-atmosphere/", "NASA")),
    37820: told("China’s first space station came down out of control, in the southern Pacific.",
                ("https://blogs.esa.int/rocketscience/2018/04/02/tiangong-1-reentry-how-esa-found-out/", "ESA"),
                ("https://en.cmse.gov.cn/announcement/201804/t20180402_44715.html", "China Manned Space")),
    16609: told("Home to crews for most of its 15 years, then steered into an empty part of the South Pacific. The weight is for its core alone: the record lists its other "
                "modules separately.", ("https://www.nasa.gov/history/20-years-ago-space-station-mir-reenters-earths-atmosphere/", "NASA")),
    10382: told("A Soviet space station, steered into the Pacific after almost five years in orbit."),
    21225: told("A NASA gamma-ray telescope, brought down on purpose after nine years.",
                ("https://heasarc.gsfc.nasa.gov/docs/cgro/deorbit/return.html", "NASA")),
    32686: told("Europe’s first cargo ship to the International Space Station, steered down after six months once its delivery was done.",
                ("https://www.esa.int/Science_Exploration/Human_and_Robotic_Exploration/ATV/Successful_re-entry_marks_bright_future_for_ATV", "ESA")),
    41765: told("China’s second space station. Unlike the first, it was steered into the South Pacific.",
                ("https://en.cmse.gov.cn/missions/TG2SL/", "China Manned Space"))}
# size: the file's own, so the card keeps the photo's place while it loads and the page scrolls to where the card will stay
PICTURES = {i: {"file": f"/static/reentries/{i}.jpg", "caption": caption, "credit": credit, "size": size} for i, caption, credit, size in (
    (6633, "Skylab, photographed by its last crew as they left in 1974", "NASA, SL4-143-4706", (620, 423)),
    (16609, "Mir from the space shuttle Atlantis, January 1997", "NASA, STS081-330-002", (620, 540)),
    (21225, "Compton held by the shuttle’s arm before release, April 1991", "NASA, STS037-99-056", (620, 527)),
    (32686, "Jules Verne nearing the space station, 31 March 2008", "NASA, ISS016-E-034177", (620, 432)),
    (6634, "The same type of stage being lifted for a test. This isn’t the one that fell.", "NASA, 6761059", (620, 740)))}


def page_ids(F, R):
    """The objects whose pages the sitemap lists: every one with a message held, and the last 12 months' falls."""
    ids = set(F.objects) if F is not None else set()
    if R is not None:
        ids |= set(R.recent_ids)
    return sorted(ids)

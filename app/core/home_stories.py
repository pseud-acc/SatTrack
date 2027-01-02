"""The front page's stories (owner's pick, front page rounds 3 to 7, 27 Dec 2026; docs/DESIGN_METHOD.md): the live globe
turns to each of up to eight stories, in four sections: Right now, Coming up, Near you, So far.

A story is a heading, a sentence or two, one link and what the globe draws for it. Everything is worked out here from
the app's data at the time of the request; a story the data can't fill is left out, and a section with no story with
it, so nothing is made up and no link leads nowhere (docs/UX_RULES.md E1). Times are UTC.

The words talk to the visitor and lead them on to the link (owner, 27 Dec 2026: "more of a conversation rather than pure
display of facts - this is the entry point to guide users into the app"), in as few words as will do ("keep them concise"). **Figures** between stars are set in bold.
"""
from __future__ import annotations

from datetime import timedelta

TRACKER = "/sat_visualisation"
ISS = 25544
SECTIONS = (("now", "Right now"), ("next", "Coming up"), ("you", "Near you"), ("past", "So far"))
FLEETS = ("OneWeb", "Starlink", "GPS")   # the three patterns shown; one the data doesn't hold is left out
LANES = {"OneWeb": 5.0}   # fleets drawn as shared lanes: the gap in node (degrees) that parts one lane from the next


def _n(v):
    return f"{int(v):,}"


def _many(n, one, more=None):
    return f"{_n(n)} {one if n == 1 else (more or one + 's')}"


# ---- worked out once at start-up ------------------------------------------------------------------------------------
def in_fleet(r, name):
    return r.get("satellite_constellation_name") == name or name in (r.get("satellite_system_names") or [])


def height_km(mean_motion):
    """Mean height over the Earth's equatorial radius from revolutions a day (Kepler's third law)."""
    n = mean_motion * 2 * 3.141592653589793 / 86400
    return (398600.4418 / n ** 2) ** (1 / 3) - 6378.137


def lanes(rows, gap):
    """The fleet's orbital planes: satellites sorted by the node of their orbit, parted wherever two neighbours are more
    than `gap` degrees apart (round the circle). Only satellites within 5% of the fleet's middle height count: those
    still climbing sit in lanes of their own. [[satcat_id, ...]], each with at least three."""
    if not rows:
        return []
    hs = sorted(height_km(r["mean_motion"]) for r in rows)
    mid = hs[len(hs) // 2]
    at = sorted((r["ra_of_asc_node"] % 360, r["satcat_id"]) for r in rows if abs(height_km(r["mean_motion"]) - mid) < 0.05 * mid)
    if not at:
        return []
    groups = [[at[0]]]
    for p in at[1:]:
        if p[0] - groups[-1][-1][0] < gap:
            groups[-1].append(p)
        else:
            groups.append([p])
    if len(groups) > 1 and groups[0][0][0] + 360 - groups[-1][-1][0] < gap:
        groups[0] = groups.pop() + groups[0]
    return [[i for _, i in g] for g in groups if len(g) > 2]


def fleet_figures(records):
    """[{name, count, height_km, lanes, in_lanes, paths}] of the fleets the data holds, in FLEETS order. paths: the
    satellites whose orbits are drawn: one a lane for a fleet in lanes, every satellite of a small fleet."""
    out = []
    for name in FLEETS:
        rows = [r for r in records if in_fleet(r, name) and r.get("operational_status") == "Active" and r.get("mean_motion")]
        if len(rows) < 3:
            continue
        hs = sorted(height_km(r["mean_motion"]) for r in rows)
        found = lanes(rows, LANES[name]) if name in LANES else []
        inside = sum(map(len, found))
        if inside < 0.8 * len(rows):   # not a pattern of lanes (any more): say nothing about lanes
            found, inside = [], 0
        out.append({"name": name, "count": len(rows), "height_km": hs[len(hs) // 2], "lanes": len(found), "in_lanes": inside,
                    "paths": [g[len(g) // 2] for g in found] if found else
                    [r["satcat_id"] for r in rows] if len(rows) <= 60 else []})
    return out


def closest_ahead(doc):
    """The close passes that are the closest still to come at some moment of the screened window, soonest first: a pass
    is kept only if none after it is closer, so few are held. [(time, record)]."""
    from app.core.home_now import utc
    if not doc or not isinstance(doc.get("records"), list):
        return []
    rows = sorted(((t, r) for r in doc["records"] if isinstance(r, dict) for t in [utc(r.get("closest_utc"))]
                   if t is not None and isinstance(r.get("miss_km"), (int, float))), key=lambda p: p[0])
    kept = []
    for t, r in reversed(rows):
        if not kept or r["miss_km"] < kept[-1][1]["miss_km"]:
            kept.append((t, r))
    return kept[::-1]


# ---- the stories ----------------------------------------------------------------------------------------------------
def now_story(data, at):
    figures = data.get("home_figures") or {}
    tracked, working, dead = (figures.get(k) for k in ("tracked", "working", "dead"))
    if not tracked:
        return None
    text = "The blue dots are working satellites. The grey ones are dead satellites, spent rockets and debris."
    if working and dead and tracked > working + dead:
        text = (f"The blue dots are **{_n(working)}** working satellites. The rest are **{_n(dead)}** dead ones and "
                f"**{_n(tracked - working - dead)}** pieces of junk or unidentified objects.")
    return {"key": "now", "section": "now", "title": "In orbit now", "fact": _many(tracked, "object"),
            "heading": f"There are {_many(tracked, 'object')} above us right now",
            "text": text,
            "go": "Open the live tracker", "href": TRACKER, "globe": {}}


def fleet_words(f):
    many = f"**{_n(f['count'])}** working {f['name']} satellites"
    height = f"about **{_n(round(f['height_km'], -2))} km** up"
    if f["lanes"]:
        lead = "All" if f["in_lanes"] == f["count"] else "Nearly all" if f["in_lanes"] >= 0.9 * f["count"] else "Most"
        said = f"{lead} of the {many} keep to these **{f['lanes']}** lanes, {height}."
    elif f["paths"]:
        said = f"Each of the {many} follows its own path, {height}."
    else:
        said = f"The {many} wrap the Earth in a dense shell, {height}."
    return f"{said} Now try another."


def fleet_story(data, at):
    from app.core.home_now import one_in
    fleets = data.get("home_fleets") or []
    if not fleets:
        return None
    share = one_in((data.get("home_figures") or {}).get("starlink_share"))
    fact = f"{share} is Starlink" if share and share.startswith("1 in") else _many(len(fleets), "pattern")
    return {"key": "fleets", "section": "now", "title": "Fleets", "fact": fact,
            "heading": "Some satellites travel in teams", "text": None,
            "choices": [{"name": f["name"], "text": fleet_words(f)} for f in fleets],
            "go": "Compare the fleets", "href": "/fleets",
            "globe": {"fleets": [{"name": f["name"], "paths": f["paths"], "lanes": bool(f["lanes"]),
                                  "far": f["height_km"] > 5000} for f in fleets]}}


def launch_story(data, at):
    """The next launch. With a time, its heading and its line in the list count down (static/viewer/countdown.js keeps
    them going); once the time has passed they say so, until the next launch takes over an hour later (launches.period_end)."""
    from app.core import launches as L
    launches = L.shown(data.get("launches"), at)
    if launches is None:
        return None
    soon, _, _ = launches.split(at)
    if not soon:
        return None
    r = soon[0]
    timed = r["precision"] in L.TIMED
    today = r["net"].date() == at.date()
    day = "today" if today else f"on {r['net'].day} {r['net']:%B}"
    sure = r["confirmed"] or r["status"] == "Go"
    place = (r["site"] or "").split(",")[0]
    country = the(r["country"]) if r["country"] else ""
    leaves = " in ".join(x for x in (place, country if country and r["country"] not in place else "") if x)
    leaves = f" from {leaves}" if leaves else ""
    carrying = f", carrying {r['mission']}" if r["mission"] else ""
    check = " Launches often slip, so check back." if sure else " The date isn’t confirmed yet, so check back."
    story = {"key": "launch", "section": "next", "title": "Next launch"}
    if timed:
        about = "about " if L.time_words(r).startswith("about ") else ""
        left, when = L.left_words(r["net"] - at, seconds=not about), f"**{L.time_words(r)} {day}**"
        lead = "The next rocket leaves in " if sure else "The next rocket is due in "
        story |= {"fact": f"In {left}" if left else L.PASSED_SHORT, "heading": f"{lead}{about}{left}" if left else L.PASSED,
                  "text": f"{r['rocket']} is due to lift off{leaves} at {when}{carrying}.{check}",
                  "after": f"{r['rocket']} was due to lift off{leaves} at {when}{carrying}. We don’t yet know if it left.",
                  "count": {"net": f"{r['net']:%Y-%m-%dT%H:%M:%S}Z", "lead": lead + about, "about": bool(about), "passed": not left}}
    else:
        story |= {"fact": "Today" if today else f"{r['net'].day} {r['net']:%b}", "heading": f"The next rocket is due {day}",
                  "text": f"{r['rocket']} leaves{leaves}, **time not set**{carrying}.{check}"}
    globe = {"site": {"lat": r["lat"], "lon": r["lon"]}} if r.get("lat") is not None and r.get("lon") is not None else {}
    return {**story,
            "go": f"See all {_many(len(soon), 'launch', 'launches')} in the next {L.AHEAD_DAYS} days" if len(soon) > 1 else "See upcoming launches",
            "href": "/launches/upcoming", "globe": {**globe, "label": place or (r["country"] or ""), "note": f"{r['rocket']}, {L.time_words(r)}"}}


def the(country):
    """"the United States", "the United Kingdom"; other names as they are."""
    return f"the {country}" if country.startswith(("United ", "Netherlands", "Philippines")) else country


def describe(o):
    """An object of a close pass in a few plain words."""
    name = str(o.get("object_name") or f"object {o.get('satcat_id')}")
    kind = o.get("object_type")
    if kind == "DEBRIS":
        return f"a piece of debris from {name.removesuffix(' DEB')}"
    if kind == "ROCKET BODY":
        return f"the spent rocket stage {name}"
    if kind == "PAYLOAD":
        return f"the {'working' if o.get('operational_status') == 'Active' else 'dead'} satellite {name}"
    return name


def _gap(km):
    return f"{round(km * 1000):,} metres" if km < 1 else f"{km:.1f} km"


def near_story(data, at):
    if "close-passes" not in data.get("explore_html", {}):
        return None
    nxt = next(((t, r) for t, r in data.get("home_closest") or [] if t >= at), None)
    if nxt is None:
        return None
    t, r = nxt
    today = t.date() == at.date()
    a, b = describe(r["a"]), describe(r["b"])
    if a.startswith("a piece") and not b.startswith("a piece"):
        a, b = b, a
    wide = r.get("distance_max_p95_km")
    real = (f" The real gap could be up to **{_gap(wide) if wide < 1 else f'{round(wide)} km'}**."
            if wide and wide > r["miss_km"] else "")
    when = f"{t:%H:%M} UTC {'today' if today else 'tomorrow' if t.date() == at.date() + timedelta(days=1) else f'on {t.day} {t:%B}'}"
    return {"key": "near", "section": "next", "title": "Closest pass",
            "fact": f"{t:%H:%M} UTC {'today' if today else 'tomorrow' if t.date() == at.date() + timedelta(days=1) else f'{t.day} {t:%b}'}",
            "heading": "Two objects are about to pass very close",
            "text": f"{a[0].upper()}{a[1:]} and {b} are predicted to pass **{_gap(r['miss_km'])}** apart at **{when}**.{real}",
            "go": "See today’s close passes" if today else "See the close passes", "href": "/in-orbit/close-passes",
            "globe": {"pass": [{"at": o["position_ecef_km"], "way": o["velocity_ecef_km_s"]} for o in (r["a"], r["b"])],
                      "label": f"Predicted {_gap(r['miss_km'])} apart", "note": f"{_n(r['a']['height_km'])} km up"}}


def down_story(data, at):
    F = data.get("forecasts")
    if F is None or "reentries" not in data.get("explore_html", {}):
        return None
    soon = F.soon(at)
    o = next((o for o in soon if o["last"]["due"] >= at), None)
    if o is None:
        return None
    due, window = o["last"]["due"], o["last"]["window"] or 0   # minutes either side
    today = due.date() == at.date()
    give = f"{round(window / 60)} hours" if window >= 90 else f"{round(window)} minutes"
    turns = round(2 * window / ((o["elements"] or {}).get("orbital_period") or 90.0))
    why = f" That’s about {turns} trips round the Earth, so nobody can say where yet." if turns >= 2 else ""
    return {"key": "down", "section": "next", "title": "Coming down", "fact": _many(len(soon), "forecast"),
            "heading": f"{o['name']} is due to fall back to Earth",
            "text": f"Expected at about **{due:%H:%M} UTC {'today' if today else f'on {due.day} {due:%B}'}**"
                    + (f", **±{give}**." if window else ".") + why,
            "go": f"See all {_many(len(soon), 're-entry forecast')}" if len(soon) > 1 else "See the re-entry forecast",
            "href": "/re-entries/soon", "globe": {"satcat_id": o["id"], "label": o["name"]}}


def you_story(data, at):
    if not data.get("home_has_iss"):
        return None
    return {"key": "you", "section": "you", "title": "Over you", "fact": "The space station",
            "heading": "Is the space station over you right now?",
            "text": "If you’re inside this circle, yes. If not, see when it next comes over.",
            "go": "Find passes over you", "href": "/passes", "globe": {"satcat_id": ISS, "label": "Space station"}}


def radio_story(data, at):
    radio = data.get("radio")
    n = len(radio.amateur) if radio is not None else 0
    if not n:
        return None
    return {"key": "radio", "section": "you", "title": "On the radio", "fact": _many(n, "satellite"),
            "heading": "Some satellites you can hear for yourself",
            "text": f"**{_n(n)}** of them carry amateur radio. See which have been heard lately, and what to tune to.",
            "go": "See radio satellites", "href": "/radio", "globe": {}}


def past_story(data, at):
    figures = data.get("lifecycle_figures") or {}
    first, down = figures.get("first_year") or 1957, figures.get("came_down")
    gone = f" Another **{_n(down)}** have already come down." if down else " Only what’s still up is shown."
    return {"key": "past", "section": "past", "title": f"Since {first}", "fact": f"{at.year - first} years",
            "heading": "Watch orbit fill up",
            "text": f"Each dot appears in the year it was launched.{gone}",
            "go": "Explore the history", "href": "/in-orbit/growth", "globe": {"first_year": first, "year": at.year}}


STORIES = (now_story, fleet_story, launch_story, near_story, down_story, you_story, radio_story, past_story)


def stories(data, at):
    """The stories in page order, each only when the data can fill it. One that can't be worked out is left out with a
    line in the log: the front page never fails for one story."""
    out = []
    for make in STORIES:
        try:
            s = make(data, at)
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            print(f" - Front page: {make.__name__} left out ({type(error).__name__}: {error})")
            s = None
        if s:
            out.append(s)
    return out


def sections(found):
    """[(key, name, [stories])], each section only with a story in it."""
    return [(k, name, rows) for k, name in SECTIONS if (rows := [s for s in found if s["section"] == k])]

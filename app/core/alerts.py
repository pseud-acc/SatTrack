"""Alerts (D-149): /alerts, where a visitor ticks what they want to be told about, and the news addresses it hands out.

Two kinds of alert, by what they need:
- "over you": passes. They depend on the visitor's place, which never leaves the browser, so static/pages/alerts.js works
  them out there and makes the calendar file there too. Nothing here knows a place.
- news: launches, re-entries, fleets, close passes, orbit changes, FCC filings. Each has an address of its own, and addresses
  can be joined: /alerts/launches+fleet-starlink.ics (a calendar) and .xml (an Atom feed). An address names alerts, never
  a visitor; nothing is stored, and there is nothing to cancel.

Rules:
- the news is worked out from the datasets the app already holds, at the moment it is asked for (launches, forecasts) or once
  per data copy (digest(), called by app/core/state.py). No new source, and no list kept by hand;
- an alert is offered only while its data is there (offered()); its address keeps working without the data, with nothing in
  it, so a calendar that subscribed never meets an error. An address naming something unknown is a 404;
- every stamp in a file comes from the data, never from the clock, so an unchanged file has an unchanged ETag;
- an entry's id is what a reader calls new. A launch's includes its time, so a launch that moves is told again; in a calendar
  the same launch is one event that moves.
"""
from __future__ import annotations

import gzip
import html
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta

from flask import Response, request

from app.core.home_now import utc
from app.core.launches import CREDIT as LL2_CREDIT, TIMED, _fold, _ics_text, firm_words, mission_words, shown, site_words
from app.core.page_shell import SITE, Shell, html_response

ROUTE = "/alerts"
ISS = 25544
RECENT_DAYS = 30            # how far back a feed goes, for what has already happened
FALL_DAYS = 3               # a forecast is told in its last days
CALENDAR_DAYS = 60          # launches listed ahead
WEEKS = 6                   # a fleet's weeks listed
SETTLE_DAYS = 3             # a week is counted this long after it ends: GCAT adds launches some days late
FCC_FRESH_DAYS = 45         # the filings alert is offered once the newest one is at most this old
MAX_NAMES = 24              # names in one address
MON = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
WEEKDAY = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
GCAT = "Source: GCAT, by Jonathan McDowell (planet4589.org), CC BY 4.0."
ORBITS = "Orbit data: USSPACECOM via Space-Track.org."
CAUTION = "Public element sets must not be used for conjunction (collision) assessment."
esc = html.escape

# key: (group, title, what it tells, how often, its name in an address). A name ending "-" takes a fleet or a company
ALERTS = {
    "iss": ("you", "The space station", "When it passes over you and you can see it", "10 minutes before", None),
    "bright": ("you", "The brightest other pass each night", "A satellite or rocket stage you can see with just your eyes", "10 minutes before", None),
    "radio": ("you", "An amateur radio satellite", "In daylight too, with the frequency to tune to", "10 minutes before", None),
    "own": ("you", "A satellite you choose", "Any satellite, when you can see it", "10 minutes before", None),
    "launch": ("events", "A launch is coming up", "The rocket, the site and what is aboard", "The day before, and if the time moves", "launches"),
    "result": ("events", "How a launch went", "Reached orbit, or failed", "Once it is in the catalogue, usually some days later", "results"),
    "fall": ("events", "Something large is about to fall back", "A tonne or more, always with the margin on the time", "In its last 3 days", "falling"),
    "fell": ("events", "Something large has come down", "What it was, when, and where if that is known", "Often within a day", "came-down"),
    "fleet": ("orbit", "A fleet grows or shrinks", "Satellites launched, lost and still working", "Once a week", "fleet-"),
    "moves": ("orbit", "A satellite changes its orbit", "Raised or lowered, in a fleet you choose", "Once a day at most", "orbit-changes-"),
    "close": ("orbit", "Close passes between satellites", "How many are predicted, and the closest", "Once a day", "close-passes"),
    "fcc": ("files", "New FCC filings and decisions", "Who asked for what, and what was decided", "As they are published", "filings"),
}
GROUPS = {"you": "Over you", "events": "Launches and re-entries", "orbit": "In orbit", "files": "Filings"}
# kind of visitor: (as the box lists it, in a sentence, the alerts ticked for them)
TYPES = {
    "skywatchers": ("Skywatcher", "skywatchers", ("iss", "bright")),
    "radio-amateurs": ("Radio amateur", "radio amateurs", ("radio",)),
    "journalists": ("Journalist", "journalists", ("launch", "result", "fall", "fcc")),
    "researchers": ("Analyst or researcher", "analysts and researchers", ("fcc", "fleet", "moves", "close")),
    "teachers": ("Teacher or student", "teachers and students", ("iss", "launch")),
    "curious": ("Just curious", "curious visitors", ("iss", "launch")),
}
BACK = {"passes": ("/passes", "Passes"), "guide": ("/for", "the guide")}


# ---- words ---------------------------------------------------------------------------------------------------------------
def n(value):
    return f"{int(value):,}"


def count(value, one, many=None):
    return f"{n(value)} {one if value == 1 else many or one + 's'}"


def day_words(d, year=False):
    return f"{d.day} {MON[d.month - 1]}{f' {d.year}' if year else ''}"


def when_words(t):
    return f"{WEEKDAY[t.weekday()]} {day_words(t)}, {t:%H:%M} UTC"


def margin_words(minutes):
    """A forecast's margin: "± 40 minutes", "± 9 hours", "± 2 days"."""
    if minutes is None:
        return "with no margin given"
    if minutes < 90:
        return f"± {count(round(minutes), 'minute')}"
    hours = minutes / 60
    return f"± {count(round(hours), 'hour')}" if hours < 48 else f"± {count(round(hours / 24), 'day')}"


def weight_words(kg, estimated):
    tonnes = f"{kg / 1000:.1f}".removesuffix(".0")
    return f"{'about ' if estimated else ''}{tonnes} tonne{'' if tonnes == '1' else 's'}"


def slug_of(name):
    return re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")


def item(ident, title, body, href, at, start, end=None, alarm=None, event=None):
    """One piece of news. ident: what makes it new to a reader; event: what makes it one event in a calendar (else ident);
    at: when it became news; start and end: dates for a whole day, times for a stretch; alarm: minutes before."""
    return {"id": ident, "event": event or ident, "title": title, "body": body, "href": href, "at": at, "start": start, "end": end, "alarm": alarm}


# ---- what the data holds, once per data copy --------------------------------------------------------------------------------
def digest(data, moves_doc=None, fcc_doc=None):
    """The news that doesn't change until the data does: {"result", "fell", "close": [items], "fleet", "moves": {slug: [items]},
    "fcc": [items], "companies": {slug: name}, "filings": bool}. data: the app's data, as app/core/state.py builds it."""
    made = utc(data.get("objects_generated_at")) or datetime(2000, 1, 1)
    out = {"made": made, "result": results(data.get("launch_history")), "fell": falls(data.get("reentry_records"), made),
           "close": close(data.get("close_pass_summary"), data.get("home_closest")), "fleet": weeks(data.get("fleet_pages"), made.date()),
           "moves": moves(moves_doc, data.get("objects_df"))}
    out.update(filings(fcc_doc))
    return out


def results(history):
    """Launches of the last RECENT_DAYS before the newest one the catalogue has, newest first."""
    from app.core.launch_history import LOST_ON_PAD, PARTLY, REACHED, STOPPED
    if history is None or not history.newest:
        return []
    newest = date.fromisoformat(history.newest[:10])
    since, out = newest - timedelta(days=RECENT_DAYS), []
    years = tuple(str(y) for y in range(since.year, newest.year + 1))
    for ident in history.slugs():
        r = history.get(ident) if ident.startswith(years) else None
        if r is None or r["outcome"] == STOPPED or not since <= (day := date.fromisoformat(r["date"][:10])) <= newest:
            continue
        what, name = r["outcome"], r["name"]
        said = ("reached orbit" if what == REACHED else "reached orbit, but not as planned" if what == PARTLY else "blew up on the pad" if what == LOST_ON_PAD
                else "reached the wrong orbit" if r["wrong_orbit"] else "never reached orbit")
        carried = f"It carried {count(r['satellites'], 'satellite')}." if r["satellites"] else ""
        cause = f"Cause: {r['cause']}{'' if r['cause'].endswith('.') else '.'}" if r.get("cause") and what != REACHED else ""
        out.append(item(f"result/{ident}", f"{r['rocket']} {said}" + (f": {name}" if name and name != r["rocket"] else ""),
                        " ".join(x for x in (f"Launched on {day_words(day, True)} from {r['site'][0]}.", carried, cause, GCAT) if x), f"/launches/{ident}",
                        datetime.combine(day, time(int(r["date"][11:13]), int(r["date"][14:16])) if len(r["date"]) > 10 else time()), day))
    return sorted(out, key=lambda x: (x["at"], x["id"]), reverse=True)


def falls(records, made):
    """What has come down weighing a tonne or more, newest first: GCAT's falls and those only Space-Track's final message
    confirms so far. Things that landed aren't falls."""
    from app.core.reentry_records import BIG_KG, FELL, KINDS, LIST_FIELDS, LISTED, STARLINK, STEERED, UNKNOWN
    if records is None or not records.recent_json:
        return []
    doc, out = json.loads(records.recent_json), []
    for values in doc["records"]:
        x = dict(zip(LIST_FIELDS, values))
        if (x["mass_kg"] or 0) < BIG_KG or x["how"] not in (FELL, STEERED, UNKNOWN):
            continue
        when = datetime.fromisoformat(x["date"])
        if not made - timedelta(days=RECENT_DAYS) <= when <= made:
            continue
        for k in LISTED:
            x[k] = None if x.get(k) is None else doc["lists"][k][x[k]]
        exact = x["date_precision"] in ("second", "minute")
        where = f"Last recorded over {x['place']}." if x["place"] else "No place was recorded."
        body = (f"{KINDS[x['kind']] if x['kind'] != STARLINK else 'Satellite'}, {weight_words(x['mass_kg'], x['mass_estimated'])}. "
                f"{f'About {when:%H:%M} UTC. ' if exact else ''}{where} "
                + (f"From a final message by the US Space Force, via Space-Track.org. Weight: {GCAT[8:]}" if x["awaiting_entry"] else GCAT))
        out.append(item(f"fell/{x['satcat_id'] or slug_of(x['name'])}", f"{x['name']} {'was steered down' if x['how'] == STEERED else 'came down'} on {day_words(when)}", body,
                        f"/re-entries/{x['satcat_id']}" if x["satcat_id"] else "/re-entries/past", when, when.date()))
    return out


def close(summary, ahead):
    """The latest screening: how many close passes it predicts, and the closest. One entry a day."""
    if not summary or not summary.get("passes") or not summary.get("window_end") or not summary.get("window_hours") or not summary.get("threshold_km"):
        return []
    start = summary["window_end"] - timedelta(hours=summary["window_hours"])
    nearest = min(ahead or [], key=lambda p: (p[1]["miss_km"], p[0]), default=None)
    pair = ""
    if nearest:
        t, r = nearest
        km = r["miss_km"]
        gap = f"{km:.1f} km" if km >= 1 else f"{max(10, round(km * 1000, -1)):.0f} m"
        pair = f" The closest: {r['a']['object_name']} and {r['b']['object_name']}, about {gap} apart at {t:%H:%M} UTC on {day_words(t)}."
    return [item(f"close/{start:%Y-%m-%d}", f"{n(len(summary['passes']))} close passes predicted in the {summary['window_hours']:g} hours from {start:%H:%M} UTC, {day_words(start)}",
                 f"Pairs passing within {summary['threshold_km']:g} km of each other.{pair} A close pass is not a near miss, and the real gap can differ by kilometres. {ORBITS} {CAUTION}",
                 "/in-orbit/close-passes", start, start.date())]


def fleets_of(store):
    """The constellations an alert can name: those with running totals by day."""
    return [f for f in store.fleets if f.kind == "constellation" and f.daily] if store is not None else []


def weeks(store, today):
    """{slug: a fleet's last WEEKS weeks in which something changed, newest first}, Monday to Sunday."""
    out = {}
    for f in fleets_of(store):
        days = f.daily["day"]
        at_end = lambda end: next((i for i in range(len(days) - 1, -1, -1) if days[i] <= end), None)   # noqa: E731 the newest change by then
        end, rows = today - timedelta(days=SETTLE_DAYS), []
        end -= timedelta(days=end.isoweekday() % 7)   # the last Sunday that has settled
        for _ in range(WEEKS):
            now, before = at_end(end.toordinal()), at_end(end.toordinal() - 7)
            if now is None:
                break
            up, down = (f.daily[k][now] - (f.daily[k][before] if before is not None else 0) for k in ("launched", "down"))
            if up or down:
                start = end - timedelta(days=6)
                said = ", ".join(x for x in (f"{n(up)} launched" if up else "", f"{n(down)} came down" if down else "") if x)
                rows.append(item(f"fleet/{f.slug}/{end}", f"{f.name}: {said}, {start.day if start.month == end.month else day_words(start)} to {day_words(end)}",
                                 f"{n(f.daily['orbit'][now])} in orbit at the end of the week, {n(f.daily['w'][now])} of them working. The catalogue can add a launch some days late. {GCAT}",
                                 f"/fleets/{f.slug}", datetime.combine(end + timedelta(days=SETTLE_DAYS), time()), end + timedelta(days=1)))
            end -= timedelta(days=7)
        out[f.slug] = rows
    return out


def moves(doc, objects):
    """{slug: a fleet's orbit changes, an entry a day, newest first}: how many satellites changed height, and the largest change."""
    if not doc or not isinstance(doc.get("records"), list) or objects is None:
        return {}
    made = utc(doc.get("generated_at"))
    if made is None:
        return {}
    ids = {r.get("satcat_id") for r in doc["records"]}
    mine = objects[objects["satcat_id"].isin(ids)]
    fleet_of = {i: c for i, c in zip(mine["satcat_id"], mine["satellite_constellation_name"]) if isinstance(c, str)}
    days = defaultdict(list)
    for r in doc["records"]:
        t, name = utc(r.get("window_end")), fleet_of.get(r.get("satcat_id"))
        if t is not None and name and isinstance(r.get("height_change_km"), (int, float)) and made - timedelta(days=RECENT_DAYS) <= t and t.date() < made.date():   # whole days only
            days[(name, t.date())].append(r)
    out = defaultdict(list)
    for (name, day), rows in sorted(days.items(), key=lambda kv: kv[0][1], reverse=True):
        many = len({r["satcat_id"] for r in rows})
        r = min(rows, key=lambda r: (-abs(r["height_change_km"]), r["satcat_id"]))
        km = abs(r["height_change_km"])
        size = f"{km:.0f} km" if km >= 10 else f"{km:.1f} km" if km >= 1 else "less than 1 km"
        out[slug_of(name)].append(item(
            f"moves/{slug_of(name)}/{day}", f"{count(many, f'{name} satellite')} changed orbit on {day_words(day)}",
            f"The largest change: {r['object_name']} {'rose' if r['height_change_km'] > 0 else 'dropped'} {size}, worked out by SatTrack from public orbits. {ORBITS}",
            "/in-orbit/orbit-changes", datetime.combine(day + timedelta(days=1), time()), day))
    return dict(out)


def filings(doc):
    """The FCC's space filings and decisions of the last RECENT_DAYS before the file was made. Offered only once the newest is
    recent, so nobody is sent last year's filings as news while the archive is still being filled in."""
    from app.core.fcc_filings import only_points_to_a_document   # here: that module reads app/core/state.py, which reads this one
    out = {"fcc": [], "companies": {}, "filings": False}
    if not doc or not isinstance(doc.get("records"), list):
        return out
    made = utc(doc.get("generated_at"))
    if made is None:
        return out
    newest = None
    for r in doc["records"]:
        who = r.get("icfs_applicant_name") or r.get("fcc_applicant_name")
        ident = r.get("fcc_file_number")
        if not who or not ident:
            continue
        outcome, decided = (r.get("fcc_latest_outcome") or "").lower(), (r.get("fcc_latest_decided_date") or "")[:10]
        filed, accepted, acted = (r.get("icfs_date_filed") or r.get("fcc_filed_date") or "")[:10], (r.get("fcc_accepted_date") or "")[:10], (r.get("icfs_last_action_date") or "")[:10]
        state = f" The FCC’s system lists it as “{r['icfs_state']}”." if r.get("icfs_state") else ""
        # an outcome comes only from the FCC's own lists and orders. Its filing system says when it last acted, sooner, in codes it
        # doesn't explain, so that is told as an action and no more (D-146)
        for kind, day, title, did in (("asked", filed or accepted, f"{who} filed a request with the FCC", "filed" if filed else "accepted"),
                                      ("decided", decided, f"The FCC decided a request by {who}: {outcome or 'decided'}", "decided"),
                                      ("acted", acted if acted > decided else "", f"The FCC acted on a request by {who}", "last acted on")):
            if not day:
                continue
            day = date.fromisoformat(day)
            newest = max(newest or day, day)
            if made.date() - timedelta(days=RECENT_DAYS) > day:
                continue
            slug = slug_of(who)
            out["companies"][slug] = who
            asked = " ".join((r.get("fcc_request_sentence") or r.get("icfs_application_description") or "").split())
            asked = "" if only_points_to_a_document(asked) else asked if len(asked) <= 400 else asked[:400].rsplit(" ", 1)[0] + "…"
            asked += "." if asked and asked[-1] not in ".…!?" else ""
            out["fcc"].append({**item(f"fcc/{ident}/{kind}" + (f"/{day}" if kind == "acted" else ""), title,
                                      " ".join(x for x in (asked, f"File {ident}, {did} {day_words(day, True)}.{state if kind == 'acted' else ''}", "Source: US Federal Communications Commission.") if x),
                                      f"/data/fcc_filings?q={ident}#fv-results", datetime.combine(day, time()), day), "company": slug})
    out["fcc"].sort(key=lambda x: (x["at"], x["id"]), reverse=True)
    out["filings"] = newest is not None and made.date() - newest <= timedelta(days=FCC_FRESH_DAYS)
    return out


# ---- the news that depends on the time ----------------------------------------------------------------------------------------
def launch_items(launches, at, feed):
    """Launches still to come. A feed tells of one from the day before; a calendar holds every launch with a day in the next
    CALENDAR_DAYS, each moving as its time does."""
    if launches is None:
        return []
    stale = "" if shown(launches, at) else " This schedule has not been updated for two days, so check the time."
    out = []
    for r in launches.upcoming(at):
        timed = r["precision"] in TIMED
        if r["net"] > at + timedelta(days=CALENDAR_DAYS) or not (timed or r["precision"] == "DAY") or (feed and (not timed or r["net"] - timedelta(days=1) > at)):
            continue
        firm = firm_words(r).replace("**", "")
        firm = re.sub(r"(\d\d:\d\d)", r"\1 UTC", firm)
        body = f"{mission_words(r)}. From {site_words(r)}. {firm}{stale} {LL2_CREDIT}."
        ident = f"launch/{r['id']}"
        told = r["net"] - timedelta(days=1) if feed else launches.fetched_at or r["net"] - timedelta(days=1)   # a calendar's stamp is the schedule's own time
        title = f"Launch: {r['rocket']}, {mission_words(r)}" if not feed else f"Launch on {when_words(r['net'])}: {r['rocket']}"
        out.append(item(f"{ident}/{r['net']:%Y%m%dT%H%M}", title, body, "/launches/upcoming", told,
                        r["net"] if timed else r["net"].date(), r["net"] + timedelta(hours=1) if timed else None, 24 * 60, event=ident))
    return out


def fall_items(forecasts, at):
    """Open forecasts for something of a tonne or more, in its last FALL_DAYS days, soonest first."""
    from app.core.reentry_records import BIG_KG
    out = []
    for o in forecasts.soon(at) if forecasts is not None else ():
        f, m = forecasts.facts.get(o["id"]) or {}, o["last"]
        if (f.get("mass_kg") or 0) < BIG_KG or m["due"] - at > timedelta(days=FALL_DAYS):
            continue
        half = timedelta(minutes=m["window"] or 0)
        out.append(item(f"fall/{o['id']}", f"{o['name']}, {weight_words(f['mass_kg'], f.get('flag_mass_estimated'))}, is forecast to fall back {when_words(m['due'])}, {margin_words(m['window'])}",
                        f"Nobody can say where: in that time it goes round the Earth many times. Forecast of {when_words(m['issued'])}, by the US Space Force via Space-Track.org. Weight: {GCAT[8:]}",
                        f"/re-entries/{o['id']}", m["issued"], m["due"] - half, m["due"] + max(half, timedelta(minutes=1))))
    return out


# ---- addresses -------------------------------------------------------------------------------------------------------------------
def known(data):
    """(fleet slugs, company slugs) an address may name."""
    held = data.get("alerts") or {}
    return {f.slug for f in fleets_of(data.get("fleet_pages"))} | set(held.get("moves") or ()), set(held.get("companies") or ())


def parse(names, data):
    """[(key, option)] for the names in an address, in the page's order and each once; None when one means nothing. While the
    data an option comes from is missing, any well-formed one is taken, so a subscription outlives a bad data day."""
    fleets, companies = known(data)
    plain = {a[4]: k for k, a in ALERTS.items() if a[4] and not a[4].endswith("-")}
    found, parts = set(), names.split("+")
    if len(parts) > MAX_NAMES:
        return None
    for part in parts:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", part):
            return None
        if part in plain:
            found.add((plain[part], ""))
        elif part.startswith("orbit-changes-"):
            found.add(("moves", part[14:]))
        elif part.startswith("fleet-"):
            found.add(("fleet", part[6:]))
        elif part.startswith("filings-"):   # a company with nothing recent keeps its address: its feed is empty
            found.add(("fcc", part[8:]))
        else:
            return None
    if any(k in ("fleet", "moves") and fleets and o not in fleets for k, o in found):
        return None
    order = list(ALERTS)
    return sorted(found, key=lambda x: (order.index(x[0]), x[1]))


def address(picked):
    """The names of [(key, option)] as an address has them."""
    return "+".join(ALERTS[k][4] + (o if ALERTS[k][4].endswith("-") else f"-{o}" if o else "") for k, o in picked)


def news(picked, data, at, feed):
    held, out = data.get("alerts") or {}, []
    for key, option in picked:
        if key == "launch":
            out += launch_items(data.get("launches"), at, feed)
        elif key == "fall":
            out += fall_items(data.get("forecasts"), at)
        elif key in ("fleet", "moves"):
            out += (held.get(key) or {}).get(option, [])
        elif key == "fcc":
            out += [x for x in held.get("fcc") or [] if option in ("", x["company"])]
        else:
            out += held.get(key) or []
    return out


def title_of(picked, data):
    names = {f.slug: f.name for f in fleets_of(data.get("fleet_pages"))}
    companies = (data.get("alerts") or {}).get("companies") or {}
    words = {"launch": "launches", "result": "how launches went", "fall": "about to fall back", "fell": "what came down", "close": "close passes", "fcc": "FCC filings"}
    return "SatTrack: " + ", ".join(words[k] + (f" by {companies.get(o, o)}" if o else "") if k in words else f"{names.get(o, o)} {'week by week' if k == 'fleet' else 'orbit changes'}"
                                    for k, o in picked)


def _stamp(t):
    return f"{t:%Y%m%dT%H%M%SZ}"


def _full(href):
    return href if href.startswith("http") else SITE + href


def ics(picked, data, at):
    """The calendar: RFC 5545, times in UTC, whole days as dates that don't mark the visitor as busy."""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SatTrack//Alerts//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-CALNAME:" + _ics_text(title_of(picked, data)),
             "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H"]
    for x in news(picked, data, at, feed=False):
        whole = not isinstance(x["start"], datetime)
        lines += ["BEGIN:VEVENT", f"UID:{x['event'].replace('/', '-')}@sattrackapp.com", f"DTSTAMP:{_stamp(x['at'])}"]
        lines += ([f"DTSTART;VALUE=DATE:{x['start']:%Y%m%d}", f"DTEND;VALUE=DATE:{x['start'] + timedelta(days=1):%Y%m%d}"] if whole
                  else [f"DTSTART:{_stamp(x['start'])}", f"DTEND:{_stamp(x['end'])}"])
        lines += ["TRANSP:TRANSPARENT", "SUMMARY:" + _ics_text(x["title"]), "DESCRIPTION:" + _ics_text(f"{x['body']}\n{_full(x['href'])}"), f"URL:{_full(x['href'])}"]
        if x["alarm"]:
            lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + _ics_text(x["title"]), f"TRIGGER:-PT{x['alarm']}M", "END:VALARM"]
        lines.append("END:VEVENT")
    return "\r\n".join(_fold(x) for x in lines + ["END:VCALENDAR"]) + "\r\n"


def atom(picked, data, at):
    """The feed: Atom (RFC 4287), newest first."""
    items = sorted(news(picked, data, at, feed=True), key=lambda x: (x["at"], x["id"]), reverse=True)
    made = max([x["at"] for x in items] + [(data.get("alerts") or {}).get("made") or datetime(2000, 1, 1)])
    iso = lambda t: f"{t:%Y-%m-%dT%H:%M:%SZ}"   # noqa: E731
    clean = lambda s: esc(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s))   # noqa: E731 what XML can't hold
    own = f"{SITE}{ROUTE}/{address(picked)}.xml"
    entries = "".join(f"<entry><id>tag:sattrackapp.com,2026:alerts/{clean(x['id'])}</id><title>{clean(x['title'])}</title><updated>{iso(x['at'])}</updated>"
                      f'<link href="{clean(_full(x["href"]))}"/><summary>{clean(x["body"])}</summary></entry>' for x in items)
    return (f'<?xml version="1.0" encoding="utf-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom"><id>{clean(own)}</id><title>{clean(title_of(picked, data))}</title>'
            f'<updated>{iso(made)}</updated><author><name>SatTrack</name></author><link rel="self" href="{clean(own)}"/><link href="{SITE}{ROUTE}"/>{entries}</feed>\n')


# ---- the page -----------------------------------------------------------------------------------------------------------------------
def listenable(radio):
    """The amateur satellites an alert can name, the one heard most recently first: those that pass over at all (one that
    stays above the same place never does) and were heard in the last 30 days, or any while there are no such reports."""
    passing = [s for s in radio.amateur if s.record.get("orbit_class") != "GEO"] if radio is not None else []
    return [s for s in passing if s.heard_at] or passing


def offered(data):
    """The alerts today's data supports, in the page's order."""
    from app.core.viewer import radio_config
    held, passes = data.get("alerts") or {}, bool(radio_config())
    fleets = fleets_of(data.get("fleet_pages"))
    there = {"iss": passes and bool(data.get("home_has_iss")), "bright": passes and bool(data.get("has_brightness")), "own": passes,
             "radio": passes and bool(listenable(data.get("radio"))), "launch": data.get("launches") is not None,
             "result": bool(held.get("result")), "fall": data.get("forecasts") is not None and bool(data["forecasts"].facts), "fell": data.get("reentry_records") is not None,
             "fleet": bool(fleets), "moves": bool(held.get("moves")) and bool(fleets), "close": bool(held.get("close")), "fcc": bool(held.get("filings"))}
    return [k for k in ALERTS if there[k]]


def suggested(kind, have):
    return [k for k in TYPES[kind][2] if k in have] if kind in TYPES else []


def kinds(have):
    """The visitors the box lists: those with an alert to suggest."""
    return [k for k in TYPES if suggested(k, have)]


def options(data, have):
    """{alert: [(value, words)]} for the alerts that take a choice, the one to start on first in `start`."""
    out, start = {}, {}
    out["iss"], start["iss"] = [("3", "★★★ or better"), ("4", "★★★★ or better"), ("5", "★★★★★ only")], "4"
    names = sorted(((f.slug, f.name) for f in fleets_of(data.get("fleet_pages"))), key=lambda x: x[1].lower())
    if names:
        largest = max(fleets_of(data.get("fleet_pages")), key=lambda f: (f.working_now, f.slug)).slug
        out["fleet"], start["fleet"] = names, largest
        moved = (data.get("alerts") or {}).get("moves") or {}
        out["moves"], start["moves"] = names, largest if largest in moved else next((s for s, _ in names if s in moved), largest)
    if "radio" in have:
        from app.core.radio import KIND_SHORT, band
        out["radio"] = [(str(s.id), s.name) for s in sorted(listenable(data["radio"]), key=lambda s: s.name.lower())]
        start["radio"] = str(listenable(data["radio"])[0].id)   # the one heard most recently
        out["signals"] = {str(s.id): [band(s.lead()["d"], s.lead()["D"]), KIND_SHORT[s.lead()["k"]], s.lead().get("e")] for s in listenable(data["radio"])}
    companies = (data.get("alerts") or {}).get("companies") or {}
    out["fcc"], start["fcc"] = [("", "Every company")] + sorted(companies.items(), key=lambda x: x[1].lower()), ""
    return {k: v for k, v in out.items() if k in have or (k == "signals" and "radio" in have)}, start


def _select(key, values, on, label):
    return (f'<select class="al-select" id="al-opt-{key}" data-opt="{key}" aria-label="{esc(label)}">'
            + "".join(f'<option value="{esc(v)}"{" selected" if v == on else ""}>{esc(t)}</option>' for v, t in values) + "</select>")


def alert_row(key, on, choices, start):
    _, name, what, often, _ = ALERTS[key]
    opt = _select(key, choices[key], start[key], {"iss": "How good a pass", "radio": "Which satellite", "fcc": "Which company"}.get(key, "Which fleet") + f": {name}") if key in choices else (
        '<div class="al-own"><button type="button" class="al-btn" id="al-own-choose" aria-expanded="false">Choose a satellite</button></div>' if key == "own" else "")
    return (f'<li class="al-row" data-alert="{key}"><label class="al-check"><input type="checkbox" id="al-{key}"{" checked" if on else ""}>'
            f'<span><b>{name}</b><span>{what}</span><small>{often}</small></span></label>{opt}</li>')


def asked(args, data, have):
    """What an address asks for: (kind of visitor or "", the alerts ticked, {alert: option}). ?for= ticks that visitor's
    alerts; ?tick= names the alerts instead. Anything unknown is ignored."""
    kind = args.get("for", "")
    kind = kind if kind in kinds(have) else ""
    ticks = [k for k in args["tick"].split(",") if k in have and k != "own"] if "tick" in args else suggested(kind, have)
    return kind, ticks, {k: args[k] for k in ("iss", "radio", "fleet", "moves", "fcc") if k in args}


def render(data, args):
    from app.core.viewer import alerts_config
    have = offered(data)
    kind, ticks, picked = asked(args, data, have)
    choices, start = options(data, have)
    start.update({k: v for k, v in picked.items() if k in choices and any(v == x for x, _ in choices[k])})
    first = suggested(kind, have)
    row = lambda k: alert_row(k, k in ticks, choices, start)   # noqa: E731
    groups = "".join(
        f'<section data-group="{g}"{"" if any(ALERTS[k][0] == g and k not in first for k in have) else " hidden"}><h3>{name}{"<span class=al-from id=al-from></span>" if g == "you" else ""}</h3>'
        f'<ul class="al-rows">{"".join(row(k) for k in have if ALERTS[k][0] == g and k not in first)}</ul></section>'
        for g, name in GROUPS.items() if any(ALERTS[k][0] == g for k in have))
    who = "".join(f'<option value="{k}"{" selected" if k == kind else ""}>{TYPES[k][0]}</option>' for k in kinds(have))
    back = BACK.get(args.get("from", ""))
    href = f"/for{'' if kind == 'journalists' else f'/{kind}'}#guide" if back and back[0] == "/for" and kind else back[0] if back else ""
    crumb = f'<nav class="gd-crumbs" aria-label="Breadcrumb"><a id="al-back" href="{href}">← Back to {back[1]}</a></nav>' if back else ""
    plain = "".join(f'<li>{ALERTS[k][1]}: <a href="{ROUTE}/{ALERTS[k][4]}.ics">calendar</a>, <a href="{ROUTE}/{ALERTS[k][4]}.xml">feed</a></li>'
                    for k in have if ALERTS[k][4] and not ALERTS[k][4].endswith("-"))
    config = {**alerts_config(), "host": SITE.split("//")[1], "names": {k: ALERTS[k][4] for k in have if ALERTS[k][4]}, "titles": {k: ALERTS[k][1] for k in have},
              "groups": {k: ALERTS[k][0] for k in have}, "order": have, "suggest": {k: suggested(k, have) for k in kinds(have)}, "types": {k: TYPES[k][1] for k in kinds(have)},
              "kind": kind, "ticks": ticks, "signals": choices.get("signals") or {}, "iss": ISS}
    return (f'<main class="al-page" id="page-alerts" data-config="{esc(json.dumps(config, ensure_ascii=False, sort_keys=True))}">'
            f'<div class="gd-page" id="al-main">{crumb}<h1>Alerts</h1><p class="gd-lead">Be told when {lead_words(have)}. Free, with no account.</p>'
            f'<noscript><p>Choosing alerts here needs scripts. These addresses work without them:</p><ul class="al-plain">{plain}</ul></noscript>'
            f'<div class="al-who"><label for="al-type">I am a</label><select class="al-select" id="al-type"><option value="">Choose what describes you</option>{who}</select>'
            '<span role="status" id="al-said"></span></div><div class="al-two-col"><div class="al-list">'
            f'<section id="al-first"{"" if first else " hidden"}><h2 id="al-first-h">Suggested for {TYPES[kind][1] if kind else ""}</h2><ul class="al-rows">{"".join(map(row, first))}</ul></section>'
            f'<h2 id="al-rest">{"Every other alert" if first else "Every alert"}</h2>{groups}'
            '<div class="al-foot"><span role="status"><b id="al-n">0</b> ticked</span><a class="gd-go" id="al-jump" href="#al-how">Get them</a></div></div>'
            '<section class="al-how" id="al-how" aria-labelledby="al-how-h" tabindex="-1"><h2 id="al-how-h">Tick an alert to get it</h2>'
            '<div id="al-ways"><p>It arrives in your calendar or feed reader. No account and no email address.</p></div></section></div></div>'
            '<div id="al-place" class="st-passes" hidden></div></main>')


def lead_words(have):
    said = [w for w, keys in (("passes over you", ("iss", "bright", "radio", "own")), ("launches", ("launch", "result")), ("falls back", ("fall", "fell")), ("is filed", ("fcc",)))
            if any(k in have for k in keys)]
    return "something " + (", ".join(said[:-1]) + " or " + said[-1] if len(said) > 1 else said[0] if said else "happens in orbit")


def link():
    """The menu's entry: (key, label, address)."""
    return ("alerts", "Alerts", ROUTE)


# for each guide: what its visitors would hear about, by alert, so a sentence never names one the data can't support
SAYS = {
    "skywatchers": ("Get a reminder 10 minutes before", (("iss", "the space station"), ("bright", "the brightest other pass of the night"))),
    "radio-amateurs": ("Get a reminder 10 minutes before", (("radio", "an amateur satellite comes over, with its frequency"),)),
    "journalists": ("Hear about", (("launch", "launches"), ("result", "how they went"), ("fall", "large objects about to fall back"), ("fcc", "new FCC filings"))),
    "researchers": ("Hear about", (("fcc", "new FCC filings"), ("fleet", "how a fleet grows or shrinks"), ("moves", "which satellites changed orbit"), ("close", "how many close passes are predicted"))),
    "teachers": ("Get a reminder", (("iss", "before the space station passes over your school"), ("launch", "the day before a launch"))),
    "curious": ("Get a reminder", (("iss", "before the space station passes over you"), ("launch", "the day before a launch"))),
}


def guide_section(slug, data):
    """"Be told when it happens", for a guide (app/core/who_its_for.py); "" when there is nothing to suggest."""
    have = offered(data)
    if slug not in kinds(have):
        return ""
    lead, parts = SAYS[slug]
    told = [w for k, w in parts if k in have]
    says = f"{lead} {', '.join(told[:-1]) + (' and ' if slug != 'skywatchers' else ' or ') + told[-1] if len(told) > 1 else told[0]}."
    many = len(suggested(slug, have)) > 1
    return (f'<h3>Be told when it happens</h3><p>{says}</p><p class="gd-act"><a class="gd-go" id="guide-alerts" href="{ROUTE}?for={slug}&amp;from=guide">Choose alerts for {TYPES[slug][1]}</a></p>'
            f'<p class="gd-small">{"These are" if many else "This is"} ticked when you arrive. Every other alert is on the same page.</p>')


def fcc_doc(datasets):
    entry = (datasets or {}).get("fcc_filings", {}).get("gzip")
    try:
        doc = json.loads(gzip.decompress(entry["body"])) if entry else None
        return doc if isinstance(doc, dict) and doc.get("dataset") == "fcc_filings" else None
    except (OSError, ValueError):
        return None


def register_alert_routes(app):
    """GET /alerts, and /alerts/<names>.ics and .xml."""
    from app.core import launches
    from app.core.state import get_app_data
    server, shell = app.server, Shell(app, script="alerts.js")

    @server.route(ROUTE, strict_slashes=False)
    def alerts_page():
        data = get_app_data()["data"]
        text = shell.document("Alerts for passes, launches and re-entries · SatTrack", render(data, request.args), current="nav-passes", canonical=f"{SITE}{ROUTE}",
                              description="Reminders in your calendar before the space station passes over you, and news of launches and large objects falling back. Free, no account.")
        return html_response(text, request.headers.get("If-None-Match"))

    @server.route(ROUTE + "/<names>.<any(ics, xml):kind>")
    def alerts_file(names, kind):
        data = get_app_data()["data"]
        picked = parse(names, data)
        if not picked:
            return Response("No such alert. Choose yours at " + SITE + ROUTE + "\n", status=404, mimetype="text/plain")
        body = (ics if kind == "ics" else atom)(picked, data, launches.now())
        return html_response(body, request.headers.get("If-None-Match"), mimetype="text/calendar" if kind == "ics" else "application/atom+xml")

    @server.route(ROUTE + "/<path:rest>")
    def alerts_missing(rest):
        from app.core.page_intro import missing_html
        return html_response(shell.document("Page not found · SatTrack", missing_html(), index=False), status=404)

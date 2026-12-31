"""Upcoming launches (D-118): the launches_upcoming dataset, from The Space Devs' Launch Library 2 (LL2), the third
recorded exception to "take data only from its original publishers" (CLAUDE.md), worked out for the Events page's
row and Events > Upcoming launches (app/layouts/layout_events.py).

Rules (owner's picks, 23 and 29 Dec 2026):
- what is still to come is decided here, from this module's clock, so the same file gives the same pages at a given
  time. A launch stays listed until the end of the period its date is known to (LL2's net precision): an hour after a
  time, the end of the day, month, quarter, half or year;
- one list, soonest first, narrowed by what a launch is for and by its rocket (D-135). Each row says how firm its date is;
- a time is shown only as exactly as LL2 knows it ("22:49 UTC" to the minute or second, "about 14:25 UTC" to the hour,
  "No time yet" to the day, "No day yet" to the month or longer), and LL2's status in plain words;
- a launch whose payload LL2 doesn't name ("Unknown Payload") is listed as "Payload not announced";
- a list fetched more than STALE_HOURS ago is not shown (a schedule goes wrong within days): the page says the schedule is
  out of date.
Names are LL2's own, never shortened by a hand list (CLAUDE.md: no hand-maintained lists).
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

from app.core import launch_orbits

STALE_HOURS = 48
# the "as of" line turns amber once the list is older than this: the pipeline fetches every 6 hours, so 12 hours means
# two fetches in a row have kept the last copy (owner, 23 Dec 2026)
LATE_HOURS = 12
AHEAD_DAYS = 30
CREDIT = "Upcoming launches: Launch Library 2 (The Space Devs)"
LL2_URL = "https://thespacedevs.com/llapi"
MON = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
       "December"]
TIMED = ("SEC", "MIN", "HR")
PERIOD = {"Q1": ("First quarter", 3), "Q2": ("Second quarter", 6), "Q3": ("Third quarter", 9),
          "Q4": ("Fourth quarter", 12), "H1": ("First half", 6), "H2": ("Second half", 12), "FY": ("Fiscal year", 12)}


def now():
    """The time the pages are drawn for (UTC). Tests replace this module's `datetime`."""
    return datetime.utcnow()


def _time(value):
    return datetime.fromisoformat(value[:19]) if value else None


def _month_end(year, month):
    return datetime(year + month // 12, month % 12 + 1, 1)


def period_end(r):
    """When a launch's date, as exactly as LL2 knows it, has passed: an hour after a time, the end of its day, month,
    quarter, half or (fiscal) year."""
    net, p = r["net"], r["precision"]
    if p == "DAY":
        return datetime(net.year, net.month, net.day) + timedelta(days=1)
    if p == "M":
        return _month_end(net.year, net.month)
    if p in PERIOD:
        return _month_end(net.year, PERIOD[p][1])
    return net + timedelta(hours=1)


class Launches:
    """The dataset's records, parsed once at start-up; what is shown is worked out per request from the clock."""

    def __init__(self, doc, past=(), homes=None):
        self.records = []
        stamps = [_time(rec.get("fetched_at")) for rec in doc.get("records") or [] if rec.get("fetched_at")]
        self.fetched_at = max(stamps) if stamps else None
        for rec in doc.get("records") or []:
            self.records.append({
                "id": rec["ll2_launch_id"], "net": _time(rec["ll2_net"]), "precision": rec.get("ll2_net_precision"),
                "status": rec["ll2_status_code"], "status_name": rec.get("ll2_status_name"),
                "rocket": rec.get("ll2_rocket_full_name") or rec.get("ll2_launch_name") or "Rocket not named",
                "provider": rec.get("ll2_launch_provider_name"),
                "mission": rec.get("ll2_mission_name") if rec.get("flag_payload_announced") == 1 else None,
                "orbit": rec.get("ll2_orbit_name") if rec.get("ll2_orbit_name") not in (None, "Unknown") else None,
                "site": rec.get("ll2_location_name"), "country": rec.get("ll2_country_name"),
                "confirmed": rec.get("flag_date_confirmed") == 1,
                # the pad's place, for the globes; absent from files written before the export carried it
                "lat": rec.get("ll2_pad_latitude"), "lon": rec.get("ll2_pad_longitude"),
                "purpose": rec.get("ll2_mission_type") if rec.get("ll2_mission_type") not in (None, "Unknown") else None,
                "orbit_code": rec.get("ll2_orbit_code"),
                "window": (_time(rec["ll2_window_start"]), _time(rec["ll2_window_end"])) if rec.get("ll2_window_start") and rec.get("ll2_window_end") else None,
                "estimate": launch_orbits.estimate(rec, past, homes or {}, self.fetched_at) if self.fetched_at else None})
        self.records.sort(key=lambda r: (r["net"], r["rocket"], r["id"]))

    def __len__(self):
        return len(self.records)

    def fresh(self, at):
        """True when the list was fetched within STALE_HOURS of `at`."""
        return self.fetched_at is not None and at - self.fetched_at <= timedelta(hours=STALE_HOURS)

    def late(self, at):
        """True when the list is older than LATE_HOURS (but may still be shown, up to STALE_HOURS)."""
        return self.fetched_at is not None and at - self.fetched_at > timedelta(hours=LATE_HOURS)

    def upcoming(self, at):
        """The launches still to come at `at`, soonest first."""
        return [r for r in self.records if period_end(r) > at]

    def split(self, at):
        """(next 30 days with a day or time, those known only to a month that starts within them, the rest)."""
        end = at + timedelta(days=AHEAD_DAYS)
        soon, months, later = [], [], []
        for r in self.upcoming(at):
            if r["precision"] in TIMED + ("DAY", None) and r["net"] < end:
                soon.append(r)
            elif r["precision"] == "M" and datetime(r["net"].year, r["net"].month, 1) < end:
                months.append(r)
            else:
                later.append(r)
        return soon, months, later


def load(doc, past=(), homes=None):
    """Launches from the dataset document, or None without one (the dataset is optional). `past` and `homes`: the past
    launches and the stations the orbit estimates come from (app/core/launch_orbits.py)."""
    return Launches(doc, past, homes) if doc is not None else None


def shown(launches, at):
    """The launches to show at `at`, or None when there is no dataset or it is out of date."""
    return launches if launches is not None and launches.fresh(at) else None


# --- words ------------------------------------------------------------------------------------------------------------

PASSED, PASSED_SHORT = "Lift-off time has passed", "Time has passed"


def left_words(delta, seconds=True):
    """The time left as "4 days 2 h", "3 h 12 min" or, in the last hour, "12 min 34 s"; "" once it has passed. The same
    words as untilLiftOff in static/viewer/home_stories.js. seconds=False for a time known only to the hour."""
    s = int(delta.total_seconds())
    if s <= 0:
        return ""
    d, h, m = s // 86400, s % 86400 // 3600, s % 3600 // 60
    return f"{d} day{'s' if d > 1 else ''} {h} h" if d else f"{h} h {m} min" if h else f"{m} min {s % 60} s" if seconds else f"{max(m, 1)} min"


def time_words(r):
    """The launch time as exactly as LL2 knows it."""
    p = r["precision"]
    if p in ("SEC", "MIN"):
        return f"{r['net']:%H:%M} UTC"
    if p == "HR" or p is None:
        return f"about {r['net']:%H:%M} UTC"
    if p == "DAY":
        return "Time not set"
    if p == "M":
        return "Day not set"
    return PERIOD.get(p, (p,))[0]


def when_words(r, at):
    """Where a launch sits in time for the Events page: "Today, 22:49 UTC", "Sat 26 Dec, about 05:15 UTC"."""
    if r["precision"] == "M":
        return f"{MON[r['net'].month - 1]}, day not set"
    days = (r["net"].date() - at.date()).days
    day = "Today" if days == 0 else "Tomorrow" if days == 1 else f"{r['net']:%a} {r['net'].day} {r['net']:%b}"
    return f"{day}, {'time not set' if r['precision'] == 'DAY' else time_words(r)}"


def mission_words(r):
    return r["mission"] or "Payload not announced"


# --- one launch in words (D-130) --------------------------------------------------------------------------------------

def site_words(r):
    """The launch site's short name for the globe: LL2's name up to its first comma."""
    return (r["site"] or r["country"] or "Launch site").split(",")[0]


# --- the list (D-135; owner's yes to round 4, 29 Dec 2026) --------------------------------------------------------------

# Launch Library 2's kinds of mission, in the words a visitor would look for; one it adds later keeps its own name
PURPOSES = (("Human spaceflight", "Human Exploration", "Tourism"), ("Moon and planets", "Lunar Exploration", "Planetary Science"),
            ("Robotic exploration", "Robotic Exploration"), ("Space station supplies", "Resupply"),
            ("Space science", "Astrophysics", "Heliophysics"), ("Watching the Earth", "Earth Science"),
            ("Communications", "Communications"), ("Navigation", "Navigation"), ("Government or secret", "Government/Top Secret"),
            ("Shared rides for small satellites", "Dedicated Rideshare"), ("Watching objects in space", "Space Situational Awareness"),
            ("Trying new technology", "Technology"), ("Servicing a satellite", "Mission Extension"), ("Test flights", "Test Flight"))
SECRET = "Government/Top Secret"
_KEEP = {"earth": "Earth", "sun": "Sun", "moon": "Moon"}


def _plain(words):
    return re.sub(r"[A-Za-z]+", lambda m: _KEEP.get(m[0].lower(), m[0].lower()) if len(m[0]) > 2 else m[0], words)


def purpose(r):
    """What a launch is for, as the filter lists it."""
    return next((p[0] for p in PURPOSES if r["purpose"] in p[1:]), r["purpose"] or "Not given")


def day_set(r):
    return r["precision"] in TIMED + ("DAY", None)


def period_words(r):
    """A launch without a day: "January 2027", "January to March 2027", "Some time in 2027"."""
    net, p = r["net"], r["precision"]
    if p in PERIOD and p != "FY":
        last = PERIOD[p][1]
        return f"{MON[last - (3 if p[0] == 'Q' else 6)]} to {MON[last - 1]} {net.year}"
    return f"{MON[net.month - 1]} {net.year}" if p == "M" or day_set(r) else f"Some time in {net.year}"


def in_order(launches):
    """Soonest first by the end of the time each is known to, so a launch with a day comes before one with only its month."""
    def start(r):
        p, net = r["precision"], r["net"]
        if day_set(r):
            return net
        if p == "M":
            return datetime(net.year, net.month, 1)
        first = {"Q": 2, "H": 5}.get((p or "")[:1], 11)
        return datetime(net.year, PERIOD[p][1] - first, 1) if p in PERIOD else net
    return sorted(launches, key=lambda r: (period_end(r), period_end(r) - start(r), r["net"], r["rocket"], r["id"]))


def firm_label(r):
    """How firm a launch's date is, in two or three words for its row."""
    if day_set(r):
        return {"Go": "Confirmed", "TBC": "Likely", "Hold": "On hold"}.get(r["status"], "Not confirmed")
    p = r["precision"]
    return "Month only" if p == "M" else "Three-month period" if p[0] == "Q" else "Half-year only" if p[0] == "H" else "Year only"


def firm_words(r):
    """The same in a sentence, with the launch window where Launch Library 2 gives one. **Figures** in bold."""
    if not day_set(r):
        return "No day has been named yet."
    said = {"Go": "The date is confirmed.", "TBC": "The date is likely, not certain.", "Hold": "It’s on hold."}.get(r["status"], "The date isn’t confirmed.")
    if r["precision"] == "HR":
        return said + " The hour is approximate."
    if r["precision"] not in TIMED or not r["window"]:
        return said
    start, end = r["window"]
    if (end - start).total_seconds() < 120:
        return said + f" It goes at **{r['net']:%H:%M}** or waits for another day."
    return said + f" It can go any time until **{end:%H:%M}**" + (" the next day." if end.date() != r["net"].date() else ".")


def rocket_groups(launches, records=None):
    """{launch id: the rocket's name in the filter}: the start that Launch Library 2's names for one rocket share (H3-22 and
    H3-30 are H3), where our record of past launches says they are the same rocket."""
    by = {}
    for r in launches:
        found = records.rocket_of(r["rocket"]) if records else None
        by.setdefault(("gcat", found["rank"]) if found else ("own", r["rocket"]), []).append(r)
    out = {}
    for rows in by.values():
        names = sorted({re.sub(r"\s+Block\s+\w+$", "", re.sub(r"\s*\([^)]*\)", "", r["rocket"])) for r in rows})
        same = names[0]
        for n in names:
            while not n.startswith(same):
                same = same[:-1]
        if any(re.match(r"[A-Za-z]", same[-1:]) and re.match(r"[A-Za-z0-9]", n[len(same):]) for n in names):
            same = re.sub(r"[A-Za-z]+$", "", same)   # the names part ways inside a word: Starship V2 and V3 are Starship
        same = re.sub(r"[\s\-.]+$", "", same)
        name = same if len(same) > 1 else names[0]
        for r in rows:
            out[r["id"]] = name
    return out


def path_words(r):
    """Under the globe: what its line is, or why there is none (owner, 28 Dec 2026). (bold start, the rest)."""
    e, code = r["estimate"], r["orbit_code"]
    if r["lat"] is None or r["lon"] is None:
        return "Not on the globe.", "Our source doesn’t give this launch pad’s position."
    if e and e["kind"] == "ring":
        return "The gold ring is where it’s headed.", "It’s 35,786 km up, where satellites keep pace with the ground."
    if e and e["kind"] == "station":
        return "The line is its likely path.", f"It’s bound for {e['station']}, about **{e['height']} km** up."
    if e and e["kind"] == "one":
        who = f"the last {e['n']} {e['fleet']} flights" if e["fleet"] else "similar flights"
        return "The line is its likely path.", f"Likely about **{round(e['height'], -1)} km** up, where {who} from here went."
    if e and e["kind"] == "typical":
        return "The line is a typical path.", "It’s going into an orbit over the poles. Its height isn’t given."
    if e:
        return "The lines are likely paths.", (f"Somewhere from **{round(e['low'], -1)} to {round(e['high'], -1)} km** up. Similar flights from "
                                               "here went different ways.")
    why = ("This test isn’t meant to reach orbit." if code == "Sub" else "It’s headed for the Moon, far beyond this picture." if code == "LO"
           else "It’s headed 1.5 million km away, far beyond this picture." if code == "L2"
           else "It’s going to a medium-height orbit, and we only estimate low ones." if code == "MEO"
           else ("The orbit of this government mission hasn’t been made public." if r["purpose"] == SECRET else "Its orbit hasn’t been announced.")
           if not r["orbit"] or code in (None, "N/A")
           else f"Its orbit is listed as {_plain(r['orbit'])}, and we only estimate low ones." if code not in launch_orbits.LOW
           else "Past flights don’t tell us where a crewed one will go." if r["purpose"] in launch_orbits.CREWED
           else "Past flights don’t tell us where a test flight will go." if r["purpose"] == "Test Flight"
           else "It may stop in low orbit first, but that isn’t where it’s going." if r["purpose"] in launch_orbits.NEVER
           else "The schedule only says low Earth orbit, and too few similar rockets have flown from here in the past year for us to estimate the path.")
    return "No path drawn.", why


def what_words(r, batch):
    """What a launch is for, in a sentence."""
    if r["purpose"] == SECRET:
        return "A government mission. Its purpose is **listed as secret**."
    if batch:
        return f"More satellites for **{batch['fleet']}**" + (f", which has **{batch['working']:,}** working today." if batch["working"] else ".")
    name = r["mission"] or "Payload not announced"
    return f"**{name}**{'' if name[-1] in '.?!' else '.'}" + (f" Purpose: {_plain(purpose(r))}." if r["purpose"] else "")


def aboard_words(r, batch):
    """How many satellites it carries: an estimate for regular batches, since the schedule never says."""
    if batch:
        span = f"{batch['low']} each" if batch["low"] == batch["high"] else f"{batch['low']} to {batch['high']}"
        return f"**About {batch['usual']}**, an estimate. The last {batch['flights']} {batch['fleet']} flights from here carried {span}."
    if purpose(r) in ("Human spaceflight", "Space station supplies"):
        return "A spacecraft, not a batch of satellites."
    return "Our schedule source doesn’t say how many satellites."


def record_words(r, rocket):
    """The rocket's record so far, or that we hold none."""
    if rocket is None:
        return "No rocket of this name has flown in the past two years."
    n, f = rocket["flights"], rocket["failures"]
    return (f"{f'{f:,} failure' + ('' if f == 1 else 's') if f else 'No failures'} in {n:,} flight{'' if n == 1 else 's'}"
            + ("" if rocket["rocket"] in r["rocket"] else f" ({rocket['rocket']})") + ".")


def headline_words(r, at):
    """"Vega-C, tomorrow at 09:44 UTC": what goes up next, for the introduction."""
    days = (r["net"].date() - at.date()).days
    day = "today" if days == 0 else "tomorrow" if days == 1 else f"on {r['net'].day} {r['net']:%B}"
    return f"**{r['rocket']}**, {day}" + (f" at **{r['net']:%H:%M} UTC**" if r["precision"] in ("SEC", "MIN") else f" at {time_words(r)}" if r["precision"] in TIMED else "")


def briefing(r, launches, rocket, batch, newest):
    """One launch as text to paste elsewhere, with its sources."""
    said = [f"{r['rocket']} with {mission_words(r)}: {r['net'].day} {r['net']:%B} {r['net'].year}, {time_words(r)}, from {r['site'] or 'a site not yet named'}.",
            what_words(r, batch) + (f" Satellites aboard: {aboard_words(r, batch)}" if batch else ""), firm_words(r), " ".join(path_words(r))]
    if rocket:
        said.append(f"Rocket record ({rocket['rocket']}): {rocket['failures']:,} failures in {rocket['flights']:,} flights, to {newest.day} {newest:%b} {newest.year}.")
    said.append(f"Source: SatTrack. Schedule: Launch Library 2 (The Space Devs), {as_of_words(launches)}."
                + (" Record: GCAT (J. McDowell), CC BY 4.0." if rocket else "") + " Orbits: estimates from USSPACECOM data via Space-Track.org.")
    return "\n".join(said).replace("**", "")


# --- the calendar file ------------------------------------------------------------------------------------------------

def _ics_text(s):
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line):
    """RFC 5545: lines of at most 75 bytes, continued on a line that starts with a space."""
    out, part = [], ""
    for ch in line:
        if len((part + ch).encode()) > 74:
            out.append(part)
            part = ch
        else:
            part += ch
    return "\r\n ".join(out + [part])


def calendar(r, made):
    """An iCalendar file for one launch with a time, with a reminder half an hour before."""
    start = r["net"]
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SatTrack//Upcoming launches//EN", "BEGIN:VEVENT",
             f"UID:{r['id']}@sattrackapp.com", f"DTSTAMP:{made:%Y%m%dT%H%M%SZ}", f"DTSTART:{start:%Y%m%dT%H%M%SZ}",
             f"DTEND:{start + timedelta(hours=1):%Y%m%dT%H%M%SZ}",
             "SUMMARY:" + _ics_text(f"{r['rocket']} launch: {mission_words(r)}"), "LOCATION:" + _ics_text(r["site"] or ""),
             "DESCRIPTION:" + _ics_text("Launches often slip. Check the time before you watch: https://www.sattrackapp.com/events/launches\n"
                                        + CREDIT), "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Launch in 30 minutes",
             "TRIGGER:-PT30M", "END:VALARM", "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(_fold(x) for x in lines) + "\r\n"


def calendar_url(r):
    return f"/events/launches/{r['id']}.ics"


def register_launch_routes(server):
    """/events/launches/<LL2 id>.ics: one launch for a calendar. 404 for a launch that isn't listed or has no time."""
    from flask import Response, abort

    @server.route("/events/launches/<launch_id>.ics")
    def launch_calendar(launch_id):
        from app.core.state import get_app_data
        at = now()
        launches = shown(get_app_data()["data"].get("launches"), at)
        r = next((x for x in launches.upcoming(at) if x["id"] == launch_id and x["precision"] in TIMED), None) if launches else None
        if r is None:
            abort(404)
        return Response(calendar(r, at), mimetype="text/calendar", headers={
            "Content-Disposition": f'attachment; filename="launch-{r["net"]:%Y-%m-%d}.ics"', "Cache-Control": "no-cache"})


def as_of_line(launches, at):
    """("Schedule as of 23 Dec 2026, 17:33 UTC", late?), with "not updated for 14 hours" added once it is late."""
    words = f"Schedule as of {as_of_words(launches)}"
    if launches.late(at):
        hours = int((at - launches.fetched_at).total_seconds() // 3600)
        words += f", not updated for {hours} hours"
    return words, launches.late(at)


def as_of_words(launches):
    t = launches.fetched_at
    return f"{t.day} {t:%b} {t.year}, {t:%H:%M} UTC" if t else None

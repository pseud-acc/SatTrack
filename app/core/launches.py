"""Upcoming launches (D-118): the launches_upcoming dataset, from The Space Devs' Launch Library 2 (LL2), the third
recorded exception to "take data only from its original publishers" (CLAUDE.md), worked out for the Events page's
Coming up strip and Events > Upcoming launches (app/layouts/layout_events.py).

Rules (owner's picks, 23 Dec 2026: horizon=30+later, layout=B, payload=show):
- what is still to come is decided here, from this module's clock, so the same file gives the same pages at a given
  time. A launch stays listed until the end of the period its date is known to (LL2's net precision): an hour after a
  time, the end of the day, month, quarter, half or year;
- the next 30 days' launches with a day are shown one at a time; everything else comes "After that", month by month, with
  the launches LL2 gives no month in a last group of their own (owner, 27 Dec 2026: "prefer the segments to stay
  month-by-month"; D-130);
- a time is shown only as exactly as LL2 knows it ("22:49 UTC" to the minute or second, "about 14:25 UTC" to the hour,
  "Time not set" to the day, "Day not set" to the month), and LL2's status in plain words;
- a launch whose payload LL2 doesn't name ("Unknown Payload") is listed as "Payload not announced";
- a list fetched more than STALE_HOURS ago is not shown (a schedule goes wrong within days): the strip is left out and
  the page says the schedule is out of date.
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
# LL2's status codes in plain words; their meaning, from LL2's own descriptions, is said under the list
STATUS_WORDS = {"Go": "Confirmed", "TBC": "Expected", "TBD": "Not confirmed", "Hold": "On hold"}   # owner, 23 Dec 2026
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

def day_words(t, at):
    """"Today, Wed 23 Dec", "Tomorrow, Thu 24 Dec", "Sat 26 Dec" (UTC days)."""
    label = f"{t:%a} {t.day} {t:%b}"
    days = (t.date() - at.date()).days
    return f"Today, {label}" if days == 0 else f"Tomorrow, {label}" if days == 1 else label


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


def row_words(r):
    """A row's date under After that: "Fri 29 Jan" or "Day not set" under a month; "Jan to Mar 2027", "First half 2027"
    or "Fiscal year 2027" where LL2 gives no month."""
    net, p = r["net"], r["precision"]
    if p == "M":
        return "Day not set"
    if p in PERIOD:
        last = PERIOD[p][1]
        return (f"{MON[last - 3][:3]} to {MON[last - 1][:3]} {net.year}" if p[0] == "Q" else f"{PERIOD[p][0]} {net.year}")
    return f"{net:%a} {net.day} {net:%b}"


def count_words(n):
    """"1 launch", "8 launches"."""
    return f"{n:,} {'launch' if n == 1 else 'launches'}"


def when_words(r, at):
    """Where a launch sits in time for the strip: "Today, 22:49 UTC", "Sat 26 Dec, about 05:15 UTC"."""
    if r["precision"] == "M":
        return f"{MON[r['net'].month - 1]}, day not set"
    day = day_words(r["net"], at).split(",")[0]   # "Today", "Tomorrow" or "Sat 26 Dec"
    return f"{day}, {'time not set' if r['precision'] == 'DAY' else time_words(r)}"


def status_words(r):
    return STATUS_WORDS.get(r["status"]) or r["status_name"] or r["status"]


def mission_words(r):
    return r["mission"] or "Payload not announced"


NO_MONTH = "Month not set yet"


def month_groups(rest):
    """[(heading, launches)] for After that: one group a month, in order, a launch with a day before one without; then the
    launches LL2 places only in a quarter, half or year, soonest end first."""
    months, vague = {}, []
    for r in rest:
        if r["precision"] in PERIOD:
            vague.append(r)
        else:
            months.setdefault((r["net"].year, r["net"].month), []).append(r)
    out = [(f"{MON[m - 1]} {y}", sorted(rs, key=lambda r: (r["precision"] == "M", r["net"])))
           for (y, m), rs in sorted(months.items())]
    if vague:
        out.append((NO_MONTH, sorted(vague, key=lambda r: (period_end(r), r["precision"]))))
    return out


# --- one launch in words (D-130) --------------------------------------------------------------------------------------

def site_words(r):
    """The launch site's short name for the globe: LL2's name up to its first comma."""
    return (r["site"] or r["country"] or "Launch site").split(",")[0]


def day_said(t, at):
    """"today", "tomorrow", "on Sat 2 January"."""
    days = (t.date() - at.date()).days
    return "today" if days == 0 else "tomorrow" if days == 1 else f"on {t:%a} {t.day} {t:%B}"


def heading(r, at):
    """"Vega-C lifts off tomorrow at 09:44 UTC"; without a time, "... on Fri 29 January, time not set"."""
    timed = r["precision"] in TIMED
    return f"{r['rocket']} lifts off {day_said(r['net'], at)}" + (f" at {time_words(r)}" if timed else ", time not set")


HIGH = "the high ring where TV and weather satellites sit, **35,786 km** up"
ORBIT_SAID = {"MEO": "medium Earth orbit, where navigation satellites fly",
              "SSO": "an orbit over the poles that crosses each place at the same local time",
              "PO": "an orbit over the poles"}   # by LL2's orbit code; any other orbit is said by LL2's own name
_KEEP = {"earth": "Earth", "sun": "Sun", "moon": "Moon"}


def _plain(words):
    return re.sub(r"[A-Za-z]+", lambda m: _KEEP.get(m[0].lower(), m[0].lower()) if len(m[0]) > 2 else m[0], words)


def orbit_words(r):
    """Where the launch is heading: the estimate when there is one, else the orbit LL2 gives. **Figures** in bold."""
    e = r["estimate"]
    if e and e["kind"] == "station":
        return f"It’s bound for {e['station']}, about **{e['height']} km** up."
    if e and e["kind"] == "one":
        who = f"the last {e['n']} {e['fleet']} flights" if e["fleet"] else "similar flights"
        return f"It’s likely heading about **{round(e['height'], -1)} km** up, where {who} from here went."
    if e and e["kind"] == "ring":
        return f"It’s heading for {HIGH}. The gold ring shows it."
    if e and e["kind"] == "typical":
        return f"It’s heading for {ORBIT_SAID[r['orbit_code']]}. Its height isn’t known, so the path shown is a typical one."
    if e:
        return f"Similar flights from here went different ways, **{round(e['low'], -1)} to {round(e['high'], -1)} km** up."
    if not r["orbit"]:
        return "Its orbit hasn’t been announced, so no path is drawn."
    return f"It’s heading for {ORBIT_SAID.get(r['orbit_code']) or _plain(r['orbit'])}. {launch_orbits.why_none(r['purpose'], r['orbit_code'])}"


def sure_words(r):
    """How sure the date is, said only when it isn't confirmed."""
    return {"TBC": " The date is likely, not certain.", "TBD": " The date isn’t confirmed yet.",
            "Hold": " The launch is on hold."}.get(r["status"], "")


def says(r):
    """The launch in one or two sentences."""
    what = f"Carrying **{r['mission']}**" if r["mission"] else "Its payload hasn’t been announced. It leaves"
    return f"{what} from {r['site'] or 'a site not yet named'}. {orbit_words(r)}{sure_words(r)}"


def purpose_words(r):
    """LL2's kind of mission in a small line, or None: "Purpose: communications" (owner, 27 Dec 2026)."""
    return f"Purpose: {_plain(r['purpose'].replace('/', ' or '))}" if r["purpose"] else None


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

"""Upcoming launches (D-118): the launches_upcoming dataset, from The Space Devs' Launch Library 2 (LL2), the third
recorded exception to "take data only from its original publishers" (CLAUDE.md), worked out for the Events page's
Coming up strip and Events > Upcoming launches (app/layouts/layout_events.py).

Rules (owner's picks, 23 Dec 2026: horizon=30+later, layout=B, payload=show):
- what is still to come is decided here, from this module's clock, so the same file gives the same pages at a given
  time. A launch stays listed until the end of the period its date is known to (LL2's net precision): an hour after a
  time, the end of the day, month, quarter, half or year;
- the next 30 days are listed by day; a launch known only to the month whose month starts within them is listed after
  them under "<month>, day not set"; everything else is "Later", grouped by month, then quarter, half and year;
- a time is shown only as exactly as LL2 knows it ("22:49 UTC" to the minute or second, "about 14:25 UTC" to the hour,
  "Time not set" to the day, "Day not set" to the month), and LL2's status in plain words;
- a launch whose payload LL2 doesn't name ("Unknown Payload") is listed as "Payload not announced";
- a list fetched more than STALE_HOURS ago is not shown (a schedule goes wrong within days): the strip is left out and
  the page says the schedule is out of date.
Names are LL2's own, never shortened by a hand list (CLAUDE.md: no hand-maintained lists).
"""
from __future__ import annotations

from datetime import datetime, timedelta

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

    def __init__(self, doc):
        self.records = []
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
                "lat": rec.get("ll2_pad_latitude"), "lon": rec.get("ll2_pad_longitude")})
        self.records.sort(key=lambda r: (r["net"], r["rocket"], r["id"]))
        stamps = [_time(rec.get("fetched_at")) for rec in doc.get("records") or [] if rec.get("fetched_at")]
        self.fetched_at = max(stamps) if stamps else None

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


def load(doc):
    """Launches from the dataset document, or None without one (the dataset is optional)."""
    return Launches(doc) if doc is not None else None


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
    """A Later row's date and time: only what its group heading doesn't already say (owner, 23 Dec 2026: no date
    without its row's day heading, no month-year repeated under a month heading). Under a month heading: "Mon 12 Apr ·
    03:30 UTC", "Mon 12 Apr · about 14:25 UTC", "Mon 12 Apr · time not set", or "Day not set" when only the month is
    known. Under a quarter, half or year heading LL2 gives nothing finer than the heading, so "Month not set"."""
    net, p = r["net"], r["precision"]
    if p == "M":
        return "Day not set"
    if p in PERIOD:
        return "Month not set"
    day = f"{net:%a} {net.day} {net:%b}"
    return f"{day} · {'time not set' if p == 'DAY' else time_words(r)}"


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


def later_groups(later):
    """[(heading, launches)] for Later: by month for launches known to a day, time or month, in date order; then by
    quarter, half and fiscal year, in order of their period's end."""
    months, periods = {}, {}
    for r in later:
        if r["precision"] in PERIOD:
            key = (period_end(r), r["precision"], r["net"].year)
            periods.setdefault(key, []).append(r)
        else:
            months.setdefault((r["net"].year, r["net"].month), []).append(r)
    out = [(f"{MON[m - 1]} {y}", rs) for (y, m), rs in sorted(months.items())]
    ordered = sorted(periods.items(), key=lambda kv: (kv[0][0], kv[0][1]))
    out += [(f"{PERIOD[p][0]} {y}", rs) for (_, p, y), rs in ordered]
    return out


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

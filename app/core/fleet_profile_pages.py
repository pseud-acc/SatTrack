"""A fleet's full page (D-134): growth and plans, the sky above you, orbits, coverage, launches, risks, how it compares,
its story and its figures, one section at a time.

The data is the optional fleet_profiles dataset (pipeline/scripts/export_fleet_profiles.py; contract
app/contracts/fleet_profiles.schema.json), one record per fleet, and the fleet_facts dataset, what operators and
regulators say, each fact with its address, words and date. A fleet with no record keeps the page app/core/fleet_pages.py
writes without this module.

Every word and figure is written here, on the server, so the page reads without a script (D-132). The script
(static/viewer/fleet_profile.js) draws the pictures, from /fleets/<slug>/profile.json, and adds rows and controls: what
only a script can use has the class fp-js, and is not shown until the script runs. A row with fp-x is one the script holds
back until "Show more".
"""
import gzip
import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from app.core import fcc_filings as fcc
from app.core.fcc_filings import notice_name
from app.core.fleet_profile_text import (OPERATOR_TITLES, OPERATORS, as_date, brightness, compass, day, esc, hours, link, lower_first, num,
                                         percent_of_day, period, pl, reach, reach_name, rocket, share, signed, site, trim,
                                         weight, years_between)
from app.core.sources import SATCHECKER_ACKNOWLEDGEMENT, SATCHECKER_CREDIT

WORLD_PATH = Path(__file__).resolve().parent / "data" / "world_110m.json"
SCHEMA = 1
HIGH_KM, MEDIUM_KM, LOW_KM = 30000, 9000, 2000
CITIES_FIRST = ("London", "New York", "Nairobi", "Singapore", "Tromsø")
MAX_PASSES_LINK = 20      # satellites a Passes link can name (static/passes/passes.js MAX_LINK_IDS)
ROWS = {"passes": 6, "launches": 8, "moved": 12, "lowest": 8, "down": 5, "years": 6, "failures": 5, "rockets": 8, "decisions": 5}

# per service: the heading of its comparison, and what "in view" means for it
SERVICES = {"internet": ("Internet networks", "in reach"), "messages": ("Phone, message and relay networks", "in reach"),
            "earth": ("Earth-watching fleets", "overhead"), "navigation": ("Navigation systems", "in view"),
            "augmentation": ("Systems that sharpen satellite navigation", "in view"), "weather": ("Weather fleets", "in view"),
            "rescue": ("Rescue systems", "in view"), "relay": ("Relay systems", "in view"), "other": ("Other fleets", "in view")}
KINDS = {"working_satellite": ("another working satellite", "Working satellite"),
         "dead_satellite": ("a dead satellite", "Dead satellite"), "rocket_stage": ("a rocket stage", "Rocket stage"),
         "debris": ("debris", "Debris"), "unidentified": ("an unidentified object", "Not identified")}
OUTCOMES = {"granted": "Approved", "granted in part": "Partly approved", "refused": "Refused", "waived": "Rule waived",
            "filed": "Asked for"}


_facts = {"services": {}, "night_sky": None, "fleets": {}}


def use_facts(doc):
    """Take the published fleet_facts dataset (D-136), before the pages are built from it. None, when it isn't published,
    leaves out what only it says: the pages keep their own figures."""
    global _facts
    doc = doc or {"records": []}
    _facts = {"services": doc.get("services") or {}, "night_sky": doc.get("night_sky"),
              "fleets": {r["fleet_name"]: r for r in doc["records"]}}


def facts():
    return _facts


# A regulator as fleet_facts names it -> its name in full the first time a page's own words name it. One not listed here is
# written as the dataset names it.
REGULATORS = {"FCC (US)": "the FCC (Federal Communications Commission), the US regulator", "Ofcom (UK)": "Ofcom, the UK regulator"}
FCC = "FCC (US)"


def decisions_of(name):
    """The regulators' decisions fleet_facts holds for a fleet, oldest first; [] when it holds none."""
    return facts()["fleets"].get(name, {}).get("decisions", [])


def fcc_documents(rows):
    """How many of these decisions are the FCC's and link to a document on the FCC's own site."""
    return sum(d["regulator"] == FCC and (urlparse(d.get("url") or "").hostname or "").endswith("fcc.gov") for d in rows)


def decisions_lead(rows):
    """Who made a fleet's decisions, named in full, most decisions first (then by name), and where the FCC's documents are."""
    count = Counter(d["regulator"] for d in rows)
    who = [REGULATORS.get(r, esc(r)) for r in sorted(count, key=lambda r: (-count[r], r))]
    by = who[0] if len(who) == 1 else ", ".join(who[:-1]) + ", and " + who[-1]
    linked = fcc_documents(rows)
    return (f"Rulings on its licences by {by}." + (" The ⓘ beside each FCC decision links to the FCC’s own document." if linked and linked == count[FCC]
                                                   else ""))


@lru_cache(maxsize=1)
def land_json():
    """The land's outlines as [[longitude, latitude], ...] rings in degrees, for the page's maps and small globes. A ring
    over the date line runs past 180 rather than jumping back."""
    topo = json.loads(WORLD_PATH.read_text(encoding="utf-8"))
    scale, shift = topo["transform"]["scale"], topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0
        points = []
        for dx, dy in arc:
            x, y = x + dx, y + dy
            points.append((x * scale[0] + shift[0], y * scale[1] + shift[1]))
        arcs.append(points)
    rings = []
    for shape in topo["objects"]["countries"]["geometries"]:
        for polygon in ([shape["arcs"]] if shape["type"] == "Polygon" else shape.get("arcs", [])):
            ring, turn, last = [], 0, None
            for k, i in enumerate(polygon[0]):
                for lon, lat in (arcs[~i][::-1] if i < 0 else arcs[i])[1 if k else 0:]:
                    if last is not None and abs(lon - last) > 180:
                        turn += 360 if lon < last else -360
                    last = lon
                    ring.append([round(lon + turn, 1), round(lat, 1)])
            rings.append(ring)
    return json.dumps(rings, separators=(",", ":")).encode()


class Profiles:
    """The fleet_profiles dataset as the pages use it: each record kept compressed (they are read one at a time), and
    beside them only what one fleet's page says about the others."""
    PEER = ("fleet_kind", "fleet_name", "service", "working", "working_change_this_year", "pace_per_year", "mass_tonnes",
            "median_height_km", "launched_by_month_since_first_full_launch")

    def __init__(self, doc):
        if doc.get("dataset") != "fleet_profiles" or doc.get("schema") != SCHEMA:
            raise ValueError("not a fleet_profiles dataset this app reads")
        self._records, self.peers, self._members = {}, {}, {}
        self.as_of = max(r["as_of"] for r in doc["records"])
        self.as_of_text = day(max(r["as_of"] for r in doc["records"]))   # the day its counts are for
        self.operators = {o["operator_name"]: o for o in doc.get("operators", [])}   # the largest, and how each one's page is made
        for r in doc["records"]:
            key = (r["fleet_kind"], r["fleet_name"])
            self._records[key] = gzip.compress(json.dumps(r, separators=(",", ":"), ensure_ascii=False).encode(), 6, mtime=0)
            london = r["coverage_cities"][0]
            self.peers[key] = {k: r[k] for k in self.PEER} | {
                "london_percent": london["in_view_percent_of_day"], "london_mean": london["mean_in_view"], "title": title(key[1])}
            self._members.setdefault(r["service"], []).append([key, r["satellites"]["satcat_id"]])

    def __contains__(self, key):
        return key in self._records

    def json(self, key):
        return gzip.decompress(self._records[key])

    def get(self, key):
        return json.loads(self.json(key))

    def alike(self, service):
        """The fleets with this service, largest first."""
        return sorted((p for p in self.peers.values() if p["service"] == service), key=lambda p: (-p["working"], p["title"]))

    def members_json(self, service, slug_of):
        """The working satellites of every fleet with this service, for the comparison and the networks over your place."""
        order = {(p["fleet_kind"], p["fleet_name"]): i for i, p in enumerate(self.alike(service))}
        rows = sorted((m for m in self._members.get(service, []) if slug_of(m[0])), key=lambda m: order[m[0]])
        return json.dumps([{"slug": slug_of(k), "name": k[1], "title": self.peers[k]["title"], "working": self.peers[k]["working"],
                            "launched_by_month": self.peers[k]["launched_by_month_since_first_full_launch"], "satcat_ids": ids}
                           for k, ids in rows], separators=(",", ":"), ensure_ascii=False).encode()


def title(name):
    """The name people use: Kuiper is Amazon Leo, Hulianwang Digui is Guowang."""
    return facts()["fleets"].get(name, {}).get("display_name") or OPERATOR_TITLES.get(name, name)


def short(name):
    return title(name).split(" (")[0]


def organisation(name, o, owners=()):
    """"National Reconnaissance Office, United States": who an operator's short name stands for, or None when GCAT's full
    name says no more than the short one. o: its entry in the dataset's operators; owners: [(country, satellites)]."""
    full = (o or {}).get("organisation_name")
    full = re.sub(r" \(.*\)$", "", full) if full else None
    plain = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    if not full or plain(full).startswith(plain(name)) or plain(full).startswith(plain(short(name))):
        full = None
    if title(name) != name and name in OPERATOR_TITLES and name.lower() not in title(name).lower():
        full = ", ".join(x for x in (full, f"listed in GCAT as {name}") if x)
        full = full[0].upper() + full[1:]
    country = owners[0][0] if owners else None
    return ", ".join(x for x in (full, country if not full or country not in full else None) if x) or None


# ---------------------------------------------------------------------------------------------------------- pieces
def cell(html_, cls=""):
    return f'<td{f" class={chr(34)}{cls}{chr(34)}" if cls else ""}>{html_}</td>'


def table(ident, head, rows, cls=""):
    """head: [(label, class)]; rows: ready-made <tr>s."""
    return (f'<table class="fp-table {cls}" id="{ident}"><thead><tr>'
            + "".join(f'<th scope="col"{f" class={chr(34)}{c}{chr(34)}" if c else ""}>{label}</th>' for label, c in head)
            + f'</tr></thead><tbody>{"".join(rows)}</tbody></table>')


def block(heading, *inner, ident=""):
    return f'<section class="fp-block"{f" id={chr(34)}{ident}{chr(34)}" if ident else ""}><h3>{heading}</h3>{"".join(inner)}</section>'


def para(html_):
    return f'<p class="fp-p">{html_}</p>'


def fine(html_):
    return f'<p class="fp-fine">{html_}</p>'


def bar(value, most, tone="a"):
    return f'<span class="fp-bar fp-bar-{tone}" style="--v:{100 * value / most if most else 0:.1f}%">{num(value)}</span>'


def more_button(target, words, step=0):
    return f'<button type="button" class="fp-link fp-js" data-more="{target}"{f" data-by={step}" if step else ""}>{words}</button>'


def drawing(ident, label, tag="canvas"):
    """A picture the script draws, with its words for those who can't see it."""
    return (f'<canvas class="fp-js" id="{ident}" role="img" aria-label="{esc(label)}"></canvas>' if tag == "canvas"
            else f'<div class="fp-js" id="{ident}"></div>')


def switch(ident, label, options, on):
    return (f'<div class="fp-switch fp-js" id="{ident}" role="group" aria-label="{esc(label)}">'
            + "".join(f'<button type="button" data-v="{v}" aria-pressed="{"true" if v == on else "false"}">{w}</button>'
                      for v, w in options) + "</div>")


def times(count):
    return "once" if count == 1 else "twice" if count == 2 else f"{num(count)} times"


class Page:
    """One fleet's sections. store: the FleetStore; f: its Fleet; r: the profile record."""

    def __init__(self, store, f, r, info):
        self.store, self.f, self.r, self._info = store, f, r, info
        self.t, self.s = title(f.name), short(f.name)
        self.x = facts()["fleets"].get(f.name, {})
        self.service = r["service"]
        self.high, self.medium, self.low = (r["median_height_km"] > HIGH_KM, r["median_height_km"] > MEDIUM_KM,
                                            r["median_height_km"] < LOW_KM)
        self.today, self.year = r["as_of"], int(r["as_of"][:4])
        self.reach_word = SERVICES[self.service][1]
        self.peers = [p for p in store.profiles.alike(self.service)]
        self._notes = 0

    # ---- shared -----------------------------------------------------------------------------------------------
    def note(self, html_, label="Source"):
        """A source or a method behind a small ⓘ."""
        self._notes += 1
        return self._info(f"fp-n{self._notes}", html_, label=label)

    def cite(self, fact):
        """One fact's source: the document, its date and its own words."""
        when = f", {'checked ' if fact.get('date_is') == 'checked' else ''}{day(fact['date'])}" if fact.get("date") else ""
        quote = f'<br><q>{esc(fact["quote"])}</q>' if fact.get("quote") else ""
        return self.note(link(fact["url"], fact.get("document")) + when + quote)

    def past_orbits(self):
        return self.note(f"Our own calculation from past orbits: USSPACECOM via Space-Track.org. {esc(SATCHECKER_CREDIT)}. "
                         f"{esc(SATCHECKER_ACKNOWLEDGEMENT)}", "How this was worked out")

    def tilt_group(self, deg):
        return f"{round(deg)}°"

    # ---- growth and plans -------------------------------------------------------------------------------------
    def reaches(self, size, pace):
        """The day (as a year with decimals) it would have `size` working at `pace` a year; None at no such pace."""
        now = self.year + (as_date(self.today).timetuple().tm_yday - 1) / 365.25
        left = size - self.r["working"]
        return now if left <= 0 else now + left / pace if pace > 0 else None

    def paces(self):
        p = self.r["pace_per_year"] or {"past_year": 0, "past_three_months": 0}
        return p["past_year"], p["past_three_months"]

    def ahead(self):
        """Its published sizes it hasn't reached, and the one the page is about: the first with a deadline to come."""
        left = [t for t in self.x.get("targets", []) if t["satellites"] > self.r["working"]]
        due = next((t for t in left if t["deadline"] and t["deadline"] > self.today), None)
        return left, due or (left[0] if left else None), due

    def verdict(self):
        r, targets = self.r, self.x.get("targets", [])
        _left, aim, due = self.ahead()
        change = r["working_change_this_year"]
        if targets and not aim:
            over = r["working"] - targets[-1]["satellites"]
            return (f"It has {num(over)} more than the {num(targets[-1]['satellites'])} it needs" if over
                    else f"It has the {num(targets[-1]['satellites'])} it needs")
        if not aim or not r["pace_per_year"]:
            return ("Its size through the years" if change is None else "No change in size this year" if not change
                    else f"{num(abs(change))} {'more' if change > 0 else 'fewer'} working than at New Year")
        size = num(aim["satellites"])
        when = [self.reaches(aim["satellites"], p) for p in self.paces()]
        known = [w for w in when if w]
        if not known:
            return f"It isn’t growing towards its {size}"
        early, late = min(known), max(known) if len(known) == 2 else None
        if due:
            limit = self.year + years_between(f"{self.year}-01-01", due["deadline"])
            word = f"{due['deadline'][:4]} {'target' if 'own' in due['deadline_meaning'] else 'deadline'}"
            if late and late <= limit:
                return f"On course for {size} before its {word}"
            if early > limit:
                return (f"At today’s pace it misses its {word} by "
                        + ("about a year" if early - limit < 1.5 else f"at least {int(early - limit)} years"))
            return f"It meets its {word} only at its faster pace"
        a, b = int(early), int(late) if late else 0
        if early > 2075:
            return f"At today’s pace, {size} is more than 50 years away"
        return f"At today’s pace it reaches {size} " + (f"in {a}" if a == b else f"between {a} and {b}" if b and b <= 2075
                                                       else f"in {a} at the earliest")

    def at_pace(self, size, pace):
        when = self.reaches(size, pace)
        if when is None:
            return "not at this pace"
        if when > 2075:
            return "after 2075"
        return day(f"{int(when)}-{min(12, int(when % 1 * 12) + 1):02d}") if when - self.year < 4 else str(int(when))

    def grow(self):
        r = self.r
        year_pace, quarter_pace = self.paces()
        left, _aim, _due = self.ahead()
        last = r["years"][-1] if r["years"] else None
        lead = ("" if not r["pace_per_year"] else
                f"It added <b>{num(year_pace)}</b> working satellites in the past year"
                + (f", and the past three months ran at <b>{num(max(0, quarter_pace))}</b> a year"
                   if r["working"] > 30 and year_pace >= 5 else "") + "." if year_pace > 0 else
                f"It has <b>{num(-year_pace)}</b> fewer working satellites than a year ago." if year_pace < 0 else
                "It’s the same size as a year ago.")
        if last and last["year"] == self.year:
            lead += (f" In {self.year}, {num(last['launched'])} went up and "
                     f"{num(last['came_down']) if last['came_down'] else 'none'} came down." if last["launched"] or last["came_down"]
                     else f" None went up in {self.year}.")
        if self.forecast():
            lead += " The dashed lines are our estimate, not the operator’s."
            check = next((c for c in r["forecast_checks"] if c["working_then"] >= 20), None)
            if check:
                low, high = sorted((check["year_pace_estimate"], check["quarter_pace_estimate"]))
                said = num(max(0, low)) if low == high else f"{num(max(0, low))} to {num(high)}"
                lead += (f" A year ago, the same method would have said <b>{said}</b> for today. The real number is "
                         f"<b>{num(check['working_now'])}</b>.")
        events = self.events()
        listed = "".join(f'<li><button type="button" data-event="{i}" aria-pressed="false"><i>{i + 1}</i><span><b>{day(e["date"])}</b> '
                         f'{esc(e["text"])}</span></button>{self.cite(e)}</li>' for i, e in enumerate(events))
        return (f'<h2>{self.verdict()}</h2>{para(lead)}<figure class="fp-fig">'
                + switch("fp-span", "How much time to show", (("all", "From the start"), ("near", "Past two years and next")), "all")
                + f'<div class="fp-js" id="fp-growth"></div></figure>'
                + (f'<ol class="fp-events" id="fp-events">{listed}</ol>' if events else "")
                + self.store.tower(self.f)
                + self.sizes() + self.years() + self.same_age() + self.decisions())

    def forecast(self):
        year_pace, quarter_pace = self.paces()
        left, _, _ = self.ahead()
        return (year_pace > 0 or quarter_pace > 0) and (bool(left) and self.r["working"] > 4
                                                        or year_pace >= 5 and year_pace >= .05 * self.r["working"])

    def events(self):
        """Up to six dates to mark on the growth chart."""
        start = self.r["daily"][0]["date"] if self.r["daily"] else self.today
        rows = self.x.get("growth_dates") or self.x.get("key_dates") or []
        rows = [e for e in rows if as_date(e["date"]) >= as_date(start) and as_date(e["date"]) <= as_date(self.today)]
        return sorted(rows, key=lambda e: as_date(e["date"]))[-6:]

    def sizes(self):
        """The sizes the operator or its regulator names, and when each would be reached."""
        targets, note = self.x.get("targets", []), esc(self.x.get("targets_note") or "")
        left, _, _ = self.ahead()
        if not targets:
            return para(note) if note else ""
        if not left:
            t = targets[-1]
            spare = ", so it has spares" if self.r["working"] > t["satellites"] else ""
            return (f'<div class="fp-aside"><h3>{num(t["satellites"])}: {esc(lower_first(t["label"]))}</h3>'
                    + para(f"It has <b>{num(self.r['working'])}</b> working now{spare}. {self.cite(t)}") + "</div>")
        year_pace, quarter_pace = self.paces()
        rows = []
        for t in targets:
            to_go = t["satellites"] - self.r["working"]
            due = t["deadline"]
            need = to_go / years_between(self.today, due) if to_go > 0 and due and due > self.today else 0
            needed = "—" if not need else (
                f'<b class="{"fp-good" if min(year_pace, quarter_pace) >= need else "fp-warn"}">{num(-(-need // 12))} a month</b>'
                f'<small>now {num(max(0, year_pace / 12))}, or {num(max(0, quarter_pace / 12))} lately</small>')
            deadline = f"{day(due)}<small>{esc(t['deadline_meaning'])}</small>" if due else "None published"
            rows.append("<tr>" + cell(f'<b>{num(t["satellites"])}</b> {self.cite(t)}<small>{esc(t["label"])}</small>', "fp-first")
                        + "".join(f'<td class="fp-r" data-label="{label}"><span>{value}</span></td>' for label, value in (
                            ("Still to go", num(to_go) if to_go > 0 else "Reached"),
                            ("At the past year’s pace", self.at_pace(t["satellites"], year_pace) if to_go > 0 else "—"),
                            ("At the past 3 months’ pace", self.at_pace(t["satellites"], quarter_pace) if to_go > 0 else "—"),
                            ("Deadline", deadline), ("Pace needed", needed))) + "</tr>")
        head = [("Size", ""), ("Still to go", "fp-r"), ("At the past year’s pace", "fp-r"), ("At the past 3 months’ pace", "fp-r"),
                ("Deadline", "fp-r"), ("Pace needed", "fp-r")]
        return block("When it would reach each size", table("fp-sizes", head, rows, "fp-stack"), fine(note) if note else "")

    def years(self):
        years = self.r["years"][::-1]
        if not years:
            return ""
        most = max(max(y["launched"], y["came_down"]) for y in years)
        best = max(years, key=lambda y: (y["launched"], y["year"]))
        rows = [f'<tr{" class=fp-x" if i >= ROWS["years"] else ""}>' + cell(f"<b>{y['year']}</b>") + cell(bar(y["launched"], most), "fp-r")
                + cell(bar(y["came_down"], most, "b"), "fp-r") + cell(f"<b>{num(y['working_end_of_year'])}</b>", "fp-r")
                + cell(share(y["percent_of_all_working"]) + "%", "fp-r fp-wide")
                + cell(weight(y["launched_tonnes"]) if y["launched_tonnes"] else "—", "fp-r fp-wide") + "</tr>" for i, y in enumerate(years)]
        head = [("Year", ""), ("Went up", "fp-r"), ("Came down", "fp-r"), ("Working at year end", "fp-r"),
                ("Share of all working", "fp-r fp-wide"), ("Weight launched", "fp-r fp-wide")]
        extra = len(years) - ROWS["years"]
        return block(f"{best['year']} was its busiest year, with {num(best['launched'])} up" if len(years) > 1 else "Year by year",
                     table("fp-years", head, rows),
                     more_button("fp-years", f"Show {extra} earlier {'year' if extra == 1 else 'years'}") if extra > 0 else "",
                     fine(f"{self.year} runs to {day(self.today)}."))

    def same_age(self):
        mine = self.r["launched_by_month_since_first_full_launch"]
        lead = next((p for p in self.peers if p["fleet_name"] == "Starlink"), None)
        if len(mine) < 4 or not lead:
            return ""
        theirs = lead["launched_by_month_since_first_full_launch"]
        if self.f.name == "Starlink":
            heading = f"Starlink had launched {num(theirs[24])} two years in" if len(theirs) > 24 else "How it started"
        else:
            m = min(len(mine), len(theirs)) - 1
            heading = f"{m} months in, it has launched {num(mine[m])}. Starlink had launched {num(theirs[m])}"
        rows = "".join(f"<li>{esc(p['title'])}: {num(p['launched_by_month_since_first_full_launch'][-1])} after "
                       f"{len(p['launched_by_month_since_first_full_launch']) - 1} months</li>"
                       for p in self.peers if len(p["launched_by_month_since_first_full_launch"]) > 3)
        return block(heading, para("Every internet network lined up from its first launch of five or more satellites. "
                                   "The thick line is this one."),
                     f'<div class="fp-js" id="fp-same-age"></div><ul class="fp-nojs">{rows}</ul>')

    def decisions(self):
        rows = self.x.get("decisions", [])[::-1]
        if not rows:
            return ""
        yes = sum(d["outcome"].startswith("granted") for d in rows)
        no = sum(d["outcome"] == "refused" for d in rows)
        tone = {"granted": "good", "granted in part": "good", "refused": "bad", "waived": "warn"}

        def row(i, d):
            due = [x for x in d["deadlines"] if x["date"] > self.today and len(x["text"]) < 30]
            limits = (" <small>Deadlines: " + ", ".join(f"{esc(x['text'].replace(', unchanged', ''))} by {day(x['date'])}" for x in due)
                      + ".</small>") if due else ""
            new = fcc.in_force(d["url"])
            limits += f" <small>Reissued {day(new[2])} as {link(new[1], notice_name(new[0]))}, in place of {esc(notice_name(new[3]))}.</small>" if new else ""
            return (f'<li{" class=fp-x" if i >= ROWS["decisions"] else ""}><span class="fp-fine">{day(d["date"])}</span>'
                    f'<b class="fp-{tone.get(d["outcome"], "quiet")}">{OUTCOMES.get(d["outcome"], esc(d["outcome"]))}</b>'
                    f'<p>{esc(d["text"])}{limits}</p><span class="fp-fine">{esc(d["regulator"])} {self.cite(d)}</span></li>')
        heading = ("One regulator decision" if len(rows) == 1 else f"{len(rows)} regulator decisions") + (
            f": {pl(yes, 'approval')} and {'one refusal' if no == 1 else f'{no} refusals'}" if no else "")
        extra = len(rows) - ROWS["decisions"]
        return block(heading, f'<p class="fp-p" id="fp-decisions-by">{decisions_lead(rows)}</p>', f'<ul class="fp-decisions" id="fp-decisions">{"".join(row(i, d) for i, d in enumerate(rows))}</ul>',
                     more_button("fp-decisions", f"Show {extra} earlier") if extra > 0 else "",
                     fine("These rest on state media or company statements. We couldn’t open the regulators’ own documents.")
                     if self.f.name in ("Qianfan", "Hulianwang Digui", "Byuro 1440") else "")

    # ---- above you --------------------------------------------------------------------------------------------
    def passes_link(self):
        """The Passes tool with this fleet picked: by group, or by number for an operator (Passes has no operator filter,
        and a link names at most 20). The place is never put in an address, so Passes asks for it."""
        from urllib.parse import quote
        if self.f.kind in ("constellation", "system"):
            return f"/passes?which=filter&{self.f.kind}={quote(self.f.name)}", f"Find {self.s} passes over your place"
        ids = self.r["satellites"]["satcat_id"]
        words = (f"Find {self.s} passes over your place" if len(ids) <= MAX_PASSES_LINK
                 else f"Find passes of {self.s}’s {MAX_PASSES_LINK} newest over your place")
        return "/passes?sat=" + ",".join(map(str, ids[-MAX_PASSES_LINK:])), words

    def above(self):
        r, london = self.r, self.r["coverage_cities"][0]
        href, words = self.passes_link()
        places = "".join(f'<option value="{i}">{esc(c["city"])}</option>' for i, c in enumerate(r["coverage_cities"]))
        usual = ("They stay over another part of the world, so they never rise over London." if not london["mean_in_view"]
                 else f"On average <b>{trim(london['mean_in_view'])}</b> are at least {r['elevation_deg']}° up over London.")
        hint = "Each dot is one, and hardly moves." if self.high else "Each dot is one, moving as you watch."
        out = (f'<div class="fp-two"><div><h2 id="fp-sky-title">{esc(self.t)} satellites above you</h2><p class="fp-p" id="fp-sky-words">{usual}</p>'
               f'<p><a class="fp-go" id="fleet-passes" href="{esc(href)}">{esc(words)}</a></p>'
               f'<div class="fp-place fp-js"><select id="fp-place" aria-label="Choose a place">{places}</select>'
               '<button type="button" class="fp-link" id="fp-here">Use my location</button></div>'
               '<label class="fp-slider fp-js"><span id="fp-time">Now</span><input type="range" id="fp-ahead" min="0" max="720" step="5" '
               'value="0" aria-label="Look ahead, up to 12 hours"></label></div>'
               f'<figure class="fp-js">{drawing("fp-sky", "The sky from the chosen place")}<figcaption>The whole sky from flat ground, unrolled: '
               f'the horizon along the bottom, straight up at the top. {hint}</figcaption></figure></div>')
        if self.service == "internet":
            out += '<section class="fp-block fp-js" id="fp-networks" aria-live="polite"></section>'
        if r["night_sky"]:
            out += self.night() + self.trains()
        return out + self.bright()

    def night(self):
        """How many catch the sunlight after dark, tonight and in late June. London here; the script changes the city."""
        return (f'<section class="fp-block" id="fp-night"><h3>{esc(self.t)} in the night sky</h3>'
                + para(f"{esc(self.night_words('London'))}") + "</section>")

    def night_words(self, city):
        n = self.r["night_sky"][city]
        best = {k: max((h for h in n[k] if h["sunlit"] is not None), key=lambda h: h["sunlit"], default=None) for k in n}

        def words(h):
            if not h or not h["sunlit"]:
                return "none is lit while it’s dark"
            clock = f"{int(h['local_hour']):02d}:{'30' if h['local_hour'] % 1 else '00'}"
            seen = f"{num(h['bright'])} bright enough to see" if h["bright"] else "none bright enough to see by eye"
            return f"most are lit at {clock}, {num(h['sunlit'])} of them, {seen}"
        return f"Over {city} tonight, {words(best['tonight'])}. In late June, {words(best['late_june'])}."

    def trains(self):
        lines = self.r["trains"]
        if not lines:
            return ""
        near = [t for t in lines if t["length_km"] <= 1500]
        rows = []
        for t in lines[:6 if near else 3]:
            ok = t["length_km"] <= 1500
            passes = t["passes"].get("London", [])
            rows.append(f'<li data-train="{t["launch_date"]}"><span><b>{day(t["launch_date"])}</b><small>{num(t["in_line"])} of {num(t["working"])} '
                        f'in one line, {num(t["height_km"])} km up</small></span><span class="fp-train fp-js{" is-close" if ok else ""}"></span>'
                        f'<span class="fp-fine">{"<b>Looks like a train.</b>" if ok else "Too spread out to look like one."} '
                        f'{num(round(t["length_km"], -2))} km long.</span><div class="fp-train-passes">{self.train_passes(passes, "London")}</div></li>')
        now = (f"<b>{len(near)}</b> {'is' if len(near) == 1 else 'are'} still close enough together now." if near
               else "None is close enough together right now.")
        return block(f"{esc(self.t)} trains: satellites you may see in a line", para(
            "Satellites launched together start out one behind another. For the first days they can cross the sky as a moving string of "
            f"lights, which people call a <b>train</b>. Over a few weeks they spread out and climb, and the string breaks up. {now}"),
            f'<ul class="fp-trains" id="fp-trains">{"".join(rows)}</ul>')

    @staticmethod
    def train_passes(passes, city):
        if not passes:
            return f'<p class="fp-fine">No sunlit pass over {esc(city)} in the next seven nights.</p>'
        rows = "".join(f'<li><b>{day(p["start_local"][:10])}, {p["start_local"][11:16]}</b>, {compass(p["from_azimuth_deg"])} to '
                       f'{compass(p["to_azimuth_deg"])}, up to {p["highest_deg"]}° high.'
                       + (f' {brightness(p["magnitude"]).capitalize()}.' if p["magnitude"] is not None else "") + "</li>" for p in passes)
        return f"<details><summary>{pl(len(passes), 'pass', 'passes')} over {esc(city)} this week</summary><ul>{rows}</ul></details>"

    def bright(self):
        m = self.r["magnitude_overhead"]
        if not m:
            return ""
        limit = facts()["night_sky"]
        rule = f" {esc(limit['text'])} {self.cite(limit)}" if limit and self.service == "internet" else ""
        return block("Bright enough to mark the night sky" if m["typical"] < 6 else "Mostly invisible to the eye, not to telescopes",
                     para(f"Straight overhead, a typical one is about magnitude <b>{m['typical']}</b> and the brightest <b>{m['brightest']}</b>. "
                          f"Lower numbers are brighter, and most people can see down to about 6.{rule}"),
                     fine("Our estimate from each satellite’s size and height."))

    # ---- orbits -----------------------------------------------------------------------------------------------
    def shown_layers(self):
        many = [s for s in self.r["layers"] if s["satellites"] > 1]
        return (many or self.r["layers"])[:6]

    def counted(self, layer):
        """The layer's planes where they could be counted, thin ones included; None where they run together."""
        near = 500 if not self.low else 20
        got = next((g for g in self.r["plane_groups"] if g["planes"] and abs(g["inclination_deg"] - layer["inclination_deg"]) < 2
                    and abs(g["height_km"] - layer["height_km"]) < near), None)
        if got and self.full_planes(got):   # single satellites on tracks of their own are no planes
            return {"planes": got["planes"], "width": 5 if not self.low else 1.5}
        return self.by_gaps(layer) if self.medium and not self.high else None

    def in_layer(self, layer):
        """The satellites (as rows of the record's columns) the pictures count in a layer."""
        s, near, lean = self.r["satellites"], 13 if self.low else 260, 1.3 if self.low else 6
        return [i for i, h in enumerate(s["height_km"]) if abs(h - layer["height_km"]) <= near
                and abs(s["inclination_deg"][i] - layer["inclination_deg"]) <= lean
                and (layer["state"] != "in_layer" or s["state"][i] == "in_layer")]

    def by_gaps(self, layer):
        """The planes of a high fleet such as GPS, whose tracks drift some degrees apart: groups with more than 18° of
        empty sky between them. None unless there are 2 to 8, each under 32° wide."""
        at = sorted(self.r["satellites"]["node_deg"][i] for i in self.in_layer(layer))
        n = len(at)
        ends = [i for i in range(n) if (at[(i + 1) % n] - at[i]) % 360 > 18]
        if n < 6 or not 1 < len(ends) < 9:
            return None
        planes, widest = [], 0
        for j, end in enumerate(ends):
            start = (ends[j - 1] + 1) % n
            wide = (at[end] - at[start]) % 360
            widest = max(widest, wide)
            planes.append({"node_deg": round((at[start] + wide / 2) % 360, 1), "satellites": (end - start) % n + 1})
        return {"planes": planes, "width": widest / 2 + 1} if widest < 32 else None

    def lead_layer(self):
        """The layer the pictures open on: the first of size whose planes can be counted, else the largest."""
        rows = self.shown_layers()
        return next((s for s in rows if s["satellites"] >= .2 * self.r["working_with_public_orbit"] and s["state"] == "in_layer"
                     and self.counted(s)), rows[0] if rows else None)

    def built(self):
        r, n_ = self.r, self.r["working_with_public_orbit"]
        big = [s for s in r["layers"] if s["satellites"] >= .02 * n_ and s["state"] == "in_layer"] or r["layers"][:1]
        if self.high:
            return ("It hangs over one spot on the equator" if n_ == 1 else "They stay over one part of the world"
                    if any(s["inclination_deg"] > 20 for s in r["layers"]) else "They hang still over the equator")
        tens = lambda v: num(round(v, -1))
        if r["median_height_km"] > 15000 or not big:
            return f"{'Most' if len(big) > 1 else 'They'} fly about {num(round(r['median_height_km'], -3))} km up, on a few shared tracks"
        low, high = min(s["height_km"] for s in big), max(s["height_km"] for s in big)
        lean = [s["inclination_deg"] for s in big]
        if len(big) == 1 or high - low < 30 and max(lean) - min(lean) < 3:
            return f"They fly in one layer, about {tens(r['median_height_km'])} km up"
        return f"They fly in {len(big)} layers, {tens(low)} to {tens(high)} km up"

    def orbits(self):
        r, n_ = self.r, self.r["working_with_public_orbit"]
        if self.high:
            lead = ("At about 35,790 km a satellite takes a day to go round, the same as the Earth turns. So it stays above the same "
                    "place, and a dish on the ground never has to move.")
            return (f'<div class="fp-two"><div><h2>{self.built()}</h2>{para(lead)}</div><figure class="fp-js">'
                    f'{drawing("fp-hang", "Map of where each satellite hangs")}<figcaption>Each dot is a working satellite, over the place it '
                    'hangs above. Those that swing north and south are caught mid-swing.</figcaption></figure></div>' + self.planned() + self.models())
        layers = self.shown_layers()
        lowered = sum(s["satellites"] for s in r["layers"] if s["state"] == "lowered")
        state = {"waiting": ". New arrivals wait here before climbing", "lowered": ". Older ones, lowered", "in_layer": ""}
        first = layers.index(self.lead_layer()) if layers else 0
        choose = "".join(f'<button type="button" data-layer="{i}" aria-pressed="{"true" if i == first else "false"}"><b>{num(s["height_km"])} km up</b>'
                         f'<span>{pl(s["satellites"], "satellite")}</span><small>Tilted {round(s["inclination_deg"])}°{state[s["state"]]}</small></button>'
                         for i, s in enumerate(layers))
        in_place, off = r["satellites_by_state"]["in_layer"], n_ - r["satellites_by_state"]["in_layer"]
        climbing = r["satellites_by_state"]["climbing"]
        spread = ""
        if n_ > 5 and not (len(layers) < 2 and off <= max(2, .08 * n_)):
            spread = block(f"{num(in_place)} are in place, and {num(off)} aren’t" if off > .1 * n_
                           else f"Nearly all of them sit in {'these layers' if len(layers) > 1 else 'one layer'}",
                           para("The shaded bands are the layers. Each dot is a satellite at its real height today."),
                           drawing("fp-heights", "Every working satellite by height, with the layers shaded"),
                           fine((f"Gold: new this half-year, still climbing ({num(climbing)}). " if climbing else "")
                                + "Left to right only spreads them out by the direction each orbit faces."))
        return (f'<h2>{self.built()}</h2>' + para(f"Each satellite takes about <b>{period(r['median_period_minutes'])}</b> to go round."
                                                 + (" Choose a layer to see its shape." if len(layers) > 1 else "")
                                                 + (f" Another <b>{num(lowered)}</b> older ones have been lowered, and sit well below the rest." if lowered else ""))
                + (fine(f"This counts the {num(n_)} that the orbit catalogue lists as working. The {num(r['working'])} at the top is from "
                        "GCAT, a separate catalogue, and the two don’t always agree.") if n_ > r["working"] else "")
                + f'<div class="fp-two fp-layers"><div class="fp-pick" id="fp-layers">{choose}</div><figure class="fp-js">'
                f'{drawing("fp-layer", "The Earth with the tracks of the chosen layer, drawn to scale")}</figure></div>'
                f'<dl class="fp-words" id="fp-layer-words">{self.layer_words(self.lead_layer()) if layers else ""}</dl>'
                + self.planes() + spread + self.planned() + self.heights() + self.models() + self.moved())

    def layer_words(self, s):
        """What a layer, a tilt and a plane are, with this layer's figures (the script rewrites them for another layer)."""
        lean, r = s["inclination_deg"], round(reach(s["inclination_deg"]))
        tilt = "The angle between the track and the equator. " + (
            f"At <b>{round(lean)}°</b> it runs almost north to south, so it passes near both poles." if reach(lean) >= 80
            else "Here it’s nearly nothing, so they stay above the equator." if lean < 3
            else f"At <b>{round(lean)}°</b> they turn back at {r}° north and south, so the dark parts of the globe never have one overhead.")
        got = self.counted(s)
        if got:
            full = self.full_planes(got)
            sizes = sorted(p["satellites"] for p in full)
            thin = len(got["planes"]) - len(full)
            plane = (("Counting the neighbouring layer, there are" if sum(sizes) > 1.1 * s["satellites"] else "This layer has")
                     + f" <b>{len(full)}</b>, with {sizes[0] if sizes[0] == sizes[-1] else f'{sizes[0]} to {sizes[-1]}'} in each"
                     + (f", and {pl(thin, 'thinner one')}" if thin else "") + ". As the Earth turns, the next one comes over.")
        else:
            plane = ("With so few here, each satellite has its own." if s["satellites"] < 3
                     else "Here the tracks run into one another, so any count of planes would be a guess.")
        rows = (("Layer", f"A height where many gather. This one is <b>{num(s['height_km'])} km</b> up and holds <b>{num(s['satellites'])}</b>. "
                          "The picture is to scale."), ("Tilt", tilt),
                ("Plane", "One shared track, with satellites following each other round it. " + plane))
        return "".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in rows)

    @staticmethod
    def full_planes(group):
        """The planes with at least a third of the middle one's satellites; the rest are strays and new arrivals."""
        sizes = sorted(p["satellites"] for p in group["planes"])
        return [p for p in group["planes"] if p["satellites"] >= sizes[len(sizes) // 2] / 3 and (p["satellites"] > 1 or len(sizes) < 3)]

    def planes(self):
        """What a plane is, in three steps, only where this fleet's can be counted."""
        s = self.lead_layer()
        got = s and self.counted(s)
        full = self.full_planes(got) if got else []
        if len(full) < 2:
            return ""
        lean, count = round(s["inclination_deg"]), len(full)
        at = sorted(p["node_deg"] for p in full)
        gaps = sorted((b - a) % 360 for a, b in zip(at, at[1:] + at[:1]))
        steps = ((f"1. Tilt one track by {lean}°", "The satellites on it follow each other round."),
                 ("2. Turn it round the Earth", f"The next plane has the same tilt and crosses the equator about "
                                                f"{round(gaps[len(gaps) // 2])}° further round."),
                 ("3. Repeat", f"{count} planes hold {num(sum(p['satellites'] for p in full))} satellites between them. As the Earth turns, "
                               "one after another comes over."))
        return block(f"{count} planes: one tilt, turned round the Earth",
                     para(f"They look as if they lean different ways, but every track has the same {lean}° tilt. Each one is only turned further round."),
                     '<div class="fp-steps" id="fp-planes">' + "".join(
                         f'<div>{drawing(f"fp-plane-{i}", head)}<b>{head}</b><p>{words}</p></div>' for i, (head, words) in enumerate(steps, 1)) + "</div>",
                     ident="fleet-planes")

    def planned_rows(self):
        """The approved or designed layers that still stand and give a height; [] where the page doesn't compare them."""
        skip = ("superseded", "D2D", "Replacement", "Third", "As built")
        rows = [a for a in self.x.get("approved_layers", []) if not any(w in (a.get("generation") or "") for w in skip)
                and a["height_km"] is not None]
        return [] if self.medium and self.service != "navigation" else rows

    def planned_tilts(self):
        """The planned layers by tilt, each with the satellites that fly at it today and the heights where they gather.
        A satellite belongs to the nearest planned tilt within `within_deg` (fleet_profile.js places them the same way)."""
        groups = []
        for a in self.planned_rows():
            if a["inclination_deg"] is None or isinstance(a["height_km"], str):
                continue
            of = [float(v) for v in str(a["inclination_deg"]).split(" or ")]
            g = next((g for g in groups if len(g["tilts"]) == len(of) and abs(g["tilts"][0] - of[0]) < 1.7
                      and (len(of) == 1 or g["tilts"] == of)), None)
            if not g:
                g = {"name": " or ".join(str(round(v)) for v in of) + "°", "tilts": of, "heights_km": [], "planned": 0, "unnumbered": False}
                groups.append(g)
            elif len(of) == 1 and of[0] not in g["tilts"]:
                g["all"] = sorted({*g.get("all", g["tilts"]), of[0]})
            g["heights_km"] = sorted({*g["heights_km"], a["height_km"]}, reverse=True)
            g["planned"] += a["satellites"] or 0
            g["unnumbered"] |= not a["satellites"]
        for g in groups:
            g["tilts"] = g.pop("all", g["tilts"])
        groups.sort(key=lambda g: g["tilts"][0])
        within, joined = (4, 300) if self.medium else (1.6, 10)     # degrees from the tilt; km between neighbouring heights
        held, sats = [[] for _ in groups], self.r["satellites"]
        for lean, height in zip(sats["inclination_deg"], sats["height_km"], strict=True):
            gap, i = min(((min(abs(lean - v) for v in g["tilts"]), i) for i, g in enumerate(groups)), default=(99, 0))
            if gap < within:
                held[i].append(height)
        for g, heights in zip(groups, held, strict=True):
            steps = Counter(round(h / joined) for h in heights)
            runs = []
            for k in sorted(k for k, n in steps.items() if n >= max(2, .05 * len(heights))):
                if runs and k - runs[-1][-1] <= 1:
                    runs[-1].append(k)
                else:
                    runs.append([k])
            at = [sorted(h for h in heights if run[0] <= round(h / joined) <= run[-1]) for run in runs]
            g["flying"] = len(heights)
            g["gathered"] = [{"height_km": h[len(h) // 2], "satellites": len(h)} for h in sorted(at, key=len, reverse=True)[:3]]
        return {"tilts": groups, "within_deg": within, "stretch": 1 if self.medium else 5,
                "near_km": 250 if self.medium else 8, "design": self.service == "navigation"}

    def planned_heading(self, plan):
        """What the picture shows, worked out from the figures behind it."""
        groups = plan["tilts"]
        kept = sum(c["satellites"] for g in groups for c in g["gathered"]
                   if any(abs(c["height_km"] - h) <= plan["near_km"] for h in g["heights_km"]))
        flying, empty = sum(g["flying"] for g in groups), sum(not g["flying"] for g in groups)
        rows = self.planned_rows()
        first = [a["height_km"] for a in rows if a.get("generation") == rows[0].get("generation")]
        lower = sum(h < min(first) - 20 for h in self.r["satellites"]["height_km"])
        if not plan["design"] and lower > .5 * len(self.r["satellites"]["height_km"]):
            span = f"{num(min(first))} to {num(max(first))}" if max(first) > min(first) else num(first[0])
            return f"It was first approved to fly {span} km up. Most now fly lower"
        if empty:
            return (f"{'One' if empty == 1 else num(empty)} of its {len(groups)} {'planned' if plan['design'] else 'approved'} tilts "
                    f"{'has' if empty == 1 else 'have'} no satellites yet")
        if kept > .5 * flying:
            return "It flies where its design says" if plan["design"] else "It flies where it said it would"
        return "Where it planned to fly, and where it flies now"

    def planned_globe(self, plan):
        """The picked tilt round the Earth: where satellites fly now against the heights planned."""
        groups, word = plan["tilts"], "planned" if plan["design"] else "approved"
        first = max(range(len(groups)), key=lambda i: groups[i]["flying"])

        def count(g):
            if not g["flying"]:
                return "none yet"
            if not g["planned"] or g["unnumbered"]:
                return f"{num(g['flying'])} flying"
            return (f"{num(g['flying'])} flying, {num(g['planned'])} {word}" if g["flying"] > g["planned"]
                    else f"{num(g['flying'])} of {num(g['planned'])}")
        tabs = "" if len(groups) < 2 else ('<div class="fp-tilts fp-js" id="fp-tilts" role="group" aria-label="Tilt">' + "".join(
            f'<button type="button" data-tilt="{i}" aria-pressed="{"true" if i == first else "false"}"><b>{g["name"]}</b><span>{count(g)}</span></button>'
            for i, g in enumerate(groups)) + "</div>")
        scale = f"Heights are stretched {plan['stretch']} times so the layers can be told apart." if plan["stretch"] > 1 else "Drawn to scale."
        return (tabs + f'<div class="fp-js">{drawing("fp-planned-globe", f"Satellites at a tilt of {groups[first]["name"]} round the Earth, with the heights they fly at and the heights {word}")}'
                + fine(f"Blue: where satellites fly now. Dashed gold: {'the planned height' if plan['design'] else 'a height it has approval for'}. {scale}") + "</div>")

    def planned(self):
        """The heights and tilts it planned, against today's orbits."""
        rows = self.planned_rows()
        if not rows:
            return ""
        plan = self.planned_tilts()
        globe = self.planned_globe(plan) if plan["tilts"] else ""
        tilts = {a["inclination_deg"] for a in rows}
        design = self.service == "navigation"
        if len(tilts) == 1 and isinstance(rows[0]["inclination_deg"], (int, float)):
            a = rows[0]
            near = plan["tilts"][0]["flying"]
            total = sum(x["satellites"] or 0 for x in rows)
            heights = " and ".join(dict.fromkeys(num(x["height_km"]) for x in rows))
            more = a.get("more_sources", [])          # a source that backs one figure stands beside that figure
            by = lambda field: "".join(self.cite(m) for m in more if m.get("for_field") == field)
            rest = self.cite(a) + "".join(self.cite(m) for m in more if m.get("for_field") not in ("satellites", "inclination_deg"))
            return block(self.planned_heading(plan), globe,
                         para((f"It calls for <b>{num(total)}</b> satellites {by('satellites')} about {heights} km up {rest}, tilted "
                               f"{trim(a['inclination_deg'])}° {by('inclination_deg')}. " if total
                               else f"It gives a tilt of {trim(a['inclination_deg'])}°. {rest}{by('satellites')}{by('inclination_deg')} ")
                              + f"<b>{num(near)}</b> fly at that tilt today."), ident="fleet-planned")
        named = Counter()
        for a in rows:
            named[(str(a["inclination_deg"]) if a["inclination_deg"] is not None else "", a["height_km"])] += a["satellites"] or 0
        by_doc = list({a["url"]: a for a in rows}.values())
        body = [f'<tr>{cell(f"<b>{esc(t)}°</b>" if t else "Not given")}{cell(f"{h if isinstance(h, str) else num(h)} km", "fp-r")}{cell(num(c) if c else "not given", "fp-r")}</tr>'
                for (t, h), c in named.items()]
        figures = table("fp-planned", [("Tilt", ""), ("Height", "fp-r"), ("Satellites", "fp-r")], body, "fp-narrow")
        named_by = para(f"The heights and tilts its {'design' if design else 'licence or filing'} names. " + "".join(self.cite(a) for a in by_doc[:4]))
        if not globe:
            return block("Where it plans to fly", named_by, figures, ident="fleet-planned")
        return block(self.planned_heading(plan), globe, named_by,
                     f'<details class="fp-figures"><summary>See every height as a table</summary>{figures}</details>', ident="fleet-planned")

    def heights(self):
        past = self.r["height_history"]
        if len(past) < 6:
            return ""
        then = next((h for h in past if h["date"] >= f"{self.year - 2}-12"), past[0])
        moved = past[-1]["middle_km"] - then["middle_km"]
        limit = 100 if self.medium else 12
        big = abs(moved) >= limit
        # how far back every height has stayed this close to today's
        steady = past[-1]
        for h in reversed(past):
            if abs(h["middle_km"] - past[-1]["middle_km"]) >= limit:
                break
            steady = h
        since = f"since {'at least ' if steady is past[0] else ''}{day(steady['date'][:7])}"
        return block(f"The fleet flies {num(abs(moved))} km {'lower' if moved < 0 else 'higher'} than in {day(then['date'][:7])}" if big
                     else f"It has kept to about the same height {since}",
                     para(f"The line is the middle satellite. The band holds eight in ten. {self.past_orbits()}"),
                     '<div class="fp-js" id="fp-height-history"></div>')

    def models(self):
        names = self.x.get("bus_names") or {}
        count = Counter()
        for b in self.r["buses"]:
            count[names.get(b["bus"]) or (b["bus"].replace("?", " (likely)") if b["bus"] else "Not recorded yet")] += b["satellites"]
        rows = count.most_common()
        if self.r["working_with_public_orbit"] < 6 or len(rows) < 2 or self.f.name == "Kuiper" or self.service == "rescue":
            return ""
        total = sum(count.values())
        top = next(k for k, _ in rows if k != "Not recorded yet")
        return block(f"{'Most are' if count[top] > total / 2 else 'The commonest model is'} {esc(top)}",
                     '<div class="fp-mix" aria-hidden="true">' + "".join(f'<i class="fp-mix-{i}" style="width:{100 * v / total:.2f}%"></i>' for i, (_, v) in enumerate(rows))
                     + '</div><ul class="fp-key">' + "".join(f'<li><i class="fp-mix-{i}"></i>{esc(k)} <b>{num(v)}</b></li>' for i, (k, v) in enumerate(rows)) + "</ul>")

    def moved(self):
        rows = self.r["moved"]
        if not rows:
            return ""
        month = self.r["month_ago_date"]
        ago = day(month) if month else "a month ago"
        order = sorted(rows, key=lambda m: (m["change_km"], m["satcat_id"]))[:ROWS["moved"]]
        body = "".join(self.moved_row(m) for m in order)
        head = [("Satellite", ""), ("1 January", "fp-r fp-wide"), (ago, "fp-r fp-wide"), ("Now", "fp-r"), ("Change", "fp-r"), ("Launched", "fp-r fp-wide")]
        return block(f"{'One satellite has' if len(rows) == 1 else num(len(rows)) + ' satellites have'} moved 20 km or more",
                     para(f"Since 1 January, or since {ago} for those launched this year. Climbing usually means a new arrival. Dropping means "
                          f"an old one leaving, or a layer being lowered. {self.past_orbits()}"),
                     '<div class="fp-place fp-js"><select id="fp-moved-sort" aria-label="Sort by"><option value="down">Dropped furthest first</option>'
                     '<option value="up">Climbed furthest first</option><option value="low">Lowest now first</option><option value="new">Newest first</option>'
                     '</select><input id="fp-moved-find" type="search" placeholder="Find by name or number" aria-label="Find a satellite"></div>',
                     table("fp-moved", head, [body]), '<button type="button" class="fp-link fp-js" id="fp-moved-more" hidden></button>')

    @staticmethod
    def moved_row(m):
        km = lambda v: "—" if v is None else f"{num(v)} km"
        idle = "" if m["working"] else " <small>not working</small>"
        return (f'<tr><td><a href="/satellite/{m["satcat_id"]}">{esc(m["object_name"] or str(m["satcat_id"]))}</a>{idle}</td>'
                + cell(km(m["height_km_1_january"]), "fp-r fp-wide") + cell(km(m["height_km_month_ago"]), "fp-r fp-wide") + cell(km(m["height_km"]), "fp-r")
                + cell(f"{signed(m['change_km'])} km", f"fp-r fp-{'warn' if m['change_km'] < 0 else 'up'}") + cell(str(m["launch_year"] or ""), "fp-r fp-wide") + "</tr>")

    # ---- coverage ---------------------------------------------------------------------------------------------
    def coverage(self):
        r, cities = self.r, self.r["coverage_cities"]
        london, up = cities[0], cities[0]["in_view_percent_of_day"]
        six = [c for c in cities if c["city"] in ("London", "New York", "Nairobi", "Singapore", "Sydney", "Tromsø")]
        best, worst = max(six, key=lambda c: c["mean_in_view"]), min(six, key=lambda c: c["mean_in_view"])
        watching = self.service in ("earth", "weather")
        if self.high:
            heading = "Where it can be seen from" if r["working_with_public_orbit"] == 1 else "Where they can be seen from"
            words = f"Brighter means more of them are at least {r['elevation_deg']}° above the horizon. The view hardly changes through the day."
        elif watching:
            heading = f"Over London for {percent_of_day(up)}% of the day"
            words = (f"They sweep over the whole planet, and pass most often near the poles. London waits up to <b>{hours(london['longest_gap_minutes'])}</b> "
                     "between visits. A visit isn’t always a picture: that depends on where the camera points.")
        else:
            heading = ("Out of reach from London" if not up else f"London always has one {self.reach_word}" if up >= 99.9
                       else f"London has one {self.reach_word} {percent_of_day(up)}% of the day")
            if self.service == "navigation":
                other = worst if best["city"] == "London" else best
                words = (f"A phone needs <b>four</b> in view to work out where it is, and more makes it surer. On average London has "
                         f"<b>{num(london['mean_in_view'])}</b> and {other['city']} has <b>{num(other['mean_in_view'])}</b>.")
            else:
                words = (f"On average <b>{trim(london['mean_in_view'])}</b> are high enough over London at any moment"
                         + (f", and <b>{trim(best['mean_in_view'])}</b> over {best['city']}" if best["city"] != "London" else "") + ". "
                         + (f"<b>{worst['city']}</b> has none at all." if not worst["mean_in_view"]
                            else f"{worst['city']} has fewest, with {trim(worst['mean_in_view'])}."))
        accuracy = "".join(para(f"{esc(a['text'])} {self.cite(a)}") for a in self.x.get("accuracy", [])[:2])
        fix = (switch("fp-map-of", "What the map shows", (("count", "How many in view"), ("fix", "How good a fix")), "count")
               if r["position_spread"] else "")
        return (f'<div class="fp-two"><div><h2>{heading}</h2>{para(words)}'
                + (block("How accurate is it?", accuracy) if accuracy else "")
                + f'</div><figure class="fp-js">{fix}{drawing("fp-map", "World map shaded by how many are in view")}'
                '<figcaption id="fp-map-words"></figcaption></figure></div>' + self.finished() + self.filled_in() + self.cities())

    def finished(self):
        """Today's coverage against the finished design, laid out evenly."""
        full = self.r["finished_network"]
        if not full:
            return ""
        source = "".join(self.cite(d) for d in list({d["url"]: d for d in self.x.get("finished_design", [])}.values()))
        now = self.r["coverage_history"][-1]["mean_in_view"]
        inhabited = [i for i in range(7, 23) if now[i] > .5]
        if full["satellites"] > self.r["working_with_public_orbit"] and inhabited:
            times = sum(full["mean_in_view"][i] for i in inhabited) / sum(now[i] for i in inhabited)
            heading, words = (f"Finished, it would have about {round(times)} times as many in view",
                              "Solid is today. Dashed is the network complete, laid out as its licence describes.")
        else:
            heading, words = ("Today’s fleet beats the minimum design",
                              f"Solid is today’s {num(self.r['working_with_public_orbit'])}. Dashed is the {num(full['satellites'])} the design needs, evenly spaced.")
        return block(heading, para(f"{words} {source}"), '<div class="fp-js" id="fp-finished"></div>',
                     fine(f"Average number at least {self.r['elevation_deg']}° above the horizon. The finished network is our own model."))

    def filled_in(self):
        rows = self.r["coverage_history"]
        if len(rows) < 4:
            return ""
        london = lambda h: min(h["in_view_percent_of_day"][23], h["in_view_percent_of_day"][24])
        least = min(v for h in rows for v in h["in_view_percent_of_day"])
        always = least >= 90                 # five full maps would all look the same: how many are up is what changed
        since = None
        if london(rows[-1]) >= 98:
            since = rows[max((i for i, h in enumerate(rows) if london(h) < 98), default=-1) + 1]
        heading = (f"Every place has had one in view {'all day' if least >= 98 else 'nearly all day'} since at least {rows[0]['date'][:4]}" if always
                   else "London has been covered all day for as long as our records go" if since is rows[0]
                   else f"London has had one {self.reach_word} all day since {day(since['date'][:7])}" if since
                   else f"How coverage has filled in since {rows[0]['date'][:4]}")
        words = ("What has changed is how many are up at once. More means a better fix when buildings or hills block part of the sky." if always
                 else f"The same map at five dates. Brighter means one is {self.reach_word} for more of the day, and black means never.")
        return block(heading, para(f"{words} {self.past_orbits()}"), f'<div class="fp-js" id="fp-filled" data-always="{int(always)}"></div>')

    def cities(self):
        before = {c["city"]: c for c in self.r["coverage_cities_month_ago"] or []}
        since = f"Since {day(self.r['month_ago_date'])}" if before else ""
        order = sorted(self.r["coverage_cities"], key=lambda c: CITIES_FIRST.index(c["city"]) if c["city"] in CITIES_FIRST else 99)
        rows = []
        for i, c in enumerate(order):
            gap = c["longest_gap_minutes"]
            change = round(c["mean_in_view"] - before[c["city"]]["mean_in_view"], 1) if before else 0
            rows.append(f'<tr{" class=fp-x" if i >= len(CITIES_FIRST) else ""}>' + cell(f"<b>{esc(c['city'])}</b>") + cell(percent_of_day(c["in_view_percent_of_day"]) + "%", "fp-r")
                        + cell("none" if not gap else "all day" if gap >= 1440 else hours(gap), "fp-r") + cell(trim(c["mean_in_view"]), "fp-r")
                        + (cell("no change" if not change else f"{'+' if change > 0 else '−'}{abs(change)}", "fp-r fp-wide") if before else "") + "</tr>")
        head = [("Place", ""), (f"Part of the day with one {self.reach_word}", "fp-r"), ("Longest gap", "fp-r"), ("Usually in view", "fp-r")]
        return block("City by city", table("fp-cities", head + ([(since, "fp-r fp-wide")] if before else []), rows),
                     more_button("fp-cities", f"Show {len(order) - len(CITIES_FIRST)} more cities"))

    # ---- launches ---------------------------------------------------------------------------------------------
    def launches(self):
        rows = self.r["launches"]
        if not rows:
            return f"<h2>No launches on record</h2>{para('GCAT lists no launch for this fleet yet.')}"
        bad = [q for q in rows if q["outcome"] != "reached_orbit"]
        lost = sum(q["carried"] for q in bad if q["outcome"] == "failed")
        year, most = Counter(q["launch_date"][:4] for q in rows).most_common(1)[0]
        carried = sum(q["carried"] for q in rows)
        # a clean record is claimed only with launch records, and never for a payload hosted on others' satellites
        known = self.r["has_gcat_records"] and not self.f.hosted
        span = f"One launch, in {rows[0]['launch_date'][:4]}" if len(rows) == 1 else f"{pl(len(rows), 'launch', 'launches')}, from {rows[-1]['launch_date'][:4]} to {rows[0]['launch_date'][:4]}"
        if most >= 12:
            gap = round(366 / most)
            heading = f"At its busiest it launched every {'day' if gap < 2 else f'{gap} days'}"
            lead = f"That was {year}, with <b>{most}</b> launches. "
        else:
            heading, lead = (f"{pl(len(rows), 'launch', 'launches')}, and {'one' if len(bad) == 1 else len(bad)} went wrong" if bad
                             else f"{num(len(rows))} launches without a failure" if known and len(rows) > 1 else span), ""
        if most >= 12 and known:
            lead += (f"Of all <b>{num(len(rows))}</b> so far, {'only one has' if len(bad) == 1 else f'<b>{len(bad)}</b> have'} gone wrong. " if bad
                     else f"None of its <b>{num(len(rows))}</b> launches has failed. ")
        lead += f"They carried <b>{num(carried)}</b> satellites" + (f", and <b>{num(lost)}</b> {'was' if lost == 1 else 'were'} lost when a rocket failed" if lost else "") + "."
        if self.r["median_mass_kg"]:
            lead += f" A typical one weighs <b>{weight(self.r['median_mass_kg'] / 1000)}</b>."
        if self.f.name == "Globalstar":
            lead += " This counts the second generation, from 2010."
        return (f"<h2>{heading}</h2>{para(lead)}" + self.build_up(rows, bad) + self.next_up() + self.went_wrong(bad) + self.rockets(rows) + self.launch_list(rows, bad))

    def build_up(self, rows, bad):
        """Watch the fleet build: a globe that fills launch by launch, the launches in date order under it and a card for each."""
        buttons = ('<button type="button" class="fp-btn" data-go="-1"><span aria-hidden="true">←</span> Earlier</button>'
                   '<button type="button" class="fp-btn" data-go="1">Later <span aria-hidden="true">→</span></button>'
                   + ('<button type="button" class="fp-link" data-go="bad">Next failure</button>' if bad else "")
                   + '<button type="button" class="fp-link" data-go="play">Play from the start</button>')
        return (f'<section class="fp-block fp-js" id="fp-build"><h3>Watch the fleet build</h3><div class="fp-years" id="fp-build-years"></div>'
                f'<div class="fp-build"><canvas id="fp-build-globe" role="img" aria-label="The fleet as it stood after the chosen launch"></canvas>'
                f'<div><div class="fp-nav">{buttons}</div><div id="fp-build-card" aria-live="polite"></div></div></div>'
                '<div id="fp-build-line" tabindex="0" role="slider" aria-label="Launches in date order" aria-valuemin="1" '
                f'aria-valuemax="{len(rows)}" aria-valuenow="{len(rows)}"></div>'
                + fine("Gold went up on this launch, blue before it. They’re drawn where they are now, so any that have since come down aren’t shown.")
                + "</section>")

    def next_up(self):
        rows = self.r["launches_upcoming"]
        if not rows:
            return ""
        def one(u):
            craft, _, what = u["ll2_launch_name"].partition(" | ")
            p = u["ll2_net_precision"] or ""
            when = (day(u["ll2_net"][:7]) if p == "M" else f"{u['ll2_net'][:4]}, date not set" if p[:1] in ("Y", "Q", "H") else day(u["ll2_net"][:10]))
            return f"<div><b>{esc(what or craft)}</b><p>{esc(craft.replace(' Block 5', ''))}, {when}</p></div>"
        return block("Next to go", f'<div class="fp-cards">{"".join(map(one, rows))}</div>',
                     fine('Upcoming launches: Launch Library 2 (The Space Devs). <a href="/launches/upcoming">See every upcoming launch</a>'))

    def went_wrong(self, bad):
        if not bad:
            return ""
        def one(i, q):
            what = (pl(q["carried"], "satellite") + (" lost" if q["outcome"] == "failed" else ", wrong orbit but still in use" if q["working"]
                                                    else ", wrong orbit" if q["in_orbit"] else ", wrong orbit, no use"))
            cause = f"<p>{esc(q['failure_cause'])}</p>" if q["failure_cause"] else ""
            return (f'<li{" class=fp-x" if i >= ROWS["failures"] else ""}><b>{day(q["launch_date"])}</b><span>{esc(rocket(q["rocket"])) or "Rocket not recorded"}'
                    f'<small>{what}</small></span>{cause}</li>')
        extra = len(bad) - ROWS["failures"]
        causes = any(q["failure_cause"] for q in bad)
        return block("What went wrong" + (f", {len(bad)} times" if len(bad) > 1 else ""), f'<ul class="fp-wrong" id="fp-wrong">{"".join(one(i, q) for i, q in enumerate(bad))}</ul>',
                     more_button("fp-wrong", f"Show {extra} more") if extra > 0 else "", fine("Causes in the words of GCAT, Jonathan McDowell’s catalogue of launches.") if causes else "")

    def rockets(self, rows):
        by = {}
        for q in rows:
            if q["rocket"]:
                by.setdefault(rocket(q["rocket"]), []).append(q)
        order = sorted(by.items(), key=lambda kv: -len(kv[1]))
        booked = self.booked(rows)
        if len(order) < 2:
            return booked
        start, end = as_date(rows[-1]["launch_date"]).toordinal() - 30, as_date(self.today).toordinal()
        at = lambda d: f"{100 * (as_date(d).toordinal() - start) / (end - start):.2f}%"
        lines = "".join(f'<li{" class=fp-x" if i >= ROWS["rockets"] else ""}><b>{esc(k)}</b><span class="fp-ticks" aria-hidden="true">'
                        + "".join(f'<i{" class=fp-bad" if q["outcome"] != "reached_orbit" else ""} style="left:{at(q["launch_date"])}"></i>' for q in got)
                        + f'</span><span class="fp-fine">{pl(len(got), "launch", "launches")}, {pl(sum(q["carried"] for q in got), "satellite")}'
                        + (f', <span class="fp-bad-text">{wrong} went wrong</span>' if (wrong := sum(q["outcome"] != "reached_orbit" for q in got)) else "") + "</span></li>"
                        for i, (k, got) in enumerate(order))
        extra = len(order) - ROWS["rockets"]
        return booked + block(f"{esc(order[0][0])} has done nearly all the lifting" if len(order[0][1]) > .9 * len(rows) else f"It has ridden {len(order)} kinds of rocket",
                              f'<ul class="fp-rockets" id="fp-rockets">{lines}</ul>', more_button("fp-rockets", f"Show {extra} more") if extra > 0 else "",
                              fine(f"Each mark is a launch, from {day(rows[-1]['launch_date'][:7])} on the left to today."))

    def booked(self, rows):
        deals = [b for b in self.x.get("launch_bookings", []) if "Already" not in (b.get("note") or "") and not (self.f.name == "Galileo" and b["booked"] == 1)]
        if not deals:
            return ""
        since = self.x.get("bookings_counted_from") or self.today
        maker = lambda name: name.split(" ")[0].rstrip(",")
        def one(b):
            flown = [q for q in rows if q["launch_date"] >= since and q["rocket"] and maker(rocket(q["rocket"])) == maker(b["rocket"])]
            done = min(b["booked"] or 0, len(flown))
            lost = sum(q["outcome"] == "failed" for q in flown[:done])
            boxes = "".join(f'<i class="{"fp-bad" if j < lost else "is-on" if j < done else ""}"></i>' for j in range(b["booked"] or 0))
            words = f"{done} of {b['booked']} flown" + (f", {lost} failed" if lost else "") if b["booked"] else "Number not published"
            when = f". {esc(b['when'][:1].upper() + b['when'][1:])}" if b.get("when") else ""
            return f'<li><span><b>{esc(b["rocket"])}</b> {self.cite(b)}</span><span class="fp-boxes" aria-hidden="true">{boxes}</span><span class="fp-fine">{words}{when}</span></li>'
        total = sum(b["booked"] or 0 for b in deals)
        return block(f"{num(total)} launches booked" if total > 5 else "What it has booked", f'<ul class="fp-booked">{"".join(map(one, deals))}</ul>')

    def launch_list(self, rows, bad):
        gone = [q for q in rows if q["outcome"] == "reached_orbit" and not q["in_orbit"]]
        options = [("all", f"All {num(len(rows))}")] + ([("bad", f"Went wrong, {len(bad)}")] if bad else []) + ([("gone", f"None left in orbit, {len(gone)}")] if gone else [])
        head = [("Launch", ""), ("Rocket", ""), ("From", "fp-wide"), ("Carried", "fp-r"), ("Still in orbit", "fp-r fp-wide"), ("Still working", "fp-r")]
        return block("Every launch", switch("fp-launch-filter", "Which launches to list", options, "all") if len(options) > 1 else "",
                     table("fp-launches", head, [self.launch_row(q) for q in rows[:ROWS["launches"]]]),
                     '<button type="button" class="fp-link fp-js" id="fp-launches-more" hidden></button>')

    @staticmethod
    def launch_row(q):
        cause = f"<small>{esc(q['failure_cause'])}</small>" if q["failure_cause"] else ""
        failed = q["outcome"] == "failed"
        works = ('<span class="fp-bad-text">failed</span>' if failed else f'<span class="fp-bad-text">wrong orbit</span>, {num(q["working"])}'
                 if q["outcome"] == "wrong_orbit" else num(q["working"]) if q["in_orbit"] else "none left")
        return ("<tr>" + cell(f"<b>{day(q['launch_date'])}</b>", "fp-day-cell") + cell((esc(rocket(q["rocket"])) or "Not recorded yet") + cause) + cell(esc(site(q["site"])), "fp-wide")
                + cell(num(q["carried"]), "fp-r") + cell("" if failed else num(q["in_orbit"]), "fp-r fp-wide") + cell(works, "fp-r") + "</tr>")

    # ---- risks ------------------------------------------------------------------------------------------------
    def risks(self):
        return self.close() + self.falling() + self.dead() + self.came_down() + (
            '<p class="fp-links"><a id="fleet-reentries-soon" href="/re-entries/soon">See everything about to fall</a> '
            '<a id="fleet-reentries-history" href="/re-entries/past">See everything that has fallen</a></p>')

    def close(self):
        rows, screen = self.r["close_passes"], self.r["close_pass_screen"]
        every = '<p class="fp-links"><a id="fleet-close-passes" href="/in-orbit/close-passes">See every close pass, for all satellites</a></p>'
        if rows is None:
            return f"<h2>What could go wrong</h2>{para('The latest close passes aren’t available right now.')}{every}"
        if not rows:
            return ("<h2>No close passes in a day</h2>" + para("In the latest 24-hour check, nothing came within 1 km of any of them. "
                    + ("High orbits are far emptier than the ones a few hundred kilometres up." if not self.low else "With so few satellites, that’s normal.")) + every)
        kinds = Counter(p["other_kind"] for p in rows)
        top, count = kinds.most_common(1)[0]
        lead = ((f"Mostly it was <b>{KINDS[top][0]}</b>, {num(count)} times. " if len(rows) > 1 else "")
                + (f"That’s <b>{round(100 * len(rows) / screen['passes'])}%</b> of every close pass we found that day. " if len(rows) > 40 else "")
                + "This isn’t a crash warning. Operators have better data than the public orbits, and can steer away.")
        keys = "".join(f'<button type="button" data-kind="{k}" aria-pressed="false"><i class="fp-k-{k}"></i>{words} <b>{num(kinds[k])}</b></button>'
                       for k, (_, words) in KINDS.items() if kinds[k])
        head = [(esc(self.s), ""), ("Passed by", ""), ("Distance", "fp-r"), ("Typical error", "fp-r"), ("Speed", "fp-r fp-wide"), ("When, UTC", "fp-r fp-wide")]
        start = screen["window_start"]
        return (f"<h2>Something came within 1 km of one of them {times(len(rows))} in a day</h2>{para(lead)}"
                f'<div class="fp-kinds fp-js" id="fp-kinds" role="group" aria-label="What came close">{keys}</div>'
                '<div class="fp-scene fp-js" id="fp-close-scene"><canvas id="fp-close" tabindex="0" role="application" '
                'aria-label="Each close pass by height and distance from the equator. Arrow keys move between them, Enter opens one."></canvas></div>'
                + fine(f'Each cross is one pass, coloured by what came close. Press a cross or a row to match them up. {screen["window_hours"]:.0f} hours from '
                       f'{day(start[:10])}, {start[11:16]} UTC. Passes between two of its own satellites aren’t counted.')
                + table("fp-close-rows", head, [self.close_row(p, i) for i, p in enumerate(rows[:ROWS["passes"]])], "fp-pressable")
                + '<button type="button" class="fp-link fp-js" id="fp-close-more" hidden></button>'
                + fine("Closest first, once the error is added. Those with an error over 5 km come last.") + every)

    @staticmethod
    def close_row(p, i):
        e = p["typical_error_km"]
        error = "not measured" if e is None else f"±{num(e * 1000)} m" if e < 1 else f"±{e:.1f} km"
        return (f'<tr data-pass="{i}">' + cell(f'<b>{esc(p["own_name"] or str(p["own_satcat_id"]))}</b>') + cell(f'<i class="fp-dot fp-k-{p["other_kind"]}"></i>{esc(p["other_name"] or "Unnamed")}')
                + cell(f"{num(p['miss_km'] * 1000)} m", "fp-r") + cell(error, "fp-r") + cell(f"{p['relative_speed_km_s']} km/s", "fp-r fp-wide")
                + cell(f"{day(p['closest_utc'][:10])[:-5]}, {p['closest_utc'][11:16]}", "fp-r fp-wide") + "</tr>")

    def falling(self):
        r, due = self.r, {d["satcat_id"]: d for d in self.r["falling_soon"]}
        sinking = [s for s in r["lowest"] if s["height_km"] < 350 or s["height_km"] < 450 and (s["change_km_month"] or 0) < -10]
        extra = [d for d in r["falling_soon"] if d["satcat_id"] not in {s["satcat_id"] for s in sinking}]
        if not sinking and not extra:
            return ""
        rows = sorted([(s, due.get(s["satcat_id"])) for s in sinking] + [({"object_name": d["object_name"], "satcat_id": d["satcat_id"], "height_km": None, "change_km_month": None}, d) for d in extra],
                      key=lambda x: (x[1] is None, x[1]["predicted_decay_epoch"] if x[1] else "", x[0]["height_km"] or 0))
        body = [f'<tr{" class=fp-x" if i >= ROWS["lowest"] else ""}>' + cell(f'<a href="/satellite/{s["satcat_id"]}">{esc(s["object_name"] or "Unnamed")}</a>')
                + cell("—" if s["height_km"] is None else f"{num(s['height_km'])} km", "fp-r")
                + cell("—" if s["height_km"] is None else "new" if s["change_km_month"] is None else f"{signed(s['change_km_month'])} km", "fp-r")
                + cell(f"<span class=fp-warn>{day(d['predicted_decay_epoch'][:10])[:-5]}, {d['predicted_decay_epoch'][11:16]}</span>"
                       + (f" <small>±{hours(round(d['decay_window_minutes'])) if d['decay_window_minutes'] < 60 else f'{round(d['decay_window_minutes'] / 60)} h'}</small>" if d["decay_window_minutes"] is not None else "")
                       if d else "no forecast yet", "fp-r") + "</tr>" for i, (s, d) in enumerate(rows)]
        ago = f"since {day(r['month_ago_date'])}" if r["month_ago_date"] else "in the past month"
        words = ((f"<b>{num(r['below_350_km'])}</b> fly below 350 km, where the air is thick enough to drag a satellite down within weeks or months unless it keeps firing its engine."
                  if r["below_350_km"] else "These are losing height fastest near the bottom of the fleet.") + f" Each line shows how far one has dropped {ago}.")
        more = len(rows) - ROWS["lowest"]
        return block(f"{pl(len(due), 'is', 'are')} forecast to fall soon" if due else "The lowest are the next to fall", para(words),
                     drawing("fp-falling", "The lowest satellites and how far each has dropped") if sinking else "",
                     table("fp-lowest", [("Satellite", ""), ("Height now", "fp-r"), ("Past month", "fp-r"), ("Forecast to fall, UTC", "fp-r")], body),
                     more_button("fp-lowest", f"Show {more} more") if more > 0 else "")

    def dead(self):
        r, dead, mass = self.r, self.r["not_working_in_orbit"], self.r["mass_tonnes"]
        h = r["median_height_km"]
        words = ("Every satellite from this fleet still in orbit is listed as working." if not dead
                 else "At this height nothing drags them down, so they’ll stay for centuries or far longer. Operators usually move old ones out of the way." if h > LOW_KM
                 else "They’re low enough for the thin air to pull them down, usually within a few years." if h < 650
                 else "At this height it can take decades or longer to fall back.")
        if mass["not_working"] > .05:
            words += f" Together they weigh <b>{weight(mass['not_working'])}</b>, against <b>{weight(mass['working'])}</b> for those that work."
        old = r["oldest_working"]
        words += f" The oldest still working is <b>{esc(old['object_name'] or 'unnamed')}</b>, launched in {old['launch_year']}."
        total = mass["working"] + mass["not_working"]
        mix = "" if not total or mass["not_working"] <= .02 * total else (
            f'<div class="fp-mix" aria-hidden="true"><i class="fp-mix-0" style="width:{100 * mass["working"] / total:.1f}%"></i><i class="fp-mix-dead" style="width:{100 * mass["not_working"] / total:.1f}%"></i></div>'
            '<ul class="fp-key"><li><i class="fp-mix-0"></i>Weight still working</li><li><i class="fp-mix-dead"></i>Dead weight</li></ul>')
        return block(f"{num(dead)} no longer {'works but is' if dead == 1 else 'work but are'} still up there" if dead else "None left dead in orbit", para(words), mix)

    def came_down(self):
        rows, life = self.r["came_down"], self.r["median_life_years"]
        if not rows:
            return ""
        def age(g):
            if len(g["descent_date"]) < 10 or len(g["launch_date"]) < 10:
                return ""
            d = (as_date(g["descent_date"]) - as_date(g["launch_date"])).days
            return f"{d} days" if d < 90 else f"{round(d / 30.4)} months" if d < 730 else f"{d / 365.25:.1f} years"
        body = [f'<tr{" class=fp-x" if i >= ROWS["down"] else ""}>' + cell(f"<b>{esc(g['gcat_name'] or 'Unnamed')}</b>") + cell(day(g["launch_date"]), "fp-r") + cell(day(g["descent_date"]), "fp-r")
                + cell(age(g), "fp-r fp-wide") + "</tr>" for i, g in enumerate(rows)]
        total = self.r["came_down_count"]
        usual = "" if life is None else ", typically after " + ("less than a year" if life < 1 else "about a year" if life == 1 else f"{trim(life)} years")
        return block(f"{'One has' if total == 1 else num(total) + ' have'} come down so far{usual}",
                     table("fp-down", [("Satellite", ""), ("Launched", "fp-r"), ("Came down", "fp-r"), ("Time in orbit", "fp-r fp-wide")], body),
                     more_button("fp-down", "Show more", 50) if len(rows) > ROWS["down"] else "",
                     fine(f"The latest {len(rows)}.") if total > len(rows) else "")

    # ---- compare ----------------------------------------------------------------------------------------------
    def compare(self):
        peers, key = self.peers, (self.f.kind, self.f.name)
        i = next(k for k, p in enumerate(peers) if (p["fleet_kind"], p["fleet_name"]) == key)
        other = peers[i - 1 if i else 1]
        ratio = other["working"] / self.r["working"] if i else self.r["working"] / max(other["working"], 1)
        many = "" if ratio < 1.15 else "twice" if trim(ratio) == "2" else f"{num(ratio) if ratio >= 10 else trim(ratio)} times"
        name = esc(other["title"].split(" (")[0])
        heading = (f"It’s level with {name}" if other["working"] == self.r["working"]
                   else (f"{name}, the next one up, is {many} its size" if many else f"It’s just behind {name}") if i
                   else f"It’s {many} the size of the next, {name}" if many else f"It’s the largest, just ahead of {name}")
        watching, most, cards, rows = self.service in ("earth", "weather"), peers[0]["working"], [], []
        for p in peers:
            slug, me = self.store.slug_of((p["fleet_kind"], p["fleet_name"])), (p["fleet_kind"], p["fleet_name"]) == key
            if not slug:
                continue
            here = ' aria-current="true"' if me else ""
            cards.append(f'<a href="/fleets/{slug}"{here}><canvas class="fp-js" data-fleet="{esc(slug)}" aria-hidden="true"></canvas><b>{esc(p["title"].split(" (")[0])}</b>'
                         f'<span class="fp-n">{num(p["working"])}</span><span class="fp-fine">{num(p["median_height_km"])} km up</span></a>')
            pace, mass, change = p["pace_per_year"], p["mass_tonnes"], p["working_change_this_year"]
            total = mass["working"] + mass["not_working"]
            rows.append(f'<tr{" class=is-me" if me else ""}>' + cell(f'<b>{esc(p["title"])}</b>' if me else f'<a href="/fleets/{slug}">{esc(p["title"])}</a>') + cell(bar(p["working"], most), "fp-r")
                        + cell("not known" if change is None else signed(change), "fp-r") + cell("not known" if not pace else signed(pace["past_three_months"]), "fp-r fp-wide")
                        + cell(weight(total) if total else "not known", "fp-r fp-wide")
                        + cell(f"{percent_of_day(p['london_percent'])}% of the day" if watching else trim(p["london_mean"]), "fp-r") + "</tr>")
        head = [("Fleet", ""), ("Working", "fp-r"), ("This year", "fp-r"), ("Past 3 months, a year", "fp-r fp-wide"), ("Weight in orbit", "fp-r fp-wide"),
                ("Over London" if watching else "In view, London", "fp-r")]
        return (f"<h2>{heading}</h2>" + para(f"{SERVICES[self.service][0]}, drawn to one scale. Each dot is a real satellite where it is now. Press one to open its page.")
                + f'<div class="fp-globes" id="fp-globes">{"".join(cards)}</div>' + block("Side by side", table("fp-compare", head, rows)))

    # ---- story and figures ------------------------------------------------------------------------------------
    def story(self):
        how, dates = facts()["services"].get(self.service), self.x.get("key_dates", [])[:7]
        out = ""
        if how:
            source = self.note(", ".join(link(s["url"]) for s in how["sources"][:3]), "Sources")
            out += f"<h2>How it works</h2>{para(esc(how['text']) + ' ' + source)}"
        if dates:
            out += block("Key dates", '<ol class="fp-dates">' + "".join(f'<li><b>{day(e["date"])}</b>{esc(e["text"].rstrip("."))} {self.cite(e)}</li>' for e in dates) + "</ol>")
        r, london, m = self.r, self.r["coverage_cities"][0], self.r["magnitude_overhead"]
        up = london["in_view_percent_of_day"]
        dead = f", and {num(r['not_working_in_orbit'])} more are still in orbit but dead" if r["not_working_in_orbit"] else ""
        asked = [(f"How many {self.t} satellites are there?", f"{num(r['working'])} are working{dead}. Counted on {day(self.today)}."),
                 ("How high do they fly?", f"About {num(r['median_height_km'])} km. Each takes {period(r['median_period_minutes'])} to go round the Earth."),
                 ("Can I see them?", f"Overhead, a typical one is about magnitude {m['typical']}: {brightness(m['typical'])}. The faintest star most people can see is about 6." if m
                  else "No. They’re too far away to see without a telescope." if not self.low else "We have no estimate of how bright they are."),
                 ("Is there one over London now?", f"Yes, always. On average {trim(london['mean_in_view'])} are high enough." if up >= 99.9 else "No, never high enough." if not up
                  else f"{percent_of_day(up)}% of the time. The longest wait is {hours(london['longest_gap_minutes'])}.")]
        if r["came_down_count"]:
            asked.append(("How many have fallen back?", f"{pl(r['came_down_count'], 'one has', 'have')} come down so far.".replace("1 one", "One")))
        return out + block("Common questions", "".join(f"<details><summary>{esc(q)}</summary>{para(esc(a))}</details>" for q, a in asked))

    def use(self, over_time, who):
        r = self.r
        in_layer = r["satellites_by_state"]["in_layer"]
        gcat, orbit = r["working"], r["working_with_public_orbit"]
        ways = [(f"{num(gcat)} working", "Our headline. Listed as working in Jonathan McDowell’s catalogue, GCAT, including those still climbing."),
                (f"{num(orbit)} working with a public orbit", "What you see on our globe. The US Space Force publishes these orbits."
                 + (" Some count here that GCAT lists as retired." if orbit > gcat else " Some working satellites have no public orbit." if orbit < gcat else "")),
                (f"{num(gcat + r['not_working_in_orbit'])} in orbit", "Everything still up there, working or not.") if self.high
                else (f"{num(in_layer)} in its layers", "Leaves out those climbing, lowering or drifting. Some sites call this “active” or “operational”.")]
        return ("<h2>Why our number may differ from others</h2>" + para(f"Trackers rarely say what they count. Here is each way of counting {esc(self.t)}, so you can quote the right one.")
                + '<div class="fp-cards">' + "".join(f"<div><b>{a}</b><p>{b}</p></div>" for a, b in ways) + "</div>" + over_time + who)

    # ---- an operator with one main fleet ------------------------------------------------------------------------
    def lead_in(self):
        """The way from an operator's page into this fleet's: the page, and each of its sections by what it answers."""
        slug = self.f.slug
        ways = [("grow", "Growth and plans", "How fast it is growing, and what it has approval for."), ("above", "Above you", "How many are over your place now."),
                ("orbits", "Orbits", "How high they fly and how they are spread out."), ("launches", "Launches", "Every launch in order, and what went wrong."),
                ("risks", "Risks", "Close passes, falling satellites and dead ones.")]
        return (f'<div class="fp-cards fp-ways">' + "".join(f'<a href="/fleets/{esc(slug)}#pane-fleet-{k}"><b>{label}</b><p>{words}</p></a>' for k, label, words in ways) + "</div>")

    # ---- the whole page ---------------------------------------------------------------------------------------
    def hero(self, globe_link, switcher="", change_note=""):
        r, change = self.r, self.r["working_change_this_year"]
        purpose, partly_secret = self.x.get("purpose"), r["working_with_public_orbit"] < .9 * r["working"]
        words = (f"{esc(purpose['text'])} {self.cite(purpose)}" if purpose else f"Mostly {esc(lower_first(self.f.facts['purpose']))}." if self.f.facts.get("purpose") and not partly_secret else "")
        lead = self.x.get("headline") or (f"{num(r['working'])} working satellites" + ("" if change is None else ", the same as at New Year" if not change
                                          else f", {num(abs(change))} {'more' if change > 0 else 'fewer'} than at New Year"))
        figures = [(num(r["working"]), "working satellites", "fleet-working")]
        if change is not None:
            figures.append(("0" if not change else signed(change), "this year", "fleet-change"))
        figures.append((share(r["years"][-1]["percent_of_all_working"] if partly_secret and r["years"] else r["percent_of_all_working"]) + "%", "of all working satellites", "fleet-share"))
        owner = self.x.get("owner")
        if owner:
            who = f"Run by {esc(owner['text'])}. {self.cite(owner)}"
        else:
            names = list(dict.fromkeys(OPERATORS.get(n, n) for n, _ in self.f.facts.get("operators", [])))
            names = [f"the {n}" if n.startswith("US ") else n for n in names]
            who = "" if not names else "Run by " + (f"{esc(names[0])} and others" if len(names) > 2 else " and ".join(map(esc, names))) + "."
        if self.f.kind == "operator" and not owner:
            org = organisation(self.f.name, self.store.profiles.operators.get(self.f.name), self.f.facts.get("owners", []))
            who = f"{esc(org)}." if org else ""
        flown = self.store.own_fleets(self.f)
        if flown:
            words += (" " if words else "") + "Its fleets here: " + ", ".join(f'<a href="/fleets/{esc(g.slug)}">{esc(title(g.name))}</a> ({num(c)})' for g, c in flown) + "."
        if partly_secret:
            words += (" " if words else "") + f"Only <b>{num(r['working_with_public_orbit'])}</b> of the {num(r['working'])} have public orbits, so the maps and passes here show those."
        first = f"First launched in {r['first_launch_date'][:4]}. " if r["first_launch_date"] else ""
        return (f'<header class="fp-hero"><div class="fp-globe fp-js" id="fp-globe" aria-hidden="true"><canvas></canvas><canvas></canvas></div><div class="fp-lead">{switcher}'
                f'<h1>{esc(self.t)}</h1><p class="fp-say">{esc(lead)}</p>{para(words) if words else ""}<dl class="fp-figures">'
                + "".join(f'<div><dd id="{ident}">{v}</dd><dt>{label}</dt></div>' for v, label, ident in figures)
                + f'</dl><p class="fp-fine">{who + " " if who else ""}{first}Counted to {day(self.today)}.</p>{globe_link}</div></header>')

    def config(self, globe, slug):
        """What the page's script needs beside the record itself: addresses, and the words only this module knows."""
        layers = [] if self.high else self.shown_layers()
        shown = []
        for s in layers:
            got = self.counted(s)
            shown.append({**s, "words": self.layer_words(s), "reach_deg": round(reach(s["inclination_deg"])), "reach_name": reach_name(s["inclination_deg"]),
                          "planes": [[p["node_deg"], p["satellites"]] for p in got["planes"]] if got else None,
                          "full": [[p["node_deg"], p["satellites"]] for p in self.full_planes(got)] if got else None,
                          "width_deg": round(got["width"], 1) if got else None})
        ln = self.r["launches"]
        _left, aim, _due = self.ahead()
        plan = self.planned_tilts()
        return {"planned": plan if plan["tilts"] else None, "globe": globe, "profile": f"/fleets/{slug}/profile.json", "land": "/fleets/land.json",
                "members": f"/fleets/members/{self.service}.json" if len(self.peers) > 1 else None, "slug": slug,
                "title": self.t, "short": self.s, "service": self.service, "in_view_words": self.reach_word,
                "high": self.high, "medium": self.medium, "layers": shown, "first_layer": layers.index(self.lead_layer()) if layers else 0,
                "targets": [{k: t[k] for k in ("satellites", "label", "deadline")} for t in self.x.get("targets", [])],
                "aim": aim["satellites"] if aim else None, "forecast": bool(self.forecast()), "verdict": self.verdict(),
                "events": [{"date": e["date"], "text": e["text"]} for e in self.events()],
                "rockets": {q["rocket"]: rocket(q["rocket"]) for q in ln if q["rocket"]}, "sites": {q["site"]: site(q["site"]) for q in ln if q["site"]}}

    def sections(self, sats_pane, over_time, who):
        """[(key, label, html)] in the order of the bar."""
        rows = [("grow", "Growth and plans", self.grow()), ("above", "Above you", self.above()),
                ("orbits", "Where they are" if self.high else "Orbits", self.orbits()), ("coverage", "Coverage", self.coverage()),
                ("launches", "Launches", self.launches()), ("risks", "Risks", self.risks())]
        if len(self.peers) > 1:
            rows.append(("compare", "Compare", self.compare()))
        rows.append(("story", "Story", self.story()))
        if sats_pane:
            rows.append(("sats", "Satellites", sats_pane))
        return rows + [("use", "Use the figures", self.use(over_time, who))]

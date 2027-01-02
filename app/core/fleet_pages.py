"""The Fleets section (D-120): /fleets, a league table of constellations, satellite systems and operators, and a page
per constellation and system at /fleets/<slug>, written in full by the server like the page per object (D-062).

For analysts and journalists: every figure says whose count it is and when, every page has a sources line, a citation
the yearly series as a CSV (/fleets/<slug>.csv) and, once fleet_daily is
published (D-131), the daily one behind its chart (/fleets/<slug>/daily.csv).

The data, all already published (no new dataset):
- Which fleets exist: the objects dataset's own groupings, satellite_constellation_name and satellite_system_names
  (CelesTrak's groups completed from GCAT, D-026, D-047), as the Fleets menu reads them (app/core/fleet_menu.py).
  A fleet needs at least one working satellite today. The groupings dataset, when published, adds the grouping's
  definition and its source (a seed row's publisher, D-047).
- The count (owner, 23 Dec 2026, fleet dashboards round 1, question 3, answer B: "GCAT's count everywhere"): a
  fleet's working satellites are history_yearly's in_orbit_end_of_year payload_working for its latest year, GCAT's
  catalogue through the lifecycle mart (D-086), and "in orbit, not working" is payload_inactive. The headline sets
  the change since the end of the year before small beside the figure (the owner's note on the same round). A fleet
  history_yearly does not break down (Orbcomm, the Sentinels, hosted systems) gets a Now-only page whose counts are
  the tracker's (satellites with public orbits), and it says so.
- Today's orbit (orbit class, middle altitude) and who runs it (operator, owner country, purpose): the objects
  dataset (Space-Track's elements, GCAT's organisations and mission categories), so those pages carry the
  Space-Track citation and the conjunction caution.
- Operators (D-120 as built, current operator, 24 Dec 2026): fleet_yearly (D-086 as built), when published, counts
  each operator group by GCAT's current owner (owner, 23 Dec 2026: "Current operator - but leave a note re. operator
  at launch") and by the owner at launch side by side. Every operator group it covers gets a page at
  /fleets/operator/<slug> (owner: "Every operator once the dataset lands"); the index shows the largest and
  /fleets/operator lists them all. Each page counts by today's operator and gives the count by operator at launch
  beside it (a quiet line on Now when they differ, a column on Data and in the CSV). Constellations and systems take
  their series from fleet_yearly too. Without fleet_yearly (older data) the section falls back to history_yearly's
  30 largest operator groups by the operator at launch, said so. An operator page's globe link opens the tracker's
  Operator filter (?operator=, the operator at launch, the only one the objects dataset names).
- Satellites (owner, 24 Dec 2026): a tab on every fleet and operator page listing its payloads from the list view's
  rows, the first SATS_PAGE written here, the rest from /fleets/<slug>/satellites.json, and a CSV with definitions.
  With satellite_lifecycle published the list also has the satellites that came down, were lost or have no public orbit
  (owner, 2 Jan 2027: "show the historic satellites (inactive) ones too"; D-157, app/core/fleet_past.py), and a fleet
  with nothing working shows what it flew on its first tab.
- Renamed groups (owner, 23 Dec 2026: "keep old addresses and redirect"): the fleet_names dataset, which the pipeline
  fills run after run with every name each fleet has had (D-120 decision 11, as built), gives the old slugs, and
  /fleets/<old slug> and /fleets/operator/<old slug> answer 301 with the current address (app/core/fleet_redirects.py:
  the rules). Never a hand list.
- What the words mean (owner, same day): a short definition of constellation, satellite system and operator on the
  index and one line on each page, quoted from published sources (DEFINITIONS).

Caching (D-120): FleetStore is built once per data copy (app/core/state.py) from the parsed datasets, keeps only the
figures it needs, and renders each page on first request, then serves the same bytes (an ETag and a 304 per D-062).
With a page for every operator (well over a thousand) the rendered pages and CSVs are kept in a least-recently-used
cache of PAGE_CACHE_BYTES per worker; a page dropped from it is rendered again, byte for byte the same (same ETag).
A data reload (D-069) builds a new store, so nothing stale is served.
Every string from the data goes through html.escape.
"""
from __future__ import annotations

import csv as csv_mod
import datetime as dt
import functools
import hashlib
import html
import io
import json
import math
import re
from array import array
from collections import Counter, OrderedDict, defaultdict
from statistics import median
from urllib.parse import quote

from flask import redirect, request

from app.core.fleet_past import AWAY, BEYOND, BROKE, DOWN, JOINED, LOST, WORKING
from app.core.fleet_profile_pages import (decisions_of, facts, fcc_documents, organisation, Page as ProfilePage, Profiles, land_json,
                                          title as profile_title)
from app.core import explore_over_time, fleet_redirects
from app.core.explore_data import kind
from app.core.explore_ui import and_list, owner_label, share_of
from app.core import fcc_filings
from app.core.fleet_entry import Entry
from app.core.fleet_filings import FleetFilings, ROUTE as PLANNED, document_of, script_tag as filings_script
from app.core.fleet_menu import fleet_slug, hosted_systems, slugify
from app.core.page_shell import SITE, TRACKER, Shell, html_response
from app.core.state import get_app_data
from app.core.viewer import fleet_preload_header, profile_globe_config, profile_script_url

esc = html.escape
ROUTE = "/fleets"
SCRIPT = "fleets.js"
KIND_LABEL = {"constellation": "Constellation", "system": "Satellite system", "operator": "Operator"}
TITLE_MOST, ABOUT_MOST = 72, 190   # the longest title and description the site writes (as tests/app/test_page_intro.py)
KIND_PLURAL = {"constellation": "Constellations", "system": "Satellite systems", "operator": "Operators"}
HISTORY_BREAKDOWN = {"constellation": "constellation", "system": "satellite_system", "operator": "operator_group"}
YEARLY_KIND = {"constellation": "constellation", "system": "satellite_system", "operator": "current_operator"}
INDEX_OPERATORS = 50          # the index's Operators tab: the largest by working satellites; /fleets/operator has all
PAGE_CACHE_BYTES = 3 << 19    # 1.5 MiB of rendered pages and CSVs per worker, so the store stays under 5 MB (D-120)
OPERATOR_LIST = "operator"    # /fleets/operator: every operator
SATS_PAGE = 100               # the Satellites tab: rows written by the server; the page script pages through the rest
SAT_ROUTE, FALL_ROUTE = "/satellite/", "/re-entries/"
GONE = (DOWN, LOST, AWAY)     # no longer in orbit
# what a list can be narrowed to: key, the choice, and its words in the sentence above. working and idle are the headline's
# (Earth orbit, on their own), so the two counts on a page are the same
GROUPS = (("working", "Working", "working"), ("idle", "Not working", "in Earth orbit but not working"), ("joined", JOINED, "joined to another craft"),
          ("beyond", BEYOND, "beyond Earth orbit"), ("gone", "No longer in orbit", "no longer in orbit"), ("broke", BROKE, "broke up"))


def group_of(status, orbit):
    return ("broke" if status == BROKE else "gone" if status in GONE else "joined" if orbit == JOINED else "beyond" if orbit == BEYOND
            else "working" if status == WORKING else "idle")


SATS_SORTS = (("name", "Name"), ("id", "Catalogue no."), ("status", "Status"), ("launch", "Launched"),
              ("orbit", "Orbit"), ("operator", "Operator"))
SATS_COLUMNS = (   # the Satellites CSV: column, definition (from the publisher's own documentation)
    ("satcat_id", "Catalogue number: the US Satellite Catalog (SATCAT) number Space-Track gives each object (NORAD_CAT_ID)."),
    ("object_name", "The object's name in Space-Track's catalogue (OBJECT_NAME); GCAT's name where SatTrack holds no public orbit for it."),
    ("status", "Working or not working: the tracker's status, from GCAT's operational status (psatcat) by SatTrack's rule. For a satellite no longer "
               "in orbit: came down, lost from tracking, left Earth orbit or broke up, from GCAT's current status."),
    ("launch_date", "The launch day in GCAT's catalogue (LDate), blank where GCAT gives no day."),
    ("orbit_class", "SatTrack's orbit class (LEO, MEO, GEO, HEO and others) from Space-Track's latest element set; 'No public orbit' "
                    "or 'Beyond Earth orbit' for one still in space without an element set; 'Joined to another craft' for one docked with "
                    "or attached to another, which the counts of satellites in orbit leave out."),
    ("mean_altitude_km", "Height above the equator of a circular orbit with the element set's mean motion (MEAN_MOTION), "
                         "in km; for an elliptical orbit, its middle height."),
    ("operator", "GCAT's owner/operator of the object (the operator at launch, as GCAT names it)."),
)
SATS_COLUMNS_TODAY = SATS_COLUMNS[:-1] + (   # when the objects dataset names today's operator (schema 6)
    ("operator", "The operator group of the object's owner today: GCAT's current owner (currentcat Owner), one name per "
                 "organisation across its phases and sites, such as SpaceX."),
    ("launch_operator", "The operator group of the object's owner at launch (GCAT's satcat Owner), the same way; it "
                        "differs where the satellite was sold or handed on."),
)
ENDED_COLUMN = ("ended_date", "When it came down or its flight ended (GCAT's DDate), to the day, month or year GCAT gives; blank while in orbit.")
SATS_FIRST = 12               # the first tab of a fleet with nothing working: the newest of what it flew
TRACKER_FIELD = {"constellation": "constellation", "system": "system"}
SLUG = re.compile(r"(?:operator/)?[a-z0-9]+(?:-[a-z0-9]+)*")   # operators live under /fleets/operator/
TREND_YEARS = 11   # the league table's small line: the last 11 year ends (2016 to 2026 in 2026)
MU_KM3_S2 = 398600.4418
EARTH_RADIUS_KM = 6378.137

GCAT_CREDIT = "GCAT (J. McDowell, planet4589.org), CC BY 4.0"
CELESTRAK_CREDIT = "Constellation groups: CelesTrak (Dr T.S. Kelso)"
SPACE_TRACK_CREDIT = "USSPACECOM via Space-Track.org"
CAUTION = "Public element sets must not be used for conjunction (collision) assessment."
# What the words mean (owner, 23 Dec 2026), each from a space source, quoted where the source's words are used; never a
# third-party reference such as Wikipedia (owner, same day). No space agency page defines "constellation" in so many
# words, so that one is SatTrack's own wording, supported by CelesTrak, whose groups it uses.
DEFINITIONS = {
    "constellation": {
        "text": ("Many near-identical satellites run as one network, spread out so that between them they cover much "
                 "or all of the Earth, such as Starlink or OneWeb. SatTrack takes each constellation from CelesTrak's "
                 "groups."),
        "source": "SatTrack's wording; groups: CelesTrak (Dr T.S. Kelso)", "url": "https://celestrak.org/NORAD/elements/"},
    "system": {
        "text": ("Satellites, not always alike, that together give one service. A navigation system, for example, is "
                 "\u201cany satellite constellation that provides global positioning\u201d, such as GPS or Galileo."),
        "source": "EU Agency for the Space Programme, \u201cWhat is GNSS\u201d",
        "url": "https://www.euspa.europa.eu/eu-space-programme/galileo/what-gnss"},
    "operator": {
        "text": ("The organisation that runs a satellite: GCAT records \u201cthe owner/operator of this object\u201d. "
                 "SatTrack gives each organisation one name across its phases and sites, such as SpaceX or Planet."),
        "source": "GCAT, \u201cObject Catalog Column Descriptions\u201d", "url": "https://planet4589.org/space/gcat/web/cat/cols.html"},
}
OPERATOR_NOTE_CURRENT = ("Counted by today's operator: the current owner GCAT records for each satellite. Satellites sold "
                         "or handed on count for their new operator.")
# fallback only (no fleet_yearly published): history_yearly's operator groups are by the operator at launch
OPERATOR_NOTE = ("Counted by the operator at launch, as GCAT records it. Satellites sold or handed on since still count "
                 "for the operator that launched them; counting by today's operator comes with SatTrack's lifecycle data.")
HOW_WORKING = ("GCAT's catalogue, through SatTrack's lifecycle data: a satellite counts as working on 31 December "
               "of every year before the one GCAT gives as its end of operations (GCAT's psatcat TOp), and as in "
               "orbit until the year it came down. The latest year is counted to the date the data was published.")


HOW_DAILY = ("GCAT's catalogue, through SatTrack's lifecycle data. A satellite counts as launched and in orbit from its launch "
             "date, as working until the day GCAT gives as its end of operations (GCAT's psatcat TOp), and as in orbit until "
             "the day it came down. Launch dates are exact. When GCAT gives only the month or year something ended, it counts "
             "on the first day of that month or year, so working can drop suddenly on 1 January.")


def day_text(ordinal) -> str:
    d = dt.date.fromordinal(ordinal)
    return f"{d.day} {d.strftime('%b %Y')}"


def n(value) -> str:
    return f"{value:,}"


def altitude_km(mean_motion):
    """Height of a circular orbit with this mean motion (revolutions a day) above the equator, in km."""
    try:
        rad_s = float(mean_motion) * 2 * math.pi / 86400
        return (MU_KM3_S2 / rad_s ** 2) ** (1 / 3) - EARTH_RADIUS_KM
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def signed(value: int) -> str:
    return f"+{n(value)}" if value > 0 else (f"−{n(-value)}" if value < 0 else "no change")


def info(ident, inner_html, label="Source"):
    """A source behind a small ⓘ button: the button (shown by the page script, so it never shows without one) opens
    the bubble; with no script the bubble's text is a plain line after the definition."""
    return (f'<button type="button" class="fl-info" id="{ident}-info" aria-expanded="false" aria-controls="{ident}-pop" '
            f'aria-label="{label}" hidden>\u24d8</button><span class="fl-pop" id="{ident}-pop">{inner_html}</span>')


def sources_line(credits_html, caution=True):
    """The credits behind a small ⓘ with the All sources link (owner, 24 Dec 2026: "visible citation blocks are clunky
    and should be avoided"; UX rule D1); visible stays only the Space-Track caution, where Space-Track orbits are used."""
    pop = f'{credits_html} <a id="fleet-src-all" href="/sources">All sources</a>.'
    return (f'<p class="x-cap fl-srcline" id="fleet-sources">{CAUTION + " " if caution else ""}Sources '
            f'{info("fleet-src", pop, label="Sources")}</p>')


# ------------------------------------------------------------------------------------------------------- the data
class Packed:
    """A fleet's four yearly series (w, i, add, down) in one integer array: with well over a thousand operators per
    worker, one array per fleet instead of four lists (or four arrays) keeps the store small. Reads like the dict of
    lists the history_yearly path builds; each series comes out as a small array (index, sum, len, list())."""
    __slots__ = ("data", "n")
    KEYS = ("w", "i", "add", "down")

    def __init__(self, values, n):
        self.data, self.n = array("i", values), n

    def __getitem__(self, key):
        k = self.KEYS.index(key)
        return self.data[k * self.n:(k + 1) * self.n]

    def get(self, key, default=None):
        return self[key] if key in self.KEYS else default

    def values(self):
        return [self[k] for k in self.KEYS]

    def __bool__(self):
        return self.n > 0


class Daily:
    """A fleet's running totals on each day one of them changed (fleet_daily): days (date ordinals), then launched and
    came down so far, in orbit and working at the end of that day, in one integer array (as Packed). The figure of any
    other day is the last one before it."""
    __slots__ = ("data", "n")
    KEYS = ("day", "launched", "down", "orbit", "w")

    def __init__(self, rows):
        self.n = len(rows)
        self.data = array("i", [row[k] for k in range(len(self.KEYS)) for row in rows])

    def __getitem__(self, key):
        k = self.KEYS.index(key)
        return self.data[k * self.n:(k + 1) * self.n]

    def __bool__(self):
        return self.n > 0


class Fleet:
    """One constellation, system or (league table only) operator: today's tracker figures and, when history_yearly
    breaks it down, its yearly series."""

    def __init__(self, name, kind_, slug):
        self.name, self.kind, self.slug = name, kind_, slug
        self.working_now = self.inactive_now = 0           # the tracker: satellites with public orbits
        self.hosted = False
        self.facts = {}
        self.years: list[int] = []
        self.series: dict[str, list[int]] = {}             # w, i, add, down per year (history_yearly)
        self.grouping = None                               # the groupings record, when published
        self.key = slug.replace("/", "-")                  # the slug as an element id and a file name
        self.launch: dict[str, list[int]] = {}             # an operator's series by operator at launch (fleet_yearly)
        self.daily = self.launch_daily = None              # running totals by day (fleet_daily), when published
        self.fleets = Counter()                            # an operator's fleets: {(kind, name): working today}
        self.lit = array("i")                              # the working ones among them, for /fleets' globe
        self.commercial = False                            # a constellation or system most of whose satellites GCAT calls commercial
        self.members = array("i")                          # its payloads in the objects dataset (SATCAT numbers)
        self.launch_only = False                           # an operator with satellites by operator at launch only

    @property
    def launch_working(self):
        """Working at the latest year end counted by operator at launch, or None when not known."""
        return self.launch["w"][-1] if self.launch else None

    @property
    def has_history(self):
        return bool(self.years)

    @property
    def working(self):
        """The headline count (question 3, B): GCAT's latest year end where there is history, else the tracker's."""
        return self.series["w"][-1] if self.has_history else self.working_now

    @property
    def inactive(self):
        return self.series["i"][-1] if self.has_history else self.inactive_now

    @property
    def change(self):
        """Working at the latest year end minus the year before; None without history."""
        w = self.series.get("w") or []
        return w[-1] - w[-2] if self.has_history and len(w) >= 2 and not self.launch_only else None

    def trend(self, count=TREND_YEARS):
        w = self.series.get("w") or []
        return ([0] * max(0, count - len(w)) + list(w))[-count:] if self.has_history else []


def _facts(members, op_field="operator_group_name"):
    """Who and where, from today's objects: the main operator (op_field: today's when the objects dataset names it),
    owner country, purpose and orbit of the working satellites (all members when none works), and the first launch
    year in orbit today."""
    working = [r for r in members if kind(r) == "w"] or members
    def top(values):
        c = Counter(v for v in values if v)
        return c.most_common()
    ops = top(r.get(op_field) for r in working)
    owners = top(r.get("owner_country") for r in working)
    labels = Counter(label for r in working for label in (r.get("mission_category_labels") or []))
    orbits = top(r.get("orbit_class") for r in working)
    heights = [h for h in (altitude_km(r.get("mean_motion")) for r in working) if h is not None and h > 0]
    years = [r.get("launch_year") for r in members if r.get("launch_year")]
    return {"operators": ops[:3], "operator_count": len(ops), "owners": owners[:3], "owner_count": len(owners),
            "purpose": min(labels, key=lambda k: (-labels[k], k)) if labels else None,
            "orbits": orbits[:2], "altitude": round(median(heights)) if heights else None,
            "first_year": min(years) if years else None}


def yearly_index(doc):
    """The fleet_yearly document (D-086 as built) as {"cells": {(fleet_kind, fleet_name): {year: (entered_orbit,
    came_down, in_orbit_end_of_year, working_end_of_year)}}, "years", "as_of"}, or None when it is missing, unreadable
    or empty (the section then falls back to history_yearly)."""
    if not isinstance(doc, dict) or doc.get("dataset") != "fleet_yearly" or not isinstance(doc.get("records"), list):
        return None
    cells: dict = {}
    for r in doc["records"]:
        cells.setdefault((r["fleet_kind"], r["fleet_name"]), {})[int(r["year"])] = (
            int(r["entered_orbit"]), int(r["came_down"]), int(r["in_orbit_end_of_year"]), int(r["working_end_of_year"]))
    if not cells:
        return None
    last = max(y for got in cells.values() for y in got)
    as_of = None
    try:
        as_of = explore_over_time.dt.datetime.fromisoformat(str(doc.get("generated_at"))[:19]).date()
    except ValueError:
        pass
    return {"cells": cells, "years": list(range(explore_over_time.FIRST_YEAR, last + 1)), "as_of": as_of}


def daily_index(doc):
    """The fleet_daily document (D-131) as {"cells": {(fleet_kind, fleet_name): Daily}, "as_of"}, or None when it is
    missing, unreadable or empty (the Over time chart is then drawn by year, from fleet_yearly)."""
    if not isinstance(doc, dict) or doc.get("dataset") != "fleet_daily" or not isinstance(doc.get("records"), list):
        return None
    ordinal = functools.lru_cache(maxsize=None)(lambda text: dt.date.fromisoformat(text).toordinal())
    rows = defaultdict(list)
    for r in doc["records"]:
        rows[(r["fleet_kind"], r["fleet_name"])].append(
            (ordinal(r["date"]), int(r["launched_total"]), int(r["came_down_total"]), int(r["in_orbit"]), int(r["working"])))
    if not rows:
        return None
    last = max(got[-1][0] for got in rows.values())
    try:   # the day the figures run to: the file's own date, never before its latest change
        last = max(last, dt.datetime.fromisoformat(str(doc.get("generated_at"))[:19]).date().toordinal())
    except ValueError:
        pass
    return {"cells": {key: Daily(sorted(got)) for key, got in rows.items()}, "as_of": last}


def operator_slugs(names):
    """{name: slug} for operator groups (under /fleets/operator/), from the names alone, never their order: the name as
    a slug; a name with GCAT's "?" (an uncertain owner, e.g. "CAS?") takes "-uncertain" so it never takes the certain
    name's address; any clash left takes the first six hex digits of the name's SHA-1."""
    base = {name: slugify(name) + ("-uncertain" if "?" in name else "") for name in names}
    clashes = Counter(base.values())
    return {name: s if clashes[s] == 1 else f"{s}-{hashlib.sha1(name.encode('utf-8')).hexdigest()[:6]}"
            for name, s in base.items()}


def _members(rows):
    return array("i", sorted(int(r["satcat_id"]) for r in rows if r.get("satcat_id") is not None))


class FleetStore:
    """Everything the Fleets section draws, from one data copy. Pages are rendered on first request and kept (up to
    PAGE_CACHE_BYTES)."""

    def __init__(self, records, history=None, groupings=None, objects_generated_at=None, tle_as_of=None, yearly=None,
                 list_rows=None, today=None, fleet_names=None, daily=None, profiles=None):
        self.profiles = profiles   # fleet_profile_pages.Profiles or None: the fleets with a full page (D-134)
        self.history = history     # explore_over_time.index(...) or None; only its fleet series are kept below
        self.yearly = yearly       # yearly_index(fleet_yearly) or None; the same
        self.daily = daily         # daily_index(fleet_daily) or None; the same
        self.daily_to = daily["as_of"] if daily else None   # the last day of the daily charts
        src = yearly or history
        self.as_of = src["as_of"] if src else None
        self.part = explore_over_time.part_year(src) if src else ""
        self.current = yearly is not None   # operators counted by today's operator (else by the operator at launch)
        self.basis_differ = 0               # operators whose count by operator at launch differs (fleet_yearly only)
        # the list view's rows (app/core/state.py objects_df, shared, not copied): each fleet's Satellites tab reads its
        # payloads from it by SATCAT number, so the store keeps only the numbers
        self.list_rows = list_rows
        self.past = self.fallen = None   # take_past
        # does the objects dataset name each satellite's operator today (schema 6; owner, 24 Dec 2026: "yes add today's
        # operator")? Then operator pages, their Satellites tab and the tracker's Operator filter all go by it
        self.today = bool(records) and "current_operator_group_name" in records[0] if today is None else bool(today)
        self.op_field = "current_operator_group_name" if self.today else "operator_group_name"
        self.objects_generated_at = objects_generated_at
        self.tle_as_of = tle_as_of
        self.fleets: list[Fleet] = []
        self.operators: list[Fleet] = []
        hosted = hosted_systems(records)
        members = defaultdict(list)
        for r in records:
            if r.get("object_type") != "PAYLOAD":
                continue
            if r.get("satellite_constellation_name"):
                members[("constellation", r["satellite_constellation_name"])].append(r)
            for s in r.get("satellite_system_names") or []:
                members[("system", s)].append(r)
        live = {key: rows for key, rows in members.items() if any(kind(r) == "w" for r in rows)}
        constellation_slugs = {slugify(name) for kind_, name in live if kind_ == "constellation"}
        for (kind_, name), rows in sorted(live.items(), key=lambda kv: (kv[0][0], kv[0][1].lower())):
            counts = Counter(kind(r) for r in rows)   # a fleet with no working satellite today is left out above
            f = Fleet(name, kind_, fleet_slug(kind_, name, constellation_slugs))
            f.working_now, f.inactive_now = counts["w"], counts["i"]
            f.hosted = kind_ == "system" and name in hosted
            f.facts = _facts(rows, self.op_field)
            f.members = _members(rows)
            f.lit = _members([r for r in rows if kind(r) == "w"])
            f.commercial = 2 * sum(1 for r in rows if "Business (commercial)" in (r.get("ownership_class_labels") or [])) > len(rows)
            f.grouping = groupings.get(kind_, name) if groupings else None
            self._attach_history(f)
            self.fleets.append(f)
        self._fleet_by_key = {(f.kind, f.name): f for f in self.fleets}
        # today's payloads by operator group: today's operator where the objects dataset names it, else at launch (D-061);
        # by_launch, by operator at launch, for the pages of operators that run nothing today
        by_operator, by_launch = defaultdict(list), defaultdict(list)
        for r in records:
            if r.get("object_type") == "PAYLOAD":
                if r.get(self.op_field):
                    by_operator[r[self.op_field]].append(r)
                if r.get("operator_group_name"):
                    by_launch[r["operator_group_name"]].append(r)
        if yearly:
            # every operator group fleet_yearly counts by today's operator (owner: "Every operator once the dataset lands")
            names = sorted({name for (k, name) in yearly["cells"] if k == "current_operator"}, key=lambda v: (v.lower(), v))
            launch_names = {name for (k, name) in yearly["cells"] if k == "launch_operator"}
            slugs = operator_slugs(names)
            for name in names:
                self._add_operator(Fleet(name, "operator", f"operator/{slugs[name]}"), by_operator.get(name, []))
            # operators found only at launch (owner, 24 Dec 2026: "give launch-only operators pages"): every satellite
            # they launched has come down, stopped or passed to another operator. Their addresses never take one of the
            # operators above (a clash takes the name's SHA-1 digits), so adding them moves no page.
            only = sorted(launch_names - set(names), key=lambda v: (v.lower(), v))
            taken = set(slugs.values())
            for name, slug in operator_slugs(only).items():
                if slug in taken:
                    slug = f"{slugify(name)}-{hashlib.sha1(name.encode('utf-8')).hexdigest()[:6]}"
                op = Fleet(name, "operator", f"operator/{slug}")
                op.launch_only = True
                self._add_operator(op, by_launch.get(name, []))   # the satellites it launched
            self.operators.sort(key=lambda f: (f.name.lower(), f.name))
            # operators whose count by operator at launch differs from today's at the latest year end (both directions)
            last = yearly["years"][-1]
            latest = lambda k, name: yearly["cells"].get((k, name), {}).get(last, (0, 0, 0, 0))[3]
            self.basis_differ = sum(1 for name in set(names) | launch_names
                                    if latest("current_operator", name) != latest("launch_operator", name))
        elif history:
            for name in sorted({g for (m, b, g, k) in history["cells"] if b == "operator_group"}, key=str.lower):
                op = Fleet(name, "operator", f"operator/{slugify(name)}")
                self._attach_history(op)
                if op.has_history and op.working + op.inactive > 0:
                    self._add_operator(op, by_operator.get(name, []), attached=True)
        self.total_working = self._total_working(records, history)
        self.working_public = sum(1 for r in records if kind(r) == "w")   # the tracker's: those with a public orbit
        self._by_slug = {f.slug: f for f in self.fleets + self.operators}
        # renamed fleets (fleet_names, D-120 as built): each former name's slug answers with a redirect to the current
        # page, unless a live page has it. A former operator name's slug follows operator_slugs (with "-uncertain" for
        # GCAT's "?"); a hash-suffixed clash slug is a live page's, so never an alias
        self.aliases = fleet_redirects.aliases(
            fleet_names, {(f.kind, f.name): f for f in self.fleets + self.operators},
            lambda kind_, name: f"operator/{operator_slugs([name])[name]}" if kind_ == "operator"
            else fleet_slug(kind_, name, constellation_slugs))
        self._fixed: dict[str, bytes] = {}                         # the index and the operator list, always kept
        self._cache: OrderedDict[tuple, bytes] = OrderedDict()     # ("page" | "csv", slug): bytes, least recent first
        self._cache_bytes = 0
        self.renders = 0                                           # pages and CSVs rendered (tests, measurements)
        self.history = self.yearly = self.daily = None   # the indexes are not kept: each fleet holds its own series

    def _add_operator(self, op, rows, attached=False):
        """An operator's page: its series, and from today's objects (by the operator at launch, the only operator the
        objects dataset carries) the fleets, countries, mission and orbit of the satellites it launched."""
        if not attached:
            self._attach_history(op)
            if not op.has_history:
                return
        counts = Counter(kind(r) for r in rows)
        op.working_now, op.inactive_now = counts["w"], counts["i"]
        op.facts = _facts(rows, "operator_group_name" if op.launch_only else self.op_field) if rows else {}
        op.members = _members(rows)
        op.lit = _members([r for r in rows if kind(r) == "w"])
        op.fleets = Counter((f.kind, f.name) for r in rows if kind(r) == "w" for f in self._fleets_of(r))
        self.operators.append(op)

    def _fleets_of(self, r):
        """The constellation and systems (as Fleet objects) one payload belongs to, for an operator's page."""
        keys = ([("constellation", r["satellite_constellation_name"])] if r.get("satellite_constellation_name") else []) + \
            [("system", s) for s in r.get("satellite_system_names") or []]
        return [self._fleet_by_key[k] for k in keys if k in self._fleet_by_key]

    def _attach_history(self, f):
        """f's yearly series from fleet_yearly when published (an operator's also by operator at launch), else from
        history_yearly. Years run from the first with a non-zero figure to the latest; a missing year is 0."""
        if self.yearly:
            cells, years = self.yearly["cells"], self.yearly["years"]
            got = cells.get((YEARLY_KIND[f.kind], f.name), {})
            launch = cells.get(("launch_operator", f.name), {}) if f.kind == "operator" else {}
            seen = [y for d in (got, launch) for y, v in d.items() if any(v)]
            if not seen:
                return
            f.years = range(min(seen), years[-1] + 1)   # compact: well over a thousand operators per worker
            f.series = self._from_yearly(got, f.years)
            if self.daily:
                f.daily = self.daily["cells"].get((YEARLY_KIND[f.kind], f.name))
                if f.kind == "operator":
                    f.launch_daily = self.daily["cells"].get(("launch_operator", f.name))
            if f.kind == "operator":
                f.launch = self._from_yearly(launch, f.years)
            return
        if not self.history:
            return
        cells, years = self.history["cells"], self.history["years"]
        b = HISTORY_BREAKDOWN[f.kind]
        get = lambda m, k: cells.get((m, b, f.name, k), {})
        raw = {"w": get("in_orbit_end_of_year", "payload_working"), "i": get("in_orbit_end_of_year", "payload_inactive"),
               "add": get("entered_orbit", "payload"), "down": get("came_down", "payload")}
        seen = [y for got in raw.values() for y, v in got.items() if v]
        if not seen:
            return
        f.years = [y for y in years if y >= min(seen)]
        f.series = {key: [got.get(y, 0) for y in f.years] for key, got in raw.items()}

    @staticmethod
    def _from_yearly(got, years):
        """{w, i, add, down: [per year]} from fleet_yearly's (entered, came_down, in_orbit, working) per year; "in orbit,
        not working" is in orbit less working. Kept as compact integer arrays (4 bytes a figure, not a list's 8 plus
        the number) in one array per fleet (Packed), which index, sum and compare like lists."""
        zero = (0, 0, 0, 0)
        rows = [got.get(y, zero) for y in years]
        return Packed([r[3] for r in rows] + [r[2] - r[3] for r in rows] + [r[0] for r in rows] + [r[1] for r in rows],
                      len(rows))

    @staticmethod
    def _total_working(records, history):
        """All working satellites by the same rule as the headline: GCAT's latest year end (history_yearly's own
        total), else the tracker's."""
        if history:
            got = history["cells"].get(("in_orbit_end_of_year", "all", "all", "payload_working"), {})
            if got:
                return got.get(history["years"][-1], 0)
        return sum(1 for r in records if kind(r) == "w")

    def __len__(self):
        return len(self.fleets)

    def get(self, slug):
        return self._by_slug.get(slug)

    def of_kind(self, kind_):
        return [f for f in self.fleets if f.kind == kind_]

    def paths(self):
        """The section's addresses, for the sitemap."""
        return ([ROUTE] + ([f"{ROUTE}/{OPERATOR_LIST}"] if self.current else []) + ([PLANNED] if self.filings() and self.filings().rows else [])
                + [f"{ROUTE}/{f.slug}" for f in self.fleets + self.operators])

    def size(self):
        return sum(len(b) for b in self._fixed.values()) + self._cache_bytes

    def _cached(self, key, build):
        """The bytes for key from the least-recently-used cache, built (and kept) on a miss; the oldest entries leave
        once the cache passes PAGE_CACHE_BYTES. Rendering is deterministic, so a page built again has the same ETag."""
        body = self._cache.get(key)
        if body is not None:
            self._cache.move_to_end(key)
            return body
        body = build()
        self.renders += 1
        self._cache[key] = body
        self._cache_bytes += len(body)
        while self._cache_bytes > PAGE_CACHE_BYTES and len(self._cache) > 1:
            _, old = self._cache.popitem(last=False)
            self._cache_bytes -= len(old)
        return body

    def _fixed_page(self, key, build):
        if key not in self._fixed:
            self._fixed[key] = build()
            self.renders += 1
        return self._fixed[key]

    # -------------------------------------------------------------------------------------------- shared words
    def year_label(self, f):
        last = f.years[-1]
        return f"{last} {self.part}".strip()

    def as_of_text(self, f):
        if f.has_history and self.as_of:
            return f"{self.as_of.day} {self.as_of.strftime('%b %Y')}"
        return self.tracker_as_of_text()

    def tracker_as_of_text(self):
        return self.tle_as_of or (str(self.objects_generated_at or "")[:10])

    def count_source(self, f):
        return ("GCAT's catalogue" if f.has_history
                else "the tracker: satellites with public orbits")

    def credits(self, f):
        """The sources line: GCAT for history, status and organisations; the grouping's source; Space-Track and the
        caution for the orbit figures."""
        group = f.grouping or {}
        origin = group.get("grouping_origin")
        if origin == "manual" and group.get("definition_source_name"):
            grouping = (f"Grouping: SatTrack, from {esc(group['definition_source_name'])}"
                        + (f' (<a id="fleet-src-grouping" href="{esc(group["definition_source_url"])}">source</a>)' if group.get("definition_source_url") else "")
                        + f"; completed from GCAT. {CELESTRAK_CREDIT} for the other groups.")
        else:
            grouping = f"{CELESTRAK_CREDIT}, completed from GCAT."
        return sources_line(f'Working status, history, operators and missions: {GCAT_CREDIT}. '
                            f'{grouping} Orbits: {SPACE_TRACK_CREDIT}.')

    def citation(self, f):
        count = (f"{n(f.working)} working satellites at the end of {self.year_label(f)} (GCAT)" if f.has_history
                 else f"{n(f.working)} working satellites with public orbits (SatTrack tracker)")
        return (f'SatTrack, "{f.name}" ({KIND_LABEL[f.kind].lower()}{self.basis(f)}): {count}, data as of {self.as_of_text(f)}. '
                f"Sources: {GCAT_CREDIT}; {CELESTRAK_CREDIT}; {SPACE_TRACK_CREDIT}. {SITE}{ROUTE}/{f.slug}")

    def finding(self, f):
        if f.launch_only:
            still = f.launch_working or 0
            return (f"{esc(f.name)} no longer runs any satellite in GCAT's catalogue: the satellites it launched have "
                    "come down, stopped working or passed to other operators"
                    + (f"; {n(still)} of them still work, run by others." if still else "."))
        if f.has_history:
            ch = f.change
            change = ("the same as at the end of " if ch == 0 else (f"{n(ch)} more than at the end of " if ch and ch > 0
                      else f"{n(-ch)} fewer than at the end of ")) + str(f.years[-1] - 1) if ch is not None else ""
            rest = (f"; another {n(f.inactive)} in orbit no longer work" if f.inactive else "")
            basis = ((", counted by today's operator" if self.current else ", counted by the operator at launch")
                     if f.kind == "operator" else "")
            count = f"{n(f.working)} working satellites" if f.working else "no working satellites"
            return (f"{esc(f.name)} has {count} by GCAT's catalogue{basis}"
                    + (f", {change}" if change else "") + f"{rest}.")
        hosted = " carried on other operators' satellites" if f.hosted else ""
        rest = f", and {n(f.inactive)} that no longer work" if f.inactive else ""
        return (f"{esc(f.name)} has {n(f.working)} working satellites{hosted} with public orbits{rest}. "
                "SatTrack's yearly history does not cover it yet.")

    # -------------------------------------------------------------------------------------------- the satellites
    def take_past(self, past, fallen=None):
        """The satellites the tracker doesn't hold (fleet_past.Past) and the objects whose re-entry has a page
        (reentry_records.Records). Before any page is drawn."""
        self.past, self.fallen = past, fallen

    def _past_key(self, f):
        """An operator's are those it ran when they came down; for one that runs nothing today, those it launched."""
        return ("launch" if f.kind == "operator" and (f.launch_only or not self.today) else f.kind, f.name)

    def held(self, f):
        """The satellites of f the tracker holds (SATCAT numbers). With Full history they are those the figures over time
        count, so a page has one total (D-157), with any too new for GCAT and the largest piece of each that broke up."""
        if self.past is None:
            return f.members
        if f.kind != "operator" and not f.has_history:
            return [i for i in f.members if i not in self.past.other or i in self.past.broken]
        return [*self.past.held.get(self._past_key(f), ()), *(i for i in f.members if i in self.past.unseen or i in self.past.broken)]

    def has_past(self, f):
        return self.past is not None and self.list_rows is not None and self.past.has(*self._past_key(f))

    def has_list(self, f):
        return self.list_rows is not None and (len(self.held(f)) > 0 or self.has_past(f))

    def sats(self, f):
        """f's payloads from the list view's rows: [(satcat_id, name, status, launch day, orbit class, altitude km,
        operator, operator at launch, day it came down, page, group)], newest launch first (then the highest catalogue number), with
        those the tracker doesn't hold. page: 1 for a satellite's page, 2 for its re-entry's, 0 for neither. Built on each
        request, never kept: the largest (Starlink, over 11,000) takes a few milliseconds."""
        df = self.list_rows
        sub = df.loc[df["satcat_id"].isin(self.held(f))]
        broken, joined = (self.past.broken, self.past.joined) if self.past is not None else ((), ())
        out = []
        none = [None] * len(sub)
        if self.today:   # today's operator group, and the one at launch beside it
            ops, launch_ops = sub.get("current_operator_group_name", none), sub.get("operator_group_name", none)
        else:
            ops, launch_ops = sub.get("operator_name", none), none
        text = lambda v: v if isinstance(v, str) else ""
        for sid, name, status, orbit, mm, launch, operator, launch_op in zip(
                sub["satcat_id"], sub["object_name"], sub["operational_status"], sub["orbit_class"], sub["mean_motion"],
                sub.get("launch_date", none), ops, launch_ops):
            alt = altitude_km(mm)
            row = (int(sid), text(name), BROKE if sid in broken else "Working" if status == "Active" else "Not working", text(launch),
                   JOINED if sid in joined else text(orbit),
                   round(alt) if alt is not None and alt > 0 else None, text(operator))
            out.append((*row, text(launch_op) if self.today else "", "", 1, group_of(row[2], row[4])))
        if self.has_past(f):
            for x in self.past.of(*self._past_key(f)):
                page = 2 if x["status"] == DOWN and x["satcat_id"] and self.fallen is not None and x["satcat_id"] in self.fallen else 0
                out.append((x["satcat_id"], x["name"], x["status"], x["launch"], x["orbit"], None, x["operator"] if self.today else x["launch_operator"],
                            x["launch_operator"] if self.today else "", x["ended"], page, group_of(x["status"], x["orbit"])))
        out.sort(key=lambda r: (r[3], r[0] or 0), reverse=True)
        return out

    def sats_json(self, f):
        rows = self.sats(f)
        return json.dumps({"fleet": f.name, "count": len(rows),
                           "columns": ["satcat_id", "name", "status", "launch", "orbit", "alt_km", "operator", "launch_operator", "ended", "page", "group"],
                           "rows": rows}, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    def sats_csv(self, f):
        buf = io.StringIO()
        buf.write(f"# SatTrack, {f.name} ({KIND_LABEL[f.kind].lower()}): its payloads {'since 1957, in orbit or not' if self.past is not None else "in the tracker's catalogue"}, "
                  f"data as of {self.tracker_as_of_text()}. {SITE}{ROUTE}/{f.slug}\n")
        if f.kind == "operator" and (f.launch_only or not self.today):
            buf.write("# Satellites by the operator at launch" + (": the satellites it launched.\n" if self.today else
                      " (the only operator the tracker's catalogue names).\n"))
        buf.write(f"# Sources: {SPACE_TRACK_CREDIT} (names, catalogue numbers, orbits); {GCAT_CREDIT} (status, launch "
                  f"dates, operators); {CELESTRAK_CREDIT}. {CAUTION}\n")
        columns = (SATS_COLUMNS_TODAY if self.today else SATS_COLUMNS) + ((ENDED_COLUMN,) if self.past is not None else ())
        for col, definition in columns:
            buf.write(f"# {col}: {definition}\n")
        w = csv_mod.writer(buf, lineterminator="\n")
        w.writerow([c for c, _ in columns])
        for r in self.sats(f):
            w.writerow(["" if r[0] is None else r[0], *r[1:5], "" if r[5] is None else r[5], *r[6:8 if self.today else 7], *([r[8]] if self.past is not None else [])])
        return buf.getvalue().encode("utf-8")

    def sats_pane(self, f):
        """The Satellites tab (owner, 24 Dec 2026: "would it make sense to have a list of the satellites in a fleet
        somewhere?"): the first SATS_PAGE rows written here, readable with no script; static/pages/fleets.js loads the
        whole list (/fleets/<slug>/satellites.json) when the tab opens, then sorts and pages it. Each row opens the
        satellite's page; the CSV has every row with the columns' definitions."""
        rows = self.sats(f)
        groups = Counter(r[10] for r in rows)
        pieces = sum(1 for r in rows if r[2] == BROKE and r[9] == 1)   # GCAT counts these as debris, so no count here has them
        working, total = groups["working"], len(rows) - pieces
        head = "".join(f'<th data-key="{k}"{" class=fl-n" if k == "id" else ""}'
                       f'{" class=fl-wide" if k in ("orbit", "operator") else ""}>{label}</th>' for k, label in SATS_SORTS)
        body = "".join(self._sat_row(r) for r in rows[:SATS_PAGE])
        if f.kind != "operator":
            whose = ""
        elif f.launch_only and self.today:
            whose = " it launched, all now run by others or no longer working"
        elif self.today:
            whose = " it runs today"
        else:
            whose = " launched by it (the tracker's catalogue names the operator at launch)"
        gone = groups["gone"]
        if f.kind == "operator" and not f.launch_only and self.today and gone:
            whose = " it runs, or ran until they came down"
        said = and_list([f"{n(c)} {words}" for k, _, words in GROUPS if (c := groups[k] - (pieces if k == "broke" else 0)) or k == "working"])
        more_pieces = (f" {n(pieces)} more broke up and {'is' if pieces == 1 else 'are'} listed by the largest piece still in orbit." if pieces else "")
        count = (f"{n(total)} payloads{whose} in the tracker's catalogue, {n(working)} of them working (the tracker's count: satellites with public orbits)."
                 if not self.has_past(f) and len(groups) < 3 and not pieces else
                 f"{n(total)} {'payload' if total == 1 else 'payloads'}{whose}: {said}.{more_pieces}")
        kinds = [(k, label, groups[k]) for k, label, _ in GROUPS if groups[k]]
        filters = "" if len(kinds) < 2 or not set(groups) - {"working", "idle"} else (
            '<div class="fp-switch" id="fleet-sats-show" role="group" aria-label="Which satellites to list" hidden>' + "".join(
                f'<button type="button" id="fleet-sats-show-{k}" data-show="{k}" aria-pressed="{"true" if k == "all" else "false"}">{label} {n(c)}</button>'
                for k, label, c in [("all", "All", len(rows)), *kinds]) + "</div>")
        signal = self.past.signal[self._past_key(f)] if self.past is not None and f.has_history else 0
        if signal:
            count += (f" {n(signal)} of the working {'has' if signal == 1 else 'have'} finished {'its' if signal == 1 else 'their'} mission but still "
                      f"{'transmits' if signal == 1 else 'transmit'}, so the figures on the other tabs leave {'it' if signal == 1 else 'them'} out.")
        moved = (" Where another operator launched one, its name is under today's operator."
                 if self.today and any(r[7] and r[7] != r[6] for r in rows) else "")
        more = (f' The first {SATS_PAGE} are shown, newest launch first; <a id="fleet-sats-csv-more" '
                f'href="{ROUTE}/{f.slug}/satellites.csv">the CSV</a> has them all.' if len(rows) > SATS_PAGE else "")
        src = info("fleet-sats-src", f"Names, catalogue numbers and orbits: {SPACE_TRACK_CREDIT}. Status, launch dates, "
                   f"operators and everything about satellites no longer in orbit: {GCAT_CREDIT}. {CAUTION}")
        return (f'<section class="x-panel" id="fleet-sats-panel"><div class="x-phead"><h2>The satellites</h2>'
                f'<a class="x-chip" id="fleet-sats-csv" href="{ROUTE}/{f.slug}/satellites.csv" '
                f'download="sattrack-{f.key}-satellites.csv">Download this list (CSV)</a></div>'
                f'<p class="x-cap" id="fleet-sats-count">{count}{moved}{more} {src}</p>{filters}'
                f'<div class="fl-scroll"><table class="fl-table fl-sats" id="fleet-sats" data-src="{ROUTE}/{f.slug}/satellites.json" '
                f'data-count="{len(rows)}" data-page="{SATS_PAGE}"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
                '<div class="fl-pager" id="fleet-sats-pager" hidden>'
                '<button type="button" class="x-chip" id="fleet-sats-prev" hidden>Previous</button>'
                '<span id="fleet-sats-range"></span>'
                '<button type="button" class="x-chip" id="fleet-sats-next" hidden>Next</button></div></section>')

    @staticmethod
    def _sat_name(r, ident):
        """A satellite's name, as a link where it has a page: its own, or its re-entry's once it is down."""
        sid, name, page = r[0], esc(r[1] or (str(r[0]) if r[0] else "Unnamed")), r[9]
        return f'<a id="{ident}-{sid}" href="{SAT_ROUTE if page == 1 else FALL_ROUTE}{sid}">{name}</a>' if page else name

    def flown(self, f):
        """The first tab of a fleet with nothing working: what it flew (D-157). '' without the full history."""
        if f.working or not self.has_past(f):
            return ""
        rows = self.sats(f)
        verb = "launched" if f.launch_only else "flew"
        body = "".join(f'<tr><td class="fl-name">{self._sat_name(r, "fleet-flown")}</td><td class="fl-d">{esc(r[3]) or "–"}</td>'
                       f'<td>{r[2]}{f" {r[8]}" if r[8] else ""}</td></tr>' for r in rows[:SATS_FIRST])
        more = (f'<p class="x-cap">The newest {SATS_FIRST}. <a id="fleet-flown-all" href="#pane-fleet-sats">See all {n(len(rows))} satellites</a></p>'
                if len(rows) > SATS_FIRST else "")
        return (f'<section class="x-panel" id="fleet-flown"><div class="x-phead"><h2>The {"satellite" if len(rows) == 1 else f"{n(len(rows))} satellites"} it {verb}</h2></div>'
                f'<table class="fl-table fl-sats"><thead><tr><th>Name</th><th>Launched</th><th>Now</th></tr></thead><tbody>{body}</tbody></table>{more}</section>')

    def gone_line(self, f):
        """Under the headline of a fleet still working: how many are no longer in orbit, and the way to them."""
        if not f.working or not self.has_past(f):
            return ""
        gone = sum(1 for r in self.sats(f) if r[2] in GONE)
        return (f'<p class="fl-sub" id="fleet-gone">{n(gone)} more {"is" if gone == 1 else "are"} no longer in orbit. '
                '<a id="fleet-gone-list" href="#pane-fleet-sats">See every satellite, past and present</a></p>' if gone else "")

    @staticmethod
    def _sat_row(r):
        sid, name, status, launch, orbit, alt, operator, launch_op, ended, page, _ = r
        where = f"{esc(orbit)}{', ' + n(alt) + ' km' if alt is not None else ''}"
        if launch_op and launch_op != operator:   # sold or handed on: the operator at launch too, quietly
            operator_html = f'{esc(operator)}<small class="fl-from fl-launchop">launched by {esc(launch_op)}</small>'
        else:
            operator_html = esc(operator)
        when = f'<small class="fl-from fl-ended">{ended}</small>' if ended else ""
        none = "<span class=fl-none>–</span>"
        return (f'<tr><td class="fl-name">{FleetStore._sat_name(r, "fleet-sat")}</td>'
                f'<td class="fl-n">{none if sid is None else sid}</td><td>{status}{when}</td><td class="fl-d">{esc(launch) or "<span class=fl-none>–</span>"}</td>'
                f'<td class="fl-wide">{where}</td><td class="fl-wide">{operator_html}</td></tr>')

    # -------------------------------------------------------------------------------------------- the pages
    def page(self, f, shell):
        def build():
            name = profile_title(f.name) if self.has_profile(f) or self.short_page(f) else f.name
            title = f"{name}: {KIND_LABEL[f.kind].lower()}, working satellites and history · SatTrack"
            desc = re.sub(r"<[^>]+>", "", html.unescape(self.finding(f)))
            ruled = self.decisions(f)
            if ruled:   # the page lists regulators' decisions: its title and description say so, within their lengths
                longer = f"{name}: {KIND_LABEL[f.kind].lower()}, satellites, licences and history · SatTrack"
                title = longer if len(longer) <= TITLE_MOST else title
                also = " Also: its licences and " + (f"{len(ruled)} regulator decisions" if len(ruled) > 1 else "one regulator decision")
                also += ", with links to the FCC’s documents." if fcc_documents(ruled) else "."
                short = desc.split("; another ")[0].rstrip(".") + "."   # too long with it: the count, without the satellites no longer working
                desc = next((d + also for d in (desc, short) if len(d + also) <= ABOUT_MOST), desc)
            return shell.document(title, self.render(f), description=desc, canonical=f"{SITE}{ROUTE}/{f.slug}",
                                  script=SCRIPT, current="nav-orbit").encode("utf-8")
        return self._cached(("page", f.slug), build)

    def index_page(self, shell):
        title = "Fleets: constellations, satellite systems and operators · SatTrack"
        return self._fixed_page("", lambda: shell.document(
            title, self.render_index(), description=self.index_description(), canonical=f"{SITE}{ROUTE}",
            script=SCRIPT, current="nav-orbit").encode("utf-8"))

    def operator_list_page(self, shell):
        title = "Every operator: working satellites by today's operator · SatTrack"
        desc = (f"{n(len(self.operators))} operators with their working satellites, counted by today's operator, and by "
                "operator at launch beside it. Source: GCAT.")
        return self._fixed_page(OPERATOR_LIST, lambda: shell.document(
            title, self.render_operator_list(), description=desc, canonical=f"{SITE}{ROUTE}/{OPERATOR_LIST}",
            script=SCRIPT, current="nav-orbit").encode("utf-8"))

    def csv(self, f):
        def build():
            basis = self.basis(f)
            launch = bool(f.launch)
            lines = [f"# SatTrack, {f.name} ({KIND_LABEL[f.kind].lower()}{basis}): yearly figures, data as of {self.as_of_text(f)}",
                     f"# Source: {GCAT_CREDIT}; {CELESTRAK_CREDIT}. {SITE}{ROUTE}/{f.slug}",
                     "# working_end_of_year and not_working_end_of_year: payloads in Earth orbit on 31 December (the latest "
                     "year to the publication date); entered_orbit and came_down: payloads in the year"
                     + (". Columns starting launch_operator_: the same, counted by the operator at launch" if launch else ""),
                     "year,working_end_of_year,not_working_end_of_year,entered_orbit,came_down"
                     + (",launch_operator_working_end_of_year,launch_operator_not_working_end_of_year,"
                        "launch_operator_entered_orbit,launch_operator_came_down" if launch else "")]
            s, ls = f.series, f.launch
            lines += [f"{y},{s['w'][i]},{s['i'][i]},{s['add'][i]},{s['down'][i]}"
                      + (f",{ls['w'][i]},{ls['i'][i]},{ls['add'][i]},{ls['down'][i]}" if launch else "")
                      for i, y in enumerate(f.years)]
            return ("\n".join(lines) + "\n").encode("utf-8")
        return self._cached(("csv", f.slug), build)

    def daily_csv(self, f):
        """The daily chart's figures: a row for each day one of them changed, an operator's both ways side by side."""
        def build():
            sides = [f.daily] + ([f.launch_daily] if f.kind == "operator" else [])
            rows = [{d: tuple(v) for d, *v in zip(s["day"], s["w"], s["orbit"], s["launched"], s["down"])} if s else {}
                    for s in sides]
            cols = ("working", "in_orbit", "launched_total", "came_down_total")
            lines = [f"# SatTrack, {f.name} ({KIND_LABEL[f.kind].lower()}{self.basis(f)}): figures by day, to {day_text(self.daily_to)}",
                     f"# Source: {GCAT_CREDIT}; {CELESTRAK_CREDIT}. {SITE}{ROUTE}/{f.slug}",
                     "# One row for each day a figure changed; until the next row nothing changed. Payloads, at the end of the "
                     "day: working and in_orbit (Earth orbit); launched_total and came_down_total: so far"
                     + (". Columns starting launch_operator_: the same, counted by the operator at launch" if len(sides) > 1 else ""),
                     "# Where GCAT gives only a month or a year for an event, it counts on the first day of that month or year",
                     ",".join(["date", *cols] + ([f"launch_operator_{c}" for c in cols] if len(sides) > 1 else []))]
            now = [(0, 0, 0, 0)] * len(sides)
            for d in sorted(set().union(*rows)):
                now = [got.get(d, was) for got, was in zip(rows, now)]
                lines.append(",".join([dt.date.fromordinal(d).isoformat()] + [str(v) for side in now for v in side]))
            return ("\n".join(lines) + "\n").encode("utf-8")
        return self._cached(("daily", f.slug), build)

    def basis(self, f):
        """How an operator is counted, for citations and the CSV ('' for a constellation or system)."""
        if f.kind != "operator":
            return ""
        return ", by current operator" if self.current else ", by operator at launch"

    def tabs(self, f):
        keys = ([("now", "Now")] + ([("over", "Over time")] if f.has_history else [])
                + ([("sats", "Satellites")] if self.has_list(f) else []))
        # links to the panes, so they work without the page script; fleets.js turns them into tabs
        return ('<div class="x-tabrow"><div class="x-xtabs fl-tabs" role="tablist" aria-label="Views of this page">'
                + "".join(f'<a class="x-xtab{" x-on" if k == "now" else ""}" role="tab" id="tab-fleet-{k}" '
                          f'href="#pane-fleet-{k}" aria-controls="pane-fleet-{k}" '
                          f'aria-selected="{"true" if k == "now" else "false"}">{label}</a>' for k, label in keys)
                + "</div></div>")

    def headline(self, f):
        ch = f.change
        change = (f'<span class="fl-change" id="fleet-change">{esc(signed(ch))} since the end of {f.years[-2]}</span>'
                  if ch is not None and len(f.years) >= 2 else "")
        when = (f"end of {esc(self.year_label(f))}, {esc(self.count_source(f))}" if f.has_history
                else f"{esc(self.count_source(f))}, {esc(self.tracker_as_of_text())}")
        inactive = (f'<p class="fl-sub" id="fleet-inactive">{n(f.inactive)} more in orbit no longer work'
                    f'{"" if f.has_history else " (tracker)"}.</p>' if f.inactive else "")
        return (f'<div class="fl-head"><p class="fl-big"><b id="fleet-working">{n(f.working)}</b> '
                f'<span class="fl-unit">working satellites</span>{change}</p>'
                f'<p class="fl-when">{when}</p>{inactive}{self.gone_line(f)}{self.launch_basis(f)}{self.cite_figure(f)}</div>')

    def cite_figure(self, f):
        cite = (f"{f.name}: {n(f.working)} working satellites"
                + (f" at the end of {self.year_label(f)}" if f.has_history else " with public orbits")
                + f", data as of {self.as_of_text(f)}. Source: "
                + (GCAT_CREDIT if f.has_history else f"SatTrack tracker ({SPACE_TRACK_CREDIT}; {GCAT_CREDIT})")
                + f". {SITE}{ROUTE}/{f.slug}")
        return (f'<button type="button" class="x-chip fl-cite" id="fleet-cite-working" data-copy="{esc(cite)}" hidden>'
                'Copy this figure with its source</button>')

    def launch_basis(self, f):
        # the note the owner asked for (23 Dec 2026: "Current operator - but leave a note re. operator at launch"):
        # one quiet line, only when the count by operator at launch differs
        lw = f.launch_working
        return (f'<p class="fl-sub" id="fleet-launch-basis">By operator at launch: {n(lw)} working. Both counts, year '
                  f'by year, are in the table under <a id="fleet-launch-data" href="#fleet-table-toggle">Over time</a>.</p>'
                if lw is not None and lw != f.working else "")

    def who(self, f):
        x = f.facts
        rows = []
        if f.kind == "operator" and getattr(f, "fleets", None):
            top = sorted(f.fleets.items(), key=lambda kv: (-kv[1], kv[0][1].lower()))
            links = [f'<a id="fleet-op-fleet-{g.key}" href="{ROUTE}/{g.slug}">{esc(g.name)}</a> ({n(c)})'
                     for (k, name), c in top[:4] for g in [self._fleet_by_key_get(k, name)] if g]
            more = len(top) - len(links)
            if links:
                rows.append(("Fleets", and_list(links + ([f"{more} more"] if more > 0 else []))))
        if x.get("operators") and f.kind != "operator":
            names = [f"{esc(name)} ({n(c)})" for name, c in x["operators"]]
            more = x["operator_count"] - len(names)
            rows.append(("Operator" if x["operator_count"] == 1 else "Operators",
                         and_list(names + ([f"{more} more"] if more > 0 else []))))
        if x.get("owners"):
            names = [esc(owner_label(name, start=True)) for name, _ in x["owners"]]
            more = x["owner_count"] - len(names)
            rows.append(("Owner country" if x["owner_count"] == 1 else "Owner countries",
                         and_list(names + ([f"{more} more"] if more > 0 else []))))
        if x.get("purpose"):
            rows.append(("Mission", esc(x["purpose"])))
        if x.get("orbits"):
            orbit = and_list([esc(o) for o, _ in x["orbits"]])
            alt = f", middle altitude {n(x['altitude'])} km" if x.get("altitude") else ""
            rows.append(("Orbit", f"{orbit}{alt}"))
        flew = self.past.of(*self._past_key(f)) if not x and self.has_past(f) else []   # nothing in orbit today: about those it flew
        if flew:
            owners, purposes = (Counter(r[k] for r in flew if r[k]).most_common() for k in ("owner", "purpose"))
            if owners:
                more = len(owners) - 3
                rows.append(("Owner country" if len(owners) == 1 else "Owner countries",
                             and_list([esc(owner_label(name, start=True)) for name, _ in owners[:3]] + ([f"{more} more"] if more > 0 else []))))
            if purposes:
                rows.append(("Mission", esc(purposes[0][0])))
        first = x.get("first_year")
        if f.has_history and any(f.series["add"]):   # GCAT's first launch, though the satellite has come down since
            first = f.years[next(i for i, v in enumerate(f.series["add"]) if v)]
        if first:
            rows.append(("First launch", str(first)))
        if f.hosted:
            rows.append(("Carried on", "other operators' satellites (a hosted system)"))
        g = f.grouping or {}
        if g.get("definition_description"):
            src = (" " + info("fleet-src-definition", f'Source: <a id="fleet-src-definition" href="{esc(g["definition_source_url"])}">'
                                                       f'{esc(g.get("definition_source_name") or "publisher")}</a>')
                   if g.get("definition_source_url") else "")
            rows.append(("Definition", esc(g["definition_description"]) + src))
        dl = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows)
        heading = "What it runs and where they fly" if f.kind == "operator" else "Who runs it and where it flies"
        whose = "the satellites working today"
        if f.kind == "operator" and self.today and not f.launch_only:
            whose = f"the satellites {esc(f.name)} runs today"
        elif f.kind == "operator" and f.launch_only and self.today:
            whose = f"the satellites in orbit today that {esc(f.name)} launched, now run by others"
        elif f.kind == "operator":
            # the objects dataset carries each satellite's operator at launch only, so these facts are about the
            # satellites this operator launched (said so, plainly)
            whose = f"the satellites working today that {esc(f.name)} launched (the tracker's data names the operator at launch)"
            if not f.facts:
                whose = (f"the satellites in orbit today that {esc(f.name)} launched: there are none (the tracker's data "
                         "names the operator at launch)")
        if flew:
            return (f'<section class="x-panel" id="fleet-who"><div class="x-phead"><h2>Whose {"it was" if len(flew) == 1 else "they were"}, and what for</h2></div>'
                    f'<dl class="x-sat-dl fl-dl">{dl}</dl><p class="x-cap">Owner country, mission and launch: GCAT, for the satellites {esc(f.name)} '
                    f'{"launched" if f.launch_only else "flew"}.</p></section>')
        return (f'<section class="x-panel" id="fleet-who"><div class="x-phead"><h2>{heading}</h2></div>'
                + (f'<dl class="x-sat-dl fl-dl">{dl}</dl>' if dl else "")
                + f'<p class="x-cap">Operators and mission: GCAT, for {whose}. Owner countries: Space-Track, with '
                'GCAT\'s owner for Space-Track\'s CIS (USSR or Russia) and TBD objects. Orbit and '
                'altitude: today\'s element sets from Space-Track (middle altitude of the working satellites).</p></section>')

    def _fleet_by_key_get(self, kind_, name):
        return next((g for g in self.fleets if g.kind == kind_ and g.name == name), None)

    def globe_link(self, f):
        """"See these on the globe" at the top of the page, on every tab (owner, 23 Dec 2026: "have a see on globe
        button in easy reach"; 24 Dec 2026, on an operator page: "no click through to tracker"). An operator opens the
        tracker with its operator group picked (?operator=, the panel's Operator filter), which is the operator at
        launch, the only one the tracker's catalogue names: said beside the button when today's count differs. No
        button where the tracker would show none of its satellites."""
        if f.kind == "operator":
            # the tracker's Operator filter is today's operator when the objects dataset names it: an operator that
            # runs nothing today has nothing there
            if not (f.working_now or f.inactive_now) or (f.launch_only and self.today):
                return ""
            globe = f"{TRACKER}?operator={quote(f.name)}" + ("" if f.working_now else "&status=All")
            note = ('<span class="fl-from" id="fleet-globe-basis">the satellites it launched</span>'
                    if not self.today and f.launch_working is not None and f.launch_working != f.working else "")
        elif f.kind in TRACKER_FIELD:
            globe, note = f"{TRACKER}?{TRACKER_FIELD[f.kind]}={quote(f.name)}", ""
        else:
            return ""
        return (f'<div class="x-sat-actions fl-top"><a class="x-cta" id="fleet-open-globe" href="{esc(globe)}">'
                f'See these on the globe</a>{note}</div>')

    def what(self, kind_, ident="fleet-what"):
        """A word's definition, its source behind a small ⓘ (owner, 23 Dec 2026: "a clickable hovertext info bubble at
        most"). With no script the source shows as a line; static/pages/fleets.js turns it into the bubble."""
        d = DEFINITIONS[kind_]
        return (f'<p class="fl-what" id="{ident}"><b>{KIND_LABEL[kind_]}:</b> {esc(d["text"])} '
                + info(f"{ident}-src", f'Source: <a id="{ident}-src" href="{esc(d["url"])}">{esc(d["source"])}</a>') + '</p>')

    def has_daily(self, f):
        return bool(f.launch_daily if f.launch_only else f.daily)

    def daily_chart(self, f):
        """Over time by day (owner, 27 Dec 2026: "per day growth (cumulative) rather than by year"): launched so far as
        a line above what is in orbit, working and not. The figures as a table stay by year end; every day is in the CSV."""
        s = f.launch_daily if f.launch_only else f.daily
        day, w, orbit, launched, down = (s[k] for k in ("day", "w", "orbit", "launched", "down"))
        peak = max(range(s.n), key=lambda i: (w[i], -day[i]))
        steps = [b - a for a, b in zip([0, *launched[:-1]], launched)]
        most = max(range(s.n), key=lambda i: (steps[i], day[i]))
        bits = [f"{n(launched[-1])} launched so far" + (f", {n(down[-1])} of them came down" if down[-1] else "")]
        if w[peak]:
            bits.append(f"most working at once: {n(w[peak])}, first on {day_text(day[peak])}")
        if steps[most] > 1 and steps.count(steps[most]) == 1:   # only a day that stands alone
            bits.append(f"most launched in one day: {n(steps[most])} on {day_text(day[most])}")
        epoch = dt.date(1970, 1, 1).toordinal()
        data = {"days": [d - epoch for d in day], "to": self.daily_to - epoch, "w": list(w),
                "i": [o - v for o, v in zip(orbit, w)], "launched": list(launched), "down": list(down)}
        since = dt.date.fromordinal(day[0]).strftime("%B %Y")
        title = (f"Satellites it launched, day by day since {since}" if f.launch_only
                 else f"Satellites launched, in orbit and working, day by day since {since}")
        return (f'<section class="x-panel" id="fleet-chart-panel"><div class="x-phead"><h2>{esc(title)}</h2>'
                '<div class="x-legend"><span><i class="x-sw fl-sw-launched"></i>Launched so far</span><span><i class="x-sw fl-sw-w">'
                '</i>Working</span><span><i class="x-sw fl-sw-i"></i>In orbit, not working</span></div></div>'
                f'<div class="fl-chart" id="fleet-chart" data-daily="{esc(json.dumps(data, separators=(",", ":")))}">'
                '<p class="x-cap fl-nojs">The chart is drawn by the page\'s script; the year-end figures are in the table below.</p></div>'
                f'<p class="x-cap" id="fleet-chart-finding">{"; ".join(bits)}.</p>'
                f'<details class="x-how"><summary>How this is counted</summary><p>{esc(HOW_DAILY)}</p></details>'
                f'{self.yearly_table(f)}<div class="x-sat-actions fl-chart-actions"><a class="x-chip" id="fleet-daily-csv" '
                f'href="{ROUTE}/{f.slug}/daily.csv" download="sattrack-{f.key}-daily.csv">Download this chart\'s data (CSV)</a></div>'
                f'{self.cite_line(f)}</section>')

    def over_time(self, f):
        if self.has_daily(f):
            return self.daily_chart(f)
        s = f.launch if f.launch_only else f.series   # an operator with nothing today: the satellites it launched
        peak = max(range(len(f.years)), key=lambda i: (s["w"][i], f.years[i]))
        most_add = max(range(len(f.years)), key=lambda i: (s["add"][i], -f.years[i]))
        down_total = sum(s["down"])
        most_down = max(range(len(f.years)), key=lambda i: (s["down"][i], -f.years[i]))
        bits = [f"Most working at a year end: {n(s['w'][peak])} in {f.years[peak]}",
                f"most added in one year: {n(s['add'][most_add])} in {f.years[most_add]}"]
        if down_total:
            bits.append(f"most came down: {n(s['down'][most_down])} in {f.years[most_down]}")
        data = {"years": list(f.years), "w": list(s["w"]), "i": list(s["i"]), "add": list(s["add"]), "down": list(s["down"]),
                "part": self.part}
        title = (f"Satellites it launched, in orbit at each year end since {f.years[0]}, and each year's flows"
                 if f.launch_only else f"Satellites in orbit at each year end since {f.years[0]}, and each year's flows")
        return (f'<section class="x-panel" id="fleet-chart-panel"><div class="x-phead"><h2>{esc(title)}</h2>'
                '<div class="x-legend"><span><i class="x-sw fl-sw-w"></i>Working</span><span><i class="x-sw fl-sw-i"></i>'
                'In orbit, not working</span><span><i class="x-sw fl-sw-add"></i>Entered orbit</span>'
                '<span><i class="x-sw fl-sw-down"></i>Came down</span></div></div>'
                f'<div class="fl-chart" id="fleet-chart" data-series="{esc(json.dumps(data, separators=(",", ":")))}">'
                '<p class="x-cap fl-nojs">The chart is drawn by the page\'s script; every figure is in the table under Data.</p></div>'
                f'<p class="x-cap" id="fleet-chart-finding">{"; ".join(bits)}.</p>'
                f'<details class="x-how"><summary>How this is counted</summary><p>{esc(HOW_WORKING)}</p></details>'
                f'{self.yearly_table(f)}{self.chart_actions(f)}{self.cite_line(f)}</section>')

    def yearly_table(self, f):
        """The chart's figures as a table, behind "Show as table" under the chart (owner, 24 Dec 2026: the Data tab's
        content moves next to what it describes). A native <details>: opens by click, tap or keyboard, with no script.
        An operator's table has a last column, working by operator at launch; the CSV carries every figure both ways."""
        # an operator with nothing today shows what its chart shows: the satellites it launched, by operator at launch
        s, launch = (f.launch, None) if f.launch_only else (f.series, f.launch)
        rows = "".join(f"<tr><td>{y}{' <small class=fl-part>' + esc(self.part) + '</small>' if i == len(f.years) - 1 and self.part else ''}</td>"
                       f"<td class=fl-n>{n(s['w'][i])}</td><td class=fl-n>{n(s['i'][i])}</td><td class=fl-n>{n(s['add'][i])}</td>"
                       f"<td class=fl-n>{n(s['down'][i])}</td>"
                       + (f"<td class=fl-n>{n(launch['w'][i])}</td>" if launch else "") + "</tr>"
                       for i, y in reversed(list(enumerate(f.years))))
        launch_head = ('<th class="fl-n" id="fleet-launch-col">Working at year end, by operator at launch</th>'
                       if launch else "")
        if f.launch_only:
            launch_cap = ('<p class="x-cap" id="fleet-basis-note">Counted by the operator that launched them; '
                          'the CSV has every figure both ways.</p>')
        elif launch:
            launch_cap = ('<p class="x-cap" id="fleet-basis-note">Counted by today\'s operator; the last column counts '
                          'the same satellites by the operator that launched them. The CSV has every figure both ways.</p>')
        else:
            launch_cap = ""
        # beside the daily chart the table is the year ends, with its own CSV
        daily = self.has_daily(f)
        label = "Show year-end figures as a table" if daily else "Show as table"
        own_csv = self.chart_actions(f, "Download these yearly figures (CSV)") if daily else ""
        return (f'<details class="x-how fl-astable" id="fleet-table-toggle"><summary id="fleet-show-table">{label}</summary>'
                f'<div class="fl-scroll"><table class="fl-table{" fl-six" if launch else ""}" id="fleet-yearly"><thead><tr><th>Year</th>'
                '<th class="fl-n">Working at year end</th><th class="fl-n">In orbit, not working</th><th class="fl-n">Entered orbit</th>'
                f'<th class="fl-n">Came down</th>{launch_head}</tr></thead><tbody>{rows}</tbody></table></div>{launch_cap}{own_csv}</details>')

    def chart_actions(self, f, label="Download this chart's data (CSV)"):
        return (f'<div class="x-sat-actions fl-chart-actions"><a class="x-chip" id="fleet-csv" href="{ROUTE}/{f.slug}.csv" '
                f'download="sattrack-{f.key}-yearly.csv">{esc(label)}</a></div>')

    def cite_line(self, f):
        """One quiet line: "Cite this page", the citation behind its ⓘ (with no script, a plain line), and the copy
        buttons (shown by the page script, so they never do nothing)."""
        cite = esc(self.citation(f))
        return ('<p class="x-cap fl-citeline" id="fleet-cite-line">Cite this page '
                f'{info("fleet-cite", f"<span id=fleet-citation>{cite}</span>", label="Citation")} '
                '<button type="button" class="x-chip fl-cite" id="fleet-copy-cite" data-copy-from="fleet-citation" hidden>Copy citation</button> '
                f'<button type="button" class="x-chip fl-cite" id="fleet-copy-link" data-copy="{SITE}{ROUTE}/{f.slug}" hidden>Copy link</button></p>')

    def data_link(self):
        """One quiet way to everything else (owner, 24 Dec 2026, recommendation A): the site's Data entry. Until the
        Data section exists it is the Sources page, the top bar's Data menu's first entry, so it never leads nowhere."""
        return '<p class="x-cap fl-alldata"><a id="fleet-all-data" href="/sources">All SatTrack data \u203a</a></p>'

    def has_profile(self, f):
        return self.profiles is not None and (f.kind, f.name) in self.profiles

    def decisions(self, f):
        """The regulators' decisions a fleet's page lists: only a full page lists them."""
        return decisions_of(f.name) if self.has_profile(f) else []

    def lists_fcc_decisions(self):
        """Does any fleet's page link to a decision on the FCC's own site?"""
        return any(fcc_documents(self.decisions(f)) for f in self.fleets + self.operators)

    def slug_of(self, key):
        """The address under /fleets of (kind, name), or None when it has no page."""
        if not hasattr(self, "_slug_by_key"):
            self._slug_by_key = {(f.kind, f.name): f.slug for f in self.fleets + self.operators}
        return self._slug_by_key.get(key)

    def switcher(self, f):
        """Every fleet with a full page in one drop-down, by kind and largest first, to go straight from one to the next
        (owner, 28 Dec 2026: "really useful"). It needs the page's script; the breadcrumb leads to the same fleets without."""
        def group(kind_):
            rows = sorted(((self.profiles.peers[(g.kind, g.name)]["working"] if self.has_profile(g) else g.working, g)
                           for g in self.fleets + self.operators if g.kind == kind_ and (self.has_profile(g) or self.short_page(g))),
                          key=lambda row: (-row[0], row[1].name))
            options = "".join(f'<option value="{ROUTE}/{esc(g.slug)}"{" selected" if g is f else ""}>{esc(profile_title(g.name))}, '
                              f'{n(working)}</option>' for working, g in rows)
            return f'<optgroup label="{KIND_PLURAL[kind_]}">{options}</optgroup>' if rows else ""
        return ('<div class="fp-place fp-fleets fp-js"><select id="fp-fleet" autocomplete="off" aria-label="Choose a fleet">'
                + "".join(map(group, KIND_PLURAL)) + "</select></div>")

    def render_profile(self, f):
        """The full page (D-134; app/core/fleet_profile_pages.py), with what this module already writes for every fleet:
        the daily chart and its downloads, who runs it, the satellites list, the citation, the definition and the credits."""
        page = ProfilePage(self, f, self.profiles.get((f.kind, f.name)), info)
        over = (self.over_time(f) if f.has_history else self.cite_line(f)) + self.launch_basis(f) + self.cite_figure(f)
        note = (f'<p class="x-cap" id="fleet-operator-note">{esc(OPERATOR_NOTE_CURRENT if self.current else OPERATOR_NOTE)}</p>'
                if f.kind == "operator" else "")
        config = esc(json.dumps(page.config(profile_globe_config(), f.slug), separators=(",", ":"), ensure_ascii=False))
        return self.framed(f, page.hero(self.globe_link(f), self.switcher(f)),
                           page.sections(self.sats_pane(f) if self.has_list(f) else "", over, self.who(f) + note), f' data-config="{config}"')

    def framed(self, f, hero, panes, config):
        """The full pages' frame: the breadcrumb, the top, and [(key, label, html)] one section at a time."""
        tabs = "".join(f'<a class="x-xtab{" x-on" if i == 0 else ""}" role="tab" id="tab-fleet-{k}" href="#pane-fleet-{k}" '
                       f'aria-controls="pane-fleet-{k}" aria-selected="{"true" if i == 0 else "false"}">{label}</a>'
                       for i, (k, label, _) in enumerate(panes))
        body = "".join(f'<div class="x-tabpane fl-pane fp-pane" id="pane-fleet-{k}" role="tabpanel" aria-labelledby="tab-fleet-{k}">{html_}</div>'
                       for k, _, html_ in panes)
        crumbs = (f'<div class="x-crumbs"><a id="fleet-crumb-section" href="/in-orbit">In orbit</a> <span>/</span> <a id="fleet-crumb-index" href="{ROUTE}">Fleets</a> <span>/</span> '
                  f'<a id="fleet-crumb-kind" href="{self.kind_href(f.kind)}">{KIND_PLURAL[f.kind]}</a></div>')
        return (f'<div class="x-frame"><main class="x-page x-sat fl-page fp" id="page-fleet" data-slug="{esc(f.slug)}"{config}>{crumbs}'
                f'{hero}<div class="x-tabrow fp-tabrow"><div class="x-xtabs fl-tabs" role="tablist" aria-label="Views of this page">'
                f'{tabs}</div></div><p class="x-cap fp-js" id="fp-message" role="status" hidden></p>{body}{self.what(f.kind)}{self.data_link()}'
                f'{self.credits(f)}</main></div><script type="module" src="{profile_script_url()}"></script>')

    def own_fleets(self, f):
        """[(fleet, how many of the operator's working satellites are in it)]: those with a page, but not equipment hosted
        aboard other fleets' satellites."""
        if f.kind != "operator" or not getattr(f, "fleets", None):
            return []
        got = [(self._fleet_by_key_get(*key), count) for key, count in f.fleets.items()]
        return sorted(((g, c) for g, c in got if g and not g.hosted), key=lambda gc: (-gc[1], gc[0].name))[:4]

    def short_page(self, f):
        """The dataset's entry for an operator that has no record of its own (D-134): nearly all of its satellites are in
        one fleet that has a page, or none has a public orbit. None for every other fleet."""
        if f.kind != "operator" or self.profiles is None or self.has_profile(f):
            return None
        o = self.profiles.operators.get(f.name)
        if o and o["main_fleet_name"] and (o["main_fleet_kind"], o["main_fleet_name"]) not in self.profiles:
            return None
        return o

    def render_operator(self, f, o):
        """An operator's short page, in the full pages' form: who it is, the fleet it runs and the way into that fleet's
        page, whatever else it flies, its count over time and its satellites."""
        main = self._fleet_by_key_get(o["main_fleet_kind"], o["main_fleet_name"]) if o["main_fleet_name"] else None
        page = ProfilePage(self, main, self.profiles.get((main.kind, main.name)), info) if main else None
        name, up, org = esc(profile_title(f.name)), o["working_with_public_orbit"], organisation(f.name, o, f.facts.get("owners", []))
        if main:
            fleet, count = esc(profile_title(main.name)), o["main_fleet_working"]
            say = ("All" if count == up else "Nearly all" if count >= .97 * up else "Most") + f" of its working satellites are {fleet}"
            words = f"So the {fleet} page is where its story is: growth, orbits, launches, passes over you and risks."
            go = f'<a class="fp-go" id="fleet-main" href="{ROUTE}/{esc(main.slug)}">Open the {fleet} page</a>'
            globe = '<div class="fp-globe fp-js" id="fp-globe" aria-hidden="true"><canvas></canvas><canvas></canvas></div>'
            others = [r for r in self.sats(f) if r[2] == "Working" and r[9] == 1 and r[0] not in set(main.members)] if self.has_list(f) else []
        else:
            say = f"{n(f.working)} working satellites, {'none' if not up else f'only {n(up)}'} with a public orbit"
            words = ("Their orbits aren’t in the public catalogue, so there is no map, coverage or pass to show. The count comes from "
                     "Jonathan McDowell’s catalogue, GCAT, which follows launches and official statements.")
            go = globe = ""
            others = []
        change = f.change if f.has_history else None
        figures = [(n(f.working), "working satellites")] + ([("0" if not change else f"{'+' if change > 0 else '−'}{n(abs(change))}", "this year")] if change is not None else [])
        hero = (f'<header class="fp-hero">{globe}<div class="fp-lead">{self.switcher(f)}<h1>{name}</h1><p class="fp-say">{say}</p>'
                f'<p>{words}</p><dl class="fp-figures">' + "".join(f"<div><dd>{v}</dd><dt>{label}</dt></div>" for v, label in figures)
                + f'</dl>{f"""<p class="fp-fine">{esc(org)}.</p>""" if org else ""}{go}{self.globe_link(f) if up else ""}</div></header>')
        panes = []
        if main:
            rest = ""
            if others:
                shown = "".join(f'<li><a href="{SAT_ROUTE}{r[0]}">{esc(r[1] or str(r[0]))}</a>{f", launched {r[3][:4]}" if r[3] else ""}</li>' for r in others[:12])
                more = f'<p class="fp-fine">And {n(len(others) - 12)} more, in the Satellites section.</p>' if len(others) > 12 else ""
                rest = (f'<section class="fp-block" id="fleet-others"><h2>What else it flies</h2><p>{n(len(others))} working {"satellite is" if len(others) == 1 else "satellites are"} '
                        f'not in {fleet}.</p><ul class="fp-others">{shown}</ul>{more}</section>')
            panes.append(("runs", "What it flies", f'<section class="fp-block"><h2>Inside the {fleet} page</h2>{page.lead_in()}</section>{rest}'))
        over = (self.over_time(f) if f.has_history else self.cite_line(f)) + self.launch_basis(f) + self.cite_figure(f)
        note = f'<p class="x-cap" id="fleet-operator-note">{esc(OPERATOR_NOTE_CURRENT if self.current else OPERATOR_NOTE)}</p>'
        panes.append(("over", "Over time", over + self.who(f) + note))
        if self.has_list(f):
            panes.append(("sats", "Satellites", self.sats_pane(f)))
        config = f' data-config="{esc(json.dumps(page.config(profile_globe_config(), main.slug), separators=(",", ":"), ensure_ascii=False))}"' if main else ""
        return self.framed(f, hero, panes, config)

    def render(self, f):
        if self.has_profile(f):
            return self.render_profile(f)
        if o := self.short_page(f):
            return self.render_operator(f, o)
        crumbs = (f'<div class="x-crumbs"><a id="fleet-crumb-section" href="/in-orbit">In orbit</a> <span>/</span> <a id="fleet-crumb-index" href="{ROUTE}">Fleets</a> <span>/</span> '
                  f'<a id="fleet-crumb-kind" href="{self.kind_href(f.kind)}">{KIND_PLURAL[f.kind]}</a></div>')
        tag = f'<span class="fl-tag">{KIND_LABEL[f.kind]}{" · hosted" if f.hosted else ""}</span>'
        note = (f'<p class="x-cap" id="fleet-operator-note">{esc(OPERATOR_NOTE_CURRENT if self.current else OPERATOR_NOTE)}</p>'
                if f.kind == "operator" else "")
        # no Data tab (owner, 24 Dec 2026: "Happy with recommendation A"): the yearly figures, their CSV and the
        # citation sit under the chart; a fleet with no history has its citation under Now
        panes = [("now", self.headline(f) + self.flown(f) + self.who(f) + ("" if f.has_history else self.cite_line(f)))]
        if f.has_history:
            panes.append(("over", self.over_time(f)))
        if self.has_list(f):
            panes.append(("sats", self.sats_pane(f)))
        body = "".join(f'<div class="x-tabpane fl-pane" id="pane-fleet-{k}" role="tabpanel" aria-labelledby="tab-fleet-{k}">'
                       f'{html_}</div>' for k, html_ in panes)
        return (f'<div class="x-frame"><main class="x-page x-sat fl-page" id="page-fleet" data-slug="{esc(f.slug)}">{crumbs}'
                f'<h1 class="x-ptitle">{esc(f.name)}</h1>{tag}<p class="x-finding" id="fleet-finding">{self.finding(f)}</p>'
                f'{note}{self.globe_link(f)}{self.tabs(f)}{body}{self.what(f.kind)}{self.data_link()}{self.credits(f)}</main></div>')

    def kind_href(self, kind_):
        """Where a page's breadcrumb for its kind goes: every operator's list when there is one, else the index's tab."""
        if kind_ == "operator" and self.current:
            return f"{ROUTE}/{OPERATOR_LIST}"
        return f"{ROUTE}#pane-fleet-{kind_}s"

    # -------------------------------------------------------------------------------------------- the index
    def index_description(self):
        biggest = max(self.fleets, key=lambda f: (f.working, f.name), default=None)
        if not biggest:
            return "Constellations, satellite systems and operators, with their working satellites and history."
        licences = ", FCC licence decisions" if self.lists_fcc_decisions() else ""
        return (f"{len(self.of_kind('constellation'))} constellations and {len(self.of_kind('system'))} satellite systems, "
                f"with working satellites, yearly history{licences} and sources. The largest, {biggest.name}, has "
                f"{n(biggest.working)} working satellites.")

    def _spark(self, f):
        vals = f.trend()
        if not vals or max(vals) <= 0:
            return '<span class="fl-none">no history yet</span>'
        top, w, h = max(vals), 100, 24
        step = w / len(vals)
        pts = " ".join(f"{x:.1f},{h - 2 - v / top * (h - 4):.1f}" for i, v in enumerate(vals)
                       for x in (i * step, (i + 1) * step))
        first = f.years[-1] - len(vals) + 1   # the first of the line's years (zeros before the fleet's first year)
        # data-*: the figures the page script's hover card reads (static/pages/fleets.js)
        return (f'<svg class="fl-spark" viewBox="0 0 {w} {h}" preserveAspectRatio="none" role="img" tabindex="0" '
                f'id="fleet-spark-{f.key}" data-name="{esc(f.name)}" data-first="{first}" data-w="{",".join(str(v) for v in vals)}" '
                f'aria-label="{esc(f.name)}: working satellites at each year end, {first} to {f.years[-1]}: peak {n(top)}. '
                f'Use the arrow keys to step through the years.">'
                f'<polyline points="{pts}"/><line class="fl-spark-at" x1="0" x2="0" y1="0" y2="{h}" visibility="hidden"/></svg>')

    def _table(self, kind_, fleets, table_id=None, spark=True, launch=False, figures=None):
        """A league table, largest first. spark: the small yearly line (the index); launch: a column with the count by
        operator at launch (every operator's list). figures: (working, change) of a fleet, when not GCAT's yearly
        count: the index's, by the names people use."""
        head = ('<thead><tr><th data-sort="name">Name</th><th class="fl-n" data-sort="working">Working</th>'
                f'<th class="fl-n" data-sort="change">Change in {self._last_year()}</th>'
                '<th class="fl-n fl-wide" data-sort="inactive">In orbit, not working</th>'
                + ('<th class="fl-n fl-wide" data-sort="launch">Working, by operator at launch</th>' if launch else "")
                + (f'<th class="fl-wide">{self._trend_label()}</th>' if spark else "") + '</tr></thead>')
        rows = []
        get = figures or (lambda f: (f.working, f.change))
        for f in sorted(fleets, key=lambda f: (-get(f)[0], f.name.lower(), f.name)):
            working, ch = get(f)
            label = profile_title(f.name) if figures else f.name
            name = f'<a id="fleet-link-{f.key}" href="{ROUTE}/{f.slug}">{esc(label)}</a>'
            mark = "" if f.has_history or (figures and self.has_profile(f)) else '<sup class="fl-mark" title="Tracker count: satellites with public orbits">†</sup>'
            hosted = ' <span class="fl-none">hosted</span>' if f.hosted else ""
            lw = f.launch_working or 0
            rows.append(f'<tr data-name="{esc(f.name.lower())}" data-working="{working}" data-change="{ch if ch is not None else ""}" '
                        f'data-inactive="{f.inactive}"' + (f' data-launch="{lw}"' if launch else "")
                        + f'><td class="fl-name">{name}{mark}{hosted}</td>'
                        f'<td class="fl-n">{n(working)}</td>'
                        f'<td class="fl-n">{esc(signed(ch)) if ch is not None else "<span class=fl-none>–</span>"}</td>'
                        f'<td class="fl-n fl-wide">{n(f.inactive)}</td>'
                        + (f'<td class="fl-n fl-wide">{n(lw)}</td>' if launch else "")
                        + (f'<td class="fl-wide">{self._spark(f)}</td>' if spark else "") + '</tr>')
        return (f'<div class="fl-scroll"><table class="fl-table fl-league" id="{table_id or "fleet-table-" + kind_}">{head}'
                f'<tbody>{"".join(rows)}</tbody></table></div>')

    def operator_note(self):
        """The operators' basis, for the index and every operator's list (the owner's note re. operator at launch)."""
        if not self.current:
            return OPERATOR_NOTE
        differ = (f" Counted by the operator at launch instead, {n(self.basis_differ)} operators' figures differ; "
                  "every operator's page gives both." if self.basis_differ else "")
        return OPERATOR_NOTE_CURRENT + differ

    def _last_year(self):
        return str(self.as_of.year) if self.as_of else "the year"

    def _trend_label(self):
        if not self.as_of:
            return "Trend"
        return f"{self.as_of.year - TREND_YEARS + 1} to {self.as_of.year}"

    def figures(self, f):
        """(working satellites, change since New Year or None) as the fleet's own page gives them: the full page's, else
        GCAT's yearly count, else the tracker's."""
        if self.has_profile(f):
            p = self.profiles.peers[(f.kind, f.name)]
            return p["working"], p["working_change_this_year"]
        return f.working, f.change

    def index_operators(self):
        """The operators the index lists: the largest by today's operator, else (older data) every one with a page."""
        rows = sorted(self.operators, key=lambda f: (-f.working, f.name.lower(), f.name))[:INDEX_OPERATORS if self.current else None]
        return sorted(rows, key=lambda f: (-self.figures(f)[0], f.name.lower(), f.name))

    def definition(self, kind_):
        return DEFINITIONS[kind_]

    def plural(self, kind_):
        return KIND_PLURAL[kind_]

    def heading(self, kind_, count):
        return self._heading(kind_, count)

    def league(self, kind_, rows):
        return self._table(kind_, rows, figures=self.figures)

    def entry(self):
        return Entry(self, info)

    def filings(self):
        """The US satellite filings matched to these fleets (D-151; app/core/fleet_filings.py), or None without them.
        Worked out once for each copy of the filings."""
        ix = fcc_filings.index()
        if ix is None or not ix.count:
            return None
        if getattr(self, "_filings", (None, None))[0] != ix.sha:
            self._filings = (ix.sha, FleetFilings(self, ix, info, facts()["fleets"]))
        return self._filings[1]

    def tower(self, f):
        """What a fleet may fly and has asked for, with its script, on its page; "" when no filing or licence says."""
        got = self.filings()
        html_ = got.tower(f) if got else ""
        return html_ + filings_script() if html_ else ""

    def planned_page(self, shell):
        return self._fixed_page("planned", lambda: document_of(shell, self.filings(), SCRIPT).encode("utf-8"))

    def render_index(self):
        notes = {
            "constellation": "Groups from CelesTrak, completed from GCAT.",
            "system": "Groups from CelesTrak, completed from GCAT. A hosted system is a payload carried on other "
                      "operators' satellites.",
            "operator": (f"The {min(INDEX_OPERATORS, len(self.operators))} operators with the most working satellites. "
                         if self.current else "The 30 operators with the most satellites ever. ") + self.operator_note(),
        }
        more = (f'<p class="x-sat-actions"><a class="x-chip" id="fleet-all-operators" href="{ROUTE}/{OPERATOR_LIST}">'
                f'All {n(len(self.operators))} operators</a></p>' if self.current else "")
        when = f"Working at the end of {esc(self._last_year())} {esc(self.part)}, change against the year before."
        if self.profiles is not None:
            when = f"Working satellites on {esc(self.profiles.as_of_text)}, change since New Year."
        foot = (f'<p class="x-cap" id="fleet-count-note">{when} † The tracker\'s count (public orbits only).</p>'
                + sources_line(f'Working status, history and operators: {GCAT_CREDIT}. '
                               f'{CELESTRAK_CREDIT}, completed from GCAT. Orbits: {SPACE_TRACK_CREDIT}.'))
        return self.entry().render(self._stations(), more, notes, foot)

    def _stations(self):
        """Space stations, pinned above the fleets (owner, 24 Dec 2026: "Space stations is far too hidden"): always
        shown, since the ISS and Tiangong are always up; it opens the tracker's Space stations only filter (D-103's
        quick link, CelesTrak's station list, flag_space_station: D-043)."""
        stations = (get_app_data()["data"].get("fleet_stations") or {})
        href = stations.get("href") or "/sat_visualisation?stations=1"
        count = (f'<span class="fl-pin-n">{n(stations["working"])} working</span>' if stations.get("working") else "")
        return (f'<a class="fl-pin" id="fleet-stations" href="{esc(href)}"><span class="fl-pin-ic" aria-hidden="true"></span>'
                '<span class="fl-pin-txt"><b>Space stations</b><span>The ISS, Tiangong and the crews on board, live on '
                f'the globe</span></span>{count}<span class="fl-pin-go">On the globe ›</span></a>')

    COMPARE = {"constellation": ("fleet-more-constellations", "/in-orbit/constellations"),
               "system": ("fleet-more-systems", "/in-orbit/systems")}

    def _heading(self, k, count):
        """A tab's heading with its count, and for constellations and systems the way to compare them all in History on
        the right, a text link like the stations card's (owner, 24 Dec 2026: "move the compare links into the tab
        headings - make sure not to stack different controls on top of each other")."""
        if k not in self.COMPARE:
            return f'<h2 class="fl-h2">{KIND_PLURAL[k]}</h2>'
        ident, href = self.COMPARE[k]
        return (f'<div class="fl-hrow"><h2 class="fl-h2">{KIND_PLURAL[k]} ({n(count)})</h2>'
                f'<a class="fl-hlink" id="{ident}" href="{href}">Compare them all \u203a</a></div>')

    def render_operator_list(self):
        """/fleets/operator: every operator, sortable, with the count by operator at launch beside today's (no small
        lines, so well over a thousand rows stay light)."""
        crumbs = f'<div class="x-crumbs"><a id="fleet-crumb-section" href="/in-orbit">In orbit</a> <span>/</span> <a id="fleet-crumb-index" href="{ROUTE}">Fleets</a> <span>/</span> <span>Operators</span></div>'
        working = sum(1 for f in self.operators if f.working)
        finding = (f"GCAT's catalogue names {n(len(self.operators))} operators that have ever had a satellite in orbit; "
                   f"{n(working)} of them have at least one working at the end of {esc(self._last_year())} {esc(self.part)}.")
        credits = sources_line(f'Working status, history and operators: {GCAT_CREDIT}.', caution=False)
        return ('<div class="x-frame"><main class="x-page x-sat fl-page fl-index" id="page-fleet-operators">'
                f'{crumbs}<h1 class="x-ptitle">Every operator</h1><p class="x-finding" id="fleet-finding">{finding}</p>'
                f'{self.what("operator", "fleet-what-operator")}<p class="x-cap" id="fleet-operator-note">{esc(self.operator_note())}</p>'
                f'{self._table("operator", self.operators, table_id="fleet-table-operator-all", spark=False, launch=True)}'
                f'<p class="x-cap" id="fleet-count-note">Working: GCAT\'s catalogue at the end of {esc(self._last_year())} '
                f'{esc(self.part)}; change: against the end of the year before.</p>{credits}</main></div>')


# ---------------------------------------------------------------------------------------------------- responses
def render_missing(slug):
    return ('<div class="x-frame"><main class="x-page x-sat fl-page" id="page-fleet-missing">'
            '<h1 class="x-ptitle">No fleet at this address</h1>'
            f'<p class="x-plede">SatTrack has no constellation, satellite system or operator at "{esc(slug)}".</p>'
            f'<div class="x-sat-actions"><a class="x-cta" id="fleet-open-index" href="{ROUTE}">All fleets</a></div></main></div>')


def fleet_response(store, shell, slug, if_none_match=None):
    """/fleets, /fleets/<slug> and /fleets/<slug>.csv; a 404 page (noindex) for anything else."""
    slug = slug or ""
    if store is None:
        return html_response(shell.document("Fleets · SatTrack", render_missing(slug), index=False, script=SCRIPT), status=404)
    if slug == "":
        return html_response(store.index_page(shell), if_none_match, extra_headers=fleet_preload_header("fleets_entry.js"))
    if slug == "index.json":   # which satellites each row of the index lights
        return html_response(store._fixed_page("index.json", lambda: store.entry().members()), if_none_match, mimetype="application/json")
    if slug == "land.json":
        return html_response(land_json(), if_none_match, mimetype="application/json")
    if slug.rstrip("/") == PLANNED.rpartition("/")[2]:      # the planned fleets (D-151)
        return html_response(store.planned_page(shell), if_none_match)
    if slug in (OPERATOR_LIST, OPERATOR_LIST + "/") and store.current:
        return html_response(store.operator_list_page(shell), if_none_match)
    m = re.fullmatch(r"(.+)/satellites\.(json|csv)", slug)
    if m:
        f = store.get(m.group(1)) if SLUG.fullmatch(m.group(1)) else None
        old = store.aliases.get(m.group(1)) if f is None else None
        if old is not None and store.has_list(old):   # a former name's satellites list: the current one (D-120)
            return redirect(f"{ROUTE}/{old.slug}/satellites.{m.group(2)}", code=301)
        if f is not None and store.has_list(f):
            if m.group(2) == "json":
                return html_response(store.sats_json(f), if_none_match, mimetype="application/json")
            return html_response(store.sats_csv(f), if_none_match, mimetype="text/csv", extra_headers={
                "Content-Disposition": f'attachment; filename="sattrack-{f.key}-satellites.csv"'})
    if store.profiles is not None:   # the full pages' data (D-134)
        m = re.fullmatch(r"members/([a-z]+)\.json", slug)
        if m and store.profiles.alike(m.group(1)):
            return html_response(store.profiles.members_json(m.group(1), store.slug_of), if_none_match, mimetype="application/json")
        if slug.endswith("/profile.json") and SLUG.fullmatch(slug[:-13]):
            f = store.get(slug[:-13])
            if f is not None and store.has_profile(f):
                return html_response(store.profiles.json((f.kind, f.name)), if_none_match, mimetype="application/json")
    if slug.endswith("/daily.csv"):   # the daily chart's figures (D-131)
        base = slug[:-len("/daily.csv")]
        f = store.get(base) if SLUG.fullmatch(base) else None
        old = store.aliases.get(base) if f is None else None
        if old is not None and store.has_daily(old):
            return redirect(f"{ROUTE}/{old.slug}/daily.csv", code=301)
        if f is not None and store.has_daily(f):
            return html_response(store.daily_csv(f), if_none_match, mimetype="text/csv", extra_headers={
                "Content-Disposition": f'attachment; filename="sattrack-{f.key}-daily.csv"'})
    csv = slug.endswith(".csv")
    base = slug[:-4] if csv else slug
    f = store.get(base) if SLUG.fullmatch(base) else None
    if f is None and SLUG.fullmatch(base) and base in store.aliases and (not csv or store.aliases[base].has_history):
        # a fleet's former name (D-120): the current address, for good, so old links and citations keep working
        return redirect(f"{ROUTE}/{store.aliases[base].slug}{'.csv' if csv else ''}", code=301)
    if f is not None and csv and f.has_history:
        return html_response(store.csv(f), if_none_match, mimetype="text/csv",
                             extra_headers={"Content-Disposition": f'attachment; filename="sattrack-{f.key}-yearly.csv"'})
    if f is not None and not csv:
        globe = store.has_profile(f) or (store.short_page(f) or {}).get("main_fleet_name")
        return html_response(store.page(f, shell), if_none_match, extra_headers=fleet_preload_header("fleet_profile.js") if globe else None)
    return html_response(shell.document("No such fleet · SatTrack", render_missing(slug), index=False, script=SCRIPT,
                                        current="nav-orbit"), status=404)


def register_fleet_routes(app):
    """GET /fleets, /fleets/<slug> and /fleets/<slug>.csv on the Flask server behind the Dash app (more specific than
    Dash's catch-all, so these addresses are answered here, never by the Dash shell)."""
    server = app.server
    shell = Shell(app, script=SCRIPT)

    def store():
        return get_app_data()["data"].get("fleet_pages")

    @server.route(ROUTE, defaults={"slug": ""}, strict_slashes=False)   # /fleets and /fleets/, no redirect
    @server.route(ROUTE + "/<path:slug>")
    def fleet_page(slug):
        return fleet_response(store(), shell, slug, request.headers.get("If-None-Match"))

    return shell


def build_store(records, history_doc=None, groupings_dataset=None, objects_generated_at=None, tle_as_of=None,
                yearly_doc=None, list_rows=None, today=None, fleet_names_dataset=None, daily_doc=None,
                profiles_doc=None):
    """The FleetStore for one data copy (app/core/state.py), or None when it cannot be built. history_doc, the
    groupings dataset, fleet_yearly (yearly_doc), fleet_daily (daily_doc) and fleet_names are optional (D-064): without them the pages fall back
    as described above (no fleet_names: no redirects)."""
    from app.core import groupings as groupings_mod
    try:
        history = explore_over_time.index(history_doc)
        groups = groupings_mod.load(groupings_dataset) if groupings_dataset else None
        names = fleet_redirects.load(fleet_names_dataset) if fleet_names_dataset else None
        profiles = None
        if profiles_doc:
            try:
                profiles = Profiles(profiles_doc)
            except (KeyError, IndexError, TypeError, ValueError) as error:   # every fleet keeps its shorter page
                print(f" - Full fleet pages not built ({type(error).__name__}: {error})")
        return FleetStore(records, history, groups, objects_generated_at, tle_as_of, yearly_index(yearly_doc), list_rows,
                          today, fleet_names=names, daily=daily_index(daily_doc),
                          profiles=profiles)
    except (KeyError, TypeError, ValueError) as error:
        print(f" - Fleets section not built ({type(error).__name__}: {error})")
        return None


__all__ = ["FleetStore", "build_store", "fleet_response", "register_fleet_routes", "slugify"]

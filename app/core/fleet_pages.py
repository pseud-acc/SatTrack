"""The Fleets section (D-120): /fleets, a league table of constellations, satellite systems and operators, and a page
per constellation and system at /fleets/<slug>, written in full by the server like the page per object (D-062).

For analysts and journalists: every figure says whose count it is and when, every page has a sources line, a citation
and the yearly series behind its chart as a CSV (/fleets/<slug>.csv).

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
- Operators: history_yearly's operator_group breakdown (the 30 largest, by the operator at launch, D-061), each with
  a page at /fleets/operator/<slug> (owner, 23 Dec 2026: "the operator tab - should have clickable rows similar to
  constellations"), said to be by the operator at launch until the lifecycle data's current operator lands (owner's
  answer (a), same day). An operator has no globe link: the tracker has no operator filter.
- Renamed groups (owner, 23 Dec 2026: "keep old addresses and redirect"): a groupings record's
  former_grouping_names, when the data carries them, give its old slugs, and /fleets/<old slug> answers 301 with the
  current address. Never a hand list.
- What the words mean (owner, same day): a short definition of constellation, satellite system and operator on the
  index and one line on each page, quoted from published sources (DEFINITIONS).

Caching (D-120): FleetStore is built once per data copy (app/core/state.py) from the parsed datasets, keeps only the
figures it needs, and renders each page on first request, then serves the same bytes (an ETag and a 304 per D-062).
A data reload (D-069) builds a new store, so nothing stale is served.
Every string from the data goes through html.escape.
"""
from __future__ import annotations

import html
import json
import math
import re
from collections import Counter, defaultdict
from statistics import median
from urllib.parse import quote

from flask import redirect, request

from app.core import explore_over_time
from app.core.explore_data import kind
from app.core.explore_ui import and_list, owner_label, share_of
from app.core.fleet_menu import fleet_slug, hosted_systems, slugify
from app.core.page_shell import SITE, TRACKER, Shell, html_response
from app.core.state import get_app_data

esc = html.escape
ROUTE = "/fleets"
SCRIPT = "fleets.js"
KIND_LABEL = {"constellation": "Constellation", "system": "Satellite system", "operator": "Operator"}
KIND_PLURAL = {"constellation": "Constellations", "system": "Satellite systems", "operator": "Operators"}
HISTORY_BREAKDOWN = {"constellation": "constellation", "system": "satellite_system", "operator": "operator_group"}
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
OPERATOR_NOTE = ("Counted by the operator at launch, as GCAT records it. Satellites sold or handed on since still count "
                 "for the operator that launched them; counting by today's operator comes with SatTrack's lifecycle data.")
HOW_WORKING = ("GCAT's catalogue, through SatTrack's lifecycle data (D-086): a satellite counts as working on 31 December "
               "of every year before the one GCAT gives as its end of operations (GCAT's psatcat TOp), and as in "
               "orbit until the year it came down. The latest year is counted to the date the data was published.")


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


def info(ident, inner_html):
    """A source behind a small ⓘ button: the button (shown by the page script, so it never shows without one) opens
    the bubble; with no script the bubble's text is a plain line after the definition."""
    return (f'<button type="button" class="fl-info" id="{ident}-info" aria-expanded="false" aria-controls="{ident}-pop" '
            f'aria-label="Source" hidden>\u24d8</button><span class="fl-pop" id="{ident}-pop">{inner_html}</span>')


# ------------------------------------------------------------------------------------------------------- the data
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
        return w[-1] - w[-2] if self.has_history and len(w) >= 2 else None

    def trend(self, count=TREND_YEARS):
        w = self.series.get("w") or []
        return ([0] * max(0, count - len(w)) + w)[-count:] if self.has_history else []


def _facts(members):
    """Who and where, from today's objects: the main operator, owner country, purpose and orbit of the working
    satellites (all members when none works), and the first launch year in orbit today."""
    working = [r for r in members if kind(r) == "w"] or members
    def top(values):
        c = Counter(v for v in values if v)
        return c.most_common()
    ops = top(r.get("operator_group_name") for r in working)
    owners = top(r.get("owner_country") for r in working)
    labels = Counter(label for r in working for label in (r.get("mission_category_labels") or []))
    orbits = top(r.get("orbit_class") for r in working)
    heights = [h for h in (altitude_km(r.get("mean_motion")) for r in working) if h is not None and h > 0]
    years = [r.get("launch_year") for r in members if r.get("launch_year")]
    return {"operators": ops[:3], "operator_count": len(ops), "owners": owners[:3], "owner_count": len(owners),
            "purpose": min(labels, key=lambda k: (-labels[k], k)) if labels else None,
            "orbits": orbits[:2], "altitude": round(median(heights)) if heights else None,
            "first_year": min(years) if years else None}


class FleetStore:
    """Everything the Fleets section draws, from one data copy. Pages are rendered on first request and kept."""

    def __init__(self, records, history=None, groupings=None, objects_generated_at=None, tle_as_of=None):
        self.history = history     # explore_over_time.index(...) or None; only its fleet series are kept below
        self.as_of = history["as_of"] if history else None
        self.part = explore_over_time.part_year(history) if history else ""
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
            f.facts = _facts(rows)
            f.grouping = groupings.get(kind_, name) if groupings else None
            self._attach_history(f)
            self.fleets.append(f)
        if history:
            by_operator = defaultdict(list)
            for r in records:
                if r.get("object_type") == "PAYLOAD" and r.get("operator_group_name"):
                    by_operator[r["operator_group_name"]].append(r)
            for name in sorted({g for (m, b, g, k) in history["cells"] if b == "operator_group"}, key=str.lower):
                op = Fleet(name, "operator", f"operator/{slugify(name)}")
                self._attach_history(op)
                if op.has_history and op.working + op.inactive > 0:
                    rows = by_operator.get(name, [])
                    counts = Counter(kind(r) for r in rows)
                    op.working_now, op.inactive_now = counts["w"], counts["i"]
                    op.facts = _facts(rows) if rows else {}
                    op.fleets = Counter((f.kind, f.name) for r in rows if kind(r) == "w" for f in self._fleets_of(r))
                    self.operators.append(op)
        self.total_working = self._total_working(records, history)
        self._by_slug = {f.slug: f for f in self.fleets + self.operators}
        # renamed groups: each former name's slug answers with a redirect to the current page, unless a live page has it
        self.aliases = {}
        for f in self.fleets:
            for old in (f.grouping or {}).get("former_grouping_names") or []:
                old_slug = fleet_slug(f.kind, old, constellation_slugs)
                if old_slug not in self._by_slug and old_slug not in self.aliases:
                    self.aliases[old_slug] = f
        self._pages: dict[str, bytes] = {}
        self._csv: dict[str, bytes] = {}
        self.history = None   # the index is not kept: each fleet holds its own series
        self._fleet_by_key = None

    def _fleets_of(self, r):
        """The constellation and systems (as Fleet objects) one payload belongs to, for an operator's page."""
        keys = ([("constellation", r["satellite_constellation_name"])] if r.get("satellite_constellation_name") else []) + \
            [("system", s) for s in r.get("satellite_system_names") or []]
        if not hasattr(self, "_fleet_by_key"):
            self._fleet_by_key = {(f.kind, f.name): f for f in self.fleets}
        return [self._fleet_by_key[k] for k in keys if k in self._fleet_by_key]

    def _attach_history(self, f):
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
        return [ROUTE] + [f"{ROUTE}/{f.slug}" for f in self.fleets + self.operators]

    def size(self):
        return sum(len(b) for b in self._pages.values()) + sum(len(b) for b in self._csv.values())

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
        return (f'<p class="x-srcline" id="fleet-sources">Working status, history, operators and missions: {GCAT_CREDIT}. '
                f'{grouping} Orbits: {SPACE_TRACK_CREDIT}. {CAUTION} '
                f'<a id="fleet-src-all" href="/sources">All sources</a>.</p>')

    def citation(self, f):
        count = (f"{n(f.working)} working satellites at the end of {self.year_label(f)} (GCAT)" if f.has_history
                 else f"{n(f.working)} working satellites with public orbits (SatTrack tracker)")
        basis = ", by operator at launch" if f.kind == "operator" else ""
        return (f'SatTrack, "{f.name}" ({KIND_LABEL[f.kind].lower()}{basis}): {count}, data as of {self.as_of_text(f)}. '
                f"Sources: {GCAT_CREDIT}; {CELESTRAK_CREDIT}; {SPACE_TRACK_CREDIT}. {SITE}{ROUTE}/{f.slug}")

    def finding(self, f):
        if f.has_history:
            ch = f.change
            change = ("the same as at the end of " if ch == 0 else (f"{n(ch)} more than at the end of " if ch and ch > 0
                      else f"{n(-ch)} fewer than at the end of ")) + str(f.years[-1] - 1) if ch is not None else ""
            rest = (f"; another {n(f.inactive)} in orbit no longer work" if f.inactive else "")
            basis = ", counted by the operator at launch" if f.kind == "operator" else ""
            return (f"{esc(f.name)} has {n(f.working)} working satellites by GCAT's catalogue{basis}"
                    + (f", {change}" if change else "") + f"{rest}.")
        hosted = " carried on other operators' satellites" if f.hosted else ""
        rest = f", and {n(f.inactive)} that no longer work" if f.inactive else ""
        return (f"{esc(f.name)} has {n(f.working)} working satellites{hosted} with public orbits{rest}. "
                "SatTrack's yearly history does not cover it yet.")

    # -------------------------------------------------------------------------------------------- the pages
    def page(self, f, shell):
        if f.slug not in self._pages:
            title = f"{f.name}: {KIND_LABEL[f.kind].lower()}, working satellites and history · SatTrack"
            desc = re.sub(r"<[^>]+>", "", html.unescape(self.finding(f)))
            self._pages[f.slug] = shell.document(title, self.render(f), description=desc,
                                                 canonical=f"{SITE}{ROUTE}/{f.slug}", script=SCRIPT,
                                                 current="nav-fleets").encode("utf-8")
        return self._pages[f.slug]

    def index_page(self, shell):
        if "" not in self._pages:
            title = "Fleets: constellations, satellite systems and operators · SatTrack"
            self._pages[""] = shell.document(title, self.render_index(), description=self.index_description(),
                                             canonical=f"{SITE}{ROUTE}", script=SCRIPT, current="nav-fleets").encode("utf-8")
        return self._pages[""]

    def csv(self, f):
        if f.slug not in self._csv:
            basis = ", by operator at launch" if f.kind == "operator" else ""
            lines = [f"# SatTrack, {f.name} ({KIND_LABEL[f.kind].lower()}{basis}): yearly figures, data as of {self.as_of_text(f)}",
                     f"# Source: {GCAT_CREDIT}; {CELESTRAK_CREDIT}. {SITE}{ROUTE}/{f.slug}",
                     "# working_end_of_year and not_working_end_of_year: payloads in Earth orbit on 31 December (the latest "
                     "year to the publication date); entered_orbit and came_down: payloads in the year",
                     "year,working_end_of_year,not_working_end_of_year,entered_orbit,came_down"]
            s = f.series
            lines += [f"{y},{s['w'][i]},{s['i'][i]},{s['add'][i]},{s['down'][i]}" for i, y in enumerate(f.years)]
            self._csv[f.slug] = ("\n".join(lines) + "\n").encode("utf-8")
        return self._csv[f.slug]

    def tabs(self, f):
        keys = [("now", "Now")] + ([("over", "Over time")] if f.has_history else []) + [("data", "Data")]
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
        cite = (f"{f.name}: {n(f.working)} working satellites"
                + (f" at the end of {self.year_label(f)}" if f.has_history else " with public orbits")
                + f", data as of {self.as_of_text(f)}. Source: "
                + (GCAT_CREDIT if f.has_history else f"SatTrack tracker ({SPACE_TRACK_CREDIT}; {GCAT_CREDIT})")
                + f". {SITE}{ROUTE}/{f.slug}")
        inactive = (f'<p class="fl-sub" id="fleet-inactive">{n(f.inactive)} more in orbit no longer work'
                    f'{"" if f.has_history else " (tracker)"}.</p>' if f.inactive else "")
        return (f'<div class="fl-head"><p class="fl-big"><b id="fleet-working">{n(f.working)}</b> '
                f'<span class="fl-unit">working satellites</span>{change}</p>'
                f'<p class="fl-when">{when}</p>{inactive}'
                f'<button type="button" class="x-chip fl-cite" id="fleet-cite-working" data-copy="{esc(cite)}" hidden>'
                'Copy this figure with its source</button></div>')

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
        whose = ("its satellites working today (by today's operator group)" if f.kind == "operator"
                 else "the satellites working today")
        return (f'<section class="x-panel" id="fleet-who"><div class="x-phead"><h2>{heading}</h2></div>'
                f'<dl class="x-sat-dl fl-dl">{dl}</dl>'
                f'<p class="x-cap">Operators and mission: GCAT, for {whose}. Owner countries: Space-Track, with '
                'GCAT\'s owner for Space-Track\'s CIS (USSR or Russia) and TBD objects. Orbit and '
                'altitude: today\'s element sets from Space-Track (middle altitude of the working satellites).</p></section>')

    def _fleet_by_key_get(self, kind_, name):
        return next((g for g in self.fleets if g.kind == kind_ and g.name == name), None)

    def globe_link(self, f):
        """"See these on the globe" at the top of the page, on every tab (owner, 23 Dec 2026: "have a see on globe
        button in easy reach"); none for an operator, which the tracker cannot filter by."""
        if f.kind not in TRACKER_FIELD:
            return ""
        globe = f"{TRACKER}?{TRACKER_FIELD[f.kind]}={quote(f.name)}"
        return (f'<div class="x-sat-actions fl-top"><a class="x-cta" id="fleet-open-globe" href="{esc(globe)}">'
                'See these on the globe</a></div>')

    def what(self, kind_, ident="fleet-what"):
        """A word's definition, its source behind a small ⓘ (owner, 23 Dec 2026: "a clickable hovertext info bubble at
        most"). With no script the source shows as a line; static/pages/fleets.js turns it into the bubble."""
        d = DEFINITIONS[kind_]
        return (f'<p class="fl-what" id="{ident}"><b>{KIND_LABEL[kind_]}:</b> {esc(d["text"])} '
                + info(f"{ident}-src", f'Source: <a id="{ident}-src" href="{esc(d["url"])}">{esc(d["source"])}</a>') + '</p>')

    def over_time(self, f):
        s = f.series
        peak = max(range(len(f.years)), key=lambda i: (s["w"][i], f.years[i]))
        most_add = max(range(len(f.years)), key=lambda i: (s["add"][i], -f.years[i]))
        down_total = sum(s["down"])
        most_down = max(range(len(f.years)), key=lambda i: (s["down"][i], -f.years[i]))
        bits = [f"Most working at a year end: {n(s['w'][peak])} in {f.years[peak]}",
                f"most added in one year: {n(s['add'][most_add])} in {f.years[most_add]}"]
        if down_total:
            bits.append(f"most came down: {n(s['down'][most_down])} in {f.years[most_down]}")
        data = {"years": f.years, "w": s["w"], "i": s["i"], "add": s["add"], "down": s["down"], "part": self.part}
        return (f'<section class="x-panel" id="fleet-chart-panel"><div class="x-phead"><h2>Satellites in orbit at each '
                f'year end since {f.years[0]}, and each year\'s flows</h2>'
                '<div class="x-legend"><span><i class="x-sw fl-sw-w"></i>Working</span><span><i class="x-sw fl-sw-i"></i>'
                'In orbit, not working</span><span><i class="x-sw fl-sw-add"></i>Entered orbit</span>'
                '<span><i class="x-sw fl-sw-down"></i>Came down</span></div></div>'
                f'<div class="fl-chart" id="fleet-chart" data-series="{esc(json.dumps(data, separators=(",", ":")))}">'
                '<p class="x-cap fl-nojs">The chart is drawn by the page\'s script; every figure is in the table under Data.</p></div>'
                f'<p class="x-cap" id="fleet-chart-finding">{"; ".join(bits)}.</p>'
                f'<details class="x-how"><summary>How this is counted</summary><p>{esc(HOW_WORKING)}</p></details></section>')

    def data_pane(self, f):
        cite = esc(self.citation(f))
        table = ""
        if f.has_history:
            s = f.series
            rows = "".join(f"<tr><td>{y}{' <small class=fl-part>' + esc(self.part) + '</small>' if i == len(f.years) - 1 and self.part else ''}</td>"
                           f"<td class=fl-n>{n(s['w'][i])}</td><td class=fl-n>{n(s['i'][i])}</td><td class=fl-n>{n(s['add'][i])}</td>"
                           f"<td class=fl-n>{n(s['down'][i])}</td></tr>"
                           for i, y in reversed(list(enumerate(f.years))))
            table = (f'<section class="x-panel" id="fleet-table-panel"><div class="x-phead"><h2>The yearly figures</h2>'
                     f'<a class="x-chip" id="fleet-csv" href="{ROUTE}/{f.slug}.csv" download="sattrack-{f.key}-yearly.csv">Download CSV</a></div>'
                     '<div class="fl-scroll"><table class="fl-table" id="fleet-yearly"><thead><tr><th>Year</th>'
                     '<th class="fl-n">Working at year end</th><th class="fl-n">In orbit, not working</th><th class="fl-n">Entered orbit</th>'
                     '<th class="fl-n">Came down</th>'
                     f'</tr></thead><tbody>{rows}</tbody></table></div></section>')
        else:
            table = ('<section class="x-panel" id="fleet-table-panel"><div class="x-phead"><h2>The satellites</h2></div>'
                     f'<p>SatTrack\'s yearly history does not cover {esc(f.name)} yet. Its satellites, with every field, are in '
                     f'the tracker\'s list, which downloads as a CSV.</p><div class="x-sat-actions">'
                     f'<a class="x-chip" id="fleet-open-list" href="{TRACKER}?{TRACKER_FIELD[f.kind]}={quote(f.name)}&amp;status=All">'
                     'Open the list in the tracker</a></div></section>')
        return (table + '<section class="x-panel" id="fleet-cite-panel"><div class="x-phead"><h2>Cite this page</h2></div>'
                f'<p class="x-sat-cite" id="fleet-citation">{cite}</p><div class="x-sat-actions">'
                '<button type="button" class="x-chip" id="fleet-copy-cite" data-copy-from="fleet-citation" hidden>Copy citation</button>'
                f'<button type="button" class="x-chip" id="fleet-copy-link" data-copy="{SITE}{ROUTE}/{f.slug}" hidden>Copy link</button>'
                '</div></section>')

    def render(self, f):
        crumbs = (f'<div class="x-crumbs"><a id="fleet-crumb-index" href="{ROUTE}">Fleets</a> <span>/</span> '
                  f'<a id="fleet-crumb-kind" href="{ROUTE}#pane-fleet-{f.kind}s">{KIND_PLURAL[f.kind]}</a></div>')
        tag = f'<span class="fl-tag">{KIND_LABEL[f.kind]}{" · hosted" if f.hosted else ""}</span>'
        note = f'<p class="x-cap" id="fleet-operator-note">{esc(OPERATOR_NOTE)}</p>' if f.kind == "operator" else ""
        panes = [("now", self.headline(f) + self.who(f))]
        if f.has_history:
            panes.append(("over", self.over_time(f)))
        panes.append(("data", self.data_pane(f)))
        body = "".join(f'<div class="x-tabpane fl-pane" id="pane-fleet-{k}" role="tabpanel" aria-labelledby="tab-fleet-{k}">'
                       f'{html_}</div>' for k, html_ in panes)
        return (f'<div class="x-frame"><main class="x-page x-sat fl-page" id="page-fleet" data-slug="{esc(f.slug)}">{crumbs}'
                f'<h1 class="x-ptitle">{esc(f.name)}</h1>{tag}<p class="x-finding" id="fleet-finding">{self.finding(f)}</p>'
                f'{note}{self.globe_link(f)}{self.tabs(f)}{body}{self.what(f.kind)}{self.credits(f)}</main></div>')

    # -------------------------------------------------------------------------------------------- the index
    def index_description(self):
        biggest = max(self.fleets, key=lambda f: (f.working, f.name), default=None)
        if not biggest:
            return "Constellations, satellite systems and operators, with their working satellites and history."
        return (f"{len(self.of_kind('constellation'))} constellations and {len(self.of_kind('system'))} satellite systems, "
                f"with working satellites, yearly history and sources. The largest, {biggest.name}, has "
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

    def _table(self, kind_, fleets):
        head = ('<thead><tr><th data-sort="name">Name</th><th class="fl-n" data-sort="working">Working</th>'
                f'<th class="fl-n" data-sort="change">Change in {self._last_year()}</th>'
                '<th class="fl-n fl-wide" data-sort="inactive">In orbit, not working</th>'
                f'<th class="fl-wide">{self._trend_label()}</th></tr></thead>')
        rows = []
        for f in sorted(fleets, key=lambda f: (-f.working, f.name.lower())):
            name = f'<a id="fleet-link-{f.key}" href="{ROUTE}/{f.slug}">{esc(f.name)}</a>'
            mark = "" if f.has_history else '<sup class="fl-mark" title="Tracker count: satellites with public orbits">†</sup>'
            hosted = ' <span class="fl-none">hosted</span>' if f.hosted else ""
            ch = f.change
            rows.append(f'<tr data-name="{esc(f.name.lower())}" data-working="{f.working}" data-change="{ch if ch is not None else ""}" '
                        f'data-inactive="{f.inactive}"><td class="fl-name">{name}{mark}{hosted}</td>'
                        f'<td class="fl-n">{n(f.working)}</td>'
                        f'<td class="fl-n">{esc(signed(ch)) if ch is not None else "<span class=fl-none>–</span>"}</td>'
                        f'<td class="fl-n fl-wide">{n(f.inactive)}</td><td class="fl-wide">{self._spark(f)}</td></tr>')
        return (f'<div class="fl-scroll"><table class="fl-table fl-league" id="fleet-table-{kind_}">{head}'
                f'<tbody>{"".join(rows)}</tbody></table></div>')

    def _last_year(self):
        return str(self.as_of.year) if self.as_of else "the year"

    def _trend_label(self):
        if not self.as_of:
            return "Trend"
        return f"{self.as_of.year - TREND_YEARS + 1} to {self.as_of.year}"

    def render_index(self):
        groups = [("constellation", self.of_kind("constellation")), ("system", self.of_kind("system")),
                  ("operator", self.operators)]
        groups = [(k, g) for k, g in groups if g]
        biggest = max(self.fleets, key=lambda f: (f.working, f.name), default=None)
        finding = ""
        if biggest:
            share = share_of(biggest.working, self.total_working, "working satellites")
            finding = (f"SatTrack follows {len(self.of_kind('constellation'))} constellations and "
                       f"{len(self.of_kind('system'))} satellite systems. The largest, {esc(biggest.name)}, has "
                       f"{n(biggest.working)} working satellites, {esc(share)} in orbit.")
        tabs = ('<div class="x-tabrow"><div class="x-xtabs fl-tabs" role="tablist" aria-label="Kinds of fleet">'
                + "".join(f'<a class="x-xtab{" x-on" if i == 0 else ""}" role="tab" id="tab-fleet-{k}s" href="#pane-fleet-{k}s" '
                          f'aria-controls="pane-fleet-{k}s" aria-selected="{"true" if i == 0 else "false"}">{KIND_PLURAL[k]}</a>'
                          for i, (k, _) in enumerate(groups)) + "</div></div>")
        notes = {
            "constellation": "Groups from CelesTrak, completed from GCAT.",
            "system": "Groups from CelesTrak, completed from GCAT. A hosted system is a payload carried on other "
                      "operators' satellites.",
            "operator": "The 30 operators with the most satellites ever. " + OPERATOR_NOTE,
        }
        panes = "".join(f'<div class="x-tabpane fl-pane" id="pane-fleet-{k}s" role="tabpanel" aria-labelledby="tab-fleet-{k}s">'
                        f'<h2 class="fl-h2">{KIND_PLURAL[k]}</h2>{self.what(k, f"fleet-what-{k}")}'
                        f'<p class="x-cap">{esc(notes[k])}</p>{self._table(k, g)}</div>'
                        for k, g in groups)
        foot = ('<p class="x-cap" id="fleet-count-note">Working: GCAT\'s catalogue at the end of '
                f'{esc(self._last_year())} {esc(self.part)} (satellites working on that date, whether or not their orbits '
                'are public); change: against the end of the year before. † Not yet in SatTrack\'s yearly history: '
                "the tracker's count of satellites with public orbits.</p>")
        credits = (f'<p class="x-srcline" id="fleet-sources">Working status, history and operators: {GCAT_CREDIT}. '
                   f'{CELESTRAK_CREDIT}, completed from GCAT. Orbits: {SPACE_TRACK_CREDIT}. {CAUTION} '
                   '<a id="fleet-src-all" href="/sources">All sources</a>.</p>')
        return ('<div class="x-frame"><main class="x-page x-sat fl-page fl-index" id="page-fleets">'
                '<h1 class="x-ptitle">Fleets</h1>'
                f'<p class="x-finding" id="fleet-finding">{finding}</p>{self._stations()}{tabs}{panes}{foot}{self._more()}'
                f'{credits}</main></div>')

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

    def _more(self):
        """The links the top bar's Fleets menu had besides the fleets (D-121: the menu is gone): Space stations on the
        globe, and the constellations and systems compared in History."""
        links = []   # Space stations: pinned at the top (_stations)
        links.append('<a id="fleet-more-constellations" href="/explore/constellations">All constellations</a> and '
                     '<a id="fleet-more-systems" href="/explore/systems">all satellite systems</a> compared in History')
        return f'<p class="x-cap" id="fleet-more">Also: {"; ".join(links)}.</p>'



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
        return html_response(store.index_page(shell), if_none_match)
    csv = slug.endswith(".csv")
    base = slug[:-4] if csv else slug
    f = store.get(base) if SLUG.fullmatch(base) else None
    if f is None and SLUG.fullmatch(base) and base in store.aliases:
        # a group's former name (D-120): the current address, for good, so old links and citations keep working
        return redirect(f"{ROUTE}/{store.aliases[base].slug}{'.csv' if csv else ''}", code=301)
    if f is not None and csv and f.has_history:
        return html_response(store.csv(f), if_none_match, mimetype="text/csv",
                             extra_headers={"Content-Disposition": f'attachment; filename="sattrack-{f.key}-yearly.csv"'})
    if f is not None and not csv:
        return html_response(store.page(f, shell), if_none_match)
    return html_response(shell.document("No such fleet · SatTrack", render_missing(slug), index=False, script=SCRIPT,
                                        current="nav-fleets"), status=404)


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


def build_store(records, history_doc=None, groupings_dataset=None, objects_generated_at=None, tle_as_of=None):
    """The FleetStore for one data copy (app/core/state.py), or None when it cannot be built. history_doc and the
    groupings dataset are optional (D-064): without them the pages fall back as described above."""
    from app.core import groupings as groupings_mod
    try:
        history = explore_over_time.index(history_doc)
        groups = groupings_mod.load(groupings_dataset) if groupings_dataset else None
        return FleetStore(records, history, groups, objects_generated_at, tle_as_of)
    except (KeyError, TypeError, ValueError) as error:
        print(f" - Fleets section not built ({type(error).__name__}: {error})")
        return None


__all__ = ["FleetStore", "build_store", "fleet_response", "register_fleet_routes", "slugify"]

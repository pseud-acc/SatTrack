"""Satellite radio (D-126, D-128): the Radio satellites page (/radio, under Tools), the Radio section of every
satellite's page, and the one data file the page's script reads (/radio/signals.json).

Three datasets from the pipeline, each under its own licence and never merged into one file of ours that hides whose
is whose: `transmitters` (SatNOGS DB, CC BY-SA 4.0), `amateur_reports` (AMSAT's status page, CC BY 4.0: counts and
times only) and `amateur_names` (AMSAT, else CelesTrak). All optional: without `transmitters` there is no page, no
section and no menu entry.

What is shown (owner's picks rad1 B, flow1 heard/satpage/button, rad2 A, 26 Dec 2026):
- the amateur satellites come first, the most recently heard at the top; "All overhead" is the same page's other view,
  every satellite with a recorded signal above the visitor's horizon now, amateur or not;
- the list is written by the server, so it reads (and is found by search engines) without a script. The visitor's place
  is used only in their browser (static/pages/radio.js), as on Passes (D-081): passes, Doppler and what is overhead are
  worked out there;
- a frequency the IARU declined or did not coordinate is shown and says so. SatNOGS's `flag_frequency_violation` is
  raised for exactly those two;
- every signal says when its SatNOGS entry was last edited: many are old.

What a signal is for (kind) is a rule on its own fields, never a hand list:
- voice: a transceiver (one uplink, one downlink) whose downlink is FM;
- linear: a transponder that passes a band of frequencies;
- pic: a downlink in SSTV; data: any other transceiver (digipeaters); beacon: the rest, which only transmit.
A satellite leads with the signal people are hearing: AMSAT's listing names say which ("SO-50_[FM]", "RS-44_[V/u]":
the second letter is the band it is heard in). Without one, voice first, then linear, pictures, data and beacons.
"""
from __future__ import annotations

import html
import json
import re
from datetime import datetime, timedelta

from flask import request

from app.helper.helper__app_data import ORBIT_NAMES
from app.core.page_shell import SITE, TRACKER, Shell, html_response

ROUTE = "/radio"
SCRIPT = "radio.js"
KINDS = ("voice", "linear", "pic", "data", "beacon")   # in the order a satellite's lead signal is chosen
KIND_WORDS = {"voice": "Voice repeater (FM)", "linear": "Linear transponder (SSB, Morse)", "pic": "Pictures (SSTV)",
              "data": "Data relay (digipeater)", "beacon": "Beacon or telemetry"}
KIND_SHORT = {"voice": "Voice", "linear": "Linear", "pic": "Pictures", "data": "Data", "beacon": "Beacon"}
IARU_WORDS = {"IARU Declined": "Declined by the IARU", "IARU Uncoordinated": "Not coordinated with the IARU"}
NOT_COORDINATED = "Not coordinated with the IARU"
FM = ("FM", "FMN")
MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
ELEMENTS = ("epoch", "mean_motion", "eccentricity", "inclination", "ra_of_asc_node", "arg_of_pericenter",
            "mean_anomaly", "bstar", "mean_motion_dot", "mean_motion_ddot")
CREDIT = ('Frequencies: <a href="https://db.satnogs.org">SatNOGS DB</a>, '
          '<a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>. Satellite status data: '
          '<a href="https://status.amsat.org">AMSAT</a>, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0'
          '</a>. Orbits: USSPACECOM via Space-Track.org. <a href="/sources">Sources and credits</a>')


def now():
    """The time the pages are drawn for (UTC). Tests replace this module's `datetime`."""
    return datetime.utcnow()


def _time(value):
    return datetime.fromisoformat(str(value)[:19]) if value else None


def orbit_name(record):
    """'Low Earth orbit', in the site's own names, or None."""
    name = ORBIT_NAMES.get(record.get("orbit_class"))
    return f"{name}, highly elliptical" if name and record.get("flag_highly_elliptical") == 1 else name


def day(value):
    return f"{value.day} {MON[value.month - 1]} {value.year}"


def mhz(hz):
    return f"{hz / 1e6:.3f}"


def band(low, high):
    """'436.795' or '435.610 to 435.670' (MHz), or None."""
    if low is None:
        return None
    return mhz(low) if high in (None, low) else f"{mhz(low)} to {mhz(high)}"


def kind(r):
    """What a signal is for; the rule is in this module's docstring."""
    mode, up = (r["satnogs_downlink_mode"] or "").upper(), r["satnogs_uplink_low_hz"] is not None
    low, high = r["satnogs_downlink_low_hz"], r["satnogs_downlink_high_hz"]
    if r["satnogs_transmitter_type"] == "Transceiver" and up and mode in FM:
        return "voice"
    if r["satnogs_transmitter_type"] == "Transponder" and up and low and high and high > low:
        return "linear"
    if mode == "SSTV":
        return "pic"
    return "data" if r["satnogs_transmitter_type"] == "Transceiver" and up else "beacon"


def signal(r):
    """One transmitters record as the page's script and the drawings use it."""
    text = " ".join((r["satnogs_description"] or "").split())
    tone = re.search(r"CTCSS\s*([\d.]+)\s*Hz", text, flags=re.I)
    flagged = IARU_WORDS.get(r["satnogs_iaru_coordination"], NOT_COORDINATED) if r["flag_frequency_violation"] == 1 else None
    return {"k": kind(r), "a": int(r["signal_group"] == "amateur"), "t": text or r["satnogs_downlink_mode"] or "Unnamed signal",
            "m": r["satnogs_downlink_mode"], "d": r["satnogs_downlink_low_hz"], "D": r["satnogs_downlink_high_hz"],
            "u": r["satnogs_uplink_low_hz"], "U": r["satnogs_uplink_high_hz"], "x": r["satnogs_downlink_drift_ppb"] or 0,
            "i": r["flag_inverted_transponder"], "c": tone.group(1) if tone else None, "e": str(r["satnogs_updated_at"])[:10],
            "f": flagged, "q": r["flag_unconfirmed"]}


def _lead_order(s):
    """A satellite's lead signal: by kind, then a repeater between two bands before one within a band (the ISS's
    repeater before its crew channel), the widest transponder, then the most recently edited."""
    cross = s["u"] is not None and s["d"] is not None and abs(s["u"] - s["d"]) > 50e6
    width = (s["D"] or s["d"]) - s["d"] if s["k"] == "linear" else 0
    return KINDS.index(s["k"]), 0 if cross else 1, 0 if s["m"] != "CW" else 1, -width, -int(s["e"].replace("-", "") or 0), s["d"] or 0


# AMSAT's listing names end in what the listing is about; the downlink letter's band, in Hz
LISTED_KIND = (("FM", "voice"), ("SSTV", "pic"), ("SSDV", "pic"), ("DIGI", "data"), ("TLM", "beacon"))
BAND_LETTER = {"a": (28e6, 30e6), "v": (144e6, 146e6), "u": (430e6, 440e6), "l": (1.24e9, 1.3e9), "s": (2.3e9, 2.45e9),
               "x": (10.4e9, 10.5e9)}


def listed_as(name):
    """(kind, band) of an AMSAT listing name's bracket, each None when it doesn't say."""
    tag = re.search(r"\[([^\]]+)\]", name or "")
    if not tag:
        return None, None
    said = next((k for word, k in LISTED_KIND if word in tag.group(1).upper()), None)
    mode = re.match(r"[A-Za-z]/([A-Za-z])", tag.group(1))
    return said or ("linear" if mode else None), BAND_LETTER.get(mode.group(1).lower()) if mode else None


class Satellite:
    __slots__ = ("id", "name", "catalog", "record", "amateur", "other", "heard", "heard_at", "telemetry", "not_heard",
                 "followed", "listed", "listings")

    def __init__(self, record, catalog, name):
        self.id, self.record, self.catalog, self.name = record["satcat_id"], record, catalog, name or catalog
        self.amateur, self.other = [], []
        self.heard = self.telemetry = self.not_heard = 0
        self.heard_at, self.followed, self.listed, self.listings = None, False, False, []

    def order(self):
        """Put the signals in order, the one most recently reported heard at the front."""
        self.amateur.sort(key=_lead_order)
        self.other.sort(key=lambda s: (s["d"], s["t"]))
        for _, name in sorted(self.listings, reverse=True):
            said, span = listed_as(name)
            hit = next((s for s in self.amateur if s["k"] == said and (span is None or span[0] <= s["d"] <= span[1])), None)
            if hit:
                self.amateur.remove(hit)
                self.amateur.insert(0, hit)
                return

    def lead(self, which=None):
        """The amateur signal to show first, of one kind when asked; None when it has none."""
        return next((s for s in self.amateur if which in (None, s["k"])), None)

    @property
    def kinds(self):
        return [k for k in KINDS if any(s["k"] == k for s in self.amateur)]


class Radio:
    """The three datasets joined to the tracked objects, once per data copy (app/core/state.py)."""

    def __init__(self, transmitters, reports, names, objects):
        from app.core.satellite_page import display_name
        names = {r["satcat_id"]: r["radio_satellite_name"] for r in (names or {}).get("records") or []}
        wanted = {r["satcat_id"] for r in transmitters["records"]}
        self.satellites = {r["satcat_id"]: Satellite(r, display_name(r), names.get(r["satcat_id"]))
                           for r in objects if r["satcat_id"] in wanted}
        for r in transmitters["records"]:
            sat = self.satellites.get(r["satcat_id"])
            if sat is None or r["satnogs_downlink_low_hz"] is None:   # nothing to listen to
                continue
            s = signal(r)
            (sat.amateur if s["a"] else sat.other).append(s)
            sat.followed = sat.followed or r["satcat_id_source"] == "followed"
        for r in (reports or {}).get("records") or []:
            sat = self.satellites.get(r["satcat_id"])
            if sat is None:
                continue
            sat.listed = True
            sat.heard += r["heard_report_count"] + r["crew_active_report_count"]
            sat.telemetry += r["telemetry_report_count"]
            sat.not_heard += r["not_heard_report_count"]
            if r["latest_heard_time"]:
                sat.listings.append((_time(r["latest_heard_time"]), r["amsat_listing_name"]))
            times = [t for t in (_time(r["latest_heard_time"]), _time(r["latest_crew_active_time"]), sat.heard_at) if t]
            sat.heard_at = max(times) if times else None
        self.satellites = {i: s for i, s in self.satellites.items() if s.amateur or s.other}
        for sat in self.satellites.values():
            sat.order()
        self.amateur = sorted((s for s in self.satellites.values() if s.amateur),
                              key=lambda s: (-s.heard_at.timestamp() if s.heard_at else 0, s.name.lower()))
        self._json = None

    def __len__(self):
        return len(self.satellites)

    def groups(self, at):
        """The list's groups, most recently heard first: [(key, title, satellites)], only those with any."""
        recent = [s for s in self.amateur if s.heard_at and s.heard_at >= at - timedelta(hours=48)]
        month = [s for s in self.amateur if s.heard_at and s.heard_at < at - timedelta(hours=48)]
        rest = [s for s in self.amateur if not s.heard_at]
        return [g for g in (("recent", "heard in the last 2 days", recent), ("month", "heard in the last 30 days", month),
                            ("rest", "with no reports in the last 30 days", rest)) if g[2]]

    def signals_json(self):
        """The page script's file: every satellite with a signal, its element set and its signals. Built once."""
        if self._json is None:
            rows = [{"id": s.id, "n": s.name, "c": s.catalog if s.catalog != s.name else None,
                     "o": [s.record.get(k) for k in ELEMENTS], "p": s.record.get("orbital_period"),
                     "b": orbit_name(s.record),
                     "h": [s.heard_at.isoformat() if s.heard_at else None, s.heard, s.telemetry, s.not_heard] if s.listed else None,
                     "w": int(s.followed), "s": s.amateur + s.other} for s in self.satellites.values()]
            doc = {"attribution": ["Frequencies: SatNOGS DB (https://db.satnogs.org), CC BY-SA 4.0",
                                   "Satellite status data: AMSAT (https://status.amsat.org), CC BY 4.0",
                                   "Orbital data: USSPACECOM via Space-Track.org"],
                   "elements": list(ELEMENTS), "satellites": rows}
            self._json = json.dumps(doc, separators=(",", ":"), ensure_ascii=False, default=str)
        return self._json


def load(datasets_doc, objects):
    """Radio from {"transmitters", "amateur_reports", "amateur_names"} (documents or None), or None without signals."""
    transmitters = datasets_doc.get("transmitters")
    if not transmitters or not transmitters.get("records"):
        return None
    radio = Radio(transmitters, datasets_doc.get("amateur_reports"), datasets_doc.get("amateur_names"), objects)
    return radio if len(radio) else None


def current():
    from app.core.state import get_app_data
    return get_app_data()["data"].get("radio")


# ---- drawing --------------------------------------------------------------------------------------------------------

def heard_words(sat, at):
    if not sat.heard_at:
        return ""
    t = sat.heard_at
    ago = (at.date() - t.date()).days
    return f"{'Today' if ago <= 0 else 'Yesterday' if ago == 1 else f'{t.day} {MON[t.month - 1]}'}, {t:%H:%M}"


def signal_row(s):
    """One signal: what it is, its frequency and when the entry was last edited."""
    esc = html.escape
    about = [s["m"] or "", f"tone {s['c']} Hz" if s["c"] else "", f"edited {day(_time(s['e'] + 'T00:00:00'))}"]
    up = band(s["u"], s["U"])
    return (f'<li class="rd-sig" data-hz="{s["d"]}"><span class="rd-what"><b>{esc(s["t"])}</b>'
            f'<span class="rd-mu">{esc(", ".join(a for a in about if a))}</span>'
            + (f'<span class="rd-warn">{esc(s["f"])}</span>' if s["f"] else "")
            + ('<span class="rd-warn">Unconfirmed</span>' if s["q"] else "")
            + f'</span><span class="rd-hz"><b>{band(s["d"], s["D"])}</b>'
            + (f'<span class="rd-mu">send {up}</span>' if up else "") + '</span></li>')


def row(sat, at):
    """One satellite in the list: a link to its page, which the script opens beside the list instead."""
    s, esc = sat.lead(), html.escape
    known = f", {esc(sat.catalog)}" if sat.catalog != sat.name else ""
    return (f'<a class="rd-row" href="/satellite/{sat.id}#sat-sec-radio" data-sat="{sat.id}" data-kinds="{" ".join(sat.kinds)}">'
            f'<span class="rd-c1"><b>{esc(sat.name)}</b><span class="rd-mu">{KIND_SHORT[s["k"]]}{known}</span></span>'
            f'<span class="rd-c2">{band(s["d"], s["D"])}</span>'
            f'<span class="rd-c3">{heard_words(sat, at) or "No reports"}</span>'
            '<span class="rd-c4" data-next></span></a>')


def render_page(radio, at, config):
    groups = radio.groups(at)
    kinds = [k for k in KINDS if any(k in s.kinds for s in radio.amateur)]
    options = "".join(f'<option value="{k}">{KIND_SHORT[k]}{", other" if k == "beacon" else ""}</option>' for k in kinds)
    lists = "".join(
        f'<section class="rd-group" data-group="{key}"><h2 class="rd-gh"><span data-count>{len(sats)}</span> {title}</h2>'
        f'{"".join(row(s, at) for s in sats)}</section>' for key, title, sats in groups)
    return (
        '<div class="x-frame"><main class="x-page rd-page" id="page-radio" '
        f'data-config="{html.escape(json.dumps(config, sort_keys=True))}">'
        '<h1 class="x-ptitle">Radio satellites</h1>'
        '<p class="x-plede" id="rd-lede">Which satellites are working, where to tune, and when they next pass over you.</p>'
        '<div class="x-tabrow rd-tabs" id="rd-bar" hidden><div class="x-xtabs" role="group" aria-label="Which satellites">'
        '<button type="button" class="x-xtab x-on" id="rd-amateur" data-choose="amateur" aria-pressed="true">Amateur</button>'
        '<button type="button" class="x-xtab" id="rd-all" data-choose="all" aria-pressed="false">All signals</button></div>'
        '<div class="rd-place" id="rd-place"></div></div>'
        '<div class="rd-setplace" id="rd-setplace" hidden></div>'
        '<div class="rd-tools" id="rd-tools" role="group" aria-label="Find and filter" hidden>'
        '<input type="search" id="rd-find" placeholder="Find a satellite, such as ISS or SO-50" '
        'aria-label="Find a satellite by name or catalogue number" autocomplete="off" spellcheck="false">'
        f'<select id="rd-kind" aria-label="Kind of signal"><option value="">Any kind</option><option value="two">Two-way</option>{options}</select>'
        '<select id="rd-band" aria-label="Frequency your radio covers"></select>'
        '<label class="rd-now"><input type="checkbox" id="rd-now"> Above me now</label></div>'
        '<div class="rd-cols"><div class="rd-main"><div id="rd-list">'
        f'<div class="rd-sum"><p id="rd-count"><b>{len(radio.amateur)} satellites</b> with an amateur signal.</p>'
        '<a class="rd-allpasses" id="rd-allpasses" hidden>See all their passes</a></div>'
        '<div class="rd-head" aria-hidden="true"><span><b>Satellite</b>and its signal</span><span><b>Listen on</b>MHz</span>'
        f'<span class="rd-hh"><b>Last heard</b>by radio operators, UTC</span><span data-next-head hidden><b>Next pass</b>your local time</span></div>{lists}</div>'
        '<div id="rd-found" aria-live="polite" hidden></div></div>'
        '<aside class="rd-side" id="rd-side" aria-live="polite" hidden></aside></div>'
        '<p class="x-hint">"Heard" means an amateur radio operator told AMSAT they heard the satellite. Transmitting needs '
        'an amateur radio licence; listening may be restricted where you live.</p>'
        f'<p class="x-srcline">{CREDIT}</p></main></div>')


def satellite_section(radio, sid):
    """The Radio section of a satellite's page, closed until asked for (owner, 27 Dec 2026; static/pages/satellite.js opens
    it for a link to #sat-sec-radio): the channels to try first, then the other amateur channels, then every other signal
    folded away. "" when nothing is recorded for it."""
    sat = radio.satellites.get(sid) if radio else None
    if sat is None:
        return ""
    esc, out = html.escape, []
    s = sat.lead()
    if s:
        up = band(s["u"], s["U"])
        crew = next((c for c in sat.amateur if c is not s and c["k"] == "voice" and "crew" in c["t"].lower()), None)
        if crew:
            out.append(f'<p class="rd-crew">To hear the crew, listen on <b>{band(crew["d"], crew["D"])} MHz</b> (FM). They talk '
                       'only at certain times.</p>')
        out.append('<dl class="rd-main2"><div><dt>Listen, MHz</dt><dd>' + band(s["d"], s["D"]) + '</dd></div><div><dt>Transmit, MHz'
                   f'</dt><dd>{up or "Receive only"}</dd></div></dl>'
                   f'<p class="rd-mu">{KIND_WORDS[s["k"]]}{f", access tone {s["c"]} Hz" if s["c"] else ""}'
                   f'{", inverting: tune up to transmit lower" if s["i"] else ""}. Last edited {day(_time(s["e"] + "T00:00:00"))}.</p>')
        if s["f"]:
            out.append(f'<p class="rd-warn">{esc(s["f"])}</p>')
        if sat.listed:
            told = [f"{sat.heard:,} heard"] + ([f"{sat.telemetry:,} telemetry only"] if sat.telemetry else []) + [f"{sat.not_heard:,} not heard"]
            out.append((f'<p><b class="rd-ok">Last heard {day(sat.heard_at)}, {sat.heard_at:%H:%M} UTC</b><br>' if sat.heard_at else
                        '<p><b>No one has reported hearing it in the last 30 days</b><br>')
                       + f'<span class="rd-mu">Reports to AMSAT in the last 30 days: {", ".join(told)}</span></p>')
        rest = [c for c in sat.amateur if c is not s]
        if rest:
            out.append(f'<h3 class="rd-h3">{len(rest)} other amateur signal{"s" if len(rest) != 1 else ""}</h3>'
                       f'<ul class="rd-sigs">{"".join(signal_row(c) for c in rest)}</ul>')
    if sat.other:
        n = len(sat.other)
        warn = ('<p class="rd-mu">These are not amateur channels. They may be silent, and listening may be restricted where '
                'you live.</p>')
        rows = f'<ul class="rd-sigs">{"".join(signal_row(c) for c in sat.other)}</ul>'
        if s or n > 6:
            out.append(f'<details class="rd-more" id="sat-radio-other"><summary>{n} {"other " if s else ""}signal{"s" if n != 1 else ""}'
                       f'</summary>{warn}{rows}</details>')
        else:
            out.append(warn + rows)
    if sat.followed:
        out.append('<p class="rd-mu">SatNOGS matched these signals to this satellite after launch. The match can change.</p>')
    links = [f'<a href="/passes?sat={sid}&amp;show=all">All its passes over you</a>']
    if s:
        links.append('<a href="/radio">All radio satellites</a>')
    links.append(f'<a href="https://db.satnogs.org/satellite/{sid}">See its signals on SatNOGS</a>')
    total = len(sat.amateur) + len(sat.other)
    count = f'{total} signal{"s" if total != 1 else ""}'
    brief = (f'Listen on {band(s["d"], s["D"])} MHz' + (f'. Last heard {day(sat.heard_at)}' if sat.heard_at else "")) if s else "None of them amateur"
    return ('<details class="x-panel x-sat-sec rd-sat" id="sat-sec-radio"><summary class="rd-open"><span><h2>Radio</h2>'
            f'<span class="rd-mu">{brief}</span></span><span class="st-btn rd-toggle"><span class="rd-show">Show {count}</span>'
            '<span class="rd-hide">Hide signals</span></span></summary><div class="rd-body">'
            + "".join(out) + f'<p class="rd-links">{"".join(links)}</p><p class="x-srcline">{CREDIT}</p></div></details>')


def render_missing():
    return ('<div class="x-frame"><main class="x-page" id="page-radio-missing"><h1 class="x-ptitle">Radio satellites</h1>'
            '<p class="x-plede">The frequencies aren\'t available right now. Try again in a few hours.</p>'
            f'<div class="x-sat-actions"><a class="st-btn st-btn-primary" href="{TRACKER}">Open the tracker</a>'
            '<a class="st-btn" href="/passes">Passes over me</a></div></main></div>')


def links():
    """(id, label, href) for the Tools menu, while the page has something to show."""
    return (("nav-tools-radio", "Radio satellites", ROUTE),) if current() is not None else ()


def register_radio_routes(app):
    """GET /radio and /radio/signals.json on the Flask server behind the Dash app."""
    from app.core.viewer import radio_config
    server, shell = app.server, Shell(app, script=SCRIPT)

    @server.route(ROUTE, strict_slashes=False)
    def radio_page():
        radio = current()
        if radio is None:
            return html_response(shell.document("Radio satellites · SatTrack", render_missing(), index=False, current="nav-tools"),
                                 status=404)
        text = shell.document(
            "Amateur radio satellites: frequencies and passes · SatTrack", render_page(radio, now(), radio_config()),
            description=f"{len(radio.amateur)} amateur radio satellites: which ones people are hearing now, their frequencies, "
                        "and when they next pass over you, with Doppler. Includes the ISS, SO-50 and RS-44.",
            canonical=f"{SITE}{ROUTE}", current="nav-tools")
        return html_response(text, request.headers.get("If-None-Match"))

    @server.route(ROUTE + "/signals.json")
    def radio_signals():
        radio = current()
        if radio is None:
            return html_response("{}", status=404, mimetype="application/json")
        return html_response(radio.signals_json(), request.headers.get("If-None-Match"), mimetype="application/json")

    return shell

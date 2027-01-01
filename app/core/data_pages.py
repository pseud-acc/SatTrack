"""The Data section: /data, a page per dataset at /data/<dataset>, /data/dictionary and /data/api, written in full by
the server like the Fleets pages (page_shell.py), and the downloads behind them.

The owner's picks (Data section mocks, rounds 1-4, 24 Dec 2026), built to docs/UX_RULES.md:
- Every Data page has a side list of the section's four parts: Datasets, Dictionary, API, How to cite (a row of links
  above the page below 1100 px). The top bar's Data menu reaches each (app/layouts/layout_navbar.py data_links).
- /data: cards of the same size in three named groups (The catalogue, Events, History and groups). Working satellites
  and Object details are ready-made downloads inside the current catalogue's card.
- /data/<dataset>: the controls that change what the table shows (counts you can click, each a plain link, so it
  works with no script) stay with the table; everything that acts on the data is only in the "Get this data" panel,
  in three labelled groups: Download (says which rows it gives for the filter in use), Cite, Use in code. On a phone
  the panel sits directly under the table's controls.
- /data/dictionary/<dataset>: one dataset's fields at a time, a dataset switcher and "Find a field" (a GET form);
  each field's source in its ⓘ help; downloadable as CSV and JSON. The definitions are app/core/data/data_dictionary.json,
  built from the sourced column definitions by pipeline/scripts/build_data_dictionary.py.
- /data/api: a three-step quick start, the address patterns (every dated copy kept for good), curl and Python
  examples, no key needed. The addresses themselves are app/core/data_api.py.
- /data/cite: each file's own citation, the publishers it credits and the cautions.
Site fonts throughout; monospace only in code and addresses (S4).

Owner country (owner, 24 Dec 2026): counted from the objects dataset's owner_country (Space-Track's country code;
GCAT's owner state where Space-Track says CIS or TBD), and the page says so beside the counts.

Visitor text carries no decision numbers, internal model names or run ids (owner rule, 24 Dec 2026); sources sit
behind ⓘ buttons. Every string from the data goes through html.escape.

Memory (512 MB, 2 workers): nothing is parsed at start-up. A page parses the small datasets it shows as it renders
and keeps only the page's bytes (an LRU of PAGE_CACHE pages per worker, keyed by the data's SHA-256, so a data reload
never serves a stale page). Larger files (object_detail, satellite_lifecycle) are read record by record from their
compressed bytes (iter_records), so a page or a download never holds a parsed copy. The objects downloads are the
tracker's own file (app/core/list_download.py: rendered once at start-up).
"""
from __future__ import annotations

import io
import html
import json
import re
import zipfile
import zlib
from collections import Counter, OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from urllib.parse import urlencode

from flask import Response, abort, redirect, request

from app.core import data_api, fcc_filings, filter_spec, list_download, orbit_history
from app.core.data_controls import code_block, format_switch, link_field
from app.core.page_shell import SITE, Shell, html_response
from app.core.state import get_app_data

esc = html.escape
ROUTE = "/data"
SCRIPT = "fleets.js"   # the Fleets pages' script: the menu button, the copy buttons and the ⓘ bubbles
DICTIONARY = Path(__file__).resolve().parent / "data" / "data_dictionary.json"
PAGE_CACHE = 96
PREVIEW_ROWS = 20
FACET_SHOWN = 8          # values shown per count list; the rest behind "All n values"
MISSING = ""             # the query value that selects a gap (no value)
NAME = re.compile(r"^[a-z][a-z_0-9]*$")

# The datasets, in the dictionary's order: (dataset, title, what it holds). Only the datasets the app has right now
# get a card or a page, so nothing ever links to a missing page.
CATALOGUE = (
    ("objects", "Objects in orbit now",
     "Every object tracked today: what it is, who owns it, its orbit and latest elements, and its details: operator, "
     "maker, launch, mass and size."),
    ("satellite_lifecycle", "Every object since 1957",
     "Everything catalogued since the first satellite, including the objects that came down: launch, orbit, owner and end."),
    ("close_passes", "Close passes",
     "Pairs of objects predicted to pass close to each other in the next 24 hours, with how close and how fast."),
    ("reentry_predictions", "Re-entry predictions",
     "Space-Track's messages predicting when and where objects will come down."),
    ("reentries_recent", "Recent re-entries",
     "Objects that came down recently: when, how and where, with what they were."),
    ("recent_manoeuvres", "Orbit changes",
     "Recent changes of height or tilt seen between an object's element sets."),
    ("history_yearly", "Yearly history",
     "Counts per year since 1957: in orbit, launched and came down, by owner, operator, orbit and purpose."),
    ("groupings", "Constellations and systems",
     "The constellations and satellite systems SatTrack groups satellites into, with where each comes from."),
    ("fcc_filings", "US satellite filings",
     "Who has asked the US regulator (the FCC) to launch or change satellites, in its own words, and what it decided."),
)
TITLES = {name: title for name, title, _ in CATALOGUE}
# The landing page's title and description for search results and shared links: what a visitor gets, naming only
# datasets in CATALOGUE (tests/app/test_data_pages.py checks each one named is there, and the lengths).
LANDING_TITLE = "Free satellite data: every object, re-entry and close pass · SatTrack"
LANDING_ABOUT = ("Free satellite data to download as CSV or JSON, no sign-up: every object in orbit now, every object since "
                 "1957, re-entries and close passes, with each field defined and its source named.")
WHAT = {name: what for name, _, what in CATALOGUE}
# The landing page's groups of equal cards (owner's pick, Data section round 4: three named groups). The object details
# are part of the catalogue (every catalogue file holds them after the catalogue fields), not a dataset of their own.
GROUPS = (
    ("The catalogue", ("objects", "satellite_lifecycle")),
    ("Events", ("close_passes", "reentry_predictions", "reentries_recent", "recent_manoeuvres")),
    ("History and groups", ("history_yearly", "groupings")),
    ("Plans", ("fcc_filings",)),
)
# The Data section's side list (owner's pick, round 4: a side list of sections): (key, title, address, icon)
SECTIONS = (
    ("datasets", "Datasets", ROUTE, "grid"),
    ("dictionary", "Dictionary", ROUTE + "/dictionary", "book"),
    ("api", "API", ROUTE + "/api", "code"),
    ("cite", "How to cite", ROUTE + "/cite", "quote"),
)
# Line icons, 24-unit paths drawn at 18 px in the label colour (docs/UX_RULES.md S5)
ICONS = {
    "grid": '<rect x="4" y="4" width="7" height="7" rx="1"/><rect x="13" y="4" width="7" height="7" rx="1"/>'
            '<rect x="4" y="13" width="7" height="7" rx="1"/><rect x="13" y="13" width="7" height="7" rx="1"/>',
    "book": '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2zM8 7h7"/>',
    "code": '<path d="M9 8l-4 4 4 4M15 8l4 4-4 4"/>',
    "quote": '<path d="M7 7h4v5H8c0 2 1 3 3 3M14 7h4v5h-3c0 2 1 3 3 3"/>',
    "objects": '<circle cx="12" cy="12" r="3"/><ellipse cx="12" cy="12" rx="10" ry="4.5" transform="rotate(-25 12 12)"/>',
    "satellite_lifecycle": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "close_passes": '<path d="M3 17C8 15 16 9 21 7M3 7c5 2 13 8 18 10"/>',
    "reentry_predictions": '<circle cx="12" cy="12" r="9"/><path d="M12 7v6M12 16.5v.5"/>',
    "reentries_recent": '<path d="M6 4c4 3 7 8 8 15M14 19l-4-2M14 19l2-4"/>',
    "recent_manoeuvres": '<path d="M4 18c4-1 6-5 8-9s5-5 8-5M16 4h4v4"/>',
    "history_yearly": '<path d="M3 19h18M5 16l4-5 4 3 6-8"/>',
    "groupings": '<path d="M12 3l9 5-9 5-9-5 9-5zM3 13l9 5 9-5"/>',
    "fcc_filings": '<path d="M6 3h9l4 4v14H6zM14 3v5h5M9 13h7M9 17h5"/>',
}
# Fields whose counts can be clicked on a dataset's page, and the columns of its preview table (a nested field as
# "a.object_name"). Hand-picked per dataset: the fields a person narrows by.
FACETS = {
    "objects": ("object_type", "operational_status", "orbit_class", "owner_country", "satellite_constellation_name"),
    "reentry_predictions": ("object_type", "decay_direction", "flag_latest_message"),
    "reentries_recent": ("sat_type_class", "reentry_status_name"),
    "history_yearly": ("measure", "breakdown", "object_kind"),
    "groupings": ("grouping_kind", "grouping_origin"),
}
PREVIEW = {
    "objects": ("satcat_id", "object_name", "object_type", "operational_status", "orbit_class", "owner_country",
                "launch_year"),
    "satellite_lifecycle": ("jcat", "satcat_id", "gcat_name", "sat_type_class", "gcat_launch_date"),
    "close_passes": ("closest_utc", "miss_km", "relative_speed_km_s", "a.object_name", "b.object_name"),
    "reentry_predictions": ("satcat_id", "object_name", "predicted_decay_epoch", "decay_window_minutes",
                            "flag_latest_message"),
    "reentries_recent": ("satcat_id", "gcat_name", "sat_type_class", "descent_date", "reentry_status_name"),
    "recent_manoeuvres": ("satcat_id", "object_name", "window_end", "height_change_km", "inclination_change_deg"),
    "history_yearly": ("measure", "breakdown", "group_name", "object_kind", "year", "object_count"),
    "groupings": ("grouping_kind", "grouping_name", "satellite_count", "active_satellite_count", "grouping_source_name"),
}
# The ready-made download inside the catalogue: working satellites (payloads GCAT says are still operating)
WORKING = {"object_type": "PAYLOAD", "operational_status": "Active"}
OWNER_NOTE = ("Owner country is the owner Space-Track lists for each object. Where Space-Track says CIS (the "
              "Commonwealth of Independent States) or TBD (to be decided), SatTrack uses the owner state GCAT gives "
              "instead. An object with more than one owner is counted once, under its joint name (e.g. "
              "France / Germany), so the counts add up to the total.")


# ------------------------------------------------------------------------------------------------- the data
def _dictionary():
    if not hasattr(_dictionary, "doc"):
        _dictionary.doc = json.loads(DICTIONARY.read_text(encoding="utf-8"))
        _dictionary.by = {d["dataset"]: {f["field"]: f for f in d["fields"]} for d in _dictionary.doc["datasets"]}
    return _dictionary.doc


def definition(dataset, field):
    _dictionary()
    return _dictionary.by.get(dataset, {}).get(field)


def _contract_columns(dataset):
    """The CSV columns of a dataset, in its contract's record order: a nested object's fields as "a.satcat_id"."""
    contract = json.loads((data_api.CONTRACTS_DIR / f"{dataset}.schema.json").read_text(encoding="utf-8"))
    records = contract["properties"]["records"]
    record = records.get("items") or {}
    if "$ref" in record:
        record = contract["$defs"][record["$ref"].rsplit("/", 1)[-1]]
    out = []
    for field, prop in record.get("properties", {}).items():
        if prop.get("type") == "object" and prop.get("properties"):
            out += [f"{field}.{sub}" for sub in prop["properties"]]
        else:
            out.append(field)
    return out


def value_at(record, path):
    for part in path.split("."):
        record = record.get(part) if isinstance(record, dict) else None
    return record


iter_records = data_api.iter_records   # a dataset's records one at a time from its gzip bytes


class Source:
    """One dataset as a page reads it: its envelope header, its compressed bytes and its SHA-256."""

    def __init__(self, name, head, gz, sha):
        self.name, self.head, self.gz, self.sha = name, head, gz, sha

    def records(self):
        return iter_records(self.gz)


def sources():
    """{dataset: Source} of every dataset the app holds now, in the landing table's order."""
    datasets = get_app_data()["data"].get("datasets", {})
    heads = data_api.heads(datasets)
    out = {}
    for name, _, _ in CATALOGUE:
        if name in heads:
            entry = datasets[name]["gzip"]
            out[name] = Source(name, heads[name], entry["body"], entry["sha256"])
        elif name == "recent_manoeuvres" and orbit_history.enabled():
            try:
                body = orbit_history.recent_manoeuvres_bytes("gzip")
            except orbit_history.Unavailable:
                body = None
            if body:
                import hashlib
                out[name] = Source(name, data_api.envelope_head(body), body, hashlib.sha256(body).hexdigest())
    return out


def filters_from(args, allowed):
    """{field: value} from the address's query: only the dataset's count fields, one value each (MISSING: a gap)."""
    return {f: args.get(f) for f in allowed if f in args}


def _matches(record, filters):
    for field, want in filters.items():
        have = record.get(field)
        if want == MISSING:
            if have is not None:
                return False
        elif have is None or str(have) != want:
            return False
    return True


def summarise(src, filters, facets, preview_cols, rows=PREVIEW_ROWS):
    """One pass over the records: the matching count, each count field's values (with the other filters applied, so a
    count is what a click would show) and the first `rows` matching rows."""
    counts = {f: Counter() for f in facets}
    shown, total = [], 0
    for rec in src.records():
        ok = {f: _matches(rec, {f: v}) for f, v in filters.items()}
        if all(ok.values()):
            total += 1
            if len(shown) < rows:
                shown.append([value_at(rec, c) for c in preview_cols])
        for f in facets:
            if all(v for g, v in ok.items() if g != f):
                counts[f][rec.get(f)] += 1
    return total, counts, shown


def summarise_objects(filters, rows=PREVIEW_ROWS):
    """The same for the current catalogue, from the tracker's filter table (already in memory)."""
    table = get_app_data()["filter"]["table"]
    masks = {}
    for f, want in filters.items():
        col = table[f]
        masks[f] = col.isna() if want == MISSING else col.astype("string").eq(want).fillna(False)
    every = None
    for m in masks.values():
        every = m if every is None else (every & m)
    chosen = table if every is None else table[every]
    counts = {}
    for f in FACETS["objects"]:
        sub = table
        for g, m in masks.items():
            if g != f:
                sub = sub[m.loc[sub.index]]
        counts[f] = Counter({(None if k != k else k): int(v) for k, v in sub[f].value_counts(dropna=False).items()})
    cols = PREVIEW["objects"]
    shown = [[_plain(r[c]) for c in cols] for _, r in chosen.head(rows).iterrows()]
    return len(chosen), counts, shown


def _plain(v):
    if v is None:
        return None
    try:
        if v != v:   # NaN
            return None
    except (TypeError, ValueError):
        return v
    if hasattr(v, "item"):
        v = v.item()
    if isinstance(v, float) and v.is_integer():   # a whole-number column with gaps is float in pandas
        return int(v)
    return v


def objects_spec(filters):
    """The tracker's filter spec for these filters (the download's own notes then say what was chosen)."""
    clauses = []
    for f, want in filters.items():
        if want == MISSING:
            clauses.append({"field": f, "op": "is_missing", "value": True})
        else:
            clauses.append({"field": f, "op": "in", "value": [int(want) if want.lstrip("-").isdigit() and f == "launch_year" else want]})
    return {"version": 1, "clauses": clauses}


# ------------------------------------------------------------------------------------------------ pieces of page
def n(value):
    return f"{value:,}" if isinstance(value, int) else "–"


def when(stamp):
    """'22 Dec 2026, 15:27 UTC' from an ISO time; '' when there is none."""
    if not stamp:
        return ""
    try:
        t = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return str(stamp)
    return f"{t.day} {t:%b %Y, %H:%M} UTC"


def info(ident, inner_html, label="Source"):
    """A ⓘ button and its bubble (the Fleets pages' pattern: static/pages/fleets.js shows the button and turns the
    text into a bubble; with no script the text is a plain line)."""
    return (f'<button type="button" class="fl-info" id="{ident}-info" aria-expanded="false" aria-controls="{ident}-pop" '
            f'aria-label="{esc(label)}" hidden>ⓘ</button><span class="fl-pop" id="{ident}-pop">{inner_html}</span>')


def source_html(dataset, field, head):
    """A field's source, for its ⓘ: the publishers (linked) the definition comes from."""
    d = definition(dataset, field) or {}
    src = d.get("source")
    if src and src.get("publishers"):
        links = ", ".join(f'<a href="{esc(url)}" rel="noopener">{esc(name)}</a>' for name, url in src["publishers"])
        return (f"Worked out by SatTrack from: {links}." if src.get("derived") else f"Source: {links}.")
    credits = "; ".join(head.get("attribution") or []) if head else ""
    return esc(f"Source: SatTrack, from this dataset's sources{': ' + credits if credits else ''}.")


def credits_html(head):
    lines = [esc(a) for a in (head.get("attribution") or [])]
    return "<br>".join(lines) or "SatTrack"


def citation_text(name, head):
    """The dataset's own "cite as" line (its envelope's citation), or the same form for a file from before it had one."""
    if head.get("citation"):
        return head["citation"]
    year = (head.get("generated_at") or "")[:4] or str(datetime.now(timezone.utc).year)
    gen = (head.get("generated_at") or "")[:16]
    text = f"SatTrack ({year}). {name}, latest{', generated ' + gen + 'Z' if gen else ''} [data set]. {SITE}/data/v1/{name}/latest.json."
    for line in head.get("attribution") or []:
        text += " " + line.rstrip(".") + "."
    return text


def citation_address(name, head):
    """The dated copy the citation names (its envelope's citation_url), else the latest address."""
    return head.get("citation_url") or f"{SITE}{data_api.API_PATH}/{name}/latest.json"


def link(path, params):
    q = urlencode({k: v for k, v in params.items()})
    return f"{path}?{q}" if q else path


def label_of(value):
    return "No value" if value is None else str(value)


def field_label(name, field):
    """The name people see for a field: the tracker's own label for a catalogue field, else the field's name as the
    files hold it (no invented labels)."""
    if name == "objects":
        try:
            return filter_spec.label(field)
        except KeyError:
            pass
    return field


def icon(name):
    return (f'<svg class="dt-ico" viewBox="0 0 24 24" aria-hidden="true" focusable="false">{ICONS.get(name, ICONS["grid"])}'
            '</svg>')


def sections_nav(current, dataset=None):
    """The Data section's side list: Datasets (with the dataset open now under it), Dictionary, API, How to cite.
    Below 1100 px wide it is a row of links above the page (assets/08_data.css)."""
    items = []
    for key, title, href, ico in SECTIONS:
        on = key == current
        sub = (f'<a class="dt-sub" id="data-nav-ds-{esc(dataset)}" href="{ROUTE}/{esc(dataset)}" aria-current="page">'
               f'{esc(TITLES.get(dataset, dataset))}</a>') if key == "datasets" and dataset else ""
        items.append(f'<li><a class="dt-sec{" dt-on" if on else ""}" id="data-nav-{key}" href="{href}"'
                     f'{" aria-current=\"page\"" if on and not dataset else ""}>{icon(ico)}<span>{esc(title)}</span></a>{sub}</li>')
    return f'<nav class="dt-sections" aria-label="Data sections"><ul>{"".join(items)}</ul></nav>'


def frame(page_id, current, content, dataset=None):
    return (f'<div class="x-frame"><div class="dt-wrap">{sections_nav(current, dataset)}'
            f'<main class="x-page x-sat fl-page dt-page" id="{page_id}">{content}</main></div></div>')


def crumb(*parts):
    """Data › Datasets › … (each part (title, href))."""
    links = [f'<a id="data-back" href="{ROUTE}">Data</a>'] + [f'<a href="{esc(h)}">{esc(t)}</a>' for t, h in parts]
    return f'<p class="dt-crumb">{" <span aria-hidden=\"true\">›</span> ".join(links)}</p>'


def table_html(name, cols, rows, ident):
    head = "".join(f'<th scope="col">{esc(field_label(name, c))}</th>' for c in cols)
    body = "".join("<tr>" + "".join(f"<td>{esc(list_download.LIST_SEPARATOR.join(map(str, v)) if isinstance(v, list) else label_of(v) if v is None else str(v))}</td>"
                                    for v in r) + "</tr>" for r in rows)
    if not rows:
        body = f'<tr><td colspan="{len(cols)}">No rows match.</td></tr>'
    return (f'<div class="dt-scroll" tabindex="0" role="region" aria-label="Preview of the first rows">'
            f'<table class="fl-table dt-table" id="{ident}"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')


# ------------------------------------------------------------------------------------------------------ the pages
def _fields_of(name):
    if name == "objects":   # the catalogue's files hold every catalogue field and then every detail field
        return len(list_download.OBJECT_FIELDS), len(list_download.DETAIL_FIELDS)
    return len(_dictionary_by(name)), 0


# The two catalogue choices (owner, 24 Dec 2026: "not easy to see how to select the full catalogue"): shown side by
# side at the top of the landing page, and as a switch above the table on both pages. Both are always drawn: a dataset
# the app does not hold right now says so instead of disappearing.
CHOICES = ("objects", "satellite_lifecycle")
ALWAYS = (*CHOICES, "fcc_filings")   # cards that are always drawn (D-151: the filings page says so too when it has no file)
CAME_DOWN = {}   # the full history's SHA-256 -> how many of its objects came down (one pass over the records, 0.8 s)


def came_down(src):
    """How many objects in the full history came down to Earth (its orbit_end_kind field), counted from the file."""
    if src.sha not in CAME_DOWN:
        CAME_DOWN.clear()
        CAME_DOWN[src.sha] = sum(1 for r in src.records() if r.get("orbit_end_kind") == "came_down_to_earth")
    return CAME_DOWN[src.sha]


def choice_note(name, src):
    """The line under a catalogue choice's title."""
    if name == "satellite_lifecycle" and src is not None:
        return f"Including the {n(came_down(src))} that came down to Earth."
    return ""


def unavailable_card(name):
    return (f'<article class="dt-card dt-off" id="data-card-{name}"><h3 class="dt-ch">{icon(name)}<span>{esc(TITLES[name])}</span>'
            '</h3><p class="dt-cd">' + esc(WHAT[name]) + '</p>'
            f'<p class="dt-cm" id="data-off-{name}">Not available right now. It is back after the next data update.</p></article>')


def scope_switch(current, srcs):
    """"In orbit now" | "Every object since 1957": one segmented control of two links above the table (it changes
    the dataset, so the filters start again)."""
    items = []
    for name, label in (("objects", "In orbit now"), ("satellite_lifecycle", "Every object since 1957")):
        src = srcs.get(name)
        count = f' <span class="dt-c">{n(src.head.get("count"))}</span>' if src is not None else ""
        if name == current:
            items.append(f'<a id="data-scope-{name}" href="{ROUTE}/{name}" aria-current="page">{esc(label)}{count}</a>')
        elif src is not None:
            items.append(f'<a id="data-scope-{name}" href="{ROUTE}/{name}">{esc(label)}{count}</a>')
        else:
            items.append(f'<span class="dt-scope-off" id="data-scope-{name}">{esc(label)}: not available right now</span>')
    return f'<nav class="dt-scope" id="data-scope" aria-label="Which objects">{"".join(items)}</nav>'


def _card(name, src, srcs):
    title = TITLES[name]
    count = src.head.get("count")
    fields, extra = _fields_of(name)
    meta = f"{n(count)} rows · {fields + extra} fields"
    slices = ""
    if name == "objects":
        working, _, _ = summarise_objects(WORKING, rows=0)
        rows = [("working", "Working satellites", working, link(f"{ROUTE}/objects", WORKING),
                 link(f"{ROUTE}/objects/download.csv", WORKING))]
        slices = ('<div class="dt-slices"><p class="dt-slh">Ready-made</p><ul>' + "".join(
            f'<li><a id="data-open-{k}" href="{esc(page)}">{esc(t)}</a><span class="dt-c">{n(c)}</span>'
            f'<a class="dt-csv" id="data-csv-{k}" href="{esc(csv)}" download aria-label="{esc(t)}: download CSV">CSV</a></li>'
            for k, t, c, page, csv in rows) + "</ul></div>")
    if name in CHOICES:   # the count in the title area, so the two choices compare at a glance
        head = (f'<h3 class="dt-ch">{icon(name)}<span>{esc(title)}</span>'
                f'<span class="dt-cnum" id="data-count-{name}">{n(count)}</span></h3>')
        note = choice_note(name, src)
        lede = f'<p class="dt-cd">{esc(WHAT[name])}{" " + esc(note) if note else ""}</p>'
        meta = f"{fields + extra} fields"
    else:
        head = f'<h3 class="dt-ch">{icon(name)}<span>{esc(title)}</span></h3>'
        lede = f'<p class="dt-cd">{esc(WHAT[name])}</p>'
    return (f'<article class="dt-card" id="data-card-{name}">{head}'
            f'{lede}<p class="dt-cm">{esc(meta)}</p>{slices}'
            f'<p class="dt-cf"><a class="dt-btn" id="data-csv-{name}" href="{ROUTE}/{name}/download.csv" download>Download CSV</a>'
            f'<a class="dt-go" id="data-open-{name}" href="{ROUTE}/{name}">See the dataset →</a></p></article>')


def landing(srcs, shell):
    groups = []
    for gi, (heading, names) in enumerate(GROUPS):
        cards = [_card(name, srcs[name], srcs) if name in srcs else unavailable_card(name)
                 for name in names if name in srcs or name in ALWAYS]
        if cards:
            groups.append(f'<section class="dt-group" aria-labelledby="data-g{gi}"><h2 class="dt-gh" id="data-g{gi}">'
                          f'{esc(heading)}</h2><div class="dt-cards">{"".join(cards)}</div></section>')
    content = ('<h1 class="x-ptitle">Data</h1>'
               '<p class="x-finding" id="data-finding">Every dataset behind SatTrack, free to download as CSV or JSON, '
               'with what each field means and where it comes from. No sign-up and no key.</p>' + "".join(groups))
    return shell.document(LANDING_TITLE, frame("page-data", "datasets", content), current="nav-data", description=LANDING_ABOUT,
                          canonical=f"{SITE}{ROUTE}")


def facet_html(name, field, counts, filters, head):
    chosen = filters.get(field)
    items = sorted(counts.items(), key=lambda kv: (-kv[1], label_of(kv[0])))

    def one(value, count, i):
        key = MISSING if value is None else str(value)
        on = chosen is not None and chosen == key
        params = dict(filters)
        if on:
            params.pop(field)
        else:
            params[field] = key
        return (f'<li><a class="dt-count{" dt-on" if on else ""}" id="data-f-{field}-{i}" href="{esc(link(f"{ROUTE}/{name}", params))}"'
                f'{" aria-current=\"true\"" if on else ""}><span class="dt-v">{esc(label_of(value))}</span>'
                f'<span class="dt-c">{n(count)}</span></a></li>')
    shown = "".join(one(v, c, i) for i, (v, c) in enumerate(items[:FACET_SHOWN]))
    rest = "".join(one(v, c, i + FACET_SHOWN) for i, (v, c) in enumerate(items[FACET_SHOWN:]))
    more = (f'<details class="dt-allv"><summary id="data-f-{field}-more">All {n(len(items))} values</summary>'
            f'<ul class="dt-counts">{rest}</ul></details>') if rest else ""
    d = definition(name, field) or {}
    extra = f"<br><br>{esc(OWNER_NOTE)}" if field == "owner_country" else ""
    return (f'<section class="dt-facet" aria-labelledby="data-fh-{field}"><h3 class="dt-fh" id="data-fh-{field}">'
            f'{esc(field_label(name, field))}{info(f"data-fd-{field}", esc(d.get("definition", "")) + " " + source_html(name, field, head) + extra, "What this means")}</h3>'
            f'<ul class="dt-counts">{shown}</ul>{more}</section>')


def your_link(name, filters, ext="csv"):
    """The address of exactly these rows: the catalogue's open address with the filters in its query (named as the
    file's own columns; an empty value is a gap), else the dataset's download address. None when there is none
    (a filtered JSON of a dataset other than the catalogue)."""
    if name == "objects":
        return link(f"{SITE}{data_api.API_PATH}/objects/latest.{ext}", filters)
    if ext == "json":
        return None if filters else f"{SITE}{data_api.API_PATH}/{name}/latest.json"
    return link(f"{SITE}{ROUTE}/{name}/download.csv", filters)


def get_panel(name, head, filters, total):
    """"Get this data" (owner's picks, Data section round 5, group B, then 24 Dec: "too many floating, unsectioned pills
    and buttons"): four sections, each a small heading over one row of controls. Download (the rows, a CSV | JSON
    switch, one Download button, small text links for the ZIP and every row), Your link (one field with a copy button),
    Cite (one button, the citation in its ⓘ) and Use in code (closed). Notes live in ⓘ; only the caution is shown."""
    every = head.get("count")
    rows_text = f"{n(total)} rows match your filter" if filters else f"All {n(every)} rows"
    csv_url, json_url = your_link(name, filters), your_link(name, filters, "json")
    cat, det = _fields_of(name)
    what = (f"Each row has the {cat} catalogue fields, then the {det} detail fields." if det else
            f"Each row has the {cat} fields.") + " The CSV starts with notes on the filters and sources. The link always gives the newest data."
    def rel(url):   # the download button stays on this site (a preview or a copy of it); the link field names the address
        return url[len(SITE):] if url and url.startswith(SITE) else url
    alt = f' data-csv="{esc(rel(csv_url))}" data-json="{esc(rel(json_url))}"' if json_url else ""
    small = [f'<a id="data-dl-shown-zip" href="{esc(link(f"{ROUTE}/{name}/download.zip", filters))}" download>With definitions (ZIP)</a>']
    if filters:
        small.append(f'<a id="data-dl-all" href="{esc(rel(your_link(name, {})))}" download>Download all {n(every)} rows instead</a>')
    cite, address = citation_text(name, head), citation_address(name, head)
    caution = f'<p class="dt-foot" id="data-caution">{esc(head["caution"])}</p>' if head.get("caution") else ""
    return ('<aside class="dt-get" aria-labelledby="data-get-h"><h2 class="dt-geth" id="data-get-h">Get this data</h2>'
            '<section class="dt-g" aria-labelledby="data-g-dl"><h3 id="data-g-dl">Download</h3>'
            f'<p class="dt-gwhat" id="data-dl-shown-what">{rows_text}{info("data-dl-note", esc(what), "What the file holds")}</p>'
            f'<div class="dt-grow">{format_switch("data", bool(json_url))}'
            f'<a class="dt-btn dt-main" id="data-dl-shown" href="{esc(rel(csv_url))}"{alt} download>Download</a></div>'
            f'<p class="dt-gsmall dt-glinks">{"".join(small)}</p></section>'
            '<section class="dt-g" aria-labelledby="data-g-link"><h3 id="data-g-link">Your link</h3>'
            f'{link_field("data", csv_url, json_url)}</section>'
            '<section class="dt-g" aria-labelledby="data-g-cite"><h3 id="data-g-cite">Cite</h3>'
            f'<div class="dt-grow"><button type="button" class="dt-btn" id="data-copy-cite" data-copy="{esc(cite)}" hidden>'
            f'Copy citation</button>{info("data-cite", esc(cite) + "<br><br>It names a dated copy that never changes: " + f"<a href=\"{esc(address)}\">{esc(address)}</a>", "The citation")}'
            f'<a class="dt-go" id="data-to-cite" href="{ROUTE}/cite">How to cite →</a></div></section>'
            f'{code_block("data", name, csv_url, json_url)}{caution}</aside>')


def dataset_page(name, src, filters, shell, srcs=None):
    head = src.head
    facets = FACETS.get(name, ())
    if name == "objects":
        total, counts, shown = summarise_objects(filters)
    else:
        total, counts, shown = summarise(src, filters, facets, PREVIEW.get(name, ()))
    title = TITLES[name]
    every = head.get("count")
    cat, det = _fields_of(name)
    chips = "".join(f'<a class="dt-chip" id="data-clear-{f}" href="{esc(link(f"{ROUTE}/{name}", {g: v for g, v in filters.items() if g != f}))}">'
                    f'{esc(field_label(name, f))}: {esc(label_of(None if v == MISSING else v))} <span aria-hidden="true">×</span>'
                    f'<span class="visually-hidden"> (remove)</span></a>' for f, v in filters.items())
    chosen = (f'<p class="dt-chosen" id="data-chosen">Showing {n(total)} of {n(every)} rows {chips} '
              f'<a id="data-clear-all" href="{ROUTE}/{name}">Show every row</a></p>') if filters else \
        f'<p class="dt-chosen" id="data-chosen">Showing all {n(every)} rows.</p>'
    side = ""
    if facets:
        picked = f" · {len(filters)} chosen" if filters else ""
        side = (f'<details class="dt-facets" id="data-facets" open><summary id="data-facets-toggle">Narrow the table{picked}'
                f'</summary><div class="dt-facetlist" aria-label="Counts: choose one to narrow the table">'
                + "".join(facet_html(name, f, counts[f], filters, head) for f in facets) + '</div></details>')
    preview_note = (f"The first {min(PREVIEW_ROWS, total)} rows, a few of the {cat + det} fields." if total else "")
    content = (crumb(("Datasets", ROUTE))
               + f'<h1 class="x-ptitle">{esc(title)}</h1><p class="x-finding" id="data-finding">{esc(WHAT[name])}</p>'
               f'<p class="dt-facts" id="data-facts">{n(every)} rows · {cat + det} fields · sources '
               f'{info("data-sources", credits_html(head), "Sources")}</p>'
               f'<div class="dt-ds{"" if facets else " dt-nofacets"}">'
               f'<div class="dt-a-chosen">{scope_switch(name, srcs or {name: src}) if name in CHOICES else ""}{chosen}</div>'
               + (f'<div class="dt-a-facets">{side}</div>' if facets else "")
               + f'<div class="dt-a-get">{get_panel(name, head, filters, total)}</div>'
               f'<div class="dt-a-table"><h2 class="fl-h2">Preview</h2><p class="x-cap">{esc(preview_note)}</p>'
               f'{table_html(name, PREVIEW.get(name, ()), shown, "data-preview")}'
               f'<p class="x-cap" id="data-fields">What each of the {cat + det} fields means: '
               f'<a id="data-to-dictionary" href="{ROUTE}/dictionary/{name}">data dictionary →</a></p>'
               '</div></div>')
    return shell.document(f"{title} · Data · SatTrack", frame(f"page-data-{esc(name)}", "datasets", content, dataset=name),
                          current="nav-data", description=f"{title}: {WHAT[name]} Download as CSV or JSON.",
                          canonical=f"{SITE}{ROUTE}/{name}", index=not filters)


def _dictionary_by(name):
    _dictionary()
    return list(_dictionary.by.get(name, {}))


def dictionary_page(name, srcs, query, shell):
    """One dataset's fields at a time, with a dataset switcher and "Find a field" (a plain GET form: it works with no
    script and the address keeps the search)."""
    doc = _dictionary()
    names = [ds["dataset"] for ds in doc["datasets"] if ds["dataset"] in TITLES and (ds["dataset"] in srcs or ds["dataset"] == name)]
    ds = next(d for d in doc["datasets"] if d["dataset"] == name)
    head = srcs[name].head if name in srcs else {}
    q = (query or "").strip()

    def hits(fields):
        return [f for f in fields if not q or q.lower() in f["field"].lower() or q.lower() in f["definition"].lower()]
    fields = hits(ds["fields"])
    total = len(ds["fields"])
    # The catalogue's files hold the object details after the catalogue fields: listed here, under their own heading
    detail = next((d for d in doc["datasets"] if d["dataset"] == "object_detail"), None) if name == "objects" else None
    # (not its catalogue number, nor a field the files take from the catalogue record, already listed above)
    skip = {"satcat_id", *list_download.FROM_OBJECTS}
    detail_fields = [f for f in hits(detail["fields"]) if f["field"] not in skip] if detail else []
    if detail:
        total += len([f for f in detail["fields"] if f["field"] not in skip])
    tabs = "".join(f'<a class="dt-tab{" dt-on" if d == name else ""}" id="data-dict-{esc(d)}" href="{ROUTE}/dictionary/{esc(d)}"'
                   f'{" aria-current=\"page\"" if d == name else ""}>{esc(TITLES.get(d, d))}</a>' for d in names)
    def row(ds_name, f, anchor):
        label = field_label(ds_name, f["field"])
        json_only = ds_name == "objects" and f["field"] not in (*list_download.OBJECT_FIELDS, *list_download.FROM_OBJECTS)
        return (f'<tr id="{esc(anchor)}"><th scope="row" class="dt-fname">{esc(label)}'
                + (f'<span class="dt-fid">{esc(f["field"])}</span>' if label != f["field"] else "")
                + ('<span class="dt-tag">JSON only</span>' if json_only else "")
                + f'</th><td>{esc(f["definition"])}</td><td class="dt-fsrc">'
                f'{info(f"dd-{anchor}", source_html(ds_name, f["field"], head))}</td></tr>')
    rows = "".join(row(name, f, f["field"]) for f in fields)
    if detail_fields:
        rows += ('<tr class="dt-sub" id="details"><th scope="rowgroup" colspan="3">Object details: the fields after the '
                 'catalogue fields in every catalogue file</th></tr>'
                 + "".join(row("object_detail", f, "detail-" + f["field"]) for f in detail_fields))
    fields = fields + detail_fields
    if not fields:
        rows = f'<tr><td colspan="3">No field of this dataset matches "{esc(q)}".</td></tr>'
    found = (f'{len(fields)} of {total} fields match "{esc(q)}". <a id="data-dict-clear" href="{ROUTE}/dictionary/{esc(name)}">'
             'Show every field</a>') if q else f'{total} fields, in the order the files hold them.'
    if name == "objects" and not q:
        cat, det = _fields_of("objects")
        found = (f'{total} fields, in the order the files hold them. The CSV holds {cat + det} of them: '
                 f'{total - cat - det} marked JSON only are in the JSON file alone.')
    content = (crumb()
               + '<h1 class="x-ptitle">Data dictionary</h1>'
               '<p class="x-finding" id="data-finding">What each field means, with an example. The ⓘ names its source.</p>'
               f'<nav class="dt-tabs" aria-label="Datasets">{tabs}</nav>'
               f'<form class="dt-find" method="get" action="{ROUTE}/dictionary/{esc(name)}" role="search">'
               f'<label for="data-find">Find a field</label><input id="data-find" name="q" type="search" value="{esc(q)}" '
               'placeholder="e.g. launch, owner, mass">'
               '<button type="submit" class="dt-btn" id="data-find-go">Find</button></form>'
               f'<p class="x-cap" id="data-dict-count">{found}</p>'
               '<div class="dt-scroll" tabindex="0" role="region" aria-label="Fields">'
               f'<table class="fl-table dt-dict" id="data-dict"><thead><tr><th scope="col">Field</th><th scope="col">What it means</th>'
               f'<th scope="col"><span class="visually-hidden">Source</span></th></tr></thead><tbody>{rows}</tbody></table></div>'
               '<p class="dt-gbtns dt-dictdl">'
               f'<a class="dt-btn" id="data-dict-csv" href="{ROUTE}/dictionary.csv?dataset={esc(name)}" download>This list: CSV</a>'
               f'<a class="dt-btn" id="data-dict-all-csv" href="{ROUTE}/dictionary.csv" download>Every dataset: CSV</a>'
               f'<a class="dt-btn" id="data-dict-json" href="{ROUTE}/dictionary.json">Every dataset: JSON</a></p>')
    return shell.document(f"{TITLES.get(name, name)} fields · Data dictionary · SatTrack",
                          frame("page-data-dictionary", "dictionary", content), current="nav-data",
                          description=f"Every field of SatTrack's {TITLES.get(name, name)} dataset, in plain words with its source.",
                          canonical=f"{SITE}{ROUTE}/dictionary/{name}", index=not q)


ADDRESSES = (
    ("latest", "Latest", "/{dataset}/latest.json", "The newest copy, replaced at every update"),
    ("runs", "Each update", "/{dataset}/runs/{YYYY-MM-DDTHHMMZ}.json", "Kept for good"),
    ("daily", "Each day", "/{dataset}/daily/{YYYY-MM-DD}.json", "The day's first update, kept for good"),
    ("monthly", "Each month", "/{dataset}/monthly/{YYYY-MM}.json", "The month's first daily copy, kept for good"),
    ("list", "List of copies", "/{dataset}/index.json", "The last 31 days' copies, with links to each older month's list"),
)


def api_page(srcs, shell):
    names = list(srcs)
    first = "objects" if "objects" in srcs else (names[0] if names else "objects")
    base = f"{SITE}{data_api.API_PATH}"
    rows = "".join(f'<tr id="api-row-{k}"><th scope="row">{esc(t)}</th><td><code class="dt-addr">{esc(p)}</code></td>'
                   f'<td>{esc(kept)}</td></tr>' for k, t, p, kept in ADDRESSES)
    ds_rows = "".join(f'<tr><td><code>{esc(n_)}</code></td><td><a href="{ROUTE}/{esc(n_)}">{esc(TITLES.get(n_, n_))}</a></td></tr>'
                      for n_ in names)
    curl = f"curl --compressed -o {first}.json {base}/{first}/latest.json"
    python = (f'import requests\n\ndoc = requests.get("{base}/{first}/latest.json", timeout=60).json()\n'
              'print(doc["count"], "rows, updated", doc["generated_at"])\n'
              'rows = doc["records"]          # a list of records; pandas: pd.DataFrame(rows)\n'
              'print(doc.get("citation"))     # how to cite this copy')
    steps = (("1", "Choose a dataset", f"Each has a name, as in its file: {len(names)} in the table below."),
             ("2", "Fetch its address", "The latest copy, or a dated copy that never changes."),
             ("3", "Cite the copy", "Each file carries a ready-made citation naming its dated copy."))
    content = (crumb()
               + '<h1 class="x-ptitle">API: SatTrack data in code</h1>'
               '<p class="x-finding" id="data-finding">Every dataset has fixed JSON addresses. '
               '<span class="dt-key" id="api-nokey">No key, no sign-up</span></p>'
               '<ol class="dt-steps" id="api-steps">' + "".join(
                   f'<li class="dt-step"><span class="dt-num" aria-hidden="true">{k}</span><h2>{esc(t)}</h2><p>{esc(d)}</p></li>'
                   for k, t, d in steps) + '</ol>'
               f'<h2 class="fl-h2" id="api-addresses">Addresses</h2><p class="x-cap">Each starts <code>{esc(base)}</code>.</p>'
               '<div class="dt-scroll" tabindex="0" role="region" aria-label="Addresses">'
               '<table class="fl-table dt-api" id="api-patterns"><thead><tr><th scope="col">Copy</th><th scope="col">Address</th>'
               f'<th scope="col">Kept</th></tr></thead><tbody>{rows}</tbody></table></div>'
               f'<p class="x-cap">Every dataset with its newest copy: <a id="api-index" href="{data_api.API_PATH}/index.json">'
               f'{esc(data_api.API_PATH)}/index.json</a>. Field definitions: the <a href="{ROUTE}/dictionary">data dictionary</a>, '
               'or each dataset\'s JSON Schema at <code>/{dataset}/schema/{n}.json</code>.</p>'
               '<h2 class="fl-h2" id="api-examples">Examples</h2><p class="x-cap">Download the newest copy:</p>'
               f'<pre class="dt-pre" id="api-curl"><code>{esc(curl)}</code></pre>'
               '<p class="dt-gbtns"><button type="button" class="dt-btn" id="api-copy-curl" data-copy-from="api-curl" hidden>Copy</button></p>'
               '<p class="x-cap">In Python:</p>'
               f'<pre class="dt-pre" id="api-python"><code>{esc(python)}</code></pre>'
               '<p class="dt-gbtns"><button type="button" class="dt-btn" id="api-copy-python" data-copy-from="api-python" hidden>Copy</button></p>'
               '<h2 class="fl-h2" id="api-datasets-h">Datasets</h2>'
               '<div class="dt-scroll" tabindex="0" role="region" aria-label="Datasets">'
               '<table class="fl-table dt-api" id="api-datasets"><thead><tr><th scope="col">Name</th><th scope="col">Dataset</th></tr></thead>'
               f'<tbody>{ds_rows}</tbody></table></div>'
               '<h2 class="fl-h2" id="api-fair-h">Fair use</h2>'
               '<p class="x-cap" id="api-fair">Dated copies never change, so keep the ones you use. A few downloads at a '
               'time, please: when the server is busy it answers 503 with a Retry-After time.</p>')
    return shell.document("API · Data · SatTrack", frame("page-data-api", "api", content), current="nav-data",
                          description="SatTrack's open JSON addresses: the latest data and dated copies, no key needed.",
                          canonical=f"{SITE}{ROUTE}/api")


def cite_page(srcs, shell):
    """How to cite: every file's own citation, the publishers to credit, and the caution on public element sets."""
    first = "objects" if "objects" in srcs else next(iter(srcs), None)
    example = citation_text(first, srcs[first].head) if first else ""
    credits = []
    for src in srcs.values():
        for line in src.head.get("attribution") or []:
            if line not in credits and not line.startswith("Definitions:"):
                credits.append(line)
    cautions = []
    for src in srcs.values():
        c = src.head.get("caution")
        if c and c not in cautions:
            cautions.append(c)
    content = (crumb()
               + '<h1 class="x-ptitle">How to cite</h1>'
               '<p class="x-finding" id="data-finding">Every file carries its own citation, naming the dated copy it came '
               'from. Dated copies never change, so anyone can check a result against the exact data it used.</p>'
               '<h2 class="fl-h2">A citation</h2>'
               f'<p class="dt-cite" id="cite-example">{esc(example)}</p>'
               '<p class="dt-gbtns"><button type="button" class="dt-btn" id="cite-copy" data-copy-from="cite-example" hidden>'
               'Copy citation</button></p>'
               '<p class="x-cap">Each dataset\'s page has its own, under "Get this data", and each JSON file has it in its '
               '<code>citation</code> field.</p>'
               '<h2 class="fl-h2">The publishers it credits</h2>'
               f'<ul class="dt-credits" id="cite-credits">{"".join(f"<li>{esc(c)}</li>" for c in credits)}</ul>'
               f'<p class="x-cap">Licences and full credits: <a id="cite-sources" href="/sources">Sources</a>.</p>'
               + ('<h2 class="fl-h2">Please keep these cautions</h2><ul class="dt-credits" id="cite-cautions">'
                  + "".join(f"<li>{esc(c)}</li>" for c in cautions) + "</ul>" if cautions else ""))
    return shell.document("How to cite · Data · SatTrack", frame("page-data-cite", "cite", content), current="nav-data",
                          description="How to cite SatTrack's datasets: each file's own citation and the publishers it credits.",
                          canonical=f"{SITE}{ROUTE}/cite")


def missing_page(name, shell):
    content = ('<h1 class="x-ptitle">No dataset at this address</h1>'
               f'<p class="x-plede">SatTrack has no dataset called "{esc(name)}" at the moment.</p>'
               f'<div class="x-sat-actions"><a class="x-cta" id="data-open-index" href="{ROUTE}">All datasets</a></div>')
    return shell.document("No such dataset · SatTrack", frame("page-data-missing", "datasets", content), index=False,
                          current="nav-data")


# --------------------------------------------------------------------------------------------------- downloads
def chosen_filters(name, args):
    """The filters in an address, of any dataset: its count fields, or the filings page's own (app/core/fcc_filings.py)."""
    return fcc_filings.filters_from(args) if name == fcc_filings.NAME else filters_from(args, FACETS.get(name, ()))


def filter_words(name, filters):
    if name == fcc_filings.NAME:
        return [f"{fcc_filings.LABELS[f]}: {fcc_filings.words(f, v)}" for f, v in filters.items()]
    return [f"{f} is {label_of(None if v == MISSING else v)}" for f, v in filters.items()]


def _notes(name, src, filters, rows, now):
    head = src.head
    out = [f"SatTrack: {TITLES.get(name, name)} ({name}). {SITE}{ROUTE}/{name}",
           f"Downloaded: {now:%Y-%m-%d %H:%M:%S} UTC",
           f"Rows: {rows} of {head.get('count')}",
           "Filters applied (every line must hold):",
           *([f"  {t}" for t in filter_words(name, filters)] or ["  none: every row"]),
           f"Published by SatTrack: {when(head.get('generated_at')) or 'unknown'}",
           "Sources:", *[f"  {a}" for a in head.get("attribution") or []],
           *([f"Caution: {head['caution']}"] if head.get("caution") else []),
           f"Cite as: {citation_text(name, head)}",
           f"Definitions: {SITE}{ROUTE}/dictionary#{name}",
           "A nested field is written as parent.field (e.g. a.satcat_id). A list in one cell is joined with a "
           "semicolon and a space; a list of records is JSON. A gap is an empty cell.",
           "Text beginning with = + - or @ has a ' put in front so that a spreadsheet does not run it as a formula.",
           "Lines beginning with # are notes. In pandas: read_csv(path, comment='#')"]
    return out


def flat(value):
    """A value for one cell: a list of records (a filing's notices) as its JSON, which any tool can read back."""
    return json.dumps(value, ensure_ascii=False) if isinstance(value, list) and value and isinstance(value[0], dict) else value


def csv_chunks(name, src, filters, now):
    """A dataset's CSV, streamed: the byte-order mark, the notes, the header, then the rows (500 at a time)."""
    cols = _contract_columns(name)
    rows = src.head.get("count")
    keep = fcc_filings.keeper(filters) if name == fcc_filings.NAME else lambda r: _matches(r, filters)
    if filters:
        rows = sum(1 for r in src.records() if keep(r))
    nl = list_download.NEWLINE
    head = [list_download.note_line(t) for t in _notes(name, src, filters, rows, now)] + [",".join(cols)]
    yield list_download.BOM + (nl.join(head) + nl).encode("utf-8")
    batch = []
    for rec in src.records():
        if filters and not keep(rec):
            continue
        batch.append(",".join(list_download.cell(flat(value_at(rec, c))) for c in cols) + nl)
        if len(batch) >= 500:
            yield "".join(batch).encode("utf-8")
            batch = []
    if batch:
        yield "".join(batch).encode("utf-8")


def objects_csv_chunks(filters, now):
    parts = list_download.build_file(get_app_data(), {"spec": json.dumps(objects_spec(filters))}, now)
    return list_download.file_chunks(parts)


def dictionary_rows(only=None):
    out = []
    for ds in _dictionary()["datasets"]:
        if only and ds["dataset"] != only and not (only == "objects" and ds["dataset"] == "object_detail"):
            continue   # the catalogue's list includes its object details (every catalogue file holds them)
        for f in ds["fields"]:
            src = f.get("source") or {}
            pubs = "; ".join(f"{p} ({u})" for p, u in src.get("publishers") or [])
            out.append([ds["dataset"], f["field"], f["definition"],
                        ("Worked out by SatTrack from: " + pubs) if src.get("derived") and pubs else pubs])
    return out


def dictionary_csv(only=None):
    """The dictionary as CSV (every cell through the tracker's spreadsheet-safe cell writer)."""
    nl = list_download.NEWLINE
    lines = ["dataset,field,definition,source"]
    lines += [",".join(list_download.cell(c or None) for c in row) for row in dictionary_rows(only)]
    return list_download.BOM + (nl.join(lines) + nl).encode("utf-8")


class _Sink:
    """A write-only stream for zipfile that hands its bytes on as they are written (no seeking: zipfile then writes
    each entry's sizes after its data)."""

    def __init__(self):
        self.parts, self.pos = [], 0

    def write(self, b):
        self.parts.append(bytes(b))
        self.pos += len(b)
        return len(b)

    def tell(self):
        return self.pos

    def seek(self, *a):
        raise io.UnsupportedOperation("seek")

    def flush(self):
        pass

    def take(self):
        out, self.parts = b"".join(self.parts), []
        return out


def zip_chunks(name, csv_iter, readme, now):
    """A ZIP of the CSV, its definitions and a README, streamed as it is packed."""
    sink = _Sink()
    zf = zipfile.ZipFile(sink, "w", zipfile.ZIP_DEFLATED, compresslevel=6)
    stamp = now.timetuple()[:6]
    for entry, data in ((f"{name}.csv", csv_iter), (f"{name}-definitions.csv", [dictionary_csv(name)]),
                        ("README.txt", [readme.encode("utf-8")])):
        info_ = zipfile.ZipInfo(entry, date_time=stamp)
        info_.compress_type = zipfile.ZIP_DEFLATED
        with zf.open(info_, "w") as out:
            for chunk in data:
                out.write(chunk)
                got = sink.take()
                if got:
                    yield got
        got = sink.take()
        if got:
            yield got
    zf.close()
    yield sink.take()


def readme(name, src, filters, now):
    head = src.head
    lines = [f"SatTrack: {TITLES.get(name, name)} ({name})", f"{SITE}{ROUTE}/{name}", "",
             f"Downloaded: {now:%Y-%m-%d %H:%M:%S} UTC",
             "Filters: " + ("; ".join(filter_words(name, filters)) or "none (every row)"), "",
             f"{name}.csv: the rows (lines beginning with # are notes).",
             f"{name}-definitions.csv: what each field means, and its source.", "",
             "Sources:", *[f"  {a}" for a in head.get("attribution") or []],
             *([f"Caution: {head['caution']}"] if head.get("caution") else []), "",
             f"Cite as: {citation_text(name, head)}", ""]
    return "\r\n".join(lines)


def file_name(name, now, ext, filtered):
    return f"sattrack-{name.replace('_', '-')}{'-selection' if filtered else ''}-{now:%Y-%m-%d-%H%M}utc.{ext}"


# ------------------------------------------------------------------------------------------------------- routes
class PageCache:
    """The last PAGE_CACHE pages, kept compressed: as text a page takes about 500 KB, compressed about 25."""

    def __init__(self, size=PAGE_CACHE):
        self.size, self.pages, self.lock = size, OrderedDict(), Lock()

    def get(self, key, make):
        with self.lock:
            if key in self.pages:
                self.pages.move_to_end(key)
                return zlib.decompress(self.pages[key]).decode("utf-8")
        page = make()
        packed = zlib.compress(page.encode("utf-8"), 6)
        with self.lock:
            self.pages[key] = packed
            while len(self.pages) > self.size:
                self.pages.popitem(last=False)
        return page


def page_paths():
    """The section's addresses, for the sitemap: the pages that answer here, not the ones that only redirect."""
    names = [n for n in sources() if n in TITLES and n != "object_detail"]
    _dictionary()
    return ([ROUTE] + [f"{ROUTE}/{n}" for n in names] + [f"{ROUTE}/dictionary/{n}" for n in names if n in _dictionary.by]
            + [f"{ROUTE}/api", f"{ROUTE}/cite"])


def register_data_pages(app):
    """GET /data, /data/<dataset>, /data/dictionary(.csv|.json), /data/api and the downloads
    /data/<dataset>/download.csv|.zip on the Flask server behind the Dash app."""
    server = app.server
    shell = Shell(app, script=SCRIPT)
    _dictionary()
    cache = PageCache()

    def fresh():
        from app.layouts.layout_navbar import data_freshness
        return data_freshness()

    def page(key, srcs, make):
        sig = (key, tuple((k, s.sha) for k, s in srcs.items()), fresh())
        return html_response(cache.get(sig, make), request.headers.get("If-None-Match"))

    @server.route(ROUTE, strict_slashes=False)
    def data_landing():
        srcs = sources()
        return page(("landing",), srcs, lambda: landing(srcs, shell))

    @server.route(ROUTE + "/dictionary")
    def data_dictionary():
        srcs = sources()
        first = next((d["dataset"] for d in _dictionary()["datasets"] if d["dataset"] in srcs), None)
        return redirect(f"{ROUTE}/dictionary/{first or _dictionary()['datasets'][0]['dataset']}", code=302)

    @server.route(ROUTE + "/dictionary/<name>")
    def data_dictionary_of(name):
        if name == "object_detail":   # part of the catalogue now: its fields are listed there
            return redirect(f"{ROUTE}/dictionary/objects#details", code=301)
        srcs = sources()
        if not NAME.fullmatch(name) or name not in _dictionary.by or name not in TITLES or name not in srcs:
            return html_response(missing_page(name, shell), status=404)
        q = (request.args.get("q") or "")[:80]
        return page(("dictionary", name, q), srcs, lambda: dictionary_page(name, srcs, q, shell))

    @server.route(ROUTE + "/dictionary.csv")
    def data_dictionary_csv():
        only = request.args.get("dataset")
        if only is not None and only not in _dictionary.by:
            abort(404)
        fname = f"sattrack-data-dictionary{'-' + only.replace('_', '-') if only else ''}.csv"
        return html_response(dictionary_csv(only), request.headers.get("If-None-Match"), mimetype="text/csv",
                             extra_headers={"Content-Disposition": f'attachment; filename="{fname}"'})

    @server.route(ROUTE + "/cite")
    def data_cite():
        srcs = sources()
        return page(("cite",), srcs, lambda: cite_page(srcs, shell))

    @server.route(ROUTE + "/dictionary.json")
    def data_dictionary_json():
        return html_response(DICTIONARY.read_bytes(), request.headers.get("If-None-Match"), mimetype="application/json",
                             extra_headers={"Access-Control-Allow-Origin": "*"})

    @server.route(ROUTE + "/api")
    def data_api_page():
        srcs = sources()
        return page(("api",), srcs, lambda: api_page(srcs, shell))

    @server.route(data_api.API_PATH, strict_slashes=False)
    def data_api_root():
        return redirect(f"{ROUTE}/api", code=302)

    @server.route(ROUTE + "/<name>")
    def data_dataset(name):
        if name == "object_detail":   # part of the catalogue now (every catalogue file holds the details)
            return redirect(f"{ROUTE}/objects", code=301)
        srcs = sources()
        if name == fcc_filings.NAME:
            from app.core import fcc_filings_page
            filters, came, rows = fcc_filings_page.address(request.args)
            if "q" in filters:   # a search is written once and not kept
                return html_response(fcc_filings_page.page(shell, filters, came, rows), request.headers.get("If-None-Match"))
            return page(("filings", tuple(filters.items()), tuple(came.items()), rows), srcs,
                        lambda: fcc_filings_page.page(shell, filters, came, rows))
        src = srcs.get(name) if NAME.fullmatch(name) and name in TITLES else None
        if src is None:
            return html_response(missing_page(name, shell), status=404)
        filters = filters_from(request.args, FACETS.get(name, ()))
        key = ("dataset", name, tuple(sorted(filters.items())))
        return page(key, srcs, lambda: dataset_page(name, src, filters, shell, srcs))

    @server.route(ROUTE + "/<name>/download.<ext>")
    def data_download(name, ext):
        if ext not in ("csv", "zip"):
            abort(404)
        srcs = sources()
        src = srcs.get(name) if NAME.fullmatch(name) else None
        if src is None:
            abort(404)
        filters = chosen_filters(name, request.args)
        now = list_download._now()
        if name == "satellite_lifecycle" and ext == "zip" and not filters and \
                get_app_data()["data"]["datasets"].get(name, {}).get("zip"):
            return redirect(f"{ROUTE}/{name}.csv.zip", code=302)   # the pipeline's own ZIP, with its README
        chunks = objects_csv_chunks(filters, now) if name == "objects" else csv_chunks(name, src, filters, now)
        if ext == "zip":
            chunks = zip_chunks(name, chunks, readme(name, src, filters, now), now)
        headers = {"Content-Disposition": f'attachment; filename="{file_name(name, now, ext, bool(filters))}"',
                   "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
        mimetype = "application/zip" if ext == "zip" else "text/csv"
        if ext == "csv" and request.accept_encodings["gzip"] > 0:
            chunks = list_download.gzip_chunks(chunks)
            headers["Content-Encoding"] = "gzip"
            headers["Vary"] = "Accept-Encoding"
        return Response(chunks, mimetype=mimetype, headers=headers)

    return shell


__all__ = ["register_data_pages", "iter_records", "summarise", "CATALOGUE"]

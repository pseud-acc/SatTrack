"""The Data section: /data, a page per dataset at /data/<dataset>, /data/dictionary and /data/api, written in full by
the server like the Fleets pages (page_shell.py), and the downloads behind them.

The owner's picks (Data section mocks, rounds 1-3, 24 Dec 2026):
- /data: one compact table, a row per dataset or ready-made download (working satellites is a ready-made download
  inside the current catalogue), with its size, when it was updated and its downloads. "A clear easy access entry
  point for anyone interested in downloading data."
- /data/<dataset>: counts you can click beside a preview of the table (each count narrows the table, as a plain link,
  so it works with no script), "Download what you see" and "Download everything" (CSV, or a ZIP with the
  definitions), the JSON address and the citation.
- /data/dictionary: every field on one page with a side index; each field's source in its ⓘ help; downloadable as
  CSV and JSON. The definitions are app/core/data/data_dictionary.json, built from the sourced column definitions by
  pipeline/scripts/build_data_dictionary.py (the slug carries no pipeline/ or docs/).
- /data/api: the address patterns (latest, runs kept 7 days, daily and monthly kept for good), the "cite as" line,
  curl and Python examples, no key needed. The addresses themselves are app/core/data_api.py.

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

import codecs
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

from app.core import data_api, list_download, orbit_history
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

# The rows of the landing table, in order: (dataset, title, what it holds). Only the datasets the app has right now
# get a row, so no row ever links to nothing.
CATALOGUE = (
    ("objects", "Current catalogue",
     "Every object tracked today: what it is, who owns it, its orbit class and its latest orbital elements."),
    ("object_detail", "Object details",
     "For every tracked object: owner and operator, maker, launch site and vehicle, mass and size, and end-of-life dates."),
    ("satellite_lifecycle", "Full history since 1957",
     "Everything catalogued since the first satellite, including the objects that came down: launch, orbit, owner and end."),
    ("close_passes", "Close passes",
     "Pairs of objects predicted to pass close to each other in the coming hours, with how close and how fast."),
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
)
TITLES = {name: title for name, title, _ in CATALOGUE}
# Fields whose counts can be clicked on a dataset's page, and the columns of its preview table (a nested field as
# "a.object_name"). Hand-picked per dataset: the fields a person narrows by.
FACETS = {
    "objects": ("object_type", "operational_status", "orbit_class", "owner_country"),
    "reentry_predictions": ("object_type", "decay_direction", "flag_latest_message"),
    "reentries_recent": ("sat_type_class", "reentry_status_name"),
    "history_yearly": ("measure", "breakdown", "object_kind"),
    "groupings": ("grouping_kind", "grouping_origin"),
}
PREVIEW = {
    "objects": ("satcat_id", "object_name", "object_type", "operational_status", "orbit_class", "owner_country",
                "launch_year"),
    "object_detail": ("satcat_id", "operator_name", "manufacturer_org_names", "launch_datetime", "site_name", "mass_kg"),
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


def iter_records(gz_body):
    """A dataset's records, one at a time, from its gzip bytes: decompressed and decoded a piece at a time, so a large
    file is never held parsed (or even whole as text)."""
    inflate, decode, parse = zlib.decompressobj(31), codecs.getincrementaldecoder("utf-8")(), json.JSONDecoder()
    buf, pos, started = "", 0, False
    view = memoryview(gz_body)
    for start in range(0, len(view), 1 << 16):
        buf += decode.decode(inflate.decompress(view[start:start + (1 << 16)]))
        if not started:
            found = re.search(r'"records"\s*:\s*\[', buf)
            if not found:
                continue
            started, pos = True, found.end()
        while True:
            while pos < len(buf) and buf[pos] in " \t\r\n,":
                pos += 1
            if pos >= len(buf):
                break
            if buf[pos] == "]":
                return
            try:
                record, pos = parse.raw_decode(buf, pos)
            except json.JSONDecodeError:   # the record runs on into the next piece
                break
            yield record
        buf, pos = buf[pos:], 0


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


def link(path, params):
    q = urlencode({k: v for k, v in params.items()})
    return f"{path}?{q}" if q else path


def label_of(value):
    return "Unknown (no value)" if value is None else str(value)


def downloads_html(name, filters, total, key):
    """'Download what you see' and 'Download everything': plain links (they work with no script)."""
    base = f"{ROUTE}/{name}/download"
    some = bool(filters)
    what = (f'<a class="x-cta" id="data-dl-shown-{key}" href="{esc(link(base + ".csv", filters))}" download>'
            f'Download what you see (CSV, {n(total)} rows)</a>'
            f'<a class="x-chip dt-chip" id="data-dl-shown-zip-{key}" href="{esc(link(base + ".zip", filters))}" download>'
            'ZIP with definitions</a>') if some else ""
    every = (f'<a class="{"x-chip dt-chip" if some else "x-cta"}" id="data-dl-all-{key}" href="{esc(base + ".csv")}" download>'
             'Download everything (CSV)</a>'
             f'<a class="x-chip dt-chip" id="data-dl-all-zip-{key}" href="{esc(base + ".zip")}" download>ZIP with definitions</a>')
    return f'<div class="dt-actions">{what}{every}</div>'


def table_html(name, cols, rows, ident):
    head = "".join(f'<th scope="col"><code>{esc(c)}</code></th>' for c in cols)
    body = "".join("<tr>" + "".join(f"<td>{esc(list_download.LIST_SEPARATOR.join(map(str, v)) if isinstance(v, list) else label_of(v) if v is None else str(v))}</td>"
                                    for v in r) + "</tr>" for r in rows)
    if not rows:
        body = f'<tr><td colspan="{len(cols)}">No rows match.</td></tr>'
    return (f'<div class="dt-scroll" tabindex="0" role="region" aria-label="Preview of the first rows">'
            f'<table class="fl-table dt-table" id="{ident}"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')


# ------------------------------------------------------------------------------------------------------ the pages
def landing(srcs, shell):
    rows = []
    for name, title, what in CATALOGUE:
        src = srcs.get(name)
        if src is None:
            continue
        count = src.head.get("count")
        rows.append(_landing_row(name, title, what, count, src.head.get("generated_at"),
                                 f"{ROUTE}/{name}", f"{ROUTE}/{name}/download.csv", f"{ROUTE}/{name}/download.zip"))
        if name == "objects":
            working, _, _ = summarise_objects(WORKING, rows=0)
            rows.append(_landing_row("working", "Working satellites",
                                     "Ready-made from the current catalogue: the payloads still working today.",
                                     working, src.head.get("generated_at"), link(f"{ROUTE}/objects", WORKING),
                                     link(f"{ROUTE}/objects/download.csv", WORKING),
                                     link(f"{ROUTE}/objects/download.zip", WORKING), sub=True))
    body = (f'<div class="x-frame"><main class="x-page x-sat fl-page dt-page" id="page-data">'
            '<h1 class="x-ptitle">Data</h1>'
            '<p class="x-finding" id="data-finding">Every dataset behind SatTrack, free to download as CSV or JSON, '
            'with what each field means and where it comes from. No sign-up and no key.</p>'
            '<div class="dt-scroll" tabindex="0" role="region" aria-label="Datasets">'
            '<table class="fl-table dt-landing" id="data-datasets"><thead><tr><th scope="col">Dataset</th>'
            '<th scope="col" class="fl-n">Rows</th><th scope="col" class="fl-wide">Updated</th>'
            f'<th scope="col">Download</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
            '<ul class="dt-more" id="data-more">'
            f'<li><a id="data-open-dictionary" href="{ROUTE}/dictionary">Data dictionary</a>: every field, what it means '
            'and its source.</li>'
            f'<li><a id="data-open-api" href="{ROUTE}/api">For scripts and notebooks</a>: fixed JSON addresses, dated '
            'copies kept for good, and how to cite them.</li></ul>'
            '</main></div>')
    return shell.document("Data · SatTrack", body, current="nav-data",
                          description="Download SatTrack's satellite datasets as CSV or JSON: the current catalogue, "
                                      "working satellites, the full history since 1957 and more, with definitions.",
                          canonical=f"{SITE}{ROUTE}")


def _landing_row(key, title, what, count, generated, page, csv_href, zip_href, sub=False):
    return (f'<tr class="{"dt-sub" if sub else ""}" id="data-row-{key}"><td class="fl-name">'
            f'<a id="data-open-{key}" href="{esc(page)}">{esc(title)}</a><span class="fl-part">{esc(what)}</span></td>'
            f'<td class="fl-n">{n(count)}</td><td class="fl-wide dt-when">{esc(when(generated))}</td>'
            f'<td class="dt-dl"><a id="data-csv-{key}" href="{esc(csv_href)}" download>CSV</a> '
            f'<a id="data-zip-{key}" href="{esc(zip_href)}" download>ZIP</a>'
            + ("" if key == "working" else f' <a id="data-json-{key}" href="{data_api.API_PATH}/{key}/latest.json">JSON</a>')
            + "</td></tr>")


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
    note = (f'<p class="dt-note" id="data-owner-note">{esc(OWNER_NOTE)}</p>' if field == "owner_country" else "")
    return (f'<section class="dt-facet" aria-labelledby="data-fh-{field}"><h3 class="dt-fh" id="data-fh-{field}">'
            f'<code>{esc(field)}</code>{info(f"data-fd-{field}", esc(d.get("definition", "")) + " " + source_html(name, field, head), "What this means")}</h3>'
            f'<ul class="dt-counts">{shown}</ul>{more}{note}</section>')


def dataset_page(name, src, filters, shell):
    head = src.head
    facets = FACETS.get(name, ())
    if name == "objects":
        total, counts, shown = summarise_objects(filters)
    else:
        total, counts, shown = summarise(src, filters, facets, PREVIEW.get(name, ()))
    title = TITLES[name]
    what = next(w for d, _, w in CATALOGUE if d == name)
    fields = (_dictionary_by(name))
    chips = "".join(f'<a class="x-chip dt-chip dt-on" id="data-clear-{f}" href="{esc(link(f"{ROUTE}/{name}", {g: v for g, v in filters.items() if g != f}))}">'
                    f'<code>{esc(f)}</code> = {esc(label_of(None if v == MISSING else v))} <span aria-hidden="true">×</span>'
                    f'<span class="visually-hidden"> (remove)</span></a>' for f, v in filters.items())
    clear = (f'<p class="dt-chosen" id="data-chosen">Showing {n(total)} of {n(head.get("count"))} rows where {chips} '
             f'<a id="data-clear-all" href="{ROUTE}/{name}">Show every row</a></p>') if filters else ""
    side = "".join(facet_html(name, f, counts[f], filters, head) for f in facets)
    preview_note = (f'The first {min(PREVIEW_ROWS, total)} of {n(total)} rows, a few of the {len(fields)} fields.'
                    if total else "")
    caution = (f'<p class="dt-caution" id="data-caution">{esc(head["caution"])}</p>' if head.get("caution") else "")
    cite = citation_text(name, head)
    api = f"{SITE}{data_api.API_PATH}/{name}/latest.json"
    field_list = "".join(f'<li><a href="{ROUTE}/dictionary#{esc(name)}-{esc(f)}"><code>{esc(f)}</code></a></li>'
                         for f in fields)
    body = (f'<div class="x-frame"><main class="x-page x-sat fl-page dt-page" id="page-data-{esc(name)}">'
            f'<p class="dt-crumb"><a id="data-back" href="{ROUTE}">Data</a></p>'
            f'<h1 class="x-ptitle">{esc(title)}</h1>'
            f'<p class="x-finding" id="data-finding">{esc(what)}</p>'
            f'<p class="fl-when" id="data-facts">{n(head.get("count"))} rows · {len(fields)} fields · updated '
            f'{esc(when(head.get("generated_at")))} · sources {info("data-sources", credits_html(head), "Sources")}</p>'
            f'{caution}{downloads_html(name, filters, total, "top")}{clear}'
            f'<div class="dt-split{" dt-nofacets" if not facets else ""}">'
            + (f'<aside class="dt-side" aria-label="Counts: choose one to narrow the table">{side}</aside>' if facets else "")
            + f'<div class="dt-main"><h2 class="fl-h2">Preview</h2><p class="x-cap">{esc(preview_note)}</p>'
            f'{table_html(name, PREVIEW.get(name, ()), shown, "data-preview")}</div></div>'
            '<h2 class="fl-h2" id="data-json">JSON address</h2>'
            f'<p class="dt-code"><code id="data-json-url">{esc(api)}</code> '
            f'<button type="button" class="x-chip fl-cite" id="data-copy-json" data-copy="{esc(api)}" hidden>Copy</button></p>'
            f'<p class="x-cap">The same data as one JSON file, always the latest. Dated copies and how to fetch them: '
            f'<a id="data-to-api" href="{ROUTE}/api">for scripts and notebooks</a>.</p>'
            '<h2 class="fl-h2" id="data-cite">Cite as</h2>'
            f'<p class="dt-cite" id="data-cite-text">{esc(cite)}</p>'
            f'<button type="button" class="x-chip fl-cite" id="data-copy-cite" data-copy-from="data-cite-text" hidden>Copy citation</button>'
            f'<h2 class="fl-h2" id="data-fields">Fields</h2><p class="x-cap">Each links to its definition and source.</p>'
            f'<ul class="dt-fields">{field_list}</ul>'
            '</main></div>')
    return shell.document(f"{title} · Data · SatTrack", body, current="nav-data",
                          description=f"{title}: {what} Download as CSV or JSON.",
                          canonical=f"{SITE}{ROUTE}/{name}", index=not filters)


def _dictionary_by(name):
    _dictionary()
    return list(_dictionary.by.get(name, {}))


def dictionary_page(srcs, shell):
    doc = _dictionary()
    index, sections = [], []
    for ds in doc["datasets"]:
        name = ds["dataset"]
        title = TITLES.get(name, name)
        head = srcs[name].head if name in srcs else {}
        index.append(f'<li><a href="#{esc(name)}">{esc(title)}</a> <span class="fl-from">{len(ds["fields"])}</span></li>')
        items = "".join(
            f'<div class="dt-def" id="{esc(name)}-{esc(f["field"])}"><dt><code>{esc(f["field"])}</code>'
            f'{info(f"dd-{name}-{f["field"]}", source_html(name, f["field"], head))}</dt>'
            f'<dd>{esc(f["definition"])}</dd></div>' for f in ds["fields"])
        page = (f' <a class="dt-to" href="{ROUTE}/{esc(name)}">Open the dataset</a>' if name in srcs else "")
        sections.append(f'<section class="dt-dsec" id="{esc(name)}" aria-labelledby="{esc(name)}-h">'
                        f'<h2 class="fl-h2" id="{esc(name)}-h">{esc(title)} <code class="dt-name">{esc(name)}</code></h2>'
                        f'<p class="x-cap">{len(ds["fields"])} fields.{page}</p><dl class="dt-defs">{items}</dl></section>')
    body = ('<div class="x-frame"><main class="x-page x-sat fl-page dt-page dt-dict" id="page-data-dictionary">'
            f'<p class="dt-crumb"><a id="data-back" href="{ROUTE}">Data</a></p>'
            '<h1 class="x-ptitle">Data dictionary</h1>'
            '<p class="x-finding" id="data-finding">Every field of every dataset: what it means, with an example, '
            'in the order the files hold them. The ⓘ beside each field names its source.</p>'
            '<div class="dt-actions">'
            f'<a class="x-cta" id="data-dict-csv" href="{ROUTE}/dictionary.csv" download>Download the dictionary (CSV)</a>'
            f'<a class="x-chip dt-chip" id="data-dict-json" href="{ROUTE}/dictionary.json">JSON</a></div>'
            '<div class="dt-dgrid"><nav class="dt-index" aria-label="Datasets in the dictionary"><p class="dt-ih">Datasets</p>'
            f'<ul>{"".join(index)}</ul></nav><div class="dt-dbody">{"".join(sections)}</div></div>'
            '</main></div>')
    return shell.document("Data dictionary · SatTrack", body, current="nav-data",
                          description="Every field of SatTrack's datasets, defined in plain words with its source.",
                          canonical=f"{SITE}{ROUTE}/dictionary")


def api_page(srcs, shell):
    names = list(srcs)
    first = "objects" if "objects" in srcs else (names[0] if names else "objects")
    cite = citation_text(first, srcs[first].head) if first in srcs else ""
    base = f"{SITE}{data_api.API_PATH}"
    patterns = (
        ("latest", "/{dataset}/latest.json", "The newest data, replaced at every update", "Always"),
        ("runs", "/{dataset}/runs/{YYYY-MM-DDTHHMMZ}.json", "Each update's own copy", "7 days"),
        ("daily", "/{dataset}/daily/{YYYY-MM-DD}.json", "The day's first update", "For good"),
        ("monthly", "/{dataset}/monthly/{YYYY-MM}.json", "The month's first daily copy", "For good"),
        ("list", "/{dataset}/index.json", "Every dated copy there is, newest first", "Always"),
    )
    rows = "".join(f'<tr id="api-row-{k}"><td><code class="dt-addr">{esc(p)}</code><span class="fl-part">{esc(w)}</span></td>'
                   f'<td>{esc(kept)}</td></tr>' for k, p, w, kept in patterns)
    ds_list = "".join(f'<li><code>{esc(n_)}</code> <span class="fl-from">{esc(TITLES.get(n_, ""))}</span></li>' for n_ in names)
    curl = f"curl --compressed -o {first}.json {base}/{first}/latest.json"
    python = (f'import requests\n\ndoc = requests.get("{base}/{first}/latest.json", timeout=60).json()\n'
              'print(doc["count"], "rows, updated", doc["generated_at"])\n'
              'rows = doc["records"]          # a list of records; pandas: pd.DataFrame(rows)\n'
              'print(doc.get("citation"))     # how to cite this copy')
    dated = f"curl --compressed {base}/{first}/index.json"
    body = ('<div class="x-frame"><main class="x-page x-sat fl-page dt-page" id="page-data-api">'
            f'<p class="dt-crumb"><a id="data-back" href="{ROUTE}">Data</a></p>'
            '<h1 class="x-ptitle">For scripts and notebooks</h1>'
            '<p class="x-finding" id="data-finding">Every dataset has fixed JSON addresses. No key and no sign-up are '
            'needed. The newest copy is always at the same address, and dated copies stay at theirs, so a result can '
            'be checked against the exact data it used.</p>'
            f'<h2 class="fl-h2">Addresses</h2><p class="x-cap">Each address starts <code>{esc(base)}</code>.</p>'
            '<div class="dt-scroll" tabindex="0" role="region" aria-label="Address patterns">'
            '<table class="fl-table dt-api" id="api-patterns"><thead><tr><th scope="col">Address</th>'
            f'<th scope="col">Kept</th></tr></thead><tbody>{rows}</tbody></table></div>'
            f'<p class="x-cap">Datasets (<code>{{dataset}}</code>):</p><ul class="dt-dslist" id="api-datasets">{ds_list}</ul>'
            f'<p class="x-cap">All of them, with their latest update and links: <a id="api-index" href="{data_api.API_PATH}/index.json">'
            f'{esc(data_api.API_PATH)}/index.json</a>. Each dataset\'s fields are in the <a href="{ROUTE}/dictionary">data '
            f'dictionary</a>, and its JSON Schema at <code>/{{dataset}}/schema/{{n}}.json</code>.</p>'
            '<h2 class="fl-h2">Examples</h2><p class="x-cap">Download the newest copy:</p>'
            f'<pre class="dt-pre" id="api-curl"><code>{esc(curl)}</code></pre>'
            f'<button type="button" class="x-chip fl-cite" id="api-copy-curl" data-copy-from="api-curl" hidden>Copy</button>'
            '<p class="x-cap">In Python:</p>'
            f'<pre class="dt-pre" id="api-python"><code>{esc(python)}</code></pre>'
            f'<button type="button" class="x-chip fl-cite" id="api-copy-python" data-copy-from="api-python" hidden>Copy</button>'
            '<p class="x-cap">List the dated copies:</p>'
            f'<pre class="dt-pre" id="api-dated"><code>{esc(dated)}</code></pre>'
            '<h2 class="fl-h2">Cite as</h2>'
            '<p class="x-cap">Every file carries its own citation, naming the dated copy it came from:</p>'
            f'<p class="dt-cite" id="api-cite">{esc(cite)}</p>'
            '<h2 class="fl-h2">Fair use</h2>'
            '<p class="x-cap" id="api-fair">Dated copies never change, so keep the ones you use. A few downloads at a '
            'time, please: when the server is busy it answers 503 with a Retry-After time. A run copy older than 7 days '
            'answers 410 and names the day\'s copy, which is kept for good.</p>'
            '</main></div>')
    return shell.document("For scripts and notebooks · Data · SatTrack", body, current="nav-data",
                          description="SatTrack's open JSON addresses: the latest data and dated copies, no key needed.",
                          canonical=f"{SITE}{ROUTE}/api")


def missing_page(name, shell):
    body = ('<div class="x-frame"><main class="x-page x-sat fl-page dt-page" id="page-data-missing">'
            '<h1 class="x-ptitle">No dataset at this address</h1>'
            f'<p class="x-plede">SatTrack has no dataset called "{esc(name)}" at the moment.</p>'
            f'<div class="x-sat-actions"><a class="x-cta" id="data-open-index" href="{ROUTE}">All datasets</a></div></main></div>')
    return shell.document("No such dataset · SatTrack", body, index=False, current="nav-data")


# --------------------------------------------------------------------------------------------------- downloads
def _notes(name, src, filters, rows, now):
    head = src.head
    out = [f"SatTrack: {TITLES.get(name, name)} ({name}). {SITE}{ROUTE}/{name}",
           f"Downloaded: {now:%Y-%m-%d %H:%M:%S} UTC",
           f"Rows: {rows} of {head.get('count')}",
           "Filters applied (every line must hold):",
           *([f"  {f} is {label_of(None if v == MISSING else v)}" for f, v in filters.items()] or ["  none: every row"]),
           f"Published by SatTrack: {when(head.get('generated_at')) or 'unknown'}",
           "Sources:", *[f"  {a}" for a in head.get("attribution") or []],
           *([f"Caution: {head['caution']}"] if head.get("caution") else []),
           f"Cite as: {citation_text(name, head)}",
           f"Definitions: {SITE}{ROUTE}/dictionary#{name}",
           "A nested field is written as parent.field (e.g. a.satcat_id). A list in one cell is joined with a "
           "semicolon and a space. A gap is an empty cell.",
           "Text beginning with = + - or @ has a ' put in front so that a spreadsheet does not run it as a formula.",
           "Lines beginning with # are notes. In pandas: read_csv(path, comment='#')"]
    return out


def csv_chunks(name, src, filters, now):
    """A dataset's CSV, streamed: the byte-order mark, the notes, the header, then the rows (500 at a time)."""
    cols = _contract_columns(name)
    rows = src.head.get("count")
    if filters:
        rows = sum(1 for r in src.records() if _matches(r, filters))
    nl = list_download.NEWLINE
    head = [list_download.note_line(t) for t in _notes(name, src, filters, rows, now)] + [",".join(cols)]
    yield list_download.BOM + (nl.join(head) + nl).encode("utf-8")
    batch = []
    for rec in src.records():
        if filters and not _matches(rec, filters):
            continue
        batch.append(",".join(list_download.cell(value_at(rec, c)) for c in cols) + nl)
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
        if only and ds["dataset"] != only:
            continue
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
             "Filters: " + ("; ".join(f"{f} is {label_of(None if v == MISSING else v)}" for f, v in filters.items())
                            if filters else "none (every row)"), "",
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
    def __init__(self, size=PAGE_CACHE):
        self.size, self.pages, self.lock = size, OrderedDict(), Lock()

    def get(self, key, make):
        with self.lock:
            if key in self.pages:
                self.pages.move_to_end(key)
                return self.pages[key]
        page = make()
        with self.lock:
            self.pages[key] = page
            while len(self.pages) > self.size:
                self.pages.popitem(last=False)
        return page


def register_data_pages(app):
    """GET /data, /data/<dataset>, /data/dictionary(.csv|.json), /data/api and the downloads
    /data/<dataset>/download.csv|.zip on the Flask server behind the Dash app."""
    server = app.server
    shell = Shell(app, script=SCRIPT)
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
        return page(("dictionary",), srcs, lambda: dictionary_page(srcs, shell))

    @server.route(ROUTE + "/dictionary.csv")
    def data_dictionary_csv():
        return html_response(dictionary_csv(), request.headers.get("If-None-Match"), mimetype="text/csv",
                             extra_headers={"Content-Disposition": 'attachment; filename="sattrack-data-dictionary.csv"'})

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
        srcs = sources()
        src = srcs.get(name) if NAME.fullmatch(name) else None
        if src is None:
            return html_response(missing_page(name, shell), status=404)
        filters = filters_from(request.args, FACETS.get(name, ()))
        key = ("dataset", name, tuple(sorted(filters.items())))
        return page(key, srcs, lambda: dataset_page(name, src, filters, shell))

    @server.route(ROUTE + "/<name>/download.<ext>")
    def data_download(name, ext):
        if ext not in ("csv", "zip"):
            abort(404)
        srcs = sources()
        src = srcs.get(name) if NAME.fullmatch(name) else None
        if src is None:
            abort(404)
        filters = filters_from(request.args, FACETS.get(name, ()))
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

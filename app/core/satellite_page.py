"""A page per tracked object at /satellite/<SATCAT number> (roadmap 5.4, D-062).

What the tracker's details card shows (static/viewer/selection.js), as one HTML document the server writes in full:
name, kind and status, owner and operator, launch, orbit, physical details, each section with its source and date,
and a citation. Nothing on it needs JavaScript to be read, so a search engine or a link preview gets the facts from
the response itself, with a title, a description and a canonical address. The page links into the tracker with the
object selected (D-024's hash) and the card links to the page.

- Wording, labels and number formats are the card's, ported line for line; the orbit names are the filter panel's
  (ORBIT_HELP). The card's live values (height, speed, the longitude under a GEO object) need the globe and are not
  here: the page links to it instead.
- The records: the objects and object_detail datasets hold ~33,000 objects. Holding them parsed in each worker is
  what D-054 turned down, so the fields the page reads are kept as JSON in zlib-compressed blocks of 32 objects
  (a few MB for the whole catalogue; D-062 has the measurements) and one block is read per request.
- Every string from the data goes through html.escape (text and attribute values alike).
- Also here: /sitemap.xml (the site's pages and every object's page) and /robots.txt (which names the sitemap).
"""
import hashlib
import html
import json
import re
import zlib
from array import array
from bisect import bisect_right
from pathlib import Path

from flask import Response, request
from werkzeug.http import parse_etags

from app.core.state import get_app_data

SITE = "https://www.sattrackapp.com"      # the canonical host (the card's share links use the same one)
TRACKER = "/sat_visualisation"
ROUTE = "/satellite/"
BLOCK = 32                                # objects per compressed block
SATCAT = re.compile(r"[1-9][0-9]{0,8}")   # the same rule as the share link's hash (selection.js parseHash)
REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "static" / "pages" / "satellite.js"

# The fields the page reads, written out (docs/app-data-contract.md names them all)
OBJECT_FIELDS = ("satcat_id", "object_id", "object_name", "object_type", "epoch", "orbital_period", "inclination",
                 "eccentricity", "operational_status", "orbit_class", "flag_highly_elliptical", "owner_country", "launch_year",
                 "mission_category_labels", "satellite_constellation_name", "primary_satellite_system_name",
                 "flag_space_station")
DETAIL_FIELDS = ("jcat", "flag_catalog_match_uncertain", "object_type_source", "satellite_program",
                 "mission_details_source", "owner_org_names", "owner_country_codes", "operator_name",
                 "operator_group_name", "manufacturer_org_names", "launch_agency_org_names", "launch_datetime",
                 "launch_datetime_precision", "launch_details_source", "launch_vehicle_type", "launch_vehicle_family",
                 "site_name", "site_latitude", "site_longitude", "flight_id", "apoapsis", "periapsis",
                 "flag_orbit_conflict", "mass_kg", "flag_mass_estimated", "dry_mass_kg", "span_m", "rcs_size",
                 "operational_status_source", "flag_still_operating", "flag_still_transmitting", "end_operation_date",
                 "end_operation_date_precision", "end_transmission_date", "end_transmission_date_precision",
                 "end_of_life_code", "gcat_updated_at")
GROUP_FIELDS = ("satellite_constellation_name", "primary_satellite_system_name")

# ---- the card's words (static/viewer/selection.js) ---------------------------------------------------------------
TYPE_LABEL = {"PAYLOAD": "Payload", "ROCKET BODY": "Rocket body", "DEBRIS": "Debris", "UNKNOWN": "Unknown type"}
UNNAMED = "TBA - TO BE ASSIGNED"   # Space-Track's "not yet named"
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
STATUS_SOURCE = {
    "gcat_psatcat": "GCAT payload catalogue",
    "gcat_currentcat": "GCAT current catalogue",
    "default_inactive": "no GCAT status record, so Inactive",
    "space_track_object_type": "rocket bodies and debris are always Inactive (Space-Track type)",
}
SPACE_TRACK = "USSPACECOM via Space-Track.org"
GROUP_SOURCE = "Source: CelesTrak groups (Dr T.S. Kelso), completed from GCAT"


def num(value, digits=0):
    return f"{float(value):,.{digits}f}"


def display_name(rec):
    if rec.get("object_name") == UNNAMED:
        return "Not yet named" + (f" ({rec['object_id']})" if rec.get("object_id") else "")
    return rec.get("object_name") or "(no name)"


def vague_date(iso, precision):
    """A GCAT vague date at the precision GCAT gives, never more digits than the source has; a trailing "?" (an
    uncertain date) reads "about ...". None for "current", "unknown" or no date."""
    if not iso or not precision or precision.startswith(("current", "unknown")):
        return None
    unsure, p = precision.endswith("?"), precision.replace("?", "")
    y, m, d = int(iso[0:4]), int(iso[5:7]), int(iso[8:10])
    if p == "millennium":
        text = f"{y // 1000 * 1000}s"
    elif p == "century":
        text = f"{y // 100 * 100}s"
    elif p == "decade":
        text = f"{y // 10 * 10}s"
    elif p == "year":
        text = str(y)
    elif p == "quarter":
        text = f"Q{(m - 1) // 3 + 1} {y}"
    elif p == "month":
        text = f"{MONTHS[m - 1]} {y}"
    elif p in ("day", "centiday"):
        text = f"{d} {MONTHS[m - 1]} {y}"
    else:   # hour, minute, second
        text = f"{d} {MONTHS[m - 1]} {y}, {iso[11:16]} UTC"
    return f"about {text}" if unsure else text


def day_text(iso):
    return vague_date(iso, "day") if iso else None


def operator_of(det):
    """One name per organisation (D-061): operator_group_name, or operator_name in data published before it."""
    return (det or {}).get("operator_group_name") or (det or {}).get("operator_name") or None


def name_list(names, limit=3):
    xs = [x for x in (names or []) if x]
    if not xs:
        return None
    return f"{', '.join(xs[:limit])} and {len(xs) - limit} more" if len(xs) > limit else ", ".join(xs)


def describe(rec, det):
    """The line under the name: status and kind, GCAT's first mission category as written, and who runs it; for
    rocket bodies and debris, the launch year."""
    who = operator_of(det) or next(iter((det or {}).get("owner_org_names") or []), None) or rec.get("owner_country")
    if rec["object_type"] == "PAYLOAD":
        noun = "space station" if rec.get("flag_space_station") == 1 else "satellite"
        status = rec.get("operational_status") or ""
        first = f"{status} {noun}" if status else noun.capitalize()
        return " · ".join(x for x in (first, next(iter(rec.get("mission_category_labels") or []), None), who) if x)
    kind = TYPE_LABEL.get(rec["object_type"], "Unknown object")
    return " · ".join(x for x in (kind, f"launched {rec['launch_year']}" if rec.get("launch_year") else None) if x)


def status_line(det):
    """GCAT's operating and transmitting detail, with its dates."""
    if not det:
        return ""
    parts = []
    op, tx = det.get("flag_still_operating"), det.get("flag_still_transmitting")
    op_end = vague_date(det.get("end_operation_date"), det.get("end_operation_date_precision"))
    tx_end = vague_date(det.get("end_transmission_date"), det.get("end_transmission_date_precision"))
    if op == 1:
        parts.append("still operating")
    elif op == 0:
        parts.append(f"stopped operating {op_end}" if op_end else "no longer operating")
    if op != 1 and tx == 1:
        parts.append("still transmitting")
    elif op != 1 and tx == 0 and tx_end and tx_end != op_end:
        parts.append(f"stopped transmitting {tx_end}")
    if det.get("end_of_life_code") == "Z":   # GCAT: no longer controlled, but continues emitting a beacon signal
        parts.append("no longer controlled, still sends a beacon")
    text = " · ".join(parts)
    return text[:1].upper() + text[1:]


def page_url(satcat_id):
    return f"{SITE}{ROUTE}{satcat_id}"


def citation(rec, det, generated_at):
    """The card's one-line citation, ending with this page's address."""
    ident = f", {rec['object_id']}" if rec.get("object_id") and rec["object_id"] != "UNKNOWN" else ""
    bits = [f"{display_name(rec)} (SATCAT {rec['satcat_id']}{ident})",
            f"Orbital data: {SPACE_TRACK}, elements of {day_text(rec.get('epoch')) or 'unknown date'}"]
    if det and det.get("gcat_updated_at"):
        bits.append(f"details: GCAT (J. McDowell), {day_text(det['gcat_updated_at'])}")
    seen = f", data of {day_text(generated_at)}" if generated_at else ""
    return f"{'. '.join(bits)}. Via SatTrack{seen}: {page_url(rec['satcat_id'])}"


# ---- the records -------------------------------------------------------------------------------------------------

class PageStore:
    """The page's fields for every object, compressed in blocks; one block is read per page."""

    def __init__(self, objects_doc, detail_records):
        details = {r["satcat_id"]: r for r in (detail_records or [])}
        records = sorted(objects_doc["records"], key=lambda r: r["satcat_id"])
        self.has_details = bool(details)
        self.generated_at = objects_doc.get("generated_at")
        self.attribution = list(objects_doc.get("attribution") or [])
        self.caution = objects_doc.get("caution") or ""
        self.ids = array("I", (r["satcat_id"] for r in records))
        self.groups = {}   # (field, name) -> [objects, of which Active]: "One of 6,617 Starlink (6,601 active)"
        self.firsts, self.blocks = [], []
        for start in range(0, len(records), BLOCK):
            rows = []
            for r in records[start:start + BLOCK]:
                for field in GROUP_FIELDS:
                    if r.get(field):
                        count = self.groups.setdefault((field, r[field]), [0, 0])
                        count[0] += 1
                        count[1] += r.get("operational_status") == "Active"
                det = details.get(r["satcat_id"])
                # values only, in the order of the field lists: the names are not repeated 33,000 times
                rows.append([[r.get(k) for k in OBJECT_FIELDS], [det.get(k) for k in DETAIL_FIELDS] if det else None])
            self.firsts.append(records[start]["satcat_id"])
            self.blocks.append(zlib.compress(json.dumps(rows, separators=(",", ":")).encode("utf-8"), 6))

    def __len__(self):
        return len(self.ids)

    def size(self):
        return sum(len(b) for b in self.blocks)

    def get(self, satcat_id):
        """(objects fields, object_detail fields or None) for one object, or None when it isn't tracked."""
        i = bisect_right(self.firsts, satcat_id) - 1
        if i < 0:
            return None
        for rec, det in json.loads(zlib.decompress(self.blocks[i])):
            if rec[0] == satcat_id:   # OBJECT_FIELDS[0] is satcat_id
                return dict(zip(OBJECT_FIELDS, rec)), dict(zip(DETAIL_FIELDS, det)) if det else None
        return None


# ---- drawing -----------------------------------------------------------------------------------------------------

def _orbit_help():
    from app.layouts.components.filters.orbit_filter import ORBIT_HELP   # the filter panel's approved definitions
    return ORBIT_HELP


# The Shape line (D-067; owner, 30 Nov 2026: shown "only when it applies"): GCAT's eccentricity boundary between its
# MEO (0 to 0.50) and HEO (0.50 to 0.92) classes, applied at any period.
SHAPE_HIGHLY_ELLIPTICAL = ("Highly elliptical", "comes close to the Earth at one end and swings far out at the other "
                           "(eccentricity 0.50 or more; GCAT)")


def orbit_words(rec):
    """The orbit class's full name, with "highly elliptical" when the shape applies (headline and description)."""
    help_ = _orbit_help().get(rec.get("orbit_class"))
    name = help_[1] if help_ else rec.get("orbit_class")
    if name and rec.get("flag_highly_elliptical") == 1:
        name += ", highly elliptical"
    return name


def _rows(rows):
    """<dt>/<dd> pairs for (term, value, note, kind) rows that have a value. A note after the value is where it came
    from (kind "info", muted) or an uncertainty (anything else, the warning colour), as on the card."""
    out = []
    for term, value, *rest in rows:
        if value is None or value == "":
            continue
        note, kind = (rest + [None, None])[:2]
        extra = (f' <span class="{"x-sat-from" if kind == "info" else "x-sat-unsure"}">{html.escape(note)}</span>'
                 if note else "")
        out.append(f"<dt>{html.escape(term)}</dt><dd>{html.escape(str(value))}{extra}</dd>")
    return "".join(out)


def _section(title, rows, source):
    body = _rows(rows)
    if not body:
        return ""
    src = f'<p class="x-srcline">{html.escape(source)}</p>' if source else ""
    return (f'<section class="x-panel x-sat-sec" id="sat-sec-{title.lower()}"><div class="x-phead">'
            f'<h2>{html.escape(title)}</h2></div><dl class="x-sat-dl">{body}</dl>{src}</section>')


def sections(rec, det, group):
    """The card's sections, in its order, each with its source line."""
    gcat = (f"Source: GCAT (J. McDowell, planet4589.org), catalogue of {day_text(det['gcat_updated_at'])}"
            if det and det.get("gcat_updated_at") else None)
    elements = (f"Source: {SPACE_TRACK}, elements of {day_text(rec.get('epoch')) or 'unknown date'}. "
                "Public element sets must not be used for conjunction assessment.")
    d = det or {}
    out = [_section("Identity", [
        ("SATCAT number", str(rec["satcat_id"])),
        ("International designator", rec["object_id"] if rec.get("object_id") and rec["object_id"] != "UNKNOWN" else None),
        ("GCAT ID", d.get("jcat"),
         "(GCAT's match to this number is uncertain)" if d.get("flag_catalog_match_uncertain") == 1 else None),
        ("Type", TYPE_LABEL.get(rec["object_type"]),
         "(from GCAT: Space-Track says unknown)" if d.get("object_type_source") == "gcat" else None, "info"),
        ("Programme", d.get("satellite_program")),
        ("Mission", ", ".join(rec.get("mission_category_labels") or []) or None,
         "(from the payload it came from)" if d.get("mission_details_source") == "inherited_parent" else None, "info"),
    ], gcat)]
    if det:
        out.append(_section("Organisations", [
            ("Owners", name_list(d.get("owner_org_names"), 10)),
            ("Owner country", ", ".join(d.get("owner_country_codes") or []) or rec.get("owner_country")),
            ("Operator", operator_of(d)),
            ("Manufacturers", name_list(d.get("manufacturer_org_names"), 10)),
            ("Launch agency", name_list(d.get("launch_agency_org_names"), 10)),
        ], gcat))
        site = None
        if d.get("site_name"):
            lat, lon = d.get("site_latitude"), d.get("site_longitude")
            where = (f" ({num(abs(lat), 2)}°{'N' if lat >= 0 else 'S'}, {num(abs(lon), 2)}°{'E' if lon >= 0 else 'W'})"
                     if lat is not None and lon is not None else "")
            site = d["site_name"] + where
        family = d.get("launch_vehicle_family")
        vehicle = " ".join(x for x in (d.get("launch_vehicle_type"),
                                       f"({family} family)" if family and family != d.get("launch_vehicle_type") else None) if x)
        out.append(_section("Launch", [
            ("Date", vague_date(d.get("launch_datetime"), d.get("launch_datetime_precision"))),
            ("Vehicle", vehicle or None),
            ("Site", site),
            ("Flight", d.get("flight_id")),
        ], f"{gcat}; from its launch's record" if gcat and d.get("launch_details_source") == "inherited_launch" else gcat))
    period, oc = rec.get("orbital_period"), rec.get("orbit_class")
    help_ = _orbit_help().get(oc)
    out.append(_section("Orbit", [
        ("Orbit class", help_[1] if help_ else oc, help_[3] if help_ else None, "info"),
        ("Shape", SHAPE_HIGHLY_ELLIPTICAL[0] if rec.get("flag_highly_elliptical") == 1 else None,
         SHAPE_HIGHLY_ELLIPTICAL[1], "info"),
        ("Period", f"{num(period, 1)} min ({num(1440 / period, 1)} orbits a day)" if period else None),
        ("Inclination", f"{num(rec['inclination'], 2)}°" if rec.get("inclination") is not None else None),
        ("Eccentricity", num(rec["eccentricity"], 5) if rec.get("eccentricity") is not None else None),
        ("Apogee / perigee", f"{num(d['apoapsis'])} / {num(d['periapsis'])} km"
         if d.get("apoapsis") is not None and d.get("periapsis") is not None else None),
        ("Orbit conflict", "Space-Track still tracks it, but GCAT says it came down" if d.get("flag_orbit_conflict") == 1 else None),
    ], elements))
    if det:
        rcs = d.get("rcs_size")
        out.append(_section("Physical", [
            ("Launch mass", f"{num(d['mass_kg'])} kg" if d.get("mass_kg") is not None else None,
             "(estimate, good to about 20%)" if d.get("flag_mass_estimated") == 1 else None),
            ("Dry mass", f"{num(d['dry_mass_kg'])} kg" if d.get("dry_mass_kg") is not None else None),
            ("Span", f"{num(d['span_m'], 1)} m" if d.get("span_m") is not None else None),
            ("Radar size", f"{rcs[0]}{rcs[1:].lower()} (Space-Track)" if rcs else None),
        ], gcat))
        op_end = vague_date(d.get("end_operation_date"), d.get("end_operation_date_precision"))
        tx_end = vague_date(d.get("end_transmission_date"), d.get("end_transmission_date_precision"))
        source = STATUS_SOURCE.get(d.get("operational_status_source"))
        out.append(_section("Status", [
            ("Status", rec.get("operational_status"), f"({source})" if source else None, "info"),
            ("Operating", "Yes" if d.get("flag_still_operating") == 1 else
             (f"No{f', since {op_end}' if op_end else ''}" if d.get("flag_still_operating") == 0 else None)),
            ("Transmitting", "Yes" if d.get("flag_still_transmitting") == 1 else
             (f"No{f', since {tx_end}' if tx_end else ''}" if d.get("flag_still_transmitting") == 0 else None)),
        ], gcat))
    if group:
        field, name, total, active = group
        label = "Constellation" if field == "satellite_constellation_name" else "System"
        out.append(_section("Group", [
            (label, f"One of {num(total)} {name} ({num(active)} active)" if total > 1 else name),
            ("System", rec.get("primary_satellite_system_name") if label == "Constellation" else None),
        ], GROUP_SOURCE))
    return "".join(out)


def headline(rec, det, group):
    """The card's headline facts, without its live values (height, speed, longitude: those are on the globe)."""
    d = det or {}
    launched = (vague_date(d.get("launch_datetime"), d.get("launch_datetime_precision")) if det
                else (str(rec["launch_year"]) if rec.get("launch_year") else None))
    how = " ".join(x for x in (f"on {d['launch_vehicle_type']}" if d.get("launch_vehicle_type") else None,
                               f"from {d['site_name']}" if d.get("site_name") else None) if x)
    rows = [("Owner", (name_list(d.get("owner_org_names")) if det else None) or rec.get("owner_country")),
            ("Operator", operator_of(d)),
            ("Built by", name_list(d.get("manufacturer_org_names"))),
            ("Launched", f"{launched}{f' {how}' if how else ''}" if launched else None),
            ("Orbit", orbit_words(rec))]
    if group:
        field, name, total, active = group
        rows.append(("Constellation" if field == "satellite_constellation_name" else "System",
                     f"One of {num(total)} {name} ({num(active)} active)" if total > 1 else name))
    return _rows(rows)


def description(rec, det):
    """The page's meta description, from the same facts: what it is, its launch and its orbit, and the sources."""
    d = det or {}
    ident = f", {rec['object_id']}" if rec.get("object_id") and rec["object_id"] != "UNKNOWN" else ""
    parts = [f"{display_name(rec)} (SATCAT {rec['satcat_id']}{ident}): {describe(rec, det)}"]
    launched = vague_date(d.get("launch_datetime"), d.get("launch_datetime_precision"))
    if launched:
        how = " ".join(x for x in (f"on {d['launch_vehicle_type']}" if d.get("launch_vehicle_type") else None,
                                   f"from {d['site_name']}" if d.get("site_name") else None) if x)
        parts.append(f"Launched {launched}{f' {how}' if how else ''}")
    if orbit_words(rec):
        parts.append(orbit_words(rec))
    parts.append(f"Sources: {SPACE_TRACK}; GCAT (J. McDowell)")
    return ". ".join(parts) + "."


def render_body(store, rec, det):
    """The page's content (everything between the top bar and the script)."""
    sid, name = rec["satcat_id"], display_name(rec)
    group = next(((f, rec[f], *store.groups.get((f, rec[f]), (0, 0))) for f in GROUP_FIELDS if rec.get(f)), None)
    status = status_line(det)
    cite = citation(rec, det, store.generated_at)
    credits = " ".join(f"{html.escape(line)}." for line in store.attribution)
    # Space-Track's re-entry forecast for this object, when it has one (D-077): depends on the time, so read per page
    from app.core.explore_forecasts import satellite_section
    forecast = satellite_section(get_app_data()["data"].get("forecasts"), sid)
    note = ("" if det or not store.has_details else
            '<p class="x-hint" id="sat-no-detail">More details aren\'t available for this object.</p>')
    return (
        '<div class="x-frame"><main class="x-page x-sat" id="page-satellite">'
        f'<div class="x-crumbs"><a href="{TRACKER}">Tracker</a> <span>/</span> {html.escape(name)}</div>'
        f'<h1 class="x-ptitle" id="sat-name">{html.escape(name)}</h1>'
        f'<p class="x-plede" id="sat-desc">{html.escape(describe(rec, det))}</p>'
        + (f'<p class="x-sat-status" id="sat-status">{html.escape(status)}</p>' if status else "")
        + '<div class="x-sat-actions">'
        f'<a class="x-cta" id="sat-open-globe" href="{TRACKER}#v=1&amp;sat={sid}">Show it on the globe</a>'
        f'<button type="button" class="x-chip" id="sat-copy-link" data-copy="{html.escape(page_url(sid))}" hidden>'
        'Copy link</button></div>'
        f'<section class="x-panel" id="sat-headline"><dl class="x-sat-dl">{headline(rec, det, group)}</dl></section>'
        + note + forecast + sections(rec, det, group)
        + '<section class="x-panel x-sat-sec" id="sat-sec-cite"><div class="x-phead"><h2>Cite this page</h2></div>'
        f'<p class="x-sat-cite" id="sat-citation">{html.escape(cite)}</p>'
        '<button type="button" class="x-chip" id="sat-copy-cite" data-copy-from="sat-citation" hidden>Copy citation'
        '</button></section>'
        f'<p class="x-srcline" id="sat-credits">{credits} {html.escape(store.caution)} '
        '<a href="/sources">Sources and credits</a></p>'
        '</main></div>')


def render_missing(ident):
    lede = (f"SatTrack has no page for SATCAT number {html.escape(ident)}." if SATCAT.fullmatch(ident or "")
            else "This address is not a SATCAT number.")
    return ('<div class="x-frame"><main class="x-page x-sat" id="page-satellite-missing">'
            '<h1 class="x-ptitle">No tracked object has this SATCAT number</h1>'
            f'<p class="x-plede">{lede} The pages cover the objects in the tracker.</p>'
            f'<div class="x-sat-actions"><a class="x-cta" id="sat-open-tracker" href="{TRACKER}">Open the tracker</a>'
            '<a class="x-chip" href="/explore">Explore the catalogue</a></div></main></div>')


# ---- the document ------------------------------------------------------------------------------------------------

def _versioned(url, path):
    return f"{url}?v={hashlib.sha256(Path(path).read_bytes()).hexdigest()[:12]}"


class Shell:
    """Everything around the content: the head (the same analytics snippet and stylesheets as the app's other pages)
    and the top bar, written as plain links. Built once; the bar's "Data updated" time is filled in per page, so it
    follows a data reload (D-069)."""

    def __init__(self, app):
        # the snippet exactly as run_app.py's index_string has it, so the page's Content-Security-Policy hash covers it
        found = re.search(r"<head>(.*?)\{%metas%\}", app.index_string, flags=re.S)
        self.analytics = found.group(1).strip() if found else ""
        assets = Path(app.config.assets_folder)
        base = app.get_asset_url("")
        self.css = "".join(f'<link rel="stylesheet" href="{html.escape(_versioned(base + p.name, p))}">'
                           for p in sorted(assets.glob("*.css")))
        self.script = f'<script src="{html.escape(_versioned("/static/pages/satellite.js", SCRIPT))}" defer></script>'
        links = (("Overview", "/"), ("Tracker", TRACKER), ("Passes", "/passes"), ("Explore", "/explore"), ("Sources", "/sources"), ("FAQ", "/faq"),
                 ("About", "/about"))
        self.bar = (
            '<nav class="st-topbar navbar navbar-expand-md navbar-dark sticky-top">'
            '<div class="st-topbar-inner container-fluid">'
            '<a class="st-brand navbar-brand" href="/"><span class="st-mark" aria-hidden="true"></span>SatTrack</a>'
            '<button type="button" class="st-toggler navbar-toggler" id="navbar-toggler" aria-controls="navbar-collapse" '
            'aria-expanded="false" aria-label="Toggle navigation"><span class="navbar-toggler-icon"></span></button>'
            '<div class="collapse navbar-collapse" id="navbar-collapse"><ul class="st-nav navbar-nav">'
            + "".join(f'<li class="nav-item"><a class="nav-link" href="{href}">{label}</a></li>' for label, href in links)
            + "</ul></div>")

    def topbar(self):
        from app.layouts.layout_navbar import data_freshness
        fresh = data_freshness()
        return (self.bar
                + (f'<span class="st-fresh d-none d-md-inline-flex" id="nav-freshness"><span class="st-dot" '
                   f'aria-hidden="true"></span>{html.escape(fresh)}</span>' if fresh else "")
                + "</div></nav>")

    def document(self, title, body, description=None, canonical=None, index=True):
        esc = html.escape
        meta = [f"<title>{esc(title)}</title>"]
        if description:
            meta.append(f'<meta name="description" content="{esc(description)}">')
        if canonical:
            meta.append(f'<link rel="canonical" href="{esc(canonical)}">')
            meta.append(f'<meta property="og:type" content="website"><meta property="og:site_name" content="SatTrack">'
                        f'<meta property="og:title" content="{esc(title)}">'
                        f'<meta property="og:description" content="{esc(description or "")}">'
                        f'<meta property="og:url" content="{esc(canonical)}">')
        if not index:
            meta.append('<meta name="robots" content="noindex">')
        return ('<!DOCTYPE html>\n<html lang="en" data-bs-theme="dark"><head>'
                f'{self.analytics}<meta charset="UTF-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1, shrink-to-fit=no">'
                f'{"".join(meta)}<link rel="icon" type="image/x-icon" href="/_favicon.ico">{self.css}</head>'
                f'<body>{self.topbar()}{body}{self.script}</body></html>')


def satellite_response(store, shell, ident, if_none_match=None):
    """The Response for /satellite/<ident>: the object's page, or a 404 page for anything that isn't a tracked
    object's SATCAT number."""
    found = store.get(int(ident)) if SATCAT.fullmatch(ident or "") else None
    if found is None:
        text = shell.document("No such object · SatTrack", render_missing(ident), index=False)
        return Response(text, status=404, mimetype="text/html")
    rec, det = found
    text = shell.document(f"{display_name(rec)} (SATCAT {rec['satcat_id']}) · SatTrack", render_body(store, rec, det),
                          description=description(rec, det), canonical=page_url(rec["satcat_id"]))
    body = text.encode("utf-8")
    etag = hashlib.sha256(body).hexdigest()[:32]
    headers = {"ETag": f'"{etag}"', "Cache-Control": "no-cache"}
    if if_none_match and parse_etags(if_none_match).contains_weak(etag):
        return Response(status=304, headers=headers)
    return Response(body, status=200, mimetype="text/html", headers=headers)


def sitemap_xml(store, site_paths):
    """The site's own pages, then one address per tracked object."""
    urls = [f"{SITE}{p}" for p in site_paths] + [page_url(i) for i in store.ids]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"<url><loc>{html.escape(u)}</loc></url>\n" for u in urls) + "</urlset>\n")


ROBOTS = f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n"


def register_satellite_routes(app):
    """Add GET /satellite/<SATCAT number>, /sitemap.xml and /robots.txt to the Flask server behind the Dash app.
    These are more specific than Dash's catch-all route, so they take these addresses."""
    from app.layouts.layout_pages import explore_links
    server = app.server
    shell = Shell(app)
    # Events > Upcoming launches (D-118) is listed while the launches dataset is held
    launches = ["/events/launches"] if get_app_data()["data"].get("launches") is not None else []
    site_paths = (["/", TRACKER, "/passes", "/events"] + launches + [href for _, _, href, _ in explore_links()]
                  + ["/sources", "/faq", "/about"])

    def store():
        return get_app_data()["data"]["satellite_pages"]

    @server.route(ROUTE, defaults={"ident": ""})
    @server.route(ROUTE + "<path:ident>")   # everything under /satellite/ is answered here, never by the Dash shell
    def satellite_page(ident):
        return satellite_response(store(), shell, ident, request.headers.get("If-None-Match"))

    @server.route("/sitemap.xml")
    def sitemap():
        return Response(sitemap_xml(store(), site_paths), mimetype="application/xml",
                        headers={"Cache-Control": "no-cache"})

    @server.route("/robots.txt")
    def robots():
        return Response(ROBOTS, mimetype="text/plain")

    return shell

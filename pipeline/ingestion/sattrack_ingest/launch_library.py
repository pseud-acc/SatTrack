"""Upcoming launches from The Space Devs' Launch Library 2 (LL2), landed raw into raw_ll2.launch_upcoming (D-118).

D-118 records LL2 as the third exception to "take data only from its original publishers" (CLAUDE.md): upcoming
launches only; launches that have happened stay GCAT and Space-Track. Credit wherever shown: "Upcoming launches:
Launch Library 2 (The Space Devs)", with the fetch time.

One table, all VARCHAR plus the usual load metadata (raw_writer.py): one row per launch in LL2's upcoming list, the
fields the models read, named by their path in LL2's JSON with "__" between levels (status__abbrev is
result["status"]["abbrev"]); a missing level gives an empty value. Images, descriptions and links are not landed.

Download rules (LL2 FAQ, https://github.com/TheSpaceDevs/Tutorials/blob/main/faqs/faq_LL2.md, read 23 Dec 2026: "up to
15 API calls per hour (per IP)" without a key; "please provide a descriptive and identifiable User-Agent header"):
  * one GET per run, never retried: a refusal (429), any other non-200, a timeout or a body that is not LL2's JSON means
    "no update this run" and the last good copy (carried in the warehouse from run to run) stays;
  * at most one request per LL2_MIN_HOURS (the landed copy's age), so a re-run in the same hour sends nothing;
  * all or nothing: every launch must have an id, a NET and a status, or nothing is replaced. A first run with nothing
    to keep lands an empty table;
  * never raises for an LL2 problem and never holds a dbt unit: the stage reports "skipped" with the reason. A failure
    that lasts shows up as the source's freshness warning (48 hours) in the run log.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from . import audit
from .config import RunContext
from .raw_writer import land_records

SCHEMA = "raw_ll2"
TABLE = "launch_upcoming"
SOURCE = "ll2"
# The first 100 upcoming launches, soonest first: about three months at December 2026's rate (471 were listed).
URL = "https://ll.thespacedevs.com/2.3.0/launches/upcoming/?limit=100&mode=normal"
USER_AGENT = "SatTrack-pipeline/0.1 (+https://www.sattrackapp.com; https://github.com/pseud-acc/SatTrack)"
TIMEOUT_S = 60
LL2_MIN_HOURS = 1.0
# The fields landed, as (column, path in a result). Column names are the path joined by "__".
FIELDS = [
    ("id", ("id",)),
    ("name", ("name",)),
    ("net", ("net",)),
    ("net_precision__abbrev", ("net_precision", "abbrev")),
    ("window_start", ("window_start",)),
    ("window_end", ("window_end",)),
    ("status__abbrev", ("status", "abbrev")),
    ("status__name", ("status", "name")),
    ("launch_service_provider__name", ("launch_service_provider", "name")),
    ("rocket__configuration__full_name", ("rocket", "configuration", "full_name")),
    ("mission__name", ("mission", "name")),
    ("mission__type", ("mission", "type")),
    ("mission__orbit__name", ("mission", "orbit", "name")),
    ("mission__orbit__abbrev", ("mission", "orbit", "abbrev")),
    ("pad__name", ("pad", "name")),
    ("pad__latitude", ("pad", "latitude")),
    ("pad__longitude", ("pad", "longitude")),
    ("pad__location__name", ("pad", "location", "name")),
    ("pad__country__name", ("pad", "country", "name")),
    ("pad__country__alpha_2_code", ("pad", "country", "alpha_2_code")),
    ("launch_designator", ("launch_designator",)),
    ("last_updated", ("last_updated",)),
]
COLUMNS = tuple(c for c, _ in FIELDS)
REQUIRED = ("id", "net", "status__abbrev")
METADATA = ("_loaded_at", "_run_id", "_source_url", "_source_updated_at", "_source_row_number", "_source_file")


class Unusable(Exception):
    """LL2 answered, but not with what SatTrack reads (or refused): keep the last copy. `status` is the HTTP status."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def _open(request, timeout):
    return urllib.request.urlopen(request, timeout=timeout)


def get(opener=_open) -> str:
    """One GET of the upcoming list. Returns the body of a 200; raises Unusable on anything else (never retried)."""
    request = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with opener(request, timeout=TIMEOUT_S) as response:
            status = getattr(response, "status", 200)
            if status != 200:
                raise Unusable(f"HTTP {status}", status)
            return response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        raise Unusable(f"HTTP {e.code}", e.code) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise Unusable(f"no answer ({type(e).__name__})") from None


def _at(result: dict, path: tuple) -> str | None:
    value = result
    for key in path:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return None if value is None or isinstance(value, (dict, list)) else str(value)


def records(body: str) -> list[dict]:
    """One record per launch (COLUMNS), in LL2's order. Raises Unusable when the body is not LL2's list or a launch
    lacks an id, a NET or a status."""
    try:
        doc = json.loads(body)
    except ValueError:
        raise Unusable(f"not JSON: {body[:60]!r}") from None
    results = doc.get("results") if isinstance(doc, dict) else None
    if not isinstance(results, list) or not results:
        raise Unusable("no results in the answer")
    out = []
    for i, r in enumerate(results, 1):
        if not isinstance(r, dict):
            raise Unusable(f"launch {i} is not an object")
        rec = {col: _at(r, path) for col, path in FIELDS}
        missing = [c for c in REQUIRED if not rec[c]]
        if missing:
            raise Unusable(f"launch {i} has no {', '.join(missing)}")
        out.append(rec)
    if len({r["id"] for r in out}) != len(out):
        raise Unusable("a launch id is listed twice")
    return out


def _table_exists(con) -> bool:
    return con.execute("select count(*) from duckdb_tables() where schema_name = ? and table_name = ?",
                       [SCHEMA, TABLE]).fetchone()[0] > 0


def ensure_table(con) -> bool:
    """Create the raw table empty when it is missing, so the models build on a first run that got nothing."""
    con.execute(f"create schema if not exists {SCHEMA}")
    if _table_exists(con):
        return False
    cols = ", ".join(f'"{c}" varchar' for c in COLUMNS + METADATA)
    con.execute(f"create table {SCHEMA}.{TABLE} ({cols})")
    return True


def landed_age_hours(con, clock=time.time) -> float | None:
    """Hours since the list was last landed; None when never (or the table is empty)."""
    if not _table_exists(con):
        return None
    latest = con.execute(f"select max(epoch(cast(_loaded_at as timestamptz))) from {SCHEMA}.{TABLE}").fetchone()[0]
    return None if latest is None else (clock() - latest) / 3600.0


def _record(ops, ctx, t0, status, size, rows, error, skipped=0):
    audit.record_call(ops, ctx.run_id, source=SOURCE, target_table=f"{SCHEMA}.{TABLE}", url=URL,
                      started_at=datetime.fromtimestamp(t0, timezone.utc), duration_s=time.time() - t0,
                      http_status=status, bytes=size, rows=rows, retries=0, flag_skipped_fresh=skipped, error=error)


def ingest_launch_library(con, ops, ctx: RunContext, opener=_open, clock=time.time) -> dict:
    """Land LL2's upcoming launches when due. Never raises for an LL2 problem: the last copy stays."""
    out: dict = {}
    if ensure_table(con):
        out["created_empty"] = [TABLE]
    age = landed_age_hours(con, clock)
    if age is not None and age < LL2_MIN_HOURS:
        _record(ops, ctx, time.time(), None, 0, None, None, skipped=1)
        return {**out, "stage_status": "skipped", "reason": f"landed {age:.1f} h ago (limit {LL2_MIN_HOURS:g} h)"}
    t0 = time.time()
    try:
        body = get(opener)
    except Unusable as e:
        _record(ops, ctx, t0, e.status, 0, 0, str(e))
        return {**out, "stage_status": "skipped", "reason": f"{e}; kept last copy"}
    try:
        rows = records(body)
    except Unusable as e:
        _record(ops, ctx, t0, 200, len(body.encode()), 0, str(e))
        return {**out, "stage_status": "skipped", "reason": f"unusable answer: {e}; kept last copy"}
    _record(ops, ctx, t0, 200, len(body.encode()), len(rows), None)
    out[TABLE] = land_records(con, ctx, SCHEMA, TABLE, rows, source_url=URL, source_updated_at=None,
                              source_file="launches/upcoming")
    return {**out, "stage_status": "ok"}

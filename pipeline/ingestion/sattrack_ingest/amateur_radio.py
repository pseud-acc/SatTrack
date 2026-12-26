"""Amateur radio (D-126): SatNOGS DB's transmitters and AMSAT's status reports, landed raw.

Two sources, each its own stage and schema, all VARCHAR plus the usual load metadata (raw_writer.py):
  * raw_satnogs.transmitter       one row per transmitter in SatNOGS DB, every service: the models choose the amateur
                                  ones. The fourth recorded exception to "take data only from its original publishers"
                                  (CLAUDE.md). CC BY-SA 4.0: never joined into a file with another licence;
  * raw_amsat.report_summary      one row per AMSAT listing and report type over the last 30 days: a count and the latest
                                  times. AMSAT is the original publisher (CC BY 4.0). Only the columns below are landed,
                                  so nothing about an operator (callsign, grid square) can enter the warehouse;
  * raw_amsat.catalog             one row per AMSAT listing, for its catalogue number; joins the summary on `name`.

Download rules (D-008, D-126):
  * SatNOGS DB: one request, at most once per SATNOGS_MIN_HOURS (no request limit is published). AMSAT: two requests, at
    most once per AMSAT_MIN_HOURS, a pause between them ("at most one poll every 5 minutes"), with the User-Agent it asks
    for (the app's name, version and a way to reach it);
  * never retried within a run: any answer but 200, a timeout or a body of another shape means "no update this run";
  * all or nothing per source: every row must have its key fields, and a download with under MIN_SHARE of the rows
    last landed is not used (a cut-off answer), so the last good copy stays. A first run with nothing to keep lands
    empty tables;
  * never raises for a source's problem and never holds a dbt unit: the stage reports "skipped" with the reason.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone

from . import audit
from .config import RunContext
from .raw_writer import land_records

USER_AGENT = "SatTrack-pipeline/0.1 (+https://www.sattrackapp.com; https://github.com/pseud-acc/SatTrack)"
TIMEOUT_S = 60
SATNOGS_MIN_HOURS = 20.0
AMSAT_MIN_HOURS = 1.0
AMSAT_PAUSE_S = 5.0
MIN_SHARE = 0.5
METADATA = ("_loaded_at", "_run_id", "_source_url", "_source_updated_at", "_source_row_number", "_source_file")


@dataclass(frozen=True)
class Feed:
    source: str
    table: str
    url: str
    columns: tuple[str, ...]
    key: tuple[str, ...]            # together unique
    required: tuple[str, ...]       # never empty

    @property
    def schema(self) -> str:
        return f"raw_{self.source}"


TRANSMITTERS = Feed(
    "satnogs", "transmitter", "https://db.satnogs.org/api/transmitters/?format=json",
    ("uuid", "description", "alive", "type", "uplink_low", "uplink_high", "downlink_low", "downlink_high",
     "downlink_drift", "mode", "uplink_mode", "invert", "baud", "sat_id", "norad_cat_id", "norad_follow_id", "status", "updated", "citation",
     "service", "iaru_coordination", "iaru_coordination_url", "frequency_violation", "unconfirmed"),
    key=("uuid",), required=("uuid", "type", "status", "updated"))
SUMMARY = Feed(
    "amsat", "report_summary", "https://status.amsat.org/api/v1/summary.php?hours=720",
    ("name", "satellite_display_name", "report", "report_count", "latest_observation_time", "latest_reported_time"),
    key=("name", "report"), required=("name", "report", "report_count", "latest_observation_time"))
CATALOG = Feed(
    "amsat", "catalog", "https://status.amsat.org/api/v1/catalog.php",
    ("id", "name", "display_name", "website", "norad_cat_id"),
    key=("name",), required=("name",))


class Unusable(Exception):
    """No answer, a refusal, or not what SatTrack reads: keep the last copy. `status` is the HTTP status."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def _open(request, timeout):
    return urllib.request.urlopen(request, timeout=timeout)


def get(url: str, opener=_open) -> str:
    """One GET. Returns the body of a 200; raises Unusable on anything else (never retried)."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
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


def _text(value) -> str | None:
    return None if value is None or isinstance(value, (dict, list)) else str(value).replace("\r", " ")


def records(feed: Feed, body: str) -> list[dict]:
    """The feed's rows with its landed columns only. SatNOGS answers a list, AMSAT {"data": [...]}. Raises Unusable when
    the body has another shape, a row lacks a required field, or a key repeats."""
    try:
        doc = json.loads(body)
    except ValueError:
        raise Unusable(f"{feed.table}: not JSON: {body[:60]!r}", 200) from None
    rows = doc.get("data") if isinstance(doc, dict) else doc
    if not isinstance(rows, list) or not rows:
        raise Unusable(f"{feed.table}: no rows in the answer", 200)
    out = []
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise Unusable(f"{feed.table}: row {i} is not an object", 200)
        rec = {c: _text(row.get(c)) for c in feed.columns}
        missing = [c for c in feed.required if not rec[c]]
        if missing:
            raise Unusable(f"{feed.table}: row {i} has no {', '.join(missing)}", 200)
        out.append(rec)
    if len({tuple(r[c] for c in feed.key) for r in out}) != len(out):
        raise Unusable(f"{feed.table}: a {' + '.join(feed.key)} is listed twice", 200)
    return out


def ensure_tables(con, feeds: tuple[Feed, ...]) -> list[str]:
    """Create any missing raw table empty, so the models build on a first run that got nothing. Returns those made."""
    made = []
    for feed in feeds:
        con.execute(f"create schema if not exists {feed.schema}")
        if not con.execute("select count(*) from duckdb_tables() where schema_name = ? and table_name = ?",
                           [feed.schema, feed.table]).fetchone()[0]:
            cols = ", ".join(f'"{c}" varchar' for c in feed.columns + METADATA)
            con.execute(f"create table {feed.schema}.{feed.table} ({cols})")
            made.append(feed.table)
    return made


def _landed(con, feed: Feed, clock) -> tuple[int, float | None]:
    """(rows landed, hours since they were landed; None when the table is empty)."""
    n, latest = con.execute("select count(*), max(epoch(cast(_loaded_at as timestamptz))) "
                            f"from {feed.schema}.{feed.table}").fetchone()
    return n, None if latest is None else (clock() - latest) / 3600.0


def _record(ops, ctx, feed, t0, status, size, rows, error, skipped=0):
    audit.record_call(ops, ctx.run_id, source=feed.source, target_table=f"{feed.schema}.{feed.table}", url=feed.url,
                      started_at=datetime.fromtimestamp(t0, timezone.utc), duration_s=time.time() - t0,
                      http_status=status, bytes=size, rows=rows, retries=0, flag_skipped_fresh=skipped, error=error)


def _ingest(con, ops, ctx: RunContext, feeds: tuple[Feed, ...], min_hours: float, opener, clock, sleep) -> dict:
    """Download every feed of one source, then land them all, or none."""
    out: dict = {}
    made = ensure_tables(con, feeds)
    if made:
        out["created_empty"] = made
    age = _landed(con, feeds[0], clock)[1]
    if age is not None and age < min_hours:
        _record(ops, ctx, feeds[0], time.time(), None, 0, None, None, skipped=1)
        return {**out, "stage_status": "skipped", "reason": f"landed {age:.1f} h ago (limit {min_hours:g} h)"}
    got = []
    for i, feed in enumerate(feeds):
        if i:
            sleep(AMSAT_PAUSE_S)
        t0, size = time.time(), 0
        try:
            body = get(feed.url, opener)
            size = len(body.encode())
            rows = records(feed, body)
            before = _landed(con, feed, clock)[0]
            if len(rows) < MIN_SHARE * before:
                raise Unusable(f"{feed.table}: {len(rows)} rows, {before} last time", 200)
        except Unusable as e:
            _record(ops, ctx, feed, t0, e.status, size, 0, str(e))
            return {**out, "stage_status": "skipped", "reason": f"{e}; kept last copy"}
        _record(ops, ctx, feed, t0, 200, size, len(rows), None)
        got.append((feed, rows))
    for feed, rows in got:
        out[feed.table] = land_records(con, ctx, feed.schema, feed.table, rows, source_url=feed.url,
                                       source_updated_at=None, source_file=feed.table)
    return {**out, "stage_status": "ok"}


def ingest_satnogs(con, ops, ctx: RunContext, opener=_open, clock=time.time, sleep=time.sleep) -> dict:
    """Land SatNOGS DB's transmitters when due. Never raises for a SatNOGS problem: the last copy stays."""
    return _ingest(con, ops, ctx, (TRANSMITTERS,), SATNOGS_MIN_HOURS, opener, clock, sleep)


def ingest_amsat(con, ops, ctx: RunContext, opener=_open, clock=time.time, sleep=time.sleep) -> dict:
    """Land AMSAT's report summary and catalog together when due. Never raises for an AMSAT problem."""
    return _ingest(con, ops, ctx, (SUMMARY, CATALOG), AMSAT_MIN_HOURS, opener, clock, sleep)

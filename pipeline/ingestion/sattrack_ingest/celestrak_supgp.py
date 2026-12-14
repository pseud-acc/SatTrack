"""CelesTrak Supplemental GP (SupGP) element sets (plan 4.2, D-091), landed raw into raw_celestrak.supgp.

SupGP sets are fitted by CelesTrak to orbit data the satellites' owners or operators publish (SpaceX, OneWeb, Amazon
Kuiper, Planet, Iridium; the GPS almanac), "derived directly from owner/operator-supplied orbital data"
(https://celestrak.org/NORAD/elements/supplemental/). The pipeline uses them in place of Space-Track's GP set only
when the precedence rule in dbt allows (int__xsrc__tracking_element_set, D-091); GP is always the fallback.

One table, all VARCHAR plus the usual load metadata (raw_writer.py): CelesTrak's SupGP CSV columns, unchanged, with
the file name in front (column FILE, CelesTrak's own query parameter). _source_updated_at is the file's FILE_MTIME
from CelesTrak's SupGP directory, as ISO UTC (no offset).

Download rules (CelesTrak usage policy of 2026-11-16, D-008, D-039, D-091):
  * one small request for CelesTrak's SupGP directory (jsonDir.php: each file's size and FILE_MTIME), then one
    request per configured file whose FILE_MTIME differs from the landed copy's: "only download data once per
    update". Unchanged files are not requested. CSV (the policy: JSON is ~3 times the size), gzip requested;
  * nothing at all when a file was landed less than CELESTRAK_SUPGP_MIN_HOURS ago (the policy's 2-hour minimum, and
    its "don't query these [directories] more than once per hour");
  * the shared client's stop-on-any-non-200 (celestrak.py): a redirect, 403, 404, 429 or 5xx, or a 200 whose body is
    not SupGP CSV, stops the stage at once, is never retried, and is recorded in audit.source_refusal; no request to
    CelesTrak (SupGP or groups) for CELESTRAK_REFUSAL_COOLDOWN_HOURS after any CelesTrak refusal;
  * a dropped connection (no HTTP answer) is retried at most once, CELESTRAK_SUPGP_RETRY_BACKOFF_S later; a second
    failure stops the stage (no cool-down: CelesTrak did not refuse);
  * per file, keep the last good copy: a file is replaced only by a download that arrived and parsed; a file not
    downloaded (unchanged, refused, failed, or dropped from CelesTrak's directory) keeps the rows landed before. Stale
    rows are harmless: the precedence rule takes SupGP only when it is newer than Space-Track's GP epoch;
  * never raises for a CelesTrak problem and never holds a dbt unit: the stage reports "skipped" or "warn" with the
    reason. A file not refreshed for 3 days warns (dbt source freshness and a warn-only test, D-008's 3-day rule).
"""
from __future__ import annotations

import csv
import io
import json
import socket
import tempfile
import time
import urllib.error
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path

from . import audit, celestrak
from .config import (CELESTRAK_PAUSE_S, CELESTRAK_REFUSAL_COOLDOWN_HOURS, CELESTRAK_SUPGP_FILES,
                     CELESTRAK_SUPGP_MAX_ATTEMPTS, CELESTRAK_SUPGP_MIN_HOURS, CELESTRAK_SUPGP_RETRY_BACKOFF_S,
                     RunContext)
from .raw_writer import METADATA_COLUMNS, _quote, _write_history, ensure_table

SCHEMA = "raw_celestrak"
TABLE = "supgp"
SOURCE = "celestrak_supgp"
REFUSAL_SOURCES = (SOURCE, "celestrak")      # a refusal of either CelesTrak download stops both (same host)
USER_AGENT = "SatTrack-pipeline/0.1 (+https://github.com/pseud-acc/SatTrack)"
DIRECTORY_URL = "https://celestrak.org/NORAD/elements/supplemental/jsonDir.php"
FILE_URL = "https://celestrak.org/NORAD/elements/supplemental/sup-gp.php?FILE={file}&FORMAT=csv"
# CelesTrak's SupGP CSV header (as served on 2026-12-13, fetch run 49152669376). All of them are landed; a file that
# lacks one is a layout change and keeps its last copy. A column CelesTrak adds later is not landed (reported).
COLUMNS = ("OBJECT_NAME", "OBJECT_ID", "EPOCH", "MEAN_MOTION", "ECCENTRICITY", "INCLINATION", "RA_OF_ASC_NODE",
           "ARG_OF_PERICENTER", "MEAN_ANOMALY", "EPHEMERIS_TYPE", "CLASSIFICATION_TYPE", "NORAD_CAT_ID",
           "ELEMENT_SET_NO", "REV_AT_EPOCH", "BSTAR", "MEAN_MOTION_DOT", "MEAN_MOTION_DDOT", "RMS", "DATA_SOURCE")
TABLE_COLUMNS = ("FILE",) + COLUMNS
MTIME_FORMAT = "%Y %b %d %H:%M:%S UTC"       # FILE_MTIME in jsonDir.php, e.g. "2026 Dec 13 19:05:01 UTC"
# What a dropped connection looks like (no HTTP status): retried once. HTTPError is a Refused by then (celestrak.get).
NETWORK_ERRORS = (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError, HTTPException)


class LayoutChanged(Exception):
    """CelesTrak answered 200 but the directory or a file isn't what the parser expects: keep the last copy."""


class ConnectionFailed(Exception):
    """No HTTP answer after the allowed attempts: stop the stage this run, no cool-down."""


def parse_directory(body: str) -> dict[str, str]:
    """{file: FILE_MTIME as ISO UTC without offset} from jsonDir.php, e.g. {"starlink": "2026-12-13T19:05:01"}.
    Raises LayoutChanged unless it is a JSON list of objects with FILE_NAME (<file>.csv) and a parseable FILE_MTIME."""
    try:
        entries = json.loads(body)
    except ValueError:
        raise LayoutChanged(f"SupGP directory is not JSON: {body[:80]!r}") from None
    if not isinstance(entries, list) or not entries:
        raise LayoutChanged("SupGP directory is not a non-empty list")
    out = {}
    for e in entries:
        if not isinstance(e, dict) or not str(e.get("FILE_NAME", "")).endswith(".csv"):
            raise LayoutChanged(f"SupGP directory entry without a .csv FILE_NAME: {str(e)[:80]}")
        try:
            mtime = datetime.strptime(str(e.get("FILE_MTIME")), MTIME_FORMAT)
        except ValueError:
            raise LayoutChanged(f"SupGP directory FILE_MTIME not as expected: {e.get('FILE_MTIME')!r}") from None
        out[e["FILE_NAME"][:-4]] = mtime.strftime("%Y-%m-%dT%H:%M:%S")
    return out


def parse_file(file: str, body: str) -> tuple[list[dict], list[str]]:
    """(records with FILE first, header columns not landed). Raises celestrak.Refused when the body is not CSV (e.g.
    CelesTrak's plain-text "has not updated" answer or an HTML page) and LayoutChanged when a column is missing, a row
    is ragged or the file has no rows."""
    url = FILE_URL.format(file=file)
    celestrak.check_csv(body, url)                       # Refused unless it starts with OBJECT_NAME,
    rows = list(csv.reader(io.StringIO(body)))
    header, data = rows[0], [r for r in rows[1:] if r]
    missing = [c for c in COLUMNS if c not in header]
    if missing:
        raise LayoutChanged(f"{file}: CSV lacks {missing}")
    ragged = [i for i, r in enumerate(data, 2) if len(r) != len(header)]
    if ragged:
        raise LayoutChanged(f"{file}: {len(ragged)} rows with a different number of fields")
    if not data:
        raise LayoutChanged(f"{file}: no rows")
    records = [{"FILE": file, **{c: v for c, v in zip(header, r) if c in COLUMNS}} for r in data]
    return records, [c for c in header if c not in COLUMNS]


def ensure_tables(con) -> bool:
    """Create raw_celestrak.supgp empty when missing (the staging model reads it on every run). True when made."""
    existed = con.execute("select count(*) from duckdb_tables() where schema_name = ? and table_name = ?",
                          [SCHEMA, TABLE]).fetchone()[0] > 0
    ensure_table(con, SCHEMA, TABLE, list(TABLE_COLUMNS))
    return not existed


def landed_mtimes(con) -> dict[str, str]:
    """{file: FILE_MTIME (ISO) of the landed copy}."""
    return dict(con.execute(f'select "FILE", max(_source_updated_at) from {SCHEMA}.{TABLE} group by "FILE"').fetchall())


def landed_age_hours(con, clock=time.time) -> float | None:
    """Hours since any SupGP file was last landed; None when never."""
    latest = con.execute(f"select max(epoch(cast(_loaded_at as timestamptz))) from {SCHEMA}.{TABLE}").fetchone()[0]
    return None if latest is None else (clock() - latest) / 3600.0


def last_refusal(ops) -> tuple[float, int | None, str] | None:
    """(epoch seconds, HTTP status, source) of the latest refusal of any CelesTrak download, or None."""
    row = ops.execute("select refused_at_epoch_s, http_status, source from audit.source_refusal "
                      f"where source in ({', '.join('?' * len(REFUSAL_SOURCES))}) "
                      "order by refused_at_epoch_s desc limit 1", list(REFUSAL_SOURCES)).fetchone()
    return (row[0], row[1], row[2]) if row else None


def get_with_retry(url: str, opener, sleep) -> tuple[str, int]:
    """(body, retries). A refusal (any HTTP answer but 200, or a redirect) raises celestrak.Refused at once and is
    never retried; only a dropped connection is tried again, at most CELESTRAK_SUPGP_MAX_ATTEMPTS times in all."""
    for attempt in range(1, CELESTRAK_SUPGP_MAX_ATTEMPTS + 1):
        try:
            return celestrak.get(url, opener, user_agent=USER_AGENT), attempt - 1
        except celestrak.Refused:
            raise
        except NETWORK_ERRORS as e:
            if attempt == CELESTRAK_SUPGP_MAX_ATTEMPTS:
                raise ConnectionFailed(f"no answer from {url} after {attempt} attempts ({type(e).__name__})") from None
            sleep(CELESTRAK_SUPGP_RETRY_BACKOFF_S * attempt)
    raise AssertionError("unreachable")


def _record(ops, ctx, url, t0, status, size, rows, error, retries=0, skipped=0):
    audit.record_call(ops, ctx.run_id, source=SOURCE, target_table=f"{SCHEMA}.{TABLE}", url=url,
                      started_at=datetime.fromtimestamp(t0, timezone.utc), duration_s=time.time() - t0,
                      http_status=status, bytes=size, rows=rows, retries=retries, flag_skipped_fresh=skipped,
                      error=error)


def _replace_files(con, ctx: RunContext, fetched: dict[str, tuple[list[dict], str]]) -> int:
    """In one transaction, replace the rows of each downloaded file with its new rows (metadata: this run, the file's
    URL, its FILE_MTIME, the row's position in the file). Other files' rows stay as they are. Returns rows written."""
    names = list(TABLE_COLUMNS) + METADATA_COLUMNS
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE, escapechar=None)
    w.writerow(names)
    for file, (records, mtime) in fetched.items():
        for n, r in enumerate(records, 1):
            w.writerow([str(r.get(c) or "").replace("\t", " ").replace("\n", " ") for c in TABLE_COLUMNS]
                       + [ctx.loaded_at, ctx.run_id, FILE_URL.format(file=file), mtime, str(n), "sup-gp.php?FORMAT=csv"])
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".tsv", delete=False, newline="") as tmp:
        tmp.write(buf.getvalue())
        path = tmp.name
    col_sql = ", ".join(_quote(c) for c in names)
    con.execute("begin transaction")
    try:
        files = list(fetched)
        con.execute(f'delete from {SCHEMA}.{TABLE} where "FILE" in ({", ".join("?" * len(files))})', files)
        con.execute(f"insert into {SCHEMA}.{TABLE} ({col_sql}) select {col_sql} from read_csv(?, delim = '\t', "
                    "header = true, all_varchar = true, quote = '', escape = '', sample_size = -1)", [path])
        con.execute("commit")
    except Exception:
        con.execute("rollback")
        raise
    finally:
        Path(path).unlink(missing_ok=True)
    return sum(len(records) for records, _ in fetched.values())


def ingest_celestrak_supgp(con, ops, ctx: RunContext, opener=celestrak._open, sleep=time.sleep,
                           clock=time.time) -> dict:
    """Check CelesTrak's SupGP directory, download the configured files that changed, keep the rest. Never raises for
    a CelesTrak problem."""
    out: dict = {}
    if ensure_tables(con):
        out["created_empty"] = [TABLE]
    refusal = last_refusal(ops)
    if refusal and clock() - refusal[0] < CELESTRAK_REFUSAL_COOLDOWN_HOURS * 3600:
        hours = (clock() - refusal[0]) / 3600
        return {**out, "stage_status": "skipped",
                "reason": f"CelesTrak ({refusal[2]}) refused {hours:.1f} h ago (HTTP {refusal[1]}); no requests for "
                          f"{CELESTRAK_REFUSAL_COOLDOWN_HOURS} h; kept last copy"}
    age = landed_age_hours(con, clock)
    if age is not None and age < CELESTRAK_SUPGP_MIN_HOURS:
        _record(ops, ctx, DIRECTORY_URL, time.time(), None, 0, None, None, skipped=1)
        return {**out, "stage_status": "skipped",
                "reason": f"landed {age:.1f} h ago (limit {CELESTRAK_SUPGP_MIN_HOURS} h)"}

    def refused(e: celestrak.Refused, url: str, t0: float, size: int = 0) -> None:
        _record(ops, ctx, url, t0, e.status if e.status is not None else 200, size, 0, str(e))
        ops.execute("insert into audit.source_refusal values (?, ?, ?, ?, ?)",
                    [ctx.run_id, SOURCE, clock(), e.status, audit.scrub(str(e))])

    t0 = time.time()
    try:
        body, retries = get_with_retry(DIRECTORY_URL, opener, sleep)
        directory = parse_directory(body)
    except celestrak.Refused as e:
        refused(e, DIRECTORY_URL, t0)
        return {**out, "stage_status": "skipped", "reason": f"refused: {audit.scrub(str(e))}; kept last copy"}
    except ConnectionFailed as e:
        _record(ops, ctx, DIRECTORY_URL, t0, None, 0, 0, str(e), retries=CELESTRAK_SUPGP_MAX_ATTEMPTS - 1)
        return {**out, "stage_status": "skipped", "reason": f"{audit.scrub(str(e))}; kept last copy"}
    except LayoutChanged as e:
        _record(ops, ctx, DIRECTORY_URL, t0, 200, len(body.encode()), 0, str(e))
        return {**out, "stage_status": "skipped", "reason": f"layout changed: {e}; kept last copy"}
    _record(ops, ctx, DIRECTORY_URL, t0, 200, len(body.encode()), len(directory), None, retries=retries)

    landed = landed_mtimes(con)
    out["not_in_directory"] = [f for f in CELESTRAK_SUPGP_FILES if f not in directory]
    due = [f for f in CELESTRAK_SUPGP_FILES if f in directory and landed.get(f) != directory[f]]
    out["unchanged"] = [f for f in CELESTRAK_SUPGP_FILES if f in directory and f not in due]
    fetched: dict[str, tuple[list[dict], str]] = {}
    problems: list[str] = []
    bytes_in = 0
    for file in due:
        sleep(CELESTRAK_PAUSE_S)
        url = FILE_URL.format(file=file)
        t0 = time.time()
        body = ""
        try:
            body, retries = get_with_retry(url, opener, sleep)
            records, extra = parse_file(file, body)
        except celestrak.Refused as e:
            refused(e, url, t0, len(body.encode()))
            problems.append(f"refused: {audit.scrub(str(e))}; stopped, the rest kept their last copy")
            break
        except ConnectionFailed as e:
            _record(ops, ctx, url, t0, None, 0, 0, str(e), retries=CELESTRAK_SUPGP_MAX_ATTEMPTS - 1)
            problems.append(f"{audit.scrub(str(e))}; stopped, the rest kept their last copy")
            break
        except LayoutChanged as e:
            _record(ops, ctx, url, t0, 200, len(body.encode()), 0, str(e))
            problems.append(f"layout changed: {e}; {file} kept its last copy")
            continue
        bytes_in += len(body.encode())
        _record(ops, ctx, url, t0, 200, len(body.encode()), len(records), None, retries=retries)
        fetched[file] = (records, directory[file])
        if extra:
            out.setdefault("columns_not_landed", {})[file] = extra
    if fetched:
        out["rows"] = _replace_files(con, ctx, fetched)
        out["files_landed"] = list(fetched)
        out["bytes"] = bytes_in
        _write_history(con, ctx, SCHEMA, TABLE)
    if problems:
        return {**out, "stage_status": "warn", "reason": "; ".join(problems)}
    return {**out, "stage_status": "ok"}

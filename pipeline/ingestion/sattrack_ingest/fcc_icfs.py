"""Satellite filings of the US Federal Communications Commission (FCC), read from its own filing system, the
International Communications Filing System (ICFS), and landed into raw_fcc (D-146).

The FCC is the original publisher. Its rule 47 CFR 1.10005 calls ICFS "a database, application filing system, and
processing system" for its international and satellite services. The address read here lists every filing, newest first,
a page at a time. The FCC publishes no documentation and no terms for it, so everything below is deliberately cautious.

Two tables, all VARCHAR plus the usual load metadata (raw_writer.py):
  * raw_fcc.icfs_filing         one row per file number, replaced whenever the filing is read again, so `_loaded_at` is
                                when that filing was last read. Columns carry the FCC's own field names. Plain fields are
                                landed as given (true/false for its yes/no fields). `312_nature_of_service_list` and
                                `s1__s1_orbit_type` (the orbit type of each Schedule S entry) are lists, landed with "|"
                                between entries. `s1`, `attachments` and `public_notices` are kept as the FCC's JSON for
                                later use and read by no model yet; the antenna beam tables inside `s1` (s4 to s8, three
                                fifths of a page) are not kept;
  * raw_fcc.icfs_read_progress  one row: how many filings the FCC lists, how far the walk through the older pages has
                                got, how many walks have finished, and when to ask again. Replaced by every run the FCC
                                answered, so its load time is when ICFS was last read.

How a run reads (at most MAX_REQUESTS requests, PAUSE_S apart, one at a time, never retried):
  1. the newest page, every run: PAGE_SIZE filings, about three and a half months of them at 2026's rate. This is what
     notices a new filing and a change to a recent one. It reads on to the next page only while every filing on the page
     was new to us, which is the first run;
  2. then the walk: the rest of the run's requests read on through the older pages from where the last run stopped. The
     first walk is the catch-up on the history (1960 to today). Later walks read everything again, once a day
     (WALK_EVERY_HOURS), because a status or a date can change on an old filing: each is read again about every 15 days.
     The list grows at the top, so the place is kept as a count of filings from the newest end, moved by the growth the
     newest page showed and rounded down to a page: a page may be read twice, none is skipped.

Politeness (the owner's condition, D-146):
  * a client name that says who is asking and where to find us, and no address of any person;
  * the FCC's own allowance is read from every answer (X-RateLimit-Remaining): below RESERVE the run stops and the next
    request waits for X-RateLimit-Reset;
  * a refusal (403, 429) stops the run at once and the next request waits REFUSED_WAIT_HOURS, or the FCC's Retry-After
    when that is longer. Nothing is done to get round a refusal: no retry, no other address, no other headers, and a
    redirect is not followed;
  * any other failure (no answer, an error status, an answer that is not the FCC's JSON, or one whose shape changed) stops
    the run and the next one starts again from the same place. A page is stored whole or not at all, so a renamed or
    missing field can never put holes in the data: what was read before stays as it was;
  * never raises for an FCC problem and holds no dbt unit. A failure that lasts shows as the source's freshness warning.
"""
from __future__ import annotations

import email.utils
import json
import math
import re
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from . import audit, raw_writer
from .config import RunContext
from .raw_writer import METADATA_COLUMNS, ensure_table, land_records

SCHEMA = "raw_fcc"
FILING = "icfs_filing"
PROGRESS = "icfs_read_progress"
SOURCE = "fcc_icfs"
URL = "https://api.fcc.gov/icfs-public/exp/api/v1/filing"
USER_AGENT = "SatTrack/1.0 (+https://www.sattrackapp.com; satellite filings reader)"
SUBSYSTEM = "SAT"
PAGE_SIZE = 100
MAX_REQUESTS = 6                  # a run; the FCC's stated allowance is 25 (X-RateLimit-Limit)
PAUSE_S = 10.0
TIMEOUT_S = 90                    # a page of 100 took 8 seconds on 31 Dec 2026
MAX_BYTES = 8_000_000             # that page was 0.9 MB
RESERVE = 5                       # stop while the FCC still says this many requests are left
WALK_EVERY_HOURS = 20.0           # once the history has been read: the older pages once a day
REFUSED_WAIT_HOURS = 20.0
MAX_WAIT_HOURS = 168.0            # the longest wait a header can ask for; anything longer is cut to a week
REFUSALS = (403, 429)

# The FCC's field names. A page lacking any of them is not stored (the shape changed); one it adds is ignored and named
# in the stage's report.
PLAIN_FIELDS = ["file_number", "subsystem", "filing_type", "applicant_name", "applicant_frn", "application_description",
                "call_sign", "state", "last_action", "last_action_date", "date_filed", "grant_date", "term_begin", "term_end",
                "accepted_pn_date", "action_pn_date", "312_class_of_station", "312_other_desc", "sat_carrier_status",
                "sat_satellite_name", "312_vhf_band", "312_uhf_band", "312_l_band", "312_s_band", "312_c_band", "312_x_band",
                "312_ku_band", "312_ka_band", "312_v_band", "312_other"]
LIST_FIELD = "312_nature_of_service_list"
JSON_FIELDS = ["s1", "attachments", "public_notices"]
REQUIRED_FIELDS = PLAIN_FIELDS + [LIST_FIELD] + JSON_FIELDS
ORBIT_TYPES = "s1__s1_orbit_type"
S1_NOT_KEPT = ("s4", "s5", "s6", "s7", "s8")
FILING_COLUMNS = PLAIN_FIELDS + [LIST_FIELD, ORBIT_TYPES] + JSON_FIELDS
PROGRESS_COLUMNS = ["total_records", "total_pages", "page_size", "walk_offset", "passes_completed", "walked_at",
                    "not_before", "read_at"]
LIST_SEPARATOR = "|"
_WAIT = re.compile(r"wait (\d+) s$")


class Unusable(Exception):
    """The FCC refused, didn't answer, or answered with something that isn't its list: stop, keep what is there.
    `status` is the HTTP status, `wait_s` what a Retry-After header asked for."""

    def __init__(self, message: str, status: int | None = None, wait_s: float | None = None):
        super().__init__(message)
        self.status, self.wait_s = status, wait_s


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is an answer we did not ask for: it is reported, never followed to another address."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _open(request, timeout):
    return urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout)


def _header(headers, name: str) -> str | None:
    """A header's value whatever its capitals (the FCC sends X-RateLimit-Remaining)."""
    if headers is None:
        return None
    for key in headers.keys():
        if key.lower() == name.lower():
            return headers[key]
    return None


def _seconds(value: str | None, now: float) -> float | None:
    """What a Retry-After or X-RateLimit-Reset header asks for, as seconds to wait from now. The FCC states no unit for
    its reset header: a small number is taken as seconds, one the size of a clock time as that time, and a Retry-After
    may be a date. Cut to MAX_WAIT_HOURS; None when it says nothing we can read."""
    if value is None or not str(value).strip():
        return None
    text = str(value).strip()
    try:
        number = float(text)
    except ValueError:
        try:
            wait = email.utils.parsedate_to_datetime(text).timestamp() - now
        except (TypeError, ValueError):
            return None
    else:
        if not math.isfinite(number):
            return None
        wait = number - now if number >= 1_000_000_000 else number
    return min(max(wait, 0.0), MAX_WAIT_HOURS * 3600)


def post(page: int, opener=_open, now: float | None = None) -> tuple[str, object]:
    """One request for one page. Returns (the body of a 200, its headers); raises Unusable on anything else."""
    body = json.dumps({"page": page, "page_size": PAGE_SIZE, "subsystem": SUBSYSTEM}).encode("utf-8")
    request = urllib.request.Request(URL, data=body, method="POST", headers={
        "User-Agent": USER_AGENT, "Content-Type": "application/json", "Accept": "application/json"})
    now = time.time() if now is None else now
    try:
        with opener(request, timeout=TIMEOUT_S) as response:
            status = getattr(response, "status", 200)
            headers = getattr(response, "headers", None)
            if status != 200:
                raise Unusable(f"HTTP {status}", status, _seconds(_header(headers, "Retry-After"), now))
            raw = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        raise Unusable(f"HTTP {e.code}", e.code, _seconds(_header(e.headers, "Retry-After"), now)) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise Unusable(f"no answer ({type(e).__name__})") from None
    if len(raw) > MAX_BYTES:
        raise Unusable(f"page {page} is over {MAX_BYTES} bytes", 200)
    return raw.decode("utf-8", errors="replace"), headers


def _whole(value) -> int | None:
    """A count the FCC sends as 1 or 1.0; None for anything else."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value):
        return None
    return int(value)


def parse_page(body: str, page: int) -> tuple[dict, list[dict], list[str]]:
    """({"total_records", "total_pages"}, the page's filings as raw rows, the field names the FCC added).
    Raises Unusable when the answer is not the page asked for in the shape SatTrack reads: all of a page or none of it."""
    try:
        doc = json.loads(body)
    except ValueError:
        raise Unusable(f"not JSON: {body[:60]!r}", 200) from None
    result = doc.get("result") if isinstance(doc, dict) else None
    meta = result.get("metadata") if isinstance(result, dict) else None
    records = result.get("records") if isinstance(result, dict) else None
    if not isinstance(meta, dict) or not isinstance(records, list):
        raise Unusable("the shape changed: no result.metadata or result.records", 200)
    current, pages, total = (_whole(meta.get(k)) for k in ("current_page", "total_pages", "total_records"))
    if current is None or pages is None or total is None or total < 0:
        raise Unusable("the shape changed: current_page, total_pages or total_records is missing or not a number", 200)
    if current != page:
        raise Unusable(f"asked for page {page}, got page {current}", 200)
    if pages != max(1, math.ceil(total / PAGE_SIZE)):
        raise Unusable(f"the page size changed: {total} filings on {pages} pages, asked for {PAGE_SIZE} a page", 200)
    expected = min(PAGE_SIZE, max(0, total - (page - 1) * PAGE_SIZE))
    if len(records) != expected:
        raise Unusable(f"page {page} of {pages} holds {len(records)} filings, not {expected}", 200)
    rows, added = [], set()
    for i, r in enumerate(records, 1):
        if not isinstance(r, dict):
            raise Unusable(f"the shape changed: filing {i} on page {page} is not an object", 200)
        missing = [f for f in REQUIRED_FIELDS if f not in r]
        if missing:
            raise Unusable(f"the shape changed: filing {i} on page {page} has no {', '.join(missing[:5])}", 200)
        added |= set(r) - set(REQUIRED_FIELDS)
        rows.append(_row(r, i, page))
    if len({r["file_number"] for r in rows}) != len(rows):
        raise Unusable(f"a file number is listed twice on page {page}", 200)
    return {"total_records": total, "total_pages": pages}, rows, sorted(added)


def _plain(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _joined(values: list) -> str | None:
    return LIST_SEPARATOR.join(str(v).replace(LIST_SEPARATOR, "/") for v in values if v is not None) or None


def _row(r: dict, i: int, page: int) -> dict:
    """One filing as its raw row. Raises Unusable when a field is not the kind of value SatTrack reads."""
    where = f"filing {i} on page {page}"
    row = {}
    for f in PLAIN_FIELDS:
        if isinstance(r[f], (dict, list)):
            raise Unusable(f"the shape changed: {f} of {where} is not a plain value", 200)
        row[f] = _plain(r[f])
    if not row["file_number"] or not row["file_number"].strip():
        raise Unusable(f"the shape changed: {where} has no file number", 200)
    if row["subsystem"] != SUBSYSTEM:
        raise Unusable(f"{where} is not a satellite filing (subsystem {row['subsystem']!r})", 200)
    if not row["date_filed"]:
        raise Unusable(f"the shape changed: {where} has no date_filed, which the list is ordered by", 200)
    services = r[LIST_FIELD]
    if services is not None and not (isinstance(services, list) and all(isinstance(s, str) for s in services)):
        raise Unusable(f"the shape changed: {LIST_FIELD} of {where} is not a list of names", 200)
    row[LIST_FIELD] = _joined(services or [])
    for f in JSON_FIELDS:
        if r[f] is not None and not (isinstance(r[f], list) and all(isinstance(x, dict) for x in r[f])):
            raise Unusable(f"the shape changed: {f} of {where} is not a list of entries", 200)
    s1 = r["s1"] or []
    if any("s1_orbit_type" not in entry for entry in s1):
        raise Unusable(f"the shape changed: a Schedule S entry of {where} has no s1_orbit_type", 200)
    row[ORBIT_TYPES] = _joined([entry["s1_orbit_type"] for entry in s1])
    row["s1"] = json.dumps([{k: v for k, v in entry.items() if k not in S1_NOT_KEPT} for entry in s1], ensure_ascii=False)
    row["attachments"] = json.dumps(r["attachments"] or [], ensure_ascii=False)
    row["public_notices"] = json.dumps(r["public_notices"] or [], ensure_ascii=False)
    return row


def store(con, ctx: RunContext, rows: list[dict], page: int) -> tuple[list[str], list[str]]:
    """Put a page's filings in raw_fcc.icfs_filing, each replacing the row held for its file number. Returns (file numbers
    new to us, file numbers whose FCC fields changed), and notes both for the raw history. The page goes in through a
    file of JSON lines, which keeps every character as the FCC sent it."""
    if not rows:
        return [], []
    target = f'{SCHEMA}."{FILING}"'
    columns = FILING_COLUMNS + METADATA_COLUMNS
    source_file = f"page {page}, {PAGE_SIZE} a page, newest first"
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False, newline="\n") as tmp:
        for i, r in enumerate(rows, 1):
            line = {**{c: r[c] for c in FILING_COLUMNS}, "_loaded_at": ctx.loaded_at, "_run_id": ctx.run_id, "_source_url": URL,
                    "_source_updated_at": None, "_source_row_number": str(i), "_source_file": source_file}
            tmp.write(json.dumps(line, ensure_ascii=False) + "\n")
        tmp_path = tmp.name
    try:
        kinds = ", ".join(f"'{c}': 'VARCHAR'" for c in columns)
        con.execute(f"create or replace temp table icfs_page as select * from read_json(?, format = 'newline_delimited', "
                    f"columns = {{{kinds}}})", [tmp_path])
    finally:
        Path(tmp_path).unlink(missing_ok=True)
    differs = " or ".join(f'held."{c}" is distinct from page."{c}"' for c in FILING_COLUMNS)
    new = [n for (n,) in con.execute(f"select page.file_number from icfs_page as page anti join {target} as held "
                                     "on held.file_number = page.file_number").fetchall()]
    changed = [n for (n,) in con.execute(f"select page.file_number from icfs_page as page inner join {target} as held "
                                         f"on held.file_number = page.file_number where {differs}").fetchall()]
    con.execute("create temp table if not exists icfs_history_numbers (file_number varchar)")
    con.execute(f"insert into icfs_history_numbers select page.file_number from icfs_page as page left join {target} as held "
                f"on held.file_number = page.file_number where held.file_number is null or {differs}")
    names = ", ".join(f'"{c}"' for c in columns)
    con.execute(f"delete from {target} where file_number in (select file_number from icfs_page)")
    con.execute(f"insert into {target} ({names}) select {names} from icfs_page")
    con.execute("drop table icfs_page")
    return new, changed


def _write_history(con, ctx: RunContext) -> None:
    """The raw history's copy of this run: only the filings that were new or had changed, so every state the FCC showed
    us is kept once, for as long as the raw history is kept (a whole copy of the table four times a day would repeat 7,000 rows that did not move)."""
    out_dir = raw_writer.RAW_HISTORY_DIR / SCHEMA / FILING
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{ctx.run_id.replace(':', '')}.parquet"
    con.execute(f'copy (select f.* from {SCHEMA}."{FILING}" as f where f.file_number in (select file_number from '
                f"icfs_history_numbers) order by f.file_number) to '{out.as_posix()}' (format parquet)")


def read_progress(con) -> dict | None:
    """The one row the last answered run left, as numbers, or None before the first."""
    row = con.execute(f"select {', '.join(PROGRESS_COLUMNS)} from {SCHEMA}.{PROGRESS} limit 1").fetchone()
    if row is None:
        return None
    total, pages, size, offset, passes, walked_at, not_before, read_at = row
    return {"total_records": int(total), "total_pages": int(pages), "page_size": int(size), "walk_offset": int(offset),
            "passes_completed": int(passes), "walked_at": float(walked_at) if walked_at else None,
            "not_before": float(not_before) if not_before else None, "read_at": float(read_at) if read_at else None}


def refused_recently(ops, clock) -> str | None:
    """Why no request is sent this run after a refusal, or None. The refusal is kept in the ops database, which outlives
    a run that failed elsewhere."""
    row = ops.execute("select refused_at_epoch_s, http_status, error from audit.source_refusal where source = ? "
                      "order by refused_at_epoch_s desc limit 1", [SOURCE]).fetchone()
    if row is None:
        return None
    asked = _WAIT.search(row[2] or "")
    wait_s = max(REFUSED_WAIT_HOURS * 3600, float(asked[1]) if asked else 0.0)
    since = clock() - row[0]
    if since < wait_s:
        return f"refused (HTTP {row[1]}) {since / 3600:.1f} h ago (wait {wait_s / 3600:g} h)"
    return None


class _Reader:
    """Asks for one page at a time within the run's allowance and the FCC's own."""

    def __init__(self, opener, clock, sleep):
        self.opener, self.clock, self.sleep = opener, clock, sleep
        self.requests, self.answered, self.bytes = 0, 0, 0
        self.asked: int | None = None       # the page asked for last: where a problem stopped the run
        self.low_at: int | None = None      # the FCC's remaining allowance when it fell below RESERVE
        self.not_before: float | None = None
        self.added_fields: set[str] = set()

    def can_ask(self) -> bool:
        return self.requests < MAX_REQUESTS and self.low_at is None

    def page(self, number: int) -> tuple[dict, list[dict]]:
        if self.requests:
            self.sleep(PAUSE_S)
        self.requests += 1
        self.asked = number
        body, headers = post(number, self.opener, self.clock())
        self.bytes += len(body)
        self._allowance(headers)
        meta, rows, added = parse_page(body, number)
        self.answered += 1
        self.added_fields |= set(added)
        return meta, rows

    def _allowance(self, headers) -> None:
        remaining = _header(headers, "X-RateLimit-Remaining")
        try:
            left = int(float(remaining)) if remaining is not None else None
        except ValueError:
            left = None
        if left is not None and left < RESERVE:
            self.low_at = left
            wait = _seconds(_header(headers, "X-RateLimit-Reset"), self.clock())
            self.not_before = self.clock() + (wait if wait is not None else 3600.0)


def walk_start(before: dict | None, total: int, new_at_top: int) -> int:
    """How many filings from the newest end the walk has covered, now that the list holds `total`. The list grows at the
    top, so the place moves down by the growth, but by no more than the new filings the newest page showed: a filing
    added anywhere else must not push the place past filings not read yet. A list that shrank moves the place back."""
    if before is None:
        return 0
    growth = total - before["total_records"]
    moved = before["walk_offset"] + (min(growth, new_at_top) if growth > 0 else growth)
    return min(max(moved, 0), total)


def _record(ops, ctx, t0, clock, status, reader, rows, error, skipped=0):
    audit.record_call(ops, ctx.run_id, source=SOURCE, target_table=f"{SCHEMA}.{FILING}", url=URL,
                      started_at=datetime.fromtimestamp(t0, timezone.utc), duration_s=clock() - t0, http_status=status,
                      bytes=reader.bytes if reader else 0, rows=rows, retries=0, flag_skipped_fresh=skipped, error=error)


def ingest_icfs(con, ops, ctx: RunContext, opener=_open, clock=time.time, sleep=time.sleep) -> dict:
    """Read the newest filings and walk on through the older ones. Never raises for an FCC problem."""
    ensure_table(con, SCHEMA, FILING, FILING_COLUMNS)
    ensure_table(con, SCHEMA, PROGRESS, PROGRESS_COLUMNS)
    t0 = clock()
    before = read_progress(con)
    reason = refused_recently(ops, clock)
    if not reason and before and before["not_before"] and t0 < before["not_before"]:
        reason = f"the FCC's allowance was nearly used: waiting {(before['not_before'] - t0) / 60:.0f} more minutes"
    if reason:
        _record(ops, ctx, t0, clock, None, None, None, None, skipped=1)
        return {"stage_status": "skipped", "reason": reason}

    reader = _Reader(opener, clock, sleep)
    new, changed, read, problem, meta = [], [], 0, None, None
    passes = before["passes_completed"] if before else 0
    walked_at = before["walked_at"] if before else None
    offset = before["walk_offset"] if before else 0

    def take(page: int) -> list[str]:
        nonlocal meta, read
        meta, rows = reader.page(page)
        page_new, page_changed = store(con, ctx, rows, page)
        new.extend(page_new)
        changed.extend(page_changed)
        read += len(rows)
        return page_new

    try:
        # 1. the newest page; on to the next only while everything on the page was new to us
        page, covered = 1, 0
        while True:
            page_new = take(page)
            covered = min(page * PAGE_SIZE, meta["total_records"])
            offset = max(walk_start(before, meta["total_records"], len(new)), covered)
            if not (len(page_new) == PAGE_SIZE and page < meta["total_pages"] and reader.can_ask()):
                break
            page += 1
        # 2. the walk through the older pages: every run until the history is read once, then once a day
        if passes == 0 or walked_at is None or clock() - walked_at >= WALK_EVERY_HOURS * 3600:
            walked = False
            while offset < meta["total_records"] and reader.can_ask():
                page = offset // PAGE_SIZE + 1
                take(page)
                offset, walked = min(page * PAGE_SIZE, meta["total_records"]), True
            if offset >= meta["total_records"]:
                passes, offset, walked = passes + 1, 0, True      # the oldest page is read: the next walk starts again
            if walked:
                walked_at = clock()
    except Unusable as e:
        problem = e

    if problem and problem.status in REFUSALS:
        wait = f"; wait {int(problem.wait_s)} s" if problem.wait_s else ""
        ops.execute("insert into audit.source_refusal values (?, ?, ?, ?, ?)",
                    [ctx.run_id, SOURCE, clock(), problem.status, f"HTTP {problem.status}{wait}"])
    if meta is not None:     # the FCC answered at least once: say where we are
        land_records(con, ctx, SCHEMA, PROGRESS,
                     [{"total_records": meta["total_records"], "total_pages": meta["total_pages"], "page_size": PAGE_SIZE,
                       "walk_offset": offset, "passes_completed": passes, "walked_at": walked_at,
                       "not_before": reader.not_before, "read_at": clock()}],
                     source_url=URL, source_updated_at=None, source_file="icfs_read_progress")
    if new or changed:
        _write_history(con, ctx)
    con.execute("drop table if exists icfs_history_numbers")
    _record(ops, ctx, t0, clock, problem.status if problem else 200, reader, read, str(problem) if problem else None)

    held = con.execute(f'select count(*) from {SCHEMA}."{FILING}"').fetchone()[0]
    out = {"filings_read": read, "new": len(new), "changed": len(changed), "requests": reader.requests, "filings_held": held}
    if meta is not None:
        out["filings_listed"] = meta["total_records"]
    notes = []
    if reader.added_fields:
        notes.append("the FCC added fields SatTrack does not read: " + ", ".join(sorted(reader.added_fields)[:10]))
    if problem:
        return {**out, "stage_status": "skipped",
                "reason": "; ".join([f"stopped on page {reader.asked}: {problem}; kept everything read so far"] + notes)}
    if reader.low_at is not None:
        notes.append(f"stopped early: the FCC said {reader.low_at} requests were left")
    if passes == 0:
        notes.append(f"catching up on the history: {offset} of {meta['total_records']} filings walked")
    if notes:
        out["reason"] = "; ".join(notes)
    return {**out, "stage_status": "ok"}

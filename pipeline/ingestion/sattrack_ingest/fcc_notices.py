"""Satellite notices of the US Federal Communications Commission (FCC), landed as published into raw_fcc (D-140).

The FCC is the original publisher. Its document site (docs.fcc.gov) has no list a program can read, but every document
has a number and a plain-text copy at a fixed address, so the numbers are read in order. Three series carry satellite
matters: DOC-<n> (one running number), DA-<yy>-<n> and FCC-<yy>-<n> (restarting each year).

Two tables, all VARCHAR plus the usual load metadata (raw_writer.py):
  * raw_fcc.notice         one row per number that holds a document, appended once and never changed. `notice_text` is
                           the text as published (line breaks kept, because the lists' layout carries meaning) for a
                           satellite notice, and empty for any other document, so its number is not read again;
  * raw_fcc.read_progress  one row per series and year: the last number found, where to read on from, and whether the
                           reading has caught up, and when it last did. Replaced by every run the FCC answered.

What counts as a satellite notice (is_satellite_notice): a weekly list ("Report No. SAT-..."), or a document that
names a satellite file number (SAT-LOA-20260108-00016) in its first 2,500 characters: its title or its first lines. A
rulemaking that only cites one further down is not.

Download rules:
  * one request at a time, PAUSE_S between requests, under a generic client name, never retried within a run;
  * at most MAX_REQUESTS numbers and BUDGET_S seconds a run. Until a series has caught up every run reads on; after that
    it is read once a day (READ_EVERY_HOURS);
  * reading goes on until `ahead` numbers in a row past the last one found hold nothing. Numbers skipped by the FCC are
    normal (94 in a row at most in October to December 2026), and documents come out slightly out of order, so once
    caught up the empty numbers up to `ahead` before the last one found are asked again. After QUIET_DAYS
    days without a new document the window widens by `ahead` a day, up to ten times, so a long gap in the numbers can't
    stop it for good;
  * a refusal (403, 429) stops the run and the next request waits REFUSED_WAIT_HOURS; any other failure stops the run
    and the next one reads on. What was read before the stop is kept: a number is only ever missing or complete;
  * never raises for an FCC problem and holds no dbt unit. A failure that lasts shows as the source's freshness warning.
"""
from __future__ import annotations

import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone

from . import audit
from .config import RunContext
from .raw_writer import METADATA_COLUMNS, _write_history, ensure_table, land_records

SCHEMA = "raw_fcc"
NOTICE = "notice"
PROGRESS = "read_progress"
SOURCE = "fcc"
URL = "https://docs.fcc.gov/public/attachments/{notice_id}A1.txt"
USER_AGENT = "Mozilla/5.0 (compatible; public-notice-reader)"
TIMEOUT_S = 30
PAUSE_S = 0.5
MAX_REQUESTS = 500
BUDGET_S = 480
MAX_BYTES = 8_000_000
READ_EVERY_HOURS = 20.0
REFUSED_WAIT_HOURS = 20.0
REFUSALS = (403, 429)
QUIET_DAYS = 4                    # a long weekend; after this many days without a new document the window widens
MAX_AHEAD_FACTOR = 10
FIRST_YEAR = 2026
NOTICE_COLUMNS = ["notice_id", "series", "series_year", "number", "flag_satellite_notice", "notice_text"]
PROGRESS_COLUMNS = ["series", "series_year", "last_number", "next_number", "flag_caught_up", "read_to_end_at"]

FILE_NUMBER = re.compile(r"SAT-[A-Z/]{3}-\d{8}-\d{5}")
TITLE_BLOCK_CHARS = 2500          # the case caption or headline of a ruling, and its first footnote (the application)
LIST_HEADER_CHARS = 1500
_LIST_HEADER = re.compile(r"^\s*Report No\. SAT-", re.M)
_MISSING_PAGE = re.compile(r"<title>\s*404\b", re.I)


@dataclass(frozen=True)
class Series:
    name: str
    yearly: bool
    first_number: int
    ahead: int


# DOC-417100 is just before the first documents of January 2026 (DOC-417246 is dated 7 January).
SERIES = (Series("FCC", True, 1, 25), Series("DA", True, 1, 25), Series("DOC", False, 417100, 150))


class Unusable(Exception):
    """The FCC refused, didn't answer, or answered with something that isn't a document: stop, keep what is there."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def notice_id(series: Series, year: int | None, number: int) -> str:
    return f"{series.name}-{year % 100:02d}-{number}" if series.yearly else f"{series.name}-{number}"


def _open(request, timeout):
    return urllib.request.urlopen(request, timeout=timeout)


def get(nid: str, opener=_open) -> str | None:
    """The document's text, or None when the number holds none. The FCC answers an unused number with its "404 - The
    page not found" web page, usually under status 200. Raises Unusable on anything else."""
    request = urllib.request.Request(URL.format(notice_id=nid), headers={"User-Agent": USER_AGENT, "Accept": "text/plain"})
    try:
        with opener(request, timeout=TIMEOUT_S) as response:
            status = getattr(response, "status", 200)
            if status != 200:
                raise Unusable(f"HTTP {status}", status)
            body = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise Unusable(f"HTTP {e.code}", e.code) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise Unusable(f"no answer ({type(e).__name__})") from None
    if len(body) > MAX_BYTES:
        raise Unusable(f"{nid} is over {MAX_BYTES} bytes", 200)
    text = body.decode("utf-8", errors="replace").lstrip("\ufeff").replace("\x00", "")
    if "<html" in text[:500].lower():
        if _MISSING_PAGE.search(text[:2000]):
            return None
        raise Unusable("a web page instead of a document", 200)
    if not text.strip():
        raise Unusable(f"{nid} is empty", 200)
    return text


def is_satellite_notice(text: str) -> bool:
    return bool(_LIST_HEADER.search(text[:LIST_HEADER_CHARS]) or FILE_NUMBER.search(text[:TITLE_BLOCK_CHARS]))


def _hours_since(con, sql: str, clock, params=()) -> float | None:
    latest = con.execute(sql, list(params)).fetchone()[0]
    return None if latest is None else (clock() - latest) / 3600.0


def read_progress(con) -> dict:
    """{(series, year or None): {"last_number", "next_number", "caught_up", "read_to_end_at"}} as the last run left it."""
    rows = con.execute("select series, series_year, last_number, next_number, flag_caught_up, read_to_end_at "
                       f"from {SCHEMA}.{PROGRESS}").fetchall()
    return {(s, int(y) if y else None): {"last_number": int(last) if last else None, "next_number": int(nxt), "caught_up": done == "1",
                                         "read_to_end_at": float(end) if end else None} for s, y, last, nxt, done, end in rows}


def refused_recently(ops, clock) -> str | None:
    """Why no request is sent this run after a refusal, or None."""
    hours = _hours_since(ops, "select max(epoch(started_at)) from audit.ingestion_call "
                              f"where source = '{SOURCE}' and http_status in {REFUSALS}", clock)
    return f"refused {hours:.1f} h ago (wait {REFUSED_WAIT_HOURS:g} h)" if hours is not None and hours < REFUSED_WAIT_HOURS else None


def due(before: dict | None, clock) -> bool:
    """A series still catching up is read on by every run, one that has caught up once a day."""
    return not (before and before["caught_up"] and before["read_to_end_at"] is not None
                and clock() - before["read_to_end_at"] < READ_EVERY_HOURS * 3600)


def _keep(con, ctx: RunContext, series: Series, year, number: int, text: str) -> bool:
    nid, wanted = notice_id(series, year, number), is_satellite_notice(text)
    values = [nid, series.name, None if year is None else str(year), str(number), str(int(wanted)), text if wanted else None,
              ctx.loaded_at, ctx.run_id, URL.format(notice_id=nid), None, "1", f"{nid}A1.txt"]
    names = ", ".join(f'"{c}"' for c in NOTICE_COLUMNS + METADATA_COLUMNS)
    con.execute(f"insert into {SCHEMA}.{NOTICE} ({names}) values ({', '.join('?' * len(values))})", values)
    return wanted


class _Reader:
    """Asks for numbers one at a time within the run's budget. ask() returns the text, None (nothing there) or raises."""

    def __init__(self, opener, clock, sleep):
        self.opener, self.clock, self.sleep = opener, clock, sleep
        self.started, self.requests, self.bytes = clock(), 0, 0

    def spent(self) -> bool:
        return self.requests >= MAX_REQUESTS or self.clock() - self.started >= BUDGET_S

    def ask(self, nid: str) -> str | None:
        if self.requests:
            self.sleep(PAUSE_S)
        self.requests += 1
        text = get(nid, self.opener)
        self.bytes += len(text or "")
        return text


def _read_series(con, ctx, reader: _Reader, series: Series, year, before: dict | None, found_counts: dict) -> dict:
    """Read one series on; returns its progress. An Unusable carries the progress made so far as `.progress`."""
    where = "series = ? and coalesce(series_year, '') = ?"
    params = [series.name, "" if year is None else str(year)]
    known = {int(n) for (n,) in con.execute(f"select number from {SCHEMA}.{NOTICE} where {where}", params).fetchall()}
    last = max(known, default=None)
    quiet_hours = _hours_since(con, f"select max(epoch(cast(_loaded_at as timestamptz))) from {SCHEMA}.{NOTICE} where {where}",
                               reader.clock, params)
    ahead = series.ahead * min(MAX_AHEAD_FACTOR, max(1, int((quiet_hours or 0) // 24) - QUIET_DAYS + 1))
    caught_up = bool(before and before["caught_up"])
    if caught_up and last is not None:
        number = max(series.first_number, last - series.ahead)   # documents that came out late, behind the last one
    else:
        number = before["next_number"] if before else series.first_number
    state = {"last_number": last, "next_number": number, "caught_up": False,
             "read_to_end_at": before["read_to_end_at"] if before else None}
    try:
        while number <= (series.first_number - 1 if last is None else last) + ahead:
            if number not in known:
                if reader.spent():
                    return state
                text = reader.ask(notice_id(series, year, number))
                if text is not None:
                    found_counts["satellite_notices" if _keep(con, ctx, series, year, number, text) else "other_documents"] += 1
                    known.add(number)
                    last = max(last or 0, number)
            number += 1
            state.update(last_number=last, next_number=number)
    except Unusable as e:
        e.progress = state
        raise
    # caught up: the next run starts again just behind the last document found, however far ahead this one looked
    return {"last_number": last, "next_number": (last or series.first_number - 1) + 1, "caught_up": True,
            "read_to_end_at": reader.clock()}


def targets(today) -> list[tuple[Series, int | None]]:
    """The series to read. A yearly series is read until the end of the following January, for documents out late."""
    out = []
    for series in SERIES:
        if not series.yearly:
            out.append((series, None))
            continue
        for year in range(FIRST_YEAR, today.year + 1):
            out.append((series, year))
    return out


def closed(series: Series, year, today, before: dict | None) -> bool:
    return bool(series.yearly and before and before["caught_up"] and (today.year, today.month) > (year + 1, 1))


def _record(ops, ctx, t0, status, reader, rows, error, skipped=0):
    audit.record_call(ops, ctx.run_id, source=SOURCE, target_table=f"{SCHEMA}.{NOTICE}", url=URL,
                      started_at=datetime.fromtimestamp(t0, timezone.utc), duration_s=time.time() - t0, http_status=status,
                      bytes=reader.bytes if reader else 0, rows=rows, retries=0, flag_skipped_fresh=skipped, error=error)


def ingest_fcc(con, ops, ctx: RunContext, opener=_open, clock=time.time, sleep=time.sleep) -> dict:
    """Read the FCC's notices on from where the last run stopped, when due. Never raises for an FCC problem."""
    ensure_table(con, SCHEMA, NOTICE, NOTICE_COLUMNS)
    ensure_table(con, SCHEMA, PROGRESS, PROGRESS_COLUMNS)
    t0 = clock()
    today = datetime.fromtimestamp(t0, timezone.utc).date()
    progress = read_progress(con)
    todo = [(series, year) for series, year in targets(today)
            if not closed(series, year, today, progress.get((series.name, year))) and due(progress.get((series.name, year)), clock)]
    reason = refused_recently(ops, clock) or (None if todo else f"read less than {READ_EVERY_HOURS:g} h ago")
    if reason:
        _record(ops, ctx, t0, None, None, None, None, skipped=1)
        return {"stage_status": "skipped", "reason": reason}
    reader = _Reader(opener, clock, sleep)
    counts, problem = {"satellite_notices": 0, "other_documents": 0}, None
    for series, year in todo:
        before = progress.get((series.name, year))
        if reader.spent() or problem:
            progress.setdefault((series.name, year), {"last_number": None, "next_number": series.first_number, "caught_up": False,
                                                      "read_to_end_at": None})
            continue
        try:
            progress[(series.name, year)] = _read_series(con, ctx, reader, series, year, before, counts)
        except Unusable as e:
            problem, progress[(series.name, year)] = e, e.progress
    found = sum(counts.values())
    answered = reader.requests - (1 if problem else 0)
    if answered > 0:
        land_records(con, ctx, SCHEMA, PROGRESS,
                     [{"series": s, "series_year": y, "last_number": p["last_number"], "next_number": p["next_number"],
                       "flag_caught_up": int(p["caught_up"]), "read_to_end_at": p["read_to_end_at"]} for (s, y), p in progress.items()],
                     source_url=URL, source_updated_at=None, source_file="read_progress")
    if found:
        _write_history(con, ctx, SCHEMA, NOTICE)
    _record(ops, ctx, t0, problem.status if problem else 200, reader, found, str(problem) if problem else None)
    out = {**counts, "numbers_asked": reader.requests}
    if problem:
        return {**out, "stage_status": "skipped", "reason": f"stopped: {problem}; kept everything read so far"}
    if not all(p["caught_up"] for p in progress.values()):
        out["reason"] = "catching up: " + ", ".join(
            f"{s}{'' if y is None else f' {y}'} from {p['next_number']}" for (s, y), p in progress.items() if not p["caught_up"])
    return {**out, "stage_status": "ok"}

"""Orbit history for 1 Jan to mid-Nov 2026 from Space-Track's element sets as kept by the IAU CPS SatHub's SatChecker
(D-096). Run by hand, once; never by the scheduled pipeline, never against Space-Track or CelesTrak, never writing
to S3.

The store's Space-Track history (D-087) ends with the 2025 yearly file and restarts with the pipeline's own GP copies
on 16 Nov 2026 (orbit_seed.py). D-095 filled the gap from SatTrack's saved CelesTrak snapshots (payloads only, about
one set a day per object Jan to Mar, one every 3 to 4 days after). SatChecker (https://satchecker.cps.iau.org, run by
the IAU Centre for the Protection of the Dark and Quiet Sky from Satellite Constellation Interference, hosted at NSF
NOIRLab) polls Space-Track and CelesTrak and keeps every set it collects with its source label. The owner approved
(14 Dec 2026, D-096) its Space-Track-labelled sets as a recorded exception for analyst views only: "Approve now,
credit them".

Two steps, each its own subcommand:

  fetch  For every object in scope (orbit_backfill.load_scope on the 27 Nov 2026 landing; analyst objects 80000-89999
         out), one GET of /tools/get-tle-data/?id=<NORAD>&id_type=catalog&start_date_jd=..&end_date_jd=.. for the
         whole window (SatChecker filters on EPOCH, start and end inclusive, with no result cap or paging: its
         orbital_data_lookup_mixin._lookup_all_for_date_range_by_satellite_number, read 14 Dec 2026). At most one
         request starts per second (RATE_PER_SECOND) across at most WORKERS requests in flight; SatChecker's own limit
         is "100 per second, 2000 per minute" per client (tools_routes.py). 429/5xx, timeouts, connection errors and
         a 200 that is not the documented JSON are retried after BACKOFF_SECONDS (bounded); an object that still
         fails stops the run, which reports and exits non-zero. Each response body is saved untouched as
         RAW/responses/<NORAD>.json (through a .tmp name) and then logged with its SHA-256 in RAW/fetch_log.jsonl;
         a rerun skips every object whose log line and file (same SHA-256) exist, so nothing is fetched twice. The
         window and endpoint are pinned in RAW/fetch_params.json: a rerun with others refuses.

  build  Reads only the saved responses (untrusted data: parsed as JSON and TLE text, nothing else). Every in-scope
         object must be logged and its file's SHA-256 must match, or the build refuses (fail closed). Per record:
         keep data_source 'spacetrack' only ('celestrak' and 'generated', SatChecker's own fits, are counted and
         dropped); the lines parsed by tle_format.parse_pair, the backfill's checked parser (layout, line numbers,
         checksums, catalogue number on both lines, every field; padded layout rejected), with PERIOD,
         SEMIMAJOR_AXIS, APOAPSIS and PERIAPSIS from the same Space-Track FAQ formulas and constants; the lines'
         catalogue number and the record's satellite_id must equal the object asked for, and the lines' epoch must
         match the record's epoch to the second. Window: EPOCH on or after 1 Jan 2026 and before that object's first
         EPOCH (on or after 1 Jan 2026) in the Space-Track store files given (--spacetrack-store: the raw-copy seed
         and the capture), or for an object with none there, before the earliest of those runs' start. So no object
         has two Space-Track-derived sources at once. De-duplication on (NORAD_CAT_ID, EPOCH), the store's grain: the
         earliest date_collected wins (then the lines' text, for a stable order); later texts of the same set are
         counted, by field, as in D-095.

SatChecker keeps sets with an EPOCH from 13 Jul 2026 (ORBITAL_ELEMENTS_CUTOFF in its orbital_data_utils.py) as OMM
values and returns them as TLE lines written by the sgp4 library's exporter.export_tle (tools_service._tle_lines),
not as the text Space-Track sent. Those rows carry flag_tle_rendered_from_omm true; their values are Space-Track's,
printed at TLE precision.

Output (OUT mirrors S3 orbit_history/; a prefix of its own, never spacetrack_gp_history/, spacetrack_gp/ or
celestrak_snapshots/):
    OUT/satchecker_spacetrack/year=YYYY/month=MM/<run_id>.parquet        YYYY/MM = the element set's EPOCH month
Columns: STORE_COLUMNS (GP_ID and CREATION_DATE NULL; _run_id = the run id; flag_from_gp_history and
flag_without_checksum false), then `source` ('satchecker_spacetrack'), `date_collected` (SatChecker's collection time,
UTC) and `flag_tle_rendered_from_omm`. Sorted by NORAD_CAT_ID, EPOCH. The report is OUT/_reports/<run_id>.json.

Reader precedence (D-096; the CelesTrak files are not rewritten): see PRECEDENCE_RULE and reader_union_sql().
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import queue
import re
import shutil
import statistics
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import tle_format as tle
from .orbit_backfill import ANALYST_OBJECT_RANGE, OUT_OF_SCOPE_ANALYST, REPORTS_SUBDIR, SCOPE_RULE, _q, _write_json, \
    load_scope, scope_hash
from .orbit_history import KEPT_FIELDS, STORE_COLUMNS
from .orbit_seed import MEMORY_LIMIT, THREADS, duck, write_checked

BASE_URL = "https://satchecker.cps.iau.org"
ENDPOINT = "/tools/get-tle-data/"
# Window asked of SatChecker: 1 Jan 2026 00:00 UTC to 17 Nov 2026 00:00 UTC (EPOCH, inclusive), just past the start of
# the store's first Space-Track run (16 Nov 2026 23:46:48 UTC); the per-object rule trims it.
WINDOW_START = datetime(2026, 1, 1)
WINDOW_END = datetime(2026, 11, 17)
JD_UNIX_EPOCH = 2440587.5
RATE_PER_SECOND = 1.0
WORKERS = 3
BACKOFF_SECONDS = (5, 15, 60, 180, 600)
RETRY_STATUSES = {429, 500, 502, 503, 504}
TIMEOUT = (15, 180)
USER_AGENT = "orbit-history-backfill/1.0 (python-requests; one request a second)"

SUBDIR = "satchecker_spacetrack"
SOURCE = "satchecker_spacetrack"
KEEP_LABEL = "spacetrack"
OMM_CUTOFF = datetime(2026, 7, 13)       # SatChecker's ORBITAL_ELEMENTS_CUTOFF (UTC)
RESPONSES = "responses"
FETCH_LOG = "fetch_log.jsonl"
FETCH_PARAMS = "fetch_params.json"
FETCH_SESSIONS = "fetch_sessions.jsonl"
RUN_ID_RE = re.compile(r"^backfill-satchecker_spacetrack-\d{4}-\d{2}-\d{2}$")
STORE_RUN_RE = re.compile(r"^run_(\d{4}-\d{2}-\d{2}T\d{6}Z)$")
EXTRA_COLUMNS = [("source", "VARCHAR"), ("date_collected", "TIMESTAMP"), ("flag_tle_rendered_from_omm", "BOOLEAN")]
COLUMNS = STORE_COLUMNS + [n for n, _ in EXTRA_COLUMNS]

R_NOT_JSON = "response_not_documented_json"
R_LABEL_DROPPED = "data_source_not_spacetrack"
R_MISSING_LINES = "missing_tle_lines"
R_SATID_DIFFERS = "satellite_id_differs_from_request"
R_CATNUM_DIFFERS = "line_catalogue_number_differs_from_request"
R_EPOCH_DIFFERS = "line_epoch_differs_from_record_epoch"
R_BAD_COLLECTED = "date_collected_unparseable"
OUT_BEFORE_WINDOW = "epoch_before_window"
OUT_AFTER_SPACETRACK = "epoch_at_or_after_spacetrack_coverage"

_TYPES = dict(KEPT_FIELDS)
PARSED_FIELDS = [n for n, _ in KEPT_FIELDS if n not in ("GP_ID", "CREATION_DATE")]
VALUE_FIELDS = [n for n in PARSED_FIELDS if n not in ("NORAD_CAT_ID", "EPOCH")]
LAST_DIGIT = {"ECCENTRICITY": 1e-7, "INCLINATION": 1e-4, "RA_OF_ASC_NODE": 1e-4, "ARG_OF_PERICENTER": 1e-4,
              "MEAN_ANOMALY": 1e-4, "MEAN_MOTION": 1e-8}

PRECEDENCE_RULE = (
    "Per object, the first source in this order that holds a row for an epoch range wins: (1) "
    "spacetrack_gp_history/ (Space-Track's yearly files; once a 2026 file is loaded, every satchecker_spacetrack and "
    "celestrak_snapshot row with a 2026 EPOCH is dropped); (2) spacetrack_gp/ (the capture and the raw-copy seed: "
    "both fills already end before each object's first row there); (3) satchecker_spacetrack/; (4) "
    "celestrak_snapshots/. Between (3) and (4): a celestrak_snapshot row is dropped when its object has "
    "satchecker_spacetrack rows and its EPOCH lies between that object's first and last satchecker_spacetrack EPOCH, "
    "inclusive. CelesTrak rows before an object's first or after its last SatChecker row are kept, so an object "
    "switches source at most twice and never has two sources for the same stretch of time.")


def jd(dt: datetime) -> float:
    """Julian date of a naive UTC datetime."""
    return JD_UNIX_EPOCH + (dt - datetime(1970, 1, 1)).total_seconds() / 86400.0


def request_params(norad: int) -> dict:
    return {"id": str(norad), "id_type": "catalog", "start_date_jd": f"{jd(WINDOW_START):.1f}",
            "end_date_jd": f"{jd(WINDOW_END):.1f}"}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def scope_objects(scope_path: Path) -> list[int]:
    return sorted(i for i in load_scope(scope_path) if i not in ANALYST_OBJECT_RANGE)


def validate_body(body: bytes) -> dict | None:
    """The documented response: a JSON object with a `data` list whose length is `count`. None otherwise."""
    try:
        doc = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(doc, dict) or not isinstance(doc.get("data"), list) or doc.get("count") != len(doc["data"]):
        return None
    return doc


# ------------------------------------------------------------------------------------------------------------- fetch

def read_log(raw: Path) -> dict[int, dict]:
    """The last log line of each object (a later line replaces an earlier one)."""
    done = {}
    path = raw / FETCH_LOG
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                done[int(rec["norad"])] = rec
    return done


def completed(raw: Path, log: dict[int, dict]) -> set[int]:
    """Objects whose response file exists with the logged SHA-256 (checked on size, then hash, at build)."""
    out = set()
    for n, rec in log.items():
        p = raw / RESPONSES / f"{n}.json"
        if p.exists() and p.stat().st_size == rec["bytes"]:
            out.add(n)
    return out


class Throttle:
    """At most `rate` request starts per second across threads."""

    def __init__(self, rate: float, clock=time.monotonic, sleep=time.sleep):
        self.gap, self.clock, self.sleep = 1.0 / rate, clock, sleep
        self.lock = threading.Lock()
        self.next = 0.0

    def wait(self) -> None:
        with self.lock:
            now = self.clock()
            if now < self.next:
                self.sleep(self.next - now)
                now = self.next
            self.next = now + self.gap


class FetchStopped(RuntimeError):
    pass


def _default_get():
    import requests

    local = threading.local()

    def get(url: str, params: dict):
        s = getattr(local, "s", None)
        if s is None:
            s = local.s = requests.Session()
            s.headers["User-Agent"] = USER_AGENT
        r = s.get(url, params=params, timeout=TIMEOUT)
        return r.status_code, r.content, r.headers.get("Retry-After")

    return get


def fetch(scope_path: Path, raw: Path, *, get=None, throttle: Throttle | None = None, sleep=time.sleep,
          workers: int = WORKERS, backoff=BACKOFF_SECONDS, limit: int | None = None, order: list[int] | None = None,
          log=print) -> dict:
    """Fetch every in-scope object not yet saved, in NORAD order, or with the in-scope objects of `order` first (in
    that order) and the rest in NORAD order. Returns the session's stats; raises FetchStopped on persistent errors
    (the stats are still appended to fetch_sessions.jsonl)."""
    raw = raw.resolve()
    (raw / RESPONSES).mkdir(parents=True, exist_ok=True)
    params_doc = {"base_url": BASE_URL, "endpoint": ENDPOINT, "window_start_utc": WINDOW_START.isoformat(),
                  "window_end_utc": WINDOW_END.isoformat(), "start_date_jd": request_params(0)["start_date_jd"],
                  "end_date_jd": request_params(0)["end_date_jd"], "id_type": "catalog"}
    pp = raw / FETCH_PARAMS
    if pp.exists():
        old = json.loads(pp.read_text(encoding="utf-8"))
        if {k: old.get(k) for k in params_doc} != params_doc:
            raise ValueError(f"{pp} pins other request parameters; use a new raw folder")
    else:
        _write_json(pp, params_doc | {"created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    objects = scope_objects(scope_path)
    done = completed(raw, read_log(raw))
    if order:
        in_scope = set(objects)
        first = list(dict.fromkeys(n for n in order if n in in_scope))
        chosen = set(first)
        objects = first + [n for n in objects if n not in chosen]
    todo = [n for n in objects if n not in done]
    if limit is not None:
        todo = todo[:limit]
    log(f"{len(objects):,} objects in scope, {len(done & set(objects)):,} already saved, {len(todo):,} to fetch")
    get = get or _default_get()
    throttle = throttle or Throttle(RATE_PER_SECOND)
    url = BASE_URL + ENDPOINT
    stats = {"started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "objects_to_fetch": len(todo),
             "calls": 0, "objects_saved": 0, "objects_with_records": 0, "records": 0, "retries": 0,
             "retries_by_cause": Counter(), "failed_objects": [], "stopped": None, "bytes": 0}
    lock = threading.Lock()
    stop = threading.Event()
    q: queue.Queue = queue.Queue()
    for n in todo:
        q.put(n)
    t0 = time.monotonic()

    def one(n: int) -> None:
        attempts = 0
        while True:
            if stop.is_set():
                return
            throttle.wait()
            attempts += 1
            cause = None
            retry_after = None
            try:
                status, body, retry_after = get(url, request_params(n))
            except Exception as e:  # network errors: retried like a 5xx
                status, body, cause = None, b"", type(e).__name__
            with lock:
                stats["calls"] += 1
            doc = None
            if status == 200:
                doc = validate_body(body)
                if doc is None:
                    cause = "200_not_documented_json"
            elif status is not None:
                cause = f"http_{status}"
            if doc is not None:
                break
            retryable = status is None or status in RETRY_STATUSES or cause == "200_not_documented_json"
            if not retryable or attempts > len(backoff):
                with lock:
                    stats["failed_objects"].append({"norad": n, "cause": cause, "attempts": attempts})
                stop.set()
                return
            wait = backoff[attempts - 1]
            if retry_after and str(retry_after).isdigit():
                wait = max(wait, min(int(retry_after), 900))
            with lock:
                stats["retries"] += 1
                stats["retries_by_cause"][cause] += 1
            log(f"NORAD {n}: {cause}, retry {attempts} in {wait}s")
            sleep(wait)
        path = raw / RESPONSES / f"{n}.json"
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(body)
        os.replace(tmp, path)
        rec = {"norad": n, "file": f"{RESPONSES}/{n}.json", "sha256": sha256_bytes(body), "bytes": len(body),
               "count": doc["count"], "attempts": attempts,
               "fetched_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "api_version": doc.get("version")}
        with lock:
            with open(raw / FETCH_LOG, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, sort_keys=True) + "\n")
            stats["objects_saved"] += 1
            stats["records"] += doc["count"]
            stats["objects_with_records"] += doc["count"] > 0
            stats["bytes"] += len(body)
            k = stats["objects_saved"]
        if k % 250 == 0:
            el = time.monotonic() - t0
            log(f"{k:,}/{len(todo):,} saved, {stats['calls']:,} calls, {stats['retries']} retries, "
                f"{el / 3600:.2f} h, ETA {(len(todo) - k) * el / k / 3600:.1f} h")

    def worker() -> None:
        while not stop.is_set():
            try:
                n = q.get_nowait()
            except queue.Empty:
                return
            one(n)

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(max(1, workers))]
    for t in threads:
        t.start()
    try:
        for t in threads:
            while t.is_alive():
                t.join(1.0)
    except KeyboardInterrupt:
        stop.set()
        stats["stopped"] = "interrupted"
        for t in threads:
            t.join()
    if stats["failed_objects"]:
        stats["stopped"] = "errors persisted after the bounded retries"
    stats["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    stats["elapsed_seconds"] = round(time.monotonic() - t0, 1)
    stats["retries_by_cause"] = dict(stats["retries_by_cause"])
    stats["rate_per_second"], stats["workers"] = 1.0 / throttle.gap, workers
    with open(raw / FETCH_SESSIONS, "a", encoding="utf-8") as f:
        f.write(json.dumps(stats, sort_keys=True) + "\n")
    log(json.dumps(stats, indent=2))
    if stats["stopped"]:
        raise FetchStopped(stats["stopped"])
    return stats


# ------------------------------------------------------------------------------------------------------------- build

def spacetrack_cutoffs(con, files: list[Path], since: datetime) -> tuple[dict[int, datetime], datetime, dict]:
    """Each object's first EPOCH on or after `since` in the Space-Track store files, and the start of the earliest
    capture or seed run among them (runs named run_YYYY-MM-DDTHHMMSSZ; other run ids, e.g. a yearly file's, give no
    start)."""
    if not files:
        raise ValueError("give the Space-Track store files (--spacetrack-store): the window ends where they begin")
    rel = "read_parquet([" + ", ".join(f"'{p.as_posix()}'" for p in files) + "], hive_partitioning = false)"
    firsts = {r[0]: r[1] for r in con.execute(
        f"select \"NORAD_CAT_ID\", min(\"EPOCH\") from {rel} where \"EPOCH\" >= ? group by 1", [since]).fetchall()}
    runs = [r[0] for r in con.execute(f"select distinct _run_id from {rel}").fetchall()]
    starts = [datetime.strptime(m.group(1), "%Y-%m-%dT%H%M%SZ") for m in (STORE_RUN_RE.match(r or "") for r in runs)
              if m]
    if not starts:
        raise ValueError("no capture or seed run (run_YYYY-MM-DDTHHMMSSZ) among the Space-Track store files")
    earliest = min(starts)
    info = {"files": len(files), "objects": len(firsts), "runs": len(runs),
            "earliest_run_start_utc": earliest.isoformat(),
            "earliest_epoch": str(min(firsts.values())) if firsts else None}
    return firsts, earliest, info


def _utc(text: str) -> datetime | None:
    """'2026-01-01 08:30:13 UTC' -> naive UTC datetime."""
    try:
        return datetime.strptime(text.strip(), "%Y-%m-%d %H:%M:%S UTC")
    except (AttributeError, ValueError):
        return None


def parse_object(norad: int, doc: dict, cutoff: datetime, counts: dict) -> list[tuple]:
    """The kept (element set, date_collected, lines text) of one object's response, de-duplicated on EPOCH; every
    record counted once in `counts` (labels, rejections, window, duplicates, variant differences)."""
    first_by_text: dict[tuple, tuple] = {}
    for rec in doc["data"]:
        label = rec.get("data_source") if isinstance(rec, dict) else None
        counts["labels"][str(label)] += 1
        if label != KEEP_LABEL:
            counts["dropped_label"][str(label)] += 1
            continue
        l1, l2 = rec.get("tle_line1"), rec.get("tle_line2")
        if not isinstance(l1, str) or not isinstance(l2, str) or not l1.strip() or not l2.strip():
            counts["rejected"][R_MISSING_LINES] += 1
            continue
        try:
            a, b = tle.clean_line(l1.encode("ascii")), tle.clean_line(l2.encode("ascii"))
        except UnicodeEncodeError:
            counts["rejected"][tle.R_FIELD] += 1
            continue
        es, why = tle.parse_pair(a, b, accept_padded=False)
        if es is None:
            counts["rejected"][why] += 1
            continue
        if rec.get("satellite_id") != norad:
            counts["rejected"][R_SATID_DIFFERS] += 1
            continue
        if es.NORAD_CAT_ID != norad:
            counts["rejected"][R_CATNUM_DIFFERS] += 1
            continue
        rec_epoch = _utc(rec.get("epoch"))
        if rec_epoch is None or abs((es.EPOCH - rec_epoch).total_seconds()) >= 1.0:
            counts["rejected"][R_EPOCH_DIFFERS] += 1
            continue
        collected = _utc(rec.get("date_collected"))
        if collected is None:
            counts["rejected"][R_BAD_COLLECTED] += 1
            continue
        counts["parsed"] += 1
        counts["collected_days"][collected.date()] += 1
        if es.EPOCH < WINDOW_START:
            counts["out_of_window"][OUT_BEFORE_WINDOW] += 1
            continue
        if es.EPOCH >= cutoff:
            counts["out_of_window"][OUT_AFTER_SPACETRACK] += 1
            continue
        counts["in_window"] += 1
        text = (a + b"\n" + b).decode("ascii")
        key = (es.EPOCH, text)
        old = first_by_text.get(key)
        if old is not None:
            counts["dup_same_text"] += 1
            if collected < old[1]:
                first_by_text[key] = (es, collected, text)
            continue
        first_by_text[key] = (es, collected, text)
    by_epoch: dict[datetime, tuple] = {}
    for es, collected, text in sorted(first_by_text.values(), key=lambda v: (v[1], v[2])):
        first = by_epoch.get(es.EPOCH)
        if first is None:
            by_epoch[es.EPOCH] = (es, collected, text)
            continue
        counts["dup_same_epoch_other_text"] += 1
        differs = False
        for k in VALUE_FIELDS:
            x, y = getattr(first[0], k), getattr(es, k)
            if x != y:
                differs = True
                d = counts["field_diffs"].setdefault(k, [0, 0.0])
                d[0] += 1
                if x is not None and y is not None:
                    d[1] = max(d[1], abs(float(x) - float(y)))
        counts["variant_identical_values"] += not differs
        counts["variant_beyond_last_digit"] += any(
            abs(getattr(first[0], k) - getattr(es, k)) > 1.5 * u for k, u in LAST_DIGIT.items())
    return [by_epoch[e] for e in sorted(by_epoch)]


def _new_counts() -> dict:
    return {"labels": Counter(), "dropped_label": Counter(), "rejected": Counter(), "out_of_window": Counter(),
            "parsed": 0, "in_window": 0, "dup_same_text": 0, "dup_same_epoch_other_text": 0,
            "variant_identical_values": 0, "variant_beyond_last_digit": 0, "field_diffs": {}, "collected_days": Counter()}


def reader_union_sql(satchecker: str, celestrak: str) -> str:
    """SQL a reader uses to combine the two 2026 fills (relations with the store columns, `source` among them) under
    PRECEDENCE_RULE's step (3) over (4). Both relations' columns must match; no Space-Track yearly 2026 file loaded."""
    return (
        f"with sc as (select * from {satchecker}), ct as (select * from {celestrak}), "
        "span as (select \"NORAD_CAT_ID\", min(\"EPOCH\") as first_epoch, max(\"EPOCH\") as last_epoch from sc "
        "group by 1) "
        "select * from sc union all by name "
        "select ct.* from ct left join span on ct.\"NORAD_CAT_ID\" = span.\"NORAD_CAT_ID\" "
        "where span.\"NORAD_CAT_ID\" is null or ct.\"EPOCH\" < span.first_epoch or ct.\"EPOCH\" > span.last_epoch")


def _missing_days(collected: Counter) -> list[str]:
    """Days from WINDOW_START to the earliest run's start (16 Nov) on which SatChecker collected no Space-Track set
    for any object in scope: its outages."""
    out, d = [], WINDOW_START.date()
    while d < datetime(2026, 11, 17).date():
        if not collected.get(d):
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def _files_rel(files: list[Path]) -> str:
    return "read_parquet([" + ", ".join(f"'{p.as_posix()}'" for p in files) + "], hive_partitioning = false)"


def _r(x):
    return None if x is None else round(float(x), 2)


def build(raw: Path, scope_path: Path, spacetrack_store: list[Path], out: Path, run_id: str, *,
          celestrak_files: list[Path] | None = None, work_dir: Path | None = None, log=print) -> dict:
    if not RUN_ID_RE.match(run_id):
        raise ValueError(f"run id must look like backfill-satchecker_spacetrack-YYYY-MM-DD, got {run_id!r}")
    raw, out = raw.resolve(), out.resolve()
    report_path = out / REPORTS_SUBDIR / f"{run_id}.json"
    if report_path.exists():
        raise FileExistsError(f"{report_path} exists: {run_id} has finished, and store files are written once")
    if (out / SUBDIR).exists() and any((out / SUBDIR).rglob(f"{run_id}.parquet")):
        raise FileExistsError(f"{out / SUBDIR} already holds files of {run_id}: store files are written once")
    scope_all = load_scope(scope_path)
    objects = sorted(i for i in scope_all if i not in ANALYST_OBJECT_RANGE)
    scope_info = {"mode": "objects in orbit today", "from": scope_path.name, "objects": len(scope_all),
                  "sha256_of_sorted_ids": scope_hash(scope_all),
                  "analyst_objects_in_landing": len(scope_all) - len(objects), "rule": SCOPE_RULE}
    fetch_log = read_log(raw)
    missing = [n for n in objects if n not in fetch_log]
    if missing:
        raise RuntimeError(f"{len(missing)} in-scope objects have no saved response (first: {missing[:5]}); "
                           "finish the fetch first")
    params = json.loads((raw / FETCH_PARAMS).read_text(encoding="utf-8"))
    sessions = [json.loads(x) for x in (raw / FETCH_SESSIONS).read_text(encoding="utf-8").splitlines() if x.strip()] \
        if (raw / FETCH_SESSIONS).exists() else []
    con = duck()
    work = (work_dir or out.parent / f"_work_{run_id}").resolve()
    try:
        firsts, earliest_run, store_info = spacetrack_cutoffs(con, spacetrack_store, WINDOW_START)
        if work.exists():
            shutil.rmtree(work)
        work.mkdir(parents=True)
        counts = _new_counts()
        writers, handles = {}, {}
        objects_with_records = objects_with_spacetrack = 0
        not_json = []
        for i, n in enumerate(objects, 1):
            rec = fetch_log[n]
            body = (raw / rec["file"]).read_bytes()
            if sha256_bytes(body) != rec["sha256"]:
                raise RuntimeError(f"{rec['file']}: SHA-256 differs from the fetch log")
            doc = validate_body(body)
            if doc is None:
                not_json.append(n)
                continue
            objects_with_records += doc["count"] > 0
            objects_with_spacetrack += any(isinstance(r, dict) and r.get("data_source") == KEEP_LABEL
                                           for r in doc["data"])
            for es, collected, _text in parse_object(n, doc, firsts.get(n, earliest_run), counts):
                ym = (es.EPOCH.year, es.EPOCH.month)
                w = writers.get(ym)
                if w is None:
                    handles[ym] = open(work / f"{ym[0]:04d}-{ym[1]:02d}.csv", "w", newline="", encoding="ascii")
                    w = writers[ym] = csv.writer(handles[ym])
                    w.writerow(PARSED_FIELDS + ["date_collected"])
                row = [getattr(es, k) for k in PARSED_FIELDS]
                row[PARSED_FIELDS.index("EPOCH")] = es.EPOCH.isoformat(sep=" ", timespec="microseconds")
                w.writerow(row + [collected.isoformat(sep=" ")])
            if i % 5000 == 0:
                log(f"{i:,}/{len(objects):,} objects parsed")
        for h in handles.values():
            h.close()
        if not_json:
            raise RuntimeError(f"{len(not_json)} saved responses are not the documented JSON: {not_json[:5]}")

        columns = {n: _TYPES[n] for n in PARSED_FIELDS} | {"date_collected": "TIMESTAMP"}
        spec = "{" + ", ".join(f"'{k}': '{v}'" for k, v in columns.items()) + "}"
        select = []
        for name in COLUMNS:
            if name in ("GP_ID", "CREATION_DATE"):
                select.append(f"cast(null as {_TYPES[name]}) as {_q(name)}")
            elif name == "_run_id":
                select.append(f"cast('{run_id}' as varchar) as _run_id")
            elif name in ("flag_from_gp_history", "flag_without_checksum"):
                select.append(f"false as {name}")
            elif name == "source":
                select.append(f"cast('{SOURCE}' as varchar) as source")
            elif name == "date_collected":
                select.append("date_collected")
            elif name == "flag_tle_rendered_from_omm":
                select.append(f"(\"EPOCH\" >= timestamp '{OMM_CUTOFF.isoformat(sep=' ')}') as flag_tle_rendered_from_omm")
            else:
                select.append(f"cast({_q(name)} as {_TYPES[name]}) as {_q(name)}")
        select_sql = ", ".join(select)
        files = []
        for (y, m) in sorted(writers):
            src = f"read_csv('{(work / f'{y:04d}-{m:02d}.csv').as_posix()}', header = true, columns = {spec}, " \
                  "auto_detect = false)"
            expected = con.execute(f"select count(*) from {src}").fetchone()[0]
            path = out / SUBDIR / f"year={y:04d}" / f"month={m:02d}" / f"{run_id}.parquet"
            path.parent.mkdir(parents=True, exist_ok=True)
            info = write_checked(con, f"select {select_sql} from {src} order by \"NORAD_CAT_ID\", \"EPOCH\"", path,
                                 expected, "(\"NORAD_CAT_ID\", \"EPOCH\")")
            files.append({"file": path.relative_to(out).as_posix(), "year": y, "month": m} | info)
        rows_total = sum(f["rows"] for f in files)
        if rows_total != counts["in_window"] - counts["dup_same_text"] - counts["dup_same_epoch_other_text"]:
            raise RuntimeError("row counts do not add up")
        written = [out / f["file"] for f in files]
        stats = _store_stats(con, written, scope_path, celestrak_files or []) if written else {}
    finally:
        con.close()
        shutil.rmtree(work, ignore_errors=True)

    calls = sum(s.get("calls", 0) for s in sessions)
    report = {
        "run_id": run_id,
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": {"service": "IAU CPS SatHub SatChecker", "request": params,
                   "api_versions": dict(Counter(str(r.get("api_version")) for r in fetch_log.values())),
                   "label_kept": KEEP_LABEL, "omm_cutoff_utc": OMM_CUTOFF.isoformat(),
                   "credit": "2026 element sets: USSPACECOM via Space-Track.org, retrieved through the IAU CPS "
                             "SatHub SatChecker"},
        "fetch": {"sessions": len(sessions), "calls": calls, "retries": sum(s.get("retries", 0) for s in sessions),
                  "retries_by_cause": dict(sum((Counter(s.get("retries_by_cause", {})) for s in sessions),
                                               Counter())),
                  "failed_objects": [f for s in sessions for f in s.get("failed_objects", [])],
                  "elapsed_hours": round(sum(s.get("elapsed_seconds", 0) for s in sessions) / 3600, 2),
                  "rate_per_second": RATE_PER_SECOND, "workers": WORKERS,
                  "first_started_utc": sessions[0]["started_utc"] if sessions else None,
                  "last_finished_utc": sessions[-1].get("finished_utc") if sessions else None,
                  "objects_logged": len(fetch_log), "bytes_saved": sum(r["bytes"] for r in fetch_log.values())},
        "scope": scope_info,
        "window": {"from": WINDOW_START.isoformat(), "asked_to": WINDOW_END.isoformat(),
                   "to": "each object's first EPOCH in the Space-Track store files; objects without one: the "
                         "earliest run's start", "spacetrack_store": store_info},
        "parser": {"module": "sattrack_ingest.tle_format.parse_pair", "accept_padded": False,
                   "derived_field_constants": {"mu_km3_s2": tle.MU_EARTH_KM3_S2,
                                               "earth_radius_km": tle.EARTH_RADIUS_KM}},
        "objects_fetched": len(objects),
        "objects_with_records": objects_with_records,
        "objects_with_spacetrack_records": objects_with_spacetrack,
        "records_by_source_label": dict(sorted(counts["labels"].items())),
        "records_dropped_by_label": dict(sorted(counts["dropped_label"].items())),
        "rejected_by_reason": dict(sorted(counts["rejected"].items())),
        "spacetrack_sets_parsed": counts["parsed"],
        "out_of_window_by_reason": dict(sorted(counts["out_of_window"].items())),
        "sets_in_window": counts["in_window"],
        "duplicates_removed_same_lines": counts["dup_same_text"],
        "duplicates_removed_same_epoch_other_text": counts["dup_same_epoch_other_text"],
        "same_epoch_other_text_identical_values": counts["variant_identical_values"],
        "same_epoch_other_text_beyond_last_digit": counts["variant_beyond_last_digit"],
        "same_epoch_other_text_field_differences": {k: {"later_texts_differing": n, "max_abs_diff": d}
                                                    for k, (n, d) in sorted(counts["field_diffs"].items())},
        "days_without_any_spacetrack_collection": _missing_days(counts["collected_days"]),
        "rows_written": rows_total,
        "rows_by_month": {f"{f['year']:04d}-{f['month']:02d}": f["rows"] for f in files},
        "files": len(files),
        "store_files": files,
        "store_bytes": sum(f["bytes"] for f in files),
        "precedence_rule": PRECEDENCE_RULE,
        "duckdb": {"memory_limit": MEMORY_LIMIT, "threads": THREADS},
    } | stats
    report["objects_in_scope_excluding_analyst"] = len(objects)
    if objects:
        report["objects_coverage_share"] = round(stats.get("objects", 0) / len(objects), 4)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(report_path, report)
    return report


def _store_stats(con, files: list[Path], scope_path: Path, celestrak_files: list[Path]) -> dict:
    """Coverage, density and the overlap with D-095's CelesTrak rows, from the written files."""
    rel = _files_rel(files)
    con.execute(f"create or replace temp view sc as select \"NORAD_CAT_ID\", \"EPOCH\", flag_tle_rendered_from_omm "
                f"from {rel}")
    objects = con.execute("select count(distinct \"NORAD_CAT_ID\") from sc").fetchone()[0]
    lo, hi = con.execute("select min(\"EPOCH\"), max(\"EPOCH\") from sc").fetchone()
    by_month = {f"{y:04d}-{m:02d}": c for y, m, c in con.execute(
        "select year(\"EPOCH\"), month(\"EPOCH\"), count(distinct \"NORAD_CAT_ID\") from sc group by 1, 2 "
        "order by 1, 2").fetchall()}
    rendered = con.execute("select count(*) filter (where flag_tle_rendered_from_omm) from sc").fetchone()[0]
    density = {}
    for band, cond in (("jan_mar", "month(\"EPOCH\") <= 3"), ("apr_nov", "month(\"EPOCH\") >= 4"), ("all", "true")):
        r = con.execute(
            "with g as (select \"NORAD_CAT_ID\" n, \"EPOCH\", epoch(\"EPOCH\" - lag(\"EPOCH\") over "
            "(partition by \"NORAD_CAT_ID\" order by \"EPOCH\")) / 3600.0 h from sc), "
            f"o as (select n, median(h) mh from g where h is not null and {cond} group by n) "
            "select count(*), quantile_cont(mh, 0.25), median(mh), quantile_cont(mh, 0.75) from o").fetchone()
        d = con.execute(
            f"with od as (select \"NORAD_CAT_ID\" n, cast(\"EPOCH\" as date) d, count(*) c from sc where {cond} "
            "group by 1, 2) select count(*), avg(c), median(c), quantile_cont(c, 0.1), quantile_cont(c, 0.9) "
            "from od").fetchone()
        density[band] = {"objects": r[0], "spacing_p25_hours": _r(r[1]), "spacing_median_hours": _r(r[2]),
                         "spacing_p75_hours": _r(r[3]), "object_days_with_sets": d[0],
                         "sets_per_object_day_mean": _r(d[1]), "sets_per_object_day_median": _r(d[2]),
                         "sets_per_object_day_p10": _r(d[3]), "sets_per_object_day_p90": _r(d[4])}
    gaps = con.execute(
        "with g as (select \"NORAD_CAT_ID\" n, epoch(\"EPOCH\" - lag(\"EPOCH\") over (partition by \"NORAD_CAT_ID\" "
        "order by \"EPOCH\")) / 86400.0 gap_days from sc), o as (select n, max(gap_days) mx from g group by n) "
        "select count(*) filter (where mx > 7), count(*) filter (where mx > 30), quantile_cont(mx, 0.5), "
        "quantile_cont(mx, 0.95) from o").fetchone()
    out = {"objects": objects, "epoch_min": str(lo), "epoch_max": str(hi), "objects_by_month": by_month,
           "rows_tle_rendered_from_omm": rendered, "per_object_density": density,
           "per_object_longest_gap": {"objects_over_7_days": gaps[0], "objects_over_30_days": gaps[1],
                                      "median_days": _r(gaps[2]), "p95_days": _r(gaps[3])}}
    try:
        import duckdb

        sc_ids = {r[0] for r in con.execute("select distinct \"NORAD_CAT_ID\" from sc").fetchall()}
        land = duckdb.connect(str(scope_path), read_only=True) if scope_path.suffix != ".parquet" else None
        if land is not None:
            types = land.execute("select try_cast(\"NORAD_CAT_ID\" as integer), any_value(\"OBJECT_TYPE\") from "
                                 "raw_spacetrack.gp where nullif(trim(cast(\"DECAY_DATE\" as varchar)), '') is null "
                                 "group by 1").fetchall()
            land.close()
            by_type: dict[str, list[int]] = {}
            for n, t in types:
                if n is None or n in ANALYST_OBJECT_RANGE:
                    continue
                v = by_type.setdefault(str(t), [0, 0])
                v[0] += 1
                v[1] += n in sc_ids
            out["objects_by_type"] = {t: {"in_scope": a, "covered": b} for t, (a, b) in sorted(by_type.items())}
    except Exception as e:  # the breakdown is informational; the landing may lack OBJECT_TYPE
        out["objects_by_type_error"] = type(e).__name__
    if celestrak_files:
        crel = _files_rel(celestrak_files)
        con.execute(f"create or replace temp view ct as select \"NORAD_CAT_ID\", \"EPOCH\" from {crel}")
        r = con.execute(
            "with a as (select distinct \"NORAD_CAT_ID\" n from sc), b as (select distinct \"NORAD_CAT_ID\" n from ct) "
            "select (select count(*) from a join b using (n)), (select count(*) from a anti join b using (n)), "
            "(select count(*) from b anti join a using (n))").fetchone()
        kept, total = con.execute(
            "with span as (select \"NORAD_CAT_ID\", min(\"EPOCH\") f, max(\"EPOCH\") l from sc group by 1) "
            "select count(*) filter (where span.\"NORAD_CAT_ID\" is null or ct.\"EPOCH\" < span.f "
            "or ct.\"EPOCH\" > span.l), count(*) from ct left join span using (\"NORAD_CAT_ID\")").fetchone()
        out["celestrak_snapshots_overlap"] = {
            "objects_in_both": r[0], "objects_only_satchecker": r[1], "objects_only_celestrak": r[2],
            "celestrak_rows": total, "celestrak_rows_superseded": total - kept, "celestrak_rows_still_shown": kept}
    return out


# ------------------------------------------------------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="save SatChecker's response for every in-scope object (resumable)")
    f.add_argument("--in-orbit-from", type=Path, required=True, help="GP landing for the scope (.duckdb or .parquet)")
    f.add_argument("--raw", type=Path, required=True, help="folder for the saved responses (new, empty at first)")
    f.add_argument("--limit", type=int, help="fetch at most this many objects (trials)")
    f.add_argument("--order-file", type=Path,
                   help="text file of NORAD IDs (one a line) to fetch first, in that order; the rest follow by NORAD")
    b = sub.add_parser("build", help="parse the saved responses into store files and a report")
    b.add_argument("--in-orbit-from", type=Path, required=True)
    b.add_argument("--raw", type=Path, required=True)
    b.add_argument("--spacetrack-store", type=Path, nargs="+", required=True,
                   help="the Space-Track store files whose coverage ends the window (seed and capture)")
    b.add_argument("--celestrak-snapshots", type=Path, nargs="*", default=[],
                   help="D-095's files, to measure the overlap and the precedence (read only)")
    b.add_argument("--out", type=Path, required=True, help="store folder (mirrors orbit_history/)")
    b.add_argument("--run-id", required=True, help="backfill-satchecker_spacetrack-YYYY-MM-DD")
    b.add_argument("--work-dir", type=Path, help="scratch folder (default OUT/../_work_<run id>; removed afterwards)")
    args = p.parse_args(argv)
    if args.cmd == "fetch":
        try:
            order = [int(x) for x in args.order_file.read_text(encoding="utf-8").split()] if args.order_file else None
            fetch(args.in_orbit_from, args.raw, limit=args.limit, order=order, log=lambda m: print(m, flush=True))
        except FetchStopped as e:
            print(f"STOPPED: {e}", flush=True)
            return 2
        return 0
    report = build(args.raw, args.in_orbit_from, args.spacetrack_store, args.out, args.run_id,
                   celestrak_files=args.celestrak_snapshots, work_dir=args.work_dir)
    print(json.dumps({k: v for k, v in report.items() if k not in ("store_files",)}, indent=2, default=str))
    return 0

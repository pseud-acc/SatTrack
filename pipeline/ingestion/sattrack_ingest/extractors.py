"""Extractors: fetch each source and land it raw. Every call is logged to audit.ingestion_call.

Space-Track: one session, GP + boxscore, login backoff so unattended hourly runs can't lock the
account (stop after N consecutive failed logins; the last good tracking data is kept). The same session also asks
for the TIP re-entry forecasts of the last TIP_LOOKBACK_DAYS days (roadmap 7.5, D-064, D-076) and appends the
messages not landed yet to raw_spacetrack.tip; a problem there is reported and never holds the tracking data.
GCAT: public TSVs; the '# Updated' row becomes _source_updated_at. GCAT's code tables (mission category,
ownership class) are parsed from its documentation page into raw_jsr.gcat_code_labels on the same schedule, and
its phase status codes (phases.html) into raw_jsr.gcat_phase_status (roadmap 7.5b, D-064); a failure there keeps
the last landed copy.
pycountry: ISO 3166-1 + historic 3166-3, pinned in requirements.
geonames: GeoNames cities15000 and the country list via the pinned geonamescache package.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone

import requests

from . import audit
from .config import (GCAT_ASTRO_BASE, GCAT_BASE, GCAT_EXTRA_FILES, GCAT_FILES, SPACETRACK_BASE, SPACETRACK_MAX_CONSECUTIVE_LOGIN_FAILURES,
                     RunContext)
from .credentials import resolve_spacetrack_credentials
from .gcat_docs import (CODE_LABELS_URL, FAILURE_CODES_URL, PHASE_STATUS_URL,
                        ingest_doc_table, parse_code_labels, parse_launch_failure_codes, parse_phase_statuses)
from .raw_writer import append_records, ensure_table, land_delimited, land_records

UA = {"User-Agent": "SatTrack-pipeline/0.1 (+https://github.com/pseud-acc/SatTrack)"}
GP_QUERY = "/basicspacedata/query/class/gp/decay_date/null-val/epoch/%3Enow-10/format/json"
BOXSCORE_QUERY = "/basicspacedata/query/class/boxscore/format/json"
# TIP (Tracking and Impact Prediction) messages: Space-Track's re-entry forecasts (roadmap 7.5, D-064, D-076). One
# query a run for the messages Space-Track uploaded in the last TIP_LOOKBACK_DAYS days; the ones already landed are
# skipped by their ID, so a missed run loses nothing and no message is downloaded for more than those days.
# Space-Track's limit for the class is one query an hour (documentation, "API Use Guidelines").
TIP_LOOKBACK_DAYS = 10
TIP_QUERY = f"/basicspacedata/query/class/tip/INSERT_EPOCH/%3Enow-{TIP_LOOKBACK_DAYS}/format/json"
TIP_TABLE = "raw_spacetrack.tip"
# The class's fields (https://www.space-track.org/basicspacedata/modeldef/class/tip/format/html, read 5 Dec 2026)
TIP_COLUMNS = ["NORAD_CAT_ID", "MSG_EPOCH", "INSERT_EPOCH", "DECAY_EPOCH", "WINDOW", "REV", "DIRECTION", "LAT", "LON",
               "INCL", "NEXT_REPORT", "ID", "HIGH_INTEREST", "OBJECT_NUMBER"]
TIP_MIN_MINUTES = 55


class LoginBlocked(RuntimeError):
    pass


# Skip a fetch when the landed copy is younger than this (Space-Track: GP at most hourly, boxscore daily).
# GCAT: once a day, as before the run moved to every 6 hours (D-078). The extra runs are for element sets and
# re-entry forecasts; the details GCAT feeds may be up to 14 days old by the owner's rule, so there is no reason to
# download its nine files and two pages four times a day. The 6 hours this was before sat exactly on the interval
# between runs, where a few seconds would decide whether a run downloaded them. 20 hours, like CelesTrak's
# (D-039): one run a day fetches, the three runs after it skip.
MAX_AGE_MINUTES = {"raw_spacetrack.gp": 55, "raw_spacetrack.boxscore": 23 * 60, "raw_jsr": 20 * 60}


def _age_minutes(con, table: str):
    """Minutes since the table was last landed, computed in SQL (no tz-aware values reach Python).
    Returns None when the table doesn't exist or is empty; raises on any other error."""
    exists = con.execute("select count(*) from duckdb_tables() where schema_name || '.' || table_name = ?", [table]).fetchone()[0]
    if not exists:
        return None
    return con.execute(f"select (epoch(now()) - epoch(max(cast(_loaded_at as timestamptz)))) / 60.0 from {table}").fetchone()[0]


def _fresh(con, table: str, limit_key: str, *, fail_safe_skip: bool = False) -> bool:
    """True when the landed copy is younger than the limit. If the age can't be determined and
    fail_safe_skip is set (Space-Track), treat it as fresh: a broken check must never cause extra
    Space-Track queries; it costs stale data instead, which freshness tests and the health page show."""
    try:
        age = _age_minutes(con, table)
    except Exception:  # noqa: BLE001
        return fail_safe_skip
    return age is not None and age < MAX_AGE_MINUTES[limit_key]


def _log_skip(ops, ctx, source, table, url):
    audit.record_call(ops, ctx.run_id, source=source, target_table=table, url=url, started_at=datetime.now(timezone.utc),
                      duration_s=0.0, http_status=None, bytes=0, rows=None, retries=0, flag_skipped_fresh=1, error=None)


def _get(session, url, *, retries=2, timeout=120):
    last = None
    for attempt in range(retries + 1):
        try:
            r = session.get(url, timeout=timeout, headers=UA)
            if r.status_code < 500:
                return r, attempt
            last = f"HTTP {r.status_code}"
        except requests.RequestException as exc:  # network error: retry with backoff
            last = str(exc)
        time.sleep(2 ** attempt * 5)
    raise RuntimeError(f"GET failed after {retries + 1} attempts: {last}")


def _tip_asked_recently(ops) -> bool:
    """True when a TIP query was sent in the last TIP_MIN_MINUTES minutes, whatever came back. The raw table can't
    say (it only grows when a new message arrives), so the call log does: started_at is a plain TIMESTAMP that DuckDB
    fills in the session's time zone, so it is compared with now() cast the same way. If the log can't be read,
    treat it as asked: a broken check must never cause an extra Space-Track query."""
    try:
        return ops.execute(
            "select count(*) from audit.ingestion_call where target_table = ? and flag_skipped_fresh = 0 "
            "and epoch(cast(now() as timestamp)) - epoch(started_at) < ?", [TIP_TABLE, TIP_MIN_MINUTES * 60]
        ).fetchone()[0] > 0
    except Exception:  # noqa: BLE001
        return True


def _ingest_tip(con, ops, ctx: RunContext, session) -> int:
    """Ask for the recent TIP messages and append the new ones. Returns the rows added; raises on any problem
    (the caller reports it and carries on)."""
    url = SPACETRACK_BASE + TIP_QUERY
    t0 = time.time()
    status, size, rows, err = None, 0, 0, None
    try:
        r = session.get(url, timeout=120, headers=UA)   # no retry: one TIP query a run
        status, size = r.status_code, len(r.content)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        records = r.json()
        if not isinstance(records, list) or any(not isinstance(x, dict) for x in records):
            raise RuntimeError("the answer is not a list of messages")
        rows = append_records(con, ctx, "raw_spacetrack", "tip", records, key="ID", columns=TIP_COLUMNS,
                              source_url=url, source_file="tip")
        return rows
    except Exception as exc:  # noqa: BLE001 - logged below, then raised
        err = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        audit.record_call(ops, ctx.run_id, source="spacetrack", target_table=TIP_TABLE, url=url,
                          started_at=datetime.fromtimestamp(t0, timezone.utc), duration_s=time.time() - t0,
                          http_status=status, bytes=size, rows=rows, retries=0, flag_skipped_fresh=0, error=err)


def ingest_spacetrack(con, ops, ctx: RunContext) -> dict:
    """Return per-table row counts. Raises LoginBlocked when the backoff limit is reached."""
    ensure_table(con, "raw_spacetrack", "tip", TIP_COLUMNS)   # the tracking unit's models read it from the first run
    todo = [(t, q) for t, q in [("gp", GP_QUERY), ("boxscore", BOXSCORE_QUERY)]
            if not _fresh(con, f"raw_spacetrack.{t}", f"raw_spacetrack.{t}", fail_safe_skip=True)]
    for t, q in [("gp", GP_QUERY), ("boxscore", BOXSCORE_QUERY)]:
        if (t, q) not in todo:
            _log_skip(ops, ctx, "spacetrack", f"raw_spacetrack.{t}", SPACETRACK_BASE + q)
    tip_due = not _tip_asked_recently(ops)
    if not tip_due:
        _log_skip(ops, ctx, "spacetrack", TIP_TABLE, SPACETRACK_BASE + TIP_QUERY)
    if not todo and not tip_due:
        return {"skipped_fresh": ["gp", "boxscore", "tip"]}
    failures = audit.login_failures(ops, "spacetrack")
    if failures >= SPACETRACK_MAX_CONSECUTIVE_LOGIN_FAILURES:
        raise LoginBlocked(f"{failures} consecutive failed logins; not retrying until reset")
    user, password = resolve_spacetrack_credentials()
    out = {}
    with requests.Session() as s:
        t0 = time.time()
        resp = s.post(SPACETRACK_BASE + "/ajaxauth/login", data={"identity": user, "password": password},
                      headers=UA, timeout=60)
        ok = resp.status_code == 200 and "Failed" not in resp.text
        audit.record_login(ops, "spacetrack", ok, None if ok else f"login HTTP {resp.status_code}")
        audit.record_call(ops, ctx.run_id, source="spacetrack", target_table="(login)", url=SPACETRACK_BASE + "/ajaxauth/login",
                          started_at=datetime.fromtimestamp(t0, timezone.utc), duration_s=time.time() - t0,
                          http_status=resp.status_code, bytes=0, rows=0, retries=0, flag_skipped_fresh=0,
                          error=None if ok else "login failed")
        if not ok:
            raise RuntimeError("Space-Track login failed")
        try:
            for table, query in todo:
                t0 = time.time()
                r, retries = _get(s, SPACETRACK_BASE + query)
                err = None if r.status_code == 200 else f"HTTP {r.status_code}"
                rows = 0
                if r.status_code == 200:
                    records = r.json()
                    rows = land_records(con, ctx, "raw_spacetrack", table, records, source_url=SPACETRACK_BASE + query,
                                        source_updated_at=None, source_file=table)
                    out[table] = rows
                audit.record_call(ops, ctx.run_id, source="spacetrack", target_table=f"raw_spacetrack.{table}",
                                  url=SPACETRACK_BASE + query, started_at=datetime.fromtimestamp(t0, timezone.utc),
                                  duration_s=time.time() - t0, http_status=r.status_code, bytes=len(r.content), rows=rows,
                                  retries=retries, flag_skipped_fresh=0, error=err)
                if err:
                    raise RuntimeError(f"Space-Track {table}: {err}")
            if tip_due:
                # after the tracking tables, so a TIP problem can't cost them; reported as a warning, last copy kept
                try:
                    out["tip_new"] = _ingest_tip(con, ops, ctx, s)
                except Exception as exc:  # noqa: BLE001
                    out["stage_status"] = "warn"
                    out["reason"] = audit.scrub(f"TIP forecasts not updated ({type(exc).__name__}: {exc}); kept the messages already landed")
        finally:
            s.get(SPACETRACK_BASE + "/ajaxauth/logout", headers=UA, timeout=30)
    return out


_UPDATED = re.compile(r"^#\s*Updated\s+(\d{4} \w{3}\s+\d{1,2})\s+(\d{2})(\d{2}):(\d{2})", re.M)


def _gcat_updated(text: str) -> str | None:
    m = _UPDATED.search(text[:500])
    if not m:
        return None
    d = datetime.strptime(re.sub(r"\s+", " ", m.group(1)), "%Y %b %d")
    return d.replace(hour=int(m.group(2)), minute=int(m.group(3)), second=int(m.group(4)), tzinfo=timezone.utc).isoformat()


def ingest_gcat(con, ops, ctx: RunContext) -> dict:
    out = {}
    with requests.Session() as s:
        for f in GCAT_FILES:
            url = f"{GCAT_BASE}/{f.path}"
            if _fresh(con, f"raw_jsr.{f.table}", "raw_jsr"):
                _log_skip(ops, ctx, "jsr", f"raw_jsr.{f.table}", url)
                out[f.table] = "skipped_fresh"
                continue
            t0 = time.time()
            r, retries = _get(s, url)
            err, rows, updated = None, 0, None
            if r.status_code == 200:
                text = r.content.decode("utf-8", errors="replace")
                updated = _gcat_updated(text)
                lines = text.splitlines()
                header = lines[0].lstrip("#")
                data = [ln for ln in lines[1:] if ln and not ln.startswith("#")]
                rows = land_delimited(con, ctx, "raw_jsr", f.table, "\n".join([header] + data) + "\n", delimiter="\t",
                                      source_url=url, source_updated_at=updated, source_file=f.path.rsplit("/", 1)[-1])
                out[f.table] = rows
            else:
                err = f"HTTP {r.status_code}"
            audit.record_call(ops, ctx.run_id, source="jsr", target_table=f"raw_jsr.{f.table}", url=url,
                              started_at=datetime.fromtimestamp(t0, timezone.utc), duration_s=time.time() - t0,
                              http_status=r.status_code, bytes=len(r.content), rows=rows, retries=retries,
                              flag_skipped_fresh=0, error=err)
            if err:
                raise RuntimeError(f"GCAT {f.table}: {err}")
        out["gcat_code_labels"] = _ingest_gcat_doc_table(con, ops, ctx, s, "gcat_code_labels", CODE_LABELS_URL,
                                                         parse_code_labels)
        out["gcat_phase_status"] = _ingest_gcat_doc_table(con, ops, ctx, s, "gcat_phase_status", PHASE_STATUS_URL,
                                                          parse_phase_statuses, keep_last=True)
        out["gcat_launch_failure_codes"] = _ingest_gcat_doc_table(con, ops, ctx, s, "gcat_launch_failure_codes",
                                                                  FAILURE_CODES_URL, parse_launch_failure_codes,
                                                                  keep_last=True)
    return out


def ingest_gcat_extra(con, ops, ctx: RunContext) -> dict:
    """GCAT's people tables and auxiliary catalogue (config.GCAT_EXTRA_FILES, D-156), on GCAT's 20-hour limit. The four
    people tables name each other's rows, so they land together or not at all. A download that fails, or a file without a
    column we read or with too few rows, leaves the last good copy and the stage warns; before the first good copy an empty
    table stands in, so the models build. Never raises for a file's sake."""
    out, problems, ready = {}, [], {}
    for f in GCAT_EXTRA_FILES:
        ensure_table(con, "raw_jsr", f.table, list(f.columns))
    with requests.Session() as s:
        for f in GCAT_EXTRA_FILES:
            table = f"raw_jsr.{f.table}"
            if _fresh(con, table, "raw_jsr"):
                _log_skip(ops, ctx, "jsr", table, f.url)
                out[f.table] = "skipped_fresh"
                continue
            t0, err, rows, retries, status, size = time.time(), None, 0, 0, None, 0
            try:
                r, retries = _get(s, f.url)
                status, size = r.status_code, len(r.content)
                if status != 200:
                    err = f"HTTP {status}"
                else:
                    text = r.content.decode("utf-8", errors="replace")
                    header, *lines = text.splitlines()
                    header, data = header.lstrip("#"), [ln for ln in lines if ln and not ln.startswith("#")]
                    missing = [c for c in f.columns if c not in header.split("\t")]
                    if missing:
                        err = f"no column {', '.join(missing)}"
                    elif len(data) < f.min_rows:
                        err = f"only {len(data)} rows"
                    elif not (updated := _gcat_updated(text)):
                        err = "no '# Updated' line"      # the pages say how old it is, so it must say so
                    else:
                        rows = len(data)
                        ready[f.table] = (f, "\n".join([header] + data) + "\n", updated)
            except Exception as exc:  # noqa: BLE001 - recorded; the last good copy stays
                err = f"{type(exc).__name__}: {exc}"
            audit.record_call(ops, ctx.run_id, source="jsr", target_table=table, url=f.url,
                              started_at=datetime.fromtimestamp(t0, timezone.utc), duration_s=time.time() - t0, http_status=status,
                              bytes=size, rows=rows, retries=retries, flag_skipped_fresh=0, error=audit.scrub(err) if err else None)
            if err:
                out[f.table] = "kept_last_copy"
                problems.append(f"{f.table}: {err}")
    people = [f.table for f in GCAT_EXTRA_FILES if f.url.startswith(GCAT_ASTRO_BASE)]
    if any(out.get(t) == "kept_last_copy" for t in people):
        for t in people:
            if ready.pop(t, None):
                out[t] = "kept_last_copy"
    for table, (f, body, updated) in ready.items():
        out[table] = land_delimited(con, ctx, "raw_jsr", table, body, delimiter="\t", source_url=f.url, source_updated_at=updated,
                                    source_file=f.url.rsplit("/", 1)[-1])
    if problems:
        out.update(stage_status="warn", reason=audit.scrub("GCAT's people and station files not all updated, last copy kept: " + "; ".join(problems)))
    return out


def _ingest_gcat_doc_table(con, ops, ctx: RunContext, session, name: str, url: str, parser, *,
                           keep_last: bool = False):
    """A GCAT code table parsed from one of its documentation pages (gcat_docs.ingest_doc_table), on GCAT's
    20-hour limit and with this module's retrying download."""
    return ingest_doc_table(con, ops, ctx, name, url, parser, get=lambda u: _get(session, u),
                            is_fresh=lambda table: _fresh(con, table, "raw_jsr"), keep_last=keep_last)


def ingest_pycountry(con, ops, ctx: RunContext) -> dict:
    import importlib.metadata as md

    import pycountry
    t0 = time.time()
    rows = []
    for c in pycountry.countries:
        rows.append({"alpha_2": c.alpha_2, "alpha_3": c.alpha_3, "numeric": c.numeric, "name": c.name,
                     "official_name": getattr(c, "official_name", None), "common_name": getattr(c, "common_name", None),
                     "alpha_4": None, "withdrawal_date": None, "is_historic": "false"})
    for c in pycountry.historic_countries:
        rows.append({"alpha_2": getattr(c, "alpha_2", None), "alpha_3": getattr(c, "alpha_3", None),
                     "numeric": getattr(c, "numeric", None), "name": c.name, "official_name": None, "common_name": None,
                     "alpha_4": getattr(c, "alpha_4", None), "withdrawal_date": getattr(c, "withdrawal_date", None),
                     "is_historic": "true"})
    ver = md.version("pycountry")
    n = land_records(con, ctx, "raw_pycountry", "iso_countries", rows, source_url=f"pycountry=={ver}",
                     source_updated_at=None, source_file=f"pycountry-{ver}")
    audit.record_call(ops, ctx.run_id, source="pycountry", target_table="raw_pycountry.iso_countries", url=f"pycountry=={ver}",
                      started_at=datetime.fromtimestamp(t0, timezone.utc), duration_s=time.time() - t0,
                      http_status=None, bytes=0, rows=n, retries=0, flag_skipped_fresh=0, error=None)
    return {"iso_countries": n}


def ingest_geonames(con, ops, ctx: RunContext) -> dict:
    """GeoNames cities and countries (pinned geonamescache, offline): cities locate launch sites; country names
    are the second step of the owner-country name match (after ISO 3166-1, before ISO 3166-3)."""
    import importlib.metadata as md

    import geonamescache
    t0 = time.time()
    gver = md.version("geonamescache")
    gc = geonamescache.GeonamesCache()
    cities = [{"geonameid": c["geonameid"], "name": c["name"], "countrycode": c["countrycode"],
               "latitude": c["latitude"], "longitude": c["longitude"], "population": c["population"]}
              for c in gc.get_cities().values()]
    n = land_records(con, ctx, "raw_geonames", "cities", cities, source_url=f"geonamescache=={gver}",
                     source_updated_at=None, source_file=f"geonamescache-{gver}")
    audit.record_call(ops, ctx.run_id, source="geonames", target_table="raw_geonames.cities", url=f"geonamescache=={gver}",
                      started_at=datetime.fromtimestamp(t0, timezone.utc), duration_s=time.time() - t0,
                      http_status=None, bytes=0, rows=n, retries=0, flag_skipped_fresh=0, error=None)
    t1 = time.time()
    countries = [{"geonameid": c["geonameid"], "name": c["name"], "iso": c["iso"], "iso3": c["iso3"]}
                 for c in gc.get_countries().values()]
    n_countries = land_records(con, ctx, "raw_geonames", "countries", countries, source_url=f"geonamescache=={gver}",
                               source_updated_at=None, source_file=f"geonamescache-{gver}")
    audit.record_call(ops, ctx.run_id, source="geonames", target_table="raw_geonames.countries", url=f"geonamescache=={gver}",
                      started_at=datetime.fromtimestamp(t1, timezone.utc), duration_s=time.time() - t1,
                      http_status=None, bytes=0, rows=n_countries, retries=0, flag_skipped_fresh=0, error=None)
    return {"cities": n, "countries": n_countries}

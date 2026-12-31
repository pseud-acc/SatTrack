"""The pipeline's fleet_profiles step (D-134): run after the app export, on that run's own files.

  python scripts/fleet_profiles_stage.py                 # DATA_DIR/app -> fleet_profiles.json.{br,gz} beside it, listed in its manifest
  python scripts/fleet_profiles_stage.py --db FILE --app DIR --store DIR --derived DIR     # the same on local copies

1. Makes the exporter's two optional inputs from what the pipeline already keeps. No network call is made here:
   * past orbits: the orbit history store (D-087), which `orbit_history_monthly.py fetch --mode recent` downloads before
     the run. For the first day of each quarter since 2005 every payload's set nearest that day, from its first week, is
     kept as a small write-once file in the store (`orbit_history/_derived/quarter_starts/`), so each old month is read
     once: NEW_DATES_PER_RUN dates a run, the newest first, until none is missing. The date 30 days ago is read afresh.
   * GCAT's launches, failures and satellite models, from the warehouse. Without fct__launch and fct__launch_failed_payload
     (D-133) no failure is given; rockets and sites then come from fct__launch_event.
2. Runs scripts/export_fleet_profiles.py, which checks the dataset against its contract, in its own time budget.
3. Moves the two files beside the run's other datasets and lists them in the export's manifest, which is what
   infra/state/sattrack_state.py publishes. Until then nothing in the export has changed.
4. Checks fleet_facts, the one input kept by hand (D-136), against this run's data (stale_facts).

Never fails the run: the last line printed is a stage dict for run_pipeline.py. When the dataset isn't made its status is
"warn" and the state script keeps the last published one.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ingestion"))
from sattrack_ingest import audit, orbit_history_products as ohp  # noqa: E402
from sattrack_ingest.config import DATA_DIR, LIVE_DB, ORBIT_HISTORY_DIR  # noqa: E402

STAGE = "fleet_profiles"
EXPORT_BUDGET_S = 900        # the exporter stops itself; run_pipeline.py allows the whole step a little more
WORKERS = 4                  # a GitHub runner has four processors
KIND = "quarter_starts"      # orbit_history/_derived/quarter_starts/year=Y/month=MM/quarter_starts.parquet
FIRST_YEAR = 2005
WEEK = 7                     # a quarter's sets come from its first seven days, so from one month of the store
NEW_DATES_PER_RUN = 4        # about 50 to 100 MB of the store each
MIN_SHARE = .5               # of the payloads up on that day; fewer means the store lacks days, and the file is written once
MONTH_AGO_DAYS, NEAR_DAYS = 30, 3
FIELDS = ("mean_motion", "eccentricity", "inclination", "ra_of_asc_node", "arg_of_pericenter", "mean_anomaly", "bstar")


# ------------------------------------------------------------------------------------------------- past orbits
def quarter_starts(today: date) -> list[date]:
    """The first day of every quarter whose first week is over, newest first."""
    days = [date(y, m, 1) for y in range(FIRST_YEAR, today.year + 1) for m in (1, 4, 7, 10)]
    return [d for d in reversed(days) if d + timedelta(days=WEEK) <= today]


def missing_dates(src, today: date) -> list[date]:
    return [d for d in quarter_starts(today) if not src.has_derived(KIND, d.year, d.month)][:NEW_DATES_PER_RUN]


def prefetch(src, now: datetime) -> dict:
    """Read-only downloads, with orbit_history_monthly.py's: the dates already made, and the store months of the next ones."""
    src.ensure_derived(KIND)
    todo = missing_dates(src, now.date())
    src.ensure_store([(d.year, d.month) for d in todo])
    return {"new_dates": len(todo)}


def sets_near(con, store: Path, day: date, first: date, last: date) -> int:
    """Table `near`: one element set per payload with its epoch from `first` to `last` (not included), the nearest to
    `day`, from the best source that has one (ohp.SOURCES, D-096). Needs the table `payload`."""
    months = ohp.months_between(first - timedelta(days=1), last)
    parts = [f"""select NORAD_CAT_ID::integer as satcat_id, EPOCH::timestamp as epoch
                   , {", ".join(f'{f.upper()}::double as {f}' for f in FIELDS)}, '{name}' as src, {rank} as src_rank
                 from read_parquet({ohp._paths_sql(files)}, union_by_name = true)
                 where EPOCH >= '{first}' and EPOCH < '{last}'"""
             for rank, name in enumerate(ohp.SOURCES) for files in [ohp.store_files(store, months).get(name)] if files]
    if not parts:
        return 0
    con.execute(f"""create or replace temp table near as
        with sets as ({" union all ".join(parts)})
        select sets.* exclude (src_rank) from sets join payload using (satcat_id)
        where {" and ".join(f"{f} is not null" for f in FIELDS if f != "bstar")} and mean_motion > 0
        qualify row_number() over (partition by satcat_id
            order by src_rank, abs(epoch(epoch) - epoch(timestamp '{day}')), epoch) = 1
        order by satcat_id""")
    return con.execute("select count(*) from near").fetchone()[0]


def load_payloads(con, db: Path) -> None:
    """Table `payload`: the number of every payload either catalogue has had, with the days it was up where GCAT says."""
    con.execute(f"attach '{db.as_posix()}' as live (read_only)")
    con.execute("""create or replace temp table payload as
        select satcat_id, min(up) as up, max(down) as down from (
            select try_cast(satcat_ref as integer) as satcat_id, cast(gcat_launch_date as date) as up
                 , cast(phase_end_date as date) as down
            from live.intermediate.int__jsr__satellite_catalogue where sat_type_class = 'P'
            union all
            select satcat_id, null, null from live.marts.fct__satellite_master where object_type = 'PAYLOAD')
        where satcat_id is not null group by satcat_id""")


def past_orbits(con, src, today: date, out: Path) -> dict:
    """The exporter's --element-sets file. Returns what it holds."""
    import numpy as np
    made, short = [], []
    for day in missing_dates(src, today):
        rows = sets_near(con, src.store, day, day, day + timedelta(days=WEEK))
        up = con.execute(f"select count(*) from payload where up <= '{day}' and (down is null or down > '{day}')").fetchone()[0]
        if not rows:
            continue                                  # this month isn't in the store, or wasn't downloaded
        if rows < MIN_SHARE * up:
            short.append(f"{day}: {rows} of {up}")
            continue
        path = ohp.derived_path(src.derived, KIND, day.year, day.month)
        ohp.write_parquet(con, "near", path)
        ohp._note_new(src.derived, path)              # the state script uploads the new ones, create-only
        made.append(day.isoformat())
    parts, days, satchecker = [], [], []

    def add(day, relation):
        got = con.execute(f"select satcat_id, epoch(epoch) / 86400.0 + 7306 as epoch, {', '.join(FIELDS)}, src from {relation} "
                          "order by satcat_id").fetchnumpy()   # 7306 days from 31 Dec 1949 to 1970
        days.append(day.isoformat())
        satchecker.append(bool((got.pop("src") == ohp.SATCHECKER).any()))
        parts.append({k: np.ma.filled(v, 0) for k, v in got.items()})
    for day in reversed(quarter_starts(today)):
        path = ohp.derived_path(src.derived, KIND, day.year, day.month)
        if path.exists():
            add(day, f"read_parquet('{path.as_posix()}')")
    ago = today - timedelta(days=MONTH_AGO_DAYS)
    has_ago = sets_near(con, src.store, ago, ago - timedelta(days=NEAR_DAYS), ago + timedelta(days=NEAR_DAYS)) > 0
    if has_ago and ago.isoformat() not in days:
        add(ago, "near")
    if not days:
        return {"dates": 0}
    order = sorted(range(len(days)), key=lambda i: days[i])
    np.savez(out, days=np.array([days[i] for i in order]), from_satchecker=np.array([satchecker[i] for i in order]),
             month_ago=np.array(ago.isoformat() if has_ago else ""),
             day_index=np.repeat(np.arange(len(order)), [len(parts[i]["satcat_id"]) for i in order]),
             **{k: np.concatenate([parts[i][k] for i in order]) for k in parts[0]})
    return {"dates": len(days), "month_ago": ago.isoformat() if has_ago else None, "made": made, "too_few": short,
            "still_missing": sum(not src.has_derived(KIND, d.year, d.month) for d in quarter_starts(today))}


# ------------------------------------------------------------------------------------------------- GCAT's records
def cause(meaning, stage, burn):
    """GCAT's words for the failure code, with the stage and burn it names: "Failure of stage 2 to restart for burn 2 or
    later". None when GCAT knows no details."""
    if not meaning or "details unknown" in meaning:
        return None
    text = re.sub(r",? e\.g\.? .*$| \(m=2 or more\)", "", meaning)
    for letter, number in (("n", stage), ("m", burn)):
        if number is not None:
            text = re.sub(rf"\b(stage|burn) {letter}(\+1)?(?![\w+])",
                          lambda m: f"{m[1]} {int(number) + (1 if m[2] else 0)}", text)
    text = re.sub(r"\b(stage|burn) [nm](\+1)?\b", lambda m: f"a {m[1]}", text)
    return text.strip().rstrip(".") + "."


def gcat_records(con) -> dict:
    """The exporter's --gcat-records, from the attached warehouse; a table that isn't there leaves its part out."""
    have = {f"{s}.{t}" for s, t in con.execute(
        "select schema_name, table_name from duckdb_tables() where database_name = 'live'").fetchall()}
    rows = lambda sql: con.execute(sql).fetchall()
    out = {}
    site = "left join live.marts.dim__launch_site as s using (site_code)"
    if {"marts.fct__launch", "marts.fct__launch_failed_payload", "marts.fct__launch_event"} <= have:
        listed = rows(f"""select l.launch_tag, strftime(l.launch_datetime, '%Y-%m-%d'), l.launch_vehicle_type
                , coalesce(s.site_display_name, l.site_code), l.launch_outcome, l.launch_failure_meaning
                , l.launch_failure_stage, l.launch_failure_burn, e.payloads
            from live.marts.fct__launch as l {site}
            left join (select launch_tag, count(*) as payloads from live.marts.fct__launch_event group by launch_tag) as e
                on l.launch_tag = e.launch_tag
            order by l.launch_tag""")
        out["launches"] = [{"launch_tag": t, "rocket": v, "site": p, "failed": o == "Failure", "cause": cause(m, n, b) if o == "Failure" else None, "payloads": k}
                           for t, _, v, p, o, m, n, b, k in listed]
        lost = {}
        # type PX: not a satellite of its own, such as the dummy Starlinks on Starship's test flights
        for tag, bus, owner, *names in rows("""select launch_tag, trim(bus), owner_code, gcat_name, pre_launch_name from live.marts.fct__launch_failed_payload
                                   where sat_type like 'P%' and sat_type not like 'PX%' order by launch_tag, jcat"""):
            lost.setdefault(tag, []).append({"names": [n for n in names if n], "bus": bus or None, "owner_code": owner})
        out["failures"] = [{"launch_tag": t, "launch_date": d, "rocket": v, "site": p, "cause": cause(m, n, b), "payloads": k, "satellites": lost[t]}
                           for t, d, v, p, o, m, n, b, k in listed if t in lost and d]
    elif "marts.fct__launch_event" in have:
        out["launches"] = [{"launch_tag": t, "rocket": v, "site": p} for t, v, p in rows(f"""
            select l.launch_tag, min(l.launch_vehicle_type), min(coalesce(s.site_display_name, l.site_code))
            from live.marts.fct__launch_event as l {site} group by l.launch_tag order by l.launch_tag""")]
    if "marts.dim__org" in have:
        out["organisations"] = [{"org_code": c, "name": n, "country_code": s, "org_class": k} for c, n, s, k in rows(
            "select org_code, org_display_full_name, org_state_code, org_class from live.marts.dim__org where org_display_full_name is not null order by 1")]
    if "intermediate.int__jsr__satellite_catalogue" in have:
        out["buses"] = [{"satcat_id": i, "bus": b} for i, b in rows("""
            select try_cast(satcat_ref as integer) as satcat_id, min(trim(bus)) from live.intermediate.int__jsr__satellite_catalogue
            where sat_type_class = 'P' and trim(bus) <> '' and try_cast(satcat_ref as integer) is not null group by 1 order by 1""")]
    return out


# ------------------------------------------------------------------------------------------------- the facts file
def last_day(text: str) -> str:
    """The last day a date of any precision can mean: 2027 -> 2027-12-31."""
    return f"{text}-12-31" if len(text) == 4 else (ohp.month_end(int(text[:4]), int(text[5:7])).isoformat() if len(text) == 7 else text[:10])


def facts_of(app: Path) -> dict:
    """This run's fleet_facts dataset, by fleet name."""
    doc = json.loads(gzip.decompress((app / "fleet_facts.json.gz").read_bytes()))
    return {"checked_on": doc["checked_on"], "fleets": {r["fleet_name"]: r for r in doc["records"]}}


def stale_facts(facts: dict, records: list, today: str) -> dict:
    """{fleet: [reasons]} where this run's data has overtaken fleet_facts. Only our own data is read.
    A fleet's facts were last checked on its `checked_on`, else the file's; checking again and moving that date clears
    what it settled. A size already passed on that day (GPS needs 24 and flies more) is known, so it is not reported."""
    out: dict = {}
    for r in records:
        name, why = r["fleet_name"], []
        f = facts["fleets"].get(name)
        if f is None:
            if r.get("fleet_kind") != "operator":    # most operators have no facts of their own, by design
                out[name] = ["no_entry"]
            continue
        checked = f.get("checked_on") or facts["checked_on"]
        targets, decisions = f.get("targets", []), f.get("decisions", [])
        # a deadline the regulator waived is settled, and the page says so (Amazon Leo's of July 2026)
        if any(t.get("deadline") and last_day(t["deadline"]) < today and "waived" not in (t.get("deadline_meaning") or "") for t in targets):
            why.append("target_date_passed")
        if any(checked < last_day(d["date"]) < today for x in decisions for d in x.get("deadlines") or []):
            why.append("licence_deadline_passed")
        # its plans; without any, its licences (which can also name another network of the same operator) and layers
        figures = [t["satellites"] for t in targets if t.get("satellites")] or [
            *(x["satellites"] for x in decisions if x.get("satellites")), sum(x.get("satellites") or 0 for x in f.get("approved_layers", []))]
        then = max((d for d in r["daily"] if d["date"] <= checked), key=lambda d: d["date"], default=None)
        if max(figures) and r["working"] > max(figures) and (then is None or then["working"] <= max(figures)):
            why.append("more_working_than_planned")
        if f.get("bus_names") and any(b["bus"] and b["bus"] not in f["bus_names"] for b in r["buses"]):
            why.append("model_without_a_name")
        maker = lambda rocket: rocket.split(" ")[0].rstrip(",")
        flown = [maker(q["rocket"]) for q in r["launches"] if q["rocket"] and q["launch_date"] >= (f.get("bookings_counted_from") or today)]
        booked: dict = {}
        for b in f.get("launch_bookings", []):
            if b.get("booked"):
                booked[maker(b["rocket"])] = booked.get(maker(b["rocket"]), 0) + b["booked"]
        if any(flown.count(m) > n for m, n in booked.items()):
            why.append("more_launched_than_booked")
        if f.get("checked_on") and (date.fromisoformat(today) - date.fromisoformat(checked)).days > 180:
            why.append("not_checked_for_180_days")
        if why:
            out[name] = why
    if (date.fromisoformat(today) - date.fromisoformat(facts["checked_on"])).days > 180:
        out["the whole file"] = ["not_checked_for_180_days"]    # one line, not one for every fleet
    return out


def warning_lines(stale: dict) -> list[str]:
    slug = lambda name: re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return [f"fleet_facts:{slug(name)}:{'+'.join(why)}" for name, why in sorted(stale.items())]


# ------------------------------------------------------------------------------------------------- the step
def publish(made: Path, app: Path) -> int:
    """Move the exporter's files into the export and list them in its manifest, written last. Returns the fleet count."""
    import hashlib
    manifest = json.loads((app / "manifest.json").read_text(encoding="utf-8"))
    head = json.loads(gzip.decompress((made / f"{STAGE}.json.gz").read_bytes()))
    entries = []
    for name in (f"{STAGE}.json.br", f"{STAGE}.json.gz"):
        entries.append({"file": name, "rows": head["count"], "sha256": hashlib.sha256((made / name).read_bytes()).hexdigest(),
                        "dataset": STAGE, "schema": head["schema"], "source": "scripts/export_fleet_profiles.py"})
        os.replace(made / name, app / name)
    manifest["files"] = [f for f in manifest["files"] if f.get("dataset") != STAGE] + entries
    tmp = app / ".manifest.json.tmp"
    tmp.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, app / "manifest.json")
    return head["count"]


def store_source(data_dir: Path):
    """The store as downloaded before the run, or the local one; None when a remote run has no download."""
    cache = data_dir / "orbit_history_cache"
    if (cache / "recent_plan.json").exists():
        return ohp.LocalStore(cache / "store", cache / "_derived")
    return None if os.environ.get("SATTRACK_S3_BUCKET") else ohp.LocalStore(ORBIT_HISTORY_DIR, data_dir / "orbit_history_derived")


def run(db: Path, app: Path, src, work: Path, workers: int, budget_s: float = EXPORT_BUDGET_S) -> dict:
    """The whole step; raises only when the dataset wasn't made (nothing in the export has changed then)."""
    import duckdb
    generated = json.loads((app / "manifest.json").read_text(encoding="utf-8"))["generated_at"]
    today = date.fromisoformat(generated[:10])
    work.mkdir(parents=True, exist_ok=True)
    warnings, report, options = [], {}, []
    con = duckdb.connect()
    try:
        con.execute("set memory_limit='1GB'; set threads=2; set timezone='UTC'")
        load_payloads(con, db)
        for name, option, make in (("past_orbits", "--element-sets", lambda p: past_orbits(con, src, today, p)),
                                   ("gcat_records", "--gcat-records", lambda p: gcat_records(con))):
            path = work / ("element_sets.npz" if name == "past_orbits" else "gcat_records.json")
            path.unlink(missing_ok=True)
            try:
                if name == "past_orbits" and src is None:
                    raise RuntimeError("the orbit history was not downloaded before the run")
                made = make(path)
                if name == "gcat_records":
                    path.write_text(json.dumps(made), encoding="utf-8")
                    made = {k: len(v) for k, v in made.items()}
                report[name] = made
                if path.exists():
                    options += [option, str(path)]
            except Exception as exc:  # noqa: BLE001 - that part of the pages is left out, and said so
                warnings.append(f"{STAGE}:without_{name}")
                report[name] = audit.scrub(f"left out ({type(exc).__name__}: {str(exc)[:200]})")
    finally:
        con.close()
    if report.get("past_orbits") and isinstance(report["past_orbits"], dict) and report["past_orbits"].get("too_few"):
        warnings.append(f"{STAGE}:too_few_past_orbits")
    out = work / "out"
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "export_fleet_profiles.py"), "--data", str(app), "--out", str(out),
                           "--workers", str(workers), "--budget-s", str(budget_s), *options],
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                          env=dict(os.environ, PYTHONIOENCODING="utf-8"), timeout=budget_s + 120)
    if proc.returncode:
        raise RuntimeError(f"export exit {proc.returncode}: {proc.stderr.strip()[-300:]}")
    records = json.loads(gzip.decompress((out / f"{STAGE}.json.gz").read_bytes()))["records"]
    report["fleets"] = publish(out, app)
    try:
        warnings += warning_lines(stale_facts(facts_of(app), records, today.isoformat()))
    except Exception as exc:  # noqa: BLE001 - the dataset is fine; only the check didn't run
        warnings.append(f"fleet_facts:not_checked:{type(exc).__name__}")
    return {"stage": STAGE, "status": "warn" if warnings else "ok", "detail": f"{report['fleets']} fleets; {json.dumps(report)}",
            "warnings": warnings}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", type=Path, default=LIVE_DB)
    ap.add_argument("--app", type=Path, default=DATA_DIR / "app", help="the run's export; the two files are added to it")
    ap.add_argument("--store", type=Path, help="orbit history store (default: the pre-run download, else the local store)")
    ap.add_argument("--derived", type=Path, help="with --store: where the quarter files are")
    ap.add_argument("--work", type=Path, default=DATA_DIR / "fleet_profiles")
    ap.add_argument("--workers", type=int, default=min(WORKERS, os.cpu_count() or 1))
    a = ap.parse_args()
    started = time.time()
    try:
        src = ohp.LocalStore(a.store, a.derived or a.store.parent / "orbit_history_derived") if a.store else store_source(DATA_DIR)
        stage = run(a.db, a.app, src, a.work, a.workers)
    except Exception as exc:  # noqa: BLE001 - reported; the last published dataset stays
        stage = {"stage": STAGE, "status": "warn", "warnings": [f"{STAGE}:not_made_last_published_kept"],
                 "detail": audit.scrub(f"not made this run ({type(exc).__name__}: {str(exc)[:400]}); the last published one stays")}
    print(json.dumps(stage | {"duration_s": round(time.time() - started, 1)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

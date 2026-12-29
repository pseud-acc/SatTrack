"""One-off analysis for D-092 (roadmap 7.20, manoeuvre detection): how noisy are consecutive GP element sets, and
what would candidate detection rules flag? Reads a local orbit-history store written by
scripts/backfill_gp_history.py (D-087 part (b)); never calls Space-Track, never writes outside --work.

    python -I scripts/analysis/manoeuvre_noise.py --store /path/to/orbit_history/spacetrack_gp_history \
        --catalogue /path/to/sattrack.duckdb --year 2019 --work /path/to/scratch

--catalogue is a warehouse .duckdb (opened read-only) used only for OBJECT_TYPE and OBJECT_NAME from
intermediate.int__spacetrack__satellite_catalogue. Results are printed as Markdown tables and written to
<work>/report_<year>.md. DuckDB runs with --memory-limit (default 512MB) and --threads (default 2) and spills to
<work>/duckdb_tmp.

Method (all per object, element sets ordered by EPOCH; the quantities are the GP mean elements as published):
- semi-major axis a (km, the store's SEMIMAJOR_AXIS) is detrended by a rolling median of da/dt over the 21
  surrounding pairs (natural decay, and slow continuous thrusting, become the trend); the residual of each
  consecutive change is r_a = da - rate_med * dt. a_d is a minus the cumulative trend, so a step stays a step.
- inclination change di and eccentricity change de are used as they are (no trend removed).
- the node residual is the change in RA_OF_ASC_NODE minus the J2 secular drift
  -3/2 J2 (Re/p)^2 n cos i (WGS-72 constants, as SGP4 uses), wrapped to +-180 deg.
- each object's noise is measured two ways: sigma = 1.4826 x MAD of its residuals (a robust standard deviation of
  the core) and q99 = the 99th percentile of |r_a| (its tail). Both are floored at the class's 10th percentile;
  objects with too few pairs (30 for sigma, 100 for q99) take their class median.
- persistence: pstepN = how far the next N sets ALL sit beyond the median of the previous 3 (a_d), on one side
  (negative when they do not all clear it). The same on inclination (no trend removed).
- candidate rules, each grouping flagged sets less than 1.5 days apart into one event:
  A   |r_a| > 5 sigma on a single pair (no persistence; the naive baseline)
  B3  pstep3 > 5 sigma, or the inclination pstep3 > 5 sigma_i (textbook k-sigma with persistence)
  K3/K5  pstep3 (pstep5) > k x sigma, k calibrated per class
  Q3/Q5  pstep3 (pstep5) > q x q99, q calibrated per class
  C3  pstep3 > a fixed height per class, calibrated
  R   a rising trend in LEO above a calibrated rate (continuous low-thrust raising, which the trend absorbs)
  K, Q and C also fire on inclination pstep above a calibrated per-class value. Every calibrated value is the
  99.99th percentile of that measure over debris and rocket bodies with even NORAD numbers (objects that do not
  manoeuvre); those with odd numbers are held out to measure the false-alarm rate.
"""
from __future__ import annotations

import argparse
import math
import time
from pathlib import Path

import duckdb

RE_KM = 6378.135  # WGS-72, as SGP4 and Space-Track's derived fields use
J2 = 0.001082616  # WGS-72
K_SIGMA = 5.0
MIN_PAIRS = 30
MIN_Q_PAIRS = 100  # a 99th percentile needs about 100 pairs
GROUP_DAYS = 1.5
BUCKETS = 8  # holistic aggregates (median, MAD) do not spill: one bucket of objects at a time

CLASS_SQL = """
case
  when e_med >= 0.1 then '6 HEO (e >= 0.1)'
  when n_med between 0.9 and 1.1 then '5 GEO'
  when h_med < 650 then '1 LEO < 650 km'
  when h_med < 1000 then '2 LEO 650-1000 km'
  when h_med < 2000 then '3 LEO 1000-2000 km'
  else '4 MEO'
end
"""


def connect(work: Path, memory_limit: str = "512MB", threads: int = 2) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    tmp = work / "duckdb_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    con.execute(f"set memory_limit='{memory_limit}'; set threads={int(threads)}; set preserve_insertion_order=false")
    con.execute(f"set temp_directory='{tmp.as_posix()}'")
    return con


def build_sets(con, store: Path, catalogue: Path, year: int, work: Path) -> Path:
    out = work / f"sets_{year}.parquet"
    glob = (store / f"year={year}" / "*" / "*.parquet").as_posix()
    src = (f"select NORAD_CAT_ID as id, SEMIMAJOR_AXIS as a, ECCENTRICITY as e, MEAN_MOTION as n "
           f"from read_parquet('{glob}') where NORAD_CAT_ID < 80000 or NORAD_CAT_ID > 89999")
    # Each object's median elements (its orbit class), one bucket of objects at a time: medians do not spill, and a
    # whole year at once ran out of memory at 1 GB on 2025 (16 M sets).
    con.execute("create or replace table o (id integer, h_med double, e_med double, n_med double)")
    for b in range(BUCKETS):
        con.execute(f"""
            insert into o
            select id, median(a) - {RE_KM}, median(e), median(n) from ({src}) s where id % {BUCKETS} = {b} group by id
        """)
    con.execute(f"attach '{catalogue.as_posix()}' as cat (read_only)")
    con.execute(f"""
        copy (
          with s as (
            select NORAD_CAT_ID as id, EPOCH as epoch,
                   epoch(EPOCH) / 86400.0 as t,
                   SEMIMAJOR_AXIS as a, ECCENTRICITY as e, INCLINATION as i, RA_OF_ASC_NODE as raan,
                   MEAN_MOTION as n, flag_without_checksum as padded
            from read_parquet('{glob}')
            where NORAD_CAT_ID < 80000 or NORAD_CAT_ID > 89999
          )
          select s.*, {CLASS_SQL} as orbit_class,
                 coalesce(c.object_type, 'UNKNOWN') as object_type, c.object_name
          from s join o using (id)
          left join cat.intermediate.int__spacetrack__satellite_catalogue c on c.satcat_id = s.id
        ) to '{out.as_posix()}' (format parquet)
    """)
    con.execute("detach cat")
    return out


def build_pairs(con, sets: Path, work: Path, year: int) -> Path:
    out = work / f"pairs_{year}.parquet"
    deg = 180.0 / math.pi
    con.execute(f"""
        copy (
          with w as (
            select *,
              t - lag(t) over o as dt,
              a - lag(a) over o as da,
              i - lag(i) over o as di,
              e - lag(e) over o as de,
              raan - lag(raan) over o as draan,
              lag(padded) over o as prev_padded,
              lag(epoch) over o as prev_epoch
            from read_parquet('{sets.as_posix()}')
            window o as (partition by id order by t)
          ),
          r as (
            select *,
              case when dt >= 0.05 then da / dt end as rate_a,
              -1.5 * {J2} * pow({RE_KM} / (a * (1 - e * e)), 2) * (n * 2 * pi()) * cos(radians(i)) * {deg}
                as raan_rate_deg_day
            from w
          ),
          m as (
            select *,
              median(rate_a) over (partition by id order by t rows between 10 preceding and 10 following)
                as rate_med
            from r
          )
          select id, epoch, prev_epoch, t, dt, a, i, e, padded, prev_padded, orbit_class, object_type, object_name,
            rate_med,
            da - rate_med * dt as r_a,
            di as r_i,
            de as r_e,
            (draan - raan_rate_deg_day * dt) - 360 * floor(((draan - raan_rate_deg_day * dt) + 180) / 360) as r_raan,
            a - sum(coalesce(rate_med * dt, 0)) over (partition by id order by t rows unbounded preceding) as a_d
          from m
        ) to '{out.as_posix()}' (format parquet)
    """)
    return out


def build_noise(con, pairs: Path, work: Path, year: int) -> Path:
    out = work / f"noise_{year}.parquet"
    out.mkdir(exist_ok=True)
    for b in range(BUCKETS):
        con.execute(f"""
        copy (
          select id, any_value(orbit_class) as orbit_class, any_value(object_type) as object_type,
            any_value(object_name) as object_name,
            count(r_a) as n_pairs,
            median(dt) * 24 as dt_med_h,
            1.4826 * mad(r_a) * 1000 as sigma_a_m,
            quantile_cont(abs(r_a), 0.99) * 1000 as q99_a_m,
            1.4826 * mad(r_i) as sigma_i_deg,
            1.4826 * mad(r_e) as sigma_e,
            1.4826 * mad(r_raan) as sigma_raan_deg,
            median(rate_med) * 1000 as decay_m_day,
            avg(padded::int) as share_padded
          from read_parquet('{pairs.as_posix()}')
          where id % {BUCKETS} = {b}
          group by id
        ) to '{(out / f"b{b}.parquet").as_posix()}' (format parquet)
    """)
    return out


def md(con, sql: str, title: str) -> str:
    rel = con.execute(sql)
    cols = [d[0] for d in rel.description]
    rows = rel.fetchall()

    def fmt(v):
        if v is None:
            return ""
        if isinstance(v, float):
            if v == 0:
                return "0"
            if abs(v) >= 100:
                return f"{v:,.0f}"
            if abs(v) >= 1:
                return f"{v:.2f}"
            return f"{v:.3g}"
        return str(v)

    lines = [f"### {title}", "", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(fmt(v) for v in r) + " |" for r in rows]
    return "\n".join(lines) + "\n"


def build_metrics(con, pairs: Path, noise: Path, work: Path, year: int) -> Path:
    """Per element set: the jump and persistence measures every candidate rule reads."""
    out = work / f"metrics_{year}.parquet"
    out.mkdir(exist_ok=True)
    for b in range(BUCKETS):
        con.execute(f"""
        copy (
          with cls as (
            select orbit_class, median(sigma_a_m) / 1000 as cls_sa, median(sigma_i_deg) as cls_si,
              quantile_cont(sigma_a_m, 0.1) / 1000 as floor_sa,
              median(q99_a_m) / 1000 as cls_qa, quantile_cont(q99_a_m, 0.1) / 1000 as floor_qa
            from read_parquet('{noise.as_posix()}/*.parquet') where n_pairs >= {MIN_PAIRS} group by orbit_class
          ),
          sig as (
            select n.id, n.n_pairs,
              case when n.n_pairs >= {MIN_PAIRS} then greatest(n.sigma_a_m / 1000, c.floor_sa) else c.cls_sa end
                as sa,
              case when n.n_pairs >= {MIN_Q_PAIRS} then greatest(n.q99_a_m / 1000, c.floor_qa) else c.cls_qa end
                as qa,
              case when n.n_pairs >= {MIN_PAIRS} and n.sigma_i_deg > 0 then n.sigma_i_deg else c.cls_si end as si
            from read_parquet('{noise.as_posix()}/*.parquet') n join cls c using (orbit_class)
          ),
          w as (
            select p.*, s.sa, s.qa, s.si, s.n_pairs,
              lag(prev_epoch) over (partition by p.id order by t) as prev2_epoch,
              median(a_d) over pre as a_pre, count(a_d) over pre as n_pre,
              min(a_d) over f3 as a_min3, max(a_d) over f3 as a_max3, count(a_d) over f3 as n3,
              median(a_d) over f3 as a_post3,
              min(a_d) over f5 as a_min5, max(a_d) over f5 as a_max5, count(a_d) over f5 as n5,
              median(i) over pre as i_pre,
              min(i) over f3 as i_min3, max(i) over f3 as i_max3,
              min(i) over f5 as i_min5, max(i) over f5 as i_max5
            from read_parquet('{pairs.as_posix()}') p join sig s using (id)
            where p.id % {BUCKETS} = {b}
            window pre as (partition by p.id order by t rows between 3 preceding and 1 preceding),
                   f3 as (partition by p.id order by t rows between current row and 2 following),
                   f5 as (partition by p.id order by t rows between current row and 4 following)
          )
          select id, t, epoch, prev_epoch, prev2_epoch, orbit_class, object_type, object_name, padded, prev_padded,
            n_pairs, sa * 1000 as sa_m, qa * 1000 as qa_m, si as si_deg,
            r_a * 1000 as r_a_m, abs(r_a) / sa as z1,
            case when n_pre = 3 and n3 = 3 then greatest(a_min3 - a_pre, a_pre - a_max3) * 1000 end as pstep3_m,
            case when n_pre = 3 and n5 = 5 then greatest(a_min5 - a_pre, a_pre - a_max5) * 1000 end as pstep5_m,
            case when n_pre = 3 and n3 = 3 then (a_post3 - a_pre) * 1000 end as step3_m,
            case when n_pre = 3 and n3 = 3 then greatest(i_min3 - i_pre, i_pre - i_max3) end as pstep3_i,
            case when n_pre = 3 and n5 = 5 then greatest(i_min5 - i_pre, i_pre - i_max5) end as pstep5_i,
            rate_med * 1000 as trend_m_day
          from w
        ) to '{(out / f"b{b}.parquet").as_posix()}' (format parquet)
    """)
    return out


KIND_SQL = ("case when object_type = 'PAYLOAD' then 'payload' "
            "when object_type in ('DEBRIS', 'ROCKET BODY') then 'debris or rocket body' else 'other' end")

# Candidate rules. Thresholds named thr.* are calibrated per orbit class on debris and rocket bodies with even
# NORAD numbers (objects that do not manoeuvre) at their 99.99th percentile; odd NORAD numbers are the held-out test.
RULES = {
    "A": "z1 > 5",
    "B3": "pstep3_m / sa_m > 5 or pstep3_i / si_deg > 5",
    "K3": "pstep3_m / sa_m > thr.k3 or pstep3_i > thr.ti3",
    "K5": "pstep5_m / sa_m > thr.k5 or pstep5_i > thr.ti5",
    "Q3": "pstep3_m / qa_m > thr.q3 or pstep3_i > thr.ti3",
    "Q5": "pstep5_m / qa_m > thr.q5 or pstep5_i > thr.ti5",
    "C3": "pstep3_m > thr.t3 or pstep3_i > thr.ti3",
    "R": "orbit_class like '%LEO%' and trend_m_day > thr.rise",
}
CALIB_Q = 0.9999


def build_events(con, metrics: Path, work: Path, year: int) -> Path:
    m = metrics.as_posix() + "/*.parquet"
    out = work / f"events_{year}.parquet"
    # Exact percentiles (quantile_cont), one orbit class at a time to stay inside the memory limit. An approximate
    # quantile (approx_quantile, a t-digest) is not deterministic and at the 99.99th percentile was off by up to 25
    # times on 2019 (650-1000 km: 2,077 against an exact 78), so it must not set a threshold.
    classes = [r[0] for r in con.execute(f"select distinct orbit_class from read_parquet('{m}') order by 1").fetchall()]
    con.execute("drop table if exists thr")
    con.execute("""create table thr (orbit_class varchar, calib_objects bigint, k3 double, k5 double, q3 double,
        q5 double, t3 double, ti3 double, ti5 double, rise double)""")
    for cls in classes:
        con.execute(f"""
        insert into thr
        select orbit_class, count(distinct id) as calib_objects,
          quantile_cont(pstep3_m / sa_m, {CALIB_Q}) as k3,
          quantile_cont(pstep5_m / sa_m, {CALIB_Q}) as k5,
          quantile_cont(pstep3_m / qa_m, {CALIB_Q}) as q3,
          quantile_cont(pstep5_m / qa_m, {CALIB_Q}) as q5,
          quantile_cont(pstep3_m, {CALIB_Q}) as t3,
          quantile_cont(pstep3_i, {CALIB_Q}) as ti3,
          quantile_cont(pstep5_i, {CALIB_Q}) as ti5,
          quantile_cont(trend_m_day, {CALIB_Q}) as rise
        from read_parquet('{m}')
        where object_type in ('DEBRIS', 'ROCKET BODY') and id % 2 = 0 and n_pairs >= {MIN_PAIRS}
          and orbit_class = '{cls}'
        group by orbit_class
        """)
    con.execute(f"copy thr to '{(work / f'thresholds_{year}.parquet').as_posix()}' (format parquet)")
    unions = " union all ".join(
        f"select '{name}' as rule, x.* from read_parquet('{m}') x join thr using (orbit_class) where {cond}"
        for name, cond in RULES.items()
    )
    con.execute(f"""
        copy (
          with u as ({unions}),
          g as (
            select *, case when t - lag(t) over (partition by rule, id order by t) <= {GROUP_DAYS} then 0 else 1 end
              as new_event
            from u
          ),
          h as (
            select *, sum(new_event) over (partition by rule, id order by t rows unbounded preceding) as event_no
            from g
          )
          select rule, id, event_no, any_value(orbit_class) as orbit_class, any_value(object_type) as object_type,
            any_value(object_name) as object_name, any_value(n_pairs) as n_pairs,
            arg_max(prev2_epoch, abs(r_a_m)) as window_start_padded,
            arg_max(prev_epoch, abs(r_a_m)) as jump_from, arg_max(epoch, abs(r_a_m)) as jump_to,
            arg_max(epoch - prev2_epoch, abs(r_a_m)) as window_padded,
            arg_max(step3_m, abs(r_a_m)) as step_a_m, max(abs(r_a_m)) as max_pair_change_m,
            max(trend_m_day) as max_trend_m_day,
            any_value(sa_m) as sigma_a_m, any_value(qa_m) as q99_a_m,
            bool_or(padded or prev_padded) as touches_padded, count(*) as n_flagged_sets
          from h group by rule, id, event_no
        ) to '{out.as_posix()}' (format parquet)
    """)
    return out


def report(con, work: Path, year: int, pairs: Path, noise: Path, metrics: Path, events: Path) -> str:
    p, n, m, ev = (pairs.as_posix(), noise.as_posix() + "/*.parquet", metrics.as_posix() + "/*.parquet",
                   events.as_posix())
    thr = (work / f"thresholds_{year}.parquet").as_posix()
    kind = KIND_SQL
    parts = [f"# Manoeuvre-detection noise, element sets with epochs in {year}\n"]
    parts.append(md(con, f"""
        with d as (select padded, t - lag(t) over (partition by id order by t) as dt, id from read_parquet('{m}'))
        select count(*) as element_sets, count(distinct id) as objects,
          round(100 * avg(padded::int), 1) as pct_padded,
          round(median(dt) * 24, 2) as median_gap_h,
          round(quantile_cont(dt, 0.9) * 24, 1) as p90_gap_h
        from d""", "Input (read from the metrics files, so the sets and pairs files can be deleted)"))
    parts.append(md(con, f"""
        select orbit_class, count(*) as objects,
          quantile_cont(sigma_a_m, 0.1) as sa_p10_m, median(sigma_a_m) as sa_p50_m,
          quantile_cont(sigma_a_m, 0.9) as sa_p90_m, median(q99_a_m) as q99_p50_m,
          median(sigma_i_deg) as si_p50_deg, quantile_cont(sigma_i_deg, 0.9) as si_p90_deg,
          median(sigma_e) as se_p50, median(sigma_raan_deg) as sraan_p50_deg,
          median(decay_m_day) as trend_p50_m_day, quantile_cont(decay_m_day, 0.1) as trend_p10_m_day,
          median(dt_med_h) as gap_p50_h
        from read_parquet('{n}') where n_pairs >= {MIN_PAIRS}
        group by 1 order by 1""",
        f"Noise per object (robust sigma of consecutive changes), objects with >= {MIN_PAIRS} pairs"))
    parts.append(md(con, f"""
        select orbit_class, {kind} as kind, count(*) as objects,
          median(sigma_a_m) as sa_p50_m, quantile_cont(sigma_a_m, 0.9) as sa_p90_m,
          median(sigma_i_deg) as si_p50_deg
        from read_parquet('{n}') where n_pairs >= {MIN_PAIRS}
        group by all order by 1, 2""", "Noise by object kind"))
    # Exact tail percentiles hold every value in memory: one orbit class (and one pair type) at a time.
    con.execute("drop table if exists tails")
    con.execute("drop table if exists padded_pairs")
    classes = [r[0] for r in con.execute(f"select distinct orbit_class from read_parquet('{m}') order by 1").fetchall()]
    con.execute("""create table tails (orbit_class varchar, object_type varchar, abs_change_p50_m double,
        p99_m double, p999_m double, p9999_m double, z_p99 double, z_p9999 double)""")
    for cls in classes:
        con.execute(f"""
        insert into tails
        with q as (
          select orbit_class, object_type,
            quantile_cont(abs(r_a_m), [0.5, 0.99, 0.999, 0.9999]) as qa, quantile_cont(z1, [0.99, 0.9999]) as qz
          from read_parquet('{m}') where n_pairs >= {MIN_PAIRS} and r_a_m is not null
            and object_type in ('PAYLOAD', 'DEBRIS', 'ROCKET BODY') and orbit_class = '{cls}'
          group by all
        )
        select orbit_class, object_type, qa[1] as abs_change_p50_m, qa[2] as p99_m, qa[3] as p999_m,
          qa[4] as p9999_m, qz[1] as z_p99, qz[2] as z_p9999
        from q
        """)
    parts.append(md(con, "select * from tails order by 1, 2",
        "Tails: detrended consecutive change in semi-major axis (heavy-tailed, not Gaussian)"))
    pair_sql = ("case when padded and prev_padded then 'both padded' "
                "when not padded and not prev_padded then 'both checked' else 'mixed' end")
    for i, kind_ in enumerate(["both padded", "both checked", "mixed"]):
        verb = "create table padded_pairs as" if i == 0 else "insert into padded_pairs"
        con.execute(f"""
        {verb}
        with q as (
          select '{kind_}' as pair, count(*) as pairs, quantile_cont(abs(r_a_m), [0.5, 0.999]) as qa,
            quantile_cont(pstep3_m, 0.9999) as pstep3_p9999_m
          from read_parquet('{m}')
          where orbit_class like '%LEO%' and object_type in ('DEBRIS', 'ROCKET BODY') and r_a_m is not null
            and {pair_sql} = '{kind_}'
        )
        select pair, pairs, qa[1] as abs_change_p50_m, qa[2] as p999_m, pstep3_p9999_m from q
        """)
    parts.append(md(con, "select * from padded_pairs order by 1",
                     "Padded vs checked pairs (LEO debris and rocket bodies)"))
    parts.append(md(con, f"select * from read_parquet('{thr}') order by 1",
                     f"Calibrated thresholds ({CALIB_Q:.2%} of even-numbered debris and rocket bodies)"))
    parts.append(md(con, f"""
        with obj as (
          select orbit_class,
            case when object_type = 'PAYLOAD' then 'payload'
                 when object_type in ('DEBRIS', 'ROCKET BODY') and id % 2 = 1 then 'debris/RB held out'
                 when object_type in ('DEBRIS', 'ROCKET BODY') then 'debris/RB calibration' end as kind,
            count(*) as objects
          from read_parquet('{n}') where n_pairs >= {MIN_PAIRS} group by all
        ),
        e as (
          select rule, orbit_class,
            case when object_type = 'PAYLOAD' then 'payload'
                 when object_type in ('DEBRIS', 'ROCKET BODY') and id % 2 = 1 then 'debris/RB held out'
                 when object_type in ('DEBRIS', 'ROCKET BODY') then 'debris/RB calibration' end as kind,
            count(*) as events, count(distinct id) as objects_flagged
          from read_parquet('{ev}') where n_pairs >= {MIN_PAIRS} group by all
        )
        select e.rule, e.orbit_class, e.kind, obj.objects, e.events,
          round(e.events / obj.objects, 3) as events_per_object_year,
          round(100.0 * e.objects_flagged / obj.objects, 1) as pct_objects_flagged
        from e join obj using (orbit_class, kind)
        where e.kind is not null and e.kind <> 'debris/RB calibration'
        order by e.rule, e.orbit_class, e.kind""", "Candidate rules: events per object-year"))
    parts.append(md(con, f"""
        select rule, count(*) as events, round(100 * avg(touches_padded::int), 1) as pct_touching_padded,
          median(abs(step_a_m)) as median_abs_step_m,
          median(epoch(window_padded) / 3600) as median_window_h,
          quantile_cont(epoch(window_padded) / 3600, 0.9) as p90_window_h
        from read_parquet('{ev}') group by 1 order by 1""", "Events overall"))
    parts.append(md(con, f"""
        select rule, strftime(window_start_padded, '%Y-%m-%d %H:%M') as window_start,
          strftime(jump_from, '%m-%d %H:%M') as jump_from, strftime(jump_to, '%m-%d %H:%M') as jump_to,
          round(step_a_m) as step_a_m, round(max_pair_change_m) as max_pair_change_m, round(sigma_a_m, 1) as sigma_m,
          round(abs(step_a_m) / sigma_a_m) as z, round(q99_a_m) as q99_m
        from read_parquet('{ev}') where id = 25544 and rule in ('K3', 'Q3', 'C3') order by rule, jump_to""",
        "ISS (25544) events under the calibrated rules"))
    parts.append(md(con, f"""
        select rule, count(*) as events from read_parquet('{ev}') where id = 25544 group by 1 order by 1""",
        "ISS event count per rule"))
    parts.append(md(con, f"""
        select rule, count(*) as events, count(distinct id) as satellites,
          sum((step_a_m > 0)::int) as raising, sum((step_a_m < 0)::int) as lowering,
          strftime(min(jump_to), '%m-%d') as first, strftime(max(jump_to), '%m-%d') as last
        from read_parquet('{ev}') where object_name like 'STARLINK%' group by 1 order by 1""",
        "Starlink events (objects named STARLINK in the year)"))
    parts.append(md(con, f"""
        select rule, orbit_class, count(*) as events,
          quantile_cont(abs(step_a_m) / sigma_a_m, 0.5) as z_p50,
          quantile_cont(abs(step_a_m), 0.1) as abs_step_p10_m, quantile_cont(abs(step_a_m), 0.5) as abs_step_p50_m,
          quantile_cont(epoch(window_padded) / 3600, 0.5) as window_p50_h
        from read_parquet('{ev}') where object_type = 'PAYLOAD' and rule in ('K3', 'Q3', 'C3')
        group by all order by 1, 2""", "Payload events: size and window (what the UI would state)"))
    text = "\n".join(parts)
    (work / f"report_{year}.md").write_text(text, encoding="utf-8")
    return text


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, required=True)
    ap.add_argument("--catalogue", type=Path, required=True)
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--work", type=Path, required=True)
    steps = ["sets", "pairs", "noise", "metrics", "events", "report"]
    ap.add_argument("--from-step", choices=steps, default="sets")
    ap.add_argument("--memory-limit", default="512MB")
    ap.add_argument("--threads", type=int, default=2)
    args = ap.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    con = connect(args.work, args.memory_limit, args.threads)
    start = steps.index(args.from_step)
    y, w = args.year, args.work
    # sets and pairs are files; noise and metrics are folders of per-bucket files
    sets, pairs, noise, metrics, events = (w / f"{s}_{y}.parquet" for s in steps[:5])
    t0 = time.time()
    for i, (name, fn) in enumerate([
        ("sets", lambda: build_sets(con, args.store, args.catalogue, y, w)),
        ("pairs", lambda: build_pairs(con, sets, w, y)),
        ("noise", lambda: build_noise(con, pairs, w, y)),
        ("metrics", lambda: build_metrics(con, pairs, noise, w, y)),
        ("events", lambda: build_events(con, metrics, w, y)),
    ]):
        if start <= i:
            fn()
            print(f"{name} done {time.time() - t0:.0f}s", flush=True)
    print(report(con, w, y, pairs, noise, metrics, events))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

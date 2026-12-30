"""Orbit history and manoeuvre products for the app (D-102, D-092, D-106).

Reads the write-once orbit-history store (D-087: `orbit_history/<source>/year=YYYY/month=MM/*.parquet`) and writes:

* derived store products, write-once, one file per closed month (`orbit_history/_derived/...`):
  - `daily/year=YYYY/month=MM/daily.parquet`: one row per object per UTC day (mean height, lowest perigee, highest
    apogee, mean inclination, number of sets, whether any set came from the 2026 SatChecker fill);
  - `noise/<YYYY-MM>.parquet`: each object's noise (D-092 item 2) over the 365 days to the end of that month, and its
    orbit class from its median elements over the same days;
  - `manoeuvre_events/year=YYYY/month=MM/events.parquet`: every likely manoeuvre (D-092's K3 rule with the accepted
    thresholds) whose new orbit first shows in that month, payloads only.
* app files (`app/history/`, published by infra/state/sattrack_state.py after the run's commit):
  - `frozen/<satcat_id>.json.br`: an object's whole daily history to the end of the last closed month, with its
    manoeuvres; rewritten only in the month after a month closes;
  - `recent/<n>.json.br`, n = satcat_id % 128: every object's days after the frozen files' `through` date;
  - `recent_manoeuvres.json.br` / `.json.gz`: likely manoeuvres of the last 30 days, payloads in shown classes only;
  - `index.json`: the build stamp the app checks (written last).

Everything is deterministic: the same store and the same reference table give the same bytes (JSON with sorted keys,
fixed Brotli settings, no wall-clock time in the bytes except `generated_at`, which the caller passes in).

Nothing here talks to S3: the caller gives local folders. The pipeline stage (run_pipeline.py) fetches the months it
needs into a local cache first (`fetch_months`), and the state script uploads the outputs.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import brotli
import duckdb

from sattrack_ingest.citation import with_citation
from sattrack_ingest.config import REFERENCE_DIR

RE_KM = 6378.135  # WGS-72, as SGP4 and Space-Track's derived fields use (D-092)
GROUP_DAYS = 1.5  # D-092 item 6: flags less than 1.5 days apart are one event
WINDOW_LEAD_HOURS = 24  # D-092 item 6: the window starts 24 h before the last set showing the old orbit
MIN_PAIRS = 30  # D-092 item 2: fewer pairs take the class median
NOISE_DAYS = 365  # D-092 item 2: noise over the surrounding 365 days (forward: the trailing 365)
RECENT_MANOEUVRE_DAYS = 30  # D-102 product 1: the last 30 days
RECENT_BLOCKS = 128  # D-102: recent blocks by satcat_id % 128
ANALYST_LOW, ANALYST_HIGH = 80000, 89999  # D-087 decision 14: analyst objects left out
BROTLI_QUALITY = 11   # the small recent-manoeuvres file
FILE_QUALITY = 5      # frozen files and recent blocks: 1.2 ms a file against 68 ms at 11, for about 1.5 times the
                      # bytes (measured on 300 real frozen files, 18 Dec 2026; D-106)
SCHEMA = 1
EVENTS_FROM_YEAR = 2004  # the bootstrap writes events and calibration from 2004 (D-092's span); earlier years are
                         # not calibrated yet (#200), so they have no per-year row and are not shown (fail closed)
MIN_HELDOUT_OBJECTS = 100  # D-092 item 4's minimum of 100 objects, applied to the held-out sample (odd NORAD
                           # numbers) a by-year precision is measured on: fewer, and the year is not shown

# Precedence between the store's sources (D-096): the first one listed wins. Space-Track's yearly files, then our own
# capture, then the 2026 SatChecker fill; a SatChecker row is dropped for any object-year the yearly files hold.
SOURCES = ("spacetrack_gp_history", "spacetrack_gp", "satchecker_spacetrack")
SATCHECKER = "satchecker_spacetrack"

THRESHOLDS_CSV = Path(__file__).resolve().parents[2] / "reference" / "manoeuvre_thresholds.csv"
PRECISION_BY_YEAR_CSV = "manoeuvre_precision_by_year.csv"
PRECISION_BY_YEAR_PATH = REFERENCE_DIR / PRECISION_BY_YEAR_CSV   # kept in the bucket (D-136)

ATTRIBUTION = ["Orbital data: USSPACECOM via Space-Track.org"]
CAUTION = "Public element sets must not be used for conjunction (collision) assessment."
# D-096: wherever 2026 values from the SatChecker fill are shown, both lines below, verbatim.
SATCHECKER_CREDIT = ("2026 element sets: USSPACECOM via Space-Track.org, retrieved through the IAU CPS SatHub "
                     "SatChecker")
SATCHECKER_ACKNOWLEDGEMENT = (
    "This research made use of data and/or services provided by the International Astronomical Union Centre for the "
    "Protection of the Dark and Quiet Sky (IAU CPS) SatHub. The development of SatChecker has been supported by the "
    "National Science Foundation (NSF) under grant numbers: AST 2332735 and AST 2332736. SatChecker is hosted at the "
    "NSF NOIRLab. Any opinions, findings, and conclusions or recommendations expressed in this material are those of "
    "the author(s) and do not necessarily reflect the views of the NSF, IAU, NSF NOIRLab, SKAO, ESO, or any host or "
    "member institution of the IAU CPS.")

# D-092's orbit classes, from an object's median elements (same boundaries as scripts/analysis/manoeuvre_noise.py).
CLASS_SQL = """
case
  when e_med >= 0.1 then 'HEO'
  when n_med between 0.9 and 1.1 then 'GEO'
  when h_med < 650 then 'LEO < 650 km'
  when h_med < 1000 then 'LEO 650-1000 km'
  when h_med < 2000 then 'LEO 1000-2000 km'
  else 'MEO'
end
"""
CLASSES = ("LEO < 650 km", "LEO 650-1000 km", "LEO 1000-2000 km", "MEO", "GEO", "HEO")


# --------------------------------------------------------------------------------------------- thresholds
@dataclass(frozen=True)
class Band:
    orbit_class: str
    k: float
    inclination_deg: float
    show: str                      # "always", "never" or "by_year" (D-092 item 8: only years at min_precision)
    min_precision: float
    false_per_object_year: float   # pooled figures over calibrated_from-present, for the record
    payload_per_object_year: float
    precision: float
    calibrated_from: int = 2004    # "always" holds from this year; earlier years go by the per-year table
    years: tuple = ()              # (year, false, payload, precision, heldout_objects) per-year rows

    def year_row(self, year: int):
        return next((r for r in self.years if r[0] == year), None)

    def year_passes(self, year: int) -> bool:
        """The year's measured precision reaches min_precision on at least MIN_HELDOUT_OBJECTS held-out objects."""
        row = self.year_row(year)
        return row is not None and row[4] >= MIN_HELDOUT_OBJECTS and row[3] >= self.min_precision

    def shown_in(self, year: int) -> bool:
        """Whether this band's manoeuvres are shown for `year`. "never": no year. "always": every year from
        calibrated_from (D-092's pooled span); before it, like "by_year": only a year the per-year table measures at
        min_precision (none yet: earlier years are #200, so manoeuvres before 2004 are hidden). "by_year": only years whose measured precision reaches min_precision on enough held-out objects. A
        year missing from the table (too little data, or the new year before the yearly refresh) is not shown:
        fail closed."""
        if self.show == "never":
            return False
        if self.show == "always" and year >= self.calibrated_from:
            return True
        return self.year_passes(year)

    def figures_for(self, year: int) -> tuple[float, float, float, int | None]:
        """(false per object-year, payload per object-year, precision, measured year) to state on the page for
        `year`: that year's measured row from the per-year table when it has one, for every band (owner, 18 Dec 2026:
        state the measured rate, e.g. LEO < 650 km 0.120 and 94% in 2026), else the pooled figures of the threshold
        table, with no year."""
        row = self.year_row(year)
        return (row[1], row[2], row[3], row[0]) if row else (self.false_per_object_year,
                                                             self.payload_per_object_year, self.precision, None)


SHOW_VALUES = {"true": "always", "false": "never", "by_year": "by_year"}


def load_thresholds(path: Path | None = None, by_year: Path | None = None,
                    require_years: bool = True) -> tuple[dict[str, Band], str]:
    """The accepted threshold table (D-092), with the per-class, per-year precision table, and their version
    (the SHA-256 of both files' bytes, first 12 hex digits).

    Fails (ValueError) unless every class is present exactly once with sensible values, and every by_year class has
    rows in the per-year table: no table, no manoeuvres. `require_years=False` (the bootstrap, which writes that
    table) accepts a missing per-year table; nothing is shown by year then."""
    path = path or THRESHOLDS_CSV
    by_year = by_year or PRECISION_BY_YEAR_PATH
    raw = path.read_bytes()
    raw_years = by_year.read_bytes() if by_year.exists() or require_years else b""
    years: dict[str, list[tuple]] = {}
    for row in csv.DictReader(raw_years.decode("utf-8").splitlines()):
        if row["orbit_class"] not in CLASSES:
            raise ValueError(f"precision table: unexpected class {row['orbit_class']!r}")
        prec = float(row["precision"]) if row["precision"] not in ("", None) else float("nan")
        years.setdefault(row["orbit_class"], []).append(
            (int(row["year"]), float(row["false_per_object_year"]), float(row["payload_per_object_year"]), prec,
             int(row["heldout_objects"])))
    bands: dict[str, Band] = {}
    for row in csv.DictReader(raw.decode("utf-8").splitlines()):
        cls = row["orbit_class"]
        if cls not in CLASSES or cls in bands:
            raise ValueError(f"threshold table: unexpected or repeated class {cls!r}")
        show = SHOW_VALUES.get(row["shown"].strip().lower())
        if show is None:
            raise ValueError(f"threshold table: shown must be true, false or by_year for {cls}")
        band = Band(cls, float(row["k"]), float(row["inclination_deg"]), show, float(row["min_precision"]),
                    float(row["false_per_object_year"]), float(row["payload_per_object_year"]),
                    float(row["precision"]), int(row["calibrated_from"]), tuple(sorted(years.get(cls, []))))
        if band.k <= 0 or band.inclination_deg <= 0 or not 0 <= band.precision <= 1 \
                or not 0 < band.min_precision <= 1:
            raise ValueError(f"threshold table: bad values for {cls}")
        if show == "by_year" and not band.years and require_years:
            raise ValueError(f"precision table: no rows for {cls}, which is shown by year")
        bands[cls] = band
    if set(bands) != set(CLASSES):
        raise ValueError("threshold table: missing classes " + ", ".join(sorted(set(CLASSES) - set(bands))))
    return bands, hashlib.sha256(raw + b"\n" + raw_years).hexdigest()[:12]


def shown_sql(bands: dict[str, Band], cls: str = "orbit_class", ts: str = "window_end") -> str:
    """A SQL condition keeping only manoeuvres in a shown band and year (D-092 items 8 and 9). Deterministic: built
    from the tables, nothing hard-coded."""
    parts = []
    for b in sorted(bands.values(), key=lambda x: x.orbit_class):
        if b.show == "never":
            continue
        ok = sorted(y for y, *_ in b.years if b.shown_in(y) and (b.show == "by_year" or y < b.calibrated_from))
        conds = ([f"year({ts}) >= {b.calibrated_from}"] if b.show == "always" else []) + \
                ([f"year({ts}) in ({', '.join(map(str, ok))})"] if ok else [])
        if conds:
            parts.append(f"({cls} = {b.orbit_class!r} and ({' or '.join(conds)}))")
    return "(" + " or ".join(parts) + ")" if parts else "false"


# --------------------------------------------------------------------------------------------- months and files
def months_between(first: date, last: date) -> list[tuple[int, int]]:
    """Every (year, month) from first's month to last's month, inclusive."""
    out, y, m = [], first.year, first.month
    while (y, m) <= (last.year, last.month):
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def month_end(y: int, m: int) -> date:
    """The last day of a month."""
    return (date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)) - timedelta(days=1)


def last_closed_month(today: date) -> tuple[int, int]:
    """The last calendar month that has ended before `today`."""
    first = today.replace(day=1) - timedelta(days=1)
    return first.year, first.month


def store_files(store: Path, months: list[tuple[int, int]]) -> dict[str, list[Path]]:
    """The store's Parquet files for these months, per source (only sources and months that exist)."""
    out: dict[str, list[Path]] = {}
    for src in SOURCES:
        files = []
        for y, m in months:
            files += sorted((store / src / f"year={y}" / f"month={m:02d}").glob("*.parquet"))
        if files:
            out[src] = files
    return out


def _paths_sql(files: list[Path]) -> str:
    return "[" + ", ".join("'" + f.as_posix().replace("'", "''") + "'" for f in files) + "]"


# --------------------------------------------------------------------------------------------- element sets
def load_sets(con, store: Path, months: list[tuple[int, int]], table: str = "sets") -> int:
    """Create `table` with every element set whose epoch falls in these months (consecutive, in order), one row per
    (satcat_id, epoch), after D-096's
    precedence and without analyst objects. Returns the row count (0 when the store holds nothing for the months).

    Columns: satcat_id, epoch, t (days since 1970), a (semi-major axis, km), e, i (deg), n (rev/day),
    apogee_km, perigee_km (heights, Space-Track's APOAPSIS and PERIAPSIS), src."""
    # A file's partition is the month it was kept (our capture) or the epoch's month (the yearly files), so a set can
    # sit in the partition next to its epoch's month: read the neighbouring months too, then keep only the epochs
    # inside the months asked for.
    files = {}
    if months:
        lo, hi = date(*months[0], 1), month_end(*months[-1])
        files = store_files(store, months_between(lo - timedelta(days=1), hi + timedelta(days=1)))
    if not files:
        con.execute(f"create or replace temp table {table} (satcat_id integer, epoch timestamp, t double, a double, "
                    "e double, i double, n double, apogee_km double, perigee_km double, src varchar)")
        return 0
    parts = []
    for rank, src in enumerate(SOURCES):
        if src in files:
            parts.append(f"""
                select NORAD_CAT_ID::integer as satcat_id, EPOCH::timestamp as epoch, SEMIMAJOR_AXIS::double as a,
                       ECCENTRICITY::double as e, INCLINATION::double as i, MEAN_MOTION::double as n,
                       APOAPSIS::double as apogee_km, PERIAPSIS::double as perigee_km,
                       '{src}' as src, {rank} as src_rank
                from read_parquet({_paths_sql(files[src])}, union_by_name = true)
                where NORAD_CAT_ID is not null and EPOCH is not null
                  and EPOCH >= '{lo.isoformat()}' and EPOCH < '{(hi + timedelta(days=1)).isoformat()}'
                  and (NORAD_CAT_ID < {ANALYST_LOW} or NORAD_CAT_ID > {ANALYST_HIGH})""")
    con.execute(f"""
        create or replace temp table {table} as
        with u as ({' union all '.join(parts)}),
        yearly as (
          select distinct satcat_id, year(epoch) as y from u where src = 'spacetrack_gp_history'
        ),
        kept as (
          select u.* from u
          left join yearly on u.src = '{SATCHECKER}' and yearly.satcat_id = u.satcat_id and yearly.y = year(u.epoch)
          where yearly.satcat_id is null
        ),
        one as (
          select *, row_number() over (partition by satcat_id, epoch order by src_rank) as rn from kept
        )
        select satcat_id, epoch, epoch(epoch) / 86400.0 as t, a, e, i, n, apogee_km, perigee_km, src
        from one where rn = 1 and a is not null
    """)
    return con.execute(f"select count(*) from {table}").fetchone()[0]


# --------------------------------------------------------------------------------------------- daily summary
def build_daily(con, sets: str = "sets", table: str = "daily") -> int:
    """One row per object per UTC day from `sets` (D-102's daily summary). Returns the row count."""
    con.execute(f"""
        create or replace temp table {table} as
        select satcat_id, cast(epoch as date) as day,
               avg((apogee_km + perigee_km) / 2) as mean_height_km,
               min(perigee_km) as min_perigee_km,
               max(apogee_km) as max_apogee_km,
               avg(i) as mean_inclination_deg,
               count(*)::integer as sets,
               bool_or(src = '{SATCHECKER}') as from_satchecker
        from {sets}
        group by satcat_id, cast(epoch as date)
    """)
    return con.execute(f"select count(*) from {table}").fetchone()[0]


# --------------------------------------------------------------------------------------------- detection (D-092)
def _pairs_sql(sets: str, where: str) -> str:
    """Per element set: its change from the previous set, detrended (D-092's method, as manoeuvre_noise.py)."""
    return f"""
        with w as (
          select satcat_id, epoch, t, a, i, e, n, apogee_km, perigee_km,
                 lag(epoch) over o as prev_epoch, lag(t) over o as prev_t, lag(a) over o as prev_a
          from {sets} where {where}
          window o as (partition by satcat_id order by t)
        ),
        r as (
          select *, t - prev_t as dt, a - prev_a as da,
                 case when t - prev_t >= 0.05 then (a - prev_a) / (t - prev_t) end as rate_a
          from w
        ),
        m as (
          select *, median(rate_a) over (partition by satcat_id order by t
                                         rows between 10 preceding and 10 following) as rate_med
          from r
        )
        select satcat_id, epoch, prev_epoch, t, a, i, e, n, apogee_km, perigee_km, dt,
               da - rate_med * dt as r_a,
               a - sum(coalesce(rate_med * dt, 0)) over (partition by satcat_id order by t
                                                         rows unbounded preceding) as a_d
        from m
    """


def build_noise(con, sets: str = "sets", table: str = "noise", buckets: int = 8) -> int:
    """Each object's noise and orbit class from `sets` (D-092 item 2): sigma_a_km = 1.4826 x MAD of the detrended
    consecutive change in a, n_pairs, and the class from its median elements. One bucket of objects at a time,
    because medians do not spill. Returns the number of objects."""
    con.execute(f"create or replace temp table {table} (satcat_id integer, orbit_class varchar, n_pairs integer, "
                "sigma_a_km double)")
    for b in range(buckets):
        con.execute(f"""
            insert into {table}
            with p as ({_pairs_sql(sets, f'satcat_id % {buckets} = {b}')}),
            o as (
              select satcat_id, median(a) - {RE_KM} as h_med, median(e) as e_med, median(n) as n_med,
                     count(r_a)::integer as n_pairs, 1.4826 * mad(r_a) as sigma_a_km
              from p group by satcat_id
            )
            select satcat_id, {CLASS_SQL} as orbit_class, n_pairs, sigma_a_km from o
        """)
    return con.execute(f"select count(*) from {table}").fetchone()[0]


EVENTS_COLUMNS = ("satcat_id integer, orbit_class varchar, window_start timestamp, window_end timestamp, "
                  "height_change_km double, size_uncertainty_km double, inclination_change_deg double, "
                  "height_before_km double, height_after_km double, trigger varchar, sigma_a_km double, "
                  "n_flagged_sets integer")


def create_events_table(con, table: str = "events") -> None:
    con.execute(f"create or replace temp table {table} ({EVENTS_COLUMNS})")


def detect(con, bands: dict[str, Band], *, sets: str = "sets", noise: str = "noise", catalogue: str | None = None,
           detect_from: datetime | None = None, table: str = "events", buckets: int = 8,
           population: str = "payload") -> int:
    """Likely manoeuvres in `sets` by D-092's K3 rule with the accepted per-class k and inclination value.

    A set is flagged when it and the next 2 sets all sit beyond the median of the 3 sets before, on one side, by more
    than k x the object's sigma (detrended semi-major axis), or the same on inclination by more than the class's
    inclination value. Flags less than 1.5 days apart are one event; its window runs from 24 hours before the last set
    showing the old orbit to the first set showing the new one; its size is the median of the 3 sets after minus the
    median of the 3 before.

    `noise` gives each object's sigma and class (from the same sets for a calendar-year build, or a monthly table
    covering the trailing 365 days for a forward run). Sigma is floored at the class's 10th percentile; an object
    with fewer than 30 pairs, or missing from `noise`, takes its class median (and its class from `sets`).

    `catalogue` (optional) is a table (satcat_id, object_type, object_name, operator_group_name, owner_country):
    when given, only payloads are kept (a step on debris or a rocket body is never a manoeuvre, D-092 item 8);
    with population="heldout", only debris and rocket bodies with odd NORAD numbers instead: D-092's held-out
    objects that cannot manoeuvre, whose "events" measure the false-alarm rate (calibration only, never published).
    (Objects of unknown type are in neither population; counting them as non-payloads is #200.)
    `detect_from`: keep only events whose window ends at or after it. Returns the number of events."""
    con.execute(f"""
        create or replace temp table _bands as select * from (values {', '.join(
            f"('{b.orbit_class}', {b.k}, {b.inclination_deg})" for b in bands.values())})
        as v(orbit_class, k, inclination_deg)
    """)
    con.execute(f"""
        create or replace temp table _cls as
        select orbit_class, median(sigma_a_km) as cls_sa, quantile_cont(sigma_a_km, 0.1) as floor_sa
        from {noise} where n_pairs >= {MIN_PAIRS} and sigma_a_km > 0 group by orbit_class
    """)
    create_events_table(con, table)
    keep_from = f"and window_end >= '{detect_from.strftime('%Y-%m-%d %H:%M:%S')}'" if detect_from else ""
    if population not in ("payload", "heldout"):
        raise ValueError(f"unknown population {population!r}")
    who = ("object_type = 'PAYLOAD'" if population == "payload"
           else "object_type in ('DEBRIS', 'ROCKET BODY') and satcat_id % 2 = 1")
    payloads = f"and satcat_id in (select satcat_id from {catalogue} where {who})" if catalogue else ""
    for b in range(buckets):
        con.execute(f"""
            insert into {table}
            with p as ({_pairs_sql(sets, f'satcat_id % {buckets} = {b} ' + payloads)}),
            own as (
              select satcat_id, median(a) - {RE_KM} as h_med, median(e) as e_med, median(n) as n_med
              from p group by satcat_id
            ),
            sig as (
              select own.satcat_id, coalesce(nz.orbit_class, {CLASS_SQL.replace(chr(10), ' ')}) as orbit_class,
                     nz.n_pairs, nz.sigma_a_km
              from own left join {noise} nz using (satcat_id)
            ),
            s as (
              select sig.satcat_id, sig.orbit_class,
                     case when sig.n_pairs >= {MIN_PAIRS} and sig.sigma_a_km > 0
                          then greatest(sig.sigma_a_km, coalesce(c.floor_sa, 0)) else c.cls_sa end as sa,
                     bd.k, bd.inclination_deg
              from sig left join _cls c using (orbit_class) join _bands bd using (orbit_class)
            ),
            w as (
              select p.*, s.orbit_class, s.sa, s.k, s.inclination_deg,
                     median(a_d) over pre as a_pre, count(a_d) over pre as n_pre,
                     min(a_d) over f3 as a_min3, max(a_d) over f3 as a_max3, count(a_d) over f3 as n3,
                     median(a_d) over f3 as a_post3,
                     median(i) over pre as i_pre, min(i) over f3 as i_min3, max(i) over f3 as i_max3,
                     median(i) over f3 as i_post3,
                     median((apogee_km + perigee_km) / 2) over pre as h_pre,
                     median((apogee_km + perigee_km) / 2) over f3 as h_post3
              from p join s using (satcat_id)
              window pre as (partition by p.satcat_id order by t rows between 3 preceding and 1 preceding),
                     f3 as (partition by p.satcat_id order by t rows between current row and 2 following)
            ),
            mtr as (
              select *,
                     case when n_pre = 3 and n3 = 3 then greatest(a_min3 - a_pre, a_pre - a_max3) end as pstep3,
                     case when n_pre = 3 and n3 = 3 then greatest(i_min3 - i_pre, i_pre - i_max3) end as pstep3_i
              from w
            ),
            flg as (
              select *, pstep3 / sa > k as by_height, pstep3_i > inclination_deg as by_incl
              from mtr where sa > 0 and (pstep3 / sa > k or pstep3_i > inclination_deg)
            ),
            g as (
              select *, case when t - lag(t) over (partition by satcat_id order by t) <= {GROUP_DAYS} then 0 else 1 end
                        as new_event
              from flg
            ),
            h as (
              select *, sum(new_event) over (partition by satcat_id order by t rows unbounded preceding) as event_no
              from g
            ),
            ev as (
              select satcat_id, event_no, any_value(orbit_class) as orbit_class,
                     arg_max(prev_epoch, abs(r_a)) as jump_from, arg_max(epoch, abs(r_a)) as jump_to,
                     arg_max(a_post3 - a_pre, abs(r_a)) as step_km,
                     arg_max(i_post3 - i_pre, abs(r_a)) as di_deg,
                     arg_max(h_pre, abs(r_a)) as h_before, arg_max(h_post3, abs(r_a)) as h_after,
                     bool_or(by_height) as any_height, bool_or(by_incl) as any_incl,
                     any_value(sa) as sa, count(*)::integer as n_flagged
              from h group by satcat_id, event_no
            )
            select satcat_id, orbit_class,
                   jump_from - interval {WINDOW_LEAD_HOURS} hour as window_start, jump_to as window_end,
                   round(step_km, 3) as height_change_km, round(3 * sa, 3) as size_uncertainty_km,
                   round(di_deg, 4) as inclination_change_deg,
                   round(h_before, 1) as height_before_km, round(h_after, 1) as height_after_km,
                   case when any_height and any_incl then 'height and inclination'
                        when any_height then 'height' else 'inclination' end as trigger,
                   sa as sigma_a_km, n_flagged as n_flagged_sets
            from ev where jump_from is not null {keep_from}
        """)
    return con.execute(f"select count(*) from {table}").fetchone()[0]


# --------------------------------------------------------------------------------------------- app files
def _json(obj) -> bytes:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False, allow_nan=False, sort_keys=True).encode("utf-8")


def _br(body: bytes, quality: int = BROTLI_QUALITY) -> bytes:
    return brotli.compress(body, quality=quality, lgwin=22)


def _iso(ts) -> str | None:
    if ts is None:
        return None
    if isinstance(ts, datetime):
        return ts.replace(tzinfo=None).isoformat(timespec="seconds") + "Z"
    return ts.isoformat()


def _attribution(from_satchecker: bool) -> list[str]:
    return ATTRIBUTION + ([SATCHECKER_CREDIT, SATCHECKER_ACKNOWLEDGEMENT] if from_satchecker else [])


DAY_FIELDS = ("day", "mean_height_km", "min_perigee_km", "max_apogee_km", "mean_inclination_deg", "sets")
EVENT_FIELDS = ("window_start", "window_end", "orbit_class", "height_change_km", "size_uncertainty_km",
                "inclination_change_deg", "height_before_km", "height_after_km", "trigger")


def _columns(rows: list[tuple]) -> dict[str, list]:
    """Day rows (DAY_FIELDS + from_satchecker) as column arrays under the real field names."""
    cols: dict[str, list] = {f: [] for f in DAY_FIELDS}
    for r in rows:
        cols["day"].append(r[0].isoformat())
        cols["mean_height_km"].append(round(r[1], 2) if r[1] is not None else None)
        cols["min_perigee_km"].append(round(r[2], 2) if r[2] is not None else None)
        cols["max_apogee_km"].append(round(r[3], 2) if r[3] is not None else None)
        cols["mean_inclination_deg"].append(round(r[4], 4) if r[4] is not None else None)
        cols["sets"].append(int(r[5]))
    return cols


def _event_dict(r: tuple) -> dict:
    return {"window_start": _iso(r[0]), "window_end": _iso(r[1]), "orbit_class": r[2], "height_change_km": r[3],
            "size_uncertainty_km": r[4], "inclination_change_deg": r[5], "height_before_km": r[6],
            "height_after_km": r[7], "trigger": r[8]}


def partition_daily(con, files: list[Path], tmp: Path, *, through: date, buckets: int = 256,
                    per_pass: int = 32) -> Path:
    """Streaming passes over the daily files (days up to `through`) into `tmp/pass=K/bucket=N/` by
    satcat_id % buckets, so the frozen writer reads one bucket's small files at a time instead of holding the whole
    history (3.6 GB of parquet for 1959-2026) in memory or scanning it once per bucket. Each pass writes `per_pass`
    buckets with a small flush threshold, which bounds the writer's buffers (256 open partitions at once ran out of
    memory at a 350 MB cap)."""
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        con.execute("set partitioned_write_flush_threshold = 32768")
    except duckdb.Error:   # an older DuckDB without the setting: the per-pass split still bounds memory
        pass
    for k, lo in enumerate(range(0, buckets, per_pass)):
        hi = min(lo + per_pass, buckets)
        con.execute(f"""
            copy (select *, satcat_id % {buckets} as bucket from read_parquet({_paths_sql(files)})
                  where day <= '{through.isoformat()}' and satcat_id % {buckets} >= {lo}
                    and satcat_id % {buckets} < {hi})
            to '{(tmp / f"pass={k}").as_posix()}' (format parquet, partition_by (bucket), compression zstd)
        """)
    return tmp


def write_frozen(con, out_dir: Path, *, through: date, generated_at: str, thresholds_version: str,
                 bands: dict[str, Band], daily: str = "daily", events: str | None = "events", buckets: int = 256,
                 only_ids: set[int] | None = None, daily_dir: Path | None = None) -> dict:
    """One `frozen/<satcat_id>.json.br` per object with days up to `through`, plus its manoeuvres up to `through` in
    shown bands and years only (`shown_sql`): a hidden band's events stay in the derived files, never in app files.

    One bucket of objects at a time (satcat_id % buckets). Days come from the table `daily`, or from `daily_dir`
    (`partition_daily`'s output, same `buckets`). Each object's column arrays are built in DuckDB (values rounded
    there: heights to 0.01 km, inclination to 0.0001 deg), so Python only assembles one document per object.
    `only_ids` limits the objects (tests, samples). Returns {"files", "bytes"}."""
    folder = out_dir / "frozen"
    folder.mkdir(parents=True, exist_ok=True)
    n_files = n_bytes = 0
    for b in range(buckets):
        if daily_dir is not None:
            if not any(daily_dir.glob(f"pass=*/bucket={b}/*.parquet")):
                continue
            rel, cond = f"read_parquet('{daily_dir.as_posix()}/pass=*/bucket={b}/*.parquet')", "true"
        else:
            rel, cond = daily, f"satcat_id % {buckets} = {b}"
        rows = con.execute(f"""
            select satcat_id,
                   list(strftime(day, '%Y-%m-%d') order by day),
                   list(round(mean_height_km, 2) order by day),
                   list(round(min_perigee_km, 2) order by day),
                   list(round(max_apogee_km, 2) order by day),
                   list(round(mean_inclination_deg, 4) order by day),
                   list(sets::integer order by day),
                   coalesce(bool_or(from_satchecker), false)
            from {rel} where {cond} and day <= ?
            group by satcat_id order by satcat_id
        """, [through]).fetchall()
        evs: dict[int, list[dict]] = {}
        if events:
            for r in con.execute(f"""
                    select satcat_id, window_start, window_end, orbit_class, height_change_km, size_uncertainty_km,
                           inclination_change_deg, height_before_km, height_after_km, trigger
                    from {events} where satcat_id % {buckets} = {b} and cast(window_end as date) <= ?
                      and {shown_sql(bands)}
                    order by satcat_id, window_end""", [through]).fetchall():
                evs.setdefault(r[0], []).append(_event_dict(r[1:]))
        for sid, *cols, sc in rows:
            if only_ids is not None and sid not in only_ids:
                continue
            doc = {"dataset": "orbit_history_frozen", "schema": SCHEMA, "satcat_id": sid,
                   "through": through.isoformat(), "generated_at": generated_at,
                   "thresholds_version": thresholds_version,
                   "attribution": _attribution(bool(sc)), "caution": CAUTION,
                   "days": dict(zip(DAY_FIELDS, cols)), "manoeuvres": evs.get(sid, [])}
            body = _br(_json(doc), FILE_QUALITY)
            (folder / f"{sid}.json.br").write_bytes(body)
            n_files += 1
            n_bytes += len(body)
    return {"files": n_files, "bytes": n_bytes}


def write_recent_blocks(con, out_dir: Path, *, after: date, generated_at: str, daily: str = "daily") -> dict:
    """The 128 `recent/<n>.json.br` blocks: every object's days after `after`, grouped by satcat_id % 128.

    Every block is written, empty or not, so a block never goes stale. Returns {"files", "bytes", "rows"}."""
    folder = out_dir / "recent"
    folder.mkdir(parents=True, exist_ok=True)
    by_block: dict[int, dict[int, list[tuple]]] = {n: {} for n in range(RECENT_BLOCKS)}
    rows = con.execute(f"""
        select satcat_id, day, mean_height_km, min_perigee_km, max_apogee_km, mean_inclination_deg, sets,
               from_satchecker
        from {daily} where day > ? order by satcat_id, day
    """, [after]).fetchall()
    for r in rows:
        by_block[r[0] % RECENT_BLOCKS].setdefault(r[0], []).append(r)
    n_bytes = 0
    for n, objects in by_block.items():
        doc = {"dataset": "orbit_history_recent", "schema": SCHEMA, "block": n, "after": after.isoformat(),
               "generated_at": generated_at,
               "attribution": _attribution(any(r[7] for rs in objects.values() for r in rs)), "caution": CAUTION,
               "objects": {str(sid): _columns([r[1:7] for r in rs]) for sid, rs in sorted(objects.items())}}
        body = _br(_json(doc), FILE_QUALITY)
        (folder / f"{n}.json.br").write_bytes(body)
        n_bytes += len(body)
    return {"files": RECENT_BLOCKS, "bytes": n_bytes, "rows": len(rows)}


def recent_manoeuvres_doc(con, bands: dict[str, Band], *, now: datetime, generated_at: str, run_id: str | None,
                          thresholds_version: str, events: str = "events", catalogue: str = "catalogue",
                          from_satchecker: bool = False) -> dict:
    """Likely manoeuvres whose window ended in the last 30 days: payloads only, shown classes only, newest first
    (D-102 product 1, D-092 items 8 and 9). The envelope carries each shown band's measured false-alarm rate and
    precision for the page's confidence line."""
    since = now - timedelta(days=RECENT_MANOEUVRE_DAYS)
    years = range(since.year, now.year + 1)
    shown = [b for b in bands.values() if any(b.shown_in(y) for y in years)]
    rows = con.execute(f"""
        select e.satcat_id, c.object_name, c.operator_group_name, c.owner_country, e.window_start, e.window_end,
               e.orbit_class, e.height_change_km, e.size_uncertainty_km, e.inclination_change_deg,
               e.height_before_km, e.height_after_km, e.trigger
        from {events} e join {catalogue} c using (satcat_id)
        where c.object_type = 'PAYLOAD' and {shown_sql(bands, "e.orbit_class", "e.window_end")}
          and e.window_end >= ? and e.window_end <= ?
        order by e.window_end desc, e.satcat_id
    """, [since.replace(tzinfo=None), now.replace(tzinfo=None)]).fetchall()
    records = [{"satcat_id": r[0], "object_name": r[1], "operator_group_name": r[2], "owner_country": r[3],
                **_event_dict(r[4:])} for r in rows]
    return {"dataset": "recent_manoeuvres", "schema": SCHEMA, "count": len(records), "generated_at": generated_at,
            "run_id": run_id, "key": ["satcat_id", "window_end"], "window_days": RECENT_MANOEUVRE_DAYS,
            "thresholds_version": thresholds_version,
            "bands": [dict(zip(("orbit_class", "false_per_object_year", "payload_per_object_year", "precision",
                                "measured_year"),
                               (b.orbit_class, *b.figures_for(max(y for y in years if b.shown_in(y))))))
                      for b in shown],
            "method": ("Found by comparing public element sets: the next three sets all differ from the three before "
                       "by more than the band's threshold (D-092). Slow, continuous orbit raising is not detected."),
            "attribution": _attribution(from_satchecker), "caution": CAUTION, "records": records}


def write_dataset(doc: dict, out_dir: Path, name: str) -> dict:
    """`<name>.json.br` and `<name>.json.gz` (fixed gzip mtime, so the bytes are repeatable)."""
    body = _json(doc)
    out_dir.mkdir(parents=True, exist_ok=True)
    br, gz = _br(body), gzip.compress(body, compresslevel=9, mtime=0)
    (out_dir / f"{name}.json.br").write_bytes(br)
    (out_dir / f"{name}.json.gz").write_bytes(gz)
    return {"records": doc.get("count"), "br_bytes": len(br), "gz_bytes": len(gz)}


def write_index(out_dir: Path, *, generated_at: str, run_id: str | None, through: date, thresholds_version: str,
                frozen_rebuilt: bool, frozen: dict | None = None) -> None:
    """`index.json`: what this build holds. Written last; the app reads it (every 5 minutes) to know which files go
    together, so it stays small: SHA-256s for the recent blocks and the datasets only. A frozen rebuild is described
    by its file count and bytes (`frozen`), not one entry per object (69,085 entries would make the index about
    6 MB and hashing them took minutes)."""
    files = sorted(p.relative_to(out_dir).as_posix() for p in out_dir.rglob("*") if p.is_file()
                   and p.name != "index.json" and not p.relative_to(out_dir).as_posix().startswith("frozen/"))
    doc = {"schema": SCHEMA, "generated_at": generated_at, "run_id": run_id, "frozen_through": through.isoformat(),
           "recent_after": through.isoformat(), "recent_blocks": RECENT_BLOCKS,
           "thresholds_version": thresholds_version, "frozen_rebuilt": frozen_rebuilt,
           "files_this_run": {f: hashlib.sha256((out_dir / f).read_bytes()).hexdigest() for f in files}}
    if frozen_rebuilt and frozen is not None:
        doc["frozen_files"], doc["frozen_bytes"] = frozen["files"], frozen["bytes"]
    (out_dir / "index.json").write_bytes(json.dumps(doc, indent=1, sort_keys=True).encode("utf-8"))


# --------------------------------------------------------------------------------------------- derived products
def write_parquet(con, table: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.parquet")
    con.execute(f"copy (select * from {table} order by all) to '{tmp.as_posix()}' (format parquet, compression zstd)")
    tmp.replace(path)


def derived_path(derived: Path, kind: str, y: int, m: int) -> Path:
    if kind == "calibration":   # one file a year (m ignored)
        return derived / "calibration" / f"year={y}" / "calibration.parquet"
    if kind == "noise":
        return derived / "noise" / f"{y}-{m:02d}.parquet"
    name = "events" if kind == "manoeuvre_events" else kind
    return derived / kind / f"year={y}" / f"month={m:02d}" / f"{name}.parquet"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------------------------- where files come from
NEW_DERIVED_LIST = "_new_this_run.txt"


class LocalStore:
    """The store and the derived products in local folders (a laptop run, tests, the one-off bootstrap)."""

    def __init__(self, store: Path, derived: Path):
        self.store, self.derived = store, derived

    def ensure_store(self, months: list[tuple[int, int]]) -> None:
        return None

    def daily_months(self) -> set[tuple[int, int]]:
        out = set()
        for p in (self.derived / "daily").glob("year=*/month=*/daily.parquet"):
            out.add((int(p.parent.parent.name[5:]), int(p.parent.name[6:])))
        return out

    def ensure_derived(self, kind: str, months: list[tuple[int, int]] | None = None) -> None:
        return None

    def has_derived(self, kind: str, y: int, m: int) -> bool:
        return derived_path(self.derived, kind, y, m).exists()


class S3Store(LocalStore):
    """The same, read from the private bucket into a local cache on demand (the pipeline role may read
    `orbit_history/*`). Only what a step needs is downloaded; a file already in the cache with the same size is kept.
    Nothing is written to S3 here: new derived files are listed in `<derived>/_new_this_run.txt` for the state
    script to upload create-only."""

    PREFIX = "orbit_history/"

    def __init__(self, client, bucket: str, cache: Path):
        super().__init__(cache / "store", cache / "_derived")
        self.client, self.bucket = client, bucket
        self._listing: dict[str, int] | None = None

    def _list(self, prefix: str) -> dict[str, int]:
        out, token = {}, None
        while True:
            kw = {"Bucket": self.bucket, "Prefix": prefix, **({"ContinuationToken": token} if token else {})}
            resp = self.client.list_objects_v2(**kw)
            for o in resp.get("Contents", []):
                out[o["Key"]] = o["Size"]
            if not resp.get("IsTruncated"):
                return out
            token = resp["NextContinuationToken"]

    def _get(self, key: str, size: int, dest: Path) -> None:
        if dest.exists() and dest.stat().st_size == size:
            return
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        self.client.download_file(self.bucket, key, str(tmp))
        tmp.replace(dest)

    def ensure_store(self, months: list[tuple[int, int]]) -> None:
        for src in SOURCES:
            for y, m in months:
                prefix = f"{self.PREFIX}{src}/year={y}/month={m:02d}/"
                for key, size in self._list(prefix).items():
                    if key.endswith(".parquet"):
                        self._get(key, size, self.store / key[len(self.PREFIX):])

    def _derived_listing(self) -> dict[str, int]:
        if self._listing is None:
            self._listing = self._list(self.PREFIX + "_derived/")
        return self._listing

    def daily_months(self) -> set[tuple[int, int]]:
        out = set()
        for key in self._derived_listing():
            parts = key.split("/")
            if len(parts) == 6 and parts[2] == "daily" and parts[5] == "daily.parquet":
                out.add((int(parts[3][5:]), int(parts[4][6:])))
        return out | super().daily_months()

    def has_derived(self, kind: str, y: int, m: int) -> bool:
        rel = derived_path(Path("_derived"), kind, y, m).as_posix()
        return (self.PREFIX + rel) in self._derived_listing() or super().has_derived(kind, y, m)

    def ensure_derived(self, kind: str, months: list[tuple[int, int]] | None = None) -> None:
        for key, size in self._derived_listing().items():
            rel = key[len(self.PREFIX) + len("_derived/"):]
            if not rel.startswith(kind + "/"):
                continue
            if months is not None and kind != "noise":
                if not any(f"/year={y}/month={m:02d}/" in "/" + rel for y, m in months):
                    continue
            if months is not None and kind == "noise":
                if not any(rel == f"noise/{y}-{m:02d}.parquet" for y, m in months):
                    continue
            self._get(key, size, self.derived / rel)


def prefetch(src: LocalStore, *, now: datetime, published_through: date | None, mode: str) -> dict:
    """Download everything `run_stage(mode=...)` reads, so the build itself needs no AWS access (the monthly job's
    credentials last 15 minutes; its build runs longer). A LocalStore makes this a no-op. Returns counts."""
    y, m = last_closed_month(now.date())
    through = month_end(y, m)
    prev = date(y, m, 1) - timedelta(days=1)
    frozen_through = through if mode == "monthly" else published_through
    months: set[tuple[int, int]] = set()
    if frozen_through is not None:
        months |= set(months_between(frozen_through + timedelta(days=1), now.date()))
    months |= set(months_between((now - timedelta(days=RECENT_MANOEUVRE_DAYS + 3)).date(), now.date()))
    if mode == "monthly":
        months |= set(months_between(through - timedelta(days=NOISE_DAYS - 1), through))
        months |= {(prev.year, prev.month), (y, m)}
        src.ensure_derived("daily")
        src.ensure_derived("manoeuvre_events")
        src.ensure_derived("noise", [(y, m)])
    else:
        src.ensure_derived("noise", [(y, m), (prev.year, prev.month)])
    src.ensure_store(sorted(months))
    return {"store_months": len(months)}


def _note_new(derived: Path, path: Path) -> None:
    with open(derived / NEW_DERIVED_LIST, "a", encoding="utf-8") as fh:
        fh.write(path.relative_to(derived).as_posix() + "\n")


# --------------------------------------------------------------------------------------------- one-off bootstrap
def calibrate_year(con, year: int, *, noise: str = "noise", events: str = "events",
                   heldout: str = "events_heldout", catalogue: str = "catalogue", table: str = "calibration") -> int:
    """One calendar year's false-alarm and payload rates per class, as D-092 measured them: events per object-year
    on payloads, and on held-out debris and rocket bodies (odd NORAD numbers), counting objects with at least 30
    pairs in the year. Precision is derived later (`precision_table`). Returns the number of rows."""
    con.execute(f"""
        create or replace temp table {table} as
        with obj as (
          select n.orbit_class,
                 count(*) filter (where c.object_type = 'PAYLOAD') as payload_objects,
                 count(*) filter (where c.object_type in ('DEBRIS', 'ROCKET BODY') and n.satcat_id % 2 = 1)
                   as heldout_objects
          from {noise} n join {catalogue} c using (satcat_id) where n.n_pairs >= {MIN_PAIRS} group by 1
        ),
        ev as (
          select e.orbit_class, count(*) as n, 'payload' as kind
          from {events} e join {noise} n using (satcat_id) where n.n_pairs >= {MIN_PAIRS} group by 1
          union all
          select e.orbit_class, count(*) as n, 'heldout' as kind
          from {heldout} e join {noise} n using (satcat_id) where n.n_pairs >= {MIN_PAIRS} group by 1
        )
        select obj.orbit_class, {int(year)}::integer as year, obj.payload_objects::bigint as payload_objects,
               coalesce(sum(ev.n) filter (where ev.kind = 'payload'), 0)::bigint as payload_events,
               obj.heldout_objects::bigint as heldout_objects,
               coalesce(sum(ev.n) filter (where ev.kind = 'heldout'), 0)::bigint as heldout_events
        from obj left join ev using (orbit_class)
        group by obj.orbit_class, obj.payload_objects, obj.heldout_objects
    """)
    return con.execute(f"select count(*) from {table}").fetchone()[0]


def precision_table(con, derived: Path, out_csv: Path) -> int:
    """`manoeuvre_precision_by_year.csv` from every yearly calibration file: per class and year, the held-out false
    rate, the payload rate and precision = 1 - false / payload (D-092's measure). A class-year without held-out
    objects or without payload events has no row (so a by_year band is not shown then). Returns the row count."""
    files = sorted((derived / "calibration").glob("year=*/calibration.parquet"))
    if not files:
        raise ValueError("no calibration files: run the bootstrap first")
    rows = con.execute(f"""
        select orbit_class, year, payload_objects, payload_events, heldout_objects, heldout_events,
               heldout_events / heldout_objects as false_rate, payload_events / payload_objects as payload_rate
        from read_parquet({_paths_sql(files)})
        where heldout_objects > 0 and payload_objects > 0 and payload_events > 0
        order by year, orbit_class
    """).fetchall()
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with open(out_csv, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["orbit_class", "year", "payload_objects", "payload_events", "heldout_objects", "heldout_events",
                    "false_per_object_year", "payload_per_object_year", "precision"])
        for cls, y, po, pe, ho, he, fr, pr in rows:
            w.writerow([cls, y, po, pe, ho, he, f"{fr:.4f}", f"{pr:.4f}", f"{1 - fr / pr:.4f}"])
    return len(rows)


def bootstrap(con, src: LocalStore, first: tuple[int, int], last: tuple[int, int], *, catalogue_sql: str,
              thresholds: Path | None = None, log=print, buckets: int = 8) -> dict:
    """Write every missing derived file from `first` to `last` (inclusive): the daily product for every month, and
    manoeuvre events and the year's calibration (D-092's method) for every year from 2004 (D-092's span; earlier
    years are #200), each calendar year detected with that year's own per-object noise, as D-092 measured it.
    Which years are shown is decided by the per-year table. Write-once: existing files are kept, and a
    year whose event files exist is calibrated from them without detecting payloads again. `buckets` splits the
    objects for noise and detection (more buckets, less memory; the results do not depend on it). Returns counts."""
    import time
    bands, _ = load_thresholds(thresholds, require_years=False)   # detection needs k only; this run writes the
    con.execute(f"create or replace temp table catalogue as {catalogue_sql}")   # per-year table
    out = {"daily_months": 0, "event_months": 0, "daily_rows": 0, "events": 0}
    for y, m in months_between(date(*first, 1), date(*last, 1)):
        path = derived_path(src.derived, "daily", y, m)
        if path.exists():
            continue
        t0 = time.time()
        n = load_sets(con, src.store, [(y, m)])
        rows = build_daily(con)
        write_parquet(con, "daily", path)   # an empty month still gets a file, so "complete" is checkable
        out["daily_months"] += 1
        out["daily_rows"] += rows
        log(f"daily {y}-{m:02d}: {n:,} sets, {rows:,} object-days, {time.time() - t0:.1f} s")
    for year in range(max(first[0], EVENTS_FROM_YEAR), last[0] + 1):
        months = [(year, mm) for mm in range(1, 13) if (year, mm) >= first and (year, mm) <= last]
        cal_path = derived_path(src.derived, "calibration", year, 1)
        if cal_path.exists() and all(derived_path(src.derived, "manoeuvre_events", year, mm).exists()
                                     for _, mm in months):
            continue
        t0 = time.time()
        load_sets(con, src.store, [(year, mm) for mm in range(1, 13)], table="sets")
        build_noise(con, buckets=buckets)
        prev_dec = [(year - 1, 12)] if (year - 1, 12) >= first else []
        load_sets(con, src.store, prev_dec + [(year, mm) for mm in range(1, 13)])
        have = [derived_path(src.derived, "manoeuvre_events", year, mm) for _, mm in months]
        if all(p.exists() for p in have):   # payload events already written: reuse them for the calibration
            con.execute("create or replace temp table events as select * from read_parquet("
                        f"[{', '.join(repr(str(p)) for p in have)}], union_by_name = true)")
            n = con.execute("select count(*) from events").fetchone()[0]
        else:
            n = detect(con, bands, catalogue="catalogue", detect_from=datetime(year, 1, 1), buckets=buckets)
        for _, mm in months:
            path = derived_path(src.derived, "manoeuvre_events", year, mm)
            if path.exists():
                continue
            con.execute(f"""create or replace temp table _m as select * from events
                            where year(window_end) = {year} and month(window_end) = {mm}""")
            write_parquet(con, "_m", path)
            out["event_months"] += 1
        out["events"] += n
        if not cal_path.exists():   # only months up to `last`: a part year is calibrated on what is closed
            con.execute(f"delete from events where window_end >= '{month_end(*last).isoformat()} 23:59:59.999999'")
            detect(con, bands, catalogue="catalogue", detect_from=datetime(year, 1, 1), table="events_heldout",
                   population="heldout", buckets=buckets)
            con.execute(f"delete from events_heldout where window_end >= "
                        f"'{month_end(*last).isoformat()} 23:59:59.999999'")
            calibrate_year(con, year)
            write_parquet(con, "calibration", cal_path)
        log(f"events {year}: {n:,} payload events, {time.time() - t0:.1f} s")
    out["precision_rows"] = precision_table(con, src.derived, src.derived / PRECISION_BY_YEAR_CSV)
    return out


# --------------------------------------------------------------------------------------------- the run's stage
def _load_derived(con, derived: Path, kind: str, table: str) -> int:
    """Create `table` from every derived file of one kind present locally (-1 when there is none)."""
    pattern = "events.parquet" if kind == "manoeuvre_events" else "daily.parquet"
    files = sorted((derived / kind).glob(f"year=*/month=*/{pattern}"))
    if not files:
        return -1
    con.execute(f"create or replace temp table {table} as select * from read_parquet({_paths_sql(files)})")
    return con.execute(f"select count(*) from {table}").fetchone()[0]


def run_stage(con, src: LocalStore, out: Path, *, catalogue_sql: str, now: datetime, run_id: str | None,
              published_through: date | None, first_month: tuple[int, int], thresholds: Path | None = None,
              mode: str = "recent") -> dict:
    """One build of the orbit-history app files. Fails closed: any error raises, and the caller keeps the last
    published files.

    mode="recent" (every 6-hourly pipeline run, about 20 s): the 128 recent blocks after the published
    `frozen_through` and the recent-manoeuvres dataset, with the noise table of the last closed month (or the month
    before, until the monthly job has built it). Skipped until the monthly job has published once.

    mode="monthly" (its own monthly workflow, D-106):
    * The last closed month's derived products (daily, noise over the trailing 365 days, manoeuvre events) are built
      when missing; they are write-once files the state script uploads create-only.
    * The frozen files are rebuilt for every object when a month has closed since `published_through` (the
      `frozen_through` of the published `app/history/index.json`), and only if the daily product is complete from
      `first_month` (the store's first month) to the month before: until the one-off bootstrap's files are in the
      store, nothing is published (stage status "skipped").
    * Then the recent part, so the index it writes describes one consistent build.

    `catalogue_sql` selects (satcat_id, object_type, object_name, operator_group_name, owner_country) from the run's
    warehouse. Returns the stage's report (counts, bytes, durations)."""
    import time
    if mode not in ("recent", "monthly"):
        raise ValueError(f"unknown mode {mode!r}")
    bands, version = load_thresholds(thresholds)
    generated_at = now.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    report: dict = {"thresholds_version": version, "mode": mode}
    y, m = last_closed_month(now.date())
    through = month_end(y, m)
    derived, store = src.derived, src.store
    derived.mkdir(parents=True, exist_ok=True)
    con.execute(f"create or replace temp table catalogue as {catalogue_sql}")
    out.mkdir(parents=True, exist_ok=True)

    if mode == "recent":
        if published_through is None:
            report.update(stage_status="skipped", reason="no published build yet (the monthly job has not run)")
            return report
        prev = date(y, m, 1) - timedelta(days=1)
        noise_month = next(((yy, mm) for yy, mm in ((y, m), (prev.year, prev.month))
                            if src.has_derived("noise", yy, mm)), None)
        if noise_month is None:
            report.update(stage_status="skipped", reason="no noise table for the last two closed months")
            return report
        src.ensure_derived("noise", [noise_month])
        noise_file = derived_path(derived, "noise", *noise_month)
        con.execute(f"create or replace temp table noise as select * from read_parquet('{noise_file.as_posix()}')")
        report["noise_month"] = f"{noise_month[0]}-{noise_month[1]:02d}"
        frozen_through = published_through
        return _recent_part(con, src, out, bands=bands, version=version, now=now, generated_at=generated_at,
                            run_id=run_id, frozen_through=frozen_through, published_through=published_through,
                            report=report)

    needed = set(months_between(date(*first_month, 1), through)) - {(y, m)}
    missing = needed - src.daily_months()
    if missing:
        report.update(stage_status="skipped", reason=f"daily product incomplete: {len(missing)} month(s) missing "
                      "(the one-off bootstrap's files are not in the store)")
        return report

    t0 = time.time()
    # 1. the last closed month's derived products
    if not src.has_derived("daily", y, m):
        src.ensure_store([(y, m)])
        load_sets(con, store, [(y, m)])
        build_daily(con)
        path = derived_path(derived, "daily", y, m)
        write_parquet(con, "daily", path)
        _note_new(derived, path)
        report["daily_month_built"] = f"{y}-{m:02d}"
    noise_file = derived_path(derived, "noise", y, m)
    if src.has_derived("noise", y, m):
        src.ensure_derived("noise", [(y, m)])
    else:
        noise_months = months_between(through - timedelta(days=NOISE_DAYS - 1), through)
        src.ensure_store(noise_months)
        load_sets(con, store, noise_months)
        build_noise(con)
        write_parquet(con, "noise", noise_file)
        _note_new(derived, noise_file)
        report["noise_built"] = f"{y}-{m:02d}"
    con.execute(f"create or replace temp table noise as select * from read_parquet('{noise_file.as_posix()}')")
    if not src.has_derived("manoeuvre_events", y, m):
        prev = date(y, m, 1) - timedelta(days=1)
        months = [(prev.year, prev.month), (y, m)]
        src.ensure_store(months)
        load_sets(con, store, months)
        detect(con, bands, catalogue="catalogue", detect_from=datetime(y, m, 1))
        con.execute(f"delete from events where window_end > '{through.isoformat()} 23:59:59.999999'")
        path = derived_path(derived, "manoeuvre_events", y, m)
        write_parquet(con, "events", path)
        _note_new(derived, path)
        report["events_month_built"] = f"{y}-{m:02d}"
    report["derived_s"] = round(time.time() - t0, 1)

    # 2. frozen files, when a month has closed since the published build
    frozen_through = published_through
    if published_through is None or published_through < through:
        t0 = time.time()
        src.ensure_derived("daily")
        src.ensure_derived("manoeuvre_events")
        files = sorted((derived / "daily").glob("year=*/month=*/daily.parquet"))
        parts = partition_daily(con, files, derived.parent / "_frozen_tmp", through=through)
        report["partition_s"] = round(time.time() - t0, 1)
        if _load_derived(con, derived, "manoeuvre_events", "events") < 0:
            create_events_table(con, "events")
        report["frozen"] = write_frozen(con, out, through=through, generated_at=generated_at,
                                        thresholds_version=version, bands=bands, daily_dir=parts)
        import shutil
        shutil.rmtree(parts, ignore_errors=True)
        report["frozen_s"] = round(time.time() - t0, 1)
        frozen_through = through

    return _recent_part(con, src, out, bands=bands, version=version, now=now, generated_at=generated_at,
                        run_id=run_id, frozen_through=frozen_through, published_through=published_through,
                        report=report)


def _recent_part(con, src: LocalStore, out: Path, *, bands, version: str, now: datetime, generated_at: str,
                 run_id: str | None, frozen_through: date, published_through: date | None, report: dict) -> dict:
    """The recent blocks after `frozen_through` and the recent-manoeuvres dataset (the `noise` table must exist),
    then the index, written last."""
    import time
    store = src.store
    # 3. recent blocks and recent manoeuvres, every run
    t0 = time.time()
    recent_months = months_between(frozen_through + timedelta(days=1), now.date())
    since = now - timedelta(days=RECENT_MANOEUVRE_DAYS + 3)
    detect_months = months_between(since.date(), now.date())
    src.ensure_store(sorted(set(recent_months) | set(detect_months)))
    load_sets(con, store, recent_months)
    build_daily(con)
    report["recent"] = write_recent_blocks(con, out, after=frozen_through, generated_at=generated_at)
    load_sets(con, store, detect_months)
    detect(con, bands, catalogue="catalogue",
           detect_from=(now - timedelta(days=RECENT_MANOEUVRE_DAYS)).astimezone(timezone.utc).replace(tzinfo=None))
    sc = con.execute("select coalesce(bool_or(src = ?), false) from sets", [SATCHECKER]).fetchone()[0]
    doc = recent_manoeuvres_doc(con, bands, now=now, generated_at=generated_at, run_id=run_id,
                                thresholds_version=version, from_satchecker=bool(sc))
    doc = with_citation(doc, run_id)   # D-122: the "cite as" line names this run's dated copy
    report["recent_manoeuvres"] = write_dataset(doc, out, "recent_manoeuvres")
    report["recent_s"] = round(time.time() - t0, 1)
    write_index(out, generated_at=generated_at, run_id=run_id, through=frozen_through, thresholds_version=version,
                frozen_rebuilt=frozen_through != published_through, frozen=report.get("frozen"))
    report["frozen_through"] = frozen_through.isoformat()
    report["stage_status"] = "ok"
    return report

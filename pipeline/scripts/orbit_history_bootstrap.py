"""One-off bootstrap of the orbit-history derived products (D-106): the daily summary for every month from the store's
first month, and manoeuvre events for every month from 2004, written once under <derived>/. Reads a local copy of
the store; never calls Space-Track and never writes to S3 (the files are uploaded create-only afterwards, after the
owner's go).

    python -I scripts/orbit_history_bootstrap.py --store /path/to/orbit_history --derived /path/to/_derived \
        --catalogue /path/to/sattrack.duckdb --first 1959-04 --last 2026-11

--catalogue is a warehouse .duckdb opened read-only, for each object's type (payloads are kept as manoeuvres;
held-out debris and rocket bodies measure the false-alarm rate per class and year, written to
<derived>/manoeuvre_precision_by_year.csv; to use it, upload it and change its pin: docs/DATA_HYGIENE.md).
Write-once and resumable: months already written are kept. DuckDB runs at --memory-limit (default 512MB).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ingestion"))
from sattrack_ingest import orbit_history_products as ohp  # noqa: E402


# Object type for every object the store holds, re-entered ones included: Space-Track's catalogue where it has the
# object (D-092 used it), otherwise GCAT's type (first letter: P payload, R rocket stage, D debris; anything else,
# such as C for components, is UNKNOWN and so neither a payload nor a held-out object; counting unknown types as
# non-payloads is #200). The warehouse's Space-Track catalogue holds objects in orbit only; GCAT's satcat
# lists every object since 1957.
CATALOGUE_SQL = """
    with st as (
      select satcat_id, any_value(object_type) as object_type, any_value(object_name) as object_name
      from sattrack.intermediate.int__spacetrack__satellite_catalogue group by satcat_id
    ),
    g as (
      select try_cast(trim(satcat_ref) as integer) as satcat_id,
             any_value(case left(trim(sat_type), 1) when 'P' then 'PAYLOAD' when 'R' then 'ROCKET BODY'
                                                     when 'D' then 'DEBRIS' else 'UNKNOWN' end) as object_type,
             any_value(gcat_name) as object_name
      from sattrack.staging.stg__jsr__satcat where try_cast(trim(satcat_ref) as integer) is not null group by 1
    )
    select coalesce(st.satcat_id, g.satcat_id) as satcat_id, coalesce(st.object_type, g.object_type) as object_type,
           coalesce(st.object_name, g.object_name) as object_name, null::varchar as operator_group_name,
           null::varchar as owner_country
    from st full join g on st.satcat_id = g.satcat_id
"""


def month(text: str) -> tuple[int, int]:
    y, m = text.split("-")
    return int(y), int(m)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, required=True)
    ap.add_argument("--derived", type=Path, required=True)
    ap.add_argument("--catalogue", type=Path, required=True)
    ap.add_argument("--first", type=month, default=(1959, 4))
    ap.add_argument("--last", type=month, required=True)
    ap.add_argument("--memory-limit", default="512MB")
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--buckets", type=int, default=32, help="object buckets for noise and detection (memory)")
    args = ap.parse_args()
    con = duckdb.connect()
    tmp = args.derived.parent / "duckdb_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    con.execute(f"set memory_limit='{args.memory_limit}'; set threads={int(args.threads)}; "
                f"set preserve_insertion_order=false; set temp_directory='{tmp.as_posix()}'")
    con.execute(f"attach '{args.catalogue.as_posix()}' as sattrack (read_only)")   # its views name "sattrack"
    out = ohp.bootstrap(con, ohp.LocalStore(args.store, args.derived), args.first, args.last,
                        catalogue_sql=CATALOGUE_SQL, buckets=args.buckets)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

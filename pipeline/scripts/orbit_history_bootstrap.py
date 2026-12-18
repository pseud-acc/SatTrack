"""One-off bootstrap of the orbit-history derived products (D-106): the daily summary for every month from the store's
first month, and manoeuvre events for every month from 2004, written once under <derived>/. Reads a local copy of
the store; never calls Space-Track and never writes to S3 (the files are uploaded create-only afterwards, after the
owner's go, or by the proposed bootstrap job in the PR description).

    python -I scripts/orbit_history_bootstrap.py --store /path/to/orbit_history --derived /path/to/_derived \
        --catalogue /path/to/sattrack.duckdb --first 1959-04 --last 2026-11

--catalogue is a warehouse .duckdb opened read-only, for each object's type (payloads only are kept as manoeuvres).
Write-once and resumable: months already written are kept. DuckDB runs at --memory-limit (default 512MB).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ingestion"))
from sattrack_ingest import orbit_history_products as ohp  # noqa: E402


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
    args = ap.parse_args()
    con = duckdb.connect()
    tmp = args.derived.parent / "duckdb_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    con.execute(f"set memory_limit='{args.memory_limit}'; set threads={int(args.threads)}; "
                f"set preserve_insertion_order=false; set temp_directory='{tmp.as_posix()}'")
    con.execute(f"attach '{args.catalogue.as_posix()}' as live (read_only)")
    out = ohp.bootstrap(con, ohp.LocalStore(args.store, args.derived), args.first, args.last,
                        catalogue_sql="select satcat_id, object_type, object_name, operator_group_name, owner_country "
                                      "from live.marts.fct__satellite_master")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

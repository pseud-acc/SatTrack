"""Orbit history for 1 Jan to mid-Nov 2026 from SatTrack's saved CelesTrak snapshots (D-095). Run by hand, once;
never calls CelesTrak or Space-Track and never writes to S3. The logic and its notes are in
ingestion/sattrack_ingest/celestrak_snapshots.py.

    uv run python scripts/backfill_celestrak_snapshots.py --repo /path/to/SatTrack \
        --in-orbit-from /path/to/scope_gp_landing.duckdb \
        --spacetrack-store /path/to/orbit_history/spacetrack_gp/year=*/month=*/*.parquet \
        --out /path/to/orbit_history --run-id backfill-celestrak_snapshots-2026-12-14

The snapshots are `dat/clean/satcat_tle.csv` as committed to this repo by the old pipeline (git history only; nothing
is fetched). --spacetrack-store are the store's Space-Track files for late 2026 (the raw-copy seed and the capture):
each object's CelesTrak rows end where its Space-Track rows begin.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ingestion"))
from sattrack_ingest.celestrak_snapshots import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())

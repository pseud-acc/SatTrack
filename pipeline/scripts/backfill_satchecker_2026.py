"""Orbit history for 1 Jan to mid-Nov 2026 from Space-Track's element sets as kept by the IAU CPS SatHub's SatChecker
(D-096). Run by hand, once; never calls Space-Track or CelesTrak and never writes to S3. The logic and its notes are
in ingestion/sattrack_ingest/satchecker_fill.py.

    uv run python scripts/backfill_satchecker_2026.py fetch --in-orbit-from /path/to/scope_gp_landing.duckdb \
        --raw /path/to/satchecker_raw
    uv run python scripts/backfill_satchecker_2026.py build --in-orbit-from /path/to/scope_gp_landing.duckdb \
        --raw /path/to/satchecker_raw \
        --spacetrack-store /path/to/orbit_history/spacetrack_gp/year=*/month=*/*.parquet /path/to/capture.parquet \
        --celestrak-snapshots /path/to/orbit_history/celestrak_snapshots/year=*/month=*/*.parquet \
        --out /path/to/orbit_history --run-id backfill-satchecker_spacetrack-2026-12-14

fetch asks SatChecker (https://satchecker.cps.iau.org) for one object at a time, at most one request a second, and
saves each response untouched; a rerun skips objects already saved. build reads only the saved responses.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ingestion"))
from sattrack_ingest.satchecker_fill import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())

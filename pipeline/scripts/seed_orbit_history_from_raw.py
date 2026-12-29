"""Orbit history seed from the raw GP copies (D-087 choice 4, D-095). Run by hand, once; never calls Space-Track and
never writes to S3. The logic and its notes are in ingestion/sattrack_ingest/orbit_seed.py.

    uv run python scripts/seed_orbit_history_from_raw.py --raw /path/to/raw_history_copy \
        --existing /path/to/run_2026-12-13T211807Z.parquet --out /path/to/orbit_history \
        --seed-id seed-raw_history-2026-12-14

--raw is a local copy of S3 raw_history/raw_spacetrack/gp/ (the pipeline role cannot read it: download it read-only
with the admin identity). --existing are local copies of the store files already in S3 orbit_history/spacetrack_gp/.
Run with `python -I` if a downloaded folder is the working directory.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ingestion"))
from sattrack_ingest.orbit_seed import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())

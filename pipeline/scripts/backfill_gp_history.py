"""Orbit history backfill from Space-Track's yearly gp_history zips (D-087 part (b)). Run by hand, once; never calls
Space-Track and never writes to S3. The logic and its notes are in ingestion/sattrack_ingest/orbit_backfill.py.

    uv run python scripts/backfill_gp_history.py run --archive /path/to/spacetrack_gp_history \
        --run-id backfill-gp_history-2026-12-13 --in-orbit-from /path/to/sattrack.duckdb --out /path/to/orbit_history
    uv run python scripts/backfill_gp_history.py validate-derived /path/to/sattrack.duckdb [more landings ...]

The archive folder is a local copy of S3 source_archive/spacetrack_gp_history/ (TLEs.zip, the re-fetched tle*.txt.zip
files, SHA256SUMS). The archive is untrusted input: run with `python -I` if the folder is the working directory.
Resumable: if the run stops (Ctrl+C, a crash, a restart), run the same command again; finished source files are
checked and skipped (see the module docstring). Give --work-dir a folder of its own.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ingestion"))
from sattrack_ingest.orbit_backfill import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())

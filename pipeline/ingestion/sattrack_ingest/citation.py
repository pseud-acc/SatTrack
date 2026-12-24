"""The "cite as" line every published dataset carries (D-122 section 6; owner, 23 Dec 2026: "Yes - have cite as").

Each envelope gains two fields, placed just before `records` (so the app's streamed check of a large file reads them
with the rest of the header, app/core/data_reload.py):

- `citation_url`: the copy's own dated address under https://www.sattrackapp.com/data/v1/. A dataset with dated copies
  (COPIED) names its run address, `/data/v1/{dataset}/runs/{YYYY-MM-DDTHHMMZ}.json` (q3 = A: latest, the run copy and
  the day copy are the same bytes); the Full history (`satellite_lifecycle`, day copies only, D-122 decision 7) names
  `/data/v1/{dataset}/daily/{YYYY-MM-DD}.json`. A dataset without dated copies names `/data/v1/{dataset}/latest.json`.
- `citation`: one line built only from what the envelope already holds: "SatTrack (year). {dataset}, {when} [data
  set]. {citation_url}." then each `attribution` line in order, then `caution` when it is not null. No new source
  wording.

The run address's timestamp is the run id's minute: `run_2026-12-22T151829Z` -> `2026-12-22T1518Z`. The run is the
pipeline run that publishes the file (run_pipeline.py passes it to the export), so the address names the copy the
publish step writes for that run (infra/state/sattrack_state.py checks each copy's `citation_url` before uploading it).
"""
from __future__ import annotations

import re

SITE = "https://www.sattrackapp.com"
API = SITE + "/data/v1"
# D-122's datasets with dated copies, by their envelope names (q2 = A; the sizes table). Kept in step with
# infra/state/sattrack_state.py COPIED (pipeline/ingestion/tests/test_citation.py checks).
COPIED = ("objects", "object_detail", "satellite_lifecycle", "close_passes", "reentry_predictions", "reentries_recent",
          "recent_manoeuvres", "history_yearly", "groupings")
DAY_ONLY = frozenset({"satellite_lifecycle"})   # day copies only (D-122 decision 7)
RUN_ID = re.compile(r"run_(\d{4}-\d{2}-\d{2})T(\d{2})(\d{2})\d{2}Z")


def copy_stamp(run_id: str | None) -> str | None:
    """The run's address timestamp, `YYYY-MM-DDTHHMMZ`, or None for a run id that is not a pipeline run's."""
    m = RUN_ID.fullmatch(str(run_id or ""))
    return f"{m.group(1)}T{m.group(2)}{m.group(3)}Z" if m else None


def citation_url(dataset: str, run_id: str | None) -> str:
    stamp = copy_stamp(run_id)
    if dataset in COPIED and stamp:
        if dataset in DAY_ONLY:
            return f"{API}/{dataset}/daily/{stamp[:10]}.json"
        return f"{API}/{dataset}/runs/{stamp}.json"
    return f"{API}/{dataset}/latest.json"


def citation_line(dataset: str, run_id: str | None, generated_at: str, attribution: list[str],
                  caution: str | None) -> str:
    stamp = copy_stamp(run_id)
    if dataset in COPIED and stamp:
        when = stamp[:10] if dataset in DAY_ONLY else f"run {stamp}"
    else:
        when = f"latest, generated {generated_at[:16]}Z" if generated_at else "latest"
    year = (stamp or generated_at or "")[:4]
    parts = [f"SatTrack ({year}). {dataset}, {when} [data set]. {citation_url(dataset, run_id)}."]
    parts += [line.rstrip(". ") + "." for line in attribution]
    if caution:
        parts.append(caution.strip())
    return " ".join(parts)


def with_citation(envelope: dict, run_id: str | None) -> dict:
    """The envelope with `citation_url` and `citation` added just before `records` (or at the end, with no records).
    `run_id`: the publishing run (see the module docstring)."""
    name = envelope["dataset"]
    out = {k: v for k, v in envelope.items() if k not in ("records", "citation_url", "citation")}
    out["citation_url"] = citation_url(name, run_id)
    out["citation"] = citation_line(name, run_id, str(envelope.get("generated_at") or ""),
                                    list(envelope.get("attribution") or []), envelope.get("caution"))
    if "records" in envelope:
        out["records"] = envelope["records"]
    return out

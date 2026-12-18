"""The monthly orbit-history build (D-106), run by .github/workflows/orbit-history-monthly.yml in two steps:

    python scripts/orbit_history_monthly.py fetch   # with AWS credentials: read-only downloads into the cache
    python scripts/orbit_history_monthly.py build   # no AWS access needed: derived products + frozen files + recent

`fetch` reads the published app/history/index.json and downloads everything the build reads (the store months it
needs, every derived daily and manoeuvre-events file, the last closed month's noise table if already built) into
$SATTRACK_DATA_DIR/orbit_history_cache, and records the build's clock and the published frozen_through there.
`build` runs sattrack_ingest.orbit_history_products.run_stage(mode="monthly") on that cache and writes
$SATTRACK_DATA_DIR/app_history for `infra/state/sattrack_state.py push-history` to publish (index last).

Never calls Space-Track. Prints one public-safe summary line (status and counts, no object ids). Exit code 0 only
when the build is "ok"; "skipped" (e.g. the bootstrap files are not in the store yet) or a failure exits 1, so the
workflow fails and GitHub emails the owner. The last published files stay in either case.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_pipeline as rp  # noqa: E402
from sattrack_ingest import orbit_history_products as ohp  # noqa: E402

PLAN = "monthly_plan.json"


def cache_dir() -> Path:
    return rp.DATA_DIR / "orbit_history_cache"


def fetch() -> int:
    src, published = rp.orbit_history_source(rp.DATA_DIR)
    if not isinstance(src, ohp.S3Store):
        print("orbit history monthly fetch: SATTRACK_S3_BUCKET is not set - nothing to fetch")
        return 1
    now = datetime.now(timezone.utc).replace(microsecond=0)
    counts = ohp.prefetch(src, now=now, published_through=published, mode="monthly")
    cache_dir().mkdir(parents=True, exist_ok=True)
    (cache_dir() / PLAN).write_text(json.dumps({"now": now.isoformat(), "published_through":
                                                published.isoformat() if published else None}), encoding="utf-8")
    print(f"orbit history monthly fetch: ok, {counts['store_months']} store months, published frozen_through="
          f"{published.isoformat() if published else 'none'}")
    return 0


def build() -> int:
    plan = json.loads((cache_dir() / PLAN).read_text(encoding="utf-8"))
    now = datetime.fromisoformat(plan["now"])
    published = date.fromisoformat(plan["published_through"]) if plan["published_through"] else None
    src = ohp.LocalStore(cache_dir() / "store", cache_dir() / "_derived")
    stage = rp.orbit_history_products_stage(f"monthly_{now:%Y%m%dT%H%M%SZ}", mode="monthly", src=src,
                                            published=published, now=now)
    rows = stage.get("rows", {})
    frozen = rows.get("frozen", {})
    print(f"orbit history monthly build: {stage['status']}, {stage['duration_s']} s, frozen_through="
          f"{rows.get('frozen_through', 'n/a')}, frozen files={frozen.get('files', 0)}, "
          f"recent manoeuvres={rows.get('recent_manoeuvres', {}).get('count', 'n/a')}"
          + (f" - {stage['reason']}" if stage.get("reason") else ""))
    (rp.DATA_DIR / "app_history_report.json").write_text(json.dumps(stage, default=str), encoding="utf-8")
    return 0 if stage["status"] == "ok" else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("step", choices=["fetch", "build"])
    return {"fetch": fetch, "build": build}[ap.parse_args().step]()


if __name__ == "__main__":
    sys.exit(main())

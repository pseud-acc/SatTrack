"""The monthly orbit-history build (D-106), run by .github/workflows/orbit-history-monthly.yml in two steps:

    python scripts/orbit_history_monthly.py fetch   # with AWS credentials: read-only downloads into the cache
    python scripts/orbit_history_monthly.py build   # no AWS access needed: derived products + frozen files + recent

and by .github/workflows/pipeline.yml, before the long pipeline run (its 15-minute credentials would have expired
by the time the orbit-history step runs at the end):

    python scripts/orbit_history_monthly.py fetch --mode recent   # read-only downloads for run_pipeline steps 9 and 10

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

PLANS = {"monthly": "monthly_plan.json", "recent": "recent_plan.json"}


def cache_dir() -> Path:
    return rp.DATA_DIR / "orbit_history_cache"


def fetch(mode: str = "monthly") -> int:
    """Read-only downloads for `mode`, then the plan (the build's clock and the published frozen_through). In
    recent mode a failure only prints a line and exits 0: the pipeline's step 9 then reports a warning, and the
    run goes on (the last published files stay)."""
    try:
        src, published = rp.orbit_history_source(rp.DATA_DIR)
        if not isinstance(src, ohp.S3Store):
            print(f"orbit history {mode} fetch: SATTRACK_S3_BUCKET is not set - nothing to fetch")
            return 1 if mode == "monthly" else 0
        now = datetime.now(timezone.utc).replace(microsecond=0)
        counts = ohp.prefetch(src, now=now, published_through=published, mode=mode)
    except Exception as exc:  # noqa: BLE001 - public-safe line; no plan means step 9 warns
        print(rp.audit.scrub(f"orbit history {mode} fetch: failed ({type(exc).__name__}: {exc})"))
        return 1 if mode == "monthly" else 0
    cache_dir().mkdir(parents=True, exist_ok=True)
    (cache_dir() / PLANS[mode]).write_text(json.dumps({"now": now.isoformat(), "published_through":
                                                       published.isoformat() if published else None}),
                                           encoding="utf-8")
    if mode == "recent":   # the Fleets pages' past orbits (D-134); a failure leaves them out of this run's pages only
        try:
            import fleet_profiles_stage
            extra = fleet_profiles_stage.prefetch(src, now)
            print(f"orbit history recent fetch: {extra['new_dates']} more quarter dates for fleet_profiles")
        except Exception as exc:  # noqa: BLE001 - public-safe line
            print(rp.audit.scrub(f"orbit history recent fetch: fleet dates failed ({type(exc).__name__}: {exc})"))
    print(f"orbit history {mode} fetch: ok, {counts['store_months']} store months, published frozen_through="
          f"{published.isoformat() if published else 'none'}")
    return 0


def read_plan(mode: str):
    """(LocalStore on the cache, published frozen_through, clock) from `fetch(mode)`'s plan, or None if it has not
    run (no plan file)."""
    path = cache_dir() / PLANS[mode]
    if not path.exists():
        return None
    plan = json.loads(path.read_text(encoding="utf-8"))
    published = date.fromisoformat(plan["published_through"]) if plan["published_through"] else None
    return (ohp.LocalStore(cache_dir() / "store", cache_dir() / "_derived"), published,
            datetime.fromisoformat(plan["now"]))


def build() -> int:
    src, published, now = read_plan("monthly")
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
    ap.add_argument("--mode", choices=["monthly", "recent"], default="monthly", help="fetch only")
    args = ap.parse_args()
    return fetch(args.mode) if args.step == "fetch" else build()


if __name__ == "__main__":
    sys.exit(main())

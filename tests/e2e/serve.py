"""Serve the app for the browser tests: the committed sample, the clock frozen at the sample's download time
(as in tests/app), on 127.0.0.1:<port>. Started by tests/e2e/conftest.py; not for production.

Usage: python tests/e2e/serve.py <port>
"""
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO_ROOT), str(REPO_ROOT / "tests" / "app")]
os.environ.pop("SATTRACK_S3_BUCKET", None)
# SATTRACK_E2E_DATA_DIR: a copy of the sample with a bigger objects dataset (the viewer's budget checks)
os.environ["SATTRACK_APP_DATA_DIR"] = os.environ.get("SATTRACK_E2E_DATA_DIR") or str(REPO_ROOT / "tests" / "app_data")
os.chdir(REPO_ROOT)

from _support import forecast_time, frozen_datetime, launches_time, radio_time, reference_time  # noqa: E402

import app.core.explore_forecasts as explore_forecasts  # noqa: E402
import app.core.launches as launches  # noqa: E402
import app.core.radio as radio  # noqa: E402
import app.helper.helper__app_data as app_data_helper  # noqa: E402

app_data_helper.datetime = frozen_datetime(reference_time())
explore_forecasts.datetime = frozen_datetime(forecast_time())   # the forecast pages' own clock (D-077)
launches.datetime = frozen_datetime(launches_time())   # the upcoming launches' own clock (D-118)
radio.datetime = frozen_datetime(radio_time())   # the radio pages' own clock (D-128)

if os.environ.get("SATTRACK_E2E_WORST_CASE"):
    # the worst case's first story (tests/e2e/conftest.py worst_case_url): six-digit figures the 341-row sample can't give,
    # and 10,000 orbit changes in the week, set on the loaded data
    import app.core.state as state  # noqa: E402
    _load = state._load

    def _worst_case_load():
        loaded = _load()
        data = loaded["data"]
        data["home_figures"] = {"tracked": 300_000, "working": 100_000, "dead": 100_000, "starlink_share": 0.05}
        data["summary"]["totals"]["working"] = 100_000
        if data.get("orbit_change_summary"):
            made = data["orbit_change_summary"]["generated_at"]
            data["orbit_change_summary"]["events"] = [(made, i) for i in range(10_000)]
        return loaded
    state._load = _worst_case_load

import run_app  # noqa: E402

if __name__ == "__main__":
    run_app.app.run(host="127.0.0.1", port=int(sys.argv[1]), debug=False, threaded=True)

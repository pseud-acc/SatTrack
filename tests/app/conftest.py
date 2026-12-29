"""Shared set-up for the app tests (run from the repo root: `uv run pytest tests/app`).

- Data: the committed sample in tests/app_data (from the pipeline's app export), never S3. SATTRACK_S3_BUCKET is
  removed so a developer's shell can't point a test run at the live bucket.
- Clock: the app's clock is frozen at the sample's Space-Track download time, so results don't depend on the
  day the tests run (otherwise ageing elements start failing to propagate and rows disappear).
- Working directory: the repo root, because the app opens its Earth map by a relative path.
- Viewer: the app runs as production does, with the Cesium viewer (always on since D-080), from a small stand-in for
  static/vendor (_viewer_support.make_fake_vendor), so the server tests need no Cesium download.
"""
import atexit
import json
import os
import shutil
import sys
import tempfile

import pytest

from _support import APP_DATA_DIR, REPO_ROOT, CallbackCaller, forecast_time, frozen_datetime, launches_time, load_sample, radio_time, reference_time
from _viewer_support import make_fake_vendor

os.environ.pop("SATTRACK_S3_BUCKET", None)
_VENDOR = tempfile.mkdtemp(prefix="sattrack-vendor-")
atexit.register(shutil.rmtree, _VENDOR, ignore_errors=True)
os.environ["SATTRACK_VENDOR_DIR"] = str(make_fake_vendor(_VENDOR))
os.environ["SATTRACK_APP_DATA_DIR"] = str(APP_DATA_DIR)
# No background data checks in the shared app (D-069); tests/app/test_data_reload.py drives its own reloaders
os.environ["SATTRACK_DATA_CHECK_SECONDS"] = "0"
os.environ.pop("SATTRACK_DATA_RELOAD", None)
os.chdir(REPO_ROOT)
sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture(scope="session")
def sample_df():
    """The sample satellite catalogue as stored (tests must not modify it)."""
    return load_sample()


@pytest.fixture(scope="session")
def t_ref():
    return reference_time()


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch, t_ref):
    """The only clock the app reads in its request path is datetime.utcnow() in helper__app_data."""
    import app.helper.helper__app_data as app_data_helper
    monkeypatch.setattr(app_data_helper, "datetime", frozen_datetime(t_ref))
    # The re-entry forecast pages have their own clock (D-077), frozen at the forecast sample's export time
    import app.core.explore_forecasts as explore_forecasts
    monkeypatch.setattr(explore_forecasts, "datetime", frozen_datetime(forecast_time()))
    # Upcoming launches have their own clock too (D-118), frozen just after the launch sample's fetch
    import app.core.launches as launches
    monkeypatch.setattr(launches, "datetime", frozen_datetime(launches_time()))
    # And the radio pages (D-128), frozen just after the radio reports' fetch
    import app.core.radio as radio
    monkeypatch.setattr(radio, "datetime", frozen_datetime(radio_time()))


@pytest.fixture(scope="session")
def app_module():
    """run_app imported once, as gunicorn does: builds the Dash app, loads the sample, registers callbacks."""
    import run_app
    return run_app


@pytest.fixture(scope="session")
def client(app_module):
    return app_module.server.test_client()


@pytest.fixture(scope="session")
def dependencies(client):
    return json.loads(client.get("/_dash-dependencies").data)


@pytest.fixture(scope="session")
def callbacks(client, dependencies, app_module):
    return CallbackCaller(client, dependencies, app_module.app.validation_layout)

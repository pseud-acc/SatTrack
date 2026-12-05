"""D-067: the five orbit classes and the highly elliptical flag in the app's data and controls.

Expected values come from the rules written out here with plain Python and pandas (GCAT's edges,
https://planet4589.org/space/gcat/web/intro/orbits.html), never from the pipeline macro or the app's helpers.
"""
import gzip
import json
import re
import shutil

import pandas as pd
import pytest

from _support import APP_DATA_DIR, REPO_ROOT

# The five classes' codes (owner, 30 Nov 2026: the buttons' codes are the values; VHEO is GCAT's) and full names
# (NASA Earth Observatory), written out
CLASSES = ["LEO", "MEO", "GSO", "GEO", "VHEO"]
NAMES = {"LEO": "Low Earth orbit", "MEO": "Medium Earth orbit", "GSO": "Geosynchronous orbit",
         "GEO": "Geostationary orbit", "VHEO": "Very high Earth orbit"}
OLD = {"HEO": "VHEO"}   # the only code from before D-067 that changed


def classify(period, inclination, eccentricity):
    """The D-067 rule, written out: GCAT GEO/S first, then by period (127 min, 23 h, 25 h)."""
    if period is None or pd.isna(period):
        return None
    if (1435.5 <= period <= 1436.5 and inclination is not None and inclination <= 3
            and eccentricity is not None and eccentricity <= 0.01):
        return "GEO"
    if period < 127:
        return "LEO"
    if period < 1380:
        return "MEO"
    if period <= 1500:
        return "GSO"
    return "VHEO"


def records():
    return json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))


# ---- the sample data follows the rules ------------------------------------------------------------------------------

def test_sample_objects_follow_the_five_class_rule_and_the_shape_flag():
    doc = records()
    assert doc["schema"] >= 3   # 4 (D-073) added operator_group_name only
    df = pd.DataFrame.from_records(doc["records"])
    want = [classify(p, i, e) for p, i, e in zip(df.orbital_period, df.inclination, df.eccentricity)]
    assert df["orbit_class"].tolist() == want
    assert df["flag_highly_elliptical"].tolist() == (df["eccentricity"] >= 0.50).astype(int).tolist()
    assert set(df["orbit_class"]) == set(CLASSES)                    # every class is in the sample
    assert df.loc[df.flag_highly_elliptical == 1, "orbit_class"].nunique() > 1   # the shape crosses classes


def test_sample_csv_orbit_class_follows_the_rule():
    """The CSV sample's element sets are older than the objects sample's (tests/app_data/README.md): a row takes the
    class of its objects record, which the app filters with, or, for an object not in it, of its own elements."""
    df = pd.read_csv(APP_DATA_DIR / "satcat_tle.csv")
    objects = {r["satcat_id"]: r for r in records()["records"]}
    want = [classify(objects[s]["orbital_period"], objects[s]["inclination"], objects[s]["eccentricity"])
            if s in objects else classify(p, i, e)
            for s, p, i, e in zip(df.SatCatId, df.OrbitalPeriod, df.Inclination, df.Eccentricity)]
    assert df["OrbitClass"].tolist() == want
    assert (~df.SatCatId.isin(objects)).sum() == 2


# ---- the controls -------------------------------------------------------------------------------------------------

def test_buttons_show_the_abbreviations_and_cards_name_them():
    """Owner, 30 Nov 2026 (option a): LEO · MEO · GSO · GEO · VHEO on the buttons, which are also the values; each
    card names the class in full with its code; no bare "HEO" anywhere."""
    from app.layouts.components.filters.orbit_filter import ORBIT_HELP, create_orbit_filter
    from app.helper.helper__app_data import create_data_filters, DEFAULT_ORBITS
    assert list(ORBIT_HELP) == CLASSES == DEFAULT_ORBITS
    assert [v[0] for v in ORBIT_HELP.values()] == ["LEO", "MEO", "GSO", "GEO", "VHEO"]
    assert [v[1] for v in ORBIT_HELP.values()] == [f"{NAMES[c]} ({c})" for c in CLASSES]
    assert "VHEO" in ORBIT_HELP["VHEO"][3]        # GCAT's own code, cited
    for button, title, height, rule in ORBIT_HELP.values():
        assert not re.search(r"\bHEO\b", " ".join((button, title, height, rule)))
    control = create_orbit_filter(create_data_filters(pd.read_csv(APP_DATA_DIR / "satcat_tle.csv")))
    checklist = next(c for c in control.children if getattr(c, "id", None) == "orbit-filter-checkbox")
    assert [o["value"] for o in checklist.options] == CLASSES
    assert [o["label"].children for o in checklist.options] == ["LEO", "MEO", "GSO", "GEO", "VHEO"]
    assert "st-seg-fit" in checklist.className.split()


def test_no_trial_mock_ups_are_left():
    source = (REPO_ROOT / "app" / "layouts" / "components" / "filters" / "orbit_filter.py").read_text(encoding="utf-8")
    css = (REPO_ROOT / "assets" / "05_panel.css").read_text(encoding="utf-8")
    assert "MOCK" not in source and "SATTRACK_ORBIT_MOCKS" not in source and "import os" not in source
    assert "TRIAL ONLY" not in css and "st-seg-rows" not in css


def test_old_orbit_codes_in_links_open_the_classes_that_replaced_them():
    from app.helper.helper__app_data import OLD_ORBIT_CODES, ORBIT_NAMES
    from app.layouts.layout_sat_visualisations import preset_from
    assert OLD_ORBIT_CODES == OLD
    assert ORBIT_NAMES == NAMES
    assert preset_from("?orbit=HEO&orbit=GEO", {}) == {"orbit": ["GEO", "VHEO"]}   # an old link still opens


# ---- data from before D-067 still works (transitional) --------------------------------------------------------------

def test_a_pre_d067_document_is_brought_up_to_it():
    from app.helper.helper__app_data import upgrade_pre_d067
    doc = {"schema": 2, "records": [
        {"satcat_id": 1, "orbit_class": "LEO", "eccentricity": 0.001},
        {"satcat_id": 2, "orbit_class": "MEO", "eccentricity": 0.72},
        {"satcat_id": 3, "orbit_class": "HEO", "eccentricity": 0.50},
        {"satcat_id": 4, "orbit_class": None, "eccentricity": None}]}
    assert upgrade_pre_d067(doc) is True
    assert [(r["orbit_class"], r["flag_highly_elliptical"]) for r in doc["records"]] == [
        ("LEO", 0), ("MEO", 1), ("VHEO", 1), (None, 0)]
    new = {"schema": 3, "records": [{"orbit_class": "LEO"}]}
    assert upgrade_pre_d067(new) is False and new["records"] == [{"orbit_class": "LEO"}]   # schema 3: untouched


@pytest.fixture
def old_data_dir(tmp_path):
    """The sample as the pipeline wrote it before D-067: schema 2, codes, no flag (gzip copy only: the app reads the
    records from gzip, and an upgrade replaces both encodings)."""
    out = tmp_path / "app"
    shutil.copytree(APP_DATA_DIR, out)
    doc = records()
    doc["schema"] = 2
    back = {v: k for k, v in OLD.items()}
    for rec in doc["records"]:
        rec["orbit_class"] = back.get(rec["orbit_class"], rec["orbit_class"])
        del rec["flag_highly_elliptical"]
    (out / "objects.json.br").unlink()
    (out / "objects.json.gz").write_bytes(gzip.compress(json.dumps(doc).encode("utf-8")))
    return out, doc


def test_the_app_upgrades_pre_d067_data_at_start_up(old_data_dir, monkeypatch):
    """After the merge the app deploys at once, while S3 keeps the old data until the next pipeline run (or longer if
    a run fails). The orbit filter must still work: the served dataset and the filter table carry the new codes."""
    import brotli
    from app.core import filter_spec, state
    path, old = old_data_dir
    monkeypatch.setenv("SATTRACK_APP_DATA_DIR", str(path))
    monkeypatch.delenv("SATTRACK_S3_BUCKET", raising=False)
    data = state.initialise_app_data()
    served = data["data"]["datasets"]["objects"]
    assert set(served) == {"br", "gzip"}
    gz = json.loads(gzip.decompress(served["gzip"]["body"]))
    assert json.loads(brotli.decompress(served["br"]["body"])) == gz
    want = {r["satcat_id"]: (OLD.get(r["orbit_class"], r["orbit_class"]), int(r["eccentricity"] >= 0.50))
            for r in old["records"]}
    assert any(r["orbit_class"] == "HEO" for r in old["records"])        # the old data really has the old code
    assert {r["satcat_id"]: (r["orbit_class"], r["flag_highly_elliptical"]) for r in gz["records"]} == want
    table = data["filter"]["table"]
    spec = {"version": 1, "clauses": [{"field": "orbit_class", "op": "in", "value": ["LEO"]}]}
    assert int(filter_spec.apply(spec, table).sum()) == sum(1 for v in want.values() if v[0] == "LEO") > 0

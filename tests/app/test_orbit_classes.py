"""D-067: the five orbit classes and the highly elliptical flag in the app's data and controls.

Expected values come from the rules written out here with plain Python and pandas (GCAT's edges,
https://planet4589.org/space/gcat/web/intro/orbits.html), never from the pipeline macro or the app's helpers.
"""
import gzip
import json
import re

import pandas as pd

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


def test_orbit_names_match_the_filter_panel_and_the_contract():
    """The panel's full names are the app's (helper__app_data.ORBIT_NAMES), keyed by the five codes the objects
    contract allows (D-067); its geostationary code is one of them. (static/viewer/selection.js's ORBIT_NAMES, the
    selection card's; moved from tests/e2e/test_selection.py on 14 Dec 2026, unchanged: it needs no browser.)"""
    import re
    from app.helper.helper__app_data import ORBIT_NAMES
    js = (REPO_ROOT / "static" / "viewer" / "selection.js").read_text(encoding="utf-8")
    block = js[js.index("export const ORBIT_NAMES"):].split("};", 1)[0]
    assert dict(re.findall(r'(\w+): "([^"]+)"', block)) == ORBIT_NAMES
    contract = json.loads((REPO_ROOT / "app" / "contracts" / "objects.schema.json").read_text(encoding="utf-8"))
    classes = contract["$defs"]["record"]["properties"]["orbit_class"]["anyOf"][0]["enum"]
    assert list(ORBIT_NAMES) == classes
    assert re.search(r'export const GEOSTATIONARY = "([^"]+)"', js).group(1) == "GEO"
    assert "HEO" not in ORBIT_NAMES   # never the bare acronym (owner, 30 Nov 2026)

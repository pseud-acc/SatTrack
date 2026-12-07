"""Unit tests: app/helper/helper__app_data.py (sidebar filter options, and the sidebar's values as a filter spec).

Scope: each sidebar control, and one combination, selects exactly the satellites an independent pandas filter over
the app CSV selects (minus objects sgp4 can't propagate). This was the baseline the roadmap's filter spec (2.2/2.3)
had to reproduce; since the Plotly 2D map went (roadmap 3.6, D-080) the spec is applied to the filter table directly,
as every view does. Positions are covered in test_satellite_position.py and test_table_display.py.
"""


import pytest

from _support import ALL_ORBITS, ALL_STATUS, APP_DATA_DIR, expected_ids, propagates
from app.core import filter_spec
from app.helper.helper__app_data import create_data_filters, sidebar_filter_spec


@pytest.fixture(scope="module")
def filters(sample_df):
    """(sidebar options, filter table from the sample's objects dataset)"""
    datasets = {"gzip": {"body": (APP_DATA_DIR / "objects.json.gz").read_bytes()}}
    return create_data_filters(sample_df.copy()), filter_spec.table_from_dataset(datasets)


def run(df, filters, when, **kw):
    """The CSV satellites the sidebar's spec selects (its starting values, everything selected, overridden by kw) that
    sgp4 can place at `when`: the spec applied to the filter table, as the views apply it."""
    options, table = filters
    args = dict(status=ALL_STATUS, orbit=ALL_ORBITS, satname=None, satcatid=None, owner=[], launchvehicle=[],
                purpose=[], year=list(options["launchyear"]))
    args.update(kw)
    spec = sidebar_filter_spec(**args)
    ids = set() if spec is None else set(table.loc[filter_spec.apply(spec, table), "satcat_id"])
    placed = set(df.loc[propagates(df, when), "SatCatId"])
    return ids & placed, args


def test_options_built_from_the_data(sample_df, filters):
    options, _ = filters
    assert options["orbit"] == ALL_ORBITS
    assert list(options["launchyear"]) == [sample_df.LaunchYear.min(), sample_df.LaunchYear.max()]
    assert options["owner"] == sorted(sample_df.Owner.unique())
    assert options["launchvehicle"] == sorted(sample_df.LaunchVehicleClass.unique())
    assert options["purpose"] == sorted({p for v in sample_df.Purpose for p in v.split("/")})
    # No name or SATCAT lists: the search list comes from /data/search.json (D-052; tests/app/test_search_index.py)
    assert "satname" not in options and "satcatid" not in options


@pytest.mark.parametrize("case", [
    {},                                                  # starting state: everything
    {"status": "Active"},
    {"status": "Inactive"},
    {"orbit": ["GEO"]},
    {"orbit": ["LEO", "VHEO"]},
    {"satcatid": "first"},
    {"satname": "first"},
    {"owner": "most_common"},
    {"launchvehicle": "most_common"},
    {"purpose": ["Communications"]},
    {"year": [2000, 2010]},
    {"status": "Active", "orbit": ["GEO"], "owner": "most_common", "year": [2000, 2026]},
    # More baseline for the filter spec (2.2/2.3): multi-value selections, a single year, contradictions
    {"owner": "top_two"},
    {"launchvehicle": "top_two"},
    {"purpose": ["Navigation", "Scientific studies"]},
    {"year": [2015, 2015]},
    {"satname": "first", "satcatid": "second"},           # name and id of different satellites -> nothing
    {"satname": "first", "status": "other_status"},       # selected satellite excluded by another filter
    {"orbit": []},
], ids=lambda c: ",".join(c) or "everything")
def test_filter_returns_exact_set(sample_df, filters, t_ref, case):
    first, second = sample_df.iloc[0], sample_df.iloc[1]
    top = lambda col, n: list(sample_df[col].value_counts().index[:n])  # noqa: E731
    resolve = {
        ("satcatid", "first"): lambda: str(first.SatCatId),
        ("satcatid", "second"): lambda: str(second.SatCatId),
        ("satname", "first"): lambda: first.ObjectName,
        ("owner", "most_common"): lambda: top("Owner", 1),
        ("owner", "top_two"): lambda: top("Owner", 2),
        ("launchvehicle", "most_common"): lambda: top("LaunchVehicleClass", 1),
        ("launchvehicle", "top_two"): lambda: top("LaunchVehicleClass", 2),
        ("status", "other_status"): lambda: "Inactive" if first.Status == "Active" else "Active",
    }
    kw = {k: resolve[(k, v)]() if isinstance(v, str) and (k, v) in resolve else v for k, v in case.items()}
    got, args = run(sample_df, filters, t_ref, **kw)
    assert got == expected_ids(sample_df, t_ref, **args)

"""tests/e2e/split_groups.py: the durations file for pytest-split and the check that each browser test ran once."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("split_groups", ROOT / "tests/e2e/split_groups.py")
split_groups = importlib.util.module_from_spec(spec)
spec.loader.exec_module(split_groups)

IDS = [
    "tests/e2e/test_csp_enforced.py::test_page_loads_with_no_csp_violation[/in-orbit/countries]",
    "tests/e2e/test_timebar.py::test_pause_play_speeds_and_back_to_live",
    "tests/e2e/test_look_now.py::test_look[a b.c]",
]


def junit(path: Path, ids: list[str]) -> Path:
    """A JUnit file the way pytest writes it: classname is the dotted module, name the test with its parameters."""
    cases = "".join(f'<testcase classname="{c}" name="{n}" time="1.5" />'
                    for c, n in (split_groups.junit_key(i) for i in ids))
    path.write_text(f'<testsuites><testsuite name="pytest">{cases}</testsuite></testsuites>', encoding="utf-8")
    return path


def collected(path: Path, ids: list[str]) -> Path:
    path.write_text("\n".join(ids) + f"\n\n{len(ids)} tests collected in 1.00s\n", encoding="utf-8")
    return path


@pytest.mark.parametrize("nodeid", IDS)
def test_node_ids_survive_the_round_trip_through_junit(nodeid):
    assert split_groups.nodeid(*split_groups.junit_key(nodeid)) == nodeid


def test_durations_file_maps_each_test_to_its_junit_seconds(tmp_path):
    out = tmp_path / "durations.json"
    split_groups.durations([junit(tmp_path / "a.xml", IDS[:2]), junit(tmp_path / "b.xml", IDS[2:])], out)
    assert json.loads(out.read_text(encoding="utf-8")) == {i: 1.5 for i in IDS}


def test_check_passes_when_the_groups_cover_the_suite_once(tmp_path):
    all_ids = collected(tmp_path / "all.txt", IDS)
    groups = [junit(tmp_path / "1.xml", IDS[:1]), junit(tmp_path / "2.xml", IDS[1:])]
    assert split_groups.check([all_ids, all_ids], groups) == 0


@pytest.mark.parametrize("groups", [[IDS[:1], IDS[1:2]], [IDS[:2], IDS[1:]], [IDS, IDS[:0] + ["tests/e2e/x.py::y"]]],
                         ids=["a test never ran", "a test ran twice", "a test ran that was not collected"])
def test_check_fails_when_the_split_drops_or_repeats_a_test(tmp_path, groups):
    all_ids = collected(tmp_path / "all.txt", IDS)
    files = [junit(tmp_path / f"{n}.xml", ids) for n, ids in enumerate(groups)]
    assert split_groups.check([all_ids], files) == 1


def test_check_fails_when_the_groups_collected_different_suites(tmp_path):
    files = [collected(tmp_path / "a.txt", IDS), collected(tmp_path / "b.txt", IDS[:2])]
    assert split_groups.check(files, [junit(tmp_path / "1.xml", IDS)]) == 1


def test_the_committed_durations_name_only_tests_that_exist():
    """A durations file pointing at deleted files would misbalance the groups; refresh it (split_groups.py)."""
    durations = json.loads((ROOT / "tests/e2e/.test_durations").read_text(encoding="utf-8"))
    assert durations and all(seconds >= 0 for seconds in durations.values())
    assert {i.split("::")[0] for i in durations} <= {
        p.relative_to(ROOT).as_posix() for p in (ROOT / "tests/e2e").glob("test_*.py")}

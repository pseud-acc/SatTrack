"""tests/e2e/split_groups.py: the groups the browser tests run in, and the check that each test ran once."""

import importlib.util
import re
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


def test_times_add_up_each_files_seconds_in_its_group(tmp_path):
    found = split_groups.times([junit(tmp_path / "a.xml", IDS[:2]), junit(tmp_path / "b.xml", IDS[1:2])])
    assert set(found) == set(split_groups.GROUPS)
    assert found["tracker-globe"]["tests/e2e/test_timebar.py"] == 3.0 and found["whole-site"]["tests/e2e/test_csp_enforced.py"] == 1.5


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


def test_every_browser_test_file_is_in_exactly_one_group():
    """A new test file in no group would never run in the pull request's checks: add it to GROUPS (split_groups.py)."""
    grouped = [f for key in split_groups.GROUPS for f in split_groups.group_files(key)]
    assert sorted(grouped) == sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "tests/e2e").glob("test_*.py"))


def test_the_workflow_runs_every_group_under_its_name():
    text = (ROOT / ".github/workflows/app-e2e.yml").read_text(encoding="utf-8")
    jobs = re.findall(r'^ +- \{key: ([\w-]+), name: "([^"]+)"\}$', text, re.M)
    assert jobs == [(key, name) for key, (name, _) in split_groups.GROUPS.items()]

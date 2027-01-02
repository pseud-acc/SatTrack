"""The groups the browser tests run in (app-e2e.yml): one parallel job per subject, so a failed check says what broke.

GROUPS below is the one list. Every tests/e2e/test_*.py is in exactly one group; tests/app/test_e2e_split_groups.py fails
when a new file is in none, or when app-e2e.yml's jobs differ from the list. Commands, standard library only:

    files   The test files of one group, for pytest's command line.
    list    The groups' keys, one a line.
    times   Seconds of tests in each group and file, from a CI run's JUnit XML: move a file when one group grows long.
    check   Fail unless the groups' JUnit XML, taken together, holds every collected test exactly once.

For times:

    gh run download <run id> -p 'e2e-junit*' -D "$TMP/e2e-junit"      # one folder per group
    python tests/e2e/split_groups.py times "$TMP"/e2e-junit/*/*.xml

Each JUnit time is the test's setup, call and teardown together (pytest's junit_duration_report default, "total").
"""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # the repo root, pytest's rootdir (it holds pyproject.toml)

# key: (the name shown in the pull request's checks, the test files without "test_" and ".py")
GROUPS: dict[str, tuple[str, tuple[str, ...]]] = {
    "tracker-globe": ("Tracker: globe and time bar", ("viewer", "timebar", "offline", "request_recorder", "sea_ice")),
    "tracker-finding": ("Tracker: search, filters and satellite details", (
        "selection", "panel_tabs", "filter_spec_browser", "list_grid", "satellite_page", "satellite_uses")),
    "layout": ("Tracker layout and the menu bar", (
        "floating_no_overlap", "zoom_clear_of_key", "bottom_controls_on_screen", "phone_sheet_fits", "top_bar")),
    "passes": ("Front page, passes and radio", ("home", "passes", "passes_layout", "passes_many", "look_now", "radio")),
    "launches": ("Launches and re-entries", ("launches", "launches_entry", "launch_history", "explore_forecasts", "explore_reentries",
        "reentries_entry")),
    "orbits": ("Orbit changes and close passes", ("orbit_changes", "close_passes", "close_pass_history")),
    "fleets": ("Fleets and in orbit", (
        "fleet_pages", "fleet_profiles", "fcc_filings", "explore_cards_fit", "explore_countries_orbits", "explore_landing", "in_orbit_entry", "tracker_entry",
        "explore_missions_operators", "explore_now", "explore_over_time", "explore_panels")),
    "whole-site": ("Whole site: every control, journeys, privacy, accessibility", (
        "production_controls", "journeys", "privacy", "accessibility", "csp_enforced", "click_count", "page_intro", "who_its_for")),
}


def group_files(key: str) -> list[str]:
    return [f"tests/e2e/test_{name}.py" for name in GROUPS[key][1]]


def junit_cases(path: Path) -> list[tuple[str, str, float]]:
    """(classname, name, seconds) for each test case in one JUnit XML file."""
    return [(case.get("classname", ""), case.get("name", ""), float(case.get("time") or 0))
            for case in ET.parse(path).getroot().iter("testcase")]


def junit_key(nodeid: str) -> tuple[str, str]:
    """A pytest node id as JUnit's (classname, name), the way pytest's junitxml plugin writes them."""
    path, *names = nodeid.split("::")
    module = path.removesuffix(".py").replace("/", ".")
    return ".".join([module, *names[:-1]]), names[-1]


def nodeid(classname: str, name: str) -> str:
    """JUnit's (classname, name) back to a node id: the longest dotted prefix that is a .py file is the module."""
    parts = classname.split(".")
    for cut in range(len(parts), 0, -1):
        path = "/".join(parts[:cut]) + ".py"
        if (ROOT / path).is_file():
            return "::".join([path, *parts[cut:], name])
    raise SystemExit(f"no test file for JUnit classname {classname!r}")


def times(junit: list[Path]) -> dict[str, dict[str, float]]:
    """Seconds of tests per file in each group, longest group first."""
    by_file: Counter[str] = Counter()
    for path in junit:
        for classname, name, seconds in junit_cases(path):
            by_file[nodeid(classname, name).split("::")[0]] += seconds
    found = {key: {f: by_file[f] for f in sorted(group_files(key), key=lambda f: -by_file[f])} for key in GROUPS}
    return dict(sorted(found.items(), key=lambda kv: -sum(kv[1].values())))


def check(collected: list[Path], junit: list[Path]) -> int:
    """Every group lists the whole suite (pytest --collect-only -q); the lists must agree and match the JUnit."""
    suites = []
    for path in collected:
        ids = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if "::" in line]
        suites.append(Counter(junit_key(i) for i in ids))
    if not suites or not suites[0]:
        print("No collected tests to compare against.")
        return 1
    if any(s != suites[0] for s in suites[1:]):
        print("The groups collected different suites.")
        return 1
    expected = set(suites[0])
    ran = Counter((c, n) for path in junit for c, n, _ in junit_cases(path))
    twice = sorted(k for k, count in ran.items() if count > 1)
    missing = sorted(expected - set(ran))
    extra = sorted(set(ran) - expected)
    for label, keys in (("ran in more than one group", twice), ("collected but never ran", missing),
                        ("ran but not collected", extra)):
        for classname, name in keys:
            print(f"{label}: {classname}::{name}")
    print(f"{len(expected)} tests collected, {sum(ran.values())} results from {len(junit)} groups.")
    return 1 if twice or missing or extra else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    f = sub.add_parser("files", help="the test files of one group")
    f.add_argument("group", choices=GROUPS)
    sub.add_parser("list", help="the groups' keys")
    t = sub.add_parser("times", help="seconds of tests in each group and file")
    t.add_argument("junit", nargs="+", type=Path)
    c = sub.add_parser("check", help="every collected test ran exactly once across the groups")
    c.add_argument("--collected", nargs="+", type=Path, required=True)
    c.add_argument("--junit", nargs="+", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "files":
        print("\n".join(group_files(args.group)))
        return 0
    if args.command == "list":
        print("\n".join(GROUPS))
        return 0
    if args.command == "times":
        for key, files in times(args.junit).items():
            print(f"{sum(files.values()):6.0f} s  {GROUPS[key][0]}")
            for file, seconds in files.items():
                print(f"{seconds:10.0f} s  {file}")
        return 0
    return check(args.collected, args.junit)


if __name__ == "__main__":
    sys.exit(main())

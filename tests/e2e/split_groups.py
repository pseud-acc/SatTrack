"""Tools for running the browser tests in parallel groups (app-e2e.yml, pytest-split).

Two commands, standard library only:

    durations  Turn JUnit XML from a CI run into pytest-split's durations file (test id -> seconds).
    check      Fail unless the groups' JUnit XML, taken together, holds every collected test exactly once.

Refresh the durations (after adding or removing many tests, or when the groups' times drift apart):

    gh run list --workflow pr.yml --status success --limit 5          # or merge.yml; pick a run that ran app e2e
    gh run download <run id> -p 'e2e-junit*' -D "$TMP/e2e-junit"      # one folder per group
    python tests/e2e/split_groups.py durations "$TMP"/e2e-junit/*/*.xml --out tests/e2e/.test_durations

Each JUnit time is the test's setup, call and teardown together (pytest's junit_duration_report default, "total").
A test missing from the file is given the average of the others, so a new test never stops the split.
"""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # the repo root, pytest's rootdir (it holds pyproject.toml)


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


def durations(junit: list[Path], out: Path) -> None:
    times: dict[str, float] = {}
    for path in junit:
        for classname, name, seconds in junit_cases(path):
            times[nodeid(classname, name)] = round(seconds, 3)
    if not times:
        raise SystemExit("no test cases in the JUnit files")
    out.write_text(json.dumps(dict(sorted(times.items())), indent=1) + "\n", encoding="utf-8")
    print(f"{len(times)} tests, {sum(times.values()):.0f} s in all -> {out}")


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
    d = sub.add_parser("durations", help="JUnit XML -> pytest-split durations file")
    d.add_argument("junit", nargs="+", type=Path)
    d.add_argument("--out", type=Path, default=ROOT / "tests/e2e/.test_durations")
    c = sub.add_parser("check", help="every collected test ran exactly once across the groups")
    c.add_argument("--collected", nargs="+", type=Path, required=True)
    c.add_argument("--junit", nargs="+", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "durations":
        durations(args.junit, args.out)
        return 0
    return check(args.collected, args.junit)


if __name__ == "__main__":
    sys.exit(main())

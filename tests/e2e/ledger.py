"""The browser tests' ledger: how many tests, fixed waits and page-width checks each file holds (D-145).

``tests/app/test_browser_test_rules.py`` fails when a file no longer matches ``ledger.json``, so a browser test
cannot be added, and a fixed wait or a layout check of a page's own cannot slip in, without the ledger changing
in the same pull request, where a reviewer sees it. After a deliberate change, write the ledger again:

    python tests/e2e/ledger.py --write
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEDGER = HERE / "ledger.json"
# The one place that checks every page fits its window (D-145, rule 4).
SHARED_LAYOUT_CHECK = "test_site_sweep.py"

_FIXED_WAIT = re.compile(r"\bwait_for_timeout\(|\btime\.sleep\(|(?<![\w.])sleep\(")
_PAGE_WIDTH = re.compile(r"documentElement\.scrollWidth")


def count(path: Path) -> dict[str, int]:
    """One file's figures, from its text alone (no browser, nothing imported)."""
    text = path.read_text(encoding="utf-8")
    code = [line.split("#", 1)[0] for line in text.splitlines()]
    tests = sum(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")
        for node in ast.walk(ast.parse(text))
    )
    widths = 0 if path.name == SHARED_LAYOUT_CHECK else sum(len(_PAGE_WIDTH.findall(line)) for line in code)
    return {
        "tests": tests,
        "fixed_waits": sum(len(_FIXED_WAIT.findall(line)) for line in code),
        "page_width_checks": widths,
    }


def measure() -> dict[str, dict[str, int]]:
    return {path.name: count(path) for path in sorted(HERE.glob("test_*.py"))}


def read() -> dict[str, dict[str, int]]:
    return json.loads(LEDGER.read_text(encoding="utf-8"))["files"]


def write() -> None:
    files = measure()
    totals = {key: sum(f[key] for f in files.values()) for key in ("tests", "fixed_waits", "page_width_checks")}
    LEDGER.write_text(json.dumps({"totals": totals, "files": files}, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(totals)


if __name__ == "__main__":
    if sys.argv[1:] == ["--write"]:
        write()
    else:
        print(__doc__)

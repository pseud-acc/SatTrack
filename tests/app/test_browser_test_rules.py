"""The rules that keep the browser tests from growing back (D-145), as far as a machine can check them.

A browser test costs seconds where a test here costs milliseconds, and in December 2026 they grew fivefold in a
month. These checks make every addition a visible line in ``tests/e2e/ledger.json``.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

E2E = Path(__file__).resolve().parents[1] / "e2e"
_spec = importlib.util.spec_from_file_location("e2e_ledger", E2E / "ledger.py")
ledger = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ledger)

HOW = "If it is meant, run `python tests/e2e/ledger.py --write` and say why in the pull request (D-145)."


def _differences(key: str) -> tuple[list[str], list[str]]:
    now, then = ledger.measure(), ledger.read()
    up = [f"{name}: {then.get(name, {}).get(key, 0)} -> {figures[key]}" for name, figures in now.items()
          if figures[key] > then.get(name, {}).get(key, 0)]
    down = [f"{name}: {figures[key]} -> {now.get(name, {}).get(key, 0)}" for name, figures in then.items()
            if now.get(name, {}).get(key, 0) < figures[key]]
    return up, down


def test_no_fixed_wait_is_added_to_a_browser_test():
    """Rule 6: a test waits for the thing itself (a locator, ``wait_for_function``), never a set time."""
    up, _ = _differences("fixed_waits")
    assert not up, f"A fixed wait (wait_for_timeout or sleep) was added: {up}. Wait for the thing itself. {HOW}"


def test_layout_is_checked_in_the_shared_check_only():
    """Rule 4: 'no wider than the window' is asked in one place; a new page joins that check's list."""
    up, _ = _differences("page_width_checks")
    assert not up, (f"A page-width check was added outside {ledger.SHARED_LAYOUT_CHECK}: {up}. "
                    f"Add the page to the shared check's list. {HOW}")


def test_a_new_browser_test_is_entered_in_the_ledger():
    """Rule 2: a browser test needs a reason, so adding one is a line a reviewer sees, not a side effect."""
    up, _ = _differences("tests")
    assert not up, (f"Browser tests were added: {up}. A browser test needs a reason only a browser can answer: an "
                    f"interaction, a drawing, a layout, or a problem the owner reported. Words, links, redirects "
                    f"and numbers belong in tests/app. {HOW}")


def test_the_ledger_is_not_left_higher_than_the_files():
    """Rule 1 and the ratchet: when a count falls, the ledger falls with it, so it cannot rise again unseen."""
    stale = {key: _differences(key)[1] for key in ("tests", "fixed_waits", "page_width_checks")}
    stale = {key: names for key, names in stale.items() if names}
    assert not stale, (f"The ledger holds more than the files do: {stale}. A removed test needs its record of what "
                       f"checked it before and what checks it now. {HOW}")


def test_the_ledgers_totals_add_up():
    import json

    whole = json.loads(ledger.LEDGER.read_text(encoding="utf-8"))
    for key, total in whole["totals"].items():
        assert total == sum(figures[key] for figures in whole["files"].values()), key

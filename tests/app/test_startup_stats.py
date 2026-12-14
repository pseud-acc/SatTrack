"""The start-up comparison's rule (D-042 as amended for issue #136, tests/e2e/startup_stats.py) on simulated visits:
no browser, about a second.

The noise model is fitted to the CI job summaries of 105 pull-request runs, 24 Nov - 7 Dec 2026 (each run's median of
3 visits a side, the rule before #136): a visit's time is the runner's speed x (1 + a 6% normal wobble), and 15% of
visits pick up an extra 200-500 ms in "Records built + first samples" (and so in "First positions"). The model gives
the old rule's false-failure rate as about 5%; CI saw 5 of 105 (4.8%). Its quantiles of branch/baseline - 1 for
first positions (5/10/25/50/75/90/95%: -17/-10/-5/0/+5/+11/+21%) match CI's (-18/-11/-4/0/+3/+12/+23%).

The size of slow-down D-042 is there to catch: a phase over 20% and over 150 ms slower. On CI's ~900 ms to first
positions that is about +180 ms; the rule must catch +300 ms (+33%) nearly always and +250 ms (+28%) most of the time.

Moved here from tests/e2e on 14 Dec 2026 (no browser: it belongs with the fast tests); the rule itself stays in
tests/e2e/startup_stats.py, where test_viewer.py's start-up comparison uses it.
"""
import random
import sys
from pathlib import Path

# appended, not prepended: tests/e2e holds modules named like this folder's tests, which must still be found here first
sys.path.append(str(Path(__file__).resolve().parents[1] / "e2e"))
from startup_stats import compare, decide, failed_phases, lower_quartile, regressed  # noqa: E402

PHASES = (("viewer", "Globe created"), ("ready", "Records built + first samples"),
          ("firstPositions", "First positions"))
CI_MS = {"viewer": 280, "ready": 880, "firstPositions": 900}   # CI's typical figures (ms after the viewer started)
WOBBLE, HIT, EXTRA_MS = 0.06, 0.15, (200, 500)


def visit(rng, slower_ms=0, speed=1.0):
    """One simulated cold visit; `slower_ms` is a real slow-down in building the records (every visit pays it)."""
    k = speed * (1 + rng.gauss(0, WOBBLE))
    extra = rng.uniform(*EXTRA_MS) if rng.random() < HIT else 0
    return {"viewer": CI_MS["viewer"] * k,
            "ready": CI_MS["ready"] * k + slower_ms + extra,
            "firstPositions": CI_MS["firstPositions"] * k + slower_ms + extra}


def failure_rate(rng, trials, slower_ms=0):
    def measure(n):
        return [visit(rng, slower_ms) for _ in range(n)], [visit(rng) for _ in range(n)]
    return sum(bool(failed_phases(decide(measure, PHASES)[0])) for _ in range(trials)) / trials


def old_rule_failure_rate(rng, trials):
    """D-042 before #136: 3 visits a side, each side's median visit (by first positions), no confirmation."""
    def median_visit(visits):
        return sorted(visits, key=lambda v: v["firstPositions"])[1]
    fails = 0
    for _ in range(trials):
        p, b = median_visit([visit(rng) for _ in range(3)]), median_visit([visit(rng) for _ in range(3)])
        fails += any(regressed(p[n], b[n]) for n, _ in PHASES)
    return fails / trials


def test_the_noise_model_reproduces_ci_false_failures_under_the_old_rule():
    assert 0.03 <= old_rule_failure_rate(random.Random(136), 20_000) <= 0.07   # CI: 5 of 105


def test_unchanged_code_almost_never_fails():
    assert failure_rate(random.Random(1), 20_000) <= 0.005


def test_a_real_slow_down_of_the_size_d042_cares_about_still_fails():
    rng = random.Random(2)
    assert failure_rate(rng, 2_000, slower_ms=300) >= 0.95    # +33%
    assert failure_rate(rng, 2_000, slower_ms=250) >= 0.80    # +28%
    assert failure_rate(rng, 2_000, slower_ms=600) == 1.0     # +67%


def test_the_failure_names_the_phase_and_phases_stay_in_order():
    rng = random.Random(3)
    branch = [visit(rng, slower_ms=600) for _ in range(5)]
    baseline = [visit(rng) for _ in range(5)]
    rows = compare(branch, baseline, PHASES)
    assert failed_phases(rows) == ["Records built + first samples", "First positions"]
    for side in (2, 3):
        values = [r[side] for r in rows]
        assert values == sorted(values)


def test_runner_speed_cancels_out():
    """A runner twice as slow, for both apps: no failure."""
    rng = random.Random(4)
    branch = [visit(rng, speed=2.0) for _ in range(5)]
    baseline = [visit(rng, speed=2.0) for _ in range(5)]
    assert failed_phases(compare(branch, baseline, PHASES)) == []


def test_confirmation_round_runs_only_when_the_first_flags_something():
    rounds = []

    def measure(n):
        rounds.append(n)
        slow = 600 if len(rounds) == 1 else 0     # a slow patch on the runner during round 1 only
        return ([{"ready": 900 + slow, "firstPositions": 920 + slow} for _ in range(n)],
                [{"ready": 900, "firstPositions": 920} for _ in range(n)])
    rows, branch, baseline, first = decide(measure, PHASES)
    assert rounds == [5, 5] and len(branch) == len(baseline) == 10
    assert first == ["Records built + first samples", "First positions"]
    assert failed_phases(rows) == []                 # the pooled lower quartile is the fast round's

    rounds.clear()
    rounds.append("skip the slow patch")
    _, branch, _, first = decide(measure, PHASES)
    assert first is None and len(branch) == 5


def test_lower_quartile():
    assert lower_quartile([5, 1, 4, 2, 3]) == 2
    assert lower_quartile(range(10, 0, -1)) == 3
    assert lower_quartile([7]) == 7

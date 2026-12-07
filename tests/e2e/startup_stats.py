"""The start-up comparison's rule (D-042, amended for issue #136): how this branch's cold visits are compared with the
baseline's. Plain Python, no browser, so tests/e2e/test_startup_stats.py can check the rule's false-failure rate and
power on simulated visits in a second.

Why the lower quartile and not the median: on GitHub's shared runners a visit now and then picks up an extra
200-500 ms in "Records built + first samples" (probably the worker's "ready" message waiting behind other work on a
busy runner). Those delays only ever add time. The median of 3 visits moved whenever two of the three were hit, which
happened on about 1 PR run in 20 (5 of 105 runs, 24 Nov - 7 Dec 2026; each of those branches passed this check on its
next run, and two were a docs-only branch and a Dependabot bump). The lower quartile of 5 visits (the second fastest)
needs four of the five hit to move, while a real slow-down, which slows every visit, moves it just as it moves the
median.
"""
REGRESSION_LIMIT = 1.20      # a phase fails if it is over 20% slower than the baseline's ...
REGRESSION_FLOOR_MS = 150    # ... and over 150 ms slower (smaller differences are noise on a shared runner)
STARTUP_VISITS = 5           # cold visits per app in a round; a flagged round is confirmed with a second round


def lower_quartile(values):
    """The lower quartile as an order statistic: of 5 visits the second fastest, of 10 the third fastest. Kept
    phase by phase; since the phases are cumulative (ms after the viewer started), the results stay in order."""
    ranked = sorted(values)
    return ranked[(len(ranked) - 1) // 4]


def regressed(branch_ms, baseline_ms):
    return branch_ms > baseline_ms * REGRESSION_LIMIT and branch_ms - baseline_ms > REGRESSION_FLOOR_MS


def compare(branch, baseline, phases):
    """Each phase's lower quartile on both sides. `branch` and `baseline`: lists of visits, each a dict of phase ->
    ms; `phases`: (name, label) pairs. Returns [(name, label, baseline_ms, branch_ms, failed)] for the phases both
    sides have."""
    rows = []
    for name, label in phases:
        b = [v[name] for v in baseline if name in v]
        p = [v[name] for v in branch if name in v]
        if len(b) != len(baseline) or len(p) != len(branch) or not b:
            continue
        b_ms, p_ms = lower_quartile(b), lower_quartile(p)
        rows.append((name, label, b_ms, p_ms, regressed(p_ms, b_ms)))
    return rows


def failed_phases(rows):
    return [label for _, label, _, _, bad in rows if bad]


def decide(measure_round, phases, visits=STARTUP_VISITS):
    """Round 1: `visits` cold visits a side (measure_round(visits) -> (branch, baseline) lists of phase dicts). If a
    phase fails, a confirmation round adds as many again and the verdict comes from all the visits pooled (the lower
    quartile of 10): a one-off slow patch on the runner rarely survives it, a real slow-down does. Returns
    (rows, branch visits, baseline visits, confirmed: None if no confirmation was needed, else the round-1 failures)."""
    branch, baseline = measure_round(visits)
    rows = compare(branch, baseline, phases)
    first = failed_phases(rows)
    if not first:
        return rows, branch, baseline, None
    more_branch, more_baseline = measure_round(visits)
    branch, baseline = branch + more_branch, baseline + more_baseline
    return compare(branch, baseline, phases), branch, baseline, first


def spread(values):
    """'fastest-slowest' for the summary, so each run leaves its per-visit spread on record."""
    return f"{min(values):,.0f}-{max(values):,.0f}"

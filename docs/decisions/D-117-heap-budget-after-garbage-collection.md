# D-117 CI reads the heap budget after a full garbage collection

**Status:** Accepted (owner approved, 23 Dec 2026) · **Date:** 2026-12-23 · **PRs:** this PR
**Component:** the viewer's CI budget check (`tests/e2e/test_viewer.py::test_budget_full_catalogue`, `heap_mb`) ·
**Tier:** light (contained: one test's measurement; the budget itself is unchanged)

Supersedes in part [D-027](D-027-performance-budget.md): how CI measures "heap ≤ 80 MB". D-027's limit, its other
limits and its release checks on the reference laptop stand. Sits beside [D-110](D-110-frame-budget-median-of-120-frames.md),
which changed how CI measures the main-thread limit.

## Context
D-027 set a heap budget of 80 MB and made it a CI check. The check read Chromium's `JSHeapUsedSize` straight after the
full-size catalogue loaded. That figure includes garbage the collector hasn't reached yet, so it depends on when the
browser last collected, not only on what the page keeps. On CI the same code read very different values:

| Branch (code at the time) | Run | Heap after load |
|---|---|---|
| main, last five merges (22–23 Dec) | merge.yml | 51.0, 51.6, 52.4, 52.6, 55.5 MB |
| feature/explore-countries-orbits | two PR runs | 66.0, 50.9 MB |
| feature/explore-over-time | two PR runs | 77.8, 57.7 MB |
| fix/events-reentries-links (links and breadcrumbs only) | two PR runs | 75.1, 81.0 MB (failed) |

#228 changed no viewer code, failed at 81.0 MB, and passed on a plain re-run.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **Full garbage collection, then read the heap** | Measures the memory the page keeps, which is what the budget is about; a real leak or bigger data still fails; no test time to speak of | Ignores garbage that would build up between collections in real use (that shows in frame-time checks, D-110) | Every later viewer feature is judged the same way |
| Median of several readings | Keeps the raw figure | Still reads collector timing; slower | – |
| Raise the limit for CI | Simple | Weakens D-027 (raising the budget needs a decision of its own); hides real growth | – |
| Retry the test on failure | No test change | Hides flakes and real regressions alike; costs a full re-run | – |

## Decision
- Before reading the heap, the test asks Chromium for a full garbage collection (DevTools `HeapProfiler.collectGarbage`),
  then reads `JSHeapUsedSize` as before.
- The **80 MB limit is kept**.
- The job summary labels the row "Heap after load (after garbage collection, D-117)".

The viewer's code is unchanged.

## Evidence
- CI readings above (23 Dec 2026), from the browser-test logs of the runs named.
- The readings after this change are recorded in the PR (CI run on this branch).

## Consequences
- The heap check fails only when the page keeps more memory, not when the collector runs late.
- Figures in older job summaries (before collection) and newer ones (after) aren't directly comparable; newer ones
  should be lower and steadier.
- Raising the 80 MB budget still needs a decision entry (D-027).

## Revisit when
- Readings after collection still vary by more than about 10 MB on the same code.
- A user-visible slowdown is traced to garbage build-up between collections: add a check on that separately.

## Related
D-027 (the budget), D-110 (how CI measures the main-thread budget), D-090 (software drawing on CI).

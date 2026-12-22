# D-110 CI judges the main-thread frame budget on the median of at least 120 frames

**Status:** Accepted (owner approved, 22 Dec 2026) · **Date:** 2026-12-22 · **PRs:** `test/budget-median-frames`
**Component:** the viewer's CI budget check (`tests/e2e/test_viewer.py::test_budget_full_catalogue`) · **Tier:** light
(contained: one test's measurement; the budget itself is unchanged)

Supersedes in part [D-027](D-027-performance-budget.md): how CI measures "main thread ≤ 5 ms a frame". D-027's limits
and its release checks on the reference laptop stand.

## Context
D-027 set a main-thread budget of 5 ms a drawn frame and made it a CI check. The check took the mean of the viewer's
per-frame main-thread times (`window.sattrackViewer.applyMs`) over a fixed wait: 8 s with payloads shown, 5 s in space
junk mode. Since request-render mode (D-052) the idle globe draws only about 4–5 times a second, and CI draws in
software (SwiftShader, no GPU), so 8 s gives about 38 frames (CI log, 22 Dec 2026: "main 1.73 ms/frame over 38
frames ... frame 209 ms") and 5 s fewer still. Over so few frames one or two slow frames on a shared runner (a garbage
collection, a resample, the runner's other jobs) move the mean past 5 ms though the typical frame is well inside it,
so the test failed now and then on CI with no change to the viewer.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **Median of at least 120 frames, slowest frame reported** | One slow frame can't fail the check; a real regression moves the typical frame and still fails; the slowest frame stays visible in every run | About 40–50 s more test time (two waits of 25–30 s on CI in place of 8 s and 5 s); a regression in rare frames only is reported, not failed | Every later viewer feature is judged the same way; works in request-render mode |
| Mean over a longer wait (e.g. 120 frames) | Same statistic as before | Still pulled by single outliers, only less | – |
| Raise the limit for CI | Simple | Weakens D-027 (raising the budget needs a decision on its own); hides real regressions | – |
| Retry the test on failure | No test change | Hides flakes and real regressions alike; costs a full re-run | – |
| A 90th-percentile limit | Watches the slow tail | 12 frames decide it at 120 frames: as noisy as the old mean on CI's software renderer | Possible later, with more frames |

## Decision
- CI measures the main thread over **at least 120 drawn frames** in each view it checks (payloads, then space junk
  mode): it clears the timing series and waits until 120 frames have been drawn (up to 120 s), instead of a fixed wait.
- The **5 ms limit is kept** and is judged on the **median** frame.
- The measurement output (pytest's warnings summary and the CI job summary) reports the **median, the slowest frame
  and the mean**, and the number of frames. The slowest frame is reported only, not limited.
- The check also asserts that at least 120 frames were measured (it was "at least 10").

The statistics are computed in the test from the viewer's existing timing series; the viewer's code is unchanged.

## Evidence
- CI, 22 Dec 2026 (run 50965293697, a passing run): 38 frames in 8 s with payloads, 209 ms a frame; mean 1.73 ms
  (payloads) and 2.47 ms (space junk mode).
- Local, 22 Dec 2026 (laptop, headless Chromium, software WebGL), this branch: payloads median 1.90 ms, slowest
  4.70 ms, mean 1.92 ms over 120 frames; space junk mode median 2.30 ms, slowest 5.30 ms, mean 2.58 ms over 120
  frames. The whole test took 127 s locally. The space junk slowest frame (5.30 ms) is the kind of single frame
  that would fail a short mean.

## Consequences
- The budget test takes about 40–50 s longer on CI; well within the job's 300 s per-test limit.
- A regression that only makes rare frames slow passes the check but shows in the slowest-frame figure each run.
- Raising the 5 ms budget still needs a decision entry (D-027).

## Revisit when
- CI's runners get a GPU (frames come faster, so 120 frames cost little; a 90th-percentile limit becomes practical).
- The slowest frame regularly passes 3× the median, or a user-visible stutter is traced to rare slow frames: add a
  limit on the slow tail.
- The test's run time pushes the browser jobs' split or the 300 s per-test limit.

## Related
D-027 (the budget), D-042 (start-up checks in the same test), D-052 (request-render mode, which sets the frame rate),
D-090 (software drawing on CI).

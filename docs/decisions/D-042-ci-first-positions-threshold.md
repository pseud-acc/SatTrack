# D-042 CI checks the viewer's start-up with fixed budgets and a same-runner comparison against the target branch

**Status:** Accepted (owner, 2026-11-24); comparison rule amended 2026-12-07, accepted by the owner the same day (issue #136, see the end) · **Date:** 2026-11-23 · **PRs:** roadmap 3.2 (`feature/cesium-viewer`)
**Component:** the viewer's browser tests (`tests/e2e/test_viewer.py`, `tests/e2e/conftest.py`) and
`.github/workflows/app-e2e.yml` · **Tier:** full (decides what gates every viewer PR)

## Context
D-027 sets first positions at <= 1.5 s on the reference laptop and says CI checks main-thread time, load time and heap.
GitHub's runners have no GPU: Chromium renders the globe in software on the same 4 CPUs the propagation worker uses.
CI measured 1.40, 1.94 and 1.98 s where the laptop measured 0.84-1.48 s. The first proposal, failing above a fixed
3.0 s, would let start-up degrade by up to 50% without failing or being noticed (owner's challenge, 24 Nov 2026): raw
wall-clock time on a shared runner is a weak signal.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| Fail above 3.0 s, median of 3 | Simple; not flaky | A 1.5-3 s drift passes unseen | – |
| Fail above 1.5 s | The budget as written | Failed 2 of 2 CI runs | – |
| Warn only above 1.5 s | Never flaky | Easy to ignore | – |
| **Full set: fixed budgets that don't depend on runner speed, plus cold visits to this branch and the target branch interleaved on the same runner, compared phase by phase, plus a job summary table** | Runner speed cancels out; a failure names the phase; catches work and download growth directly | ~2 min more CI; no baseline until the target branch has the viewer | Every later Phase 3 PR (3.3-3.11) is measured against main |
| Calibrated timing (a fixed benchmark on the runner) | No second app | Only approximates the software-rendering cost | – |
| Two propagation workers to get CI under 1.5 s | Faster on multi-core devices | Optimises for CI; a design change outside 3.2 | Possible after 3.11 |

## Decision
The full set.

1. **Fixed budgets** (`test_budget_full_catalogue`, full-size synthetic catalogue of 32,652 objects, payloads shown,
   median of 3 first visits):
   - bytes received (as sent, compressed) before the first positions <= 5 MB;
   - records the worker builds before the first positions == the payload count (only the shown types first);
   - heap after load <= 80 MB and main thread <= 5 ms a frame (D-027);
   - first positions <= 3.0 s, kept as a backstop and as the only timing limit when there is no baseline;
   - long main-thread tasks before the first positions: reported, not a limit.
2. **Same-runner comparison** (`test_startup_against_baseline`): on pull requests, CI checks out the target branch into
   `baseline/`; the tests start it on the same full-size data with its own pinned vendor files. Three cold visits to
   each app, interleaved and alternating which goes first. Each side's median visit (by first positions) is compared
   phase by phase (data fetched and parsed, Cesium loaded, globe created, records built and first samples, first
   positions). A phase fails when it is over 20% **and** over 150 ms slower than the baseline. Bytes are reported.
3. **Job summary**: both tables go to the CI job summary on every run, and to pytest's warnings summary.

D-027's 1.5 s stays the release check on the reference laptop, run before each change to the flag's default.

## Evidence
- CI, 23 Nov: first positions 1.40, 1.94, 1.98 s; main thread 2.3 ms a frame; heap 69 MB.
- Laptop, 24 Nov, fixed budgets: 3.95-4.03 MB before first positions; 19,742 records built; heap 54.7-74.6 MB
  (garbage collection timing moves it); main thread 3.6-3.8 ms a frame (5.15 ms in space junk mode once, while
  three apps and Chromium shared the laptop; 3.15 ms alone).
- Laptop, 24 Nov, this branch against itself as the baseline (checks the comparison end to end): every phase within
  -12% to -6%, bytes identical.

## Consequences
- The e2e job runs ~2 minutes longer on pull requests and downloads the baseline's vendor tarballs.
- #70 itself has no baseline (main has no viewer); its gate is the fixed budgets. Issue #72 tracks the remaining gaps:
  gradual drift across many PRs (an anchored baseline), data growth (a pipeline size check and a field-cost limit) and
  #70's laptop figures as the first anchor.
- The baseline runs in this branch's Python environment; a baseline that needs other packages fails the comparison,
  which then needs a look.

## Revisit when
- Issue #72's anchored baseline lands (adds a third app to the comparison).
- The heap measurement reaches 80 MB on a run without changes: measure after a forced garbage collection instead.
- GitHub runners gain GPUs: tighten the ceiling towards 1.5 s.

## Related
D-015, D-027, D-037; roadmap 3.2; issue #72.

## Amended 2026-12-07: the comparison's rule (issue #136)
**Status of this amendment:** Accepted (owner, 7 Dec 2026: amend D-042 rather than supersede it, keep the ~+180 ms target, and merge on green CI).
The limits (over 20% **and** over 150 ms slower, phase by phase), the fixed budgets, the job summary and the CI set-up
are unchanged. Only how each side's visits are summarised changes.

**Why.** The comparison was the most frequent cause of red PR checks: 5 of 105 PR runs (24 Nov - 7 Dec 2026) failed it,
each time on a branch that passed it on its next run (two of them a docs-only branch and a Dependabot bump, which can't
have slowed start-up). Every failure was in "Records built + first samples" (and so "First positions"), while the
earlier phases agreed within 60 ms: the branch's median visit was 191-514 ms slower there. Now and then a visit on a
busy runner picks up an extra 200-500 ms in that phase (probably the worker's "ready" message waiting behind other
work); those delays only ever add time, and the median of 3 moved whenever two of the three visits were hit.

**Rule now** (`tests/e2e/startup_stats.py`):
1. 5 cold visits to each app (was 3), still interleaved and alternating which goes first.
2. Each phase compares the two sides' **lower quartile** (the second fastest of 5) instead of the median visit. A real
   slow-down slows every visit and moves the lower quartile as it moves the median; a delay that hits some visits
   needs four of the five to move it.
3. If a phase fails, a **confirmation round** of 5 more visits a side runs at once and the verdict comes from all 10
   (the third fastest). The summary says whether a confirmation round ran and whether it confirmed.
4. The summary also lists each side's fastest-slowest per phase and every visit's first positions, so later runs
   leave per-visit evidence (the old summary kept only the medians).

**Options weighed** (on a noise model fitted to the CI data, below; "power" is the chance of failing a branch that is
really slower in building the records, on CI's ~900 ms to first positions; D-042's limit is about +180 ms there):

| Option | False failures, unchanged code | Power at +250 ms (+28%) | Power at +300 ms (+33%) | Extra CI time |
|---|---|---|---|---|
| Before: median of 3 | 5.1% (CI: 4.8%) | 82% | 90% | – |
| Median of 5 | 2.1% | 87% | 96% | ~4 visits |
| Median of 7 | 0.9% | 92% | 98% | ~8 visits |
| Median of 3, then a confirmation round (6 pooled) | 0.9% | 76% | 89% | 6 visits on a flag |
| Median of 5, then a confirmation round (10 pooled) | 0.1% | 85% | 95% | 4, +10 on a flag |
| Lower quartile of 5 | 0.3% | 92% | 99% | ~4 visits |
| **Lower quartile of 5, then a confirmation round** | **< 0.01%** | **90%** | **99%** | **~4, +10 on a flag** |

Rejected: a significance test (Mann-Whitney on 5 visits a side, one-sided p < 0.05, together with the limits on the
medians: 0.6% false failures and 70% / 79% power at +250 / +300 ms on the same model, so worse on both counts, and a
second threshold to explain); timing the record build
inside the worker (needs an app change, and the wait for the main thread is part of what a visitor sees); fixing
only by re-running failed jobs (costs a 12-minute run each time and teaches everyone to ignore red).

**Evidence.**
- CI job summaries of all 106 PR runs that ran the comparison, 24 Nov - 7 Dec 2026 (105 with complete tables). Branch
  minus baseline, each side's median of 3 (5th / 25th / 50th / 75th / 95th percentile): data fetched and parsed
  -77 / -24 / -6 / +10 / +50 ms; globe created -61 / -21 / -4 / +16 / +38 ms; records built and first samples
  -164 / -43 / +4 / +44 / +147 ms; first positions -166 / -38 / +1 / +36 / +147 ms. As a ratio, first positions
  varied by 3.5% (median absolute deviation), with 5 runs past +20% and 5 past -20%: the tails are symmetric, so they
  are noise, not five real regressions.
- Noise model: each visit's time = the runner's speed x (1 + a 6% normal wobble), and 15% of visits get an extra
  200-500 ms in the records phase. It reproduces CI's quantiles of branch/baseline for first positions (model
  -17 / -10 / -5 / 0 / +5 / +11 / +21% at 5/10/25/50/75/90/95%; CI -18 / -11 / -4 / 0 / +3 / +12 / +23%) and the old
  rule's 5% false failures. `tests/e2e/test_startup_stats.py` keeps this model and checks the new rule against it
  on every run (no browser, a few seconds): false failures <= 0.5%, power >= 95% at +300 ms and >= 80% at +250 ms.
- If slow patches last a whole round rather than hitting single visits (say a fifth of rounds with 60% of visits
  hit), the model still gives 0.3% false failures and 89-93% power at +250-300 ms.
- Laptop, 7 Dec 2026, this branch against a clean checkout of main (A/A), 4 runs of 5 visits a side: every phase
  within -3% to +14%, no confirmation round; single visits of 1,030-1,258 ms among 660-860 ms ones show the same
  add-on delays as CI (the old rule's median would have moved with two of them).
- Laptop, 7 Dec 2026, a deliberate slow-down (a 300 ms and then a 200 ms busy wait added to the worker after it builds
  the records, then removed): both failed after the confirmation round, naming "Records built + first samples" and
  "First positions" (+37% / +36% at 300 ms; +21% / +20% at 200 ms, i.e. +160 ms, just past both limits), while the
  earlier phases stayed within 8%.

**Consequences.** The e2e job makes 10 visits for the comparison where it made 6: about 8 s more on the laptop
(2 s a visit; perhaps 10-20 s on a runner, under 3% of the ~13-minute job), plus 10 more visits (about 20 s on the
laptop) on the rare run that flags a phase. A slow-down that hits only some visits (say one in three) is not caught by
any robust summary, the median included; the fixed budgets and the ceiling remain the backstop for it. The
false-failure figure assumes CI's noise stays as measured: the summary's per-visit figures are there to check that.

**Revisit when:** a false failure of the comparison is seen again on unchanged code (fit the model to the new
per-visit figures); or GitHub's runners change (GPUs, more CPUs).

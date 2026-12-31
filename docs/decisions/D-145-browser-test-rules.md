# D-145: Rules that keep the browser tests from growing back

**Status:** Accepted, 2026-12-31 (the owner approved the size rule, the clean-up and the rules below after a review of every browser test) · **Date:** 2026-12-31 · **PRs:** to follow
**Component:** `tests/e2e`, `tests/app`, `.github/workflows/app-e2e.yml`, `CLAUDE.md`, `docs/UX_RULES.md` (L1) · **Tier:** contained (tests and checks; nothing a visitor sees)
**Replaces:** the "eight widths" check of UX rule L1 (22 Dec 2026). The rule itself stands: text never overflows.

## Context
The browser tests grew from 91 functions on 1 Dec 2026 to 510 on 31 Dec (882 runs, 55 minutes across four machines), with a 20-minute limit
for each group. A review read all 510 and matched them against 208 problems the owner reported or that were fixed since 25 Nov:

- 141 of the 208 needed a browser to catch. Most looked wrong (glitches, cut text, overlap); few calculated wrong.
- 204 functions protect a problem the owner reported. Cutting by name or by a target number would have removed that protection.
- The avoidable cost was repetition: screen sizes a page lays out identically, pages loaded again for one more check, fixed waits,
  20 duplicates and 14 checks the fast tests already made. One menu fault failed 49 tests in 20 files.
- Sizes were also missing: 320 px, the smallest supported, was never checked on four sections.

## Options
| Question | Chosen | Not chosen, and why |
|---|---|---|
| How many browser tests | No target number; each needs a reason (below) | A cap, or three for each feature: would remove checks that protect reported problems |
| Screen sizes | One each side of every point where that page's layout changes, plus 320 px | A fixed list of eight: repeats sizes that behave alike and misses a page's own change points |
| Where layout is checked | One shared check that visits every page at its sizes | A fit test in every page's file: one fault fails dozens of tests |
| Keeping the time down | A budget the checks enforce | Raising the 20-minute limit: hides growth |

## Decision
1. **The owner's rule stands:** tests are made cheaper, never weaker. A test is removed or narrowed only with a record of what checked it
   before and what checks it now, and a planted fault shown to be caught before and after.
2. **A browser test needs a reason.** It checks something only a browser shows: an interaction, a drawing, a layout, or a problem the owner
   reported. Words, links, redirects, numbers and file contents go to `tests/app`.
3. **Sizes by rule.** For a page, one size each side of every `@media` and `@container` change point its styles have, plus 320 px wide, plus
   any size a reported problem showed at. Sizes in one class (360, 375, 390 and 412 px on most pages) are not repeated.
4. **Layout in one place.** "Nothing wider than the window, nothing cut, nothing overlapping" is checked by the shared check. A new page is
   added to its list. A page gets a layout test of its own only for something the shared check cannot see.
5. **One load, several checks.** Checks that need the same page in the same state share a load, each with its own failure message.
6. **No fixed waits.** A test waits for the thing itself. A wait that measures time on purpose says so in a comment.
7. **A time budget.** The checks warn when the browser tests' total passes 40 minutes and fail at 45. The limit for each group stays 20
   minutes. Past the budget, the answer is to look for repetition, not to raise a limit.
8. **Before proposing a cut,** read the test and check the record of reported problems. Never judge by a test's name.

## Trade-offs
- A page's sizes must be worked out from its styles, and reviewed when its change points move.
- The shared check is one long test: its failure message must name the page, the size and the part.
- The budget can fail a PR that did nothing wrong but arrived last. That is the point at which to look.

## Revisit when
- The budget is passed twice in a month.
- A problem reaches the live site that a removed size would have shown.
- A way to run the pages' scripts without a browser is added: more checks could then move to the fast tests.

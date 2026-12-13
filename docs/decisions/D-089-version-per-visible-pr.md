# D-089 Each pull request that visitors would notice sets its own version; no "Unreleased" section

**Status:** Accepted (owner, 12 Dec 2026): the rule itself ("Each user-visible PR sets its version") and, the same
day, four follow-up points (the date, a Maintenance list, pipeline changes, tags; under Decision) ·
**Date:** 2026-12-12 · **PRs:** this PR (`chore/version-per-pr`)
**Component:** `CHANGELOG.md`, `pyproject.toml` and `uv.lock`, `.github/scripts/version_check.py`,
`.github/workflows/version-check.yml` and `pr.yml`, `tests/app/test_version.py`, the footer (`app/core/version.py`)
· **Tier:** light (contained; a convention and a check, reversible in one PR)
**Supersedes in part:** D-066, on how often the version changes. D-066's build stamp and footer stand.

## Context
Every merge of app files to `main` deploys to Heroku at once (`merge.yml`). Under D-066 the version was cut by hand
"when a batch of work is complete", and changes waited under `## [Unreleased]` in `CHANGELOG.md` until then. The last
cut was 2.2.0 on 29 Nov 2026 (tag `v2.2.0`). By 12 Dec the whole Passes feature, re-entry forecasts, the flat map and
more (54 entries, from 47 merges to `main`) were live on the site but still listed as "Unreleased", the footer still read
"SatTrack v2.2.0", and the Unreleased section had grown two `### Added`, two `### Changed` and two `### Fixed` blocks.

The owner, 12 Dec 2026: "I've noticed that the latest changes are listed under 'unreleased'. What does this even mean
in this context considering they're already live on the site? I think how changes are documented and assigned to app
version needs to be aligned."

D-066 had named this as a revisit trigger: "Releases feel too rare or too frequent for the pace of change (consider
bumping on every deploying PR, or automating the cut)."

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **Each user-visible PR sets its version**: `feature/` the next minor number, `fix/` the next patch, written under that version and date; CI checks it | The version in the footer is always what is live; "Unreleased" disappears; nothing to remember after a merge; the changelog's prefix rule already said this | Many small version numbers; two open PRs can pick the same number and the second must re-bump | A "What's new" page can read one dated entry per version |
| Dated releases without version numbers: the changelog is a list of dates | Nothing to bump, no clashes | The footer loses its version (only the build stamp); nothing short to cite in a bug report or a citation; breaks with Semantic Versioning, which the repo states it follows | A "What's new" page works from dates alone |
| A routine release cut (weekly, or by a scheduled job) | Fewer, rounder version numbers | "Unreleased but live" stays true between cuts, which is the problem raised; a cut is another task, or another automation that commits to `main` | Entries would reach a "What's new" page up to a week late |

## Decision
**Accepted (the owner's choice, in the words of the option put to them):** "Each user-visible PR sets its version": a
feature PR bumps the minor number, a fix PR the patch number, and writes its changelog entry under that version and
date; CI checks it; "Unreleased" disappears; the footer version always matches the live site. Costs the owner
accepted: many small version numbers, and two open PRs can clash on the version line.

As implemented:
- `feature/` sets the next minor number, `fix/` the next patch, `major/` the next major, counted from the version on
  `main`, in `pyproject.toml` (and `uv.lock`), with the entries under a new `## [x.y.z] - YYYY-MM-DD` heading at the
  top of `CHANGELOG.md`. No `[Unreleased]` heading exists.
- `docs/`, `test/`, `chore/`, `refactor/` PRs set no version; they add a line to the Maintenance list (point 2
  below).
- A clash resolves itself: the ruleset requires a branch to be up to date with `main`, so after the first PR merges
  the second is re-checked against the new `main`, fails, and takes the next number.
- The check is `version / version + changelog` in `pr.yml` (`.github/scripts/version_check.py`). It applies to a
  `feature/`, `fix/` or `major/` branch whose files reach the app by `merge.yml`'s deploy rule, and fails unless the
  version is exactly the next step, the top changelog heading carries it with a real date, and nothing is
  "Unreleased". `tests/app/test_version.py`, which runs before every deploy, also refuses an `[Unreleased]` heading
  and a version that differs from the top heading.
- 2.3.0 is cut in this PR from everything that was under `[Unreleased]`, dated 12 Dec 2026, with the duplicated
  blocks merged and no entry reworded.

**Four follow-up points, answered by the owner on 12 Dec 2026** (question dialog, after the first draft of this
record listed them as proposed):
1. **A heading date that is not the merge day:** "Warn only". The date is the day the PR merges, which is the day
   it goes live. The author writes the expected day and corrects it in the last push if the merge slips. CI warns
   when the date is not today's and fails only on an impossible date (not a date, earlier than the version below, or
   after tomorrow). A date missed at merge is left alone; the footer's build stamp gives the exact day. Not chosen:
   failing when the date is not today's (a PR that passed yesterday would fail today with no change to it).
2. **Where notes for PRs without a version go:** "A 'Maintenance' list" in `CHANGELOG.md`. The draft had
   recommended "nowhere" (the PR's title and description as the only record); the owner chose the list instead.
   As built: one `## Maintenance` section at the end of the file, below every version heading; one line per PR,
   `- YYYY-MM-DD: what was done (#PR)`, dated the merge day, newest first, no version numbers. It is for `docs/`,
   `test/`, `chore/`, `refactor/` and pipeline, infrastructure or CI work visitors won't notice. Dependabot's PRs add
   no line. The list starts with this PR; older maintenance is not reconstructed.
   Why at the end: the top of the file stays the newest version, so the "top heading" rule and anything that reads
   the version headings (the planned "What's new" page) are untouched and stop at `## Maintenance`; and a dated list
   with no numbers cannot be mistaken for an `[Unreleased]` section, which stays banned.
   The check and `tests/app/test_version.py` hold the list's shape (one section, last, dated lines, newest first)
   and never count it as a version heading. They do not check that a PR without a version added its line.
3. **Pipeline changes that visitors notice** (new or corrected data on the site): "Yes", they count as visible:
   `feature/` or `fix/`, with a version. The bump to `pyproject.toml` deploys the app, so the footer shows the
   number; the data itself arrives with the next pipeline run. The check does not force this (a pipeline-only PR
   that leaves `pyproject.toml` alone reaches no app file and is skipped). Not chosen: versions for app changes only.
4. **Tags:** "Keep". `merge.yml` tags the deployed commit `v<version>` after a successful deploy when that tag does
   not exist yet, using the workflow's own token with `contents: write` on that one job and no new secret. An
   existing tag is never moved.

**Still open, not put to the owner:** whether the check should require a Maintenance line from a PR without a
version (today it does not; see Revisit when).

## Evidence
- `pipeline/ingestion/tests/test_version_check.py`: the three prefixes and their steps; wrong and missing steps; a
  clash (the second PR fails against the moved `main` and passes after re-bumping); `[Unreleased]` anywhere; the top
  heading's version, date and entries; stale, future and out-of-order dates; the lockfile; Windows line endings; the
  repo's own files; the Maintenance list (never a version heading or a version's entries, does not satisfy a
  `feature/` PR, must be one section below the versions with dated lines newest first).
- `pipeline/ingestion/tests/test_pr_changes.py`: `reaches_app` uses the same expression `merge.yml` greps with.
- `tests/app/test_version.py`: the footer shows `pyproject.toml`'s version, which is the top changelog heading.
- Not verified: the workflows themselves. They cannot run locally; the first PR after this one is their first real
  run. This PR is `chore/`, so the check skips it by design.
- Not checked: whether the `protect-main` ruleset or a tag ruleset would stop the workflow's token creating a tag.

## Consequences
- Version numbers move often (2.2.0 was followed by 47 merges to `main` in 13 days, not all of them visible). The minor number says
  "something new", the patch number "something corrected"; neither says how big.
- A `refactor/` or `chore/` PR that deploys changes the footer's build, not its version.
- The check is not a required check until the owner adds "version / version + changelog" to the `protect-main`
  ruleset. Skipped runs count as passing, so adding it does not block other PRs.
- The branch prefix now carries meaning that CI acts on: a visible change on a `chore/` branch escapes the check.
  Review catches it, as it catches a wrong prefix today.
- Dependabot PRs (`dependabot/…`) set no version and add no Maintenance line.
- The Maintenance list relies on the author remembering the line; nothing fails without it. Two open PRs that both
  add a line at its top conflict in `CHANGELOG.md`, as two version headings do, and the second resolves it by hand.

## Revisit when
- Version clashes become frequent (more than one re-bump a week), or a re-bump is forgotten and a merge is blocked
  for a day: consider letting CI assign the number at merge.
- The "What's new" page (planned under Site info, after a design mock) changes what visitors need from version
  numbers, e.g. it groups by date and nobody reads the number: reconsider dated releases without numbers.
- Visible changes keep arriving on `chore/` or `refactor/` branches without a version: make the check look at what
  changed (e.g. `app/`, `assets/`, `static/`) instead of the prefix.
- Maintenance lines are often forgotten, or the list is not read: either require a line from every PR without a
  version (the check can tell, from the diff against `main`), or drop the list for the commits on `main`.
- Maintenance-line conflicts between open PRs become a nuisance: consider one file per entry, or generating the
  list from merged PR titles.
- More than one person merges regularly: the date rule and the clash rule were written for one maintainer.

## Related
D-066 (the footer, the build stamp, and the per-batch cut this replaces); the roadmap's Site info group (changelog,
"What's new"); the changelog's "How versions work".

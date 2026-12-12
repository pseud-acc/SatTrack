# D-066 A release version and a build stamp, shown on every page

**Status:** Accepted (owner, 29 Nov 2026: "your recommendations are sensible"); **superseded in part by
[D-089](D-089-version-per-visible-pr.md)** (12 Dec 2026): the version is now set by each pull request that visitors
would notice, not cut per batch, and `[Unreleased]` is gone. The build stamp and the footer stand · **Date:** 2026-11-29 ·
**PRs:** this PR (`feature/app-version-stamp`)
**Component:** `app/core/version.py`, `app/build_info.txt` with `.gitattributes`, the page footer
(`app/layouts/components/footer.py`, `run_app.py`), `pyproject.toml`, `CHANGELOG.md` · **Tier:** light

## Context
The app was deployed five times on 29 Nov 2026 alone, and the last release (2.1.0, 15 Nov) was two weeks and some
thirty merged changes behind what was live. Nothing on the site said which build a visitor was looking at, which
matters when a problem is reported or a figure is cited. The owner asked to start versioning the deploys and to show
it on the site.

## Options
| Question | Options | Chosen |
|---|---|---|
| What identifies a deploy? | A release version only; a build stamp only; **both** | Both: the version says which changelog section applies, the build says exactly which commit is live |
| How often does the version change? | Every deploying PR bumps it; **a release is cut when a batch is complete** | Cut per batch. Per-PR bumps would have moved the number four or five times in a day; the build stamp covers everything between releases |
| Where is it shown? | **A footer line on every page**; the Sources page only | Footer: the conventional place, and present wherever a problem is noticed |
| How does the build reach the app? | Heroku's dyno metadata (a Heroku setting); a file written by the deploy script (a change under `.github/`); **git's `export-subst` on `git archive`** | `export-subst`: the deploy already sends `git archive HEAD`, so git fills the stamp in with no build step, no Heroku setting, no script change and no network |

## Decision
- **Version:** `[project].version` in `pyproject.toml`, following Semantic Versioning as the changelog already
  describes (feature = minor, fix = patch, breaking = major). A release is cut when a batch of work is complete: the
  `[Unreleased]` entries move under a `[x.y.z] - date` heading, `pyproject.toml` and `uv.lock` are bumped in the same
  PR, and the merge commit is tagged `vx.y.z`.
- **Build:** `app/build_info.txt` holds two `$Format:…$` placeholders (the commit and its date) and is marked
  `export-subst` in `.gitattributes`. `git archive` fills them in, so every deploy and CI's Heroku-identical build carry
  them. In a working copy the placeholders are unfilled and the build is unknown.
- **Shown** as a footer on every page: "SatTrack v2.2.0 · build 44b7c7b · 29 Nov 2026", linked to the changelog. With
  no build stamp it shows the version alone, never a placeholder.
- **2.2.0 is cut in this PR** from everything merged since 2.1.0.

## Evidence
`tests/app/test_version.py`: the version equals the newest released changelog heading and the lockfile's; the stamp
parses only what git writes (unfilled placeholders, short or upper-case hashes and bad dates are refused); `git archive`
of the commit fills the file in with that commit; the footer sits in the page shell after the routed content, links to
the changelog and shows no placeholder.
Not checkable before a deploy: that the live footer shows the build. CI's Heroku-identical build runs from
`git archive HEAD`, the same source the deploy sends.

## Consequences
- The date in the stamp is the commit's date (on `main`, the merge), not the minute Heroku released it. A manual
  redeploy of the same commit shows the same stamp.
- A release needs three things kept in step (changelog heading, `pyproject.toml`, `uv.lock`); the test fails if they
  drift. Tagging is a manual step after the merge.
- The footer adds a line to every page, including the tracker.

## Revisit when
- Releases feel too rare or too frequent for the pace of change (consider bumping on every deploying PR, or
  automating the cut).
- Heroku rollbacks are used: a rollback shows the older build, which is correct, but the changelog link still points
  at `main`.
- The deploy stops using `git archive` (the stamp would go unfilled; the footer would fall back to the version alone).

## Related
D-059 (the pages the footer joins); the changelog's versioning notes; roadmap 3.7 (licence, also a footer candidate).

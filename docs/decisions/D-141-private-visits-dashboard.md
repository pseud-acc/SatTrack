# D-141 The visits dashboard is one private page the pipeline builds

**Status:** Accepted, 2026-12-30 (owner, on the second mock-up: "dashboard looks good - happy to proceed")
**Date:** 2026-12-30 · **PRs:** this PR (`chore/visits-dashboard`)
**Component:** `infra/state/visits_page.py`, `infra/state/visits_page.html`, `infra/state/sattrack_state.py` · **Tier:** contained

## Options
| Option | For | Against |
|---|---|---|
| **One page in the private bucket, built by the pipeline** | No new service, login or permission; works offline once opened | Opened with an AWS login, not from a bookmark; as old as the last run |
| A page on the site behind a password | A plain address, on a phone too | The site has no logins, and the app can't read the totals by design |
| GitHub Pages | A plain address | Public, and the owner wants it internal for now |
| A hosted analytics tool | Nothing to build | Another party holds the data, and a monthly cost |

## Decision
1. The layout follows Google Analytics (owner): Overview, Pages, Sources, Events and Devices, a date range, and each figure against the
   same number of days before. The owner chose this over two single-question designs: "a view of both overall and by page in terms of view growth".
2. `sattrack_state.py push` writes `reports/visits.html` after each committed run, whatever became of the build. A failure keeps the last page and never fails a run.
3. The same script builds and opens the page by hand from the newest totals: `python infra/state/visits_page.py`.
4. Only whole days (UTC) are charted. Today is a line of text. A change needs a whole earlier period; before that the page says so.
5. A day's visitors are shown as a range, because a deploy or daily restart can count someone twice (D-139).
6. Events stays off the page until there are clicks to show.
7. The page loads nothing from any other site.

## Consequences
- Each build reads up to 181 days of small files. The older ones are never merged, so a day with many deploys has many files.
- The run's public log says how many files were read, never a figure from them.

## Not verified
- The build hasn't run on real totals: counting had not started when this was written.

## Revisit when
- The owner wants it on a phone or shared with someone: it then needs an address and a login.
- A build takes more than about 30 seconds: merge finished days into one file each.

## Related
D-094, D-137, D-139.

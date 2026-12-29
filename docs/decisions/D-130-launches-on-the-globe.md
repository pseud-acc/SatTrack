# D-130 Upcoming launches: one at a time on a globe, then month by month

**Status:** Accepted (owner, 27 Dec 2026) · **Date:** 2026-12-27 · **PRs:** this PR (feature/launches-globe)
**Component:** `/events/launches` (`app/layouts/layout_events.py`, `app/core/launches.py`, `app/core/launch_orbits.py`,
`static/viewer/launches_globe.js`, `assets/08_launches.css`, `assets/15_launches.js`) · **Tier:** light (contained)
**Replaces:** D-118's page layout (layout=B, a list by day and period). D-118's source, credit and 48-hour rule stand.

## Context
The page was a list about 10,000 px tall. Of the rival launch pages read on 27 Dec 2026, none put launch sites on a 3D globe or
drew a launch's orbit on a map; countdowns and calendar reminders are common.

## Decision
1. **The next 30 days, one launch at a time**, over the front page's globe: a heading, a countdown, one or two sentences, what it
   is for, and a calendar file. A strip gives every launch by date.
2. **After that, month by month**, in one column beside a globe of its own. Launches LL2 places only in a quarter, half or year
   go in a last group, "Month not set yet", never in a month they weren't given.
3. **The globes turn only when something is pressed or dragged, never from scrolling** (owner: "forces animation by scrolling and
   the user has minimal control over stopping it"). The front page keeps its scrolling, "as the stories are built around it".
4. **A path is an estimate, by rule, and says so** (`app/core/launch_orbits.py`): from launches of the past year from the same
   site. Crewed, test and Moon flights are never estimated. A launch towards geostationary orbit shows that ring; one to an orbit
   over the poles with too few past flights shows a typical one, said to be typical. With no path, the page says why.
5. **LL2's mission type is a small line**, not a way to group launches.

## Options
| Option | For | Against |
|---|---|---|
| 1: a list that turns the globe as you scroll | Scan and filter quickly | Movement the visitor can't stop (owner) |
| **2: one launch at a time** | One message at a time; matches the front page | Comparing launches is slower; no filters |
| Later launches grouped by purpose | Even groups | People look for a date first (owner) |
| Later launches in quarters | Fewer groups | "Prefer the segments to stay month-by-month" (owner) |
| Estimate in the pipeline | Reusable by others | Slower to change; the app already holds every input |

## Evidence
- On the launches of 2026 against the year before each: within 100 km of the height for 98% of a fleet's own flights and 82% of
  those on the same rocket to the same kind of orbit.
- On the schedule of 27 Dec 2026 (97 launches): 57 have a picture (34 estimates or station orbits, 12 rings, 11 typical orbits).
- All 97 have a mission type; read one by one, none was plainly wrong.

## Consequences
- The estimate needs `object_detail` (site and launch time); without it only rings, typical and station orbits show.
- The page makes a second WebGL globe once its second part is near.

## Revisit when
- Visitors ask to filter by site or company, or for webcast links and how often a launch has slipped (not in our data today).
- LL2's mission types prove unreliable.

## Related
D-118 (source), D-129 (the globe), D-121 (Events rows).

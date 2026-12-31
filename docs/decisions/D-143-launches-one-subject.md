# D-143: Launches as one subject, with every launch since 1957 and a page for each

**Status:** Accepted, 2026-12-30 (the owner chose the design from round 3 of the mock-ups; and approved the build from a local preview) · **Date:** 2026-12-30 · **PRs:** to follow
**Component:** `/events/launches`, `/events/launches/every`, `/events/launches/rockets`, `/events/launches/<launch number>`, `/explore/launches`; datasets `launches_past`,
`history_yearly`; built by the app `launch_list`, `launch_names` · **Tier:** full (addresses and published data)
**Replaces:** the single page of D-135 and the Over time tab of `/explore/launches` (D-109). Their sources, credits, countdown, filters, records and causes stand.

## Context
One page held the launches to come, every rocket's record and every failure. A launch that went well could not be found at all: the site had the
failures, and each rocket's flights one at a time. What launches left in orbit, and who launched the most, sat under another menu. Nothing said
these pages were about one thing.

## Options
| Question | Chosen | Not chosen, and why |
|---|---|---|
| How the pages join | Four tabs on all of them, both menu entries kept | One page: too much on it. A new menu: a separate decision |
| Finding a launch | A search and filters on Every launch, which also drive the globe | A page of its own: the owner found the two names overlapped |
| The picture | Launches climbing from the globe | A calendar of days and a map of sites, both shown as mock-ups |
| Address of a launch | `/events/launches/1958-bet`, GCAT's launch number in lower case | A name: names repeat and change |
| Address of Left in orbit | Stays `/explore/launches` | Moving it: gains nothing until the menu is decided |
| Who launched the most | A second view of Every launch; the old address leads there | A fifth tab: one chart |
| Where the pages' records live | Compressed in memory, read one block at a time | One file for each launch (7,481 files); all of it unpacked (about 40 MB) |
| How the list loads | 172 KB with the page; the names of what each launch carried, 98 KB, at the first search | Both at once |

## Decision
- **One set of choices** (words, year or years, month, launching country, site, rocket, purpose, outcome) decides what the globe draws and what the list holds, and is
  kept in the address. The page opens on the current year (owner, 31 Dec 2026; it was the last whole year). A search looks across every year until a year is chosen again.
- **One size for the globe.** Its box has one height for each kind of screen, and its centre and radius come from the box alone, never from the launches drawn. A browser
  test measures it still, while playing and on several launches' pages.
- **Heights are squeezed**, so that a low orbit can be told from a high one and every path fits. On a launch's page high orbits are drawn closer in. Both pages say so.
- **What counts.** Launches that set off for orbit or beyond, reached or not. 17 more that were lost or stopped before lift-off have a page and a filter of their own.
  They are in the list, but never on the globe or in the totals. `history_yearly` now counts the same launches, so the two views agree (2025: 329; it said 324).
- **"Still up" counts satellites**, not rocket stages or debris. Where the launch record and the catalogue disagree on how many were aboard, both numbers are given.
- **Launched by** is the State of the organisation GCAT names as launching, with ESA's launches under Europe and Sea Launch as itself.
- **See it on the tracker** opens one object: the tracker has no way yet to show a launch's objects together.

## Data hygiene
| Input | How it gets here | Kept fresh by | If it stops |
|---|---|---|---|
| Every launch (`launches_past`) | GCAT, already collected. Now also the pad, who launched it, and the tilt and height of the orbit its payloads were left in | Every run; GCAT updates about weekly | The last good file stays, and the page says what day it runs to. Before the first file with the new columns, sites are marked and no paths are drawn |
| What each launch left (`satellite_lifecycle`) | GCAT, already collected | Every run | The pages say how many satellites were aboard, not what became of them |
| Orbits of what is still up | Space-Track, the app's current orbits | Every run | The launch's page has no lines on the globe |
| Launches by country and rocket (`history_yearly`) | GCAT | Every run | The second view is left out |
| Names of 33 launch sites and of launching organisations (`SITES`, `AGENCIES`, `COUNTRY`) | By hand, from GCAT's own tables | Nothing watches them | A new site or organisation shows as GCAT writes it |
| Lines about two launches (`STORIES`) | By hand, sources below | Fixed: past events | Any other launch shows GCAT's record alone |

| Launch | Source |
|---|---|
| Vanguard I (1958 BET) | NASA, history of Vanguard |
| Ariane 501 (1996-F03) | ESA, "Ariane 501: Presentation of Inquiry Board report"; ESA, Cluster launch campaign |

## Evidence
Real data, 30 Dec 2026: 7,481 launches, 7,464 of them set off. The tilt is known for 6,908 of the 6,956 that reached orbit and the height for 6,877. The yearly totals of
`launches_past` and `history_yearly` are equal for every year. All 7,481 pages were drawn without an error.

| Memory, one process, two runs each | Before | After |
|---|---|---|
| Loaded, private | 760 and 769 MB | 766 and 771 MB |
| After opening ten pages and forty launches | Not measured | 759 and 763 MB |
| Peak while loading, private | 895 and 898 MB | 889 and 892 MB |
| Peak working set | 558 and 563 MB | 554 and 556 MB |

Windows figures run higher than Heroku's, so only the difference counts. The records held for the pages are 1.6 MB compressed.
The steady figure is within the difference between runs. The data was the same before and after.

## Consequences
- The paths, pads and launching countries appear after the first pipeline run that follows the merge. Until then Every launch works with site marks only.
- The sitemap grows by 7,481 addresses to about 41,000. Its limit is 50,000.
- `launches_past` is larger by seven columns.
- Launches' Over time tab has gone from History; its address redirects.

## Revisit when
- The menu is arranged by topic: only the tabs' list and the redirects should change.
- The tracker can show a launch's objects together: "See it on the tracker" should then show all of them.
- The sitemap passes 45,000 addresses: split it.

## Related
D-109, D-133, D-135, D-138.

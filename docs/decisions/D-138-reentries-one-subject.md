# D-138: Re-entries as one subject, with a page for every re-entry

**Status:** Accepted, 2026-12-30 (the owner chose the design and approved the build from a local preview) · **Date:** 2026-12-30 · **PRs:** to follow
**Component:** `/events/reentries/soon`, `/events/reentries/history`, `/events/reentries/<catalogue number>`, `/explore/reentries`; datasets `reentries_past`,
`reentry_messages`, `reentry_objects` · **Tier:** full (addresses and published data)
**Replaces:** the page layouts of D-077 and D-115. Their source, caution and addresses stand.

## Context
Coming down soon and Re-entered objects were two pages with different looks, and Re-entries in numbers a third under another menu. Re-entered objects held
12 months only. An object's page lived as long as its forecast messages: 10 days after the last one, its address said "not found".
GCAT lists a fall days after it happens, so the newest falls were on neither page.

## Options
| Question | Chosen | Not chosen, and why |
|---|---|---|
| How the three pages join | One set of tabs on all three, both menu entries kept | One merged page: too much on it. A new menu: the menu is a separate decision |
| Address of In numbers | Stays `/explore/reentries` | Moving it: breaks no rule, but gains nothing until the menu is decided |
| What a page shows once its messages lapse | 12 months of messages kept in a dataset of their own, then GCAT's record alone | "Not found" (as before); every message for ever (grows without limit) |
| A fall GCAT hasn't listed | Shown and counted, marked "Awaiting catalogue entry" | Waiting for GCAT: the newest falls are what visitors come for |
| How everything since 1957 loads | The past 12 months with the page, the rest on demand | All with the page: about 1 MB for every visit |

## Decision
- **Tabs.** `app/core/topic_tabs.py` draws one strip from a list of names and addresses. Launches can use it with a list of its own.
- **Counting.** A fall counts once, by catalogue number. GCAT's record wins as soon as it exists. A fall is confirmed when Space-Track's last message was sent
  after the time it gives. The totals on the front page, Events and these pages come from the same records. Re-entries in numbers counts GCAT only, and says so.
- **Scoring forecasts.** A message about a time already past is a report, so it is never scored as a forecast.
- **An object's page** works from whatever is held: messages, GCAT's record, heights. Each part is left out when its source has nothing.
- **Unknown how.** The card leads with when and where; "How" is one of the facts.
- **The chosen city** is worked out in the page and is not saved or sent.

## Data hygiene
| Input | How it gets here | Kept fresh by | If it stops |
|---|---|---|---|
| Re-entry forecasts (`reentry_predictions`, `reentry_messages`) | Space-Track TIP messages, already collected by the pipeline | Every run | The page says when the data is from; open forecasts pass their time and move to the "past their time" list |
| Everything that came down (`reentries_past`, `reentries_recent`) | GCAT, already collected | Every run; GCAT updates about weekly | The last good file stays; new falls still appear from the final messages, marked as awaiting an entry |
| What each object is (`reentry_objects`) | GCAT and CelesTrak's groups | Every run | The page falls back to the catalogue number and type |
| Heights | The app's height history | Every run | The height chart is left out |
| Counts by year | `reentry_summary` | Every run | Re-entries in numbers alone is affected |
| Names people know (`NAMES`, 13) | By hand | Fixed: all are past events | GCAT's own name shows |
| Region and launch site words (`REGIONS`, `SITES`) | By hand, from GCAT's own abbreviations | Nothing watches them | A new abbreviation shows as no place recorded, or as GCAT writes it |
| Lines about ten famous objects (`STORIES`) | By hand, sources below | Fixed: all are past events | Any other object shows GCAT's record alone |
| Five photographs (`static/reentries`) | NASA, credited on the page | Fixed | The card has no picture |
| 24 cities (`CITIES`) | By hand, rounded to 0.1° | Fixed | Not applicable |

Sources of the hand-kept lines, read on 30 Dec 2026:

| Object | Source |
|---|---|
| Skylab | NASA, "45 Years Ago: Skylab Reenters Earth's Atmosphere"; ESA, "Reentry and collision avoidance" (74 tonnes) |
| Skylab's rocket stage, Long March 5B (July 2022), Salyut 6 | GCAT's records alone |
| Salyut 7 | ESA, as above (40 tonnes with Kosmos 1686); NASA's Skylab page (Argentina) |
| Tiangong 1 | ESA's Rocket Science blog, 2 Apr 2018; China Manned Space, 2 Apr 2018 |
| Tiangong 2 | China Manned Space, mission page |
| Mir | NASA, "20 Years Ago: Space Station Mir Reenters Earth's Atmosphere" |
| Compton | NASA HEASARC, "Compton Gamma Ray Observatory safely returns to Earth" |
| Jules Verne | ESA, "Successful re-entry marks bright future for ATV" |

The NASA page on Mir and ESA's blog post were confirmed through a search, not opened: one timed out and the other refuses scripts.
GCAT weighs a station's parts separately (Skylab's workshop alone is 32.7 tonnes), so the cards say when a weight isn't the whole.

## Evidence
Real data, 30 Dec 2026, on a Windows laptop: 35,638 re-entries since 1957, 1,360 in the past 12 months. Of 55 forecasts that could be scored, 35 held.

| Memory, one process, private | Before | After |
|---|---|---|
| Loaded | 791 MB | 792 MB (892 MB in another run) |
| After opening six pages | 799 MB | 802 MB |
| Peak while loading | 961 MB | 939 MB |

Windows figures run higher than Heroku's, so only the difference counts. `reentries_past` is 1.09 MB published; the browser's list is 608 KB, fetched when asked for.

The flat maps stop at 75° S. A mark further south stands at the edge, and its card says so.

## Consequences
- The past since 1957 and the kept messages appear after the first pipeline run that follows the merge. Until then the pages show 12 months.
- Messages have been collected since 30 Nov 2026, so the first year holds less than 12 months.
- A re-entry without a GCAT record or a message in 12 months has no page.
- As with the other optional datasets, once the app serves these three it refuses new data that lacks one, so a run that couldn't make one leaves the site
  on the previous run's data.

## Revisit when
- The menu is arranged by topic: only addresses and the tabs' list should change.
- The life story page is built: link it from each re-entry.
- `reentries_past` passes 2 MB, or `reentry_messages` passes 1 MB.

## Related
D-064, D-076, D-077, D-115, D-122, D-133, D-135.

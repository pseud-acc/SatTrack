# D-156 Satellite stories: written facts in the bucket, people and station pieces from GCAT, photos with the site

**Status:** Accepted for the design (owner, 2 Jan 2027: "Satellite stories is perfect now") and for the photos (owner, 2 Jan 2027); the upload and
the pipeline run await the owner's yes · **Date:** 2027-01-02 · **PRs:** two, data first (`chore/satellite-stories-data`), then the pages (`feature/satellite-stories`)
**Component:** stage `gcat_extra`, `fct__station_crew_stay`, `fct__station_component`, datasets `station_crews`, `station_components`,
`satellite_stories`, `app/core/satellite_stories.py` · **Tier:** full

## Context
Satellite stories tell what a spacecraft was for, who was aboard and how it ended. That needs three things the site did not have: who
went to each space station and who is there now, the pieces each station is made of, and words, photos and plans no catalogue holds.
GCAT has the first two, in its tables of people in space and its auxiliary catalogue; the pipeline loaded neither.

## Options
| Question | Chosen | For | Against | Not chosen |
|---|---|---|---|---|
| Who is aboard, and the pieces | GCAT, loaded by the pipeline | One source for every station since 1971, updated by its author, CC BY 4.0 | GCAT updates irregularly, so a new crew can show late; the page says which day it is from | NASA's and China's crew pages: no common form, no history |
| When a file can't be read | A stage that holds no unit, and keeps the last copy | The stations can never hold back the tracker's data | A changed file goes stale with a warning instead of stopping the run | GCAT's own stage, which holds every detail on the site |
| The words | One file in the bucket, pinned (D-136) | The owner's rule; a change is a reviewed pull request; adding a story needs no code | The pull request shows a hash, so the author lists the changed words | In the code |
| The photos | With the site, in `static/stories/` | Served and cached like every other picture; reviewed in the pull request | An exception to "data lives in the bucket", agreed by the owner | The bucket, which visitors can't read today: it would need a public address of its own |

## Decision
- **People.** GCAT's `rides`, `segments`, `astro` and `missions` land together or not at all, since they name each other's rows. Each
  file is checked for its columns, its date and a least number of rows before it replaces the last good copy. Only the columns used are
  modelled. Birth dates, birthplaces, gender and ethnicity stay in the raw tables.
- **Who reached a station** is worked out by rule: a part of the flight that docked with it, or the mission's own station when GCAT's
  catalogue says the ship docked. A ship that only flew near does not count. A stay runs from launch to landing, in whichever ship.
- **Every test on these models warns**, and a record that breaks the contract is left out alone. An unknown station name keeps its row
  without a number, stays out of the dataset, and a test says so.
- **Aboard now** is always shown with the day GCAT issued the tables. Once they are 21 days old the page says "Aboard on" that day.
- **Pieces** are known by their name and the day they joined: GCAT warns that its auxiliary numbers may come to mean other objects.
- **The written file** holds one record per story, for spacecraft of any kind, those that never went round the Earth included. Figures the
  data can give are not typed: the words hold a place for them. Every statement names its page. A page a plan rests on also gives its own
  words, and the weekly watch reports when those change.
- **Photos** stay with the site (owner, 2 Jan 2027: "Yes - but flag it as a potential thing to improve if the number of stories
  increases massively"). Each record gives the credit, the licence and what was changed, shown with the photo and on the Sources page.

## Data hygiene
| Source | Changes | Verdict |
|---|---|---|
| GCAT people tables (`planet4589.org/space/astro/tsv/`) | Irregularly | Pipeline, once a day; last good copy kept |
| GCAT auxiliary catalogue (`auxcat.tsv`) | Irregularly | Pipeline, once a day; last good copy kept |
| How the ISS and Hubble will end (two NASA pages) | When NASA changes its plan | Watched weekly, by the words quoted |
| How Tiangong will end (China Manned Space Agency's handbook, a PDF) | When China says so | By hand: the watch can't read a PDF. Recheck with each new version of the file |
| What happened and when (NASA, ESA, the stations' designers) | Never | Fixed, each with its page |
| Photos (NASA; a 2023 paper by Tiangong's designers, CC BY 4.0) | Never | Fixed, each with its credit, licence and original |

## Evidence
On GCAT's files of 25 Dec 2026 and 1 Jan 2027: 791 visits to 12 stations by rule, seven people at the ISS and three at Tiangong; 130 pieces.
Files as published: 13 kB, 3 kB and 14 kB (Brotli). The written file is 114 kB. NASA's image library was read for each NASA photo, and none
names another owner; the Tiangong paper's first page gives its licence.

## Consequences
- **Order.** Upload the written file, merge the data pull request, run the pipeline, check the three files are there, then merge the pages.
  The app refuses data it has no contract for, so the data pull request carries the contracts.
- The four people tables are 1.0 MB together and the auxiliary catalogue 3.4 MB, downloaded at most once a day.

## Revisit when
- The photos pass the limit their test sets, or a story needs video: move them to the bucket behind an address of their own.
- GCAT's people tables are more than 21 days old twice in three months: look for a second source for who is aboard.

## Related
D-082 and D-136 (the written file), D-133 and D-138 (GCAT's other lists), D-064 (GCAT's citation).

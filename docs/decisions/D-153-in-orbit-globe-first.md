# D-153 In orbit opens on the live globe; its totals and its chart are pages of their own; phone tabs open their lists

**Status:** Accepted (owner, 2 Jan 2027, on the mock-up: "In orbits looks good - start building"; on the preview: "In orbit looks good - open PR, and merge when checks pass")
**Date:** 2027-01-02 · **PRs:** this branch (`feature/in-orbit-page`)
**Component:** `app/core/in_orbit_entry.py` (the page and the one list of what is under it), `static/viewer/in_orbit.js`, `static/viewer/story_globe.js`,
`app/core/home_globe_data.py`, `app/core/explore_landing.py` (Growth since 1957), `app/layouts/layout_navbar.py`, `assets/13_topsearch.js`,
`assets/04_shell.css` · **Tier:** hard to reverse (a public address; what a phone's tabs do)

## Context
`/in-orbit` opened on the chart of everything since 1957 (D-109), then eleven rows with a sentence each. It answered "how did it get like this?"
before "what is up there?", its rows mixed live tools with totals, and only its title and a few sentences were in the first HTML, short of UX
rule N8 (D-148's table says so). Its list in the bar stopped at six entries (D-147), so most of its pages were two presses away, and a phone had
no lists at all.

The owner picked version B of the mock-up, asked for "mini relevant icons for each item in 'The numbers' section", said the laptop menu should
have both groups too, and, on seeing it drawn, that the key to the colours should be a vertical list next to the globe.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **The live globe first, then tools, then totals** (chosen) | Shows what is up now in one look; live tools and totals are told apart | The chart is one press further | "Space stations" can later open a story; its tile stays |
| Keep the chart first and regroup the rows | No address moves | The page still opens on the past, and stays long | The same |
| A still picture of the globe | No script, no data to load | Out of date the day it is made | None |
| The tracker's own globe (Cesium) on the page | Every control | Several megabytes, and a second tracker | None |

For the lists on a phone:

| Option | For | Against |
|---|---|---|
| **The tab opens its list, its own page in it** (chosen by the owner) | Every page of four subjects in two taps; the same list as on a laptop | The tab's own page takes two taps, not one |
| The tab opens its page, as before (D-147) | One tap to the page | The other pages are only as findable as the page is short |
| A small arrow beside each tab | Both in one tap | Six tabs at 320 px leave about 53 px each: too small to hit apart |

## Decision
1. **`/in-orbit` is written by the server in full** and holds, in this order: how many objects are up and what share of them work; the live globe
   with the key beside it and a button to the tracker showing every kind; "Explore", a tile for each live tool; "The numbers", a row with a line icon and one
   figure for each page of totals; the way to What launches left in orbit and Re-entries in numbers; the credits. It reads the same before the globe
   arrives, without WebGL and without scripts (the globe's box is then left out).
2. **The globe is the front page's**: the same module, dataset and worker. Its dataset gains two flags, `flag_rocket_stage` and `flag_debris`, which
   with `flag_working` tell the four kinds apart, and the globe gains a mode that colours by them. The colours are read from the key itself, so the two
   cannot differ. It turns by itself, never because the page scrolls, and keeps still when the visitor asks for less motion.
3. **The key has names, no counts.** The headline counts GCAT's catalogue; the globe can draw only what has a public orbit. A count beside a colour
   would be read as the number of dots, and would be wrong.
4. **The chart since 1957 is `/in-orbit/growth`**, unchanged, with its four totals, year card and "How this is counted". The front page's history story
   and the teachers' guide lead there. The page, its row and its menu entry exist only while the yearly history does.
5. **One definition of the two groups**, `in_orbit_entry.groups()`. The page, the list on a laptop, the list on a phone, the text menu for readers
   without scripts and `/llms.txt` all come from it.
6. **In orbit's list holds everything under it, in two columns** ("Explore", "The numbers"), then "All in orbit". This is an exception to D-147's limit of six,
   for this label only.
7. **On a phone a tab with several pages opens its list** (Passes, Launches, In orbit, Re-entries). The tab's own page is the last entry; Passes' own page is
   the first of its two, as on a laptop. Tracker has no list and stays a link. A phone on its side does the same under the bar. Without scripts
   every tab is the link it was.
8. **Visits** to `/in-orbit` keep the group they had (`/explore`); `/in-orbit/growth` is saved as `/explore/growth`, so the report names it "In orbit: growth"
   like its sister pages.

**Supersedes** D-147 point 2 for In orbit (six entries) and for phones ("no lists"), D-147 point 3 (what the In orbit page holds), and D-148's table row for In
orbit, which now meets the rule. D-148's "no chart, no control" stands: the globe is this page's focal thing. Everything else in both stands.

## Evidence
- Each figure on the page is checked against plain pandas over the sample's yearly history (`tests/app/test_explore_landing.py`), and the colours against
  the objects dataset, in the data and in the pixels drawn (`tests/e2e/test_in_orbit_entry.py`).
- The page, and each list, are measured at 320, 360, 390, 667x375, 768, 1024, 1100, 1366 and 1440 px.
- The key beside the globe leaves it about 250 px wide on a 390 px phone and 180 px on a 320 px one. Under the globe it would make the globe wider but push
  "Explore" off the first screen, so it is beside it at every width.

## Consequences
- The sentences that compared each subject with 1957 (for example why junk's share fell) are no longer on this page; each subject's own page and Growth hold the history.
- The line "N coming down soon" and the pairs passing in the next 24 hours are no longer repeated here: Re-entries' and Close passes' own pages hold them.
- `/in-orbit` can no longer be drawn by Dash: a link to it from a Dash page must be a plain link (`layout_navbar.SERVER_PAGE`).
- A new page under In orbit is added to `groups()` and appears everywhere at once. If The numbers passes eight, the list needs another look at 768 px high.
- The front page's dataset is two columns of 0 and 1 larger.

## Revisit when
- Phone visits to Passes, Launches or Re-entries' own pages fall after this ships: the extra tap may cost more than the lists give.
- Any other label has more pages than six entries can hold.
- The counts on the globe and in the headline can come from one source: the key can then carry them.

## Related
D-109 (the chart), D-129 (the front page's globe), D-144 (the same globe on What satellites do), D-147 (the menu by topic), D-148 (UX rule N8), D-137 (visit count).

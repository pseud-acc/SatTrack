# D-147 The menu by topic, and every address under its topic

**Status:** Proposed: the owner chose the design from the mock-ups on 31 Dec 2026; awaiting their look at the preview. **Partly superseded by [D-153](D-153-in-orbit-globe-first.md)** (2 Jan 2027): what the In orbit page holds, its list (now longer than six) and lists on phones
**Date:** 2026-12-31 · **PRs:** this branch (`feature/menu-by-topic`)
**Component:** `app/layouts/layout_navbar.py` (the bar), `app/core/addresses.py` (the addresses that moved), `app/callbacks/callback_navbar.py`,
`app/core/explore_landing.py` (the In orbit page), `app/core/launches_entry.py` (Launches' own page), `assets/04_shell.css`, `run_app.py` · **Tier:** hard to reverse (public addresses)

## Context
The bar read Tracker, What satellites do, Fleets, Events, History, Tools, Data. Three of those name a kind of page, not a subject: a visitor
looking for launches had to guess between Events (the schedule) and History (what launches left in orbit), and re-entries were split the same
way. D-143 made Launches one subject with four tabs and left the menu for later; its "Revisit when" names this change. The owner had said
"every page must be a way in" and "page locations will change once the tab reorg goes through".

The owner chose from a page of mock-ups on 31 Dec 2026. Their picks, as exported from it:

- menu: A (By topic, seven labels)
- Passes as a label: yes
- Fleets under In orbit: yes
- the name In orbit: yes
- the name Why satellites: no (the label is "What satellites do")
- retire the Events page: yes
- lists longer than six: no
- phone tab for the sixth label: no
- addresses: tidy them all, not only the moves that are needed; every old address redirects

After the first preview, also on 31 Dec 2026, the owner wrote: "Menu A - launches should have a relatively lean entry page rather than
requiring a user to force select a tab. This entry page can be used for SEO". Point 9 below is built from that sentence; the owner has
not yet seen the page.

## Decision
1. **Seven labels, each a subject, in this order:** Tracker · Passes · Launches · In orbit · Re-entries · What satellites do · Data. Each is
   a link to its page; all but Tracker also open a short list.
2. **No list has more than six entries.** Launches and Re-entries list their own tabs (four and three), so the bar and the page say the same
   thing; Launches' list ends with "All launches", its own page (point 9), as In orbit's ends with "All in orbit". Passes lists Passes over me and Radio satellites. In orbit lists Fleets, Space stations, Close passes, Orbit changes, Space junk and
   "All in orbit"; its other pages (countries, missions and operators, orbits, constellations, systems, one satellite's orbit history) are
   rows on the In orbit page, one press further. What satellites do lists its uses that have pages (at most six); Data lists Datasets, Data
   dictionary and Sources.
3. **The In orbit page is the old History page with four more rows:** Fleets and Space stations at the head of "At work", and a group
   "On the move" with Close passes, Orbit changes and one satellite's orbit history, each with a figure the app already held. No new data.
4. **The Events page is retired.** Its rows are now the Launches and Re-entries labels and In orbit's rows. Its address goes to the front page.
5. **Every page's address sits under its subject**, and every old address answers 301 to the new one with its query string
   (table below). `app/core/addresses.py` is the one list; the server's redirect and the test both read it. The pages' own files
   (`/explore/fragment/...`) keep their address: no visitor sees it.
6. **Where the bar has no room, the last labels fold into More, never shrink.** From 1024 px all seven show, with the search box. From 768
   to 1023 px "What satellites do" is in More (six labels, More and the search icon). On a phone five tabs and More run along the bottom,
   and More holds What satellites do, Radio satellites and Data. More is lit on a page of a label it holds. The names keep their size at
   every width (14 px in the bar, the tabs' 12 px).
7. **The update time gives way before a label does.** In full from 1200 px (it was 1100), "Updated" and the time below that, the time
   alone from 1024 to 1099 px, the day alone from 768 to 899 px. A phone on its side narrower than 660 px shows none; it is still read out.
8. **The visit count keeps each moved page's old group name** (`addresses.before`), so each page's count carries on as one series and
   the private dashboard needs no change.

9. **Launches has a page of its own at `/launches`**, where the label leads in one press (the phone's Launches tab too). Until then the
   label opened the first tab. The page is written by the server in full, so it reads with scripts off and a search engine gets all of
   it: a title, description and heading that say what is there, the next launch with the front page's own countdown (one script,
   `static/viewer/countdown.js`, and one set of words, `home_stories.launch_story`), then one row for each of the four pages with one
   figure the app already holds. It has no row of tabs (its rows are that list), no chart and no control. Coming up moved to
   `/launches/upcoming`; `/events/launches` goes there in one hop. The front page's next-launch story and every "see what flies next"
   link lead to Coming up, as before. Each Launches page's breadcrumb starts with Launches, a link to the new page. Structured data
   is left out: only the front page has any.

## Why
- A subject is what a visitor arrives with ("when is the next launch", "what is coming down"). Counted over the mock-up's 14 journeys by
  shortest route, presses fall from 52 to 44 on a laptop or tablet and from 45 to 42 on a phone. These are shortest routes, not
  measured behaviour.
- With Launches' own page the same count depends on what counts as the answer to "the next launch" (two of the 14 journeys). If
  the new page's countdown answers it, nothing changes: 44 and 42. If only the schedule page does, each of those journeys takes one
  more press from wherever it starts, and the totals are 48 on a laptop or tablet and 44 on a phone. The other twelve journeys are
  unchanged.
- Tabs as the list means one source for both (`app/core/topic_tabs.py`): a tab added to a subject appears under its label.
- Folding at tablet width was weighed against dropping the search field earlier, which the bar already does below 1024 px. With the
  icon in place, seven labels at 768 px still don't fit. Folding one label keeps six in view; the alternatives were a smaller
  font (not allowed) or a second line.

## The cost
- A named fleet's page takes one more press: it was in the Fleets list, and is now on the Fleets page (In orbit, Fleets, the fleet).
  Search still opens any fleet directly.
- On a tablet, What satellites do is two presses (More, then the page). The front page still leads with it.
- The full schedule is one press further from the bar's label and the phone's tab (the label, then Coming up); on a laptop the
  label's list still opens Coming up directly. A link saved to `/launches` between this menu's first build and this page would show
  the new page, not the schedule; none was published.
- Old links cost one redirect. Search engines will take some weeks to move to the new addresses.

## Addresses that moved
| Old | New |
|---|---|
| `/events` | `/` |
| `/events/launches` | `/launches/upcoming` |
| `/events/launches/every` | `/launches/every` |
| `/events/launches/rockets` | `/launches/rockets` |
| `/explore/launches` | `/launches/left-in-orbit` |
| `/events/reentries/soon` | `/re-entries/soon` (since D-148; `/re-entries` is the subject's own page) |
| `/events/reentries/history` | `/re-entries/past` |
| `/explore/reentries` | `/re-entries/numbers` |
| `/events/close-passes` | `/in-orbit/close-passes` |
| `/events/orbit-changes` | `/in-orbit/orbit-changes` |
| `/events/orbit-history` | `/in-orbit/orbit-history` |
| `/explore` | `/in-orbit` |
| `/explore/constellations` | `/in-orbit/constellations` |
| `/explore/systems` | `/in-orbit/systems` |
| `/explore/countries` | `/in-orbit/countries` |
| `/explore/missions` | `/in-orbit/missions` |
| `/explore/orbits` | `/in-orbit/orbits` |
| `/explore/junk` | `/in-orbit/junk` |

`/explore/launches?view=over-time` goes to `/launches/every?view=countries` (as since D-143).

Addresses that already redirected, now in one hop:

| Old | New |
|---|---|
| `/events/reentries` | `/re-entries/numbers` |
| `/explore/reentries/soon` | `/re-entries/soon` (since D-148) |
| `/explore/reentries/history` | `/re-entries/past` |
| `/explore/close-passes` | `/in-orbit/close-passes` |
| `/explore/operators` | `/in-orbit/missions` |

Pages for one item (a launch, its calendar file, an object's re-entry, a satellite's orbit history):

| Old | New |
|---|---|
| `/events/launches/<item>` | `/launches/<item>` |
| `/events/reentries/soon/<item>` | `/re-entries/<item>` |
| `/explore/reentries/soon/<item>` | `/re-entries/<item>` |
| `/events/reentries/<item>` | `/re-entries/<item>` |
| `/explore/reentries/<item>` | `/re-entries/<item>` |
| `/events/orbit-history/<item>` | `/in-orbit/orbit-history/<item>` |

Not moved: `/sat_visualisation`, `/passes`, `/radio`, `/satellite/<id>`, `/fleets` and `/fleets/<name>`, `/what-satellites-do/...`,
`/data/...`, `/for/...`, `/sources`, `/faq`, `/about`, `/privacy`. None had a reason to: each already sits under its own name.

## Alternatives
- *Menu B (five labels: Tracker, Passes, Events, In orbit, Learn & data)*: fewer labels, but launches and re-entries stay behind
  "Events", and what satellites do, the questions and the data share one list. A sixth label for B was offered and not taken.
- *Menu C (today's bar with Events listing its pages by subject)*: the least change, and the split between Events and History stays.
- *"Why satellites" or a shorter sixth name*: the owner rejected them; "What satellites do" says what the page holds.
- *Keep the Events page as a hub*: a page whose only content is links to three labels already in the bar.
- *Lists as long as their subject (up to eleven under In orbit)*: the owner ruled out more than six.
- *Move only the addresses that had to move*: `/explore/...` under a label called In orbit would stay confusing in every shared link.
- *Fleets under `/in-orbit/fleets`*: every fleet's and operator's address would move for no gain; they already read `/fleets/<name>`.
- *The label opens the first tab (the first build)*: one press fewer to the schedule, but a visitor is put on one of four pages without
  being shown the others, and the subject has no page for a search engine to land people on.
- *The entry page with the schedule's globe or a list of launches*: it would repeat Coming up and stop being quick to read and to load.
- *Keep Coming up at `/launches` and put the entry page elsewhere*: the shortest address is the one people guess and link to.
- *A second countdown script for the page*: two rules for the same words would drift; the front page's was moved to a shared file.
- *A seventh phone tab*: each would be under 52 px at 360 px, too narrow for "Re-entries".

## Consequences
- Every internal link, the sitemap, the canonical links, `llms.txt`, the first HTML's menu and the search's page list use the new addresses.
  A test fails if a shipped file names an old one.
- Breadcrumbs read "Launches / Coming up" (and so on for Launches' pages), "SatTrack / Re-entries" and "In orbit / ...".
- Radio satellites is one of Passes' pages (Passes is lit there) and is also in More.
- The visit count's saved groups keep the old addresses (one series per page). The private dashboard's names follow the new menu
  (`infra/state/visits_page.py`; the owner said "Yes add it" on 31 Dec 2026): `/explore` reads "In orbit", its pages "In orbit: ...",
  `/events` "Events (retired)", and Launches' own page, a new group `/launches`, "Launches: the entry page".

## Revisit when
- The visit count shows What satellites do losing visits on tablets after the change: give it the bar and fold Data.
- A seventh subject page is wanted under any label: it goes on the subject's page or tabs, not the list.
- An eighth label is proposed: the bar has about 25 px to spare at 1024 px, so one would have to fold up to a wider width.
- Re-entries is given the same kind of page: Coming down soon would move to an address of its own, as Coming up did.
- The visit count shows most visits to `/launches` going straight on to Coming up: put the first launches of the schedule on the page.
- Pass alerts or FCC filings get pages: decide their label before building.
- The old addresses stop getting visits (the count's "3xx" figures): the redirects stay regardless; this only says when search
  engines have caught up.

## Related
D-108 (the first move to `/events`), D-121 (the top bar), D-123, D-137 (visit count), D-143 (Launches as one subject), D-144 (What
satellites do, More on a phone), `docs/UX_RULES.md`.

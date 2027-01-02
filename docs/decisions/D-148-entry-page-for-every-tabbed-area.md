# D-148 Every area with several pages has a short page of its own; Re-entries gets one

**Status:** Accepted (owner, 31 Dec 2026, on the preview: "reentries preview looks good"). **What it says of In orbit is superseded by [D-153](D-153-in-orbit-globe-first.md)** (2 Jan 2027), which makes that page meet the rule; on a phone the tab now opens the area's list first
**Date:** 2026-12-31 · **PRs:** this branch (`feature/reentries-entry`, on top of `feature/menu-by-topic`)
**Component:** `app/core/entry_page.py` (what every such page shares), `app/core/reentries_entry.py`, `app/core/launches_entry.py`,
`app/core/addresses.py`, `docs/UX_RULES.md` (rule N8) · **Tier:** hard to reverse (a public address moves)

## Context
With the menu by topic (D-147) the Launches label first opened the first of its four tabs. The owner wrote: "Menu A - launches should
have a relatively lean entry page rather than requiring a user to force select a tab. This entry page can be used for SEO", and
`/launches` became that page. Asked whether Re-entries should have the same, the owner answered:

> "Yes, do it in a separate PR. This should be the structure for any area that's multi-tabbed. Entry page for easier user navigation and SEO."

Re-entries has three pages: Coming down soon (which the label opened), Re-entered objects and In numbers.

## Decision
1. **The rule (UX rule N8).** An area with several pages has a short page of its own that the server writes in full. It has a title, a
   description and a heading that say what is there, one focal thing, then one row for each of the area's pages with one figure the
   app already holds and what is there. The bar's label opens it in one press. It has no row of tabs, no chart and no control.
2. **One builder.** `app/core/entry_page.py` writes the page's parts and registers its address; each subject's module gives only its
   words and figures. Launches' page now uses it too (no change to what it shows). One page script, `static/pages/entry.js`, keeps a
   countdown going where a page has one.
3. **Re-entries' own page is `/re-entries`.** Its focal thing is the next object to fall, in the front page's own sentence
   (`home_stories.down_story`): the expected time, the margin either side and, when that margin is several trips round the Earth, that
   nobody can say where yet. **Nothing counts down.** A forecast that is hours wide either way would look far surer as a ticking clock
   than it is. When every open forecast's time has passed but not its margin, the page says it may be down already; with no margin
   given, it says so; with none open or no forecasts, it says that.
4. **Rows:** Coming down soon (how many forecasts are open), Re-entered objects (every fall since 1957, the figure that page leads
   with), In numbers (how many came down in the last 12 months). Only the pages the data in use has are listed.
5. **Coming down soon moves to `/re-entries/soon`.** `/events/reentries/soon` and `/explore/reentries/soon` go there in one hop with
   their query. One object's page stays at `/re-entries/<number>`. The front page's re-entry story and every "see the forecasts" link
   lead to Coming down soon, as before. The label's list ends with "All re-entries", the new page.
6. **Breadcrumbs start with "Re-entries"**, a link to the new page, then the page's own name.
7. **The visit count** keeps Coming down soon under the group it has always had (`/events/reentries/soon`), and one object's page
   under `/events/reentries`. The new page is a new group, `/re-entries`.

## Why
- A label that opens one of several tabs puts a visitor on a page without showing the others, and gives the subject no page of its own
  for a search engine to land people on.
- The same builder for every subject means the next area costs a module of words, and the pages cannot drift apart.
- The focal thing is what the visitor came to ask ("is something falling?"), answered with its margin, which is the honest part.

## The cost
- The forecasts are one press further from the bar's label and the phone's tab (the label, then Coming down soon). On a laptop the
  label's list still opens them directly. Counted over the mock-up's 14 journeys by shortest route, with Launches' page already in
  place: if the new page's "next to fall" answers "what is falling back to Earth this week", the totals stay at 44 on a laptop or tablet
  and 42 on a phone; if only the forecasts page does, they are 46 and 42 (one journey, one more press from each start on a laptop). Shortest routes, not measured behaviour.
- A link saved to `/re-entries` since the menu by topic shows the new page, not the list of forecasts. None was published: the menu
  by topic has not been released.

## Where the other areas stand against the rule
| Area | Today | What it would need |
|---|---|---|
| Launches | Meets it (`/launches`, D-147) | Nothing |
| Re-entries | Meets it with this change | Nothing |
| In orbit | The label opens its own page, with a main picture and a row per page with a figure. The server writes its title, description and a few sentences; the rows are fetched by script | Write the rows into the first HTML, so the page reads in full with scripts off |
| Fleets | `/fleets` is written by the server and is the way in to every fleet and operator; it is long (three league tables), not short | A decision on whether a table of every fleet counts as the page's rows; if not, a short head above the tables |
| What satellites do | `/what-satellites-do` is written by the server, with the globe as its focal thing and a link to each use | One figure beside each use |
| Data | `/data` is written by the server and lists every dataset; its other pages are the dictionary, the API, how to cite, Sources | A focal thing (for example the newest data's date) and one figure per row |
| Passes and Radio satellites | The Passes label opens Passes over me, a tool that runs in the browser; Radio satellites is its second page | The one area that does not meet the rule. A short page with a row for each would do it; its focal thing cannot be a visitor's own next pass, which the server never knows |
| A fleet's page | Written by the server; its tabs (Now, Over time, Data) are parts of one page at one address | Nothing: one page, not several |
| A satellite's page | Written by the server; one page, with links to passes, orbit history and its re-entry | Nothing: one page, not several |

None of these is built here.

## Alternatives
- *A countdown to the next re-entry, as Launches has*: it would overstate how well a re-entry can be predicted.
- *Keep Coming down soon at `/re-entries` and put the new page elsewhere*: the shortest address is the one people guess and link to.
- *The overview that Re-entries once had (two panels, a map and a history chart)*: it repeated its pages and was not quick to read.
- *Copy Launches' module and change the words*: two builders drift; the shared parts are one helper.
- *Do every area at once*: each needs its own focal thing decided; the owner asked for Re-entries now and the rule for the rest.

## Consequences
- Every internal link to the forecasts uses `/re-entries/soon`; the sitemap, `llms.txt` and search list both addresses.
- `infra/state/visits_page.py` names the new page "Re-entries: the entry page" on the visits dashboard.
- D-147's table of addresses is updated on this branch for the two addresses that now lead to `/re-entries/soon`.

## Revisit when
- The visit count shows most visits to `/re-entries` going straight on to Coming down soon: put the first few forecasts on the page.
- An area is added or gains a second page: it starts with a page of this kind.
- Passes gets a third page (pass alerts): build its entry page then at the latest.

## Related
D-147 (the menu by topic, Launches' page), D-143 (Launches as one subject), D-138 and D-077 (the re-entry pages), D-137 (visit
count), `docs/UX_RULES.md` N8.

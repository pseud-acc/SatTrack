# D-127 Missions and operators: the summary says what for, the grid says who

**Status:** Accepted (owner, 26 Dec 2026: "G", round 3, with notes) · **Date:** 2026-12-26 · **PRs:** this PR
**Component:** the Missions page's Now view: `app/core/explore_render.py`, `app/core/explore_data.py` (`mission_grid`,
`mix`), `assets/08_explore_more.css` · **Tier:** light (one page, no data or address changes)
**Replaces:** D-114's summary (the owner's pick "S2" of 23 Dec 2026) and its "All operators" totals row.

## Context
The owner wanted a plot of the mix of missions. The first two rounds added one under the operator summary, and the
owner rejected them: "you're not looking at the design holistically ... there's visual duplication". The page already
gave the operator split twice (the summary's cards and the grid's group headings), and the mission mix once in the
headline and once in small grey totals at the bottom of the grid.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| C, D (round 2): a second strip and cards, or labelled blocks, under the summary | Mission mix in true proportion | Repeats the neighbour's form and figures; blue means Commercial in one box and Communications in the next | None |
| F (round 3): the totals row moves to the top of the grid | No new plot; smallest change | The dots' power scale understates how far communications leads; the operator split still appears twice | Same |
| **G (round 3, chosen): the summary becomes the missions; the kinds' shares go in the grid's headings** | One message per panel; each figure once | The four kinds are no longer side by side | A mission's card could link to its satellites |

## Decision
- **Summary.** The total, one thin strip split by mission, then a card per mission: share, satellites, operators. The
  owner's note asked for colour and for the thin bar with annotated cards instead of G's grey blocks. The seven largest
  mission columns are named; the rest share one card, each satellite counted once. It is called "Science and other"
  when it holds GCAT's scientific studies, else "Other missions".
- **Grid headings.** Each kind of operator is a band tinted in its colour with a solid edge, and its share in large
  white text (owner: "the % gets lost otherwise in a sea of mostly grey").
- **Dots** on a laptop are 3 + 12·(v / largest cell)^0.35 px in radius (D-114 had 17), so the largest keeps clear space
  in its 44 px row (owner: "circle is too close to edge").
- **Totals row** removed: the cards and the table fold give those figures.
- **Colours.** Missions use category tokens that are not an operator kind's blue, green, orange or yellow. The Over time
  tab uses the same colours for the same missions and kinds.
- **Over time by operator type** (owner: "there's no capture of operator [type] over time"): `history_yearly`'s
  `ownership_class`, drawn by the same component. A switch shows one set of charts at a time, By mission or By operator
  type; stacking both was rejected (owner: "Duplication of tooling ... Would mean less scrolling"). The measure picked
  carries over. Types read "Defence operators", as Defence is also a mission.
- **Over time sentence.** It compares a group's share of the satellites in orbit now and ten years earlier. Before, it
  compared a share of all launches with a share of those in orbit (owner: "not clear what the 65% ... refers to").

## Evidence
Data of 22 Dec 2026: 16,629 working satellites; communications 85%, optical imaging 4.7%, technology 3.4%, navigation
1.7%, signals intelligence 1.5%, radar imaging 1.4%, weather 1.3%, science and other 1.7%. Tests count these with plain
pandas and check the text at eight widths from 1440 to 320 px.

## Consequences
- Shares can add up to slightly more than 100%, as a satellite with two jobs counts in both; "How this is counted" says so.
- The separate totals of the smaller missions are only in "View as a table".

## Revisit when
- Readers ask to compare the four kinds of operator at a glance.
- An eighth mission grows past the seventh's share and stays there, or two missions swap places often (the colours
  follow the ranking).
- The Over time tab's colours are redesigned.
- Readers are confused that shares differ between the tabs: Now counts working satellites under their operator's main
  kind (commercial 88%); Over time counts all in orbit by each satellite's own class (75%).

## Related
D-109 (Now and Over time), D-114 (the combined page), `docs/UX_RULES.md` S9.

# D-114 Missions and operators on one page

**Status:** Accepted; the summary and the totals row replaced by D-127 · **Date:** 2026-12-22 · **PRs:** this PR (stacked on #214 and #222)
**Component:** the Explore Missions page (`app/core/explore_render.py`, `app/core/explore_data.mission_grid`), the
router (`app/callbacks/callback_navbar.py` `MERGED_VIEWS`, `moved_to`), the Explore menu (`app/layouts/layout_pages.py`)
· **Tier:** light (contained: one page; the old address keeps working through a redirect)

## Context
D-109 kept Missions and Operators as two Explore pages: Missions with a lead card and tiles, Operators with a dot
field of working satellites and a list of the twelve largest. Each answered half a question. The owner asked for one
page that shows three things at once: who the operator is, what kind of operator it is, and what its satellites do.
Three mock rounds on the live data of 22 Dec 2026 (16,629 working satellites, 755 operators, 17 GCAT mission
categories) compared the ways of drawing three categorical variables with one very large group (SpaceX runs 11,120,
two in three working satellites) and a long tail (hundreds of operators with one to five satellites).

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| A. Mosaic (nested proportions; round 2) | Area is exactly proportional; one picture | SpaceX swallows the plot; small operators and small missions are slivers that cannot be labelled; reading needs a key | Poor on phones: slivers cannot be tapped |
| **B2. Labelled, grouped grid (chosen)** | Mission names written over their columns and kinds as row groups, so nothing is looked up in a key (direct labelling); the tail is in the picture as one "others" row per kind; dots on a power scale keep a one-satellite cell visible beside SpaceX; it is an HTML table, so it is accessible and keyboard-reachable | Only the largest operators are named (15 rows); a satellite with two jobs counts in two columns, which has to be said | Scrolls sideways on a phone with sticky names; columns and top-N can change with the data without redesign |
| C. Parallel Sets (Bendix, Kosara and Hauser, 2005) | The research standard for several categories; strong on the flow from kind to job | Small operators' bands are hairlines next to SpaceX; labels collide; hard to tap; band crossings are hard to read for casual visitors | Weak on phones; no table semantics |
| Keep two pages (D-109) | No work | The owner's question needs both halves side by side | — |

## Decision
The Missions page becomes "Missions and operators" and its Now view is B2: a figures strip (working satellites with
"run by N operators", then Commercial, Civil, Defence, Academic and non-profit, each with satellites, share and
operators), then the grid: mission columns ordered by satellites (GCAT's "Meteorology (imaging)" and "Meteorology
(radio occultation)" one Weather column; the eleven largest named, the rest one Other missions column), rows grouped
by kind (Commercial 6, Civil 3, Defence 4, Academic and non-profit 2 named operators, then an "N others" row with
dashed dots), and an "All operators" totals row. Dot radius 3 + 17·(v / largest cell)^0.35 px, coloured by kind; hover,
tap or keyboard focus shows operator, count and mission. The Over time tab is unchanged.

**One counting rule.** Each operator (GCAT's operator, one name per organisation, D-061) is counted with all its
working satellites under its main kind: the ownership class most of its working satellites carry; a tie goes to the
first of commercial, civil, defence, academic and non-profit; an operator none of whose satellites carries a class is
commercial (as the Operators page did). So the strip's four kinds add up to the total and each equals its group's
header row. A satellite with two jobs counts in both columns, once each. Working satellites with no operator on record
are left out and the note says how many (none in the 22 Dec data). GCAT's "Unknown (XX)" operators are kept as GCAT
names them (9 satellites in the 22 Dec data), so the total equals the working satellites.

`/explore/operators` answers with a permanent redirect to `/explore/missions` (301 for GET and HEAD, 308 otherwise,
query string kept), as D-108 does; inside the app the old address draws the Missions page. The menu, the FAQ and the
Explore landing (D-109's lifecycle rows: one "Missions and operators" row, no Operators row) name the combined page.

**Amended 23 Dec 2026 (owner's picks in round 4, "summary=S2" and "phone-grid=B").** The summary is the total, one
strip split by kind under it (each kind at least 1.2% of its length so the academic sliver stays visible, stated in
"How this is counted"; each part shows kind, share and count on hover, tap and keyboard focus), then four cards edged
in their kind's colour, leading with the share. On a phone the grid no longer scrolls sideways: below 1,008 px of page
width (measured: 12 columns of 52 px, the 190 px name column and the slanted labels' room need 1,008 px) the same grid
is squeezed to fit, mission names upright, dots of radius 2 + 6·(v / largest cell)^0.35 px, operator names wrapping
in a narrow column (never cut), the whole cell the tap target. Faint row and column lines at every width (owner). The
rejected phone option was A, one card per operator listing its jobs (it loses the column-by-column comparison). A
hundred-square waffle (S1) was the rejected summary.

## Evidence
- Mock rounds 1 to 3 (22 Dec 2026) on the live data; the owner picked B2 in round 3.
- Live data, 22 Dec 2026: the grid's groups are Commercial 434 operators / 14,711 satellites, Civil 102 / 910,
  Defence 59 / 735, Academic and non-profit 160 / 273, adding up to 16,629; Other missions holds 29 satellites
  (Spaceship, Calibration, Microgravity experiments, Geodesy, Biology and life sciences).
- Tests: `tests/app/test_explore.py` (counts against plain pandas, hand-made records for each rule, page, redirect),
  `tests/e2e/test_explore_missions_operators.py` (no text overflows at 1440 to 320 px, no sideways page scroll, sticky
  names on a phone, hover, focus and tap).

## Consequences
- The Operators page's dot field and twelve-largest list, and the Missions lead card and tiles, are gone; their
  figures are in the grid or its table fold.
- The per-kind counts differ slightly from counting each satellite by its own class (an operator's few satellites of
  another class move with it); the "How this is counted" note states the rule.
- The phone layout depends on the 12-column grid fitting 320 px with 78 to 84 px names and 11 px upright labels; a
  thirteenth column or much longer mission names would need the breakpoints re-measured (the browser test fails first).
- The redirect stays as long as old links may be around (no end date).

## Revisit when
- An operator outside a kind's named rows grows past the smallest named one in another kind by an order of magnitude
  (the fixed top-N per kind would hide it): consider top-N by share.
- GCAT adds or splits mission categories so that more than eleven have over 1% of working satellites (Other missions
  would hide a real one).
- A kind's "others" row becomes larger than its named rows together and readers ask who is in it: consider an
  expandable row.
- The data workbench ships: the grid's cells could open the matching rows.

## Related
D-059 (Explore pages), D-061 (operator groups), D-108 (redirect pattern), D-109 (Now and Over time; this replaces its
Operators and Missions Now designs).

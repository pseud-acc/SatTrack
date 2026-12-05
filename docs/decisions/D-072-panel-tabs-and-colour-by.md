# D-072 The filter panel as tabs, a sheet on phones, and "Colour by" with a key

**Status:** Accepted (owner, 4 Dec 2026) · **Date:** 2026-12-05 · **PRs:** this PR (`feature/panel-tabs-colour-by`)
**Component:** the filter panel (`app/layouts/components/filter_sidebar.py`, `filters/`), `callback_filters.py`,
the Cesium viewer's point colours and key (`static/viewer/viewer.js`, `worker.js`), `assets/05_panel.css`,
`assets/03_tokens.css` · **Tier:** full (the tracker's main controls on every device)
**Roadmap:** 3.17 (filter panel redesign) and 3.13 (Colour by and legend), with 3.10's constellation colouring.
**Amends:** D-044 (the panel's layout), D-050 (status stays the default; the key moves), D-045/D-017 (the menu).

## Context
3.17 asked for a clearer panel once the time bar was done; the owner wanted options mocked up and tried first. 3.13
adds the "Colour by" menu and key the globe has lacked since D-050 made status the default. Both change the same
panel, so they were mocked up together (https://claude.ai/artifact/F9RLhSyz5WsGh836RPSbCL) with three layouts the owner
tried on a laptop and a phone over a local server.

## Options
| Option | For | Against |
|---|---|---|
| A. Sections: today's panel in four folding sections | Smallest change, nothing to learn | Still one long scroll; Colour by is one more section |
| **B. Tabs: Filter / Colour / Find (chosen)** | No long scroll; Colour by has room to say what each choice shows; one pane at a time suits a phone sheet | Some controls always one tap away |
| C. Toolbar: pills over a full-width globe | Most room for the globe | Filters hidden behind pills; less suited to casual visitors |

## Decision
Owner, 4 Dec 2026: "Preference is option B"; on phones "B as well".
- **Panel.** The count and the active-filter chips (with Clear all) sit above three tabs: **Filter** (object type and
  Space junk mode, status, orbit, More filters; a badge counts the controls changed from the opening values),
  **Colour** (the choice and the key) and **Find** (the satellite search). Every control stays in the page on every
  tab, so callbacks, chips and tracker links are unchanged. Without the globe the Colour tab is hidden (it would
  colour nothing).
- **Phones.** The panel's head is a bar over the globe: the count, a colour button (opens the sheet on the Colour tab)
  and Filters. The panel opens as a sheet over at most the bottom 58% of the screen, so the bar and the top of the
  globe stay in view while filters change; Done closes it. Full screen keeps its drawer.
- **Colour by.** Status (still the default, D-050), Type, Orbit, Owner, Constellation. Owner is the owner country
  (`owner_country`, as the Owner filter), not the operating company, which would need `operator_group_name` in the
  globe's data file first. Owner and Constellation colour the **six largest among the objects shown now** and grey
  the rest (owner: "Top 6 in view + grey"); the six are recounted at every filter change. Recolouring runs in the
  browser: the worker sends each object's orbit class, owner and constellation as codes once; no server round trip.
- **Key.** On the globe (bottom left, above the time bar) **and** in the Colour tab (owner: "Both (as mocked)"), with
  a count per colour for the objects shown. The constellation key credits "CelesTrak groups (Dr T.S. Kelso), completed
  from GCAT" (D-026, D-047); the owner key credits GCAT. It replaces the status key under the Status buttons.
  **On phones** the globe's key is compact (owner, 5 Dec 2026, option A of five mocked up at
  https://claude.ai/artifact/9uMdEnhg9kjyLH3ofPWbjx; the full key covered about a third of the globe): 11 px rows with
  counts, no title, and the source in a few words ("Source: CelesTrak"); the full line stays in the Colour tab.
  Rejected: two columns or a one-line strip without counts, and a folded pill (has to be tapped to read).
- **Colours.** The mock-up's (owner: "Keep them"), as tokens `--st-cat-1`…`6` and `--st-cat-other`: sky blue, yellow,
  orange, red, pale green, pink, and a slate grey; Type keeps D-017's payload / rocket body / debris colours. All are
  at least 3:1 on the panel and on the globe's backdrop (`test_token_contrast`).
- **Links.** `?colour=orbit` (or type, owner, constellation) opens the tracker with that colouring.

## Evidence
- Mock-up and local trials, 2–4 Dec 2026 (link above); owner's answers quoted above.
- `tests/e2e/test_panel_tabs.py`: tabs switch with no server request and keep the count and chips; the badge counts
  changes; every shown dot's colour and every key count checked against the sample's records with pandas, for each
  choice; the six largest recounted after a filter change; `?colour=` links; the phone bar, the sheet's position,
  Done, the colour button and no sideways scroll at 390 px.
- `tests/app/test_callback_filters.py`, `test_callback_viewer.py`: the callbacks' wiring (all in the browser) and the
  badge and bar count against plain pandas. `test_production_controls.py` counts every pane's controls.

## Consequences
- Dash 4's `dcc.RadioItems` fails when an option's label is a component, so the colour choices are buttons with
  `role="radio"` writing a `colour-by` store.
- With Owner or Constellation chosen, a colour can mean a different owner after a filter change (the six are of what
  is shown). Accepted by the owner for now.
- The search is one tap further away (the Find tab).

## Revisit when
- Visitors miss the search or the Colour tab (e.g. reports, or analytics on the tabs once added).
- Operator (company) colouring is wanted: add `operator_group_name` to the globe's data and a sixth choice.
- The six-largest rule confuses people, or a fixed colour per owner is asked for.
- A seventh choice is added (the colour buttons stack; check the phone sheet).

## Related
D-017, D-044, D-045, D-047, D-050, D-052, D-065, D-070; roadmap 3.10, 3.13, 3.17.

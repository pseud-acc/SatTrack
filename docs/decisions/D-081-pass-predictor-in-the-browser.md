# D-081 Pass predictor: worked out in the browser, the visitor's place never leaves it

**Status:** Accepted for what the owner decided on 6 and 7 Dec 2026 (quoted below); the points under "Open for the
owner" are proposed · **Date:** 2026-12-07 · **PRs:** (this PR; Look now follows in D-083)
**Superseded in part by D-150** (2 Jan 2027): the stars, choice 5 below, now count brightness too. A faint satellite loses two or more.
**Component:** the Passes page (`/passes`, `static/passes/`, `app/layouts/layout_passes.py`), the tracker card's
"Passes over me" link, the top bar · **Tier:** full (a new page, a privacy promise that is hard to take back)

## Context
Roadmap 7.1: "observer location (browser geolocation, opt-in), client-side pass prediction". The owner reviewed four
rounds of mock-ups on 6 and 7 Dec 2026 and decided the screens. Their decisions, in their words where quoted:

- Ways in: a new top-bar tab "Passes" beside Tracker, and a "Passes over me" button on the tracker's satellite card,
  whose link carries the satellite and "never the location".
- Location: "Why not have all three options, with a sleek entry point": My location, On the map and Exactly (dials)
  as equals on one screen, under a "Rough guess from your time zone". No typing is required anywhere.
- Privacy: coordinates rounded to 0.01° (about 1 km) before use or storage; the location "never goes to the server,
  never appears in the URL, and is never logged"; kept in localStorage only when "Remember on this device" is ticked.
- Passes: a "combination of A and B": cards that open into a numbers table, with a Cards | Table switch and a CSV.
  Visible means all of: above the user's minimum angle, the Sun at least 6° below the horizon, the satellite in
  sunlight. Stars from the highest angle and duration only.
- The angle filter: "Lowest height" read like altitude, so it is "Only passes that rise higher than", with the
  chips "10° clear horizon", "20° above rooftops", "40° high only" and a drawing. Never "height" or "altitude".
- The tab opened directly: the place first, then "Worth looking up for tonight", derived from data (CelesTrak's
  space stations group, D-043), not a hand-written list; and a link to a browse-first picker.
- Laptop: three panes; nothing may sit on top of a visual.
- Brightness (McCants magnitudes) is a later PR with its own record.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **Predict in the browser (satellite.js in a Web Worker), place kept in the page** | The place never reaches the server, so the privacy promise is true by construction; no server load; reuses the tracker's data file and library | The browser downloads the whole objects file (2.2 MB Brotli) even for one satellite; nothing for search engines to read | Look now (D-083) reads the same worker; magnitudes add one data file; 3.11's WASM engine can replace the propagator |
| Predict on the server (`/api/passes?lat=..&lon=..`) | Small download; cacheable per place | The place is in a request and in logs: breaks the owner's rule; a new unauthenticated endpoint doing SGP4 on a 512 MB dyno | Would need rate limiting; conflicts with the privacy promise |
| A Dash page with callbacks and stores | Looks like the other pages | Every callback input goes to the server: a place in a `dcc.Store` or input would be posted with the next callback | Same conflict |
| A server-written page like `/satellite/<id>` (D-062) | Fast first paint | Nothing on it can be written without the place; fires D-062's "second kind of server-written page" trigger for no gain | – |

## Decision
1. **Where it runs.** `/passes` is a Dash-routed page whose layout is one host element with same-origin addresses in
   `data-config` (`app/core/viewer.py passes_config`). `assets/10_passes.js` loads `static/passes/passes.js`, which
   builds the page. **No Dash callback reads or writes anything on the page.** `static/passes/passes_worker.js`
   fetches `/data/objects.json` (the tracker's file), builds satellite.js records only for the satellites asked
   about, and gets the place in a worker message.
2. **The place.** Rounded to 0.01° by `cleanPlace()` before anything uses it. Held in the page's memory; written to
   `localStorage` (`sattrack.passes.v1`: the place and up to five recent ones) only while Remember is ticked, and
   removed when it is unticked. Never in the address (`history.replaceState` writes `/passes` or `/passes?sat=<id>`
   only), never in a request, never logged. The CSV and the .ics the visitor downloads are files on their device:
   the CSV states the rounded coordinates (a pass table means nothing without them), the .ics names the place at
   most.
3. **Prediction** (`static/passes/passes_core.js`): SGP4 through satellite.js; a coarse scan (20 s for a low orbit,
   longer for slower ones) with rise, set and highest point refined to under half a second; the Sun from
   satellite.js `sunPos`; the shadow from satellite.js `shadowFraction` (less than half the Sun's disc hidden counts
   as lit). The pass is the time above the chosen angle (10°, 20° or 40°). 5 days by default; Tonight / 5 / 10 days.
4. **Visible**: above the angle, the Sun at least 6° below the horizon and the satellite lit, for an unbroken
   stretch of **at least 30 seconds** (proposed, see below). The card shows the visible part; "(shadow)" marks a
   pass that fades in mid-sky, and the time it enters the shadow is recorded.
5. **Stars**: one for any visible pass, plus one each for a highest angle of at least 20°, 40° and 60°, and for at
   least 3 minutes visible. The FAQ states the same rule and a test reads both.
6. **Tonight**: now until the Sun next rises above −6° after the coming dark spell. The list is the visible passes
   of every object with `flag_space_station = 1`; objects flying together (same moment, same path) are listed once
   under the lowest SATCAT number with the others named.
7. **Picker**: the tracker's browsable list (`assets/07_search.js`, D-052), told by two attributes to stay open and
   to announce the pick instead of selecting on the globe.
8. **Words and layout** as the owner decided; 16-point compass abbreviations on cards and full words in sentences.
   Three panes from 1100 px; the sky chart and the map carry no controls.

## Evidence
- Parity (`tests/e2e/test_passes.py`): the page's worker against Python's `sgp4` with geometry, Sun and a cylinder
  shadow written independently (`tests/e2e/_passes_reference.py`): 12 sample satellites, 2 days, London 10°,
  Sydney 20°, Reykjavik 40°. Rise and set within 2 s, highest angle within 0.05°, bearings within 0.5°, the same
  passes visible, visible stretches within 10 s.
- Privacy: a browser test records every request of a whole visit and finds the place in none; unit tests read the
  script for its only `fetch`, `replaceState` and `localStorage` calls.
- Device checklist (D-079's loop) at 360, 390 and 430 px with touch events through the browser's input pipeline, and
  a laptop: no sideways scrolling, 40 px targets, no overlap (`tests/e2e/test_passes_layout.py`).
- On the 5 Dec 2026 catalogue (32,648 objects): the ISS's passes for 5 days appear in about a second on a laptop.

## Consequences
- A visitor without JavaScript, or whose browser has no module workers, gets no predictions.
- The page downloads the full objects file. It is the tracker's, so a visitor coming from the tracker has it cached.
- Times are shown in the device's time zone, and the page says so. A place in another zone (planning a trip) still
  shows device time.
- `assets/07_search.js` now serves two pages; a test checks the tracker's list still selects on the globe.
- CSP: no new directive and no new host. The page adds no inline script (no clientside callback).
- Raised triggers: D-029's "shadow dimming is built" is half-met (a shadow test now exists in the Passes worker, not
  in the viewer's engine); D-079/D-024's "share links gain more fields" is not met (the Passes link is its own
  address and carries only the satellite); D-062's "second server-written page" is avoided on purpose.

## Open for the owner
1. **Faint objects in "Worth looking up for tonight".** CelesTrak's stations group holds 18 objects on 5 Dec 2026:
   the ISS and Tiangong with their modules and docked craft (listed once each by the flying-together rule), and
   three cubesats released from the ISS (DUPLEX, KNACKSAT-2, GXIBA-1) that no one will see by eye. Until magnitudes
   arrive they are listed like the stations. Options: (a) leave it and let the magnitude PR fix it; (b) a rule on
   GCAT's mass from `object_detail` (e.g. at least 1,000 kg), which needs that file or a server-side lookup;
   (c) only objects that share their orbit with another group member.
2. **The 30-second minimum** for a visible pass (a 2-second "visible" pass at dawn was listed without it).
3. **Remember starts unticked** (the mock-ups showed both).
4. **"Next visible from <place>" on the tracker card** is not built: it needs the pass worker on the tracker page.
5. **Place names and big-city chips** wait for D-082's GeoNames decision.

## Revisit when
- Magnitudes are added (the stars and "visible" gain brightness; the tonight list can drop faint objects).
- Visitors ask for times in the place's own time zone (needs time-zone boundaries, a new data source).
- The objects file grows past what a phone parses comfortably: serve a per-satellite element set instead.
- The CSP is enforced (D-041): re-run the Passes tests under the enforced policy.
- Analytics show people opening `/passes` with JavaScript modules unsupported.

## Related
D-009, D-012, D-014, D-024, D-029, D-041, D-043, D-052, D-062, D-079, D-082; roadmap 7.1; memory of the design loop
(D-079).

## Amended 2026-12-07: Which satellites and When in every mode; Back closes a screen; a link to the tracker
The accepted text above stands; these changes follow the owner's first look at the live preview on 7 Dec 2026.

1. **Which satellites, then When.** The owner: "Space stations, tonight ... really isnt intuitive" and "where's the
   option to extend beyond tonight (e.g. next 3 days, or week)?". The side panel now starts with "Which satellites":
   **★ Worth looking up** (with a line saying what it is: the space stations, led by the ISS and Tiangong) | **One
   satellite** (opens the picker); then "When": **Tonight | 3 days | 5 days | 10 days**, in both modes. The
   suggestions open on Tonight and a satellite from the tracker on 5 days, as before. Visible | All passes, under
   Filters, works in both modes too; the suggestions' worker search keeps every pass and takes the span (decision 6:
   "tonight" or the next N days).
2. **The phone's Back button** (owner: "pressing back when on Look now in passes takes you back to the tracker
   rather than the passes list") closes a screen opened on the page (Look now, Replay, the picker, the place) instead
   of leaving it. Each such screen pushes one history entry **at the same address** holding only the screen's name;
   leaving it with the page's own button takes the entry away. Decision 2's promise holds: the address is still only
   `/passes` or `/passes?sat=<id>`, and a satellite picked on the picker reaches the address once the picker's entry
   has gone. The unit test now reads every `pushState`/`replaceState` call in the script.
3. **Show on globe** on every pass opens the tracker with that satellite chosen (`/sat_visualisation#v=1&sat=<id>`).
4. The CSV's notes and file name follow the span and the group ("sattrack-passes-3-days.csv").
5. **"Exactly" is now "Coordinates".** The owner: the tile "should have some reference to latitude/longitude or map
   coordinates", "preference is grided globe visual", "Happy with B", then for the second line "it should have been
   'Coordinates' 'Scroll to set'" (mock-up option E). The third tile reads "Coordinates" / "Scroll to set" with a
   gridded-globe icon; its panel opens with "Map coordinates: how far
   north or south of the equator, and how far east or west of Greenwich.", and the dials are labelled "North – south"
   and "East – west" under Latitude and Longitude. The dials themselves are unchanged.
6. Look now and Replay are offered on visible passes only (D-083's amendment).

Evidence: `tests/e2e/test_passes.py` (`test_the_suggestions_take_every_span_and_all_passes`,
`test_the_phones_back_button_closes_a_screen_on_the_page`, the picker and tonight journeys); the no-dead-controls
tour lists the new controls.

## Amended 2026-12-07 (later): many satellites, and the left panel as settings rows
The accepted text and the first amendment stand; these follow the owner's decisions later the same day.

1. **Which satellites** gains All satellites and Filter, and Choose takes several satellites: D-085 records how
   (a pool of workers, a fast path for visible passes, the tracker's filters). Decision 6's "Tonight" list is now
   "Worth looking up": the space stations group, plus passes of magnitude 4.0 or brighter once the data carries
   brightness estimates (D-084).
2. **The left panel as settings rows.** The owner: the floating pills with small titles "look messy. Need to be a bit
   more structured re. selectors, either make more square, visibly segmented or both", and chose layout B, "Settings
   rows": one bordered panel, a row per choice with a muted key, the current value and a muted second line, a chevron
   on rows that open something. **Satellites** opens its four options in place (radio rows, each with one line saying
   what it is; picking one closes them; Choose and Filter go on to the picker and the Filter screen). **When** is a
   square segmented control like Cards | Table (only Tonight | 3 days above 5,000 satellites, with no dead
   segments). **From** shows the place, its coordinates and "remembered", and opens the place screen; Remember stays
   in the panel under it. **Filters** shows "Visible only / Higher than 10°" and opens the Visible | All passes and
   angle choices, both as segmented controls, with the angle drawing. On a laptop the panel is the left column and
   Filters starts open.
3. Ids kept for the controls (`p-which-*`, `p-span-*`, `p-place-change`, `p-filters-sum`, `p-chip-*`, `p-angle-*`); the
   Satellites row is `p-which-row`.
4. **The address** (amending decision 2's "`/passes` or `/passes?sat=<id>` only"): it now carries the choice by mode
   (D-085's amendment: up to 20 satellites, a filter as the tracker's link parameters, or `?which=all`; owner: "Could
   this lead to ridiculously long links if they selected groups"). It still never carries the place: a unit test reads
   the only function that builds it.
5. **The location screen on a laptop** (owner, 8 Dec 2026: "On laptop, the select location is very narrow" -> "A for
   location screen layout"): from 1024 px it has two columns: the time-zone guess, the three ways (as full-width rows:
   icon, name, second line), the city and recent chips, Remember and the privacy line in a 400 px left column; the
   chosen way's panel on the right (the map by default, about 1.6x the old width at 1366 px and 1.8x at 1440 px; the
   dials; or a My location panel saying what the browser will ask), and the faded preview under it. Phones are
   unchanged.
6. **The left panel is layout A, not B** (owner, 8 Dec 2026, after trying both side by side: "I'm tempted to switch to
   the recommended option A ... Issue with B is that there's a lot of empty space", then "Preference is A for top
   panel" and "Yup - looks good. Layout A"). Item 2 above is replaced: one bordered panel with dividers; Satellites is
   a 2x2 block of square segments, each with a second line (Bright & easy, Every object, "One or more satellites",
   By type, owner…) and a one-line explanation under it; When a square segmented bar; Watching from the place with
   Change and Remember; Filters a row with the summary that opens the Visible | All passes and angle choices. On a
   laptop the left column is 340 px wide (was 300) so "★ Worth looking up" and "London · 51.51° N, 0.13° W" don't wrap.

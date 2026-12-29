# D-059 The home page, the Explore pages, Sources and FAQ

> The home-page part is superseded by [D-103](D-103-front-page-refresh.md) (front-page refresh, 17 Dec 2026).

**Status:** Accepted in two steps (owner). 28 Nov 2026: the top bar, the hero wording and the page structure. 29 Nov
2026: the redesign of the home page, the Explore pages and the FAQ, chosen over four rounds of mockups and a local
preview build; the same day, after the PR was up, the wording of the FAQ answers and the Explore pages ("wording is
fine") and blue for working satellites on these pages; operator names come from the pipeline (D-061). · **Date:** 2026-11-29 · **PRs:** this PR (`feature/home-page`)
**Component:** the top bar (`layout_navbar`), the router and the view route (`run_app.py`), the home page
(`layout_home`), the Explore, Sources and FAQ pages (`layout_pages`), the start-up figures
(`app/core/catalogue_summary.py`, `app/core/explore_data.py`), the drawn views (`app/core/explore_render.py`,
`app/core/explore_faq.py`), `assets/08_explore*.css`, `assets/09_explore.js`, tracker links
(`layout_sat_visualisations.preset_from`) · **Tier:** full for the page structure, the claims and the sources, light
for styling
**Builds on:** D-044 (design tokens, one font), D-047 (constellations and systems), D-053, D-054 (share links), D-056.

## Context
The old home page read as a hobby page and made claims the app couldn't back ("15,000+ satellites", pass prediction,
data export, "open source"). The owner wants a professional front door for two audiences (children and casual
visitors; analysts and journalists in comms, tech and space).

The first build (28 Nov) was a hero, six index tiles, a records strip and ranked tables. On review (29 Nov) the owner
found it "the bare minimum for data communication": the home page read as a list, the Explore pages were bland and
listy, the quick links needed groups, the FAQ was light and used the app's own wording without outside sources, and
launches were missing. Direction: a minimal home page; Explore pages that communicate with visuals, "sleek and
professional"; a fuller FAQ citing reputable sources. Mockups, in order:
https://claude.ai/artifact/A2sQWap72114XGryzuJp2t, https://claude.ai/artifact/WbT3BKi74bz1j7oMTwfezs (28 Nov);
https://claude.ai/artifact/X91tLsR6hPgH953PopE92c (four rounds, 29 Nov);
https://claude.ai/artifact/49L8VQJ1Gbz7oeq8rPcWxR (FAQ topic picker).

## Decisions (the owner's choices)
- **Top bar, option N2** ("less is more ... unambiguous"): Overview, Tracker, an Explore menu, Sources, FAQ.
  Rejected: N1 (six tabs), N3 (a second row of tabs).
- **Hero copy**, settled word by word: "<N> tracked objects in Earth orbit." and "<M> working satellites, alongside
  inactive satellites, rocket bodies and debris. Explore them live on one globe, by owner, mission, constellation and
  orbit." N and M are read from the data. Tone rules: engaging but professional, informative but not overloaded; no
  "right now", "the rest", "dead", "defunct", "who is behind"; "tracked" keeps the claim true; headings professional.
- **Home page, minimal:** the hero, one button ("Open the tracker"), carded quick links in four groups (space
  stations, space telescopes, constellations, navigation systems), then one row into Explore and the sources line.
  Removed: the second button, the six tiles, the records strip and the six-point section.
- **Explore summary:** eight cards, each previewing its view with pictures rather than bars: maps for Countries and
  Launches; a picture, a count and a label for the others (the form of the Missions and Space junk cards, which the
  owner called "perfect"). No horizontal bars and no raw catalogue names on a card.
- **Explore views**, each chosen in the mockup rounds:
  - Countries: a world map shaded by working satellites; an area chart of everything each owner has in orbit, one
    colour per block; counted squares for the breakdown by kind (one square is 100 objects).
  - Launches: a launch-site map; rockets drawn in a line-up, sized by the objects they put in orbit; launch years.
  - Orbits: the regions to scale, with each label in its band's colour; working satellites by altitude.
  - Missions: icon tiles.
  - Constellations: dot rings (one dot is ten satellites), with mission, orbit type and altitude, operator and a
    launch sparkline.
  - Satellite systems: the same concept (one dot per working satellite on the ring of its orbit), grouped by
    purpose, with what each is for, its owner, orbit mix and launch years.
  - Operators: an area chart of operators, the twelve largest, and icon tiles by kind of operator, kept separate
    (not operator and kind in one chart). Names GCAT lists separately are joined in the pipeline (D-061: all OneWeb
    together, SpaceX with its sites); the Chinese names stay separate.
  - Space junk: a breakdown page (the card no longer opens the tracker): icon tiles for inactive satellites, rocket
    bodies and debris; where it is; where the debris came from; space junk by owner country.
  - Plain single-colour horizontal bars are avoided; bars coloured by kind are acceptable.
- **FAQ:** 29 questions in seven topics (the set approved on 29 Nov). The page is the list of topics, each opening
  its questions (option D of four), the same on a laptop and a phone, with an "Open all" control on laptops only.
  Each answer is a plain answer, the figure from SatTrack's own data where there is one, and the published pages
  it rests on. Where SatTrack's rule differs from the published definition the answer says so.
- **Questions on the Explore pages:** up to four from the matching topic under each view, with a link to the full
  FAQ. An answer is written once and shown in both places.
- **Re-entries** (what has come down, from GCAT's `DDate` and `Status`): mocked up and liked; a separate roadmap
  item (7.5b), not in this PR.

## How it is built
- `build_explore()` counts the objects and object_detail records once at start-up, next to `build_summary()`. Every
  object is one of four kinds: working satellite, inactive satellite, rocket body, debris.
- `explore_render.render()` and `explore_faq.with_questions()` draw each view once as an HTML fragment (inline SVG).
  Flask serves them at `/explore/fragment/<view>`; `assets/09_explore.js` fetches the fragment into the page and
  shows a chart's figures on hover or tap. Dash components would have meant building each SVG as a component tree
  and re-sending it through the router on every visit. The fragments are same-origin and server-drawn, every name
  from the data is escaped (tested with a hostile name), and class names carry an `x-` prefix so they cannot meet
  Bootstrap's.
- **Tracker links carry filters** in the query string (`/sat_visualisation?constellation=OneWeb`): `preset_from()`
  accepts only known controls and only values the panel offers, so a mistyped link opens the usual view. This brings
  forward the part of roadmap 3.5 the Explore pages need. A test fails if any link on a view names a value the panel
  does not offer.
- The world outline is `app/core/data/world_110m.json` (world-atlas 2.0.2 `countries-110m`, from Natural Earth,
  public domain).
- If the catalogue is too thin to draw (a cut-down data set) or object_detail is missing, start-up logs it and the
  pages fall back to the plain ranked tables of the first build; the home page then omits its quick links.

## Sources for the answers
Every outside statement was read on its source page on 29 Nov 2026: ESA (Types of orbits; Space Debris FAQ; Space
Environment Statistics of 17 Nov 2026; Europe's Spaceport), NASA (Orbital Debris Program Office FAQ; Earth
Observatory's Catalog of Earth Satellite Orbits; Spot the Station; Space Place on GPS; the 1957-58 chronology),
GPS.gov (Space Segment), the UN Registration Convention (1974), and the app's own publishers (Space-Track, GCAT,
CelesTrak). A test allows links to those hosts only.

## Deviations and things to know
| Item | What was built | Why / what it means |
|---|---|---|
| Operator names | The view shows the pipeline's `operator_group_name` (D-061: GCAT's own organisation codes plus a three-row seed), falling back to `operator_name` in data published before that field | Owner, 29 Nov: the grouping must be present in the pipeline, not kept in the app. The first build's hand-written joining rule is removed. The satellite details card's Operator line and one-line description use the same grouped name, so the card and the Explore pages agree; its Owner lines keep GCAT's own names (owner, 29 Nov). Merge this PR after D-061's field is published, or the view shows GCAT's names unjoined ("SpaceX/Seattle") until it is |
| Working satellites' colour | Blue on these pages; the globe uses red for active | Accepted (owner, 29 Nov): "fit UX to use case - and blue works well here". The four kinds needed four colours that read together |
| New colours | Chart colours are literal values in `assets/08_explore*.css`, mapped from the tokens where one exists | D-044's "tokens only" test covers the panel, home and viewer styles, not these files yet; follow-up |
| Drawing code | `explore_render.py` is ported from the mockup generator, with unused parts removed (output verified identical before and after) | Its figures and links are tested; restyling it to the repo's conventions is follow-up work, not a behaviour change |
| Space junk | Counts inactive satellites with rocket bodies and debris | NASA's definition ("no longer serves a useful purpose"); the first build's tile counted rocket bodies and debris only |
| Satellite system details | Taken from the data: the most common mission of the working satellites, owners, orbit mix | Search & Rescue shows as "Navigation" because its repeaters ride on navigation satellites; a sourced one-line description per system needs a small maintained text (roadmap 3.14b) |
| Debris sources | The catalogue's own names ("CZ-6A", "SL-16") | A fragment is named after its parent; no friendlier name exists in the data |
| Outside figures in the FAQ | ESA's and NASA's totals are quoted with their date | They do not update with the data; see "Revisit when" |
| Search box in the hero; second font; "open source" | Still left out | As on 28 Nov: roadmap 3.9; D-044; roadmap 3.7 |

## Open for the owner
- **Three answers rest partly on SatTrack's own reading** (the wording itself is accepted): the USSR answer (the owner
  on record is the owner at launch; matches the data, not checked against GCAT's documentation); apogee and perigee
  (standard definitions; the cited NASA page does not use the terms); "Sputnik 1 is no longer in orbit" (from its
  absence from the catalogue; GCAT gives 4 January 1958, usable once roadmap 7.5b lands).

## Evidence
`tests/app/test_explore.py`: the figures against plain pandas over the sample; every view served; every link leads
somewhere and every tracker link sets a filter the panel offers; names escaped; the FAQ's topics, numbers, agreed
wording and allowed sources; at most four questions per view; tracker links from the query string; the fall-back on
a thin catalogue. `tests/app/test_pages.py`: the hero, the minimal home page, quick links only for what the data
holds, each page fetching its view. `tests/app/test_catalogue_summary.py`, `tests/app/test_callback_navbar.py`.
`tests/e2e/test_journeys.py`: the menu to every view, the home row and a summary card, a constellation card opening
the tracker filtered, the FAQ's topics and "Open all", no sideways scroll on a phone.
Measured on the full 28 Nov data (32,631 objects): drawing every view takes 1.3 s at start-up; the fragments total
853 KB (the summary, with its two maps, is 261 KB, 83 KB gzipped).

## Consequences
- object_detail is parsed once at start-up for the counts and dropped; without it the views are not drawn.
- The figures change with each data update (on redeploy, until roadmap 4.1's reload).
- The Explore pages and FAQ need JavaScript to appear (as the rest of the app does).
- A browser's page search does not reach a closed FAQ topic; "Open all" is the answer on laptops.

## Revisit when
- ESA or NASA update the quoted totals, or a cited page moves (the answers name the date; a link check is not
  automated).
- Roadmap 7.5b lands (re-entry answers and the Sputnik answer move onto SatTrack's own figures).
- Roadmap 3.14b lands (sourced descriptions per constellation and system).
- Roadmap 3.5 lands (time controls and the remaining filter links); 3.7 (say "open source"); 3.9 (a home search).
- The operator-joining rule misjoins or misses a name, or the pipeline gains a parent-organisation field.

## Related
D-044, D-047, D-053, D-054, D-056; roadmap 3.5, 3.7, 3.9, 3.14b, 5.3, 5.4, 7.5b.

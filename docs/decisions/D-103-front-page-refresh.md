# D-103 The front-page refresh: split hero with the live globe, "Right now" from live data only

**Status:** Superseded in part by [D-129](D-129-front-page-stories-on-the-globe.md) (27 Dec 2026: the hero layout, the
Cesium globe and the choice of satellites) · first: Proposed (design accepted by the owner on the options page, 17 Dec 2026: B · Balanced, layout L1, round 2
with no further notes; the built page awaits the owner's preview) · **Date:** 2026-12-17 · **PRs:** this PR
(`feature/front-page-refresh`)
**Component:** the home page (`app/layouts/layout_home.py`, `app/core/home_now.py`, `static/viewer/home_globe.js`,
`assets/14_home.js`, `assets/06_home.css`) · **Tier:** light (contained: one page, no data or URL changes)
**Supersedes:** the home-page part of D-059 (the Explore pages, Sources and FAQ stay as D-059 says).

## Context
D-059's minimal home page (29 Nov 2026) said what SatTrack holds but not what it does: no events, no globe, no search.
Two of D-059's "Revisit when" triggers have fired: the licence (roadmap 3.7, AGPL-3.0, so "open source" is backed)
and a site-wide search box (look refresh, 12 Dec 2026). Events now exist (Re-entries, D-075/D-077), with Close passes
(D-097, PR #185) and orbit changes to follow. Research for the options page (light, 16 Dec 2026) pointed the same way:
show the product working first, say what the site is within a few seconds, a small set of entry points matching the
menu, and a dated "right now" reason to come back.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| A · Minimal: full-screen globe, one line, search | Cleanest | Says least about Events and the analyst depth | Events hidden behind the menu |
| **B · Balanced, L1 split hero (chosen)** | Globe and words side by side; Events get a dated card each; four doors match the menu | More to keep true as features arrive | Each new Events feature adds one card |
| C · Maximal scroll story | Most engaging | Most upkeep; heaviest on phones | Every chapter needs its own picture and copy |

## Decision
- **Split hero:** the headline "See what's up there, and what it's doing."; one line built from the data (tracked and
  working counts) naming only the Events features the app can show; the top bar's satellite search, always open; "Open
  the tracker" and "See today's events" (the first Events page the app has: Close passes once it exists, else
  Re-entries); quick links only for objects and groups the data holds. On the right, the **live globe**: the tracker's
  Earth and the tracker's worker showing the objects the tracker opens with (its starting filter spec, D-049), where
  they are now, refreshed every 2 s while on screen. It takes no input (the picture ignores pointer events, so a wheel
  or swipe scrolls the page) and carries no controls; the whole globe is a link to the tracker. On phones it sits above
  the headline, at most 300 px tall.
- **The opening move (owner, 18 Dec 2026):** the camera travels in longitude, latitude and distance with its look
  held in its own east-north-up frame, so north is up from the first frame to the last: no roll and no flip. (Blending
  two separately chosen up vectors had flipped the picture on phones, measured as a 45° turn of the up vector in one
  100 ms step; a rigid turn about one axis then needed up to 130° of roll.) It ends with the Earth's disc spanning 60%
  of the frame's shorter half-side, so the whole Earth stays in view, and the slow turn starts with the move and
  builds up as it settles, so there is no stop at the handover.
- **The end view is over land:** of three land-rich regions (Europe and Africa, centred 15°E 20°N; South and East
  Asia, 100°E 25°N; the Americas, 80°W 10°N), the one whose centre is nearest the Sun's longitude at the moment, from
  the browser's clock only, so it is the most sunlit. Their centres are 85°, 95° and 180° apart, so the chosen one is
  at most 90° from noon (the worst case is noon over the mid-Pacific, when the edge of the land is in daylight). No location lookups.
- **Hero text (owner's option 4, 18 Dec 2026):** the lede is one sentence, "**32,648 objects** in Earth orbit,
  **16,615** of them **working satellites**, followed live on one globe.", no wider than the search box (440 px), so
  the text column keeps clear of the Earth (a browser test checks the column against the Earth's projected disc at
  1366 and 1600 px). Under the buttons, quietly: "Free · Open source · Every figure sourced", "Open source" linking
  to the licence on the About page. Under it, "Jump to": a small label over a hairline, then ISS, Hubble, Tiangong
  and Starlink as icon and name, close together (owner's pick Q3 of the quick-link options, 18 Dec 2026, replacing
  the outlined pills, which read as loose buttons belonging to nothing). Each still shows only if the data holds it. All dots one size: 2 px on a laptop, 1.6 px on a phone.
- **Full-bleed hero (owner, 18 Dec 2026):** "text and hero overlayed on the globe ... fully across the screen"; the
  boxed globe beside the text made a hard colour edge between the picture and the page. The globe now fills the hero
  edge to edge behind the text (the rest of the page keeps its 1120 px column). Soft scrims of the page's own colour,
  not edges, keep the text readable (darkest behind the text, clear by 58% across) and fade the picture into the page
  at the bottom. The Earth is placed beside the text on desktop and above it on a phone (`--st-fp-earth-x/-y` in the
  CSS, which the globe reads); the opening views are planned for the part of the frame the text leaves clear. Clicks
  between the text's controls reach the globe, which still opens the tracker.
- **The globe after the owner's preview (17 Dec 2026):**
  - *What it shows:* working satellites in low Earth orbit and the geosynchronous belt only (the data's `orbit_class`
    LEO, GSO, GEO, D-067, through the tracker's orbit filter): "MEO makes it look messy". Every one of them is drawn,
    all alike: 2 px (1.6 px on phones) at 45% opacity. A thinned 2,000-point variant and its `?home=` switch were tried and removed (owner's
    pick B, 18 Dec 2026). No point has an outline or a larger size: a white ring and, later, larger dots for space
    stations and satellite-system members meant nothing a visitor could learn from the page (owner, 18 Dec 2026).
  - *Loading:* the globe fades in when ready, so the text, search and "Right now" come first. Speed-up (owner, 19 Dec
    2026, measured first; 2.11.2): the home page's response carries `Link: rel=modulepreload` hints for the globe's
    modules and Cesium's `index.js` (on `/` only; not the objects dataset, which measured slower on return visits),
    the globe starts as soon as the router draws its host (the old wait for `load` and an idle moment showed the
    headline no sooner), points are made only for the satellites it shows (about half the dataset), and the fade is
    0.3 s (was 0.6 s).
    All at once, sooner (owner, 20 Dec 2026: the staggered "Earth first, dots later" previews "look like a poorly
    performing app"; 2.11.3): the globe draws from its own dataset, `/data/home_globe.json?v=<version>`
    (`app/core/home_globe_data.py`, contract `app/contracts/home_globe.schema.json`): built by the app from the objects
    dataset of the same run (no pipeline change), only the satellites the globe shows (the server's filter spec), one
    array per field under the objects dataset's own names, the catalogue number and the SGP4 elements only (~1.7 MB of
    JSON against 32.9 MB). Its URL carries the content's version, so it is served `immutable` and a return visit reads
    the browser's copy; any other `?v=` is revalidated. A small worker (`static/viewer/home_worker.js`) propagates it
    with satellite.js as the tracker's worker does (parity test against sgp4). The page fetches it as the host is
    drawn, taking the response's `rel=preload as=fetch` (one download), and hands the bytes to the worker. The same
    response hints the worker's own file and the satellite.js modules it imports (read from the vendored files), the
    city lights and the Earth's first imagery, so they are in the HTTP cache when the worker and Cesium ask; the worker
    is let start before Cesium's long start-up task, which would otherwise hold it ~1.9 s on a slowed phone. The city
    lights ship at 2048 x 1024 (`vendor/night_lights.py --home`), no resampling in the browser. One reveal: after the
    dots, the sky, the city lights and the Earth's first tiles (at most 4 s for the lights, 3 s for the tiles), with two
    quiet frames before the opening move.
  - *Opening:* from the first frame, one slow 10 s move (eased in and out) from a near view (the camera 35,000 km from
    the Earth's centre, the Earth a quarter of the frame, an 80° lens) to the sunlit side, then the slow turn. The Sun
    and the Moon are shown by where the camera looks, not by pulling far back: the first look frames the Earth and the
    Sun against the Milky Way; when the Moon can't share that frame the look passes to the Earth and the Moon during the
    move. When the Moon is too far round from the Sun to fit the clear part of the frame, it is left out. With reduced motion
    the globe stays on the first view, still.
  - *City lights:* the lights picture is resampled in the browser to 2048 x 1024 (a power of two) before it reaches
    Cesium, because Cesium mipmaps only power-of-two imagery; drawn unmipmapped, the 2700 x 1350 picture's tiny bright
    points sparkled as the globe moved. The tracker's copy has the same cause when its globe moves (not changed here).
  - *No visible caption* under the globe; the region keeps its accessible label.
- **"Explore by kind" tiles** (in place of a "Browse all satellites" link the owner rejected): a picture tile per
  group the data holds, each opening the tracker on an existing filter link (`preset_from`): Space stations
  (`?stations=1`, CelesTrak's list), the largest CelesTrak constellation (`?constellation=`, today Starlink), and four
  purpose tiles over GCAT mission categories (`?purpose=`, the roadmap 3.20 purpose groups): Navigation (Navigation),
  Weather (Meteorology (imaging), Meteorology (radio occultation)), Earth imaging (Imaging (optical), Imaging
  (radar)), Science (Scientific studies, Earth observing science, Astronomy). The tile names are plain words for
  casual visitors; which GCAT categories each gathers is written in `app/core/home_now.py`. A tile shows only when the
  data has working satellites in its group and the tracker offers its filter value. Drawn icons, no charts.
- **"See today's events"** is a plain link (a full page load), like "Open the tracker".
- **"Right now":** one card per Events feature whose data AND page the app has, never a sample or made-up figure and
  never a link to a page that doesn't exist (no-dead-controls rule). Re-entries: the objects forecast to come down soon
  (Space-Track TIP) when there are any, else the last 12 months' count (GCAT). Close passes: drawn only when the
  `close_passes` dataset is published AND its page is drawn (`explore_html["close-passes"]`, PR #185): the passes
  still to come in the screened window, split by pair type as the Close passes page splits them, with the NASA error
  bar and "a screening, not a collision prediction" in its Source and method. Orbit changes: a card the same way once
  its dataset and page exist. The cards share rows (CSS subgrid) so their links and "Source and method" lines align.
- **Four ways in** (Tracker, Events, Explore, Tools › Passes), the two audience bands, and the credits with the
  conjunction caution.
- Colours from the tokens only; the pair-type key uses `--st-payload`, `--st-rocket`, `--st-debris` (violet once
  D-100 merges).

## Evidence
Local preview on the close-pass preview data, headless Chromium on the laptop's graphics card (17 Dec 2026): the globe
placed 16,583 of 16,615 working satellites at 1366, 390 and 360 px, with drawn frames and a lit Earth in the
screenshot; no sideways scrolling; no browser errors. Tests: `tests/app/test_home.py` (figures against plain pandas
and the forecasts' own fixtures; the Close passes card from a contract-shaped document), `tests/e2e/test_home.py`
(globe draws the sample's active payloads, wheel scrolls the page, click opens the tracker, hero search, every control
leads somewhere, three widths). After the owner's preview: headless screenshots at 0, 1, 2, 3, 6, 10 and 14 s at 1366,
390 and 360 px for the variants then on trial (camera already moving at 0 s: 34.9 then 34.5, 33.6, 32.5, 28.5 thousand km; the Sun
in frame at 0 to 2 s, the Moon at 6 s on 17 Dec; turning by 10 s; lights resampled; no errors, no sideways
scrolling); the chosen variant draws 16,375 points. `tests/e2e/test_production_controls.py` clicks every tile and "See
today's events" in the production configuration.

## Consequences
- Every home visit loads Cesium and the objects dataset (the tracker's own files, cached by the browser for the
  tracker). Leaving the page stops the worker and destroys the globe.
- The home page's figures depend on the date: the forecast count is drawn per request, as before.
- Browser tests that leave the home page wait for its globe to settle first, so its requests are never aborted.
- The quick-link cards fragment (`/explore/fragment/quick`, D-059) and its CSS are removed (no dead code).
- The opening can't always show the Moon: with the views fitted to the part of the frame the text leaves clear, the
  Moon is shown only when it is near enough to the Sun in the sky to fit beside the Earth (on 18 Dec it is left out;
  on 17 Dec, with the boxed globe, it was shown).

## Revisit when
- PR #185 merges: switch the globe's Moon, rim and city lights to its shared `globe_look.js` (keeping the 2048 x 1024
  resample, and offering it to `globe_look.js` so the tracker and Close passes stop flickering too); check the Close
  passes card on real data.
- Orbit changes ship: add its card and name it in the lede and the Events door.
- The home page's load time or the 512 MB dyno's memory moves noticeably after merge (measure before acting).

## Related
D-059 (the page it replaces), D-049 (the tracker's starting filters), D-075/D-077 (Re-entries), D-097 (Close passes),
D-100 (debris colour), D-090 (the globe's look).

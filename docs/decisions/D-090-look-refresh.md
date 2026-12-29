# D-090 The look refresh: theme B, IBM Plex Sans, and the NASA sky and city lights as committed pictures

**Status:** Proposed (the owner's choices, 13 Dec 2026; to be accepted with the pull request) · **Date:** 2026-12-13
· **PRs:** the look refresh (`feature/look-refresh`)
**Component:** `assets/03_tokens.css`, `assets/02_ibm-plex-sans.css`, `assets/fonts/`, `static/sky/`, `static/lights/`,
`static/viewer/viewer.js`, `vendor/sky_faces.py`, `vendor/night_lights.py`
· **Tier:** light (a look; reversible in one PR)
**Supersedes in part:** D-044 (colours and font); D-079 in part (the map tools' row floats on the map). D-050 unchanged.

## Context
The look refresh was built behind a design preview (`SATTRACK_DESIGN_PREVIEW=1`): a Preview control in the top bar
and address switches for theme, font, sky, city lights, Moon, rim, menu and the colour of inactive objects. The owner
compared them on the real app and on standalone options pages (rounds 1 to 10, 11 to 13 Dec 2026).

Owner, 13 Dec 2026: "Regarding preview - this switch was for testing out options; this PR is for deployment not
shipping a beta toggle. Also, I was happy with the B-theme (slate + blue) and IBM plex Sans"; "Sky and city lights
are approved - i was happy with the look"; city lights "On by default, no switch".

## Options
| Option | For | Against |
|---|---|---|
| **One look, the preview removed** (chosen) | What the owner approved is what everyone sees; no dead switches; less code | A later change of look is a pull request |
| Keep the Preview control as a visitor setting | Visitors could pick | A beta toggle in production (owner: no); every option must be kept working and tested |
| Theme B with the font from Google Fonts | No font files in the repo | A third-party host on every page, against D-044 and the Content-Security-Policy |
| Fetch the sky and lights at build | Nothing large in git | A build dependency on NASA's servers for files that never change |

## Decision
- Tokens: theme B (`--st-bg #05070c`, `--st-panel #161d2b`, `--st-accent #2563eb`, `--st-accent-hi #7ab0ff`, white on
  the accent at 5.2:1). The accent is a fill and an outline colour only (3.3:1 on the panel, WCAG 1.4.11); text in
  its hue uses `--st-accent-hi`. `tests/app/test_design_tokens.py` checks both.
- Font: IBM Plex Sans, variable weights, Latin and Latin Extended, from npm `@fontsource-variable/ibm-plex-sans`
  5.3.1 (npm shasum `1328650b1f5d6aa89ffc21dfeed2dbceae832a2f` checked on download), SIL OFL 1.1
  (`vendor/shell/LICENSE-ibm-plex-sans.txt`), pinned by SHA-256.
- Globe: the night side at 0.9 of Cesium's night shading; the NASA sky (`static/sky/nasa-2k`, `nasa-1k` under 768 px);
  city lights on the night side; the Moon three times its size, with a line saying so; the soft rim (a post-process
  glow) instead of Cesium's atmosphere shell.
- Sources: NASA/Goddard Space Flight Center Scientific Visualization Studio, Deep Star Maps 2020
  (https://svs.gsfc.nasa.gov/4851); NASA Earth Observatory, Black Marble 2016 (image record 144898,
  `BlackMarble_2016_3km.jpg`, sha256 in `vendor/night_lights.py`). `static/sky/moon.jpg` is CesiumJS's `moonSmall.jpg`
  (Apache-2.0).

## Consequences
- About 4.2 MB more in the slug (pictures that do not compress further).
- The pictures (sky, city lights, Moon) are fetched only after the first positions are drawn, so they stay outside
  D-042's start-up budget (5 MB before the first positions; `tests/e2e/test_viewer.py`): with them fetched at start
  the first visit measured 5.88 MB.
- The map tools (D-079) stay at the end of the view tabs' row, but that row is now one small panel floating in the
  globe's top right corner, on the map rather than above it; the time bar floats too, centred along the bottom, with
  the canvas running under both. The tests check they keep clear of the key, the rail and each other instead.
- The inactive-colour trial (sky blue) is not adopted; D-050's grey stands until a record supersedes it.

## Note, 15 Dec 2026: software drawing draws fewer pixels and no Sun bloom
**Owner, 15 Dec 2026:** "yes build it, detect WARP too - and show before/after screenshots".

**Why.** With no graphics card, Chrome draws WebGL on the processor (SwiftShader; Windows has WARP, Linux Mesa's
llvmpipe), and that drawing competes with the satellite worker for the same cores. GitHub's runners have no GPU. The
look refresh's edge-to-edge canvas is 1366 x 852 at the tests' 1366 x 900 window against main's 1000 x 630, 1.85 times
the pixels. That accounts for the start-up regression on pull request #164 (`test_startup_against_baseline`: "Records
built + first samples", "First positions"). The full-catalogue frame budget (D-027, 5 ms) also failed on slower
runners. Software drawing cost per frame, measured switch by switch: rim glow +17 ms, Sun bloom +17 ms (+35 together),
sky +6, city lights +3.5, lighting +2, Moon about 0.

**Decision.** Only when the unmasked WebGL renderer string (`WEBGL_debug_renderer_info`, else `RENDERER`) names a
software renderer (`softwareRenderer` in `static/viewer/viewer.js`: SwiftShader, "Microsoft Basic Render Driver" or
WARP, llvmpipe, softpipe):
1. the Cesium widget's `resolutionScale` is 0.74, so 0.55 of the pixels are drawn. That is main's pixel count on the
   new canvas: sqrt(1000 x 630 / (1366 x 852)) = 0.736. It is a fixed number rather than worked out from the window,
   so every window size is scaled the same way and nothing is recomputed on a resize.
2. `scene.sunBloom` is off.

Any other string, or none (a masked renderer), counts as a graphics card. Visitors with a GPU keep the look exactly as
before: neither setting is touched. The other parts of the look (rim, sky, lights, lighting, Moon) stay on everywhere.

**Rejected.** Turning the rim off as well (another 17 ms in software, but it is the look the owner chose and it costs
little on a GPU); a smaller canvas for everyone (it would change the look on a GPU); a lower budget or looser start-up
thresholds (the tests stay as strict).

**Evidence.** `tests/e2e/test_viewer.py`: `test_software_renderers_are_recognised` (SwiftShader, WARP, llvmpipe and
softpipe strings against ANGLE on Intel, NVIDIA, AMD and Apple, phone GPUs and a masked string),
`test_software_drawing_draws_fewer_pixels_and_no_sun_bloom` (CI's SwiftShader: 0.74, no bloom, a 1010 x 630 canvas) and
`test_a_graphics_card_keeps_the_full_look` (an NVIDIA string: scale 1, bloom on, the whole canvas). The timings
(throttled, main against the look refresh against this change) and the before/after screenshots are in the pull
request.

## Revisit when
- GitHub's runners get a GPU, or the share of visitors drawing in software is known and large enough to tune for.
- The slug nears Heroku's limit.
- A light theme or a high-contrast theme is wanted.
- NASA publishes a newer star map or night-lights map.

## Evidence
Owner's messages of 13 Dec 2026 (above); the options pages of rounds 6 to 10; `tests/app/test_design_tokens.py`;
the headless checks at 1366 x 768 and 390 x 844 in the pull request.

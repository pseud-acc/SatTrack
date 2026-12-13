# D-080 The Plotly 2D view and the viewer's off switch are removed; without WebGL the viewer's area says so (amends D-052, D-041; answers D-079 open point 3 provisionally)

**Status:** Accepted for the removal (owner, 6 Dec 2026: "Yes - remove the old 2d view code"); what a device without
WebGL sees is **proposed**, open for the owner · **Date:** 2026-12-06 · **PRs:** this PR (`chore/remove-plotly-2d`)
**Component:** the tracker page (`app/layouts/components/visualization_area.py`, `visualizations/viz_globe.py`,
`app/core/viewer.py`, `static/viewer/viewer.js`) · **Tier:** light (contained; the code is in git history)

## Context
Roadmap 3.6 retires the Plotly views. Plotly 3D went in PR #85 (D-052). PR #131 (D-079) replaced the Plotly "2D View"
tab with the Cesium Flat map tab, but only with the viewer on: with `SATTRACK_CESIUM_VIEWER=0`, or without verified
vendor files, the tracker still showed `[2D View, List]` and registered the Plotly 2D callbacks, its 3 s timer and the
server-side positions behind it. D-052 kept the variable "as an off switch until 3.6 removes it". D-041 sent the
security headers only with the viewer on. D-079 left open "a fallback map for devices that can't run the globe".

Production has run with the viewer on since D-052, so the fallback was reachable only by switching the globe off on
purpose or by a broken vendor build, which the Heroku-identical CI build check (`app / Heroku build`) catches before
deploy.

## Options
What the tracker shows when the map can't be shown:

| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A message in the viewer's area, pointing to the List tab** (chosen, proposed) | No second renderer; the area is never blank; the list and filters work as usual; costs nothing on devices with WebGL | No map at all on those devices | Nothing to keep in step with the viewer's features |
| Keep the Plotly 2D map as the fallback | A map for devices without WebGL | Owner asked for the code to go; a second renderer, position path and dependency surface (D-021); it drew payloads only and one ground track, so most controls did nothing on it (#83) | Every viewer feature would need a 2D twin or a dead control |
| A static picture (e.g. a server-drawn PNG of positions) | Some map without WebGL | New server work and a new image path; still no interaction, so most controls would be dead | – |
| Open on the List tab when WebGL is missing | One less click | The tab changes under the visitor; needs a server round trip or a clientside tab switch | Can be added on top of the message later |

When the vendor files are missing or don't verify:

| Option | For | Against |
|---|---|---|
| **Same tabs; the globe's pane says the map is unavailable; the list works** (chosen) | The rest of the site stays up; one page layout whatever happens | Colour tab and map tabs present but with nothing to colour (only in a broken build) |
| Refuse to start | Loud | Takes the home page, Explore and the satellite pages down over a map file; CI's build check already catches it before deploy |
| Hide the map tabs and open on the list | No map tabs that show only a message | Two layouts to test again, the thing this removal gets rid of |

Security headers: **on every response** (chosen; production unchanged, as the viewer has been on there since D-052),
rather than only when the vendor files verified.

## Decision
1. **Removed:** the Plotly 2D tab and body (`viz_2d.py`), its callbacks (`callback_2d_viz.py`, `callback_tabs.py`),
   the 3 s `dcc.Interval`, the figure helpers (`helper__plot_display.py`), the Plotly colour module and token reader
   (`app/styles/`), the server-side 2D positions (`filter_satellite_data`, `generate_orbital_path`) and the app CSV's
   propagators built at start-up for them, and their tests. `compute_satloc` stays: the list uses it.
2. **The viewer is always on.** `SATTRACK_CESIUM_VIEWER` and `flag_on()` are gone. The tabs are always Globe | Flat map
   | List, opening on the globe; the bridge and mode callbacks are always registered; the type switches, the Colour tab
   and the phones' colour button are always shown; the match count always reads "N of M objects".
3. **No WebGL (proposed, for the owner):** `viewer.js` checks for WebGL before the worker downloads the data or Cesium
   starts. Without it, or when the map fails to load before it is ready, the loading box in `div#globe` becomes a
   message (`role="alert"`): "This browser can't draw the map: it needs WebGL, which is switched off or not supported
   on this device. The List tab shows the same objects, and the filters work as usual." (or, for another failure, "The
   map could not load. Reloading the page may help; the List tab shows the same objects."). No map tools are added, so
   none does nothing. Before this, a failure before the globe was up left the loading bar pulsing for ever: the
   status line that `fail()` wrote to did not exist yet. `#globe` is now sized in the page's stylesheet
   (`assets/04_shell.css`), so the message has its area before `viewer.css` loads.
4. **Vendor files missing or not verified:** the log says why, `viewer-config` is `None`, the bridge loads nothing, and
   the globe's pane is rendered with "The map isn't available right now. The List tab shows the same objects, and the
   filters work as usual."
5. **Security headers** (report-only CSP and HSTS) on every response. The policy itself is unchanged and still
   report-only; enforcing it, and dropping the now-unused USGS tile host, is a separate decision (roadmap 3.6, D-041).
6. **`plotly` stays a dependency.** No app code imports it any more, but Dash itself requires it and the tests use its
   JSON encoder; the direct pin keeps its major upgrade a planned one (CLAUDE.md).

## Evidence
- `tests/app` (sample data, with a stand-in vendor folder so the session runs as production does): 641 passed,
  1 skipped. New or changed: the tracker has the viewer and no Plotly view, the count is of every type, the app
  without vendor files shows the unavailable message with the same tabs and headers, the view-tab mode callback.
- `tests/e2e` (real Cesium, headless Chromium): `test_journeys.py` 26 passed, including
  `test_without_webgl_the_viewer_area_says_so_and_the_list_works` (canvases refuse WebGL: the message shows, at full
  height, no map tools, the List tab fills); `test_viewer.py` 14 passed, 1 skipped (the baseline comparison, CI only),
  with no CSP report at all now that Plotly's `blob:` workers are gone; `test_production_controls.py` and
  `test_panel_tabs.py` 35 passed; `test_selection.py` 37 passed.
- Not measured: how many visitors lack WebGL (Google Analytics could say).

## Consequences
- A device without WebGL has no map, only the list (it had the Plotly 2D map with the viewer off before D-052, and
  nothing that worked after it).
- One tracker layout, tested in the production configuration by both test layers.
- The Heroku config var `SATTRACK_CESIUM_VIEWER`, if still set, now does nothing and can be unset.

## Revisit when
- Visitors report a tracker with no map, or analytics show a meaningful share of browsers without WebGL: consider a
  fallback picture or opening on the list.
- ~~The CSP is enforced (D-041): drop `basemap.nationalmap.gov` from `SHELL_THIRD_PARTIES` then.~~ Done in roadmap 3.6 (13 Dec 2026).

## Related
D-021, D-041, D-052, D-079; roadmap 3.6.

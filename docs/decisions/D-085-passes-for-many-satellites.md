# D-085 Passes for many satellites: a pool of workers, a fast path for visible passes, the tracker's filters

**Status:** Accepted for what the owner decided on 7 Dec 2026 (quoted below); the choices under "Open for the owner"
are proposed · **Date:** 2026-12-07 · **PRs:** (this PR, stacked on D-083's)
**Component:** `static/passes/passes.js` (selection, the pool, the long lists, the Filter screen),
`static/passes/passes_worker.js` (`select`, `scan`, `pass`), `static/passes/passes_core.js` (`findVisiblePasses()`,
`apparentMagnitude()`), `app/core/viewer.py` (`passes_filters`) · **Tier:** full (a new way of computing in the
browser, and a cost every visitor's device pays)

## Context
D-081 predicts the passes of one satellite, or of the space stations. The owner (7 Dec 2026): "As a user, my expected
functionality is: 1. Default: all passes tonight - any satellite 2. Selection options: any satellite passes in next X
days/tonight; specific satellite passes in next X days/tonight; filtered satellites in next X days/tonights 3.
Suggested option: Worth looking up for tonight/next X days. So it should be easy to select: Date range, Specific
satellites, Selection of satellites based on a filter. Also, should enable user to click through a satellite onto
tracker". After the cost was measured: "1. GCAT size estimate [for brightness] 2. Cap at tonight and 3 days [for all
satellites] 3. Worth looking up - with explanation. Option for all satellites in easy reach." and "Yes - implement
[the speed work]". Later the same day: the Filter choice "must offer EVERY filter the tracker has, with the same
labels, options and matching rules"; brightness: "Worth looking up = passes whose estimated peak apparent magnitude
is 4.0 or brighter (one named constant), plus the space-stations group always", stations ranked first, "Rank only,
for now".

The measured cost before this work: the app's engine (`findPasses`) took about 4.6 ms per object for tonight from
London on the owner's laptop (12.7 ms in headless Chromium on 26 Nov data), so the whole catalogue (32,675 objects)
was about 150 s on one thread; phones are 3 to 5 times slower.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **Pool of Web Workers + a fast path that skips times when no pass can be visible + progressive results** | Stays in the browser (D-081's privacy promise); uses the cores a device has; exact for the passes it lists | More code in the page; the device's battery pays | Brightness (D-084) ranks the same results; a WASM SGP4 (roadmap 3.11) would speed every worker |
| A server endpoint for "all satellites tonight at this place" | Fast, cacheable | The place in a request: breaks D-081's rule | – |
| Precomputed passes per city on the server | No device cost | Still the place (or a city) in a request; a huge table | – |
| One worker, no fast path | Simplest | About 150 s on a laptop, minutes on a phone | – |
| Approximate screening (a coarse grid, then refine) | Simple | Can miss real passes: the owner's brief asked for bounds "derived from geometry, don't approximate away real passes" | – |

## Decision
1. **Which satellites** (the Satellites row): ★ Worth looking up (default), All satellites, Choose (one, or several
   added from the tracker's browsable list) and Filter. A single satellite keeps D-081's page and address
   (`/passes?sat=<id>`); several, all or a filter use `/passes`. Every pass links to the tracker.
2. **Selection on the worker that holds the data** (`select`): the chosen objects, minus those whose orbit can never
   bring them above the angle from the observer's latitude (inclination plus the widest reach from the apogee, a
   degree to spare). The tracker's filters are applied by the tracker's own browser implementation of the filter spec
   (`static/viewer/filter_spec.js`, rules from `filter_spec.browser_rules()`), with a spec the page builds exactly as
   `helper__app_data.sidebar_filter_spec` does from the same panel values; choices, labels, options and defaults come
   from the server (`passes_filters`: the tracker panel's definitions and its dropdown options).
3. **A pool of workers**: the first worker plus helpers started without the dataset, one per spare core
   (`navigator.hardwareConcurrency - 1`, at most 6). The selection goes out in chunks of 48 objects; each worker holds
   up to 3 chunks so it never waits for the page; a helper that fails gives its chunks back. A change of satellite,
   place, span or angle starts a new search and drops whatever arrives for the old one.
4. **Up to 100 satellites**, every pass is worked out (visible or not) for any span. **Above 100**, only visible passes,
   through `findVisiblePasses()`. **Above 5,000** the span is Tonight or 3 days (the owner's cap); the When control
   offers only those, with a plain line saying why.
5. **The fast path** (`findVisiblePasses`) gives exactly `findPasses(...).passes.filter(p => p.visible)` with less work:
   (a) it scans only while a visible pass is possible: the Sun at least 6 degrees below the horizon, and above the
   angle at which every point the orbit can reach above the minimum angle is in the Earth's shadow (a cylinder
   narrower than the Earth, so it errs towards "maybe lit"; the Sun's angle tabulated each minute with half a degree to
   spare); (b) while the satellite is far from the observer's sky it jumps ahead by the time it needs to get back at
   its fastest angular rate (at perigee, plus 10%, plus the Earth's turning), in whole scan steps, so it samples the
   instants `findPasses` samples and every rise and set comes out the same; (c) a pass with no lit-and-dark moment on
   a 10-second grid isn't described (a visible pass lasts at least 30 s); (d) the long lists keep no path per pass: a
   pass's sky chart is worked out again when it is shown.
6. **Cheaper sums for every search**: SGP4 is called with the minutes since epoch from one Julian date (as
   satellite.js `propagate()` does), the observer's frame is worked out once, the Sun once per instant; a pass's
   visible stretch is found on a 10-second grid and refined to under half a second.
7. **Long lists**: 50 passes at a time with "Show more", the table the same, the CSV with everything; a Soonest |
   Best order (Best: the stations, then the brightest when the data has estimates, then the most stars, then the
   soonest); the list grows as passes arrive, redrawn so the page spends at most a tenth of its time on it.
   Objects flying together are merged only when their visible stretches start and end together.
8. **Brightness** (D-084's estimate, `estimated_standard_magnitude`): the apparent magnitude at the highest visible
   point, `m = m_std + 5 log10(range / 1000 km) - 2.5 log10(sin b + (pi - b) cos b)` (b the phase angle, at most 175
   degrees). Worth looking up = the space stations always, plus passes at `WORTH_LOOKING_UP_MAGNITUDE` (4.0) or
   brighter; only objects that could reach it from their perigee are searched. Used to choose and order, never shown.
   Without the field (today's schema-4 data) Worth looking up is the stations, as before.

## Evidence
- Exactness: `tests/e2e/test_passes_many.py` runs both paths on every sample object (London 3 days 10 degrees,
  Sydney tonight 20, Reykjavik 3 days 40): the same visible passes (rise, set, the visible stretch and its reasons,
  stars, shadow), with under half the SGP4 calls; a helper worker's `scan` against the independent Python predictor
  (12 satellites, 2 days); D-081's parity tests still pass with the cheaper sums.
- On the full catalogue (26 Nov 2026 data: 32,675 objects, of which 32,483 can rise above 10 degrees from London),
  all satellites from London on the evening of 7 Dec 2026, in headless Chromium against the local preview:

  | | Tonight | 3 days |
  |---|---|---|
  | Laptop (12 cores, pool of 6) | 3.4 s, 19,571 passes, 60 MB | 19.1 s, 115,613 passes, 157 MB |
  | Phone proxy (4 cores, pool of 3, CPU throttled 4x) | 6.6 s, 57 MB | 44.3 s, 148 MB |

  The first passes appear within 1.3 s in every case. Single-threaded, the fast path took 1.3 ms an object tonight
  and 2.7 ms for 3 days (the plain path 12.7 ms tonight). Runs made while other test suites shared the laptop's
  processor took up to 8 times longer. Chromium's CPU throttling slows the page's own thread 4.4x but a worker only
  1.9x (measured with a fixed loop), so the phone row understates a real phone's workers: a phone with 8 cores has
  more workers, one with slower cores takes longer.
- The brightness formula against the same formula in Python (sgp4, Meeus's Sun) within 0.05 magnitudes.
- The Filter screen's spec equals `sidebar_filter_spec` for eight panel settings, and selects exactly the objects the
  tracker's rules keep, worked out independently from the data.

## Consequences
- A long search keeps a device's cores busy for seconds to minutes; it stops as soon as the visitor changes anything,
  and leaves the page.
- 3 days of all satellites lists over 100,000 passes; the page holds them (about 150 MB of page memory measured on a
  laptop). Tonight is about 20,000 (about 50 MB).
- The Filter screen depends on the tracker's definitions: a new tracker filter needs adding to `passes_filters` and the
  screen; the parity test catches a spec that drifts.
- The stations' brightness estimate is far too faint (GCAT records one module), so they are ranked first by rule.

## Open for the owner
1. Whether "Choose" with several satellites should put them in the address (`/passes?sat=1,2`): today only one does.
2. 100 satellites as the line above which only visible passes are listed, and 5,000 for the span cap.
3. Whether "All passes" (not visible) should be offered for long lists at all (today a plain line says why not).
4. Best order without brightness: stars then time.

## Revisit when
- Real phones are slow on 3 days of all satellites: lower the cap, or offer "tonight" only for all satellites.
- D-084's data lands: check Worth looking up's size with real estimates, and the FAQ's brightness answer.
- The objects file grows past 50,000: chunks, pool size and memory again.
- A WASM SGP4 (roadmap 3.11) arrives.

## Related
D-081, D-083, D-084, D-030 to D-034 (the filter spec), D-047, D-052; roadmap 7.1.

## Amended 2026-12-07: the owner's answers to the open points
1. **Links by mode.** The owner: "Could this lead to ridiculously long links if they selected groups - e.g. starlink
   constellation". A link carries the choice by mode, never a long list: hand-picked satellites as
   `?sat=<id>,<id>,...` up to 20 (`MAX_LINK_IDS`; more is `?which=chosen`, which opens the list to choose again); a
   filter as the tracker's own link parameters (`?which=filter&constellation=Starlink&status=All&types=all`, read
   back as `preset_from` reads tracker links: only known parameters and offered values, `HEO` read as `VHEO`), plus
   Passes-only `stations=1`, `from`/`to` and `systemprimary=1`, which the tracker ignores; All satellites as
   `?which=all`; Worth looking up as plain `/passes`. The page rewrites the address to the link it understood. The
   place is never in it (D-081).
2. **Visible or all passes, by audience** (kids and casual visitors want what they can see; radio listeners and
   analysts want every pass): Worth looking up and All satellites list visible passes only, with a plain line saying
   so; Choose and Filter work out every pass, visible or not, up to the 5,000-satellite cap. This replaces decision
   4's "above 100 satellites, only visible passes".
3. **Order:** Best (stations first, then brightest, then stars, then soonest) is the default for Worth looking up and
   All satellites; Choose and Filter start on Soonest. The switch stays.
4. **The Filter starts from the space stations** (owner: "i liked the space station option; i assume defaults for
   someone looking for satellites are slightly different to the generic tracker"), with every tracker filter wide
   open, and quick picks above the full filters in the card-button style: the space stations group
   (`flag_space_station`), and the 4 largest constellations (`satellite_constellation_name`) and the 4 largest
   satellite systems (`primary_satellite_system_name`, "Only satellites built for the system"), counted from the
   data each time it loads; no hand-written list. A constellation or system pick is the tracker's starting filters
   with that group, as a tracker link to it opens. Reset goes back to the space stations.
5. Kept as built (owner ticked): the cap at 5,000; 50 at a time; Replay plays at once at x10; Filters folded on a
   phone and open on a laptop; the FAQ is updated in the brightness data PR.
6. **Choose and Filter start on Visible** (owner, 7 Dec 2026: "should start on visible, but have an option for all
   passes as well"): every pass is still worked out, and "All passes" is one tap away; any new choice of satellites
   starts on Visible again. Worth looking up and All satellites stay visible-only.
7. **No Best order without brightness** (owner, 8 Dec 2026: "Yes" to "fall back to soonest until the brightness data
   is in, so the hours-long high-orbit passes don't top the list"): while the data has no
   `estimated_standard_magnitude`, every list is soonest first and the Soonest | Best switch isn't shown (no dead
   control). Once it has, Best (stations first, then brightest) is offered and is the default for Worth looking up and
   All satellites, as decided.

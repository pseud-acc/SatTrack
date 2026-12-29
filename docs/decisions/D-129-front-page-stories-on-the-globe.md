# D-129 The front page: the live globe tells the stories

**Status:** Accepted (owner, 27 Dec 2026) · **Date:** 2026-12-27 · **PRs:** this PR (feature/home-globe-stories)
**Component:** the front page (`app/layouts/layout_home.py`, `app/core/home_stories.py`, `static/viewer/story_globe.js`,
`static/viewer/home_stories.js`, `static/viewer/home_worker.js`), its dataset (`app/core/home_globe_data.py`), the
`launches_upcoming` export · **Tier:** light (contained)
**Replaces:** D-103's hero layout, its Cesium globe and its choice of satellites; the story cards of D-121. D-103's own
dataset on a versioned URL, and its opening past the Milky Way, Sun and Moon, stand.

## Context
The front page had a live globe that answered nothing and, under it, three cards with figures. The owner found every
rework of the cards "reads too much like a list". See [`DESIGN_METHOD.md`](../DESIGN_METHOD.md) for how the design was found.

## Decision
1. **The globe is the page.** It turns to one of eight stories at a time, in four sections: Right now (In orbit now,
   Fleets), Coming up (Next launch, Closest pass, Coming down), Near you (Over you, On the radio), So far (Since 1957). Each has a
   heading, one or two short sentences and one link.
2. **Two ways through:** scroll, or choose from the row under the globe. On a phone the globe stays pinned, the stories
   scroll under it and the sections are tabs. A window under 520 px tall scrolls as usual and the row chooses.
3. **The words talk to the visitor and stay short**, figures in bold. Colour is an accent only: a short line per section.
4. **Every figure comes from the data at the time of the request.** A story the data can't fill is left out, and a section
   with none goes with it.
5. **A small WebGL globe of our own, not Cesium**, on this page. Dots, paths and the Earth share one projection. A worker runs
   SGP4 (satellite.js) every 20 seconds and gives each object's position, direction, turning rate and climb; the page turns
   it along that same path between, so a satellite stays on the line drawn for it.
6. **It draws every object the tracker can**, not only working satellites in low and geosynchronous orbit.
7. **`launches_upcoming` carries the pad's latitude and longitude** (additive, schema 1). Until the first pipeline run with
   them, the launch story shows without a mark on the globe.

## Options
| Option | For | Against |
|---|---|---|
| Rework the cards (rounds 1 and 2) | Least work | Still a list; a second visual competing with the globe |
| E: pick a story from a row | Every option on one screen | "reads a bit like a horizontal list" (owner) |
| F: scroll through the stories | Most engaging | Forces a visitor to scroll to find a tool |
| **G: both, in four sections** | Browsing and direct choice | Most states to test |
| Keep Cesium for this page | Shared with the tracker | Heavy for a page of dots and lines; labels, paths and lanes would need its entity layer |

## Evidence
Measured 27 Dec 2026 on the live data of 26 Dec (32,308 objects drawn), on a laptop with a GPU. No real phone was timed.
- 60 frames a second at 1366 x 768.
- Against Python's sgp4, on 334 objects between refreshes: median 0.01 km, largest 0.49 km.
- Downloads: dataset 1.1 MB; sky 2.7 MB on a laptop, 0.7 MB on a phone.
- The opening finds a view of the Sun and of the Moon on 40 of 40 dates through a year, at three window sizes.

## Consequences
- `tests/e2e/test_home.py` checks positions against sgp4, labels clear of markers, and every story at ten sizes, on the sample
  and on a worst case.
- The globe is a module of its own, to be used again by the Launches page.
- The page is not usable as a globe without WebGL; its words, links and search are.

## Revisit when
- Visits show few people go past the first story, or phones report slow drawing.
- A new tool needs a place: a ninth story means dropping or merging one.
- A fleet stops flying in lanes: the page then stops saying so by itself (`fleet_figures`).

## Related
D-103, D-121 (front page), D-118 (upcoming launches), D-128 (radio), D-009 and D-010 (positions).

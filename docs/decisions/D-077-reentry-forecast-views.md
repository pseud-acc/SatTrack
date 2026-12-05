# D-077 Re-entry forecast views: Explore › Re-entries as an overview, "Coming down soon" and History

**Status:** Accepted (owner, 5 Dec 2026: the views on the prototype; four build choices confirmed the same day) · **Date:** 2026-12-05 · **PRs:** the `feature/reentry-forecast-views` PR
**Component:** `app/core/explore_forecasts.py`, `assets/08_explore_forecasts.css`, the Explore pages, the home page's Re-entries row, the satellite page · **Tier:** light (app pages only; the data and its contract are D-076's)

## Context
D-076 publishes Space-Track's TIP messages as the `reentry_predictions` dataset and records what the owner chose on
the prototype (https://claude.ai/artifact/U1LA6yccQRgzZPKs3siaQo): Explore → Re-entries opens an overview split into
"Coming down soon" and "History"; forecasts past their window stay, marked as awaiting confirmation ("Keep them"); the
map is always shown with the latitude band and the orbit path; a line on the satellite details ("worth it"); a
re-entry mode on the tracker ("A + C looks good").

D-076 left one point open before anything could be drawn: which way Space-Track's `LON` is measured. The first real
run (5 Dec 2026, 17:05 UTC) published 157 messages of 42 objects, which settled it and showed where the prototype's
rules did not fit real messages.

## What the first real messages showed
Measured on 5 Dec 2026 from the live `reentry_predictions` and `objects` datasets of that run.

- **Longitude is degrees east, from 0 to 360.** Values run from 1.9 to 351.8, none negative. For the 33 messages whose
  object had an element set within 24 hours, the object's SGP4 ground track was fitted within ±10 minutes of the
  forecast time: 30 messages lie within 1° of the track with the longitude read as east, none within 3° read as west
  (3 lie more than 36° away either way). This closes D-076's open point 1.
- **`DIRECTION` does not match the direction of travel** at the fitted point for 20 of those 30 messages (10 agree).
  The cause is not known; Space-Track's logged-in documentation was not consulted. Nothing is drawn from it.
- Latitude never exceeds the message's inclination. Windows run from 1 to 1,440 minutes; the next report is 0 to 96
  hours after the message; 5 messages are marked high interest.
- **Final messages** (issued after their own forecast time) have windows of 1 to 120 minutes, so the prototype's
  "window of a minute or less" test for "came down" misses most of them.
- 22 of the 42 objects have no name or type: they have left the element sets, and D-076 takes both from there.
- One forecast lay 6 days ahead, beyond the prototype's fixed 4-day timeline.

## Options
| Question | Options | Chosen |
|---|---|---|
| When has an object come down? | The window is a minute or less (prototype); **the latest message was issued after its own forecast time** | The second: it is how Space-Track's example and every real final message are written |
| Past its window, no final message | Drop it; **keep it as "Due: awaiting confirmation"** (owner: "Keep them"); keep it for ever | Kept while the object is still in the element sets; once it is not, it is left out of the lists and its own page says "No longer tracked" |
| "Just came down" covers | 1 day; **2 days** | 2 days: the data arrives once a day, so a 1-day window would miss objects |
| The timeline's length | Fixed at 4 days (prototype); **4 to 10 days, as far as the furthest forecast** | It stretches |
| The satellite page | A row inside Status (prototype); **a section of its own after the headline** | Its own section: Status exists only for objects with a detail record |
| Which map point opens selected | The soonest; **the next forecast not yet due** | The next: an overdue one says less |
| `DIRECTION` | Draw an arrow; hide it; **show it in the message table as given, with a note** | Shown as Space-Track's field; the map does not use it. Whether to keep the column is open |
| The path | From `DIRECTION` and the point; **SGP4 from the object's latest element set** | SatTrack's own calculation, labelled as such, drawn only while the object has an element set |
| Scope of this PR | Everything on the prototype; **the Explore pages, the card, the home row and the satellite page** | The tracker's "Coming down soon" mode, its details-panel line and the CSV download follow in their own PR, so no button for them is shown here (no dead controls) |

## Decision
With `reentry_predictions` published, Explore › Re-entries has four addresses, each drawn per request because what
they say depends on the time:

- `/explore/reentries`: the overview. "Coming down soon" (how many, the next, the soonest one or two, how many just
  came down; only as many as keep the panel level with History, owner 5 Dec 2026) beside "History" (the last 12 months' count, by type, GCAT's largest programme).
- `/explore/reentries/soon`: figures; "Just came down" (final messages of the last 2 days, each with a small map);
  one map of every forecast's 10 km point, where a dot or a timeline row selects an object and shows its latitude
  band, its path and a line about it; the timeline (4 to 10 days); the table of every forecast.
- `/explore/reentries/soon/<SATCAT number>`: one object. Its latest forecast, its map, how the forecast narrowed
  message by message, every message as issued.
- `/explore/reentries/history`: the D-075 view, unchanged, under the section's tabs.

Rules: came down = the latest message was issued after its own forecast time. Due = the window has passed with no
such message; shown while the object is in the element sets. The longitude is read as degrees east from 0 to 360 and
shown as east or west of Greenwich. The band is ± the message's inclination (geometry, not a Space-Track field), a
faint neutral tint with dashed edges. The path is SGP4 from the object's latest element set, covering the window up
to three orbits either side of the forecast time, fainter further from it; at full strength when the window is under
45 minutes or the object has come down.

Every page that shows a forecast carries Space-Track's caution verbatim and the credit "Re-entry forecasts:
USSPACECOM via Space-Track.org (TIP messages)", and says the band and path are SatTrack's own drawing.

The Explore card gains "N coming down soon", the home page's Re-entries row "and N are forecast to come down soon",
and the satellite page a "Re-entry forecast" section for an object with a forecast open, due, or confirmed in the
last 2 days.

Without the dataset, or with one that cannot be read, every address under `/explore/reentries` shows the D-075 view
and nothing else changes. With the dataset but no forecasts, the pages say "No forecasts right now".

**Confirmed by the owner (5 Dec 2026):** "App views - covers 2 days - ok, yes for came down, yes for forecast own
sectoion, timeline stretching out is fine".

**Phone timeline (owner, 5 Dec 2026, on a mock-up of two layouts):** on a phone each object in "The next N days" is
its own bordered block, the name above its bar, 8 px apart, the selected one outlined ("Preference is A - it's fine if
the UI for phone vs. laptop is slightly different"). Rejected: taller rows with a hairline between (B). The laptop
timeline is unchanged.

## Evidence
- The longitude and `DIRECTION` measurements above (5 Dec 2026, the live datasets, SGP4 with the `sgp4` library).
- `tests/app/test_explore_forecasts.py` (26 tests) on 53 real messages of 14 objects with the clock frozen at their
  export: states, figures and wording against plain pandas; the path against `sgp4` run directly on the element
  sets, passing within 1.5° of Space-Track's point read as east and more than 3° from it read as west; no forecasts;
  no dataset; the satellite page, the home row and the card.
- `tests/e2e/test_explore_forecasts.py` (9 tests): the tabs, the overview's two panels the same height, every timeline row and map dot (click and keyboard),
  nothing else is a button, the object page, the ways in from Explore and home, a 390 px phone with no sideways scroll.
- Response times on the full 5 Dec data (laptop, Flask test client): Coming down soon 85 ms (18 objects with a forecast and 3 that
  just came down, each with its SGP4 path), an object's page 2 to 13 ms, the overview under 10 ms. No cache was needed.
- Each page holds the land outline once (about 100 kB) and its maps refer to it; without that the Coming down soon
  page was 866 kB, with it about 516 kB before compression.

## Consequences
- The pages have their own clock (`app.core.explore_forecasts.now`), frozen in tests at the forecast sample's export
  time; the rest of the app's test clock stays at the element sets' reference time.
- The citation line says "SatTrack collects the forecasts once a day, so the newest may be up to a day old". It must
  change when 6-hourly data reaches visitors (D-078 and D-069), not before.
- The path of a fast-decaying object comes from an element set that can be a day old, so Space-Track's point can sit
  off the line; the page labels the path as SatTrack's calculation.
- An object that has come down and left the element sets is named "Object <SATCAT number>" (D-076 open point 3).
- The sample's objects dataset holds none of the forecast objects, so the sample app draws no paths; the path is
  tested from `tests/app_data/reentry_forecast_elements.json`.

## Open
- Keep the Direction column, given it disagrees with the tracks for two messages in three?
- The path is capped at three orbits either side; old `/explore/reentries` links open the overview.
- GCAT's name for objects that have come down (pipeline, D-076 open point 3).
- The follow-up PR: the tracker's "Coming down soon" mode (colour scale to be discussed), its details-panel line, and
  the CSV download.

## Revisit when
- 6-hourly data reaches visitors: change the citation line's "once a day".
- Space-Track documents `DIRECTION` or `LON` differently from what the data showed, or a run's messages stop fitting
  the tracks.
- The Coming down soon page takes more than about 300 ms or passes 1 MB: cache the drawing per minute.
- More than about 40 forecasts are open at once: the timeline and the map's dots need grouping.

## Related
D-064 (terms for Space-Track's forecasts), D-076 (the data; this closes its open point 1), D-075 (the History view),
D-062 (the satellite page), D-078 and D-069 (how often data arrives and reaches visitors). Roadmap 7.5.

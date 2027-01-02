# D-150 Tonight's sky, brightness in words, and a cloud forecast the browser asks for

**Status:** Approved by the owner on the preview (2 Jan 2027: "Pases looks good - open PR and merge when checks pass"); accepted when merged
**Date:** 2026-12-31 · **PRs:** this branch (`feature/passes-page`)
**Component:** `static/passes/passes.js`, `passes_core.js`, `cloud_worker.js`; `app/layouts/layout_passes.py`; the policy in `app/core/viewer.py` ·
**Tier:** full: a visitor's place goes to another company for the first time

## Context
The owner's picks from the second round of mock-ups (31 Dec 2026):

- stars plus words: "Yes, as drawn"
- cloud: A, "For your exact place, after one press"
- tonight: A, "The others become dots"

On cloud, from the first round: "Top level forecast is useful but should be combined with pass specific-info too."

## Options
| Question | Options | Outcome |
|---|---|---|
| Whose cloud | A: the visitor's place, sent by their browser to Open-Meteo after a press. B: the nearest big city, fetched by SatTrack from MET Norway | A, the owner's pick |
| Who asks Open-Meteo | The browser; or SatTrack's server on its behalf, which would then receive the place (against D-081 and D-137) | The browser |
| Where its host is allowed | On every page's policy; on the Passes pages only, which fails for someone who arrives from another page without a reload; or on one worker's own file | One worker's file: a worker follows the policy sent with it, so no page can reach the host |
| How finely the place is rounded | 0.01 degrees as elsewhere (1 km); 0.1 (about 10 km); 1 (100 km) | 0.1: the forecast's own squares are about 2 to 25 km wide, so finer adds nothing and coarser is another town's sky |
| Where tonight's sky lives | In place of `/passes`; or an address of its own, with `/passes` unchanged | First built at `/passes/tonight`, then folded into `/passes` before release (see "One Passes page"). Links to `/passes?sat=` are public and stay |

## Decision
1. **Stars** say how good the pass is: how high, how long and, since 2 Jan 2027, how bright (see "The stars count brightness"). **Words** say how bright, from D-084's estimate, by comparison with something in the sky. The
   figure is in the open pass. This replaces D-085's rule that the estimate is never shown.
2. **No figure for a space station:** the size on record is one module's. The International Space Station is "Very bright", with NASA's words for it;
   others say their brightness is unknown.
3. **An open pass says whether you should see it**, and the one or two weakest parts decide: faint, low, twilight, cloud of 60% or more.
4. **Cloud is off until pressed.** The button's text says who is asked and what is sent. One request, for 7 days by the hour, is used for an hour. The
   choice is kept only with a remembered place, in the same browser entry, and "Turn off" is beside every forecast. When it can't be reached, the page
   says so and the passes are untouched.
   It leads the page (owner, 1 Jan 2027: it "needs to be more prominent"): the night in a line, the cloud by the hour with the bright
   passes marked on it, then each pass's own cloud. When cloud leaves and comes back, the line says so and names the clearest hour.
5. **The sky** in an opened pass draws that pass, and a dot for each of tonight's others with three stars or more, at most 24. A dot opens its pass.
6. **Order:** Soonest and Brightest stay as they were (D-084, D-085). In Brightest, passes cloud is likely to hide (60% or more) go last under a heading that
   counts them, and a line names the pass that would otherwise have led, its time and its cloud. Soonest is never changed by cloud, and the table has an order of
   its own, so neither shows the heading or the line.
7. **A rocket stage is called by its rocket.** An object the catalogue types ROCKET BODY is "<`launch_vehicle_brand`> rocket stage", with the model where
   the catalogue writes it straight after that name or its initials ("CZ-6A", "Ariane 5"). No list of rockets is kept. Two of one name in a list add the launch
   year, then the catalogue number. The open pass and the calendar entry give the catalogue's name, number and launch year; search and the CSV keep the catalogue's name.

## The stars count brightness (2 Jan 2027)
The owner, on the working mock-up: "stars seem to contradict with text below - e.g. 5 stars but poor. Need to be consistent with each other otherwise will
be confusing for user"; then, on how: "take stars away for faint passes".

**The rule:** height and time earn the stars as before (D-081), then the brightness word takes some away: two for "Faint: needs a dark sky", three for "Too faint
for towns", and all but one for "Needs binoculars" and "Needs a telescope". Never below one. So "Faint" has three at most, and words and stars can't disagree.
It is one function, `rated()` in `passes_core.js`, called where the worker learns the brightness, so the cards, table, CSV and sky dots can't differ.

- **No pass gains a star.** A space station keeps what it earned.
- **Brightness not known: three stars at most** (owner, 2 Jan 2027: "Yes to unknown brightness"). Five stars would promise a sight that SatTrack can't judge, and the
  opened pass says "You may see it". It is a limit, not a cost, so a low pass keeps its one or two. It was first left alone, which gave 2,940 such passes five stars.
  In Brightest order they already came last, so that order is unchanged.
- **Cloud is not counted.** The stars are about the pass and cloud is about one night, so cloud has its own line.
- **Tried first: a limit** (three at most for "Faint", two, then one). It also ended the contradiction, but 81 of 90 passes then had three stars, which helps nobody choose.

| London, 2 Jan 2027, 16:30 UTC | Passes | More stars than the words allow, before | After | 1 / 2 / 3 / 4 / 5 stars, before | After |
|---|---|---|---|---|---|
| Worth looking up, tonight | 90 | 64 | 0 | 0 / 2 / 17 / 19 / 52 | 18 / 17 / 48 / 2 / 5 |
| Worth looking up, 10 days | 925 | 663 | 0 | 4 / 23 / 159 / 233 / 506 | 182 / 213 / 454 / 23 / 53 |
| All satellites, tonight | 39,068 | 18,213 | 0 | 5,154 / 9,262 / 11,346 / 6,088 / 7,218 | 22,087 / 5,340 / 5,587 / 3,110 / 2,944 |

## One Passes page (2 Jan 2027)
The owner approved one page with the whole tool in it, and the details panel that scrolls by itself. Passes in the menu opens `/passes`, and `/passes/tonight`,
which never went live, leads there. An opened pass has the sky with its dots on every screen: in the panel on a laptop, in the card on a phone or tablet.
Carried over: the forecast, the sky and dots, the line that names what cloud displaced, and the heading above the passes it would hide. Dropped, the owner's choice: the
This evening / Before dawn switch, the links to Falling back soon and Next launch, and the "most stars first" order.

## Evidence
- **Open-Meteo's terms**, read on 31 Dec 2026 (<https://open-meteo.com/en/terms>, undated):
  "Less than 10'000 API calls per day, 5'000 per hour and 600 per minute." "You may only use the free API services for non-commercial purposes."
  Allowed: "Private or non-profit websites or apps that do not have subscriptions or advertising." Not allowed: "Websites or apps that have
  subscriptions or display advertisements." "We reserve the right to block applications and IP addresses that misuse our service without prior notice."
  "Rate limits are applied by IP addresses and application."
- **Its privacy notice** (same page): "we keep webserver log files that may contain sensitive information such as geographical coordinates. We do not share
  this data with any third party. All log files will be deleted after a period of 90 days."
- **Its licence** (<https://open-meteo.com/en/licence>): CC BY 4.0; "You must include a link next to any location Open-Meteo data are displayed", worded
  "Weather data by Open-Meteo.com". The link is beside every forecast, and on Sources with the licence.
- **NASA** on the station: "It is the third brightest object in the sky and easy to spot if you know when to look up"
  (<https://www.nasa.gov/spot-the-station/>, read 31 Dec 2026).

## Consequences
- **SatTrack must stay free of adverts and subscriptions**, or pay for Open-Meteo or change source.
- 10,000 requests a day is the ceiling for the whole site if Open-Meteo counts by application. Past it, visitors see "can't be reached".
- The brightness words are an estimate and can be a step out; the open pass says so.

## Revisit when
- Adverts, a subscription or any paid feature is considered.
- "Showed the cloud forecast" nears 5,000 a day, or Open-Meteo changes its terms or asks for a key.
- A measured brightness for the space stations can be had from a published source.

## Related
D-041 (the policy), D-081, D-084, D-085 (passes and the estimate), D-137 (privacy), D-147 (menu).

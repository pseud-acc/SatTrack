# D-149 Alerts: ticks for each kind of visitor, delivered by calendar and feed

**Status:** Proposed: the owner chose the design from the mock-ups on 31 Dec 2026; awaiting their look at the preview
**Date:** 2026-12-31 · **PRs:** this branch (`feature/alerts`)
**Component:** `app/core/alerts.py`, `static/pages/alerts.js`, `assets/08_alerts.css`, `static/passes/passes_core.js` (the calendar) · **Tier:** full: the
news addresses are public, and calendars keep asking for them for years

## Context
The skywatchers' guide said "there are no alerts yet". The owner's picks from the second round of mock-ups (31 Dec 2026):

- the Alerts page, the ways in, how alerts arrive: "Yes, as drawn"
- on how they arrive: "Should be able to select the method easily/intuitively"

The first round settled one central page, ticked in advance by kind of visitor.

## Options
| Way to deliver | For | Against | Outcome |
|---|---|---|---|
| Calendar file made in the browser | The place never leaves it; a reminder 10 minutes before | 10 days at a time; the visitor comes back | Built, for passes |
| Calendar or feed address | Arrives by itself; nothing stored | The app decides how often to look, and whether to remind | Built, for news |
| Messages from the browser, email | Closest to an alert | Need places or addresses stored, a sender, and new infrastructure | Not built and not mentioned on the page: the owner has not approved it |

## Decision
1. **One page, `/alerts`.** Choosing a kind of visitor ticks that kind's alerts. Changing it swaps those and leaves every tick made by hand.
   The page's address holds the kind, the ticks and the choices, never the place or a chosen satellite.
2. **"Where do you want them?" is the first step beside the list:** Apple Calendar, Google Calendar, another calendar, or a feed reader. The
   steps below it are for that choice alone.
3. **Passes** (space station, brightest other pass of each night, amateur radio satellite, a chosen satellite) are worked out in the browser
   for 10 days. The file names the place, never its coordinates. Its last entry is a reminder to come back.
4. **News addresses** are `/alerts/<names>.ics` and `.xml`, names joined by `+`. They name alerts, not a visitor. **These names are permanent.**
   While data is missing, an address answers with nothing in it, never an error. A name that means nothing is a 404.
5. **An alert is offered only while its data is there**, by rule. FCC filings also wait until the newest is at most 45 days old, so nobody is
   sent old filings as news.
6. **Times in a file come from the data**, so an unchanged file keeps its ETag. A launch that moves is a new entry in a feed and the same
   event, moved, in a calendar.

Left out, because today's data cannot support them: a new satellite train, a quiet satellite heard again, and a data file changing its layout.

## Evidence
- **Trains** (element sets of two Starlink batches still climbing, compared between data copies 7 to 9 days apart): pass times slipped by a
  median of 24 to 33 minutes, against 0.15 minutes for the space station. A calendar entry would be wrong within days.
- **Large falls:** Space-Track's final message came a median of 4.2 hours after the fall and at most 8.1 hours (13 cases), hence "Often within a day".
- **FCC:** the live file of 31 Dec 2026 has 34 records, the newest decision dated 21 Jan 2026, so the alert is hidden.
- **FCC, 1 Jan 2027:** the documents read so far end on 9 July 2026, but the filing system's own dates (D-146) run to 31 December, 27 filings in the
  last 30 days. The alert uses both, so it is on offer. An outcome is given only from the FCC's lists and orders; an action in the filing system is told
  as "The FCC acted on a request", because its codes have no published meaning. Each entry opens its row on the filings page (D-151).
- **Calendar steps** follow Google's, Microsoft's and Apple's own help pages, read on 31 Dec 2026. Microsoft says a subscribed calendar can take
  more than 24 hours to update.

## Consequences
- A subscribed calendar may ignore the reminder in an entry; the page says the calendar decides.
- The private visits dashboard needs a name for the page group `/alerts` (`infra/state/visits_page.py`), not changed here.

## Revisit when
- The owner approves storing a place or an address, for messages from the browser or email.
- The filings file is current: the alert appears by itself; check its wording then.
- The pipeline keeps when each satellite was last heard, or dated layout changes: those two alerts become possible.

## Related
D-081, D-084, D-085 (passes), D-118 (the launches calendar), D-137 (privacy), D-144 (guides), D-147 (menu).

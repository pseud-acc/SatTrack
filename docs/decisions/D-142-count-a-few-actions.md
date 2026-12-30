# D-142 Count how often a few actions are used, without cookies

**Status:** Accepted, 2026-12-30 (owner agreed the list on the second dashboard mock-up: "happy to proceed")
**Date:** 2026-12-30 · **PRs:** this PR (`feature/click-counts`)
**Component:** `assets/12_click_count.js`, `app/core/visit_count.py`, `/privacy` · **Tier:** contained

## Context
Page loads (D-137) show which pages are opened, not what people do in them. The tracker, Passes and the event pages do most of their
work without loading a page.

## Decision
1. **A closed list** (`EVENTS` in `visit_count.py`): opened a satellite (from the globe, search or the list), followed one, showed its orbit, found
   passes, got radio pass times, used a filter (its kind), opened a close pass, a re-entry or a launch, copied a link, downloaded or copied data, and a
   search that found nothing. A test keeps the scripts and the list the same.
2. **Only the name is sent**, to our own server. Never what was typed or chosen, a place, a satellite, or anything about who. It adds one to the day's
   total. It is not tied to the visitor tally.
3. **Only what someone did.** Opening a shared link, a page restoring itself, or switching something off is not an action. The same
   action within 3 seconds counts once, and a page sends at most 60.
4. Left out: opening the phone menu, and changing the clock or colours (owner agreed: noisy, or unlikely to change what we build).
5. While the count is off, the page still sends the name and the server ignores it, so a page never needs to know.

## Consequences
- One tiny request per action. The totals go into the same daily file, so there is no new storage or permission.
- Anyone can send a listed name by hand and inflate a total. The totals guide what to build and nothing depends on them.
- Google Analytics' own click figures (for people who allowed it) will differ.

## Revisit when
- A new feature ships: add its action to the list and the test will ask for the script's side.
- The re-entry pages change (#293): the call moves to the new page script.

## Related
D-094 (its first list of names), D-137, D-139, D-141 (the dashboard that shows them).

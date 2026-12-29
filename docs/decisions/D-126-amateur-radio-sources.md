# D-126 Amateur radio: frequencies from SatNOGS DB, a fourth recorded exception; "last heard" from AMSAT's reports

**Status:** Accepted (owner, 26 Dec 2026: yes to all six questions below) · **Date:** 2026-12-26 · **PRs:** this PR
(docs/radio-sources-decision); build follows in its own feature PR
**Replaced in part by D-128** (26 Dec 2026): every satellite, not only amateur ones, and Doppler in scope
**Component:** new pipeline ingestion for SatNOGS DB and AMSAT, CelesTrak's `amateur` group
(`pipeline/ingestion/sattrack_ingest/config.py`), new feature datasets (`transmitters` and one for AMSAT's reports),
satellite pages, Passes, the Sources page, CLAUDE.md "Security and data" · **Tier:** full (a fourth exception to "never
republish another tracker's compiled data", a share-alike licence, two new external dependencies)

## Context
The owner's next audience is amateur radio operators (26 Dec 2026), ahead of the search and visibility work. Their first
question is "is it on, and when is it over me?". SatTrack answers the second half (Passes) and nothing of the first: it
publishes no frequencies, no reports, and often not the name operators use (the SO-50 page is titled SAUDISAT 1C).

CLAUDE.md allows data only from its original publishers unless an exception is recorded. SatNOGS DB is a volunteer
catalogue, not the original publisher. AMSAT collects its status reports itself, so it is an original publisher and
needs no exception. Roadmap 7.4 also asked for SatNOGS's coverage of GEO and commercial satellites to be counted first.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A. SatNOGS DB for frequencies, AMSAT for reports** (chosen) | Both have a documented API and a licence that allows reuse; matched by catalogue number, no hand list | A fourth exception; share-alike licence; half of the active entries were last edited over 2.2 years ago | Radio section, Doppler on passes, frequencies in the calendar file |
| B. AMSAT's and IARU's frequency pages | Closest to the original publisher; AMSAT's carry the access tones | Web pages only; AMSAT's are all rights reserved, and no reuse terms or API were found for IARU's | Link to them |
| C. JE9PEL's satellite list | A long, current CSV | Copyright, no reuse terms found | None |
| D. AMSAT reports only, no frequencies | No exception | Says a satellite works but not how to hear it | No Doppler |

## Decision
**1. Frequencies: SatNOGS DB, the fourth recorded exception.** Amateur satellites only. The frequencies are published in
their own dataset under CC BY-SA 4.0, never joined into a file with another licence. SatNOGS DB is credited, with its
licence, wherever they are shown, and each entry shows the date it was last edited.

**2. "Last heard": AMSAT's status reports.** Fetched only by the pipeline, once per run. Published as counts and times
only: never callsigns, grid squares or anything else about an operator. The time is always shown, because the status can
be a full pipeline interval old. Credited in AMSAT's own wording: "Satellite status data: AMSAT,
https://status.amsat.org".

**3. The operator's name leads** on radio pages, with the catalogue name beside it: "SO-50 (SAUDISAT 1C)". Names come from
CelesTrak's `amateur` group and AMSAT, by rule. This moves `amateur` off the excluded list; it is a membership and a
source of names, never a constellation or system (D-047 is unchanged).

**4. Objects keep their catalogue type.** RS-44 stays a rocket body (BREEZE-KM R/B, NORAD 44909) and its page adds
"carries a working radio payload".

**5. No GEO or commercial frequencies.**

**6. Order.** The first release (radio section, operator names, the working-satellites view) comes before the wider search
work. Doppler follows it. Contact planning and an ISS radio page wait until visits show demand.

Page layout is not decided here; the owner is choosing it from mocks.

## For the build
Proposed from the research and not yet built; the feature PR confirms or changes these under "As built".
- **Which satellites:** in SatTrack and in CelesTrak's `amateur` group, or in AMSAT's list with a catalogue number, or
  labelled Amateur by SatNOGS. The label alone is not enough: SO-50, FO-29 and QO-100's transponder are "Unknown".
- **AMSAT requests:** two per run. `/summary.php?hours=720` has counts and latest times but no catalogue number, which
  comes from `/catalog.php`; they join on AMSAT's `name`. AMSAT asks for a User-Agent with the app's name, version and a
  way to reach it (the site address is enough), at most one poll every 5 minutes, and a back-off on errors.
- **Failure:** no retry of a refusal within a run. A failed, malformed or sharply smaller download keeps the last good
  data. "Last heard" is hidden once it is two days old.
- **Tones:** SatNOGS has them only in free text, and lacks them for AO-123 and PO-101. Link to AMSAT's page instead.
- **Flagged entries:** 63 of 485 are marked as frequency violations and 49 "citation needed". The build must decide how
  to treat them.

## Evidence
Read on 26 Dec 2026 against SatTrack's public data of 25 Dec, 21:27 UTC (32,841 objects). Full report:
https://claude.ai/artifact/PdhYWPft5KyoH6tiTMEUeP (private to the owner).
- **SatNOGS terms:** "API access is open to anyone. All API data are freely distributed under the CC BY-SA license."
  (https://docs.satnogs.org/projects/satnogs-db/en/latest/api.html). db.satnogs.org names version 4.0. No request limit
  was found.
- **AMSAT terms:** report data is CC BY 4.0, with the credit wording above, and must not be used "to track, profile, or
  contact individual operators" (https://status.amsat.org/api/v1/overview.php, API 1.5). No uptime guarantee; breaking
  changes are possible and announced in its changelog.
- **Amateur coverage:** 183 satellites in SatTrack have an active frequency entry (485 entries). 18 of 20 AMSAT voice and
  linear listings match SatNOGS's frequencies.
- **Report coverage:** 6,591 reports in 30 days. 47 of AMSAT's 99 rows have no catalogue number, yet matching by number
  keeps 89% of the reports. 24 of the 26 numbered satellites heard are in SatTrack.
- **Commercial coverage** (roadmap 7.4's question): 11 of 416 active GEO satellites have an active entry, and 1 of 255
  commercial communications satellites in GEO (Es'hail 2, for its amateur payload).

## Consequences
- CLAUDE.md records the fourth exception and AMSAT's credit and privacy limits.
- The Sources page and every page showing the data carry both credits.
- The frequencies file stays CC BY-SA, so a combined "everything about this satellite" download cannot include it.
- An old frequency can look current. The edit date on each entry is the safeguard.
- Communications analysts still need another source for GEO and commercial frequencies.

## Revisit when
- SatNOGS or AMSAT changes its terms, sets a request limit or asks SatTrack to stop.
- Either feed fails for three days in a row, or AMSAT's API moves to a new major version.
- An original publisher (IARU, AMSAT) offers frequencies in a reusable, machine-readable form.
- Analysts ask for GEO or commercial frequencies.
- A dataset under another licence needs the frequencies joined into it.
- Reports matched by catalogue number fall well below 89%.

## Related
D-008 (fetch only from the pipeline, never retry a refusal), D-010 (one dataset per licence), D-026 and D-047 (CelesTrak
groups), D-063 (the list CSV must not include CC BY-SA data), D-096 and D-118 (the earlier exceptions). Roadmap 7.4
(radio) and 7.27 (Doppler).

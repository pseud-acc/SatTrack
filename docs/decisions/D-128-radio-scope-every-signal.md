# D-128 Radio: the amateur answer first, every recorded signal underneath

**Status:** Accepted (owner, 26 Dec 2026) · **Date:** 2026-12-26 · **PRs:** this PR (feature/radio-data) and the page PRs
**Component:** the radio datasets, satellite pages, the amateur radio page under Tools, Passes, CLAUDE.md "Security and
data" · **Tier:** full (widens a recorded data exception)
**Replaces:** in D-126, "Amateur satellites only" (decision 1), "No GEO or commercial frequencies" (5) and "Doppler follows"
the first release (6). The rest of D-126 stands.

## Context
D-126 limited SatTrack to amateur satellites. The owner then asked how scanner hobbyists, who listen to anything that
transmits, would be served, and how the scope compares with the nearest rivals. It fell short of them. The owner: "The
winning point should be accessibility - so it should have an intuitive, relatively simple entry point ... but have scope for
deeper dives by genuine hobbyists. We should never be limiting the scope of tooling/data available just for ease of
deployment".

## What each visitor gets
| Visitor and intent | satellitemap | Orbital Radar | SatTrack, D-126 | SatTrack, D-128 |
|---|---|---|---|---|
| Beginner: "What do I tune to?" | Every signal mixed; amateur is a filter | A plain sentence with the tone | Short amateur list | Short amateur list, first |
| Operator: "Is it working?" | Not seen | "heard 7 h ago" | Last heard (AMSAT) | Last heard (AMSAT) |
| Operator: "Where do I tune as it moves?" | Live Doppler | Doppler on each pass | Later | Doppler on each pass |
| Scanner hobbyist: "What else does it send?" | Every satellite with an entry | Amateur only | Not served | Every satellite with an entry, one tap down |
| Scanner hobbyist: "What can I hear overhead now?" | Yes | Amateur only | Not served | Yes, a view on the radio page |

## Decision
1. **Every active signal SatNOGS DB records, on every satellite SatTrack tracks**, commercial and geostationary included.
   Licence, credit and own-file rules are D-126's.
2. **Two groups, by rule.** *Amateur*: SatNOGS's service is Amateur, or it is Unknown and the downlink is inside an
   internationally allocated amateur-satellite band. *Other signals*: everything else. The bands are a short list cited
   to its publisher.
3. **Simple first.** The amateur answer is what a visitor sees first. Other signals sit in a closed section that says how
   many there are, and that they are not amateur channels, may be silent and may be restricted to listen to in some countries.
4. **Flagged entries are shown with a label**, such as "Not coordinated with the IARU". All five of RS-44's active entries
   are flagged, and it draws 20% of AMSAT's reports.
5. **Doppler and "overhead now" are part of the radio offering**, not conditional on visit counts. Work is staged in
   order, not cut in scope.
6. **A link to the satellite's SatNOGS page** is on every radio section.

## Options
| Option | For | Against |
|---|---|---|
| Labelled Amateur only | No band rule | SO-50 and FO-29 blank; misses the ISS crew voice channel. Satellites with 12% of AMSAT's reports show nothing |
| Everything in one list | Complete | The ISS shows 41 entries; a beginner cannot tell which to try |
| Amateur, and other signals only on amateur satellites | Smallest build | 687 of 2,340 signals; behind satellitemap for hobbyists |
| **Both groups on every satellite, amateur first (chosen)** | Matches the rivals' depth with a clearer first answer | Many entries are old; more to explain |

## Evidence
SatNOGS DB on 26 Dec 2026 against SatTrack's objects of 22 Dec: 2,340 active signals on 1,264 satellites, of which 583 on
279 are amateur by rule 2 (sized with a working list of bands). 973 of the other 1,757 were edited in 2024 or later. AMSAT's
reports: 6,066 in 30 days for listings with a catalogue number. Rivals' pages were read the same day: satellitemap.space
/amateur-radio (36 satellites overhead in a test, 6 with its Amateur filter on), orbitalradar.com
/amateur-radio-satellite-passes, n2yo.com ISS and NOAA 19 pages. AMSAT's reports come from active operators, so they
understate beginners; how visitors will react is judgement, not measured.

## As built (the data, 26 Dec 2026)
- **Bands:** seed `manual_amateur_satellite_band`, from Annex III of the IARU's guide for satellite developers, which lists
  the ITU Radio Regulations' allocations. The guide's text dates from 2006; 47 CFR 97.207(c)(2) gives the same edges for the
  eight bands it lists in MHz or GHz. ITU's own file refused an automated download, so Article 5 itself was not read. 1260-1270
  and 5650-5670 MHz are "limited to the Earth-to-space direction" (RR 5.282), so a downlink there is not amateur.
- **Newly launched satellites:** SatNOGS files them under temporary numbers and follows the catalogued object. Those matches
  are used and marked (`satcat_id_source`), which raises the totals to 2,624 signals on 1,409 satellites: 703 amateur, 1,921
  other. The ISS stays at 11 and 30.
- **Flagged** means only that the IARU declined or did not coordinate the frequency (SatNOGS DB's own code), so that is what
  the label says.
- **Known limits:** the ISS's HamTV (2395 MHz, Unknown) is just outside the band and lands in other signals; an entry named
  "Possibly Voice" (435.4 MHz) lands in amateur.
- **Published drift:** `satnogs_downlink_drift_ppb` is carried, as SO-50 is found near 436.793 MHz, not its listed 436.795.

## As built (the page, 27 Dec 2026)
- **`/radio` under Tools**, one page. Which satellites (Amateur, or All signals) and when (any time, or Above me now) are
  separate choices with the same columns, after the owner found one switch for both "confusing". Search covers names and
  numbers and says why a match is not in the list.
- **Two-way, not receive-only, is the filter:** 65 of 337 amateur satellites have a transmit frequency and draw 95% of
  AMSAT's heard reports in the sample of 26 Dec. A listener can hear those too, so "receive only" would only hide them.
- **Doppler:** the change in distance over one second, on both frequencies, with SatNOGS's published drift allowed for.
  Checked against Python's sgp4 to the 1 kHz shown (`tests/e2e/test_radio.py`).
- **A pass is above 10 degrees**, looking 24 hours ahead. A satellite that never sets shows its place in the sky.
- **The satellite page's section is closed** until asked for, and opens for a radio link.
- **The place** is guessed from the time zone, shared with Passes, and stays in the browser (D-081).

## Consequences
- An entry's last-edited date matters more: old entries are shown, so the date is always beside them.
- D-126's finding stands that few GEO communications satellites have an entry (11 of 416). A page without entries shows no
  radio section, and nothing implies the list is complete.
- Doppler needs the visitor's place and the satellite's velocity, both already used by Passes.

## Revisit when
- D-126's triggers fire, or SatNOGS adds a service to most "Unknown" entries (the band rule could go).
- A national regulator or an operator objects to a listed signal.

## Related
D-126, D-010 (one dataset per licence), D-063. Roadmap 7.4 and 7.27.

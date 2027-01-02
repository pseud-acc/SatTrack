# Column definitions: GCAT human spaceflight (people in space)

Part of the SatTrack column definitions; see `00_overview.md` for the rules and decisions.

GCAT keeps its tables of people in space at an address of their own, https://planet4589.org/space/astro/tsv/, issued together: four files, one time in their `# Updated` row. SatTrack reads only the columns below. The rest stay in the raw tables, personal details among them (birth and death dates, birthplace, gender, ethnicity). Quotes keep GCAT's spelling.

## Batch 42: GCAT people in space (`rides.tsv`, `segments.tsv`, `astro.tsv`, `missions.tsv`; D-156; added 2027-01-02)

Sources:
- `rides`: GCAT "List of spaceflight rides", https://planet4589.org/space/astro/web/ridecols.html (read 2 Jan 2027).
- `segments`: GCAT "List of spaceflight segments", https://planet4589.org/space/astro/web/segcols.html (read 2 Jan 2027).
- `astro`: GCAT "List of space travellers", https://planet4589.org/space/astro/web/astrolist.html (read 2 Jan 2027).
- `missions`: GCAT "List of spaceflight missions", https://planet4589.org/space/astro/web/missions.html (read 2 Jan 2027).

On the files of 25 Dec 2026: 1,662 rides, 3,364 segments, 794 people, 430 missions.

| # | GCAT col | Proposed name | Proposed definition (from source) | SatTrack note |
|---|---|---|---|---|
| 1 | rides.No | `gcat_ride_number` | GCAT: "Sequential ride number in this subsection." The people, chimpanzee and aborted flights are each numbered from 1. From GCAT rides `No`. E.g. 346 for Valeriy Polyakov on Soyuz TM-6. | **Detail:** Not unique across the file, so never a key. |
| 2 | rides.RoleCode | `ride_role_code` | GCAT's code for one person's flight: "the mission code and the role sub-code for that particular role." From GCAT rides `RoleCode`, segments `RideRoleCode`. E.g. `TM6/VI` for Valeriy Polyakov, launched on Soyuz TM-6. | **Detail:** Ties a ride to its segments. |
| 3 | rides.Mission | `launch_ship_name` | GCAT: "The mission name, as in the missions file": the ship the person was launched in. From GCAT rides `Mission`. E.g. `Soyuz TM-6`; `STS-88`. |  |
| 4 | rides.HSFID | `human_mission_id` | GCAT: "Catalog number for the spaceflight", a number after `H` for flights with people above 80 km, `HA` for aborts below that and `HB` for chimpanzees. From GCAT missions and rides `HSFID`. E.g. `H00133` for Soyuz TM-6. |  |
| 5 | rides.Role | `crew_role` | The person's role at launch. GCAT: "the role name used by the agency operating the mission." From GCAT rides `Role`. E.g. `Vrach-kosmonavt` (doctor cosmonaut) for Valeriy Polyakov on Soyuz TM-18. | **Detail:** Staging only. |
| 6 | rides.ID | `person_id` | GCAT's number for a person: "AS numbers are assigned in order of first flight above 80 km, starting with AS-00001 (Gagarin)." From GCAT astro `No`, rides and segments `ID`. E.g. `AS-00214` for Valeriy Polyakov. | **Detail:** `AA` numbers are chimpanzees, `AF` people whose only flight did not reach space. |
| 7 | rides.LDate | `launch_date_raw` | GCAT: "Launch date and time, taken from the missions list", in UTC, as GCAT writes it. From GCAT rides and missions `LDate`. E.g. `1988 Aug 29 0423:11`. | **Detail:** Staging only: the launch used is the first segment's start. |
| 8 | rides.Segments | `ride_segment_codes` | The parts of a flight after its launch. GCAT: "the additional segments are given as a comma-separated list of role codes." From GCAT rides `Segments`. E.g. `D7EO15,TM18:3,...` for Valeriy Polyakov's second flight. | **Detail:** Staging only: the segments file says the same, one part a row. |
| 9 | segments.SegNo | `ride_segment_number` | GCAT: "segment number within the ride. Many rides have one segment, but others have multiple segments." From GCAT segments `SegNo`. E.g. 1 for the launch and the flight to the station. | **Detail:** With `ride_role_code` it "uniquely identifies a segment". |
| 10 | segments.SegRoleCode | `segment_role_code` | GCAT: "encodes what role the astronaut and what mission they were on during this segment." From GCAT segments `SegRoleCode`. E.g. `D7EO3/VI`, doctor on Mir's third long expedition. | **Detail:** Staging only. GCAT: "not globally unique". |
| 11 | segments.Date1 | `segment_start_date_raw` | GCAT: "UTC start time of the segment", as GCAT writes it. From GCAT segments `Date1`. E.g. `1988 Aug 29 0423:11`. | **Detail:** Read as a date by the Vague Date rule. |
| 12 | segments.Event1 | `segment_start_event` | GCAT: "Description of the event which begins the segment, or name of the mission of which the segment is part." From GCAT segments `Event1`. E.g. `Launch on Soyuz TM-6`; `Expedition Mir EO-3`. | **Detail:** Naming a station as docked with, it says the flight reached it. |
| 13 | segments.Date2 | `segment_end_date_raw` | GCAT: "UTC end time of the segment", as GCAT writes it. From GCAT segments `Date2`. E.g. `1988 Aug 31 0540:44`. | **Detail:** Read as a date by the Vague Date rule. |
| 14 | segments.Event2 | `segment_end_event` | GCAT: "Description of the event which ends the segment." From GCAT segments `Event2`. E.g. `Docked with Mir`; `Landed on Soyuz TM-7`. | **Detail:** A last segment that does not end in a landing is still going on. |
| 15 | astro.Name | `gcat_person_name` | GCAT: "Latin-alphabet transliteration of the current name of the individual. Family name is given first", then a comma where the family name is a surname. From GCAT astro `Name`. E.g. `Polyakov, Valeriy Vladimirovich`; `Yang Liwei`. | **Detail:** GCAT puts `*` before the name a person goes by, and a former surname in brackets. |
| 16 | astro.Citizen | `citizen_country_code` | GCAT: "country code for the nation of which the individual was a citizen at the time of their most recent flight." From GCAT astro `Citizen`. E.g. `RU`; `CN`. | **Detail:** GCAT: "I may not have been rigorous about distinguishing between RU (Russian Federation) and SU (Soviet Union)." |
| 17 | astro.Missions | `person_mission_roles` | **Shown, not defined, by GCAT.** The person's flights as ride codes, separated by commas. From GCAT astro `Missions`. E.g. `TM6/VI,TM18/VK` for Valeriy Polyakov. | **Detail:** Staging only. |
| 18 | missions.HSFTAG | `human_mission_tag` | GCAT: "a short (max 8 chars, usually less) mnemonic tag to identify the spaceflight. Equivalent to the HSFID but easier for the reader to remember." From GCAT missions `HSFTAG`. E.g. `V1` for Vostok. | **Detail:** Staging only. |
| 19 | missions.Ship | `ship_name` | GCAT: "Name of the spaceship." From GCAT missions `Ship`. E.g. `Vostok`. | **Detail:** Staging only. |
| 20 | missions.EDate | `mission_end_date_raw` | GCAT: "Landing date (UTC), for missions", as GCAT writes it. From GCAT missions `EDate`. E.g. `1961 Apr 12 0747` for Vostok. | **Detail:** Staging only: people can come home in another ship. |
| 21 | missions.Station | `station_ref` | GCAT: "Space station with which the mission docked or was intended to dock." From GCAT missions `Station`. E.g. `Mir`; `ISS`. | **Detail:** Intended counts too, so SatTrack also asks whether the ship docked. |

Other names in these tables: `jcat` from missions `JTAG` ("General Catalog ID for the space object in which the humans were launched") keeps its definition in Batch 1.

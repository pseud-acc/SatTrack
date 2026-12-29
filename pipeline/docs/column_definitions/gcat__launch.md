# Column definitions: GCAT launch list and failure codes

Part of the SatTrack column definitions; see `00_overview.md` for the rules and decisions.

## Batch 33: GCAT launch list (`launch.tsv` → `stg__jsr__launch`; D-133; added 2026-12-28)

Source: GCAT "Launch List Column Explanations", https://planet4589.org/space/gcat/web/launch/lcols.html (read 28 Dec 2026).

One row per launch attempt since 1942, orbital or not: 76,078 rows in the file of 22 Dec 2026, 0 duplicate launch tags. Columns shared with the launch log (`launch_tag`, `launch_vehicle_type`, `flight_id`, `launch_platform`, `launch_pad`, `ascent_site_code`, `ascent_pad`, `launch_agency_code`, `launch_code`, `launch_time_ref`) keep the definitions of Batch 4. Quotes keep GCAT's spelling.

| # | GCAT col | Proposed name | Proposed definition (from source) | SatTrack note |
|---|---|---|---|---|
| 1 | Launch_JD | `launch_julian_date` | GCAT: "the Julian Date (UTC) of launch, useful for sorting." From GCAT launch list `Launch_JD`. E.g. 2461391.36 for a suborbital launch of December 2026. | **Detail:** Orders launches in `int__jsr__launch_attempts`. |
| 2 | Fairing | `fairing_type` | GCAT: "type of nose fairing used. This is currently a placeholder for later use." From GCAT launch list `Fairing`. Empty on every row in December 2026. | **Detail:** Staging only. |
| 3 | Flight | `launch_flight_name` | GCAT: one of the "additional identifers for the launch. For orbital flights, at least one if these is usually the name of the payload." From GCAT launch list `Flight`. E.g. `Apollo 11`; `Starlink-181`. | **Detail:** GCAT is not consistent about which name goes in Flight, Mission or FlightCode. |
| 4 | Mission | `launch_mission_name` | GCAT: one of the "additional identifers for the launch", with Flight and FlightCode; usually a payload or mission name. From GCAT launch list `Mission`. E.g. `Apollo CM-107` (Apollo 11); `Starlink Group 9-3`. |  |
| 5 | FlightCode | `launch_flight_code` | GCAT: one of the "additional identifers for the launch", with Flight and Mission. From GCAT launch list `FlightCode`. E.g. `ISS 1A` for the launch of the ISS Zarya module. |  |
| 6 | Perigee | `insertion_perigee_km` | GCAT: "Perigee in km for the initial insertion (parking) orbit." Added in July 2026 and mostly empty. From GCAT launch list `Perigee`. E.g. filled on 1,471 of 76,078 launches. | **Detail:** Staging only: GCAT says the values are not yet filled in. |
| 7 | Apogee | `insertion_apogee_km` | GCAT: "for orbital flights, the apogee of the initial insertion orbit"; for suborbital flights, "the highest altitude actually reached." In km. From GCAT launch list `Apogee`. E.g. 192 for Apollo 11; 10 for the first Falcon 1. | **Detail:** GCAT: a value with a question mark is a guess, see `insertion_apogee_flag`. |
| 8 | Apoflag | `insertion_apogee_flag` | `?` when the launch's apogee is a guess. GCAT: "only values with no appended question-mark should be taken as accurate." From GCAT launch list `Apoflag`. E.g. `?` on 440 orbital launches. |  |
| 9 | Inc | `insertion_inclination_deg` | GCAT: "inclination of initial insertion orbit", in degrees. Added in July 2026 and mostly empty. From GCAT launch list `Inc`. E.g. filled on 1,469 of 76,078 launches. | **Detail:** Staging only: GCAT says the values are not yet filled in. |
| 10 | Azimuth | `launch_azimuth_deg` | GCAT: "Azimuth angle of launch trajectory, degrees east of north in the Earth rotating frame." Added in July 2026. From GCAT launch list `Azimuth`. E.g. filled on one launch in December 2026. | **Detail:** Staging only: GCAT says the values are not yet filled in. |
| 11 | Range | `launch_range_km` | GCAT: "the range in km measured along the curved surface of the Earth between launch site and impact site, for a suborbital launch." From GCAT launch list `Range`. E.g. 910 for a missile test in 2026. | **Detail:** Staging only. |
| 12 | RangeFlag | `launch_range_flag` | **Shown, not defined, by GCAT.** `?` beside a range, presumably a guess, as beside the apogee. From GCAT launch list `RangeFlag`. E.g. `?` with a range of 4,800 km. | **Detail:** Staging only. |
| 13 | Dest | `launch_destination` | GCAT: "the location of landing/impact of a suborbital flight"; in brackets, a target not reached. GCAT has no table of the names. From GCAT launch list `Dest`. E.g. `Sea of J.`. | **Detail:** Staging only. |
| 14 | OrbMass | `orbital_mass_t` | GCAT: "total mass in orbit at initial orbital insertion engine cutoff", with the last stage and its propellant, in tonnes. Added in July 2026. From GCAT launch list `OrbMass`. E.g. 0.000 where not filled in. | **Detail:** Staging only: GCAT says the values are not yet filled in. |
| 15 | OrbPay | `orbital_payload_t` | GCAT: "payload in tonnes delivered to orbit (perigee above 80 km)", generated from its payload tables; "Use with caution for now". From GCAT launch list `OrbPay`. E.g. 20.281 for the ISS Zarya module. | **Detail:** Failed launches also carry a value: what was on board. |
| 16 | FailCode | `launch_failure_code` | GCAT's code for why a launch failed: the stage, the kind of fault and sometimes the burn. From GCAT launch list `FailCode`. E.g. `S1P`, a propulsion failure in stage 1 (the first Falcon 1); `S2R`, stage 2 did not restart. | **Detail:** `*`: later stages still fired. `?`: in doubt. `A/B`: two causes. Every failed orbital launch had one in December 2026. Codes: https://planet4589.org/space/gcat/web/intro/success.html |
| 17 | Group | `launch_service_code` | GCAT: for orbital launches, "the type of launch service". From GCAT launch list `Group`. E.g. `G` (most launches), `CO` (a Proton with Mexsat-1). | **Detail:** GCAT explains the values in its launch service codes page. On suborbital launches the same field names the science groups. |
| 18 | Category | `launch_profile_code` | GCAT: for orbital launches, "what the target orbit type was, how many upper stages where left in orbit, and what kind of debris mitigation manuever was carried out". From GCAT launch list `Category`. E.g. `Sat LEO D`. | **Detail:** On other launches the same field gives the type of flight. |
| 19 | Cite | `launch_extra_ref` | GCAT: "Additional citation of interest, for example reference for which launch pad was used". From GCAT launch list `Cite`. E.g. `RocketTeam`. | **Detail:** Staging only. |
| 20 | Notes | `launch_notes` | GCAT: "A field for additional notes. Right now I have rarely used this." On failed launches it says what went wrong. From GCAT launch list `Notes`. E.g. "Turbopump failed" (Proton with Mexsat-1, 2015). |  |
| 21 | Launch_Date | `launch_datetime_raw` | GCAT: "the UTC Gregorian calendar date of launch (defined as first motion...)", kept as the text GCAT wrote. From GCAT launch list `Launch_Date`. E.g. `1942 Jun 13 1052`. | **Detail:** Parsed into `launch_datetime` in intermediate. |
| 22 | Launch_Site | `site_code_raw` | GCAT: the launch site "tells you where the rocket went up from", kept as GCAT wrote it, with a `?` when in doubt. From GCAT launch list `Launch_Site`. E.g. `CC` (Canaveral). | **Detail:** `site_code` and `flag_site_uncertain` split it in intermediate. |

## Batch 34: GCAT launch failure codes (`success.html` → `raw_jsr.gcat_launch_failure_codes` → `stg__jsr__gcat_launch_failure_codes`; D-133; added 2026-12-28)

Source: GCAT "Launch Success Fractions", section "Failure codes", https://planet4589.org/space/gcat/web/intro/success.html (read 28 Dec 2026).

23 codes, parsed from the page at ingestion with GCAT's own wording. `n` stands for the stage and `m` for the burn.

| # | GCAT col | Proposed name | Proposed definition (from source) | SatTrack note |
|---|---|---|---|---|
| 1 | code | `launch_failure_type` | The kind of failure, as GCAT lists it, with `n` for the stage and `m` for the burn. From GCAT's failure codes. E.g. `SnP`, a propulsion failure in a stage; `FF`, a fairing failure. | **Detail:** In `int__jsr__launch_attempts` the launch's own code with its numbers put back to `n` and `m`; `S2U2` has no `SnUm` in GCAT's list, so it takes `SnU`. |
| 2 | meaning | `launch_failure_meaning` | GCAT's own words for a kind of launch failure. From GCAT's failure codes. E.g. "Failure of stage n to restart for burn 2 or later" (`SnR`, the Starlink launch of 12 July 2024). | **Detail:** `n` and `m` are in `launch_failure_stage` and `launch_failure_burn`. |

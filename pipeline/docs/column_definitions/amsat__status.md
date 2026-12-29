# Column definitions: AMSAT satellite status

Part of the SatTrack column definitions; see `00_overview.md` for the rules and decisions.

## Batch 33: AMSAT satellite status (`raw_amsat.catalog`, `raw_amsat.report_summary` → `stg__amsat__catalog`, `stg__amsat__report_summary`; D-126; added 2026-12-26)

Source: AMSAT Satellite Status API 1.5, its usage page https://status.amsat.org/api/v1/overview.php and report values https://status.amsat.org/api/v1/statuses.php (read 26 Dec 2026).

AMSAT collects these reports itself, so it is their original publisher. They are CC BY 4.0, credited "Satellite status data: AMSAT, https://status.amsat.org". Only the fields below are landed: never a callsign, a grid square or anything else about an operator. Examples are from 26 Dec 2026, over 30 days.

| # | AMSAT field | Proposed name | Proposed definition (from source) | SatTrack note |
|---|---|---|---|---|
| 1 | name | `amsat_listing_name` | AMSAT: a satellite's API name, which matches "the status page names"; a satellite has one per mode. From AMSAT `name`. E.g. `SO-50_[FM]`; `ISS_[Crew]` and `ISS_[SSTV]` for the ISS (NORAD 25544). | **Detail:** PK of the catalog; joins the two tables. |
| 2 | display_name | `amsat_listing_display_name` | **Shown, not defined, by AMSAT.** The listing's name as AMSAT displays it, with the mode in square brackets. From AMSAT `display_name`. E.g. "SO-50 [FM]"; "AO-7 [V/a]". | |
| 3 | website | `amsat_website` | **Shown, not defined, by AMSAT.** The page AMSAT links to for a listing. From AMSAT `website`. E.g. https://www.amsat.org/live-fm-satellites/ for AO-123 [FM]. | |
| 4 | norad_cat_id | `amsat_satcat_id` | AMSAT: "the satellite's NORAD catalog number", from "the AMSAT GP feed, synced daily"; "null until the satellite appears in the feed with an ID". From AMSAT `norad_cat_id`. E.g. 27607 for SO-50 [FM]; empty for CO-128 [TLM]. | |
| 5 | report | `amsat_report_value` | AMSAT: the value of a status report: `Heard` "Satellite active", `Telemetry Only` "Telemetry or beacon only", `Not Heard` "No signal", `Crew Active` "ISS crew voice active". From AMSAT `report`. E.g. `Heard`. | **Detail:** PK with `amsat_listing_name`. |
| 6 | report_count | `amsat_report_count` | AMSAT: how many reports of this value a listing had in the window asked for; "a resubmission from the same callsign for the same satellite and 15-minute UTC period" counts once. From AMSAT `report_count`. E.g. 524 `Heard` for SO-50 [FM]. | **Detail:** SatTrack asks for 720 hours (30 days). |
| 7 | latest_observation_time | `amsat_latest_observation_time` | AMSAT: the latest `observation_time` of these reports; it "is when the satellite was heard", in UTC. From AMSAT `latest_observation_time`. E.g. 2026-12-26 17:18:00 for SO-50 [FM] `Heard`. | |

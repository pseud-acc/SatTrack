# D-113 Sea launch sites take the country of their operator's state

**Status:** Accepted · **Date:** 2026-12-22 · **PRs:** #225
**Component:** the launch-site country rule (`int__jsr__launch_site_states`, `int__jsr__launch_sites`), and through
it `dim__launch_site`, `fct__satellite_master` and the app's launch-site country (`history_yearly`
`launch_site_country`, `objects` `site_location_country`, `satcat_tle.csv` `LaunchSiteCountry`)
· **Tier:** light (contained: one rule in one model, rebuilt on every run)

## Context

The launch-site country rule was decided on 2026-10-25 (dbt migration plan §15.1, column definitions batch 8 #20).
It sets `site_location_country` to where the site physically is: the country of the nearest pinned GeoNames city.
Sites of GCAT type LC (launch cruise), and sites more than 150 km from any city with "ocean" or "sea" in their name,
got the value "At sea". There is no earlier entry in `DECISIONS.md` for that rule.

In the 14 Dec 2026 build, "At sea" held 38 orbital launches. 36 were Sea Launch's (Zenit from the Odyssey platform,
1999–2014, GCAT site KLA "Kirimati") and 2 were Chinese launches in 2026 from the East China Sea zone (ECS). Huang Hai
(HHAI, 20 Chinese launches in the Yellow Sea) counted under China, because Qingdao is 148.8 km away, just inside the
cutoff. So the same kind of site was counted in two different ways. The owner asked for this to be fixed.

GCAT's site `StateCode` ("the nation-state, IGO or other polity with responsibility for the launch site") gives KI
(Kiribati) for KLA. Using it would have credited Kiribati with 36 orbital launches. The owner was shown four options
on 22 Dec 2026 and chose B: "Launches - go with B".

## Options

| Option | For | Against | Fit with planned features |
|---|---|---|---|
| A. The site's own GCAT `StateCode` | One field already in the model; follows GCAT's definition | Sea Launch becomes Kiribati (36 launches), which readers would take as Kiribati launching rockets | Poor: the Launches pages compare launching countries |
| **B. The state of the site's operator** (GCAT sites `Parent` → orgs `StateCode`), else the site's own state | From source data, deterministic, no list; credits the organisation that ran the site (Sea Launch Inc. is US, CNSA is China) | Reduces the four-country Sea Launch consortium to the US, because GCAT places Sea Launch Inc. in Long Beach | Good: launch-site country stays a country, so it fits next to owner country |
| C. Each launch's agency state | The most exact | Changes the column's grain from the site to the launch; a much larger change | Possible later, as a separate launch-level field |
| D. Keep "At sea" and move Huang Hai into it | Keeps a physical-location reading | No rule from source data catches HHAI (GCAT's `Group` OCEAN marker is not on KLA, ECS or HHAI) | Poor |

## Decision

1. For a site whose `site_location_method` is `launch_cruise` or `at_sea`, `site_location_country` is the country of
   the state responsible for the site's operator. That means GCAT sites `Parent` ("provides an Org Code of the
   organization operating the launch site"), then that organisation's orgs `StateCode` ("the nation-state, IGO or
   other polity with responsibility for the organization").
2. If the `Parent` names no GCAT organisation, or its state doesn't resolve to a country, the site's own `StateCode`
   is used. If neither resolves, the value is "Unknown".
3. A state resolves to a country through the existing `int__xsrc__geo_state_country`, which matches the GCAT
   country-like org's English name to pycountry and GeoNames. The country is then named and keyed like a land site's
   country:
   - A current ISO 3166-1 alpha-2 code gets its current pycountry name and a current country's key. So GCAT `US` is
     "United States" and `UK` (ISO `GB`) is "United Kingdom".
   - A former ISO 3166-3 country (alpha-4) gets its matched name and the former country's key, so `SU` is "USSR"
     with key `SUN-H`.
   - As a result, GCAT's "USA" and the nearest city's "United States" can never become two countries.
4. Land sites keep the 2026-10-25 rule unchanged.
5. `site_location_method` keeps its values, so sea sites can still be told apart.
6. `site_state` (GCAT's own name for the site's `StateCode`) is unchanged.

This supersedes the "At sea" part of the 2026-10-25 rule only.

## Evidence

All checks used the local warehouse build of 14 Dec 2026, a copy in the session scratchpad, with no pipeline run and
no network. The models were rebuilt with `dbt build -s int__jsr__launch_site_states int__jsr__launch_sites
dim__launch_site`, and all 17 data tests and 2 unit tests passed.

Orbital launches (GCAT launch category O, distinct launch tags) by launch-site country:

| Site | Before | After |
|---|---|---|
| KLA (Sea Launch, Kiritimati) | At sea: 36 | United States: 36 |
| ECS (East China Sea) | At sea: 2 | China: 2 |
| HHAI (Huang Hai) | China: 20 | China: 20 (unchanged) |
| Country totals | United States 2,305; China 805; At sea 38 | United States 2,341; China 807; no "At sea" |

- **Sites changed:** all 230 sea sites (orbital and suborbital) now have a country:

  | Country | Sites |
  |---|---|
  | USSR | 174 |
  | United States | 29 |
  | Russian Federation | 23 |
  | China | 2 |
  | United Kingdom | 1 |
  | Canada | 1 |

  None is "Unknown" today. Each has a country key, and no key carries two names. The 482 land sites are unchanged
  in country, code, key, method and state.
- **How the countries were found:** 669 of 712 sites resolve through the operator's state and 21 through the site's
  own state; 22 resolve through neither (land sites only, such as the WEHR V-2 sites and NATO's Namfi).

## Consequences

- New model `int__jsr__launch_site_states`, which brings each site's GCAT states together. It is a separate model
  because adding the joins to `int__jsr__launch_sites` would break the bouncer's join limit (LIN-06) and its rule
  against rejoining upstream models (LIN-07).
- The tests fail if "At sea" comes back, if a sea site has no country, or if a named sea country has no key. Another
  test fails when one country key carries two names. There are unit tests on both models, using rows shaped like
  GCAT's files.
- **Effect on suborbital sites:** 23 Soviet meteorological rocket cruises run by AANII (Arctic and Antarctic Research
  Institute, 1968–1991) read "Russian Federation", because GCAT keeps AANII as one phase with `StateCode` RU. Their
  `site_state` still says USSR. They are suborbital, so the orbital launch counts on the Launches pages don't change.
- The app's sample data (`tests/app_data`) was edited the same way: the three Sea Launch satellites, and the "At sea"
  launch counts merged into United States (1999–2014) and China (2026).

## Revisit when

- A sea site with orbital launches resolves to "Unknown" (watch the `Unknown` count in `int__jsr__launch_sites`).
- GCAT splits an operator into phases with different states, as could happen with AANII. Then the operator's phase at
  the time of launch would matter, and the rule would need a launch-time join.
- A launch-level country field (option C) is planned, for example for an agency-country breakdown.
- A new sea operator is a multinational organisation (IGO) that doesn't resolve to a country. In that case it falls
  back to the site's state, which may not be wanted.

## Related

- 2026-10-25 site-country rule (dbt migration plan §15.1; column definitions batch 8 #20 and #39, batch 10 #1).
- D-086 decisions 6 and 12: GCAT states shown by their ISO country name (`int__xsrc__geo_state_country`,
  `int__xsrc__geo_state_name`).
- D-109 Explore Launches pages, which show launch-site country.

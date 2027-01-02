# Third-party notices

SatTrack's own code is AGPL-3.0-only (see [NOTICE.md](NOTICE.md) and [LICENSE](LICENSE)). It uses the software,
fonts, pictures and data below, each under its own licence. Those licences are not changed by SatTrack's. Where a
licence asks for its text or a notice to travel with the files, the "Licence text" column says where it is.

Checked 13 Dec 2026 (the data table: 27 Dec 2026) against `vendor/cesium.lock`, `vendor/shell/`, `assets/`, `pyproject.toml`,
`pipeline/pyproject.toml`, the Sources page (`app/core/sources.py`, `app/layouts/layout_pages.py`) and the ROADMAP's
"Licensing & attribution checklist". Update this file in any PR that adds, removes or upgrades one of them.

## Sent to the browser (distributed with the site)

| Component | Version | Licence | Copyright / credit | Licence text |
|---|---|---|---|---|
| [CesiumJS](https://cesium.com/platform/cesiumjs/) | 1.147.0 | Apache-2.0 | Copyright 2011-2026 CesiumJS Contributors | `LICENSE.md` and `ThirdParty.json`, extracted with the build into `static/vendor/cesium-1.147.0/` by `vendor/fetch.py` and served beside it. Cesium's npm package has no separate NOTICE file; its `LICENSE.md` holds the Apache-2.0 text and the third-party notices. |
| Libraries bundled inside CesiumJS's `index.js` | as listed in `ThirdParty.json` | MIT: tween.js, Autolinker.js, bitmap-sdf, grapheme-splitter, jsep, Knockout, Knockout ES5 plugin, KTX-Parse, mersenne-twister.js, meshoptimizer, NoSleep.js, pako, rbush, urijs. BSD-3-Clause: zip.js, protobuf.js. ISC: earcut, kdbush, topojson-client. Apache-2.0: basis_universal, draco3d, LERC, DOMPurify (DOMPurify is dual-licensed MPL-2.0 or Apache-2.0) | Each project's authors | Cesium's `LICENSE.md` ("Third-Party Code") and `ThirdParty.json`, shipped as above |
| Modification to CesiumJS | | Apache-2.0, section 4(b) | SatTrack changes one line of `index.js` at build: Knockout's `(0,eval)("this")` becomes `globalThis` (D-041), recorded in `static/vendor/manifest.json` | This notice is the "prominent notice" of the change |
| Natural Earth II imagery (shipped with CesiumJS; the front page's copy is `static/home/earth.jpg`) | as in CesiumJS 1.147.0 | Public domain | Natural Earth, naturalearthdata.com | None needed; credited on the Sources page |
| [satellite.js](https://github.com/shashwatak/satellite-js) | 7.1.0 | MIT | Copyright (C) 2013 Shashwat Kandadai, UCSC Jack Baskin School of Engineering | `LICENSE.md`, extracted into `static/vendor/satellite.js-7.1.0/` by `vendor/fetch.py` |
| [Bootstrap](https://getbootstrap.com/) CSS | 5.3.8 | MIT | Copyright 2011-2025 The Bootstrap Authors | `vendor/shell/LICENSE-bootstrap.txt`; the licence header is kept in `assets/01_bootstrap-5.3.8.min.css` |
| [IBM Plex Sans](https://github.com/IBM/plex) font (from `@fontsource-variable/ibm-plex-sans` 5.3.1) | 5.3.1 package | SIL Open Font License 1.1 | Copyright 2019 IBM Corp. | `vendor/shell/LICENSE-ibm-plex-sans.txt` |
| Sea ice, a typical March (`static/ice/sea-ice-march.png`, made by `vendor/sea_ice.py`) | 36 March days, 2013 to 2024 | Free to use with citation: "freely, openly, and fully available to use without restrictions, provided that you cite the data" (NASA's catalogue entry for AU_SI12, read 2 Jan 2027) | Meier, W., Markus, T. and Comiso, J. (2018), AMSR-E/AMSR2 Unified L3 Daily 12.5 km Brightness Temperatures, Sea Ice Concentration, Motion & Snow Depth Polar Grids, Version 1. NASA National Snow and Ice Data Center Distributed Active Archive Center, doi:10.5067/RA1MIJOYPK3P. "We acknowledge the use of imagery provided by services from NASA's Global Imagery Browse Services (GIBS), part of NASA's Earth Science Data and Information System (ESDIS)." | None needed; citation and acknowledgement kept on the Sources page |
| NASA Deep Star Maps 2020 (the sky, `static/sky/nasa-1k`, `nasa-2k`) | 2020 | Public domain (NASA media, see note 1) | NASA/Goddard Space Flight Center Scientific Visualization Studio, https://svs.gsfc.nasa.gov/4851 | None needed; credit kept on the Sources page |
| NASA Black Marble 2016 (city lights, `static/lights/`) | 2016 | Public domain (NASA media, see note 1) | NASA Earth Observatory, Black Marble 2016 (image record 144898) | None needed; credit kept on the Sources page |
| Five photographs of objects that re-entered (`static/reentries/`) | 1974 to 2008 | Public domain (NASA media, see note 1) | NASA: SL4-143-4706 (Skylab), 6761059 (an S-II stage), STS081-330-002 (Mir), STS037-99-056 (Compton), ISS016-E-034177 (Jules Verne) | NASA image archives; resized, each credited beside the picture |
| Four pictures on the What satellites do pages (`static/uses/`) | 1995 to 2022 | Public domain (NASA media, see note 1) | GSFC_20171208_Archive_e000523 (NOAA/NASA GOES Project), GSFC_20171208_Archive_e001371 (NASA Earth Observatory/USGS), PIA12110 (NASA/JPL/STScI Hubble Deep Field Team), iss067e359828 (NASA) | NASA image archives; resized, each credited beside the picture |
| Moon texture (`static/sky/moon.jpg`) | from CesiumJS | Apache-2.0 | CesiumJS's `moonSmall.jpg`, CesiumJS Contributors | Covered by Cesium's `LICENSE.md` |
| [AG Grid Community](https://www.ag-grid.com/) (inside `dash-ag-grid`'s bundles; the Enterprise chunk the package also carries is never loaded, D-105) | 34.3.1 (ag-grid-community, as bundled by dash-ag-grid 34.3.0) | MIT | AG GRID LTD (the dash-ag-grid wrapper: Plotly Technologies Inc.) | Inside the installed `dash-ag-grid` package (see note 2) |
| Dash's own front-end bundles (React, React DOM and Dash's components, served by the installed `dash` and `dash-bootstrap-components` packages) | per `uv.lock` | MIT (Dash, React), Apache-2.0 (Dash Bootstrap Components) | Plotly, Inc.; Meta Platforms, Inc. and affiliates; Faculty Science Ltd | Inside each installed package (see note 2) |

## Python packages (installed from PyPI, not vendored)

Installed at build time by `uv sync --locked`; nothing is copied into the repo. Licences as declared on PyPI.

**App** (root `pyproject.toml`, runs on Heroku):

| Package | Licence |
|---|---|
| boto3 | Apache-2.0 |
| brotli | MIT |
| dash | MIT |
| dash-ag-grid | MIT |
| dash-bootstrap-components | Apache-2.0 |
| flask-compress | MIT |
| gunicorn | MIT |
| jsonschema | MIT |
| numpy | BSD-3-Clause (with 0BSD, MIT, Zlib and CC0-1.0 parts) |
| pandas | BSD-3-Clause |
| plotly | MIT |
| sgp4 | MIT |

Development and test tools (never deployed): pytest (MIT), black (MIT), flake8 (MIT), mypy (MIT), playwright
(Apache-2.0).

**Pipeline** (`pipeline/pyproject.toml`, runs in GitHub Actions, never deployed with the app): boto3 (Apache-2.0),
brotli (MIT), dbt-oss (Apache-2.0), dbt-core-experimental-parser (Apache-2.0), duckdb (MIT), geonamescache (MIT),
jsonschema (MIT), pycountry (LGPL-2.1-only, see note 3), requests (Apache-2.0), dbt-charts (Apache-2.0), dbterd (MIT),
pyyaml (MIT), dbt-bouncer (MIT), pytest (MIT).

## Data (not software; each publisher's terms apply)

The code's licence does not cover any data. These rules are already in the app and in CLAUDE.md:

| Data | Publisher | Terms and required credit |
|---|---|---|
| Orbits (GP element sets), the list of tracked objects, object type | USSPACECOM via Space-Track.org | Space-Track user agreement. Cite "USSPACECOM via Space-Track.org" wherever Space-Track fields are shown, with the caution: "Public element sets must not be used for conjunction (collision) assessment." |
| Owners, operators, launches, missions, status | GCAT, the General Catalog of Artificial Space Objects (J. McDowell, planet4589.org) | CC BY 4.0. Cite "GCAT (J. McDowell, planet4589.org)". |
| Constellation, satellite system and space station groups | CelesTrak (Dr T.S. Kelso) | CelesTrak's usage policy. Credit "CelesTrak (Dr T.S. Kelso)" wherever shown (D-026, D-043, D-047). |
| Time zones (Passes page) | IANA Time Zone Database | Public domain |
| Place names (Passes page) and country outlines (Explore maps) | Natural Earth | Public domain |
| Magnetic declination (Look now) | NOAA NCEI, World Magnetic Model (WMM.COF) | Public domain (US government work) |
| Re-entry forecasts (TIP messages) | USSPACECOM via Space-Track.org | As for orbits above. |
| Orbit history, 1 Jan to mid-Nov 2026 (Orbit changes pages only) | USSPACECOM via Space-Track.org, retrieved through the IAU CPS SatHub SatChecker | D-096: SatChecker's credit and acknowledgement, word for word, wherever shown (`app/core/sources.py`). |
| Upcoming launches | Launch Library 2 (The Space Devs) | Credit "Upcoming launches: Launch Library 2 (The Space Devs)" with the fetch time (D-118). |
| US satellite filings | US Federal Communications Commission (FCC) public notices | US government work: no copyright in the US (17 U.S.C. 105). No reuse statement specific to these notices was found. Credit "Satellite filings: US Federal Communications Commission (FCC)" (D-140). |
| Radio frequencies | SatNOGS DB | CC BY-SA 4.0. Kept in a file of its own (D-126, D-128). |
| Amateur radio status reports and names | AMSAT, https://status.amsat.org | CC BY 4.0. Counts and times only (D-126). |
| Country names | ISO 3166, through the pycountry package | LGPL-2.1-only (note 3). |
| Country name matching, and the country a launch site is in | GeoNames, through the geonamescache package | CC BY 4.0. |

## Notes

1. **NASA media.** NASA's media usage guidelines say NASA material is generally not subject to copyright in the
   United States and ask for NASA to be credited; NASA's name and logo may not be used to imply endorsement.
2. **Dash's bundles.** Dash serves React and its component bundles from the installed packages; their licence files
   are in those packages, not in this repo. Not audited file by file.
3. **pycountry (LGPL-2.1-only)** runs only in the pipeline, as an unmodified library imported at run time. It is not
   distributed with the app.

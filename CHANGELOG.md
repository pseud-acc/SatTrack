# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## How versions work

Every merge of app files to `main` goes live on www.sattrackapp.com at once, so a change is released the moment its
pull request merges. Each pull request that changes what visitors see or use therefore sets its own version (D-089).
There is no `[Unreleased]` section: nothing in this file is waiting for a release. Work a visitor would not notice
is listed by date, without a version, under [Maintenance](#maintenance) at the end of this file.

**The branch prefix says what the pull request does to the version:**

| Prefix | Use it for | Version | Example |
|---|---|---|---|
| `feature/` | Something new that visitors can see or use | MINOR: 2.3.0 → 2.4.0 | `feature/satellite-pass-predictor` |
| `fix/` | A correction to something visitors see or use | PATCH: 2.3.0 → 2.3.1 | `fix/csv-export-encoding` |
| `major/` | A change that breaks links, downloads or data that people rely on | MAJOR: 2.3.0 → 3.0.0 | `major/new-link-format` |
| `docs/`, `test/`, `chore/`, `refactor/` | Nothing a visitor would notice: documentation, tests, upkeep, dependency updates, tidying code, and pipeline, infrastructure or CI work with no effect on the site | None: one line under Maintenance | `chore/update-ci-pins` |

**A `feature/`, `fix/` or `major/` pull request:**

1. Sets `version` in `pyproject.toml` to the next number for its prefix, counted from the version on `main`, and runs
   `uv lock` so `uv.lock` carries the same number.
2. Adds a new heading at the top of the list below, `## [x.y.z] - YYYY-MM-DD`, with its entries under `### Added`,
   `### Changed`, `### Fixed` or `### Removed`, written for a visitor in plain English.
3. Is checked by CI (`version / version + changelog` in `pr.yml`, rules in `.github/scripts/version_check.py`): the
   number is the right step up from `main`, the top heading carries that number and a real date, and there is no
   `[Unreleased]` heading. The check applies when the pull request changes files that reach the app, which a
   version number always does.

**The date** is the day the pull request merges, which is the day the change goes live. Write the day you expect to
merge. If it merges on a later day, change the date in the last push before merging; CI warns (without failing) when
the date is not today's. A date that was missed is left as it is: the footer's build stamp always gives the exact
commit and day that is live.

**When two open pull requests pick the same number**, the first to merge keeps it. The second can't merge until its
branch is up to date with `main`; once it is, the check fails because its number is no longer a step up. It takes the
next number, moves its heading above the one that just merged, sets the date, and pushes again.

**Pull requests that set no version** (`docs/`, `test/`, `chore/`, `refactor/`, and pipeline, infrastructure or CI
work that visitors won't notice) add one line at the top of the [Maintenance](#maintenance) list at the end of this
file: `- YYYY-MM-DD: what was done (#PR number)`, dated the day it merges, newest first. They add no version and no
`## [x.y.z]` heading, and a Maintenance line never stands in for one. The version headings stay the visitor's list:
anything that reads this file for "what's new" reads those and stops at Maintenance. Dependabot's own pull requests
add no line; their commits on `main` are the record. If a pull request without a version turns out to change what
visitors see, it is a `fix/` or a `feature/`: rename the branch and set a version. The same goes for a pipeline
change that visitors will notice (new or corrected data on the site): it is a `feature/` or `fix/` and sets a version
like any other.

The site's footer shows the version and the build ("SatTrack v2.3.0 · build 44b7c7b · 12 Dec 2026"). The version is
the newest heading below; the build is the exact commit that is live, which also moves when a pull request without a
version is deployed.

## [2.61.2] - 2027-01-02

### Fixed
- **Pages with yearly figures no longer drop to 0 in the first days of a year.** On 1 January a satellite came down before anything had been launched in 2027, which
  opened the new year in our figures with no counts in it, and the pages read that as zero. Nothing had really changed. What was wrong, and what it says now:
  - **Fleets and operators:** SpaceX had 0 working satellites, now 11,087; the National Reconnaissance Office had 0, and 343 fewer "this year", now 343 and no change.
  - **Every operator:** 0 operators with a working satellite, now 747. The table of the largest operators is back in order, and the yearly charts and downloads are right.
  - **Countries:** the United States had 0 satellites in orbit "now", now 14,279.
  - **Operators and missions:** communications satellites had 0 in orbit "now", now 16,187.
  - **Orbits:** low Earth orbit had "gained -14,733 objects since 2019"; it gained 14,416.
  - **Junk:** "Junk grew to 0 objects", now 17,255.
  - **Constellations:** the chart of how they have grown had gone, and is back. **Satellite systems:** "JPSS added -2 working satellites", now BeiDou's 34 more.
- **Launches** gave 2026's 311 launches as "so far this year". It now says "in 2026" until the first launch of 2027 is listed.

## [2.61.1] - 2027-01-02

### Fixed
- **Re-entry pages: choosing an object always brings its card into view.** If the move to the card is cut short, the page now finishes it, unless you have
  started to scroll, touch or type yourself.

## [2.61.0] - 2027-01-02

### Added
- **Planned fleets, a new page under Fleets**: the satellite fleets companies have put before the US regulator, one bar each on one ruler, with everything
  working today marked on it. Press a fleet for the regulator's or the company's own words, and where the request stands.
- **On a fleet's page**, a picture to scale of what flies now, what it is allowed to launch and what it has asked for, where its US filings say: Starlink, Amazon Leo and Globalstar, for example.
- **On the Fleets page**, US filings on each fleet's row, and the companies that have asked for a fleet but have none flying. A switch hides them, on every Fleets
  page alike.

## [2.60.0] - 2027-01-02

### Added
- The Arctic has its ice. Every globe, and the maps on the Tracker and Passes, now show sea ice round both Poles, where there was only blue water. It is a
  typical March, measured from space by NASA's record for 2013 to 2024, not today's ice. In the Arctic winter it looks grey, because the Sun isn't up there.

## [2.59.2] - 2027-01-02

### Fixed
- **Re-entered objects: choosing a big object shows the whole of its card.** When the card's photo loaded while the page was still moving, the page could stop
  with the top of the card behind the menu bar.

## [2.59.1] - 2027-01-02

### Fixed
- **Filters in the satellite list stay as you set them.** If you typed in, cleared or changed a column's filter soon after another one, the list could go
  back to how it was before.

## [2.59.0] - 2027-01-01

### Added
- **US satellite filings, a new page in Data**: what companies have asked the US regulator (the FCC) for permission to launch or change, in the FCC's or the
  company's own words, and what was decided. Search it, or narrow it by company, kind of filing, outcome or year.
- Three buttons show all filings, those about fleets, or those about a single satellite. When a filing doesn't say which it is, the page says so.
- When the FCC has withdrawn an order and issued it again, the list names the one in force, with the day of the first decision and of the new version.
- **Download or use in code** gives every filing, or only the ones you have on screen, as a spreadsheet file or JSON.

## [2.58.0] - 2027-01-01

### Added
- **Re-entries has a page of its own**: the next object due to fall back to Earth, with when it is expected and how far out that could be, then the
  way to everything coming down soon, every re-entry since 1957 and the numbers. It reads in full without scripts.

### Changed
- Coming down soon is now at `/re-entries/soon`. Old links still work.

## [2.57.1] - 2026-12-31

### Fixed

- **Worth looking up lists only what you can see with just your eyes.** Two tiny satellites released from the space station, DUPLEX and KNACKSAT-2, were listed with the station although they need a telescope.
- **Removing a filter from the satellite list works every time.** If the list updated at the moment you pressed a filter's remove button, or Clear all, the press could do nothing.

## [2.57.0] - 2026-12-31

### Changed
- **The menu is arranged by subject**: Tracker, Passes, Launches, In orbit, Re-entries, What satellites do and Data. Launches and Re-entries each open
  their own pages; fleets, space stations, close passes, orbit changes and space junk are under In orbit.
- **Launches has a page of its own**: the next launch with its countdown, then the way to what is coming up, every launch since 1957, rockets and
  failures, and what launches left in orbit. It reads in full without scripts.
- **In orbit** is the new name of the History page. It now also leads to fleets, space stations, close passes and orbit changes.
- On a tablet, What satellites do is in **More**. On a phone, More holds it with Radio satellites and Data.
- Page addresses now sit under their subject, for example `/launches`, `/re-entries` and `/in-orbit/junk`. Old links and bookmarks still work: each
  goes to its new address.

### Fixed
- A menu's list, and the search's suggestions, no longer open behind the question about analytics on a first visit.

### Removed
- The Events page. Everything on it is now reached from Launches, Re-entries and In orbit.
## [2.56.1] - 2026-12-31

### Changed
- **A re-entry's page** now always says how big the object was. Its size is listed under "What it was", and "Not recorded" shows where the catalogue gives
  no weight or size. The ⓘ beside the weight says which weight it is: without fuel where the catalogue gives one, otherwise at launch.
- **Fleet pages name the US regulator**: the FCC, the Federal Communications Commission. A fleet's page that lists licence decisions now says so in its title
  and description, and the Fleets page says which decisions link to the FCC's own documents.
- **Sources** now lists the FCC, for US licence decisions and satellite filings, and NASA, for the photographs.

### Fixed
- **On the narrowest phones (320 px wide)** the tracker's Filter sheet now opens tall enough to show Object type whole, and the tables on fleet
  pages fit the screen instead of scrolling sideways.
- The Data page's title and description now say what you can download: every object, re-entries and close passes, free.

## [2.56.0] - 2026-12-31

### Added
- The download of US satellite filings (`/data/fcc_filings.json`) now covers every satellite filing in the US regulator's own filing system
  since 1960, not only those in its 2026 notices: who filed, what they asked for in their own words, the kind of request, whether it is for
  a geostationary orbit, the radio bands and services, where the filing stands and its dates. Each record says when it was last read. The
  history arrives over about four days. Source: FCC, International Communications Filing System (ICFS).

### Changed
- In that download, a filing that no 2026 notice names has an empty list of notices and no satellite count: the regulator's filing system
  holds no count, and none is guessed.

## [2.55.0] - 2026-12-31

### Added
- The front page counts down to the next launch: the time left is the story's heading and its line in the list, in seconds during the last hour. With only a day
  known nothing counts down, and once the time has passed the page says so.

## [2.54.0] - 2026-12-31

### Added
- **What satellites do**: a new page in the menu. Choose finding your way, the weather, calls and internet, watching the land, looking into space or living up
  there, and a live globe shows the satellites that do it. Each has its own page, with why they fly where they do and up to five satellites to find.
- **How many navigation satellites are above you now**, how far away the highest four are, and how long their signals take to arrive.
- **Who it's for**, at the foot of every page: a short guide for journalists, skywatchers, teachers, researchers, radio amateurs, developers and the curious. Each
  says what you get, who it comes from and where to start.
- **Figures journalists can quote**: a sentence, its date and its source, copied with one press.

### Changed
- The front page now offers the six uses: under the button on a computer, in a row to swipe under the globe on a phone.
- On a phone, Tools and Data are now in **More**, the last tab.
## [2.53.1] - 2026-12-31

### Changed
- Every launch opens on the current year, marked "so far", instead of the last whole year.

### Fixed
- Every launch leaves no gap beside the month when the data has no flight paths to play.

## [2.53.0] - 2026-12-30

### Added
- Every launch since 1957: search by mission, satellite, rocket, site or date, filter by country, launch site, rocket, purpose and outcome, and
  watch the launches climb from the globe. The list matches the globe, can be grouped four ways, and downloads as a CSV file.
- A page for every launch: the rocket and pad, who launched it, what it carried, what became of each object, and where those still up are now.
  Failed launches say why, how high they got and when that rocket flew again.

### Changed
- Launches is one subject with four tabs: Coming up, Every launch, Rockets and failures, Left in orbit.
- Rockets and failures has a page of its own. Each flight and failure there links to its launch's page.
- "Who launched the most" moved from History's Launches page to a second view of Every launch. The old address leads there.

### Fixed
- Launches each year now count every launch that set off for orbit or beyond, so the yearly totals match the list of launches (2025: 329, not 324).

## [2.52.1] - 2026-12-30

### Added
- "Skip to content": press Tab on any page and the first stop is a link past the menu.
- The tracker has a heading, in a small line above the globe. The globe and the flat map now describe themselves to screen readers.
- What each page says while it loads, and to search engines and assistants, now explains its globe, pictures and tools, and says that the code
  is open source and the site independent.

### Changed
- Every page marks its main part, so a screen reader can jump straight to it.
- The menu arrows and the SatTrack name have a larger area to press. They look the same.
- The links shown while a page loads are the menu's own, in the same groups.

### Fixed
- Search suggestions stayed open over the page after Tab moved on from the box.
- "Zoom" on the Passes map, and other buttons that can't be used yet, are easier to read.
- The tracker's Globe, Flat map and List buttons show a clear outline when reached by keyboard.

## [2.52.0] - 2026-12-30

### Added
- A page for every re-entry, forecast or past, that no longer disappears once the forecasts stop: what it was, when and where it came
  down, how the forecast narrowed, and every message sent about it in the past 12 months.
- Re-entered objects goes back to 1957: search every year, filter by type, weight, owner and how it came down, and group the list four ways.
- The biggest objects to come down, on a map with a card for each, and a search over all of them.
- Falls that Space-Track has confirmed and the catalogue hasn't listed yet are shown, marked "Awaiting catalogue entry".
- Coming down soon: pick a city to see which paths pass over it. The choice isn't saved or sent anywhere.

### Changed
- Coming down soon, Re-entered objects and In numbers are one subject with the same tabs on each page.
- Both re-entry pages start with why it matters and how sure the forecasts are. Pressing a row shows that object, and only its path, on the map.

## [2.51.0] - 2026-12-30

### Added
- SatTrack's own count can include how often a few actions are used, such as following a satellite, finding passes or downloading a list. Only the
  action is counted, never what you typed or picked, or where you are. The Privacy page says so whenever the count is on.

## [2.50.1] - 2026-12-30
### Fixed
- The site holds less in memory, so pages should slow down less often when it is busy. No page or download changes.

## [2.50.0] - 2026-12-30

### Added
- SatTrack now asks before using Google Analytics. Until you say yes, nothing is sent to Google and no cookie is set. "No thanks" is
  remembered, and cookies left from before are deleted.
- A privacy page, linked at the foot of every page: change your choice there, and see what stays in your browser and what the server handles.

### Changed
- Google no longer sees the part of a page's address that can hold a place, and its advertising features are off.
- SatTrack's own log no longer keeps visitors' addresses or browser details.

## [2.49.1] - 2026-12-30

### Changed
- 2.49.0 is undone: Google Analytics and its cookies are back, and the privacy page and the shorter server log are gone for now. A version
  that asks before Google Analytics loads, with a privacy page, is being built.

## [2.49.0] - 2026-12-30

### Added
- A privacy page, linked at the foot of every page: what is counted, what stays in your browser, and what the server and its hosting company
  handle.

### Changed
- SatTrack's own log no longer keeps visitors' addresses or browser details.

### Removed
- Google Analytics and its cookies. SatTrack now sets no cookies and no page contacts another site. Cookies it left behind earlier are
  deleted when you next open a page.

## [2.48.1] - 2026-12-30
### Fixed
- Search engines are now told about every page: the sitemap had left out Close passes, both re-entry pages, Orbit changes, Orbit history
  and the Data section. It now follows the menus, so a new page cannot be missed.

## [2.48.0] - 2026-12-29

### Added
- Which rockets are most reliable: step through every flight of a rocket, or press or drag along its line of flights, to see when and
  where it left from, what it carried and how it went. One press narrows the flights to those that failed.

### Changed
- A rocket's card keeps its overall record at the top and one flight at a time in its own panel below. Its failures are stepped through
  there instead of listed, with a button to the picture of every failure, and its versions open on a press. The card now leads with
  its first and latest flights, and says plainly what its failure rate is compared with.

## [2.47.0] - 2026-12-29

### Added
- Upcoming launches: a start that says why launches matter, what a launch has to do and how firm the dates are.
- Upcoming launches: filter by what a launch is for, such as human spaceflight, and by rocket. The two work together and show counts.
- Upcoming launches: press a launch site on the globe to open its next launch, then step through the rest from there.
- Upcoming launches: what is on board, with an estimate of how many satellites where past flights allow one, and why no path is drawn when there isn't one.
- Which rockets are most reliable: the record of every rocket that flew in the past two years, drawn to scale, with its flights, failures and versions.
- Every failed launch since 1957: how high each got and what went wrong, in the words of GCAT, Jonathan McDowell's catalogue. Step
  through them, search them or copy them as a table.

### Changed
- Upcoming launches: one list in date order beside a larger globe, in place of one launch at a time and then month by month.

## [2.46.0] - 2026-12-29

### Added

- A new way into Fleets. One globe lights up the satellites of the group you're looking at, and pointing at any fleet in the list lights up that fleet alone, at once.
- Short answers at the top of the Fleets page: why fleets matter, what a constellation, a satellite system and an operator are, how we group them, and what each fleet's page holds.
- A search across every constellation, satellite system and large operator, by name, country, company or job.
- Filters by what a fleet does, such as internet, navigation or weather, and by whether an operator is a company, a space agency or government, or a military. The operator filter appears after the next data update.

### Changed

- Each fleet on the Fleets page now says what it's for and who runs it. The sortable tables are still there, under each list.
- The globe on every fleet's page appears sooner.

## [2.45.1] - 2026-12-29

### Fixed
- Coming down soon: the page counts only the forecasts still open, and "the next" is always one still ahead. Objects past their
  forecast time without a confirmed re-entry have a list of their own, which says when one was seen still in orbit. The front page,
  Events and History use the same count.

## [2.45.0] - 2026-12-28

### Added
- Fleet pages with depth: every constellation and satellite system, and the largest operators, have a full page, one section at a
  time: growth and plans, above you, orbits, coverage, launches, risks, how it compares, its story, its satellites and
  the figures to quote.
- All 50 operators listed on Fleets open the new design. One with nearly all its satellites in a single fleet, such as SpaceX, gets a
  short page that leads to that fleet, and one with no public orbits, such as the NRO, says so.
- A drop-down at the top of these pages goes straight to any other fleet, in the section you are reading.
- Growth and plans: the fleet since its first launch, our estimate of where it is heading, its licence deadlines and every
  regulator decision, each with its source.
- Above you: how many are over your place now and through the next day, all six internet networks side by side, when they
  catch the sunlight, and trains of new satellites. It always links to Passes.
- Orbits: a globe drawn to scale for each layer, and what a tilt and a plane are, in three steps.
- Orbits: the heights each fleet was approved for or designed to use, against where its satellites fly now, one tilt at a time.
- Launches: watch the fleet build launch by launch, with what went wrong.
- Risks: a day of close passes above the Earth. Press a cross to find its row, or a row to find its cross.

### Changed
- The daily chart, downloads and citations moved to "Use the figures" on these pages. Old links still open them.

## [2.44.0] - 2026-12-28

### Added
- Close passes: every pass is now drawn by its real height above the Earth, from pole to pole. One press switches to the
  globe, which is now larger and shows each pass at its real height.
- Close passes: "What is passing what?" gives the number for each of the three pairs and picks them out in the picture
  and the list, down to kinds such as a working satellite and debris.
- Close passes: new filters for one fleet and for pieces of the 2007 and 2009 crashes, a find box for every window, and a
  download of the list (CSV) for up to seven days.

### Changed
- Close passes: the page starts with one card on why close passes matter, how we find them and how sure we are, a tab each.
- Close passes: a pass pressed in the picture or the list opens its card right beside the picture (under it on a phone).
  From the list, the page moves up to it, with a way back to the row.
- Close passes: the page opens on every pass of the day. The list starts with those that stay close even with their
  uncertainty added, in place of hiding the less certain ones.

## [2.43.0] - 2026-12-28

### Added
- Every page now says what it is, why it matters and how it works while it loads, instead of "Loading...". Search engines, link previews and assistants that don't run scripts can read it too, and so can visitors with JavaScript switched off.
- Each page has its own title in the browser tab, its own description, and its own preview when shared.
- `/llms.txt`: a short plain-text guide to the site's pages.

### Fixed
- An address the site doesn't have now says so, with ways back, instead of showing the front page.
- The footer no longer shows at the top of the page for a moment while a page loads.

## [2.42.0] - 2026-12-27

Fleets: see how a constellation, system or operator grew day by day.

### Added
- A download of every day's figures behind the chart (CSV).

### Changed
- **Over time is now by day, as running totals**: satellites launched so far, above those in orbit, working and not. Point at or
  tap any day to see its figures and what was launched or came down. The year-end figures are still there as a table.

## [2.41.2] - 2026-12-27

### Fixed
- The front page's globe no longer shows a bare Earth for a moment before the full globe appears.

## [2.41.1] - 2026-12-27

### Fixed
- Sources lists everything SatTrack uses today. Added: re-entry forecasts, launch and re-entry history, the source of
  2026's orbit history, country names, and AMSAT's licence. Each source now has its own card.

## [2.41.0] - 2026-12-27

Upcoming launches, redrawn: each launch on a live globe, with where it's likely heading.

### Added
- **The next 30 days one launch at a time**: a live countdown, the launch site on the globe and, for most launches, the
  orbit it's likely to reach. When no path is drawn, the page says why.
- **Add to calendar**: a calendar entry for any launch in the next 30 days with a set time, with a reminder half an hour before lift-off.
- What each launch is for, such as communications or Earth science.

### Changed
- Later launches are month by month beside a globe of their launch sites. Choose a month to see what goes up and from where.
  Launches without a month yet are together at the end.

### Fixed
- Events: the icons beside each kind of event show again. They had gone blank with the new front page.

## [2.40.0] - 2026-12-27

A new front page: the live globe turns to show you what's happening up there, one short story at a time.

### Added
- **Eight stories on the globe**, in four sections: Right now, Coming up, Near you and So far. Scroll through them or pick
  one, and the globe turns to show it: the next launch, the closest pass, what's coming down next, where the space
  station can be seen from now, the satellites you can hear, and orbit filling up since 1957.
- **Fleets on the globe**: see the lanes OneWeb flies in, Starlink's shell and each GPS satellite's own path.
- The first story says how many of the objects up there still work, how many are dead satellites and how much is junk.
- Upcoming launches data now includes the launch pad's latitude and longitude.

### Changed
- The front page's globe shows every object the tracker does, not only working satellites, with the Milky Way, the Sun and
  the Moon as before.
- On a phone the globe stays in view while the stories scroll beneath it.
- The three cards under the globe are gone; their figures are in the stories.

## [2.39.0] - 2026-12-27

Radio satellites: a new page under Tools that shows which amateur radio satellites are working, where to tune, and when
they next pass over you.

### Added
- **Radio satellites**, under Tools: the amateur satellites, the ones people have heard most recently first, each with
  the frequency to listen on and its next pass over your place. Open one to see how high the pass climbs, which way to
  look, and the frequencies to listen and transmit on from start to end, allowing for the satellite's motion (Doppler).
  A satellite that never sets, such as QO-100, shows where to point a fixed dish.
- **All signals**: every signal SatNOGS DB records on the satellites SatTrack follows, amateur or not, and **Above me
  now**: only the satellites in your sky at the moment. Search by name or catalogue number, or filter by kind of signal
  and by the frequencies your radio covers.
- **Remind me** saves the pass to your calendar with its frequencies in it.
- Satellite pages have a **Radio** section with every recorded signal, and the tracker's card says when a satellite
  carries amateur radio.
- Your place is worked out and used only in your browser. It is never sent to SatTrack.

## [2.38.0] - 2026-12-26

### Added

- **Three new open datasets about satellite radio**, on the Data pages and in the open API, ahead of the amateur radio
  pages: `transmitters`, every active radio signal SatNOGS DB records on the satellites SatTrack follows (CC BY-SA 4.0);
  `amateur_reports`, how often and how recently AMSAT's volunteers heard each amateur satellite over the last 30 days; and
  `amateur_names`, the names radio operators use, such as SO-50 for SAUDISAT 1C.
- **The Sources page credits SatNOGS DB and AMSAT.**

## [2.37.0] - 2026-12-26

Missions and operators now opens with what the working satellites are for, then shows who runs them, now and over time.

### Added
- Missions and operators, Over time: a switch between By mission and By operator type. By operator type shows
  commercial, defence, civil, and academic and non-profit operators' satellites every year since 1957, in orbit or
  launched each year. "Get this data" and the page's address follow the switch.

### Changed
- Missions and operators, Over time: each mission has the same colour as on the Now tab, and the sentence at the top
  compares shares of the satellites in orbit now and ten years ago.
- Missions and operators: the summary at the top splits the working satellites by mission, as one strip with a card per
  mission (its share, satellites and operators). It replaces the split by kind of operator, which the grid below
  already gives.
- In the grid, each kind of operator has a heading band in its colour, with its share of the working satellites. The
  totals row at the bottom is gone, as the cards at the top now give those figures. The largest dots are a little
  smaller, so they keep clear of the lines around them.

## [2.36.1] - 2026-12-26

The tracker's Speed button stays in the time bar when you fast-forward, and the home page's Jump to links fit on one
line on phones.

### Fixed
- Tracker time bar: playing at 100× or 1000× away from live, the Speed button no longer drops below the player row.
  The speed is shown once, on the Speed button (it was also repeated in "x ahead of now · estimated"), and on laptops
  and tablets the row never wraps: when room is short, the "ahead of now" words take a second line in their own space.
  A speed lowered by the device's keep-up guard shows on the button in the warning colour, with the speed asked for in
  its tooltip.
- Home page on phones: the Jump to links (ISS, Hubble, Tiangong, Starlink) sit on one line; on narrow phones they were
  split over two.

## [2.36.0] - 2026-12-25

Five more History pages have an Over time tab: Orbits, Space junk, Re-entries in numbers, Constellations and
Satellite systems.

### Added
- Orbits, Over time: how each orbit band's share of everything in orbit changed since the first years of spaceflight,
  with the total under it, and each band's own growth in small charts. Two chips switch between everything in orbit
  and working satellites, and every title, figure and sentence on the card changes with them.
- Space junk, Over time: inactive satellites, rocket bodies and debris in orbit each year; debris added and come down
  each year; and how much of each orbit band is junk. Numbered marks show the break-ups that left the most catalogued
  pieces (point at, tap or tab to one for its name, owner and pieces still in orbit), with the list under the chart.
  They come from a new published dataset, `debris_breakups`: debris from one launch that broke off in one year,
  50 pieces or more, named after its parent as GCAT records it.
- Full history (the `satellite_lifecycle` download): every record now names its GCAT parent, `parent_jcat` and
  `parent_gcat_name` (what the object was attached to, or for debris what it broke off).
- Re-entries in numbers, Over time: what came down each year by kind, how it came down (re-entered, steered down or
  landed, each on its own scale) and what is still up from each decade's launches. These charts moved here from Now.
- Constellations, Over time: the satellites of each constellation in orbit each year, as counts and as shares.
- Satellite systems, Over time: working satellites in each navigation system and in the other systems, on one scale so
  they compare directly; each name opens the system's page.
- Space junk and Orbits: where the Now and Over time tabs count different sets (objects with a current public orbit,
  against everything recorded in orbit), a small ⓘ beside each total says why the two numbers differ.

### Changed
- The chosen chip on every Over time tab is now the site's blue.
- Orbits: on the Over time tab, "Get this data" opens the yearly history by orbit band.

## [2.35.1] - 2026-12-25

Close passes: the globe now shows every pass the summary counts, and the summary's split adds up.

### Fixed
- Close passes, ranges longer than 3 days: the globe drew only the 20 or so passes listed in the table, while the
  summary counted hundreds or thousands. It now draws every matching pass: the listed ones as crossings, as before,
  and all the others as small dots coloured by object type. A line under the globe gives the same count as the
  summary ("On the globe: all 36,289, the 24 listed below as crossings (tap one) and the rest as dots"), and it
  changes with the filter and the search, as every other count does. A month's dots add about 0.17 MB to download.
- Close passes, past ranges: the split under the dates ("158 predicted, 778 re-screened") could add up to more than
  the number of passes, because a pass with both a kept prediction and a re-screen was counted in both. The split now
  follows each row's Status, so its two parts always add up to the total ("778 re-screened, 36 predicted").

## [2.35.0] - 2026-12-24

Every History page now has a "Get this data" button that opens the data behind it in the Data section.

### Added
- History pages: a "Get this data" button at the right of the Now and Over time tabs opens the matching dataset page
  in the Data section, with the page's filter already chosen and the matching rows counted. Space junk opens the
  objects in orbit that no longer work; Missions and operators the working satellites; Countries, Launches and Orbits
  every object in orbit now; Constellations and Satellite systems their lists of groups; Re-entries in numbers the
  yearly counts of objects that came down. On a page's Over time tab the button opens the yearly history instead.

## [2.34.1] - 2026-12-24

The Orbit changes pages explain their method in plain words, without internal reference numbers.

### Fixed
- Orbit changes: "How a likely manoeuvre is found" and each satellite's "How sure" line ended with an internal
  decision number (D-092). They now just say what was measured. A new check stops decision numbers, "Decided
  (owner, ...)" lines and internal table names from reaching the pages it covers.

## [2.34.0] - 2026-12-24

A Data section, reached from the top bar's Data menu.

### Added
- /data: every dataset as a card of the same size in three groups (The catalogue, Events, History and groups), each
  with its rows, fields and a CSV download. Working satellites is a ready-made download inside the current catalogue's
  card; the catalogue includes each object's details (operator, maker, launch, mass and size).
- A page per dataset at /data/<dataset>: counts you can click to narrow the preview table, and a "Get this data"
  panel in four sections: Download (the rows that match, a CSV | JSON switch and one Download button, with the ZIP
  with definitions and every row as small links), Your link (the address of exactly those rows, with a copy button),
  Cite (a Copy citation button, the citation in its ⓘ) and Use in code.
- Each satellite's page has "Get this satellite's data" beside "Show it on the globe": it opens the same sections
  for the one object.
- Buttons on the satellite and Data pages share one size and shape (6 px corners, one line each; on a narrow phone
  they stack).
- /data/dictionary/<dataset>: what each field means, one dataset at a time, with "Find a field" and each field's
  source behind ⓘ; downloadable as CSV or JSON. The catalogue's list includes its detail fields, and marks the few
  fields only its JSON holds.
- /data/api: a three-step quick start, the address of each copy (dated copies kept for good), curl and Python
  examples; no key needed. /data/cite: how to cite, and the publishers each citation credits.
- Every Data page has a side list of the section's parts: Datasets, Dictionary, API, How to cite.
- The two catalogues side by side at the top of /data, each with its count: Objects in orbit now and Every object
  since 1957 (with how many came down to Earth); a switch above the table goes between them. A catalogue the site
  doesn't hold right now says so rather than disappearing.

### Changed
- The top bar's Data label opens the Data section (/data); its menu lists Datasets, Data dictionary and Sources, and
  the rest is a click away on the Data pages. The menu's link to the external data definitions site is replaced by
  the Data dictionary (the footer keeps it).

## [2.33.0] - 2026-12-24

### Added
- An open data API with no key: every dataset's latest file at `/data/v1/<dataset>/latest.json`, and dated copies that
  never change and are kept for good, so a citation points at exactly the data used: each run's copy
  (`/data/v1/<dataset>/runs/<YYYY-MM-DDTHHMMZ>.json`), the first run of each day
  (`/data/v1/<dataset>/daily/<YYYY-MM-DD>.json`) and the first day of each month (`/data/v1/<dataset>/monthly/<YYYY-MM>.json`).
  `/data/v1/index.json` lists the datasets, `/data/v1/<dataset>/index.json` the last 31 days' copies and
  `/data/v1/<dataset>/index/<YYYY-MM>.json` each older month's, with sizes and SHA-256 checksums; each dataset's field
  definitions are at `/data/v1/<dataset>/schema/<n>.json`. The site's own `/data/<dataset>.json` addresses are unchanged.
- Downloads as addresses, by what you want. One satellite: `/data/v1/objects/<catalogue number>.json` (its catalogue
  and detail records, whole) or `.csv` (its catalogue row), also from any dated copy
  (`/data/v1/objects/<catalogue number>/daily/<YYYY-MM-DD>.json`, `/runs/...`, `/monthly/...`). A fleet or operator:
  `/data/v1/fleets/<name>/satellites.csv` or `.json`. Any other group: filters on the catalogue's address, named as the
  file's own columns, e.g. `/data/v1/objects/latest.csv?satellite_constellation_name=Starlink&operational_status=Active`;
  a name twice means either, an empty value means no value, and a filter that can't work answers with a plain message.

## [2.32.0] - 2026-12-24

A simpler SatTrack: a top bar with five labels and a Tools menu, one search, a lighter home page and Events page, and a
tracker whose globe fills the screen.

### Changed
- The top bar: Tracker, Fleets, Events, History (the Explore pages), Tools and Data. Each label opens a page; Tools is
  the one menu, for things that work out an answer from what you give them, starting with Passes over me. On a phone
  they are six tabs along the bottom of the screen, and the Tools tab opens Passes over me straight away (on a phone
  turned on its side they stay in the top bar).
- Fleets, Events, History and Data each have a short menu beside the label: hover the label with a mouse, or use the
  small arrow beside it (keyboard or touch), for their most used pages, ending with "All …". The label itself still
  opens its page. Fleets lists Space stations and the four fleets with the most working satellites; Events lists
  Upcoming launches, Coming down soon, Close passes and Orbit changes. Phones keep plain tabs.
- The search box finds fleets (each opens its page) and pages as well as satellites, grouped Fleets, Satellites and
  Pages. Before you type it suggests the ISS, Hubble, Tiangong, Starlink and Space stations. Between 768 and 900 px
  wide it is an icon.
- "Data updated" stays at the right of the top bar at every width, shortened on narrower screens; the tracker's full
  screen covers it.
- Space stations are easy to find: a card at the top of Fleets, first in search for "ISS" or "station", and the "Space
  stations only" switch first in the tracker's filters. Shown whenever the data has them.
- The home page: the headline, the search, Open the tracker and See today's events, the Jump to row, then three story
  cards, History, Now and Next, each with its picture, one figure, one line and one link. The top bar's search is
  hidden on the home page, which has its own; the credits sit behind a small ⓘ under the cards.
- The Events page is one list of equal rows in three groups, each under a heading and a divider: Coming up (Upcoming
  launches), Coming down (Coming down soon, Re-entered objects since 1957) and In orbit now (Close passes, Orbit
  changes). Each row has its figure and a "See …" link. Upcoming launches is always there; when the schedule can't be
  shown it says so. Close passes counts the pairs passing within 1 km in the next 24 hours.
- Fleets: the Constellations and Satellite systems tabs each show their count in the heading and a "Compare all in
  History" link beside it, instead of a line of links under the table. The sources sit behind a small ⓘ on every Fleets page; the caution about public orbits
  stays visible, and the note under the table is one short line.
- History: the four figures line up; the note on working satellites with no public orbit moves into "How this is
  counted".
- Re-entries in numbers moves to History, at `/explore/reentries`; its old address `/events/reentries` takes you there.
  The re-entry pages under Events still link to it.
- The tracker: the globe fills the screen. Filter, Colour and Find stay at the top left, the colour key under
  them, with a Space stations only switch at the top of Filter; the time is one small chip (tap the time for a day back or forward, the date and the
  speed); Globe, Flat map, List, Full screen and More (zoom, Reset view, Sources) are a slim column at the top right.
- Sources, FAQ, About, Data definitions, Changelog and Report a problem are in the footer of every page.

### Removed
- The Fleets, Events, Explore, Data and Site info menus and the phone menu button. Every page they listed is one click
  from a label, Tools or the footer, and every old address still works.
- The home page's small figures and big buttons inside the story cards; the Events page's cards and its
  Coming up strip (Upcoming launches is now one of its rows).

## [2.31.1] - 2026-12-24

### Fixed
- The International Space Station and 14 other objects showed their owner as "Commonwealth Of Independent States"
  instead of a country. Where Space-Track gives the owner as the Commonwealth of Independent States, SatTrack now
  always uses the country in Jonathan McDowell's GCAT catalogue, as it already did for Soviet and Russian objects:
  the ISS reads "United States", GORIZONT 29 and 30 "United States", the SERVIS 2 debris "Japan".

## [2.31.0] - 2026-12-24

A satellite's details now name who runs it today.

### Changed
- The tracker's details card and each satellite's page show the satellite's operator today. Where another operator
  launched it, "Launched by" that operator shows underneath, so the card agrees with the Operator filter and
  "Colour by operator".

## [2.30.0] - 2026-12-24

### Added
- Events > Close passes shows past passes. One row of buttons picks what to see: Next 24 hours (the page as before),
  Last day, Last 7 days, Last 30 days, or Choose dates, which opens a calendar under the buttons: tap the first day,
  then the last. Each day in the calendar shows its number of passes; a day still being re-screened is outlined dashed.
- Each past pass shows the best distance SatTrack has, and whether the whole row is Predicted (worked out ahead of
  time) or Re-screened (worked out again about a day later with newer element sets), in a Status column right after
  the time, on every list (Next 24 hours too, where every pass is Predicted). A distance in amber means the pass turned out farther apart than 1 km. Its card gives what was predicted, what the
  re-screen found, or why there is no re-screen yet or at all.
- Past ranges: a summary of the range that follows the Filter and the search ("14 of 36,289 close passes match your
  filter", with Clear filter); a search box for a satellite, catalogue number or operator; Newest first or Closest
  first. "Last day" is the newest day with re-screens, its date on the button.
- Ranges over a week are counted by the app and listed a page at a time (a month is about 0.15 MB on a phone, not
  6.6 MB); ranges up to 31 days. For ranges longer than three days the globe shows only the passes listed below it. A link with
  `?days=YYYY-MM-DD..YYYY-MM-DD` opens on that range.

### Changed
- A re-screened pass's uncertainty is worded "measured for re-screens": it comes from SatTrack's measurement of element
  sets run backwards to an earlier moment, as a re-screen does.
- "How this is worked out" explains Predicted and Re-screened, puts the sources behind an ⓘ, and no longer shows
  internal notes (who decided what, and the error table's version).
- The close-pass data contracts list the error buckets for element sets dated after the pass (`after_0_6` to
  `after_48_72`).

## [2.29.0] - 2026-12-24

Operator pages, their satellite lists and the tracker's Operator filter now all go by who runs each satellite today.

### Added
- The app's objects file names each object's operator today (`current_operator_group_name`, from GCAT's current
  owner), beside the operator at launch. The file moves to schema 6.

### Changed
- An operator's page lists the satellites it runs today, and "See these on the globe" shows exactly those. Where a
  satellite was launched by another operator, that name shows under today's, and the list's CSV has both.
- The tracker's Operator filter picks satellites by today's operator, and "Colour by operator" on the globe colours
  them the same way, so the colours and the filter agree.

## [2.28.0] - 2026-12-24

Fleet pages keep their old addresses when a fleet is renamed.

### Added

- When CelesTrak retitles a constellation or satellite system, or GCAT gives an operator a new name, the fleet's old
  address (`/fleets/<old name>`, `/fleets/operator/<old name>`) now sends you to its page under the new name, for
  good, so links and citations keep working. It happens automatically: each pipeline run records every name each
  fleet has had, by the code its publisher keeps (D-120). An address that a different fleet uses now shows that fleet.
- `/data/fleet_names.json`: every name each constellation, satellite system and operator group has had, with its
  current name and when each name was first and last seen. Constellation groups: CelesTrak (Dr T.S. Kelso); operator
  groups: GCAT (J. McDowell, planet4589.org), CC BY 4.0.

## [2.27.0] - 2026-12-24

Operators are now counted by who runs their satellites today, every operator has its own page, and every fleet and
operator page lists its satellites.

### Added
- A page for every operator in GCAT's catalogue (over 1,300), not only the 30 largest, and a list of them all at
  /fleets/operator that sorts by any column. The Fleets index shows the 50 with the most working satellites and links
  to the full list.
- A Satellites tab on every constellation, satellite system and operator page: each satellite with its catalogue
  number, status, launch day, orbit and operator, sortable, 100 to a page, each opening its own page, and a "Download
  this list (CSV)" with what every column means and where it comes from.
- "See these on the globe" on operator pages, which opens the tracker with the new Operator filter set. The filter is
  also in the tracker's "More filters".
- Pages for operators that no longer run any satellite in GCAT's catalogue, such as Contel, saying so, with a chart
  of the satellites they launched.

### Changed
- Operators are counted by today's operator (the current owner GCAT records), so satellites that were sold or handed
  on count for their new operator. Where the count by the operator that launched them differs, one line under the
  headline says so, and the yearly table and CSV give both.
- Each operator's yearly table has a column for the count by operator at launch.
- Fleet and operator pages no longer have a Data tab. The yearly figures are under the Over time chart, behind "Show
  as table", with "Download this chart's data (CSV)" and the citation beside them, and each page ends with an "All
  SatTrack data" link.

## [2.26.1] - 2026-12-24

Owner country credits now name both of their sources, and a fleet page's source bubble stays open when you
hover back onto it.

### Fixed
- Explore's Countries page, the Satellite systems page, the fleet pages and the questions and answers said each
  object's owner comes from GCAT. It comes from Space-Track (USSPACECOM), except where Space-Track lists Soviet and
  Russian objects together (as CIS) or the owner as to be decided (TBD): for those the owner is GCAT's, which keeps
  the USSR apart from Russia. The pages now say so.
- On the fleet pages, moving the pointer off a source's ⓘ and straight back onto it opened its bubble and then
  closed it a moment later. It now stays open.

## [2.26.0] - 2026-12-24

A new public data file: "Full history", everything catalogued since 1957.

### Added

- `/data/satellite_lifecycle.json`: one record for every object in the satellite catalogue since Sputnik 1 in 1957,
  about 72,000 of them, including the roughly 36,000 that have come down. Each record gives when the object was
  launched, when it stopped working and transmitting, when and how its time in orbit ended (still in orbit, lost,
  came down to Earth, or another end such as hitting the Moon), its owner at launch and its owner now, its mass, its
  programme and its orbit. The data is GCAT's (J. McDowell, planet4589.org), CC BY 4.0, with constellation and system
  names from CelesTrak. It is a download (1.8 MB compressed); the pages that use it come later.
- The same Full history as a spreadsheet: `/data/satellite_lifecycle.csv.zip` (2.3 MB), a CSV with one row per object
  and a second file that explains every column and where it comes from.
- `/data/fleet_yearly.json`: a small summary for the coming fleet pages. For each constellation, satellite system and
  operator, year by year since 1957: satellites launched, satellites that came down, and those in orbit and working at
  the end of the year. Operators are counted both by who owns each satellite now and by who owned it at launch.

## [2.25.0] - 2026-12-24

A new Fleets section, for anyone who needs a constellation's or a satellite system's figures with their source.

### Added
- `/fleets`: every constellation and satellite system with a working satellite, in league tables you can sort by
  name, working satellites, this year's change or those no longer working, with an eleven-year trend line; and the
  largest operators (counted by the operator at launch). Open it from Fleets > All fleets; each fleet in the Fleets
  menu now opens its page, with "See these on the globe" at the top.
- A page for each fleet, such as `/fleets/starlink` or `/fleets/gps`, with three tabs. Now: working satellites
  (GCAT's count, with the change since last year beside it), who runs it, its orbit and its first launch. Over time:
  satellites in orbit at each year end, and those that entered orbit or came down, since the first launch. Data: the
  yearly figures as a table and a CSV download, and a citation to copy. Each figure can be copied with its source.
  Fleets that SatTrack's yearly history does not cover yet show today's figures only.
- A page for each of those operators, such as `/fleets/operator/spacex`, with the same three tabs and the fleets it
  runs, counted by the operator at launch until SatTrack's data says who runs each satellite today.
- What a constellation, a satellite system and an operator are, in a sentence each, on `/fleets` and on each page;
  each one's source (a space agency or space-data publisher) opens from a small ⓘ.
- If a group is renamed, its old address redirects to the new one.
- Hover over (or tap) any year in a fleet's chart, or a trend line on `/fleets`, to see that year's figures; the
  arrow keys step through the years.

### Changed
- The pages for each object (`/satellite/<number>`) and the Fleets pages now have the same top bar as the rest of
  the site, with its menus, search box and data time, instead of a shorter list of links.
- Every Fleets page names its sources: GCAT (CC BY), CelesTrak's constellation groups, and Space-Track for orbits,
  with the caution that public element sets must not be used for collision assessment.

## [2.24.0] - 2026-12-24

Upcoming launches on the Events page, and a page that lists them (D-118).

### Added

- Events opens with a Coming up strip, above the three cards: how many launches are announced for the next 30 days,
  how many of their dates are confirmed, and the next four, each with its time, rocket, payload and launch site.
- Events > Upcoming launches (/events/launches) lists every launch in the next 30 days by day, then later launches by
  month, then by quarter, half and year for those whose date is known only that far. Each time is shown only as
  exactly as it is known ("22:49 UTC", "about 14:00 UTC", "Time not set", "Day not set"), with how sure the date is
  (Confirmed, Expected, Not confirmed). Each row adds only what its heading doesn't say: a time under a day, a day
  and time ("Mon 8 Feb · 03:30 UTC") or "Day not set" under a later month. Each later group says how many launches it
  holds ("8 launches"). A launch whose payload hasn't been announced says so.
- The schedule comes from The Space Devs' Launch Library 2, the one compiled source SatTrack shows (a recorded
  exception, D-118). It is credited wherever launches are shown, and on its own line on the Sources page. The page
  says when the schedule was fetched; once that is more than 12 hours ago (two missed updates) the line turns amber
  and also shows on the Events strip, and after 48 hours the schedule is not shown. Once a launch has happened its
  objects still come from Space-Track and GCAT.

## [2.23.0] - 2026-12-24

The close-pass history reaches back to 16 November 2026, once the one-off backfill has run.

### Added

- Close passes from 16 November 2026 onwards, worked out again with the orbit data SatTrack had collected by about a
  day after each pass, by the same method as the daily check. Each is labelled "re-screened (backfill)", so it is
  never mistaken for the daily check. Days before 18 December 2026 have only this later check: SatTrack kept no
  predictions before then, and each of those days says so.
- From 18 December 2026, the predictions SatTrack published at the time are restored to the history from its own
  earlier files, still labelled as predictions, with the run and the time each one was published.
- The backfill includes objects that have come down since, up to the day they came down, so no past pass is missed.
- Each day file now says where a prediction came from and which check (daily or backfill) a re-screen was.

## [2.22.0] - 2026-12-23

The start of a close-pass history: SatTrack now keeps every close pass it predicts and checks each one again about a
day later with newer orbit data. The Close passes page does not show the history yet; it comes in a later release.

### Added

- Each run keeps the close passes it predicts, labelled as predictions with the time the orbit data was collected,
  instead of replacing them. About a day after each pass, SatTrack works it out again from the orbit data it has by
  then (most of it dated after the pass) and keeps that result beside the prediction, never over it.
- The history is published one day at a time, for analysts and journalists who want the record: a list of the days
  at `/data/close_pass_history_index.json`, and each day at `/data/close_passes/history/YYYY-MM-DD.json`, with the
  prediction and the later check of each pass, why a pass was not checked again, and the sources and caution. A day
  is final once its check is done. Close passes are SatTrack's own screening of public orbit data, not collision
  predictions.
- The current close passes file (`/data/close_passes.json`) now says when its orbit data was collected and labels
  each pass a prediction.

## [2.21.1] - 2026-12-23

Pages load faster on a return visit, and Google Analytics no longer competes with the page while it loads.

### Fixed

- On a return visit the browser asks whether each of the site's stylesheets and scripts has changed. The answer was
  always "here is the whole file again", because compressing a file changed the label the browser checks it by. Now
  an unchanged file is answered "not modified" with no body: on the front page that is 23 files and about 124 kB less
  to download on every return visit.

### Changed

- The Google Analytics tag now loads after the page has finished loading, when the browser is next idle (within 2
  seconds), instead of at the very start. Page views are counted as before; no cookie or consent setting changed.

## [2.21.0] - 2026-12-23

Launches from the sea now count under a country instead of "At sea", so every launch on the Launches pages belongs
to a launching country.

### Changed

- A launch site at sea takes the country of the organisation that runs it (GCAT's site operator and that
  organisation's state, D-113). Sea Launch's 36 launches from the Pacific (1999-2014) now count for the United
  States, and China's two 2026 launches from the East China Sea count for China, as its Yellow Sea launches already
  did. Land sites are unchanged.
- Explore, Launches, Over time: "By country launched from" no longer has an "At sea" group, and "How this is
  counted" says a launch from a ship or sea platform counts under the country of the organisation that runs the site.

## [2.20.0] - 2026-12-23

Missions and Operators become one page, Missions and operators: who runs the working satellites and what they do,
in one grid (D-114, the owner's pick "B2").

### Changed

- The Missions page (`/explore/missions`) is now "Missions and operators". Its Now view opens with the working
  satellites and how many operators run them, one strip under them split by kind of operator (point at, tap or tab to
  a part for its share and count; a small kind keeps a thin sliver so it stays visible), and a card per kind
  (commercial, civil, defence, academic and non-profit) edged in its colour, leading with its share, then its
  satellites and operators. Under it, a grid with faint row and column lines: one
  column per mission, named over the column with its icon and ordered by size (GCAT's two meteorology categories are
  one Weather column; missions past the eleventh share Other missions), and one row per operator, grouped by kind:
  the largest operators of each kind, then the rest of that kind together (dashed dots), and a row of totals. Each dot
  is sized by its satellites and coloured by kind; point at, tap or tab to one for the operator, the count and the
  mission (the whole cell answers, so it is easy to tap). Where the full grid does not fit (below 1,008 px of page
  width), the same grid is squeezed to fit with no sideways scrolling: mission names upright over the columns, smaller
  dots, operator names wrapping onto a second line, and the totals upright. "How this is
  counted" gives the one rule: each operator counts under the ownership class most of its working satellites carry,
  so the strip adds up to the grid's groups. The Over time tab is unchanged.
- The separate Operators page is gone: `/explore/operators` redirects permanently to `/explore/missions`. The Explore
  menu, the FAQ link and the Explore page's list of views (one "Missions and operators" row, no Operators
  row) name the combined page. The Missions page's lead card and
  "Other missions" tiles, and the Operators page's dot field and list of the twelve largest, are replaced by the grid;
  the "View as a table" fold under it lists every GCAT mission category.

## [2.19.0] - 2026-12-23

Launches, Missions, Constellations, Satellite systems and Re-entries in numbers are tidied to the new Explore style
(D-109): each panel's title states what it shows, figures are not repeated, and the method sits under "How this is
counted".

### Changed

- Launches: the rocket drawings are unchanged. One figures strip (launches that left something in orbit, launch
  sites, the share of working satellites launched since 2020). On phones each row of rockets is only as tall as its
  tallest rocket, and the site map zooms in on North America to East Asia, with larger labels and the sites outside
  it listed under the map. The launch-site map has filled circles with a thin
  outline, labels for the main sites that never overlap (a label that does not fit is left out), and figures on hover
  for every site; its title names the two largest sites and their share. The launch-year chart has even ticks, a faint
  grid, every kind and the total on hover for each year, and notes for the Fengyun 1C break-up and the first Starlink
  launches.
- Missions: the lead card no longer repeats the page's finding; it says how much of it is the largest constellation.
  The other missions' title names the largest of them.
- Constellations: one figures strip that does not repeat the finding; the dot key sits beside a title comparing the
  two largest; launches per year have figures on hover.
- Satellite systems: a title saying which purpose has the most systems, the dot key beside it, tidier group headings,
  and owners' names shortened as on the other pages ("ESA", "Russia").
- Re-entries in numbers: the three figures above the charts are gone (the head now gives the total since 1957, and
  the share still in orbit is the decade chart's title); captions are one line, with the method under "How this is
  counted".

## [2.18.0] - 2026-12-23

Launches Over time gets a second view, By rocket: the life of every rocket that has made the most launches in a year,
with every other rocket in one row (the owner's pick B of 22 Dec 2026). Numbered 2.18.0 because 2.17.0 is taken by
an open pipeline pull request; it takes the next free number when it merges.

### Added

- Two buttons above the Launches Over time chart again: "By country launched from" (as before) and "By rocket".
- By rocket draws one row per rocket that has made the most orbital launches in at least one year, worked out from
  the data each time, the most recent leader at the top (Falcon, Chang Zheng, ... down to Sputnik), then one row,
  "Other rockets", with every launch by every other rocket, so the rows add up to every launch. Each row shows the
  rocket's launches each year since 1957 as a faint shape on one shared square-root scale, in full colour for the
  years it led, with its total and how many years it led beside it (above it on a phone). The title is worked out
  from the data, e.g. "Soyuz made the most launches in 28 years, more than any other rocket; Falcon has made the most
  every year since 2022".
- Point at, tap or focus any year for its figures ("Falcon, 2025: 162 of 324 launches (50%), the most that year";
  "Other rockets, 1975: 58 launches by 15 other rockets"). The keyboard reaches one year per row; the arrow keys
  move between years and rows. "How this is counted" explains rockets (GCAT's vehicle name as SatTrack's brand) and
  the rows.

### Changed

- Explore's shared hover card now also opens when a year or bar that has one is reached with the keyboard.

## [2.17.0] - 2026-12-23

Rockets are grouped into their families, using the families of Jonathan McDowell's GCAT (D-116). A rocket whose name
starts with its GCAT family's name now counts as that family, so the Thor Agena, Thor Delta and Thorad Agena count as
Thor, and the Atlas Agena and Atlas Centaur as Atlas. Thor now shows as the leading rocket of the 1960s, with 264
launches. Shows on the site after the next scheduled data update.

### Changed

- Launches history "by rocket" and the Launch vehicle filter: 138 rockets become 113. Thor gains 9 versions, Atlas 10,
  Mu 5 (Mu-3S-II and others), R-36 2 (R-36O), and N-1 11A52, Vulcan Centaur and Astra Rocket become N-1, Vulcan and
  Astra. Rockets known by their own names stay as they were: Delta, Soyuz, Vostok, Voskhod, Molniya, Chang Zheng and
  Falcon.

## [2.16.1] - 2026-12-23

On the Events page, Re-entries now opens the re-entry events, not a page that said it was part of Explore.

### Fixed

- The Events page's Re-entries card: its button now reads "See what's coming down" and, like its big figure, opens
  Coming down soon. "Objects have come back down since 1957" opens Re-entered objects; "came down in 2025" still opens
  Re-entries in numbers.
- Re-entries in numbers (/events/reentries) is an Events page: its breadcrumb reads "Events / Re-entries in numbers"
  and the top bar lights Events there, not Explore. It is still listed in the Explore menu.
- On every Events page (the re-entry pages, a forecast's own page, Close passes, Orbit changes) the breadcrumb's
  "Events" now opens the Events page. Explore pages keep "Explore".

## [2.16.0] - 2026-12-23

Countries, Missions and Launches each get an Over time tab: how ownership, purpose and launch sites have changed every
year since 1957 (D-109).

### Added

- An "Over time" tab beside "Now" on the Countries page (also opened by the address `/explore/countries?view=over-time`).
  It shows each year's share of satellites by owner at launch, so satellites launched for the Soviet Union stay under
  the USSR: one coloured band per owner for the six largest (and any owner that led at the end of a decade), the rest
  as All others, drawn from the real figure for every year with straight joins and faint dashed lines at each decade.
  Labels on the right give each owner's share and count; a strip underneath shows the total each year, with its peak
  and the latest year. Two buttons switch between satellites in orbit at each year end and satellites launched each
  year. Point at, tap or use the arrow keys on the chart for any year's card: every owner's count and share and that
  year's total. Small charts show how each owner grew, each on its own scale; point at one for any year's figure.
- An "Over time" tab on the Missions page (`/explore/missions?view=over-time`), drawn the same way. It shows each year's
  share of satellites by purpose (SatTrack's broad purposes from GCAT's mission categories, one per satellite): one
  coloured band, with its icon in the key, for each of the eight named purposes, Weather and Human spaceflight included,
  and All others for the rest. The same two buttons switch between satellites in orbit and satellites launched each
  year.
- An "Over time" tab on the Launches page (`/explore/launches?view=over-time`), drawn the same way. It shows each year's
  orbital launches from GCAT's launch log, split by the country the launch site lies in, so launches from Baikonur
  count under Kazakhstan and those from Plesetsk under Russia, before 1991 as well as after; launches from ships are
  "At sea". "How this is counted" says plainly that a launch counts where it lifted off, not who launched it. It has
  one view for now, so no buttons; a view by rocket comes back after a redesign.
- The titles and the figures rows are worked out from the data when the page is drawn ("The United States has had the
  most satellites in orbit since 2007; the USSR had the most from 1976 to 2006"; "Communications satellites rose from
  65% of all satellites ever launched to 79% of those in orbit now"; "Russia hosted 1 in 4 orbital launches since 1957,
  but 4% of those in 2026 so far"). The latest year is marked as a part year with the date the data runs to. Figures
  from GCAT (J. McDowell, planet4589.org), credited on each page.
- On every Over time tab, the key and the labels beside the chart list only the groups with something in the latest
  year, and a year's hover card lists only the groups with something that year: no "0 0%" rows (on Countries, the USSR
  leaves the Launched key). A group's band and small chart stay, as its real history.
- Two more chart colours, royal blue and sand, for a view that names eight groups. Both stand out on the dark panels and
  stay distinct from the other chart colours for people with colour-blindness.

## [2.15.1] - 2026-12-22

On a phone, the Explore cards for satellite systems and constellations no longer cut off their text.

### Fixed

- Satellite systems: on a narrow phone the orbit lines ran past the card's edge ("6 geosynchronou"), and so could a
  long owner's name. An orbit line now wraps between its words when it can't fit on one line, its coloured dot beside
  the first line; below a 386px-wide page the picture becomes a band across the top of the card and the facts take
  the card's full width; between 701px and 820px two cards share a row instead of three. A hyphenated name such as
  Sentinel-3 is never broken at its hyphen. Laptop widths look as before.
- Constellations: at 340px wide and below the smaller cards are one to a row, the picture beside the text, so a long
  operator's name can't run past a card's edge.

## [2.15.0] - 2026-12-22

Explore > Countries and Explore > Orbits are cleaned up as the owner chose on 22 Dec 2026 (D-109): every panel's title
now states its finding, worked out from the latest data, with the longer explanations folded under "How this is
counted".

### Added

- Countries: four small world maps, one per kind of object (working satellites, inactive satellites, rocket bodies,
  debris), each shaded in its kind's colour on a log scale, with the kind's total above and its three largest owners
  below. Point at a country for its figure. Owners with no country (the USSR, ESA, Intelsat and others) are listed
  once under the maps.
- Countries: "Show all" under "What each owner has in orbit" opens the rest of the owners.
- Orbits: "All tracked objects by orbit" shows one bar per kind in each band, all on one scale, with the figures on
  the bars; select a band to see its objects on the globe.

### Changed

- Countries: "What each owner has in orbit" has its legend in the panel's head, hover figures on every row, and every
  kind an owner has shows at least one square.
- Orbits: the to-scale drawing keeps its colours; each band's number of working satellites is now in its band's colour,
  and the labels on the right keep clear of the geostationary arc. Its text is larger on phones.
- Orbits: the altitude chart has even ticks, a fainter grid and four notes (Starlink shells, OneWeb, Navigation,
  Geostationary); its title names the busiest altitude.

### Removed

- Countries: the single map shaded by working satellites, the boxed owner tiles and the area chart of owners.

## [2.14.0] - 2026-12-22

The Explore page now tells the story of everything put in orbit since Sputnik 1 in 1957 and what became of it,
in place of the nine summary tiles (D-109, History mock round 3).

### Changed

- Explore (`/explore`) is the lifecycle page: a title and one finding counted from the data; a chart of the objects
  in orbit at the end of each year since 1957 by kind (working and inactive satellites, rocket stages, debris) above a
  ground line, and everything that has come down so far below it, from the real yearly figures. Point at or tap a year,
  or select the chart and use the arrow keys, for a card with that year's figures and a note on key years (Sputnik 1,
  the first person in orbit, the Moon landing, the first GPS satellite, the end of the USSR, the ISS, the 2007
  anti-satellite test, the 2009 collision, the first Starlink batch, and the year with the most launches, found from
  the data).
- Four stage counts with line icons: put in orbit since 1957, working now, left in orbit, came back down.
- The views are grouped by stage (going up, at work, left in orbit, came down), each a row with its icon and one fact
  comparing since 1957 with now, e.g. "Communications is 65% of all satellites ever launched and 79% of those up now".
- Reads the `history_yearly` and `history_summary` datasets (#208, #209). Without them the page keeps the tracked
  catalogue's counts and leaves out what it cannot count.

## [2.13.0] - 2026-12-22

Every Explore page now opens with the one finding that matters, worked out from the latest data ("SpaceX runs 2 in 3
working satellites"), and a tab row ready for the Over time views (D-109). Space junk and Operators are rebuilt.

### Added

- A head on every Explore view page (Countries, Launches, Orbits, Missions, Constellations, Satellite systems,
  Operators, Space junk, Re-entries in numbers): breadcrumb, title, one finding sentence with its figures, then the
  tab row. "Now" is the only view for the moment; "Over time" appears page by page as it is built. The Data button
  D-109 places at the end of the row stays hidden until the data workbench exists (owner, 22 Dec 2026).

### Changed

- Space junk is rebuilt: one strip of inactive satellites, rocket bodies and debris (each with its share of the
  junk) replaces the three top figures and the three repeated cards; then three panels of counted squares, each
  titled with its finding: junk by orbit band, the objects that left the most debris (names in normal case, "Fengyun
  1C" not "FENGYUN 1C") and junk by owner (the eight largest and the rest). Every row shows its figures on hover and
  every row with objects shows at least one square. The "Show space junk on the globe" button is gone; the band and
  owner rows still open the globe filtered.
- Operators is rebuilt: a strip of the four kinds of operator with their share of working satellites, a field of
  working satellites (one dot per 10, a block for each of the nine largest operators and one for the rest, coloured by
  kind of operator, figures on hover), then the twelve largest. The area chart and the separate kind-of-operator
  tiles are gone, as they repeated the same figures.

## [2.12.0] - 2026-12-22

Under the front page's globe, three cards now tell the story in numbers: History, Now and Next. Events has its own
page, at /events, with one card for each kind of event, and the front page's ways into Events open it.

### Added

- "The story in numbers": three picture cards in story order. History (slate) gives every object catalogued since
  1957 and how many have come back down, from GCAT's whole catalogue. Now (green) gives the objects in orbit today,
  the working satellites, the debris and Starlink's share. Next (amber) gives the objects forecast to come down soon,
  a countdown to the next one due ("in 40 min", with its time in UTC and the object underneath), how many are due in
  the next 24 hours, the closest pass still to come and how many pairs pass close. Each card has one big figure, one
  sentence, up to three small figures as full-width rows that link to their pages, and one button. Every figure is
  worked out from the data; anything the data can't give is left out rather than typed in. The heading names the
  sources the cards draw on.
- Side by side, the cards are all the same size and each kind of content (picture, big figure, sentence, rows,
  button) has a set height, so the parts line up across the cards. Stacked on a phone, each card fits its content,
  with no empty space above its button. The cards sit side by side from 1000 px wide and
  stack below that. Text keeps well clear of the rows' edges at every width, and an object's name is never broken
  or cut, even the longest names Space-Track gives.
- The Events page (/events): one card each for Re-entries (amber), Close passes (red) and, once its pages are switched
  on, Orbit changes (green), in the front page's card style. Re-entries gives the objects forecast to come down soon,
  the next one due, every object that has come back down since 1957 and how many came down last year. Close passes
  gives the pairs still to pass within the cut-off in SatTrack's latest screen, the closest of them, the screened
  window and the cut-off. Orbit changes gives this week's orbit changes and the satellites that moved, with links to
  its two tabs. Every figure is worked out from the data; a card whose page or data is missing is left out, and with
  none the page says so. Its small figures are full-width rows, and the cards have the front page's set
  heights side by side, so they are one height and their parts line up; stacked, each fits its content.
- The Events menu starts with "All events", which opens the page; the page is in the sitemap.

### Changed

- The front page's opening section is shorter, so the cards start straight under it; on a phone the globe sits on
  top, smaller, with the text below. Its words, search box, buttons and "Jump to" links are unchanged; "Jump to" is
  now in sentence case.
- Buttons keep their text well clear of their edges at every width; on narrow phones the two front-page buttons
  stack, each the full width.
- The front page's Next card button now reads "See all events" and opens the Events page. Its big figure and small
  figures still open the pages they count.
- The front page's "See today's events" button now opens the Events page (/events) rather than one kind of event.

### Removed

- The "Right now" cards, the "Explore by kind" picture tiles, "Four ways in" and the two audience bands. The cards
  above and the top bar's menus lead to the same pages.

## [2.11.4] - 2026-12-20

Debris is drawn in violet everywhere, matching the close-passes page, and re-entered objects on the re-entry pages
are now pink, so an object type and a way of coming down never share a colour.

### Changed

- Debris is violet (`#A78BFA`) on the tracker, its key and the re-entry views; it was pink. Re-entered, on the
  re-entries and forecast pages, takes the pink (`#CC79A7`) it gives up (D-100, owner 17 Dec 2026). Payloads stay sky
  blue and rocket bodies orange. The close-passes page, already violet for debris, now takes it from the same colour
  setting as the rest of the site; it looks the same.

## [2.11.3] - 2026-12-20

The front page's globe appears sooner, all at once.

### Changed

- The live globe on the front page loads only what it shows: a small file of the satellites it draws (about half the
  catalogue, with just their orbits) instead of the tracker's whole catalogue, which was 20 times bigger to read. The
  file's address changes with each data update, so a return visit uses the copy the browser already has.
- The city lights picture now comes at the size the globe uses, instead of being resized in the browser on every visit.
- The globe's data starts downloading as the page arrives, alongside the globe's other files.
- The Earth, the stars, the Sun, the Moon, the city lights and the satellites appear together in one fade, and the
  opening move starts once the picture is settled.

## [2.11.2] - 2026-12-20

The front page's live globe shows sooner.

### Changed

- The live globe on the front page shows sooner: the page asks for the globe's files as it arrives, the globe starts
  once the page is drawn instead of waiting for a quiet moment, it makes dots only for the satellites it shows,
  and it fades in over 0.3 s instead of 0.6 s. The globe itself looks just as before.

## [2.11.1] - 2026-12-19

Re-entry forecasts no longer say "20 mago".

### Fixed

- When the next forecast re-entry's predicted time has just passed but its window hasn't, Coming down soon showed
  "20 mago / to the next". It now reads "20 min ago / since the next was due, ±13 h", and the headline and the
  Re-entries overview say "the next was due 20 min ago".

## [2.11.0] - 2026-12-19

### Added
- Events > Orbit changes, with two tabs (shown once switched on, `SATTRACK_ORBIT_CHANGES`):
  - **Recent manoeuvres:** satellites that changed their orbit in the last 30 days, found by comparing public
    element sets. Each is a dot on the globe where it is now, with a short trail behind it: a longer trail means it
    moved more, a fainter one longer ago. Colour by operator, constellation or height band; filter by when and by how
    much the height changed. Tap a trail or a row for a card with the change, where it flies among the busy heights,
    its height over the past year and how sure the method is in its band. The table groups by how recent (or by
    operator) in sections that fold.
  - **Orbit history:** pick a satellite (search, or browse space stations and recent movers) to see its height over
    its whole life with each likely manoeuvre as a step, where it flies, its manoeuvres and its close passes. Each
    satellite has its own address, `/events/orbit-history/<NORAD number>`.
  - Both height charts shade each gradual climb or descent (a slow, continuous change that isn't counted as a
    manoeuvre, such as a satellite climbing to its working height on electric thrusters) with a faint amber band.
    Tap, hover or tab to a band to see how far it moved and when, for example "Climbed 37 km in 2 weeks, 3 Sep to
    18 Sep 2026". About states the rule.
  - "Where it flies" names every line (this satellite, and the busy heights near it, such as the typical Starlink
    height), with its height and date on hover, tap or keyboard focus. On Orbit history a date slider moves the
    satellite to its height on any day in the chart's span, and the sentence above says what it shows that day.
    Previous / Next buttons step through its manoeuvres, gradual climbs and descents, and steady spells (for example
    "Held 540 km for 3 years"). The ISS is drawn only when it is near the satellite's heights.
  - "How satellites manoeuvre": how thrusters work and why satellites move, each fact linked to NASA, ESA or
    Starlink's own pages, and what the method misses.
- The close-pass card links each satellite to its orbit history; an orbit history's close passes open that pass.
- The home page's "Right now" gains an Orbit changes card (the likely manoeuvres of the last 7 days, with its source
  and method), and the "Follow events" door names orbit changes, both only once the Orbit changes page is switched on.

## [2.10.3] - 2026-12-19

The front page's buttons line up with the search box.

### Fixed

- "Open the tracker" and "See today's events" now fill the search box's width exactly, edge to edge, instead of stopping
  short of its right edge. On a phone they stack, each the full width.

## [2.10.2] - 2026-12-19

The Events pages have their own addresses.

### Changed

- The Events pages moved from /explore/ to /events/ (D-108): /explore/reentries is now /events/reentries (with
  /soon, /soon/<SATCAT number> and /history under it) and /explore/close-passes is now /events/close-passes. Old links
  and bookmarks still work: the old addresses redirect permanently (301) to the new ones, keeping the rest of the
  address, the query and the #hash. The menus, home cards, Explore links, FAQ and sitemap use the new addresses.

## [2.10.1] - 2026-12-19

### Fixed
- On Android phones in full screen the tracker's time bar ran off the bottom of the screen, with only its top edge
  showing under the colour key. Full screen gives up the room the phone keeps for its camera cut-out (and its gesture
  bar), so the Globe and the Flat map, with their time bar, key and controls, fit the screen again. In the page, too,
  the bottom controls now keep clear of a gesture bar where the browser reports one.

## [2.10.0] - 2026-12-18

A new front page: the live globe beside a plain headline, with what is happening right now.

### Changed

- The home page now opens with a headline, a satellite search, "Open the tracker" and "See today's events", over a
  live globe that fills the width of the screen, showing the working satellites where they are now. Click the globe
  to open the tracker. On a phone the Earth sits above the headline.
- A "Right now" section shows one card per event feed with a fresh figure and a link: re-entries forecast to come
  down soon, or those that came down in the last 12 months. Each card's source and method is one tap away.
- The globe shows every working satellite in low Earth orbit and the geostationary belt, small and faint so the
  Earth stays visible. It opens close to the Earth, framing the Sun (and the Moon when it can) against the Milky Way, and moves
  slowly from the first moment to a sunlit view over land, then keeps turning; with reduced motion turned on it stays still. It loads after the
  rest of the page, so the text comes first.
- "Explore by kind": picture tiles for space stations, Starlink, navigation, weather, Earth imaging and science
  satellites, each opening the tracker showing just that kind.
- "Four ways in" (track, follow events, explore, plan a sighting) and the sources and credits close the page.

## [2.9.1] - 2026-12-18

### Fixed
- Events > Close passes opened on an empty globe and table when the data had no measured uncertainty: the live file
  came from a pipeline run before the uncertainty was added (D-099), and the filter opens at ±5 km, which hid every
  pass. When no pass is within ±5 km the page now opens on "Any" and shows every upcoming pass; the drawer says why.

## [2.9.0] - 2026-12-18

Events > Close passes is on the site.

### Added
- Events > Close passes (design rounds 19 and 22): where two objects in low orbit are predicted to pass within
  1 km of each other in the next 24 hours, from SatTrack's own check of the public element sets. The globe fills the
  picture, with the tracker's sky, Sun, Moon and city lights. Each pass is two short lines crossing, one along each
  object's direction of travel, coloured by type: blue for a satellite, orange for a rocket body, violet for debris. A
  Filter button opens the filters (when, pair, closest distance, and uncertainty, which opens at up to ±5 km), and the filters in use show under the
  picture. Tapping a pass opens one card: the distance and the full date and time, both objects side by side (with
  each one's orbit class and speed in space; the data file now carries each object's orbit class), the uncertainty as "±X km" (the typical, 68%, error from SatTrack's
  measurement of how far public element sets are out; never a chance of a collision), and a to-scale replay of the
  closest approach with slow motion, over the stars and with city lights on the night side. In the replay the
  closest distance is labelled in white just above the upper path, clear of the lines, and the top corner gives how
  fast the two pass each other ("Passing at ... km/s"). The table below is split into satellite × satellite,
  satellite × debris and debris × debris, with columns Objects, Closest distance, Uncertainty and Time of closest
  approach (UTC); the last three sort. Screening only, not collision predictions
  (D-097). The page and its Events menu entry appear whenever the pipeline has published the close-pass data (D-098).

### Changed
- The tracker's sky, Sun, Moon, soft rim of air, city lights and software-drawing settings now come from one shared
  file (`static/viewer/globe_look.js`), used by the tracker and Events > Close passes; the tracker looks the same.

## [2.8.0] - 2026-12-18

The tracker's List tab is rebuilt: the whole list scrolls in one go, every column can be filtered, and the download
lets you choose exactly what goes in the file.

### Added

- Column filters on the List tab: pick types, statuses or orbit classes; type part of an owner's or constellation's
  name; or set a range of heights, latitudes, longitudes or launch years. Active filters show as chips above the list,
  each with a remove button, and Clear all.
- A search box for the list (name, NORAD id, owner, operator or constellation), and a menu with Columns… (operator,
  latitude and longitude can be shown), Row height and Copy the citation.
- An Export sheet: download the rows as filtered or the whole list, with the columns shown or every field, after a
  preview of the file's first lines and its notes. "As shown" files hold the list's columns as you see them, heights
  and positions included, at the time the list placed the objects. "Whole list" also holds the few objects whose
  position can't be worked out right now, and the sheet says how many.
- Clicking a row (or tapping a card on a phone) opens that object on the globe with its card.
- On phones, the list shows one card per object, with Sort… in the menu, so nothing scrolls sideways.

### Changed

- The list scrolls through every object instead of 20 per page, with the constellation and launch date as columns.
- Downloaded files are named with the time as well as the date, e.g. `sattrack-objects-2026-12-17-1432utc.csv`, so
  two downloads on the same day no longer share a name. Scripts that expect the old name need updating.
- The list's table software loads only when you open the List tab, so the home page and the other pages load about
  320 KB less than they would with it on every page. The first time, the list shows the globe's loading bars for a
  second or two, with its count, search and Export already in place.

## [2.7.0] - 2026-12-18

The close passes data file now says how far off each predicted distance could typically be. Nothing on the site
changes yet: the page arrives with its own pull request (#185).

### Added
- Each close pass in the `close_passes` data file now carries a measured uncertainty (D-099): the predicted distance
  plus how much farther apart the two objects could typically be, at two levels (the 68th and 95th percentile of
  SatTrack's own measured prediction errors), and each object its measured error for its kind, height and element-set
  age. The errors come from a new test bench that measures how far 2025's public element sets were out against later
  ones, published as `pipeline/reference/prediction_error.csv`. Not a collision probability.

## [2.6.0] - 2026-12-17

The data behind the coming Events > Close passes page is now worked out in every pipeline run. Nothing on the site
changes yet: the page arrives with its own pull request (#185).

### Added
- Close passes in every 6-hourly pipeline run (D-098, building on D-097): SatTrack's own SGP4 screen of the next 24
  hours finds every pair of objects in low orbit predicted to pass within 1 km of each other, debris pairs included,
  from the element sets the run already has (no new download). It is published as the `close_passes` data file, marked
  provisional, with the Space-Track citation and the caution that public element sets are not for collision
  assessment. If a run's screen fails or takes more than 20 minutes, the last good screen stays published and the run
  warns.

## [2.5.1] - 2026-12-16

Satellite details from GCAT (owners, launch details, status) update again after a two-day pause.

### Fixed

- A launch that GCAT logs before it catalogues the payload (Electron flight 102 on 14 Dec 2026, with no catalogue
  number yet) stopped the GCAT part of the data refresh from 15 Dec; positions and re-entries were unaffected. Such a
  launch is now left out until GCAT gives its payload a number; the run report still lists it. More than 10 at once
  still stops the refresh, so a broken file can't slip through.

## [2.5.0] - 2026-12-13

A new look for the whole site, a reorganised top bar, and new pages for objects that came back down to Earth.

### Changed
- A new look: black and slate panels with a blue accent, and a new font, IBM Plex Sans (served by SatTrack itself, like every other file the pages use)
- The top bar is now Tracker, Fleets, Events, Tools, Explore, Data and Site info, so it no longer grows as tools are added. **Fleets** lists the named fleets by purpose (with how many satellites in each are working), the space stations, and every constellation and satellite system; each opens the tracker showing just that fleet. **Events** holds the dated re-entry pages, **Tools** holds Passes over me, **Data** holds Sources and the data definitions, and **Site info** holds About, the FAQ, the changelog and a way to report a problem. A search box at the end of the bar finds a satellite by name or catalogue number on any page
- The globe: real stars and the Milky Way behind the Earth (NASA's Deep Star Maps 2020), city lights on the night side (NASA's Black Marble), a slightly darker night side, the Moon in its true place (drawn three times its size so it can be seen), and a soft blue glow of air round the Earth's edge instead of a thin line
- The globe opens facing your part of the world: a place you saved on the Passes page or a location your browser already shares with SatTrack (it never asks), otherwise your device's time zone
- A selected satellite's card is one clean surface: its name, one status line ("Active satellite · Communications · OneWeb", with "Still operating" under it) and four rows (height, owner, launch as "10 Feb 2022 · Soyuz-ST-B · Kourou", and constellation); every other detail is in sections below a divider and a "More details" label, each a row with a count (the launch time is under Launch). Values wrap only between words, so a rocket name or ID is never split at its hyphen. Follow, Orbit, Ground track and More are the card's own footer, which stays at the bottom while the details scroll; a switched-on button turns blue, with no tick and nothing moving. More opens Only this, Link, Cite, Page and Passes over me; while Only this is on, a blue line says so, with Show all. The source line says how old the orbit data is
- The tracker fills the page edge to edge: Filter, Colour and Find open from a narrow rail at the globe's left edge into a drawer (on phones, a sheet from the bottom that More makes taller), the Globe | Flat map | List switch and the map tools float in the top right corner, and the time bar floats along the bottom. The globe's pictures load just after the satellites, so they never slow the first view
- On wide screens the tracker's filter drawer and a satellite's card can be open together
- More filters has a **Space stations only** switch (CelesTrak's space station list)
- Explore › Re-entries is now **Re-entries in numbers**, with large links to the two Events pages. Its map asks "over land or sea?": a soft glow shows where the recorded places gather (hover or tap for the places within 500 km), with the share over the sea as recorded, the share chance would give at those latitudes, and the sea's share of the Earth's surface, all counted from the data, a "Without Starlink" switch, a plain verdict and a folded "How sure is this?"
- About carries a short credits line, and Sources credits NASA for the sky and the city lights
- Button labels fit inside their buttons at every screen width: the Re-entered objects filters (equal buttons; on a narrow phone they line up in rows of two) and the top bar, which leaves out "Data updated" below 1200 px wide and shows search as an icon below 900 px
- Re-entered objects: the selected object's name on the globe is a slate label with a blue edge, like a selected row
- Re-entered objects: each filter button shows its name with its colour dot and count underneath, with more room either side; Starlink is its own row with **Shown | Hidden**, and on phones a line saying why it is there (most recorded places are Starlink)
- The tracker's map tools on phones are 40 px buttons again
- The tracker's credits open from an ⓘ button in the view strip ("Sources and credits"): a sheet from the bottom on phones, a panel under the strip on a laptop, with the Space-Track citation and caution first. It is there in full screen too; the floating Sources label is gone
- On phones the view strip runs the width of the screen, its tabs become icons where the names don't fit (the names stay as tooltips and for screen readers), and Filter, Colour and Find sit clear below it. In the List view the list starts beside the rail, no longer under it
- On phones the Filter, Colour and Find sheet opens to just over half of the screen you can see (enough to show its first group whole), never below the bottom of the screen, in full screen too and as the browser's address bar comes and goes; More makes it taller
- On a phone turned on its side the whole tracker fits the screen, time bar included; a long colour key scrolls under its title, which stays in view
- The flat map fills the screen's height again after going in or out of full screen or turning the phone; you can still zoom out to the whole world
- The satellite card's More list opens upwards inside the card, never over the satellite's name, and scrolls where the card is short
- On a computer that draws 3D graphics without a graphics card (no working graphics driver, or a blocked one), the globe is drawn at a slightly lower resolution and without the glow round the Sun, so the satellites keep up; with a graphics card nothing changes

### Added
- Events › **Re-entered objects**: every object that came down in the last 12 months, on a large globe that turns slowly until you touch it, and in a list below. Filter by object type, by how it came down and by Starlink (every button starts on; tap to hide); the globe, the list and every count follow the filters. Colour the marks by type or by how they came down; older marks are fainter. Select a mark or a row to see the object's card (on a phone it opens under the globe); where several objects were recorded at one spot the card steps through them. The list groups by when, by type or by how, newest first

## [2.4.0] - 2026-12-13

SatTrack is now open source under the GNU AGPL-3.0-only licence, with a contributor agreement (roadmap 3.7, D-036).

### Added
- About: a line saying SatTrack is free software under the GNU Affero General Public License, version 3 only, with links to the licence and to the source code of the exact build the site is running

### Changed
- The code is licensed AGPL-3.0-only (`LICENSE`, `NOTICE.md`); documentation written for SatTrack is CC BY 4.0; third-party software, fonts, pictures and data keep their own licences, listed in `THIRD_PARTY_NOTICES.md`. `pyproject.toml` no longer names MIT
- Contributors sign a Contributor Licence Agreement (`CLA.md`, based on the Harmony individual agreement) with one comment on their first pull request; `CONTRIBUTING.md` explains how

## [2.3.0] - 2026-12-12

The Passes page, re-entry forecasts and history, the flat map, the time bar, Colour by, a page for every object and the CSV download: everything merged since 2.2.0, all of it already live.

### Added
- Passes: in **Look now** and **Replay** the satellite keeps the same teardrop shape for the whole pass, grey while it can't be seen and gold (with its glow) once it can, always pointing the way it is going; the ring where it first appears is labelled "appears here"
- Passes: **Replay** now turns to follow the satellite, as you would with your phone in Look now, so it stays near the top of the picture and the compass ring turns; it starts facing where the pass begins. On a phone with a compass, **Use my compass** turns the picture with the phone instead, exactly as Look now does
- Passes (roadmap 7.1, D-081): a new **Passes** page in the top bar tells you when a satellite passes over you. Set where you'll be watching from without typing: a rough guess from your device's time zone, your location (your browser asks first), a tap on a world map, or your coordinates (latitude and longitude, on two dials). With a satellite chosen you get its passes for tonight, 5 or 10 days as cards (time, "Look WSW → E", how long, how high, 1 to 5 stars) that open into exact times, angles and compass bearings, a countdown to the next visible pass, a "Remind me" calendar file, and a sortable table with a CSV download. A pass counts as visible when the satellite is lit by the Sun while your sky is dark; choose "All passes" to see the rest, and "Only passes that rise higher than" 10°, 20° or 40°. Opened on its own, the page lists what's worth looking up for tonight (the space stations), and links to the tracker's browsable satellite list
- Passes: **Look now** (D-083), for the moment a satellite goes over. Each visible pass has a Look now button that opens a compass with the sky in it: the top half is the sky in front of you, a ring with N, E, S, W turns as you turn, and a gold mark on the ring always shows where the satellite is, even behind you. A large line tells you what to do ("Rises in 1:30", "Turn left 40°", "Look up 3 fists", "Gone into Earth's shadow"). The satellite is a teardrop whose round head leads and whose point trails. It uses your phone's compass (an iPhone asks first), corrected to true north with NOAA's World Magnetic Model; without a compass, tap the way you're facing. A Night button turns the screen red to protect your night vision, the screen stays awake, and Android phones buzz when the pass starts. The compass needs a secure (https) page
- Passes: **▶ Replay** beside Look now on every visible pass plays the pass in the same compass view on a clock of its own, so you can watch how it crosses the sky before going out: Play/Pause, a slider through the pass, and Real time, ×10 or ×60. It faces where the pass is highest and needs no compass
- Passes: the left panel now asks **Which satellites** (★ Worth looking up, with a line saying what that is, or One satellite) and **When** (Tonight, 3, 5 or 10 days) whatever you're looking at, and Visible or All passes works for the suggestions too. Every pass has a **Show on globe** link to the tracker with that satellite chosen. On a phone, Back closes Look now, Replay, the satellite list or the place screen instead of leaving the page
- Passes (D-085): **Which satellites** now offers ★ Worth looking up, **All satellites**, **Choose satellites** (one, or several added from the browsable list and removed with ✕) and **Filter** (every filter the tracker has, with the same choices and rules: object type with Space junk mode, status, orbit, constellation, satellite system, owner, launch vehicle, purpose and launch year, with a live count). Worth looking up and All satellites list the passes you can see, the best first; Choose and Filter list every pass, visible or not, soonest first (for radio listeners and analysts). Filter starts from the space stations, with quick picks for the largest constellations and satellite systems in the data. A link to the page keeps the choice: the chosen satellites (up to 20), the filter (as tracker links carry it) or the mode, never your place. Long lists show 50 at a time with "Show more", a Soonest | Best order and a CSV of the whole list; the first passes appear within a second or two and the list grows as the rest are worked out, spread over your device's processor cores. For more than 5,000 satellites the search looks ahead tonight or 3 days at most, and says so. Every pass still links to the tracker
- Passes: the left panel is now one tidy panel: **Satellites** (four square buttons, each with a short second line, and a line saying what the choice means), **When** (a segmented Tonight | 3 days | 5 days | 10 days), **Watching from** (your place, Change and Remember) and **Filters** (visible or all passes, and how high). On a laptop the place screen has two columns with a much bigger map. Look now and Replay draw the sky as a wide fisheye, so a high pass is shown whole, with the part behind you in a faded band
- Passes: once the data carries size-based brightness estimates (D-084), Worth looking up adds any satellite whose pass is at least magnitude 4.0 at its highest visible point, and long lists can be ordered brightest first (the space stations always first). The estimate is used for choosing and ordering only; it isn't shown
- Satellite list (tracker's Find tab and the Passes picker): the group buttons above the list ("Space stations", "Payloads", ...) now look like the buttons on a pass card, with the count on the right in a quieter colour, two to a row on a phone, and the group you're looking at is ringed in teal
- Tracker: a selected satellite's card has a **Passes over me** link that opens the Passes page with that satellite chosen. The link carries the satellite, never a place
- Your place stays in your browser: it is rounded to about 1 km, never sent to SatTrack's server, never put in a link, and saved on your device only if you tick "Remember on this device". The FAQ has a new topic, "Seeing satellites pass", with how passes are predicted, why only some are visible, how accurate the times are and what the stars mean
- Data pipeline (D-082, amended 8 Dec 2026): the Passes page's reference data is app data the pipeline publishes like the satellite data: the IANA Time Zone Database (2026f) for the time-zone guess, Natural Earth's populated places (5.1.2) for place names and big-city chips, and NOAA's World Magnetic Model (2025) for Look now's true north, all public domain. Each publisher's file is pinned by version and SHA-256 in the pipeline's config, downloaded once, checked, kept in the warehouse (a failed download keeps the last good copy) and published as the `zones`, `places` and `wmm` datasets, served at `/data/<name>.json`. Without one the page leaves out what it feeds, and Look now says it is using magnetic north. `vendor/cesium.lock` pins code only
- Passes: places now have names. A place set on the map, with the dials or from your location is called "near <town>" after the nearest city or town within 100 km, and the location screen offers the biggest cities of your time zone's country as one-tap buttons (for the UK: London, Birmingham, Manchester, Leeds, Sheffield, Glasgow). A "Remind me" calendar entry then reads "<satellite> passes near <town>". The names come from Natural Earth's populated places (v5.1.2, about 7,300 places, public domain). The list loads only when the location screen opens and is looked up in your browser: the place is still never sent anywhere. Credited on the Sources page and in the FAQ
- Tracker: the views are now the tabs **Globe | Flat map | List**, each with its icon (roadmap 3.5, D-079). The flat map is the same globe laid flat: the same objects, colours, filters, selection and time. It opens filling the screen from top to bottom, zooms out to the whole world and stops at the poles. On it, the line drawn for an object is its ground track (the path it passes over), and Follow slides the map under the object and leaves the zoom to you. The old 2D View tab is gone
- Tracker: zoom, Reset view and Full screen are icons at the end of the tabs' row instead of buttons on the globe, so nothing but the colour key covers the map; full screen keeps the row, so switching views is one tap there too. On phones there are no zoom buttons: pinch to zoom
- Tracker: an **Only this** button on an object's details card hides every other object, on the globe and on the flat map, and draws its ground track; press it again or close the card to bring the others back
- Re-entry forecasts (roadmap 7.5, D-077): Explore › Re-entries now opens on an overview with two parts. "Coming down soon" shows the objects Space-Track forecasts will re-enter the atmosphere: a world map of each forecast's point (select a dot or a row to see the latitudes that object could come down over and its path), a timeline of the days ahead with each forecast's ± window, a table of every forecast, and the objects that came down in the last 2 days with Space-Track's final position. Each object has its own page: the latest forecast, its map, how the forecast narrowed message by message, and every message as issued. "History" is the Re-entries view as before. Forecasts past their window stay, marked "Due: awaiting confirmation". Every page carries Space-Track's caution that the position is where the object is predicted to reach 10 km altitude, not where it lands
- The Explore card and the home page's Re-entries row say how many objects are forecast to come down soon, and a satellite's own page gains a "Re-entry forecast" section while it has one
- Pipeline (roadmap 7.5, D-076): Space-Track's re-entry forecasts (TIP messages) are now collected in the daily run and published as a new app data file, `reentry_predictions`: when Space-Track predicts an object will come down, with its uncertainty window, and the point above which it is predicted to reach 10 km altitude (not where it lands). No page shows them yet; the "Coming down soon" views follow
- Re-entries (D-075, roadmap 7.5b): a new Explore view at /explore/reentries showing what has come back down to Earth, from GCAT: how many came down in the last 12 months and since 1957, re-entries each year by type, how they came down (in GCAT's own words, for all time or the last 12 months), how long each object stayed up (every object as a dot, with the median marked), how much of each decade's launches is still in orbit, a map of where they came down (by type or by how), and the most recent re-entries. The data files now also carry GCAT's programme (e.g. Starlink) and its wording for each way of coming down. The FAQ's "Does debris ever come down?" now quotes the last 12 months' count
- "Colour by" operator and system (D-073): two more choices in the Colour tab. Operator colours the dots by the organisation running each object, e.g. SpaceX for every Starlink (source: GCAT); it appears once the next daily data update has run. System colours them by the satellite system each was built for, e.g. GPS or Galileo (source: CelesTrak groups). Both show the six largest among the objects shown and grey the rest. Owner country stays a choice too. Tracker links can open them with `?colour=operator` or `?colour=system`
- "Colour by" on the globe (D-072): colour the dots by status (as before), type, orbit, owner country or constellation, from the panel's Colour tab or the colour button on phones. Owner and constellation colour the six largest among what is shown and grey the rest. A colour key with counts sits on the globe and in the Colour tab; the constellation key credits CelesTrak. Tracker links can open a colouring with `?colour=orbit` (or type, owner, constellation)
- About page (D-071), linked from the top bar after FAQ: who made SatTrack (Francis Nwobu, creator and maintainer), the code on GitHub, and how to get in touch (GitHub Issues). For the data it points to Sources, which keeps the credits and the caution
- A page for every tracked object at `/satellite/<SATCAT number>`, e.g. `/satellite/25544` (roadmap 5.4, D-062): what the tracker's details card shows (name, kind and status, owner and operator, launch, orbit, physical details, each section with its source and date) and a citation, at an address that can be shared, cited and found by search engines. The server writes the whole page, so it reads without JavaScript and carries its own title, description and canonical address. "Show it on the globe" opens the tracker with the object selected; "Copy link" and "Copy citation" copy the page's address and its citation; the details card has a new "Page" link to it. A number that is not a tracked object gets a "not found" page. New `/sitemap.xml` (the site's pages and every object's page) and `/robots.txt` (which names it)
- Download the list as CSV (roadmap 5.5, D-063): a "Download CSV" button above the List View saves the objects your filters select, of every object type you have switched on, as `sattrack-objects-<date>.csv`. The file has every field of the data (76 columns, named as in the [data documentation](https://pseud-acc.github.io/SatTrack/): element sets, status, owners, operators, manufacturers, launch date, site and vehicle, mass, and where each fact came from), and it starts with notes saying when it was downloaded, how fresh the data is, which filters were applied, and how to credit USSPACECOM via Space-Track.org, GCAT (CC BY 4.0) and CelesTrak, with the caution that public element sets must not be used for conjunction (collision) assessment. The notes are lines beginning with `#`: Excel shows them above the table, and `pandas.read_csv(path, comment="#")` skips them. Text that a spreadsheet could run as a formula is made safe. It replaces the table's old "Export" button, which saved 11 columns with no sources
- Re-entry history in the data pipeline (roadmap 7.5b, D-064); nothing changes on the site yet. Every object GCAT records as having come down to Earth (44,948 on 29 Nov 2026: re-entered, deorbited, landed, or came down attached to another object) is now kept in a new table with when, how, where if known, and how long after launch, and the ways of coming down carry GCAT's own descriptions. Three small data files are published for a later Explore tab: the last 12 months' re-entries (about 1,400 objects), counts per year by kind of object and how they came down, and how many objects launched in each decade are still in orbit. They hold GCAT data only (CC BY 4.0) and are served at `/data/reentries_recent.json`, `/data/reentry_summary.json` and `/data/reentry_launch_cohorts.json`.
- A time bar under the globe (D-065): "LIVE" with the date and time, always in view, in a strip of its own. Pause and play, play speeds of 1×, 10×, 100× and 1000×, a slider that moves the time shown up to one day before or after now, and "Back to live". Times are UTC; one press on "UTC" shows your local time instead. Away from now the bar says "NOT LIVE" or "PAUSED", how far the time shown is from now, and that positions are estimates worked out from the latest orbit data
- If a device cannot keep a play speed smooth, the globe plays at the fastest speed it can and says so, instead of dots that stop and jump
- The orbit line, the ground track, the details card's height and speed and the age of the orbit data all follow the time shown; Follow switches off above 100× (the camera would circle the Earth in seconds) and says so

### Changed
- Wording: the FAQ, the About page and the re-entry forecast pages now say the data is collected every six hours (they said once a day; the schedule has been six-hourly since 10 Dec 2026, D-078). Owners, operators and other catalogue details are still collected once a day, and the FAQ says so
- Infrastructure: the `sattrack-core` template's `RawHistoryDays` default is 400, matching the live stack since the D-087 stopgap of 12 Dec 2026 (was 91), so a deploy with defaults no longer shortens how long raw copies are kept
- Data (roadmap 7.1, D-084): the app's objects file now carries each object's size from GCAT (J. McDowell): `length_m`, `diameter_m`, `span_m` and `shape`, and an estimate of how bright it looks from 1,000 km when half lit by the Sun, `estimated_standard_magnitude` (lower is brighter), worked out from its length and width with NASA's Orbital Debris Program Office method (a matt sphere reflecting 17.5% of sunlight). It is a rough guide, used only for the Passes page to rank passes and leave faint objects out of its suggestions, and not shown to users for now; objects GCAT gives no size for (most debris) have none. Where GCAT gives a size as 0 m (no size known), the app's files now leave it blank, so the object details and the download show it as unknown. The objects file moves to schema 5. The List View download gains `length_m`, `diameter_m` and `shape` columns. The FAQ's "Seeing satellites pass" answers two new questions: how "Worth looking up" chooses satellites (the space stations, always first, plus those estimated bright enough to see easily, from their size in GCAT; the number isn't shown) and what "All satellites" shows (every object, visible passes only, tonight or 3 days); the answer on why only some passes are visible no longer says SatTrack doesn't know brightness
- Tracker (roadmap 3.6, D-080): the old Plotly 2D map and the switch that could turn the globe off are removed; the Cesium globe and flat map are the tracker's only maps. Nothing changes for visitors whose browser shows the globe. A browser that can't draw it (no WebGL, or WebGL switched off) now sees a plain message in the map's place saying so and pointing to the List tab, instead of a loading bar that never finished; the map tools aren't shown then, and the list and filters work as usual. The match count now always reads "N of M objects" (every object type), and the `SATTRACK_CESIUM_VIEWER` setting is gone. The server no longer builds propagators for the 2D map's satellite file at start-up. The Content-Security-Policy is unchanged and still report-only
- Data pipeline (D-078): set up to run every 6 hours, at 03:17, 09:17, 15:17 and 21:17 UTC, where it ran once a day, so the element sets and Space-Track's re-entry forecasts it publishes are at most 6 hours old. GCAT's catalogue, Space-Track's boxscore and CelesTrak's groups are still downloaded once a day. The change takes effect when the scheduler stack is updated in AWS (`infra/aws/README.md`, step 8). The app still loads data only when it starts, so a visitor sees a new run after the app next restarts or wakes; the app's own wording ("updated daily") is unchanged until that is settled
- Tracker filter panel (D-072): the match count and the active-filter chips sit at the top, then three tabs: Filter (object type, status, orbit and More filters, with a badge counting what you changed), Colour and Find (the satellite search). On phones the panel's top is a bar over the globe with the count, a colour button and Filters, and the filters open as a sheet over the bottom of the screen so the globe stays in view as you change them; Done closes it
- Globe time bar (D-070): the controls are now one player row on every device: skip back a day, play/pause and skip forward a day, then the LIVE badge, the clock and Speed. Tap the clock (or a skip) to open a tape marked in clock times and slide it to any time within a day of now; a skip moves exactly a day ("same time tomorrow"). The speeds sit behind the fast-forward button, and UTC / Local beside the tape. Everything starts folded. This replaces the ±1 day slider and the "Time controls" button on phones
- Orbit classes (D-067): objects are now sorted into five classes by how long one lap of the Earth takes, with the edges and codes of GCAT (J. McDowell) and the names of NASA Earth Observatory: LEO, Low Earth orbit (under 2 h 7 min); MEO, Medium Earth orbit (to 23 h); GSO, Geosynchronous orbit (23 to 25 h, tilted or drifting); GEO, Geostationary orbit (GCAT's rule: a day's period, tilt up to 3°, near-circular); and VHEO, Very high Earth orbit (over 25 h), which replaces HEO. "Highly elliptical" is no longer a class: those orbits swing far out and back, so they now count in the class their period puts them in, and the details card, the satellite page and the List View's new Shape column say "Highly elliptical" when it applies (eccentricity 0.50 or more). It is not a filter. Compared with before, 141 of the 32,631 objects in orbit (60 working) change class (28 Nov 2026 data), 27 of them (2 working) because Low Earth orbit now ends at 2 h 7 min instead of 2 h 8 min
- The orbit filter's buttons read LEO · MEO · GSO · GEO · VHEO, each with a hover card giving the full name, height and rule; its label is "Orbit". The buttons no longer get cut off or make the control taller than the Status control
- Downloads: the CSV's `orbit_class` column (and the app data file's `OrbitClass`) keeps the codes, but `HEO` is now `VHEO` and some objects move class under the new edges; the CSV has a new `flag_highly_elliptical` column (1 or 0); a note at the top of the file explains both
- Tracker links made before the change with `?orbit=HEO` still work: they open VHEO
- Explore: the Orbits view shows geostationary and geosynchronous satellites as one ring with a caption explaining the difference, and says how many objects fly highly elliptical orbits; the FAQ's orbit question explains the five classes and their sources
- The globe's status box shows the count only ("16,603 objects shown"); the time moved to the time bar
- The orbit and ground-track lines are redrawn as the satellite moves along rather than every second, and the orbit line turns with the Earth in between, so it stays on its satellite

### Fixed
- Phones: choosing a page in the menu (☰) now closes the menu; it used to stay open over the new page, so going anywhere took three taps
- Tracker: the globe's zoom buttons (+ and −) sat halfway down the left edge, where a long colour key (Colour by System, Constellation, Owner or Operator) covered them. They now sit under the status box, top left, on laptops, phones and in full screen, and the key keeps to the bottom of the same column, so the two can't overlap
- Re-entries page (D-075): the list now holds every re-entry of the last 12 months, not just the newest 40 (10 on a phone): filter by type and by how they came down (with counts), and "Show more" adds the next 40 (10 on a phone), with a line saying how many are shown of how many match
- Re-entries page (D-075): GCAT's exact wording for each way of coming down is now printed under its description instead of in a hover card, which phones could not open; each count and its percentage sit together in large text; in the time-in-orbit chart the row names (payloads, rocket bodies, debris) take their colour from the key
- Plain `http://` addresses now redirect to `https://` (D-074), keeping the page and any link settings, so nobody browses the site over an unencrypted connection; before, `http://www.sattrackapp.com/` was served as is
- New data shows up without a redeploy (roadmap 4.1, D-069): the site checks for a newly published data run every 5 minutes and switches to it, so new data files (such as the re-entry datasets of 30 Nov 2026, which answered "not found" until the next deploy) and the "Data updated" time in the top bar follow the pipeline. A run that is incomplete or breaks its data contract is ignored and the last good data stays in service. A page already open keeps the data it loaded until it is reloaded
- The web server runs 8 threads per worker instead of 4 (D-068), so a few slow downloads of the data files can no longer hold up other visitors whose requests reach the same worker
- Tracker on phones: the open details card now scrolls when swiped from the satellite's name; folded to its name, the card's pill sits beside the colour key instead of over it; and in full screen the time bar and credits keep clear of the screen's rounded corners
- Share links: the details card's Link and Cite copied the home page's address, so a shared link opened the home page with nothing selected. They now copy the tracker's address, which opens the globe with the object selected. Links copied before the fix are forwarded to the tracker, so they work too
- A GCAT date written with a lower-case month (`2026 nov 21 1802`, the re-entry of Starlink 1465) is now read like any other; before, the date was left empty.

## [2.2.0] - 2026-11-29

The Cesium globe, the redesigned filter panel, the new home page, Explore pages and FAQ, and the unattended daily pipeline: everything merged since 2.1.0.

### Fixed
- Constellation cards on a phone: the small launch chart's year labels and caption no longer run together; the caption now sits on its own line under the years, and an altitude such as "1,200 km" no longer splits across two lines
- Home page quick links on a phone: the two links in each card now always share one line (before, some cards wrapped theirs onto a second line and others did not), the links line up across a row of cards, and each card's title fits on one line
- Satellite details stopped updating on 29 Nov because GCAT's Current Catalog gave two temporary IDs (S100518, S100519) to two objects each (two Starlinks, then the two stages of the Electron launch of 27 Nov). The pipeline now keeps the first row of a repeated ID in GCAT's file order, as it already does for the launch log, and reports the repeat as a warning; more than 10 still stop the update (D-060)
- Rocket bodies and debris are always Inactive (D-053): six of them (five Chinese and Russian upper stages and a CZ-6A debris piece) showed as Active satellites because the status came from GCAT's current catalog while the type comes from Space-Track. `fct__satellite_master` now makes every `ROCKET BODY` and `DEBRIS` object Inactive, with `operational_status_source = 'space_track_object_type'` where GCAT had said Active, and a test fails on any Active junk. The filter panel's note says "always" instead of "almost all". Takes effect in the data at the next daily pipeline run

### Changed
- README rewritten for the current app: what it does, new screenshots, data sources and credits, a high-level architecture diagram, how to run and test it, contributing and licence status. The 20 screenshots of the old Plotly views and the unused Earth texture are removed from `static/` (about 5 MB that shipped with every deploy); the new images live in `docs/images/`, and `docs/` no longer goes into the Heroku build

### Added
- Version and build on every page (D-066): a footer line such as "SatTrack v2.2.0 · build 44b7c7b · 29 Nov 2026", linked to this changelog. The version is the release; the build is the commit the deploy was made from and its date
- New home page and site structure (D-059): the top bar is now Overview, Tracker, an Explore menu, Sources and FAQ. The home page opens with the number of tracked objects and working satellites (read from the data), one button into the tracker, and quick links grouped as space stations, space telescopes, constellations and navigation systems. Explore has a summary and eight views drawn from the catalogue: countries (a world map and what each owner has in orbit), launches (launch sites on a map, rockets by what they put in orbit), orbits (the regions to scale), missions, constellations, satellite systems (what each is for, its owner and orbits), operators, and space junk (inactive satellites, rocket bodies and debris, where it is, where the debris came from and who owns it). Selecting a constellation, system, mission, orbit, owner or rocket opens the tracker already filtered to it. The FAQ answers 29 questions in seven topics, each with SatTrack's own figure and links to its published sources (ESA, NASA, GPS.gov, the UN); the questions a chart raises also appear under it. Sources lists the publishers and credits. The satellite details card now names the operator the same way ("SpaceX" for GCAT's "SpaceX/Seattle"), while its Owner lines keep GCAT's own names. The old page's out-of-date claims ("15,000+ satellites", pass prediction, data export, open source) are gone
- Operators grouped in the data (D-061): the pipeline publishes a new field, `operator_group_name`, giving one name for every phase or site of the same organisation as GCAT records it (SpaceX and SpaceX/Seattle are "SpaceX"; One Web, One Web (NAA) and Eut. One Web are "OneWeb"; Cosmogia and Planet Labs are "Planet"). It follows GCAT's own organisation codes, with a three-row seed for what they lack. `operator_name` is unchanged. The `object_detail` dataset moves to schema 2
- Orbit on hover (roadmap 3.16, D-058): on a laptop or desktop, rest the pointer on a dot for a moment and its orbit is drawn as a thin line, without selecting it. It goes when the pointer moves away
- Filter by constellation and satellite system (roadmap 3.14, D-056): two new rows at the top of "More filters". Constellation lists near-identical satellites working together (Starlink, OneWeb, ...); Satellite systems lists every satellite that is part of a service (GPS, Galileo, search and rescue, ...), with a switch for only the satellites built for it. They work with the live count, the chips and "Clear all" like the other filters
- The List View shows every object type (D-057): rocket bodies and debris appear in the list when their switches (or Space junk mode) are on, with a new "Type" column (Payload / Rocket body / Debris). Objects Space-Track hasn't named yet show as "Not yet named (designator)". The list is built from the same objects dataset as the globe, so both show the same objects
- Full screen (D-055): a "Full screen" button on the globe makes the tracker fill the window (and the screen where the browser allows), with a "Filters" button that opens the filter panel as a drawer; Esc closes the drawer, then leaves full screen. "Reset view" returns the globe to its opening view, and "+" / "−" buttons zoom in and out. The filter panel's "Filters" header stays in view while it scrolls
- The selected satellite's card (D-055): a line under the name says what it is ("Active satellite · Communications · SpaceX", "Rocket body · launched 2018"), and its sections (Identity, Organisations, Launch, Orbit, Physical, Status) open one at a time instead of all under "More details"; the browser remembers which ones you keep open
- Select a satellite on the globe (roadmap 3.4, D-054): click or tap a dot, pick it in search, or open a shared link, and it gets a ring and a name label and a panel opens. The panel shows what it is in plain words (status with "still operating" or "stopped operating 2019, still transmitting", owner, operator and manufacturer, live height with its orbit type, speed, the longitude a geostationary satellite sits over, launch date, vehicle and site, "one of 9,000 Starlink (8,900 active)"), and "More details" with identity, organisations, launch, orbit, physical and status sections, each with its source and date; estimated masses, approximate dates and uncertain catalogue matches are marked where they show. "Link" copies a link that opens the globe on that satellite (`#v=1&sat=25544`, even when the filters hide it), "Cite" copies a one-line citation. Orbit, Ground track and Follow toggles; names on the nearest objects when zoomed in; "–" minimises the panel to a pill and keeps the satellite, "×" clears it. On phones the panel is a small card at the bottom that expands and can be dragged, with its top always in view. The details come from a new `object_detail` dataset the pipeline publishes each run, fetched once on the first selection (0.72 MB)
- Search follows the filters (roadmap 3.4): browsing lists what the globe shows, in groups (space stations, payloads, rocket bodies, debris) with links that jump to each; typing finds everything, with objects the filters hide listed under "Hidden by your filters". On the globe, picking a satellite now selects it and flies there without changing the filters; on the 2D map and list it filters to it as before
- The Cesium globe is the tracker's view in production (D-052): on by default (`SATTRACK_CESIUM_VIEWER=0` switches it off), on a darker Earth with smaller, red dots, drawn only when something changes (about 4 times a second when untouched instead of every frame), with hover labels (a tap on phones: name, SATCAT number, type, status, orbit, launch year, owner) and a loading bar that shows from the first moment. Searching for a satellite is now a list you can scroll (space stations first, then the newest launches) and narrow by typing a name or SATCAT number, from `/data/search.json`; it replaces the two dropdowns that put ~40,000 options into the page. Opening Filters no longer waits for the server; the 2D map and the list are built only when their tab is open, and the list isn't re-sent when the filters haven't changed. A key under Status shows the globe's colours. Measured at phone size with a 4x-slowed CPU on the full catalogue: filter changes 5.7 s to 1.1-1.5 s, opening Filters 2.5 s to 0.8 s, the page's main thread busy 98% to 32%
- The filter panel shows what it's doing (plan 3.3b, D-051): a live count ("16,576 of 32,652 objects"; "of 19,742 payloads" while the globe is off), "matching / total" next to each type switch with a hint when a switched-on type matches nothing, status as Active / Inactive / All buttons and orbit types as buttons that can be combined, "More filters" rows that show their current values, and chips for each active filter with "Clear all". Filters apply at once: the Update button is gone, Clear orbits moved into the 3D view, and the search lists no longer rebuild on every change. Each orbit button has a hover card with the orbit's name, an indicative height and how SatTrack decides it. Open dropdown lists are as wide as their box, so long owner names wrap instead of hanging past the panel, with each tick box level with the first line
- Filters drive the globe (plan 3.3a, D-048 to D-050; the globe is still behind its feature flag): every view (globe, 3D, 2D, list) follows one set of filters; the filter panel has switches for payloads, rocket bodies and debris with their totals and a Space junk mode switch, which also ticks Inactive because almost all rocket bodies and debris are inactive (a note says so); the globe shows or hides objects at once without reloading its data, and colours them by status (soft red active, grey inactive) with no outline. The tracker now opens on every active satellite in any orbit class (it was LEO and GEO only), with the launch-year slider on its whole range
- Constellations and satellite systems (D-047): each object now has `satellite_constellation_name` (near-identical satellites working together, e.g. Starlink, PlanetScope, Sentinel-2), `primary_satellite_system_name` (the system it was built for, e.g. GPS, GLONASS, TDRSS, GOES) and `satellite_system_names` (every system, including payloads it hosts, e.g. Cospas-Sarsat search-and-rescue repeaters and SBAS services such as EGNOS and WAAS), replacing `constellation`; the `objects` dataset moves to schema 2. CelesTrak's groups are the source, completed from GCAT so retired members count (GPS 80, 37 active); a short list of groupings CelesTrak lacks is defined from their publishers (ESA, Planet, NOAA, ISRO, Japan's Cabinet Office, GPS.gov). Operator fleets (SES, Intelsat, ...) are no longer treated as constellations. New tables `dim__satellite_constellation`, `dim__satellite_system` and `fct__satellite_system`
- Cesium globe (plan 3.2), behind a feature flag and off by default, so the live site is unchanged: with `SATTRACK_CESIUM_VIEWER=1` the tracker opens on a "Globe (beta)" tab, a CesiumJS globe with Natural Earth imagery showing every payload from `/data/objects.json`, propagated in the browser (satellite.js in a Web Worker, interpolated between samples) and coloured by type with a legend, toggles for rocket bodies and debris, and a "space junk mode" switch for both. Credits for USSPACECOM via Space-Track.org (with the conjunction caution), GCAT, CesiumJS, satellite.js and Natural Earth. CesiumJS 1.147.0 and satellite.js 7.1.0 are self-hosted: pinned with their npm hashes in `vendor/cesium.lock`, fetched and verified at build time by `vendor/fetch.py` (`bin/post_compile`), never committed, served pre-compressed with long-lived caching. No Cesium ion and no third-party requests from the viewer. With the flag on, pages also send a report-only Content-Security-Policy and HSTS. Browser tests check positions against the Python sgp4 library (within 50 m), the performance budget, CSP reports and off-site requests. Decisions D-038, D-041 and D-042
- Constellation field and space station flag (plan 3.8, D-026, D-043): the pipeline downloads CelesTrak's constellation and operator group lists and its "Space Stations" group (21 groups named in its config) at most once a day from GitHub's runners, following CelesTrak's usage policy (CSV, gzip, stop on any non-200, no request for 20 hours after a refusal; D-039). A refused or failed download keeps the last good copy and never fails or holds the run (D-040). Each object in the `objects` dataset gets `constellation`, the group's CelesTrak title without "Operational" (e.g. `Starlink`, `GPS`; null when none; the first group in config order wins), and `flag_space_station` (1 for the ISS and Tiangong modules and the spacecraft CelesTrak lists with them, else 0), and the dataset credits "Constellation groups: CelesTrak (Dr T.S. Kelso)". A check warns when CelesTrak lists a group the config doesn't know
- Filter spec (plan 2.2): the sidebar's filters now run through one JSON contract, `app/contracts/filter_spec.schema.json` (a versioned list of `{field, op, value}` clauses on nine allowed fields, with explicit rules for missing values). The schema is generated from the dbt mart YAML, including a readable label for every field (`config: meta: label:`), and CI fails if it's stale. Shared conformance cases in `tests/contracts/filter_spec_cases.json` hold the Python and (from Phase 3) browser implementations to the same results. What people see in the sidebar is unchanged. The app now needs the `objects` dataset at start-up and stops with a `FATAL` log line without it. Decisions D-030 to D-035
- Browser data file (plan 2.1): the pipeline publishes `objects`, every tracked object (payloads, rocket bodies, debris, and Space-Track's `UNKNOWN` analyst objects) with its full OMM element set and the fields the filters use, as one record per object with the warehouse's field names. The app serves it at `/data/objects.json`: pre-compressed (1.7 MB Brotli, 2.4 MB gzip), with an ETag so a repeat visit downloads nothing. Every record is validated against `app/contracts/objects.schema.json` before publishing. The format and the planned datasets are in `docs/app-data-contract.md`; the reasons in `docs/DECISIONS.md` (D-009 to D-012). Ready for the Cesium viewer (Phase 3)
- App data: `satcat_tle.csv` carries each satellite's full OMM element set from Space-Track GP (`Epoch`, `RaOfAscNode`, `ArgOfPericenter`, `MeanAnomaly`, `Bstar`, `MeanMotionDot`, `MeanMotionDdot`, `RevAtEpoch`, `ElementSetNo`, `EphemerisType`, `ClassificationType`, `ObjectId`, after the existing columns), ready for the app to propagate from OMM (plan 1.3). `MeanMotion`, `Eccentricity` and `Inclination` now come from the element columns at full precision (eccentricity to 8 decimals instead of the TLE's 7; inclination no longer rounded to 2). A satellite is exported when its element set is complete; TLE lines are still required until plan 1.3. The CI sample `tests/app_data` has the same 29 columns
- Pipeline: the tracking table `fct__gp_elements` carries the remaining OMM elements from Space-Track GP (mean motion derivatives, revolution number, element set number, ephemeris type, classification), so the app can propagate from OMM fields instead of TLE lines (plan Phase 1); a warning flags any element set not meant for SGP4
- PR checks (`pr.yml`), required on `main`: a Heroku-identical build and run of the app, and the pipeline's tests and dbt checks
- Deploy on merge (`merge.yml`): the same checks, then a Heroku Build API deploy and live checks when app files changed
- App tests (`tests/app`, CI job `app tests / unit + integration` on PRs and before each deploy): 32 unit tests (positions, coordinates, filters, orbit paths, routing) and 31 integration tests (server, wiring, every callback over HTTP), on the sample with a frozen clock. Two known bugs are marked as expected failures until fixed: longitudes outside ±180° in hover labels and the table, and `dropna()` hiding a satellite with any blank field
- Browser tests (`tests/e2e`, Playwright + headless Chromium, CI job `app e2e / browser journeys` before each deploy): home → tracker, 3D view draws the selected satellites, one satellite's 2D ground track, list view; fail on any JS/console error or failed request to the app. Playwright is a separate `e2e` dependency group, never installed on Heroku
- `SATTRACK_APP_DATA_DIR`: run the app from a local folder of the pipeline's app CSVs; `tests/app_data` holds a small sample

### Changed
- New look (plan 3.12, D-044): a deep navy theme on Bootstrap 5.3 with the Source Sans 3 font, both self-hosted (no stylesheet or font from another site; Font Awesome replaced by inline icons). A compact top bar shows when the data was last updated; the tracker's views fill the window, with the data credits and the conjunction caution in a footer under them; the view tabs are underlined text tabs; the filter panel folds to a thin strip on desktop; satellites in the 3D and 2D views are coloured soft red (active) and grey (inactive), with plain hover labels; the list view, filters and globe overlay use the same colours and font; the home page is rebuilt in the new look with the same words
- The app's web server runs 4 threads per worker (gunicorn `--threads 4`), so a slow download of the data file can't hold up other visitors' updates
- Satellite positions are calculated from each satellite's OMM element set (`sgp4.omm.initialize`) instead of its TLE lines, so satellites Space-Track gives no TLE lines for (catalogue numbers above 339,999) can be shown; the pipeline no longer drops them. A file without the OMM columns still works from its TLE lines for one release. Each element set's propagator is built once and reused, so updating the views is faster (all ~19,700 satellites: 188 → 116 ms per update; a 2D ground track: 71 → 42 ms). Satellites with catalogue numbers above 339,999 propagate too (sgp4 can't label them, so they are built with a placeholder number)
- Dash 2.18 → 4.5.1 and dash-bootstrap-components 1.7 → 2.0.4, which brings the patched Flask 3.1.3 and Werkzeug 3.1.9 (the last 5 Dependabot alerts). The sidebar keeps its look: Dash 4's redesigned checklists and launch-year slider are styled to the app's theme. The filter dropdowns now open a panel with a search box and Select all / Deselect all
- Security updates for the app (Dependabot): Pillow 10.4 → 13.0, gunicorn 20.1 → 23.0, urllib3 2.8, requests 2.34, certifi, idna and setuptools; dev tools pytest 9 and black 26. Werkzeug and Flask followed with the Dash 4 upgrade
- 3D view traffic: responses are compressed, hover labels use one shared template, and the 20-second refresh sends only the moved positions (28.7 MB → 0.31 MB per refresh with ~16,000 satellites); labels and click-to-track unchanged
- The app reads only the pipeline's Space-Track + GCAT data (S3 or a local folder) and credits only those sources; with no data source set it stops with an error instead of falling back to GitHub
- Scheduled pipeline runs: the run title in the Actions list shows the trigger, e.g. `sattrack-pipeline (eventbridge)` or `sattrack-pipeline (manual) dry run`, since GitHub labels every dispatch "Manually run by" the owner

### Removed
- The Plotly 3D view, its 20 s server refresh and the Clear orbits button (D-052): the globe replaces it; clicking a satellite for its orbit path returns on the globe with roadmap 3.4. Also the type switches' type-colour dots (the globe colours by status)
- The legacy pipeline (`src/`, root `run_pipeline.py`) and its CSVs in `dat/` (CelesTrak, UCS, space.skyrocket); the app no longer reads raw GitHub CSVs

### Fixed
- The rocket body, debris and Space junk mode switches are hidden while the globe is off: the 3D, 2D and list views can only draw payloads, so the switches showed nothing
- Constellation: only the TDRS relay satellites are now "Tracking and Data Relay Satellite System (TDRSS)". CelesTrak's TDRSS group also lists 17 spacecraft that use the relay system (the Hubble Space Telescope, the ISS, Terra, Aqua, MMS 1–4, NOAA 20 and others), which had been given that constellation; they now have none (the ISS is still flagged as a space station). The group config can require member names to start with a prefix (`tdrss`: `TDRS`), and a new warning check flags constellation members whose names don't match their group (its exceptions, the Disaster Monitoring group and Hulianwang's GUOWANG names, live in one dbt macro). Decision D-046
- Latitude and altitude are now geodetic on the WGS 84 ellipsoid, as on maps and other trackers, instead of on a spherical Earth: the 2D map, hover labels and list view could put a satellite up to ~0.19° (about 20 km) off and show its altitude up to ~21 km low at high latitudes (the ISS read ~400 km instead of ~413 km). Checked against wheretheiss.at with the same TLE (now identical) and NASA's ISS ephemeris (about 1 km, SGP4's own accuracy)
- A satellite that decays partway through its plotted orbit no longer breaks the 2D view: points SGP4 can't compute are left out of the path
- A satellite with any blank field (for example an unknown launch mass) was hidden from the views: the app now drops only satellites SGP4 cannot place
- Satellite details stopped updating from 16 Nov because GCAT gave two IDs (F01824, F01834) to two payloads each from the failed Vulcan launch of 15 Nov; the pipeline held back all GCAT details. A repeated ID in GCAT's launch log now keeps its first row in GCAT's file order and is reported as a warning; more than 10 repeated IDs still stop the update
- Satellite positions froze whenever the pipeline held its GCAT enrichment step (as on 17–18 Nov, when GCAT gave two failed-launch Kuiper payloads the same ID): the app export now takes element sets and "Last updated" from the tracking tables, which update every run, and only the descriptive fields from enrichment
- Longitudes in the hover labels, the list view and its CSV export could show values below −180° (down to −405°); they now stay within ±180°. Positions on the 3D globe and the 2D map were already right

## [2.1.0] - 2026-11-15

### Added
- New data pipeline in `pipeline/` (#17): Space-Track GP + GCAT ingestion, dbt models on DuckDB, health report and data summary per run, with its history kept
- AWS infrastructure in `infra/` (CloudFormation stacks, S3 state helper) and workflows for the scheduled pipeline run and the docs site (#17)
- Column documentation site on GitHub Pages: https://pseud-acc.github.io/SatTrack/ (#19 fixed its diagram build)
- `.slugignore`, so `pipeline/` and `infra/` stay out of the Heroku build
- `main` branch ruleset: no force pushes, no branch deletion

### Changed
- App dependencies managed with uv instead of Poetry + `requirements.txt` (#20)
  - Heroku installs from `uv.lock` (`uv sync --locked --no-default-groups`)
  - Only what the app imports, plus gunicorn: dash, dash-bootstrap-components, numpy, pandas, pillow, plotly, sgp4; versions unchanged
  - Heroku slug 275 MB → 111 MB
- Pipeline dependencies managed as a separate uv project, `pipeline/pyproject.toml` + `pipeline/uv.lock`, one group per environment (#21)
- Dependabot covers both uv projects; app updates are minor/patch only, major upgrades are planned separately
- Improved responsive text sizing for better mobile experience
  - Home page stats now use Bootstrap responsive font-size utilities (fs-2 on mobile, fs-md-1 on tablets/desktop)
  - 3D plot annotations now use CSS clamp() for fluid typography (8px-12px range)
- Updated "Launch Tracker" button on home page to link directly to satellite visualization page

### Fixed
- Launch-year filter slider stopped at 2025 while the data runs to 2026; its maximum is now the current year (#23)

### Removed
- Packages the app doesn't import: astropy, beautifulsoup4, dash-vtk/vtk, matplotlib, nltk, openpyxl, unidecode, whitenoise, xlrd (23 packages including their dependencies)
- `requirements.txt`, `sync_dependencies.sh` and the `sync-requirements` workflow (Heroku accepts only one package manager file)

## [2.0.1] - 2025-12-29

### Fixed
- Heroku deployment failure due to multiple package manager files
  - Added `poetry.lock` to `.gitignore` for Heroku compatibility
  - Heroku now uses only `requirements.txt` (auto-synced via GitHub Actions)
  - Poetry remains available for local dependency management

### Changed
- Configured Poetry for local development only
  - `poetry.lock` no longer tracked in git
  - Prevents Heroku buildpack conflicts
- Migrated from `runtime.txt` to `.python-version` (Heroku recommendation)
  - Removed deprecated `runtime.txt`
  - Created `.python-version` with `3.12`

## [2.0.0] - 2025-12-29

### Breaking Changes
- **MAJOR**: Upgraded Python from 3.9 to 3.12
  - Minimum Python version is now 3.12
  - Updated all dependencies to Python 3.12-compatible versions
- **MAJOR**: Upgraded pandas from 1.x to 2.x
  - Fixed pandas 2.x compatibility issues (dict indexing in table display)
- **MAJOR**: Updated core dependencies:
  - numpy: 1.22.3 → 1.26.0+
  - pandas: 1.4.2 → 2.1.0+
  - astropy: 5.0.4 → 6.0.0+
  - Pillow: 9.1.0 → 10.0.0+
  - whitenoise: 5.2.0 → 6.0.0+

### Added
- Poetry dependency management with `pyproject.toml`
  - Replaced requirements.txt-only workflow with Poetry
  - Added `package-mode = false` for application-style projects
  - Development dependencies (pytest, black, flake8, mypy)
  - Code quality tools configuration (black, mypy)
- GitHub Actions workflow for automated requirements.txt synchronization
  - Auto-updates requirements.txt when pyproject.toml or poetry.lock changes
  - Commits changes automatically to PRs via github-actions bot
- Convenience script `sync_dependencies.sh` for local dependency management
  - Install dependencies with Poetry
  - Update requirements.txt locally
  - Show git diff of changes
- Heroku deployment testing documentation
  - Windows-specific testing instructions (Waitress alternative to Gunicorn)
  - Pre-deployment checklist
  - Staging app deployment guide

### Changed
- Updated `runtime.txt` from `python-3.9.21` to `python-3.12`
- Restructured README.md with:
  - Poetry installation instructions (Option 1 - Recommended)
  - Legacy pip installation (Option 2)
  - Dependency management section with automation details
  - Heroku deployment testing section
  - Updated dependency versions in documentation
- Fixed table display helper to use list indexing instead of dict indexing (pandas 2.x compatibility)

### Fixed
- Pandas 2.x compatibility: Changed `dff[dict]` to `dff[list(dict.keys())]` in table display helper
- Python 3.12 compatibility for all dependencies

## [1.0.0] - 2024-12-28

### Added
- Real-time satellite position tracking using TLE data
- 3D visualization of active and inactive satellites
- 3D visualization of satellite orbital paths
- 2D real-time satellite tracker with latitude, longitude, and altitude display
- Interactive filters for satellite visualization
- Tabular export of satellite details and positions to CSV
- Mobile pinch-to-zoom functionality for better mobile user experience
- Filter toggle drop-down interface
- Automated data pipeline pulling from CelesTrak and UCS sources
- Web scrapers and API calls for satellite catalogue and TLE data
- SQLite database for satellite data storage

### Changed
- Refactored layouts and callbacks to enforce modularity
- Updated satellite catalogue and TLE data sources

### Fixed
- Filter toggle drop-down functionality
- Mobile zoom interactions

## Maintenance

Work a visitor would not notice: documentation, tests, upkeep, tidying code, and pipeline, infrastructure and CI
changes with no effect on the site. One line per pull request, newest first, dated the day it merged. No version
numbers: a version belongs to a change visitors can see, listed above. The list starts on 12 Dec 2026; earlier
maintenance is in the versions above and in the commits on `main`.
- 2027-01-01: browser tests: a stalled install of the browser's system packages is ended before the next try, so it no longer blocks it; the clock speed checks measure for longer when a frame is late
- 2027-01-01: browser tests: the five that measure speed run with no other test beside them, and 20 checks wait for their result on a busy machine instead of looking once
- 2026-12-31: browser tests: eight groups named by subject (it was four numbered ones), with two tests at once inside each (pytest-xdist), to shorten the wait for a pull request's checks
- 2026-12-31: browser tests: a stalled install of the browser's system packages is retried after 3 minutes, and the "every test ran once" check reads a re-run group's newest results (#304)
- 2026-12-30: Pipeline: a run that can't make one of the re-entry pages' files keeps the last one published (D-138)
- 2026-12-30: Pipeline: satellite requests, decisions and rulings from the US regulator (FCC), read once a day from its own notices into an optional dataset; no page shows them yet (D-140)
- 2026-12-30: Pipeline: a run that can't make the past launches or the FCC filings keeps the last ones published, as for the Fleets pages (D-135, D-140)
- 2026-12-30: Pipeline tools: pyarrow 26.0.1, which fixes a critical security alert; two development tools use it, the pipeline itself does not
- 2026-12-30: Pipeline: a private dashboard of the site's own visit totals, built by the pipeline (`chore/visits-dashboard`, D-141).
- 2026-12-29: The fleets' facts and two measured tables (prediction error, manoeuvre precision by year) move from the repository to the private bucket, pinned by version and SHA-256 in `pipeline/reference/files.json`; the pipeline checks them, keeps the last good copy and publishes the facts as the `fleet_facts` dataset (D-136) (#285)
- 2026-12-29: Tests: the Close passes row test waits for the page to reach the picture before pressing the card, so it no longer fails at random
- 2026-12-28: Pipeline: GCAT's full launch list, with why each failed launch failed, and the payloads that never reached orbit (D-133)
- 2026-12-26: Decision record D-126: amateur radio frequencies from SatNOGS DB (fourth source exception) and "last heard" from AMSAT's reports (#267)
- 2026-12-25: CI: browser tests run in 4 groups instead of 3, with refreshed timings, so a slow runner no longer cancels a deploy at the 20-minute limit (#263)
- 2026-12-24: Tests: browser tests no longer fail when Chromium reports a data request cancelled by navigation a moment before the navigation itself (the flaky failures on the #255 and #256 merges) (#261)
- 2026-12-24: Docs: D-124, data downloads as URLs organised by intent: one satellite, named groups and filtered groups, with measurements (#259)
- 2026-12-24: Pipeline: D-122 dated data copies: the publish step writes each run's dataset copies create-only under `app/copies/v1/runs/` (the UTC day's first under `kept/`, the Full history only then) before the pointer, holding back only the copies on any problem; every copy is kept for good (no 7-day rule, owner 24 Dec 2026): a `data_copies_index` dataset lists the last 31 days' copies and names monthly files listing the older ones; staged "before v1" days are promoted to `kept/`, 7 a run; every dataset envelope gains `citation_url` and `citation` (#254)
- 2026-12-24: Docs: `docs/UX_RULES.md`, the UX rulebook built from the owner's design feedback (46 rules, a pre-review checklist), and a Design and UX rule in `CLAUDE.md` pointing every agent to it (#258)
- 2026-12-24: Pipeline: one-off `scripts/data_copies_backfill.py stage` for D-122's "before v1" backfill (q6 A): the owner, with the admin profile, copies each UTC day's first-run dataset files from the 30-day `app/` versions to `warehouse/data_copies_backfill/v0/` with a manifest, before they expire (#250)
- 2026-12-24: CI: the pipeline checks now run `build_docs_registry.py --check`, so a hand edit to the generated column docs, or a yml column with no sourced definition, fails the pull request instead of slipping through (as in #216 and #241)

- 2026-12-24: Decision record D-122 (Accepted: owner's picks; CelesTrak's usage policy read the same day, no restriction on republishing, so its names go into v1 with its credit): dated data copies and the open JSON API under `/data/v1` (S3 copies written create-only by the publish step before the pointer, per-run copies 7 days, a day copy kept for good, a "cite as" line in every file, app-served with CloudFront as the agreed path), with storage, bandwidth and publish-time measurements and the owner's seven answers as its decisions log, including a one-off backfill of the 30-day versions as "before v1" day copies (#246)
- 2026-12-23: Roadmap brought up to date: status at 23 Dec 2026 (2.21.0 to 2.25.0 live, what is in progress, what is designed); D-086 shown as accepted; 7.3, 7.20 and 7.6 (screen and history) marked built; 7.13 and the fleet part of 7.16 covered by the Fleets section; 3.19 done and superseded by the minimalist redesign (new 3.22); 3.21 front page recorded; new 7.24 Data section (designed) and ideas 7.25 to 7.27 (fragmentation events, space news summary, ham radio pass helper) (#243)
- 2026-12-23: Decision record D-120, the Fleets section (`/fleets`, a server-written page per constellation and system, GCAT's count everywhere, sources on every page), with the owner's answers from the fleet mock round as its decisions log (#239)
- 2026-12-23: Pipeline: a satellite system's history counts only payloads whose GCAT orbit category is an Earth orbit, so the 1989 Galileo Jupiter probe (GCAT S20298, Earth escape) no longer counts as a Galileo launch in `history_yearly`; new error test `assert__fct__satellite_lifecycle__system_members_in_earth_orbit` (#237)
- 2026-12-23: Decision record D-118 (Accepted: owner's picks): upcoming launches from Launch Library 2 (The Space Devs) as the third recorded exception, upcoming only, credited, one pipeline request per run on the free tier; `/events` gets a Coming up strip (fires D-112's fourth-kind trigger); CLAUDE.md records the exception (#234)
- 2026-12-23: Close-pass error bench measures element sets run backwards (D-119, Accepted: owner approved): the table `pipeline/reference/prediction_error.csv` is now `m2-...`, method 1's forward cells unchanged plus backward cells `after_0_6` to `after_48_72` for sets dated after the moment, so re-screened passes (D-111) get a measured ±; the live forward screen's ± does not change (#235)
- 2026-12-23: Browser tests walk duplicate tracker states once, same checks: Orbit history at 1366 px is one walk (shells labels, stop buttons, never an empty view, ISS in range) with a subtest per check, stop words now also in the five-year span; the laptop map-tools test zooms once per mode; the phone sheet's walk and the laptop on-screen checks run on the floating-controls load at the sizes they share; recorded test times updated (#233)
- 2026-12-23: Browser tests trimmed with the same coverage: the home page's link checks are one test on one load (where each story link lands now checked over HTTP in `tests/app/test_home.py`), the hero checks one load per width, the CSP page checks one browser context with a subtest per page, the five filter controls `test_viewer.py` already checks mapped to it, the Over time chip clicks and the Explore finding check folded into the tab-row test, and waits that only kept the old request recorder quiet removed (#232)
- 2026-12-23: Decision record D-117 (Accepted: owner approved): the viewer's CI heap budget is read after a full garbage collection, so uncollected garbage no longer fails it at random (the same code read 51 to 81 MB on CI); the 80 MB limit kept. `tests/e2e/test_viewer.py`.
- 2026-12-22: Decision record D-110 (Accepted: owner approved): the viewer's CI frame budget is judged on the median main-thread time over at least 120 drawn frames (was the mean of about 38), the 5 ms limit kept, the slowest frame reported; implemented in `test_budget_full_catalogue` (#220)
- 2026-12-22: E2E tests no longer fail on requests the browser cancelled because the page moved on (an image or globe tile still loading when a test navigates); one shared recorder in `tests/e2e/conftest.py`, tests for it, and seven tests that dropped every failed-request line now assert none (#219)
- 2026-12-22: Decision record D-111 (Accepted, owner 22 Dec 2026, route B with a 48-hour catch-up and a light Predicted / Re-screened indicator): close-pass history: every run's predictions kept and labelled with their element-set pull time, and the previous day re-screened once per moment, one slice per run 18 hours behind, with newer element sets already held (no new Space-Track request), paired with the last prediction within 600 s; day files on demand plus an index dataset; a record only, nothing built (#223)
- 2026-12-22: history_summary app dataset counts the working satellites in Earth orbit with and without a public Space-Track orbit, for all owners and per owner at launch, so the Explore landing can say why GCAT's "working now" is larger than the tracker's (#216)
- 2026-12-22: Decision record D-109 (Accepted: owner's picks, 21 and 22 Dec 2026): Explore pages get Now and Over time tabs and a Data button; Now keeps today's pictures with a common clean-up (Countries as four small maps, Operators as a dot field, Orbits' all-objects card as grouped bars); the landing becomes the lifecycle page; a record only, the build follows in separate PRs (#210)
- 2026-12-21: history_yearly app dataset (yearly counts since 1957 for the History Over time tabs: working and inactive satellites, owner and orbit class for every object, satellite systems, ownership class, top operators); lifecycle mart gains GCAT separation date, mission group, orbit class, ownership class and satellite system, so debris is dated from its break-up (#209)
- 2026-12-20: New optional app dataset `history_summary` (D-086, for the home page's History card): whole-history counts from the lifecycle mart by broad type and how each object's time in orbit ended, with launch date range and CelesTrak constellation counts; export step, contract `app/contracts/history_summary.schema.json`, docs, tests and a sample in `tests/app_data/`; no page reads it yet (#208)
- 2026-12-20: Decision record D-101 (Accepted: option (a) and 91 days; owner, 17 Dec 2026): an hourly GP-only capture job beside the 6-hourly run, measured against Space-Track's 2025 archive (78% of element sets kept today, 88–96% hourly), and `RawHistoryDays` back to 91 days; a record only: the capture job, its EventBridge rule and the stack parameter come in a separate PR and need the owner's go to apply (#188)
- 2026-12-20: D-102 (Accepted, owner 17 to 18 Dec 2026): how orbit history and manoeuvres reach the app within 512 MB: frozen per-object files plus recent blocks, full daily detail, re-entered objects included (D-104), an 8 MB cache per worker; docs only, nothing on the site changes (#189)
- 2026-12-20: D-092 (Accepted) on manoeuvre-detection thresholds for 7.20, with the measured noise of consecutive element sets per orbit class, re-run on the full orbit-history backfill (1959-2025) and on 2026 (the D-096 fill plus SatTrack's capture), with the owner's 17 Dec choices and acceptance after a check of the 8 2026 ISS reboosts against NASA's station blog, and a one-off analysis script, `pipeline/scripts/analysis/manoeuvre_noise.py`; nothing on the site changes (#170)
- 2026-12-20: D-086 (the satellite lifecycle mart) accepted, with the nine build choices of #172 (#206)
- 2026-12-18: orbit history and manoeuvre data layer, held back: a 6-hourly pipeline step (on; `SATTRACK_ORBIT_HISTORY_PRODUCTS=0` turns it off; its inputs are downloaded before the long run) builds the recent blocks and a recent-manoeuvres file; a new monthly workflow (`orbit-history-monthly.yml`, run by hand until its schedule is approved) builds the closed month's derived files and every object's frozen file; manoeuvres show by band and year from D-092's tables (HEO only in years at 90% precision, measured per year; no manoeuvres before 2004 until #200 calibrates those years); the state script publishes `app/history/` (index last); the app gains `/data/history/<id>.json` and `/data/recent_manoeuvres.json`, which answer 404 until `SATTRACK_ORBIT_CHANGES=1`; nothing on the site changes (D-106) (#195)
- 2026-12-17: orbit history widened to objects that have come down (complement backfill, second SatChecker fetch for 2026 re-entries; D-104) (#192)
- 2026-12-14: A script run by hand fills the orbit history store's 1 Jan to mid-Nov 2026 gap with Space-Track's own element sets as kept by the IAU CPS SatHub's SatChecker (one request a second, once; its `spacetrack`-labelled sets only, checked as the archive is, each object's rows ending where its Space-Track rows begin) in a new prefix `satchecker_spacetrack/`, replacing the CelesTrak-snapshot fill (D-095, superseded); analyst views only, credited to USSPACECOM via Space-Track.org with SatChecker's acknowledgement, dropped once Space-Track's 2026 yearly file is loaded; run locally only, nothing uploaded and nothing on the site changes (D-096, Accepted) (#180)
- 2026-12-14: A script run by hand seeds the orbit history store's `spacetrack_gp/` from the pipeline's raw GP copies (16 Nov to 13 Dec 2026, Space-Track, each `GP_ID` once); run locally only, nothing uploaded and nothing on the site changes. The CelesTrak-snapshot fill first built here (D-095) was dropped before merge, superseded by D-096 (#177)
- 2026-12-14: Faster browser (E2E) tests with no coverage lost: tests that loaded the same page in the same state are folded together (their assertions moved, each state still reported on its own), fixed settle sleeps became "wait until the layout stops moving" checks, the viewer waits poll every 50 ms, and the no-browser checks moved to tests/app; adds checks for the Filter drawer, the List in full screen, the folded pill and switching colourings in the page
- 2026-12-14: The 90-day orbit-history mart `fct__gp_element_history` and the 2-day table that fed it (`raw_orbit_history.spacetrack_gp`, with its staging and intermediate models) are removed; the write-once store `orbit_history/` stays the single historical record and the pipeline's orphan cleanup drops the old tables on the next run; nothing on the site changes (D-087 superseded in part, owner 14 Dec 2026) (#181)
- 2026-12-14: The browser tests run in 3 parallel CI jobs split by recorded per-test time (pytest-split), with a last job, under the old check name, that fails if any test ran twice or not at all; nothing on the site changes (#176)
- 2026-12-14: Browser tests can no longer reach any host but the local test server: the session browser sends every other request to a dead proxy and every context it opens aborts them, so tests that open their own pages stop sending page views to the live analytics property; a guard test proves it (#173)
- 2026-12-14: The browser-test job records per-test timings (slowest tests in the log, JUnit XML as an artifact) and fails any single test that runs past 300 s instead of letting it use up the job; nothing on the site changes (#174)
- 2026-12-13: The pipeline downloads CelesTrak's Supplemental GP sets (fitted to operators' own orbit data: SpaceX, OneWeb, Kuiper, Planet, Iridium, GPS) only when a file has changed, never retrying a refusal, and a dbt model chooses one element set per object (SupGP when newer and within 25 km of the GP set, else GP); precedence is off, so every object keeps Space-Track's set and nothing on the site changes (roadmap 4.2, 4.3; D-091, Proposed)
- 2026-12-13: A satellite lifecycle mart `fct__satellite_lifecycle`: every standard-catalogue object from launch to its end (in orbit, lost, came down to Earth, other end), with month-precision bands, display names for programmes and State names, from GCAT alone; pipeline only, nothing on the site changes (D-086, Proposed)
- 2026-12-13: The pipeline publishes a `groupings` dataset (roadmap 3.14b): every constellation and satellite system with its kind, origin, the publisher's definition and source where there is one (manual rows only; CelesTrak publishes group titles only), a source for every row, and member and working counts, from a new mart `dim__satellite_grouping`; the app gains a reader for it and renders nothing yet (the filter popovers follow the look refresh, #164) (#169)
- 2026-12-13: The Content-Security-Policy is enforced instead of report-only, and the removed Plotly map's USGS tile host left it; every page was checked to load with no blocked resource, so nothing on the site changes (roadmap 3.6, D-041) (#167)
- 2026-12-13: A script run by hand reads a local copy of Space-Track's yearly gp_history archive (file checksums checked) and writes the orbit history store's `spacetrack_gp_history/` folder for objects in orbit today, with period, semi-major axis, apogee and perigee computed by Space-Track's formulas; it can be stopped and restarted, one source file at a time; sets in the archive's padded layout, which has no checksum, are kept and marked `flag_without_checksum` without their revolution number, a checksummed set winning on the same object and epoch; run locally only, nothing uploaded and nothing on the site changes (D-087 part (b), Accepted) (#161)
- 2026-12-13: Docs: the owner's decisions of 13 Dec 2026: D-088 (purpose groups) Accepted; 3.11's shadow dimming and 3.5's camera presets moved to Phase 7 (7.21, 7.22) with manoeuvre detection added as 7.20, so phases 0–3 can close once the look refresh merges; the licence (3.7) decided as AGPL-3.0-only with a one-click CLA bot (#163)
- 2026-12-13: The pipeline keeps every Space-Track element set it sees once, by GP_ID, in a write-once store (`orbit_history/`) and a 90-day mart `fct__gp_element_history`; the bucket rule for the new prefix is proposed in the template, not deployed; nothing on the site changes (D-087 part (a), Accepted) (#160)
- 2026-12-12: Purpose groups from GCAT's mission category in the pipeline: a list of groups per satellite on the master, and each fleet's majority group, counts and hosted flag on the constellation and system tables; marts only, nothing on the site changes yet (D-088, Proposed) (#154)
- 2026-12-12: Roadmap records the owner's direction: the look refresh has no fixed date, the close-approach quality bar, a semantic layer and page index before Search or ask, and the move to a Basic dyno (#157)
- 2026-12-12: Each pull request that visitors would notice now sets its own version, and a check on the pull request confirms it; 2.3.0 was cut from everything that was live but still listed as "Unreleased"; this list started (D-089) (#156)

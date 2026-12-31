{% docs src__spacetrack %}
Space-Track.org, the USSPACECOM outlet for unclassified space domain awareness data. SatTrack uses the **GP class**: "an efficient listing of the newest SGP4 keplerian element set for each man-made earth-orbiting object tracked by the 18th Space Defense Squadron" ([Space-Track documentation](https://www.space-track.org/documentation)), and the **boxscore** class for country-code meanings.
{% enddocs %}

{% docs tbl__spacetrack__gp %}
Newest GP element set per on-orbit object (query `decay_date/null-val/epoch/>now-10`), in CCSDS OMM keywords ([CCSDS 502.0-B-3](https://public.ccsds.org/Pubs/502x0b3e1.pdf)). One row per `NORAD_CAT_ID`.
{% enddocs %}

{% docs tbl__spacetrack__tip %}
Space-Track's TIP (Tracking and Impact Prediction) messages: its forecasts of when and where an object will re-enter, several per object as the re-entry nears ([example](https://www.space-track.org/documents/TIP%20message%20example.pdf)). Appended: one row per message `ID`, landed once and never changed (D-064, D-076). The location is where the object is "predicted to arrive at 10km altitude during its descent, not the predicted Earth impact location".
{% enddocs %}

{% docs src__jsr %}
GCAT, the General Catalog of Artificial Space Objects by Jonathan C. McDowell ([planet4589.org/space/gcat](https://planet4589.org/space/gcat/)). Public TSV files; each carries its data update time in a `# Updated` row.
{% enddocs %}

{% docs tbl__jsr__satcat %}
GCAT object catalog. Column meanings: [Object Catalog Column Descriptions](https://planet4589.org/space/gcat/web/cat/cols.html).
{% enddocs %}

{% docs tbl__jsr__psatcat %}
GCAT payload catalog. Column meanings: [Payload Catalog Column Descriptions](https://planet4589.org/space/gcat/web/cat/pcols.html).
{% enddocs %}


{% docs src__celestrak %}
CelesTrak (Dr T.S. Kelso, [celestrak.org](https://celestrak.org/)). SatTrack takes its **GP group lists** for the constellation and operator groups named in the pipeline's config (D-026), and its **Supplemental GP (SupGP) element sets** for the files named there (D-091), downloaded by the pipeline on GitHub's runners under CelesTrak's [usage policy](https://celestrak.org/usage-policy.php) (D-008). Credit: "Constellation groups: CelesTrak (Dr T.S. Kelso)"; SupGP's credit is in D-091.
{% enddocs %}

{% docs tbl__celestrak__gp_group_member %}
One row per object per configured CelesTrak group: the group's CSV ([GP data formats](https://celestrak.org/NORAD/documentation/gp-data-formats.php), `gp.php?GROUP=<group>&FORMAT=csv`) unchanged, with the group name in front (`GROUP`). Replaced only when every configured group downloads; otherwise the last good copy stays.
{% enddocs %}

{% docs tbl__celestrak__supgp %}
One row per CelesTrak Supplemental GP element set in the configured files: the file's CSV ([SupGP queries](https://celestrak.org/NORAD/documentation/sup-gp-queries.php), `sup-gp.php?FILE=<file>&FORMAT=csv`) unchanged, with the file name in front (`FILE`). SupGP sets are "derived directly from owner/operator-supplied orbital data" ([SupGP page](https://celestrak.org/NORAD/elements/supplemental/)). Each file is replaced only by a download that arrived and parsed, and downloaded only when CelesTrak's directory shows it changed; otherwise its last good copy stays (D-091).
{% enddocs %}

{% docs tbl__celestrak__gp_group_index %}
Every group linked from CelesTrak's [GP index page](https://celestrak.org/NORAD/elements/), with its title and position on the page, parsed at ingestion (`sattrack_ingest/celestrak.py`). Used for display names and to warn about groups the config doesn't know.
{% enddocs %}

{% docs tbl__celestrak__group_config %}
The pipeline's CelesTrak group list (`sattrack_ingest/config.py`, D-026, D-047): downloaded constellation, system, umbrella system and hosted system groups in config order, the space station group (D-043), the member-name prefix of any group that needs one (D-046), and the excluded groups. Landed every run; not downloaded.
{% enddocs %}

{% docs tbl__sattrack__manual_satellite_grouping %}
SatTrack's ad-hoc seed (`pipeline/transform/seeds/manual_satellite_grouping.csv`, D-047): the few constellations and satellite systems CelesTrak has no group for (PlanetScope, Sentinel-1/2/3, NavIC, QZSS, JPSS, GOES, Copernicus Sentinels, and the hosted MSAS and BDSBAS), each with its rule and a clear quote from its publisher's page. CelesTrak stays the golden source for every other grouping.
{% enddocs %}

{% docs tbl__sattrack__manual_operator_group %}
SatTrack's ad-hoc operator seed (`pipeline/transform/seeds/manual_operator_group.csv`, D-061): one row per GCAT `UCode` that SatTrack regroups or names. GCAT's `UCode` (the "unified Org Code for all phases for this organization") stays the golden source for operator groups; the seed only joins one organisation's sites that GCAT lists apart (SpaceX/Seattle and SpaceX/McGregor into SpaceX) and gives a group its name where GCAT's current phase name is not the operator's own (OneWeb).
{% enddocs %}

{% docs src__ll2 %}
The Space Devs' [Launch Library 2](https://ll.thespacedevs.com/docs/) (LL2), API 2.3.0. SatTrack takes its **upcoming launches** only (D-118, the third recorded exception to "take data only from its original publishers"): one request per pipeline run on the free tier (15 calls an hour per IP), never retried, the last good copy kept on any failure. Launches that have happened stay GCAT and Space-Track. Credit: "Upcoming launches: Launch Library 2 (The Space Devs)", with the fetch time.
{% enddocs %}

{% docs tbl__ll2__launch_upcoming %}
One row per launch in LL2's upcoming list (`/2.3.0/launches/upcoming/?limit=100&mode=normal`, soonest first): the fields SatTrack reads, named by their JSON path with `__` between levels. Replaced only when the whole answer is usable (every launch has an id, a NET and a status); otherwise the last good copy stays.
{% enddocs %}

{% docs src__satnogs %}
[SatNOGS DB](https://db.satnogs.org/) (Libre Space Foundation and contributors), a volunteer catalogue of satellites' radio transmitters: the fourth recorded exception to "take data only from its original publishers" (D-126, D-128). One request at most every 20 hours, never retried, the last good copy kept on any failure. Licence CC BY-SA 4.0 ([API docs](https://docs.satnogs.org/projects/satnogs-db/en/latest/api.html): "All API data are freely distributed under the CC BY-SA license."), so its data stays in its own dataset. Credit: "Radio frequencies: SatNOGS DB (db.satnogs.org), CC BY-SA 4.0".
{% enddocs %}

{% docs tbl__satnogs__transmitter %}
One row per transmitter in SatNOGS DB (`/api/transmitters/?format=json`), every service and status. Replaced only when the whole answer is usable; otherwise the last good copy stays.
{% enddocs %}

{% docs src__amsat %}
[AMSAT's satellite status API](https://status.amsat.org/api/v1/overview.php) (version 1.5): radio operators' reports of which satellites they heard, collected by AMSAT itself. SatTrack lands counts and times only, never anything about an operator (D-126). Asked at most once an hour, never retried. Licence CC BY 4.0. Credit: "Satellite status data: AMSAT, https://status.amsat.org".
{% enddocs %}

{% docs tbl__amsat__catalog %}
One row per AMSAT status listing, a satellite and mode such as "SO-50 [FM]" (`/api/v1/catalog.php`): its names, page and catalogue number.
{% enddocs %}

{% docs tbl__amsat__report_summary %}
One row per AMSAT status listing and report value over the last 30 days (`/api/v1/summary.php?hours=720`): how many reports, and the latest observation time. A listing has a row only for the values it had.
{% enddocs %}

{% docs tbl__sattrack__manual_amateur_satellite_band %}
SatTrack's ad-hoc seed of the frequency bands allocated to the amateur-satellite service (`pipeline/transform/seeds/manual_amateur_satellite_band.csv`, D-128), copied from Annex III of the [IARU's guide for satellite developers](https://www.iaru.org/wp-content/uploads/2019/12/iarusatspec_rev15.7.pdf), which lists the ITU Radio Regulations' allocations. Used only to put a SatNOGS DB entry whose service is Unknown in the amateur or the other group. The allocations change only at a World Radiocommunication Conference, every few years.
{% enddocs %}

{% docs src__fcc %}
The US [Federal Communications Commission](https://www.fcc.gov/) (FCC), which licenses satellites for the United States and foreign ones that serve it. SatTrack reads two things it publishes. Its filing system, ICFS (D-146), lists every satellite filing with its status and dates: the newest page is read every run and the older pages are walked a few at a time. Its public satellite notices (D-140) are the weekly lists of requests ("Applications Accepted for Filing") and decisions ("Actions Taken"), and rulings: their document numbers are read in order from January 2026, once a day, one at a time, because only their text states how many satellites a request asks for. These are filings with one country's regulator: permission asked for or given, not satellites built or launched.
{% enddocs %}

{% docs tbl__fcc__notice %}
One row per FCC document number that holds a document, appended once and never changed. The text is kept, as published, for satellite notices only; any other document keeps its number, so it is not read again.
{% enddocs %}

{% docs tbl__fcc__read_progress %}
How far each numbered series has been read: one row per series and year with the last number found, where to read on from and whether the reading has caught up. Replaced by every run the FCC answered, so its load time is when the FCC was last read.
{% enddocs %}

{% docs tbl__fcc__icfs_filing %}
One row per satellite file number in the FCC's filing system, ICFS (D-146), under the FCC's own field names. A row is replaced whenever its filing is read again, so its load time is when that filing was last read: every run for the newest hundred, about every 15 days for the rest. Lists are landed with a bar between entries; `s1`, `attachments` and `public_notices` are kept as the FCC's JSON and read by no model yet.
{% enddocs %}

{% docs tbl__fcc__icfs_read_progress %}
How far the reading of ICFS has got: one row with the number of filings the FCC lists, how far the walk through the older pages has gone and how many walks have finished. Replaced by every run the FCC answered, so its load time is when ICFS was last read.
{% enddocs %}

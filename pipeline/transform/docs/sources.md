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

{% docs src__orbit_history %}
SatTrack's orbit history (D-087 part (a)): every element set Space-Track's **GP class** returns to a SatTrack run, kept once by `GP_ID`. GP lists only "the newest SGP4 keplerian element set for each man-made earth-orbiting object" ([Space-Track documentation](https://www.space-track.org/documentation)), so a set replaced between two runs is never seen. The permanent copy is the write-once Parquet store `orbit_history/` (S3); the warehouse holds its newest rows. Source: USSPACECOM via Space-Track.org.
{% enddocs %}

{% docs tbl__orbit_history__spacetrack_gp %}
The element sets the runs of the last 2 days kept in the orbit-history store (`sattrack_ingest.orbit_history`): one row per `GP_ID` not kept before, the 18 GP fields D-087 keeps in Space-Track's names, typed, with `_run_id`, `flag_from_gp_history` (false: seen by a SatTrack run), `flag_without_checksum` (false: GP sets all carry checksums) and `_loaded_at`. Each row is also in that run's file `orbit_history/spacetrack_gp/year=YYYY/month=MM/<run_id>.parquet`.
{% enddocs %}

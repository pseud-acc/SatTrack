"""The data's publishers and the wording of their credits, in one place: the Sources page (app/layouts/layout_pages.py)
and the notes at the top of the list download (app/core/list_download.py) both read it, so the two never drift.

CLAUDE.md: public outputs carrying Space-Track fields cite "USSPACECOM via Space-Track.org" and keep the conjunction
caution; GCAT is CC BY 4.0; CelesTrak is credited for the constellation and system groups (D-026, D-047).
"""

# (title, who to credit, link, what it provides)
DATA_SOURCES = [
    ("Orbits", "USSPACECOM via Space-Track.org", "https://www.space-track.org/",
     "Element sets for every tracked object, and each object's type."),
    ("Details", "GCAT (J. McDowell, planet4589.org)", "https://planet4589.org/space/gcat/",
     "Owners, operators, manufacturers, launches, missions, sizes and status. CC BY 4.0."),
    ("Groupings", "CelesTrak (Dr T.S. Kelso)", "https://celestrak.org/",
     "Constellation and satellite system groups, completed from GCAT."),
]

CAUTION = "Public element sets must not be used for conjunction (collision) assessment."

# D-096: wherever orbit history that came through SatChecker is shown, both lines, word for word (the pipeline writes the
# same two into the data: sattrack_ingest/orbit_history_products.py; tests/app/test_pages.py compares them)
SATCHECKER_CREDIT = ("2026 element sets: USSPACECOM via Space-Track.org, retrieved through the IAU CPS SatHub "
                     "SatChecker")
SATCHECKER_ACKNOWLEDGEMENT = (
    "This research made use of data and/or services provided by the International Astronomical Union Centre for the "
    "Protection of the Dark and Quiet Sky (IAU CPS) SatHub. The development of SatChecker has been supported by the "
    "National Science Foundation (NSF) under grant numbers: AST 2332735 and AST 2332736. SatChecker is hosted at the "
    "NSF NOIRLab. Any opinions, findings, and conclusions or recommendations expressed in this material are those of "
    "the author(s) and do not necessarily reflect the views of the NSF, IAU, NSF NOIRLab, SKAO, ESO, or any host or "
    "member institution of the IAU CPS.")

# D-140: the FCC's credit, as the fcc_filings dataset carries it (pipeline/scripts/export_app_csvs.py FCC_ATTRIBUTION)
FCC_CREDIT = "Satellite filings: US Federal Communications Commission (FCC)"

# D-155: the sea ice's citation (the publisher's condition of use) and the acknowledgement NASA's picture service asks for, word for word
SEA_ICE_CITATION = ("Meier, W., Markus, T. and Comiso, J. (2018), AMSR-E/AMSR2 Unified L3 Daily 12.5 km Brightness Temperatures, Sea Ice "
                    "Concentration, Motion & Snow Depth Polar Grids, Version 1. NASA National Snow and Ice Data Center Distributed "
                    "Active Archive Center, doi:10.5067/RA1MIJOYPK3P")
GIBS_ACKNOWLEDGEMENT = ("We acknowledge the use of imagery provided by services from NASA's Global Imagery Browse Services (GIBS), part of "
                        "NASA's Earth Science Data and Information System (ESDIS).")


def _source(id, group, title, who, href, text, hosts=(), licence=None, more=None):
    return {"id": id, "group": group, "title": title, "who": who, "href": href, "text": text, "hosts": tuple(hosts), "licence": licence,
            "more": more}


# The register: every outside source the site uses, one entry each, in the Sources page's order. The page draws one card
# per entry and nothing else, and tests/app/test_pages.py fails when the pipeline downloads from an address, or a dataset
# credits a publisher, that no entry here names. So a new source is added here, once.
#   id       the card's id on the page
#   group    "data" or "pictures": which of the page's two lists it is in
#   title    what a visitor gets from it, in a word or two
#   who      who to credit, in the publisher's required wording where it has one
#   text     what we take and where it shows, then the licence
#   hosts    the addresses the pipeline's ingestion code downloads it from
#   licence  (words, address) of a licence linked at the end of the text
#   more     (summary, text) of a longer note kept folded
REGISTER = [
    *[_source(f"sources-{title.lower()}", "data", title, who, href, text, hosts)   # also cited in the list download
      for (title, who, href, text), hosts in zip(DATA_SOURCES, (("www.space-track.org",), ("planet4589.org",), ("celestrak.org",)))],
    # D-118: a recorded exception, a compiled schedule
    _source("sources-launches", "data", "Upcoming launches", "Launch Library 2 (The Space Devs)", "https://thespacedevs.com",
            "A compiled schedule. Once a launch has happened, its objects come from Space-Track and GCAT.", ("ll.thespacedevs.com",)),
    _source("sources-coming-down", "data", "Coming down", "USSPACECOM via Space-Track.org", "https://www.space-track.org/",
            "Forecasts of when and where objects will re-enter (its Tracking and Impact Prediction messages)."),
    _source("sources-history", "data", "History", "GCAT (J. McDowell, planet4589.org)", "https://planet4589.org/space/gcat/",
            "Every launch and object since 1957: what went up, what broke up, and what came down and where. "
            "CC BY 4.0."),
    # D-140, and the fleets' decisions in the fleet_facts dataset (D-134, D-136), each read from the FCC's own document
    _source("sources-fcc", "data", "US licences and filings", "US Federal Communications Commission (FCC)", "https://www.fcc.gov",
            "The US regulator’s decisions on a fleet’s licences, on that fleet’s page, each linked to the FCC’s own document. The "
            "satellite filings in its filing system since 1960 (FCC, International Communications Filing System (ICFS)), with the requests and decisions in its notices since January 2026, are "
            "listed under US satellite filings in Data, to search and to download, and matched to their fleets on the Fleets pages. " + FCC_CREDIT + ". US government works carry no copyright.", ("docs.fcc.gov", "api.fcc.gov")),
    # D-126, D-128: a recorded exception, kept by volunteers
    _source("sources-radio", "data", "Radio frequencies", "SatNOGS DB", "https://db.satnogs.org", "A catalogue kept by volunteers. ",
            ("db.satnogs.org",), licence=("CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/")),
    _source("sources-amsat", "data", "Heard on the radio", "AMSAT, https://status.amsat.org", "https://status.amsat.org",
            "Satellite status data: how many times each satellite was reported and when, never who by. The names "
            "operators use come from AMSAT, or from CelesTrak's amateur radio group. CC BY 4.0.", ("status.amsat.org",)),
    # D-096: a recorded exception, credited word for word wherever its orbit history is shown
    _source("sources-orbit-history", "data", "Orbit history, 2026", "SatChecker (IAU CPS SatHub)", "https://cps.iau.org",
            SATCHECKER_CREDIT + ". January to mid-November 2026, on the Orbit changes pages only. Other years come "
            "straight from Space-Track.", ("satchecker.cps.iau.org",), more=("SatChecker's acknowledgement", SATCHECKER_ACKNOWLEDGEMENT)),
    _source("sources-countries", "data", "Country names", "ISO 3166, through pycountry", "https://pypi.org/project/pycountry/",
            "The names of owners' countries."),
    _source("sources-launch-sites", "data", "Launch site countries", "GeoNames", "https://www.geonames.org",
            "Matches the country names GCAT uses and says which country a launch site is in. CC BY 4.0."),
    _source("sources-places", "data", "Place names", "Natural Earth", "https://www.naturalearthdata.com",
            "The Passes page's place names, such as \"near Leeds\", and its big-city buttons, from Natural Earth's "
            "1:10m populated places. Public domain.", ("raw.githubusercontent.com", "www.naturalearthdata.com")),
    _source("sources-time-zones", "data", "Time zones", "IANA Time Zone Database", "https://www.iana.org/time-zones",
            "The Passes page suggests a starting place from your device's time zone. Public domain.", ("data.iana.org", "www.iana.org")),
    _source("sources-compass", "data", "Compass", "NOAA, World Magnetic Model", "https://www.ncei.noaa.gov/products/world-magnetic-model",
            "Look now turns a phone compass's magnetic north into true north. Public domain.", ("www.ncei.noaa.gov",)),
    # D-150: asked for by the visitor's browser once they press, never by SatTrack
    _source("sources-weather", "data", "Cloud forecast", "Weather data by Open-Meteo.com", "https://open-meteo.com/",
            "Cloud for the next 7 days on the Passes pages, from national weather services' models. Your browser asks for it, and only if "
            "you press for it.", licence=("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/")),
    _source("sources-positions", "data", "Positions", "satellite.js", "https://github.com/shashwatak/satellite-js",
            "Works out positions and pass times in your browser from the element sets, with the SGP4 model. MIT."),
    _source("sources-earth", "pictures", "The Earth", "Natural Earth", "https://www.naturalearthdata.com",
            "The Earth's picture on every globe, and the outlines on the maps (public domain)."),
    _source("sources-globe", "pictures", "The tracker's globe", "CesiumJS", "https://cesium.com/platform/cesiumjs/",
            "Draws the globes in the tracker, re-entries and close passes (Apache-2.0). Those on the front page and "
            "Upcoming launches are SatTrack's own."),
    # D-155 (vendor/sea_ice.py)
    _source("sources-sea-ice", "pictures", "Sea ice", "NASA National Snow and Ice Data Center", "https://doi.org/10.5067/RA1MIJOYPK3P",
            "The white over the polar seas is a typical March, not today's ice: the sea ice measured by the AMSR2 instrument on Japan's "
            "GCOM-W satellite, averaged over 36 March days from 2013 to 2024 and recoloured.",
            more=("How it is cited", f"{SEA_ICE_CITATION}. {GIBS_ACKNOWLEDGEMENT}")),
    # look refresh (owner, 13 Dec 2026): the pictures behind and on the globe; NASA's own pages
    # (vendor/sky_faces.py, vendor/night_lights.py)
    _source("sources-sky", "pictures", "Sky", "NASA/Goddard Space Flight Center Scientific Visualization Studio", "https://svs.gsfc.nasa.gov/4851",
            "Deep Star Maps 2020: the stars and the Milky Way behind the globe, from the Hipparcos-2, Tycho-2 "
            "and Gaia DR2 catalogues (ESA/Gaia/DPAC). The Moon's picture comes with CesiumJS."),
    _source("sources-lights", "pictures", "City lights", "NASA Earth Observatory", "https://science.nasa.gov/earth/earth-observatory/",
            "Black Marble 2016 (Suomi NPP VIIRS): the city lights on the globe's night side, the lights only, "
            "recoloured."),
    # THIRD_PARTY_NOTICES.md: static/reentries and static/uses, each picture's NASA number beside it on its page
    _source("sources-photographs", "pictures", "Photographs", "NASA", "https://images.nasa.gov",
            "The photographs on the What satellites do pages and of the biggest objects that re-entered. Each says who took it and "
            "gives its NASA number. Free to use with credit."),
]
# Addresses in the ingestion code that are no source of data a visitor sees, each with the reason
NOT_SOURCES = {"github.com": "links to code and documentation", "www.sattrackapp.com": "SatTrack's own addresses"}

SITE = "https://www.sattrackapp.com"
DOCS = "https://pseud-acc.github.io/SatTrack/"   # column definitions and lineage (the dbt docs site)

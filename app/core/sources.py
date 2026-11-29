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
     "Owners, operators, manufacturers, launches, missions and status. CC BY 4.0."),
    ("Groupings", "CelesTrak (Dr T.S. Kelso)", "https://celestrak.org/",
     "Constellation and satellite system groups, completed from GCAT."),
]

CAUTION = "Public element sets must not be used for conjunction (collision) assessment."

SITE = "https://www.sattrackapp.com"
DOCS = "https://pseud-acc.github.io/SatTrack/"   # column definitions and lineage (the dbt docs site)

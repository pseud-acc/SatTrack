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

SITE = "https://www.sattrackapp.com"
DOCS = "https://pseud-acc.github.io/SatTrack/"   # column definitions and lineage (the dbt docs site)

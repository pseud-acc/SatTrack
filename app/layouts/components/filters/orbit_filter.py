"""
Orbit filter (D-067): five classes, any combination on, each button with its own info card on hover (owner,
26 Nov 2026); the (i) card is a short explainer that points to them (owner, 27 Nov 2026).

The values are the data's orbit_class (full names, so a record explains itself); the buttons show the abbreviation
(owner, 30 Nov 2026: option a, "LEO · MEO · GSO · GEO · vHEO") and each card names it in full. The cards describe the
rule the pipeline uses (helper__classify_orbit_class: by period, inclination and eccentricity from Space-Track GP),
with GCAT's orbit classes for the edges and NASA Earth Observatory's names (owner, 29 Nov 2026: "NASA is the right
source - can be trusted. GCAT - fine to use"). Never a bare "HEO": GCAT's HEO is a shape (highly elliptical), so very
high orbits are "vHEO" (GCAT writes VHEO; the lowercase v is the owner's choice).
"""

from dash import dcc, html
import dash_bootstrap_components as dbc

from app.helper.helper__app_data import DEFAULT_ORBITS, ORBIT_ABBREVIATIONS

# Orbit class -> (indicative height, how SatTrack decides it). Heights are above the equator for a circular orbit with
# that period (Kepler's third law, WGS 84): 127 min -> 1,992 km; 23 h / 1 sidereal day / 25 h -> 34,683 / 35,786 /
# 37,030 km. Indicative only: the class is decided by the period, not the height.
_DETAILS = {
    "Low Earth orbit": ("up to about 2,000 km", "Goes round the Earth in under 2 hours 7 minutes. E.g. the ISS."),
    "Medium Earth orbit": ("about 2,000 to 34,700 km on average",
                           "Takes from 2 hours 7 minutes to 23 hours per orbit. E.g. GPS, and Molniya orbits, "
                           "which swing far out and back."),
    "Geosynchronous orbit": ("about 34,700 to 37,000 km on average",
                             "Goes round about once a day (23 to 25 hours), but tilted or drifting, so it moves over "
                             "the ground. Geostationary satellites are their own option: pick both to see the whole "
                             "geosynchronous ring."),
    "Geostationary orbit": ("about 35,786 km, over the equator",
                            "Goes round once a day on a circular path over the equator, so it stays above one spot "
                            "on the ground."),
    "Very high Earth orbit": ("further out than the geosynchronous ring",
                              "Takes longer than 25 hours per orbit (GCAT's VHEO). E.g. the Chandra X-ray "
                              "telescope."),
}
# Orbit class -> (button, card title, height, rule): the title names the abbreviation, e.g. "Very high Earth orbit (vHEO)"
ORBIT_HELP = {orbit: (ORBIT_ABBREVIATIONS[orbit], f"{orbit} ({ORBIT_ABBREVIATIONS[orbit]})", *details)
              for orbit, details in _DETAILS.items()}
SOURCE_NOTE = "Classes after GCAT (J. McDowell); names after NASA Earth Observatory."


def _option(orbit):
    # The label is a span with an id so its own tooltip can target it (the input itself is visually hidden).
    button = ORBIT_HELP[orbit][0]
    return {"label": html.Span(button, id=f"orbit-opt-{button}"), "value": orbit}


def _card(orbit):
    button, title, height, rule = ORBIT_HELP[orbit]
    return dbc.Tooltip(html.Div([html.Strong(title), html.Br(), html.Em(f"Height: {height}"), html.Br(), rule],
                                className="st-tip-body"),
                       target=f"orbit-opt-{button}", placement="bottom", delay={"show": 150, "hide": 50})


def create_orbit_filter(options):
    """
    @param options: (dict) the sidebar options (options["orbit"]: the five classes in display order)
    @return: html.Div with the label and (i) card, the segmented control (id orbit-filter-checkbox) and a hover card
             per button
    """
    return html.Div([
        html.Label([
            "Orbit ",
            html.I(className="st-icon st-icon-info", id="orbit-info-icon")
        ], className="st-lbl"),
        # A short explainer; each button's own card has the definition (owner, 27 Nov 2026: the (i) card repeated them)
        dbc.Tooltip(html.Div([
            "Orbits are grouped by how long they take to go round the Earth, which sets how high they fly.",
            html.Br(), html.Em("Hover over an orbit for its definition."), html.Br(), html.Em(SOURCE_NOTE),
        ], className="st-tip-body"), target="orbit-info-icon", placement="right"),
        dcc.Checklist(
            options=[_option(orbit) for orbit in options["orbit"]],
            value=list(DEFAULT_ORBITS),   # every orbit class (owner, 26 Nov 2026; roadmap 3.3a)
            id="orbit-filter-checkbox",
            className="st-seg st-seg-multi st-seg-fit mb-3",
            inline=True
        ),
        *[_card(orbit) for orbit in options["orbit"]],
    ])

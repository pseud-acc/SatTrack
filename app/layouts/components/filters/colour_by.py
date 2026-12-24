"""
"Colour by" (roadmap 3.13, D-072): what the globe's dot colours mean, in the panel's Colour tab. Status stays the
default (D-050). The key under the choices (id colour-key) and the one on the globe are drawn by the viewer
(static/viewer/viewer.js drawKey) from the objects shown now, so they carry live counts; the page renders the status
key so something shows before the globe has loaded.
"""

from dash import dcc, html

# value -> (name, what it shows). Owner is the owner country (owner_country, as the Owner filter); Operator the
# organisation running it today (current_operator_group_name, as the Operator filter; D-061, D-073, D-120 as built;
# the operator at launch in files before schema 6). System is the one the object was built for
# (primary_satellite_system_name, D-047), not every system it serves (the System filter's satellite_system_names).
COLOUR_BY = {
    "status": ("Status", "Working or not. The usual view."),
    "type": ("Type", "Payload, rocket body or debris."),
    "orbit": ("Orbit", "LEO, MEO, GSO, GEO or VHEO, by orbital period."),
    "owner": ("Owner", "The six countries or organisations owning the most objects shown; the rest grey."),
    "operator": ("Operator", "The six companies or agencies running the most objects shown, e.g. SpaceX; the rest grey."),
    "constellation": ("Constellation", "The six largest constellations shown; the rest grey."),
    "system": ("System", "The six largest satellite systems shown, e.g. GPS; the rest grey."),
}
DEFAULT_COLOUR = "status"


# Choices that need a field newer data files carry: hidden while the app is served a file without it (D-073). Operator
# still needs schema 4's operator_group_name: before schema 6 it stands in for today's operator
NEEDS = {"operator": "operator_group_name"}


def offered(fields):
    """The choices the data can colour by: fields is the objects dataset's record fields."""
    return [v for v in COLOUR_BY if NEEDS.get(v) is None or NEEDS[v] in fields]


def colour_from(search, choices=None):
    """The colour choice from a tracker link's query string (?colour=orbit), or the default."""
    from urllib.parse import parse_qs
    asked = parse_qs((search or "").lstrip("?")[:2000]).get("colour", [""])[0]
    return asked if asked in (choices or COLOUR_BY) else DEFAULT_COLOUR


def _choice(value, colour, shown=True):
    # A button per choice (role radio): dcc.RadioItems fails in Dash 4 when an option's label is a component, and each
    # choice shows its name over what it shows
    name, note = COLOUR_BY[value]
    return html.Button([html.Span(name, className="st-colour-name"), html.Span(note, className="st-colour-note")],
                       id=f"colour-by-{value}", n_clicks=0, role="radio", className="st-colour-choice", hidden=not shown,
                       **{"aria-checked": "true" if value == colour else "false"})


def _status_key():
    return [html.Div([html.Span(className="st-key-swatch st-swatch-active"), html.Span("Active", className="st-key-label"),
                      html.Span(className="st-key-count")], className="st-key-row"),
            html.Div([html.Span(className="st-key-swatch st-swatch-inactive"),
                      html.Span("Inactive", className="st-key-label"), html.Span(className="st-key-count")],
                     className="st-key-row")]


def create_colour_by(colour=DEFAULT_COLOUR, choices=None):
    """
    @param colour: (str) the choice the page opens with (colour_from)
    @param choices: (list) the choices the data offers (offered); the others are in the page but hidden
    @return: html.Div with the choice (store id colour-by), its buttons (colour-by-<value>) and the key (colour-key)
    """
    return html.Div([
        dcc.Store(id="colour-by", data=colour),
        html.Div("Colour the dots by", className="st-lbl", id="colour-by-label"),
        html.Div([_choice(v, colour, v in (choices or COLOUR_BY)) for v in COLOUR_BY], className="st-colour-list", role="radiogroup",
                 **{"aria-labelledby": "colour-by-label"}),
        html.Div([
            html.Label("Key", className="st-lbl"),
            html.Div(_status_key() if colour == "status" else [], id="colour-key", className="st-key",
                     role="status", **{"aria-live": "polite"}),
        ], className="st-colour-key"),
    ])

"""
"Colour by" (roadmap 3.13, D-072): what the globe's dot colours mean, in the panel's Colour tab. Status stays the
default (D-050). The key under the choices (id colour-key) and the one on the globe are drawn by the viewer
(static/viewer/viewer.js drawKey) from the objects shown now, so they carry live counts; the page renders the status
key so something shows before the globe has loaded.
"""

from dash import dcc, html

# value -> (name, what it shows). Owner is the owner country (owner_country, as the Owner filter), not the company.
COLOUR_BY = {
    "status": ("Status", "Working or not. The usual view."),
    "type": ("Type", "Payload, rocket body or debris."),
    "orbit": ("Orbit", "LEO, MEO, GSO, GEO or VHEO, by orbital period."),
    "owner": ("Owner", "The six countries or organisations owning the most objects shown; the rest grey."),
    "constellation": ("Constellation", "The six largest constellations shown; the rest grey."),
}
DEFAULT_COLOUR = "status"


def colour_from(search):
    """The colour choice from a tracker link's query string (?colour=orbit), or the default."""
    from urllib.parse import parse_qs
    asked = parse_qs((search or "").lstrip("?")[:2000]).get("colour", [""])[0]
    return asked if asked in COLOUR_BY else DEFAULT_COLOUR


def _choice(value, colour):
    # A button per choice (role radio): dcc.RadioItems fails in Dash 4 when an option's label is a component, and each
    # choice shows its name over what it shows
    name, note = COLOUR_BY[value]
    return html.Button([html.Span(name, className="st-colour-name"), html.Span(note, className="st-colour-note")],
                       id=f"colour-by-{value}", n_clicks=0, role="radio", className="st-colour-choice",
                       **{"aria-checked": "true" if value == colour else "false"})


def _status_key():
    return [html.Div([html.Span(className="st-key-swatch st-swatch-active"), html.Span("Active", className="st-key-label"),
                      html.Span(className="st-key-count")], className="st-key-row"),
            html.Div([html.Span(className="st-key-swatch st-swatch-inactive"),
                      html.Span("Inactive", className="st-key-label"), html.Span(className="st-key-count")],
                     className="st-key-row")]


def create_colour_by(colour=DEFAULT_COLOUR):
    """
    @param colour: (str) the choice the page opens with (colour_from)
    @return: html.Div with the choice (store id colour-by), its buttons (colour-by-<value>) and the key (colour-key)
    """
    return html.Div([
        dcc.Store(id="colour-by", data=colour),
        html.Div("Colour the dots by", className="st-lbl", id="colour-by-label"),
        html.Div([_choice(v, colour) for v in COLOUR_BY], className="st-colour-list", role="radiogroup",
                 **{"aria-labelledby": "colour-by-label"}),
        html.Div([
            html.Label("Key", className="st-lbl"),
            html.Div(_status_key() if colour == "status" else [], id="colour-key", className="st-key",
                     role="status", **{"aria-live": "polite"}),
        ], className="st-colour-key"),
    ])

"""The Passes page, /passes (roadmap 7.1; decisions D-081 and D-082): when a satellite passes over the visitor's place.

Everything the page does happens in the browser (static/passes/): the visitor's place, the pass predictions (SGP4,
satellite.js) and the lists. The server renders only this host element with same-origin addresses in data-config
(app/core/viewer.py passes_config). assets/10_passes.js sees the element arrive and loads static/passes/passes.js,
which builds the page inside it. No Dash callback reads or writes anything here, so the visitor's place never reaches
the server: it is not in a callback, a request or the address (D-081). A link may carry the satellite
(/passes?sat=25544), which the script reads from the address itself.

When the self-hosted files are missing or don't verify (the same check as the tracker's map, D-080), the page says the
predictions aren't available instead of loading.
"""
import json

from dash import html

from app.core.state import get_app_data
from app.core.viewer import passes_config, viewer_state

PAGE_ID = "page-passes"
UNAVAILABLE_TEXT = ("Pass predictions aren't available right now. The tracker's list and the In orbit pages work as "
                    "usual.")


def create_passes_layout():
    """The host element for the pass predictor, or the "unavailable" message."""
    state = viewer_state()
    if not state["available"]:
        return html.Div(html.P(UNAVAILABLE_TEXT, className="st-passes-wait", role="alert"),
                        id=PAGE_ID, className="st-passes")
    return html.Div(html.P("Loading the pass predictor…", className="st-passes-wait", role="status"),
                    id=PAGE_ID, className="st-passes",
                    **{"data-config": json.dumps(passes_config(state["manifest"], _filter_options(), loaded_datasets()),
                                                    sort_keys=True)})


def _filter_options():
    """The tracker panel's dropdown options (owner, launch vehicle, purpose, constellations, systems), or none when
    the app data can't be read: the Filter screen then offers the other filters only."""
    try:
        from app.core.state import get_app_data
        return get_app_data()["filter"]["options"]
    except Exception:   # noqa: BLE001 - the page must still load
        return None


def loaded_datasets():
    """The browser datasets the app holds now (the reference data among them, D-082), or none if it can't say."""
    try:
        return set(get_app_data()["data"].get("datasets", {}))
    except Exception:   # noqa: BLE001 - the page still renders; it leaves out what the reference data feeds
        return set()

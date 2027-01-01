#!/usr/bin/env python

"""
SatTrack Production Server

This module runs the SatTrack App on a production server.

Usage:
    $ python run_app.py

Features:
    - Production-ready satellite visualization
    - Optimized for Heroku deployment

Todo:
    *

"""

## Packages

import pandas as pd
from flask import Flask
from dash import Dash
from dash import Dash, html, dcc, page_registry, page_container
import dash_bootstrap_components as dbc
from dash.dependencies import Input, Output, State

## Internal Modules

# app data initialization
from app.core.state import get_app_data

# Callback registry
from app.callbacks.callback_registry import register_all_callbacks

# Layout components
from app.layouts.layout_navbar import create_navbar
from app.layouts.layout_home import create_dash_layout as create_dash_layout_home
from app.layouts.layout_sat_visualisations import create_dash_layout as create_dash_layout_sat_visualisations
from app.layouts.layout_pages import (create_about_layout, create_events_layout, create_explore_layout, create_faq_layout,
                                      create_privacy_layout, create_sources_layout)
from app.layouts.layout_passes import create_passes_layout
from app.layouts.components.footer import create_footer
from app.callbacks.callback_navbar import events_key, moved_to, page_for, page_title, view_key

## >>>>>>>> Initialize App <<<<<<<<<<<<

# Instantiate Dash App
# No external stylesheets: Bootstrap 5.3.8, the IBM Plex Sans font and SatTrack's design tokens are committed under
# assets/ and served by the app (D-044, roadmap 3.12); Dash loads them in filename order on every page.
# Compression (flask-compress, Dash's compress=True) adds the encoding to a file's ETag ("…:zstd"), so the browser's
# If-None-Match never matches the file's own ETag and the view sends the whole file again. flask-compress then checks
# the request against the new ETag itself, but for streamed responses (every file sent from disk) only on the
# endpoints listed here; its default is Flask's /static alone, which left /assets/ answering 200 to every repeat.
# The check runs before the compressed body is generated, so a 304 costs no compression. Read when Dash creates
# flask-compress, so it is set on the server before the Dash app is made (tests/app/test_app.py checks the names).
COMPRESS_CONDITIONAL_ENDPOINTS = [
    "static",                # /static/<path>: the viewer, Passes and page scripts, the sky and night-lights pictures
    "_dash_assets.static",   # /assets/<path>: the stylesheets and scripts every page loads
    "serve_vendor",          # /static/vendor/<path>: Cesium, when the client takes none of its pre-compressed copies
]
server = Flask(__name__)
server.config["COMPRESS_STREAMING_ENDPOINT_CONDITIONAL"] = COMPRESS_CONDITIONAL_ENDPOINTS
app = Dash(__name__, server=server, compress=True)  # zstd/brotli/gzip (flask-compress)

# `server` is the underlying flask app (used by gunicorn in the Heroku production deployment)

# The page every address starts from. Nothing in it comes from another site; Google
# Analytics is added in the browser, only once a visitor allows it (assets/12_analytics_choice.js, D-139).
app.index_string = """<!DOCTYPE html>
<html lang="en" data-bs-theme="dark">
    <head>
        {%metas%}
        <title>{%title%}</title>
        <meta name="viewport" content="width=device-width, initial-scale=1, shrink-to-fit=no">
        {%favicon%}
        {%css%}
    </head>
    <body>
        {%app_entry%}
        <footer>
            {%config%}
            {%scripts%}
            {%renderer%}
        </footer>
    </body>
</html>"""

## >>>>>>>> Initialize App Data <<<<<<<<<<<<

# Initialize app data (satellite catalog, filters, visualization configs)
app_data = get_app_data()

def serve_layout():
    """The page shell, built for every page load (Dash calls it), so the top bar's "Data updated" time follows a
    data reload (roadmap 4.1, D-069)."""
    return html.Div([
        dcc.Location(id='url', refresh=False),  # URL router component
        create_navbar(),  # Persistent navigation bar
        page_title(),  # the browser tab's title as pages change without a reload (D-132)
        html.Div(id='navbar-content'),  # Container for navbar state updates
        html.Main(id='page-content'),  # Main content area (dynamically updated): the page's one main landmark
        create_footer(),  # Version and build, on every page (D-066)
    ])


# Define app layout with URL routing
app.layout = serve_layout

# Pages are rendered into page-content by the router below, so their components are not in app.layout at start-up.
# Dash checks every callback against this layout instead: the shell plus every page. Without it the browser logs
# "ID not found in layout" for each tracker callback on every page load, which hides real wiring errors.
app.validation_layout = html.Div([
    serve_layout(),
    create_dash_layout_home(app),
    create_explore_layout(), create_sources_layout(), create_faq_layout(), create_about_layout(), create_privacy_layout(),
    create_passes_layout(),
    create_dash_layout_sat_visualisations(app),
])

## >>>>>>>> Register Callbacks <<<<<<<<<<<<

# Register all callbacks using the centralized registry
# This includes: 3D viz, 2D viz, table, filters and navbar
register_all_callbacks(app)

# Browser data files (docs/app-data-contract.md): GET /data/<dataset>.json, pre-compressed, with an ETag
from app.core.data_files import register_data_routes  # noqa: E402
register_data_routes(server)
from app.core.data_api import register_api_routes  # noqa: E402
register_api_routes(server)   # D-122: the open JSON API under /data/v1 (latest, dated copies, indexes)
from app.core.data_select import register_select_routes  # noqa: E402
register_select_routes(server)   # D-124: one satellite, named groups and filtered groups, as URLs
from app.core.orbit_history import register_history_routes  # noqa: E402
register_history_routes(server)   # 404 unless SATTRACK_ORBIT_CHANGES=1 (D-106)
from app.core.close_pass_history import register_close_pass_history_routes  # noqa: E402
register_close_pass_history_routes(server)   # D-111: day files listed in the close_pass_history_index dataset
from app.core.close_pass_query import register_close_pass_query_route  # noqa: E402
register_close_pass_query_route(server)   # long history ranges: counts and one page of passes (app/core/close_pass_query.py)

# Newly published data without a restart (roadmap 4.1, D-069): a cheap check of the pointer before requests, at most
# once per SATTRACK_DATA_CHECK_SECONDS per worker, in the background
from app.core.state import register_data_reload  # noqa: E402
register_data_reload(server)

# The list download (roadmap 5.5, D-063): POST /download/objects.csv, the objects a filter spec selects as a CSV
from app.core.list_download import register_download_route  # noqa: E402
register_download_route(server, get_app_data)

# Cesium viewer (roadmap 3.2): self-hosted vendor files, and the security headers (D-080: always on).
# After every callback is registered: the CSP hashes cover the clientside callbacks' inline scripts.
from app.core.viewer import register_viewer  # noqa: E402
register_viewer(app)
from app.core.lazy_grid import install as load_grid_on_demand  # noqa: E402
load_grid_on_demand(app)   # the List tab's grid script only when the tab opens (D-105)
from app.core.visit_count import register_visit_count  # noqa: E402
register_visit_count(server)   # D-137: off unless SATTRACK_VISIT_COUNT names a store

# Pages that moved (the menu by topic, D-147; app/core/addresses.py holds the list): the old addresses answer with a
# permanent redirect before Dash renders, keeping the query string (the browser keeps the #hash). Registered after the
# HTTPS redirect (register_viewer), so plain HTTP goes to HTTPS first. 301 for GET and HEAD; 308 (also permanent,
# keeps the method) for anything else, as D-074 does.
@server.before_request
def redirect_moved_pages():
    from flask import redirect, request
    new = moved_to(request.path, request.query_string.decode("latin-1"))
    return redirect(new, code=301 if request.method in ("GET", "HEAD") else 308) if new else None


# A page per object (roadmap 5.4, D-062): GET /satellite/<SATCAT number>, written in full by the server so search
# engines and link previews can read it; plus /sitemap.xml and /robots.txt
from app.core.satellite_page import register_satellite_routes  # noqa: E402
register_satellite_routes(app)
# The Fleets section (D-120): /fleets and a page per constellation and satellite system, written by the server like
# the page per object
from app.core.fleet_pages import register_fleet_routes  # noqa: E402
register_fleet_routes(app)
# Satellite radio (D-128): /radio, the amateur satellites' frequencies and every signal overhead
from app.core.radio import register_radio_routes  # noqa: E402
register_radio_routes(app)
from app.core.satellite_uses import register_use_routes  # noqa: E402
register_use_routes(app)   # D-144: /what-satellites-do and a page for each use
from app.core.who_its_for import register_for_routes  # noqa: E402
register_for_routes(app)   # D-144: /for and its guides
from app.core.alerts import register_alert_routes  # noqa: E402
register_alert_routes(app)   # D-149: /alerts, and its news as calendar and feed addresses
from app.core.launches import register_launch_routes  # noqa: E402
from app.core.launches_entry import register_launches_entry  # noqa: E402
from app.core.reentries_entry import register_reentries_entry  # noqa: E402
register_launch_routes(server)   # D-130: one launch as a calendar file
register_launches_entry(app)   # D-147: /launches, the subject's way in
register_reentries_entry(app)   # D-148: /re-entries, the same
# The Data section (/data, /data/<dataset>, /data/dictionary, /data/api) and its downloads
from app.core.data_pages import register_data_pages  # noqa: E402
register_data_pages(app)
from app.core.page_intro import install as install_page_intros  # noqa: E402
install_page_intros(app)   # each page's own title, description and first words before any script runs; 404s, after the redirects above (D-132)

## >>>>>>>> Define Page Routing + Layouts <<<<<<<<<<<<

@server.route("/explore/fragment/<view>")
def explore_fragment(view):
    """One Explore view, drawn at start-up (app/core/explore_render.py); assets/09_explore.js puts it in the page."""
    from flask import abort, Response
    data = get_app_data()["data"]
    fragment = data.get("explore_html", {}).get(view)
    if fragment is None:
        abort(404)
    if view in ("close-passes", "orbit-changes"):   # Events > Close passes, Orbit changes: the tracker's self-hosted Cesium
        from app.core.close_passes import SLOT
        from app.core.viewer import viewer_state, VENDOR_URL
        manifest = viewer_state()["manifest"]
        cesium = next((f"{VENDOR_URL}{p['dest']}/" for p in (manifest or {}).get("packages", []) if p["name"] == "cesium"), "")
        fragment = fragment.replace(SLOT, f'data-cesium="{cesium}"', 1)
        if view == "orbit-changes":
            from app.core.orbit_changes import SAT_SLOT
            satjs = next((f"{VENDOR_URL}{p['dest']}/" for p in (manifest or {}).get("packages", []) if p["name"] == "satellite.js"), "")
            fragment = fragment.replace(SAT_SLOT, f'data-satjs="{satjs}"', 1)
    if view == "close-passes" and "orbit-history" in data.get("explore_html", {}):
        # each object in the close-pass card links to its orbit history, only when that page exists
        fragment = fragment.replace('id="cp-ev"', 'id="cp-ev" data-oh="1"', 1)
    if view == "summary":   # the Re-entries card's "N coming down soon" line depends on the time (D-077)
        from app.core import explore_forecasts, explore_landing
        for slot, rows in explore_landing.live_rows(data, explore_forecasts.now()).items():   # Fleets, stations, close passes, orbit changes (D-147)
            fragment = fragment.replace(slot, rows, 1)
        count = explore_forecasts.soon_count(data.get("forecasts"))
        fragment = fragment.replace(
            "<!--fx-soon-->", f'<span class="x-fx-soon" id="explore-card-forecasts">{count} coming down soon</span>' if count else "")
        # Look refresh: the Re-entries row carries the name its page and the menu have, "Re-entries in numbers", when that page
        # is the one shown (forecasts published)
        if (data.get("forecasts") is not None
                and "reentries_numbers" in data.get("explore_html", {})):
            fragment = fragment.replace('x-lname">Re-entries</strong>', 'x-lname">Re-entries in numbers</strong>', 1)
    return Response(fragment, mimetype="text/html", headers={"Cache-Control": "no-cache"})


@server.route("/explore/fragment/reentries/<path:sub>")
def reentry_fragment(sub):
    """The parts of Explore › Re-entries when re-entry forecasts are published (app/core/explore_forecasts.py):
    overview, soon, history, <SATCAT number>. Drawn per request: what they say depends on the time."""
    from flask import abort, Response
    from app.core import explore_forecasts
    from app.core.viewer import reentry_urls
    data = get_app_data()["data"]
    forecasts, history = data.get("forecasts"), data.get("explore_html", {}).get("reentries")
    drawn = data.get("explore_html", {})
    fragment = (explore_forecasts.fragment(forecasts, sub, history, data.get("reentry_history_figures"),
                                           numbers_html=drawn.get("reentries_numbers"), records=data.get("reentry_records"),
                                           urls=reentry_urls())
                if forecasts is not None and history else None)
    if fragment is None:
        abort(404)
    return Response(fragment, mimetype="text/html", headers={"Cache-Control": "no-cache"})


@server.route("/explore/fragment/launches/<path:sub>")
def launch_fragment(sub):
    """The Launches pages written by the server (app/core/launch_pages.py; D-143): every, countries, or one launch by its number.
    Drawn per request: how long a satellite has been up depends on the day."""
    from flask import abort, Response
    from app.core import launch_pages
    data = get_app_data()["data"]
    fragment = launch_pages.fragment(sub, data.get("launch_history"), data.get("launches_by_country") or "", data.get("records"),
                                     data.get("reentry_records"), launch_pages.now())
    if fragment is None:
        abort(404)
    return Response(fragment, mimetype="text/html", headers={"Cache-Control": "no-cache"})


@app.callback(
    Output('page-content', 'children'),
    Input('url', 'pathname'),
    State('url', 'search'),
)
def display_page(pathname, search=None):
    """
    Route URL pathname to appropriate page layout.

    Args:
        pathname (str): URL pathname from dcc.Location

    Returns:
        Dash component: Page layout corresponding to pathname

    Routes:
        / - Home page (landing/welcome)
        /sat_visualisation - Live satellite tracking (3D/2D/Table)
        /passes - when a satellite passes over the visitor's place (roadmap 7.1, D-081)
        /in-orbit, /in-orbit/<view> - the catalogue summary and its views (D-059)
        /re-entries/..., /in-orbit/close-passes - each under its subject (D-147; the old addresses redirect)
        /in-orbit/orbit-changes, /in-orbit/orbit-history[/<id>] - Events > Orbit changes (D-107)
        /launches/upcoming, /launches/rockets - Launches: Coming up, Rockets and failures (D-118, D-135, D-143; /launches itself
            is written by the server, app/core/launches_entry.py)
        /launches/every, /launches/<launch number> - every launch since 1957, and each one's page (D-143)
        /sources, /faq, /about - sources and credits; questions and answers; who made SatTrack (D-071)
        /privacy - what is counted, what stays in the browser, what the hosting company handles (D-137)
    """
    page = page_for(pathname)
    if page == "tracker":
        return create_dash_layout_sat_visualisations(app, search)
    if page == "passes":
        return create_passes_layout()
    if page == "explore":   # /in-orbit is the summary, /in-orbit/<view> one view; the re-entry pages; What launches left in orbit
        return create_explore_layout(view_key(pathname))   # an unknown view shows the summary
    if page == "events":    # the Launches pages (D-143); /in-orbit/orbit-changes, /in-orbit/orbit-history[/<id>] (D-107)
        return create_events_layout(events_key(pathname), search)
    if page == "sources":
        return create_sources_layout()
    if page == "faq":
        return create_faq_layout()
    if page == "about":
        return create_about_layout()
    if page == "privacy":
        return create_privacy_layout()
    return create_dash_layout_home(app)


## >>>>>>>> Run App <<<<<<<<<<<<

if __name__ == "__main__": 
    app.run(
        debug=False, 
        host='0.0.0.0', 
        port=8050)

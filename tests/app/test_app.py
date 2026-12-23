"""Smoke tests: the Dash app as gunicorn serves it (run_app.server), on the sample data.

Scope: the app starts from the local sample (never S3); it serves its page shell and Dash's layout and
callback map; every callback id exists in the validation layout; no property is set by two callbacks; the URL
router returns the right page; every registered callback has a test file. Not in scope: browser rendering
and JavaScript, S3 reading (checked live after each deploy), the Heroku build (app-build.yml).
"""
import json
import re
from pathlib import Path

import plotly
import pytest

from _support import layout_by_id, split_outputs


def test_app_started_on_the_sample(app_module, sample_df):
    data = app_module.app_data["data"]
    assert data["data_source"] == "local"
    assert data["satcat_df"].equals(sample_df)


@pytest.mark.parametrize("path", ["/", "/_dash-layout", "/_dash-dependencies"])
def test_serves(client, path):
    # Dash returns the same page shell for every URL, so "/" stands for all pages; routing is tested below.
    assert client.get(path).status_code == 200


def test_no_property_set_by_two_callbacks(dependencies):
    outputs = [o for d in dependencies for o in split_outputs(d["output"])]
    duplicates = {o for o in outputs if outputs.count(o) > 1}
    assert not duplicates, f"set by more than one callback: {sorted(duplicates)}"


def test_every_callback_id_is_in_the_validation_layout(app_module, dependencies):
    """Dash's browser check: otherwise each page load logs 'ID not found in layout'."""
    ids = set(layout_by_id(app_module.app.validation_layout))
    used = {x["id"] for d in dependencies for x in d["inputs"] + d["state"]}
    used |= {cid for d in dependencies for cid, _ in split_outputs(d["output"])}
    assert not used - ids, f"missing from the layout: {sorted(used - ids)}"


@pytest.mark.parametrize("path, page", [
    ("/", "home"), ("/sat_visualisation", "viz"), ("/no-such-page", "home"), (None, "home"),
    ("/explore", "explore"), ("/explore/", "explore"), ("/explore/no-such-view", "explore"),
    ("/explore/systems", "systems"), ("/sources", "sources"), ("/faq", "faq"), ("/about", "about"),
    ("/about/", "about"), ("/passes", "passes"), ("/passes/", "passes")])
def test_router_returns_the_right_page(app_module, path, page):
    expected = {"home": lambda app: app_module.create_dash_layout_home(app),
                "viz": lambda app: app_module.create_dash_layout_sat_visualisations(app),
                "explore": lambda app: app_module.create_explore_layout(None),
                "systems": lambda app: app_module.create_explore_layout("systems"),
                "sources": lambda app: app_module.create_sources_layout(),
                "faq": lambda app: app_module.create_faq_layout(),
                "about": lambda app: app_module.create_about_layout(),
                "passes": lambda app: app_module.create_passes_layout()}[page](app_module.app)
    def as_json(component):
        return json.dumps(component, cls=plotly.utils.PlotlyJSONEncoder, sort_keys=True)
    assert as_json(app_module.display_page(path)) == as_json(expected)


def test_every_callback_has_a_test(dependencies):
    """Each callback's first output id must appear in a tests/app/test_callback_*.py file (the router's
    'page-content' is tested above). A new callback without a test fails here."""
    text = "\n".join(p.read_text(encoding="utf-8") for p in Path(__file__).parent.glob("test_callback_*.py"))
    untested = []
    for d in dependencies:
        cid = split_outputs(d["output"])[0][0]
        if cid != "page-content" and not re.search(rf"['\"]{re.escape(cid)}['\".]", text):
            untested.append(cid)
    assert not untested, f"callbacks without a test: {untested}"


# ---- HTTPS redirect (proposed D-074) ----------------------------------------------------------------------------
# Heroku's router ends TLS and reports the visitor's scheme in X-Forwarded-Proto; the test client sends that header
# as the router would. Expected URLs are written out by hand, not built with the app's helper.

@pytest.mark.parametrize("path, expected", [
    ("/", "https://www.sattrackapp.com/"),
    ("/sat_visualisation", "https://www.sattrackapp.com/sat_visualisation"),
    ("/satellite/25544?tab=orbit&q=ISS%20%28ZARYA%29",
     "https://www.sattrackapp.com/satellite/25544?tab=orbit&q=ISS%20%28ZARYA%29"),
    ("/data/objects.json", "https://www.sattrackapp.com/data/objects.json"),
])
def test_plain_http_is_redirected_to_https(client, path, expected):
    resp = client.get(path, base_url="http://www.sattrackapp.com", headers={"X-Forwarded-Proto": "http"})
    assert resp.status_code == 301
    assert resp.headers["Location"] == expected


def test_head_over_plain_http_is_redirected_with_301(client):
    resp = client.head("/faq", base_url="http://www.sattrackapp.com", headers={"X-Forwarded-Proto": "http"})
    assert resp.status_code == 301
    assert resp.headers["Location"] == "https://www.sattrackapp.com/faq"


def test_post_over_plain_http_is_redirected_with_308(client):
    """308 keeps the method and body (after a 301 browsers may resend a POST as a GET); the callback does not run."""
    resp = client.post("/_dash-update-component", base_url="http://www.sattrackapp.com", data="{}",
                       content_type="application/json", headers={"X-Forwarded-Proto": "http"})
    assert resp.status_code == 308
    assert resp.headers["Location"] == "https://www.sattrackapp.com/_dash-update-component"


@pytest.mark.parametrize("headers", [{"X-Forwarded-Proto": "https"}, {"X-Forwarded-Proto": "HTTPS"}, {}],
                         ids=["https", "https-upper-case", "no-header"])
@pytest.mark.parametrize("path", ["/", "/_dash-layout", "/data/objects.json"])
def test_https_or_no_forwarded_header_is_served(client, headers, path):
    """Over HTTPS, and with no header at all (local runs, tests), the request is served as before."""
    resp = client.get(path, base_url="http://www.sattrackapp.com", headers=headers)
    assert resp.status_code == 200
    assert "Location" not in resp.headers


# ---- repeat visits: 304 Not Modified whatever the encoding ----------------------------------------------------------

ENCODINGS = ["zstd", "br", "gzip", "identity", "gzip, deflate, br, zstd"]   # the last: what Chrome sends


def _shell_files(client):
    """One stylesheet and one script from /assets/ (as the page shell links them, with Dash's ?m= stamp), files from
    Flask's /static/, and a Cesium file from /static/vendor/ (the fake vendor's index.js: big enough to compress)."""
    text = client.get("/").get_data(as_text=True)
    css = re.search(r'href="(/assets/01_bootstrap[^"]+\.css[^"]*)"', text).group(1)
    js = next(u for u in re.findall(r'src="(/assets/[^"]+\.js[^"]*)"', text) if "share_link" in u)
    return [css, js, "/static/viewer/viewer.js", "/static/pages/satellite.js", "/static/vendor/cesium-1.147.0/index.js"]


@pytest.mark.parametrize("accept", ENCODINGS)
def test_a_repeat_request_for_an_unchanged_file_gets_304_whatever_the_encoding(client, accept):
    """flask-compress adds the encoding to a compressed file's ETag ("...:zstd"). The browser sends that ETag back in
    If-None-Match; the answer must be 304 with no body (before this fix /assets/ sent the whole file again, 200,
    for zstd and br), carrying the same ETag, Cache-Control and Vary: Accept-Encoding as the 200, so no cache can
    hand one encoding to a client that asked for another."""
    for url in _shell_files(client):
        first = client.get(url, headers={"Accept-Encoding": accept})
        body = first.get_data()   # read now: a streamed body needs its own request's context
        assert first.status_code == 200 and body, url
        etag = first.headers["ETag"]
        if accept in ("zstd", "br") and not url.startswith("/static/vendor/"):
            # compressed on the way out: the case the fix is for
            assert first.headers["Content-Encoding"] == accept and etag.endswith(f':{accept}"'), (url, etag)
        again = client.get(url, headers={"Accept-Encoding": accept, "If-None-Match": etag})
        assert again.status_code == 304, (url, accept, etag)
        assert again.get_data() == b"", url
        assert again.headers["ETag"] == etag, url
        assert again.headers.get("Cache-Control") == first.headers.get("Cache-Control"), url
        for resp in (first, again):
            assert "accept-encoding" in resp.headers.get("Vary", "").lower(), (url, resp.status_code)


def test_a_changed_file_is_sent_in_full(client):
    """An ETag the file no longer has (an old copy) still gets the whole file."""
    url = _shell_files(client)[0]
    resp = client.get(url, headers={"Accept-Encoding": "zstd", "If-None-Match": '"0-0-0:zstd"'})
    assert resp.status_code == 200 and resp.get_data()


def test_conditional_endpoints_are_the_file_routes(app_module):
    """The endpoints run_app.py lists for flask-compress's conditional check are real endpoints (a rename in Dash or
    Flask would quietly bring back the 200s), they are exactly the routes that send files, and the setting reached
    flask-compress."""
    server = app_module.server
    names = set(app_module.COMPRESS_CONDITIONAL_ENDPOINTS)
    adapter = server.url_map.bind("localhost")
    assert {adapter.match(u)[0] for u in ("/static/viewer/viewer.js", "/assets/03_tokens.css",
                                          "/static/vendor/cesium-1.147.0/index.js")} == names
    assert server.config["COMPRESS_STREAMING_ENDPOINT_CONDITIONAL"] == app_module.COMPRESS_CONDITIONAL_ENDPOINTS


# ---- Google Analytics: loaded after the page ------------------------------------------------------------------------

def test_the_analytics_tag_is_not_in_the_page_and_is_added_after_load(client, app_module):
    """The page HTML carries no <script src> for Google's tag (it would compete with the page's own files and the
    globe); the inline snippet queues the same commands as Google's (so the page view is counted when the tag
    arrives) and adds the tag from a load-event listener, when the browser is next idle."""
    text = client.get("/").get_data(as_text=True)
    assert not re.search(r"<script[^>]*\bsrc=[\"']https?://", text), "a third-party script in the page HTML"
    inline = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", app_module.app.index_string, flags=re.S)
    assert len(inline) == 1
    snippet = inline[0]
    queued = [snippet.index("gtag('js', new Date());"), snippet.index("gtag('config', 'G-LF4EP2J2F8');")]
    listener = snippet.index("window.addEventListener('load',")
    assert max(queued) < listener   # queued at once, before and whatever happens to the load event
    after = snippet[listener:]
    assert "requestIdleCallback" in after and "{timeout: 2000}" in after
    assert "tag.async = true;" in after
    assert "tag.src = 'https://www.googletagmanager.com/gtag/js?id=G-LF4EP2J2F8';" in after
    assert "consent" not in snippet   # no consent or cookie settings were added or changed

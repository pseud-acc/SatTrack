"""Google Analytics is gone and nothing replaced it in the browser (D-137): no other site in any page or header, no cookie
but the removal of the old ones, and a privacy page that lists what the code keeps and follows the count's setting."""
import importlib.util
import re

import pytest

from _support import REPO_ROOT
from app.layouts.layout_pages import KEPT_IN_BROWSER, create_privacy_layout

SITE = "https://www.sattrackapp.com"
PATHS = ["/", "/sat_visualisation", "/passes", "/events/launches", "/explore", "/fleets", "/radio", "/data", "/privacy", "/no-such-page"]
GOOGLE = re.compile(r"google-?analytics|googletagmanager|gtag|dataLayer|G-LF4EP2J2F8", re.I)


def words(node):
    """A Dash component's text, in order."""
    if node is None:
        return ""
    if isinstance(node, (str, int, float)):
        return str(node)
    if isinstance(node, (list, tuple)):
        return " ".join(words(n) for n in node)
    return words(getattr(node, "children", None))


def test_no_page_or_header_names_google_and_no_cookie_is_set(client):
    for path in PATHS:
        response = client.get(path)
        text = response.get_data(as_text=True)
        assert not GOOGLE.search(text) and not re.search(r"<(?:script|img|iframe|link)[^>]*\bsrc=[\"']https?://", text), path
        assert "Set-Cookie" not in response.headers, path
        policy = response.headers["Content-Security-Policy"]
        assert "http" not in policy and "google" not in policy, path


def test_no_shipped_file_mentions_the_analytics_tag():
    names = [REPO_ROOT / "run_app.py", *(REPO_ROOT / "assets").glob("*.*"), *(REPO_ROOT / "static").glob("[!v]*/*.*"),
             *(REPO_ROOT / "static" / "viewer").glob("*.*")]
    named = [p.name for p in names if p.suffix in (".py", ".js", ".css") and GOOGLE.search(p.read_text(encoding="utf-8"))]
    assert named == []


@pytest.mark.parametrize("host, domain", [("www.sattrackapp.com", "sattrackapp.com"), ("sattrackapp.com", "sattrackapp.com"),
                                          ("127.0.0.1:8050", None), ("notsattrackapp.com", None)])
def test_the_old_cookies_are_expired_where_they_were_set(app_module, host, domain):
    client = app_module.server.test_client(use_cookies=False)
    response = client.get("/about", headers={"Host": host, "Cookie": "_ga=GA1.1.1; _ga_LF4EP2J2F8=GS2; _gallery=1; mine=2"})
    sent = response.headers.getlist("Set-Cookie")
    assert sorted(c.split("=")[0] for c in sent) == ["_ga", "_ga_LF4EP2J2F8"]
    for cookie in sent:
        assert "Max-Age=0" in cookie and "Path=/" in cookie and "1970" in cookie
        assert re.findall(r"Domain=\.?([^;]+)", cookie) == ([domain] if domain else [])


def test_only_pages_clear_the_old_cookies_and_never_many(app_module):
    client = app_module.server.test_client(use_cookies=False)
    assert "Set-Cookie" not in client.get("/robots.txt", headers={"Cookie": "_ga=1"}).headers
    assert "Set-Cookie" not in client.get("/about", headers={"Cookie": "x_ga=1; other=2"}).headers
    many = "; ".join(f"_ga_{i}=1" for i in range(200))
    assert len(client.get("/about", headers={"Cookie": many}).headers.getlist("Set-Cookie")) == 10


# ---- the page ----------------------------------------------------------------------------------------------------------
def test_the_page_is_there_with_its_links_and_in_the_sitemap(client, app_module):
    assert "<title>Privacy:" in client.get("/privacy").get_data(as_text=True)
    assert f"<loc>{SITE}/privacy</loc>" in client.get("/sitemap.xml").get_data(as_text=True)
    assert '<a id="foot-privacy" href="/privacy">Privacy</a>' in client.get("/fleets").get_data(as_text=True)
    page = str(app_module.display_page("/privacy").to_plotly_json())
    assert "https://github.com/pseud-acc/SatTrack/issues" in page and "salesforce.com/company/legal/privacy" in page
    assert not re.search(r"mailto:|[\w.]+@[\w.]+|GDPR|compliant|\bD-\d", words(app_module.display_page("/privacy")))


def test_the_page_lists_every_key_the_scripts_keep():
    listed = {k for keys, _, _ in KEPT_IN_BROWSER for k in keys}
    used = set()
    scripts = [p for folder in ("viewer", "passes", "pages") for p in (REPO_ROOT / "static" / folder).glob("*.js")] + list((REPO_ROOT / "assets").glob("*.js"))
    for path in scripts:
        code = path.read_text(encoding="utf-8")
        assert not re.search(r"sessionStorage|indexedDB|document\.cookie|serviceWorker|sendBeacon", code), path.name
        for key in re.findall(r"(?:localStorage|\bstore)\.(?:getItem|setItem|removeItem|get|set)\(([^,)]+)", code):
            if key == "k":
                continue   # orbit_changes.js's own wrapper; its callers are read by the same pattern
            literal = re.match(r"[\"'`]([^\"'`$]+)", key) or re.search(rf"\b{re.escape(key)} = [\"'`]([^\"'`$]+)", code)
            assert literal, f"{path.name}: {key}"
            used.add(literal.group(1))
    assert used == listed


def test_the_page_says_visits_are_counted_only_when_they_are(app_module):
    off, on = words(create_privacy_layout(False)), words(create_privacy_layout(True))
    assert "SatTrack doesn't count visits" in off and "tally" not in off
    assert "SatTrack doesn't count visits" not in on and "The key is replaced every day" in on
    server = app_module.server
    with server.test_request_context("/privacy"):
        assert words(create_privacy_layout()) == off   # as it ships
        server.extensions["visit_count"] = object()
        try:
            assert words(create_privacy_layout()) == on
        finally:
            del server.extensions["visit_count"]


def test_the_access_log_leaves_the_visitor_out():
    """Heroku's buildpack turns gunicorn's access log on; its default format has the address, referrer and browser."""
    spec = importlib.util.spec_from_file_location("gunicorn_conf", REPO_ROOT / "gunicorn.conf.py")
    conf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conf)
    atoms = set(re.findall(r"%\(([^)]+)\)", conf.access_log_format))
    assert atoms == {"m", "U", "s", "B", "M"}

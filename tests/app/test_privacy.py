"""Google Analytics only after a yes (D-139): no page carries its tag, one script holds it, and the privacy page lists what the
code keeps and follows the count's setting. What happens in a browser: tests/e2e/test_privacy.py."""
import importlib.util
import re

from _support import REPO_ROOT
from app.layouts.layout_pages import KEPT_IN_BROWSER, create_privacy_layout

SITE = "https://www.sattrackapp.com"
PATHS = ["/", "/tracker", "/sat_visualisation", "/passes", "/launches", "/in-orbit", "/fleets", "/radio", "/data", "/privacy", "/no-such-page"]
CHOICE = REPO_ROOT / "assets" / "12_analytics_choice.js"
CLICKS = REPO_ROOT / "assets" / "12_click_count.js"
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


def test_no_page_as_sent_names_google_and_no_cookie_is_set(client):
    """The tag is added in the browser, by one script, once the visitor allows it: the page itself never carries it."""
    for path in PATHS:
        response = client.get(path)
        text = response.get_data(as_text=True)
        assert "12_analytics_choice" in text, path
        assert not re.search(r"<(?:script|img|iframe|link)[^>]*\bsrc=[\"']https?://", text) and not re.search(r"googletagmanager|gtag\(", text), path
        assert "Set-Cookie" not in response.headers, path


def test_one_script_holds_the_tag_and_it_waits_for_a_yes():
    names = [REPO_ROOT / "run_app.py", *(REPO_ROOT / "assets").glob("*.*"), *(REPO_ROOT / "static").glob("[!v]*/*.*"),
             *(REPO_ROOT / "static" / "viewer").glob("*.*")]
    named = [p.name for p in names if p.suffix in (".py", ".js", ".css") and GOOGLE.search(p.read_text(encoding="utf-8"))]
    assert named == [CHOICE.name]
    code = CHOICE.read_text(encoding="utf-8")
    assert "allow_google_signals: false, allow_ad_personalization_signals: false" in code and "globalPrivacyControl" in code


# ---- the page ----------------------------------------------------------------------------------------------------------
def test_the_page_is_there_with_its_links_and_in_the_sitemap(client, app_module):
    assert "<title>Privacy:" in client.get("/privacy").get_data(as_text=True)
    assert f"<loc>{SITE}/privacy</loc>" in client.get("/sitemap.xml").get_data(as_text=True)
    assert '<a id="foot-privacy" href="/privacy">Privacy</a>' in client.get("/fleets").get_data(as_text=True)
    page = str(app_module.display_page("/privacy").to_plotly_json())
    assert "https://github.com/pseud-acc/SatTrack/issues" in page and "salesforce.com/company/legal/privacy" in page
    assert not re.search(r"mailto:|[\w.]+@[\w.]+|GDPR|compliant|\bD-\d", words(app_module.display_page("/privacy")))


def test_the_click_count_sends_a_name_to_this_site_and_nothing_else():
    code = CLICKS.read_text(encoding="utf-8")
    assert re.findall(r"sendBeacon\(([^)]*)\)", code) == ['"/_did", name']
    assert not re.search(r"localStorage|fetch\(|XMLHttpRequest|location\b", code)


def test_the_page_lists_every_key_the_scripts_keep():
    listed = {k for keys, _, _ in KEPT_IN_BROWSER for k in keys}
    used = set()
    scripts = [p for folder in ("viewer", "passes", "pages") for p in (REPO_ROOT / "static" / folder).glob("*.js")] + list((REPO_ROOT / "assets").glob("*.js"))
    for path in scripts:
        code = path.read_text(encoding="utf-8")
        beyond = (r"sessionStorage|indexedDB|serviceWorker" + ("" if path == CHOICE else r"|document\.cookie")   # it deletes Google's
                  + ("" if path == CLICKS else r"|sendBeacon"))
        assert not re.search(beyond, code), path.name
        for key in re.findall(r"(?:localStorage|\bstore)\.(?:getItem|setItem|removeItem|get|set)\(([^,)]+)", code):
            if key == "k":
                continue   # orbit_changes.js's own wrapper; its callers are read by the same pattern
            literal = re.match(r"[\"'`]([^\"'`$]+)", key) or re.search(rf"\b{re.escape(key)} = [\"'`]([^\"'`$]+)", code)
            assert literal, f"{path.name}: {key}"
            used.add(literal.group(1))
    assert used == listed


def test_the_page_says_visits_are_counted_only_when_they_are(app_module):
    off, on = words(create_privacy_layout(False)), words(create_privacy_layout(True))
    assert "doesn't keep a count of its own" in off and "tally" not in off
    assert "doesn't keep a count of its own" not in on and "The key is replaced every day" in on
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

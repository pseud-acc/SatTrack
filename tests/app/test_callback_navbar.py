"""Callback tests: the top bar (app/callbacks/callback_navbar.py), through /_dash-update-component.

Scope (minimalist redesign, D-121): the bar's five labels, each a page, and its one menu, Tools; the label lit for the
current page: Events for every Events page, Tools for Passes (Tools > Passes over me, owner 24 Dec 2026), History for the Explore summary and its views, Data for
Sources, none for FAQ and About (their links are in the footer), the brand for the home page and any unknown path
(the router shows the home page for it). The bar has no menu button.
"""
import pytest


@pytest.mark.parametrize("path, lit", [
    ("/", "home"), ("/sat_visualisation", "viz"), ("/no-such-page", "home"),
    ("/explore", "history"), ("/explore/constellations", "history"), ("/explore/", "history"),
    ("/events", "events"), ("/explore/reentries", "history"), ("/events/reentries/history", "events"),
    ("/events/reentries/soon/", "events"), ("/sources", "data"), ("/faq", None), ("/about", None),
    ("/explorer", "home"), ("/passes", "tools"), ("/passes/", "tools"), ("/passes/x", "home")])
def test_active_link(callbacks, path, lit):
    status, out = callbacks.call("nav-home", "url.pathname", **{"url.pathname": path})
    assert status == 200
    want = {f"nav-{k}.active": k == lit for k in ("home", "viz", "events", "history", "data")}
    want["nav-tools.className"] = "nav-link st-nav-tools" + (" active" if lit == "tools" else "")
    want["nav-etc.className"] = "nav-link st-nav-etc" + (" active" if lit in ("tools", "data") else "")   # a phone's More holds both
    assert out == want


def test_the_bar_has_its_labels_each_a_page_and_the_tools_menu(callbacks):
    """Owner's picks (minimalist mocks, 23 Dec 2026): Tracker, Fleets (second), Events, History, Data; the brand goes
    home. One menu, Tools, holding Passes over me (owner, 24 Dec 2026)."""
    assert callbacks.initial("nav-home", "href") == "/"
    labels = ("nav-viz", "nav-why", "nav-fleets", "nav-events", "nav-history", "nav-data")
    assert [callbacks.initial(i, "href") for i in labels] == ["/sat_visualisation", "/what-satellites-do", "/fleets", "/events", "/explore",
                                                              "/data"]   # Data opens the Data section (its menu: Sources)
    assert callbacks.initial("nav-tools", "aria-controls") == "nav-tools-menu"
    assert callbacks.initial("nav-tools-passes", "href") == "/passes"
    gone = {"navbar-toggler", "navbar-collapse", "nav-explore", "nav-site", "nav-passes", "nav-sources",
            "nav-faq", "nav-about", "nav-events-all", "nav-explore-summary"}
    assert not gone & set(callbacks.components)

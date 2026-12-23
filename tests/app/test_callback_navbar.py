"""Callback tests: the top bar (app/callbacks/callback_navbar.py), through /_dash-update-component.

Scope (minimalist redesign, D-121): the bar's five labels, each a page, and the label lit for the current page: Events
for every Events page and Passes (Passes joins Events), History for the Explore summary and its views, Data for
Sources, none for FAQ and About (their links are in the footer), the brand for the home page and any unknown path
(the router shows the home page for it). The bar has no menu button.
"""
import pytest


@pytest.mark.parametrize("path, lit", [
    ("/", "home"), ("/sat_visualisation", "viz"), ("/no-such-page", "home"),
    ("/explore", "history"), ("/explore/constellations", "history"), ("/explore/", "history"),
    ("/events", "events"), ("/events/reentries", "events"), ("/events/reentries/history", "events"),
    ("/events/reentries/soon/", "events"), ("/sources", "data"), ("/faq", None), ("/about", None),
    ("/explorer", "home"), ("/passes", "events"), ("/passes/", "events"), ("/passes/x", "home")])
def test_active_link(callbacks, path, lit):
    status, out = callbacks.call("nav-home", "url.pathname", **{"url.pathname": path})
    assert status == 200
    assert out == {f"nav-{k}.active": k == lit for k in ("home", "viz", "events", "history", "data")}


def test_the_bar_has_five_labels_each_a_page(callbacks):
    """Owner's picks (minimalist mocks, 23 Dec 2026): Tracker, Fleets (second), Events, History, Data; the brand goes
    home. No menus: no label has entries under it."""
    assert callbacks.initial("nav-home", "href") == "/"
    labels = ("nav-viz", "nav-fleets", "nav-events", "nav-history", "nav-data")
    assert [callbacks.initial(i, "href") for i in labels] == ["/sat_visualisation", "/fleets", "/events", "/explore",
                                                              "/sources"]
    gone = {"navbar-toggler", "navbar-collapse", "nav-tools", "nav-explore", "nav-site", "nav-passes", "nav-sources",
            "nav-faq", "nav-about", "nav-events-all", "nav-explore-summary"}
    assert not gone & set(callbacks.components)

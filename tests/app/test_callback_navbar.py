"""Callback tests: the top bar (app/callbacks/callback_navbar.py), through /_dash-update-component.

Scope (the menu by topic, D-147): the bar's seven labels, each a page; the label lit for the current page: Launches,
Re-entries and In orbit for their pages, Passes for Passes over me, Data for Sources, none for FAQ and About (their
links are in the footer), the brand for the home page and any unknown path (the router shows the home page for it).
More stands in for Data on a phone. Every other page's label: tests/app/test_menu_by_topic.py.
"""
import pytest

LABELS = ("home", "viz", "passes", "launches", "orbit", "reentries", "data")


@pytest.mark.parametrize("path, lit", [
    ("/", "home"), ("/sat_visualisation", "viz"), ("/no-such-page", "home"),
    ("/in-orbit", "orbit"), ("/in-orbit/constellations", "orbit"), ("/in-orbit/", "orbit"), ("/in-orbit/close-passes", "orbit"),
    ("/re-entries/numbers", "reentries"), ("/re-entries/past", "reentries"), ("/re-entries/", "reentries"),
    ("/launches", "launches"), ("/launches/left-in-orbit", "launches"), ("/sources", "data"), ("/faq", None), ("/about", None),
    ("/in-orbiter", "home"), ("/passes", "passes"), ("/passes/", "passes"), ("/passes/tonight", "home"), ("/passes/x", "home"),
    ("/events", "home"), ("/explore", "home")])   # gone: the server redirects them before the router is asked
def test_active_link(callbacks, path, lit):
    status, out = callbacks.call("nav-home", "url.pathname", **{"url.pathname": path})
    assert status == 200
    want = {f"nav-{k}.active": k == lit for k in LABELS}
    want["nav-etc.className"] = "nav-link st-nav-etc" + (" st-on-phone" if lit == "data" else "")   # a phone's More holds Data
    assert out == want


def test_the_bar_has_its_labels_each_a_page(callbacks):
    """Owner's pick (menu mock-ups, 31 Dec 2026): Tracker, Passes, Launches, In orbit, Re-entries, What satellites do,
    Data; the brand goes home."""
    assert callbacks.initial("nav-home", "href") == "/"
    labels = ("nav-viz", "nav-passes", "nav-launches", "nav-orbit", "nav-reentries", "nav-why", "nav-data")
    assert [callbacks.initial(i, "href") for i in labels] == ["/sat_visualisation", "/passes", "/launches", "/in-orbit", "/re-entries",
                                                              "/what-satellites-do", "/data"]
    assert callbacks.initial("nav-etc", "aria-controls") == "nav-etc-menu"
    assert callbacks.initial("nav-passes-pv-passes", "href") == "/passes"
    gone = {"navbar-toggler", "navbar-collapse", "nav-explore", "nav-site", "nav-sources", "nav-faq", "nav-about", "nav-events",
            "nav-history", "nav-fleets", "nav-tools", "nav-tools-passes", "nav-events-pv-all"}
    assert not gone & set(callbacks.components)

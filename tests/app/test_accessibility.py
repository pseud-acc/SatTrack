"""What the server sends for keyboard and screen reader users: the "Skip to content" link, one main part and one heading
on every page the menus lead to, and the first words' links, which are the menus' own (app/core/page_intro.py menu()).
tests/e2e/test_accessibility.py checks the same pages as a browser draws them."""
import html
import json
import re
from html.parser import HTMLParser

import pytest
from plotly.utils import PlotlyJSONEncoder

from _support import REPO_ROOT

# elements that never have an end tag
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


def menu_pages():
    """Every address of this site in the bar's menus and the footer, straight from their definitions, and the front page."""
    from app.layouts.layout_navbar import FOOTER_LINKS, bar_model
    links = [s["href"] for s in bar_model() if s.get("href")] + [i["href"] for s in bar_model() for i in s.get("items", [])]
    links += [href for _, _, href, _ in FOOTER_LINKS]
    return ["/"] + [h for h in dict.fromkeys(links) if h.startswith("/")]


class Outline(HTMLParser):
    """The page's main parts, headings and first thing Tab reaches."""
    def __init__(self, text):
        super().__init__()
        self.open, self.mains, self.nested, self.h1, self.first, self.heading = [], [], 0, [], None, False
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "main" or a.get("role") == "main":
            self.nested += "main" in self.open
            self.mains.append(a)
        if self.first is None and (tag in ("button", "input", "select", "textarea") or (tag == "a" and "href" in a) or a.get("tabindex") == "0"):
            self.first = (tag, a)
        if tag == "h1":
            self.h1.append("")
            self.heading = True
        if tag not in VOID:
            self.open.append(tag)

    def handle_endtag(self, tag):
        if tag == "h1":
            self.heading = False
        if tag in self.open:
            while self.open.pop() != tag:
                pass

    def handle_data(self, data):
        if self.heading:
            self.h1[-1] += data


def test_every_menu_page_has_a_skip_link_one_main_part_and_one_heading(client):
    pages = menu_pages()
    assert {"/", "/tracker", "/sat_visualisation", "/passes", "/launches", "/in-orbit/close-passes", "/fleets", "/data", "/radio", "/about"} <= set(pages)
    for path in pages:
        response = client.get(path, follow_redirects=True)
        assert response.status_code == 200, path
        page = Outline(response.get_data(as_text=True))
        assert page.first and page.first[1].get("class") == "st-skip", (path, page.first)
        assert len(page.mains) == 1 and not page.nested, (path, page.mains)
        assert page.first[1]["href"] == "#" + page.mains[0]["id"], path   # it works with scripts off
        assert len(page.h1) == 1 and page.h1[0].strip(), (path, page.h1)


def test_an_unknown_address_and_one_objects_page_have_them_too(client):
    from app.core.state import get_app_data
    held = get_app_data()["data"]["satellite_pages"].ids[0]
    for path, status in (("/no-such-page", 404), (f"/satellite/{held}", 200), ("/satellite/999999999", 404), ("/fleets/no-such-fleet", 404)):
        response = client.get(path)
        page = Outline(response.get_data(as_text=True))
        assert response.status_code == status and len(page.mains) == 1 and len(page.h1) == 1, path
        assert page.first[1].get("class") == "st-skip" and page.first[1]["href"] == "#" + page.mains[0]["id"], path


def test_the_dash_pages_are_drawn_inside_one_main_part():
    """The router's element is the main part, so no page drawn into it may bring one of its own."""
    from run_app import app, serve_layout
    assert [c.id for c in serve_layout()._traverse() if type(c).__name__ == "Main"] == ["page-content"]
    drawn = [c for c in app.validation_layout._traverse() if type(c).__name__ == "Main"]
    assert len(drawn) == 1
    from app.core.state import get_app_data
    for key, fragment in get_app_data()["data"]["explore_html"].items():
        assert "<main" not in fragment, key


def test_the_trackers_heading_comes_before_the_views():
    from run_app import app
    from app.layouts.layout_sat_visualisations import create_dash_layout
    drawn = list(create_dash_layout(app)._traverse())
    heads = [c for c in drawn if type(c).__name__ == "H1"]
    assert [h.children for h in heads] == ["Live satellite tracker"]
    ids = [getattr(c, "id", None) for c in drawn]
    assert ids.index("tracker-title") < ids.index("tracker-row") < ids.index("globe")


# ---- the first words ---------------------------------------------------------------------------------------------------
def first_links(client, path):
    page = client.get(path).get_data(as_text=True)
    nav = re.search(r'<nav aria-label="Pages">(.*?)</nav>', page, flags=re.S).group(1)
    return [(html.unescape(words), html.unescape(href)) for href, words in re.findall(r'<a href="([^"]+)"[^>]*>(.*?)</a>', nav)]


def test_the_first_words_link_what_the_menus_link(client):
    """The drawn bar and footer against the first words: the same addresses, each once."""
    from app.layouts.components.footer import create_footer
    from app.layouts.layout_navbar import create_navbar
    drawn = json.loads(json.dumps([create_navbar(), create_footer()], cls=PlotlyJSONEncoder))
    want = {}

    def walk(node):
        if isinstance(node, dict):
            p = node.get("props", {})
            # the tracker's own filters in Tracker's list (D-154) are on /tracker, not among the first words
            if p.get("href") and not (str(p.get("id")).startswith("nav-viz-") and set("?#") & set(p["href"])):
                want.setdefault(p["href"], p.get("id"))
            walk(p.get("children"))
        elif isinstance(node, list):
            for n in node:
                walk(n)
    walk(drawn)
    version = [h for h, i in want.items() if i == "app-version"]
    assert set(h for _, h in first_links(client, "/")) == set(want) - {"/"} - (set(version) - {"https://github.com/pseud-acc/SatTrack/blob/main/CHANGELOG.md"})
    links = [h for _, h in first_links(client, "/")]
    assert len(links) == len(set(links))


def test_the_first_words_group_the_links_under_the_bars_labels(client):
    from app.core.page_intro import menu
    from app.layouts.layout_navbar import bar_model
    assert [label for label, _, _ in menu()][:-1] == [s["label"] for s in bar_model() if not s.get("phone")] == [
        "Tracker", "Passes", "Launches", "In orbit", "Re-entries", "What satellites do", "Data"]
    page = client.get("/passes").get_data(as_text=True)
    assert "<span>Passes</span>" in page and ("Passes over me", "/passes") not in first_links(client, "/passes")   # not to itself


def test_llms_txt_follows_the_menus(client):
    from app.core.page_intro import menu
    text = client.get("/llms.txt").get_data(as_text=True)
    assert re.findall(r"^## (.+)$", text, flags=re.M) == [label for label, _, _ in menu()]
    listed = re.findall(r"^- \[[^\]]+\]\(([^)]+)\)", text, flags=re.M)
    assert len(listed) == len(set(listed))
    site = "https://www.sattrackapp.com"
    assert {h if h.startswith("http") else site + h for _, href, under in menu() for h in [href, *[to for _, to in under]] if h} <= set(listed)
    assert site + "/in-orbit/countries" in listed   # a page the menus leave out is still listed


def test_a_page_added_to_a_menu_is_in_the_first_words(client, monkeypatch):
    import app.layouts.layout_navbar as nav
    monkeypatch.setattr(nav, "PASSES", nav.PASSES + (("new", "A new tool", "/new-tool"),))
    assert ("A new tool", "/new-tool") in first_links(client, "/")
    assert "[A new tool](https://www.sattrackapp.com/new-tool)" in client.get("/llms.txt").get_data(as_text=True)


@pytest.mark.parametrize("path", ["/", "/about", "/llms.txt"])
def test_the_code_is_open_source_and_the_site_independent(client, path):
    said = html.unescape(client.get(path).get_data(as_text=True))
    assert "open source" in said and "AGPL-3.0" in said and "isn’t affiliated with any space agency or operator" in said
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in (REPO_ROOT / "LICENSE").read_text(encoding="utf-8")


def test_abouts_first_words_say_no_more_than_the_page_does(client):
    """Who made it: the page's own words, and nothing about them that the page doesn't show. No address to write to."""
    from app.layouts.layout_pages import create_about_layout
    page = json.dumps(create_about_layout(), cls=PlotlyJSONEncoder, ensure_ascii=False)
    first = html.unescape(re.search(r'<main id="st-words">.*?</main>', client.get("/about").get_data(as_text=True), flags=re.S).group(0))
    name, role = (c.children for c in next(c for c in create_about_layout()._traverse() if getattr(c, "id", "") == "about-creator").children)
    assert f"Who made it: {name}. {role}." in first and name in page
    assert "mailto:" not in first and "@" not in first

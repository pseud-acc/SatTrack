"""The tab title's callback (app/callbacks/callback_navbar.py, D-132)."""
import json
import re

from _support import layout_by_id


def test_the_tab_title_travels_with_the_layout(app_module, client):
    """The clientside callback on `page-title` names the tab when the page changes without a reload; the browser test
    (tests/e2e/test_page_intro.py) runs it."""
    held = json.loads(layout_by_id(app_module.serve_layout())["page-title"].to_plotly_json()["props"]["data-titles"])
    assert len(held) == len(set(held.values())) == 24   # every Dash page, each with its own (the Events page went with D-147)
    assert held["/faq"] == re.search(r"<title>(.*?)</title>", client.get("/faq").get_data(as_text=True)).group(1)

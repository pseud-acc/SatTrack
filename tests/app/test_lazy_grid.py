"""The List tab's grid script only where it is used (owner, 18 Dec 2026; app/core/lazy_grid.py, D-105).

Unit: take_grid_script on hand-written pages. Integration: every page the app writes leaves dash-ag-grid's script out
and names its address in a meta tag, and that address serves the script. The browser side (the script added when
the List tab opens, and nothing on other pages) is in tests/e2e/test_list_grid.py.
"""
import re

import pytest

from app.core.lazy_grid import META_NAME, take_grid_script

SRC = "/_dash-component-suites/dash_ag_grid/dash_ag_grid.v34_3_0m1797474352.min.js"
PAGE = ('<html><head><title>t</title></head><body><script src="/_dash-component-suites/dash/dcc/dash_core.js">'
        f'</script>\n<script src="{SRC}"></script>\n<script>var renderer = 1;</script></body></html>')


def test_the_grid_script_moves_to_a_meta_tag():
    got = take_grid_script(PAGE)
    assert "dash_ag_grid.v34" not in got.split("</head>")[1]
    assert f'<meta name="{META_NAME}" content="{SRC}"></head>' in got
    assert '<script src="/_dash-component-suites/dash/dcc/dash_core.js"></script>' in got   # others untouched
    assert "<script>var renderer = 1;</script>" in got


def test_a_page_without_the_grid_script_is_unchanged():
    page = PAGE.replace(f'<script src="{SRC}"></script>\n', "")
    assert take_grid_script(page) == page


@pytest.mark.parametrize("path", ["/", "/sat_visualisation", "/re-entries/numbers", "/about"])
def test_no_page_loads_the_grid_but_each_names_it(client, path):
    page = client.get(path).get_data(as_text=True)
    assert not re.search(r"<script[^>]*dash_ag_grid", page)
    found = re.search(rf'<meta name="{META_NAME}" content="([^"]+)">', page)
    assert found and "/_dash-component-suites/dash_ag_grid/dash_ag_grid." in found.group(1)
    script = client.get(found.group(1))
    assert script.status_code == 200 and script.mimetype in ("application/javascript", "text/javascript")
    assert b"dash_ag_grid" in script.get_data()

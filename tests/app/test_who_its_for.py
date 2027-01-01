"""Who it's for (D-144): /for, its guides and the journalists' sentences. The figures are counted from the sample files here
with plain Python. The page's script (the picker and the copy buttons) is in tests/e2e/test_who_its_for.py."""
import gzip
import html
import json
import re

import pytest

from _support import APP_DATA_DIR

GUIDES = ["journalists", "skywatchers", "teachers", "researchers", "radio-amateurs", "developers", "curious"]
PATHS = ["/for"] + [f"/for/{g}" for g in GUIDES]


def doc(name):
    return json.loads(gzip.decompress((APP_DATA_DIR / f"{name}.json.gz").read_bytes()))


def page_of(client, path):
    r = client.get(path)
    assert r.status_code == 200, path
    return r.get_data(as_text=True)


def main_of(page):
    return re.search(r"<main.*?</main>", page, re.S)[0]


def quotes():
    from app.core.state import get_app_data
    from app.core.who_its_for import quotes as q
    return {x["key"]: x for x in q(get_app_data()["data"])}


@pytest.mark.parametrize("path", PATHS)
def test_each_guide_says_what_you_get_then_where_to_start(client, path):
    page = page_of(client, path)
    title, about = html.unescape(re.search(r"<title>(.*?)</title>", page)[1]), html.unescape(re.search(r'<meta name="description" content="([^"]*)"', page)[1])
    assert 20 <= len(title) <= 72 and 60 <= len(about) <= 190, (len(title), len(about))
    assert f'<link rel="canonical" href="https://www.sattrackapp.com{path}"' in page and len(re.findall("<h1", page)) == 1
    assert "wikipedia" not in page.lower() and not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", page)
    if path != "/for/journalists":
        main = main_of(page)
        assert main.index("What you get") < main.index("Start here") < main.index("Good to know")
        assert len(re.findall(r"<li><div><a ", main)) >= 3 and main.count("aria-current=page") == 1


def test_no_two_guides_share_a_title_or_description(client):
    pages = [page_of(client, p) for p in PATHS]
    for tag in (r"<title>(.*?)</title>", r'<meta name="description" content="([^"]*)"'):
        assert len({re.search(tag, p)[1] for p in pages}) == len(PATHS)


def test_every_link_in_every_guide_opens(client):
    links = set()
    for path in PATHS:
        links |= set(re.findall(r'href="(/[^"#]*)', main_of(page_of(client, path))))
    assert len(links) > 15
    for href in links:
        assert client.get(html.unescape(href), follow_redirects=True).status_code == 200, href


def test_a_guide_promises_only_what_the_site_has(client, monkeypatch):
    from app.core.state import get_app_data
    d = get_app_data()["data"]
    for key in ("forecasts", "radio"):
        monkeypatch.setitem(d, key, None)
    text = "".join(main_of(page_of(client, p)) for p in PATHS)
    assert "/re-entries" not in text and 'href="/radio"' not in text
    assert "Two checks before you publish" in text


def test_what_no_page_shows_yet_is_not_offered(client):
    text = "".join(main_of(page_of(client, p)) for p in PATHS).lower()
    from app.core import alerts
    from app.core.state import get_app_data
    assert ("fcc" in text) == ("fcc" in alerts.offered(get_app_data()["data"])) and "satellite stor" not in text   # the filings, only as an alert that is on offer


def test_it_is_at_the_foot_of_both_kinds_of_page_and_not_in_the_menu(client):
    from plotly.utils import PlotlyJSONEncoder
    from app.layouts.components.footer import create_footer
    from app.layouts.layout_navbar import bar_html
    assert '<a id="foot-for" href="/for">' in page_of(client, "/fleets")
    foot = json.dumps(create_footer(), cls=PlotlyJSONEncoder)
    assert re.search(r'"href": "/for"[^{}]*"id": "foot-for"[^{}]*\}, "type": "A"|"id": "foot-for"[^{}]*"href": "/for"[^{}]*\}, "type": "A"', foot)   # a full page load
    assert '"/for"' not in bar_html()


def test_unknown_guides_are_a_404(client):
    for path in ("/for/nobody", "/for/a/b"):
        r = client.get(path)
        assert r.status_code == 404 and "noindex" in r.get_data(as_text=True)


# ---- the journalists' sentences ----
def test_the_counts_are_the_datas_own(app_module):
    records, q = doc("objects")["records"], quotes()
    working = [r for r in records if r["operational_status"] == "Active"]
    junk = [r for r in records if r["operational_status"] != "Active" and r["object_type"] in ("PAYLOAD", "ROCKET BODY", "DEBRIS")]
    assert f"{len(working):,} working satellites had public orbits." in q["working"]["says"]
    assert f"{len(junk):,} of the {len(records):,} tracked objects" in q["junk"]["says"]
    launches = doc("launches_past")["records"]
    year = max(r["launch_datetime"] for r in launches)[:4]
    assert f"{sum(r['launch_datetime'][:4] == year and r['launch_outcome'] != 'Pad explosion' for r in launches):,} launches to orbit had been attempted" in q["launches"]["says"]


def test_each_sentence_has_its_date_and_its_own_datasets_citation(app_module):
    names = {"working": "objects", "junk": "objects", "falling": "reentry_predictions", "close": "close_passes", "launches": "launches_past"}
    q = quotes()
    assert set(q) <= set(names) and {"working", "junk", "close", "launches"} <= set(q)
    for key, x in q.items():
        assert re.search(r"\d{1,2} [A-Z][a-z]+ 20\d\d", x["says"]), x["says"]
        assert names[key] in x["cite"] and "sattrackapp.com" in x["cite"], x["cite"]


def test_the_close_pass_sentence_counts_the_file(app_module):
    d = doc("close_passes")
    assert f"In the {d['window_hours']:g} hours from {d['window_start'][11:16]} UTC" in quotes()["close"]["says"]
    assert f"{len(d['records']):,} passes closer than {d['threshold_km']:g} km" in quotes()["close"]["says"]


def test_a_sentence_without_its_data_is_left_out_and_the_page_still_reads(client, monkeypatch):
    from app.core.state import get_app_data
    d = get_app_data()["data"]
    for key, empty in (("forecasts", None), ("close_pass_summary", None), ("launch_records", None), ("counted", {})):
        monkeypatch.setitem(d, key, empty)
    assert quotes() == {}
    main = main_of(page_of(client, "/for/journalists"))
    assert "aren’t available right now" in main and "None" not in main and "data-copy" not in main


def test_search_the_sitemap_and_llms_txt_know_them(client):
    from app.layouts.layout_navbar import search_extras
    places, llms = client.get("/sitemap.xml").get_data(as_text=True), client.get("/llms.txt").get_data(as_text=True)
    for path in PATHS:
        assert places.count(f"<loc>https://www.sattrackapp.com{path}</loc>") == 1, path
        assert f'"{path}"' in search_extras(), path
    assert "https://www.sattrackapp.com/for/journalists" in llms

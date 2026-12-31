"""Tests: the Data section (app/core/data_pages.py): /data, /data/<dataset>, /data/dictionary/<dataset>, /data/api,
/data/cite and the downloads behind them, built to the owner's round 4 picks and docs/UX_RULES.md, on the sample data (tests/app_data). Expected figures come from the sample files themselves
(plain json/pandas), never from the app's helpers."""
from __future__ import annotations

import gzip
import html
import io
import json
import re
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from app.core import data_pages, list_download

DATA = Path(__file__).resolve().parents[1] / "app_data"
DICTIONARY = json.loads(data_pages.DICTIONARY.read_text(encoding="utf-8"))


def doc(name):
    return json.loads(gzip.decompress((DATA / f"{name}.json.gz").read_bytes()))


def present():
    return [name for name, _, _ in data_pages.CATALOGUE if (DATA / f"{name}.json.gz").exists()]


def page(client, path):
    resp = client.get(path)
    assert resp.status_code == 200, path
    return resp.get_data(as_text=True)


def visible_text(text):
    """The page's words as a visitor reads them (tags, scripts and the head left out)."""
    body = text.split("<body>", 1)[1]
    body = re.sub(r"<script.*?</script>", " ", body, flags=re.S)
    return re.sub(r"<[^>]+>", " ", body)


def read_csv(body):
    return pd.read_csv(io.BytesIO(body), comment="#", encoding="utf-8-sig", keep_default_na=False)


SITE = "https://www.sattrackapp.com"
PAGES = ["/data", "/data/dictionary/objects", "/data/api", "/data/cite"]


def card(text, name):
    found = re.search(rf'<article class="dt-card[^"]*" id="data-card-{name}">.*?</article>', text, flags=re.S)
    return found.group(0) if found else None


def test_the_landing_says_what_you_get_in_its_title_and_description(client):
    """Search results and shared links show the title and the description: they name what a visitor can download, only
    datasets the page really has, within the site's lengths (20 to 72 and 60 to 190 characters, as test_page_intro)."""
    text = page(client, "/data")
    title = html.unescape(re.search(r"<title>(.*?)</title>", text).group(1))
    about = html.unescape(re.search(r'<meta name="description" content="([^"]*)"', text).group(1))
    assert title == "Free satellite data: every object, re-entry and close pass · SatTrack"
    assert 20 <= len(title) <= 72 and 60 <= len(about) <= 190, (len(title), len(about))
    assert f'<meta property="og:title" content="{html.escape(title)}">' in text
    cards = {name for name in data_pages.TITLES if card(text, name)}
    named = {"object": {"objects", "satellite_lifecycle"}, "re-entr": {"reentries_recent", "reentry_predictions"}, "close pass": {"close_passes"}}
    for word, datasets in named.items():
        assert word in title and word in about and datasets <= cards, word
    assert "since 1957" in about and "satellite_lifecycle" in cards
    assert "launch" not in (title + about).lower()                          # there is no launches dataset on the page
    assert "Free" in title and "CSV or JSON" in about and "no sign-up" in about
    for path in ("/data/objects", "/data/api", "/data/cite", "/data/dictionary/objects"):   # each sub-page keeps a title of its own
        sub = re.search(r"<title>(.*?)</title>", page(client, path)).group(1)
        assert sub != html.escape(title) and sub.endswith("SatTrack") and len(html.unescape(sub)) <= 72, path


def test_the_landing_has_an_equal_card_per_dataset_in_four_groups(client):
    text = page(client, "/data")
    groups = re.findall(r'<h2 class="dt-gh"[^>]*>([^<]+)</h2>', text)
    assert groups == ["The catalogue", "Events", "History and groups", "Plans"]
    for heading, names in data_pages.GROUPS:
        for name in names:
            if name in present():
                c = card(text, name)
                count = (f'id="data-count-{name}">{doc(name)["count"]:,}<' if name in data_pages.CHOICES
                         else f"{doc(name)['count']:,} rows")     # a catalogue choice has its count in its title
                assert c and count in c, name
                assert f'id="data-csv-{name}"' in c and f'href="/data/{name}"' in c, name
    assert card(text, "groupings") is None          # not in the sample: no card that leads nowhere
    assert card(text, "object_detail") is None      # part of the catalogue: every catalogue file holds the details
    assert "object_detail" not in card(text, "objects")


def test_working_satellites_is_a_ready_made_download_of_the_catalogue(client):
    records = pd.DataFrame(doc("objects")["records"])
    want = int(((records.object_type == "PAYLOAD") & (records.operational_status == "Active")).sum())
    slice_ = re.search(r'id="data-open-working".*?</li>', card(page(client, "/data"), "objects"), flags=re.S).group(0)
    assert f">{want:,}<" in slice_
    href = re.search(r'id="data-csv-working" href="([^"]+)"', slice_).group(1).replace("&amp;", "&")
    resp = client.get(href)
    frame = read_csv(resp.get_data())
    resp.close()
    assert len(frame) == want and set(frame.object_type) == {"PAYLOAD"} and set(frame.operational_status) == {"Active"}


def test_every_data_page_has_the_four_sections_in_its_side_list(client):
    for path, on in (("/data", "datasets"), ("/data/objects", "datasets"), ("/data/dictionary/objects", "dictionary"),
                     ("/data/api", "api"), ("/data/cite", "cite")):
        text = page(client, path)
        nav = re.search(r'<nav class="dt-sections".*?</nav>', text, flags=re.S).group(0)
        assert re.findall(r'id="data-nav-([a-z]+)"', nav) == ["datasets", "dictionary", "api", "cite"], path
        assert f'class="dt-sec dt-on" id="data-nav-{on}"' in nav, path
    nav = re.search(r'<nav class="dt-sections".*?</nav>', page(client, "/data/close_passes"), flags=re.S).group(0)
    assert 'id="data-nav-ds-close_passes"' in nav   # the dataset open now, under Datasets


def test_the_top_bar_data_menu_is_datasets_dictionary_and_sources(client):
    """Owner, 24 Dec: "limit to sources, dictionary and datasets - everything else can be options once clicked
    through"."""
    from app.layouts.layout_navbar import SECTIONS, data_links
    assert [(i["id"], i["label"], i["href"]) for i in data_links()] == [
        ("nav-data-pv-datasets", "Datasets", "/data"), ("nav-data-pv-dictionary", "Data dictionary", "/data/dictionary"),
        ("nav-data-pv-sources", "Sources", "/sources")]
    assert ("nav-data", "Data", "/data", "data") in SECTIONS      # the label opens the Data section
    text = page(client, "/data")
    for i in data_links():
        assert re.search(rf'id="{i["id"]}"[^>]*href="{i["href"]}"|href="{i["href"]}"[^>]*id="{i["id"]}"', text), i["id"]
    assert not re.search(r'id="nav-data-pv-(?:objects|satellite_lifecycle|api|all|docs)"', text)
    assert not any(i.get("external") for i in data_links())   # same tab: "external" means a new tab in the bar
    assert not re.search(r'id="nav-data-pv-[a-z]+"[^>]*target=', text)


def test_the_two_catalogue_choices_sit_side_by_side_with_their_counts(client):
    """Owner, 24 Dec: "not easy to see how to select the full catalogue". Objects in orbit now and Every object since
    1957 are the first two cards, the count in each title, the full history saying how many came down (counted from
    the file); and the switch above the table goes between them."""
    text = page(client, "/data")
    cards = re.findall(r'<article class="dt-card[^"]*" id="data-card-([a-z_]+)"', text)
    assert cards[:2] == ["objects", "satellite_lifecycle"]
    life = doc("satellite_lifecycle")
    down = sum(1 for r in life["records"] if r["orbit_end_kind"] == "came_down_to_earth")
    assert f'id="data-count-objects">{doc("objects")["count"]:,}<' in text
    assert f'id="data-count-satellite_lifecycle">{life["count"]:,}<' in text
    assert f"Including the {down:,} that came down to Earth." in card(text, "satellite_lifecycle")
    for name, other in (("objects", "satellite_lifecycle"), ("satellite_lifecycle", "objects")):
        switch = re.search(r'<nav class="dt-scope".*?</nav>', page(client, f"/data/{name}"), flags=re.S).group(0)
        assert f'id="data-scope-{name}" href="/data/{name}" aria-current="page">' in switch
        assert f'id="data-scope-{other}" href="/data/{other}">' in switch
        assert switch.count("<a ") == 2
    assert "dt-scope" not in page(client, "/data/close_passes")


def test_a_catalogue_choice_not_held_says_so_instead_of_disappearing(client, monkeypatch):
    real = data_pages.sources
    monkeypatch.setattr(data_pages, "sources", lambda: {k: v for k, v in real().items() if k != "satellite_lifecycle"})
    text = page(client, "/data")
    off = card(text, "satellite_lifecycle")
    assert off and "Not available right now" in off and "href" not in off      # drawn, with nothing that leads nowhere
    switch = re.search(r'<nav class="dt-scope".*?</nav>', page(client, "/data/objects"), flags=re.S).group(0)
    assert switch.count("<a ") == 1 and 'id="data-scope-satellite_lifecycle">Every object since 1957: not available right now' in switch


def test_clicking_a_count_narrows_the_table_and_the_counts(client):
    records = pd.DataFrame(doc("objects")["records"])
    text = page(client, "/data/objects")
    debris = int((records.object_type == "DEBRIS").sum())
    link = re.search(r'href="(/data/objects\?object_type=DEBRIS)"[^>]*>.*?<span class="dt-c">([\d,]+)</span>', text,
                     flags=re.S)
    assert link and int(link.group(2).replace(",", "")) == debris
    narrowed = page(client, link.group(1))
    assert f"Showing {debris:,} of {len(records):,} rows" in visible_text(narrowed)
    preview = re.search(r'<table[^>]*id="data-preview".*?</table>', narrowed, flags=re.S).group(0)
    assert preview.count("<tr>") - 1 == min(data_pages.PREVIEW_ROWS, debris)   # the header row is the extra one
    assert "PAYLOAD" not in re.sub(r"<thead>.*?</thead>", "", preview, flags=re.S)
    assert not re.search(r"<td>\d{4}\.0</td>", preview)   # launch years as whole numbers, as in the file
    # the other counts follow the choice: orbit classes among debris only
    leo = int(((records.object_type == "DEBRIS") & (records.orbit_class == "LEO")).sum())
    assert re.search(rf'orbit_class=LEO"[^>]*><span class="dt-v">LEO</span><span class="dt-c">{leo:,}</span>', narrowed)
    assert '<meta name="robots" content="noindex">' in narrowed   # a narrowed page is not a page of its own
    # clicking the chosen count again shows every row
    assert re.search(r'class="dt-count dt-on"[^>]*href="/data/objects"|href="/data/objects"[^>]*aria-current', narrowed)


def test_the_owner_country_counts_explain_the_rule(client):
    text = visible_text(page(client, "/data/objects"))
    assert "Where Space-Track says CIS" in text and "GCAT" in text


def test_download_what_you_see_matches_the_page(client):
    records = pd.DataFrame(doc("reentries_recent")["records"])
    want = int((records.sat_type_class == "P").sum())
    text = page(client, "/data/reentries_recent?sat_type_class=P")
    assert re.search(rf'id="data-dl-shown-what">{want:,} rows match your filter<', text)
    assert re.search(rf'<a id="data-dl-all" href="[^"]+" download>Download all {doc("reentries_recent")["count"]:,} rows instead</a>', text)
    href = re.search(r'id="data-dl-shown" href="([^"]+)"', text).group(1).replace("&amp;", "&")
    assert re.search(r'id="data-link" type="text" readonly value="([^"]+)"', text).group(1).replace("&amp;", "&") \
        == SITE + href   # Your link names the same file
    resp = client.get(href)
    body = resp.get_data()
    resp.close()
    assert resp.headers["Content-Disposition"].startswith('attachment; filename="sattrack-reentries-recent-selection-')
    frame = read_csv(body)
    assert len(frame) == want and set(frame.sat_type_class) == {"P"}
    notes = [line for line in body.decode("utf-8-sig").splitlines() if line.startswith("#")]
    assert any("sat_type_class is P" in line for line in notes) and any(line.startswith("# Cite as: SatTrack") for line in notes)


def test_a_full_csv_has_every_contract_field_in_order(client):
    for name in ("reentries_recent", "close_passes", "history_yearly", "reentry_predictions"):
        resp = client.get(f"/data/{name}/download.csv")
        frame = read_csv(resp.get_data())
        resp.close()
        assert list(frame.columns) == data_pages._contract_columns(name), name
        assert len(frame) == doc(name)["count"], name
    resp = client.get("/data/close_passes/download.csv")
    frame = read_csv(resp.get_data())
    resp.close()
    first = doc("close_passes")["records"][0]
    assert frame.loc[0, "a.satcat_id"] == first["a"]["satcat_id"] and frame.loc[0, "b.object_name"] == first["b"]["object_name"]


def test_the_zip_holds_the_rows_their_definitions_and_a_readme(client):
    resp = client.get("/data/history_yearly/download.zip?measure=came_down")
    body = resp.get_data()
    resp.close()
    with zipfile.ZipFile(io.BytesIO(body)) as zf:
        assert zf.namelist() == ["history_yearly.csv", "history_yearly-definitions.csv", "README.txt"]
        rows = read_csv(zf.read("history_yearly.csv"))
        defs = read_csv(zf.read("history_yearly-definitions.csv"))
        readme = zf.read("README.txt").decode()
    records = pd.DataFrame(doc("history_yearly")["records"])
    assert len(rows) == int((records.measure == "came_down").sum())
    want = [f["field"] for d in DICTIONARY["datasets"] if d["dataset"] == "history_yearly" for f in d["fields"]]
    assert list(defs.field) == want and "Cite as: SatTrack" in readme and "measure is came_down" in readme
    resp = client.get("/data/objects/download.zip")
    with zipfile.ZipFile(io.BytesIO(resp.get_data())) as zf:
        assert len(read_csv(zf.read("objects.csv"))) == doc("objects")["count"]
    resp.close()


def test_the_full_history_zip_is_the_pipelines_own(client):
    resp = client.get("/data/satellite_lifecycle/download.zip")
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/data/satellite_lifecycle.csv.zip")


def test_the_get_this_data_panel_is_four_sections_of_one_control_row(client):
    """Round 5, B, then the owner (24 Dec: no floating, unsectioned pills): Download (a CSV | JSON switch and one
    Download button, small text links for the ZIP and every row), Your link (one field, one copy button), Cite (one
    button, the citation in its ⓘ) and Use in code (closed). Notes in ⓘ; only the caution shown. Nothing that downloads
    or copies sits with the table."""
    text = page(client, "/data/objects?object_type=DEBRIS&orbit_class=")
    panel = re.search(r'<aside class="dt-get".*?</aside>', text, flags=re.S).group(0)
    assert re.findall(r'<h3 id="data-g-[a-z]+">([^<]+)</h3>', panel) == ["Download", "Your link", "Cite"]
    assert '<details class="dt-g dt-code" id="data-code-box"><summary id="data-code-open">Use in code</summary>' in panel
    want = f"{SITE}/data/v1/objects/latest.csv?object_type=DEBRIS&amp;orbit_class="
    json_want = want.replace("latest.csv", "latest.json")
    rel = want[len(SITE):]
    # one Download button; the switch moves it, the field, the copy button and the code line to the JSON
    assert panel.count('class="dt-btn dt-main"') == 1
    assert f'id="data-dl-shown" href="{rel}" data-csv="{rel}" data-json="{json_want[len(SITE):]}" download>Download</a>' in panel
    assert 'role="radiogroup" aria-label="File type" data-seg hidden' in panel
    assert f'id="data-link" type="text" readonly value="{want}" title="{want}"' in panel
    assert f'id="data-link-copy" data-copy="{want}" data-json="{json_want}" data-csv="{want}" hidden' in panel
    assert panel.count('type="text"') == 1 and panel.count("dt-iconbtn") == 1
    assert f'curl --compressed -o objects.csv &quot;{want}&quot;' in panel
    # notes in ⓘ, one visible caution, no paragraphs of text
    assert re.findall(r'<p class="dt-gnote', panel) == []
    assert "Each row has the" in re.search(r'id="data-dl-note-pop">(.*?)</span>', panel, flags=re.S).group(1)
    assert panel.count('class="dt-foot"') == 1
    rest = text.replace(panel, "")
    assert "download" not in re.sub(r'<nav class="dt-sections".*?</nav>|<header.*?</header>|<nav[^>]*navbar.*?</nav>', "",
                                    rest.split("<main", 1)[1], flags=re.S).lower().replace("download as csv", ""), \
        "a download outside the panel"
    assert "data-copy" not in rest.split("<main", 1)[1]
    assert 'class="dt-cite"' not in panel and 'id="data-copy-cite" data-copy="SatTrack (' in panel
    head = doc("objects")
    assert data_pages.esc(head.get("citation_url") or f"{SITE}/data/v1/objects/latest.json") in panel   # in the ⓘ
    # the link gives the rows the page shows, as CSV and as JSON
    records = pd.DataFrame(head["records"])
    shown = records[(records.object_type == "DEBRIS") & records.orbit_class.isna()]
    resp = client.get(rel.replace("&amp;", "&"))
    frame = read_csv(resp.get_data())
    resp.close()
    assert sorted(frame.satcat_id.astype(int)) == sorted(shown.satcat_id)
    got = client.get(json_want[len(SITE):].replace("&amp;", "&")).get_json()
    assert sorted(r["satcat_id"] for r in got["records"]) == sorted(shown.satcat_id)
    assert re.search(rf'id="data-dl-shown-what">{len(shown):,} rows match your filter<', panel)


def test_a_dataset_without_open_filters_links_its_download(client):
    text = page(client, "/data/reentries_recent?sat_type_class=P")
    panel = re.search(r'<aside class="dt-get".*?</aside>', text, flags=re.S).group(0)
    assert f'value="{SITE}/data/reentries_recent/download.csv?sat_type_class=P"' in panel
    assert "data-seg" not in panel and "data-json" not in panel   # no filtered JSON for it: no switch to a file that ignores the filter
    whole = page(client, "/data/reentries_recent")
    assert f'data-json="{SITE}/data/v1/reentries_recent/latest.json"' in whole and "data-seg" in whole


def test_the_dictionary_shows_one_dataset_with_find_a_field(client):
    resp = client.get("/data/dictionary")
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/data/dictionary/objects")
    for ds in DICTIONARY["datasets"]:
        name = ds["dataset"]
        if name not in present() and name != "object_detail":
            assert client.get(f"/data/dictionary/{name}").status_code == 404, name
            continue
        if name == "object_detail":   # part of the catalogue: listed on its page, under the catalogue's fields
            resp = client.get("/data/dictionary/object_detail")
            assert resp.status_code == 301 and resp.headers["Location"].endswith("/data/dictionary/objects#details")
            text = page(client, "/data/dictionary/objects")
            assert '<tr class="dt-sub" id="details">' in text
            for f in ds["fields"]:
                if f["field"] not in ("satcat_id", *list_download.FROM_OBJECTS):
                    assert f'<tr id="detail-{f["field"]}">' in text, f["field"]
            continue
        text = page(client, f"/data/dictionary/{name}")
        for f in ds["fields"]:
            assert f'<tr id="{f["field"]}">' in text, (name, f["field"])
    text = page(client, "/data/dictionary/objects")
    assert 'id="dd-satcat_id-pop">Source: <a href="https://www.space-track.org/documentation"' in text
    found = page(client, "/data/dictionary/objects?q=launch")
    want = [f["field"] for d in DICTIONARY["datasets"] if d["dataset"] == "objects" for f in d["fields"]
            if "launch" in f["field"].lower() or "launch" in f["definition"].lower()]
    want += ["detail-" + f["field"] for d in DICTIONARY["datasets"] if d["dataset"] == "object_detail"
             for f in d["fields"] if f["field"] not in ("satcat_id", *list_download.FROM_OBJECTS)
             and ("launch" in f["field"].lower() or "launch" in f["definition"].lower())]
    assert re.findall(r'<tr id="([a-z_0-9-]+)">', found) == want and want
    assert '<meta name="robots" content="noindex">' in found
    resp = client.get("/data/dictionary.csv")
    frame = read_csv(resp.get_data())
    assert len(frame) == sum(len(d["fields"]) for d in DICTIONARY["datasets"])
    frame = read_csv(client.get("/data/dictionary.csv?dataset=close_passes").get_data())
    assert set(frame.dataset) == {"close_passes"}
    frame = read_csv(client.get("/data/dictionary.csv?dataset=objects").get_data())
    assert set(frame.dataset) == {"objects", "object_detail"}     # the catalogue's files hold both


def test_the_catalogue_dictionary_says_which_fields_the_csv_holds(client):
    text = page(client, "/data/dictionary/objects")
    by = {d["dataset"]: [f["field"] for f in d["fields"]] for d in DICTIONARY["datasets"]}
    json_only = [f for f in by["objects"] if f not in list_download.OBJECT_FIELDS + tuple(list_download.FROM_OBJECTS)]
    total = len(by["objects"]) + len([f for f in by["object_detail"] if f not in ("satcat_id", *list_download.FROM_OBJECTS)])
    csv_cols = len(list_download.COLUMNS)
    assert f"{total} fields, in the order the files hold them. The CSV holds {csv_cols} of them" in visible_text(text)
    assert text.count('<span class="dt-tag">JSON only</span>') == len(json_only) == total - csv_cols
    assert f"{csv_cols} fields" in visible_text(page(client, "/data/objects"))
    assert client.get("/data/dictionary.csv?dataset=nothing").status_code == 404
    assert client.get("/data/dictionary.json").get_json() == DICTIONARY


def test_every_dataset_page_links_to_its_dictionary(client):
    for name in present():
        assert f'href="/data/dictionary/{name}"' in page(client, f"/data/{name}"), name


def test_the_api_page_gives_the_steps_addresses_examples_and_no_expiry(client):
    text = visible_text(page(client, "/data/api"))
    for pattern in ("/{dataset}/latest.json", "/{dataset}/runs/{YYYY-MM-DDTHHMMZ}.json", "/{dataset}/daily/{YYYY-MM-DD}.json",
                    "/{dataset}/monthly/{YYYY-MM}.json", "Kept for good", "No key, no sign-up", "Choose a dataset",
                    "Fetch its address", "Cite the copy", "curl --compressed", "import requests"):
        assert pattern in text, pattern
    assert "7 days" not in text and "410" not in text
    assert client.get("/data/v1").headers["Location"].endswith("/data/api")


def test_how_to_cite_gives_a_citation_and_the_publishers(client):
    text = visible_text(page(client, "/data/cite"))
    assert "SatTrack (" in text and "USSPACECOM via Space-Track.org" in text and "GCAT" in text
    assert "must not be used for conjunction" in text


def test_no_monospace_outside_code():
    """Site fonts only (S4): the stylesheet sets no monospace font, and the pages put field names in plain text."""
    css = (Path(data_pages.__file__).resolve().parents[2] / "assets" / "08_data.css").read_text(encoding="utf-8")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    assert "monospace" not in css and "font-family" not in css


def test_unknown_and_internal_names_are_404(client):
    for name in ("search", "home_globe", "data_copies_index", "nothing", "Objects", "groupings"):
        assert client.get(f"/data/{name}").status_code == 404, name
        assert client.get(f"/data/{name}/download.csv").status_code == 404, name
    assert client.get("/data/objects/download.txt").status_code == 404


def test_the_old_addresses_still_answer(client):
    assert client.get("/data/objects.json").status_code == 200
    resp = client.get("/data/object_detail")    # the details are part of the catalogue now
    assert resp.status_code == 301 and resp.headers["Location"].endswith("/data/objects")
    assert client.get("/data/satellite_lifecycle.csv.zip").status_code == 200


def test_visitor_pages_carry_no_internal_text(client):
    paths = PAGES + [f"/data/{n}" for n in present()]
    for path in paths:
        words = visible_text(page(client, path))
        assert not re.search(r"\bD-\d{3}\b|\b[a-z0-9]+__[a-z0-9_]+\b|\brun_\d{4}|#\d{3}\b|wikipedia", words, flags=re.I), path


def test_every_link_on_the_data_pages_answers(client):
    """No dead control: each in-site link and download on every Data page answers 200 (or a redirect to one)."""
    paths = PAGES + [f"/data/{n}" for n in present()] + ["/data/objects?object_type=DEBRIS"]
    seen = set()
    for path in paths:
        text = page(client, path)
        for href in re.findall(r'href="(/[^"#]*)', text) + re.findall(rf'href="{re.escape(SITE)}(/[^"#]*)', text):
            href = href.replace("&amp;", "&")
            if href in seen or href.startswith(("/assets/", "/static/", "/_favicon")):
                continue
            seen.add(href)
            resp = client.get(href)
            if resp.status_code in (301, 302):
                resp.close()
                resp = client.get(resp.headers["Location"].replace("http://localhost", ""))
            assert resp.status_code == 200, (path, href)
            resp.close()


def test_pages_answer_304_when_nothing_changed(client):
    first = client.get("/data/objects")
    again = client.get("/data/objects", headers={"If-None-Match": first.headers["ETag"]})
    assert again.status_code == 304


@pytest.mark.parametrize("name", ["objects", "object_detail", "satellite_lifecycle", "close_passes", "reentries_recent",
                                  "history_yearly", "reentry_predictions"])
def test_records_are_read_one_at_a_time_exactly(name):
    body = (DATA / f"{name}.json.gz").read_bytes()
    assert list(data_pages.iter_records(body)) == doc(name)["records"]


def test_citation_falls_back_to_the_same_form_without_one():
    head = {"generated_at": "2026-12-22T15:27:00+00:00", "attribution": ["Orbital data: USSPACECOM via Space-Track.org"]}
    assert data_pages.citation_text("objects", head) == (
        "SatTrack (2026). objects, latest, generated 2026-12-22T15:27Z [data set]. "
        "https://www.sattrackapp.com/data/v1/objects/latest.json. Orbital data: USSPACECOM via Space-Track.org.")
    assert data_pages.citation_text("objects", {"citation": "As given."}) == "As given."

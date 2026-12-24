"""Tests: the Data section (app/core/data_pages.py): /data, /data/<dataset>, /data/dictionary, /data/api and the
downloads behind them, on the sample data (tests/app_data). Expected figures come from the sample files themselves
(plain json/pandas), never from the app's helpers."""
from __future__ import annotations

import gzip
import io
import json
import re
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from app.core import data_pages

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


def test_the_landing_lists_every_published_dataset_with_its_count(client):
    text = page(client, "/data")
    for name in present():
        row = re.search(rf'<tr[^>]*id="data-row-{name}".*?</tr>', text, flags=re.S)
        assert row, name
        assert f"{doc(name)['count']:,}" in row.group(0)
        for kind in ("csv", "zip", "json"):
            assert f'id="data-{kind}-{name}"' in row.group(0)
    assert 'id="data-row-groupings"' not in text   # not in the sample: no row that leads nowhere


def test_working_satellites_is_a_ready_made_download_of_the_catalogue(client):
    records = pd.DataFrame(doc("objects")["records"])
    want = int(((records.object_type == "PAYLOAD") & (records.operational_status == "Active")).sum())
    text = page(client, "/data")
    row = re.search(r'<tr[^>]*id="data-row-working".*?</tr>', text, flags=re.S).group(0)
    assert f">{want:,}<" in row
    href = re.search(r'id="data-csv-working" href="([^"]+)"', row).group(1).replace("&amp;", "&")
    resp = client.get(href)
    frame = read_csv(resp.get_data())
    resp.close()
    assert len(frame) == want and set(frame.object_type) == {"PAYLOAD"} and set(frame.operational_status) == {"Active"}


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
    href = re.search(r'id="data-dl-shown-top" href="([^"]+)"', text).group(1).replace("&amp;", "&")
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


def test_the_dictionary_has_every_field_with_its_source_and_a_side_index(client):
    text = page(client, "/data/dictionary")
    for ds in DICTIONARY["datasets"]:
        assert f'<a href="#{ds["dataset"]}">' in text
        for f in ds["fields"]:
            assert f'id="{ds["dataset"]}-{f["field"]}"' in text, (ds["dataset"], f["field"])
    assert 'id="dd-objects-satcat_id-pop">Source: <a href="https://www.space-track.org/documentation"' in text
    resp = client.get("/data/dictionary.csv")
    frame = read_csv(resp.get_data())
    assert len(frame) == sum(len(d["fields"]) for d in DICTIONARY["datasets"])
    assert client.get("/data/dictionary.json").get_json() == DICTIONARY


def test_every_dataset_field_links_to_its_definition(client):
    dictionary = page(client, "/data/dictionary")
    for name in present():
        text = page(client, f"/data/{name}")
        for anchor in re.findall(r'href="/data/dictionary#([a-z_0-9]+-[a-z_0-9]+)"', text):
            assert f'id="{anchor}"' in dictionary


def test_the_api_page_gives_the_addresses_examples_and_citation(client):
    text = visible_text(page(client, "/data/api"))
    for pattern in ("/{dataset}/latest.json", "/{dataset}/runs/{YYYY-MM-DDTHHMMZ}.json", "/{dataset}/daily/{YYYY-MM-DD}.json",
                    "/{dataset}/monthly/{YYYY-MM}.json", "7 days", "For good", "No key", "curl --compressed",
                    "import requests", "SatTrack ("):
        assert pattern in text, pattern
    assert client.get("/data/v1").headers["Location"].endswith("/data/api")


def test_unknown_and_internal_names_are_404(client):
    for name in ("search", "home_globe", "data_copies_index", "nothing", "Objects", "groupings"):
        assert client.get(f"/data/{name}").status_code == 404, name
        assert client.get(f"/data/{name}/download.csv").status_code == 404, name
    assert client.get("/data/objects/download.txt").status_code == 404


def test_the_old_addresses_still_answer(client):
    assert client.get("/data/objects.json").status_code == 200
    assert client.get("/data/satellite_lifecycle.csv.zip").status_code == 200


def test_visitor_pages_carry_no_internal_text(client):
    paths = ["/data", "/data/dictionary", "/data/api"] + [f"/data/{n}" for n in present()]
    for path in paths:
        words = visible_text(page(client, path))
        assert not re.search(r"\bD-\d{3}\b|\b[a-z0-9]+__[a-z0-9_]+\b|\brun_\d{4}|#\d{3}\b|wikipedia", words, flags=re.I), path


def test_every_link_on_the_data_pages_answers(client):
    """No dead control: each in-site link and download on every Data page answers 200 (or a redirect to one)."""
    paths = ["/data", "/data/dictionary", "/data/api"] + [f"/data/{n}" for n in present()]
    seen = set()
    for path in paths:
        for href in re.findall(r'href="(/[^"#]*)', page(client, path)):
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

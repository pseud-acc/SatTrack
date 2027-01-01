"""Tests: the US satellite filings (D-151): app/core/fcc_filings.py and its page, /data/fcc_filings
(app/core/fcc_filings_page.py), on the sample of 50 real filings (tests/app_data). Expected figures come from the sample
file itself, never from the app's own index."""
from __future__ import annotations

import gzip
import hashlib
import html
import io
import json
import re
from pathlib import Path

import pandas as pd
import pytest

from app.core import fcc_filings as fcc
from app.core import fcc_filings_page
from app.core.state import get_app_data

DOC = json.loads(gzip.decompress((Path(__file__).resolve().parents[1] / "app_data" / "fcc_filings.json.gz").read_bytes()))
RECORDS = DOC["records"]
SIZE = "fcc_fleet_or_single_satellite"
PATH = "/data/fcc_filings"


def page(client, query=""):
    resp = client.get(PATH + query)
    assert resp.status_code == 200, query
    return resp.get_data(as_text=True)


def rows(text):
    return re.findall(r'<li><span class="fv-day">.*?</li>', text, flags=re.S)


def files(text):
    return re.findall(r"File (SAT-[A-Z/]{3}-\d{8}-\d{5})\.", text)


def use(monkeypatch, records, **head):
    """The app with these filings in place of the sample's; None: with no filings dataset."""
    datasets = dict(get_app_data()["data"]["datasets"])
    datasets.pop("fcc_filings", None)
    if records is not None:
        body = gzip.compress(json.dumps({**DOC, "count": len(records), **head, "records": records}).encode())
        datasets["fcc_filings"] = {"gzip": {"body": body, "sha256": hashlib.sha256(body).hexdigest()}}
    monkeypatch.setitem(get_app_data()["data"], "datasets", datasets)


# ---- the page ------------------------------------------------------------------------------------------------------

def test_the_page_lists_the_newest_filings_with_their_words_and_outcome(client):
    text = page(client)
    assert len(rows(text)) == 30 and f"All {len(RECORDS)} rows, newest first" in text
    days = [pd.to_datetime(d) for d in re.findall(r'<span class="fv-day">([^<]+)</span>', text)]
    assert days == sorted(days, reverse=True)
    everything = page(client, "?rows=60")
    assert sorted(files(everything)) == sorted(r["fcc_file_number"] for r in RECORDS) and 'id="fv-more"' not in everything
    sunrise = next(x for x in rows(everything) if "SAT-LOA-20260310-00118" in x)
    assert "Blue Origin, LLC" in sunrise and "New satellites or networks: up to 51,600 satellites" in sunrise and "DOC-420864" in sunrise
    wanted = next(r for r in RECORDS if r["fcc_file_number"] == "SAT-LOA-20260310-00118")["fcc_request_sentence"]
    assert html.escape(wanted) in sunrise                 # the FCC's own sentence, whole


def test_a_reissued_order_keeps_its_first_date_and_names_the_document_in_force(client):
    starmind = next(x for x in rows(page(client, "?rows=60")) if "SAT-LOA-20260108-00016" in x)
    assert 'class="fv-who">Space Exploration Holdings, LLC<' in starmind
    assert "Partly approved 25 Nov 2026, reissued 28 Dec 2026 as DA 26-1384" in starmind and "No outcome given" not in starmind
    bubble = starmind[starmind.index("fl-pop"):]
    assert 'attachments/DA-26-1384A1.txt" rel="noopener">DA 26-1384</a>, in place of DA 26-1273, which the FCC withdrew' in bubble
    assert "DA-26-1273A1.txt" not in starmind             # nothing links the withdrawn order as if it stood


def test_a_filing_with_a_ruling_but_no_outcome_points_to_the_order(client):
    leo = next(x for x in rows(page(client, "?rows=60")) if "SAT-MOD-20260129-00065" in x)
    assert "An FCC order of 5 Jun 2026, DA 26-553, names this filing: what it decided is in its text" in leo and "Still with the FCC" not in leo
    assert 'attachments/DA-26-553A1.txt"' in leo


@pytest.mark.parametrize("text, pointer", [
    ("See narrative.", True), ("See Exhibit 1 - Narrative (attached)", True), ("See attached narrative.", True), ("See Attachment 1", True),
    ("Please see attached.", True), ("See Exhibit A.", True), ("Attached", True),
    ("", False), ("Applicant seeks to add emissions.  See Narrative.", False), ("See narrative. Due to a known defect the form did not allow it.", False),
    ("Letter of Intent", False), ("See Sirius XM 7", False)])
def test_a_description_that_only_points_to_a_document_is_known_by_its_words(text, pointer):
    assert fcc.only_points_to_a_document(text) is pointer


def test_a_filing_described_elsewhere_says_so_and_keeps_the_exact_words(client, monkeypatch):
    use(monkeypatch, [{**RECORDS[0], "fcc_request_sentence": None, "notices": [], "icfs_application_description": "See narrative."}])
    row = rows(page(client))[0]
    said, bubble = row.split("fl-pop")
    assert "The description is in a document attached to the filing." in said and "narrative" not in said
    assert "The company’s own words: “See narrative.”" in bubble
    assert "See narrative." in client.get(PATH + "/download.csv").get_data(as_text=True)


def test_the_three_buttons_count_what_the_file_says_and_the_rest_is_said_plainly(client):
    text = page(client)
    fleet, single = (sum(r[SIZE] == v for r in RECORDS) for v in ("fleet", "single_satellite"))
    seg = re.search(r'id="fv-seg".*?</p></div>', text, flags=re.S).group(0)
    assert re.findall(r">(All|Fleets|Single satellites) <b>(\d+)</b>", seg) == [("All", str(len(RECORDS))), ("Fleets", str(fleet)), ("Single satellites", str(single))]
    assert f"{len(RECORDS) - fleet - single} of the {len(RECORDS)} filings are in neither group" in seg
    for value, count in (("fleet", fleet), ("single_satellite", single)):
        assert len(rows(page(client, f"?{SIZE}={value}"))) == min(30, count)


@pytest.mark.parametrize("query, keep", [
    ("company=Kuiper+Systems+LLC", lambda r: "Kuiper Systems LLC" in (r["icfs_applicant_name"], r["fcc_applicant_name"])),
    ("kind=temporary", lambda r: r["fcc_filing_kind_code"] == "STA"),
    ("kind=new", lambda r: r["flag_new_system_request"] == 1),
    ("outcome=partly", lambda r: r["fcc_latest_outcome_group"] == "granted_in_part"),
    ("outcome=waiting", lambda r: r["fcc_latest_outcome_group"] is None and (r["icfs_state"] or "").startswith("Pending")),
    ("year=2026", lambda r: (r["icfs_date_filed"] or r["fcc_filed_date"] or "").startswith("2026")),
    ("q=cent+data", lambda r: all(w in (r["fcc_request_sentence"] or r["icfs_application_description"] or
                                               next((n["fcc_sentence"] for n in reversed(r["notices"]) if n["fcc_sentence"]), "")).lower() for w in ("cent", "data"))),
])
def test_each_filter_shows_and_downloads_the_same_rows(client, query, keep):
    want = {r["fcc_file_number"] for r in RECORDS if keep(r)}
    assert want
    text = page(client, f"?{query}&rows=60")
    assert set(files(text)) == want and f"of <b>{len(want)} filing" in text
    link = html.unescape(re.search(r'id="data-dl-shown" href="([^"]+)"', text).group(1))
    resp = client.get(link)
    got = pd.read_csv(io.BytesIO(resp.get_data()), comment="#", encoding="utf-8-sig", keep_default_na=False)
    resp.close()
    assert set(got.fcc_file_number) == want


def test_a_wrong_filter_is_dropped_and_no_match_says_so(client):
    assert "Showing <b>30</b>" in page(client, f"?{SIZE}=galaxy&year=soon&rows=x&from=elsewhere")
    text = page(client, "?q=no+such+words")
    assert "Nothing matches" in text and not rows(text) and 'id="fv-clear"' in text


def test_a_link_from_the_fleets_pages_offers_the_way_back(client):
    assert 'class="fv-back"' not in page(client)
    text = page(client, f"?{SIZE}=single_satellite&from=fleets")
    assert '<a href="/fleets">‹ Fleets</a>' in text and "from=fleets" in re.search(r'id="fv-size-all" href="([^"]+)"', text).group(1)


def test_the_csv_holds_every_contract_field_and_the_notices_as_json(client):
    resp = client.get(PATH + "/download.csv")
    got = pd.read_csv(io.BytesIO(resp.get_data()), comment="#", encoding="utf-8-sig", keep_default_na=False)
    resp.close()
    assert list(got.columns) == list(RECORDS[0]) and len(got) == len(RECORDS)
    by = dict(zip(got.fcc_file_number, got.notices))
    for r in RECORDS:
        assert (json.loads(by[r["fcc_file_number"]]) if r["notices"] else by[r["fcc_file_number"]] or []) == r["notices"]


# ---- no filings, and thousands ---------------------------------------------------------------------------------------

def test_with_no_filings_every_page_that_needs_them_says_so(client, monkeypatch):
    use(monkeypatch, None)
    assert "The filings are not available right now" in page(client)
    landing = client.get("/data").get_data(as_text=True)
    assert 'id="data-off-fcc_filings"' in landing and 'id="data-csv-fcc_filings"' not in landing
    assert client.get("/data/objects").status_code == 200


def test_text_from_a_filing_is_escaped_and_a_nameless_one_reads_plainly(client, monkeypatch):
    bare = {**RECORDS[0], "fcc_applicant_name": None, "icfs_applicant_name": None, "fcc_request_sentence": None, "notices": [],
            "icfs_application_description": '<script>alert("x")</script>', "icfs_sat_satellite_name": None}
    use(monkeypatch, [bare])
    text = page(client)
    assert "<script>alert" not in text and "&lt;script&gt;alert" in text and "Company not given" in text


def test_eight_thousand_filings_stay_a_light_page_and_a_small_index(client, monkeypatch):
    many = [{**r, "fcc_file_number": f"SAT-LOA-20200101-{i:05d}", "icfs_applicant_name": f"Company {i % 900}"}
            for i, r in enumerate(RECORDS * 164)]
    use(monkeypatch, many)
    first = page(client)
    main = re.search(r"<main.*</main>", first, flags=re.S).group(0)      # the rest is the top bar every page carries
    assert len(main.encode()) < 90_000 and len(re.findall(r"<option", main)) < 100
    assert "The 40 companies with the most filings" in first
    assert len(fcc.index()._packed) < 3_000_000
    last = page(client, "?rows=99999")
    assert len(rows(last)) == fcc_filings_page.MOST and 'id="fv-end"' in last and 'id="fv-more"' not in last

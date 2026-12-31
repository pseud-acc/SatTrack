"""Tests: the US satellite filings on the Fleets pages (D-151, part 2; app/core/fleet_filings.py): which company belongs to
which fleet, what counts as allowed and asked for, and the pages' words, on the samples of tests/app_data."""
import copy
import html
import re
from types import SimpleNamespace

import pytest

from app.core import fleet_filings as ff
from app.core.fleet_pages import build_store
from app.core.fleet_profile_pages import decisions_of
from tests.app.test_fcc_filings import RECORDS, use
from tests.app.test_fleet_profiles import read, sample  # noqa: F401  (a fixture)


@pytest.fixture
def store(app_module, sample):  # noqa: F811
    objects = read("objects.json.gz")
    return build_store(objects["records"], read("history_yearly.json.gz"), None, objects["generated_at"], None,
                       yearly_doc=read("fleet_yearly.json.gz"), daily_doc=read("fleet_daily.json.gz"), profiles_doc=sample)


@pytest.fixture
def get(client, store, monkeypatch):
    from app.core import state
    monkeypatch.setitem(state.get_app_data()["data"], "fleet_pages", store)
    return lambda path: client.get(path).get_data(as_text=True)


def words(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", text)))


def index(names, by_notice=None, one=()):
    return SimpleNamespace(names=dict.fromkeys(names, 1), by_notice=by_notice or {}, one_registration=list(one))


def decision(doc, quote="", **more):
    return {"url": f"https://docs.fcc.gov/public/attachments/{doc}A1.txt", "quote": quote, **more}


def test_a_company_is_matched_to_a_fleet_only_when_a_rule_says_so():
    facts = {"Big": {"decisions": [decision("DA-26-1"), decision("DA-26-2"), decision("DA-26-3"), decision("DA-26-4", "filed by Paper Holdings Limited, d/b/a Big, IS GRANTED")]},
             "Small": {"decisions": [decision("DA-26-3")]}}
    ix = index(["Alone LLC", "One of two", "The other", "Both fleets Inc", "Paper Holdings Limited", "Runner, Inc.", "Runner Licensee LLC", "Twin LLC", "Stranger LLC"],
               {"DA-26-1": {"Alone LLC"}, "DA-26-2": {"One of two", "The other"}, "DA-26-3": {"Both fleets Inc"}}, [{"Runner, Inc.", "Runner Licensee LLC"}])
    operators = {o["operator_name"]: o for o in (
        {"operator_name": "Run", "organisation_name": "Runner Ltd. (US)", "main_fleet_kind": "constellation", "main_fleet_name": "Small"},
        {"operator_name": "T1", "organisation_name": "Twin Inc.", "main_fleet_kind": None, "main_fleet_name": None},
        {"operator_name": "T2", "organisation_name": "Twin SA", "main_fleet_kind": None, "main_fleet_name": None})}
    assert ff.Match(ix, facts, operators).of == {
        "Alone LLC": (None, "Big"), "Paper Holdings Limited": (None, "Big"),
        "Runner, Inc.": ("constellation", "Small"), "Runner Licensee LLC": ("constellation", "Small")}


def test_what_a_fleet_may_fly_and_has_asked_for(store):
    got = store.filings()
    starlink, oneweb, gps = (next(f for f in store.fleets if f.name == n) for n in ("Starlink", "OneWeb", "GPS"))
    floors, torn = got.floors(starlink)
    assert [(x.satellites, x.tone) for x in floors] == [(19408, "ok"), (15000, "ok"), (100000, "ask")]     # the steps inside a licence are one floor
    assert floors[0].fill == store.figures(starlink)[0] and "all 19,408 flying by 1 Dec 2031" in floors[0].due
    assert torn.satellites == 1_000_000 and torn.at_most and torn.title == "Data centres in orbit"
    # OneWeb's old approvals had dates that have passed, so none is shown as allowed
    assert [(x.satellites, x.tone) for x in got.floors(oneweb)[0]] == [(store.figures(oneweb)[0], "now"), (528, "ask")]
    assert got.floors(gps) == ([], None) and got.tower(gps) == "" and got.row_line(gps) == ""


def test_a_decided_request_is_not_still_asked_for(store, monkeypatch):
    records = copy.deepcopy(RECORDS)
    for r in records:
        if r["fcc_file_number"] == "SAT-LOA-20260630-00264":
            r["fcc_latest_outcome_group"] = "refused"
        if r["fcc_file_number"] == "SAT-LOA-20260202-00073":
            r["icfs_state"] = "Closed"
    use(monkeypatch, records)
    asked = {a.file for a in store.filings().asked}
    assert "SAT-LOA-20260310-00118" in asked and not {"SAT-LOA-20260630-00264", "SAT-LOA-20260202-00073"} & asked


def test_the_fleets_page_has_the_way_in_the_lines_and_the_new_companies(get):
    text = get("/fleets")
    way = words(re.search(r'<section class="ff ff-way".*?</section>', text, re.S)[0])
    assert f"{len(RECORDS)} filings and 8 planned fleets" in way and "Filings in the lists below" in way
    row = re.search(r'id="fleet-row-starlink".*?</li>', text, re.S)[0]
    assert "US filings: 100,000 more asked for, 7 Jul 2026" in words(row)
    group = re.search(r'<ul class="ff-new">.*?</ul>', text, re.S)[0]
    assert re.findall(r"<summary><b>([^<]+)", group) == ["Starcloud", "Blue Origin", "Astra Space Platform Services", "Kuiper Systems"]


def test_the_planned_fleets_are_one_bar_each_on_one_ruler(get, store):
    text = get("/fleets/planned")
    assert "<h1" in text and 'content="noindex"' not in text
    widths = [float(w) for w in re.findall(r'class="ff-bar ff-\w+" data-n="\d+" style="width:([\d.]+)%', text)]
    assert len(widths) == 8 and widths == sorted(widths, reverse=True) and widths[:2] == [100, 10]
    assert "three times as many satellites" in words(text) or "times as many satellites" in words(text)
    assert "fcc_fleet_or_single_satellite=single_satellite&amp;from=planned" in text
    for link in set(re.findall(r'href="(/data/fcc_filings[^"#]*)', text)):     # each button's number is what the list then holds
        label = re.search(re.escape(link) + r'#filings">([^<]+)<', text)[1]
        shown = re.search(r"of <b>([\d,]+) filing", get(html.unescape(link)))[1]
        assert shown in label, (label, shown)
    assert "/fleets/planned" in store.paths()


def test_a_fleets_page_has_the_tower(get):
    text = get("/fleets/starlink")
    tower = re.search(r'<section class="fp-block ff ff-asked".*?</section>', text, re.S)[0]
    heading = words(re.search(r"<h3>.*?</h3>", tower)[0])
    assert re.fullmatch(r"34,408 allowed, [\d,]+ in orbit, 100,000 more asked for, and a separate network of up to 1,000,000 allowed", heading)
    heights = [float(h) for h in re.findall(r"--h:([\d.]+)px", tower)]
    assert len(heights) == 3 and heights[0] / heights[1] == pytest.approx(100000 / 15000, .01)     # to scale
    assert 'id="fleet-asked"' not in get("/fleets/gps")


def test_the_list_and_the_fleets_pages_agree_on_every_decided_filing(get, store):
    """A filing whose decision a fleet's page shows never reads as undecided in the list, nor as from nobody."""
    listed = {re.search(r"File (SAT-[^.]+)\.", x)[1]: words(x) for x in re.findall(r'<li><span class="fv-day">.*?</li>', get("/data/fcc_filings?rows=60"), re.S)}
    checked = set()
    for fleet, record in store.filings().facts.items():
        for d in record.get("decisions", []):
            if d["outcome"] == "filed":
                continue
            for r in RECORDS:
                if r["fcc_file_number"] in (d.get("document") or "") or any(n["fcc_notice_url"] == d["url"] for n in r["notices"]):
                    row = listed[r["fcc_file_number"]]
                    assert not re.search("No outcome given|Still with the FCC|Company not given", row), (fleet, d["document"], row)
                    checked.add(r["fcc_file_number"])
    assert {"SAT-LOA-20260108-00016", "SAT-LOA-20250916-00282", "SAT-LOA-20200526-00055"} <= checked
    # and the other way: every filing the pages still call asked for is undecided in the list
    for a in store.filings().asked:
        assert re.search("No outcome given|Still with the FCC", listed[a.file]), a.file


@pytest.mark.parametrize("cited", ["DA 26-1273", "DA 26-1384"])      # as fleet_facts cites it today, and once it cites the order in force
def test_a_reissued_order_reads_the_same_on_the_planned_page_the_tower_and_the_decisions(get, monkeypatch, cited):
    order = next(d for d in decisions_of("Starlink") if d["document"] == "DA 26-1273")
    monkeypatch.setitem(order, "url", order["url"].replace("26-1273", cited[3:]))
    monkeypatch.setitem(order, "document", cited)
    said = "Partly approved 25 Nov 2026, reissued 28 Dec 2026 as DA 26-1384"
    planned, starlink = get("/fleets/planned"), get("/fleets/starlink")
    assert said in words(planned) and said in words(re.search(r'<section class="fp-block ff ff-asked".*?</section>', starlink, re.S)[0])
    decisions = re.search(r'<ul class="fp-decisions".*?</ul>', starlink, re.S)[0]
    assert "Reissued 28 Dec 2026 as DA 26-1384, in place of DA 26-1273" in words(decisions)
    for text in (planned, starlink):
        assert ("The first version says: its proposed" if cited.endswith("1273") else "It says: its proposed") in words(text)
        assert "attachments/DA-26-1384A1.txt" in text and "in place of DA 26-1273" in words(text)


@pytest.mark.parametrize("records", [None, []])
def test_without_the_filings_the_fleets_pages_are_as_they_were(get, store, monkeypatch, records):
    use(monkeypatch, records)
    assert 'class="ff' not in get("/fleets") and 'class="ff' not in get("/fleets/starlink").replace('class="ff-pn', "")
    text = get("/fleets/planned")
    assert "not available right now" in text and "noindex" in text and "/fleets/planned" not in store.paths()


def test_thousands_of_filings_leave_the_fleets_pages_short(get, monkeypatch):
    records = []
    for i in range(4000):
        r = copy.deepcopy(RECORDS[i % len(RECORDS)])
        r["fcc_file_number"] = f"SAT-LOA-2025{i % 12 + 1:02d}01-{i:05d}"
        records.append(r)
    use(monkeypatch, records)
    planned = get("/fleets/planned").split("<main", 1)[1]
    assert planned.count('class="ff-row"') == ff.SOME and "smaller ones" in planned and len(planned) < 60_000

"""The watcher behind the fleets' hand-kept facts (docs/DATA_HYGIENE.md): made-up pages, no network."""
import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "watch_fleet_sources.py"
spec = importlib.util.spec_from_file_location("watch_fleet_sources", SCRIPT)
watch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watch)

GRANT = "In the Matter of Space Exploration Holdings LLC Application for a satellite system ) ) ) Released: March 3, 2026 SpaceX SpaceX SpaceX"
WIDER = "In the Matter of Spectrum rules for everyone, satellite included Released: March 4, 2026 SpaceX SpaceX SpaceX"
PASSING = "In the Matter of A radio tower Released: March 5, 2026 near a satellite dish of SpaceX"


@pytest.fixture
def pages(monkeypatch):
    held = {}
    monkeypatch.setattr(watch, "read", lambda url: held.get(url, (None, "HTTP 404")))
    monkeypatch.setattr(watch.time, "sleep", lambda s: None)
    return held


def test_rulings_skip_gaps_and_passing_mentions(pages):
    for n, text in ((11, GRANT), (12, PASSING), (20, WIDER)):          # 13 to 19 not published yet
        pages[watch.RULING.format(series="DA", year=26, number=n)] = (text, None)
    last, found = watch.rulings("DA", 26, 10)
    assert last == 20 and [f[0] for f in found] == [11, 20]
    assert found[0][1] == "March 3, 2026" and found[0][2] == ["Starlink"]
    assert [watch.is_about(f[3]) for f in found] == [True, False]


def test_a_changed_quote_and_a_refused_page_are_both_named(pages):
    pages["https://a.example/1"] = ("<p>It has <b>24</b> satellites.</p>", None)
    pages["https://b.example/1"] = (None, "HTTP 403")
    found = watch.check_quotes({"https://a.example/1": {"has 24 satellites", "has 30 satellites"}, "https://b.example/1": {"x"}})
    assert sorted(found) == [("https://a.example/1", "words not found", "has 30 satellites"), ("https://b.example/1", "HTTP 403", "")]


def test_a_run_leaves_out_known_rulings_and_remembers_where_it_got_to(pages, monkeypatch, tmp_path):
    facts = tmp_path / "facts.json"
    year = watch.date.today().year % 100
    facts.write_text(json.dumps({"dataset": "fleet_facts", "records": [{"fleet_name": "Starlink", "decisions": [{"url": watch.RULING.format(series="DA", year=year, number=1)}]}]}))
    monkeypatch.setattr(watch, "FACTS", str(facts))
    for n in (1, 2):
        pages[watch.RULING.format(series="DA", year=year, number=n)] = (GRANT, None)
    before = facts.read_bytes()
    watch.main(["--state", str(tmp_path / "s.json"), "--report", str(tmp_path / "r.md"), "--only", "rulings"])
    report = (tmp_path / "r.md").read_text(encoding="utf-8")
    assert f"DA {year}-2]" in report and f"DA {year}-1]" not in report and facts.read_bytes() == before
    assert json.loads((tmp_path / "s.json").read_text())[f"DA-{year}"] == 2


def test_the_contact_goes_to_the_sec_only(monkeypatch):
    monkeypatch.setenv("SEC_CONTACT", "a-contact")
    assert "a-contact" in watch.headers("https://data.sec.gov/submissions/x.json")["User-Agent"]
    for url in ("https://docs.fcc.gov/a", "https://sec.gov.example/a", "https://notsec.gov/a", "https://example.org/www.sec.gov"):
        assert watch.headers(url) == watch.AGENT


def test_new_filings_of_the_forms_that_matter(pages, monkeypatch):
    monkeypatch.setattr(watch, "COMPANIES", {"Iridium": (7, {"8-K"}), "Spire": (8, {"8-K"})})
    recent = {"filingDate": ["2026-12-20", "2026-12-19", "2026-12-01"], "form": ["8-K", "4", "8-K"], "accessionNumber": ["1-2-3", "1-2-4", "1-2-5"],
              "primaryDocument": ["a.htm", "b.htm", "c.htm"], "primaryDocDescription": ["NEWS", "", ""]}
    pages[watch.FILINGS.format(cik=7)] = (json.dumps({"filings": {"recent": recent}}), None)
    new, failed = watch.filings("2026-12-10")
    assert new == [("2026-12-20", "Iridium", "8-K", "NEWS", "https://www.sec.gov/Archives/edgar/data/7/123/a.htm")] and failed == ["Spire"]


def test_a_page_that_stays_down_is_reported_once():
    down, changed = ("u", "HTTP 403", ""), ("v", "words not found", "q")
    now, report = watch.new_page_problems([down, changed, ("w", "PDF", ""), ("x", None, "")], {})
    assert now == {"u": 1, "v": 1} and report == [changed]
    now, report = watch.new_page_problems([down, changed], now)
    assert report == [down]
    assert watch.new_page_problems([down, changed], now)[1] == []
    now, report = watch.new_page_problems([down, changed], None)            # the first run: what is down is the starting point
    assert report == [changed] and watch.new_page_problems([down], now)[1] == []


@pytest.mark.parametrize("answer", [(None, "HTTP 404"), ("<html>", None), ('{"dataset": "fleet_facts", "records": []}', None)])
def test_the_watch_fails_loudly_when_the_site_cannot_give_the_facts(tmp_path, monkeypatch, answer):
    asked = []
    monkeypatch.setattr(watch, "read", lambda url: asked.append(url) or answer)
    with pytest.raises(SystemExit, match="nothing was checked"):
        watch.main(["--state", str(tmp_path / "s.json"), "--report", str(tmp_path / "r.md")])
    assert asked == ["https://www.sattrackapp.com/data/fleet_facts.json"] and not (tmp_path / "s.json").exists()


def test_the_stories_plans_are_checked_with_the_fleets_quotes(pages, monkeypatch, tmp_path):
    """D-156: only the stories' sources that carry a quote are read; a story whose page changed its words is named."""
    facts, stories = tmp_path / "facts.json", tmp_path / "stories.json"
    facts.write_text(json.dumps({"dataset": "fleet_facts", "records": [{"purpose": {"url": "https://a.example/1", "quote": "24 satellites"}}]}))
    stories.write_text(json.dumps({"dataset": "satellite_stories", "records": [{"ending": {"sources": [
        {"label": "Plan", "url": "https://b.example/plan", "quote": "through 2030"}, {"label": "Past", "url": "https://b.example/past", "quote": None}]}}]}))
    monkeypatch.setattr(watch, "FACTS", str(facts))
    monkeypatch.setattr(watch, "STORIES", str(stories))
    pages.update({"https://a.example/1": ("24 satellites", None), "https://b.example/plan": ("through 2032", None)})
    asked, real = [], watch.read
    monkeypatch.setattr(watch, "read", lambda url: asked.append(url) or real(url))
    run = ["--state", str(tmp_path / "s.json"), "--report", str(tmp_path / "r.md"), "--only", "quotes"]
    watch.main(run)
    report = (tmp_path / "r.md").read_text(encoding="utf-8")
    assert "**words not found**: https://b.example/plan" in report and sorted(asked) == ["https://a.example/1", "https://b.example/plan"]
    monkeypatch.setattr(watch, "STORIES", str(facts))           # not the stories: said so, and the fleets are still checked
    watch.main(run)
    assert "their plans were not checked" in (tmp_path / "r.md").read_text(encoding="utf-8")

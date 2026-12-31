"""E2E: the Alerts page (D-149): the ticks, the passes' calendar made in the browser, where the alerts go, and the place
kept in the browser. What the addresses hold is in tests/app/test_alerts.py; the pass times are checked in test_passes.py."""
import re

import pytest
from playwright.sync_api import expect

from _passes_support import LONDON, TIMEOUT, Visit, expected, records, star

FLOWS = "() => document.documentElement.scrollWidth <= innerWidth"
CUT = """() => [...document.querySelectorAll('main *')].filter(e => e.offsetWidth > 2 && !e.children.length && e.matches(':not(select)')
  && getComputedStyle(e).overflow !== 'visible' && e.scrollWidth > e.clientWidth + 1).map(e => e.textContent.slice(0, 40))"""

SMALL = """() => [...document.querySelectorAll('#al-main :is(button, a, select, label)')].filter(e => e.checkVisibility() && !e.closest('.al-who label')
  && e.getBoundingClientRect().height < 39.5).map(e => e.id || e.textContent.slice(0, 30))"""


@pytest.fixture
def visit(browser, base_url):
    made = []

    def make(path, **kwargs):
        v = Visit(browser, base_url, **kwargs)
        made.append(v)
        v.page.goto(base_url + path, wait_until="domcontentloaded")
        expect(v.page.locator("#page-alerts.is-live")).to_be_attached(timeout=TIMEOUT)
        return v
    yield make
    for v in made:
        v.close()


def ticked(page):
    return page.evaluate("() => [...document.querySelectorAll('.al-check input:checked')].map(e => e.id.slice(3)).sort()")


def download(page):
    with page.expect_download() as got:
        page.locator("#al-add").click()
    return open(got.value.path(), encoding="utf-8", newline="").read().replace("\r\n ", "")


def test_a_kind_of_visitor_ticks_alerts_and_hand_ticks_stay(visit):
    page = visit("/alerts?for=radio-amateurs").page
    assert ticked(page) == ["radio"]
    page.locator("#al-fleet").check()
    page.locator("#al-type").select_option("skywatchers")
    assert ticked(page) == ["bright", "fleet"]   # radio was only suggested; fleet was ticked by hand (the sample has no station)
    expect(page.locator("#al-first")).to_contain_text("Suggested for skywatchers")
    expect(page.locator("#al-first li")).to_have_count(1)
    page.locator("#al-opt-moves").select_option(index=1) if page.locator("#al-opt-moves").count() else page.locator("#al-close, #al-launch").first.check()
    now = ticked(page)
    assert len(now) == 3   # a choice made is an alert wanted
    page.reload()
    expect(page.locator("#page-alerts.is-live")).to_be_attached(timeout=TIMEOUT)
    assert ticked(page) == now
    for k in now:
        page.locator(f"#al-{k}").uncheck()
    expect(page.locator("#al-how-h")).to_have_text("Tick an alert to get it")
    expect(page.locator("#al-ways button, #al-ways a")).to_have_count(0)


def test_a_chosen_satellites_passes_go_in_a_calendar_made_here(visit):
    v = visit("/alerts?for=radio-amateurs", width=390, height=844)
    page = v.page
    page.locator("#al-radio").uncheck()
    page.locator("#al-own").click()   # opens the list; ticked once a satellite is chosen
    expect(page.locator("#al-own-list .st-search-row").first).to_be_visible(timeout=TIMEOUT)
    assert ticked(page) == []
    page.locator("#sat-search-input").fill(str(star()))
    page.locator(f'#al-own-list [data-id="{star()}"]').click()
    assert ticked(page) == ["own"]
    page.locator("#al-set").click()
    expect(page.locator("#al-main")).to_be_hidden()
    page.go_back()   # the phone's Back button returns to the alerts, with no place set
    expect(page.locator("#al-set")).to_be_focused()
    page.locator("#al-set").click()
    page.locator("#p-tz-use").click()
    expect(page.locator("#al-add")).to_be_visible(timeout=TIMEOUT)
    text = download(page)
    want = [p for p in expected(star(), days=10) if p["visible"]]
    starts = [s for s in re.findall(r"DTSTART:(\w+)", text)]
    name = records()[star()]["object_name"]
    assert len(starts) == len(want) == text.count(f"SUMMARY:{name} passes near London") == text.count("TRIGGER:-PT10M")
    assert "DTSTART;VALUE=DATE:20261201" in text and "Get your next satellite passes" in text   # the day the passes run out
    expect(page.locator("#al-added")).to_be_visible()
    # the place is in no file, address or request
    said = [text, page.url] + [u + body for _, u, body in v.requests]
    assert not any(re.search(r"51\.51|-0\.13", s) for s in said)
    assert v.errors == [] and page.evaluate("() => window.__csp") == []
    assert page.evaluate("() => localStorage.getItem('sattrack.passes.v1')") is None   # Remember wasn't ticked


def test_the_brightest_pass_of_each_night_and_a_radio_pass_with_its_frequency(visit):
    v = visit("/alerts?tick=bright,radio")
    page = v.page
    page.locator("#al-set").click()
    page.locator("#p-tz-use").click()
    expect(page.locator("#al-add")).to_be_visible(timeout=120_000)
    events = download(page).split("BEGIN:VEVENT")[1:-1]
    radio = [e for e in events if "UID:sattrack-radio-" in e]
    bright = [e for e in events if e not in radio]
    assert radio and all(re.search(r"Listen on [\d. to]+ MHz", e) and "SatNOGS DB" in e and "CC BY-SA 4.0" in e for e in radio)
    assert all(int(re.search(r"highest (\d+)°", e)[1]) >= 30 for e in radio)
    assert len(bright) <= 11 and not any("Not visible" in e for e in bright)
    assert v.errors == []


def test_one_pass_a_night_through_the_clock_change(visit):
    """The rule itself, with made-up passes: noon to noon by the visitor's clock, on the night the clocks go back too."""
    page = visit("/alerts", tz="America/New_York").page
    got = page.evaluate("""async () => {
      const m = await import(JSON.parse(document.getElementById("page-alerts").dataset.config).core);
      const p = (iso, mag, more) => ({ visible: true, stars: 4, mag, name: iso, vis: { start: { t: Date.parse(iso) } }, ...more });
      return m.brightestEachNight([p("2026-10-31T23:30:00Z", 3), p("2026-11-01T06:30:00Z", 1),   // Saturday evening, then 01:30 EST
        p("2026-11-01T16:30:00Z", 2), p("2026-11-01T17:30:00Z", 2.5),                            // 11:30 and 12:30 EST: two nights
        p("2026-11-02T23:00:00Z", -4, { station: true }), p("2026-11-02T23:10:00Z", 0, { stars: 3 })]).map(x => x.name);
    }""")
    assert got == ["2026-11-01T06:30:00Z", "2026-11-01T17:30:00Z"]


def test_each_way_of_getting_the_news_gives_a_working_address(visit, base_url):
    v = visit("/alerts?tick=launch,fleet,fell")
    page = v.page
    v.context.grant_permissions(["clipboard-read", "clipboard-write"])
    for way, kind in (("other", "ics"), ("google", "ics"), ("reader", "xml")):
        page.locator(f"#al-to-{way}").check()
        expect(page.locator(f"#al-to-{way}")).to_be_focused()   # the keyboard isn't lost as the panel changes
        page.locator("#al-copy").click()
        expect(page.locator("#al-copied")).to_have_text("Address copied.")
        copied = page.evaluate("() => navigator.clipboard.readText()")
        assert copied == page.locator("#al-addr").inner_text() and copied.endswith("." + kind)
        assert re.fullmatch(re.escape(base_url) + r"/alerts/launches\+came-down\+fleet-[a-z0-9-]+\.\w+", copied)
        assert page.request.get(copied).status == 200
    page.locator("#al-to-apple").check()
    assert page.locator("#al-sub").get_attribute("href") == copied.replace("http://", "webcal://").replace(".xml", ".ics")
    expect(page.locator("#al-msgs li")).to_have_count(3)
    assert v.errors == []


@pytest.mark.parametrize("width", [320, 390, 768, 1024, 1366])
def test_everything_ticked_fits_and_every_control_has_a_name(visit, width):
    page = visit("/alerts?for=skywatchers&from=guide", width=width).page
    for box in page.locator(".al-check input:not(#al-own)").all():
        box.check()
    expect(page.locator("#al-msgs li").first).to_be_visible(timeout=TIMEOUT)
    for way in ("apple", "google", "other", "reader"):
        page.locator(f"#al-to-{way}").check()
        assert page.evaluate(FLOWS) and page.evaluate(CUT) == [], way
        assert width >= 768 or page.evaluate(SMALL) == [], way   # a thumb's targets
    page.evaluate("() => scrollTo({ top: 0, behavior: 'instant' })")
    jump = page.locator("#al-jump")
    expect(jump).to_be_visible(visible=width < 1024)   # beside the list on a computer, a press away under it
    if width < 1024:
        jump.click()
        expect(page.locator("#al-how")).to_be_focused()
        expect(page.locator("#al-how-h")).to_be_in_viewport()
        expect(page.locator(".al-foot")).to_be_hidden()   # it has done its job, and leaves no hole where it was
        gap = page.evaluate("() => document.querySelector('#al-how-h').getBoundingClientRect().top - [...document.querySelectorAll('.al-row')].pop().getBoundingClientRect().bottom")
        assert 16 <= gap <= 40, gap
        page.evaluate("() => scrollTo({ top: 0, behavior: 'instant' })")
        expect(page.locator(".al-foot")).to_be_visible()


def test_the_link_to_alerts_carries_the_place_kept_here(visit, base_url):
    v = visit("/alerts?tick=bright")
    page = v.page
    page.evaluate(f"() => localStorage.setItem('sattrack.passes.v1', JSON.stringify({{v: 1, place: {{lat: {LONDON[0]}, lon: {LONDON[1]}, name: 'London'}}, recent: []}}))")
    page.goto(base_url + "/passes", wait_until="domcontentloaded")
    page.locator("#p-alerts-link").click(timeout=TIMEOUT)
    expect(page.locator("#al-back")).to_have_attribute("href", "/passes")
    expect(page.locator("#al-ways")).to_contain_text("From London", timeout=TIMEOUT)
    assert ticked(page) == ["bright"] and v.errors == []

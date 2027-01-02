"""E2E: the sky in an opened pass, the stars, the words for brightness and the cloud forecast (D-150). The pass times themselves are checked in
test_passes.py. Open-Meteo is never asked: every test answers its address itself (Visit refuses all other sites)."""
import csv
import re
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

from _passes_support import LAYOUT, TIMEOUT, Visit, low_orbit_ids, star

DAY0 = int(datetime(2026, 11, 21, tzinfo=timezone.utc).timestamp())   # the forecast starts at midnight UTC, as Open-Meteo's does
ASKED = "https://api.open-meteo.com/v1/forecast?latitude=51.5&longitude=-0.1&hourly=cloud_cover&timeformat=unixtime&forecast_days=8"
LONG = "AN UNUSUALLY LONG SATELLITE NAME 2026-123ABC (UPPER STAGE)"


def forecast(cover):
    """A week, an hour at a time; cover(hours after midnight UTC on the first day) is the cloud, per cent."""
    return {"hourly": {"time": [DAY0 + 3600 * i for i in range(168)], "cloud_cover": [cover(i) for i in range(168)]}}


def bright(doc):
    """Something to see: every low satellite of the sample as big as a rocket stage, half of them rocket stages of one
    model (some of one year), and one with a long name."""
    for i, r in enumerate(r for r in doc["records"] if r["satcat_id"] in low_orbit_ids()):
        r["estimated_standard_magnitude"] = 2.0 + i % 3   # so the brightest are not the ones with the most stars
        if i % 2 and not r["flag_space_station"]:
            r.update(object_type="ROCKET BODY", object_name=f"CZ-6A R/B({i})", launch_vehicle_brand="Chang Zheng", launch_year=2023 + i % 4 // 2)
    next(r for r in doc["records"] if r["satcat_id"] == star()).update(object_name=LONG, object_type="PAYLOAD", estimated_standard_magnitude=0.0)


@pytest.fixture
def visit(browser, base_url):
    made = []

    def make(path="/passes", remember=True, answer=None, **kwargs):
        v = Visit(browser, base_url, edit=bright, **kwargs)
        made.append(v)
        v.weather = []
        v.answer = answer or (lambda i: 10 if i < 22 else 80)

        def weather(route):
            v.weather.append(route.request)
            route.abort() if v.answer == "down" else route.fulfill(json=forecast(v.answer), headers={"Access-Control-Allow-Origin": "*"})
        v.context.route("https://api.open-meteo.com/**", weather)
        v.open(path)
        expect(v.page.locator("#p-tz-use")).to_be_visible(timeout=TIMEOUT)   # the screen redraws as its data arrives
        v.wait("window.sattrackPasses.ready && window.sattrackPasses.places")
        if remember:
            v.page.locator("#p-remember").check()
        v.page.locator("#p-tz-use").click()
        v.wait("window.sattrackPasses.tonight && !window.sattrackPasses.busy")
        return v
    yield make
    for v in made:
        v.close()


def test_the_words_the_night_and_the_forecasts_hours(visit):
    """The rules themselves, asked of the module: no page draws them all."""
    v = visit()
    say = lambda js: v.page.evaluate("async () => { const core = await import(window.sattrackPasses.cfg.core); return (" + js + "); }")   # noqa: E731
    # brightness: the edges of each step, and nothing claimed for a station but NASA's word on one
    got = say("[-3.8, -3.7, -2, -0.8, -0.7, 0.9, 2.6, 2.7, 4, 6, 9.5, 9.6].map((mag) => core.brightness({ mag }).short)")
    assert got == ["Bright as Venus", "Bright as Jupiter", "Bright as Jupiter", "Bright as Sirius", "Like the brightest stars", "Like the North Star",
                   "Like the North Star", "Faint: needs a dark sky", "Faint: needs a dark sky", "Too faint for towns", "Needs binoculars", "Needs a telescope"]
    assert say("core.brightness({ mag: -1.26 }).full") == "As bright as Sirius, the brightest star. Estimated from its size (magnitude −1.3), so it could look a step brighter or fainter."
    assert say("[{ satcat_id: 25544, station: 1, mag: 5 }, { satcat_id: 48274, station: 1, mag: 5 }, { mag: null }].map((p) => [core.brightness(p).short, core.brightness(p).mag])") == [
        ["Very bright", None], ["Brightness unknown", None], ["Brightness not known", None]]
    # will I see it: the two weakest parts, or none
    p = "({ mag: 1, sun: -20, vis: { peak: { el: 65 } }, ...x })"
    judge = lambda x, cloud="null": " / ".join(say(f"((x) => core.chance({p}, {cloud}))({x})"))   # noqa: E731
    assert judge("{}") == "You should see it / it is high in the sky" and judge("{}", 10).endswith("and the sky is clear")
    assert judge("{ mag: 7 }", 90) == "You won’t see this with your eyes alone / it is too faint"
    assert judge("{ mag: 3, sun: -8, vis: { peak: { el: 12 } } }", 60) == "You may see it / cloud is likely to hide it, and it stays low, where buildings may hide it"
    assert judge("{ satcat_id: 48274, station: 1 }") == "You may see it / SatTrack doesn’t know how bright it is"
    # the forecast's address and answer
    assert say("core.forecastUrl('https://w', { lat: -33.87, lon: 151.21 })") == "https://w/v1/forecast?latitude=-33.9&longitude=151.2&hourly=cloud_cover&timeformat=unixtime&forecast_days=8"
    assert say("[null, {}, { hourly: { time: [0], cloud_cover: [] } }, { hourly: { time: [0, 7200], cloud_cover: [1, 2] } }, { hourly: { time: [0], cloud_cover: [null] } }].map(core.readForecast)") == [None] * 5
    data = "core.readForecast({ hourly: { time: Array.from({ length: 48 }, (_, i) => 1806192000 + 3600 * i), cloud_cover: Array.from({ length: 48 }, (_, i) => i) } })"   # from 28 March 2027, 00:00 UTC
    assert say(f"((f) => [0, 0.4, 0.6, 47, 48.6, -1].map((h) => core.cloudAt(f, f.from + h * 3600000)))({data})") == [0, 0, 1, 47, None, None]
    # the night the clocks go forward in London: the hours stay an hour apart, and the clock skips from 00:00 to 02:00
    night = f"core.nightHours({data}, {{ dusk: 1806174000000, end: 1806211800000 }}, 1806190200000)"
    assert say(f"((h) => h.map((x) => [new Date(x.t).getHours(), x.cloud]))({night})") == [[0, 0], [2, 1], [3, 2], [4, 3], [5, 4], [6, 5]]
    assert say(f"core.nightHours({data}, {{ dusk: 1806261000000, end: 1806300000000 }}, 1806220000000).map((x) => new Date(x.t).getHours())")[:2] == [19, 20]   # by day: from before dark
    words = lambda c: say(f"core.nightWords({c}.map((cloud, i) => ({{ t: i, cloud }})), 'over London', (t) => t + ' h')")   # noqa: E731
    assert [words(c) for c in ([5, 9], [5, 39], [90, 60], [90, 45], [5, 40, 90], [90, 30, 20], [90, 30, 50], [5, 60, 9])] == [
        "Clear all night over London", "Mostly clear all night over London", "Cloudy all night over London", "Some cloud all night over London",
        "Clear over London until about 1 h", "Cloudy over London until about 1 h",
        "Cloud comes and goes over London, clearest about 1 h", "Cloud comes and goes over London, clearest about 0 h"]
    # passes cloud is likely to hide (60% or more) go last, and neither part changes its own order
    assert say("core.byCloud([10, 60, null, 90, 59], (x) => x)") == [[10, None, 59], [60, 90]]


def test_a_rocket_stage_is_named_after_its_rocket_wherever_a_pass_is_named(visit):
    v = visit()
    page = v.page
    say = lambda js: page.evaluate("async () => { const core = await import(window.sattrackPasses.cfg.core); return (" + js + "); }")   # noqa: E731
    # the catalogue's type decides; the rocket's name is the data's own, with the model where the catalogue gives it
    names = [("LVM3 CUS R/B", "LVM3", "LVM3"), ("CZ-6A R/B", "Chang Zheng", "CZ-6A"), ("YZ-1 R/B", "Chang Zheng", "Chang Zheng"), ("SL-8 R/B", "Kosmos", "Kosmos"),
             ("ARIANE 44L+3 R/B", "Ariane", "Ariane 44L"), ("ATLAS 5 CENTAUR R/B(1)", "Atlas", "Atlas 5"), ("FALCON HEAVY R/B", "Falcon", "Falcon"), ("THORAD AGENA D R/B", "Thor", "Thor"),
             ("H-2A R/B", "H-II", "H-II"), ("GOES 4 AKM", "Delta", "Delta"), ("DELTA 1 R/B(+CAMEO)", "Delta", "Delta 1"), ("SCOUT X-4 R/B", "Scout", "Scout X-4")]
    for catalogue, brand, want in names:
        assert say(f"core.plainName({{ object_type: 'ROCKET BODY', launch_vehicle_brand: '{brand}' }}, '{catalogue}')") == f"{want} rocket stage"
    assert say("core.plainName({ object_type: 'ROCKET BODY', launch_vehicle_brand: null }, 'X R/B')") == "Rocket stage"
    assert say("core.plainName({ object_type: 'PAYLOAD', launch_vehicle_brand: 'Falcon' }, 'STARLINK-1')") == "STARLINK-1"
    apart = "[...core.apart([[1, 'A', 2020], [1, 'A', 2020], [2, 'A', 2021], [3, 'A', 2021], [4, 'B', 2020], [5, 'C', null], [6, 'C', 2020]].map(([satcat_id, name, launched]) => ({ satcat_id, name, launched })))]"
    assert say(apart) == [[1, "launched 2020"], [2, "launched 2021, no. 2"], [3, "launched 2021, no. 3"], [5, "no. 5"], [6, "launched 2020"]]
    # no two rows read alike, and the chosen pass gives the catalogue's name and number
    rows = page.locator(".p-pass")
    stage = rows.filter(has_text="rocket stage").first
    what = [r.locator(".p-what-1").inner_text() + re.sub(r"^.*°", "", r.locator(".p-what-2").inner_text()) for r in rows.all()]
    ids = [r.get_attribute("data-pass").split("-")[0] for r in rows.all()]
    assert len(set(zip(what, ids))) == len(set(what)) and any("launched" in w for w in what) and "R/B" not in "".join(what)
    stage.locator(".p-pass-head").click()
    expect(page.locator("#p-detail h2")).to_contain_text("CZ-6A rocket stage")
    expect(page.locator("#p-detail .p-catalogued")).to_have_text(re.compile(r"^In the catalogue as CZ-6A R/B\(\d+\), number \d+, launched in 202[34]\.$"))
    with page.expect_download() as got:
        page.locator("#p-detail [id^=p-ics-side]").click()
    text = open(got.value.path(), encoding="utf-8", newline="").read().replace("\r\n ", "")
    assert "SUMMARY:CZ-6A rocket stage passes near London" in text and "In the catalogue as CZ-6A R/B(" in text
    page.locator("#p-detail button", has_text="Look now").click()
    expect(page.locator("#p-look-name")).to_have_text("CZ-6A rocket stage")
    page.go_back()
    # and the satellite's own list
    v.listed()
    page.locator(".p-pass-head", has_text="CZ-6A rocket stage").first.click()
    expect(page.locator("#p-detail .p-catalogued")).to_contain_text("In the catalogue as CZ-6A R/B(")
    page.locator("#p-detail [data-k^=p-all-side]").click()
    expect(page.locator("#p-title")).to_have_text("Passes of CZ-6A rocket stage", timeout=TIMEOUT)
    assert v.errors == []


def test_no_forecast_until_pressed_then_the_night_and_every_pass_have_it(visit):
    v = visit("/passes")
    page = v.page
    card = page.locator("#p-night")
    expect(card).to_contain_text("sends it your place to about 10 km")
    page.locator("#p-span-3").click()
    v.wait("!window.sattrackPasses.busy")
    assert v.weather == []   # nothing is asked for by itself
    page.locator("#p-cloud-on").click()
    expect(page.locator("#p-night-h")).to_have_text("Clear near London until about 22:00")
    assert [r.url for r in v.weather] == [ASKED] and v.weather[0].method == "GET" and "cookie" not in v.weather[0].headers
    expect(page.locator("#p-cloud-credit")).to_have_attribute("href", "https://open-meteo.com/")   # what its licence asks for
    expect(page.locator("#p-cloud-credit")).to_have_text("Weather data by Open-Meteo.com")
    expect(page.locator(".p-strip .p-cell")).to_have_count(15)   # 16:00 to 06:00: dark from 16:39 to 07:01
    # each pass has the cloud of the hour nearest its highest point
    for row in page.locator(".p-pass").all():
        high = v.state(f"S.tonight.passes.find((p) => '{row.get_attribute('data-pass')}' === p.satcat_id + '-' + p.rise.t).vis.peak.t")
        hour = round((high / 1000 - DAY0) / 3600)
        expect(row).to_contain_text("Clear sky · 10% cloud" if hour < 22 else "Cloudy · 80% cloud")
    page.locator("#p-view-table").click()
    expect(page.locator(".p-table th", has_text="Cloud")).to_be_visible()
    page.locator("#p-view-cards").click()
    # remembered with the place, so it is there on the next visit; and gone, for good, once turned off
    page.reload()
    expect(page.locator("#p-cloud-off")).to_be_visible(timeout=TIMEOUT)
    assert len(v.weather) == 2
    page.locator("#p-cloud-off").click()
    expect(page.locator("#p-cloud-on")).to_be_visible()
    assert page.locator(".p-pass .p-sky").count() == 0
    page.reload()
    expect(page.locator("#p-cloud-on")).to_be_visible(timeout=TIMEOUT)
    v.wait("window.sattrackPasses.ready")
    assert len(v.weather) == 2 and v.errors == [] and page.evaluate("window.__csp") == []


def test_passes_cloud_would_hide_go_last_and_the_page_says_why(visit):
    """Brightest first: what would have led, and a heading above what cloud is likely to hide. Each is true of the order chosen, so Soonest and the table have neither."""
    v = visit(remember=False)
    page = v.page
    page.locator("#p-order-best").click()
    v.show_all()
    names = lambda: [(r.get_attribute("data-pass"), r.locator(".p-what-1").inner_text()) for r in page.locator(".p-pass").all()]   # noqa: E731
    plain = names()
    for control in ("p-cut", "p-moved", "p-cloud-last"):
        expect(page.locator(f"#{control}")).to_have_count(0)   # no forecast, nothing moved
    at = lambda key: v.state(f"S.tonight.passes.find((p) => '{key}' === p.satcat_id + '-' + p.rise.t).vis")   # noqa: E731
    hour = lambda key: round((at(key)["peak"]["t"] / 1000 - DAY0) / 3600)   # noqa: E731
    over = hour(plain[0][0])
    v.answer = lambda i: 90 if i == over else 5   # cloud over the first pass's hour only
    page.locator("#p-cloud-on").click()
    expect(page.locator("#p-cloud-last")).to_have_text("Passes that cloud is likely to hide are listed last, whatever their stars.")
    start = datetime.fromtimestamp(at(plain[0][0])["start"]["t"] / 1000, timezone.utc).strftime("%H:%M")   # London's winter clock
    expect(page.locator("#p-moved")).to_have_text(re.compile(rf"^{re.escape(plain[0][1])}, \w+ at {start}, would come first, but cloud is likely to hide it \(90%\)\.$"))
    hidden = [x for x in plain if hour(x[0]) == over]
    assert names() == [x for x in plain if x not in hidden] + hidden and 0 < len(hidden) < len(plain)
    expect(page.locator("#p-cut")).to_have_text(f"Likely hidden by cloud ({len(hidden)})")
    assert page.evaluate("() => document.querySelector('#p-cut').nextElementSibling.dataset.pass") == hidden[0][0]
    assert page.evaluate("() => document.querySelectorAll('.p-pass')[0].compareDocumentPosition(document.querySelector('#p-cut'))") == 4   # above it, the clear ones
    page.locator("#p-view-table").click()   # the table has an order of its own
    for control in ("p-cut", "p-moved", "p-cloud-last"):
        expect(page.locator(f"#{control}")).to_have_count(0)
    page.locator("#p-view-cards").click()
    expect(page.locator("#p-cut")).to_be_visible()
    page.locator("#p-order-soon").click()
    v.show_all()
    for control in ("p-cut", "p-moved", "p-cloud-last"):
        expect(page.locator(f"#{control}")).to_have_count(0)
    starts = [at(k)["start"]["t"] for k, _ in names()]
    assert starts == sorted(starts) and v.errors == []


def test_a_forecast_that_cant_be_reached_says_so_and_the_passes_stay(visit):
    v = visit(answer="down", remember=False)
    page = v.page
    page.locator("#p-cloud-on").click()
    expect(page.locator("#p-night")).to_contain_text("The cloud forecast can’t be reached right now. The pass times below are not affected.")
    rows = page.locator(".p-pass").count()
    assert rows
    v.answer = lambda i: 95
    page.locator("#p-cloud-again").click()
    # the forecast leads the page, above the passes, and every row has its own cloud
    expect(page.locator("#p-night-h")).to_have_text("Cloudy all night near London")
    assert page.locator("#p-night").bounding_box()["y"] < page.locator("#p-cards").bounding_box()["y"]
    expect(page.locator(".p-pass .p-sky")).to_have_count(rows)
    page.locator("#p-order-best").click()
    expect(page.locator("#p-cloud-last")).to_have_text("Cloud is likely to hide every one of these.")
    assert page.locator("#p-cut, #p-moved").count() == 0 and page.locator(".p-pass .p-bright").count() == rows
    assert len(v.weather) == 2
    page.reload()   # the place wasn't kept on this device, so neither was the choice
    expect(page.locator("#p-tz-use")).to_be_visible(timeout=TIMEOUT)
    page.locator("#p-tz-use").click()
    expect(page.locator("#p-cloud-on")).to_be_visible(timeout=TIMEOUT)
    assert len(v.weather) == 2 and v.errors == []


def test_the_address_of_tonights_page_leads_to_the_passes(visit, base_url):
    """/passes/tonight was a page of its own while this was built; what it had is in /passes (D-150)."""
    page = visit("/passes/tonight").page
    expect(page).to_have_url(base_url + "/passes")
    expect(page.locator("#p-title")).to_have_text("Worth looking up tonight")


@pytest.mark.parametrize("width", [320, 390, 768, 1024, 1366])
def test_the_list_fits_with_the_cloud_on(visit, width):
    v = visit(width=width, height=844)
    page = v.page
    cut = """() => [...document.querySelectorAll('#page-passes *')].filter((e) => e.offsetWidth > 2 && getComputedStyle(e).overflow !== 'visible' && !e.closest('.p-sr')
      && e.scrollWidth > e.clientWidth + 1).map((e) => e.className + ': ' + e.textContent.slice(0, 40))"""

    def fits(where):
        page.wait_for_timeout(150)
        assert page.evaluate(LAYOUT) == [] and page.evaluate(cut) == [], where
    fits("the forecast's button")
    v.answer = "down"
    page.locator("#p-cloud-on").click()
    expect(page.locator("#p-cloud-again")).to_be_visible()
    fits("no forecast")
    first = page.locator(".p-pass").first.get_attribute("data-pass")
    hour = round((v.state(f"S.tonight.passes.find((p) => '{first}' === p.satcat_id + '-' + p.rise.t).vis.peak.t") / 1000 - DAY0) / 3600)
    v.answer = lambda i: 100 if i == hour else 5
    page.locator("#p-cloud-again").click()
    page.locator("#p-order-best").click()
    v.show_all()
    expect(page.locator("#p-cut")).to_be_visible()
    fits("the passes cloud would hide, under their heading")
    page.locator(".p-pass-head", has_text=LONG).first.click()
    expect(page.locator(".p-why:visible")).to_contain_text("covered")
    fits("one open, with a long name")
    page.locator("#p-view-table").click()
    fits("the table")
    assert page.locator(".p-table", has_text="Like the").is_visible() and v.errors == []


def test_the_whole_tool_has_the_forecast_and_the_sky_and_keeps_every_control(visit):
    v = visit("/passes", width=1366, height=900)
    page = v.page
    for control in ("p-rows", "p-which-lbl", "p-span-tonight", "p-span-3", "p-place-change", "p-remember", "p-filters-sum", "p-angle-20", "p-view-cards", "p-view-table",
                    "p-order-soon", "p-order-best", "p-pick-link", "p-cloud-on"):
        expect(page.locator(f"#{control}")).to_be_visible()
    # the best pass is drawn, and the others worth a look are dots that open theirs
    expect(page.locator("#p-detail polyline:not(.is-dim)")).to_have_count(1, timeout=TIMEOUT)
    dots = page.locator("#p-detail .p-hit")
    assert 0 < dots.count() <= 24
    key, before = dots.last.get_attribute("data-dot"), page.locator("#p-detail h2").inner_text()
    dots.last.dispatch_event("click")   # dots can lie over one another
    expect(page.locator("#p-detail h2")).not_to_have_text(before)
    expect(page.locator(f'#p-detail .p-hit[data-dot="{key}"]')).to_have_count(0)
    # best first: what cloud would hide goes last, and the page says so; soonest first is never changed
    v.wait("!window.sattrackPasses.busy")
    v.answer = lambda i: 90 if i < 19 else 5
    page.locator("#p-order-best").click()
    page.locator("#p-cloud-on").click()
    expect(page.locator("#p-cloud-last")).to_be_visible()
    cloud = lambda: [int(re.search(r"(\d+)% cloud", t)[1]) for t in page.locator(".p-pass").all_inner_texts() if "% cloud" in t]
    assert set(cloud()) == {5, 90} and cloud() == sorted(cloud())
    page.locator("#p-order-soon").click()
    expect(page.locator("#p-cloud-last")).to_have_count(0)
    assert cloud() == sorted(cloud(), reverse=True)
    page.locator("#p-span-3").click()   # dots are for one night only
    v.wait("!window.sattrackPasses.busy")
    expect(page.locator("#p-detail .p-hit")).to_have_count(0)
    assert v.errors == []


MOST = {"Brightness not known": 3, "Faint: needs a dark sky": 3, "Too faint for towns": 2, "Needs binoculars": 1, "Needs a telescope": 1}   # the FAQ's rule takes 2, 3 or 4 away, and holds the unknown to three; five beside any other word


def test_the_stars_never_say_more_than_the_word_for_the_brightness(visit):
    """Owner, 2 Jan 2027: "5 stars but poor. Need to be consistent with each other". Worth looking up, every satellite, and one satellite's own list."""
    v = visit("/passes", width=1366, height=900)
    page = v.page
    say = lambda js: page.evaluate("async () => { const core = await import(window.sattrackPasses.cfg.core); return (" + js + "); }")   # noqa: E731
    # each word at its edges, for a pass that earns five; a station keeps what it earns
    rate = lambda p: say("core.rated({ visible: true, stars: 5, satcat_id: 1, " + p + " }).stars")   # noqa: E731
    assert [rate(f"mag: {m}") for m in (-4, 2.6, 2.7, 4, 4.1, 6, 6.1, 9.5, 9.6)] == [5, 5, 3, 3, 2, 2, 1, 1, 1]
    assert rate("mag: null, station: 1") == rate("mag: 8, station: 1") == rate("mag: 8, satcat_id: 25544") == rate("mag: null, satcat_id: 25544") == 5
    # unknown brightness: three at most, and no cost below that
    assert say("[1, 2, 3, 4, 5].flatMap((stars) => [null, undefined].map((mag) => core.rated({ visible: true, stars, satcat_id: 1, mag }).stars))") == [1, 1, 2, 2, 3, 3, 3, 3, 3, 3]
    assert say("[1, 2, 3, 4, 5].map((stars) => [2, 3, 5, 8].map((mag) => core.rated({ visible: true, stars, satcat_id: 1, mag }).stars))") == [
        [1, 1, 1, 1], [2, 1, 1, 1], [3, 1, 1, 1], [4, 2, 1, 1], [5, 3, 2, 1]]   # never below one, never raised
    assert say("core.rated({ visible: false, stars: 0, satcat_id: 1, mag: 3 }).stars") == 0
    expect(page.locator("#p-starkey")).to_contain_text("A faint satellite loses two or more. One of unknown brightness has three at most.")

    def shown():
        v.wait("!window.sattrackPasses.busy")
        v.show_all()   # the brightest come first
        rows = [(int(r.locator(".p-stars").get_attribute("aria-label")[0]), r.locator(".p-bright").inner_text()) for r in page.locator(".p-pass.is-vis").all()]
        assert rows and all(n <= MOST.get(word, 5) for n, word in rows), rows
        return {word for _, word in rows}
    assert "Faint: needs a dark sky" in shown()
    # the dots on the sky are passes of three stars or more, by the same count
    dots = {d.get_attribute("data-dot") for d in page.locator("#p-detail .p-hit").all()}
    v.show_all()
    stars = {r.get_attribute("data-pass"): int(r.locator(".p-stars").get_attribute("aria-label")[0]) for r in page.locator(".p-pass").all()}
    assert dots and all(stars.get(k, 3) >= 3 for k in dots)
    # the table and the file have the same stars as the cards
    page.locator("#p-view-table").click()
    expect(page.locator("#p-starkey")).to_be_visible()
    with page.expect_download() as got:
        page.locator("#p-csv").click()
    rows = csv.DictReader(x for x in open(got.value.path(), encoding="utf-8-sig", newline="") if not x.startswith("#"))
    assert sorted(int(r["stars"]) for r in rows) == sorted(stars.values())
    page.locator("#p-view-cards").click()
    page.locator("#p-which-all").click()
    assert shown() & {"Too faint for towns", "Needs binoculars"}
    page.locator("#p-detail [data-k^=p-all-side]").click()
    expect(page.locator("#p-title")).to_contain_text("Passes of", timeout=TIMEOUT)
    shown()
    assert v.errors == []


@pytest.mark.parametrize("width", [320, 390, 768, 1024])
def test_an_opened_pass_has_the_sky_where_there_is_no_panel(visit, width):
    v = visit("/passes", width=width, height=844)
    page = v.page
    v.wait("!window.sattrackPasses.busy")
    page.locator(".p-pass-head").first.click()
    expect(page.locator(".p-card-sky polyline:not(.is-dim)")).to_have_count(1, timeout=TIMEOUT)
    sky, facts = page.locator(".p-card-sky .p-dome").bounding_box(), page.locator(".p-card-facts").bounding_box()
    assert sky["width"] >= 200 and sky["y"] + sky["height"] <= facts["y"]
    assert page.evaluate(LAYOUT) == []
    dots = page.locator(".p-card-sky .p-hit")
    assert 0 < dots.count() <= 24
    key = dots.last.get_attribute("data-dot")
    dots.last.dispatch_event("click")   # dots can lie over one another
    opened = page.locator(f'.p-pass.is-open[data-pass="{key}"] .p-pass-head')
    expect(opened).to_be_in_viewport()
    expect(opened).to_be_focused()
    expect(page.locator(".p-pass.is-open")).to_have_count(1)
    assert opened.bounding_box()["y"] >= page.locator(".st-topbar").bounding_box()["height"] - 1
    assert page.evaluate(LAYOUT) == [] and v.errors == []


@pytest.mark.parametrize("width, height", [(1100, 620), (1366, 768), (1440, 900)])
def test_the_details_panel_scrolls_by_itself(visit, width, height):
    v = visit("/passes", width=width, height=height)
    page, body, more = v.page, v.page.locator("#p-detail-body"), v.page.locator("#p-detail-more")
    page.locator("#p-cloud-on").click()
    expect(page.locator(".p-tl")).to_be_visible()   # the forecast can change which pass is first
    expect(page.locator("#p-detail .p-dome")).to_be_visible(timeout=TIMEOUT)
    top = lambda: body.evaluate("e => Math.round(e.scrollTop)")   # noqa: E731
    fits = lambda: page.evaluate("""() => { const d = document.querySelector('#p-detail').getBoundingClientRect(), h = document.querySelector('#p-detail h2').getBoundingClientRect(),
      b = document.querySelector('#p-detail-body'), bar = document.querySelector('.st-topbar').getBoundingClientRect().bottom;
      return [d.top >= bar, d.bottom <= innerHeight, h.top >= bar && h.bottom <= innerHeight, b.scrollWidth <= b.clientWidth]; }""")   # noqa: E731
    assert fits() == [True] * 4
    # there is more below, and the page says so, and goes there; the wheel moves the panel and not the page, even past its end
    more.click()
    page.wait_for_function("() => document.querySelector('#p-detail-body').scrollTop > 50")
    page.wait_for_timeout(600)   # it may glide there
    body.evaluate("e => e.scrollTo({ top: 0, behavior: 'instant' })")
    expect(more).to_be_visible()
    body.hover()
    page.mouse.wheel(0, 200)
    page.wait_for_function("() => document.querySelector('#p-detail-body').scrollTop > 100")
    assert page.evaluate("scrollY") == 0
    # the same pass drawn again stays where it was
    at = top()
    page.evaluate("async () => { const m = await import(window.sattrackPasses.cfg.module); m.internals.render(); }")
    assert top() == at > 0
    page.mouse.wheel(0, 5000)
    expect(more).to_be_hidden()
    page.mouse.wheel(0, 500)
    page.wait_for_timeout(300)
    assert page.evaluate("scrollY") == 0
    expect(page.locator("#p-detail [id^=p-globe-side]")).to_be_in_viewport()
    # another pass starts at its top, and the panel stays in view further down the page
    page.locator(".p-pass").nth(2).locator(".p-pass-head").click()
    assert top() == 0
    page.evaluate("scrollTo({ top: 300, behavior: 'instant' })")
    assert fits() == [True] * 4
    # the keyboard scrolls it too
    body.focus()
    page.keyboard.press("End")
    expect(more).to_be_hidden()
    assert top() > 0 and v.errors == []

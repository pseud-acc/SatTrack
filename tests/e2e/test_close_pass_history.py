"""Events > Close passes, past passes in the browser (D-111's page; the owner's picks of 24 Dec 2026: cph3-range=A,
cph1-badge=A; the timeline was taken out the same day, "clunky").

The sample holds five history days (16, 18, 20, 22 and 23 Dec 2026; 23 Dec still open; 16 Dec from before predictions
were kept). Expected figures come from the sample's files, read here with gzip + json and worked out in plain Python
(`kind`, `tag`), never from the page. No dead controls: every button in the range row, the calendar, the list's tools and
the "load more" footer changes what the page shows, as checked here. Next 24 hours stays the page it was. Text never
overflows at one width in each class of the page's layout and at 320 px, with the longest name in the data.
"""
import gzip
import json
import re

import pytest
from playwright.sync_api import expect

from _support import APP_DATA_DIR

TIMEOUT = 20_000
HISTORY = APP_DATA_DIR / "close_passes" / "history"
# Sizes (D-145, 31 Dec 2026; UX rule L1 as the owner changed it that day: one size each side of every point where the
# page's layout changes, plus 320 px, in place of the fixed list of eight). The page's container is the window less 64 px
# and changes at 520, 600, 700, 860, 900, 980 and 1160 px; the window's own change points are 760, 768, 900, 1000, 1024,
# 1100, 1200 and 1400 px. So 1680 and 1440 are laid out alike (the page stops at 1440 px), as are 1366 and 1280, and 390
# and 360: the narrower of each stays, where the longest name has the least room. 1024, 768 stay; 320 is new.
WIDTHS = [1440, 1280, 1024, 768, 360, 320]


def index():
    return json.loads(gzip.decompress((APP_DATA_DIR / "close_pass_history_index.json.gz").read_bytes()))["records"]


def day(d):
    return json.loads(gzip.decompress((HISTORY / f"{d}.json.gz").read_bytes()))


def kind(ev, predicted_h):
    p, r = ev["predicted"], ev["rescreened"]
    if p is None:
        return "found" if predicted_h > 0 else "nopred"
    if ev["rescreen_state"] == "due":
        return "due"
    if r is None or ev["rescreen_state"] != "rescreened" or r["outcome"] == "not_rescreened":
        return "notrs"
    return {"within_threshold": "held", "farther": "farther"}.get(r["outcome"], "gone")


def tag(k):
    return "Predicted" if k in ("due", "notrs") else "Re-screened"


def events(days):
    out = []
    for d in days:
        doc = day(d)
        out += [(ev, kind(ev, doc["coverage"]["predicted_h"])) for ev in doc["records"]]
    return out


def split(evs):
    """The summary's split: by each row's status tag, so the two parts add up to the count."""
    rs = sum(1 for _, k in evs if tag(k) == "Re-screened")
    return f"{rs} re-screened, {len(evs) - rs} predicted"


def globe_ready(page):
    page.locator('.x-cp-view [data-view="g"]').click()
    page.wait_for_function("() => window.sattrackClosePasses.globeReady || window.sattrackClosePasses.globeError", timeout=60_000)
    assert page.evaluate("window.sattrackClosePasses.globeError") is None


def dots_drawn(page):
    """How many dots the globe has drawn (the Cesium collection's own length)."""
    return page.evaluate("window.sattrackClosePasses.dotsLayer ? window.sattrackClosePasses.dotsLayer.length : 0")


DAYS = [r["day"] for r in index()]
LAST = DAYS[-1]


def open_page(page, base_url, query=""):
    page.goto(base_url + "/events/close-passes" + query, wait_until="domcontentloaded")
    page.wait_for_function("() => window.sattrackClosePasses && window.sattrackClosePasses.ready", timeout=TIMEOUT)


def settled(page):
    page.wait_for_function("() => !window.sattrackClosePasses.loading", timeout=TIMEOUT)
    return page.evaluate("window.sattrackClosePasses.history()")


def show_all_rows(page):
    """Press every section's "Show more" until each lists all its rows."""
    for _ in range(20):
        more = page.locator(".x-cp-tmore")
        if not more.count():
            return
        more.first.click()
        settled(page)


def test_a_range_of_one_status_still_has_the_status_column(page, base_url):
    """16 Dec is from before predictions were kept: every pass is re-screened, and each row says so in its Status column."""
    first = DAYS[0]
    assert {tag(k) for _, k in events([first])} == {"Re-screened"}
    open_page(page, base_url, f"?days={first}..{first}")
    settled(page)
    show_all_rows(page)
    cells = page.locator(".x-cp-row td.x-cp-c-st")
    assert cells.count() == len(events([first])) and set(cells.all_inner_texts()) == {"Re-screened"}
    assert page.errors == []


def test_the_range_row_opens_on_next_24_hours_and_leaves_that_page_as_it_was(page, base_url):
    open_page(page, base_url)
    pres = page.locator(".x-cp-pres button")
    last_rs = [r["day"] for r in index() if r["rescreened"] > 0][-1]
    expect(pres).to_have_text(["Next 24 hours", f"Last day ({int(last_rs[8:])} Dec)", "Last 7 days", "Last 30 days", re.compile("Choose dates")])
    expect(page.locator('[data-preset="next"]')).to_have_attribute("aria-pressed", "true")
    assert page.evaluate("window.sattrackClosePasses.history().past") is False
    # the forward screen: every row Predicted, in the Status column too (owner, 24 Dec 2026: "for all instances")
    rows = page.locator(".x-cp-row")
    expect(rows.first).to_be_visible()
    assert set(page.locator(".x-cp-row td.x-cp-c-st").all_inner_texts()) == {"Predicted"}
    assert page.locator(".x-cp-row td.x-cp-c-st").count() == rows.count()
    expect(page.locator(".x-cp-stnote")).to_have_count(0)
    n = page.evaluate("window.sattrackClosePasses.passes")
    assert n == json.loads(gzip.decompress((APP_DATA_DIR / "close_passes.json.gz").read_bytes()))["count"]
    # out to a past range and back: the same page again
    page.click('[data-preset="1"]'); settled(page)
    page.click('[data-preset="next"]')
    assert page.evaluate("window.sattrackClosePasses.passes") == n and "days=" not in page.url
    assert page.errors == []


def test_last_day_lists_every_pass_with_its_tag_and_amber_when_farther(page, base_url):
    open_page(page, base_url)
    page.click('[data-preset="1"]')
    h = settled(page)
    assert h["days"] == [LAST] and h["loaded"] == [LAST] and h["pageGlobe"] is False
    show_all_rows(page)
    evs = events([LAST])
    want = sorted(tag(k) for _, k in evs)
    assert len(set(want)) == 2                                     # the sample's 23 Dec mixes both
    # the status is the whole row's (owner, 24 Dec 2026): its own Status column, never beside the time
    tags = page.locator(".x-cp-row td.x-cp-c-st .x-cp-tag").all_inner_texts()
    assert sorted(tags) == want
    expect(page.locator(".x-cp-row .x-cp-c-when .x-cp-tag")).to_have_count(0)
    expect(page.locator(".x-cp-tbl").first.locator("th.x-cp-c-st")).to_have_text("Status")
    far = sum(1 for _, k in evs if k in ("farther", "gone"))
    expect(page.locator(".x-cp-row .x-cp-c-miss.x-cp-far")).to_have_count(far)
    assert "days=" + LAST + ".." + LAST in page.url
    lab = page.locator(".x-cp-rlab").inner_text()
    assert f"{len(evs)} close passes" in lab and "still being re-screened" in lab   # 23 Dec is open
    assert f"{len(evs)} close passes: {split(evs)}." in lab
    # up to 3 days every pass is a crossing: the band's count covers the globe, with the usual hint and no second count
    expect(page.locator(".x-cp-bglobe")).to_have_count(0)
    page.wait_for_function(f"() => window.sattrackClosePasses.height && window.sattrackClosePasses.height.crossings === {len(evs)}", timeout=TIMEOUT)
    expect(page.locator(".x-ptitle")).to_have_text(re.compile(rf"^{len(evs)} close passes on "))
    assert page.errors == []


def _filter_check(page, days, total):
    """Debris x debris only: the summary, the band and the drawer's count all give the matching passes of `days`, worked
    out here from the sample's files; Clear filter puts them back."""
    lab = page.locator(".x-cp-rlab")
    want = [(ev, k) for ev, k in events(days) if ev["group"] == "deb_deb"]
    page.evaluate("window.sattrackClosePasses.setPair('deb-deb')")
    settled(page)
    expect(lab).to_contain_text(f"{len(want)} of {total} close passes match your filter ({split(want)}).")
    expect(page.locator(".x-cp-total")).to_have_text(str(len(want)))
    # the globe follows the filter with the summary: a dot for every matching pass, and its line says how many
    page.wait_for_function(f"() => window.sattrackClosePasses.dotsLayer && window.sattrackClosePasses.dotsLayer.length === {len(want)}", timeout=TIMEOUT)
    listed = len(page.evaluate("window.sattrackClosePasses.history()")["listed"])
    if listed < len(want):
        expect(page.locator(".x-cp-bglobe")).to_have_text(f"In the picture: all {len(want)}, the {listed} listed below as crossings (tap one) and the rest as dots.")
    else:
        expect(page.locator(".x-cp-bglobe")).to_have_count(0)
    expect(page.locator('.x-cp-pair[data-g="deb-deb"] .x-cp-pn')).to_have_text(str(len(want)))
    page.locator(".x-cp-morebtn").click()
    expect(page.locator('fieldset[data-g="unc"] input[data-k="uany"] ~ .x-cp-fct')).to_have_text(str(len(want)))
    page.locator(".x-cp-morebtn").click()
    page.wait_for_function(f"() => window.sattrackClosePasses.history().dots === {len(want)}", timeout=TIMEOUT)
    show_all_rows(page)
    h = page.evaluate("window.sattrackClosePasses.history()")
    assert h["onGlobe"] == len(h["listed"]) == len(want)            # the globe shows the rows listed, no more
    lab.locator(".x-cp-rclear").click()
    settled(page)
    expect(lab).to_contain_text(f"{total} close passes: {split(events(days))}.")
    expect(page.locator(".x-cp-total")).to_have_text(str(total))
    page.wait_for_function(f"() => window.sattrackClosePasses.dotsLayer.length === {total}", timeout=TIMEOUT)


def test_a_week_loads_every_pass_and_every_count_agrees_with_the_filter(page, base_url):
    """Owner, 24 Dec 2026: the counts under the range must follow the Filter. Up to a week, every pass is loaded."""
    open_page(page, base_url)
    page.click('[data-preset="7"]')
    h = settled(page)
    days = [d for d in DAYS if d >= "2026-12-17"]
    assert h["server"] is False and sorted(h["loaded"]) == days
    total = len(events(days))
    expect(page.locator(".x-cp-rlab")).to_contain_text(f"{total} close passes: {split(events(days))}.")
    globe_ready(page)
    assert h["pageGlobe"] is True and dots_drawn(page) == total     # four days: every pass a dot, the listed ones crossings
    _filter_check(page, days, total)
    assert page.errors == []


def test_a_month_is_counted_by_the_app_and_every_count_agrees_with_the_filter(page, base_url):
    """Over a week the phone holds no more than the rows listed: the app counts the range (query.json), and the summary,
    the drawer, the band, the sections and the globe still describe the same passes."""
    open_page(page, base_url)
    with page.expect_response(re.compile(r"/data/close_passes/history/query\.json\?")) as q:
        page.click('[data-preset="30"]')
    assert q.value.ok
    h = settled(page)
    total = sum(r["events"] for r in index())
    assert total == len(events(DAYS))
    assert h["server"] is True and h["loaded"] == [] and h["pageGlobe"] is True
    lab = page.locator(".x-cp-rlab")
    expect(lab).to_contain_text(f"{total} close passes: {split(events(DAYS))}.")
    # the globe draws every pass of the range, not only the rows listed: one dot each, and says so with the same count
    globe_ready(page)
    page.wait_for_function(f"() => window.sattrackClosePasses.dotsLayer && window.sattrackClosePasses.dotsLayer.length === {total}", timeout=TIMEOUT)
    listed = len(page.evaluate("window.sattrackClosePasses.history()")["listed"])
    expect(page.locator(".x-cp-bglobe")).to_have_text(f"In the picture: all {total}, the {listed} listed below as crossings (tap one) and the rest as dots.")
    expect(lab).to_contain_text("No predictions were kept before 18 Dec")
    expect(lab.locator(".x-cp-rclear")).to_have_count(0)
    assert len(h["listed"]) <= 3 * 8 < total                       # only the first rows of each section are in hand
    by_group = {g: sum(1 for ev, _ in events(DAYS) if ev["group"] == g) for g in ("sat_sat", "sat_deb", "deb_deb")}
    for g, n in by_group.items():
        expect(page.locator(f'.x-cp-tsec[data-g="{g.replace("_", "-")}"] .x-cp-tct')).to_have_text(str(n))
    _filter_check(page, DAYS, total)
    assert "backfill" not in page.locator("body").inner_text().lower()
    assert page.errors == []


def test_newest_first_closest_first_and_search(page, base_url):
    open_page(page, base_url, f"?days={DAYS[0]}..{LAST}")
    h = settled(page)
    assert h["past"] and h["days"] == DAYS[::-1]
    expect(page.locator(".x-cp-order")).to_have_value("t|-1")   # newest first by default
    first = page.locator('.x-cp-tsec[data-g="sat-sat"] .x-cp-row .x-cp-c-when').first.inner_text()
    evs = [(ev, k) for ev, k in events(DAYS) if ev["group"] == "sat_sat"]
    newest = max(evs, key=lambda e: (e[0]["rescreened"] if e[1] in ("held", "farther", "found", "nopred") else e[0]["predicted"])["closest_utc"])
    t = (newest[0]["rescreened"] if newest[1] in ("held", "farther", "found", "nopred") else newest[0]["predicted"])["closest_utc"]
    assert first.startswith(f"{int(t[8:10])} Dec 2026, {t[11:19]} UTC")
    page.locator(".x-cp-order").select_option("miss|1")
    settled(page)
    best = lambda e: float("inf") if e[1] == "gone" else (e[0]["rescreened"] if e[1] in ("held", "farther", "found", "nopred") else e[0]["predicted"])["miss_km"]
    m = min(best(e) for e in evs)
    km = f"{round(m * 100) * 10} m" if m < 1 else f"{m:.1f} km"
    expect(page.locator('.x-cp-tsec[data-g="sat-sat"] .x-cp-row .x-cp-c-miss').first).to_have_text(km)
    # search by name: only passes involving that object stay
    page.fill(".x-cp-q", "MANGOSHRIKHAND")
    page.wait_for_function("() => document.querySelectorAll('.x-cp-row').length > 0 && [...document.querySelectorAll('.x-cp-row')].every(r => r.innerText.includes('MANGOSHRIKHAND'))", timeout=TIMEOUT)
    want = sum(1 for ev, _ in events(DAYS) if "MANGOSHRIKHAND" in (ev["a"]["object_name"] + ev["b"]["object_name"]))
    expect(page.locator(".x-cp-row")).to_have_count(want)
    page.fill(".x-cp-q", "no such satellite")
    expect(page.locator(".x-cp-row")).to_have_count(0)
    assert page.errors == []


CASES = {"farther": "no longer within 1 km", "gone": "so no longer a close pass", "notrs": "Not re-screened:",
         "due": "Re-screen due after", "found": "Found on re-screen; not in the predictions",
         "nopred": "No predictions were kept before 18 Dec 2026", "held": "worked out again about a day later"}


def test_each_case_is_told_in_its_card(page, base_url, subtests):
    """One load with every row listed, then one row of each of the seven cases pressed in turn, each reported on its own
    (31 Dec 2026: seven loads of the same page before, one row pressed in each)."""
    open_page(page, base_url, f"?days={DAYS[0]}..{LAST}")
    settled(page)
    show_all_rows(page)
    card = page.locator(".x-cp-card")
    for want, expected in CASES.items():
        with subtests.test(case=want):
            i = page.evaluate("(k) => window.sattrackClosePasses.history().listed.find(x => x.k === k).i", want)
            row = page.locator(f'.x-cp-row[data-i="{i}"]')
            row.click()
            expect(card).to_be_visible()
            expect(row).to_have_attribute("aria-current", "true")          # the card is this row's, not the last case's
            page.wait_for_function("(i) => window.sattrackClosePasses.selected === i", arg=i, timeout=TIMEOUT)
            expect(page.locator(".x-cp-hist")).to_contain_text(expected)
            text = page.locator(".x-cp-hist").inner_text()
            assert expected in text, f"{want}: the card says {text!r}"
            assert ("Predicted " in text) == (want not in ("found", "nopred")), f"{want}: the prediction, when there is one: {text!r}"
            expect(card.locator(".x-cp-tag")).to_have_text(tag(want))
            if want in ("held", "farther", "found", "nopred"):
                unc = card.locator(".x-cp-unc").inner_text()
                assert "measured for re-screens" in unc or "not measured" in unc, f"{want}: {unc!r}"
    assert page.errors == []


def test_the_calendar_on_a_phone_chooses_a_range_in_two_taps(browser, base_url):
    ctx = browser.new_context(viewport={"width": 360, "height": 780}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    try:
        open_page(pg, base_url)
        pg.locator(".x-cp-calbtn").tap()
        cal = pg.locator("#cp-cal")
        expect(cal).to_be_visible()
        stage, cb = pg.locator(".x-cp-stage").bounding_box(), cal.bounding_box()
        assert cb["y"] + cb["height"] <= stage["y"] + 1                 # under the row, above the globe, never over it
        # with the calendar open, a state the site sweep's plain load does not reach
        assert pg.evaluate("document.documentElement.scrollWidth") <= 361
        rs = {r["day"]: r for r in index()}
        for d, r in rs.items():                                         # each day with data: its count; open days dashed
            b = cal.locator(f'button[data-day="{d}"]')
            expect(b.locator("small")).to_have_text(str(r["events"]))
            assert ("x-cp-open" in (b.get_attribute("class") or "")) == (r["status"] == "open")
            bb = b.bounding_box()
            assert bb["height"] >= 44 and bb["x"] >= 0 and bb["x"] + bb["width"] <= 361
        expect(cal.locator('button[aria-label^="17 Dec 2026"]')).to_be_disabled()   # no data that day
        expect(cal.locator('[aria-label="Month before"]')).to_be_disabled()
        cal.locator(f'button[data-day="{DAYS[1]}"]').tap()
        expect(cal.locator(".x-cp-cn")).to_contain_text("Now tap the last day")
        cal.locator(f'button[data-day="{DAYS[3]}"]').tap()
        expect(cal).to_be_hidden()
        h = settled(pg)
        assert h["days"] == DAYS[1:4][::-1]
        expect(pg.locator(".x-cp-calbtn")).to_have_class(re.compile(r"\bx-cp-on\b"))
        assert f"days={DAYS[1]}..{DAYS[3]}" in pg.url
        assert errors == []
    finally:
        ctx.close()


CHECK = """(w) => {
          const out = [];
          if (document.documentElement.scrollWidth > w + 1) out.push('page ' + document.documentElement.scrollWidth);
          for (const e of document.querySelectorAll('.x-cp-range *, .x-cp-lhead *, .x-cp-pairs *, .x-cp-subs *, .x-cp-side *, .x-cp-fpanel *, .x-cp-fr *, .x-cp-hb *, .x-cp-use *, .x-cp-more2 *, .x-cp-row *, .x-cp-hist *, .x-cp-ctop *, .x-cp-band *')) {
            if (!e.offsetParent || e.closest('svg')) continue;
            const s = getComputedStyle(e);
            if (s.overflowX === 'auto' || s.overflowX === 'scroll') continue;
            if (e.scrollWidth > e.clientWidth + 1 && e.clientWidth > 0 && s.display !== 'inline') out.push(e.className + ': ' + (e.innerText || '').slice(0, 40));
            const r = e.getBoundingClientRect(); if (r.right > w + 1) out.push('off screen ' + e.className);
          }
          return out; }"""


@pytest.mark.parametrize("width", WIDTHS)
def test_no_text_overflows_with_the_longest_name(browser, base_url, width):
    ctx = browser.new_context(viewport={"width": width, "height": 900}, is_mobile=width < 600, has_touch=width < 600)
    pg = ctx.new_page()
    try:
        open_page(pg, base_url, f"?days={DAYS[0]}..{LAST}")
        settled(pg)
        check = lambda: pg.evaluate(CHECK, width)
        expect(pg.locator(".x-cp-row td.x-cp-c-st").first).to_be_visible()   # the Status column is in the check
        expect(pg.locator(".x-cp-bglobe")).to_be_visible()                  # the globe's line is in the check
        pg.locator(".x-cp-morebtn").click()
        assert check() == []
        pg.locator('.x-cp-view [data-view="g"]').click()
        assert check() == []
        pg.fill(".x-cp-q", "MANGOSHRIKHAND")
        pg.wait_for_function("() => document.querySelectorAll('.x-cp-row').length > 0", timeout=TIMEOUT)
        settled(pg)
        pg.locator(".x-cp-row").first.click()
        pg.locator(".x-cp-calbtn").click()
        bad = check()
        assert bad == []
    finally:
        ctx.close()

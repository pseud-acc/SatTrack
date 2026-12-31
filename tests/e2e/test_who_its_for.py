"""E2E: Who it's for (D-144): the guides from the foot of a page, the journalists' questions one at a time, a sentence copied
with its source, and everything readable without scripts."""
import re

import pytest
from playwright.sync_api import expect

TIMEOUT = 20_000


def test_the_foot_of_a_page_leads_to_a_guide(page, base_url):
    page.goto(base_url + "/in-orbit", wait_until="domcontentloaded")
    page.locator("#foot-for").click()
    expect(page.locator("#page-for h1")).to_be_visible(timeout=TIMEOUT)
    page.locator("#for-teachers").click()
    expect(page).to_have_url(re.compile("/for/teachers"), timeout=TIMEOUT)
    expect(page.locator("#guide-title")).to_have_text("Real satellites, live, in a lesson")
    expect(page.locator("#for-teachers")).to_have_attribute("aria-current", "page")
    assert page.evaluate("() => scrollY") == 0   # both columns are in view on a computer: the page doesn't jump
    page.locator("#for-journalists").click()
    page.locator("#guide-full").click()
    expect(page.locator("#page-journalists")).to_be_visible(timeout=TIMEOUT)
    assert page.errors == []


def test_a_question_shows_its_sentence_and_copies_it_with_its_source(browser, base_url):
    context = browser.new_context(viewport={"width": 1366, "height": 900}, permissions=["clipboard-read", "clipboard-write"])
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(base_url + "/for/journalists", wait_until="load")
        questions = pg.locator("[data-quote]")
        assert questions.count() >= 4
        for q in questions.all():
            q.click()
            key = q.get_attribute("data-quote")
            expect(pg.locator(".gd-quote:visible")).to_have_count(1)
            box = pg.locator(f"#quote-{key}")
            expect(box).to_be_visible()
            box.locator("button").click()
            expect(box.locator(".gd-done")).to_have_text("Copied, with its source.")
            copied = pg.evaluate("() => navigator.clipboard.readText()").replace("\r", "")
            assert copied == box.locator(".gd-says").inner_text() + "\n" + box.locator(".gd-cite").inner_text()
        address = pg.url   # it names the question, so it can be shared
        assert address.endswith("#quote-" + key)
        pg.goto("about:blank")
        pg.goto(address, wait_until="load")
        expect(pg.locator(f"#quote-{key}")).to_be_visible()
        assert errors == []
    finally:
        context.close()


def test_without_scripts_every_sentence_reads(browser, base_url):
    context = browser.new_context(java_script_enabled=False)
    try:
        pg = context.new_page()
        pg.goto(base_url + "/for/journalists", wait_until="load")
        assert pg.locator(".gd-quote:visible").count() == pg.locator("[data-quote]").count() >= 4
        assert pg.locator("main button:visible").count() == 0
    finally:
        context.close()


@pytest.mark.parametrize("width", [320, 360, 390, 768, 1024, 1366, 1920])
def test_nothing_runs_off_the_side(browser, base_url, width):
    context = browser.new_context(viewport={"width": width, "height": 800}, has_touch=width < 768, is_mobile=width < 768)
    try:
        pg = context.new_page()
        for path in ("/for", "/for/journalists", "/for/developers"):
            pg.goto(base_url + path, wait_until="load")
            assert pg.evaluate("() => document.documentElement.scrollWidth <= innerWidth"), path
            out = pg.evaluate("() => [...document.querySelectorAll('main :is(h1, h2, h3, p, a, small, button)')].filter(e => e.offsetWidth > 1 && e.getBoundingClientRect().right > innerWidth + 1).map(e => e.textContent.slice(0, 40))")
            assert out == [], (path, out)
    finally:
        context.close()

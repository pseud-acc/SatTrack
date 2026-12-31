"""Explore's picture-and-facts cards fit at every width (owner, 22 Dec 2026: on a phone the Satellite systems cards cut
"6 geosynchronous" to "6 geosynchronou"; text never overflows, and overflow is a layout fault, not a font size).

The cards (.x-ccard) are on two pages: Satellite systems (picture and a facts table: For, Owner, Orbit, Launched,
Includes) and Constellations (a lead card, then the smaller cards). At eight widths, first with the sample's own text and
then with a worst case written into the cards (the longest real single word, "Telecommunications", in an owner and an
operator, and a "1,234 geosynchronous" orbit tag), no text in a card may reach past the card's inner edge or be wider
than its box, nothing is ellipsised, no word is split over two lines (at a space or at a hyphen), and the page never
scrolls sideways. The measurements are the browser's own boxes, read here, not the app's layout rules."""
import pytest
from playwright.sync_api import expect

WIDTHS = [1440, 1280, 1024, 768, 412, 390, 360, 320]
PAGES = ["/in-orbit/systems", "/in-orbit/constellations"]
TIMEOUT = 20_000

# Every way a card's text can fail to fit, as [card name, fault, text, size of the fault in px].
FAULTS = r"""
() => {
  const faults = [];
  const cards = [...document.querySelectorAll('.x-frame .x-ccard')];
  for (const card of cards) {
    const box = card.getBoundingClientRect();
    const left = box.left + card.clientLeft, right = left + card.clientWidth;
    const name = (card.querySelector('.x-cc-name') || card).textContent.trim();
    const walk = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
    for (let node = walk.nextNode(); node; node = walk.nextNode()) {
      const text = node.textContent;
      if (!text.trim() || node.parentElement.closest('svg')) continue;
      const host = node.parentElement;
      const all = document.createRange();
      all.selectNodeContents(node);
      for (const r of all.getClientRects()) {
        if (r.width && (r.right > right + 0.5 || r.left < left - 0.5)) {
          faults.push([name, 'past the card edge', text.trim(), Math.round(Math.max(r.right - right, left - r.left))]);
        }
      }
      let block = host;
      while (block !== card && getComputedStyle(block).display.startsWith('inline')) block = block.parentElement;
      if (block.scrollWidth > block.clientWidth + 1) {
        faults.push([name, 'wider than its box', text.trim(), block.scrollWidth - block.clientWidth]);
      }
      for (let el = host; el !== card.parentElement; el = el.parentElement) {
        if (getComputedStyle(el).textOverflow === 'ellipsis' && el.scrollWidth > el.clientWidth) {
          faults.push([name, 'ellipsised', text.trim(), el.scrollWidth - el.clientWidth]);
        }
      }
      for (const m of text.matchAll(/\S+/g)) {
        const word = document.createRange();
        word.setStart(node, m.index);
        word.setEnd(node, m.index + m[0].length);
        const lines = new Set([...word.getClientRects()].filter(r => r.width).map(r => Math.round(r.top)));
        if (lines.size > 1) faults.push([name, 'word split over lines', m[0], lines.size]);
      }
    }
  }
  const page = document.documentElement;
  if (page.scrollWidth > page.clientWidth) faults.push(['page', 'scrolls sideways', '', page.scrollWidth - page.clientWidth]);
  return {cards: cards.length, faults};
}
"""

# The worst case, written into the first card of each kind: returns how many values it replaced.
WORST_CASE = r"""
() => {
  let done = 0;
  const owner = [...document.querySelectorAll('.x-scard .x-srow')].find(r => r.querySelector('dt').textContent === 'Owner');
  if (owner) { owner.querySelector('dd').textContent = 'European Telecommunications Satellite Organization (Eutelsat) and 1 more'; done++; }
  const tag = document.querySelector('.x-scard .x-otag');
  if (tag) { tag.textContent = '1,234 geosynchronous'; done++; }
  const name = document.querySelector('.x-scard .x-cc-name');
  if (name) { name.textContent = 'International Telecommunications Search and Rescue'; done++; }
  const operator = document.querySelector('.x-ccards .x-ccard:not(.x-scard) .x-cfacts span:last-child');
  if (operator) { operator.textContent = 'European Telecommunications Satellite Organization'; done++; }
  return done;
}
"""


def faults_at_each_width(pg):
    found = {}
    for width in WIDTHS:
        pg.set_viewport_size({"width": width, "height": 900})
        result = pg.evaluate(FAULTS)
        assert result["cards"] > 0, width
        if result["faults"]:
            found[width] = result["faults"][:5]
    return found


@pytest.mark.parametrize("path", PAGES)
def test_card_text_fits_at_every_width(page, base_url, path):
    page.set_viewport_size({"width": WIDTHS[0], "height": 900})
    page.goto(base_url + path, wait_until="domcontentloaded")
    expect(page.locator(".x-frame .x-ccard").first).to_be_visible(timeout=TIMEOUT)
    assert faults_at_each_width(page) == {}, "the sample's own text"
    assert page.evaluate(WORST_CASE) == (3 if path.endswith("systems") else 1)
    assert faults_at_each_width(page) == {}, "the worst case"
    assert page.errors == []


def test_system_cards_put_the_picture_above_the_facts_only_when_narrow(page, base_url):
    """Side by side while the worst case fits (a frame of 386px and up, measured), a band across the top below that:
    the band is no taller than the picture needs, and the facts then take the card's full width."""
    page.goto(base_url + "/in-orbit/systems", wait_until="domcontentloaded")
    card = page.locator(".x-frame .x-scard").first
    expect(card).to_be_visible(timeout=TIMEOUT)

    def layout():
        return card.evaluate("""c => { const a = c.querySelector('.x-cc-art').getBoundingClientRect(),
            b = c.querySelector('.x-cc-body').getBoundingClientRect(), k = c.getBoundingClientRect();
            return {beside: b.left >= a.right - 1, artHeight: a.height, bodyWidth: b.width, cardWidth: k.width}; }""")
    for width in (1440, 1024, 768):
        page.set_viewport_size({"width": width, "height": 900})
        assert not layout()["beside"], width   # the wide layout: picture on top, as before
    for width in (412, 390):
        page.set_viewport_size({"width": width, "height": 900})
        assert layout()["beside"], width
    for width in (360, 320):
        page.set_viewport_size({"width": width, "height": 900})
        shown = layout()
        assert not shown["beside"] and 100 <= shown["artHeight"] <= 130, (width, shown)
        assert shown["bodyWidth"] >= shown["cardWidth"] - 2, (width, shown)

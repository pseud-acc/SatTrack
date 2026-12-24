/* The tracker's tool rail and drawer (look refresh, 11 Dec 2026). The rail's buttons are the filter panel's own tab
   buttons (Filter, Colour, Find: app/layouts/components/filter_sidebar.py), so the pane shown is still set by the
   panel's callback. This file only opens and closes the drawer the panes sit in:
   - a rail button opens the drawer on its pane; pressing the open pane's button again closes it;
   - Close and Esc close it; one drawer at a time;
   - the drawer and the record card are never open together (the card goes to its pill; a new selection closes the
     drawer), so the panels never cover more than the owner's 1/5 of the view;
     on screens 1270 px wide or more both may be open, at opposite edges (owner, 12 Dec 2026);
   - on phones the drawer is a bottom sheet: it opens small, and More / Less or a drag on its top makes it taller,
     shorter or closes it.
   State is three things on <body>: the class st-drawer-open, data-drawer (the pane) and the class st-drawer-tall.
   Loaded on every page (Dash serves assets/ everywhere); it does nothing without the rail. */
(function () {
  "use strict";
  var body = document.body;
  var TABS = ["filter", "colour", "find"];

  function isOpen() { return body.classList.contains("st-drawer-open"); }

  var WIDE = window.matchMedia ? window.matchMedia("(min-width: 1270px)") : null;
  // true where the drawer and the card may be open together
  function both() { return !!(WIDE && WIDE.matches); }
  function foldCard() {   // the record card goes to its pill; the satellite stays selected
    var card = document.getElementById("sattrack-select"), min = document.getElementById("sattrack-select-minimise");
    if (card && !card.hidden && min) min.click();
  }

  function setOpen(open, tab) {
    body.classList.toggle("st-drawer-open", open);
    if (!open) body.classList.remove("st-drawer-tall");
    if (open) body.dataset.drawer = tab; else delete body.dataset.drawer;
    TABS.forEach(function (key) {
      var b = document.getElementById("panel-tab-" + key);
      if (b) b.setAttribute("aria-expanded", String(open && key === tab));
      var d = document.getElementById("drawer-tab-" + key);
      if (d) d.setAttribute("aria-pressed", String(open && key === tab));
    });
    var show = document.getElementById("sattrack-show-btn");
    if (show) show.setAttribute("aria-expanded", String(open));
    if (open) {   // the record card gives way (it stays where there is room for both)
      if (!both()) foldCard();
      var drawer = document.getElementById("tool-drawer");
      if (drawer) drawer.scrollTop = 0;
      requestAnimationFrame(sheetNeed);
    }
    window.sattrackRail.open = open ? tab : null;
  }

  // Phones: the sheet is sized from the screen the visitor can actually see (owner, 13 Dec 2026: the Filter sheet
  // opened cut off). window.visualViewport gives the visible height, without Android Chrome's hidden URL bar or an
  // open keyboard; it goes on <html> as --st-vvh, with --st-vv-bottom for the part of the page under the keyboard.
  // --st-sheet-need is how tall the sheet must be to show its pane's first group whole (Filter: Type). Values are
  // in the page's own CSS pixels (divided by the page's zoom, so a zoomed page is not counted twice).
  function zoomOf() { var z = parseFloat(getComputedStyle(document.documentElement).zoom); return z > 0 ? z : 1; }
  function viewport() {
    var vv = window.visualViewport, z = zoomOf(), root = document.documentElement.style;
    var h = vv ? vv.height : window.innerHeight;
    var under = vv ? Math.max(0, window.innerHeight - vv.height - vv.offsetTop) : 0;
    root.setProperty("--st-vvh", (h / z).toFixed(1) + "px");
    root.setProperty("--st-vv-bottom", (under / z).toFixed(1) + "px");
  }
  function sheetNeed() {
    var drawer = document.getElementById("tool-drawer"), tab = body.dataset.drawer;
    if (!drawer || !tab || !drawer.offsetParent) return;
    // the first thing to show whole: Filter's Type group, Colour's first choice, Find's search box
    var first = document.getElementById({ filter: "type-filter", colour: "colour-by-status", find: "sat-search" }[tab]);
    if (!first) return;
    var y = topIn(first, drawer);
    if (y === null) return;
    drawer.style.setProperty("--st-sheet-need", Math.ceil(y + first.offsetHeight + 12) + "px");
  }
  viewport();
  if (window.visualViewport) {
    window.visualViewport.addEventListener("resize", viewport);
    window.visualViewport.addEventListener("scroll", viewport);
  }
  window.addEventListener("resize", function () { viewport(); requestAnimationFrame(sheetNeed); });

  window.sattrackRail = { open: null, close: function () { setOpen(false); } };

  document.addEventListener("click", function (e) {
    var t = e.target;
    if (!t || !t.closest) return;
    var tab = t.closest(".st-rail .st-tab");
    if (tab) {
      var key = tab.id.replace("panel-tab-", "");
      if (isOpen() && body.dataset.drawer === key) setOpen(false); else setOpen(true, key);
      return;
    }
    if (t.closest("#sheet-done")) { setOpen(false); return; }
    // the drawer's own tabs (tracker pick B, D-121): the rail's tab for that pane, unless it is the one open
    var pane = t.closest(".st-drawer-tab");
    if (pane) {
      var key2 = pane.getAttribute("data-pane"), railTab = document.getElementById("panel-tab-" + key2);
      if (railTab && body.dataset.drawer !== key2) railTab.click();
      return;
    }
    if (t.closest("#drawer-size")) body.classList.toggle("st-drawer-tall");
  }, true);

  // Esc closes the open drawer first (in full screen too, where Esc otherwise leaves full screen)
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape" || !isOpen()) return;
    e.stopPropagation();
    setOpen(false);
  }, true);

  // A satellite's card opening closes the drawer; leaving the tracker page clears the state
  new MutationObserver(function (changes) {
    if (!isOpen()) return;
    for (var i = 0; !both() && i < changes.length; i++) {
      var el = changes[i].target;
      if (changes[i].type === "attributes" && el.id === "sattrack-select" && !el.hidden) { setOpen(false); return; }
    }
    if (!document.getElementById("tool-rail")) setOpen(false);
  }).observe(body, { subtree: true, childList: true, attributes: true, attributeFilter: ["hidden"] });

  // A window made narrower than 1270 px with both open: the card gives way, as it would have when the drawer opened
  if (WIDE) {
    var narrowed = function () { if (!WIDE.matches && isOpen()) foldCard(); };
    if (WIDE.addEventListener) WIDE.addEventListener("change", narrowed); else if (WIDE.addListener) WIDE.addListener(narrowed);
  }

  // Phones: typing in the search box needs room for the list, so the sheet grows
  document.addEventListener("focusin", function (e) {
    if (isOpen() && e.target && e.target.closest && e.target.closest("#tool-drawer .st-search-input")) body.classList.add("st-drawer-tall");
  });

  // Phones: drag the sheet's top up for the taller sheet, down for the small one, down again to close
  var drag = null;
  document.addEventListener("pointerdown", function (e) {
    var head = e.target && e.target.closest && e.target.closest("#drawer-head");
    if (!head || e.target.closest("button")) return;
    drag = { y: e.clientY, id: e.pointerId };
  });
  document.addEventListener("pointerup", function (e) {
    if (!drag || e.pointerId !== drag.id) return;
    var dy = e.clientY - drag.y;
    drag = null;
    if (dy < -30) body.classList.add("st-drawer-tall");
    else if (dy > 30) { if (body.classList.contains("st-drawer-tall")) body.classList.remove("st-drawer-tall"); else setOpen(false); }
  });
  document.addEventListener("pointercancel", function () { drag = null; });

  // The floating panels stack from the view strip's real bottom edge, not a guessed top (owner, 13 Dec 2026: on an
  // Android phone the rail and Sources sat on the strip's edge once its tools grew to 40 px; text size can grow it
  // too). Two variables on the tracker row, in its own CSS pixels (offsets, so a zoomed page is not counted twice):
  // --st-strip-b, the strip's bottom edge, and --st-rail-b, the rail's (04_shell.css, viewer.css place by them).
  function topIn(e, row) { var y = 0; while (e && e !== row) { y += e.offsetTop; e = e.offsetParent; } return e === row ? y : null; }
  function stack() {
    var row = document.getElementById("tracker-row"), strip = document.getElementById("sat-viz-tabs");
    var rail = document.getElementById("tool-rail");
    if (!row || !strip || !strip.offsetParent) return;
    var top = topIn(strip, row);
    if (top === null) return;
    var b = top + strip.offsetHeight;
    row.style.setProperty("--st-strip-b", b + "px");
    if (rail && rail.offsetParent) {
      var rt = topIn(rail, row);
      if (rt !== null) row.style.setProperty("--st-rail-b", (rt + rail.offsetHeight) + "px");
    }
  }
  // The view strip's tabs keep their names where they fit; where they don't (about 360 px, with the tools), they are
  // icons only, each name kept as the link's text for screen readers and as its tooltip (owner, 13 Dec 2026).
  // Measured, not guessed from the width: the labelled strip is laid out, and if it is wider than it shows, icons.
  function fitStrip() {
    var strip = document.getElementById("sat-viz-tabs");
    if (!strip || !strip.offsetParent) return;
    var links = strip.querySelectorAll(".nav-link.st-tab-ico");
    for (var i = 0; i < links.length; i++) {
      var name = links[i].textContent.trim();
      if (name && links[i].title !== name) links[i].title = name;
    }
    var was = strip.classList.contains("is-icons");
    strip.classList.remove("is-icons");
    var icons = strip.scrollWidth > strip.clientWidth + 1;
    if (icons) strip.classList.add("is-icons");
    if (icons !== was) stack();
  }
  var fitQueued = false;
  function queueFit() {
    if (fitQueued) return;
    fitQueued = true;
    requestAnimationFrame(function () { fitQueued = false; fitStrip(); stack(); });
  }
  var watched = null, ro = window.ResizeObserver ? new ResizeObserver(stack) : null;
  function watch() {
    var strip = document.getElementById("sat-viz-tabs"), rail = document.getElementById("tool-rail");
    if (ro && strip && strip !== watched) { ro.disconnect(); ro.observe(strip); if (rail) ro.observe(rail); watched = strip; }
    queueFit();
  }
  new MutationObserver(watch).observe(body, { subtree: true, childList: true });
  window.addEventListener("resize", queueFit);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(queueFit);
  watch();

  // The Show chip says when filters are changed, as the rail's Filter tab did (its badge, set by the panel's callback)
  function badge() {
    var src = document.getElementById("panel-tab-badge"), dst = document.querySelector(".sattrack-show-badge");
    if (!dst) return;
    var on = !!(src && !src.hidden && src.textContent.trim()), text = on ? src.textContent : "";
    // write only what changed: the page-wide observer sees this text change too, so an unconditional write looped
    // forever (the tab froze) whenever a filter was set, e.g. arriving from a fleet's "See these on the globe"
    if (dst.hidden !== !on) dst.hidden = !on;
    if (dst.textContent !== text) dst.textContent = text;
    if (on && dst.title !== "Filters changed") dst.title = "Filters changed";
  }
  var badgeSeen = null, badgeWatch = new MutationObserver(badge);
  new MutationObserver(function () {   // watch only the badge itself, never the whole page's attributes
    var src = document.getElementById("panel-tab-badge");
    if (src && src !== badgeSeen) {
      badgeSeen = src; badgeWatch.disconnect();
      badgeWatch.observe(src, { childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ["hidden"] });
    }
    badge();
  }).observe(body, { subtree: true, childList: true });
})();

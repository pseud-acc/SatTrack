// The home page's loader (front-page refresh, D-103). Dash loads every assets/ script on every page; this one only
// acts when the router has put the home globe (#home-globe with data-config, app/layouts/layout_home.py) in the page.
// It imports static/viewer/home_stories.js, once the router has drawn the page, which draws the live globe inside it. A globe that can't load shows its
// own one-line note; the link around it still opens the tracker.
(function () {
  "use strict";
  var loading = null, mounted = null;

  // A story, section or fleet chosen before the globe's script is in (a slow connection) is kept and shown once it is
  var pressed = null;
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("#home-globe:not(.is-live) :is(.st-gs-pick, .st-gs-tab, .st-gs-choice)");
    if (b) pressed = b.id;
  });

  // The globe's dataset is fetched as soon as its host is in the page, not when the globe starts: the response to the
  // page asked for it already (Link: rel=preload as=fetch, app/core/viewer.py), and this fetch, with the same mode and
  // credentials, takes that response, so it is downloaded once. Its bytes go to the globe's worker.
  var early = null;
  function prefetch(el) {
    var config;
    try { config = JSON.parse(el.getAttribute("data-config")); } catch (e) { return; }
    if (!config || !config.data || (early && early.url === config.data)) return;
    early = { url: config.data, body: fetch(config.data, { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.arrayBuffer() : null; })
      .catch(function () { return null; }) };   // null: the worker fetches it itself
  }

  function start(el) {
    var config;
    try { config = JSON.parse(el.getAttribute("data-config")); } catch (e) { return; }
    if (!config || !config.module) return;
    mounted = el;
    var body = early && early.url === config.data ? early.body : null;
    early = null;   // used once: a later visit to the page fetches again (from the browser's cache)
    loading = loading || import(config.module);
    loading.then(function (mod) {
      if (!document.body.contains(el)) return;
      mod.mount(el, config, body);
      var again = pressed && document.getElementById(pressed);
      pressed = null;
      if (again && el.contains(again)) again.click();
    })
      .catch(function () {
        loading = null;
        var msg = el.querySelector(".st-gs-msg");
        if (msg) msg.hidden = false;
        el.classList.add("is-off");
      });
  }

  // The globe starts once the frame with its host has been painted (D-103 note, 19 Dec 2026). It used to wait for the
  // page's load event and an idle moment (up to 1.5 s more), which showed the globe later. Starting at once, with the
  // files in the browser's cache, put Cesium's start-up in front of the headline's first paint on a return visit
  // (measured ~200 ms later), so it waits two animation frames: the headline, search and "Right now" (drawn with the
  // host) paint first. The globe still fades in only once it is ready; its files were hinted with the page
  // (app/core/viewer.py).
  var waiting = null;
  function afterPaint(fn) { requestAnimationFrame(function () { requestAnimationFrame(fn); }); }
  function scan() {
    var el = document.getElementById("home-globe");
    if (!el) { mounted = null; pressed = null; return; }
    if (el === mounted || el === waiting || !el.hasAttribute("data-config")) return;
    waiting = el;
    prefetch(el);
    afterPaint(function () { waiting = null; if (document.body.contains(el) && el !== mounted) start(el); });
  }
  // The credits' ⓘ (#home-src-info): a click or Enter opens and closes it, a mouse opens it on hover, Esc and a click
  // elsewhere close it. Delegated, so it works however often Dash redraws the page.
  function infoParts(btn) { return [btn, btn && document.getElementById(btn.getAttribute("aria-controls"))]; }
  function setInfo(btn, on) {
    var pop = infoParts(btn)[1];
    if (!pop) return;
    pop.hidden = !on; btn.setAttribute("aria-expanded", String(on));
    if (!on) btn.removeAttribute("data-st-kept");
  }
  document.addEventListener("click", function (e) {
    var btn = e.target.closest && e.target.closest("button.st-info");
    document.querySelectorAll("button.st-info[aria-expanded=true]").forEach(function (b) {
      if (b !== btn && !(e.target.closest && e.target.closest("#" + b.getAttribute("aria-controls")))) setInfo(b, false);
    });
    // a click keeps a hover-opened bubble open; a second click closes it
    if (btn) { var kept = btn.hasAttribute("data-st-kept"); setInfo(btn, !kept); if (!kept) btn.setAttribute("data-st-kept", ""); }
  });
  document.addEventListener("mouseover", function (e) {
    var btn = e.target.closest && e.target.closest("button.st-info");
    if (btn && window.matchMedia("(hover: hover) and (pointer: fine)").matches) setInfo(btn, true);
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    document.querySelectorAll("button.st-info[aria-expanded=true]").forEach(function (b) { setInfo(b, false); b.focus(); });
  });
  new MutationObserver(scan).observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener("DOMContentLoaded", scan);
})();

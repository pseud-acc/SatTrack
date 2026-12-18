// The home page's loader (front-page refresh, D-103). Dash loads every assets/ script on every page; this one only
// acts when the router has put the home globe (#home-globe with data-config, app/layouts/layout_home.py) in the page.
// It imports static/viewer/home_globe.js, after the rest of the page, which draws the live globe inside it. A globe that can't load shows its
// own one-line note; the link around it still opens the tracker.
(function () {
  "use strict";
  var loading = null, mounted = null;

  function start(el) {
    var config;
    try { config = JSON.parse(el.getAttribute("data-config")); } catch (e) { return; }
    if (!config || !config.module) return;
    mounted = el;
    loading = loading || import(config.module);
    loading.then(function (mod) { if (document.body.contains(el)) mod.mount(el, config); })
      .catch(function () {
        loading = null;
        var msg = el.querySelector(".st-fp-globe-msg");
        if (msg) msg.hidden = false;
        el.classList.add("is-off");
      });
  }

  // The globe loads last (owner, 17 Dec 2026): the headline, search and "Right now" show first; the globe starts once
  // the page has loaded and the browser is idle (at most 1.5 s later), then fades in when it is ready.
  function whenIdle(fn) {
    var go = function () { if (window.requestIdleCallback) window.requestIdleCallback(fn, { timeout: 1500 }); else setTimeout(fn, 200); };
    if (document.readyState === "complete") go(); else window.addEventListener("load", go, { once: true });
  }
  var waiting = null;
  function scan() {
    var el = document.getElementById("home-globe");
    if (!el) { mounted = null; return; }
    if (el === mounted || el === waiting || !el.hasAttribute("data-config")) return;
    waiting = el;
    whenIdle(function () { waiting = null; if (document.body.contains(el) && el !== mounted) start(el); });
  }
  new MutationObserver(scan).observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener("DOMContentLoaded", scan);
})();

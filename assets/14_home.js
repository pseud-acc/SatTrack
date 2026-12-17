// The home page's loader (front-page refresh, D-103). Dash loads every assets/ script on every page; this one only
// acts when the router has put the home globe (#home-globe with data-config, app/layouts/layout_home.py) in the page.
// It imports static/viewer/home_globe.js, which draws the live globe inside it. A globe that can't load shows its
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

  function scan() {
    var el = document.getElementById("home-globe");
    if (el && el !== mounted && el.hasAttribute("data-config")) start(el);
    if (!el) mounted = null;
  }
  new MutationObserver(scan).observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener("DOMContentLoaded", scan);
})();

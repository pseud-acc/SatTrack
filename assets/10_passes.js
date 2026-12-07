// The Passes page's loader (roadmap 7.1, D-081). Dash loads every assets/ script on every page; this one only acts
// when the router has put #page-passes (app/layouts/layout_passes.py) in the page. It then adds the page's stylesheet
// and imports static/passes/passes.js, which builds the pass predictor inside the element. Nothing here reads or
// sends the visitor's place; the addresses in data-config are the app's own.
(function () {
  "use strict";
  var loading = null, mounted = null;

  function start(el) {
    var config;
    try { config = JSON.parse(el.getAttribute("data-config")); } catch (e) { return; }
    if (!config || !config.module) return;
    mounted = el;
    if (!document.getElementById("sattrack-passes-css")) {
      var link = document.createElement("link");
      link.rel = "stylesheet"; link.id = "sattrack-passes-css"; link.href = config.css;
      document.head.appendChild(link);
    }
    loading = loading || import(config.module);
    loading.then(function (mod) { if (document.body.contains(el)) mod.mount(el, config); })
      .catch(function () {
        loading = null;
        el.textContent = "The pass predictor couldn't load. Check your connection and reload the page.";
      });
  }

  function scan() {
    var el = document.getElementById("page-passes");
    if (el && el !== mounted && el.hasAttribute("data-config")) start(el);
    if (!el) mounted = null;
  }
  new MutationObserver(scan).observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener("DOMContentLoaded", scan);
})();

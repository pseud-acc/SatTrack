// The Upcoming launches page's loader (D-130, D-135). Dash loads every assets/ script on every page; this one only acts when the
// router has put the page's globes (#launches-page with data-config, app/layouts/layout_launches.py) in it.
(function () {
  "use strict";
  var mounted = null, pressed = null;
  // Something pressed before the script is in (a slow connection) is kept and pressed again once it is
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("#launches-page:not(.is-live) :is(button, summary)");
    if (b && b.id && b.id !== "launches-src-info") { e.preventDefault(); pressed = b.id; }
  });
  function scan() {
    var el = document.getElementById("launches-page"), config;
    if (!el) { mounted = null; pressed = null; return; }
    if (el === mounted || !el.hasAttribute("data-config")) return;
    mounted = el;
    try { config = JSON.parse(el.getAttribute("data-config")); } catch (e) { return; }
    requestAnimationFrame(function () { requestAnimationFrame(function () {   // the words paint first
      import(config.module).then(function (mod) {
        if (!document.body.contains(el)) return;
        mod.mount(el, config);
        var again = pressed && document.getElementById(pressed);
        pressed = null;
        if (again && el.contains(again)) again.click();
      }).catch(function () {
        el.classList.add("is-live", "is-off");
        el.querySelectorAll(".st-la-msg").forEach(function (p) { p.hidden = false; });
      });
    }); });
  }
  new MutationObserver(scan).observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener("DOMContentLoaded", scan);
})();

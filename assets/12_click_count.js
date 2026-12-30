/* Counts how often a few actions are used (D-142). Runs on every page.

   A script says something was done with sattrackDid("<name>"), or a press is recognised here (download and copy buttons).
   Only that name is sent, from the closed list in app/core/visit_count.py: never what was typed, chosen or where. The
   server adds one to the day's total. Nothing is kept in the browser, and nothing waits for the answer. */
(function () {
  "use strict";
  var GAP_MS = 3000, MOST = 60;   // a dragged slider or a double press is one action; one page can't send without end
  var last = {}, sent = 0, once = {};

  function did(name) {
    var now = Date.now();
    if (sent >= MOST || now - (last[name] || 0) < GAP_MS) return;
    last[name] = now; sent++;
    try { navigator.sendBeacon("/_did", name); } catch (e) { /* no beacons: not counted */ }
  }
  window.sattrackDid = did;
  // for something a page does again by itself, such as working out the passes anew: the first time only
  window.sattrackDidOnce = function (name) { if (!once[name]) { once[name] = true; did(name); } };

  document.addEventListener("click", function (e) {
    var b = e.target && e.target.closest && e.target.closest("a[download], a[href^='/download/'], button[data-copy], button[data-copy-from]");
    if (!b) return;
    var text = b.getAttribute("data-copy") || "";
    did(/^https?:\/\/\S+$/.test(text) && !/\.(csv|json)\b/.test(text) ? "link_copied" : "data_taken");
  }, true);
  document.addEventListener("submit", function (e) {   // the list's export is a form
    if (e.target && /^\/download\//.test(e.target.getAttribute("action") || "")) did("data_taken");
  }, true);
})();

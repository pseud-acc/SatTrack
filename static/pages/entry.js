// A subject's own page (/launches, /re-entries: app/core/entry_page.py). Where its heading counts down to a time (the
// next launch), keeps it counting with the front page's countdown (static/viewer/countdown.js). A page without one needs
// nothing from this script, and every such page reads in full without it.
(function () {
  "use strict";
  var due = document.querySelector("#le-next-title[data-net]");
  if (!due) return;
  import("/static/viewer/countdown.js").then(function (m) {
    var before = document.querySelector("#le-next .st-gs-before"), after = document.querySelector("#le-next .st-gs-after");
    m.keepCounting(due, function (left) { if (before && after) { before.hidden = !left; after.hidden = !!left; } });
    document.documentElement.setAttribute("data-launches-counting", "1");
  }).catch(function () {});
})();

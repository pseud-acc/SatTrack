// Launches' own page (/launches, app/core/launches_entry.py): keeps the next launch's heading counting down, with the
// front page's countdown (static/viewer/countdown.js). The page reads in full without this script.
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

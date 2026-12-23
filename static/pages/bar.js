// SatTrack: the top bar's menus on the pages the server writes in full (/satellite/<id>, /fleets; app/core/page_shell.py).
// The bar is the Dash bar's twin, drawn from the same definition (app/layouts/layout_navbar.py bar_model). Each menu is
// a <details>, so it opens and closes on a click, a tap or Enter with no script at all; this file only makes them act
// as the Dash bar's menus do: one open at a time, closed by Escape (focus back on its name) or a click elsewhere.
// The phone menu button is the page's own script's (static/pages/satellite.js, fleets.js).
(function () {
  "use strict";
  var menus = Array.prototype.slice.call(document.querySelectorAll("details.st-srv-dd"));
  menus.forEach(function (d) {
    var summary = d.querySelector("summary");
    summary.setAttribute("aria-expanded", "false");
    d.addEventListener("toggle", function () {
      summary.setAttribute("aria-expanded", String(d.open));
      if (d.open) menus.forEach(function (o) { if (o !== d) o.open = false; });
    });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    menus.forEach(function (d) {
      if (d.open) { d.open = false; d.querySelector("summary").focus(); }
    });
  });
  document.addEventListener("click", function (e) {
    menus.forEach(function (d) { if (d.open && !d.contains(e.target)) d.open = false; });
  });
})();

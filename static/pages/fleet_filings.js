// SatTrack: the US satellite filings on the Fleets pages (D-151; app/core/fleet_filings.py). The server writes every word,
// number and bar, and all of it reads without this file, which adds:
// - the switch: hides or shows the filings, on every Fleets page alike, kept in this browser;
// - a fleet's tower: each floor tall enough for the label beside it, all of them still to one scale where they can be;
// - the planned fleets' ruler: its first tenth enlarged, and on a wide screen the first fleet's details already open.
(function () {
  "use strict";
  var root = document.documentElement;
  var all = function (s, e) { return Array.prototype.slice.call((e || document).querySelectorAll(s)); };
  var state = window.sattrackFleetFilings = { on: true, ready: false };

  // ---- the switch ------------------------------------------------------------------------------------------------
  var sw = document.getElementById("ff-switch");
  function apply(on) {
    state.on = on;
    root.classList.toggle("ff-off", !on);
    if (sw) {
      sw.setAttribute("aria-checked", String(on));
      sw.nextElementSibling.textContent = on ? "On" : "Off";
    }
    if (on) level();
  }
  function choose(on) {
    try { if (on) localStorage.removeItem("sattrack-fleet-filings"); else localStorage.setItem("sattrack-fleet-filings", "off"); } catch (e) { /* not kept: it still works on this page */ }
    apply(on);
  }
  if (sw) {
    sw.hidden = sw.nextElementSibling.hidden = false;
    sw.addEventListener("click", function () { choose(!state.on); });
    all("[data-ff-show]").forEach(function (b) { b.addEventListener("click", function () { choose(true); sw.focus({ preventScroll: true }); }); });
    window.addEventListener("storage", function (e) { if (e.key === "sattrack-fleet-filings") apply(e.newValue !== "off"); });   // another tab
  }

  // ---- the tower -------------------------------------------------------------------------------------------------
  // One scale for all: the height each satellite adds is the least that lets every label fit beside its floor, up to a
  // tower of about two screens. Past that a small floor keeps its true height and its row is as tall as its words.
  function level() {
    var floors = all("#ff-tower .ff-floor[data-n]"), total = 0, k = 0;
    if (!floors.length || !floors[0].offsetParent) return;
    floors.forEach(function (f) { total += +f.dataset.n; });
    k = 420 / total;
    floors.forEach(function (f) { k = Math.max(k, (f.querySelector(".ff-lab").offsetHeight + 10) / +f.dataset.n); });
    k = Math.min(k, 1700 / total);
    floors.forEach(function (f) { f.style.setProperty("--h", (+f.dataset.n * k).toFixed(1) + "px"); });
  }
  var wide = 0, tower = document.getElementById("ff-tower");
  if (tower && window.ResizeObserver) new ResizeObserver(function () { if (tower.clientWidth !== wide) { wide = tower.clientWidth; level(); } }).observe(tower);
  if (tower && document.fonts && document.fonts.ready) document.fonts.ready.then(level);

  // ---- the ruler -------------------------------------------------------------------------------------------------
  var plot = document.getElementById("ff-plot");
  if (plot) {
    var most = +plot.dataset.most, now = +plot.dataset.now, note = document.getElementById("ff-note"), rows = all("details.ff-row", plot);
    var side = window.matchMedia("(min-width: 1024px)"), num = function (v) { return Math.round(v).toLocaleString("en-GB"); };
    var pick = document.querySelector(".ff-scale");
    pick.hidden = false;
    pick.addEventListener("click", function (e) {
      var b = e.target.closest("button[data-scale]");
      if (!b) return;
      var top = most / +b.dataset.scale, over = 0;
      all("button", pick).forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
      all(".ff-ax span", plot).forEach(function (s, i) { s.textContent = num(top * i / 4); });
      all(".ff-bar", plot).forEach(function (i) {
        var w = 100 * i.dataset.n / top;
        i.style.width = Math.min(100, Math.max(0.4, w)).toFixed(2) + "%";
        i.classList.toggle("is-over", w > 100);
        if (w > 100) over += 1;
      });
      var x = Math.min(100, 100 * now / top).toFixed(3) + "%";
      plot.querySelector(".ff-now").style.setProperty("--x", x);
      all(".ff-track u", plot).forEach(function (u) { u.style.left = x; });
      note.textContent = "The ruler runs from 0 to " + num(top) + (top < most ? ", a tenth of the whole." + (over ? (over === 1 ? " One bar runs" : " " + over + " bars run") + " off the right edge." : "") : ".");
    });
    rows.forEach(function (d) {
      d.addEventListener("toggle", function () { if (d.open) rows.forEach(function (x) { if (x !== d) x.open = false; }); });
      d.firstElementChild.addEventListener("click", function (e) { if (side.matches && d.open) e.preventDefault(); });   // the side panel always holds one
    });
    var beside = function () { if (side.matches && !rows.some(function (d) { return d.open; })) rows[0].open = true; };
    side.addEventListener("change", beside);
    beside();
  }

  var kept = null;
  try { kept = localStorage.getItem("sattrack-fleet-filings"); } catch (e) { /* no storage: on, as to begin with */ }
  apply(!sw || kept !== "off");
  state.ready = true;
})();

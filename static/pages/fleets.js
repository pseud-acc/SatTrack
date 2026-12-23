// SatTrack: the Fleets section, /fleets and /fleets/<slug> (D-120; app/core/fleet_pages.py).
// The pages are plain HTML from the server and read in full without this file: every pane is shown, the tab links
// jump to them, and the yearly figures are a table. This file adds:
// - the top bar's menu button on phones (as static/pages/satellite.js does);
// - tabs: the tab links show one pane at a time (the address's #pane-... picks one, so a tab can be linked to);
// - the league table's column headings become sort buttons;
// - the Over time chart, drawn at the width it has, so its text keeps its size on a phone;
// - the copy buttons (shown only once this has loaded, so a button never does nothing).
(function () {
  "use strict";
  var state = window.sattrackPage = { copied: null, sorted: null, drawn: 0 };
  var charts = Array.prototype.slice.call(document.querySelectorAll(".fl-chart[data-series]"));
  var widths = new WeakMap();   // the width each chart was last drawn at

  var toggler = document.getElementById("navbar-toggler"), menu = document.getElementById("navbar-collapse");
  if (toggler && menu) {
    toggler.addEventListener("click", function () {
      var open = menu.classList.toggle("show");
      toggler.setAttribute("aria-expanded", String(open));
    });
  }

  // ---- copy ---------------------------------------------------------------------------------------------------
  function fallback(text) {
    var area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    area.remove();
    return ok;
  }
  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).then(function () { return true; }, function () { return fallback(text); });
    }
    return Promise.resolve(fallback(text));
  }
  document.querySelectorAll("button[data-copy], button[data-copy-from]").forEach(function (button) {
    var label = button.textContent;
    button.hidden = false;
    button.addEventListener("click", function () {
      var from = button.getAttribute("data-copy-from");
      var source = from ? document.getElementById(from) : null;
      var text = source ? source.textContent : button.getAttribute("data-copy");
      copyText(text).then(function (ok) {
        state.copied = { id: button.id, text: text, ok: ok };
        button.textContent = ok ? "Copied" : "Copy failed";
        setTimeout(function () { button.textContent = label; }, 1500);
      });
    });
  });

  // ---- tabs ---------------------------------------------------------------------------------------------------
  var tabs = Array.prototype.slice.call(document.querySelectorAll(".fl-tabs a[role=tab]"));
  function show(id, focus) {
    var found = tabs.some(function (t) { return t.getAttribute("aria-controls") === id; });
    if (!found) id = tabs.length ? tabs[0].getAttribute("aria-controls") : null;
    tabs.forEach(function (t) {
      var on = t.getAttribute("aria-controls") === id;
      t.setAttribute("aria-selected", on ? "true" : "false");
      t.classList.toggle("x-on", on);
      t.tabIndex = on ? 0 : -1;
      var pane = document.getElementById(t.getAttribute("aria-controls"));
      if (pane) pane.hidden = !on;
      if (on && focus) t.focus();
    });
    drawAll();
  }
  tabs.forEach(function (t, i) {
    t.addEventListener("click", function (e) {
      e.preventDefault();
      var id = t.getAttribute("aria-controls");
      if (history.replaceState) history.replaceState(null, "", "#" + id);
      show(id);
    });
    t.addEventListener("keydown", function (e) {   // arrow keys move between tabs, as a tab list should
      var d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (!d) return;
      e.preventDefault();
      var next = tabs[(i + d + tabs.length) % tabs.length];
      show(next.getAttribute("aria-controls"), true);
    });
  });

  // ---- the league table's sort --------------------------------------------------------------------------------
  document.querySelectorAll("table.fl-league").forEach(function (table) {
    var body = table.tBodies[0];
    var heads = Array.prototype.slice.call(table.querySelectorAll("th[data-sort]"));
    heads.forEach(function (th) {
      var key = th.getAttribute("data-sort");
      var button = document.createElement("button");
      button.type = "button";
      button.id = table.id + "-sort-" + key;
      button.textContent = th.textContent;
      button.setAttribute("aria-pressed", key === "working" ? "true" : "false");
      th.textContent = "";
      th.appendChild(button);
      button.addEventListener("click", function () {
        var rows = Array.prototype.slice.call(body.rows);
        rows.sort(function (a, b) {
          if (key === "name") return a.dataset.name.localeCompare(b.dataset.name);
          var x = a.dataset[key] === "" ? -Infinity : Number(a.dataset[key]);
          var y = b.dataset[key] === "" ? -Infinity : Number(b.dataset[key]);
          return (y - x) || a.dataset.name.localeCompare(b.dataset.name);
        });
        rows.forEach(function (r) { body.appendChild(r); });
        table.querySelectorAll("th button").forEach(function (b) { b.setAttribute("aria-pressed", b === button ? "true" : "false"); });
        state.sorted = { table: table.id, key: key, names: rows.map(function (r) { return r.dataset.name; }) };
      });
    });
  });

  // ---- the Over time chart ------------------------------------------------------------------------------------
  var NS = "http://www.w3.org/2000/svg";
  var STEPS = [[1, 4], [1.2, 4], [1.5, 3], [2, 4], [2.5, 5], [3, 3], [4, 4], [5, 5], [6, 3], [8, 4], [10, 5]];
  function nice(v) {
    if (v <= 4) return [4, 4];
    var p = Math.pow(10, Math.floor(Math.log10(v)));
    for (var i = 0; i < STEPS.length; i++) if (v / p <= STEPS[i][0]) return [STEPS[i][0] * p, STEPS[i][1]];
    return [10 * p, 5];
  }
  function fmt(v) { return Number(v).toLocaleString("en-GB"); }
  function short(v) { return v >= 10000 ? +(v / 1000).toFixed(1) + "k" : v >= 1000 ? +(v / 1000).toFixed(1) + "k" : String(v); }
  function el(name, attrs, text) {
    var e = document.createElementNS(NS, name);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    return e;
  }
  function draw(box) {
    var d = JSON.parse(box.getAttribute("data-series"));
    var W = box.clientWidth;
    if (!W) return;   // a hidden pane: drawn when its tab opens
    var narrow = W < 520, n = d.years.length;
    var L = 44, R = narrow ? 44 : 56, T = 10, H1 = narrow ? 170 : 220, G = 30, H2 = narrow ? 80 : 100;
    var H = T + H1 + G + H2 + 8;
    var svg = el("svg", { viewBox: "0 0 " + W + " " + H, height: H, role: "img", id: "fleet-chart-svg",
      "aria-label": "Working and not working satellites at each year end, and those that entered orbit or came down each year, " + d.years[0] + " to " + d.years[n - 1] });
    var cw = (W - L - R) / n, x = function (i) { return L + i * cw; };
    var tops = d.w.map(function (v, i) { return v + d.i[i]; });
    var top = nice(Math.max.apply(null, tops.concat([1]))), yv = function (v) { return T + H1 - v / top[0] * H1; };
    for (var k = 0; k <= top[1]; k++) {
      var v = top[0] * k / top[1];
      svg.appendChild(el("line", { x1: L, x2: W - R, y1: yv(v), y2: yv(v), "class": k ? "fl-grid" : "fl-axis", "stroke-dasharray": k ? "2 3" : "" }));
      svg.appendChild(el("text", { x: L - 6, y: yv(v) + 4, "text-anchor": "end" }, short(v)));
    }
    function area(lo, hi) {
      var p = "", i;
      for (i = 0; i < n; i++) p += (i ? "L" : "M") + x(i) + "," + yv(hi(i)) + "L" + x(i + 1) + "," + yv(hi(i));
      for (i = n - 1; i >= 0; i--) p += "L" + x(i + 1) + "," + yv(lo(i)) + "L" + x(i) + "," + yv(lo(i));
      return p + "Z";
    }
    svg.appendChild(el("path", { d: area(function (i) { return d.w[i]; }, function (i) { return d.w[i] + d.i[i]; }), "class": "fl-i" }));
    svg.appendChild(el("path", { d: area(function () { return 0; }, function (i) { return d.w[i]; }), "class": "fl-w" }));
    var line = "";
    for (var i = 0; i < n; i++) line += (i ? "L" : "M") + x(i) + "," + yv(d.w[i]) + "L" + x(i + 1) + "," + yv(d.w[i]);
    svg.appendChild(el("path", { d: line, "class": "fl-wline" }));
    svg.appendChild(el("text", { x: W - R + 4, y: yv(d.w[n - 1]) + 4, "class": "fl-strong" }, short(d.w[n - 1])));
    // years: every one when they fit, else every 2nd, 5th or 10th (decades)
    var every = [1, 2, 5, 10, 20].filter(function (s) { return cw * s >= (narrow ? 34 : 40); })[0] || 20;
    for (i = 0; i < n; i++) {
      if (d.years[i] % every === 0 || (every === 1)) {
        svg.appendChild(el("text", { x: x(i) + cw / 2, y: T + H1 + 16, "text-anchor": "middle" },
          every === 1 && narrow ? "'" + String(d.years[i]).slice(2) : String(d.years[i])));
      }
    }
    // flows: entered orbit above the line, came down below it
    var fy = T + H1 + G, mid = fy + H2 / 2;
    var fm = nice(Math.max.apply(null, d.add.concat(d.down, [1])))[0];
    svg.appendChild(el("line", { x1: L, x2: W - R, y1: mid, y2: mid, "class": "fl-axis" }));
    svg.appendChild(el("text", { x: L - 6, y: fy + 8, "text-anchor": "end" }, short(fm)));
    svg.appendChild(el("text", { x: L - 6, y: fy + H2, "text-anchor": "end" }, short(fm)));
    var bw = Math.max(1, cw * 0.7);
    for (i = 0; i < n; i++) {
      var ha = d.add[i] / fm * H2 / 2, hd = d.down[i] / fm * H2 / 2, bx = x(i) + (cw - bw) / 2;
      if (ha) svg.appendChild(el("rect", { x: bx, y: mid - ha, width: bw, height: ha, "class": "fl-add" }));
      if (hd) svg.appendChild(el("rect", { x: bx, y: mid, width: bw, height: hd, "class": "fl-down" }));
      var label = d.years[i] + (i === n - 1 && d.part ? " " + d.part : "") + ": " + fmt(d.w[i]) + " working and " + fmt(d.i[i]) +
        " not working at the year end; " + fmt(d.add[i]) + " entered orbit, " + fmt(d.down[i]) + " came down";
      var hit = el("rect", { x: x(i), y: T, width: cw, height: H - T, "class": "fl-hit", tabindex: "-1" });
      hit.appendChild(el("title", {}, label));
      svg.appendChild(hit);
    }
    svg.appendChild(el("text", { x: W - R + 4, y: mid - 6 }, "in"));
    svg.appendChild(el("text", { x: W - R + 4, y: mid + 14 }, "down"));
    box.textContent = "";
    box.appendChild(svg);
    state.drawn += 1;
  }
  function drawAll() {
    charts.forEach(function (box) {
      var w = box.clientWidth;
      if (w && widths.get(box) !== w) { widths.set(box, w); draw(box); }
    });
  }
  if (charts.length) {
    drawAll();
    if (window.ResizeObserver) { var watcher = new ResizeObserver(drawAll); charts.forEach(function (c) { watcher.observe(c); }); }
    else window.addEventListener("resize", drawAll);
  }
  // the tab the address names (or the first), once everything above is set up
  if (tabs.length) {
    show((location.hash || "").slice(1));
    window.addEventListener("hashchange", function () { show((location.hash || "").slice(1)); });
  }
})();

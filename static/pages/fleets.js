// SatTrack: the Fleets section, /fleets and /fleets/<slug> (D-120; app/core/fleet_pages.py).
// The pages are plain HTML from the server and read in full without this file: every pane is shown, the tab links
// jump to them, and the yearly figures are a table. This file adds:
// - tabs: the tab links show one pane at a time (the address's #pane-... picks one, so a tab can be linked to);
// - the league table's column headings become sort buttons;
// - the Over time chart, drawn at the width it has, so its text keeps its size on a phone;
// - the copy buttons (shown only once this has loaded, so a button never does nothing);
// - the Satellites tab: the whole list, loaded when the tab first opens, sorted by its headings and paged 100 at a time
//   (the server writes the first 100, so the tab reads without this file).
(function () {
  "use strict";
  var state = window.sattrackPage = { copied: null, sorted: null, drawn: 0 };
  var charts = Array.prototype.slice.call(document.querySelectorAll(".fl-chart[data-series], .fl-chart[data-daily]"));
  var widths = new WeakMap();   // the width each chart was last drawn at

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
  // state.wire(root) gives a part of the page its copy buttons, file switch and ⓘ bubbles: the whole page here, and the
  // parts static/pages/fcc_filings.js puts in later
  function wireCopy(root) {
  root.querySelectorAll("button[data-copy], button[data-copy-from]").forEach(function (button) {
    var label = button.textContent;
    button.hidden = false;
    button.addEventListener("click", function () {
      var from = button.getAttribute("data-copy-from");
      var source = from ? document.getElementById(from) : null;
      var text = source ? source.textContent : button.getAttribute("data-copy");
      copyText(text).then(function (ok) {
        state.copied = { id: button.id, text: text, ok: ok };
        if (button.classList.contains("dt-iconbtn")) {   // an icon: the words go in its label, and the field shows the address
          var was = button.getAttribute("aria-label");
          button.setAttribute("aria-label", ok ? "Copied" : "Copy failed");
          button.title = ok ? "Copied: " + text : "Copy failed";
          button.setAttribute("data-done", ok ? "ok" : "fail");
          var field = button.parentNode.querySelector("input.dt-url");
          if (field) { field.focus(); field.select(); }
          setTimeout(function () { button.setAttribute("aria-label", was); button.title = was; button.removeAttribute("data-done"); }, 1500);
          return;
        }
        button.textContent = ok ? "Copied" : "Copy failed";
        setTimeout(function () { button.textContent = label; }, 1500);
      });
    });
  });

  // ---- the download controls (app/core/data_controls.py): the CSV | JSON switch moves the Download button, the
  // "Your link" field, its copy button and the code line to the chosen file; the field shows its whole address when
  // focused (selected) and in its title
  root.querySelectorAll("[data-seg]").forEach(function (seg) {
    var box = seg.closest(".dt-get");
    var radios = Array.prototype.slice.call(seg.querySelectorAll("[role=radio]"));
    seg.hidden = false;
    function pick(radio, focus) {
      var fmt = radio.getAttribute("data-fmt");
      radios.forEach(function (r) {
        r.setAttribute("aria-checked", r === radio ? "true" : "false");
        r.tabIndex = r === radio ? 0 : -1;
      });
      if (focus) radio.focus();
      box.querySelectorAll("[data-csv][data-json]").forEach(function (el) {
        var v = el.getAttribute("data-" + fmt);
        if (el.tagName === "A") el.href = v;
        else if (el.tagName === "INPUT") { el.value = v; el.title = v; }
        else if (el.tagName === "BUTTON") el.setAttribute("data-copy", v);
        else el.textContent = v;
      });
    }
    radios.forEach(function (r, i) {
      r.tabIndex = r.getAttribute("aria-checked") === "true" ? 0 : -1;
      r.addEventListener("click", function () { pick(r, false); });
      r.addEventListener("keydown", function (e) {
        var step = {ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1}[e.key];
        if (step) { e.preventDefault(); pick(radios[(i + step + radios.length) % radios.length], true); }
      });
    });
  });
  root.querySelectorAll("input.dt-url").forEach(function (field) {
    field.addEventListener("focus", function () { field.select(); });
  });
  }
  wireCopy(document);

  // ---- tabs ---------------------------------------------------------------------------------------------------
  var tabs = Array.prototype.slice.call(document.querySelectorAll(".fl-tabs a[role=tab]"));
  function show(id, focus) {
    // an address naming something inside a pane (the "Show as table" toggle under the chart) opens that pane,
    // opens the toggle and brings it into view
    var inside = id && document.getElementById(id), within = inside && inside.closest && inside.closest(".fl-pane");
    if (within && within.id !== id) {
      show(within.id, focus);
      if (inside.tagName === "DETAILS") inside.open = true;
      inside.scrollIntoView({block: "start"});
      return;
    }
    var found = tabs.some(function (t) { return t.getAttribute("aria-controls") === id; });
    if (!found && id === "pane-fleet-over" && document.getElementById("pane-fleet-use")) { id = "pane-fleet-use"; found = true; }   // the full pages' figures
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
    if (id === "pane-fleet-sats") sats.load();
    document.dispatchEvent(new CustomEvent("fleet-pane", { detail: id }));   // static/viewer/fleet_profile.js draws it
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
  // ---- by day (owner, 27 Dec 2026: "per day growth (cumulative) rather than by year") --------------------------
  // Launched so far is a line above what is in orbit (working, and not); the gap between them came down or left orbit.
  // d.days: the days a figure changed (days since 1 Jan 1970); between two of them nothing changed, so lines are steps.
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function dayText(day) { var t = new Date(day * 864e5); return t.getUTCDate() + " " + MONTHS[t.getUTCMonth()] + " " + t.getUTCFullYear(); }
  function changeAt(days, day) {   // the last change on or before day
    var lo = 0, hi = days.length - 1;
    while (lo < hi) { var m = (lo + hi + 1) >> 1; if (days[m] <= day) lo = m; else hi = m - 1; }
    return lo;
  }
  function drawDaily(box) {
    var d = JSON.parse(box.getAttribute("data-daily"));
    var W = box.clientWidth;
    if (!W) return;
    var narrow = W < 520, n = d.days.length, first = d.days[0], span = Math.max(1, d.to - first + 1);
    var L = 44, R = narrow ? 44 : 56, T = 10, PH = narrow ? 240 : 320, H = T + PH + 24;
    var svg = el("svg", { viewBox: "0 0 " + W + " " + H, height: H, role: "img", id: "fleet-chart-svg", tabindex: "0",
      "aria-label": "Satellites launched so far, working, and in orbit but not working, day by day from " + dayText(first) + " to " + dayText(d.to) +
        ". Use the arrow keys to step through the days a figure changed." });
    var x = function (day) { return L + (day - first) / span * (W - L - R); };
    var top = nice(d.launched[n - 1]), yv = function (v) { return T + PH - v / top[0] * PH; };
    for (var k = 0; k <= top[1]; k++) {
      var v = top[0] * k / top[1];
      svg.appendChild(el("line", { x1: L, x2: W - R, y1: yv(v), y2: yv(v), "class": k ? "fl-grid" : "fl-axis", "stroke-dasharray": k ? "2 3" : "" }));
      svg.appendChild(el("text", { x: L - 6, y: yv(v) + 4, "text-anchor": "end" }, short(v)));
    }
    function steps(at) {   // a stepped line, left to right
      var p = "";
      for (var i = 0; i < n; i++) {
        var a = x(d.days[i]).toFixed(1), b = x(i + 1 < n ? d.days[i + 1] : d.to + 1).toFixed(1), y = yv(at(i)).toFixed(1);
        p += (i ? "L" : "M") + a + "," + y + "L" + b + "," + y;
      }
      return p;
    }
    function under(at) { return steps(at) + "L" + x(d.to + 1).toFixed(1) + "," + yv(0) + "L" + x(first).toFixed(1) + "," + yv(0) + "Z"; }
    var working = function (i) { return d.w[i]; }, orbit = function (i) { return d.w[i] + d.i[i]; };
    // not working fills down to working only: working is cut out of it, so the two never mix colours
    svg.appendChild(el("path", { d: under(orbit) + under(working), "fill-rule": "evenodd", "class": "fl-i" }));
    svg.appendChild(el("path", { d: under(working), "class": "fl-w" }));
    svg.appendChild(el("path", { d: steps(working), "class": "fl-wline" }));
    svg.appendChild(el("path", { d: steps(function (i) { return d.launched[i]; }), "class": "fl-launched" }));
    var yl = yv(d.launched[n - 1]), yw = yv(d.w[n - 1]);
    svg.appendChild(el("text", { x: W - R + 4, y: yl + 4, "class": "fl-strong" }, short(d.launched[n - 1])));
    if (yw - yl >= 15) svg.appendChild(el("text", { x: W - R + 4, y: yw + 4, "class": "fl-strong" }, short(d.w[n - 1])));
    // the time axis: the closest spacing of round months or years whose labels fit
    var perMonth = (W - L - R) / span * 30.44;
    var every = [1, 3, 6, 12, 24, 60, 120, 240].filter(function (m) { return perMonth * m >= (m < 12 ? 62 : 40); })[0] || 240;
    var t0 = new Date(first * 864e5), m0 = Math.ceil((t0.getUTCFullYear() * 12 + t0.getUTCMonth()) / every) * every;
    for (var m = m0; ; m += every) {
      var day = Date.UTC(Math.floor(m / 12), m % 12, 1) / 864e5;
      if (day > d.to) break;
      if (day < first) continue;
      svg.appendChild(el("line", { x1: x(day), x2: x(day), y1: T + PH, y2: T + PH + 4, "class": "fl-axis" }));
      var half = every < 12 ? 28 : 15;
      if (x(day) - half < 0 || x(day) + half > W) continue;
      svg.appendChild(el("text", { x: x(day), y: T + PH + 17, "text-anchor": "middle" },
        (every < 12 ? MONTHS[m % 12] + " " : "") + Math.floor(m / 12)));
    }
    svg.appendChild(el("line", { "class": "x-ot-guide", x1: 0, x2: 0, y1: T, y2: T + PH, visibility: "hidden" }));
    svg._f = { x: x, W: W, d: d, top: T, first: first };
    box.textContent = "";
    box.appendChild(svg);
    hover(svg, function (e) { return Math.floor((localX(svg, e) - L) / (W - L - R) * span); }, dailyTip, span,
      function (i, step) {   // the arrow keys go to the next or last day a figure changed
        var at = changeAt(d.days, first + i);
        if (step < 0 && d.days[at] < first + i) step += 1;
        return d.days[Math.max(0, Math.min(n - 1, at + step))] - first;
      });
    state.drawn += 1;
  }
  function dailyTip(svg, i) {
    var f = svg._f, d = f.d, day = f.first + i, at = changeAt(d.days, day), c = card();
    var up = d.launched[at] - (at ? d.launched[at - 1] : 0), down = d.down[at] - (at ? d.down[at - 1] : 0);
    c.textContent = "";
    var head = document.createElement("b"); head.textContent = dayText(day); c.appendChild(head);
    c.appendChild(row("Launched so far", fmt(d.launched[at]), "fl-sw-launched"));
    c.appendChild(row("Working", fmt(d.w[at]), "fl-sw-w"));
    c.appendChild(row("In orbit, not working", fmt(d.i[at]), "fl-sw-i"));
    c.appendChild(row("Came down so far", fmt(d.down[at])));
    if (d.days[at] === day && up) c.appendChild(row("Launched that day", "+" + fmt(up)));
    if (d.days[at] === day && down) c.appendChild(row("Came down that day", fmt(down)));
    c.appendChild(row("In orbit", fmt(d.w[at] + d.i[at]), null, true));
    c.hidden = false;
    var g = svg.querySelector(".x-ot-guide"), gx = f.x(day + 0.5);
    g.setAttribute("x1", gx); g.setAttribute("x2", gx); g.setAttribute("visibility", "visible");
    var r = svg.getBoundingClientRect();
    place(r.left + gx * r.width / f.W, r.top + f.top);
    state.tip = { chart: svg.id, day: day, lines: lines(c) };
  }
  // ---- by year (while fleet_daily is not published) ----------------------------------------------------------------
  function draw(box) {
    if (box.hasAttribute("data-daily")) { drawDaily(box); return; }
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
      svg.appendChild(el("rect", { x: x(i), y: T, width: cw, height: H - T, "class": "fl-hit", "data-i": i }));
    }
    svg.appendChild(el("line", { "class": "x-ot-guide", x1: 0, x2: 0, y1: T, y2: H - 8, visibility: "hidden" }));
    svg.appendChild(el("text", { x: W - R + 4, y: mid - 6 }, "in"));
    svg.appendChild(el("text", { x: W - R + 4, y: mid + 14 }, "down"));
    svg.setAttribute("tabindex", "0");
    svg.setAttribute("aria-label", svg.getAttribute("aria-label") + ". Use the arrow keys to step through the years.");
    svg._f = { x: x, cw: cw, n: n, W: W, d: d, top: T };
    box.textContent = "";
    box.appendChild(svg);
    hover(svg, function (e) { return Math.floor((localX(svg, e) - L) / cw); }, chartTip, n);
    state.drawn += 1;
  }

  // ---- hover cards (owner, 23 Dec 2026: "plots ... should have hovertext annotations") ------------------------
  // One card for the page, Explore's Over time card (assets/08_explore_over_time.css .x-ot-tip): the year, each series
  // with its value, and the total. Mouse: follows the pointer. Touch: a tap shows it, a tap elsewhere hides it.
  // Keyboard: the chart (or a trend line) takes focus; the arrow keys step through the years, Escape hides the card.
  // The card is placed inside the window, flipping to the left of the year near the right edge.
  var tip = null;
  function card() {
    if (!tip) {
      tip = document.createElement("div");
      tip.className = "x-ot-tip fl-tip";
      tip.id = "fleet-tip";
      tip.setAttribute("role", "status");
      tip.hidden = true;
      (document.querySelector(".x-frame") || document.body).appendChild(tip);
    }
    return tip;
  }
  function row(text, value, sw, total) {
    var r = document.createElement("div"), a = document.createElement("span"), b = document.createElement("span");
    r.className = "x-ot-tr" + (total ? " x-ot-ttot" : "");
    if (sw) { var i = document.createElement("i"); i.className = "x-ot-sw " + sw; a.appendChild(i); }
    a.appendChild(document.createTextNode(text)); b.textContent = value;
    r.appendChild(a); r.appendChild(b);
    return r;
  }
  function place(anchorX, anchorY) {   // viewport coordinates of the mark; the card never leaves the window
    var c = card(), vw = document.documentElement.clientWidth, w = c.offsetWidth, h = c.offsetHeight;
    var left = anchorX + 14 + w > vw - 8 ? anchorX - w - 14 : anchorX + 14;
    left = Math.max(8, Math.min(vw - w - 8, left));
    var top = Math.max(8, Math.min(window.innerHeight - h - 8, anchorY));
    c.style.left = left + "px"; c.style.top = top + "px";
    c.classList.toggle("fl-tip-left", left < anchorX);
  }
  function chartTip(svg, i) {
    var f = svg._f, d = f.d, c = card(), last = i === f.n - 1;
    var year = d.years[i] + (last && d.part ? " " + d.part : "");
    c.textContent = "";
    var head = document.createElement("b"); head.textContent = year; c.appendChild(head);
    c.appendChild(row("Working", fmt(d.w[i]), "fl-sw-w"));
    c.appendChild(row("In orbit, not working", fmt(d.i[i]), "fl-sw-i"));
    c.appendChild(row("Entered orbit", (d.add[i] ? "+" : "") + fmt(d.add[i]), "fl-sw-add"));
    c.appendChild(row("Came down", fmt(d.down[i]), "fl-sw-down"));
    c.appendChild(row("In orbit at the end of " + d.years[i], fmt(d.w[i] + d.i[i]), null, true));
    c.hidden = false;
    var g = svg.querySelector(".x-ot-guide"), gx = f.x(i) + f.cw / 2;
    g.setAttribute("x1", gx); g.setAttribute("x2", gx); g.setAttribute("visibility", "visible");
    var r = svg.getBoundingClientRect();
    place(r.left + gx * r.width / f.W, r.top + f.top);
    state.tip = { chart: svg.id, i: i, lines: lines(c) };
  }
  function sparkTip(svg, i) {
    var vals = svg.getAttribute("data-w").split(",").map(Number), first = Number(svg.getAttribute("data-first"));
    var c = card();
    c.textContent = "";
    var head = document.createElement("b"); head.textContent = svg.getAttribute("data-name") + " · " + (first + i); c.appendChild(head);
    c.appendChild(row("Working at the year end", fmt(vals[i]), "fl-sw-w"));
    c.hidden = false;
    var r = svg.getBoundingClientRect(), step = r.width / vals.length;
    var g = svg.querySelector(".fl-spark-at");
    if (g) { g.setAttribute("x1", (i + 0.5) * 100 / vals.length); g.setAttribute("x2", (i + 0.5) * 100 / vals.length); g.setAttribute("visibility", "visible"); }
    place(r.left + (i + 0.5) * step, r.bottom + 6);
    state.tip = { chart: svg.id, i: i, lines: lines(c) };
  }
  function lines(c) {   // the card's text, a line per row ("label: value"), for the tests and for reading aloud
    return Array.prototype.map.call(c.children, function (r) {
      return r.tagName === "B" ? r.textContent : r.children[0].textContent + ": " + r.children[1].textContent;
    });
  }
  function hideTip() {
    if (tip) tip.hidden = true;
    document.querySelectorAll(".fl-chart .x-ot-guide, .fl-spark-at").forEach(function (g) { g.setAttribute("visibility", "hidden"); });
    current = null;
    state.tip = null;
  }
  function localX(svg, e) {
    var r = svg.getBoundingClientRect();
    return (e.clientX - r.left) * (svg.viewBox.baseVal.width || r.width) / r.width;
  }
  var current = null;   // the mark whose card is showing: {svg, i}
  function hover(svg, indexAt, showAt, count, stepFrom) {
    function at(i) {
      i = Math.max(0, Math.min(count - 1, i));
      current = { svg: svg, i: i };
      showAt(svg, i);
    }
    svg.addEventListener("pointermove", function (e) { if (e.pointerType === "mouse") at(indexAt(e)); });
    svg.addEventListener("pointerleave", function (e) { if (e.pointerType === "mouse") hideTip(); });
    svg.addEventListener("click", function (e) { e.stopPropagation(); at(indexAt(e)); });   // a tap (or a click) shows it
    svg.addEventListener("focus", function () { at(current && current.svg === svg ? current.i : count - 1); });
    svg.addEventListener("blur", hideTip);
    svg.addEventListener("keydown", function (e) {
      var step = { ArrowRight: 1, ArrowLeft: -1, Home: -count, End: count }[e.key];
      if (e.key === "Escape") { hideTip(); return; }
      if (step == null) return;
      e.preventDefault();
      var from = current && current.svg === svg ? current.i : count - 1;
      at(stepFrom ? stepFrom(from, step) : from + step);
    });
  }
  document.addEventListener("click", function () { if (current) hideTip(); });   // a tap elsewhere
  window.addEventListener("scroll", function () { if (current && document.activeElement !== current.svg) hideTip(); }, { passive: true });
  document.querySelectorAll("svg.fl-spark[data-w]").forEach(function (svg) {
    var n = svg.getAttribute("data-w").split(",").length;
    hover(svg, function (e) { var r = svg.getBoundingClientRect(); return Math.floor((e.clientX - r.left) / (r.width / n)); }, sparkTip, n);
  });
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
  // ---- source bubbles (owner, 23 Dec 2026: "a clickable hovertext info bubble at most") ------------------------
  // Each ⓘ opens its source: a click or tap pins it open (again to close), hovering shows it on a desktop, Escape or a
  // click elsewhere closes it. The bubble is placed under the ⓘ, inside the window.
  var pinned = null, openedAt = 0;
  function bubble(button) { return document.getElementById(button.getAttribute("aria-controls")); }
  function openInfo(button) {
    var pop = bubble(button);
    pop.hidden = false;
    button.setAttribute("aria-expanded", "true");
    var r = button.getBoundingClientRect(), vw = document.documentElement.clientWidth, w = pop.offsetWidth;
    pop.style.left = Math.max(8, Math.min(vw - w - 8, r.left + r.width / 2 - w / 2)) + "px";
    pop.style.top = (r.bottom + 6) + "px";
    state.info = button.id;
    openedAt = window.scrollY;
  }
  function closeInfo(button) {
    bubble(button).hidden = true;
    button.setAttribute("aria-expanded", "false");
    if (pinned === button) pinned = null;
    if (state.info === button.id) state.info = null;
  }
  var infos = [];
  function wireInfos(root) {
  infos = infos.filter(function (b) { return b.isConnected; });
  if (pinned && !pinned.isConnected) pinned = null;
  Array.prototype.slice.call(root.querySelectorAll("button.fl-info")).forEach(function (button) {
    infos.push(button);
    var pop = bubble(button);
    button.hidden = false;
    pop.hidden = true;
    pop.classList.add("fl-pop-on");   // the bubble's look (a plain line until now)
    button.addEventListener("click", function (e) {
      e.stopPropagation();
      if (pinned === button) { closeInfo(button); return; }
      if (pinned) closeInfo(pinned);
      pinned = button;
      openInfo(button);
    });
    // Leaving the ⓘ closes its bubble after a short pause (time to move onto the bubble). Coming back within the pause
    // cancels it: before, the pending close still ran and hid the bubble the pointer had just reopened.
    var leaving = null;
    button.addEventListener("mouseenter", function () { clearTimeout(leaving); if (!pinned) openInfo(button); });
    button.addEventListener("mouseleave", function () {
      clearTimeout(leaving);
      if (!pinned) leaving = setTimeout(function () { if (!pinned && !pop.matches(":hover") && !button.matches(":hover")) closeInfo(button); }, 150);
    });
    pop.addEventListener("mouseleave", function () { if (!pinned) closeInfo(button); });
    pop.addEventListener("click", function (e) { e.stopPropagation(); });
  });
  }
  wireInfos(document);
  state.wire = function (root) { wireCopy(root); wireInfos(root); };
  document.addEventListener("click", function () { if (pinned) closeInfo(pinned); });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    infos.forEach(function (b) { if (b.getAttribute("aria-expanded") === "true") { closeInfo(b); b.focus(); } });
  });
  // Only a page that has moved since: the browser can report the scroll that brought the ⓘ into view after the click
  window.addEventListener("scroll", function () { if (Math.abs(window.scrollY - openedAt) < 2) return; infos.forEach(function (b) { if (b.getAttribute("aria-expanded") === "true") closeInfo(b); }); }, { passive: true });

  // ---- the Data pages: the counts that narrow a dataset's table start folded on a phone (open with no script) ------
  if (window.matchMedia && window.matchMedia("(max-width: 900px)").matches) {
    document.querySelectorAll("details.dt-facets[open]").forEach(function (d) { d.open = false; });
  }

  // ---- the Satellites tab ----------------------------------------------------------------------------------------
  var sats = { load: function () {} };
  var satTable = document.getElementById("fleet-sats");
  if (satTable) {
    var PAGE = 100, COL = { id: 0, name: 1, status: 2, launch: 3, orbit: 5, operator: 6 };
    var DESC_FIRST = { id: true, launch: true };
    var all = null, rowsOn = null, showing = "all", sortKey = "launch", desc = true, at = 0, loading = false;
    var pager = document.getElementById("fleet-sats-pager"), prev = document.getElementById("fleet-sats-prev"),
        next = document.getElementById("fleet-sats-next"), range = document.getElementById("fleet-sats-range");
    var satHeads = Array.prototype.slice.call(satTable.querySelectorAll("th[data-key]"));
    var fmt = function (v) { return Number(v).toLocaleString("en-GB"); };
    var compare = function (a, b) {
      var i = COL[sortKey], x = a[i], y = b[i];
      var blank = function (v) { return v === null || v === ""; };
      if (blank(x) !== blank(y)) return blank(x) ? 1 : -1;   // blanks last, either way
      var c = (typeof x === "number" && typeof y === "number") ? x - y : String(x).localeCompare(String(y));
      return (desc ? -c : c) || ((b[0] || 0) - (a[0] || 0));
    };
    var cell = function (tr, text, cls) {
      var td = document.createElement("td");
      if (cls) td.className = cls;
      td.textContent = text;
      tr.appendChild(td);
      return td;
    };
    var render = function () {
      var body = satTable.tBodies[0], rows = rowsOn.slice(at, at + PAGE);
      body.textContent = "";
      rows.forEach(function (r) {
        var tr = document.createElement("tr"), name = document.createElement("td"), a = document.createElement("a");
        name.className = "fl-name";
        if (r[9]) {   // its own page, or its re-entry's once it is down
          a.id = "fleet-sat-" + r[0];
          a.href = (r[9] === 1 ? "/satellite/" : "/re-entries/") + r[0];
          a.textContent = r[1] || String(r[0]);
          name.appendChild(a);
        } else name.textContent = r[1] || (r[0] ? String(r[0]) : "Unnamed");
        tr.appendChild(name);
        cell(tr, r[0] === null ? "–" : String(r[0]), "fl-n");
        var now = cell(tr, r[2]);
        if (r[8]) {
          var when = document.createElement("small");
          when.className = "fl-from fl-ended";
          when.textContent = r[8];
          now.appendChild(when);
        }
        cell(tr, r[3] || "–", "fl-d");
        cell(tr, r[4] + (r[5] !== null ? ", " + fmt(r[5]) + " km" : ""), "fl-wide");
        var op = cell(tr, r[6], "fl-wide");
        if (r[7] && r[7] !== r[6]) {   // sold or handed on: the operator at launch too, quietly
          var small = document.createElement("small");
          small.className = "fl-from fl-launchop";
          small.textContent = "launched by " + r[7];
          op.appendChild(small);
        }
        body.appendChild(tr);
      });
      var paged = rowsOn.length > PAGE;
      pager.hidden = !paged;
      prev.hidden = at === 0;
      next.hidden = at + PAGE >= rowsOn.length;
      range.textContent = paged ? fmt(at + 1) + "–" + fmt(Math.min(at + PAGE, rowsOn.length)) + " of " + fmt(rowsOn.length) : "";
      state.sats = { key: sortKey, desc: desc, at: at, count: rowsOn.length, show: showing, ids: rows.map(function (r) { return r[0]; }) };
    };
    // which to list: a press keeps the order and the other choices where they are
    var KIND = { working: "Working", idle: "Not working" };
    var pick = function () {
      rowsOn = showing === "all" ? all : all.filter(function (r) {
        return showing === "gone" ? r[2] !== KIND.working && r[2] !== KIND.idle : r[2] === KIND[showing];
      });
    };
    var choose = document.getElementById("fleet-sats-show");
    var sortBy = function (key) {
      desc = key === sortKey ? !desc : !!DESC_FIRST[key];
      sortKey = key;
      at = 0;
      all.sort(compare);
      pick();
      satHeads.forEach(function (th) {
        var b = th.querySelector("button");
        b.setAttribute("aria-pressed", String(th.getAttribute("data-key") === key));
        b.setAttribute("aria-sort", th.getAttribute("data-key") === key ? (desc ? "descending" : "ascending") : "none");
      });
      render();
    };
    sats.load = function () {
      if (all || loading) return;
      loading = true;
      PAGE = Number(satTable.getAttribute("data-page")) || PAGE;   // the rows a page shows: the server's own count
      fetch(satTable.getAttribute("data-src"), { credentials: "same-origin" })
        .then(function (r) { if (!r.ok) throw new Error(String(r.status)); return r.json(); })
        .then(function (doc) {
          all = doc.rows;
          satHeads.forEach(function (th) {   // the headings become sort buttons once every row is here
            var key = th.getAttribute("data-key"), button = document.createElement("button");
            button.type = "button";
            button.id = "fleet-sats-sort-" + key;
            button.textContent = th.textContent;
            button.setAttribute("aria-pressed", String(key === sortKey));
            th.textContent = "";
            th.appendChild(button);
            button.addEventListener("click", function () { sortBy(key); });
          });
          prev.addEventListener("click", function () { at = Math.max(0, at - PAGE); render(); satTable.scrollIntoView({ block: "nearest" }); });
          next.addEventListener("click", function () { at = Math.min(rowsOn.length - 1, at + PAGE); render(); satTable.scrollIntoView({ block: "nearest" }); });
          if (choose) {
            choose.hidden = false;
            choose.addEventListener("click", function (e) {
              var b = e.target.closest("button");
              if (!b) return;
              showing = b.getAttribute("data-show");
              at = 0;
              choose.querySelectorAll("button").forEach(function (o) { o.setAttribute("aria-pressed", String(o === b)); });
              pick();
              render();
            });
          }
          all.sort(compare);
          pick();
          render();
        })
        .catch(function (e) { state.satsError = String(e); })   // the server's first rows and the CSV stay
        .then(function () { loading = false; });
    };
  }

  // the tab the address names (or the first), once everything above is set up
  if (tabs.length) {
    show((location.hash || "").slice(1));
    window.addEventListener("hashchange", function () { show((location.hash || "").slice(1)); });
  }
})();

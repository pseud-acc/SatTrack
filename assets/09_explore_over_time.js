// The Explore pages' Over time tab (D-109, History mock round 6; app/core/explore_over_time.py). Draws, from the
// figures in the pane's data-ot attribute (a rows measure, Launches by rocket, is drawn in the HTML; this moves the
// keyboard between its years): the stacked yearly shares (every real year, straight joins), dashed decade
// lines, the labels on the right (wide screens), the labelled totals strip with its peak and latest year, the hover
// card (pointer, tap, or focus and the arrow keys) and the small charts per group. Redrawn at the drawing's own width
// (so text keeps its size on a phone) when the tab opens, a measure chip is pressed or the width changes. The tab can
// be opened by address: ?view=over-time. Colours are the tokens' categorical palette, by class (assets/08_explore_over_time.css).
// Text from the data is set with textContent or escaped.
(function () {
  "use strict";

  var NS = "http://www.w3.org/2000/svg";
  var fmt = function (v) { return Math.round(v).toLocaleString("en-GB"); };
  var pct = function (part, whole) {
    if (!whole) return "0%";
    var x = part / whole;
    return (x > 0 && x < 0.005 ? "<1" : String(Math.round(x * 100))) + "%";
  };
  var escT = function (s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); };

  function figures(box) {
    if (box._ot === undefined) { try { box._ot = JSON.parse(box.getAttribute("data-ot")); } catch (e) { box._ot = null; } }
    return box._ot;
  }
  function measure(box) {
    var d = figures(box), key = box.getAttribute("data-m") || d.measures[0].key;
    for (var i = 0; i < d.measures.length; i++) if (d.measures[i].key === key) return d.measures[i];
    return d.measures[0];
  }
  function colour(m, k) { return m.others && k === m.series.length - 1 ? "x-ot-co" : "x-ot-c" + (k + 1); }
  function yearLabel(d, i) { return d.years[i] + (i === d.years.length - 1 && d.part ? " " + d.part : ""); }

  // ------------------------------------------------------------------ the main chart
  function draw(box) {
    var d = figures(box), svg = box.querySelector("svg.x-ot-svg");
    if (!d || !svg) return;
    var W = Math.round(svg.parentNode.clientWidth);
    if (W <= 0) return;   // the pane is hidden: drawn when it is shown
    var m = measure(box), n = d.years.length - 1, i0 = m.i0, narrow = W < 600;
    var lw = narrow ? 2 : 4, rw = narrow ? 4 : 240, top = 8, H1 = narrow ? 250 : 320, gap = 30, H2 = narrow ? 62 : 74;
    var bot = narrow ? 58 : 22, H = top + H1 + gap + H2 + bot;
    var tot = m.total, x = function (i) { return lw + (W - lw - rw) * (i - i0) / Math.max(n - i0, 1); };
    var y = function (v, i) { return top + H1 * (tot[i] ? v / tot[i] : 0); };
    var cum = d.years.map(function () { return 0; }), s = "";
    var lay = m.series.map(function (row) {
      var lo = cum.slice(); cum = cum.map(function (v, i) { return v + row[i]; }); return [lo, cum.slice()];
    });
    lay.forEach(function (l, k) {
      var a = [], b = [];
      for (var i = i0; i <= n; i++) { a.push(x(i).toFixed(1) + "," + y(l[1][i], i).toFixed(1)); b.unshift(x(i).toFixed(1) + "," + y(l[0][i], i).toFixed(1)); }
      s += '<path class="x-ot-band ' + colour(m, k) + '" d="M' + a.join("L") + "L" + b.join("L") + 'Z"/>';
    });
    // the totals strip: its own labelled chart
    var t0 = top + H1 + gap, tmax = Math.max.apply(null, tot.concat([1])), ty = function (v) { return t0 + H2 - H2 * v / tmax; }, tp = [];
    for (var i = i0; i <= n; i++) tp.push(x(i).toFixed(1) + "," + ty(tot[i]).toFixed(1));
    var pk = d.years.indexOf(m.peak.year);
    s += '<path class="x-ot-tarea" d="M' + x(i0) + "," + (t0 + H2) + "L" + tp.join("L") + "L" + x(n) + "," + (t0 + H2) + 'Z"/>';
    s += '<path class="x-ot-tline" d="M' + tp.join("L") + '"/>';
    s += '<line class="x-ot-base" x1="' + lw + '" x2="' + (W - rw) + '" y1="' + (t0 + H2) + '" y2="' + (t0 + H2) + '"/>';
    s += '<text class="x-ot-lb" x="' + (lw + 2) + '" y="' + (t0 - 8) + '">' + escT(m.total_label) + ", each year</text>";
    var latestText = m.flow || !d.part ? fmt(tot[n]) + " in " + yearLabel(d, n) : fmt(tot[n]) + " " + m.now;
    var peakText = pk === n ? "" : "peak " + fmt(tmax) + " in " + d.years[pk];
    s += '<circle class="x-ot-dot" cx="' + x(n) + '" cy="' + ty(tot[n]) + '" r="3"/>';
    if (pk !== n) s += '<circle class="x-ot-dot" cx="' + x(pk) + '" cy="' + ty(tmax) + '" r="3"/>';
    if (narrow) {   // under the axis, one line each, so they never meet
      var ly = t0 + H2 + 38;
      if (peakText) { s += '<text class="x-ot-lbm" x="' + lw + '" y="' + ly + '">' + escT(peakText.charAt(0).toUpperCase() + peakText.slice(1)) + "</text>"; ly += 16; }
      s += '<text class="x-ot-lbm" x="' + lw + '" y="' + ly + '">' + escT(latestText + (pk === n ? ", the highest" : "")) + "</text>";
    } else {
      if (pk !== n) s += '<text class="x-ot-lbm" x="' + (x(pk) - 8) + '" y="' + (ty(tmax) + 4) + '" text-anchor="end">' + escT(peakText) + "</text>";
      s += '<text class="x-ot-lbm" x="' + (x(n) + 8) + '" y="' + (ty(tot[n]) + 4) + '">' + escT(latestText) + "</text>";
    }
    // decade lines, dashed, over both charts; years under the strip
    for (var dec = 1960; dec <= d.years[n]; dec += 10) {
      var di = d.years.indexOf(dec); if (di < i0) continue;
      var xi = x(di).toFixed(1);
      s += '<line class="x-ot-dec" x1="' + xi + '" x2="' + xi + '" y1="' + top + '" y2="' + (t0 + H2) + '"/>';
      if (!(narrow && dec % 20)) s += '<text class="x-ot-ax" x="' + xi + '" y="' + (t0 + H2 + 17) + '" text-anchor="middle">' + dec + "</text>";
    }
    // the labels at the latest year, pushed apart so none overlap (wide screens; the key below serves both)
    if (!narrow) {
      // only the groups with a figure in the latest year: no "0 0%" (owner, 22 Dec 2026)
      var labs = m.series.map(function (row, k) { return { k: k, y: y((lay[k][0][n] + lay[k][1][n]) / 2, n) }; })
        .filter(function (o) { return m.series[o.k][n] > 0; });
      var step = 18, last = -99, floor = top + H1 - 4;
      labs.forEach(function (o) { o.ly = Math.max(o.y, last + step); last = o.ly; });   // down, apart
      for (var j = labs.length - 1, lim = floor; j >= 0; j--) { labs[j].ly = Math.min(labs[j].ly, lim); lim = labs[j].ly - step; }   // then up from the foot
      labs.forEach(function (o) {
        var row = m.series[o.k], x0 = x(n) + 8, c = colour(m, o.k);
        s += '<path class="x-ot-lead ' + c + '" d="M' + (x(n) + 1) + "," + o.y.toFixed(1) + "L" + x0 + "," + o.ly.toFixed(1) + '"/>';
        s += '<rect class="x-ot-swr ' + c + '" x="' + (x0 + 3) + '" y="' + (o.ly - 5).toFixed(1) + '" width="10" height="10" rx="2"/>';
        s += '<text class="x-ot-lb" x="' + (x0 + 20) + '" y="' + (o.ly + 4).toFixed(1) + '">' + escT(name(d, m, o.k))
          + ' <tspan class="x-ot-lbm">' + pct(row[n], tot[n]) + " · " + fmt(row[n]) + "</tspan></text>";
      });
    }
    s += '<line class="x-ot-guide" x1="0" x2="0" y1="' + top + '" y2="' + (t0 + H2) + '" visibility="hidden"/>';
    svg.setAttribute("viewBox", "0 0 " + W + " " + H);
    svg.setAttribute("width", W);
    svg.setAttribute("height", H);
    svg.innerHTML = s;
    svg._f = { m: m, x: x, i0: i0, n: n, W: W, lw: lw, rw: rw };
    var names = [];
    m.series.forEach(function (row, k) { if (row[n] > 0) names.push(name(d, m, k) + " " + pct(row[n], tot[n]) + " (" + fmt(row[n]) + ")"); });
    svg.setAttribute("aria-label", "Share of " + m.unit + ", each year " + d.years[i0] + " to " + yearLabel(d, n)
      + ", with the total underneath. In " + yearLabel(d, n) + ": " + names.join("; ") + ". Use the arrow keys to step through the years.");
    if (box._cur != null) show(box, box._cur);
  }
  function name(d, m, k) { return m.others && k === m.series.length - 1 ? d.labels[d.labels.length - 1] : d.labels[k]; }

  function show(box, i) {
    var d = figures(box), svg = box.querySelector("svg.x-ot-svg"), f = svg && svg._f, tip = box.querySelector(".x-ot-tip");
    if (!f || !tip) return;
    i = Math.max(f.i0, Math.min(f.n, i));
    box._cur = i;
    var m = f.m, gx = f.x(i), g = svg.querySelector(".x-ot-guide");
    g.setAttribute("x1", gx); g.setAttribute("x2", gx); g.setAttribute("visibility", "visible");
    tip.textContent = "";
    var head = document.createElement("b"); head.textContent = yearLabel(d, i); tip.appendChild(head);
    m.series.forEach(function (row, k) {
      if (!row[i]) return;   // a group with nothing that year has no row
      var r = document.createElement("div"), a = document.createElement("span"), b = document.createElement("span"), sw = document.createElement("i");
      r.className = "x-ot-tr"; sw.className = "x-ot-sw " + colour(m, k);
      a.appendChild(sw); a.appendChild(document.createTextNode(name(d, m, k)));
      b.textContent = fmt(row[i]) + " · " + pct(row[i], m.total[i]);
      r.appendChild(a); r.appendChild(b); tip.appendChild(r);
    });
    var t = document.createElement("div"), ta = document.createElement("span"), tb = document.createElement("span");
    t.className = "x-ot-tr x-ot-ttot"; ta.textContent = m.total_label; tb.textContent = fmt(m.total[i]);
    t.appendChild(ta); t.appendChild(tb); tip.appendChild(t);
    tip.hidden = false;
    var wrap = svg.parentNode, px = gx * svg.getBoundingClientRect().width / f.W, w = tip.offsetWidth;
    tip.style.left = Math.max(0, px + 14 + w > wrap.clientWidth ? px - w - 14 : px + 14) + "px";
    tip.style.top = "10px";
  }
  function hide(box) {
    box._cur = null;
    var tip = box.querySelector(".x-ot-tip"), g = box.querySelector(".x-ot-guide");
    if (tip) tip.hidden = true;
    if (g) g.setAttribute("visibility", "hidden");
  }
  function indexAt(svg, e) {
    var f = svg._f, r = svg.getBoundingClientRect(), vx = (e.clientX - r.left) * f.W / r.width;
    return Math.round(f.i0 + (vx - f.lw) / (f.W - f.lw - f.rw) * (f.n - f.i0));
  }

  // ------------------------------------------------------------------ the small charts
  function sparks(box) {
    var d = figures(box), m = measure(box), host = box.querySelector('.x-ot-sm[data-m="' + m.key + '"]');
    if (!host) return;
    host.querySelectorAll("svg.x-ot-spark").forEach(function (svg) {
      var k = Number(svg.getAttribute("data-g")), arr = m.series[k], W = Math.round(svg.clientWidth);
      if (!arr || W <= 0) return;
      var H = 52, max = Math.max.apply(null, arr.concat([1])), N = arr.length;
      var x = function (i) { return 2 + (W - 4) * i / (N - 1); }, y = function (v) { return H - 3 - (H - 8) * v / max; };
      var c = "x-ot-c" + (k + 1), s = "", pts = arr.map(function (v, i) { return x(i).toFixed(1) + "," + y(v).toFixed(1); });
      for (var dec = 1960; dec <= d.years[N - 1]; dec += 10) { var xi = x(d.years.indexOf(dec)).toFixed(1); s += '<line class="x-ot-dec" x1="' + xi + '" x2="' + xi + '" y1="2" y2="' + (H - 3) + '"/>'; }
      s += '<path class="x-ot-sarea ' + c + '" d="M' + x(0) + "," + (H - 3) + "L" + pts.join("L") + "L" + x(N - 1) + "," + (H - 3) + 'Z"/>';
      s += '<path class="x-ot-sline ' + c + '" d="M' + pts.join("L") + '"/>';
      s += '<line class="x-ot-guide" y1="2" y2="' + (H - 3) + '" visibility="hidden"/><circle class="x-ot-sdot ' + c + '" r="3" visibility="hidden"/>';
      svg.setAttribute("viewBox", "0 0 " + W + " " + H); svg.setAttribute("height", H); svg.innerHTML = s;
      svg._s = { x: x, y: y, arr: arr, N: N, W: W };
    });
  }
  function sparkAt(box, svg, i) {
    var d = figures(box), s = svg._s; if (!s) return;
    i = Math.max(0, Math.min(s.N - 1, i)); svg._i = i;
    var g = svg.querySelector(".x-ot-guide"), dot = svg.querySelector(".x-ot-sdot"), out = svg.parentNode.querySelector(".x-ot-sc");
    g.setAttribute("x1", s.x(i)); g.setAttribute("x2", s.x(i)); g.setAttribute("visibility", "visible");
    dot.setAttribute("cx", s.x(i)); dot.setAttribute("cy", s.y(s.arr[i])); dot.setAttribute("visibility", "visible");
    if (out._dflt == null) out._dflt = out.textContent;
    out.textContent = yearLabel(d, i) + ": " + fmt(s.arr[i]);
    out.classList.add("x-ot-on");
  }
  function sparkHide(svg) {
    svg._i = null;
    var out = svg.parentNode.querySelector(".x-ot-sc");
    svg.querySelectorAll(".x-ot-guide, .x-ot-sdot").forEach(function (e) { e.setAttribute("visibility", "hidden"); });
    if (out && out._dflt != null) { out.textContent = out._dflt; out.classList.remove("x-ot-on"); }
  }

  // ------------------------------------------------------------------ the rows (Launches by rocket)
  // Drawn in the page's HTML (explore_over_time._rows); each year cell carries the shared Explore tooltip (data-tip,
  // assets/09_explore.js). One tab stop per row: left and right move between the row's years, up and down to the
  // nearest year with a value in the next row, Home and End to the row's first and last year.
  function rowKey(box, e) {
    var cell = e.target;
    if (!cell || !cell.classList || !cell.classList.contains("x-ot-rh")) return;
    var row = cell.closest(".x-ot-rr"), rows = [].slice.call(row.parentNode.querySelectorAll(".x-ot-rr[data-r]"));
    var cells = function (r) { return [].slice.call(r.querySelectorAll("rect.x-ot-rh")); };
    var mine = cells(row), j = mine.indexOf(cell), r = rows.indexOf(row), next = null;
    if (e.key === "ArrowLeft") next = mine[j - 1];
    else if (e.key === "ArrowRight") next = mine[j + 1];
    else if (e.key === "Home") next = mine[0];
    else if (e.key === "End") next = mine[mine.length - 1];
    else if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      var other = rows[r + (e.key === "ArrowUp" ? -1 : 1)], y = Number(cell.getAttribute("data-y"));
      if (other) next = cells(other).reduce(function (best, c) {
        return !best || Math.abs(Number(c.getAttribute("data-y")) - y) < Math.abs(Number(best.getAttribute("data-y")) - y) ? c : best;
      }, null);
      if (other) e.preventDefault();   // stay on the chart at the first and last row instead of scrolling
    }
    if (!next) return;
    e.preventDefault();
    cells(row).forEach(function (c) { c.setAttribute("tabindex", "-1"); });
    cells(next.closest(".x-ot-rr")).forEach(function (c) { c.setAttribute("tabindex", "-1"); });
    next.setAttribute("tabindex", "0");
    next.focus();
  }

  // ------------------------------------------------------------------ wiring
  function paint(box) { draw(box); sparks(box); }

  function setMeasure(box, key) {
    box.setAttribute("data-m", key);
    box.querySelectorAll("[data-m]").forEach(function (el) {
      if (el.classList.contains("x-ot-chip")) el.setAttribute("aria-pressed", el.getAttribute("data-m") === key ? "true" : "false");
      else el.hidden = el.getAttribute("data-m").split(" ").indexOf(key) < 0;   // a list: the chart and small charts of the stacked measures
    });
    hide(box);
    paint(box);
  }

  // the switch between a page's sets of charts (Missions: by mission, by operator type): one shown at a time, the
  // measure picked carries over, and "Get this data" and the address follow
  function setBy(btn) {
    var pane = btn.closest(".x-tabpane"), from = pane.querySelector(".x-ot:not([hidden])"), to = document.getElementById(btn.getAttribute("data-by"));
    if (!to || !from || to === from) return;
    var key = measure(from).key;
    pane.querySelectorAll(".x-ot-by button").forEach(function (b) { b.setAttribute("aria-pressed", b === btn ? "true" : "false"); });
    hide(from); from.hidden = true; to.hidden = false;
    setMeasure(to, key);
    var a = document.querySelector("a.x-databtn[data-over-href]");
    if (a) {
      var was = a.getAttribute("data-over-href"), now = was.replace(/breakdown=[^&]*/, "breakdown=" + btn.getAttribute("data-breakdown"));
      a.setAttribute("data-over-href", now);
      if (a.getAttribute("href") === was) a.setAttribute("href", now);
    }
    if (!window.history || !history.replaceState) return;
    var url = new URL(location.href);
    if (btn.previousElementSibling) url.searchParams.set("by", "operator-type"); else url.searchParams.delete("by");
    if (url.href !== location.href) history.replaceState(history.state, "", url.href);
  }
  document.addEventListener("click", function (e) {
    var b = e.target.closest ? e.target.closest(".x-ot-by button[data-by]") : null;
    if (b) setBy(b);
  });

  function mount(box) {
    if (box._otMounted || !figures(box)) return;
    box._otMounted = true;
    var svg = box.querySelector("svg.x-ot-svg");
    var mouse = function (e) { return e.pointerType === "mouse"; };
    svg.addEventListener("pointermove", function (e) { if (svg._f) show(box, indexAt(svg, e)); });
    svg.addEventListener("pointerdown", function (e) { if (svg._f) show(box, indexAt(svg, e)); });
    svg.addEventListener("pointerleave", function (e) { if (mouse(e)) hide(box); });
    svg.addEventListener("blur", function () { hide(box); });
    svg.addEventListener("keydown", function (e) {
      var f = svg._f; if (!f) return;
      var cur = box._cur == null ? f.n : box._cur, next = null;
      if (e.key === "ArrowLeft") next = box._cur == null ? f.n : cur - 1;
      else if (e.key === "ArrowRight") next = box._cur == null ? f.n : cur + 1;
      else if (e.key === "Home") next = f.i0;
      else if (e.key === "End") next = f.n;
      else if (e.key === "Escape") { hide(box); return; }
      if (next != null) { e.preventDefault(); show(box, next); }
    });
    box.addEventListener("keydown", function (e) { rowKey(box, e); });
    box.addEventListener("click", function (e) {
      var chip = e.target.closest ? e.target.closest("button.x-ot-chip") : null;
      if (chip && box.contains(chip)) setMeasure(box, chip.getAttribute("data-m"));
    });
    box.querySelectorAll("svg.x-ot-spark").forEach(function (sp) {
      var at = function (e) { var r = sp.getBoundingClientRect(); if (sp._s) sparkAt(box, sp, Math.round(((e.clientX - r.left) * sp._s.W / r.width - 2) / (sp._s.W - 4) * (sp._s.N - 1))); };
      sp.addEventListener("pointermove", at);
      sp.addEventListener("pointerdown", at);
      sp.addEventListener("pointerleave", function (e) { if (mouse(e)) sparkHide(sp); });
      sp.addEventListener("blur", function () { sparkHide(sp); });
      sp.addEventListener("keydown", function (e) {
        if (!sp._s) return;
        var cur = sp._i == null ? sp._s.N - 1 : sp._i;
        if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); sparkAt(box, sp, sp._i == null ? cur : cur + (e.key === "ArrowLeft" ? -1 : 1)); }
        else if (e.key === "Escape") sparkHide(sp);
      });
    });
    // a tap outside the chart closes a card opened by touch
    document.addEventListener("pointerdown", function (e) {
      if (!box.isConnected) return;
      if (!svg.contains(e.target)) hide(box);
      box.querySelectorAll("svg.x-ot-spark").forEach(function (sp) { if (!sp.contains(e.target)) sparkHide(sp); });
    });
    var lastW = 0;
    if (window.ResizeObserver) {
      new ResizeObserver(function () {
        var w = Math.round(svg.parentNode.clientWidth);
        if (w > 0 && w !== lastW) { lastW = w; paint(box); }
      }).observe(svg.parentNode);
    }
    paint(box);
    // the tab by address: ?view=over-time
    if (/[?&]view=over-time(&|$)/.test(location.search)) {
      var pane = box.closest(".x-tabpane"), tab = pane && document.getElementById(pane.getAttribute("aria-labelledby"));
      if (tab && tab.getAttribute("aria-selected") !== "true") tab.click();
      var by = /[?&]by=operator-type(&|$)/.test(location.search) && box.id === "ot-operators" && document.getElementById("ot-operators-by");
      if (by) setBy(by);
    }
  }

  // the tab row keeps the address in step: ?view=over-time while Over time is open (assets/09_explore.js switches the panes)
  document.addEventListener("click", function (e) {
    var tab = e.target.closest ? e.target.closest(".x-tabrow button[role=tab]") : null;
    if (!tab || !window.history || !history.replaceState) return;
    var over = /-over$/.test(tab.id), url = new URL(location.href);
    if (over) url.searchParams.set("view", "over-time"); else { url.searchParams.delete("view"); url.searchParams.delete("by"); }
    var second = over && document.querySelector('.x-ot-by button[data-by="ot-operators"][aria-pressed="true"]');
    if (second) url.searchParams.set("by", "operator-type");
    if (url.href !== location.href) history.replaceState(history.state, "", url.href);
    var pane = document.getElementById(tab.getAttribute("aria-controls")), box = pane && pane.querySelector(".x-ot:not([hidden])");
    if (box) window.requestAnimationFrame(function () { paint(box); });
  });

  function scan() { document.querySelectorAll(".x-ot[data-ot]").forEach(mount); }
  new MutationObserver(scan).observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener("DOMContentLoaded", scan);
})();

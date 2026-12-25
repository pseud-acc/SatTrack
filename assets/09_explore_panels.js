// The Over time tabs drawn as stacked panels on one year axis (Orbits, Space junk, Re-entries in numbers,
// Constellations, Satellite systems; app/core/explore_panels.py, the owner's final picks of 25 Dec 2026).
// From the figures in each chart's data-pn attribute it draws, at the chart's own width (so text keeps its size on a
// phone): one or more panels (stacked areas or columns, as counts or shares; lines; a mirror of added and came down; a
// totals strip) sharing one year axis and one hover line; the key under the chart reads out the year pointed at,
// tapped or chosen with the arrow keys (the latest year otherwise), and is as tall as its tallest year so nothing below
// moves. Numbered break-up marks open a bubble on hover, focus or tap. Measure chips switch views stacked in one grid
// cell (no layout shift). Small charts (svg.x-pn-spark) read out a year in their caption.
// Text from the data is escaped.
(function () {
  "use strict";

  var fmt = function (v) { return Math.round(v).toLocaleString("en-GB"); };
  var pc = function (a, b) { if (!b) return "0%"; var x = a / b; return (x > 0 && x < 0.005 ? "<1" : String(Math.round(100 * x))) + "%"; };
  var kfmt = function (v) { return v >= 1000 ? (v / 1000).toLocaleString("en-GB", { maximumFractionDigits: 1 }) + "k" : String(Math.round(v)); };
  var esc = function (s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var nice = function (v) { var p = Math.pow(10, Math.floor(Math.log10(Math.max(v, 1)))); var ms = [1, 2, 3, 4, 5, 6, 8, 10]; for (var k = 0; k < ms.length; k++) if (ms[k] * p >= v) return ms[k] * p; return 10 * p; };
  var sum = function (a) { var s = 0; for (var i = 0; i < a.length; i++) s += a[i] || 0; return s; };
  var mouse = function (e) { return !e || e.pointerType === "mouse"; };

  function data(el, attr) {
    if (el._pn === undefined) {
      try { el._pn = JSON.parse(el.getAttribute(attr)); } catch (e) { el._pn = null; }
      // each panel's total per year, once: the key reads it before the chart is first drawn (a hidden tab)
      if (el._pn && el._pn.panels) el._pn.panels.forEach(function (p) { p.tot = el._pn.years.map(function (_, i) { return sum(p.series.map(function (s) { return s.v[i]; })); }); });
    }
    return el._pn;
  }
  function ylab(d, i) { return d.years[i] + (i === d.years.length - 1 && d.part ? " " + d.part : ""); }

  // ------------------------------------------------------------------ the key: the year's figures, once
  function keyHtml(d, i) {
    var show = d.keyPanels ? d.panels.filter(function (_, k) { return d.keyPanels.indexOf(k) >= 0; }) : d.panels;
    var row = function (p) {
      var out = p.series.filter(function (s) { return s.v[i] != null && (s.v[i] > 0 || p.type === "lines" || p.series.length > 1); }).map(function (s) {
        var name = s.href ? '<a href="' + esc(s.href) + '">' + esc(s.n) + "</a>" : esc(s.n);
        return '<span><i class="x-pn-sw" style="background:' + s.c + '"></i>' + name + " <b>" + (p.pct ? Math.round(s.v[i]) + "%" : fmt(s.v[i])) + "</b>"
          + (p.both ? " " + pc(s.v[i], p.tot[i]) : "") + "</span>";
      }).join("") + (p.totLabel ? "<span>" + esc(p.totLabel) + " <b>" + fmt(p.tot[i]) + "</b></span>" : "");
      return out || "<span>none</span>";
    };
    var h = '<div class="x-pn-kg"><span class="x-pn-ky">' + esc(ylab(d, i)) + "</span>" + (show.length === 1 ? row(show[0]) : "") + "</div>";
    if (show.length > 1) h += show.map(function (p) { return '<div class="x-pn-kg">' + (p.series.length > 1 ? '<span class="x-pn-kp">' + esc(p.short || p.title) + "</span>" : "") + row(p) + "</div>"; }).join("");
    (d.notes || []).forEach(function (nt) { if (nt.y === d.years[i]) h += '<div class="x-pn-kg"><span>' + nt.n + " · " + esc(nt.t) + "</span></div>"; });
    return h;
  }

  // ------------------------------------------------------------------ the chart
  function draw(box) {
    var d = data(box, "data-pn"), svg = box.querySelector("svg.x-pn-svg"), key = box.querySelector(".x-pn-key");
    if (!d || !svg) return;
    var W = Math.round(svg.parentNode.clientWidth);
    if (W <= 0) return;   // hidden: drawn when shown
    var LAST = d.years.length - 1, i0 = d.i0 || 0, narrow = W < 560, PS = d.panels;
    var L = 44, R = narrow ? 10 : (d.R || 150), T0 = d.notes && d.notes.length ? 54 : 4, gap = 30, B = 22, n = LAST - i0 + 1;
    var step = (W - L - R) / n, x = function (i) { return L + step * (i - i0 + 0.5); }, bw = Math.max(1, step * (n > 30 ? 0.8 : 0.7));
    var o = [], under = [], top = T0, topOf = null;
    var val = function (p, s, i) { return p.pct ? Math.round(s.v[i]) + "%" : fmt(s.v[i]); };
    var axis = function (y, label) { o.push('<line class="x-pn-grid" x1="' + L + '" x2="' + (W - R) + '" y1="' + y + '" y2="' + y + '"/><text class="x-pn-ax" x="' + (L - 6) + '" y="' + (y + 4) + '" text-anchor="end">' + label + "</text>"); };
    var spread = function (ls, lo, hi, gapPx) {   // labels at least gapPx apart, kept between lo and hi
      ls.sort(function (a, b) { return a.m - b.m; }); var pv = -1e9;
      ls.forEach(function (l) { l.p = Math.max(l.m, pv + gapPx); pv = l.p; });
      var ov = ls.length ? ls[ls.length - 1].p - hi : 0;
      if (ov > 0) { var nx = 1e9; for (var q = ls.length - 1; q >= 0; q--) { ls[q].p = Math.min(ls[q].p - ov, nx - gapPx); nx = ls[q].p; } }
      ls.forEach(function (l) { l.p = Math.max(l.p, lo); });
    };
    PS.forEach(function (p, pi) {
      var h = narrow ? (p.hn || Math.round(p.h * 0.8)) : p.h, y0 = top + (p.title ? 34 : 8), y1 = y0 + h, share = p.mode === "share";
      var title = narrow && p.tn ? p.tn : p.title;
      if (title) o.push('<text class="x-pn-pt" x="' + (L - 40) + '" y="' + (top + 13) + '">' + esc(title) + "</text>");
      if (p.type === "mirror") {
        var up = p.series[0], dn = p.series[1];
        var mu = nice(Math.max.apply(null, up.v.slice(i0).concat([1]))), md = nice(Math.max.apply(null, dn.v.slice(i0).concat([1])));
        var k = h / (mu + md), z = y0 + mu * k;
        o.push('<text class="x-pn-ax" x="' + (L - 6) + '" y="' + (y0 + 4) + '" text-anchor="end">' + kfmt(mu) + '</text><text class="x-pn-ax" x="' + (L - 6) + '" y="' + y1 + '" text-anchor="end">' + kfmt(md) + '</text><text class="x-pn-ax" x="' + (L - 6) + '" y="' + (z + 4) + '" text-anchor="end">0</text>');
        for (var i = i0; i <= LAST; i++) {
          var a = up.v[i] * k, b = dn.v[i] * k;
          if (a) o.push('<rect x="' + (x(i) - bw / 2) + '" y="' + (z - a) + '" width="' + bw + '" height="' + a + '" fill="' + up.c + '"/>');
          if (b) o.push('<rect x="' + (x(i) - bw / 2) + '" y="' + z + '" width="' + bw + '" height="' + b + '" fill="' + dn.c + '"/>');
        }
        o.push('<line class="x-pn-zero" x1="' + L + '" x2="' + (W - R) + '" y1="' + z + '" y2="' + z + '"/>');
        if (!narrow) o.push('<text class="x-pn-el" x="' + (W - R + 8) + '" y="' + (z - 8) + '" fill="' + up.c + '">' + esc(up.n) + '</text><text class="x-pn-el" x="' + (W - R + 8) + '" y="' + (z + 18) + '" fill="' + dn.c + '">' + esc(dn.n) + "</text>");
        if (pi === 0) topOf = function (i) { return z - up.v[i] * k; };
      } else if (p.type === "lines") {
        var all = []; p.series.forEach(function (s) { s.v.slice(i0).forEach(function (v) { if (v != null) all.push(v); }); });
        var tp = p.pct ? 100 : (p.max || nice(Math.max.apply(null, all.concat([1])))), y = function (v) { return y1 - h * v / tp; };
        [0, 0.5, 1].forEach(function (f) { axis(y(tp * f), p.pct ? Math.round(100 * f) + "%" : kfmt(tp * f)); });
        var ends = [];
        p.series.forEach(function (s) {
          var dd = "", on = false;
          for (var i = i0; i <= LAST; i++) { var v = s.v[i]; if (v == null) { on = false; continue; } dd += (on ? "L" : "M") + x(i).toFixed(1) + "," + y(v).toFixed(1); on = true; }
          o.push('<path d="' + dd + '" fill="none" stroke="' + s.c + '" stroke-width="' + (s.thick ? 3 : 2) + '"/>');
          if (s.v[LAST] != null) ends.push({ s: s, m: y(s.v[LAST]) });
        });
        if (!narrow) {
          spread(ends, y0, y1, 15);
          ends.forEach(function (e) {
            var t = '<text class="x-pn-el" x="' + (x(LAST) + 8) + '" y="' + (e.p + 4) + '" fill="' + e.s.c + '">' + esc(e.s.n) + ' <tspan class="x-pn-ev">' + val(p, e.s, LAST) + "</tspan></text>";
            o.push(e.s.href ? '<a href="' + esc(e.s.href) + '">' + t + "</a>" : t);
          });
        }
      } else if (p.type === "strip") {   // a totals strip: the whole, its peak and the latest year
        var tv = p.series[0].v, mx = Math.max.apply(null, tv.slice(i0).concat([1])), ys = function (v) { return y1 - (h - 6) * v / mx; }, pts = [];
        for (var i = i0; i <= LAST; i++) pts.push(x(i).toFixed(1) + "," + ys(tv[i]).toFixed(1));
        o.push('<path class="x-pn-sarea" d="M' + x(i0) + "," + y1 + "L" + pts.join("L") + "L" + x(LAST) + "," + y1 + 'Z"/><path class="x-pn-sline" d="M' + pts.join("L") + '"/>');
        o.push('<circle class="x-pn-sdot" cx="' + x(LAST) + '" cy="' + ys(tv[LAST]) + '" r="3"/>');
        if (!narrow) o.push('<text class="x-pn-sl" x="' + (x(LAST) + 8) + '" y="' + (ys(tv[LAST]) + 4) + '">' + fmt(tv[LAST]) + " " + esc(p.now || "now") + "</text>");
      } else {   // "bars" (stacked columns) or "stack" (stacked areas), as counts or shares
        var mxs = share ? 1 : (p.max || nice(Math.max.apply(null, p.tot.slice(i0).concat([1])))), yv = function (v) { return y1 - h * v / mxs; };
        [0, 0.5, 1].forEach(function (f) { axis(yv(mxs * f), share ? Math.round(100 * f) + "%" : kfmt(mxs * f)); });
        var base = d.years.map(function () { return 0; }), mids = [];
        p.series.forEach(function (s) {
          var v = d.years.map(function (_, i) { var t = s.v[i] || 0; return share ? (p.tot[i] ? t / p.tot[i] : 0) : t; });
          if (p.type === "bars") {
            for (var i = i0; i <= LAST; i++) if (v[i] > 0) o.push('<rect x="' + (x(i) - bw / 2) + '" y="' + yv(base[i] + v[i]) + '" width="' + bw + '" height="' + Math.max(0.5, h * v[i] / mxs) + '" fill="' + s.c + '"/>');
          } else {
            var dd = "";
            for (var i = i0; i <= LAST; i++) dd += (i === i0 ? "M" : "L") + x(i).toFixed(1) + "," + yv(base[i] + v[i]).toFixed(1);
            for (var j = LAST; j >= i0; j--) dd += "L" + x(j).toFixed(1) + "," + yv(base[j]).toFixed(1);
            o.push('<path d="' + dd + 'Z" fill="' + s.c + '" fill-opacity=".9"/>');
          }
          mids.push({ s: s, m: yv(base[LAST] + v[LAST] / 2), on: v[LAST] > 0 || p.type === "bars" });
          for (var q = 0; q < d.years.length; q++) base[q] += v[q];
        });
        if (pi === 0) topOf = function (i) { return yv(base[i]); };
        if (!narrow && p.series.length > 1 && !p.nolabels) {
          var ls = mids.filter(function (m) { return m.on; });
          spread(ls, y0, y1, 16);
          ls.forEach(function (l) { o.push('<rect x="' + (W - R + 10) + '" y="' + (l.p - 5) + '" width="9" height="9" rx="2" fill="' + l.s.c + '"/><text class="x-pn-el x-pn-fg" x="' + (W - R + 24) + '" y="' + (l.p + 4) + '">' + esc(l.s.n) + "</text>"); });
        }
      }
      top = y1 + gap;
    });
    var yB = top - gap, span = LAST - i0, every = span > 40 ? (narrow ? 20 : 10) : span > 14 ? (narrow ? 10 : 5) : (narrow ? 2 : 1);
    for (var i = i0; i <= LAST; i++) if (span <= 14 ? (i - i0) % every === 0 : d.years[i] % every === 0) {
      o.push('<text class="x-pn-ax" x="' + x(i) + '" y="' + (yB + 16) + '" text-anchor="middle">' + d.years[i] + "</text>");
      if (span > 14) under.push('<line class="x-pn-dec" x1="' + x(i) + '" x2="' + x(i) + '" y1="' + T0 + '" y2="' + yB + '"/>');
    }
    if (d.notes && d.notes.length && topOf) o.push(marks(d, x, T0, topOf));
    o.push('<line class="x-pn-guide" y1="' + T0 + '" y2="' + yB + '" style="display:none"/>');
    var H = yB + B;
    svg.setAttribute("viewBox", "0 0 " + W + " " + H); svg.setAttribute("height", H); svg.innerHTML = under.join("") + o.join("");
    svg._f = { x: x, i0: i0, n: LAST, W: W };
    if (key) {   // as tall as its tallest year: pointing at years never moves what is below
      key.style.minHeight = ""; var mh = 0;
      for (var k2 = i0; k2 <= LAST; k2++) { key.innerHTML = keyHtml(d, k2); mh = Math.max(mh, Math.ceil(key.getBoundingClientRect().height)); }
      key.style.minHeight = mh + "px"; key.innerHTML = keyHtml(d, box._cur == null ? LAST : box._cur);
    }
  }

  // numbered break-up marks: each a focusable button whose bubble names the break-up
  function marks(d, x, T, topOf) {
    var last = [];
    return d.notes.map(function (nt) {
      var i = d.years.indexOf(nt.y); if (i < 0) return "";
      var px = x(i), r = 0; while (last[r] != null && px - last[r] < 24) r++; last[r] = px;
      var cy = T - 17 - r * 23;
      return '<line class="x-pn-nline" x1="' + px + '" x2="' + px + '" y1="' + (cy + 11) + '" y2="' + topOf(i) + '"/>'
        + '<g class="x-pn-nmk" tabindex="0" role="button" data-n="' + nt.n + '" aria-label="' + esc("Break-up " + nt.n + ", " + nt.y + ": " + nt.t) + '">'
        + '<circle cx="' + px + '" cy="' + cy + '" r="11"/><text x="' + px + '" y="' + (cy + 4) + '" text-anchor="middle">' + nt.n + "</text></g>";
    }).join("");
  }
  var openMk = null;
  function mkShow(g) {
    var box = g.closest(".x-pn-chart"), tip = box && box.querySelector(".x-pn-tip"), d = box && data(box, "data-pn"); if (!tip || !d) return;
    if (openMk && openMk !== g) mkHide();
    var nt = d.notes.filter(function (z) { return String(z.n) === g.getAttribute("data-n"); })[0]; if (!nt) return;
    openMk = g; g.classList.add("x-pn-on");
    tip.innerHTML = "<b>" + esc(nt.y) + "</b>" + nt.lines.map(function (l) { return "<span>" + esc(l) + "</span>"; }).join("");
    tip.classList.add("x-pn-ntip"); tip.hidden = false;
    var wr = tip.parentNode.getBoundingClientRect(), r = g.getBoundingClientRect(), tw = tip.offsetWidth, cx = r.left + r.width / 2 - wr.left;
    tip.style.left = Math.max(0, Math.min(wr.width - tw, cx - tw / 2)) + "px"; tip.style.top = (r.bottom - wr.top + 6) + "px";
  }
  function mkHide() {
    if (!openMk) return;
    var box = openMk.closest(".x-pn-chart"), tip = box && box.querySelector(".x-pn-tip");
    openMk.classList.remove("x-pn-on"); if (tip) { tip.hidden = true; tip.classList.remove("x-pn-ntip"); } openMk = null;
  }
  var mkOf = function (e) { return e.target && e.target.closest ? e.target.closest(".x-pn-nmk") : null; };
  document.addEventListener("pointerover", function (e) { var g = mkOf(e); if (g) mkShow(g); });
  document.addEventListener("pointerout", function (e) { var g = mkOf(e); if (g && mouse(e) && !g.contains(e.relatedTarget)) mkHide(); });
  document.addEventListener("focusin", function (e) { var g = mkOf(e); if (g) mkShow(g); else if (openMk && !(e.target.closest && e.target.closest(".x-pn-tip"))) mkHide(); });
  document.addEventListener("click", function (e) { var g = mkOf(e); if (g) mkShow(g); else if (!(e.target.closest && e.target.closest(".x-pn-tip"))) mkHide(); });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") mkHide();
    var g = mkOf(e); if (g && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); mkShow(g); }
  });

  // ------------------------------------------------------------------ the hover line and the key
  function show(box, i) {
    var svg = box.querySelector("svg.x-pn-svg"), f = svg && svg._f, d = data(box, "data-pn"), key = box.querySelector(".x-pn-key");
    if (!f) return;
    i = Math.max(f.i0, Math.min(f.n, i)); box._cur = i;
    var g = svg.querySelector(".x-pn-guide"); if (g) { g.setAttribute("x1", f.x(i)); g.setAttribute("x2", f.x(i)); g.style.display = ""; }
    if (key) key.innerHTML = keyHtml(d, i);
  }
  function hide(box) {
    var svg = box.querySelector("svg.x-pn-svg"), d = data(box, "data-pn"), key = box.querySelector(".x-pn-key"); box._cur = null;
    var g = svg && svg.querySelector(".x-pn-guide"); if (g) g.style.display = "none";
    if (key && d && svg && svg._f) key.innerHTML = keyHtml(d, d.years.length - 1);
  }
  function at(box, e) {
    var svg = box.querySelector("svg.x-pn-svg"), f = svg._f; if (!f) return;
    var r = svg.getBoundingClientRect(), px = (e.clientX - r.left) * f.W / r.width, best = f.i0, bd = 1e9;
    for (var i = f.i0; i <= f.n; i++) { var dd = Math.abs(f.x(i) - px); if (dd < bd) { bd = dd; best = i; } }
    show(box, best);
  }
  function mountChart(box) {
    if (box._mounted) return; box._mounted = true;
    var svg = box.querySelector("svg.x-pn-svg"); if (!svg) return;
    svg.addEventListener("pointermove", function (e) { if (!mkOf(e)) at(box, e); });
    svg.addEventListener("pointerdown", function (e) { if (!mkOf(e)) at(box, e); });
    svg.addEventListener("pointerleave", function (e) { if (mouse(e)) hide(box); });
    svg.addEventListener("blur", function () { hide(box); });
    svg.addEventListener("keydown", function (e) {
      var f = svg._f; if (!f || e.target !== svg) return;
      var cur = box._cur == null ? f.n : box._cur, next = null;
      if (e.key === "ArrowLeft") next = box._cur == null ? f.n : cur - 1;
      else if (e.key === "ArrowRight") next = box._cur == null ? f.n : cur + 1;
      else if (e.key === "Home") next = f.i0;
      else if (e.key === "End") next = f.n;
      else if (e.key === "Escape") { hide(box); return; }
      if (next != null) { e.preventDefault(); show(box, next); }
    });
    document.addEventListener("pointerdown", function (e) { if (box.isConnected && !svg.contains(e.target)) hide(box); });
    var lastW = 0;
    var redraw = function () { var w = Math.round(svg.parentNode.clientWidth); if (w > 0 && w !== lastW) { lastW = w; draw(box); } };
    if (window.ResizeObserver) new ResizeObserver(redraw).observe(svg.parentNode);
    redraw();
  }

  // ------------------------------------------------------------------ small charts: the caption reads out a year
  function drawSpark(sp) {
    var s = data(sp, "data-sp"); if (!s) return;
    var W = Math.round(sp.clientWidth); if (W <= 0) return;
    var H = 52, N = s.v.length - 1, i0 = s.i0 || 0, x = function (i) { return W * (i - i0) / Math.max(1, N - i0); };
    var m = Math.max.apply(null, s.v.slice(i0).concat([1])), y = function (t) { return H - 2 - (H - 6) * t / m; }, dd = "", pk = i0;
    for (var i = i0; i <= N; i++) { dd += (i === i0 ? "M" : "L") + x(i).toFixed(1) + "," + y(s.v[i]).toFixed(1); if (s.v[i] > s.v[pk]) pk = i; }
    var dec = ""; for (var j = i0; j <= N; j++) if (s.years[j] % 10 === 0) dec += '<line class="x-pn-dec" x1="' + x(j) + '" x2="' + x(j) + '" y1="0" y2="' + H + '"/>';
    sp.setAttribute("viewBox", "0 0 " + W + " " + H);
    sp.innerHTML = dec + '<path d="' + dd + "L" + x(N) + "," + H + "L" + x(i0) + "," + H + 'Z" fill="' + s.c + '" opacity=".3"/><path d="' + dd + '" fill="none" stroke="' + s.c + '" stroke-width="1.6"/>'
      + '<circle cx="' + x(pk) + '" cy="' + y(s.v[pk]) + '" r="2.6" fill="' + s.c + '" class="x-pn-pk"/><circle class="x-pn-hd" r="2.6" style="display:none"/>';
    sp._x = x; sp._y = y; sp._W = W;
  }
  function sparkAt(sp, i) {
    var s = data(sp, "data-sp"), N = s.v.length - 1, cap = sp.parentNode.querySelector(".x-pn-sc"), hd = sp.querySelector(".x-pn-hd");
    if (!sp._x) return; i = Math.max(s.i0 || 0, Math.min(N, i)); sp._i = i;
    cap.textContent = s.years[i] + (i === N && s.part ? " " + s.part : "") + ": " + fmt(s.v[i]);
    hd.setAttribute("cx", sp._x(i)); hd.setAttribute("cy", sp._y(s.v[i])); hd.style.display = "";
  }
  function sparkHide(sp) {
    var s = data(sp, "data-sp"), cap = sp.parentNode.querySelector(".x-pn-sc"), hd = sp.querySelector(".x-pn-hd");
    sp._i = null; if (cap && s) cap.textContent = s.cap; if (hd) hd.style.display = "none";
  }
  function mountSpark(sp) {
    if (sp._mounted) return; sp._mounted = true;
    var s = data(sp, "data-sp"); if (!s) return;
    var pick = function (e) { var r = sp.getBoundingClientRect(), i0 = s.i0 || 0, N = s.v.length - 1; sparkAt(sp, Math.round(i0 + (e.clientX - r.left) / r.width * (N - i0))); };
    sp.addEventListener("pointermove", pick); sp.addEventListener("pointerdown", pick);
    sp.addEventListener("pointerleave", function (e) { if (mouse(e)) sparkHide(sp); });
    sp.addEventListener("blur", function () { sparkHide(sp); });
    sp.addEventListener("keydown", function (e) {
      var N = s.v.length - 1, cur = sp._i == null ? N : sp._i;
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); sparkAt(sp, sp._i == null ? cur : cur + (e.key === "ArrowLeft" ? -1 : 1)); }
      else if (e.key === "Escape") sparkHide(sp);
    });
    document.addEventListener("pointerdown", function (e) { if (sp.isConnected && !sp.contains(e.target)) sparkHide(sp); });
    var lastW = 0, redraw = function () { var w = Math.round(sp.clientWidth); if (w > 0 && w !== lastW) { lastW = w; drawSpark(sp); } };
    if (window.ResizeObserver) new ResizeObserver(redraw).observe(sp);
    redraw();
  }

  // ------------------------------------------------------------------ measure chips: views stacked in one cell
  document.addEventListener("click", function (e) {
    var chip = e.target.closest ? e.target.closest("button.x-pn-chip") : null; if (!chip) return;
    var root = chip.closest(".x-pn-views"); if (!root) return;
    var v = chip.getAttribute("data-v");
    root.querySelectorAll("button.x-pn-chip").forEach(function (b) { b.setAttribute("aria-pressed", b === chip ? "true" : "false"); });
    root.querySelectorAll(".x-pn-v").forEach(function (el) {
      var off = el.getAttribute("data-v") !== v;
      el.classList.toggle("x-pn-off", off);
      if (off) el.setAttribute("aria-hidden", "true"); else el.removeAttribute("aria-hidden");
    });
  });


  // ------------------------------------------------------------------ caveats behind a small ⓘ (the Fleets bubbles'
  // behaviour, static/pages/fleets.js): a click or tap pins it open (again to close), hovering shows it on a desktop,
  // Escape or a click elsewhere closes it; placed under the ⓘ, inside the window
  var pinned = null;
  var popOf = function (b) { return document.getElementById(b.getAttribute("aria-controls")); };
  function openInfo(b) {
    var pop = popOf(b); if (!pop) return;
    pop.hidden = false; b.setAttribute("aria-expanded", "true");
    var r = b.getBoundingClientRect(), vw = document.documentElement.clientWidth, w = pop.offsetWidth;
    pop.style.left = Math.max(8, Math.min(vw - w - 8, r.left + r.width / 2 - w / 2)) + "px";
    pop.style.top = (r.bottom + 6) + "px";
  }
  function closeInfo(b) { var pop = popOf(b); if (pop) pop.hidden = true; b.setAttribute("aria-expanded", "false"); if (pinned === b) pinned = null; }
  function mountInfo(b) {
    if (b._mounted) return; b._mounted = true;
    var pop = popOf(b); if (!pop) return;
    b.hidden = false; pop.hidden = true; pop.classList.add("x-pn-pop-on");
    var leaving = null;
    b.addEventListener("click", function (e) { e.stopPropagation(); if (pinned === b) { closeInfo(b); return; } if (pinned) closeInfo(pinned); pinned = b; openInfo(b); });
    b.addEventListener("mouseenter", function () { clearTimeout(leaving); if (!pinned) openInfo(b); });
    b.addEventListener("mouseleave", function () { clearTimeout(leaving); if (!pinned) leaving = setTimeout(function () { if (!pinned && !pop.matches(":hover") && !b.matches(":hover")) closeInfo(b); }, 150); });
    pop.addEventListener("mouseleave", function () { if (!pinned) closeInfo(b); });
    pop.addEventListener("click", function (e) { e.stopPropagation(); });
  }
  var openInfos = function () { return document.querySelectorAll('button.x-pn-info[aria-expanded="true"]'); };
  document.addEventListener("click", function () { if (pinned) closeInfo(pinned); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") openInfos().forEach(function (b) { closeInfo(b); b.focus(); }); });
  window.addEventListener("scroll", function () { openInfos().forEach(closeInfo); }, { passive: true });

  function scan() {
    document.querySelectorAll("button.x-pn-info").forEach(mountInfo);
    document.querySelectorAll(".x-pn-chart[data-pn]").forEach(mountChart);
    document.querySelectorAll("svg.x-pn-spark[data-sp]").forEach(mountSpark);
    // the tab by address: ?view=over-time (assets/09_explore_over_time.js keeps the address in step)
    if (/[?&]view=over-time(&|$)/.test(location.search)) {
      document.querySelectorAll(".x-pn").forEach(function (p) {
        if (p._viewed) return; p._viewed = true;
        var pane = p.closest(".x-tabpane"), tab = pane && document.getElementById(pane.getAttribute("aria-labelledby"));
        if (tab && tab.getAttribute("aria-selected") !== "true") tab.click();
      });
    }
  }
  new MutationObserver(scan).observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener("DOMContentLoaded", scan);
})();

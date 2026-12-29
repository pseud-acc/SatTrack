// The Explore landing's main chart (D-109; app/core/explore_landing.py): a guide line and a card with a year's figures
// on hover or tap, and the left and right arrow keys (Home, End) once the chart has the focus. The figures are the
// chart's own (its data-lc attribute, drawn by the server); the card is built with textContent only.
(function () {
  "use strict";

  var fmt = function (v) { return Number(v).toLocaleString("en-GB"); };

  function data(box) {
    if (!box._lc) { try { box._lc = JSON.parse(box.getAttribute("data-lc")); } catch (e) { box._lc = null; } }
    return box._lc;
  }

  function visibleSvg(box) {
    var all = box.querySelectorAll("svg.x-lc-svg");
    for (var i = 0; i < all.length; i++) if (all[i].getBoundingClientRect().width > 0) return all[i];
    return null;
  }

  function row(card, cls, label, value, extra) {
    var r = document.createElement("div"); r.className = "x-lc-r" + (extra ? " " + extra : "");
    var a = document.createElement("span");
    if (cls) { var sw = document.createElement("i"); sw.className = "x-sw x-" + cls; a.appendChild(sw); }
    a.appendChild(document.createTextNode(label));
    var b = document.createElement("span"); b.textContent = fmt(value);
    r.appendChild(a); r.appendChild(b); card.appendChild(r);
  }

  function show(box, i) {
    var d = data(box), svg = visibleSvg(box), card = box.querySelector(".x-lc-card");
    if (!d || !svg || !card) return;
    var n = d.rows.length;
    i = Math.max(0, Math.min(n - 1, i));
    box._i = i;
    var vb = svg.viewBox.baseVal, x0 = Number(svg.getAttribute("data-x0")), x1 = Number(svg.getAttribute("data-x1"));
    var vx = x0 + (x1 - x0) * i / Math.max(n - 1, 1);
    box.querySelectorAll(".x-lc-guide").forEach(function (g) { g.setAttribute("visibility", "hidden"); });
    var guide = svg.querySelector(".x-lc-guide");
    guide.setAttribute("x1", vx); guide.setAttribute("x2", vx); guide.setAttribute("visibility", "visible");
    var year = d.first + i, r = d.rows[i], kinds = ["w", "i", "r", "d"];
    card.textContent = "";
    var head = document.createElement("b");
    head.textContent = i === n - 1 ? year + ", to date" : "End of " + year;
    card.appendChild(head);
    for (var k = 0; k < 4; k++) row(card, kinds[k], d.labels[k], r[k]);
    row(card, "", "in orbit", r[0] + r[1] + r[2] + r[3], "x-lc-tot");
    row(card, "down", d.down, r[4]);
    if (d.notes[String(year)]) { var em = document.createElement("em"); em.textContent = d.notes[String(year)]; card.appendChild(em); }
    card.hidden = false;
    var scale = svg.getBoundingClientRect().width / vb.width, px = vx * scale, w = card.offsetWidth;
    card.style.left = (px + 14 + w > box.clientWidth ? Math.max(0, px - w - 14) : px + 14) + "px";
  }

  function hide(box) {
    var card = box.querySelector(".x-lc-card");
    if (card) card.hidden = true;
    box.querySelectorAll(".x-lc-guide").forEach(function (g) { g.setAttribute("visibility", "hidden"); });
  }

  function indexAt(box, e) {
    var d = data(box), svg = visibleSvg(box);
    if (!d || !svg) return null;
    var rect = svg.getBoundingClientRect(), vb = svg.viewBox.baseVal;
    var vx = (e.clientX - rect.left) / rect.width * vb.width;
    var x0 = Number(svg.getAttribute("data-x0")), x1 = Number(svg.getAttribute("data-x1"));
    return Math.round((vx - x0) / (x1 - x0) * (d.rows.length - 1));
  }

  function onPointer(e) {
    var box = e.target.closest ? e.target.closest(".x-lc-chart") : null;
    if (!box) {
      document.querySelectorAll(".x-lc-chart").forEach(function (b) { if (b !== document.activeElement) hide(b); });
      return;
    }
    var i = indexAt(box, e);
    if (i !== null) show(box, i);
  }
  document.addEventListener("pointermove", onPointer);
  document.addEventListener("pointerdown", onPointer);

  document.addEventListener("keydown", function (e) {
    var box = e.target.classList && e.target.classList.contains("x-lc-chart") ? e.target : null;
    if (!box) return;
    var d = data(box);
    if (!d) return;
    var n = d.rows.length, i = box._i === undefined ? n - 1 : box._i;
    if (e.key === "ArrowLeft") i -= 1;
    else if (e.key === "ArrowRight") i += 1;
    else if (e.key === "Home") i = 0;
    else if (e.key === "End") i = n - 1;
    else if (e.key === "Escape") { hide(box); return; }
    else return;
    e.preventDefault();
    show(box, i);
  });
  document.addEventListener("focusin", function (e) {
    var box = e.target.classList && e.target.classList.contains("x-lc-chart") ? e.target : null;
    if (box) show(box, box._i === undefined ? data(box).rows.length - 1 : box._i);
  });
  document.addEventListener("focusout", function (e) {
    if (e.target.classList && e.target.classList.contains("x-lc-chart")) hide(e.target);
  });
})();

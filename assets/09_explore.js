// Explore views (D-059): fills each [data-st-fragment] element with the server-drawn view, and
// shows a chart's figures on hover or tap. The fragments are same-origin, drawn by app/core/explore_render.py.
(function () {
  "use strict";

  function fill(el) {
    if (el.dataset.stLoaded) return;
    el.dataset.stLoaded = "1";
    fetch(el.dataset.stFragment, { credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error(String(r.status)); return r.text(); })
      .then(function (text) { el.innerHTML = text; el.querySelectorAll(".x-rx-list").forEach(rxList); el.querySelectorAll(".x-rx-ev2").forEach(rxGlobe); el.querySelectorAll(".x-rx-glow").forEach(rxGlow); el.querySelectorAll(".x-cp-ev").forEach(cpPage); el.querySelectorAll(".x-oc-ev").forEach(ocPage); })
      .catch(function () { el.textContent = "This view could not be loaded."; });
  }

  function scan() { document.querySelectorAll("[data-st-fragment]").forEach(fill); }
  new MutationObserver(scan).observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener("DOMContentLoaded", scan);

  // An Explore page's Now and Over time tabs (D-109, app/core/explore_ui.py): shown as buttons only once a page has
  // an Over time view; a tab shows its pane and hides the other
  document.addEventListener("click", function (e) {
    var tab = e.target.closest ? e.target.closest(".x-tabrow button[role=tab]") : null;
    if (!tab) return;
    tab.closest(".x-xtabs").querySelectorAll("button[role=tab]").forEach(function (b) {
      var on = b === tab;
      b.setAttribute("aria-selected", on ? "true" : "false");
      b.classList.toggle("x-on", on);
      var pane = document.getElementById(b.getAttribute("aria-controls"));
      if (pane) pane.hidden = !on;
    });
    // the "Get this data" button opens the data of the view shown (app/core/explore_ui.py tab_row)
    var data = tab.closest(".x-tabrow").querySelector("a.x-databtn[data-over-href]");
    if (data) data.setAttribute("href", data.getAttribute(/-over$/.test(tab.id) ? "data-over-href" : "data-now-href"));
  });

  // FAQ: a topic heading opens and closes its questions
  document.addEventListener("click", function (e) {
    var head = e.target.closest ? e.target.closest(".x-thead") : null;
    if (!head) return;
    var open = head.closest(".x-topic").classList.toggle("x-open");
    head.setAttribute("aria-expanded", open ? "true" : "false");
  });

  // FAQ: "Open all" opens every topic and answer (so the browser's page search reaches them); again to close
  document.addEventListener("click", function (e) {
    var btn = e.target.closest ? e.target.closest(".x-openall") : null;
    if (!btn) return;
    var open = btn.getAttribute("aria-pressed") !== "true";
    var page = btn.closest(".x-faqpage");
    page.querySelectorAll(".x-topic").forEach(function (t) {
      t.classList.toggle("x-open", open);
      t.querySelector(".x-thead").setAttribute("aria-expanded", open ? "true" : "false");
    });
    page.querySelectorAll("details.x-qa").forEach(function (d) { d.open = open; });
    btn.setAttribute("aria-pressed", open ? "true" : "false");
    btn.textContent = open ? "Close all" : "Open all";
  });

  // Re-entries view (D-075): a switch button sets its panel's data-rx-<key> to its value; the CSS shows what that
  // value selects (assets/08_explore_reentries.css). Only the pressed state and one attribute change.
  document.addEventListener("click", function (e) {
    var btn = e.target.closest ? e.target.closest("button[data-rx-key]") : null;
    if (!btn) return;
    var group = btn.closest(".x-rx-group");
    if (!group) return;
    group.setAttribute("data-rx-" + btn.getAttribute("data-rx-key"), btn.getAttribute("data-rx-val"));
    // every switch for this key in the panel (land or sea repeats its switch in each of its two versions)
    group.querySelectorAll('button[data-rx-key="' + btn.getAttribute("data-rx-key") + '"]').forEach(function (b) {
      b.setAttribute("aria-pressed", b.getAttribute("data-rx-val") === btn.getAttribute("data-rx-val") ? "true" : "false");
    });
    if (group.classList.contains("x-rx-list")) { group.removeAttribute("data-rx-limit"); rxList(group); }
  });

  // The Events page's globe and list (Events > Re-entered objects). Its module is loaded here, on demand; it reads
  // the records the page carries (script#rx-ev-data).
  function rxGlobe(box) {
    if (box.dataset.stGlobe || !box.dataset.cesium) return;
    box.dataset.stGlobe = "1";
    import("/static/viewer/reentry_globe.js").then(function (m) { return m.mount(box); })
      .catch(function (e) { window.sattrackReentryGlobe = { error: String(e) }; var w = box.querySelector(".x-rx-gwait"); if (w) w.textContent = "The page could not load its globe and list."; });
  }

  // Events > Close passes (design round 19): its module is loaded here, on demand; it reads /data/close_passes.json
  function cpPage(box) {
    if (box.dataset.stGlobe) return;
    box.dataset.stGlobe = "1";
    import("/static/viewer/close_passes.js").then(function (m) { return m.mount(box); })
      .catch(function (e) { window.sattrackClosePasses = { error: String(e) }; var w = box.querySelector(".x-cp-wait"); if (w) w.textContent = "The page could not load its globe and list."; });
  }

  // Events > Orbit changes (design rounds 23-24): its module is loaded here, on demand; it reads
  // /data/recent_manoeuvres.json or /data/history/<id>.json (app/core/orbit_history.py)
  function ocPage(box) {
    if (box.dataset.stGlobe) return;
    box.dataset.stGlobe = "1";
    import("/static/viewer/orbit_changes.js").then(function (m) { return m.mount(box); })
      .catch(function (e) { window.sattrackOrbitChanges = { error: String(e) }; var w = box.querySelector(".x-cp-wait"); if (w) w.textContent = "The page could not load."; });
  }

  // Re-entries in numbers, over land or sea (B3): hover or tap the glow map for the places within data-r km. The map is
  // drawn on the Natural Earth projection of app/core/explore_reentries.py (proj): this is its inverse, by Newton's method.
  var NE_W = 1000, NE_SC = NE_W / (2 * 2.7354);
  function neY(phi) { var p2 = phi * phi, p4 = p2 * p2; return phi * (1.007226 + p2 * (0.015085 + p4 * (-0.044475 + 0.028874 * p2 - 0.005916 * p4))); }
  function neYd(phi) { var p2 = phi * phi, p4 = p2 * p2; return 1.007226 + p2 * (3 * 0.015085 + p4 * (7 * -0.044475 + 9 * 0.028874 * p2 - 11 * 0.005916 * p4)); }
  var NE_TOP = neY(84 * Math.PI / 180);
  function neInvert(x, y) {
    var X = (x - NE_W / 2) / NE_SC, Y = NE_TOP - y / NE_SC, phi = Y;
    for (var i = 0; i < 12; i++) phi -= (neY(phi) - Y) / neYd(phi);
    var p2 = phi * phi, p4 = p2 * p2, k = 0.8707 - 0.131979 * p2 + p4 * (-0.013791 + p4 * (0.003971 * p2 - 0.001529 * p4));
    var lon = X / k * 180 / Math.PI, lat = phi * 180 / Math.PI;
    return Math.abs(lon) > 180 || lat > 84 || lat < -75 ? null : [lon, lat];
  }
  function gcKm(a, b) {
    var r = Math.PI / 180, s = Math.sin((b[1] - a[1]) * r / 2), t = Math.sin((b[0] - a[0]) * r / 2);
    return 2 * 6371 * Math.asin(Math.min(1, Math.sqrt(s * s + Math.cos(a[1] * r) * Math.cos(b[1] * r) * t * t)));
  }
  function llText(lon, lat) { return Math.abs(lat).toFixed(0) + "°" + (lat >= 0 ? "N" : "S") + " " + Math.abs(lon).toFixed(0) + "°" + (lon >= 0 ? "E" : "W"); }
  var KIND = { P: ["payload", "payloads"], R: ["rocket body", "rocket bodies"], D: ["debris", "debris"] };
  function rxGlow(svg) {
    var places = JSON.parse(svg.getAttribute("data-places") || "[]"), R = Number(svg.getAttribute("data-r")) || 500;
    var pxkm = Number(svg.getAttribute("data-pxkm")) || 0.025, probe = svg.querySelector(".x-rx-probe"), vb = svg.viewBox.baseVal;
    function move(e) {
      var b = svg.getBoundingClientRect(), x = (e.clientX - b.left) / b.width * vb.width, y = (e.clientY - b.top) / b.height * vb.height;
      var ll = neInvert(x, y);
      if (!ll) { svg.removeAttribute("data-tip"); probe.setAttribute("r", 0); return; }
      var near = places.filter(function (p) { return gcKm(ll, p) <= R; });
      probe.setAttribute("cx", x); probe.setAttribute("cy", y); probe.setAttribute("r", R * pxkm);
      var head = "Within " + R + " km of " + llText(ll[0], ll[1]);
      if (!near.length) { svg.setAttribute("data-tip", "No places|" + head); return; }
      var sea = near.filter(function (p) { return !p[2]; }).length, coast = near.filter(function (p) { return p[3]; }).length, kinds = {};
      near.forEach(function (p) { kinds[p[4]] = (kinds[p[4]] || 0) + 1; });
      var share = near.length >= 10 ? Math.round(100 * sea / near.length) + "% over the sea (" + sea + " of " + near.length + "); " + coast + " near a coast"
        : "Too few for a sea share (fewer than 10)";
      svg.setAttribute("data-tip", near.length + " place" + (near.length === 1 ? "" : "s") + "|" + head + "|" + share + "|" +
        Object.keys(kinds).map(function (k) { return kinds[k] + " " + (KIND[k] ? KIND[k][kinds[k] === 1 ? 0 : 1] : k); }).join(" · "));
    }
    svg.addEventListener("pointermove", move);
    svg.addEventListener("pointerdown", move);
    svg.addEventListener("pointerleave", function () { probe.setAttribute("r", 0); svg.removeAttribute("data-tip"); });
  }

  // The re-entries list (D-075): every row is in the page; show those the type and "how" filters select, a page at a
  // time (40 on a laptop, 10 on a phone), with "Show more" and a count.
  function rxStep(group) { return group.clientWidth < 700 ? 10 : 40; }
  function rxList(group) {
    var type = group.getAttribute("data-rx-type") || "all", status = group.getAttribute("data-rx-status") || "all";
    var limit = parseInt(group.getAttribute("data-rx-limit"), 10) || rxStep(group);
    var match = 0, shown = 0;
    group.querySelectorAll("tr.x-rx-row").forEach(function (r) {
      var ok = (type === "all" || r.getAttribute("data-k") === type) && (status === "all" || r.getAttribute("data-h") === status);
      r.setAttribute("data-m", ok ? "1" : "0");
      if (ok) { match += 1; r.hidden = match > limit; if (!r.hidden) shown += 1; } else { r.hidden = true; }
    });
    group.dispatchEvent(new CustomEvent("x-rx-filtered"));
    var info = group.querySelector(".x-rx-shown"), more = group.querySelector(".x-rx-more");
    if (info) info.textContent = "Showing " + shown.toLocaleString("en-GB") + " of " + match.toLocaleString("en-GB") + ", newest first";
    if (more) more.hidden = shown >= match;
  }
  document.addEventListener("click", function (e) {
    var btn = e.target.closest ? e.target.closest(".x-rx-more") : null;
    if (!btn) return;
    var group = btn.closest(".x-rx-list");
    var limit = parseInt(group.getAttribute("data-rx-limit"), 10) || rxStep(group);
    group.setAttribute("data-rx-limit", String(limit + rxStep(group)));
    rxList(group);
  });

  // Re-entry forecasts (D-077): a dot on the map or a row of the timeline selects an object. Everything of that object
  // inside the group (its band and path on the map, its line under the map) gets x-fx-on; the rest lose it.
  function fxPick(el) {
    var group = el.closest(".x-fx-group");
    if (!group) return;
    var id = el.getAttribute("data-fx-pick");
    group.querySelectorAll("[data-fx-obj]").forEach(function (n) {
      n.classList.toggle("x-fx-on", n.getAttribute("data-fx-obj") === id);
    });
    group.querySelectorAll("[data-fx-pick]").forEach(function (n) {
      var on = n.getAttribute("data-fx-pick") === id;
      if (n.tagName.toLowerCase() === "button") n.setAttribute("aria-pressed", on ? "true" : "false");
      else n.classList.toggle("x-fx-sel", on);
    });
  }
  document.addEventListener("click", function (e) {
    var el = e.target.closest ? e.target.closest("[data-fx-pick]") : null;
    if (el) fxPick(el);
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Enter" && e.key !== " ") return;
    var el = e.target.closest ? e.target.closest("circle[data-fx-pick]") : null;
    if (el) { e.preventDefault(); fxPick(el); }
  });

  var tip = null;
  function tipFill(el) {
    if (!tip) { tip = document.createElement("div"); tip.id = "st-x-tip"; document.body.appendChild(tip); }
    tip.textContent = "";
    el.getAttribute("data-tip").split("|").forEach(function (part, i) {
      var node = document.createElement(i ? "span" : "b");
      node.textContent = part;
      tip.appendChild(node);
    });
    tip.hidden = false;
  }
  function tipPlace(cx, cy) {
    var x = cx + 14, y = cy + 14, r = tip.getBoundingClientRect();
    if (x + r.width > window.innerWidth - 8) x = cx - r.width - 10;
    if (y + r.height > window.innerHeight - 8) y = cy - r.height - 10;
    tip.style.left = Math.max(8, x) + "px";
    tip.style.top = Math.max(8, y) + "px";
  }
  function show(e) {
    var el = e.target.closest ? e.target.closest("[data-tip]") : null;
    if (!el) { if (tip && !tip._focus) tip.hidden = true; return; }
    tipFill(el);
    tip._focus = false;
    tipPlace(e.clientX, e.clientY);
  }
  document.addEventListener("pointermove", show);
  document.addEventListener("pointerdown", show);
  // keyboard focus on an element with a tooltip shows it too, by the element (Launches by rocket's year cells; Missions
  // and operators' strip and grid cells, D-114)
  // (a mouse click or a tap is not keyboard focus: its tooltip stays where the pointer put it)
  function tipByElement(el) { var r = el.getBoundingClientRect(); tipPlace(r.left + r.width / 2, r.bottom); }
  function tipKeyFocus(el) { try { return el.matches(":focus-visible"); } catch (err) { return true; } }
  document.addEventListener("focusin", function (e) {
    var el = e.target.closest ? e.target.closest("[data-tip]") : null;
    if (!el || !el.hasAttribute("tabindex") || !tipKeyFocus(el)) return;
    tipFill(el);
    tip._focus = el;
    tipByElement(el);
  });
  document.addEventListener("focusout", function () { if (tip && tip._focus) { tip.hidden = true; tip._focus = false; } });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && tip) tip.hidden = true; });
  document.addEventListener("scroll", function () {
    if (!tip) return;
    if (tip._focus && tip._focus === document.activeElement) tipByElement(tip._focus);   // focus scrolled the page: follow it
    else tip.hidden = true;
  }, true);
})();

// Explore views (D-059): fills each [data-st-fragment] element with the server-drawn view, and
// shows a chart's figures on hover or tap. The fragments are same-origin, drawn by app/core/explore_render.py.
(function () {
  "use strict";

  function fill(el) {
    if (el.dataset.stLoaded) return;
    el.dataset.stLoaded = "1";
    fetch(el.dataset.stFragment, { credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error(String(r.status)); return r.text(); })
      .then(function (text) { el.innerHTML = text; el.querySelectorAll(".x-rx-list").forEach(rxList); el.querySelectorAll(".x-rx-globe").forEach(rxGlobe); })
      .catch(function () { el.textContent = "This view could not be loaded."; });
  }

  function scan() { document.querySelectorAll("[data-st-fragment]").forEach(fill); }
  new MutationObserver(scan).observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener("DOMContentLoaded", scan);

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
    btn.parentNode.querySelectorAll("button[data-rx-key]").forEach(function (b) {
      b.setAttribute("aria-pressed", b === btn ? "true" : "false");
    });
    if (group.classList.contains("x-rx-list")) { group.removeAttribute("data-rx-limit"); rxList(group); }
  });

  // PREVIEW round 5: the Events page's globe (the element exists only in the design preview). Its module is loaded
  // here, on demand; it reads the list's rows and follows the list's filters ("x-rx-filtered", sent by rxList).
  function rxGlobe(box) {
    if (box.dataset.stGlobe || !box.dataset.cesium) return;
    box.dataset.stGlobe = "1";
    import("/static/viewer/reentry_globe.js").then(function (m) { return m.mount(box); })
      .catch(function (e) { window.sattrackReentryGlobe = { error: String(e) }; var w = box.querySelector(".x-rx-gwait"); if (w) w.textContent = "The globe could not load. The list below has the same objects."; });
  }

  // The re-entries list (D-075): every row is in the page; show those the type and "how" filters select, a page at a
  // time (40 on a laptop, 10 on a phone), with "Show more" and a count.
  function rxStep(group) { return group.clientWidth < 700 ? 10 : 40; }
  function rxList(group) {
    var type = group.getAttribute("data-rx-type") || "all", status = group.getAttribute("data-rx-status") || "all";
    var limit = parseInt(group.getAttribute("data-rx-limit"), 10) || rxStep(group);
    var match = 0, shown = 0;
    // PREVIEW round 5: a period in days (data-rx-period), counted back from the newest re-entry in the list
    // (data-rx-last), so "30 days" is never empty because the data is a few days old. Absent on today's pages.
    var days = parseInt(group.getAttribute("data-rx-period"), 10), last = group.getAttribute("data-rx-last"), since = null;
    if (days && last) since = new Date(Date.parse(last + "T00:00:00Z") - days * 86400000).toISOString().slice(0, 10);
    group.querySelectorAll("tr.x-rx-row").forEach(function (r) {
      var ok = (type === "all" || r.getAttribute("data-k") === type) && (status === "all" || r.getAttribute("data-h") === status)
        && (!since || (r.getAttribute("data-t") || "") > since);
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
  function show(e) {
    var el = e.target.closest ? e.target.closest("[data-tip]") : null;
    if (!el) { if (tip) tip.hidden = true; return; }
    if (!tip) { tip = document.createElement("div"); tip.id = "st-x-tip"; document.body.appendChild(tip); }
    tip.textContent = "";
    el.getAttribute("data-tip").split("|").forEach(function (part, i) {
      var node = document.createElement(i ? "span" : "b");
      node.textContent = part;
      tip.appendChild(node);
    });
    tip.hidden = false;
    var x = e.clientX + 14, y = e.clientY + 14, r = tip.getBoundingClientRect();
    if (x + r.width > window.innerWidth - 8) x = e.clientX - r.width - 10;
    if (y + r.height > window.innerHeight - 8) y = e.clientY - r.height - 10;
    tip.style.left = Math.max(8, x) + "px";
    tip.style.top = Math.max(8, y) + "px";
  }
  document.addEventListener("pointermove", show);
  document.addEventListener("pointerdown", show);
  document.addEventListener("scroll", function () { if (tip) tip.hidden = true; }, true);
})();

/* Look refresh (owner, 12 Dec 2026): the search box at the end of the top bar, on every page: where
   site-wide search will live. Today it finds satellites only: type a name or a catalogue (SATCAT) number, choose a
   result, and the tracker opens with that object selected (the tracker's own link, /sat_visualisation#v=1&sat=<number>;
   on the tracker itself the object is selected in place). It reads the tracker's search list (/data/search.json,
   app/core/search_index.py), fetched the first time the box is used, and matches as that list's box does
   (assets/07_search.js): a name anywhere, or a number from its start. On phones the box is behind an icon.
   Every data string goes in through textContent. */
(function () {
  "use strict";
  var MAX = 8, UNNAMED = "TBA - TO BE ASSIGNED", TYPES = { "PAYLOAD": "Payload", "ROCKET BODY": "Rocket body", "DEBRIS": "Debris" };
  var records = null, loading = null;

  function nameOf(r) {
    if (r.object_name === UNNAMED) return "Not yet named" + (r.object_id ? " (" + r.object_id + ")" : "");
    return r.object_name || "(no name)";
  }
  function load(src) {
    if (records || loading) return loading;
    loading = fetch(src, { credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (doc) {
        records = doc.records.map(function (r) {
          return { r: r, name: (nameOf(r) + " " + (r.object_id || "")).toLowerCase(), id: String(r.satcat_id) };
        });
      });
    loading.catch(function () { loading = null; });
    return loading;
  }
  function find(q) {
    var digits = /^\d+$/.test(q), out = [], total = 0;
    for (var i = 0; i < records.length; i++) {
      var x = records[i];
      if (digits ? x.id.indexOf(q) === 0 || x.name.indexOf(q) >= 0 : x.name.indexOf(q) >= 0) { if (out.length < MAX) out.push(x.r); total++; }
    }
    return { rows: out, total: total };
  }
  function open(id) {
    var v = window.sattrackViewer, globe = document.getElementById("globe");
    if (location.pathname === "/sat_visualisation" && v && v.ready && v.selectSatcat && globe && globe.offsetParent !== null) {
      v.selectSatcat(Number(id), { fly: true });
      return;
    }
    location.assign("/sat_visualisation#v=1&sat=" + Number(id));
    if (location.pathname === "/sat_visualisation") location.reload();   // only the hash changed: load it
  }

  function mount(el, pre) {
    pre = pre || "top-search";
    el.textContent = "";
    var src = el.getAttribute("data-src") || "/data/search.json";
    var opener = document.createElement("button");
    opener.type = "button"; opener.id = pre + "-open"; opener.className = "st-topsearch-open st-icon-btn";
    opener.setAttribute("aria-label", "Search"); opener.title = "Search"; opener.setAttribute("aria-expanded", "false");
    var field = document.createElement("div"); field.className = "st-topsearch-field";
    var input = document.createElement("input");
    input.type = "search"; input.id = pre + "-input"; input.className = "st-topsearch-input";
    input.placeholder = el.getAttribute("data-placeholder") || "Search satellites"; input.autocomplete = "off"; input.setAttribute("aria-label", "Search");
    input.setAttribute("role", "combobox"); input.setAttribute("aria-controls", pre + "-list");
    input.setAttribute("aria-expanded", "false"); input.setAttribute("aria-autocomplete", "list");
    var list = document.createElement("div");
    list.id = pre + "-list"; list.className = "st-topsearch-list"; list.setAttribute("role", "listbox");
    list.setAttribute("aria-label", "Satellites"); list.hidden = true;
    field.appendChild(input); field.appendChild(list);
    el.appendChild(opener); el.appendChild(field);
    var active = -1, timer = null;

    function show(on) { list.hidden = !on; input.setAttribute("aria-expanded", String(on)); if (!on) active = -1; }
    function note(text) {
      list.textContent = "";
      var n = document.createElement("div"); n.className = "st-topsearch-note"; n.textContent = text;
      list.appendChild(n); show(true);
    }
    function mark() {
      var rows = list.querySelectorAll(".st-search-row");
      for (var i = 0; i < rows.length; i++) {
        rows[i].classList.toggle("is-active", i === active);
        rows[i].setAttribute("aria-selected", String(i === active));
      }
      if (active >= 0 && rows[active]) { input.setAttribute("aria-activedescendant", rows[active].id); rows[active].scrollIntoView({ block: "nearest" }); }
      else input.removeAttribute("aria-activedescendant");
    }
    function render() {
      var q = input.value.trim().toLowerCase();
      if (!q) { show(false); return; }
      if (!records) { note("Loading the satellite list…"); return; }
      var found = find(q);
      list.textContent = "";
      if (!found.rows.length) { note("No satellite matches. Search by name or catalogue number."); return; }
      found.rows.forEach(function (r, i) {
        var b = document.createElement("button");
        b.type = "button"; b.className = "st-search-row"; b.id = pre + "-row-" + i; b.setAttribute("role", "option");
        b.dataset.id = String(r.satcat_id); b.tabIndex = -1;
        var n = document.createElement("span"); n.className = "st-search-name"; n.textContent = nameOf(r);
        var parts = ["SATCAT " + r.satcat_id];
        if (r.launch_year) parts.push(String(r.launch_year));
        parts.push(r.flag_space_station === 1 ? "Space station" : (TYPES[r.object_type] || "Unknown type"));
        if (r.operational_status) parts.push(r.operational_status);
        var m = document.createElement("span"); m.className = "st-search-meta"; m.textContent = parts.join(" · ");
        b.appendChild(n); b.appendChild(m); list.appendChild(b);
      });
      if (found.total > found.rows.length) {
        var more = document.createElement("div"); more.className = "st-topsearch-note";
        more.textContent = "Showing " + found.rows.length + " of " + found.total.toLocaleString() + ". Keep typing to narrow it.";
        list.appendChild(more);
      }
      active = 0; show(true); mark();
    }
    function close() {
      show(false); el.classList.remove("is-open"); opener.setAttribute("aria-expanded", "false");
    }
    function choose(id) { input.value = ""; close(); open(id); }

    input.addEventListener("focus", function () { load(src).then(render, function () { note("The satellite list couldn't load. Try again later."); }); });
    input.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(function () {
        var p = load(src);
        if (records) render(); else { render(); p.then(render, function () { note("The satellite list couldn't load. Try again later."); }); }
      }, 120);
    });
    input.addEventListener("keydown", function (e) {
      var rows = list.querySelectorAll(".st-search-row");
      if (e.key === "ArrowDown" && rows.length) { e.preventDefault(); active = (active + 1) % rows.length; mark(); }
      else if (e.key === "ArrowUp" && rows.length) { e.preventDefault(); active = (active + rows.length - 1) % rows.length; mark(); }
      else if (e.key === "Enter" && !list.hidden && rows[active]) { e.preventDefault(); choose(rows[active].dataset.id); }
      else if (e.key === "Escape") { close(); input.blur(); }
    });
    list.addEventListener("mousedown", function (e) { e.preventDefault(); });   // keep the box's focus while a row is pressed
    list.addEventListener("click", function (e) {
      var b = e.target.closest(".st-search-row");
      if (b) choose(b.dataset.id);
    });
    opener.addEventListener("click", function () {
      var on = !el.classList.contains("is-open");
      el.classList.toggle("is-open", on); opener.setAttribute("aria-expanded", String(on));
      if (on) input.focus(); else close();
    });
    document.addEventListener("click", function (e) { if (!el.contains(e.target)) close(); });
  }

  // Dash draws the top bar after this file runs, and again on a full page load only. The home page's hero has a second
  // box (#home-search, front-page refresh) that works the same way, with its own ids.
  // The pages the server writes in full (app/core/page_shell.py) have the box in their HTML already: mount it now.
  var seen = {};
  function check() {
    ["top-search", "home-search"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el && el !== seen[id]) { seen[id] = el; mount(el, id); }
    });
  }
  check();
  new MutationObserver(check).observe(document.documentElement, { childList: true, subtree: true });
})();

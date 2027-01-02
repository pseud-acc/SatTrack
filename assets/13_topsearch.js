/* The top bar's search box (look refresh, owner, 12 Dec 2026; minimalist redesign, D-121), on every page. It finds:
   - fleets: each constellation, satellite system and operator with a page on /fleets (choosing one opens that page),
     and Space stations (the tracker's filter);
   - satellites: by name or catalogue (SATCAT) number; choosing one opens the tracker with that object selected (the
     tracker's own link, /sat_visualisation#v=1&sat=<number>; on the tracker itself the object is selected in place);
   - pages: every page the bar, the footer and their pages lead to, by name or a few more words.
   The fleets and pages come with the page (the box's data-extra attribute, app/layouts/layout_navbar.py
   search_extras), so they show at once; the satellites are the tracker's search list (/data/search.json,
   app/core/search_index.py), fetched the first time the box is used, matched as that list's box does
   (assets/07_search.js): a name anywhere, or a number from its start. Results are grouped Fleets, Satellites,
   Pages, each group headed; the arrow keys move through all of them. Between 768 and 900 px and on phones the box is
   behind an icon. Every data string goes in through textContent. */
(function () {
  "use strict";
  var MAX = 8, MAX_FLEETS = 3, MAX_PAGES = 3, UNNAMED = "TBA - TO BE ASSIGNED", TYPES = { "PAYLOAD": "Payload", "ROCKET BODY": "Rocket body", "DEBRIS": "Debris" };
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
  function extrasOf(el) {
    var src = el.getAttribute("data-extra") || (document.getElementById("top-search") || el).getAttribute("data-extra");
    try {
      var doc = JSON.parse(src || "{}");
      return {
        fleets: (doc.fleets || []).map(function (f) { return { f: f, key: (f.name + " " + (f.words || "")).toLowerCase() }; }),
        suggest: doc.suggest || [],
        pages: (doc.pages || []).map(function (p) { return { f: p, key: (p.name + " " + (p.words || "")).toLowerCase() }; })
      };
    } catch (e) { return { fleets: [], pages: [], suggest: [] }; }
  }
  function findIn(list, q, max) {
    var starts = [], words = [], inside = [];
    for (var i = 0; i < list.length; i++) {
      var at = list[i].key.indexOf(q);
      if (at === 0) starts.push(list[i].f);
      else if (at > 0 && (" " + list[i].key).indexOf(" " + q) >= 0) words.push(list[i].f);
      else if (at > 0) inside.push(list[i].f);
    }
    // names that start with what was typed first, then a word that does ("iss" finds Space stations), then the rest
    return starts.concat(words, inside).slice(0, max);
  }
  function open(id) {
    if (window.sattrackDid) window.sattrackDid("satellite_opened_search");
    show(id);
  }
  function show(id) {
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
    // a shorter placeholder on the narrowest screens, where the long one is cut (owner's pick, 24 Dec 2026)
    var shortPh = el.getAttribute("data-placeholder-short");
    if (shortPh && window.matchMedia) {
      var narrow = window.matchMedia("(max-width: 360px)");
      var setPh = function () { input.placeholder = narrow.matches ? shortPh : (el.getAttribute("data-placeholder") || "Search satellites"); };
      setPh();
      if (narrow.addEventListener) narrow.addEventListener("change", setPh);
    }
    input.setAttribute("role", "combobox"); input.setAttribute("aria-controls", pre + "-list");
    input.setAttribute("aria-expanded", "false"); input.setAttribute("aria-autocomplete", "list");
    var list = document.createElement("div");
    list.id = pre + "-list"; list.className = "st-topsearch-list"; list.setAttribute("role", "listbox");
    list.hidden = true;
    field.appendChild(input); field.appendChild(list);
    el.appendChild(opener); el.appendChild(field);
    var active = -1, timer = null, empty = null, extras = extrasOf(el);
    list.setAttribute("aria-label", "Search results");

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
    function heading(text) {
      var h = document.createElement("div"); h.className = "st-topsearch-head"; h.setAttribute("role", "presentation");
      h.textContent = text; list.appendChild(h);
    }
    function row(i, name, meta, data) {
      var b = document.createElement("button");
      b.type = "button"; b.className = "st-search-row"; b.id = pre + "-row-" + i; b.setAttribute("role", "option");
      b.tabIndex = -1;
      for (var k in data) b.dataset[k] = data[k];
      var n = document.createElement("span"); n.className = "st-search-name"; n.textContent = name;
      var m = document.createElement("span"); m.className = "st-search-meta"; m.textContent = meta;
      b.appendChild(n); b.appendChild(m); list.appendChild(b);
    }
    function render() {
      var q = input.value.trim().toLowerCase();
      if (!q) {   // before anything is typed: the first suggestions (ISS, Hubble, Tiangong, Starlink, Space stations)
        list.textContent = "";
        if (!extras.suggest.length) { show(false); return; }
        heading("Suggestions");
        extras.suggest.forEach(function (x, k) { row(k, x.name, x.meta || "", x.href ? { href: x.href } : { id: x.id }); });
        active = -1; show(true); mark(); return;
      }
      var fleets = findIn(extras.fleets, q, MAX_FLEETS), pages = findIn(extras.pages, q, MAX_PAGES), i = 0;
      var found = records ? find(q) : { rows: [], total: 0 };
      list.textContent = "";
      if (fleets.length) {
        heading("Fleets");
        fleets.forEach(function (f) { row(i++, f.name, f.meta || "", { href: f.href }); });
      }
      if (found.rows.length || !records) heading("Satellites");
      if (!records) {
        var wait = document.createElement("div"); wait.className = "st-topsearch-note";
        wait.textContent = loadFailed ? "The satellite list couldn't load. Try again later." : "Loading the satellite list…";
        list.appendChild(wait);
      }
      found.rows.forEach(function (r) {
        var parts = ["SATCAT " + r.satcat_id];
        if (r.launch_year) parts.push(String(r.launch_year));
        parts.push(r.flag_space_station === 1 ? "Space station" : (TYPES[r.object_type] || "Unknown type"));
        if (r.operational_status) parts.push(r.operational_status);
        row(i++, nameOf(r), parts.join(" · "), { id: String(r.satcat_id) });
      });
      if (found.total > found.rows.length) {
        var more = document.createElement("div"); more.className = "st-topsearch-note";
        more.textContent = "Showing " + found.rows.length + " of " + found.total.toLocaleString() + " satellites. Keep typing to narrow it.";
        list.appendChild(more);
      }
      if (pages.length) {
        heading("Pages");
        pages.forEach(function (p) { row(i++, p.name, /^https?:/.test(p.href) ? "Opens in a new tab" : "Page", { href: p.href }); });
      }
      clearTimeout(empty);
      if (!i && records && window.sattrackDid) empty = setTimeout(function () { window.sattrackDid("search_empty"); }, 1500);   // once the typing has stopped
      if (!i && records) { note("Nothing matches. Search a satellite's name or catalogue number, a fleet or a page."); return; }
      active = i ? 0 : -1; show(true); mark();
    }
    function close() {
      show(false); el.classList.remove("is-open"); opener.setAttribute("aria-expanded", "false");
    }
    function choose(b) {
      input.value = ""; close();
      var href = b.dataset.href;
      if (!href) { open(b.dataset.id); return; }
      if (/^https?:/.test(href)) window.open(href, "_blank", "noopener");
      else location.assign(href);
    }

    var loadFailed = false;
    function draw() { if (document.activeElement === input) render(); }   // the list or the last letter can arrive after the focus has moved on
    function fetchThenRender() {
      var p = load(src);
      draw();
      if (!records) p.then(function () { loadFailed = false; draw(); }, function () { loadFailed = true; draw(); });
    }
    input.addEventListener("focus", fetchThenRender);
    input.addEventListener("input", function () { clearTimeout(timer); clearTimeout(empty); timer = setTimeout(fetchThenRender, 120); });
    input.addEventListener("keydown", function (e) {
      var rows = list.querySelectorAll(".st-search-row");
      if (e.key === "ArrowDown" && rows.length) { e.preventDefault(); active = (active + 1) % rows.length; mark(); }
      else if (e.key === "ArrowUp" && rows.length) { e.preventDefault(); active = (active + rows.length - 1) % rows.length; mark(); }
      else if (e.key === "Enter" && !list.hidden && rows[active]) { e.preventDefault(); choose(rows[active]); }
      else if (e.key === "Escape") { close(); input.blur(); }
    });
    list.addEventListener("mousedown", function (e) { e.preventDefault(); });   // keep the box's focus while a row is pressed
    list.addEventListener("click", function (e) {
      var b = e.target.closest(".st-search-row");
      if (b) choose(b);
    });
    opener.addEventListener("click", function () {
      var on = !el.classList.contains("is-open");
      el.classList.toggle("is-open", on); opener.setAttribute("aria-expanded", String(on));
      if (on) input.focus(); else close();
    });
    document.addEventListener("click", function (e) { if (!el.contains(e.target)) close(); });
    // Tab moves on from the box: the list goes too, so it never stays open over the globe. Only when the focus went
    // somewhere (a finger on a row, or another window, takes it nowhere)
    el.addEventListener("focusout", function (e) { if (e.relatedTarget && !el.contains(e.relatedTarget)) close(); });
  }

  // "Skip to content" (app/core/page_shell.py skip_link): the focus goes to the page's main part, past the bar. The
  // address is left alone, because the tracker keeps its state after the #.
  document.addEventListener("click", function (e) {
    if (!(e.target.closest && e.target.closest(".st-skip"))) return;
    var main = document.getElementById("page-content") || document.querySelector("main");
    if (!main) return;
    e.preventDefault();
    main.tabIndex = -1;   // only while it holds the focus, so a click on the page's words never lands on it
    main.addEventListener("blur", function () { main.removeAttribute("tabindex"); }, { once: true });
    main.focus({ preventScroll: true });
    main.scrollIntoView({ block: "start", behavior: "instant" });
  });

  // Dash draws the top bar after this file runs, and again on a full page load only. The home page's hero has a second
  // box (#home-search, front-page refresh) that works the same way, with its own ids.
  // The pages the server writes in full (app/core/page_shell.py) have the box in their HTML already: mount it now.
  var seen = {};
  // The lit label says so to screen readers too: Dash lights a label with the class "active" only (the server pages
  // write aria-current themselves)
  var navSeen = null, navWatch = new MutationObserver(function () { current(); });
  function current() {
    var nav = document.querySelector(".st-topbar .st-nav");
    if (!nav) return;
    if (nav !== navSeen) {   // watch only the labels' classes, never the whole page's
      navSeen = nav; navWatch.disconnect();
      navWatch.observe(nav, { subtree: true, attributes: true, attributeFilter: ["class"] });
    }
    var links = nav.querySelectorAll("a.nav-link");
    for (var i = 0; i < links.length; i++) {
      var on = links[i].classList.contains("active");
      if (on && links[i].getAttribute("aria-current") !== "page") links[i].setAttribute("aria-current", "page");
      else if (!on && links[i].hasAttribute("aria-current")) links[i].removeAttribute("aria-current");
    }
  }
  function check() {
    current();
    ["top-search", "home-search"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el && el !== seen[id]) { seen[id] = el; mount(el, id); }
    });
  }
  var phone = window.matchMedia("(max-width: 767.98px)");
  function look() { check(); tabs(); }
  look();
  new MutationObserver(look).observe(document.documentElement, { childList: true, subtree: true });

  // The bar's one menu, Tools (owner, 24 Dec 2026): a button that opens a short list of links, on the Dash pages and
  // the server's alike. Enter, Space or a tap opens it and moves to its first entry; Escape or a tap elsewhere closes
  // it (Escape gives the focus back to the button); the arrow keys move through the entries; choosing one closes it.
  function menuOf(b) { return document.getElementById(b.getAttribute("data-st-menu")); }
  function setMenu(b, on, focus) {
    var m = menuOf(b); if (!m) return;
    m.hidden = !on; b.setAttribute("aria-expanded", String(on)); tabs();
    if (on && m.querySelector(".st-nav-step")) { m.classList.remove("is-in"); step(m, phone.matches ? null : m.querySelector(".st-nav-step")); m.scrollTop = 0; }
    if (on && focus) { var first = m.querySelector("a"); if (first) first.focus(); }
  }

  // Tracker's list has two steps (D-154): what satellites are for, then what there is of each. With room, the second list is
  // beside the first and one group is always open; on a phone a group's list takes the place of the first, with a way back.
  function step(m, b) {
    var all = m.querySelectorAll(".st-nav-step");
    for (var i = 0; i < all.length; i++) {
      all[i].setAttribute("aria-expanded", String(all[i] === b));
      document.getElementById(all[i].getAttribute("aria-controls")).hidden = all[i] !== b;
    }
  }
  function inside(m, b) { return document.getElementById(b.getAttribute("aria-controls")).querySelectorAll(m.classList.contains("is-in") ? "a, button" : "a"); }
  function into(m, b, focus) {
    step(m, b); m.classList.toggle("is-in", phone.matches); m.scrollTop = 0;
    if (focus) inside(m, b)[0].focus();
  }
  function back(m) {
    var b = m.querySelector(".st-nav-step[aria-expanded=true]");
    m.classList.remove("is-in"); if (phone.matches) step(m, null); if (b) b.focus();
  }
  // the mouse opens a group by resting on it. While it is on its way to the second list, groups it only crosses stay shut
  var last = null, rest = null;
  document.addEventListener("pointermove", function (e) {
    var two = e.pointerType === "mouse" && !phone.matches && e.target.closest && e.target.closest(".st-nav-two");
    if (!two) { last = null; return; }
    var b = e.target.closest(".st-nav-step"), from = last || { x: e.clientX, y: e.clientY };
    last = { x: e.clientX, y: e.clientY };
    if (!b || b.getAttribute("aria-expanded") === "true") { clearTimeout(rest); return; }
    var to = two.lastChild.getBoundingClientRect(), dx = last.x - from.x, k = dx > 0 ? (to.left - last.x) / dx : -1, y = last.y + (last.y - from.y) * k;
    clearTimeout(rest);
    rest = setTimeout(function () { step(two.parentNode, b); }, k >= 0 && y > to.top - 40 && y < to.bottom + 40 ? 320 : 60);
  });
  function closeMenus(except) {
    var open = document.querySelectorAll("[data-st-menu][aria-expanded=true]");
    for (var i = 0; i < open.length; i++) if (open[i] !== except) setMenu(open[i], false);
  }
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-st-menu]");
    if (b) {
      // Phones (the labels are tabs along the bottom): while a menu holds one entry its tab goes straight there
      // (owner, 24 Dec 2026: "go straight to Passes for now"); it opens as a list once a second tool exists
      var items = menuOf(b) ? menuOf(b).querySelectorAll("a[href]") : [];
      if (items.length === 1 && window.matchMedia("(max-width: 767.98px) and (min-height: 500px)").matches) {
        closeMenus(); items[0].click(); return;
      }
      var keep = b.getAttribute("data-st-kept") === "1";   // opened by the mouse, the click keeps it open
      b.removeAttribute("data-st-kept");
      closeMenus(b); setMenu(b, keep || b.getAttribute("aria-expanded") !== "true", e.detail === 0); return;
    }
    var s = e.target.closest && e.target.closest(".st-nav-step, .st-nav-back");
    if (s) {
      clearTimeout(rest);
      if (s.classList.contains("st-nav-back")) back(s.closest(".st-nav-pop")); else into(s.closest(".st-nav-pop"), s, phone.matches || e.detail === 0);
      return;
    }
    var link = e.target.closest && e.target.closest(".st-nav-pop a");
    if (link) {
      closeMenus();
      // the Full tracker, pressed on the tracker: start afresh, with none of the filters it was opened with
      if (link.getAttribute("href") === "/sat_visualisation" && location.pathname === "/sat_visualisation" && !(e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || e.button)) location.assign("/sat_visualisation");
      // one satellite: on the tracker itself it is chosen in place, as from the search box
      var one = (link.getAttribute("href") || "").match(/^\/sat_visualisation#v=1&sat=(\d+)$/);
      if (one && !(e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || e.button)) {
        e.preventDefault();
        // the pressed link is hidden now: the focus goes back to what opened the list, so Tab carries on from there
        var from = document.querySelector('[data-st-menu="' + link.closest(".st-nav-pop").id + '"]');
        if (from) (phone.matches && tabOf(from) || from).focus();
        show(one[1]);
      }
      return;
    }
    if (!(e.target.closest && e.target.closest(".st-nav-pop"))) closeMenus();
  });
  document.addEventListener("keydown", function (e) {
    var m = e.target.closest && e.target.closest(".st-nav-pop");
    if (e.key === "Escape") {
      if (m && m.classList.contains("is-in")) { back(m); return; }
      var b = m ? document.querySelector('[data-st-menu="' + m.id + '"]') : (e.target.closest && e.target.closest("[data-st-menu]"));
      if (!b) b = pvButton(e.target);   // the tab that opened it, on a phone
      if (b && b.getAttribute("aria-expanded") === "true") { setMenu(b, false); (phone.matches && tabOf(b) || b).focus(); }
      return;
    }
    if (m && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
      var sub = e.target.closest(".st-nav-sub"), items = sub ? inside(m, m.querySelector(".st-nav-step[aria-expanded=true]")) : m.querySelectorAll(
        ".st-nav-pop > a, .st-nav-pop-cols a, .st-nav-step"), k = Array.prototype.indexOf.call(items, e.target);
      e.preventDefault();
      var next = items[(k + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length];
      next.focus(); if (!phone.matches && next.classList.contains("st-nav-step")) step(m, next);
    }
    if (m && e.key === "ArrowRight" && e.target.classList.contains("st-nav-step")) { e.preventDefault(); into(m, e.target, true); }
    if (m && e.key === "ArrowLeft" && e.target.closest(".st-nav-sub")) { e.preventDefault(); back(m); }
  });

  // The labels' preview menus (owner, 24 Dec 2026: "add the short fleets menu ... Should be similar for other tabs"):
  // the label still opens its page; its chevron opens the list by click, tap or keyboard (above), and with a mouse
  // hovering the label or the list opens it too, and leaving both closes it after a moment. One list open at a time.

  // Phones (owner, 2 Jan 2027, D-153): there is no chevron; the tab itself opens its list, whose entries include the
  // label's own page, and says so (aria-expanded). Caught before Dash's router sees the press. Without this script, and
  // with Ctrl or a middle click, the tab is the link it always was.
  function tabOf(b) { var w = b.closest(".st-nav-pv"); return w && w.querySelector(".nav-link"); }
  function tabs() {
    var all = document.querySelectorAll(".st-nav-pv > .st-nav-more");
    for (var i = 0; i < all.length; i++) {
      var a = tabOf(all[i]), on = all[i].getAttribute("aria-expanded");
      if (!a) continue;
      if (!phone.matches) { a.removeAttribute("aria-expanded"); a.removeAttribute("aria-controls"); continue; }
      if (a.getAttribute("aria-expanded") !== on) a.setAttribute("aria-expanded", on);
      a.setAttribute("aria-controls", all[i].getAttribute("data-st-menu"));
    }
  }
  phone.addEventListener("change", function () { closeMenus(); tabs(); });
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest(".st-nav-pv > .nav-link"), b = a && pvButton(a);
    if (!b || !phone.matches || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || e.button) return;
    e.preventDefault(); e.stopPropagation();
    closeMenus(b); setMenu(b, b.getAttribute("aria-expanded") !== "true", e.detail === 0);
  }, true);
  var mouse = window.matchMedia("(hover: hover) and (pointer: fine) and (min-width: 768px)"), leaveTimer = null;
  function pvButton(t) {
    var w = t && t.closest && t.closest(".st-nav-pv");
    return w ? w.querySelector(".st-nav-more") : null;
  }
  document.addEventListener("mouseover", function (e) {
    if (!mouse.matches) return;
    var b = pvButton(e.target);
    if (!b) return;
    clearTimeout(leaveTimer);
    if (b.getAttribute("aria-expanded") !== "true") { closeMenus(b); setMenu(b, true, false); b.setAttribute("data-st-hover", "1"); }
  });
  document.addEventListener("mouseout", function (e) {
    if (!mouse.matches) return;
    var b = pvButton(e.target);
    if (!b || pvButton(e.relatedTarget) === b) return;
    clearTimeout(leaveTimer);
    leaveTimer = setTimeout(function () {
      if (b.getAttribute("data-st-hover") === "1" && !(document.activeElement && document.activeElement.closest &&
          document.activeElement.closest(".st-nav-pop") === menuOf(b))) setMenu(b, false);
      b.removeAttribute("data-st-hover");
    }, 250);
  });
  // a click on the chevron of a list the mouse already opened keeps it open (and stays open after the mouse leaves)
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest(".st-nav-more");
    if (b && b.getAttribute("data-st-hover") === "1") {
      b.removeAttribute("data-st-hover"); b.setAttribute("data-st-kept", "1"); clearTimeout(leaveTimer);
    }
  }, true);
})();

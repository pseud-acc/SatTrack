// SatTrack: /data/fcc_filings, the US satellite filings (D-151; app/core/fcc_filings_page.py).
// Every filter, "Show more" and Clear is a plain link or form, so the page works without this file. It adds:
// - no reload: the same address is fetched and its counts, rows and download card take the place of these;
// - the search as you type, and each list as it is changed;
// - "Download or use in code": the page's own "Get this data" card, opened in a drawer;
// - on a phone, the four lists fold behind a Filters button.
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var form = $("fv-form"), get = $("fv-get"), open = $("fv-open");
  if (!form || !get || !open) return;
  var state = window.sattrackFilings = { loads: 0, busy: false, open: false };
  var asked = 0, timer = null;

  // ---- one address after another ---------------------------------------------------------------------------------
  function put(doc, id) {
    var fresh = doc.getElementById(id), old = $(id);
    if (!fresh || !old) return;
    old.replaceWith(fresh);
    if (window.sattrackPage && window.sattrackPage.wire) window.sattrackPage.wire(fresh);
  }
  function load(url) {
    var mine = ++asked, inForm = form.contains(document.activeElement), had = document.activeElement && document.activeElement.id;
    state.busy = true;
    clearTimeout(timer);
    fetch(url, { headers: { Accept: "text/html" } }).then(function (r) {
      if (!r.ok) throw new Error(String(r.status));
      return r.text();
    }).then(function (text) {
      if (mine !== asked) return;      // a newer choice is on its way
      var doc = new DOMParser().parseFromString(text, "text/html");
      if (!doc.getElementById("fv-results")) throw new Error("no list");
      put(doc, "fv-seg");
      put(doc, "fv-results");
      if (!inForm) { put(doc, "fv-form"); form = $("fv-form"); wireForm(); }   // Clear and the three buttons change what it says
      var card = doc.getElementById("fv-get");
      if (card) { get.innerHTML = card.innerHTML; if (window.sattrackPage.wire) window.sattrackPage.wire(get); }
      history.replaceState(null, "", url.split("#")[0]);
      if (!inForm && had && had !== document.activeElement.id) {
        var again = $(had) || $(had === "fv-more" ? "fv-end" : "fv-size-all") || $("fv-list");
        if (!again.matches("a, button")) again.tabIndex = -1;
        again.focus({ preventScroll: true });
      }
      state.busy = false;
      state.loads += 1;
    }).catch(function () { if (mine === asked) window.location.href = url; });
  }
  function fromForm() {
    var q = new URLSearchParams();
    new FormData(form).forEach(function (v, k) { if (String(v).trim()) q.append(k, String(v).trim()); });
    var s = q.toString();
    load(form.action.split("#")[0].split("?")[0] + (s ? "?" + s : ""));
  }
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("#fv-seg a[id], #fv-clear, a#fv-more");
    if (!a || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button) return;
    e.preventDefault();
    load(a.href);
  });

  // ---- the search and the four lists -----------------------------------------------------------------------------
  function wireForm() {
    var button = $("fv-fbtn"), lists = Array.prototype.slice.call(form.querySelectorAll("select"));
    function say() {
      var on = lists.filter(function (s) { return s.value; }).length;
      button.textContent = on ? "Filters (" + on + " on)" : "Filters";
    }
    form.classList.add("fv-folds");
    form.classList.toggle("fv-unfolded", unfolded);
    button.setAttribute("aria-expanded", String(unfolded));
    button.hidden = false;
    button.addEventListener("click", function () {
      unfolded = form.classList.toggle("fv-unfolded");
      button.setAttribute("aria-expanded", String(unfolded));
    });
    form.addEventListener("submit", function (e) { e.preventDefault(); fromForm(); });
    lists.forEach(function (s) { s.addEventListener("change", function () { say(); fromForm(); }); });
    $("fv-q").addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(fromForm, 350);
    });
    say();
  }
  var unfolded = Array.prototype.some.call(form.querySelectorAll("select"), function (s) { return s.value; });
  wireForm();

  // ---- the drawer ------------------------------------------------------------------------------------------------
  var veil = document.createElement("div"), drawer = document.createElement("div"), shut = document.createElement("button");
  veil.className = "fv-veil";
  drawer.className = "fv-drawer";
  drawer.id = "fv-drawer";
  drawer.setAttribute("role", "dialog");
  drawer.setAttribute("aria-modal", "true");
  drawer.setAttribute("aria-labelledby", "data-get-h");
  shut.type = "button";
  shut.id = "fv-shut";
  shut.className = "dt-btn";
  shut.textContent = "Close";
  drawer.append(shut, get);
  veil.hidden = drawer.hidden = true;
  document.querySelector(".x-frame").append(veil, drawer);
  open.hidden = false;
  function show(on) {
    veil.hidden = drawer.hidden = !on;
    state.open = on;
    open.setAttribute("aria-expanded", String(on));
    document.documentElement.classList.toggle("fv-drawn", on);
    (on ? shut : open).focus();
  }
  open.addEventListener("click", function () { show(true); });
  shut.addEventListener("click", function () { show(false); });
  veil.addEventListener("click", function () { show(false); });
  function stops() {
    return Array.prototype.filter.call(drawer.querySelectorAll("a[href], button, input, summary"), function (el) {
      var fold = el.closest("details:not([open])");      // what a closed fold holds has a size but can't take the focus
      return el.getClientRects().length && !el.disabled && el.tabIndex >= 0 && (!fold || el.tagName === "SUMMARY");
    });
  }
  // On the way down: with an ⓘ bubble open inside, the first Escape is the bubble's and the next closes the drawer
  document.addEventListener("keydown", function (e) {
    if (!state.open) return;
    if (e.key === "Escape" && !drawer.querySelector('.fl-info[aria-expanded="true"]')) { e.preventDefault(); show(false); }
    if (e.key !== "Tab") return;
    var all = stops(), first = all[0], last = all[all.length - 1], at = document.activeElement;
    if (e.shiftKey && (at === first || !drawer.contains(at))) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && (at === last || !drawer.contains(at))) { e.preventDefault(); first.focus(); }
  }, true);
  document.addEventListener("focusin", function (e) { if (state.open && !drawer.contains(e.target)) shut.focus(); });
})();
